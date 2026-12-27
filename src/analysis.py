import os
from pathlib import Path
import sqlite3

os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib_cache")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mtick
import numpy as np
import pandas as pd
from scipy import stats


NAVY = "#1F3A5F"
SLATE = "#5C768D"
TEAL = "#2E86AB"
AMBER = "#D9822B"
RED = "#B23A48"
GRAY = "#9AA5B1"
LIGHT_GRAY = "#E4E7EB"


def _apply_style():
    plt.rcParams.update({
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": LIGHT_GRAY,
        "axes.grid": True,
        "grid.color": LIGHT_GRAY,
        "grid.linewidth": 0.7,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "font.size": 9.5,
        "axes.titlesize": 11.5,
        "axes.titleweight": "bold",
        "axes.labelsize": 9.5,
        "xtick.color": "#334E68",
        "ytick.color": "#334E68",
        "text.color": "#102A43",
    })


def build_sqlite_db(
    base_dir: Path,
    admissions_df: pd.DataFrame,
    pollution_df: pd.DataFrame,
    mortality_df: pd.DataFrame,
) -> Path:
    db_path = base_dir / "data" / "processed" / "hospital_ops.db"
    if db_path.exists():
        db_path.unlink()

    with sqlite3.connect(db_path) as conn:
        admissions_df.to_sql("admissions", conn, index=False, if_exists="replace")
        pollution_df.to_sql("daily_pollution", conn, index=False, if_exists="replace")
        mortality_df.to_sql("brought_dead", conn, index=False, if_exists="replace")
    return db_path


def run_and_verify_sql(db_path: Path, sql_path: Path, admissions_df: pd.DataFrame) -> dict:
    raw_sql = sql_path.read_text(encoding="utf-8")
    statements = [s.strip() for s in raw_sql.split(";") if s.strip() and "SELECT" in s.upper()]

    results = {}
    with sqlite3.connect(db_path) as conn:
        for idx, stmt in enumerate(statements, start=1):
            results[f"Q{idx}"] = pd.read_sql_query(stmt, conn)

    # Cross-check Q1 SQL KPIs against Pandas calculations.
    q1 = results["Q1"].iloc[0]
    checks = {
        "total_admissions": (int(q1["total_admissions"]), len(admissions_df)),
        "emergency_admissions": (
            int(q1["emergency_admissions"]),
            int((admissions_df["admission_type_label"] == "Emergency").sum()),
        ),
        "opd_admissions": (
            int(q1["opd_admissions"]),
            int((admissions_df["admission_type_label"] == "OPD").sum()),
        ),
        "expiry_count": (
            int(q1["expiry_count"]),
            int((admissions_df["outcome"] == "EXPIRY").sum()),
        ),
        "dama_count": (
            int(q1["dama_count"]),
            int((admissions_df["outcome"] == "DAMA").sum()),
        ),
        "avg_los_days": (
            round(float(q1["avg_los_days"]), 2),
            round(float(admissions_df["los_days"].mean()), 2),
        ),
        "avg_valid_icu_days": (
            round(float(q1["avg_valid_icu_days"]), 2),
            round(float(admissions_df["valid_icu_stay_days"].mean()), 2),
        ),
        "icu_anomaly_rows": (
            int(q1["icu_anomaly_rows"]),
            int(admissions_df["icu_gt_total_flag"].sum()),
        ),
    }
    mismatches = {k: v for k, v in checks.items() if v[0] != v[1]}
    return {
        "queries_executed": len(statements),
        "sql_results": results,
        "verification_checks": checks,
        "sql_mismatches": mismatches,
    }


