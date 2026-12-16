import argparse
import os
from collections import Counter
from pathlib import Path
from unittest.mock import MagicMock
from dotenv import load_dotenv

from bom_sync.bom_client import BOMClient, BOMTransientError
from bom_sync.llm_adapters import GeminiLLMClient, OpenAILLMClient
from bom_sync.pipeline import DatasheetBOMPipeline
from bom_sync.source_loader import load_raw_specs_from_file
from bom_sync.storage import IdempotencyStore

load_dotenv()
import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)


class MockLLMClient:
    def extract_structured(self, system_prompt: str, user_prompt: str) -> dict:
        return {
            "component_category": "IC_POWER",
            "mounting_type": "SMD",
            "package_code": "SOT-23-6",
            "rohs_compliant": True,
            "reach_compliant": True,
            "automotive_grade_aec": False,
            "thermal_or_derating_warnings": [],
            "engineering_summary": "Offline mock extraction for batch CLI run.",
        }

def get_llm_client():
    provider = os.getenv("LLM_PROVIDER", "mock").lower()
    if provider == "gemini":
        return GeminiLLMClient()
    if provider == "openai":
        return OpenAILLMClient()
    return MockLLMClient()

def run_batch(input_path: Path, data_dir: Path) -> None:
    records = load_raw_specs_from_file(input_path)
    store = IdempotencyStore(data_dir / "idempotency_store.db")

    base_url = os.getenv("ERP_BOM_BASE_URL", "http://localhost:8000")
    max_retries = int(os.getenv("MAX_RETRIES", "3"))
    bom_client = BOMClient(base_url=base_url, max_retries=max_retries)

    provider = os.getenv("LLM_PROVIDER", "mock").lower()
    if provider == "mock":
        bom_client.post_bom_item = MagicMock(return_value="SKU-MOCK-BATCH-001")
    elif not bom_client.health_check():
        print(f"[ERROR] System B (ERP BOM API) is unreachable at {base_url}.")
        print("Start it first with: uvicorn mock_server.mock_bom_api:app --port 8000")
        return

    pipeline = DatasheetBOMPipeline(
        llm_client=get_llm_client(),
        bom_client=bom_client,
        store=store,
        quarantine_dir=data_dir / "quarantine",
    )

    print(f"=== Datasheet-to-BOM Batch Sync (Provider: {provider} | Records: {len(records)}) ===\n")
    counts: Counter[str] = Counter()

    for idx, record in enumerate(records, start=1):
        mpn_label = record.get("mpn", "<MISSING_MPN>")
        try:
            outcome = pipeline.process(record)
            status = outcome["status"]
            counts[status] += 1
            print(f"[{idx}/{len(records)}] MPN={mpn_label} -> {status} | {outcome}")
        except BOMTransientError as exc:
            counts["FAILED_TRANSIENT"] += 1
            print(f"[{idx}/{len(records)}] MPN={mpn_label} -> FAILED_TRANSIENT | {exc}")

    print("\n=== Batch Summary Report ===")
    print(f"  Total Processed        : {len(records)}")
    print(f"  SYNCED                 : {counts['SYNCED']}")
    print(f"  DUPLICATE_MPN_SKIPPED  : {counts['DUPLICATE_MPN_SKIPPED']}")
    print(f"  QUARANTINED_INVALID    : {counts['QUARANTINED_INVALID']}")
    print(f"  QUARANTINED_ERP_REJECT : {counts['QUARANTINED_ERP_REJECTED']}")
    print(f"  FAILED_TRANSIENT       : {counts['FAILED_TRANSIENT']}")

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Batch sync component datasheets to ERP BOM Master API.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("data/sample_datasheets.json"),
        help="Path to System A JSON batch file (default: data/sample_datasheets.json)",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=Path("data"),
        help="Directory for idempotency SQLite DB and quarantine logs (default: data)",
    )
    args = parser.parse_args()
    run_batch(args.input, args.data_dir)
