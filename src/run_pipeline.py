import os
import duckdb


def run_saas_etl(
    sql_path: str = "sql/build_saas_warehouse.sql",
    db_path: str = "data/saas_warehouse.duckdb",
) -> None:
    os.makedirs("data/silver", exist_ok=True)
    os.makedirs("data/gold", exist_ok=True)

    with open(sql_path, "r", encoding="utf-8") as f:
        sql_script = f.read()

    con = duckdb.connect(db_path)
    con.execute(sql_script)

    summary = con.execute("""
        SELECT
            (SELECT COUNT(*) FROM dim_customer) AS unique_customers,
            (SELECT COUNT(*) FROM fact_mrr_movements) AS mrr_movement_rows,
            (SELECT ROUND(SUM(ending_arr_usd) / 1000000.0, 2)
             FROM fact_unit_economics_monthly
             WHERE month_date = '2026-03-01') AS mar_2026_arr_m_usd,
            (SELECT ROUND(SUM(discount_leakage_usd) / 1000.0, 2)
             FROM fact_unit_economics_monthly) AS total_discount_leakage_k_usd
    """).fetchone()

    con.close()

    print("[OK] DuckDB Medallion ETL completed successfully:")
    print(f"     - Unique Customers (dim_customer): {summary[0]:,}")
    print(f"     - MRR Waterfall Rows (fact_mrr_movements): {summary[1]:,}")
    print(f"     - Closing ARR (Mar 2026): ${summary[2]:.2f}M")
    print(f"     - Cumulative Discount Leakage: ${summary[3]:.2f}K")
    print("     - Gold Star Schema exported to 'data/gold/'")


if __name__ == "__main__":
    run_saas_etl()