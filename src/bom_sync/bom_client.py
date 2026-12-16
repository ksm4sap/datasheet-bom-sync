# src/bom_sync/bom_client.py
import time
import httpx
from bom_sync.schemas import BOMLineItem

class BOMRejectedError(Exception):
    """Non-retryable ERP rejection (HTTP 400, 409 Duplicate MPN, 422)."""

class BOMTransientError(Exception):
    """Exhausted retries on transient server/network errors (HTTP 429, 5xx)."""

class BOMClient:
    RETRYABLE_STATUS = {429, 502, 503, 504}

    def __init__(self, base_url: str, max_retries: int = 3, timeout_s: float = 5.0):
        self.endpoint = f"{base_url.rstrip('/')}/api/v1/erp/bom-items"
        self.max_retries = max_retries
        self.timeout_s = timeout_s

    def health_check(self) -> bool:
        """Checks if System B (ERP BOM Master API) is reachable."""
        health_url = self.endpoint.replace("/api/v1/erp/bom-items", "/health")
        try:
            with httpx.Client(timeout=self.timeout_s) as client:
                resp = client.get(health_url)
                return resp.status_code == 200
        except httpx.HTTPError:
            return False

    def post_bom_item(self, item: BOMLineItem) -> str:
        payload = item.model_dump(mode="json")

        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=self.timeout_s) as client:
                    resp = client.post(self.endpoint, json=payload)

                if resp.status_code in (200, 201):
                    return resp.json()["catalog_sku"]

                if resp.status_code in (400, 409, 422):
                    raise BOMRejectedError(f"ERP rejected ({resp.status_code}): {resp.text}")

                if resp.status_code in self.RETRYABLE_STATUS and attempt < self.max_retries:
                    time.sleep(2**attempt)
                    continue

                raise BOMTransientError(f"ERP failed after retries ({resp.status_code})")

            except (httpx.TimeoutException, httpx.TransportError) as exc:
                if attempt < self.max_retries:
                    time.sleep(2**attempt)
                    continue
                raise BOMTransientError(f"Network failure after retries: {exc}") from exc

        raise BOMTransientError("Unexpected retry loop exit")
