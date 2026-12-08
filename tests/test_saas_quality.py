import duckdb
import pytest

DB_PATH = "data/saas_warehouse.duckdb"


@pytest.fixture(scope="module")
def con():
    connection = duckdb.connect(DB_PATH, read_only=True)
    yield connection
    connection.close()


def test_customer_deduplication(con):
    total_rows, distinct_ids = con.execute("""
        SELECT COUNT(*), COUNT(DISTINCT customer_id)
        FROM dim_customer
    """).fetchone()
    assert total_rows == distinct_ids, "Duplicate customer_id found in dim_customer"
    assert total_rows == 2571, f"Expected 2571 deduplicated customers, got {total_rows}"


def test_channel_standardization(con):
    channels = {
        row[0]
        for row in con.execute("SELECT DISTINCT acquisition_channel FROM dim_customer").fetchall()
    }
    expected = {"Inbound Organic", "Paid Search", "Outbound SDR", "Partner Referral"}
    assert channels == expected, f"Unexpected acquisition channels: {channels - expected}"


def test_referential_integrity(con):
    orphan_custs = con.execute("""
        SELECT COUNT(*)
        FROM fact_mrr_movements f
        LEFT JOIN dim_customer c ON f.customer_id = c.customer_id
        WHERE c.customer_id IS NULL
    """).fetchone()[0]

    orphan_plans = con.execute("""
        SELECT COUNT(*)
        FROM fact_mrr_movements f
        LEFT JOIN dim_plan p ON f.plan_id = p.plan_id
        WHERE p.plan_id IS NULL
    """).fetchone()[0]

    assert orphan_custs == 0, f"Found {orphan_custs} orphan customer_id rows"
    assert orphan_plans == 0, f"Found {orphan_plans} orphan plan_id rows"


def test_mrr_waterfall_bridge_identity(con):
    mismatches = con.execute("""
        SELECT COUNT(*)
        FROM fact_mrr_movements
        WHERE ABS(
            (beginning_mrr_usd + new_mrr_usd + reactivation_mrr_usd
             + expansion_mrr_usd + contraction_mrr_usd + churn_mrr_usd)
            - ending_mrr_usd
        ) > 0.01
    """).fetchone()[0]
    assert mismatches == 0, f"Found {mismatches} rows failing MRR Waterfall bridge equation"


def test_cross_table_arr_reconciliation(con):
    arr_movements = con.execute("SELECT SUM(ending_arr_usd) FROM fact_mrr_movements").fetchone()[0]
    arr_unit_econ = con.execute("SELECT SUM(ending_arr_usd) FROM fact_unit_economics_monthly").fetchone()[0]
    assert abs(arr_movements - arr_unit_econ) < 0.01, (
        f"ARR mismatch between fact_mrr_movements ({arr_movements}) and fact_unit_economics_monthly ({arr_unit_econ})"
    )


def test_cohort_m0_retention_is_100_pct(con):
    bad_m0 = con.execute("""
        SELECT COUNT(*)
        FROM fact_cohort_retention
        WHERE month_number = 0
          AND (ABS(logo_retention_pct - 1.0) > 0.0001 OR ABS(net_dollar_retention_pct - 1.0) > 0.0001)
    """).fetchone()[0]
    assert bad_m0 == 0, f"Found {bad_m0} cohorts where Month-0 retention is not 100%"