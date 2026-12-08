-- ============================================================================
-- B2B SAAS REVENUE QUALITY & RETENTION WAREHOUSE (BRONZE -> SILVER -> GOLD)
-- ============================================================================

-- 1. SILVER LAYER: Deduplication, Type Casting & Channel Standardization
CREATE OR REPLACE TABLE silver_plans AS
SELECT DISTINCT
    TRIM(plan_id) AS plan_id,
    TRIM(plan_name) AS plan_name,
    CAST(per_seat_price_usd AS DOUBLE) AS per_seat_price_usd,
    CAST(base_platform_fee_usd AS DOUBLE) AS base_platform_fee_usd,
    CAST(gross_margin_pct AS DOUBLE) AS gross_margin_pct
FROM read_csv_auto('data/bronze/bronze_plans.csv', header = TRUE);

CREATE OR REPLACE TABLE silver_customers AS
WITH ranked_customers AS (
    SELECT
        TRIM(customer_id) AS customer_id,
        TRIM(company_name) AS company_name,
        TRIM(segment) AS segment,
        TRIM(industry) AS industry,
        TRIM(region) AS region,
        CASE
            WHEN LOWER(REPLACE(TRIM(acquisition_channel), '-', ' ')) LIKE '%inbound%' THEN 'Inbound Organic'
            WHEN LOWER(REPLACE(TRIM(acquisition_channel), '_', ' ')) LIKE '%paid%' THEN 'Paid Search'
            WHEN LOWER(REPLACE(TRIM(acquisition_channel), '_', ' ')) LIKE '%outbound%' THEN 'Outbound SDR'
            WHEN LOWER(TRIM(acquisition_channel)) LIKE '%partner%' THEN 'Partner Referral'
            ELSE 'Other'
        END AS acquisition_channel,
        TRIM(billing_cycle) AS billing_cycle,
        CAST(signup_month AS DATE) AS signup_month,
        ROW_NUMBER() OVER (PARTITION BY TRIM(customer_id) ORDER BY signup_month ASC) AS rn
    FROM read_csv_auto('data/bronze/bronze_customers.csv', header = TRUE)
)
SELECT
    customer_id,
    company_name,
    segment,
    industry,
    region,
    acquisition_channel,
    billing_cycle,
    signup_month
FROM ranked_customers
WHERE rn = 1;

CREATE OR REPLACE TABLE silver_subscriptions AS
WITH ranked_subs AS (
    SELECT
        CAST(snapshot_month AS DATE) AS snapshot_month,
        TRIM(customer_id) AS customer_id,
        TRIM(plan_id) AS plan_id,
        CAST(seats AS INTEGER) AS seats,
        CAST(list_mrr_usd AS DOUBLE) AS list_mrr_usd,
        CAST(discount_pct AS DOUBLE) AS discount_pct,
        CAST(net_mrr_usd AS DOUBLE) AS net_mrr_usd,
        CAST(usage_score AS INTEGER) AS usage_score,
        CAST(support_tickets AS INTEGER) AS support_tickets,
        ROW_NUMBER() OVER (
            PARTITION BY CAST(snapshot_month AS DATE), TRIM(customer_id)
            ORDER BY net_mrr_usd DESC
        ) AS rn
    FROM read_csv_auto('data/bronze/bronze_subscriptions_monthly.csv', header = TRUE)
)
SELECT
    snapshot_month,
    customer_id,
    plan_id,
    seats,
    list_mrr_usd,
    discount_pct,
    net_mrr_usd,
    usage_score,
    support_tickets
FROM ranked_subs
WHERE rn = 1;

CREATE OR REPLACE TABLE silver_gtm_spend AS
SELECT
    CAST(month_date AS DATE) AS month_date,
    TRIM(segment) AS segment,
    CAST(marketing_spend_usd AS DOUBLE) AS marketing_spend_usd,
    CAST(sales_spend_usd AS DOUBLE) AS sales_spend_usd,
    CAST(cs_support_spend_usd AS DOUBLE) AS cs_support_spend_usd
FROM read_csv_auto('data/bronze/bronze_gtm_spend.csv', header = TRUE);


