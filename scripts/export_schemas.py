import json
from pathlib import Path
from bom_sync.schemas import BOMLineItem, LLMComponentNotes, RawVendorSpec

CONTRACTS_DIR = Path("contracts")

SCHEMA_MAP = {
    "raw_vendor_spec.schema.json": RawVendorSpec,
    "llm_component_notes.schema.json": LLMComponentNotes,
    "bom_line_item.schema.json": BOMLineItem,
}

def export_all_schemas(output_dir: Path = CONTRACTS_DIR) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)

    for filename, model_cls in SCHEMA_MAP.items():
        schema_dict = model_cls.model_json_schema()
        schema_dict["$schema"] = "https://json-schema.org"

        target_path = output_dir / filename
        target_path.write_text(
            json.dumps(schema_dict, indent=2) + "\n",
            encoding="utf-8",
        )
        print(f"Exported {model_cls.__name__} -> {target_path}")

if __name__ == "__main__":
    export_all_schemas()
