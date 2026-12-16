## Day 1: choose the problem and define contracts
    Use Case :
         Component Datasheet Parser to Procurement & BOM Sync
    Source and destination systems :
        System A : Supplier Intake file 
        System B : The ERP Master Catalog
    The input, LLM, and output contracts 
        1. Input : contracts/raw_vendor_spec.schema.json
        2. LLM : contracts/llm_component_notes.schema.json
        3. Output : contracts/bom_line_item.schema.json
    Agents.md : c:\Ironhack Bootcamp\Week 3\datasheet-bom-sync\agents.md
    Measurable success criteria and scope limits :c:\Ironhack Bootcamp\Week 3\datasheet-bom-sync\MeasurableSucessCriteria.md
        1. MPN & SI Integrity
            100% Exact Match
        2.MPN Deduplication
            0% Duplicate SKUs               
        3.Quarantine Gate
            < 50 ms / $0 LLM            
        4.Output Compliance
            100% BOMLineItem
        5. API Fault Recovery
            > 95% on 429/503
            
    System flow and identify trust boundaries : 
    wo-System Architecture & Trust Boundaries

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

## Day 2: Design the integration
            
        