def compute_statistics(admissions_df: pd.DataFrame, sql_results: dict) -> dict:
    los = admissions_df["los_days"].dropna()
    valid_icu = admissions_df["valid_icu_stay_days"].dropna()
    age = admissions_df["age"].dropna()

    # Daily-level correlations with pollution/weather.
    daily = (
        admissions_df.groupby("admission_date", as_index=False)
        .agg(
            daily_admissions=("outcome", "size"),
            daily_emergency=("admission_type_label", lambda s: (s == "Emergency").sum()),
            aqi=("aqi", "first"),
            pm25_avg=("pm25_avg", "first"),
            max_temp=("max_temp", "first"),
            humidity=("humidity", "first"),
        )
    )

    correlations = {}
    pairs = [
        ("age_vs_los", admissions_df["age"], admissions_df["los_days"]),
        ("comorbidity_vs_los", admissions_df["comorbidity_count"], admissions_df["los_days"]),
        ("daily_adm_vs_aqi", daily["daily_admissions"], daily["aqi"]),
        ("daily_adm_vs_max_temp", daily["daily_admissions"], daily["max_temp"]),
        ("daily_adm_vs_humidity", daily["daily_admissions"], daily["humidity"]),
    ]
    for label, x, y in pairs:
        valid = pd.concat([x, y], axis=1).dropna()
        if len(valid) >= 3:
            r, p = stats.pearsonr(valid.iloc[:, 0], valid.iloc[:, 1])
            correlations[label] = {"pearson_r": round(float(r), 4), "p_value": round(float(p), 4), "n": len(valid)}

    return {
        "los_stats": {
            "count": int(los.count()),
            "mean": round(float(los.mean()), 2),
            "median": round(float(los.median()), 2),
            "std": round(float(los.std()), 2),
            "min": int(los.min()),
            "p25": round(float(los.quantile(0.25)), 2),
            "p75": round(float(los.quantile(0.75)), 2),
            "p90": round(float(los.quantile(0.90)), 2),
            "p95": round(float(los.quantile(0.95)), 2),
            "max": int(los.max()),
        },
        "icu_stats": {
            "count": int(valid_icu.count()),
            "excluded_flagged": int(admissions_df["icu_gt_total_flag"].sum()),
            "mean": round(float(valid_icu.mean()), 2),
            "median": round(float(valid_icu.median()), 2),
            "std": round(float(valid_icu.std()), 2),
            "min": int(valid_icu.min()),
            "p25": round(float(valid_icu.quantile(0.25)), 2),
            "p75": round(float(valid_icu.quantile(0.75)), 2),
            "p90": round(float(valid_icu.quantile(0.90)), 2),
            "p95": round(float(valid_icu.quantile(0.95)), 2),
            "max": int(valid_icu.max()),
        },
        "age_stats": {
            "mean": round(float(age.mean()), 2),
            "median": round(float(age.median()), 2),
            "std": round(float(age.std()), 2),
            "min": int(age.min()),
            "max": int(age.max()),
        },
        "correlations": correlations,
        "daily_summary": daily,
        "sql_tables": sql_results,
    }


