from pathlib import Path
import sys

from src.cleaning import clean_all
from src.analysis import (
    build_sqlite_db,
    run_and_verify_sql,
    compute_statistics,
    generate_charts,
)
from src.reporting import build_excel_report, export_powerbi_csvs


def main() -> int:
    base_dir = Path(__file__).resolve().parent
    sql_path = base_dir / "sql" / "analysis.sql"

    try:
        admissions_df, pollution_df, mortality_df, quality_summary = clean_all(base_dir)
        db_path = build_sqlite_db(base_dir, admissions_df, pollution_df, mortality_df)
        sql_bundle = run_and_verify_sql(db_path, sql_path, admissions_df)
        if sql_bundle["sql_mismatches"]:
            print(f"ERROR: SQL/Pandas mismatch: {sql_bundle['sql_mismatches']}", file=sys.stderr)
            return 1

        stats_bundle = compute_statistics(admissions_df, sql_bundle["sql_results"])
        charts = generate_charts(base_dir, admissions_df, sql_bundle["sql_results"])
        report_path = build_excel_report(base_dir, admissions_df, stats_bundle, quality_summary)
        dash_files = export_powerbi_csvs(
            base_dir, admissions_df, sql_bundle["sql_results"], stats_bundle["daily_summary"]
        )

        print(f"Cleaned rows: {len(admissions_df)} | Unique MRDs: {quality_summary['unique_mrd_count']}")
        print(f"D.O.A unparsed: {quality_summary['doa_unparsed']} | D.O.D unparsed: {quality_summary['dod_unparsed']} | ICU flagged: {quality_summary['icu_gt_total_flagged']}")
        print(f"SQL queries verified: {sql_bundle['queries_executed']} (0 mismatches)")
        print(f"LOS mean/median/std: {stats_bundle['los_stats']['mean']} / {stats_bundle['los_stats']['median']} / {stats_bundle['los_stats']['std']} days")
        print(f"Valid ICU mean/median: {stats_bundle['icu_stats']['mean']} / {stats_bundle['icu_stats']['median']} days")
        print(f"Generated: {len(charts)} charts, {report_path.name}, {len(dash_files)} Power BI CSVs")
        return 0
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
