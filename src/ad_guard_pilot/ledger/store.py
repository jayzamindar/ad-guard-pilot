"""Append-only SQLite WAL decision ledger foundation."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

GENESIS_HASH = "0" * 64


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize a dictionary into deterministic UTF-8 canonical JSON bytes."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


class LedgerStore:
    """SQLite WAL ledger store configuration and canonical serialization."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
