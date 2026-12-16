import hashlib
from decimal import Decimal
from bom_sync.schemas import BOMLineItem, LLMComponentNotes, RawVendorSpec

def _clean_decimal(val: Decimal) -> Decimal:
    """Strips trailing zeros without switching to scientific notation ('1E+1')."""
    normalized = val.normalize()
    return Decimal(f"{normalized:f}")

def normalize_voltage_to_volts(value: Decimal, unit: str) -> Decimal:
    """Deterministically converts voltage to Volts (V) without float drift."""
    return _clean_decimal(value * VOLTAGE_MULTIPLIERS[unit])

def normalize_current_to_amps(value: Decimal, unit: str) -> Decimal:
    """Deterministically converts current to Amperes (A) without float drift."""
    return _clean_decimal(value * CURRENT_MULTIPLIERS[unit])


VOLTAGE_MULTIPLIERS: dict[str, Decimal] = {
    "mV": Decimal("0.001"),
    "V": Decimal("1"),
    "kV": Decimal("1000"),
}

CURRENT_MULTIPLIERS: dict[str, Decimal] = {
    "uA": Decimal("0.000001"),
    "mA": Decimal("0.001"),
    "A": Decimal("1"),
}

def compute_mpn_idempotency_key(raw: RawVendorSpec) -> str:
    """Generates a 64-char SHA-256 key uniquely identifying (MPN + Manufacturer)."""
    fingerprint = f"{raw.mpn.strip().upper()}:{raw.manufacturer.strip().upper()}"
    return hashlib.sha256(fingerprint.encode("utf-8")).hexdigest()

def normalize_voltage_to_volts(value: Decimal, unit: str) -> Decimal:
    """Deterministically converts voltage to Volts (V) without float drift."""
    return (value * VOLTAGE_MULTIPLIERS[unit]).normalize()

def normalize_current_to_amps(value: Decimal, unit: str) -> Decimal:
    """Deterministically converts current to Amperes (A) without float drift."""
    return (value * CURRENT_MULTIPLIERS[unit]).normalize()

def assemble_bom_line_item(
    raw: RawVendorSpec,
    ai_notes: LLMComponentNotes,
) -> BOMLineItem:
    """
    Merges locked System A facts, deterministic SI units, and validated LLM metadata
    into the final System B output contract.
    """
    return BOMLineItem(
        idempotency_key=compute_mpn_idempotency_key(raw),
        mpn=raw.mpn,
        manufacturer=raw.manufacturer,
        supplier_name=raw.supplier_name,
        voltage_max_v=normalize_voltage_to_volts(raw.voltage_value, raw.voltage_unit),
        current_max_a=normalize_current_to_amps(raw.current_value, raw.current_unit),
        temp_min_c=raw.temp_min_c,
        temp_max_c=raw.temp_max_c,
        unit_price=raw.unit_price,
        currency=raw.currency,
        lead_time_days=raw.lead_time_days,
        component_category=ai_notes.component_category,
        mounting_type=ai_notes.mounting_type,
        package_code=ai_notes.package_code,
        rohs_compliant=ai_notes.rohs_compliant,
        reach_compliant=ai_notes.reach_compliant,
        automotive_grade_aec=ai_notes.automotive_grade_aec,
        thermal_or_derating_warnings=ai_notes.thermal_or_derating_warnings,
        engineering_summary=ai_notes.engineering_summary,
    )
