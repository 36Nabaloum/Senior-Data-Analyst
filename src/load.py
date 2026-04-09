"""
load.py — Data Loading Module
==============================
Loads cleaned data into multiple destinations:
  1. Local CSV / Parquet files    (always — baseline output)
  2. Excel workbook               (for non-technical stakeholders)
  3. SQLite database              (queryable local store / Power BI source)
  4. SharePoint simulation        (shows real-world M365 integration)
  5. Summary JSON report          (for dashboards / API consumption)

Author : NABALOUM Emile | emi.nabaloum@gmail.com
Project: NGO Data ETL Pipeline — Portfolio Project 2
"""

import json
import logging
import sqlite3
import pandas as pd
from pathlib import Path
from datetime import datetime

logger = logging.getLogger(__name__)

OUTPUT_DIR  = Path(__file__).resolve().parent.parent / "data" / "processed"
REPORTS_DIR = Path(__file__).resolve().parent.parent / "data" / "logs"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
REPORTS_DIR.mkdir(parents=True, exist_ok=True)

DB_PATH = OUTPUT_DIR / "ngo_data_warehouse.db"


# ─────────────────────────────────────────────────────────────
# DESTINATION 1 — Parquet (columnar, efficient for Power BI)
# ─────────────────────────────────────────────────────────────
def load_parquet(df: pd.DataFrame, table_name: str) -> str:
    """Save DataFrame as Parquet (best format for Power BI DirectQuery)."""
    path = OUTPUT_DIR / f"{table_name}.parquet"
    df.to_parquet(path, index=False, engine="pyarrow")
    logger.info(f"[LOAD:PARQUET] {table_name} → {path} ({len(df)} rows)")
    return str(path)


# ─────────────────────────────────────────────────────────────
# DESTINATION 2 — Excel workbook (stakeholder-friendly)
# ─────────────────────────────────────────────────────────────
def load_excel(clean_data: dict) -> str:
    """
    Write all cleaned datasets to a multi-sheet Excel workbook.
    Format: professional NGO reporting style.
    """
    path = OUTPUT_DIR / f"ngo_data_report_{datetime.utcnow().strftime('%Y%m%d')}.xlsx"

    with pd.ExcelWriter(path, engine="openpyxl") as writer:
        for table_name, df in clean_data.items():
            sheet_name = table_name[:31]   # Excel sheet name limit
            df.to_excel(writer, sheet_name=sheet_name, index=False)

            # Auto-fit column widths
            ws = writer.sheets[sheet_name]
            for col in ws.columns:
                max_len = max(
                    len(str(col[0].value)) if col[0].value else 0,
                    *[len(str(c.value)) if c.value else 0 for c in col[1:7]]
                )
                ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 50)

        # Add a Summary sheet
        summary_rows = [
            {"Dataset": name, "Rows": len(df), "Columns": len(df.columns),
             "Loaded_At": datetime.utcnow().isoformat()}
            for name, df in clean_data.items()
        ]
        pd.DataFrame(summary_rows).to_excel(
            writer, sheet_name="Summary", index=False)

    logger.info(f"[LOAD:EXCEL] Multi-sheet workbook → {path}")
    return str(path)


# ─────────────────────────────────────────────────────────────
# DESTINATION 3 — SQLite (queryable warehouse, Power BI source)
# ─────────────────────────────────────────────────────────────
def load_sqlite(clean_data: dict) -> str:
    """
    Write all datasets into a SQLite database.
    SQLite is directly connectable from Power BI Desktop.
    In production this would target Azure SQL or PostgreSQL.
    """
    conn = sqlite3.connect(DB_PATH)

    for table_name, df in clean_data.items():
        # Convert boolean columns to int for SQLite compatibility
        bool_cols = df.select_dtypes(include="bool").columns
        df_load = df.copy()
        for col in bool_cols:
            df_load[col] = df_load[col].astype(int)

        # Convert Period columns to string
        period_cols = [c for c in df_load.columns
                       if hasattr(df_load[c], "dt")
                       and str(df_load[c].dtype).startswith("period")]
        for col in period_cols:
            df_load[col] = df_load[col].astype(str)

        df_load.to_sql(table_name, conn, if_exists="replace", index=False)
        logger.info(f"[LOAD:SQLITE] table '{table_name}' → {DB_PATH} ({len(df)} rows)")

    # Create a pipeline_log table
    log_df = pd.DataFrame([{
        "run_id":     datetime.utcnow().strftime("%Y%m%d_%H%M%S"),
        "tables":     ", ".join(clean_data.keys()),
        "total_rows": sum(len(v) for v in clean_data.values()),
        "loaded_at":  datetime.utcnow().isoformat(),
        "status":     "SUCCESS",
    }])
    log_df.to_sql("pipeline_log", conn, if_exists="append", index=False)
    conn.close()

    logger.info(f"[LOAD:SQLITE] All tables loaded → {DB_PATH}")
    return str(DB_PATH)


