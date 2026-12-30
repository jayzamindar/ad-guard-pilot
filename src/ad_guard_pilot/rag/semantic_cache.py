"""Tenant-scoped SQLite WAL semantic cache with Risk >= 3 bypass and HMAC re-sealing."""

from __future__ import annotations

import contextlib
import hashlib
import hmac
import json
import sqlite3
import time
from pathlib import Path

from filelock import FileLock
from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.rag.retriever import cosine_similarity
from ad_guard_pilot.reasoner.prompt_compiler import compile_untrusted_telemetry, sanitize_untrusted_text

DEFAULT_CACHE_TTL_SEC = 3600
DEFAULT_TENANT_MAX_ENTRIES = 1000
DEFAULT_GLOBAL_MAX_ENTRIES = 5000
COSINE_HIT_THRESHOLD = 0.96


class SemanticCacheEntry(BaseModel):
    """Immutable semantic cache hit with fresh canonical HMAC signature."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    cache_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    embedding_model_id: str = Field(min_length=1)
    policy_version_hash: str = Field(min_length=1)
    sanitized_prompt: str = Field(min_length=1)
    response_json: str = Field(min_length=1)
    risk_score: int = Field(ge=1, le=5)
    signature: str = Field(min_length=64, max_length=64)


class TenantSemanticCache:
    """Tenant-partitioned semantic cache enforcing Risk >= 3 bypass and RAM caps."""

    def __init__(
        self,
        db_path: Path,
        *,
        signing_secret: str,
        ttl_sec: int = DEFAULT_CACHE_TTL_SEC,
        tenant_max_entries: int = DEFAULT_TENANT_MAX_ENTRIES,
        global_max_entries: int = DEFAULT_GLOBAL_MAX_ENTRIES,
        lock_timeout_sec: float = 10.0,
    ) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._signing_secret = signing_secret.encode("utf-8")
        self.ttl_sec = ttl_sec
        self.tenant_max_entries = tenant_max_entries
        self.global_max_entries = global_max_entries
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

    def _sign_response(self, *, tenant_id: str, policy_version_hash: str, response_json: str) -> str:
        payload = json.dumps(
            {
                "tenant_id": tenant_id,
                "policy_version_hash": policy_version_hash,
                "response_json": response_json,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hmac.new(self._signing_secret, payload, hashlib.sha256).hexdigest()

    def put(
        self,
        *,
        tenant_id: str,
        embedding_model_id: str,
        policy_version_hash: str,
        prompt: str,
        embedding: list[float],
        response_json: str,
        risk_score: int,
        now_ms: int | None = None,
    ) -> str:
        """Sanitize and store a cache entry with tenant and global LRU/TTL eviction."""
        _ = cosine_similarity(embedding, embedding)
        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        expires_at_ms = ts_ms + (self.ttl_sec * 1000)

        sanitized_core = sanitize_untrusted_text(prompt)
        wrapped_prompt = compile_untrusted_telemetry(prompt)
        prompt_hash = hashlib.sha256(sanitized_core.encode("utf-8")).hexdigest()
        cache_id = hashlib.sha256(
            f"{tenant_id}:{embedding_model_id}:{policy_version_hash}:{prompt_hash}".encode()
        ).hexdigest()[:24]

        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute("DELETE FROM semantic_cache WHERE expires_at_ms <= ?", (ts_ms,))
            conn.execute(
                """
                INSERT OR REPLACE INTO semantic_cache
                (cache_id, tenant_id, embedding_model_id, policy_version_hash, prompt_hash,
                 sanitized_prompt, embedding_json, response_json, risk_score,
                 created_at_ms, last_accessed_ms, expires_at_ms)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cache_id,
                    tenant_id,
                    embedding_model_id,
                    policy_version_hash,
                    prompt_hash,
                    wrapped_prompt,
                    json.dumps(embedding),
                    response_json,
                    risk_score,
                    ts_ms,
                    ts_ms,
                    expires_at_ms,
                ),
            )
            # Enforce per-tenant cap
            conn.execute(
                """
                DELETE FROM semantic_cache
                WHERE tenant_id = ? AND cache_id NOT IN (
                    SELECT cache_id FROM semantic_cache
                    WHERE tenant_id = ?
                    ORDER BY last_accessed_ms DESC
                    LIMIT ?
                )
                """,
                (tenant_id, tenant_id, self.tenant_max_entries),
            )
            # Enforce global cap
            conn.execute(
                """
                DELETE FROM semantic_cache
                WHERE cache_id NOT IN (
                    SELECT cache_id FROM semantic_cache
                    ORDER BY last_accessed_ms DESC
                    LIMIT ?
                )
                """,
                (self.global_max_entries,),
            )
        return cache_id

    def get(
        self,
        *,
        tenant_id: str,
        embedding_model_id: str,
        policy_version_hash: str,
        prompt: str,
        embedding: list[float],
        pre_screen_risk: int = 1,
        now_ms: int | None = None,
    ) -> SemanticCacheEntry | None:
        """Query semantic cache; bypass strictly if pre_screen_risk >= 3 or cached risk >= 3."""
        if pre_screen_risk >= 3:
            return None
        _ = cosine_similarity(embedding, embedding)
        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        prompt_hash = hashlib.sha256(sanitize_untrusted_text(prompt).encode("utf-8")).hexdigest()

        with contextlib.closing(self._connect_ro()) as conn:
            rows = conn.execute(
                """
                SELECT cache_id, prompt_hash, sanitized_prompt, embedding_json, response_json, risk_score
                FROM semantic_cache
                WHERE tenant_id = ?
                  AND embedding_model_id = ?
                  AND policy_version_hash = ?
                  AND expires_at_ms > ?
                """,
                (tenant_id, embedding_model_id, policy_version_hash, ts_ms),
            ).fetchall()

        best_row: sqlite3.Row | None = None
        best_sim = -1.0
        for row in rows:
            if str(row["prompt_hash"]) == prompt_hash:
                best_row = row
                best_sim = 1.0
                break
            emb = json.loads(str(row["embedding_json"]))
            try:
                sim = cosine_similarity(embedding, emb)
            except ValueError:
                continue
            if sim >= COSINE_HIT_THRESHOLD and sim > best_sim:
                best_sim = sim
                best_row = row

        if best_row is None:
            return None

        risk_score = int(best_row["risk_score"])
        if risk_score >= 3:
            return None

        cache_id = str(best_row["cache_id"])
        response_json = str(best_row["response_json"])
        fresh_sig = self._sign_response(
            tenant_id=tenant_id,
            policy_version_hash=policy_version_hash,
            response_json=response_json,
        )
        return SemanticCacheEntry(
            cache_id=cache_id,
            tenant_id=tenant_id,
            embedding_model_id=embedding_model_id,
            policy_version_hash=policy_version_hash,
            sanitized_prompt=str(best_row["sanitized_prompt"]),
            response_json=response_json,
            risk_score=risk_score,
            signature=fresh_sig,
        )
