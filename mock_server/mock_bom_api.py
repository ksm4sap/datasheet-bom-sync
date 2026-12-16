from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel

app = FastAPI(title="Mock ERP BOM Master API (System B)")

CATALOG_BY_MPN: dict[str, str] = {}
TRANSIENT_FAILURE_COUNTER: dict[str, int] = {}

class BOMItemPayload(BaseModel):
    idempotency_key: str
    mpn: str
    manufacturer: str
    supplier_name: str
    voltage_max_v: float
    current_max_a: float
    temp_min_c: float
    temp_max_c: float
    unit_price: float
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

@app.get("/health")
def health():
    return {"status": "ok", "system": "ERP_BOM_MASTER"}

@app.post("/api/v1/erp/bom-items", status_code=status.HTTP_201_CREATED)
def create_bom_item(
    item: BOMItemPayload,
    x_simulate_503_count: int = Header(default=0),
):
    if x_simulate_503_count > 0:
        attempts = TRANSIENT_FAILURE_COUNTER.get(item.idempotency_key, 0)
        if attempts < x_simulate_503_count:
            TRANSIENT_FAILURE_COUNTER[item.idempotency_key] = attempts + 1
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="ERP database temporarily unavailable",
            )

    composite_mpn = f"{item.mpn.upper()}:{item.manufacturer.upper()}"
    if composite_mpn in CATALOG_BY_MPN:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Duplicate MPN already registered under {CATALOG_BY_MPN[composite_mpn]}",
        )

    sku = f"SKU-{item.component_category[:3]}-{len(CATALOG_BY_MPN) + 1001}"
    CATALOG_BY_MPN[composite_mpn] = sku
    return {"status": "created", "catalog_sku": sku, "mpn": item.mpn}