-- 2. GOLD LAYER: STAR SCHEMA DIMENSIONS
CREATE OR REPLACE TABLE dim_date AS
WITH distinct_months AS (
    SELECT DISTINCT snapshot_month AS month_date
    FROM silver_subscriptions
)
SELECT
    month_date,
    STRFTIME(month_date, '%b %Y') AS month_label,
    EXTRACT(YEAR FROM month_date)::INTEGER AS calendar_year,
    EXTRACT(MONTH FROM month_date)::INTEGER AS calendar_month,
    CASE
        WHEN EXTRACT(MONTH FROM month_date) >= 4
            THEN 'FY' || RIGHT(CAST(EXTRACT(YEAR FROM month_date)::INTEGER + 1 AS VARCHAR), 2)
        ELSE 'FY' || RIGHT(CAST(EXTRACT(YEAR FROM month_date)::INTEGER AS VARCHAR), 2)
    END AS fiscal_year,
    CASE
        WHEN EXTRACT(MONTH FROM month_date) IN (4, 5, 6) THEN 'Q1'
        WHEN EXTRACT(MONTH FROM month_date) IN (7, 8, 9) THEN 'Q2'
        WHEN EXTRACT(MONTH FROM month_date) IN (10, 11, 12) THEN 'Q3'
        ELSE 'Q4'
    END AS fiscal_quarter
FROM distinct_months
ORDER BY month_date;

CREATE OR REPLACE TABLE dim_plan AS
SELECT
    plan_id,
    plan_name,
    per_seat_price_usd,
    base_platform_fee_usd,
    gross_margin_pct
FROM silver_plans
ORDER BY plan_id;

CREATE OR REPLACE TABLE dim_customer AS
WITH initial_discount AS (
    SELECT
        s.customer_id,
        s.discount_pct AS initial_discount_pct
    FROM silver_subscriptions s
    INNER JOIN silver_customers c
        ON s.customer_id = c.customer_id
       AND s.snapshot_month = c.signup_month
)
SELECT
    c.customer_id,
    c.company_name,
    c.segment,
    c.industry,
    c.region,
    c.acquisition_channel,
    c.billing_cycle,
    c.signup_month,
    COALESCE(d.initial_discount_pct, 0.0) AS initial_discount_pct,
    CASE
        WHEN COALESCE(d.initial_discount_pct, 0.0) = 0 THEN 'No Discount (0%)'
        WHEN d.initial_discount_pct < 0.20 THEN 'Standard (1-19%)'
        ELSE 'Heavy Discount (20%+)'
    END AS discount_band
FROM silver_customers c
LEFT JOIN initial_discount d
    ON c.customer_id = d.customer_id
ORDER BY c.customer_id;


