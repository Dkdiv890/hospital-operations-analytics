from pathlib import Path
import re
import numpy as np
import pandas as pd


RAW_ADMISSIONS = "HDHI Admission data.csv"
RAW_MORTALITY = "HDHI Mortality Data.csv"
RAW_POLLUTION = "HDHI Pollution Data.csv"

LAB_COLUMNS = [
    "hb", "tlc", "platelets", "glucose", "urea", "creatinine", "bnp", "ef"
]

BINARY_CONDITION_COLUMNS = [
    "smoking", "alcohol", "dm", "htn", "cad", "prior_cmp", "ckd",
    "raised_cardiac_enzymes", "severe_anaemia", "anaemia", "stable_angina",
    "acs", "stemi", "atypical_chest_pain", "heart_failure", "hfref", "hfnef",
    "valvular", "chb", "sss", "aki", "cva_infract", "cva_bleed", "af", "vt",
    "psvt", "congenital", "uti", "neuro_cardiogenic_syncope", "orthostatic",
    "infective_endocarditis", "dvt", "cardiogenic_shock", "shock",
    "pulmonary_embolism", "chest_infection",
]

CHRONIC_COMORBIDITIES = ["dm", "htn", "cad", "ckd", "prior_cmp"]


def _to_snake_case(name: str) -> str:
    cleaned = name.strip().lstrip("\ufeff")
    cleaned = cleaned.replace(".", "").replace("-", "_").replace("/", "_")
    cleaned = re.sub(r"\s+", "_", cleaned)
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned.lower().strip("_")


def _parse_date_candidate(text: str, fmt: str):
    if pd.isna(text):
        return pd.NaT
    raw = str(text).strip()
    try:
        return pd.to_datetime(raw, format=fmt)
    except (ValueError, TypeError):
        return pd.NaT


def _parse_admission_date(raw_date, month_year_ts):
    mdy = _parse_date_candidate(raw_date, "%m/%d/%Y")
    dmy = _parse_date_candidate(raw_date, "%d/%m/%Y")

    if pd.notna(month_year_ts):
        target_y, target_m = month_year_ts.year, month_year_ts.month
        if pd.notna(mdy) and mdy.year == target_y and mdy.month == target_m:
            return mdy, "mdy_matched"
        if pd.notna(dmy) and dmy.year == target_y and dmy.month == target_m:
            return dmy, "dmy_matched"

    if pd.notna(mdy) and pd.isna(dmy):
        return mdy, "mdy_only"
    if pd.notna(dmy) and pd.isna(mdy):
        return dmy, "dmy_only"
    if pd.notna(mdy):
        return mdy, "ambiguous_fallback"
    return pd.NaT, "unparsed"


def _parse_discharge_date(raw_date, doa, duration_of_stay):
    """Parse discharge date independently without forcing into admission month."""
    mdy = _parse_date_candidate(raw_date, "%m/%d/%Y")
    dmy = _parse_date_candidate(raw_date, "%d/%m/%Y")

    if pd.notna(mdy) and pd.isna(dmy):
        return mdy, "mdy_only"
    if pd.notna(dmy) and pd.isna(mdy):
        return dmy, "dmy_only"
    if pd.isna(mdy) and pd.isna(dmy):
        return pd.NaT, "unparsed"

    # Both formats are valid calendar dates (ambiguous, e.g., 4/3/2017).
    if pd.notna(doa) and pd.notna(duration_of_stay):
        expected_dod = doa + pd.Timedelta(days=max(int(duration_of_stay) - 1, 0))
        candidates = [(mdy, "ambiguous_mdy"), (dmy, "ambiguous_dmy")]
        valid_after_doa = [(dt, tag) for dt, tag in candidates if dt >= doa]
        pool = valid_after_doa if valid_after_doa else candidates
        best_dt, best_tag = min(pool, key=lambda item: abs((item[0] - expected_dod).days))
        return best_dt, best_tag

    return mdy, "ambiguous_fallback"


