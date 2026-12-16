# Component Datasheet Parser to Procurement & BOM Sync

A production-oriented, deterministic-first integration pipeline that ingests unstructured vendor component specifications (**System A**), normalizes electrical units in Python, extracts qualitative datasheet metadata via an LLM, and syncs deduplicated records to an ERP Bill of Materials (BOM) Master API (**System B**).

---

## 1. Two-System Architecture & Trust Boundaries

```text
[System A: Supplier Intake] 
       │  RawVendorSpec JSON (Untrusted)
       ▼
┌─────────────────────────────────────────────────────────────┐
│ TRUSTED DETERMINISTIC PIPELINE (src/bom_sync/)              │
│  1. Pydantic Schema & Temp Range Gate ──► invalid_specs.jsonl│
│  2. SHA-256 (MPN + Mfr) Idempotency   ──► Skip if SYNCED    │
│  3. Decimal SI Unit Normalizer (mV→V, uA→A) & Fact Locker   │
│  4. XML-Sandboxed LLM Extractor ◄──► [External LLM API]     │
│  5. Post-LLM Validation & BOMLineItem Assembly              │
└──────┬──────────────────────────────────────────────────────┘
       │  BOMLineItem JSON (Validated)
       ▼
[System B: ERP BOM Master API] (POST /api/v1/erp/bom-items)
  ├── 201 Created ──► Record Catalog SKU in SQLite Store
  ├── 429 / 503   ──► Exponential Backoff Retry (Max 3)
  └── 400/409/422 ──► Quarantine to erp_rejected.jsonl
```

### System Contracts
* **System A Input (`RawVendorSpec`):** Strict Pydantic model enforcing MPN regex patterns, positive pricing, supported currencies (`EUR`, `USD`, `GBP`, `CHF`), and physical temperature sanity (`temp_min_c < temp_max_c`).
* **Internal AI Sub-Contract (`LLMComponentNotes`):** Scoped exclusively to qualitative text (`component_category`, `mounting_type`, `package_code`, `rohs_compliant`, `reach_compliant`, `automotive_grade_aec`, `thermal_or_derating_warnings`).
* **System B Output (`BOMLineItem`):** Auditable ERP catalog record combining immutable System A facts, SI-normalized ratings, and validated AI metadata.

---

## 2. Deterministic Code vs. LLM Division of Labor

| Responsibility | Execution Layer | Rationale |
| :--- | :--- | :--- |
| **MPN & Price Preservation** | **Deterministic Python** | Prevents hallucinated part numbers or altered vendor quotes. |
| **SI Unit Conversion (`mV→V`, `uA→A`)** | **Deterministic Python (`Decimal`)** | Eliminates floating-point drift and LLM arithmetic errors. |
| **Deduplication (`MPN + Manufacturer`)** | **Deterministic Python (SQLite SHA-256)** | Blocks duplicate catalog entries before incurring LLM or API costs. |
| **API Retries & Error Routing** | **Deterministic Python (`httpx`)** | Retries transient `429`/`5xx` outages while isolating permanent `409`/`422` conflicts. |
| **Category, Package & RoHS Extraction** | **LLM (`llm_extractor.py`)** | Interprets unstructured datasheet prose wrapped in `<datasheet_text>` XML tags. |

---

## 3. Quickstart Setup

### 1. Create Virtual Environment & Install Editable Package
```bash
python -m venv .venv

# Windows (PowerShell):
.venv\Scripts\activate

# macOS / Linux:
source .venv/bin/activate

pip install -e ".[dev]"
```

### 2. Run Offline Demo
```bash
python demo_run.py
```

### 3. Run Automated Test Suite
```bash
pytest
```

### 4. (Optional) Start Local Mock ERP Server
```bash
uvicorn mock_server.mock_bom_api:app --reload --port 8000
```
