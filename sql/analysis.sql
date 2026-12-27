-- Hospital Operations Analytics (HDHI Dataset, Apr 2017 - Mar 2019)
-- All 14 analytical queries executed against data/processed/hospital_ops.db

-- Q1: Overall KPI Summary
SELECT
    COUNT(*) AS total_admissions,
    SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) AS emergency_admissions,
    ROUND(100.0 * SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) / COUNT(*), 2) AS emergency_pct,
    SUM(CASE WHEN admission_type_label = 'OPD' THEN 1 ELSE 0 END) AS opd_admissions,
    SUM(CASE WHEN outcome = 'DISCHARGE' THEN 1 ELSE 0 END) AS discharged_count,
    SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS expiry_count,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) / COUNT(*), 2) AS expiry_rate_pct,
    SUM(CASE WHEN outcome = 'DAMA' THEN 1 ELSE 0 END) AS dama_count,
    ROUND(AVG(los_days), 2) AS avg_los_days,
    ROUND(AVG(valid_icu_stay_days), 2) AS avg_valid_icu_days,
    SUM(icu_gt_total_flag) AS icu_anomaly_rows
FROM admissions;

-- Q2: Monthly Admissions Trend with Month-over-Month Growth (CTE + LAG)
WITH monthly AS (
    SELECT
        year_month_sort,
        month_year,
        COUNT(*) AS total_admissions,
        SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) AS emergency_admissions,
        SUM(CASE WHEN admission_type_label = 'OPD' THEN 1 ELSE 0 END) AS opd_admissions,
        SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS expiry_count,
        ROUND(AVG(los_days), 2) AS avg_los_days
    FROM admissions
    GROUP BY year_month_sort, month_year
)
SELECT
    year_month_sort,
    month_year,
    total_admissions,
    emergency_admissions,
    opd_admissions,
    ROUND(100.0 * emergency_admissions / total_admissions, 2) AS emergency_pct,
    expiry_count,
    ROUND(100.0 * expiry_count / total_admissions, 2) AS expiry_rate_pct,
    avg_los_days,
    ROUND(
        100.0 * (total_admissions - LAG(total_admissions) OVER (ORDER BY year_month_sort))
        / NULLIF(LAG(total_admissions) OVER (ORDER BY year_month_sort), 0),
        2
    ) AS mom_change_pct
FROM monthly
ORDER BY year_month_sort;

-- Q3: Rolling 3-Month Average Admissions (Window Function)
WITH monthly AS (
    SELECT
        year_month_sort,
        month_year,
        COUNT(*) AS total_admissions
    FROM admissions
    GROUP BY year_month_sort, month_year
)
SELECT
    year_month_sort,
    month_year,
    total_admissions,
    ROUND(
        AVG(total_admissions) OVER (
            ORDER BY year_month_sort
            ROWS BETWEEN 2 PRECEDING AND CURRENT ROW
        ),
        1
    ) AS rolling_3m_avg
FROM monthly
ORDER BY year_month_sort;

-- Q4: Emergency vs OPD Workload and Outcomes
SELECT
    admission_type_label,
    COUNT(*) AS admissions,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM admissions), 2) AS share_pct,
    ROUND(AVG(los_days), 2) AS avg_los_days,
    ROUND(AVG(valid_icu_stay_days), 2) AS avg_valid_icu_days,
    SUM(CASE WHEN outcome = 'DISCHARGE' THEN 1 ELSE 0 END) AS discharged,
    SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS expiry,
    SUM(CASE WHEN outcome = 'DAMA' THEN 1 ELSE 0 END) AS dama,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) / COUNT(*), 2) AS expiry_rate_pct
FROM admissions
GROUP BY admission_type_label
ORDER BY admissions DESC;

-- Q5: Outcome Distribution by Admission Type and Residence
SELECT
    admission_type_label,
    residence_label,
    COUNT(*) AS admissions,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'DISCHARGE' THEN 1 ELSE 0 END) / COUNT(*), 2) AS discharge_pct,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) / COUNT(*), 2) AS expiry_pct,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'DAMA' THEN 1 ELSE 0 END) / COUNT(*), 2) AS dama_pct
FROM admissions
GROUP BY admission_type_label, residence_label
ORDER BY admission_type_label, residence_label;

