import os
import duckdb
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import ColorScaleRule, CellIsRule

DB_PATH = "data/saas_warehouse.duckdb"
OUT_PATH = "excel/SaaS_Revenue_Quality_Board_Pack.xlsx"

NAVY_FILL = PatternFill("solid", fgColor="1B365D")
SUBHEADER_FILL = PatternFill("solid", fgColor="D9E2EC")
TOTAL_FILL = PatternFill("solid", fgColor="F0F4F8")
TITLE_FONT = Font(name="Calibri", size=14, bold=True, color="1B365D")
HEADER_FONT = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
BOLD_FONT = Font(name="Calibri", size=10, bold=True, color="102A43")
BODY_FONT = Font(name="Calibri", size=10, color="102A43")

THIN_SIDE = Side(style="thin", color="CBD5E1")
DOUBLE_BOTTOM = Side(style="double", color="1B365D")
THIN_BORDER = Border(left=THIN_SIDE, right=THIN_SIDE, top=THIN_SIDE, bottom=THIN_SIDE)
TOTAL_BORDER = Border(top=THIN_SIDE, bottom=DOUBLE_BOTTOM, left=THIN_SIDE, right=THIN_SIDE)


def style_header_row(ws, row_idx: int, col_count: int) -> None:
    ws.row_dimensions[row_idx].height = 24
    for c in range(1, col_count + 1):
        cell = ws.cell(row=row_idx, column=c)
        cell.fill = NAVY_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER


def auto_fit_columns(ws, min_width: int = 12, max_width: int = 24) -> None:
    for col in ws.columns:
        col_letter = get_column_letter(col[0].column)
        longest = 0
        for cell in col:
            if cell.row <= 2:
                continue
            val = str(cell.value or "")
            if val.startswith("="):
                val = "123,456,789.00"
            longest = max(longest, len(val))
        ws.column_dimensions[col_letter].width = max(min_width, min(max_width, longest + 3))


