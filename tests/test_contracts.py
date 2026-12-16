import json
from pathlib import Path
from scripts.export_schemas import CONTRACTS_DIR, SCHEMA_MAP

def test_exported_json_schemas_match_pydantic_models():
    for filename, model_cls in SCHEMA_MAP.items():
        schema_path = CONTRACTS_DIR / filename
        assert schema_path.exists(), f"Missing contract file: {schema_path}. Run python scripts/export_schemas.py"

        on_disk = json.loads(schema_path.read_text(encoding="utf-8"))
        expected = model_cls.model_json_schema()
        expected["$schema"] = "https://json-schema.org"

        assert on_disk == expected, (
            f"Contract drift detected in {filename}! Run `python scripts/export_schemas.py` to update."
        )
