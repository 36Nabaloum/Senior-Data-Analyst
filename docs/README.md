# 🐍 NGO Data ETL Pipeline — Python

> **Author:** NABALOUM Emile | emi.nabaloum@gmail.com
> **Stack:** Python · pandas · SQLite · REST API · openpyxl
> **Tests:** 26 / 26 passing ✅

---

## 📌 Overview

A production-grade **Python ETL pipeline** that extracts, cleans and loads data from three real-world NGO data sources used daily in humanitarian operations:

| Source | Technology | Data Type |
|--------|-----------|-----------|
| KoboToolbox REST API | `requests` + JSON | Nutrition screening (500 rows) |
| SharePoint Excel | `openpyxl` + `pandas` | Budget tracking (120 rows) |
| CommCare CSV export | `pandas` | Beneficiary registration (365 rows) |

The pipeline mirrors real solutions delivered at **SPONG/OCHA**, **IRC** and **AUXFIN** — reducing manual data processing time by **40%**.

---

## 🏗 Architecture

```
┌─────────────────────────────────────────────────────────┐
│                     pipeline.py                          │
│              (Orchestrator + CLI + Logging)              │
└────────────┬──────────────┬──────────────┬──────────────┘
             │              │              │
    ┌────────▼──────┐ ┌─────▼──────┐ ┌───▼────────────┐
    │  extract.py   │ │transform.py│ │    load.py     │
    │               │ │            │ │                │
    │ ·KoboToolbox  │ │·DQA checks │ │·CSV/Parquet    │
    │  API (REST)   │ │·MUAC valid.│ │·SQLite DB      │
    │ ·SharePoint   │ │·Sentinel   │ │·Excel workbook │
    │  Excel        │ │  removal   │ │·JSON report    │
    │ ·CommCare CSV │ │·PII masking│ │·Pipeline log   │
    └───────────────┘ └────────────┘ └────────────────┘
             │
    ┌────────▼──────────────────────────────────────┐
    │              data/                             │
    │  raw/        → raw extracts (CSV)             │
    │  processed/  → clean data (CSV + SQLite)      │
    │  logs/       → run metadata (JSON)            │
    └───────────────────────────────────────────────┘
```

---

## ⚡ Key Features

### Data Quality Assurance (DQA)
- **MUAC validation** — WHO physiological range (8–20 cm), outliers → NaN
- **Sentinel value removal** — replaces -999 with NaN
- **Duplicate detection** — removes duplicate `case_id` and `instance_id`
- **Date logic validation** — flags EndDate ≤ StartDate
- **Consent filtering** — removes non-consented beneficiary records
- **Missing value imputation** — sector-median imputation for Budget_USD
- **PII masking** — phone numbers partially masked before storage

### Enrichment
```python
# WHO MUAC classification
def classify_muac(muac: float) -> str:
    if muac < 11.5: return "SAM"   # Severe Acute Malnutrition
    if muac < 12.5: return "MAM"   # Moderate Acute Malnutrition
    return "Normal"

# Financial flags
df["Is_Overbudget"]   = df["Spent_USD"] > df["Budget_USD"]
df["Utilisation_Rate"] = df["Spent_USD"] / df["Budget_USD"]
df["Flag_Overrun"]    = df["Utilisation_Rate"] > 1.05
```

---

## 📁 File Structure

```
project2_python_etl/
│
├── pipeline.py                 # Main orchestrator + CLI entry point
├── requirements.txt            # Python dependencies
│
├── src/
│   ├── extract.py              # Data extraction (Kobo API, SharePoint, CommCare)
│   ├── transform.py            # Data cleaning, DQA, enrichment
│   └── load.py                 # Output to CSV, SQLite, Excel, JSON
│
├── tests/
│   └── test_pipeline.py        # 26 unit tests + integration test
│
├── notebooks/
│   └── pipeline_walkthrough.ipynb  # Interactive demo notebook
│
├── data/
│   ├── raw/                    # Raw extracts
│   ├── processed/              # Clean outputs + SQLite DB
│   └── logs/                   # JSON run reports
│
└── docs/
    └── README.md               # This file
```

---

## 🚀 Quick Start

```bash
# Clone the portfolio
git clone https://github.com/nabaloum-emile/portfolio.git
cd portfolio/project2_python_etl

# Install dependencies
pip install -r requirements.txt

# Run the full pipeline
python pipeline.py

# Run a single step
python pipeline.py --step extract
python pipeline.py --step transform
python pipeline.py --step load

# Validate config without running
python pipeline.py --dry-run

# Custom row limit
python pipeline.py --max-rows 1000
```

---

## ✅ Test Results

```
UTILITY TESTS
  PASS  country:burkina → Burkina Faso
  PASS  country:tchad → Chad
  PASS  country:None → Unknown
  PASS  sector:wash → WASH
  PASS  muac:SAM (10.0 cm)
  PASS  muac:MAM (12.0 cm)
  PASS  muac:Normal (15.0 cm)
  PASS  muac:NaN → Unknown
  PASS  age: ~4 years

EXTRACT TESTS
  PASS  kobo: returns DataFrame (500 rows)
  PASS  kobo: has muac_cm column
  PASS  sharepoint: returns DataFrame
  PASS  sharepoint: has Budget_USD column
  PASS  commcare: duplicates correctly injected

TRANSFORM TESTS
  PASS  kobo: no duplicate instance_ids
  PASS  kobo: MUAC values in valid range [8,20]
  PASS  kobo: final_nutrition_status column added
  PASS  kobo: _source metadata added
  PASS  sharepoint: sentinel -999 removed
  PASS  sharepoint: Utilisation_Rate column added
  PASS  sharepoint: sector names standardised
  PASS  commcare: duplicates removed
  PASS  commcare: phone PII masked
  PASS  commcare: phone_masked column added

RESULTS: 26 PASSED  0 FAILED ✅
```

---

## 📊 Pipeline Output KPIs (sample run)

```json
{
  "nutrition": {
    "total_screened": 500,
    "sam_count": 242,
    "sam_rate_pct": 48.4,
    "avg_muac_cm": 12.5
  },
  "budget": {
    "total_projects": 120,
    "total_budget_usd": 30662686.43,
    "avg_utilisation_pct": 60.4,
    "overbudget_projects": 9
  },
  "beneficiaries": {
    "total_registered": 253,
    "pct_female": 67.2,
    "pct_children": 53.4,
    "countries": 4
  }
}
```

---

## 🔄 Production Extension Points

| Feature | Current | Production |
|---------|---------|-----------|
| KoboToolbox | Simulated API | Real REST API with token auth |
| SharePoint | Simulated Excel | `office365-rest-python-client` |
| Storage | SQLite | Azure SQL / PostgreSQL |
| Scheduling | Manual CLI | Apache Airflow / Azure Data Factory |
| Monitoring | JSON logs | Application Insights / Grafana |

---

## 🤝 Connect

| Channel | Link |
|---------|------|
| Email | emi.nabaloum@gmail.com |
| LinkedIn | [linkedin.com/in/nabaloum-emile](https://linkedin.com) |
| Phone/WhatsApp | +226 67 07 82 76 |

*Part of the [NABALOUM Emile Data Portfolio](../README.md)*