def generate_charts(base_dir: Path, admissions_df: pd.DataFrame, sql_results: dict) -> list[Path]:
    _apply_style()
    charts_dir = base_dir / "reports" / "charts"
    charts_dir.mkdir(parents=True, exist_ok=True)
    saved = []

    # 1. Monthly Admissions Trend (Total, Emergency, OPD, 3-Month Rolling Avg)
    monthly = sql_results["Q2"].merge(
        sql_results["Q3"][["year_month_sort", "rolling_3m_avg"]],
        on="year_month_sort",
        how="left",
    )
    fig, ax = plt.subplots(figsize=(10.5, 4.8))
    x = np.arange(len(monthly))
    ax.plot(x, monthly["total_admissions"], color=NAVY, marker="o", markersize=4, linewidth=2, label="Total Admissions")
    ax.plot(x, monthly["rolling_3m_avg"], color=AMBER, linestyle="--", linewidth=1.8, label="3-Month Rolling Avg")
    ax.bar(x - 0.18, monthly["emergency_admissions"], width=0.35, color=TEAL, alpha=0.55, label="Emergency")
    ax.bar(x + 0.18, monthly["opd_admissions"], width=0.35, color=GRAY, alpha=0.55, label="OPD")
    ax.set_xticks(x)
    ax.set_xticklabels(monthly["month_year"], rotation=45, ha="right", fontsize=8.5)
    ax.set_ylabel("Admission Records")
    ax.set_title("Monthly Hospital Admissions Trend (Apr 2017 - Mar 2019)")
    ax.legend(frameon=False, ncol=4, loc="upper left", fontsize=8.5)
    ax.set_ylim(0, monthly["total_admissions"].max() * 1.22)
    fig.tight_layout()
    p1 = charts_dir / "01_monthly_admissions_trend.png"
    fig.savefig(p1, dpi=150)
    plt.close(fig)
    saved.append(p1)

    # 2. Outcome Breakdown by Admission Type (Emergency vs OPD)
    q4 = sql_results["Q4"].copy()
    fig, ax = plt.subplots(figsize=(7.5, 4.5))
    labels = q4["admission_type_label"].tolist()
    discharge_pct = 100.0 * q4["discharged"] / q4["admissions"]
    expiry_pct = 100.0 * q4["expiry"] / q4["admissions"]
    dama_pct = 100.0 * q4["dama"] / q4["admissions"]
    y = np.arange(len(labels))
    ax.barh(y, discharge_pct, color=TEAL, height=0.5, label="Discharge")
    ax.barh(y, expiry_pct, left=discharge_pct, color=RED, height=0.5, label="Expiry")
    ax.barh(y, dama_pct, left=discharge_pct + expiry_pct, color=AMBER, height=0.5, label="DAMA")
    for idx in range(len(labels)):
        ax.text(discharge_pct.iloc[idx] / 2, y[idx], f"{discharge_pct.iloc[idx]:.1f}%", va="center", ha="center", color="white", fontweight="bold", fontsize=9)
        ax.text(101, y[idx], f"n={int(q4['admissions'].iloc[idx]):,}\nExpiry: {expiry_pct.iloc[idx]:.1f}%, DAMA: {dama_pct.iloc[idx]:.1f}%", va="center", fontsize=8.2)
    ax.set_yticks(y)
    ax.set_yticklabels(labels)
    ax.set_xlim(0, 128)
    ax.set_xticks([0, 20, 40, 60, 80, 100])
    ax.xaxis.set_major_formatter(mtick.PercentFormatter())
    ax.set_xlabel("Share of Admissions (%)")
    ax.set_title("Discharge Outcomes by Admission Type")
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.42, -0.16))
    fig.tight_layout()
    p2 = charts_dir / "02_admission_type_outcomes.png"
    fig.savefig(p2, dpi=150, bbox_inches="tight")
    plt.close(fig)
    saved.append(p2)

    # 3. Length of Stay Distribution and Outcome Comparison
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.4))
    los_clipped = admissions_df["los_days"].dropna()
    los_hist = los_clipped[los_clipped <= 30]
    ax1.hist(los_hist, bins=np.arange(0.5, 31.5, 1), color=NAVY, edgecolor="white", alpha=0.88)
    ax1.axvline(los_clipped.mean(), color=AMBER, linestyle="--", linewidth=1.6, label=f"Mean: {los_clipped.mean():.2f} d")
    ax1.axvline(los_clipped.median(), color=TEAL, linestyle="-", linewidth=1.6, label=f"Median: {los_clipped.median():.1f} d")
    over_30 = int((los_clipped > 30).sum())
    ax1.set_title("Length of Stay Distribution (1-30 Days)")
    ax1.set_xlabel("Length of Stay (Days)")
    ax1.set_ylabel("Admission Records")
    ax1.legend(frameon=False, fontsize=8.5)
    ax1.text(0.97, 0.72, f"{over_30} records >30 days\n(max: {int(los_clipped.max())} d)", transform=ax1.transAxes, ha="right", fontsize=8, color="#486581")

    outcomes = ["DISCHARGE", "EXPIRY", "DAMA"]
    box_data = [admissions_df.loc[admissions_df["outcome"] == o, "los_days"].dropna() for o in outcomes]
    bp = ax2.boxplot(box_data, tick_labels=["Discharge", "Expiry", "DAMA"], showfliers=False, patch_artist=True)
    for patch, color in zip(bp["boxes"], [TEAL, RED, AMBER]):
        patch.set_facecolor(color)
        patch.set_alpha(0.65)
    for median in bp["medians"]:
        median.set_color("#102A43")
        median.set_linewidth(1.5)
    ax2.set_title("Length of Stay by Outcome (Outliers Hidden)")
    ax2.set_ylabel("Length of Stay (Days)")
    fig.tight_layout()
    p3 = charts_dir / "03_los_distribution.png"
    fig.savefig(p3, dpi=150)
    plt.close(fig)
    saved.append(p3)

    # 4. Age Group Admissions and Expiry Rate
    q6 = sql_results["Q6"].copy()
    fig, ax1 = plt.subplots(figsize=(8.5, 4.5))
    x = np.arange(len(q6))
    bars = ax1.bar(x, q6["admissions"], color=SLATE, width=0.58, label="Admissions")
    ax1.set_ylabel("Admission Records", color=NAVY)
    ax1.set_xticks(x)
    ax1.set_xticklabels(q6["age_group"])
    ax1.set_xlabel("Age Group (Years)")
    for b in bars:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 90, f"{int(b.get_height()):,}", ha="center", va="bottom", fontsize=8.3)

    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.grid(False)
    ax2.plot(x, q6["expiry_rate_pct"], color=RED, marker="o", linewidth=2, label="Expiry Rate (%)")
    ax2.set_ylabel("In-Hospital Expiry Rate (%)", color=RED)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(0, max(q6["expiry_rate_pct"].max() * 1.35, 10))
    ax1.set_title("Admissions Volume and Expiry Rate by Age Group")
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, frameon=False, loc="upper left", fontsize=8.5)
    fig.tight_layout()
    p4 = charts_dir / "04_age_group_profile.png"
    fig.savefig(p4, dpi=150)
    plt.close(fig)
    saved.append(p4)

    # 5. Seasonal Patterns (Average Monthly Admissions and Emergency %)
    q7 = sql_results["Q7"].copy()
    season_order = ["Winter", "Summer", "Monsoon", "Post-Monsoon"]
    q7["sort_key"] = q7["season"].map({s: i for i, s in enumerate(season_order)})
    q7 = q7.sort_values("sort_key")
    fig, ax1 = plt.subplots(figsize=(8.2, 4.4))
    x = np.arange(len(q7))
    bars = ax1.bar(x, q7["avg_monthly_admissions"], color=NAVY, width=0.52, alpha=0.88, label="Avg Monthly Admissions")
    for b in bars:
        ax1.text(b.get_x() + b.get_width() / 2, b.get_height() + 18, f"{b.get_height():.0f}", ha="center", va="bottom", fontsize=8.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(q7["season"])
    ax1.set_ylabel("Average Monthly Admissions")
    ax1.set_ylim(0, q7["avg_monthly_admissions"].max() * 1.25)

    ax2 = ax1.twinx()
    ax2.spines["top"].set_visible(False)
    ax2.grid(False)
    ax2.plot(x, q7["emergency_pct"], color=AMBER, marker="s", linewidth=2, label="Emergency Share (%)")
    ax2.set_ylabel("Emergency Share (%)", color=AMBER)
    ax2.yaxis.set_major_formatter(mtick.PercentFormatter())
    ax2.set_ylim(55, 92)
    ax1.set_title("Seasonal Admission Volume and Emergency Share")
    l1, lb1 = ax1.get_legend_handles_labels()
    l2, lb2 = ax2.get_legend_handles_labels()
    ax1.legend(l1 + l2, lb1 + lb2, frameon=False, loc="upper right", fontsize=8.5)
    fig.tight_layout()
    p5 = charts_dir / "05_seasonal_patterns.png"
    fig.savefig(p5, dpi=150)
    plt.close(fig)
    saved.append(p5)

    # 6. Top 10 Recorded Clinical Conditions: Case Count & Average LOS
    q10 = sql_results["Q10"].sort_values("case_count", ascending=True).copy()
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 4.8), sharey=True)
    y = np.arange(len(q10))
    ax1.barh(y, q10["case_count"], color=TEAL, height=0.62)
    ax1.set_yticks(y)
    ax1.set_yticklabels(q10["condition_name"])
    ax1.set_xlabel("Recorded Admissions")
    ax1.set_title("Case Count (Top 10 Conditions)")
    for idx, val in enumerate(q10["case_count"]):
        ax1.text(val + 120, idx, f"{int(val):,}", va="center", fontsize=8)
    ax1.set_xlim(0, q10["case_count"].max() * 1.18)

    ax2.barh(y, q10["avg_los_days"], color=SLATE, height=0.62)
    ax2.set_xlabel("Average Length of Stay (Days)")
    ax2.set_title("Average LOS When Condition Present")
    for idx, val in enumerate(q10["avg_los_days"]):
        ax2.text(val + 0.15, idx, f"{val:.2f} d", va="center", fontsize=8)
    ax2.set_xlim(0, q10["avg_los_days"].max() * 1.2)
    fig.tight_layout()
    p6 = charts_dir / "06_top_conditions_los.png"
    fig.savefig(p6, dpi=150)
    plt.close(fig)
    saved.append(p6)

    return saved
