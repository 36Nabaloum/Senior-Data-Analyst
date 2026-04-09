"""
test_pipeline.py — Unit Tests
==============================
Tests for extract, transform and load modules.
Run with: pytest tests/ -v

Author : NABALOUM Emile | emi.nabaloum@gmail.com
"""

import sys
import pytest
import numpy as np
import pandas as pd
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.extract   import extract_kobo, extract_sharepoint_excel, extract_commcare_csv
from src.transform import (
    transform_kobo, transform_sharepoint, transform_commcare,
    standardise_country, standardise_sector, classify_muac, calculate_age_years
)


# ════════════════════════════════════════════════════════════════
# UTILITY FUNCTION TESTS
# ════════════════════════════════════════════════════════════════

class TestStandardiseCountry:
    def test_burkina_variants(self):
        assert standardise_country("burkina")      == "Burkina Faso"
        assert standardise_country("Burkina Faso") == "Burkina Faso"
        assert standardise_country("BF")           == "Burkina Faso"

    def test_mali(self):
        assert standardise_country("mali")         == "Mali"
        assert standardise_country("MALI")         == "Mali"

    def test_chad_variants(self):
        assert standardise_country("tchad")        == "Chad"
        assert standardise_country("Chad")         == "Chad"

    def test_unknown_passthrough(self):
        assert standardise_country("Wonderland")   == "Wonderland"

    def test_none_input(self):
        assert standardise_country(None)           == "Unknown"
        assert standardise_country(np.nan)         == "Unknown"


class TestStandardiseSector:
    def test_nutrition_variants(self):
        assert standardise_sector("nutrition") == "Nutrition"
        assert standardise_sector("Nutrition") == "Nutrition"
        assert standardise_sector("NUTRI")     == "Nutrition"

    def test_wash_variants(self):
        assert standardise_sector("wash")      == "WASH"
        assert standardise_sector("water")     == "WASH"
        assert standardise_sector("WASH")      == "WASH"

    def test_protection_variants(self):
        assert standardise_sector("gbv")        == "Protection"
        assert standardise_sector("protection") == "Protection"


class TestClassifyMuac:
    def test_sam(self):
        assert classify_muac(10.0)  == "SAM"
        assert classify_muac(11.4)  == "SAM"

    def test_mam(self):
        assert classify_muac(11.5)  == "MAM"
        assert classify_muac(12.4)  == "MAM"

    def test_normal(self):
        assert classify_muac(12.5)  == "Normal"
        assert classify_muac(15.0)  == "Normal"

    def test_nan(self):
        assert classify_muac(np.nan) == "Unknown"
        assert classify_muac(None)   == "Unknown"


class TestCalculateAge:
    def test_basic_age(self):
        age = calculate_age_years("2020-01-01", "2024-01-01")
        assert abs(age - 4.0) < 0.1

    def test_invalid_dob(self):
        age = calculate_age_years("not-a-date", "2024-01-01")
        assert np.isnan(age)

    def test_none_dob(self):
        age = calculate_age_years(None, "2024-01-01")
        assert np.isnan(age)


# ════════════════════════════════════════════════════════════════
# EXTRACT TESTS
# ════════════════════════════════════════════════════════════════

class TestExtract:
    def test_kobo_returns_dataframe(self):
        df = extract_kobo("DEMO", "DEMO_FORM", max_rows=50)
        assert isinstance(df, pd.DataFrame)
        assert len(df) == 50

    def test_kobo_expected_columns(self):
        df = extract_kobo("DEMO", "DEMO_FORM", max_rows=10)
        expected = ["_id", "country", "region", "muac_cm", "gender",
                    "nutrition_status", "screening_date"]
        for col in expected:
            assert col in df.columns, f"Missing column: {col}"

    def test_kobo_muac_range(self):
        df = extract_kobo("DEMO", "DEMO_FORM", max_rows=200)
        # Raw data may have outliers — check dtype is numeric
        assert pd.api.types.is_numeric_dtype(df["muac_cm"])

    def test_sharepoint_returns_dataframe(self):
        df = extract_sharepoint_excel()
        assert isinstance(df, pd.DataFrame)
        assert len(df) > 0

    def test_sharepoint_expected_columns(self):
        df = extract_sharepoint_excel()
        for col in ["ProjectCode","Sector","Budget_USD","Spent_USD","Status"]:
            assert col in df.columns

    def test_commcare_returns_dataframe(self):
        df = extract_commcare_csv()
        assert isinstance(df, pd.DataFrame)
        assert len(df) > 350   # 350 + duplicates injected

    def test_commcare_has_duplicates(self):
        df = extract_commcare_csv()
        # We injected 15 duplicates
        n_dupes = df.duplicated(subset=["case_id"]).sum()
        assert n_dupes > 0, "Expected injected duplicates not found"