# ─────────────────────────────────────────────────────────────
# DESTINATION 4 — Summary JSON Report
# ─────────────────────────────────────────────────────────────
def load_summary_report(clean_data: dict, pipeline_meta: dict) -> str:
    """
    Write a summary JSON report for API consumption or dashboard embedding.
    This is what would feed a real-time status widget on a web dashboard.
    """
    report = {
        "pipeline_run": {
            "run_id":     datetime.utcnow().strftime("%Y%m%d_%H%M%S"),
            "timestamp":  datetime.utcnow().isoformat(),
            "status":     "SUCCESS",
            "version":    "2.0",
        },
        "datasets": {},
        "kpis":     {},
    }

    for name, df in clean_data.items():
        report["datasets"][name] = {
            "rows":    len(df),
            "columns": len(df.columns),
            "nulls":   int(df.isnull().sum().sum()),
            "memory_kb": round(df.memory_usage(deep=True).sum() / 1024, 1),
        }

    # Compute summary KPIs
    if "nutrition" in clean_data:
        nut = clean_data["nutrition"]
        report["kpis"]["nutrition"] = {
            "total_screened":      len(nut),
            "sam_count":           int((nut["final_nutrition_status"] == "SAM").sum()),
            "mam_count":           int((nut["final_nutrition_status"] == "MAM").sum()),
            "normal_count":        int((nut["final_nutrition_status"] == "Normal").sum()),
            "sam_rate_pct":        round((nut["final_nutrition_status"] == "SAM").mean() * 100, 1),
            "oedema_count":        int(nut.get("oedema", pd.Series()).sum() or 0),
            "referred_count":      int(nut.get("referred", pd.Series()).sum() or 0),
            "avg_muac_cm":         round(nut["muac_cm"].mean(), 2),
        }

    if "budget" in clean_data:
        bud = clean_data["budget"]
        report["kpis"]["budget"] = {
            "total_projects":      len(bud),
            "total_budget_usd":    round(bud["Budget_USD"].sum(), 2),
            "total_spent_usd":     round(bud["Spent_USD"].sum(), 2),
            "avg_utilisation_pct": round(bud["Utilisation_Rate"].mean() * 100, 1),
            "overbudget_projects": int(bud["Is_Overbudget"].sum()),
            "active_projects":     int((bud["Status"] == "Active").sum()),
        }

    if "beneficiaries" in clean_data:
        ben = clean_data["beneficiaries"]
        report["kpis"]["beneficiaries"] = {
            "total_registered":    len(ben),
            "pct_female":          round((ben["gender"] == "Female").mean() * 100, 1),
            "pct_children":        round(
                ben["age_group"].isin(["0-5","6-17"]).mean() * 100, 1),
            "pct_idp":             round(
                (ben["vulnerability"] == "Idp").mean() * 100, 1),
            "countries":           ben["country"].nunique(),
            "programs":            ben["program_code"].nunique(),
        }

    out_path = REPORTS_DIR / f"pipeline_report_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, default=str)

    logger.info(f"[LOAD:JSON] Summary report → {out_path}")
    return str(out_path)


# ─────────────────────────────────────────────────────────────
# MASTER LOAD ORCHESTRATOR
# ─────────────────────────────────────────────────────────────
def run_load(clean_data: dict, config: dict = None) -> dict:
    """
    Load all clean datasets to all configured destinations.
    Returns paths to all output files.
    """
    logger.info("=" * 60)
    logger.info("LOAD PHASE STARTED")
    logger.info("=" * 60)

    config    = config or {}
    artifacts = {}

    # Always: CSV (already written by transform.py)
    for name, df in clean_data.items():
        csv_path = OUTPUT_DIR / f"{name}_clean.csv"
        df.to_csv(csv_path, index=False)
        artifacts[f"csv_{name}"] = str(csv_path)

    # Parquet for Power BI
    for name, df in clean_data.items():
        try:
            artifacts[f"parquet_{name}"] = load_parquet(df, name)
        except ImportError:
            logger.warning("[LOAD] pyarrow not installed, skipping Parquet")

    # Excel workbook
    try:
        artifacts["excel"] = load_excel(clean_data)
    except Exception as e:
        logger.error(f"[LOAD:EXCEL] Failed: {e}")

    # SQLite database
    try:
        artifacts["sqlite"] = load_sqlite(clean_data)
    except Exception as e:
        logger.error(f"[LOAD:SQLITE] Failed: {e}")

    # JSON summary report
    try:
        artifacts["json_report"] = load_summary_report(clean_data, config)
    except Exception as e:
        logger.error(f"[LOAD:JSON] Failed: {e}")

    logger.info("LOAD PHASE COMPLETE")
    logger.info(f"Artifacts: {list(artifacts.keys())}")
    return artifacts
