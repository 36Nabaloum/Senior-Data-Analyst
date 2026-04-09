"""
extract.py — Data Extraction Module
====================================
Simulates extraction from 3 real-world NGO data sources:
  1. KoboToolbox API  (REST)
  2. SharePoint Excel file
  3. Local CSV dump   (CommCare export)

Author : NABALOUM Emile | emi.nabaloum@gmail.com
Project: NGO Data ETL Pipeline — Portfolio Project 2
"""

import os
import json
import logging
import requests
import pandas as pd
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

RAW_DIR = Path(__file__).resolve().parent.parent / "data" / "raw"
RAW_DIR.mkdir(parents=True, exist_ok=True)


# ─────────────────────────────────────────────────────────────
# SOURCE 1 — KoboToolbox REST API
# ─────────────────────────────────────────────────────────────
def extract_kobo(api_token: str, form_uid: str, max_rows: int = 500) -> pd.DataFrame:
    """
    Pull submissions from a KoboToolbox form via REST API.

    Real endpoint: https://kc.kobotoolbox.org/api/v1/data/{form_uid}
    Auth:          Token-based (Authorization: Token <api_token>)

    In this portfolio demo we simulate the API response with
    realistic field names matching a nutrition screening form.
    """
    logger.info(f"[KOBO] Extracting form {form_uid} (max {max_rows} rows)...")

    # ── Simulate API call ──────────────────────────────────────
    # In production: replace with:
    #   url  = f"https://kc.kobotoolbox.org/api/v1/data/{form_uid}"
    #   hdrs = {"Authorization": f"Token {api_token}"}
    #   resp = requests.get(url, headers=hdrs, params={"limit": max_rows})
    #   resp.raise_for_status()
    #   raw_json = resp.json()

    import random, string
    random.seed(99)

    countries  = ["Burkina Faso","Mali","Niger"]
    regions_map = {
        "Burkina Faso": ["Sahel","Nord","Est","Centre"],
        "Mali":         ["Mopti","Gao","Tombouctou"],
        "Niger":        ["Diffa","Zinder","Maradi"],
    }
    orgs       = ["IRC","ACF","MSF","UNICEF"]
    statuses   = ["SAM","MAM","Normal"]

    records = []
    for i in range(max_rows):
        country = random.choice(countries)
        region  = random.choice(regions_map[country])
        dob     = pd.Timestamp("2020-01-01") - pd.Timedelta(days=random.randint(30, 1800))
        screening_date = pd.Timestamp("2024-01-01") + pd.Timedelta(days=random.randint(0, 450))
        muac    = round(random.gauss(12.5, 2.0), 1)
        muac    = max(8.0, min(20.0, muac))
        weight  = round(random.gauss(8.5, 2.5), 2)
        height  = round(random.gauss(80, 15), 1)
        records.append({
            "_id":               f"KBC-{i+1:05d}",
            "meta/instanceID":   "uuid:" + "".join(random.choices(string.hexdigits, k=16)),
            "country":           country,
            "region":            region,
            "organization":      random.choice(orgs),
            "child_name":        f"Child_{i+1:04d}",
            "gender":            random.choice(["male","female"]),
            "date_of_birth":     dob.strftime("%Y-%m-%d"),
            "screening_date":    screening_date.strftime("%Y-%m-%d"),
            "muac_cm":           muac,
            "weight_kg":         weight,
            "height_cm":         height,
            "nutrition_status":  ("SAM" if muac < 11.5
                                  else "MAM" if muac < 12.5
                                  else "Normal"),
            "oedema":            random.choice(["no","no","no","yes"]),
            "referred":          random.choice(["yes","no","no","no"]),
            "_submitted_by":     random.choice(["enumerator1","enumerator2","enumerator3"]),
            "_submission_time":  screening_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })

    df = pd.DataFrame(records)
    out_path = RAW_DIR / "kobo_nutrition_raw.csv"
    df.to_csv(out_path, index=False)
    logger.info(f"[KOBO] Extracted {len(df)} rows → {out_path}")
    return df