-- 3. GOLD LAYER: ARR / MRR WATERFALL FACT TABLE
CREATE OR REPLACE TABLE fact_mrr_movements AS
WITH customer_month_grid AS (
    SELECT
        d.month_date,
        c.customer_id,
        c.segment,
        c.signup_month
    FROM dim_date d
    CROSS JOIN dim_customer c
    WHERE d.month_date >= c.signup_month
),
joined_history AS (
    SELECT
        g.month_date,
        g.customer_id,
        g.segment,
        g.signup_month,
        s.plan_id AS raw_plan_id,
        COALESCE(s.seats, 0) AS seats,
        COALESCE(s.list_mrr_usd, 0.0) AS list_mrr_usd,
        COALESCE(s.discount_pct, 0.0) AS discount_pct,
        COALESCE(s.net_mrr_usd, 0.0) AS ending_mrr_usd,
        COALESCE(s.usage_score, 0) AS usage_score,
        COALESCE(s.support_tickets, 0) AS support_tickets,
        CASE WHEN s.customer_id IS NOT NULL THEN 1 ELSE 0 END AS is_active
    FROM customer_month_grid g
    LEFT JOIN silver_subscriptions s
        ON g.month_date = s.snapshot_month
       AND g.customer_id = s.customer_id
),
lagged_mrr AS (
    SELECT
        *,
        COALESCE(
            raw_plan_id,
            LAG(raw_plan_id) OVER (PARTITION BY customer_id ORDER BY month_date)
        ) AS plan_id,
        LAG(ending_mrr_usd, 1, 0.0) OVER (
            PARTITION BY customer_id ORDER BY month_date
        ) AS beginning_mrr_usd
    FROM joined_history
)
SELECT
    month_date,
    customer_id,
    plan_id,
    segment,
    is_active,
    seats,
    ROUND(list_mrr_usd, 2) AS list_mrr_usd,
    ROUND(discount_pct, 4) AS discount_pct,
    ROUND(GREATEST(list_mrr_usd - ending_mrr_usd, 0.0), 2) AS discount_leakage_usd,
    ROUND(beginning_mrr_usd, 2) AS beginning_mrr_usd,
    CASE
        WHEN month_date = signup_month THEN ROUND(ending_mrr_usd, 2)
        ELSE 0.0
    END AS new_mrr_usd,
    CASE
        WHEN month_date > signup_month AND beginning_mrr_usd = 0 AND ending_mrr_usd > 0
            THEN ROUND(ending_mrr_usd, 2)
        ELSE 0.0
    END AS reactivation_mrr_usd,
    CASE
        WHEN beginning_mrr_usd > 0 AND ending_mrr_usd > beginning_mrr_usd
            THEN ROUND(ending_mrr_usd - beginning_mrr_usd, 2)
        ELSE 0.0
    END AS expansion_mrr_usd,
    CASE
        WHEN beginning_mrr_usd > 0 AND ending_mrr_usd > 0 AND ending_mrr_usd < beginning_mrr_usd
            THEN ROUND(ending_mrr_usd - beginning_mrr_usd, 2)
        ELSE 0.0
    END AS contraction_mrr_usd,
    CASE
        WHEN beginning_mrr_usd > 0 AND ending_mrr_usd = 0
            THEN ROUND(-beginning_mrr_usd, 2)
        ELSE 0.0
    END AS churn_mrr_usd,
    ROUND(ending_mrr_usd, 2) AS ending_mrr_usd,
    ROUND(ending_mrr_usd * 12.0, 2) AS ending_arr_usd,
    CASE
        WHEN month_date = signup_month THEN 'New'
        WHEN beginning_mrr_usd = 0 AND ending_mrr_usd > 0 THEN 'Reactivation'
        WHEN beginning_mrr_usd > 0 AND ending_mrr_usd = 0 THEN 'Churn'
        WHEN ending_mrr_usd > beginning_mrr_usd THEN 'Expansion'
        WHEN ending_mrr_usd < beginning_mrr_usd THEN 'Contraction'
        ELSE 'Retained'
    END AS movement_type,
    usage_score,
    support_tickets
FROM lagged_mrr
WHERE ending_mrr_usd > 0 OR beginning_mrr_usd > 0;


-- 4. GOLD LAYER: 24-MONTH COHORT RETENTION FACT TABLE
CREATE OR REPLACE TABLE fact_cohort_retention AS
WITH cohort_base AS (
    SELECT
        month_date AS cohort_month,
        segment,
        COUNT(DISTINCT customer_id) AS cohort_initial_logos,
        SUM(ending_mrr_usd) AS cohort_initial_mrr_usd
    FROM fact_mrr_movements
    WHERE movement_type = 'New'
    GROUP BY month_date, segment
),
cohort_activity AS (
    SELECT
        c.signup_month AS cohort_month,
        m.segment,
        m.month_date,
        DATE_DIFF('month', c.signup_month, m.month_date)::INTEGER AS month_number,
        COUNT(DISTINCT CASE WHEN m.is_active = 1 THEN m.customer_id END) AS retained_logos,
        ROUND(SUM(m.ending_mrr_usd), 2) AS retained_mrr_usd
    FROM fact_mrr_movements m
    INNER JOIN dim_customer c
        ON m.customer_id = c.customer_id
    GROUP BY c.signup_month, m.segment, m.month_date
)
SELECT
    a.cohort_month,
    STRFTIME(a.cohort_month, '%b %Y') AS cohort_label,
    a.segment,
    a.month_date,
    a.month_number,
    b.cohort_initial_logos,
    a.retained_logos,
    ROUND(a.retained_logos * 1.0 / b.cohort_initial_logos, 4) AS logo_retention_pct,
    ROUND(b.cohort_initial_mrr_usd, 2) AS cohort_initial_mrr_usd,
    a.retained_mrr_usd,
    ROUND(a.retained_mrr_usd / b.cohort_initial_mrr_usd, 4) AS net_dollar_retention_pct
