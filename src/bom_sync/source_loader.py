import json
from pathlib import Path
from pydantic import ValidationError
from bom_sync.schemas import RawVendorSpec
from bom_sync.storage import write_quarantine

def load_raw_specs_from_file(file_path: Path) -> list[dict]:
    """Reads a JSON array of raw component records from System A export."""
    if not file_path.exists():
        raise FileNotFoundError(f"Source file not found: {file_path}")
    data = json.loads(file_path.read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Expected a JSON list of component records from System A.")
    return data

def validate_source_record(
    raw_record: dict,
    quarantine_file: Path,
) -> RawVendorSpec | None:
    """
    Validates a single System A record against RawVendorSpec.
    Returns a typed RawVendorSpec on success, or quarantines and returns None on failure.
    """
    try:
        return RawVendorSpec.model_validate(raw_record)
    except ValidationError as exc:
        write_quarantine(
            file_path=quarantine_file,
            raw_payload=raw_record,
            reason=f"System A validation error: {exc.error_count()} issue(s) - {exc.errors()}",
        )
        return None
