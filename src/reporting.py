from pathlib import Path
import pandas as pd
import xlsxwriter


def export_powerbi_csvs(
    base_dir: Path,
    admissions_df: pd.DataFrame,
    sql_results: dict,
    daily_summary: pd.DataFrame,
) -> list[Path]:
    """Export aggregated, de-identified CSV tables for Power BI."""
    dash_dir = base_dir / "dashboard"
    dash_dir.mkdir(parents=True, exist_ok=True)
    exported = []

    monthly = sql_results["Q2"].merge(
        sql_results["Q3"][["year_month_sort", "rolling_3m_avg"]],
        on="year_month_sort",
        how="left",
    ).merge(
        sql_results["Q14"][["year_month_sort", "brought_dead_count"]],
        on="year_month_sort",
        how="left",
    )
    monthly_path = dash_dir / "powerbi_monthly_summary.csv"
    monthly.to_csv(monthly_path, index=False)
    exported.append(monthly_path)

    # Aggregated multi-dimensional slice (no individual rows or dates).
    cat_summary = (
        admissions_df.groupby(
            ["year_month_sort", "month_year", "season", "admission_type_label", "residence_label", "age_group", "gender", "outcome"],
            dropna=False,
        )
        .agg(
            admissions=("los_days", "size"),
            total_los_days=("los_days", "sum"),
            valid_icu_days_sum=("valid_icu_stay_days", "sum"),
            valid_icu_records=("valid_icu_stay_days", "count"),
            icu_flagged_records=("icu_gt_total_flag", "sum"),
            repeat_mrd_records=("is_repeat_mrd_in_period", "sum"),
        )
        .reset_index()
    )
    cat_path = dash_dir / "powerbi_category_summary.csv"
    cat_summary.to_csv(cat_path, index=False)
    exported.append(cat_path)

    cond_path = dash_dir / "powerbi_conditions_summary.csv"
    sql_results["Q10"].to_csv(cond_path, index=False)
    exported.append(cond_path)

    # Daily aggregate counts + environmental context only (no patient attributes).
    daily_clean = daily_summary.copy()
    daily_clean["admission_date"] = pd.to_datetime(daily_clean["admission_date"]).dt.strftime("%Y-%m-%d")
    daily_path = dash_dir / "powerbi_daily_summary.csv"
    daily_clean.to_csv(daily_path, index=False)
    exported.append(daily_path)

    return exported


