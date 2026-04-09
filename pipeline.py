"""
pipeline.py — Main ETL Orchestrator
=====================================
Runs the full Extract → Transform → Load pipeline
with structured logging, error handling and run reports.

Usage:
    python pipeline.py                    # full run
    python pipeline.py --step extract     # extract only
    python pipeline.py --step transform   # transform only
    python pipeline.py --step load        # load only
    python pipeline.py --dry-run          # validate config only

Author : NABALOUM Emile | emi.nabaloum@gmail.com
Project: NGO Data ETL Pipeline — Portfolio Project 2
"""

import sys
import json
import logging
import argparse
import traceback
from datetime import datetime
from pathlib import Path

# ── Import pipeline modules ────────────────────────────────────
sys.path.insert(0, str(Path(__file__).resolve().parent))
from src.extract   import run_extract
from src.transform import run_transform
from src.load      import run_load

# ── Logging setup ─────────────────────────────────────────────
LOGS_DIR = Path(__file__).resolve().parent / "data" / "logs"
LOGS_DIR.mkdir(parents=True, exist_ok=True)

log_filename = LOGS_DIR / f"pipeline_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}.log"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    handlers=[
        logging.FileHandler(log_filename, encoding="utf-8"),
        logging.StreamHandler(sys.stdout),
    ]
)
logger = logging.getLogger("pipeline")


# ── Default config ─────────────────────────────────────────────
DEFAULT_CONFIG = {
    # KoboToolbox API
    "kobo_token":    "DEMO_TOKEN",         # replace with real token
    "kobo_form_uid": "aBcDeFgHiJkLmNoP",   # replace with real form UID
    # SharePoint
    "sp_site_url":   "https://myorg.sharepoint.com/sites/DataTeam",
    "sp_file_path":  "/Shared Documents/Budget Tracking 2024.xlsx",
    # CommCare
    "cc_file_path":  None,   # None → use simulated data
    # Pipeline behaviour
    "max_kobo_rows": 500,
    "dry_run":       False,
}


# ══════════════════════════════════════════════════════════════
# MAIN PIPELINE FUNCTION
# ══════════════════════════════════════════════════════════════

def run_pipeline(config: dict = None, step: str = "all") -> dict:
    """
    Execute the full ETL pipeline or a single step.

    Args:
        config: dict with connection parameters
        step:   "all" | "extract" | "transform" | "load"

    Returns:
        dict with run metadata and artifact paths
    """
    config   = config or DEFAULT_CONFIG
    run_id   = datetime.utcnow().strftime("%Y%m%d_%H%M%S")
    run_meta = {
        "run_id":    run_id,
        "step":      step,
        "started":   datetime.utcnow().isoformat(),
        "status":    "RUNNING",
        "artifacts": {},
        "errors":    [],
    }

    logger.info("╔══════════════════════════════════════════════════════╗")
    logger.info("║     NGO DATA ETL PIPELINE v2.0                       ║")
    logger.info("║     Author: NABALOUM Emile | emi.nabaloum@gmail.com  ║")
    logger.info("╚══════════════════════════════════════════════════════╝")
    logger.info(f"Run ID : {run_id}")
    logger.info(f"Step   : {step}")
    logger.info(f"Config : {json.dumps({k: v for k, v in config.items() if 'token' not in k}, indent=2)}")

    if config.get("dry_run"):
        logger.info("[DRY RUN] Config validated. Pipeline not executed.")
        run_meta["status"] = "DRY_RUN"
        return run_meta

    try:
        # ─── EXTRACT ─────────────────────────────────────────
        raw_data = {}
        if step in ("all", "extract"):
            raw_data = run_extract(config)
            run_meta["artifacts"]["raw_rows"] = {
                k: len(v) for k, v in raw_data.items()
            }

        # ─── TRANSFORM ───────────────────────────────────────
        clean_data = {}
        if step in ("all", "transform"):
            if not raw_data:
                # Re-extract if running transform step alone
                raw_data = run_extract(config)
            clean_data = run_transform(raw_data)
            run_meta["artifacts"]["clean_rows"] = {
                k: len(v) for k, v in clean_data.items()
            }

        # ─── LOAD ─────────────────────────────────────────────
        if step in ("all", "load"):
            if not clean_data:
                # Re-run E+T if running load step alone
                raw_data   = run_extract(config)
                clean_data = run_transform(raw_data)
            artifacts = run_load(clean_data, config)
            run_meta["artifacts"]["outputs"] = artifacts

        run_meta["status"]   = "SUCCESS"
        run_meta["finished"] = datetime.utcnow().isoformat()

    except Exception as e:
        run_meta["status"]  = "FAILED"
        run_meta["errors"].append({
            "type":      type(e).__name__,
            "message":   str(e),
            "traceback": traceback.format_exc(),
        })
        logger.error(f"PIPELINE FAILED: {e}")
        logger.debug(traceback.format_exc())

    finally:
        # ── Save run metadata ─────────────────────────────────
        meta_path = LOGS_DIR / f"run_meta_{run_id}.json"
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(run_meta, f, indent=2, default=str)
        logger.info(f"Run metadata → {meta_path}")

        duration = (
            datetime.fromisoformat(run_meta.get("finished", datetime.utcnow().isoformat()))
            - datetime.fromisoformat(run_meta["started"])
        ).total_seconds()

        logger.info("═" * 60)
        logger.info(f"PIPELINE {run_meta['status']} in {duration:.1f}s")
        logger.info("═" * 60)

    return run_meta


# ══════════════════════════════════════════════════════════════
# CLI ENTRY POINT
# ══════════════════════════════════════════════════════════════

def main():
    parser = argparse.ArgumentParser(
        description="NGO Data ETL Pipeline — NABALOUM Emile"
    )
    parser.add_argument(
        "--step",
        choices=["all", "extract", "transform", "load"],
        default="all",
        help="Pipeline step to run (default: all)"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate config only, don't execute"
    )
    parser.add_argument(
        "--max-rows",
        type=int,
        default=500,
        help="Max rows to extract from KoboToolbox (default: 500)"
    )
    args = parser.parse_args()

    config = DEFAULT_CONFIG.copy()
    config["dry_run"]       = args.dry_run
    config["max_kobo_rows"] = args.max_rows

    result = run_pipeline(config=config, step=args.step)

    # Exit with code 1 if pipeline failed
    if result.get("status") == "FAILED":
        sys.exit(1)


if __name__ == "__main__":
    main()
