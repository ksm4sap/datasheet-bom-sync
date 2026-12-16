# src/bom_sync/storage.py
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

class IdempotencyStore:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS synced_bom_items (
                    idempotency_key TEXT PRIMARY KEY,
                    catalog_sku TEXT NOT NULL,
                    synced_at TEXT NOT NULL
                )
                """
            )

    def get_catalog_sku(self, key: str) -> str | None:
        with sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT catalog_sku FROM synced_bom_items WHERE idempotency_key = ?",
                (key,),
            ).fetchone()
            return row[0] if row else None

    def mark_synced(self, key: str, catalog_sku: str) -> None:
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO synced_bom_items VALUES (?, ?, ?)",
                (key, catalog_sku, datetime.now(timezone.utc).isoformat()),
            )

def write_quarantine(file_path: Path, raw_payload: dict | str, reason: str) -> None:
    file_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "quarantined_at": datetime.now(timezone.utc).isoformat(),
        "reason": reason,
        "payload": raw_payload,
    }
    with file_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, default=str) + "\n")


def record_run_evidence(file_path: Path, mpn: str, outcome: dict) -> None:
    """Appends an immutable audit record for both successful and failed pipeline runs."""
    file_path.parent.mkdir(parents=True, exist_ok=True)
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "mpn": mpn,
        "status": outcome.get("status"),
        "catalog_sku": outcome.get("catalog_sku"),
        "user_message": outcome.get("user_message"),
    }
    with file_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, default=str) + "\n")
