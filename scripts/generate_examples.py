import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import json
import os
import shutil
from unittest.mock import MagicMock
from dotenv import load_dotenv
from fastapi.testclient import TestClient

from bom_sync.bom_client import BOMClient, BOMRejectedError
from bom_sync.llm_adapters import GeminiLLMClient, OpenAILLMClient
from bom_sync.llm_extractor import extract_component_metadata
from bom_sync.normalizer import assemble_bom_line_item
from bom_sync.pipeline import DatasheetBOMPipeline
from bom_sync.schemas import BOMLineItem, RawVendorSpec
from bom_sync.storage import IdempotencyStore
from mock_server.mock_bom_api import CATALOG_BY_MPN, app

load_dotenv()
EXAMPLES_DIR = Path("examples")


class DeterministicDemoLLM:
    def extract_structured(self, system_prompt: str, user_prompt: str) -> dict:
        return {
            "component_category": "IC_MCU",
            "mounting_type": "SMD",
            "package_code": "LQFP-48",
            "rohs_compliant": True,
            "reach_compliant": True,
            "automotive_grade_aec": True,
            "thermal_or_derating_warnings": [
                "Derate maximum clock frequency above 105C ambient"
            ],
            "engineering_summary": "AEC-Q100 Grade 1 32-bit Arm Cortex-M4 MCU in LQFP-48 SMD; RoHS/REACH compliant.",
        }


def get_llm_client():
    provider = os.getenv("LLM_PROVIDER", "mock").lower()
    if provider == "gemini":
        return GeminiLLMClient()
    if provider == "openai":
        return OpenAILLMClient()
    return DeterministicDemoLLM()


def build_in_memory_bom_client() -> BOMClient:
    """Routes BOMClient HTTP calls to FastAPI TestClient without altering global httpx.Client."""
    test_http = TestClient(app)
    client = BOMClient(base_url="http://mock-erp.local")

    def post_via_asgi(item: BOMLineItem) -> str:
        resp = test_http.post("/api/v1/erp/bom-items", json=item.model_dump(mode="json"))
        if resp.status_code in (200, 201):
            return resp.json()["catalog_sku"]
        raise BOMRejectedError(f"ERP rejected ({resp.status_code}): {resp.text}")

    client.post_bom_item = post_via_asgi  # type: ignore[method-assign]
    return client


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str) + "\n", encoding="utf-8")
    print(f"Created: {path}")


def generate_all_examples() -> None:
    CATALOG_BY_MPN.clear()
    llm_client = get_llm_client()
    provider = os.getenv("LLM_PROVIDER", "mock")

    valid_raw_input = {
        "mpn": "STM32G431CBU6",
        "manufacturer": "STMicroelectronics",
        "supplier_name": "Mouser Europe",
        "voltage_value": "3300",
        "voltage_unit": "mV",
        "current_value": "500",
        "current_unit": "uA",
        "temp_min_c": "-40",
        "temp_max_c": "125",
        "unit_price": "2.48",
        "currency": "EUR",
        "lead_time_days": 14,
        "raw_datasheet_text": (
            "32-bit Arm Cortex-M4 MCU, LQFP-48 SMD, AEC-Q100 Grade 1, "
            "RoHS & REACH compliant. Derate clock frequency above 105C ambient."
        ),
    }

    # 1. LLM Extraction Result
    raw_spec = RawVendorSpec.model_validate(valid_raw_input)
    ai_notes = extract_component_metadata(raw_spec.raw_datasheet_text, llm_client)

    write_json(
        EXAMPLES_DIR / "01_llm_extraction_result.json",
        {
            "description": "Isolated LLM qualitative extraction validated against LLMComponentNotes contract",
            "llm_provider": provider,
            "sandboxed_input_sent_to_llm": f"<datasheet_text>\n{raw_spec.raw_datasheet_text}\n</datasheet_text>",
            "validated_llm_output": ai_notes.model_dump(mode="json"),
        },
    )

    # 2. Destination / Mock ERP BOM API Result (201 Created)
    bom_item = assemble_bom_line_item(raw_spec, ai_notes)
    bom_client = build_in_memory_bom_client()
    catalog_sku = bom_client.post_bom_item(bom_item)

    write_json(
        EXAMPLES_DIR / "02_destination_erp_bom_result.json",
        {
            "description": "System B (ERP BOM Master API) outbound payload and 201 Created response",
            "endpoint": "POST /api/v1/erp/bom-items",
            "request_payload_bom_line_item": bom_item.model_dump(mode="json"),
            "destination_response": {
                "http_status": 201,
                "status": "created",
                "catalog_sku": catalog_sku,
                "mpn": bom_item.mpn,
            },
        },
    )

    # 3. Error Evidence for 3 Distinct Failure Cases
    temp_dir = Path("temp_examples_run")
    shutil.rmtree(temp_dir, ignore_errors=True)
    temp_dir.mkdir(exist_ok=True)
    store = IdempotencyStore(temp_dir / "temp_idempotency.db")

    pipeline = DatasheetBOMPipeline(
        llm_client=llm_client,
        bom_client=bom_client,
        store=store,
        quarantine_dir=temp_dir / "quarantine",
        evidence_path=temp_dir / "run_evidence.jsonl",
    )

    # Failure Case A: System A Input Validation Error
    bad_input = {
        **valid_raw_input,
        "mpn": "BAD-SPEC-001",
        "voltage_value": "-12",
        "temp_min_c": "125",
        "temp_max_c": "40",
    }
    outcome_invalid_input = pipeline.process(bad_input)

    # Failure Case B: Destination ERP Rejection (HTTP 409 Duplicate MPN)
    outcome_erp_conflict = pipeline.process(valid_raw_input)

    # Failure Case C: Malformed LLM Output
    broken_llm = MagicMock()
    broken_llm.extract_structured.return_value = {
        "component_category": "HALLUCINATED_CATEGORY",
        "mounting_type": "UNKNOWN",
        "engineering_summary": "Invalid category enum returned by model.",
    }
    pipeline.llm_client = broken_llm
    outcome_bad_llm = pipeline.process({**valid_raw_input, "mpn": "STM32G474RET6"})

    invalid_log_lines = (temp_dir / "quarantine" / "invalid_specs.jsonl").read_text(encoding="utf-8").strip().splitlines()
    rejected_log_lines = (temp_dir / "quarantine" / "erp_rejected.jsonl").read_text(encoding="utf-8").strip().splitlines()

    write_json(
        EXAMPLES_DIR / "03_error_evidence_failure_cases.json",
        {
            "description": "Recorded failure evidence across input validation, ERP 409 conflict, and malformed LLM output",
            "failure_case_1_invalid_source_spec": {
                "pipeline_outcome": outcome_invalid_input,
                "quarantine_file": "data/quarantine/invalid_specs.jsonl",
                "quarantine_record": json.loads(invalid_log_lines[0]),
            },
            "failure_case_2_erp_409_conflict": {
                "pipeline_outcome": outcome_erp_conflict,
                "quarantine_file": "data/quarantine/erp_rejected.jsonl",
                "quarantine_record": json.loads(rejected_log_lines[0]),
            },
            "failure_case_3_malformed_llm_output": {
                "pipeline_outcome": outcome_bad_llm,
                "quarantine_file": "data/quarantine/invalid_specs.jsonl",
                "quarantine_record": json.loads(invalid_log_lines[1]),
            },
        },
    )

    shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    generate_all_examples()
