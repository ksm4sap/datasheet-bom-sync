System Flow & Trust Boundaries
+-----------------------------------------------------------------------------------+

| TRUST BOUNDARY 1: EXTERNAL / UNTRUSTED VENDOR ZONE                                |
|                                                                                   |
|   [System A: Component Engineering / Supplier Intake]                             |
|          |                                                                        |
|          |  RawVendorSpec JSON (Contains untrusted `raw_datasheet_text`)          |
+----------|------------------------------------------------------------------------+
           |
===========|==================  [ BOUNDARY CROSSING: INGESTION GATE ]  =============
           v
+-----------------------------------------------------------------------------------+

| TRUST BOUNDARY 2: INTERNAL DETERMINISTIC APPLICATION ZONE (Trusted Compute)       |
|                                                                                   |
|   [1. Input Schema & Range Validator (Pydantic)]                                  |
|          |--(Invalid / temp_min >= temp_max)--> [Quarantine: invalid_specs.jsonl] |
|          v (Valid)                                                                |
|   [2. MPN Idempotency Check (SHA-256 SQLite Store)]                               |
|          |--(Duplicate MPN+Mfr)---------------> [Return Cached Catalog SKU]       |
|          v (New Component)                                                        |
|   [3. Deterministic SI Unit Normalizer & Fact Locker]                             |
|          |  • Converts mV/kV -> V and uA/mA -> A using Python Decimal             |
|          |  • Locks immutable MPN, Manufacturer, Price, Temp & SI ratings         |
|          |                                                                        |
|          +-----------------------+                                                |
|          | (Hard Specs Held)     | (Only `raw_datasheet_text` isolated in XML)    |
|          |                       v                                                |
|          |      ===========  [ BOUNDARY CROSSING: EXTERNAL AI API ]  ===========  |
|          |      | TRUST BOUNDARY 3: UNTRUSTED LLM GENERATION ZONE              |  |
|          |      |   [4. LLM Component Metadata Extractor]                      |  |
|          |      |      • Extracts category, mounting, package, RoHS/REACH, AEC |  |
|          |      |      • Zero access to MPN/ratings/prices; XML sandboxed      |  |
|          |      ================================================================  |
|          |                       |                                                |
|          |                       v (Structured `LLMComponentNotes` JSON)          |
|          |      [5. Post-LLM Guardrail & BOM Item Assembler]                      |
|          +----->   • Validates LLM JSON against `LLMComponentNotes`               |
|                    • Merges locked MPN/SI ratings + AI classifications              |
|                    • Validates complete `BOMLineItem` output schema               |
+----------------------------------|------------------------------------------------+
                                   |
===================================|==  [ BOUNDARY CROSSING: ERP BOM API GATE ]  ====
                                   v
+-----------------------------------------------------------------------------------+

| TRUST BOUNDARY 4: ENTERPRISE SYSTEM OF RECORD (System B)                          |
|                                                                                   |
|   [6. Resilient BOM HTTP Client] ---> POST /api/v1/erp/bom-items                  |
|          |--(201 Created)-----------> Record Catalog SKU in Idempotency Store     |
|          |--(429 / 502 / 503)-------> Exponential Backoff Retry (Max 3)           |
|          |--(400 / 409 / 422)-------> [Quarantine: erp_rejected.jsonl]            |
+-----------------------------------------------------------------------------------+