def build_excel_report(
    base_dir: Path,
    admissions_df: pd.DataFrame,
    analysis_bundle: dict,
    quality_summary: dict,
) -> Path:
    report_path = base_dir / "reports" / "hospital_mis_report.xlsx"
    report_path.parent.mkdir(parents=True, exist_ok=True)

    sql_results = analysis_bundle["sql_tables"]
    los_stats = analysis_bundle["los_stats"]
    icu_stats = analysis_bundle["icu_stats"]
    correlations = analysis_bundle["correlations"]

    wb = xlsxwriter.Workbook(str(report_path))

    title_fmt = wb.add_format({"bold": True, "font_size": 14, "font_color": "#1F3A5F"})
    subtitle_fmt = wb.add_format({"font_size": 9.5, "font_color": "#52606D", "italic": True})
    section_fmt = wb.add_format({"bold": True, "font_size": 10.5, "font_color": "#1F3A5F", "bottom": 1, "bottom_color": "#BCCCDC"})
    hdr_fmt = wb.add_format({"bold": True, "font_color": "white", "bg_color": "#1F3A5F", "border": 1, "align": "center", "valign": "vcenter", "text_wrap": True})
    kpi_label_fmt = wb.add_format({"font_size": 9, "font_color": "#52606D", "bg_color": "#F0F4F8", "border": 1, "border_color": "#D9E2EC", "align": "center"})
    kpi_val_int = wb.add_format({"bold": True, "font_size": 15, "font_color": "#1F3A5F", "bg_color": "#F0F4F8", "border": 1, "border_color": "#D9E2EC", "align": "center", "num_format": "#,##0"})
    kpi_val_pct = wb.add_format({"bold": True, "font_size": 15, "font_color": "#1F3A5F", "bg_color": "#F0F4F8", "border": 1, "border_color": "#D9E2EC", "align": "center", "num_format": "0.0%"})
    kpi_val_dec = wb.add_format({"bold": True, "font_size": 15, "font_color": "#1F3A5F", "bg_color": "#F0F4F8", "border": 1, "border_color": "#D9E2EC", "align": "center", "num_format": "0.00"})
    text_fmt = wb.add_format({"border": 1, "border_color": "#D9E2EC"})
    text_bold = wb.add_format({"bold": True, "border": 1, "border_color": "#D9E2EC", "bg_color": "#F0F4F8"})
    int_fmt = wb.add_format({"border": 1, "border_color": "#D9E2EC", "num_format": "#,##0"})
    int_bold = wb.add_format({"bold": True, "border": 1, "border_color": "#D9E2EC", "bg_color": "#F0F4F8", "num_format": "#,##0"})
    dec_fmt = wb.add_format({"border": 1, "border_color": "#D9E2EC", "num_format": "0.00"})
    dec_bold = wb.add_format({"bold": True, "border": 1, "border_color": "#D9E2EC", "bg_color": "#F0F4F8", "num_format": "0.00"})
    pct_fmt = wb.add_format({"border": 1, "border_color": "#D9E2EC", "num_format": "0.0%"})
    pct_bold = wb.add_format({"bold": True, "border": 1, "border_color": "#D9E2EC", "bg_color": "#F0F4F8", "num_format": "0.0%"})
    signed_pct_fmt = wb.add_format({"border": 1, "border_color": "#D9E2EC", "num_format": "+0.0%;-0.0%;0.0%"})
    note_fmt = wb.add_format({"font_size": 9, "font_color": "#334E68", "text_wrap": True, "valign": "top"})

    ws_kpi = wb.add_worksheet("KPI Overview")
    ws_monthly = wb.add_worksheet("Monthly Admissions")
    ws_ops = wb.add_worksheet("Operational Analysis")
    ws_los = wb.add_worksheet("Length of Stay")
    ws_dq = wb.add_worksheet("Data Quality")
    ws_ins = wb.add_worksheet("Management Insights")

    # Sheet 2: Monthly Admissions (source for KPI Overview formulas)
    ws_monthly.hide_gridlines(2)
    ws_monthly.write("A1", "Monthly Admissions Summary (Apr 2017 - Mar 2019)", title_fmt)
    ws_monthly.write("A2", "Admission records aggregated by standardized admission month. Formulas compute shares, MoM change, and 3-month rolling average.", subtitle_fmt)

    m_headers = [
        "Year-Month", "Month", "Total Admissions", "Emergency", "OPD",
        "Emergency %", "MoM Change %", "3-Mo Avg", "Total LOS Days",
        "Avg LOS (Days)", "Expiry", "Expiry Rate %", "DAMA", "Brought Dead",
    ]
    monthly_df = sql_results["Q2"].merge(
        sql_results["Q14"][["year_month_sort", "brought_dead_count"]],
        on="year_month_sort",
        how="left",
    )
    los_by_month = admissions_df.groupby("year_month_sort")["los_days"].sum().to_dict()
    dama_by_month = (
        admissions_df[admissions_df["outcome"] == "DAMA"]
        .groupby("year_month_sort")["los_days"]
        .size()
        .to_dict()
    )

    m_start_row = 4  # Excel row 5 (0-indexed 4)
    m_first_data = m_start_row + 1  # 0-indexed 5 -> Excel row 6
    m_last_data = m_first_data + len(monthly_df) - 1  # Excel row 29
    m_total_row = m_last_data + 1  # Excel row 30

    ws_monthly.set_row(m_start_row, 28)
    for col, h in enumerate(m_headers):
        ws_monthly.write(m_start_row, col, h, hdr_fmt)

    prev_total = None
    recent_totals = []
    for i, row in monthly_df.iterrows():
        r = m_first_data + i
        excel_r = r + 1
        ym = row["year_month_sort"]
        tot = int(row["total_admissions"])
        emg = int(row["emergency_admissions"])
        opd = int(row["opd_admissions"])
        exp_cnt = int(row["expiry_count"])
        tot_los = float(los_by_month.get(ym, 0))
        dama_cnt = int(dama_by_month.get(ym, 0))
        bd_cnt = int(row["brought_dead_count"]) if pd.notna(row["brought_dead_count"]) else 0

        recent_totals.append(tot)
        roll_val = sum(recent_totals[-3:]) / len(recent_totals[-3:])
        mom_val = (tot - prev_total) / prev_total if prev_total else 0.0

        ws_monthly.write(r, 0, ym, text_fmt)
        ws_monthly.write(r, 1, row["month_year"], text_fmt)
        ws_monthly.write_number(r, 2, tot, int_fmt)
        ws_monthly.write_number(r, 3, emg, int_fmt)
        ws_monthly.write_number(r, 4, opd, int_fmt)
        ws_monthly.write_formula(r, 5, f"=IFERROR(D{excel_r}/C{excel_r},0)", pct_fmt, emg / tot)
        if i == 0:
            ws_monthly.write(r, 6, "", text_fmt)
        else:
            ws_monthly.write_formula(r, 6, f"=IF(C{excel_r - 1}>0,(C{excel_r}-C{excel_r - 1})/C{excel_r - 1},0)", signed_pct_fmt, mom_val)
        roll_start_excel = max(m_first_data + 1, excel_r - 2)
        ws_monthly.write_formula(r, 7, f"=AVERAGE(C{roll_start_excel}:C{excel_r})", dec_fmt, round(roll_val, 2))
        ws_monthly.write_number(r, 8, tot_los, int_fmt)
        ws_monthly.write_formula(r, 9, f"=IFERROR(I{excel_r}/C{excel_r},0)", dec_fmt, round(tot_los / tot, 2))
        ws_monthly.write_number(r, 10, exp_cnt, int_fmt)
        ws_monthly.write_formula(r, 11, f"=IFERROR(K{excel_r}/C{excel_r},0)", pct_fmt, exp_cnt / tot)
        ws_monthly.write_number(r, 12, dama_cnt, int_fmt)
        ws_monthly.write_number(r, 13, bd_cnt, int_fmt)
        prev_total = tot

    t_excel = m_total_row + 1
    first_ex = m_first_data + 1
    last_ex = m_last_data + 1
    total_adm_val = int(monthly_df["total_admissions"].sum())
    total_emg_val = int(monthly_df["emergency_admissions"].sum())
    total_opd_val = int(monthly_df["opd_admissions"].sum())
    total_los_val = float(admissions_df["los_days"].sum())
    total_exp_val = int(monthly_df["expiry_count"].sum())
    total_dama_val = int((admissions_df["outcome"] == "DAMA").sum())
    total_bd_val = int(monthly_df["brought_dead_count"].fillna(0).sum())

    ws_monthly.write(m_total_row, 0, "Total / Overall", text_bold)
    ws_monthly.write(m_total_row, 1, f"{len(monthly_df)} mo", text_bold)
    ws_monthly.write_formula(m_total_row, 2, f"=SUM(C{first_ex}:C{last_ex})", int_bold, total_adm_val)
    ws_monthly.write_formula(m_total_row, 3, f"=SUM(D{first_ex}:D{last_ex})", int_bold, total_emg_val)
    ws_monthly.write_formula(m_total_row, 4, f"=SUM(E{first_ex}:E{last_ex})", int_bold, total_opd_val)
    ws_monthly.write_formula(m_total_row, 5, f"=IFERROR(D{t_excel}/C{t_excel},0)", pct_bold, total_emg_val / total_adm_val)
    ws_monthly.write(m_total_row, 6, "-", text_bold)
    ws_monthly.write_formula(m_total_row, 7, f"=AVERAGE(C{first_ex}:C{last_ex})", dec_bold, round(total_adm_val / len(monthly_df), 2))
    ws_monthly.write_formula(m_total_row, 8, f"=SUM(I{first_ex}:I{last_ex})", int_bold, total_los_val)
    ws_monthly.write_formula(m_total_row, 9, f"=IFERROR(I{t_excel}/C{t_excel},0)", dec_bold, round(total_los_val / total_adm_val, 2))
    ws_monthly.write_formula(m_total_row, 10, f"=SUM(K{first_ex}:K{last_ex})", int_bold, total_exp_val)
    ws_monthly.write_formula(m_total_row, 11, f"=IFERROR(K{t_excel}/C{t_excel},0)", pct_bold, total_exp_val / total_adm_val)
    ws_monthly.write_formula(m_total_row, 12, f"=SUM(M{first_ex}:M{last_ex})", int_bold, total_dama_val)
    ws_monthly.write_formula(m_total_row, 13, f"=SUM(N{first_ex}:N{last_ex})", int_bold, total_bd_val)

    ws_monthly.add_table(
        m_start_row, 0, m_last_data, len(m_headers) - 1,
        {"name": "tbl_monthly", "style": "Table Style Light 9", "header_row": True, "columns": [{"header": h} for h in m_headers]},
    )

    ws_monthly.conditional_format(m_first_data, 2, m_last_data, 2, {"type": "data_bar", "bar_color": "#2E86AB"})
    ws_monthly.conditional_format(m_first_data + 1, 6, m_last_data, 6, {
        "type": "3_color_scale",
        "min_color": "#E6F4EA", "mid_color": "#FFFFFF", "max_color": "#FADBD8",
    })
    ws_monthly.conditional_format(m_first_data, 11, m_last_data, 11, {
        "type": "2_color_scale", "min_color": "#FFFFFF", "max_color": "#F5B7B1",
    })

    # Native Excel Line Chart
    m_chart = wb.add_chart({"type": "line"})
    m_chart.add_series({
        "name": "Total Admissions",
        "categories": ["Monthly Admissions", m_first_data, 1, m_last_data, 1],
        "values": ["Monthly Admissions", m_first_data, 2, m_last_data, 2],
        "line": {"color": "#1F3A5F", "width": 2.25},
        "marker": {"type": "circle", "size": 4},
    })
    m_chart.add_series({
        "name": "Emergency",
        "categories": ["Monthly Admissions", m_first_data, 1, m_last_data, 1],
        "values": ["Monthly Admissions", m_first_data, 3, m_last_data, 3],
        "line": {"color": "#2E86AB", "width": 1.75},
    })
    m_chart.add_series({
        "name": "OPD",
        "categories": ["Monthly Admissions", m_first_data, 1, m_last_data, 1],
        "values": ["Monthly Admissions", m_first_data, 4, m_last_data, 4],
        "line": {"color": "#9AA5B1", "width": 1.75},
    })
    m_chart.set_title({"name": "Monthly Admissions Trend"})
    m_chart.set_y_axis({"name": "Admission Records"})
    m_chart.set_legend({"position": "bottom"})
    m_chart.set_size({"width": 760, "height": 300})
    ws_monthly.insert_chart(m_total_row + 2, 0, m_chart)

    ws_monthly.set_column(0, 1, 12)
    ws_monthly.set_column(2, 13, 13)

    # Sheet 3: Operational Analysis (SUMIFS, COUNTIFS, AVERAGEIFS, VLOOKUP)
    ws_ops.hide_gridlines(2)
    ws_ops.write("A1", "Operational Analysis (Aggregated Slices)", title_fmt)
    ws_ops.write("A2", "All summary tables below pull from the aggregated slice table (rows 5-24) using SUMIFS, COUNTIFS, AVERAGEIFS, IFERROR, and VLOOKUP.", subtitle_fmt)

    # Underlying aggregated slice table: Admission Type x Residence x Season (16 rows)
    ops_slice = (
        admissions_df.groupby(["admission_type_label", "residence_label", "season"], as_index=False)
        .agg(
            admissions=("los_days", "size"),
            total_los=("los_days", "sum"),
            avg_los=("los_days", "mean"),
            expiry=("outcome", lambda s: (s == "EXPIRY").sum()),
            dama=("outcome", lambda s: (s == "DAMA").sum()),
            discharged=("outcome", lambda s: (s == "DISCHARGE").sum()),
        )
    )
    os_headers = ["Admission Type", "Residence", "Season", "Admissions", "Total LOS Days", "Avg LOS", "Discharged", "Expiry", "DAMA"]
    os_hdr_row = 4
    os_first = os_hdr_row + 1
    os_last = os_first + len(ops_slice) - 1
    for col, h in enumerate(os_headers):
        ws_ops.write(os_hdr_row, col, h, hdr_fmt)
    for i, row in ops_slice.iterrows():
        r = os_first + i
        ws_ops.write(r, 0, row["admission_type_label"], text_fmt)
        ws_ops.write(r, 1, row["residence_label"], text_fmt)
        ws_ops.write(r, 2, row["season"], text_fmt)
        ws_ops.write_number(r, 3, int(row["admissions"]), int_fmt)
        ws_ops.write_number(r, 4, float(row["total_los"]), int_fmt)
        ws_ops.write_formula(r, 5, f"=IFERROR(E{r+1}/D{r+1},0)", dec_fmt, round(float(row["avg_los"]), 2))
        ws_ops.write_number(r, 6, int(row["discharged"]), int_fmt)
        ws_ops.write_number(r, 7, int(row["expiry"]), int_fmt)
        ws_ops.write_number(r, 8, int(row["dama"]), int_fmt)
    ws_ops.add_table(
        os_hdr_row, 0, os_last, len(os_headers) - 1,
        {"name": "tbl_ops_slice", "style": "Table Style Light 9", "columns": [{"header": h} for h in os_headers]},
    )

    # Benchmark lookup table (for VLOOKUP demonstration) placed at columns K:M
    ws_ops.write("K4", "Admission Type", hdr_fmt)
    ws_ops.write("L4", "Target Avg LOS (Ref)", hdr_fmt)
    ws_ops.write("M4", "Note", hdr_fmt)
    ws_ops.write("K5", "Emergency", text_fmt)
    ws_ops.write_number("L5", 7.0, dec_fmt)
    ws_ops.write("M5", "Illustrative ref", text_fmt)
    ws_ops.write("K6", "OPD", text_fmt)
    ws_ops.write_number("L6", 5.0, dec_fmt)
    ws_ops.write("M6", "Illustrative ref", text_fmt)

    # Summary 1: By Admission Type (uses SUMIFS, COUNTIFS, AVERAGEIFS, VLOOKUP, IF)
    s1_title = os_last + 2
    ws_ops.write(s1_title, 0, "Summary by Admission Type (Formula-Driven)", section_fmt)
    s1_hdr = s1_title + 1
    s1_cols = ["Admission Type", "Slice Rows (COUNTIFS)", "Admissions (SUMIFS)", "Share %", "Avg LOS (SUMIFS/SUMIFS)", "Mean Slice LOS (AVERAGEIFS)", "Ref LOS (VLOOKUP)", "Status (IF)", "Expiry %"]
    for col, h in enumerate(s1_cols):
        ws_ops.write(s1_hdr, col, h, hdr_fmt)

    f_ex, l_ex = os_first + 1, os_last + 1
    for i, adm_type in enumerate(["Emergency", "OPD"]):
        r = s1_hdr + 1 + i
        er = r + 1
        sub = ops_slice[ops_slice["admission_type_label"] == adm_type]
        cnt_slices = len(sub)
        adm_sum = int(sub["admissions"].sum())
        los_sum = float(sub["total_los"].sum())
        exp_sum = int(sub["expiry"].sum())
        mean_slice_los = float(sub["avg_los"].mean())
        ref_los = 7.0 if adm_type == "Emergency" else 5.0
        status = "Within Ref" if (los_sum / adm_sum) <= ref_los else "Above Ref"

        ws_ops.write(r, 0, adm_type, text_fmt)
        ws_ops.write_formula(r, 1, f"=COUNTIFS($A${f_ex}:$A${l_ex},A{er})", int_fmt, cnt_slices)
        ws_ops.write_formula(r, 2, f"=SUMIFS($D${f_ex}:$D${l_ex},$A${f_ex}:$A${l_ex},A{er})", int_fmt, adm_sum)
        ws_ops.write_formula(r, 3, f"=IFERROR(C{er}/SUM($D${f_ex}:$D${l_ex}),0)", pct_fmt, adm_sum / total_adm_val)
        ws_ops.write_formula(r, 4, f"=IFERROR(SUMIFS($E${f_ex}:$E${l_ex},$A${f_ex}:$A${l_ex},A{er})/C{er},0)", dec_fmt, round(los_sum / adm_sum, 2))
        ws_ops.write_formula(r, 5, f"=AVERAGEIFS($F${f_ex}:$F${l_ex},$A${f_ex}:$A${l_ex},A{er})", dec_fmt, round(mean_slice_los, 2))
        ws_ops.write_formula(r, 6, f"=VLOOKUP(A{er},$K$5:$L$6,2,FALSE)", dec_fmt, ref_los)
        ws_ops.write_formula(r, 7, f'=IF(E{er}<=G{er},"Within Ref","Above Ref")', text_fmt, status)
        ws_ops.write_formula(r, 8, f"=IFERROR(SUMIFS($H${f_ex}:$H${l_ex},$A${f_ex}:$A${l_ex},A{er})/C{er},0)", pct_fmt, exp_sum / adm_sum)

    # Summary 2: Age Group Profile (from SQL Q6)
    s2_title = s1_hdr + 4
    ws_ops.write(s2_title, 0, "Admissions by Age Group", section_fmt)
    s2_hdr = s2_title + 1
    q6 = sql_results["Q6"]
    s2_cols = ["Age Group", "Admissions", "Share %", "Avg LOS (Days)", "ICU Admission %", "Expiry Rate %"]
    for col, h in enumerate(s2_cols):
        ws_ops.write(s2_hdr, col, h, hdr_fmt)
    for i, row in q6.iterrows():
        r = s2_hdr + 1 + i
        ws_ops.write(r, 0, row["age_group"], text_fmt)
        ws_ops.write_number(r, 1, int(row["admissions"]), int_fmt)
        ws_ops.write_formula(r, 2, f"=IFERROR(B{r+1}/SUM($B${s2_hdr+2}:$B${s2_hdr+1+len(q6)}),0)", pct_fmt, float(row["share_pct"]) / 100.0)
        ws_ops.write_number(r, 3, float(row["avg_los_days"]), dec_fmt)
        ws_ops.write_number(r, 4, float(row["icu_admission_pct"]) / 100.0, pct_fmt)
        ws_ops.write_number(r, 5, float(row["expiry_rate_pct"]) / 100.0, pct_fmt)

    # Summary 3: Top 10 Conditions (from SQL Q10)
    s3_title = s2_hdr + len(q6) + 2
    ws_ops.write(s3_title, 0, "Top 10 Recorded Clinical Conditions", section_fmt)
    s3_hdr = s3_title + 1
    q10 = sql_results["Q10"]
    s3_cols = ["Condition", "Case Count", "Prevalence %", "Avg LOS (Days)", "Expiry Rate %"]
    for col, h in enumerate(s3_cols):
        ws_ops.write(s3_hdr, col, h, hdr_fmt)
    for i, row in q10.iterrows():
        r = s3_hdr + 1 + i
        ws_ops.write(r, 0, row["condition_name"], text_fmt)
        ws_ops.write_number(r, 1, int(row["case_count"]), int_fmt)
        ws_ops.write_number(r, 2, float(row["prevalence_pct"]) / 100.0, pct_fmt)
        ws_ops.write_number(r, 3, float(row["avg_los_days"]), dec_fmt)
        ws_ops.write_number(r, 4, float(row["expiry_rate_pct"]) / 100.0, pct_fmt)

    ws_ops.conditional_format(s3_hdr + 1, 4, s3_hdr + len(q10), 4, {
        "type": "2_color_scale", "min_color": "#FFFFFF", "max_color": "#F5B7B1",
    })

    # Native Excel Bar Chart for Top 10 Conditions
    c_chart = wb.add_chart({"type": "bar"})
    c_chart.add_series({
        "name": "Case Count",
        "categories": ["Operational Analysis", s3_hdr + 1, 0, s3_hdr + len(q10), 0],
        "values": ["Operational Analysis", s3_hdr + 1, 1, s3_hdr + len(q10), 1],
        "fill": {"color": "#2E86AB"},
    })
    c_chart.set_title({"name": "Top 10 Recorded Conditions"})
    c_chart.set_x_axis({"name": "Admission Records"})
    c_chart.set_legend({"none": True})
    c_chart.set_size({"width": 520, "height": 300})
    ws_ops.insert_chart(s3_hdr, 6, c_chart)

    ws_ops.set_column(0, 0, 18)
    ws_ops.set_column(1, 8, 15)
    ws_ops.set_column(9, 9, 3)
    ws_ops.set_column(10, 12, 18)

    # Sheet 4: Length of Stay
    ws_los.hide_gridlines(2)
    ws_los.write("A1", "Length of Stay & ICU Stay Analysis", title_fmt)
    ws_los.write("A2", f"ICU duration statistics exclude {icu_stats['excluded_flagged']} flagged records where ICU stay > total stay.", subtitle_fmt)

    ws_los.write("A4", "Summary Statistics", section_fmt)
    stat_hdr = ["Metric", "Total Stay (Days)", "Valid ICU Stay (Days)"]
    for col, h in enumerate(stat_hdr):
        ws_los.write(4, col, h, hdr_fmt)
    stat_rows = [
        ("Valid Record Count", los_stats["count"], icu_stats["count"], int_fmt),
        ("Mean", los_stats["mean"], icu_stats["mean"], dec_fmt),
        ("Median", los_stats["median"], icu_stats["median"], dec_fmt),
        ("Std Deviation", los_stats["std"], icu_stats["std"], dec_fmt),
        ("Minimum", los_stats["min"], icu_stats["min"], int_fmt),
        ("25th Percentile (P25)", los_stats["p25"], icu_stats["p25"], dec_fmt),
        ("75th Percentile (P75)", los_stats["p75"], icu_stats["p75"], dec_fmt),
        ("90th Percentile (P90)", los_stats["p90"], icu_stats["p90"], dec_fmt),
        ("95th Percentile (P95)", los_stats["p95"], icu_stats["p95"], dec_fmt),
        ("Maximum", los_stats["max"], icu_stats["max"], int_fmt),
    ]
    for i, (label, v1, v2, f_style) in enumerate(stat_rows):
        r = 5 + i
        ws_los.write(r, 0, label, text_fmt)
        ws_los.write_number(r, 1, v1, f_style)
        ws_los.write_number(r, 2, v2, f_style)

    # LOS Bucket Distribution
    ws_los.write("A17", "Distribution by LOS Bucket", section_fmt)
    q8 = sql_results["Q8"]
    b_cols = ["LOS Bucket", "Admissions", "Share %", "Discharged", "Expiry", "DAMA"]
    for col, h in enumerate(b_cols):
        ws_los.write(17, col, h, hdr_fmt)
    for i, row in q8.iterrows():
        r = 18 + i
        ws_los.write(r, 0, row["los_bucket"], text_fmt)
        ws_los.write_number(r, 1, int(row["admissions"]), int_fmt)
        ws_los.write_formula(r, 2, f"=IFERROR(B{r+1}/SUM($B$19:$B$22),0)", pct_fmt, float(row["share_pct"]) / 100.0)
        ws_los.write_number(r, 3, int(row["discharged"]), int_fmt)
        ws_los.write_number(r, 4, int(row["expiry"]), int_fmt)
        ws_los.write_number(r, 5, int(row["dama"]), int_fmt)

    # Correlation summary
    ws_los.write("A25", "Selected Pearson Correlations", section_fmt)
    for col, h in enumerate(["Pair", "Pearson r", "p-value", "n"]):
        ws_los.write(25, col, h, hdr_fmt)
    for i, (pair_name, vals) in enumerate(correlations.items()):
        r = 26 + i
        ws_los.write(r, 0, pair_name, text_fmt)
        ws_los.write_number(r, 1, vals["pearson_r"], dec_fmt)
        ws_los.write_number(r, 2, vals["p_value"], wb.add_format({"border": 1, "border_color": "#D9E2EC", "num_format": "0.0000"}))
        ws_los.write_number(r, 3, vals["n"], int_fmt)

    # Native Excel Column Chart for LOS Buckets
    b_chart = wb.add_chart({"type": "column"})
    b_chart.add_series({
        "name": "Admissions",
        "categories": ["Length of Stay", 18, 0, 21, 0],
        "values": ["Length of Stay", 18, 1, 21, 1],
        "fill": {"color": "#1F3A5F"},
    })
    b_chart.set_title({"name": "Admissions by Length of Stay Bucket"})
    b_chart.set_y_axis({"name": "Admission Records"})
    b_chart.set_legend({"none": True})
    b_chart.set_size({"width": 460, "height": 270})
    ws_los.insert_chart(4, 4, b_chart)

    ws_los.set_column(0, 0, 26)
    ws_los.set_column(1, 5, 18)

    # Sheet 5: Data Quality
    ws_dq.hide_gridlines(2)
    ws_dq.write("A1", "Data Quality & Integrity Summary", title_fmt)
    ws_dq.write("A2", "Missing or invalid clinical values are preserved as unknown (NaN/NULL) rather than replaced with zero.", subtitle_fmt)

    dq_rows = [
        ("Admissions raw rows", quality_summary["admissions_raw_rows"], "Original CSV preserved unchanged"),
        ("Admissions clean rows", quality_summary["admissions_clean_rows"], "Exact duplicates removed: 0"),
        ("Unique MRD values observed", quality_summary["unique_mrd_count"], "Distinct admission/patient IDs in Apr 2017 - Mar 2019"),
        ("Records with repeat MRD in period", quality_summary["repeat_mrd_rows"], f"{quality_summary['repeat_mrd_unique_count']} MRD IDs appear >1 time (not duplicate rows)"),
        ("D.O.A dates repaired (D/M/Y)", quality_summary["doa_dmy_repaired"], "Matched against recorded month year column"),
        ("D.O.A unparsed after cleaning", quality_summary["doa_unparsed"], "Should be 0"),
        ("D.O.D unparsed after cleaning", quality_summary["dod_unparsed"], "Parsed independently (not forced into admission month)"),
        ("D.O.D before D.O.A flagged", quality_summary["dod_before_doa"], "Validation check"),
        ("D.O.D matches recorded LOS (+/-1 day)", quality_summary["dod_matches_los"], "Out of 15,757 admission records"),
        ("ICU stay > total stay flagged", quality_summary["icu_gt_total_flagged"], "Original values retained; excluded from valid ICU stats"),
        ("CHEST INFECTION invalid values ('\\')", quality_summary["invalid_binary_counts"].get("chest_infection", 0), "Converted to unknown (NaN)"),
        ("Mortality raw rows (brought dead)", quality_summary["mortality_raw_rows"], "Separate CSV table"),
        ("Mortality invalid residence values", quality_summary["mortality_invalid_residence"], "Mapped to 'Unknown'"),
        ("Mortality MRD overlap with admissions", quality_summary["mortality_mrd_overlap_with_admissions"], "Computed before dropping identifiers"),
        ("Pollution raw rows (daily)", quality_summary["pollution_raw_rows"], "2017-03-25 to 2019-03-31"),
        ("Pollution missing humidity", quality_summary["pollution_missing_humidity"], "Preserved as unknown (NaN)"),
        ("Admissions without AQI join", quality_summary["admissions_missing_aqi_join"], "Left join on standardized admission_date"),
        ("Identifiers excluded from outputs", 4, "SNO, MRD No., MRD, S.NO removed"),
    ]
    for col, h in enumerate(["Check / Metric", "Count", "Notes"]):
        ws_dq.write(3, col, h, hdr_fmt)
    for i, (metric, val, note) in enumerate(dq_rows):
        r = 4 + i
        ws_dq.write(r, 0, metric, text_fmt)
        ws_dq.write_number(r, 1, int(val), int_fmt)
        ws_dq.write(r, 2, note, text_fmt)

    # Lab missingness sub-table
    lab_start = 4 + len(dq_rows) + 2
    ws_dq.write(lab_start - 1, 0, "Lab Column Missingness & 'EMPTY' String Replacements", section_fmt)
    for col, h in enumerate(["Lab Column", "Nulls Before", "'EMPTY' Replaced", "Nulls After (Unknown)"]):
        ws_dq.write(lab_start, col, h, hdr_fmt)
    for i, lab in enumerate(quality_summary["nulls_before_labs"].keys()):
        r = lab_start + 1 + i
        ws_dq.write(r, 0, lab.upper(), text_fmt)
        ws_dq.write_number(r, 1, quality_summary["nulls_before_labs"][lab], int_fmt)
        ws_dq.write_number(r, 2, quality_summary["empty_string_replacements"][lab], int_fmt)
        ws_dq.write_number(r, 3, quality_summary["nulls_after_labs"][lab], int_fmt)

    ws_dq.set_column(0, 0, 38)
    ws_dq.set_column(1, 1, 14)
    ws_dq.set_column(2, 2, 48)
    ws_dq.set_column(3, 3, 22)

    # Sheet 1: KPI Overview (live formulas referencing Monthly Admissions & Length of Stay)
    ws_kpi.hide_gridlines(2)
    ws_kpi.write("A1", "Hospital Operations Analytics - MIS Report", title_fmt)
    ws_kpi.write("A2", "Dataset: HDHI Admissions (Apr 2017 - Mar 2019) | De-identified aggregated reporting workbook", subtitle_fmt)

    kpi_cards = [
        (0, 4, "Total Admissions", f"='Monthly Admissions'!C{t_excel}", kpi_val_int, total_adm_val),
        (2, 4, "Emergency Admissions", f"='Monthly Admissions'!D{t_excel}", kpi_val_int, total_emg_val),
        (4, 4, "Emergency Share", f"='Monthly Admissions'!F{t_excel}", kpi_val_pct, total_emg_val / total_adm_val),
        (0, 7, "Average LOS (Days)", f"='Monthly Admissions'!J{t_excel}", kpi_val_dec, round(total_los_val / total_adm_val, 2)),
        (2, 7, "Median LOS (Days)", "='Length of Stay'!B7", kpi_val_dec, los_stats["median"]),
        (4, 7, "Expiry Rate", f"='Monthly Admissions'!L{t_excel}", kpi_val_pct, total_exp_val / total_adm_val),
        (0, 10, "Valid Avg ICU Stay (Days)", "='Length of Stay'!C6", kpi_val_dec, icu_stats["mean"]),
        (2, 10, "DAMA Records", f"='Monthly Admissions'!M{t_excel}", kpi_val_int, total_dama_val),
        (4, 10, "Brought-Dead Records", f"='Monthly Admissions'!N{t_excel}", kpi_val_int, total_bd_val),
    ]
    for col, row, label, formula, fmt, val in kpi_cards:
        ws_kpi.merge_range(row, col, row, col + 1, label, kpi_label_fmt)
        ws_kpi.merge_range(row + 1, col, row + 1, col + 1, val, fmt)
        ws_kpi.write_formula(row + 1, col, formula, fmt, val)

    ws_kpi.write("A14", "Scope & Method Notes", section_fmt)
    notes = [
        "1. This workbook covers 24 complete months (Apr 2017 - Mar 2019) of cardiology admissions from the Kaggle HDHI dataset.",
        "2. There is no DEPARTMENT column in the source data; analysis uses Admission Type (Emergency/OPD), Residence, Age Group, Season, and clinical condition flags.",
        "3. Native Excel Pivot Tables and Power BI .pbix files cannot be created via xlsxwriter on macOS; Power Query M and DAX files are provided separately in dashboard/.",
    ]
    for idx, text in enumerate(notes):
        ws_kpi.merge_range(15 + idx, 0, 15 + idx, 5, text, note_fmt)

    # Overview chart embedded on KPI tab
    ov_chart = wb.add_chart({"type": "column"})
    ov_chart.add_series({
        "name": "Total Admissions",
        "categories": ["Monthly Admissions", m_first_data, 1, m_last_data, 1],
        "values": ["Monthly Admissions", m_first_data, 2, m_last_data, 2],
        "fill": {"color": "#1F3A5F"},
    })
    ov_chart.set_title({"name": "Monthly Admission Volume"})
    ov_chart.set_legend({"none": True})
    ov_chart.set_size({"width": 660, "height": 260})
    ws_kpi.insert_chart("A19", ov_chart)

    for col in range(6):
        ws_kpi.set_column(col, col, 16)

    # Sheet 6: Management Insights
    ws_ins.hide_gridlines(2)
    ws_ins.write("A1", "Management Insights & Operational Considerations", title_fmt)
    ws_ins.write("A2", "Observations strictly grounded in the cleaned HDHI dataset (no fabricated forecasts or clinical claims).", subtitle_fmt)

    q4 = sql_results["Q4"]
    emg_row = q4[q4["admission_type_label"] == "Emergency"].iloc[0]
    opd_row = q4[q4["admission_type_label"] == "OPD"].iloc[0]
    peak_month = monthly_df.loc[monthly_df["total_admissions"].idxmax()]
    low_month = monthly_df.loc[monthly_df["total_admissions"].idxmin()]
    q7 = sql_results["Q7"].sort_values("avg_monthly_admissions", ascending=False).iloc[0]

    insights = [
        ("Emergency Workload Dominance", f"Emergency admissions account for {int(emg_row['admissions']):,} of {total_adm_val:,} records ({100*total_emg_val/total_adm_val:.1f}%), with a higher expiry rate ({emg_row['expiry_rate_pct']:.2f}%) than OPD admissions ({opd_row['expiry_rate_pct']:.2f}%)."),
        ("Peak vs Lowest Volume Months", f"Highest monthly volume occurred in {peak_month['month_year']} ({int(peak_month['total_admissions'])} admissions); lowest occurred in {low_month['month_year']} ({int(low_month['total_admissions'])} admissions)."),
        ("Seasonal Demand Pattern", f"{q7['season']} recorded the highest average monthly volume ({q7['avg_monthly_admissions']:.1f} admissions/month), indicating higher staffing and bed readiness needs during colder months."),
        ("Length of Stay Skew", f"Average LOS is {los_stats['mean']:.2f} days while the median is {los_stats['median']:.1f} days (P95: {los_stats['p95']:.1f} days, max: {los_stats['max']} days). A small tail of extended stays raises overall bed-day demand."),
        ("ICU Data Integrity", f"{icu_stats['excluded_flagged']} records had recorded ICU duration exceeding total stay duration. These were flagged and excluded from valid ICU stay averages ({icu_stats['mean']:.2f} days). Front-desk/EHR validation rules can prevent this error at entry."),
        ("Repeat MRD Records", f"{quality_summary['repeat_mrd_rows']:,} admission records share an MRD ID with at least one other record in Apr 2017 - Mar 2019 ({quality_summary['repeat_mrd_unique_count']:,} unique MRDs). These reflect repeat observed visits, not duplicate rows."),
        ("Date Formatting Hygiene", f"{quality_summary['doa_dmy_repaired']:,} admission dates used D/M/Y formatting mixed with M/D/Y entries. Enforcing ISO YYYY-MM-DD entry eliminates ambiguity."),
    ]

    for col, h in enumerate(["Theme", "Data-Backed Observation"]):
        ws_ins.write(3, col, h, hdr_fmt)
    for i, (theme, obs) in enumerate(insights):
        r = 4 + i
        ws_ins.write(r, 0, theme, text_bold)
        ws_ins.write(r, 1, obs, note_fmt)
        ws_ins.set_row(r, 34)

    ws_ins.set_column(0, 0, 28)
    ws_ins.set_column(1, 1, 90)

    wb.close()
    return report_path
