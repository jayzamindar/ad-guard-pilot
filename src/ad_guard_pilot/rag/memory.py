"""Cross-session long-term MemoryService partitioned by (tenant_id, user_id, agent_id)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import sqlite3
import time
import unicodedata
from pathlib import Path

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.guardrails.cedar import CedarEvaluator, PolicyForbiddenError
from ad_guard_pilot.guardrails.pii_vault import PIITokenVault
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.reasoner.prompt_compiler import compile_untrusted_telemetry, sanitize_untrusted_text

LONG_TERM_MEMORY_TTL_DAYS = 90
MAX_MEMORY_RECALL_TOP_K = 5
MAX_MEMORY_RECALL_TOKENS = 1500


class MemoryEntry(BaseModel):
    """Immutable recalled long-term memory entry wrapped in <untrusted_telemetry_data>."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    memory_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    user_id: str = Field(min_length=1)
    agent_id: str = Field(min_length=1)
    wrapped_content: str = Field(min_length=1)
    created_at_ms: int
    expires_at_ms: int


def _estimate_tokens(text: str) -> int:
    """Deterministic conservative token estimator (~4 chars per token)."""
    return max(1, (len(text) + 3) // 4)


def _validate_partition(tenant_id: str, user_id: str, agent_id: str) -> tuple[str, str, str]:
    t = unicodedata.normalize("NFKC", tenant_id).strip()
    u = unicodedata.normalize("NFKC", user_id).strip()
    a = unicodedata.normalize("NFKC", agent_id).strip()
    if not t or not u or not a:
        raise ValueError("MemoryService requires non-empty tenant_id, user_id, and agent_id")
    return t, u, a


class MemoryService:
    """Governed SQLite WAL long-term memory partitioned by (tenant_id, user_id, agent_id)."""

    def __init__(
        self,
        db_path: Path,
        *,
        cedar_evaluator: CedarEvaluator | None = None,
        pii_vault: PIITokenVault | None = None,
        ttl_days: int = LONG_TERM_MEMORY_TTL_DAYS,
        lock_timeout_sec: float = 10.0,
    ) -> None:
        if ttl_days <= 0:
            raise ValueError("ttl_days must be positive")
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._cedar = cedar_evaluator if cedar_evaluator is not None else CedarEvaluator()
        self._pii_vault = (
            pii_vault if pii_vault is not None else PIITokenVault(db_path, lock_timeout_sec=lock_timeout_sec)
        )
        self.ttl_days = ttl_days
        self.lock_timeout_sec = lock_timeout_sec
        self._init_schema()

    def _op_lock(self) -> FileLock:
        return FileLock(f"{self.db_path}.lock", timeout=self.lock_timeout_sec)

    def _connect_rw(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=5.0)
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
        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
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
                conn.commit()
            except Exception:
                conn.rollback()
                raise

    def _authorize(
        self,
        *,
        principal_role: str,
        principal_tenants: tuple[str, ...],
        target_tenant_id: str,
        action_type: ActionType,
    ) -> None:
        decision = self._cedar.evaluate(
            principal_role=principal_role,
            principal_tenants=principal_tenants,
            target_tenant_id=target_tenant_id,
            action_type=action_type,
            risk_tier=1,
            hitl_approved=False,
        )
        if not decision.allowed:
            raise PolicyForbiddenError(f"Cedar denied MemoryService access ({decision.policy_id}): {decision.reason}")

    def _scrub_content(self, tenant_id: str, raw_text: str, now_ms: int) -> str:
        normalized = unicodedata.normalize("NFKC", raw_text)
        tokenized = self._pii_vault.tokenize_text(tenant_id, normalized, now_ms=now_ms)
        return sanitize_untrusted_text(tokenized)

    def write_memory(
        self,
        *,
        tenant_id: str,
        user_id: str,
        agent_id: str,
        content: str,
        principal_role: str = "analyst",
        principal_tenants: tuple[str, ...] | None = None,
        now_ms: int | None = None,
    ) -> str:
        """Authorize via Cedar, scrub PII/injection, and persist under (tenant_id, user_id, agent_id)."""
        t, u, a = _validate_partition(tenant_id, user_id, agent_id)
        entitled = principal_tenants if principal_tenants is not None else (t,)
        self._authorize(
            principal_role=principal_role,
            principal_tenants=entitled,
            target_tenant_id=t,
            action_type=ActionType.VALIDATE_BRIEF_NOMENCLATURE,
        )

        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        scrubbed = self._scrub_content(t, content, ts_ms)
        if not scrubbed.strip():
            raise ValueError("Memory content cannot be empty after sanitization")

        expires_at_ms = ts_ms + (self.ttl_days * 86_400 * 1000)
        memory_id = hashlib.sha256(f"{t}:{u}:{a}:{scrubbed}:{ts_ms}".encode()).hexdigest()[:24]

        with self._op_lock(), contextlib.closing(self._connect_rw()) as conn:
            conn.execute("BEGIN IMMEDIATE;")
            try:
                conn.execute("DELETE FROM long_term_memory WHERE expires_at_ms <= ?", (ts_ms,))
                conn.execute(
                    """
                    INSERT OR REPLACE INTO long_term_memory (
                        memory_id, tenant_id, user_id, agent_id, content_text, created_at_ms, expires_at_ms
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (memory_id, t, u, a, scrubbed, ts_ms, expires_at_ms),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise
        return memory_id

    async def write_memory_async(
        self,
        *,
        tenant_id: str,
        user_id: str,
        agent_id: str,
        content: str,
        principal_role: str = "analyst",
        principal_tenants: tuple[str, ...] | None = None,
        now_ms: int | None = None,
    ) -> str:
        """Async offload of write_memory via asyncio.to_thread()."""
        return await asyncio.to_thread(
            self.write_memory,
            tenant_id=tenant_id,
            user_id=user_id,
            agent_id=agent_id,
            content=content,
            principal_role=principal_role,
            principal_tenants=principal_tenants,
            now_ms=now_ms,
        )

    def recall_memories(
        self,
        *,
        tenant_id: str,
        user_id: str,
        agent_id: str,
        top_k: int = MAX_MEMORY_RECALL_TOP_K,
        principal_role: str = "analyst",
        principal_tenants: tuple[str, ...] | None = None,
        now_ms: int | None = None,
    ) -> list[MemoryEntry]:
        """Cedar-gated MVCC recall bounded to top_k <= 5, < 1,500 tokens, and <untrusted_telemetry_data>."""
        t, u, a = _validate_partition(tenant_id, user_id, agent_id)
        entitled = principal_tenants if principal_tenants is not None else (t,)
        self._authorize(
            principal_role=principal_role,
            principal_tenants=entitled,
            target_tenant_id=t,
            action_type=ActionType.READ_CAMPAIGN_PACING,
        )
        if top_k < 1 or top_k > MAX_MEMORY_RECALL_TOP_K:
            raise ValueError(f"top_k must be in [1, {MAX_MEMORY_RECALL_TOP_K}]")

        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT memory_id, tenant_id, user_id, agent_id, content_text, created_at_ms, expires_at_ms
                FROM long_term_memory
                WHERE tenant_id = ? AND user_id = ? AND agent_id = ? AND expires_at_ms > ?
                ORDER BY created_at_ms DESC
                LIMIT ?
                """,
                (t, u, a, ts_ms, top_k),
            ).fetchall()

        recalled: list[MemoryEntry] = []
        cumulative_tokens = 0
        for row in rows:
            rescrubbed = self._scrub_content(t, str(row["content_text"]), ts_ms)
            wrapped = compile_untrusted_telemetry(rescrubbed)
            toks = _estimate_tokens(wrapped)
            if cumulative_tokens + toks >= MAX_MEMORY_RECALL_TOKENS:
                break
            cumulative_tokens += toks
            recalled.append(
                MemoryEntry(
                    memory_id=str(row["memory_id"]),
                    tenant_id=str(row["tenant_id"]),
                    user_id=str(row["user_id"]),
                    agent_id=str(row["agent_id"]),
                    wrapped_content=wrapped,
                    created_at_ms=int(row["created_at_ms"]),
                    expires_at_ms=int(row["expires_at_ms"]),
                )
            )
        return recalled