def build_saas_board_pack() -> None:
    os.makedirs("excel", exist_ok=True)
    con = duckdb.connect(DB_PATH, read_only=True)

    wb = openpyxl.Workbook()

    # =========================================================================
    # TAB 1: EXECUTIVE SUMMARY & SEGMENT SCORECARD
    # =========================================================================
    ws1 = wb.active
    ws1.title = "Executive_Summary"
    ws1.views.sheetView[0].showGridLines = True

    ws1["A1"] = "NEXUSFLOW CLOUD — B2B SAAS REVENUE QUALITY & RETENTION BOARD PACK"
    ws1["A1"].font = TITLE_FONT
    ws1["A2"] = "Reporting Window: Apr 2024 – Mar 2026 (24 Months) | Currency: USD"
    ws1["A2"].font = Font(name="Calibri", size=10, italic=True, color="486581")

    seg_rows = con.execute("""
        WITH latest AS (
            SELECT
                segment,
                active_logos,
                ending_mrr_usd,
                ending_arr_usd,
                gross_profit_mrr_usd
            FROM fact_unit_economics_monthly
            WHERE month_date = '2026-03-01'
        ),
        cum AS (
            SELECT
                segment,
                SUM(new_logos) AS total_new_logos,
                SUM(churned_logos) AS total_churned_logos,
                SUM(discount_leakage_usd) AS total_discount_leakage_usd,
                SUM(total_cac_spend_usd) AS total_cac_spend_usd,
                SUM(new_mrr_usd) AS total_new_mrr_usd
            FROM fact_unit_economics_monthly
            GROUP BY segment
        )
        SELECT
            l.segment,
            l.active_logos,
            c.total_new_logos,
            c.total_churned_logos,
            l.ending_mrr_usd,
            l.ending_arr_usd,
            l.gross_profit_mrr_usd,
            c.total_discount_leakage_usd,
            c.total_cac_spend_usd,
            c.total_new_mrr_usd
        FROM latest l
        INNER JOIN cum c ON l.segment = c.segment
        ORDER BY l.ending_arr_usd DESC
    """).fetchall()

    headers_1 = [
        "Customer Segment",
        "Active Logos (Mar '26)",
        "24M New Logos",
        "24M Churned Logos",
        "Closing MRR ($)",
        "Closing ARR ($)",
        "Gross Margin %",
        "24M Discount Leakage ($)",
        "Avg CAC / Logo ($)",
        "CAC Payback (Months)",
    ]
    ws1.append([])
    ws1.append(headers_1)
    style_header_row(ws1, 4, len(headers_1))

    for idx, r in enumerate(seg_rows, start=5):
        ws1.cell(row=idx, column=1, value=r[0])
        ws1.cell(row=idx, column=2, value=r[1])
        ws1.cell(row=idx, column=3, value=r[2])
        ws1.cell(row=idx, column=4, value=r[3])
        ws1.cell(row=idx, column=5, value=r[4])
        ws1.cell(row=idx, column=6, value=f"=E{idx}*12")
        ws1.cell(row=idx, column=7, value=round(r[6] / r[4], 4))
        ws1.cell(row=idx, column=8, value=r[7])
        ws1.cell(row=idx, column=9, value=round(r[8] / r[2], 2))
        ws1.cell(row=idx, column=10, value=f"=IFERROR(I{idx}/(( {r[9]} / C{idx} ) * G{idx}), 0)")

        for c in range(1, 11):
            cell = ws1.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (2, 3, 4):
                cell.number_format = "#,##0"
            elif c in (5, 6, 8, 9):
                cell.number_format = "$#,##0"
            elif c == 7:
                cell.number_format = "0.0%"
            elif c == 10:
                cell.number_format = "0.0"

    tot_row = 8
    ws1.cell(row=tot_row, column=1, value="Total / Portfolio")
    ws1.cell(row=tot_row, column=2, value="=SUM(B5:B7)")
    ws1.cell(row=tot_row, column=3, value="=SUM(C5:C7)")
    ws1.cell(row=tot_row, column=4, value="=SUM(D5:D7)")
    ws1.cell(row=tot_row, column=5, value="=SUM(E5:E7)")
    ws1.cell(row=tot_row, column=6, value="=SUM(F5:F7)")
    ws1.cell(row=tot_row, column=7, value="=SUMPRODUCT(E5:E7,G5:G7)/E8")
    ws1.cell(row=tot_row, column=8, value="=SUM(H5:H7)")
    ws1.cell(row=tot_row, column=9, value="=SUMPRODUCT(C5:C7,I5:I7)/C8")
    ws1.cell(row=tot_row, column=10, value="=AVERAGE(J5:J7)")

    for c in range(1, 11):
        cell = ws1.cell(row=tot_row, column=c)
        cell.font = BOLD_FONT
        cell.fill = TOTAL_FILL
        cell.border = TOTAL_BORDER
        if c in (2, 3, 4):
            cell.number_format = "#,##0"
        elif c in (5, 6, 8, 9):
            cell.number_format = "$#,##0"
        elif c == 7:
            cell.number_format = "0.0%"
        elif c == 10:
            cell.number_format = "0.0"

    auto_fit_columns(ws1, min_width=14, max_width=24)

    # =========================================================================
    # TAB 2: MONTHLY ARR & MRR WATERFALL BRIDGE
    # =========================================================================
    ws2 = wb.create_sheet("Monthly_ARR_Waterfall")
    ws2["A1"] = "MONTHLY MRR & ARR WATERFALL BRIDGE (APR 2024 – MAR 2026)"
    ws2["A1"].font = TITLE_FONT

    wf_rows = con.execute("""
        SELECT
            d.month_label,
            SUM(u.beginning_mrr_usd) AS beg_mrr,
            SUM(u.new_mrr_usd) AS new_mrr,
            SUM(u.reactivation_mrr_usd) AS react_mrr,
            SUM(u.expansion_mrr_usd) AS exp_mrr,
            SUM(u.contraction_mrr_usd) AS con_mrr,
            SUM(u.churn_mrr_usd) AS churn_mrr
        FROM fact_unit_economics_monthly u
        INNER JOIN dim_date d ON u.month_date = d.month_date
        GROUP BY d.month_date, d.month_label
        ORDER BY d.month_date
    """).fetchall()

    headers_2 = [
        "Month",
        "Beginning MRR ($)",
        "New MRR ($)",
        "Reactivation MRR ($)",
        "Expansion MRR ($)",
        "Contraction MRR ($)",
        "Churn MRR ($)",
        "Net New MRR ($)",
        "Ending MRR ($)",
        "Ending ARR ($)",
        "Gross Dollar Retention %",
        "Net Dollar Retention %",
    ]
    ws2.append([])
    ws2.append(headers_2)
    style_header_row(ws2, 3, len(headers_2))

    for idx, r in enumerate(wf_rows, start=4):
        ws2.cell(row=idx, column=1, value=r[0])
        ws2.cell(row=idx, column=2, value=r[1])
        ws2.cell(row=idx, column=3, value=r[2])
        ws2.cell(row=idx, column=4, value=r[3])
        ws2.cell(row=idx, column=5, value=r[4])
        ws2.cell(row=idx, column=6, value=r[5])
        ws2.cell(row=idx, column=7, value=r[6])
        ws2.cell(row=idx, column=8, value=f"=SUM(C{idx}:G{idx})")
        ws2.cell(row=idx, column=9, value=f"=B{idx}+H{idx}")
        ws2.cell(row=idx, column=10, value=f"=I{idx}*12")
        ws2.cell(row=idx, column=11, value=f"=IFERROR((B{idx}+F{idx}+G{idx})/B{idx}, 1)")
        ws2.cell(row=idx, column=12, value=f"=IFERROR((B{idx}+E{idx}+F{idx}+G{idx})/B{idx}, 1)")

        for c in range(1, 13):
            cell = ws2.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if 2 <= c <= 10:
                cell.number_format = "$#,##0"
            elif c in (11, 12):
                cell.number_format = "0.0%"

    ws2.conditional_formatting.add(
        "L5:L27",
        CellIsRule(operator="greaterThanOrEqual", formula=["1"], fill=PatternFill("solid", fgColor="DCFCE7"))
    )
    auto_fit_columns(ws2, min_width=13, max_width=22)

    # =========================================================================
    # TAB 3: 24-MONTH COHORT NET DOLLAR RETENTION (NDR %) MATRIX
    # =========================================================================
    ws3 = wb.create_sheet("Cohort_Retention_Matrix")
    ws3["A1"] = "COHORT NET DOLLAR RETENTION (NDR %) HEATMAP — ALL SEGMENTS"
    ws3["A1"].font = TITLE_FONT

    cohort_meta = con.execute("""
        SELECT
            cohort_month,
            cohort_label,
            SUM(cohort_initial_logos) AS init_logos,
            SUM(cohort_initial_mrr_usd) AS init_mrr
        FROM fact_cohort_retention
        WHERE month_number = 0
        GROUP BY cohort_month, cohort_label
        ORDER BY cohort_month
    """).fetchall()

    cohort_cells = con.execute("""
        SELECT
            cohort_month,
            month_number,
            ROUND(SUM(retained_mrr_usd) / SUM(cohort_initial_mrr_usd), 4) AS ndr
        FROM fact_cohort_retention
        GROUP BY cohort_month, month_number
    """).fetchall()
    ndr_lookup = {(r[0], r[1]): r[2] for r in cohort_cells}

    headers_3 = ["Cohort", "Initial Logos", "Initial MRR ($)"] + [f"M{m}" for m in range(24)]
    ws3.append([])
    ws3.append(headers_3)
    style_header_row(ws3, 3, len(headers_3))

    for idx, meta in enumerate(cohort_meta, start=4):
        c_month, c_label, init_logos, init_mrr = meta
        ws3.cell(row=idx, column=1, value=c_label).font = BOLD_FONT
        ws3.cell(row=idx, column=2, value=init_logos).number_format = "#,##0"
        ws3.cell(row=idx, column=3, value=init_mrr).number_format = "$#,##0"

        for c in range(1, 4):
            ws3.cell(row=idx, column=c).border = THIN_BORDER
            if c > 1:
                ws3.cell(row=idx, column=c).font = BODY_FONT

        for m in range(24):
            cell = ws3.cell(row=idx, column=4 + m)
            cell.border = THIN_BORDER
            cell.font = BODY_FONT
            val = ndr_lookup.get((c_month, m))
            if val is not None:
                cell.value = val
                cell.number_format = "0.0%"

    ws3.conditional_formatting.add(
        "D4:AA27",
        ColorScaleRule(
            start_type="num", start_value=0.65, start_color="FEE2E2",
            mid_type="num", mid_value=0.95, mid_color="FEF9C3",
            end_type="num", end_value=1.15, end_color="BBF7D0",
        ),
    )
    auto_fit_columns(ws3, min_width=9, max_width=15)

    # =========================================================================
    # TAB 4: UNIT ECONOMICS & SAAS EFFICIENCY BY SEGMENT
    # =========================================================================
    ws4 = wb.create_sheet("Unit_Economics_By_Segment")
    ws4["A1"] = "MONTHLY UNIT ECONOMICS, CAC PAYBACK & DISCOUNT LEAKAGE BY SEGMENT"
    ws4["A1"].font = TITLE_FONT

    ue_rows = con.execute("""
        SELECT
            d.month_label,
            u.segment,
            u.active_logos,
            u.new_logos,
            u.churned_logos,
            u.ending_arr_usd,
            u.discount_leakage_usd,
            u.total_cac_spend_usd,
            u.new_mrr_usd,
            ROUND(u.gross_profit_mrr_usd / NULLIF(u.ending_mrr_usd, 0), 4) AS gm_pct
        FROM fact_unit_economics_monthly u
        INNER JOIN dim_date d ON u.month_date = d.month_date
        ORDER BY u.month_date, u.segment
    """).fetchall()

    headers_4 = [
        "Month",
        "Segment",
        "Active Logos",
        "New Logos",
        "Churned Logos",
        "Ending ARR ($)",
        "Discount Leakage ($)",
        "Total CAC Spend ($)",
        "CAC per Logo ($)",
        "New ARPA ($)",
        "Gross Margin %",
        "CAC Payback (Months)",
    ]
    ws4.append([])
    ws4.append(headers_4)
    style_header_row(ws4, 3, len(headers_4))

    for idx, r in enumerate(ue_rows, start=4):
        ws4.cell(row=idx, column=1, value=r[0])
        ws4.cell(row=idx, column=2, value=r[1])
        ws4.cell(row=idx, column=3, value=r[2])
        ws4.cell(row=idx, column=4, value=r[3])
        ws4.cell(row=idx, column=5, value=r[4])
        ws4.cell(row=idx, column=6, value=r[5])
        ws4.cell(row=idx, column=7, value=r[6])
        ws4.cell(row=idx, column=8, value=r[7])
        ws4.cell(row=idx, column=9, value=f"=IFERROR(H{idx}/D{idx}, 0)")
        ws4.cell(row=idx, column=10, value=f"=IFERROR({r[8]}/D{idx}, 0)")
        ws4.cell(row=idx, column=11, value=r[9])
        ws4.cell(row=idx, column=12, value=f"=IFERROR(I{idx}/(J{idx}*K{idx}), 0)")

        for c in range(1, 13):
            cell = ws4.cell(row=idx, column=c)
            cell.font = BODY_FONT
            cell.border = THIN_BORDER
            if c in (3, 4, 5):
                cell.number_format = "#,##0"
            elif c in (6, 7, 8, 9, 10):
                cell.number_format = "$#,##0"
            elif c == 11:
                cell.number_format = "0.0%"
            elif c == 12:
                cell.number_format = "0.0"

    auto_fit_columns(ws4, min_width=13, max_width=22)

    wb.save(OUT_PATH)
    con.close()
    print(f"[OK] Executive SaaS Board Pack generated: {OUT_PATH}")


if __name__ == "__main__":
    build_saas_board_pack()