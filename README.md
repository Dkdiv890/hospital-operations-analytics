# Hospital Operations Analytics & Automated MIS Reporting

An end-to-end hospital operations analytics and MIS reporting pipeline built on the public Kaggle **HDHI (Hero Dayanand Heart Institute) Hospital Admissions** dataset (April 2017 to March 2019).

## Dataset Source & Attribution

- Source: Kaggle HDHI Hospital Admissions dataset (`HDHI Admission data.csv`, `HDHI Mortality Data.csv`, `HDHI Pollution Data.csv`, `table_headings.csv`).
- Coverage: 15,757 admission records (12,244 unique MRD IDs), 359 brought-dead mortality records, and 737 daily pollution/weather records.
- Raw CSVs, processed CSVs, and the SQLite database are excluded from Git via `.gitignore` to respect dataset licensing and keep patient-level records out of public outputs.

## Technology Stack

- Python (`pandas`, `numpy`, `matplotlib`, `scipy`, `xlsxwriter`)
- SQL (SQLite)
- Excel (`hospital_mis_report.xlsx` with live formulas, Excel Tables, conditional formatting, and native charts)
- Power Query M (`dashboard/transform_admissions.pq`)
- Power BI DAX & aggregated CSV exports (`dashboard/dax_measures.dax`, `dashboard/powerbi_*.csv`)

## Analytical Objectives

- Clean and validate mixed-format admission/discharge dates, missing lab values, and stay-duration anomalies.
- Track monthly admission trends, emergency vs OPD workload, and seasonal patterns.
- Measure length of stay (LOS), valid ICU stay, outcome rates (`DISCHARGE`, `EXPIRY`, `DAMA`), and clinical condition volumes.
- Produce a reproducible SQLite analysis layer, clean charts, and a formula-driven Excel MIS report from a single entry point (`main.py`).

## Methodology

1. **Cleaning (`src/cleaning.py`)**: Standardizes column names, repairs mixed `M/D/YYYY` and `D/M/Y` admission dates using `month year`, parses discharge dates independently and validates them against recorded LOS, converts literal `'EMPTY'` and `'\\'` strings to `NaN` (never zero), flags 73 records where ICU stay exceeds total stay, tracks repeat MRD visits in the period without labeling them duplicate rows, and removes `SNO`/`MRD` identifiers before export.
2. **SQL Analysis (`sql/analysis.sql`)**: Loads `admissions`, `daily_pollution`, and `brought_dead` into SQLite and runs 14 queries covering aggregation, `CASE`, `JOIN`, subqueries, CTEs, and window functions (`LAG` and 3-month rolling average). Key SQL metrics are cross-checked against Pandas.
3. **Statistics & Charts (`src/analysis.py`)**: Computes mean, median, std dev, P25/P75/P90/P95, and Pearson correlations, and saves 6 charts to `reports/charts/`.
4. **MIS Reporting & Dashboard Package (`src/reporting.py`)**: Generates `reports/hospital_mis_report.xlsx` (6 worksheets, 180 live formulas, Excel Tables, conditional formatting, and native charts) and exports 4 aggregated, de-identified CSVs for Power BI.

## Key Findings (Actual Results)

- **Volume & Identifiers**: 15,757 admission records across 24 months covering 12,244 unique MRD IDs (6,111 records belong to MRDs observed more than once in this period).
- **Admission Type & Outcomes**: Emergency admissions accounted for 10,924 records (69.3%) with a 9.86% in-hospital expiry rate and 7.00-day average LOS; OPD accounted for 4,833 records (30.7%) with a 0.58% expiry rate and 5.09-day average LOS.
- **Length of Stay**: Mean 6.42 days, median 5.0 days, std dev 5.01 days. Excluding 73 flagged ICU anomalies (`ICU > total stay`), valid ICU stay averaged 3.78 days (median 3.0 days).
- **Seasonality**: Winter had the highest average monthly volume (769.5 admissions/month), followed by Post-Monsoon (706.8), Monsoon (597.1), and Summer (589.3).
- **Top Conditions**: CAD (10,551 records), HTN (7,656), ACS (5,763), DM (5,097), and Heart Failure (4,561).
- **Date Validation**: 0 unparsed admission dates after repair; 1 unparsed discharge date; 15,726 discharge dates matched recorded LOS within +/-1 day (3 flagged `D.O.D < D.O.A`).

## Project Charts & Notebooks

Executed Jupyter notebooks (with inline tables, statistics, and charts ready for GitHub rendering):
- `notebooks/01_data_cleaning.ipynb`
- `notebooks/02_sql_and_eda_analysis.ipynb` (all 6 charts embedded inline)
- `notebooks/03_mis_reporting_and_exports.ipynb`

Standalone PNG charts:
- `reports/charts/01_monthly_admissions_trend.png`
- `reports/charts/02_admission_type_outcomes.png`
- `reports/charts/03_los_distribution.png`
- `reports/charts/04_age_group_profile.png`
- `reports/charts/05_seasonal_patterns.png`
- `reports/charts/06_top_conditions_los.png`

## Setup & Execution

1. Place the four Kaggle HDHI CSV files in `data/raw/`.
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the complete pipeline from the repository root:
   ```bash
   python3 main.py
   ```
4. To use Power Query or Power BI manually:
   - Open Excel > Data > Get Data > From Other Sources > Blank Query, paste `dashboard/transform_admissions.pq`, and update `FilePath`.
   - Open Power BI Desktop, load the 4 aggregated CSVs in `dashboard/`, and paste the measures from `dashboard/dax_measures.dax`.

## Limitations

- The HDHI dataset is a single-specialty heart institute dataset with no `DEPARTMENT` column; breakdowns use admission type, residence, age group, season, and clinical condition flags instead.
- Native Excel Pivot Tables and native Power BI `.pbix` files are not generated programmatically on macOS without Excel/Power BI Desktop. Power Query M logic, DAX measures, and aggregated CSVs are provided instead.
- Benchmarks on the `Operational Analysis` sheet are illustrative reference values for demonstrating `VLOOKUP` and `IF` formulas.
- No clinical or diagnostic claims are made from these observational records.

## AI Assistance Disclosure

This project was developed with AI assistance for code generation, refactoring, debugging, and documentation review, with all analytical outputs verified directly against the local HDHI dataset.