-- Q6: Age Group Admission Profile, ICU Share, and Expiry Rate
SELECT
    age_group,
    COUNT(*) AS admissions,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM admissions), 2) AS share_pct,
    ROUND(AVG(los_days), 2) AS avg_los_days,
    ROUND(
        100.0 * SUM(CASE WHEN icu_flag = 'ICU' THEN 1 ELSE 0 END)
        / NULLIF(SUM(CASE WHEN icu_flag IN ('ICU', 'Non-ICU') THEN 1 ELSE 0 END), 0),
        2
    ) AS icu_admission_pct,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) / COUNT(*), 2) AS expiry_rate_pct
FROM admissions
GROUP BY age_group
ORDER BY
    CASE age_group
        WHEN '<30' THEN 1
        WHEN '30-44' THEN 2
        WHEN '45-59' THEN 3
        WHEN '60-74' THEN 4
        WHEN '75+' THEN 5
        ELSE 6
    END;

-- Q7: Seasonal Admission Patterns (Average Monthly Volume)
WITH monthly_season AS (
    SELECT
        year_month_sort,
        season,
        COUNT(*) AS monthly_admissions,
        SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) AS emergency_cnt,
        SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS expiry_cnt,
        AVG(los_days) AS avg_los
    FROM admissions
    GROUP BY year_month_sort, season
)
SELECT
    season,
    COUNT(*) AS months_observed,
    SUM(monthly_admissions) AS total_admissions,
    ROUND(AVG(monthly_admissions), 1) AS avg_monthly_admissions,
    ROUND(100.0 * SUM(emergency_cnt) / SUM(monthly_admissions), 2) AS emergency_pct,
    ROUND(100.0 * SUM(expiry_cnt) / SUM(monthly_admissions), 2) AS expiry_rate_pct,
    ROUND(AVG(avg_los), 2) AS avg_los_days
FROM monthly_season
GROUP BY season
ORDER BY avg_monthly_admissions DESC;

-- Q8: Length of Stay Distribution by Bucket and Outcome
SELECT
    los_bucket,
    COUNT(*) AS admissions,
    ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM admissions), 2) AS share_pct,
    SUM(CASE WHEN outcome = 'DISCHARGE' THEN 1 ELSE 0 END) AS discharged,
    SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS expiry,
    SUM(CASE WHEN outcome = 'DAMA' THEN 1 ELSE 0 END) AS dama
FROM admissions
GROUP BY los_bucket
ORDER BY
    CASE los_bucket
        WHEN '1-2 days' THEN 1
        WHEN '3-5 days' THEN 2
        WHEN '6-10 days' THEN 3
        WHEN '11+ days' THEN 4
        ELSE 5
    END;

-- Q9: Day-of-Week Admission Volume (Weekday vs Weekend)
SELECT
    day_of_week,
    CASE WHEN is_weekend = 1 THEN 'Weekend' ELSE 'Weekday' END AS day_type,
    COUNT(*) AS admissions,
    ROUND(100.0 * SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) / COUNT(*), 2) AS emergency_pct,
    ROUND(AVG(los_days), 2) AS avg_los_days
FROM admissions
GROUP BY day_of_week, is_weekend
ORDER BY admissions DESC;

-- Q10: Major Cardiovascular and Clinical Conditions by Volume and Outcome
SELECT
    condition_name,
    SUM(CASE WHEN flag = 1 THEN 1 ELSE 0 END) AS case_count,
    ROUND(100.0 * SUM(CASE WHEN flag = 1 THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN flag IN (0, 1) THEN 1 ELSE 0 END), 0), 2) AS prevalence_pct,
    ROUND(AVG(CASE WHEN flag = 1 THEN los_days END), 2) AS avg_los_days,
    ROUND(100.0 * SUM(CASE WHEN flag = 1 AND outcome = 'EXPIRY' THEN 1 ELSE 0 END) / NULLIF(SUM(CASE WHEN flag = 1 THEN 1 ELSE 0 END), 0), 2) AS expiry_rate_pct
