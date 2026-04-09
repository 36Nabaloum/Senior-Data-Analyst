"""
transform.py — Data Transformation & Cleaning Module
=====================================================
Applies cleaning, normalisation, enrichment and validation
to all three raw datasets extracted from NGO data sources.

Demonstrates real-world DQA (Data Quality Assurance) logic
used in humanitarian programmes (IRC, SPONG/OCHA, AUXFIN).

Author : NABALOUM Emile | emi.nabaloum@gmail.com
Project: NGO Data ETL Pipeline — Portfolio Project 2
"""

import logging
import numpy as np
import pandas as pd
from pathlib import Path
from datetime import datetime, date

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path(__file__).resolve().parent.parent / "data" / "processed"
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)


# ═════════════════════════════════════════════════════════════
# UTILITY FUNCTIONS
# ═════════════════════════════════════════════════════════════

def log_dqa_report(df_before: pd.DataFrame, df_after: pd.DataFrame,
                   source: str) -> dict:
    """Generate a Data Quality Assurance report comparing before/after."""
    report = {
        "source":          source,
        "rows_before":     len(df_before),
        "rows_after":      len(df_after),
        "rows_removed":    len(df_before) - len(df_after),
        "nulls_before":    int(df_before.isnull().sum().sum()),
        "nulls_after":     int(df_after.isnull().sum().sum()),
        "duplicates_found": int(df_before.duplicated().sum()),
        "timestamp":       datetime.utcnow().isoformat(),
    }
    logger.info(
        f"[DQA:{source}] "
        f"rows {report['rows_before']}→{report['rows_after']} "
        f"(-{report['rows_removed']}) | "
        f"nulls {report['nulls_before']}→{report['nulls_after']} | "
        f"dupes found: {report['duplicates_found']}"
    )
    return report


def standardise_country(country: str) -> str:
    """Normalise country name variants to a canonical form."""
    if not isinstance(country, str):
        return "Unknown"
    mapping = {
        "burkina":        "Burkina Faso",
        "burkina faso":   "Burkina Faso",
        "bf":             "Burkina Faso",
        "mali":           "Mali",
        "republic of mali":"Mali",
        "niger":          "Niger",
        "nigér":          "Niger",
        "nigeria":        "Nigeria",   # common confusion
        "chad":           "Chad",
        "tchad":          "Chad",
        "senegal":        "Senegal",
        "sénégal":        "Senegal",
    }
    return mapping.get(country.strip().lower(), country.strip().title())


def standardise_sector(sector: str) -> str:
    """Normalise sector names."""
    if not isinstance(sector, str):
        return "Unknown"
    mapping = {
        "nutrition":     "Nutrition",
        "nutri":         "Nutrition",
        "wash":          "WASH",
        "water":         "WASH",
        "water & sanitation": "WASH",
        "shelter":       "Shelter",
        "nfi":           "Shelter",
        "protection":    "Protection",
        "gbv":           "Protection",
        "health":        "Health",
        "sante":         "Health",
        "food security": "Food Security",
        "food":          "Food Security",
        "fss":           "Food Security",
        "education":     "Education",
        "edu":           "Education",
    }
    return mapping.get(sector.strip().lower(), sector.strip().title())


def calculate_age_years(dob_str: str, reference_date: str = None) -> float:
    """Compute age in years from a date-of-birth string."""
    try:
        dob = pd.to_datetime(dob_str)
        ref = pd.to_datetime(reference_date) if reference_date else pd.Timestamp.today()
        return round((ref - dob).days / 365.25, 2)
    except Exception:
        return np.nan


def classify_muac(muac: float) -> str:
    """WHO MUAC classification for children under 5."""
    if pd.isna(muac):
        return "Unknown"
    if muac < 11.5:
        return "SAM"    # Severe Acute Malnutrition
    elif muac < 12.5:
        return "MAM"    # Moderate Acute Malnutrition
    else:
        return "Normal"


def classify_wfh(weight: float, height: float) -> str:
    """
    Simplified Weight-for-Height Z-score classification.
    Real implementation would use WHO anthro tables.
    """
    if pd.isna(weight) or pd.isna(height) or height == 0:
        return "Unknown"
    wfh_ratio = weight / (height / 100) ** 2  # simplified BMI proxy
    if wfh_ratio < 13.0:
        return "SAM"
    elif wfh_ratio < 15.0:
        return "MAM"
    else:
        return "Normal"


