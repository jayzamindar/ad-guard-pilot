"""Append-only SQLite WAL decision ledger and DB-backed multi-principal tenancy."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import sqlite3
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field

GENESIS_HASH = "0" * 64
WAL_AUTO_TRUNCATE_BYTES = 50 * 1024 * 1024
SCHEMA_VERSION = 2


class PrincipalRecord(BaseModel):
    """Verified DB-backed principal identity from api_principals."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    principal_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    role: str = Field(min_length=1)
    is_active: bool = True
    expires_at_ms: int | None = None
    created_at_ms: int


class LedgerEntry(BaseModel):
    """Immutable row from the append-only decision_ledger."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    seq: int = Field(ge=1)
    plan_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    canonical_payload: str = Field(min_length=2)
    prev_entry_hash: str = Field(min_length=64, max_length=64)
    entry_hash: str = Field(min_length=64, max_length=64)
    entry_hmac: str = Field(min_length=64, max_length=64)
    hmac_key_id: str = Field(min_length=8, max_length=8)
    created_at_ms: int


class LedgerVerificationResult(BaseModel):
    """Result of verifying hash-chain and key-epoch HMAC integrity."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    valid: bool
    checked_rows: int = Field(ge=0)
    hmac_verified_rows: int = Field(ge=0)
    error: str | None = None


