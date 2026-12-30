"""Pre-LLM financial & PII tokenization vault (Task 3.14)."""

from __future__ import annotations

import contextlib
import hashlib
import re
import sqlite3
import time
from pathlib import Path

from filelock import FileLock

DEFAULT_VAULT_TTL_SEC = 3600

_BANK_ACCT_RE = re.compile(r"\b(\d{8,17})\b")
_SSN_RE = re.compile(r"\b(\d{3}-\d{2}-(\d{4}))\b")
_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")


class PIITokenVault:
    """Tenant-scoped, TTL-bounded SQLite WAL vault for pre-LLM PII tokenization."""

    def __init__(
        self,
        db_path: Path,
        *,
        ttl_sec: int = DEFAULT_VAULT_TTL_SEC,
        lock_timeout_sec: float = 10.0,
    ) -> None:
        if ttl_sec <= 0 or ttl_sec > DEFAULT_VAULT_TTL_SEC:
            raise ValueError(f"PIITokenVault ttl_sec must be in (0, {DEFAULT_VAULT_TTL_SEC}]")
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.ttl_sec = ttl_sec
        self._lock = FileLock(f"{self.db_path}.lock", timeout=lock_timeout_sec)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.row_factory = sqlite3.Row
        return conn

    def _connect_ro(self) -> sqlite3.Connection:
        uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS pii_token_vault (
                    tenant_id TEXT NOT NULL,
                    token TEXT NOT NULL,
                    raw_value TEXT NOT NULL,
                    expires_at_ms INTEGER NOT NULL,
                    PRIMARY KEY (tenant_id, token)
                )
                """
            )

    def _store_tokens_batch(self, tenant_id: str, entries: list[tuple[str, str]], now_ms: int) -> None:
        if not entries:
            return
        expires_at_ms = now_ms + (self.ttl_sec * 1000)
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute("DELETE FROM pii_token_vault WHERE expires_at_ms <= ?", (now_ms,))
                conn.executemany(
                    """
                    INSERT OR REPLACE INTO pii_token_vault (tenant_id, token, raw_value, expires_at_ms)
                    VALUES (?, ?, ?, ?)
                    """,
                    [(tenant_id, token, raw_value, expires_at_ms) for token, raw_value in entries],
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def tokenize_text(self, tenant_id: str, text: str, *, now_ms: int | None = None) -> str:
        """Mask financial/PII identifiers before LLM prompt assembly in a single batched WAL write."""
        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        pending_entries: list[tuple[str, str]] = []

        def _replace_ssn(match: re.Match[str]) -> str:
            raw = match.group(1)
            last4 = match.group(2)
            digest = hashlib.sha256(f"{tenant_id}:{raw}".encode()).hexdigest()[:6]
            token = f"SSN_TOKEN_{digest}_{last4}"
            pending_entries.append((token, raw))
            return token

        def _replace_bank(match: re.Match[str]) -> str:
            raw = match.group(1)
            last4 = raw[-4:]
            digest = hashlib.sha256(f"{tenant_id}:{raw}".encode()).hexdigest()[:6]
            token = f"BANK_ACCT_{digest}_{last4}"
            pending_entries.append((token, raw))
            return token

        def _replace_email(match: re.Match[str]) -> str:
            raw = match.group(1)
            digest = hashlib.sha256(f"{tenant_id}:{raw}".encode()).hexdigest()[:8]
            token = f"EMAIL_TOKEN_{digest}"
            pending_entries.append((token, raw))
            return token

        masked = _SSN_RE.sub(_replace_ssn, text)
        masked = _BANK_ACCT_RE.sub(_replace_bank, masked)
        masked = _EMAIL_RE.sub(_replace_email, masked)
        self._store_tokens_batch(tenant_id, pending_entries, ts_ms)
        return masked

    def rehydrate_text(self, tenant_id: str, text: str, *, now_ms: int | None = None) -> str:
        """Re-hydrate tokenized identifiers exclusively inside authorized ops-gateway."""
        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT token, raw_value
                FROM pii_token_vault
                WHERE tenant_id = ? AND expires_at_ms > ?
                """,
                (tenant_id, ts_ms),
            ).fetchall()

        rehydrated = text
        for row in rows:
            token = str(row["token"])
            if token in rehydrated:
                rehydrated = rehydrated.replace(token, str(row["raw_value"]))
        return rehydrated
