from decimal import Decimal
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class RawVendorSpec(BaseModel):
    """System A (Input Contract): Untrusted component spec from Supplier Intake."""
    model_config = ConfigDict(extra="forbid")

    mpn: str = Field(..., pattern=r"^[A-Z0-9][A-Z0-9-./]{2,39}$")
    manufacturer: str = Field(..., min_length=2, max_length=100)
    supplier_name: str = Field(..., min_length=2, max_length=100)
    voltage_value: Decimal = Field(..., gt=Decimal("0"))
    voltage_unit: Literal["mV", "V", "kV"]
    current_value: Decimal = Field(..., ge=Decimal("0"))
    current_unit: Literal["uA", "mA", "A"]
    temp_min_c: Decimal = Field(..., ge=Decimal("-273.15"))
    temp_max_c: Decimal = Field(..., le=Decimal("1000"))
    unit_price: Decimal = Field(..., gt=Decimal("0"))
    currency: Literal["EUR", "USD", "GBP", "CHF"]
    lead_time_days: int = Field(..., ge=0)
    raw_datasheet_text: str | None = Field(default=None, max_length=5000)

    @model_validator(mode="after")
    def validate_temperature_range(self) -> "RawVendorSpec":
        if self.temp_min_c >= self.temp_max_c:
            raise ValueError(
                f"temp_min_c ({self.temp_min_c}) must be strictly less than temp_max_c ({self.temp_max_c})"
            )
        return self

class LLMComponentNotes(BaseModel):
    """Internal AI Sub-Contract: Scoped strictly to qualitative datasheet metadata."""
    model_config = ConfigDict(extra="forbid")

    component_category: Literal[
        "CAPACITOR", "RESISTOR", "IC_MCU", "IC_POWER",
        "CONNECTOR", "SENSOR", "DISCRETE_SEMI", "OTHER"
    ] = "OTHER"
    mounting_type: Literal["SMD", "THROUGH_HOLE", "CHASSIS", "UNKNOWN"] = "UNKNOWN"
    package_code: str | None = Field(default=None, max_length=30)
    rohs_compliant: bool | None = None
    reach_compliant: bool | None = None
    automotive_grade_aec: bool = False
    thermal_or_derating_warnings: list[str] = Field(default_factory=list)
    engineering_summary: str = Field(..., max_length=300)

class BOMLineItem(BaseModel):
    """System B (Output Contract): Standardized record pushed to ERP BOM Master API."""
    model_config = ConfigDict(extra="forbid")

    idempotency_key: str = Field(..., min_length=64, max_length=64)
    mpn: str
    manufacturer: str
    supplier_name: str
    voltage_max_v: Decimal
    current_max_a: Decimal
    temp_min_c: Decimal
    temp_max_c: Decimal
    unit_price: Decimal
    currency: str
    lead_time_days: int
    component_category: str
    mounting_type: str
    package_code: str | None
    rohs_compliant: bool | None
    reach_compliant: bool | None
    automotive_grade_aec: bool
    thermal_or_derating_warnings: list[str]
    engineering_summary: str