def canonical_json_bytes(payload: dict[str, Any]) -> bytes:
    """Serialize a dictionary into deterministic UTF-8 canonical JSON bytes."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def compute_key_id(secret: str) -> str:
    """Compute non-secret 8-char key epoch identifier."""
    return hashlib.sha256(secret.encode("utf-8")).hexdigest()[:8]


def _hash_api_key(raw_key: str) -> str:
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


class LedgerStore:
    """SQLite WAL ledger and multi-principal tenancy store with MVCC reads and per-op FileLock writes."""

    def __init__(self, db_path: Path, *, lock_timeout_sec: float = 10.0) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_timeout_sec = lock_timeout_sec
        self._migrate()

    def _op_lock(self) -> FileLock:
        """Instantiate a fresh per-operation FileLock (never shared across worker threads)."""
        return FileLock(f"{self.db_path}.lock", timeout=self.lock_timeout_sec)

    def _connect_rw(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.row_factory = sqlite3.Row
        return conn

    def _connect_ro(self) -> sqlite3.Connection:
        """Open lock-free MVCC read-only SQLite connection."""
        uri = f"{self.db_path.resolve().as_uri()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
        conn.execute("PRAGMA busy_timeout=5000;")
        conn.row_factory = sqlite3.Row
        return conn

    def _migrate(self) -> None:
        """Run idempotent PRAGMA user_version schema migrations under FileLock."""
        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                row = conn.execute("PRAGMA user_version;").fetchone()
                version = int(row[0]) if row else 0
                if version < 1:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS api_principals (
                            principal_id TEXT PRIMARY KEY,
                            key_hash TEXT NOT NULL,
                            tenant_id TEXT NOT NULL CHECK(length(trim(tenant_id)) > 0),
                            role TEXT NOT NULL,
                            is_active INTEGER NOT NULL DEFAULT 1,
                            expires_at_ms INTEGER,
                            created_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS decision_ledger (
                            seq INTEGER PRIMARY KEY AUTOINCREMENT,
                            plan_id TEXT NOT NULL,
                            tenant_id TEXT NOT NULL,
                            canonical_payload TEXT NOT NULL,
                            prev_entry_hash TEXT NOT NULL,
                            entry_hash TEXT NOT NULL,
                            entry_hmac TEXT NOT NULL,
                            hmac_key_id TEXT NOT NULL,
                            created_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TRIGGER IF NOT EXISTS trg_decision_ledger_no_update
                        BEFORE UPDATE ON decision_ledger
                        BEGIN
                            SELECT RAISE(ABORT, 'decision_ledger is append-only');
                        END;
                        """
                    )
                    conn.execute(
                        """
                        CREATE TRIGGER IF NOT EXISTS trg_decision_ledger_no_delete
                        BEFORE DELETE ON decision_ledger
                        BEGIN
                            SELECT RAISE(ABORT, 'decision_ledger is append-only');
                        END;
                        """
                    )
                    conn.execute("PRAGMA user_version = 1;")
                if version < 2:
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS rag_chunks (
                            chunk_id TEXT PRIMARY KEY,
                            tenant_id TEXT NOT NULL,
                            doc_id TEXT NOT NULL,
                            section TEXT NOT NULL,
                            chunk_hash TEXT NOT NULL,
                            canonical_text TEXT NOT NULL,
                            embedding_json TEXT NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE VIRTUAL TABLE IF NOT EXISTS rag_chunks_fts USING fts5(
                            chunk_id UNINDEXED,
                            tenant_id UNINDEXED,
                            canonical_text
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS hitl_checkpoints (
                            checkpoint_id TEXT PRIMARY KEY,
                            plan_id TEXT NOT NULL,
                            tenant_id TEXT NOT NULL,
                            requester_id TEXT NOT NULL,
                            reviewer_id TEXT,
                            approval_token_hash TEXT NOT NULL,
                            checkpoint_signature TEXT NOT NULL,
                            status TEXT NOT NULL,
                            revision_count INTEGER NOT NULL DEFAULT 0,
                            feedback TEXT,
                            queue_expires_at_ms INTEGER NOT NULL,
                            token_expires_at_ms INTEGER NOT NULL,
                            consumed_at_ms INTEGER
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS hitl_audit_events (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            checkpoint_id TEXT NOT NULL,
                            plan_id TEXT NOT NULL,
                            actor_id TEXT NOT NULL,
                            outcome TEXT NOT NULL,
                            recorded_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS semantic_cache (
                            cache_id TEXT PRIMARY KEY,
                            tenant_id TEXT NOT NULL,
                            embedding_model_id TEXT NOT NULL,
                            policy_version_hash TEXT NOT NULL,
                            prompt_hash TEXT NOT NULL,
                            sanitized_prompt TEXT NOT NULL,
                            embedding_json TEXT NOT NULL,
                            response_json TEXT NOT NULL,
                            risk_score INTEGER NOT NULL,
                            created_at_ms INTEGER NOT NULL,
                            last_accessed_ms INTEGER NOT NULL,
                            expires_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_sem_cache_partition
                        ON semantic_cache (tenant_id, embedding_model_id, policy_version_hash, expires_at_ms)
                        """
                    )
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
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS saga_transactions (
                            idempotency_key TEXT PRIMARY KEY,
                            saga_id TEXT NOT NULL,
                            step_index INTEGER NOT NULL,
                            phase TEXT NOT NULL,
                            tool_name TEXT NOT NULL,
                            args_json TEXT NOT NULL,
                            recorded_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS saga_dead_letters (
                            id INTEGER PRIMARY KEY AUTOINCREMENT,
                            saga_id TEXT NOT NULL,
                            step_index INTEGER NOT NULL,
                            compensator_tool TEXT NOT NULL,
                            error_detail TEXT NOT NULL,
                            recorded_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE TABLE IF NOT EXISTS long_term_memory (
                            memory_id TEXT PRIMARY KEY,
                            tenant_id TEXT NOT NULL CHECK(length(trim(tenant_id)) > 0),
                            user_id TEXT NOT NULL CHECK(length(trim(user_id)) > 0),
                            agent_id TEXT NOT NULL CHECK(length(trim(agent_id)) > 0),
                            content_text TEXT NOT NULL,
                            created_at_ms INTEGER NOT NULL,
                            expires_at_ms INTEGER NOT NULL
                        )
                        """
                    )
                    conn.execute(
                        """
                        CREATE INDEX IF NOT EXISTS idx_ltm_partition
                        ON long_term_memory (tenant_id, user_id, agent_id, expires_at_ms)
                        """
                    )
                    conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION};")
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def register_principal(
        self,
        *,
        principal_id: str,
        raw_key: str,
        tenant_id: str,
        role: str,
        expires_at_ms: int | None = None,
    ) -> PrincipalRecord:
        """Register or update an API principal in api_principals (rejecting empty tenant_id)."""
        if not principal_id.strip():
            raise ValueError("principal_id must be non-empty")
        if not raw_key.strip():
            raise ValueError("raw_key must be non-empty")
        if not tenant_id or not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")
        if not role.strip():
            raise ValueError("role must be non-empty")

        now_ms = int(time.time() * 1000)
        key_hash = _hash_api_key(raw_key)

        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute(
                    """
                    INSERT INTO api_principals (
                        principal_id, key_hash, tenant_id, role, is_active, expires_at_ms, created_at_ms
                    ) VALUES (?, ?, ?, ?, 1, ?, ?)
                    ON CONFLICT(principal_id) DO UPDATE SET
                        key_hash = excluded.key_hash,
                        tenant_id = excluded.tenant_id,
                        role = excluded.role,
                        is_active = 1,
                        expires_at_ms = excluded.expires_at_ms
                    """,
                    (principal_id.strip(), key_hash, tenant_id.strip(), role.strip(), expires_at_ms, now_ms),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise

        return PrincipalRecord(
            principal_id=principal_id.strip(),
            tenant_id=tenant_id.strip(),
            role=role.strip(),
            is_active=True,
            expires_at_ms=expires_at_ms,
            created_at_ms=now_ms,
        )

    def revoke_principal(self, principal_id: str) -> bool:
        """Revoke an API principal immediately (is_active = 0)."""
        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                cur = conn.execute(
                    "UPDATE api_principals SET is_active = 0 WHERE principal_id = ?",
                    (principal_id,),
                )
                conn.commit()
                return cur.rowcount > 0
            except Exception:
                conn.rollback()
                raise

    def authenticate_principal(self, raw_key: str, *, now_ms: int | None = None) -> PrincipalRecord | None:
        """Authenticate X-Principal-Key via live MVCC read and constant-time hmac.compare_digest."""
        if not raw_key:
            return None
        presented_hash = _hash_api_key(raw_key)
        current_ms = now_ms if now_ms is not None else int(time.time() * 1000)

        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT principal_id, key_hash, tenant_id, role, is_active, expires_at_ms, created_at_ms
                FROM api_principals
                WHERE is_active = 1
                """
            ).fetchall()

        for row in rows:
            if hmac.compare_digest(str(row["key_hash"]), presented_hash):
                tenant_id = str(row["tenant_id"])
                if not tenant_id.strip():
                    return None
                exp = row["expires_at_ms"]
                if exp is not None and current_ms >= int(exp):
                    return None
                return PrincipalRecord(
                    principal_id=str(row["principal_id"]),
                    tenant_id=tenant_id,
                    role=str(row["role"]),
                    is_active=bool(row["is_active"]),
                    expires_at_ms=int(exp) if exp is not None else None,
                    created_at_ms=int(row["created_at_ms"]),
                )
        return None

    def has_active_principals(self) -> bool:
        """Return True if at least one active, non-expired principal exists."""
        now_ms = int(time.time() * 1000)
        with contextlib.closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM api_principals
                WHERE is_active = 1
                  AND (expires_at_ms IS NULL OR expires_at_ms > ?)
                LIMIT 1
                """,
                (now_ms,),
            ).fetchone()
        return row is not None

    def append_decision(
        self,
        *,
        plan_id: str,
        tenant_id: str,
        payload: dict[str, Any],
        signing_secret: str,
    ) -> LedgerEntry:
        """Atomically append a hash-chained, HMAC-sealed decision under FileLock + BEGIN IMMEDIATE."""
        if not signing_secret:
            raise ValueError("signing_secret must be non-empty")
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")

        canonical_str = canonical_json_bytes(payload).decode("utf-8")
        key_id = compute_key_id(signing_secret)
        now_ms = int(time.time() * 1000)

        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                tail = conn.execute("SELECT entry_hash FROM decision_ledger ORDER BY seq DESC LIMIT 1").fetchone()
                prev_hash = str(tail["entry_hash"]) if tail is not None else GENESIS_HASH
                entry_hash = hashlib.sha256(f"{prev_hash}:{canonical_str}".encode()).hexdigest()
                entry_hmac = hmac.new(
                    signing_secret.encode("utf-8"),
                    entry_hash.encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()

                cur = conn.execute(
                    """
                    INSERT INTO decision_ledger (
                        plan_id, tenant_id, canonical_payload, prev_entry_hash,
                        entry_hash, entry_hmac, hmac_key_id, created_at_ms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan_id,
                        tenant_id,
                        canonical_str,
                        prev_hash,
                        entry_hash,
                        entry_hmac,
                        key_id,
                        now_ms,
                    ),
                )
                seq = int(cur.lastrowid or 0)
                conn.commit()
            except Exception:
                conn.rollback()
                raise

        self._maybe_checkpoint_large_wal()
        return LedgerEntry(
            seq=seq,
            plan_id=plan_id,
            tenant_id=tenant_id,
            canonical_payload=canonical_str,
            prev_entry_hash=prev_hash,
            entry_hash=entry_hash,
            entry_hmac=entry_hmac,
            hmac_key_id=key_id,
            created_at_ms=now_ms,
        )

    async def append_decision_async(
        self,
        *,
        plan_id: str,
        tenant_id: str,
        payload: dict[str, Any],
        signing_secret: str,
    ) -> LedgerEntry:
        """Async offload of append_decision via asyncio.to_thread()."""
        return await asyncio.to_thread(
            self.append_decision,
            plan_id=plan_id,
            tenant_id=tenant_id,
            payload=payload,
            signing_secret=signing_secret,
        )

    def list_decisions(self, *, tenant_id: str, limit: int = 50) -> list[LedgerEntry]:
        """Lock-free MVCC read of tenant-scoped decision ledger entries."""
        safe_limit = max(1, min(limit, 500))
        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT seq, plan_id, tenant_id, canonical_payload, prev_entry_hash,
                       entry_hash, entry_hmac, hmac_key_id, created_at_ms
                FROM decision_ledger
                WHERE tenant_id = ?
                ORDER BY seq DESC
                LIMIT ?
                """,
                (tenant_id, safe_limit),
            ).fetchall()

        return [
            LedgerEntry(
                seq=int(r["seq"]),
                plan_id=str(r["plan_id"]),
                tenant_id=str(r["tenant_id"]),
                canonical_payload=str(r["canonical_payload"]),
                prev_entry_hash=str(r["prev_entry_hash"]),
                entry_hash=str(r["entry_hash"]),
                entry_hmac=str(r["entry_hmac"]),
                hmac_key_id=str(r["hmac_key_id"]),
                created_at_ms=int(r["created_at_ms"]),
            )
            for r in rows
        ]

    def verify_ledger_chain(self, *, active_secrets: tuple[str, ...]) -> LedgerVerificationResult:
        """Verify full hash-chain continuity and key-epoch HMACs via lock-free MVCC read."""
        secrets_by_key_id = {compute_key_id(s): s for s in active_secrets if s}

        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT seq, prev_entry_hash, canonical_payload, entry_hash, entry_hmac, hmac_key_id
                FROM decision_ledger
                ORDER BY seq ASC
                """
            ).fetchall()

        if not rows:
            return LedgerVerificationResult(valid=True, checked_rows=0, hmac_verified_rows=0)

        expected_prev = GENESIS_HASH
        hmac_verified = 0
        for idx, row in enumerate(rows):
            prev_hash = str(row["prev_entry_hash"])
            if idx == 0 and prev_hash != GENESIS_HASH:
                return LedgerVerificationResult(
                    valid=False,
                    checked_rows=idx + 1,
                    hmac_verified_rows=hmac_verified,
                    error="GENESIS_PREV_HASH_MISMATCH",
                )
            if prev_hash != expected_prev:
                return LedgerVerificationResult(
                    valid=False,
                    checked_rows=idx + 1,
                    hmac_verified_rows=hmac_verified,
                    error=f"CHAIN_BREAK_AT_SEQ_{row['seq']}",
                )
            recomputed = hashlib.sha256(f"{prev_hash}:{row['canonical_payload']}".encode()).hexdigest()
            if not hmac.compare_digest(recomputed, str(row["entry_hash"])):
                return LedgerVerificationResult(
                    valid=False,
                    checked_rows=idx + 1,
                    hmac_verified_rows=hmac_verified,
                    error=f"ENTRY_HASH_MISMATCH_AT_SEQ_{row['seq']}",
                )

            key_id = str(row["hmac_key_id"])
            if key_id in secrets_by_key_id:
                secret = secrets_by_key_id[key_id]
                expected_hmac = hmac.new(
                    secret.encode("utf-8"),
                    recomputed.encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()
                if not hmac.compare_digest(expected_hmac, str(row["entry_hmac"])):
                    return LedgerVerificationResult(
                        valid=False,
                        checked_rows=idx + 1,
                        hmac_verified_rows=hmac_verified,
                        error=f"HMAC_MISMATCH_AT_SEQ_{row['seq']}",
                    )
                hmac_verified += 1

            expected_prev = recomputed

        return LedgerVerificationResult(
            valid=True,
            checked_rows=len(rows),
            hmac_verified_rows=hmac_verified,
        )

    def checkpoint_wal(self, mode: Literal["PASSIVE", "TRUNCATE"] = "PASSIVE") -> None:
        """Run PRAGMA wal_checkpoint under FileLock."""
        if mode not in {"PASSIVE", "TRUNCATE"}:
            raise ValueError(f"Unsupported WAL checkpoint mode: {mode}")
        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute(f"PRAGMA wal_checkpoint({mode});")

    async def checkpoint_wal_async(self, mode: Literal["PASSIVE", "TRUNCATE"] = "PASSIVE") -> None:
        """Async offload of WAL checkpoint via asyncio.to_thread()."""
        await asyncio.to_thread(self.checkpoint_wal, mode)

    def _maybe_checkpoint_large_wal(self) -> None:
        wal_path = Path(f"{self.db_path}-wal")
        if wal_path.exists() and wal_path.stat().st_size > WAL_AUTO_TRUNCATE_BYTES:
            self.checkpoint_wal("TRUNCATE")

    def sum_24h_campaign_delta(
        self,
        *,
        tenant_id: str,
        client_id: str,
        campaign_id: str,
        now_ms: int | None = None,
        conn: sqlite3.Connection | None = None,
    ) -> Decimal:
        """Sum absolute 24h budget-mutating deltas for (tenant_id, client_id, campaign_id)."""
        ts_ms = now_ms if now_ms is not None else int(datetime.now(UTC).timestamp() * 1000)
        cutoff_ms = ts_ms - (86_400 * 1000)
        query = "SELECT canonical_payload FROM decision_ledger WHERE tenant_id = ? AND created_at_ms >= ?"
        if conn is not None:
            rows = conn.execute(query, (tenant_id, cutoff_ms)).fetchall()
        else:
            with contextlib.closing(self._connect_ro()) as ro_conn:
                rows = ro_conn.execute(query, (tenant_id, cutoff_ms)).fetchall()

        total = Decimal("0.00")
        mutating_actions = {"REBALANCE_MICRO_BUDGET", "PROPOSE_BUDGET_SHIFT", "EXECUTE_MEDIA_BUY"}
        for row in rows:
            try:
                payload = json.loads(str(row["canonical_payload"]))
            except json.JSONDecodeError:
                continue
            if not isinstance(payload, dict):
                continue
            if payload.get("quarantined", False):
                continue
            if payload.get("client_id") != client_id or payload.get("target_campaign_id") != campaign_id:
                continue
            if payload.get("action_type") not in mutating_actions:
                continue
            raw_delta = payload.get("delta_amount_usd")
            if raw_delta is not None:
                total += abs(Decimal(str(raw_delta)))
        return total.quantize(Decimal("0.01"))

    def append_budget_decision_atomic(
        self,
        *,
        plan_id: str,
        tenant_id: str,
        client_id: str,
        campaign_id: str,
        delta_amount_usd: Decimal,
        velocity_cap_usd: Decimal,
        payload: dict[str, Any],
        signing_secret: str,
        now_ms: int | None = None,
    ) -> tuple[bool, Decimal, LedgerEntry | None]:
        """Atomically check rolling 24h velocity cap and append decision under FileLock + BEGIN IMMEDIATE."""
        if not signing_secret:
            raise ValueError("signing_secret must be non-empty")
        if not tenant_id.strip():
            raise ValueError("tenant_id must be non-empty")

        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        key_id = compute_key_id(signing_secret)
        abs_delta = abs(delta_amount_usd).quantize(Decimal("0.01"))

        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                prior_24h = self.sum_24h_campaign_delta(
                    tenant_id=tenant_id,
                    client_id=client_id,
                    campaign_id=campaign_id,
                    now_ms=ts_ms,
                    conn=conn,
                )
                projected = (prior_24h + abs_delta).quantize(Decimal("0.01"))
                if projected > velocity_cap_usd:
                    conn.rollback()
                    return False, prior_24h, None

                canonical_str = canonical_json_bytes(payload).decode("utf-8")
                tail = conn.execute("SELECT entry_hash FROM decision_ledger ORDER BY seq DESC LIMIT 1").fetchone()
                prev_hash = str(tail["entry_hash"]) if tail is not None else GENESIS_HASH
                entry_hash = hashlib.sha256(f"{prev_hash}:{canonical_str}".encode()).hexdigest()
                entry_hmac = hmac.new(
                    signing_secret.encode("utf-8"),
                    entry_hash.encode("utf-8"),
                    hashlib.sha256,
                ).hexdigest()

                cur = conn.execute(
                    """
                    INSERT INTO decision_ledger (
                        plan_id, tenant_id, canonical_payload, prev_entry_hash,
                        entry_hash, entry_hmac, hmac_key_id, created_at_ms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        plan_id,
                        tenant_id,
                        canonical_str,
                        prev_hash,
                        entry_hash,
                        entry_hmac,
                        key_id,
                        ts_ms,
                    ),
                )
                seq = int(cur.lastrowid or 0)
                conn.commit()
            except Exception:
                conn.rollback()
                raise

        self._maybe_checkpoint_large_wal()
        entry = LedgerEntry(
            seq=seq,
            plan_id=plan_id,
            tenant_id=tenant_id,
            canonical_payload=canonical_str,
            prev_entry_hash=prev_hash,
            entry_hash=entry_hash,
            entry_hmac=entry_hmac,
            hmac_key_id=key_id,
            created_at_ms=ts_ms,
        )
        return True, prior_24h, entry
