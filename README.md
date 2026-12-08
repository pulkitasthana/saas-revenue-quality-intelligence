# B2B SaaS Revenue Quality & Retention Intelligence System

An end-to-end subscription revenue analytics, cohort retention, and unit economics pipeline built for a B2B Cloud Analytics SaaS company (**NexusFlow Cloud**) across **2,571 B2B accounts**, **3 pricing tiers**, and **24 monthly reporting periods (Apr 2024 – Mar 2026)**.

---

## Business Problem & Objectives
High-growth B2B SaaS finance and RevOps teams need visibility beyond top-line bookings to evaluate **Revenue Quality**—tracking net expansion vs. churn, cohort retention decay, CAC payback efficiency, and margin erosion from ad-hoc discounting. This project automates:
1. **Medallion Data Warehouse (Bronze → Silver → Gold):** Ingesting noisy billing webhook logs and CRM account exports, deduplicating records, standardizing acquisition channels, and computing an exact customer-month MRR spine in **DuckDB**.
2. **ARR / MRR Waterfall Engine (SQL Window Functions):** Decomposing monthly recurring revenue movements into **Beginning MRR, New, Reactivation, Expansion, Contraction, Churn, and Ending MRR** using `LAG()` window functions.
3. **Automated QA & Financial Reconciliation:** Enforcing 6 automated `pytest` checks covering primary-key deduplication, MRR waterfall bridge accounting identity, Month-0 cohort retention bounds, and cross-table ARR reconciliation.
4. **Automated Excel Board Pack:** Generating a 4-sheet executive workbook (`openpyxl`) with dynamic Excel formulas and a 24-month Cohort NDR heatmap.
5. **Interactive Power BI Executive Suite:** Delivering a 3-page Star Schema dashboard with custom DAX measures for leadership and RevOps reviews.

---

## Architecture & Tech Stack

```text
[Synthetic B2B SaaS Generator (Python)]
        │  (2,571 B2B accounts, 26,927 subscription snapshots, GTM spend, webhook noise)
        ▼
┌─────────────────────┐
│   BRONZE LAYER      │  Raw Billing & CRM CSV Extracts (data/bronze/)
└─────────┬───────────┘
          │  DuckDB SQL ETL (sql/build_saas_warehouse.sql)
          ▼
┌─────────────────────┐
│   SILVER LAYER      │  Deduplicated, Standardized Parquet Tables (data/silver/)
└─────────┬───────────┘
          │  Customer-Month Spine + Window Functions + pytest Quality Gate (6/6 Checks)
          ▼
┌─────────────────────┐
│    GOLD LAYER       │  dim_date, dim_plan, dim_customer
│  (Star Schema CSVs) │  fact_mrr_movements, fact_cohort_retention, fact_unit_economics_monthly
└──────┬────────┬─────┘
       │        │
       │        └──────────────────────────────┐
       ▼                                       ▼
┌───────────────────────────┐   ┌──────────────────────────────┐
│ Automated Excel Board     │   │ Power BI Revenue Quality BI  │
│ Pack (openpyxl w/ Live    │   │ (3 Pages, 12 DAX Measures &  │
│ Formulas & NDR Heatmap)   │   │  Star Schema Relationships)  │
└───────────────────────────┘   └──────────────────────────────┘
```

- **Languages & Query Engine:** Python 3.13 (Pandas, NumPy), SQL (DuckDB Window Functions)
- **Testing & Automation:** `pytest`, `openpyxl`
- **BI & Visualization:** Microsoft Power BI Desktop (DAX, Power Query, Star Schema)

---

## Key SaaS & Unit Economics Highlights (24-Month Window)
- **Closing ARR (Mar 2026):** $108.78M across 2,068 active B2B logos
- **Retention Quality:** **102.29% Net Dollar Retention (NDR)** | **97.99% Gross Dollar Retention (GRR)**
- **Unit Economics:** **85.0% Gross Margin** | **3.69 Months Avg CAC Payback**
- **Revenue Leakage:** **$12.19M** cumulative discount leakage (~11.0% avg discount rate)

---

## Executive Power BI Dashboard

### 1. ARR & Revenue Quality Overview
![ARR & Revenue Quality Overview](powerbi/screenshots/page1_arr_quality.png)

### 2. 24-Month Cohort Net Dollar Retention (NDR %) Heatmap
![Cohort Retention Heatmap](powerbi/screenshots/page2_cohort_heatmap.png)

### 3. Unit Economics, CAC Payback & Discount Leakage
![Unit Economics & Discount Leakage](powerbi/screenshots/page3_unit_economics.png)

---

## Repository Structure
```text
saas-revenue-quality-intelligence/
├── data/
│   └── gold/                                   # Star Schema dimension & fact CSVs for BI
├── excel/
│   └── SaaS_Revenue_Quality_Board_Pack.xlsx    # Automated 4-tab Excel Board Pack
├── powerbi/
│   ├── screenshots/                            # Dashboard preview images
│   └── report.pbix                             # Power BI Desktop Star Schema & DAX report
├── sql/
│   └── build_saas_warehouse.sql                # DuckDB Bronze -> Silver -> Gold SQL transformations
├── src/
│   ├── generate_saas_data.py                   # Synthetic B2B SaaS billing & GTM spend generator
│   ├── run_pipeline.py                         # End-to-end DuckDB ETL orchestrator
│   └── build_saas_excel.py                     # Automated openpyxl Board Pack builder
├── tests/
│   └── test_saas_quality.py                    # 6 pytest data quality & ARR reconciliation tests
├── .gitignore
├── requirements.txt
└── README.md
```

---

## How to Run Locally

```bash
# 1. Clone the repository and activate virtual environment
git clone https://github.com/pulkitasthana/saas-revenue-quality-intelligence.git
cd saas-revenue-quality-intelligence
python -m venv .venv
.venv\Scripts\activate

# 2. Install dependencies
pip install -r requirements.txt

# 3. Generate Bronze data & run Medallion ETL pipeline
python src/generate_saas_data.py
python src/run_pipeline.py

# 4. Run automated data quality & ARR reconciliation tests
pytest -v

# 5. Regenerate Excel SaaS Board Pack
python src/build_saas_excel.py
```