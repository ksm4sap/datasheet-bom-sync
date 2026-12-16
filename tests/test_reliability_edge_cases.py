import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import httpx
import pytest
from fastapi.testclient import TestClient

from bom_sync.bom_client import BOMClient, BOMTransientError
from bom_sync.pipeline import DatasheetBOMPipeline
from bom_sync.storage import IdempotencyStore
from mock_server.mock_bom_api import CATALOG_BY_MPN, TRANSIENT_FAILURE_COUNTER, app

@pytest.fixture(autouse=True)
def reset_state():
    CATALOG_BY_MPN.clear()
    TRANSIENT_FAILURE_COUNTER.clear()

@pytest.fixture
def valid_spec() -> dict:
    return {
        "mpn": "SN74LVC1G125DBVR",
        "manufacturer": "Texas Instruments",
        "supplier_name": "Mouser Europe",
        "voltage_value": "3300",
        "voltage_unit": "mV",
        "current_value": "32",
        "current_unit": "mA",
        "temp_min_c": "-40",
        "temp_max_c": "125",
        "unit_price": "0.14",
        "currency": "EUR",
        "lead_time_days": 5,
        "raw_datasheet_text": "Single bus buffer gate with 3-state output, SOT-23-5 SMD, RoHS compliant.",
    }

def build_pipeline(tmp_path: Path, llm_mock, extra_headers: dict | None = None) -> DatasheetBOMPipeline:
    patcher = patch(
        "bom_sync.bom_client.httpx.Client",
        side_effect=lambda *a, **kw: TestClient(app, headers=extra_headers or {}),
    )
    patcher.start()
    return DatasheetBOMPipeline(
        llm_client=llm_mock,
        bom_client=BOMClient(base_url="http://testserver", max_retries=2),
        store=IdempotencyStore(tmp_path / "idempotency.db"),
        quarantine_dir=tmp_path / "quarantine",
    )

def test_missing_required_fields_quarantined(tmp_path: Path):
    llm = MagicMock()
    pipeline = build_pipeline(tmp_path, llm)

    # Missing mpn, voltage_value, and unit_price
    incomplete_payload = {"manufacturer": "Murata", "supplier_name": "DigiKey"}
    result = pipeline.process(incomplete_payload)

    assert result["status"] == "QUARANTINED_INVALID"
    assert "user_message" in result
    llm.extract_structured.assert_not_called()

def test_invalid_data_types_quarantined(tmp_path: Path, valid_spec: dict):
    llm = MagicMock()
    pipeline = build_pipeline(tmp_path, llm)

    bad_types = {**valid_spec, "voltage_value": "not-a-number", "lead_time_days": "two-weeks"}
    result = pipeline.process(bad_types)

    assert result["status"] == "QUARANTINED_INVALID"
    llm.extract_structured.assert_not_called()

def test_malformed_llm_output_quarantines_without_crashing(tmp_path: Path, valid_spec: dict):
    llm = MagicMock()
    # LLM returns invalid category and violates max_length=300 on engineering_summary
    llm.extract_structured.return_value = {
        "component_category": "UNKNOWN_HALLUCINATED_TYPE",
        "mounting_type": "FLYING_LEADS",
        "engineering_summary": "X" * 450,
    }
    pipeline = build_pipeline(tmp_path, llm)

    result = pipeline.process(valid_spec)

    assert result["status"] == "QUARANTINED_LLM_INVALID"
    assert "AI metadata validation failed" in result["user_message"]
    assert (tmp_path / "quarantine" / "invalid_specs.jsonl").exists()

def test_api_persistent_503_exhausts_retries_and_quarantines(tmp_path: Path, valid_spec: dict):
    llm = MagicMock()
    llm.extract_structured.return_value = {
        "component_category": "DISCRETE_SEMI",
        "mounting_type": "SMD",
        "package_code": "SOT-23-5",
        "rohs_compliant": True,
        "reach_compliant": True,
        "automotive_grade_aec": False,
        "thermal_or_derating_warnings": [],
        "engineering_summary": "Single bus buffer gate in SOT-23-5 SMD package.",
    }
    # Fail 5 times when max_retries=2 (3 total attempts)
    pipeline = build_pipeline(tmp_path, llm, extra_headers={"x-simulate-503-count": "5"})

    with patch("bom_sync.bom_client.time.sleep"):
        result = pipeline.process(valid_spec)

    assert result["status"] == "FAILED_API_UNAVAILABLE"
    assert "temporarily unavailable" in result["user_message"].lower()

def test_duplicate_input_case_whitespace_variant_skipped(tmp_path: Path, valid_spec: dict):
    llm = MagicMock()
    llm.extract_structured.return_value = {
        "component_category": "DISCRETE_SEMI",
        "mounting_type": "SMD",
        "package_code": "SOT-23-5",
        "rohs_compliant": True,
        "reach_compliant": True,
        "automotive_grade_aec": False,
        "thermal_or_derating_warnings": [],
        "engineering_summary": "Single bus buffer gate in SOT-23-5 SMD package.",
    }
    pipeline = build_pipeline(tmp_path, llm)

    first = pipeline.process(valid_spec)
    duplicate_variant = {
        **valid_spec,
        "mpn": "SN74LVC1G125DBVR",
        "manufacturer": "  TEXAS INSTRUMENTS ",
        "unit_price": "0.19",
    }
    second = pipeline.process(duplicate_variant)

    assert first["status"] == "SYNCED"
    ###

    ####
    assert second["status"] == "DUPLICATE_MPN_SKIPPED"
    assert second["catalog_sku"] == first["catalog_sku"]
    assert llm.extract_structured.call_count == 1