FROM (
    SELECT 'HTN' AS condition_name, htn AS flag, los_days, outcome FROM admissions
    UNION ALL SELECT 'CAD', cad, los_days, outcome FROM admissions
    UNION ALL SELECT 'DM', dm, los_days, outcome FROM admissions
    UNION ALL SELECT 'Heart Failure', heart_failure, los_days, outcome FROM admissions
    UNION ALL SELECT 'ACS', acs, los_days, outcome FROM admissions
    UNION ALL SELECT 'STEMI', stemi, los_days, outcome FROM admissions
    UNION ALL SELECT 'CKD', ckd, los_days, outcome FROM admissions
    UNION ALL SELECT 'Anaemia', anaemia, los_days, outcome FROM admissions
    UNION ALL SELECT 'AKI', aki, los_days, outcome FROM admissions
    UNION ALL SELECT 'Chest Infection', chest_infection, los_days, outcome FROM admissions
)
GROUP BY condition_name
ORDER BY case_count DESC;

-- Q11: Single vs Multiple Observed Admissions per MRD (Apr 2017 - Mar 2019)
SELECT
    CASE
        WHEN is_repeat_mrd_in_period = 1 THEN 'Multiple observed admissions'
        ELSE 'Single observed admission'
    END AS mrd_group,
    COUNT(*) AS admission_records,
    ROUND(AVG(age), 1) AS avg_age,
    ROUND(AVG(los_days), 2) AS avg_los_days,
    ROUND(100.0 * SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) / COUNT(*), 2) AS emergency_pct,
    ROUND(100.0 * SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) / COUNT(*), 2) AS expiry_rate_pct
FROM admissions
GROUP BY is_repeat_mrd_in_period
ORDER BY admission_records DESC;

-- Q12: Extended-Stay Admissions Above Twice Average LOS (Subquery)
SELECT
    admission_type_label,
    outcome,
    COUNT(*) AS long_stay_admissions,
    ROUND(AVG(los_days), 2) AS avg_los_days,
    MAX(los_days) AS max_los_days
FROM admissions
WHERE los_days > (SELECT 2.0 * AVG(los_days) FROM admissions)
GROUP BY admission_type_label, outcome
ORDER BY long_stay_admissions DESC;

-- Q13: Daily Admissions Joined with Air Quality (AQI) Bands (JOIN)
WITH daily_adm AS (
    SELECT
        SUBSTR(admission_date, 1, 10) AS adm_date,
        COUNT(*) AS total_admissions,
        SUM(CASE WHEN admission_type_label = 'Emergency' THEN 1 ELSE 0 END) AS emergency_admissions
    FROM admissions
    WHERE admission_date IS NOT NULL
    GROUP BY SUBSTR(admission_date, 1, 10)
)
SELECT
    CASE
        WHEN p.aqi IS NULL THEN 'Unknown'
        WHEN p.aqi <= 100 THEN 'Good/Satisfactory (<=100)'
        WHEN p.aqi <= 200 THEN 'Moderate (101-200)'
        WHEN p.aqi <= 300 THEN 'Poor (201-300)'
        ELSE 'Very Poor/Severe (>300)'
    END AS aqi_band,
    COUNT(*) AS days_observed,
    ROUND(AVG(d.total_admissions), 2) AS avg_daily_admissions,
    ROUND(AVG(d.emergency_admissions), 2) AS avg_daily_emergency
FROM daily_adm d
INNER JOIN daily_pollution p
    ON d.adm_date = SUBSTR(p.date, 1, 10)
GROUP BY aqi_band
ORDER BY avg_daily_admissions DESC;

-- Q14: Monthly In-Hospital Expiry vs Brought-Dead Mortality Records (CTE + LEFT JOIN)
WITH in_hosp AS (
    SELECT
        year_month_sort,
        month_year,
        COUNT(*) AS admissions,
        SUM(CASE WHEN outcome = 'EXPIRY' THEN 1 ELSE 0 END) AS in_hospital_expiry
    FROM admissions
    GROUP BY year_month_sort, month_year
),
brought AS (
    SELECT
        year_month_sort,
        COUNT(*) AS brought_dead_count
    FROM brought_dead
    GROUP BY year_month_sort
)
SELECT
    i.year_month_sort,
    i.month_year,
    i.admissions,
    i.in_hospital_expiry,
    COALESCE(b.brought_dead_count, 0) AS brought_dead_count,
    i.in_hospital_expiry + COALESCE(b.brought_dead_count, 0) AS combined_mortality_events
FROM in_hosp i
LEFT JOIN brought b
    ON i.year_month_sort = b.year_month_sort
ORDER BY i.year_month_sort;