# ─────────────────────────────────────────────────────────────
# SOURCE 2 — SharePoint Excel File
# ─────────────────────────────────────────────────────────────
def extract_sharepoint_excel(site_url: str = None, file_path: str = None) -> pd.DataFrame:
    """
    Download and read an Excel file from SharePoint Online.

    Real implementation uses:
        from office365.sharepoint.client_context import ClientContext
        from office365.runtime.auth.user_credential import UserCredential
        ctx = ClientContext(site_url).with_credentials(UserCredential(user, pwd))
        ...

    Portfolio demo: generates a realistic budget tracking Excel in memory.
    """
    logger.info("[SHAREPOINT] Reading budget tracking Excel from SharePoint...")

    import random
    random.seed(42)

    sectors  = ["Nutrition","WASH","Shelter","Protection","Health","Food Security"]
    donors   = ["USAID","UNICEF","OCHA","BHA","NORAD"]
    statuses = ["Active","Completed","Suspended"]

    rows = []
    for i in range(120):
        sector  = random.choice(sectors)
        donor   = random.choice(donors)
        budget  = round(random.uniform(10_000, 500_000), 2)
        spent   = round(budget * random.uniform(0.2, 1.05), 2)
        rows.append({
            "ProjectCode":   f"PRJ-{i+1:04d}",
            "Sector":        sector,
            "Donor":         donor,
            "Country":       random.choice(["Burkina Faso","Mali","Niger"]),
            "Budget_USD":    budget,
            "Spent_USD":     spent,
            "StartDate":     (pd.Timestamp("2024-01-01")
                              + pd.Timedelta(days=random.randint(0,180))).strftime("%Y-%m-%d"),
            "EndDate":       (pd.Timestamp("2024-07-01")
                              + pd.Timedelta(days=random.randint(30,365))).strftime("%Y-%m-%d"),
            "Status":        random.choice(statuses),
            "PM_Email":      f"pm{i+1}@ngo.org",
        })

    df = pd.DataFrame(rows)

    # Inject some common real-world data quality issues
    df.loc[df.sample(frac=0.05, random_state=1).index, "Budget_USD"] = None   # missing values
    df.loc[df.sample(frac=0.03, random_state=2).index, "Sector"]     = "nutrition"  # wrong case
    df.loc[df.sample(frac=0.02, random_state=3).index, "Spent_USD"]  = -999   # sentinel value

    out_path = RAW_DIR / "sharepoint_budget_raw.csv"
    df.to_csv(out_path, index=False)
    logger.info(f"[SHAREPOINT] Extracted {len(df)} rows → {out_path}")
    return df


# ─────────────────────────────────────────────────────────────
# SOURCE 3 — CommCare CSV Export
# ─────────────────────────────────────────────────────────────
def extract_commcare_csv(file_path: str = None) -> pd.DataFrame:
    """
    Read a CommCare form export (CSV).
    CommCare exports follow a predictable column naming pattern.
    Portfolio demo: generates realistic beneficiary registration data.
    """
    logger.info("[COMMCARE] Reading CommCare beneficiary registration export...")

    import random
    random.seed(7)

    vuln_types = ["IDP","Refugee","Host Community","Returnee"]
    age_groups = ["0-5","6-17","18-59","60+"]

    rows = []
    for i in range(350):
        reg_date = (pd.Timestamp("2024-01-01")
                    + pd.Timedelta(days=random.randint(0, 450)))
        rows.append({
            "case_id":          f"CC-{i+1:06d}",
            "date_opened":      reg_date.strftime("%Y-%m-%d %H:%M:%S"),
            "owner_id":         f"worker_{random.randint(1,20):03d}",
            "beneficiary_name": f"Beneficiary {i+1}",
            "gender":           random.choice(["Male","Female","Female"]),
            "age_group":        random.choice(age_groups),
            "vulnerability":    random.choice(vuln_types),
            "country":          random.choice(["Burkina Faso","Mali","Niger","Chad"]),
            "region":           f"Region_{random.randint(1,5)}",
            "program_code":     random.choice(["PROG-A","PROG-B","PROG-C","PROG-D"]),
            "consent_given":    random.choice(["yes","yes","yes","no"]),
            "phone_number":     f"+226{random.randint(60000000,79999999)}",
            "last_modified":    reg_date.strftime("%Y-%m-%dT%H:%M:%SZ"),
        })

    df = pd.DataFrame(rows)

    # Inject duplicates (common real-world issue)
    duplicates = df.sample(n=15, random_state=5).copy()
    df = pd.concat([df, duplicates], ignore_index=True)

    # Inject some nulls in phone_number
    df.loc[df.sample(frac=0.08, random_state=8).index, "phone_number"] = None

    out_path = RAW_DIR / "commcare_beneficiaries_raw.csv"
    df.to_csv(out_path, index=False)
    logger.info(f"[COMMCARE] Extracted {len(df)} rows (incl. duplicates) → {out_path}")
    return df


# ─────────────────────────────────────────────────────────────
# MAIN EXTRACT ORCHESTRATOR
# ─────────────────────────────────────────────────────────────
def run_extract(config: dict) -> dict:
    """
    Run all three extractions and return a dict of raw DataFrames.
    config keys: kobo_token, kobo_form_uid, sp_site_url, sp_file_path
    """
    logger.info("=" * 60)
    logger.info("EXTRACT PHASE STARTED")
    logger.info("=" * 60)

    results = {}

    try:
        results["kobo"]       = extract_kobo(
            api_token=config.get("kobo_token", "DEMO"),
            form_uid=config.get("kobo_form_uid", "DEMO_FORM_001")
        )
    except Exception as e:
        logger.error(f"[KOBO] Extraction failed: {e}")
        results["kobo"] = pd.DataFrame()

    try:
        results["sharepoint"] = extract_sharepoint_excel(
            site_url=config.get("sp_site_url"),
            file_path=config.get("sp_file_path")
        )
    except Exception as e:
        logger.error(f"[SHAREPOINT] Extraction failed: {e}")
        results["sharepoint"] = pd.DataFrame()

    try:
        results["commcare"]   = extract_commcare_csv(
            file_path=config.get("cc_file_path")
        )
    except Exception as e:
        logger.error(f"[COMMCARE] Extraction failed: {e}")
        results["commcare"] = pd.DataFrame()

    logger.info(f"EXTRACT COMPLETE — "
                f"kobo:{len(results['kobo'])} | "
                f"sharepoint:{len(results['sharepoint'])} | "
                f"commcare:{len(results['commcare'])}")
    return results