def _get_season(month: int) -> str:
    if month in (12, 1, 2):
        return "Winter"
    if month in (3, 4, 5):
        return "Summer"
    if month in (6, 7, 8, 9):
        return "Monsoon"
    return "Post-Monsoon"


def _get_age_group(age: float) -> str:
    if pd.isna(age):
        return "Unknown"
    if age < 30:
        return "<30"
    if age < 45:
        return "30-44"
    if age < 60:
        return "45-59"
    if age < 75:
        return "60-74"
    return "75+"


def _get_los_bucket(days: float) -> str:
    if pd.isna(days):
        return "Unknown"
    if days <= 2:
        return "1-2 days"
    if days <= 5:
        return "3-5 days"
    if days <= 10:
        return "6-10 days"
    return "11+ days"


def clean_pollution(raw_dir: Path) -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(raw_dir / RAW_POLLUTION, low_memory=False)
    df.columns = [_to_snake_case(c) for c in df.columns]
    raw_rows = len(df)
    exact_dups = int(df.duplicated().sum())
    df = df.drop_duplicates().copy()

    df["date"] = pd.to_datetime(df["date"].astype(str).str.strip(), format="%m/%d/%Y", errors="coerce")
    numeric_cols = [c for c in df.columns if c not in ("date", "prominent_pollutent")]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    if "prominent_pollutent" in df.columns:
        df = df.rename(columns={"prominent_pollutent": "prominent_pollutant"})
        df["prominent_pollutant"] = df["prominent_pollutant"].astype(str).str.strip()

    missing_humidity = int(df["humidity"].isna().sum())
    quality = {
        "pollution_raw_rows": raw_rows,
        "pollution_exact_duplicates": exact_dups,
        "pollution_unparsed_dates": int(df["date"].isna().sum()),
        "pollution_missing_humidity": missing_humidity,
    }
    return df, quality


def clean_mortality(raw_dir: Path, admission_mrds: set) -> tuple[pd.DataFrame, dict]:
    df = pd.read_csv(raw_dir / RAW_MORTALITY, low_memory=False)
    df.columns = [_to_snake_case(c) for c in df.columns]
    raw_rows = len(df)
    exact_dups = int(df.duplicated().sum())
    df = df.drop_duplicates().copy()

    mrd_series = df["mrd"].astype(str).str.strip()
    mrd_overlap = len(set(mrd_series) & admission_mrds)

    df["date_of_brought_dead"] = pd.to_datetime(
        df["date_of_brought_dead"].astype(str).str.strip(),
        format="%m/%d/%Y",
        errors="coerce",
    )
    df["age"] = pd.to_numeric(df["age"], errors="coerce")
    df["gender"] = df["gender"].astype(str).str.strip().str.upper().map({"M": "M", "F": "F"}).fillna("Unknown")

    raw_residence = df["rural_urban"].astype(str).str.strip().str.upper()
    invalid_res_count = int((~raw_residence.isin(["R", "U"])).sum())
    df["residence_label"] = raw_residence.map({"U": "Urban", "R": "Rural"}).fillna("Unknown")
    df["month_year"] = df["date_of_brought_dead"].dt.strftime("%b-%y")
    df["year_month_sort"] = df["date_of_brought_dead"].dt.strftime("%Y-%m")

    # Exclude raw admission/serial identifiers from processed outputs.
    df = df.drop(columns=["sno", "mrd", "rural_urban"], errors="ignore")

    quality = {
        "mortality_raw_rows": raw_rows,
        "mortality_exact_duplicates": exact_dups,
        "mortality_invalid_residence": invalid_res_count,
        "mortality_mrd_overlap_with_admissions": mrd_overlap,
        "mortality_unparsed_dates": int(df["date_of_brought_dead"].isna().sum()),
    }
    return df, quality


