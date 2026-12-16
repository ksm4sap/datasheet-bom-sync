import logging
from pathlib import Path
from pydantic import ValidationError

from bom_sync.bom_client import BOMClient, BOMRejectedError, BOMTransientError
from bom_sync.llm_extractor import LLMClientProtocol, extract_component_metadata
from bom_sync.normalizer import assemble_bom_line_item, compute_mpn_idempotency_key
from bom_sync.schemas import RawVendorSpec
from bom_sync.storage import IdempotencyStore, record_run_evidence, write_quarantine

logger = logging.getLogger("bom_sync.pipeline")

class DatasheetBOMPipeline:
    def __init__(
        self,
        llm_client: LLMClientProtocol,
        bom_client: BOMClient,
        store: IdempotencyStore,
        quarantine_dir: Path,
        evidence_path: Path | None = None,
    ):
        self.llm_client = llm_client
        self.bom_client = bom_client
        self.store = store
        self.invalid_path = quarantine_dir / "invalid_specs.jsonl"
        self.rejected_path = quarantine_dir / "erp_rejected.jsonl"
        self.evidence_path = evidence_path or (quarantine_dir.parent / "run_evidence.jsonl")

    def _finalize(self, mpn: str, outcome: dict) -> dict:
        record_run_evidence(self.evidence_path, mpn=mpn, outcome=outcome)
        return outcome

    def process(self, raw_payload: dict) -> dict:
        mpn_label = str(raw_payload.get("mpn", "<MISSING_MPN>"))

        # 1. Trust Boundary 1 -> 2: Validate System A Input Contract
        try:
            raw_spec = RawVendorSpec.model_validate(raw_payload)
        except ValidationError as exc:
            first_err = exc.errors()[0]
            field = ".".join(str(loc) for loc in first_err["loc"])
            user_msg = f"Invalid component input at '{field}': {first_err['msg']}. Fix source quote and re-submit."
            logger.warning("QUARANTINED_INVALID mpn=%s reason=%s", mpn_label, user_msg)
            write_quarantine(self.invalid_path, raw_payload, user_msg)
            return self._finalize(mpn_label, {
                "status": "QUARANTINED_INVALID",
                "mpn": mpn_label,
                "user_message": user_msg,
                "error_count": exc.error_count(),
            })

        # 2. MPN Idempotency Check
        idem_key = compute_mpn_idempotency_key(raw_spec)
        existing_sku = self.store.get_catalog_sku(idem_key)
        if existing_sku:
            user_msg = f"Component {raw_spec.mpn} ({raw_spec.manufacturer}) is already synced under {existing_sku}."
            logger.info("DUPLICATE_MPN_SKIPPED mpn=%s sku=%s", raw_spec.mpn, existing_sku)
            return self._finalize(raw_spec.mpn, {
                "status": "DUPLICATE_MPN_SKIPPED",
                "mpn": raw_spec.mpn,
                "catalog_sku": existing_sku,
                "user_message": user_msg,
            })

        # 3. Trust Boundary 2 -> 3: Isolated LLM Metadata Extraction
        try:
            ai_notes = extract_component_metadata(raw_spec.raw_datasheet_text, self.llm_client)
        except ValidationError as exc:
            user_msg = f"AI metadata validation failed for {raw_spec.mpn}: {exc.error_count()} schema violation(s)."
            logger.error("QUARANTINED_LLM_INVALID mpn=%s errors=%s", raw_spec.mpn, exc.errors())
            write_quarantine(self.invalid_path, raw_payload, user_msg)
            return self._finalize(raw_spec.mpn, {
                "status": "QUARANTINED_LLM_INVALID",
                "mpn": raw_spec.mpn,
                "user_message": user_msg,
            })

        # 4. Deterministic SI Unit Conversion & BOM Line Item Assembly
        bom_item = assemble_bom_line_item(raw_spec, ai_notes)

        # 5. Trust Boundary 2 -> 4: Resilient ERP BOM API Dispatch
        try:
            catalog_sku = self.bom_client.post_bom_item(bom_item)
        except BOMRejectedError as exc:
            user_msg = f"ERP BOM API rejected {raw_spec.mpn}: {exc}. Review in erp_rejected.jsonl."
            logger.warning("QUARANTINED_ERP_REJECTED mpn=%s detail=%s", raw_spec.mpn, exc)
            write_quarantine(self.rejected_path, bom_item.model_dump(mode="json"), str(exc))
            return self._finalize(raw_spec.mpn, {
                "status": "QUARANTINED_ERP_REJECTED",
                "mpn": raw_spec.mpn,
                "user_message": user_msg,
            })
        except BOMTransientError as exc:
            user_msg = f"ERP BOM API is temporarily unavailable after retries for {raw_spec.mpn}. Retry batch later."
            logger.error("FAILED_API_UNAVAILABLE mpn=%s detail=%s", raw_spec.mpn, exc)
            return self._finalize(raw_spec.mpn, {
                "status": "FAILED_API_UNAVAILABLE",
                "mpn": raw_spec.mpn,
                "user_message": user_msg,
            })

        self.store.mark_synced(idem_key, catalog_sku)
        user_msg = f"Successfully synced {raw_spec.mpn} to ERP catalog as {catalog_sku}."
        logger.info("SYNCED mpn=%s sku=%s V=%s A=%s", raw_spec.mpn, catalog_sku, bom_item.voltage_max_v, bom_item.current_max_a)
        return self._finalize(raw_spec.mpn, {
            "status": "SYNCED",
            "catalog_sku": catalog_sku,
            "mpn": bom_item.mpn,
            "voltage_max_v": f"{bom_item.voltage_max_v:f}",
            "current_max_a": f"{bom_item.current_max_a:f}",
            "user_message": user_msg,
        })