# ═════════════════════════════════════════════════════════════
# TRANSFORM 1 — KoboToolbox Nutrition Data
# ═════════════════════════════════════════════════════════════

def transform_kobo(df_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Clean and enrich KoboToolbox nutrition screening data.

    Steps:
      1. Rename columns to snake_case standard
      2. Parse dates
      3. Validate MUAC range (8–20 cm)
      4. Validate weight range (2–30 kg for under-5)
      5. Remove duplicates on instance ID
      6. Add computed columns (age, WHO classification)
      7. Add pipeline metadata
    """
    logger.info("[TRANSFORM:KOBO] Starting...")
    df = df_raw.copy()
    dqa_before = df.copy()

    # ── 1. Rename columns ─────────────────────────────────────
    rename_map = {
        "_id":             "record_id",
        "meta/instanceID": "instance_id",
        "_submitted_by":   "submitted_by",
        "_submission_time":"submission_time",
    }
    df = df.rename(columns=rename_map)

    # ── 2. Parse dates ────────────────────────────────────────
    df["date_of_birth"]   = pd.to_datetime(df["date_of_birth"],   errors="coerce")
    df["screening_date"]  = pd.to_datetime(df["screening_date"],  errors="coerce")
    df["submission_time"] = pd.to_datetime(df["submission_time"], errors="coerce")

    # ── 3. Validate MUAC (8–20 cm is physiologically valid) ───
    invalid_muac = (df["muac_cm"] < 8) | (df["muac_cm"] > 20)
    logger.warning(f"[DQA] MUAC out of range: {invalid_muac.sum()} rows → set to NaN")
    df.loc[invalid_muac, "muac_cm"] = np.nan

    # ── 4. Validate weight (2–30 kg for children) ─────────────
    invalid_wt = (df["weight_kg"] < 2) | (df["weight_kg"] > 30)
    logger.warning(f"[DQA] Weight out of range: {invalid_wt.sum()} rows → set to NaN")
    df.loc[invalid_wt, "weight_kg"] = np.nan

    # ── 5. Validate height (40–150 cm) ────────────────────────
    invalid_ht = (df["height_cm"] < 40) | (df["height_cm"] > 150)
    df.loc[invalid_ht, "height_cm"] = np.nan

    # ── 6. Remove duplicates on instance_id ──────────────────
    n_before = len(df)
    df = df.drop_duplicates(subset=["instance_id"], keep="first")
    logger.info(f"[DQA] Duplicates removed: {n_before - len(df)}")

    # ── 7. Standardise text fields ───────────────────────────
    df["country"]  = df["country"].apply(standardise_country)
    df["gender"]   = df["gender"].str.capitalize()
    df["oedema"]   = df["oedema"].str.lower().map({"yes": True, "no": False})
    df["referred"] = df["referred"].str.lower().map({"yes": True, "no": False})

    # ── 8. Computed columns ──────────────────────────────────
    df["age_years"] = df.apply(
        lambda r: calculate_age_years(r["date_of_birth"], r["screening_date"]),
        axis=1
    )
    df["muac_classification"] = df["muac_cm"].apply(classify_muac)
    df["wfh_classification"]  = df.apply(
        lambda r: classify_wfh(r["weight_kg"], r["height_cm"]), axis=1
    )

    # ── 9. Final WHO composite classification ────────────────
    df["final_nutrition_status"] = df.apply(
        lambda r: "SAM" if r["muac_classification"] == "SAM"
                        or r["oedema"] == True
                  else r["muac_classification"],
        axis=1
    )

    # ── 10. Pipeline metadata ────────────────────────────────
    df["_source"]      = "kobo_api"
    df["_loaded_at"]   = datetime.utcnow().isoformat()
    df["_pipeline_v"]  = "2.0"

    # ── Save ─────────────────────────────────────────────────
    out_path = PROCESSED_DIR / "nutrition_clean.csv"
    df.to_csv(out_path, index=False)

    log_dqa_report(dqa_before, df, "KOBO")
    logger.info(f"[TRANSFORM:KOBO] Done → {out_path} ({len(df)} rows)")
    return df


# ═════════════════════════════════════════════════════════════
# TRANSFORM 2 — SharePoint Budget Data
# ═════════════════════════════════════════════════════════════

def transform_sharepoint(df_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Clean and enrich SharePoint budget tracking data.

    Steps:
      1. Fix sentinel values (-999)
      2. Impute missing Budget_USD with sector median
      3. Standardise sector & country names
      4. Validate date logic (EndDate > StartDate)
      5. Compute derived financial columns
      6. Flag anomalies
    """
    logger.info("[TRANSFORM:SHAREPOINT] Starting...")
    df = df_raw.copy()
    dqa_before = df.copy()

    # ── 1. Replace sentinel value -999 with NaN ───────────────
    sentinel_mask = df["Spent_USD"] == -999
    logger.warning(f"[DQA] Sentinel -999 found: {sentinel_mask.sum()} rows → NaN")
    df.loc[sentinel_mask, "Spent_USD"] = np.nan

    # ── 2. Standardise sector and country ─────────────────────
    df["Sector"]  = df["Sector"].apply(standardise_sector)
    df["Country"] = df["Country"].apply(standardise_country)

    # ── 3. Parse dates ────────────────────────────────────────
    df["StartDate"] = pd.to_datetime(df["StartDate"], errors="coerce")
    df["EndDate"]   = pd.to_datetime(df["EndDate"],   errors="coerce")

    # ── 4. Validate date logic ────────────────────────────────
    invalid_dates = df["EndDate"] <= df["StartDate"]
    logger.warning(f"[DQA] Invalid date range (End ≤ Start): {invalid_dates.sum()} rows")
    df.loc[invalid_dates, "EndDate"] = np.nan

    # ── 5. Impute missing Budget_USD with sector median ────────
    n_missing = df["Budget_USD"].isna().sum()
    sector_median = df.groupby("Sector")["Budget_USD"].transform("median")
    df["Budget_USD"] = df["Budget_USD"].fillna(sector_median)
    logger.info(f"[DQA] Budget_USD: imputed {n_missing} missing values with sector median")

    # ── 6. Impute missing Spent_USD with 0 (conservative) ─────
    df["Spent_USD"] = df["Spent_USD"].fillna(0.0)

    # ── 7. Round financial columns ────────────────────────────
    df["Budget_USD"] = df["Budget_USD"].round(2)
    df["Spent_USD"]  = df["Spent_USD"].round(2)

    # ── 8. Computed financial columns ─────────────────────────
    df["Remaining_USD"]       = (df["Budget_USD"] - df["Spent_USD"]).round(2)
    df["Utilisation_Rate"]    = (df["Spent_USD"] / df["Budget_USD"]).round(4)
    df["Is_Overbudget"]       = df["Spent_USD"] > df["Budget_USD"]
    df["Budget_Variance_USD"] = (df["Spent_USD"] - df["Budget_USD"]).round(2)

    # ── 9. Project duration in days ───────────────────────────
    df["Duration_Days"] = (df["EndDate"] - df["StartDate"]).dt.days

    # ── 10. Anomaly flags ─────────────────────────────────────
    # Utilisation > 105% flagged as anomaly
    df["Flag_Overrun"] = df["Utilisation_Rate"] > 1.05
    # Utilisation < 10% after start → underspending flag
    df["Flag_Underspend"] = (
        (df["Utilisation_Rate"] < 0.10) &
        (df["StartDate"] < pd.Timestamp.today() - pd.Timedelta(days=30))
    )

    # ── 11. Pipeline metadata ──────────────────────────────────
    df["_source"]     = "sharepoint_excel"
    df["_loaded_at"]  = datetime.utcnow().isoformat()
    df["_pipeline_v"] = "2.0"

    out_path = PROCESSED_DIR / "budget_clean.csv"
    df.to_csv(out_path, index=False)

    log_dqa_report(dqa_before, df, "SHAREPOINT")
    logger.info(f"[TRANSFORM:SHAREPOINT] Done → {out_path} ({len(df)} rows)")
    return df


# ═════════════════════════════════════════════════════════════
# TRANSFORM 3 — CommCare Beneficiary Data
# ═════════════════════════════════════════════════════════════

def transform_commcare(df_raw: pd.DataFrame) -> pd.DataFrame:
    """
    Clean and enrich CommCare beneficiary registration data.

    Steps:
      1. Remove exact duplicates (same case_id)
      2. Keep only consented beneficiaries
      3. Parse and validate dates
      4. Standardise country and gender
      5. Mask PII (phone number)
      6. Add age group numeric order
    """
    logger.info("[TRANSFORM:COMMCARE] Starting...")
    df = df_raw.copy()
    dqa_before = df.copy()

    # ── 1. Remove duplicates on case_id ──────────────────────
    n_before = len(df)
    df = df.drop_duplicates(subset=["case_id"], keep="first")
    logger.info(f"[DQA] Duplicates removed: {n_before - len(df)}")

    # ── 2. Filter: consent required ──────────────────────────
    n_before = len(df)
    df = df[df["consent_given"].str.lower() == "yes"]
    logger.info(f"[DQA] No-consent records removed: {n_before - len(df)}")

    # ── 3. Parse dates ────────────────────────────────────────
    df["date_opened"]   = pd.to_datetime(df["date_opened"],   errors="coerce")
    df["last_modified"] = pd.to_datetime(df["last_modified"], errors="coerce")

    # ── 4. Standardise text ───────────────────────────────────
    df["country"]        = df["country"].apply(standardise_country)
    df["gender"]         = df["gender"].str.capitalize()
    df["vulnerability"]  = df["vulnerability"].str.title()
    df["program_code"]   = df["program_code"].str.upper().str.strip()

    # ── 5. Mask PII — phone number partial masking ────────────
    def mask_phone(phone):
        if pd.isna(phone):
            return None
        s = str(phone)
        return s[:5] + "****" + s[-2:] if len(s) > 7 else "****"

    df["phone_masked"] = df["phone_number"].apply(mask_phone)
    df = df.drop(columns=["phone_number"])   # remove raw PII

    # ── 6. Age group order for sorting ───────────────────────
    age_order = {"0-5": 1, "6-17": 2, "18-59": 3, "60+": 4}
    df["age_group_order"] = df["age_group"].map(age_order).fillna(99).astype(int)

    # ── 7. Month of registration ─────────────────────────────
    df["reg_year"]       = df["date_opened"].dt.year
    df["reg_month"]      = df["date_opened"].dt.month
    df["reg_yearmonth"]  = df["date_opened"].dt.to_period("M").astype(str)

    # ── 8. Pipeline metadata ──────────────────────────────────
    df["_source"]     = "commcare_csv"
    df["_loaded_at"]  = datetime.utcnow().isoformat()
    df["_pipeline_v"] = "2.0"

    out_path = PROCESSED_DIR / "beneficiaries_clean.csv"
    df.to_csv(out_path, index=False)

    log_dqa_report(dqa_before, df, "COMMCARE")
    logger.info(f"[TRANSFORM:COMMCARE] Done → {out_path} ({len(df)} rows)")
    return df


# ═════════════════════════════════════════════════════════════
# MASTER TRANSFORM ORCHESTRATOR
# ═════════════════════════════════════════════════════════════

def run_transform(raw_data: dict) -> dict:
    """
    Apply all transformations. Returns dict of clean DataFrames
    plus a DQA summary report.
    """
    logger.info("=" * 60)
    logger.info("TRANSFORM PHASE STARTED")
    logger.info("=" * 60)

    results   = {}
    dqa_reports = []

    if not raw_data.get("kobo", pd.DataFrame()).empty:
        results["nutrition"]     = transform_kobo(raw_data["kobo"])
    if not raw_data.get("sharepoint", pd.DataFrame()).empty:
        results["budget"]        = transform_sharepoint(raw_data["sharepoint"])
    if not raw_data.get("commcare", pd.DataFrame()).empty:
        results["beneficiaries"] = transform_commcare(raw_data["commcare"])

    logger.info("TRANSFORM PHASE COMPLETE")
    return results