# ════════════════════════════════════════════════════════════════
# TRANSFORM TESTS
# ════════════════════════════════════════════════════════════════

class TestTransformKobo:
    @pytest.fixture
    def raw_df(self):
        return extract_kobo("DEMO", "DEMO_FORM", max_rows=200)

    def test_no_duplicates_after_transform(self, raw_df):
        clean = transform_kobo(raw_df)
        assert clean.duplicated(subset=["instance_id"]).sum() == 0

    def test_muac_in_valid_range(self, raw_df):
        clean = transform_kobo(raw_df)
        valid = clean["muac_cm"].dropna()
        assert (valid >= 8).all() and (valid <= 20).all()

    def test_classification_columns_exist(self, raw_df):
        clean = transform_kobo(raw_df)
        assert "muac_classification"    in clean.columns
        assert "final_nutrition_status" in clean.columns
        assert "age_years"              in clean.columns

    def test_gender_capitalised(self, raw_df):
        clean = transform_kobo(raw_df)
        assert clean["gender"].isin(["Male","Female"]).all()

    def test_pipeline_metadata_added(self, raw_df):
        clean = transform_kobo(raw_df)
        assert "_source"     in clean.columns
        assert "_loaded_at"  in clean.columns
        assert (clean["_source"] == "kobo_api").all()


class TestTransformSharepoint:
    @pytest.fixture
    def raw_df(self):
        return extract_sharepoint_excel()

    def test_sentinel_values_removed(self, raw_df):
        clean = transform_sharepoint(raw_df)
        assert (clean["Spent_USD"] == -999).sum() == 0

    def test_no_null_budget(self, raw_df):
        clean = transform_sharepoint(raw_df)
        assert clean["Budget_USD"].isna().sum() == 0

    def test_utilisation_rate_range(self, raw_df):
        clean = transform_sharepoint(raw_df)
        # Most rates should be 0-2 range (some overruns possible)
        assert (clean["Utilisation_Rate"] >= 0).all()

    def test_computed_columns_exist(self, raw_df):
        clean = transform_sharepoint(raw_df)
        for col in ["Remaining_USD","Utilisation_Rate",
                    "Is_Overbudget","Flag_Overrun","Duration_Days"]:
            assert col in clean.columns

    def test_sector_standardised(self, raw_df):
        clean = transform_sharepoint(raw_df)
        # "nutrition" (lowercase) should become "Nutrition"
        assert "nutrition" not in clean["Sector"].values


class TestTransformCommcare:
    @pytest.fixture
    def raw_df(self):
        return extract_commcare_csv()

    def test_duplicates_removed(self, raw_df):
        clean = transform_commcare(raw_df)
        assert clean.duplicated(subset=["case_id"]).sum() == 0

    def test_no_consent_removed(self, raw_df):
        clean = transform_commcare(raw_df)
        # All remaining rows should have consented
        if "consent_given" in clean.columns:
            assert (clean["consent_given"].str.lower() == "yes").all()

    def test_phone_pii_masked(self, raw_df):
        clean = transform_commcare(raw_df)
        assert "phone_number" not in clean.columns
        assert "phone_masked"  in clean.columns

    def test_metadata_added(self, raw_df):
        clean = transform_commcare(raw_df)
        assert "_source" in clean.columns
        assert (clean["_source"] == "commcare_csv").all()


# ════════════════════════════════════════════════════════════════
# INTEGRATION TEST — Full Pipeline Run
# ════════════════════════════════════════════════════════════════

class TestIntegration:
    def test_full_pipeline_runs(self):
        """End-to-end smoke test: extract → transform → load."""
        from src.extract   import run_extract
        from src.transform import run_transform
        from src.load      import run_load

        config    = {"kobo_token": "DEMO", "kobo_form_uid": "DEMO", "max_kobo_rows": 50}
        raw_data  = run_extract(config)
        assert len(raw_data) == 3

        clean_data = run_transform(raw_data)
        assert len(clean_data) == 3

        artifacts = run_load(clean_data, config)
        assert len(artifacts) > 0

        # All clean DataFrames should have pipeline metadata
        for name, df in clean_data.items():
            assert "_source"   in df.columns, f"Missing _source in {name}"
            assert "_loaded_at" in df.columns, f"Missing _loaded_at in {name}"

    def test_pipeline_handles_empty_source(self):
        """Pipeline should not crash if one source returns empty DataFrame."""
        from src.transform import run_transform
        raw_data = {
            "kobo":       extract_kobo("DEMO","DEMO", max_rows=20),
            "sharepoint": pd.DataFrame(),    # empty
            "commcare":   extract_commcare_csv(),
        }
        # Should not raise
        clean_data = run_transform(raw_data)
        assert "nutrition"    in clean_data
        assert "beneficiaries" in clean_data
