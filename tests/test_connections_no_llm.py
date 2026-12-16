from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient
from bom_sync.bom_client import BOMClient
from bom_sync.normalizer import assemble_bom_line_item
from bom_sync.schemas import LLMComponentNotes
from bom_sync.source_loader import load_raw_specs_from_file, validate_source_record
from mock_server.mock_bom_api import CATALOG_BY_MPN, app

def test_system_a_and_b_end_to_end_without_llm(tmp_path: Path):
    CATALOG_BY_MPN.clear()

    records = load_raw_specs_from_file(Path("data/sample_datasheets.json"))
    assert len(records) == 2

    quarantine_file = tmp_path / "invalid_specs.jsonl"
    valid_specs = []
    for rec in records:
        parsed = validate_source_record(rec, quarantine_file)
        if parsed is not None:
            valid_specs.append(parsed)

    assert len(valid_specs) == 1
    assert quarantine_file.exists()

    stub_ai_notes = LLMComponentNotes(
        component_category="IC_POWER",
        mounting_type="SMD",
        package_code="SOT-23-6",
        rohs_compliant=True,
        reach_compliant=True,
        automotive_grade_aec=False,
        thermal_or_derating_warnings=[],
        engineering_summary="Stub summary for deterministic connection test.",
    )
    bom_item = assemble_bom_line_item(valid_specs[0], stub_ai_notes)
    assert str(bom_item.voltage_max_v) == "28"

    with patch("bom_sync.bom_client.httpx.Client", side_effect=lambda *a, **kw: TestClient(app)):
        client = BOMClient(base_url="http://testserver")
        assert client.health_check() is True
        sku = client.post_bom_item(bom_item)

    assert sku == "SKU-IC_-1001"
