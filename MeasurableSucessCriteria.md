
Measurable Success Criteria & Scope Limits


Measurable Success Criteria


Metric Category	Target KPI	Verification Method
MPN & Rating Integrity	100% exact preservation of mpn, unit_price, and Decimal-converted SI ratings (voltage_max_v, current_max_a).	Automated post-assembly assertions & test_normalizer.py.
Catalog Deduplication	0% duplicate (mpn + manufacturer) entries pushed to ERP on repeated ingestion runs.	Replay test suite against SQLite idempotency store.
Quarantine Gate Efficiency	100% of records with missing MPNs, invalid units, or temp_min_c >= temp_max_c quarantined in < 50 ms with $0 LLM spend.	Negative schema/domain tests in test_pipeline.py.
Output Contract Compliance	100% of dispatched records conform to BOMLineItem JSON Schema (0 HTTP 422 schema rejections).	Pre-dispatch Pydantic validation gate.
API Fault Resilience	> 95% recovery on transient HTTP 503/429 ERP API errors via bounded exponential backoff.	Fault-injection tests against mock ERP server.


Scope Limits (Out of Scope)

• No Raw PDF / Table OCR: System A supplies pre-extracted text in raw_datasheet_text; parsing multi-page PDF schematics, graphs, or pinout tables is out of scope.
• No Parametric Cross-Reference / Part Substitution: The pipeline normalizes a specific MPN rather than recommending drop-in replacement parts from alternate manufacturers.
• No Live Distributor Inventory / Pricing Queries: Does not query external distributor APIs (e.g., DigiKey, Mouser) for real-time stock levels.
• No Currency Conversion: Preserves the supplier's quoted currency (EUR, USD, etc.) without performing FX rate lookups.
