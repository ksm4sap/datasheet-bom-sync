from decimal import Decimal
import pytest
from bom_sync.normalizer import (
    assemble_bom_line_item,
    compute_mpn_idempotency_key,
    normalize_current_to_amps,
    normalize_voltage_to_volts,
)
from bom_sync.schemas import LLMComponentNotes, RawVendorSpec

@pytest.fixture
def base_vendor_spec() -> RawVendorSpec:
    return RawVendorSpec(
        mpn="TPS54302DDCR",
        manufacturer="Texas Instruments",
        supplier_name="Mouser Europe",
        voltage_value=Decimal("3300"),
        voltage_unit="mV",
        current_value=Decimal("250"),
        current_unit="uA",
        temp_min_c=Decimal("-40"),
        temp_max_c=Decimal("125"),
        unit_price=Decimal("1.18"),
        currency="EUR",
        lead_time_days=10,
        raw_datasheet_text="28V 3A synchronous buck converter in SOT-23-6.",
    )

@pytest.mark.parametrize(
    ("value", "unit", "expected_volts"),
    [
        (Decimal("3300"), "mV", Decimal("3.3")),
        (Decimal("500"), "mV", Decimal("0.5")),
        (Decimal("12"), "V", Decimal("12")),
        (Decimal("1.5"), "kV", Decimal("1500")),
    ],
)
def test_normalize_voltage_to_volts(value: Decimal, unit: str, expected_volts: Decimal):
    result = normalize_voltage_to_volts(value, unit)
    assert result == expected_volts

@pytest.mark.parametrize(
    ("value", "unit", "expected_amps"),
    [
        (Decimal("500"), "uA", Decimal("0.0005")),
        (Decimal("250"), "mA", Decimal("0.25")),
        (Decimal("0"), "mA", Decimal("0")),
        (Decimal("3.5"), "A", Decimal("3.5")),
    ],
)
def test_normalize_current_to_amps(value: Decimal, unit: str, expected_amps: Decimal):
    result = normalize_current_to_amps(value, unit)
    assert result == expected_amps

def test_decimal_precision_avoids_float_drift():
    # Classic binary float trap: 0.1 + 0.2 != 0.3, or 3300 * 0.001 = 3.3000000000000003
    result = normalize_voltage_to_volts(Decimal("3300"), "mV")
    assert f"{result:f}" == "3.3"

def test_idempotency_key_is_case_and_whitespace_insensitive(base_vendor_spec: RawVendorSpec):
    variant_spec = base_vendor_spec.model_copy(
        update={
            "mpn": "tps54302ddcr",
            "manufacturer": "  texas instruments  ",
            "unit_price": Decimal("9.99"),  # Price change for same MPN+Mfr still maps to same catalog item
        }
    )

    key_1 = compute_mpn_idempotency_key(base_vendor_spec)
    key_2 = compute_mpn_idempotency_key(variant_spec)

    assert len(key_1) == 64
    assert key_1 == key_2

def test_idempotency_key_differs_for_different_manufacturers(base_vendor_spec: RawVendorSpec):
    alt_mfr_spec = base_vendor_spec.model_copy(update={"manufacturer": "STMicroelectronics"})
    assert compute_mpn_idempotency_key(base_vendor_spec) != compute_mpn_idempotency_key(alt_mfr_spec)

def test_assemble_bom_line_item_preserves_locked_facts(base_vendor_spec: RawVendorSpec):
    ai_notes = LLMComponentNotes(
        component_category="IC_POWER",
        mounting_type="SMD",
        package_code="SOT-23-6",
        rohs_compliant=True,
        reach_compliant=True,
        automotive_grade_aec=False,
        thermal_or_derating_warnings=["Derate output current above 85C"],
        engineering_summary="Synchronous buck converter in SOT-23-6 SMD package.",
    )

    bom_item = assemble_bom_line_item(base_vendor_spec, ai_notes)

    # Verify System A facts were preserved untouched
    assert bom_item.mpn == "TPS54302DDCR"
    assert bom_item.manufacturer == "Texas Instruments"
    assert bom_item.unit_price == Decimal("1.18")
    assert bom_item.currency == "EUR"
    assert bom_item.temp_min_c == Decimal("-40")
    assert bom_item.temp_max_c == Decimal("125")

    # Verify deterministic SI conversions
    assert f"{bom_item.voltage_max_v:f}" == "3.3"
    assert f"{bom_item.current_max_a:f}" == "0.00025"

    # Verify AI metadata merged cleanly
    assert bom_item.component_category == "IC_POWER"
    assert bom_item.package_code == "SOT-23-6"
    assert bom_item.rohs_compliant is True