def clean_all(base_dir: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    raw_dir = base_dir / "data" / "raw"
    processed_dir = base_dir / "data" / "processed"
    processed_dir.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(raw_dir / RAW_ADMISSIONS, low_memory=False)
    df.columns = [_to_snake_case(c) for c in df.columns]

    raw_rows = len(df)
    exact_dups = int(df.duplicated().sum())
    df = df.drop_duplicates().copy()

    # Track repeat MRD values strictly as observed admissions in this period.
    mrd_clean = df["mrd_no"].astype(str).str.strip()
    unique_mrd_count = int(mrd_clean.nunique())
    mrd_counts = mrd_clean.value_counts()
    df["observed_mrd_admissions"] = mrd_clean.map(mrd_counts)
    df["is_repeat_mrd_in_period"] = (df["observed_mrd_admissions"] > 1).astype(int)
    admission_mrds = set(mrd_clean)

    df = df.rename(columns={
        "duration_of_stay": "los_days",
        "duration_of_intensive_unit_stay": "icu_stay_days",
        "type_of_admission_emergency_opd": "admission_type_code",
        "rural": "residence_code",
    })

    month_year_ts = pd.to_datetime(df["month_year"].astype(str).str.strip(), format="%b-%y", errors="coerce")
    doa_results = [
        _parse_admission_date(raw, my_ts)
        for raw, my_ts in zip(df["doa"], month_year_ts)
    ]
    df["admission_date"] = [r[0] for r in doa_results]
    doa_sources = pd.Series([r[1] for r in doa_results])

    df["los_days"] = pd.to_numeric(df["los_days"], errors="coerce")
    df["icu_stay_days"] = pd.to_numeric(df["icu_stay_days"], errors="coerce")
    df["age"] = pd.to_numeric(df["age"], errors="coerce")

    dod_results = [
        _parse_discharge_date(raw, doa, los)
        for raw, doa, los in zip(df["dod"], df["admission_date"], df["los_days"])
    ]
    df["discharge_date"] = [r[0] for r in dod_results]
    dod_sources = pd.Series([r[1] for r in dod_results])

    # Validate parsed discharge date against admission date and recorded LOS.
    date_diff_days = (df["discharge_date"] - df["admission_date"]).dt.days
    df["dod_before_doa_flag"] = ((date_diff_days < 0) & date_diff_days.notna()).astype(int)
    df["dod_matches_los_flag"] = (
        date_diff_days.notna()
        & df["los_days"].notna()
        & ((date_diff_days == df["los_days"]) | (date_diff_days == df["los_days"] - 1))
    ).astype(int)

    # Standardize categorical columns; unknown values remain explicitly labeled.
    df["gender"] = df["gender"].astype(str).str.strip().str.upper().map({"M": "M", "F": "F"}).fillna("Unknown")
    df["admission_type_code"] = df["admission_type_code"].astype(str).str.strip().str.upper()
    df["admission_type_label"] = df["admission_type_code"].map({"E": "Emergency", "O": "OPD"}).fillna("Unknown")

    df["residence_code"] = df["residence_code"].astype(str).str.strip().str.upper()
    df["residence_label"] = df["residence_code"].map({"U": "Urban", "R": "Rural"}).fillna("Unknown")
    df["outcome"] = df["outcome"].astype(str).str.strip().str.upper()

    # Clean lab columns: treat literal 'EMPTY' and non-numeric strings as NaN.
    empty_string_replacements = {}
    nulls_before_labs = {}
    nulls_after_labs = {}
    for col in LAB_COLUMNS:
        if col in df.columns:
            raw_series = df[col]
            nulls_before_labs[col] = int(raw_series.isna().sum())
            str_vals = raw_series.astype(str).str.strip().str.upper()
            empty_count = int(str_vals.eq("EMPTY").sum())
            empty_string_replacements[col] = empty_count
            df[col] = pd.to_numeric(raw_series, errors="coerce")
            nulls_after_labs[col] = int(df[col].isna().sum())

    # Clean binary condition flags: invalid strings (e.g., '\') become NaN.
    invalid_binary_counts = {}
    for col in BINARY_CONDITION_COLUMNS:
        if col in df.columns:
            raw_vals = df[col]
            numeric_vals = pd.to_numeric(raw_vals, errors="coerce")
            valid_mask = numeric_vals.isin([0, 1])
            bad_count = int((raw_vals.notna() & ~valid_mask).sum())
            if bad_count > 0:
                invalid_binary_counts[col] = bad_count
            df[col] = numeric_vals.where(valid_mask, np.nan)

    # Flag ICU > total LOS anomalies without modifying original clinical values.
    df["icu_gt_total_flag"] = (
        df["icu_stay_days"].notna()
        & df["los_days"].notna()
        & (df["icu_stay_days"] > df["los_days"])
    ).astype(int)
    df["valid_icu_stay_days"] = df["icu_stay_days"].where(df["icu_gt_total_flag"] == 0, np.nan)
    df["icu_flag"] = np.where(
        df["icu_gt_total_flag"] == 1,
        "Flagged",
        np.where(df["icu_stay_days"] > 0, "ICU", "Non-ICU"),
    )

    # Derived calendar and operational fields.
    df["admission_year"] = df["admission_date"].dt.year
    df["admission_month"] = df["admission_date"].dt.month
    df["year_month_sort"] = df["admission_date"].dt.strftime("%Y-%m")
    df["month_year"] = df["admission_date"].dt.strftime("%b-%y")
    df["season"] = df["admission_month"].map(_get_season)
    df["day_of_week"] = df["admission_date"].dt.day_name()
    df["is_weekend"] = (df["admission_date"].dt.dayofweek >= 5).astype(int)
    df["age_group"] = df["age"].map(_get_age_group)
    df["los_bucket"] = df["los_days"].map(_get_los_bucket)

    # Count chronic comorbidities only when at least one flag is known.
    comorb_frame = df[CHRONIC_COMORBIDITIES]
    df["comorbidity_count"] = comorb_frame.sum(axis=1, min_count=1)

    # Clean pollution and mortality datasets, then join daily pollution context onto admissions.
    pollution_df, poll_quality = clean_pollution(raw_dir)
    mortality_df, mort_quality = clean_mortality(raw_dir, admission_mrds)

    poll_join = pollution_df[["date", "aqi", "pm25_avg", "max_temp", "min_temp", "humidity"]].rename(
        columns={"date": "admission_date"}
    )
    df = df.merge(poll_join, on="admission_date", how="left")

    # Drop raw patient/admission identifiers and raw date strings before persisting.
    df = df.drop(columns=["sno", "mrd_no", "doa", "dod"], errors="ignore")

    df.to_csv(processed_dir / "admissions_clean.csv", index=False)

    quality_summary = {
        "admissions_raw_rows": raw_rows,
        "admissions_clean_rows": len(df),
        "admissions_exact_duplicates": exact_dups,
        "unique_mrd_count": unique_mrd_count,
        "repeat_mrd_rows": int(df["is_repeat_mrd_in_period"].sum()),
        "repeat_mrd_unique_count": int(mrd_counts[mrd_counts > 1].shape[0]),
        "doa_dmy_repaired": int(doa_sources.isin(["dmy_matched", "dmy_only"]).sum()),
        "doa_unparsed": int(df["admission_date"].isna().sum()),
        "dod_unparsed": int(df["discharge_date"].isna().sum()),
        "dod_before_doa": int(df["dod_before_doa_flag"].sum()),
        "dod_matches_los": int(df["dod_matches_los_flag"].sum()),
        "icu_gt_total_flagged": int(df["icu_gt_total_flag"].sum()),
        "empty_string_replacements": empty_string_replacements,
        "nulls_before_labs": nulls_before_labs,
        "nulls_after_labs": nulls_after_labs,
        "invalid_binary_counts": invalid_binary_counts,
        "admissions_missing_aqi_join": int(df["aqi"].isna().sum()),
        "identifiers_removed": ["SNO", "MRD No.", "MRD", "S.NO"],
        **poll_quality,
        **mort_quality,
    }
    return df, pollution_df, mortality_df, quality_summary