FROM cohort_activity a
INNER JOIN cohort_base b
    ON a.cohort_month = b.cohort_month
   AND a.segment = b.segment
ORDER BY a.cohort_month, a.segment, a.month_number;


-- 5. GOLD LAYER: MONTHLY UNIT ECONOMICS & SAAS EFFICIENCY SUMMARY
CREATE OR REPLACE TABLE fact_unit_economics_monthly AS
WITH mrr_agg AS (
    SELECT
        m.month_date,
        m.segment,
        SUM(m.is_active) AS active_logos,
        SUM(CASE WHEN m.movement_type = 'New' THEN 1 ELSE 0 END) AS new_logos,
        SUM(CASE WHEN m.movement_type = 'Churn' THEN 1 ELSE 0 END) AS churned_logos,
        ROUND(SUM(m.beginning_mrr_usd), 2) AS beginning_mrr_usd,
        ROUND(SUM(m.new_mrr_usd), 2) AS new_mrr_usd,
        ROUND(SUM(m.reactivation_mrr_usd), 2) AS reactivation_mrr_usd,
        ROUND(SUM(m.expansion_mrr_usd), 2) AS expansion_mrr_usd,
        ROUND(SUM(m.contraction_mrr_usd), 2) AS contraction_mrr_usd,
        ROUND(SUM(m.churn_mrr_usd), 2) AS churn_mrr_usd,
        ROUND(SUM(m.ending_mrr_usd), 2) AS ending_mrr_usd,
        ROUND(SUM(m.ending_arr_usd), 2) AS ending_arr_usd,
        ROUND(SUM(m.discount_leakage_usd), 2) AS discount_leakage_usd,
        ROUND(SUM(m.ending_mrr_usd * (p.gross_margin_pct / 100.0)), 2) AS gross_profit_mrr_usd
    FROM fact_mrr_movements m
    LEFT JOIN dim_plan p
        ON m.plan_id = p.plan_id
    GROUP BY m.month_date, m.segment
)
SELECT
    m.*,
    g.marketing_spend_usd,
    g.sales_spend_usd,
    g.cs_support_spend_usd,
    ROUND(g.marketing_spend_usd + g.sales_spend_usd, 2) AS total_cac_spend_usd,
    ROUND((g.marketing_spend_usd + g.sales_spend_usd) / NULLIF(m.new_logos, 0), 2) AS cac_per_logo_usd,
    ROUND(m.new_mrr_usd / NULLIF(m.new_logos, 0), 2) AS new_arpa_usd,
    ROUND(
        ((g.marketing_spend_usd + g.sales_spend_usd) / NULLIF(m.new_logos, 0))
        / NULLIF((m.new_mrr_usd / NULLIF(m.new_logos, 0)) * (m.gross_profit_mrr_usd / NULLIF(m.ending_mrr_usd, 0)), 0),
        2
    ) AS cac_payback_months
FROM mrr_agg m
INNER JOIN silver_gtm_spend g
    ON m.month_date = g.month_date
   AND m.segment = g.segment
ORDER BY m.month_date, m.segment;


-- 6. EXPORT SILVER PARQUET & GOLD STAR SCHEMA CSVs
COPY silver_customers TO 'data/silver/silver_customers.parquet' (FORMAT PARQUET);
COPY silver_subscriptions TO 'data/silver/silver_subscriptions.parquet' (FORMAT PARQUET);
COPY silver_gtm_spend TO 'data/silver/silver_gtm_spend.parquet' (FORMAT PARQUET);

COPY dim_date TO 'data/gold/dim_date.csv' (HEADER, DELIMITER ',');
COPY dim_plan TO 'data/gold/dim_plan.csv' (HEADER, DELIMITER ',');
COPY dim_customer TO 'data/gold/dim_customer.csv' (HEADER, DELIMITER ',');
COPY fact_mrr_movements TO 'data/gold/fact_mrr_movements.csv' (HEADER, DELIMITER ',');
COPY fact_cohort_retention TO 'data/gold/fact_cohort_retention.csv' (HEADER, DELIMITER ',');
COPY fact_unit_economics_monthly TO 'data/gold/fact_unit_economics_monthly.csv' (HEADER, DELIMITER ',');