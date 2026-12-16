import os
from pathlib import Path
from unittest.mock import MagicMock
from dotenv import load_dotenv

from bom_sync.bom_client import BOMClient
from bom_sync.llm_adapters import GeminiLLMClient, OpenAILLMClient
from bom_sync.pipeline import DatasheetBOMPipeline
from bom_sync.storage import IdempotencyStore

load_dotenv()


class MockLLMClient:
    def extract_structured(self, system_prompt: str, user_prompt: str) -> dict:
        return {
            "component_category": "IC_MCU",
            "mounting_type": "SMD",
            "package_code": "LQFP-48",
            "rohs_compliant": True,
            "reach_compliant": True,
            "automotive_grade_aec": True,
            "thermal_or_derating_warnings": ["Derate clock speed above 105C ambient"],
            "engineering_summary": "AEC-Q100 automotive 32-bit MCU in LQFP-48 SMD package; RoHS/REACH compliant.",
        }


def get_llm_client():
    provider = os.getenv("LLM_PROVIDER", "mock").lower()
    if provider == "gemini":
        return GeminiLLMClient()
    if provider == "openai":
        return OpenAILLMClient()
    return MockLLMClient()


if __name__ == "__main__":
    data_dir = Path("data")
    store = IdempotencyStore(data_dir / "idempotency_store.db")

    base_url = os.getenv("ERP_BOM_BASE_URL", "http://localhost:8000")
    bom_client = BOMClient(base_url=base_url)

    if os.getenv("LLM_PROVIDER", "mock").lower() == "mock":
        bom_client.post_bom_item = MagicMock(return_value="SKU-MCU-2026-4410")

    pipeline = DatasheetBOMPipeline(
        llm_client=get_llm_client(),
        bom_client=bom_client,
        store=store,
        quarantine_dir=data_dir / "quarantine",
    )

    sample_component = {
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

    print(f"Running with LLM_PROVIDER={os.getenv('LLM_PROVIDER', 'mock')}...")
    print("1st Run (New Component):", pipeline.process(sample_component))
    print("2nd Run (Duplicate Check):", pipeline.process(sample_component))
