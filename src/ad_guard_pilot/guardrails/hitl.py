"""Stateful SQLite WAL HITL checkpointing with CAS, SoD, and two-stage TTLs (Task 4.10)."""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import hmac
import json
import sqlite3
import time
import unicodedata
from pathlib import Path

from filelock import FileLock
from pydantic import BaseModel, ConfigDict

HITL_QUEUE_TTL_SEC = 86_400
HITL_RESUME_TOKEN_MAX_TTL_SEC = 300
MAX_HITL_REVISIONS = 3


class HITLTransitionResult(BaseModel):
    """Immutable result of an atomic HITL checkpoint state transition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_id: str
    plan_id: str
    status: str
    revision_count: int


def _nfkc_id(val: str) -> str:
    return unicodedata.normalize("NFKC", val).strip().casefold()


class HITLStore:
    """SQLite WAL HITL checkpoint store enforcing SoD, HMAC seal, and atomic CAS."""

    def __init__(
        self,
        db_path: Path,
        *,
        signing_secret: str,
        previous_signing_secret: str | None = None,
        lock_timeout_sec: float = 10.0,
    ) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._signing_secret = signing_secret.encode("utf-8")
        self._previous_signing_secret = previous_signing_secret.encode("utf-8") if previous_signing_secret else None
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

    def _seal_checkpoint(
        self,
        *,
        checkpoint_id: str,
        plan_id: str,
        tenant_id: str,
        requester_id: str,
        approval_token_hash: str,
        secret: bytes | None = None,
    ) -> str:
        payload = json.dumps(
            {
                "checkpoint_id": checkpoint_id,
                "plan_id": plan_id,
                "tenant_id": tenant_id,
                "requester_id": requester_id,
                "approval_token_hash": approval_token_hash,
            },
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
        return hmac.new(secret if secret is not None else self._signing_secret, payload, hashlib.sha256).hexdigest()

    def _verify_checkpoint_sig(
        self,
        *,
        presented_sig: str,
        checkpoint_id: str,
        plan_id: str,
        tenant_id: str,
        requester_id: str,
        approval_token_hash: str,
    ) -> bool:
        secrets = [self._signing_secret]
        if self._previous_signing_secret is not None:
            secrets.append(self._previous_signing_secret)
        for secret in secrets:
            expected = self._seal_checkpoint(
                checkpoint_id=checkpoint_id,
                plan_id=plan_id,
                tenant_id=tenant_id,
                requester_id=requester_id,
                approval_token_hash=approval_token_hash,
                secret=secret,
            )
            if hmac.compare_digest(presented_sig, expected):
                return True
        return False

    def create_checkpoint(
        self,
        *,
        checkpoint_id: str,
        plan_id: str,
        tenant_id: str,
        requester_id: str,
        approval_token: str,
        token_ttl_sec: int = HITL_RESUME_TOKEN_MAX_TTL_SEC,
        now_ms: int | None = None,
    ) -> HITLTransitionResult:
        """Persist an HMAC-sealed PENDING_APPROVAL checkpoint."""
        if token_ttl_sec <= 0 or token_ttl_sec > HITL_RESUME_TOKEN_MAX_TTL_SEC:
            raise ValueError(f"Execution token TTL must be in (0, {HITL_RESUME_TOKEN_MAX_TTL_SEC}]")
        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        token_hash = hashlib.sha256(approval_token.encode("utf-8")).hexdigest()
        sig = self._seal_checkpoint(
            checkpoint_id=checkpoint_id,
            plan_id=plan_id,
            tenant_id=tenant_id,
            requester_id=requester_id,
            approval_token_hash=token_hash,
        )
        queue_exp = ts_ms + (HITL_QUEUE_TTL_SEC * 1000)
        token_exp = ts_ms + (token_ttl_sec * 1000)

        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO hitl_checkpoints
                    (checkpoint_id, plan_id, tenant_id, requester_id, approval_token_hash,
                     checkpoint_signature, status, revision_count, queue_expires_at_ms, token_expires_at_ms)
                    VALUES (?, ?, ?, ?, ?, ?, 'PENDING_APPROVAL', 0, ?, ?)
                    """,
                    (checkpoint_id, plan_id, tenant_id, requester_id, token_hash, sig, queue_exp, token_exp),
                )
                conn.commit()
            except Exception:
                conn.rollback()
                raise

        return HITLTransitionResult(
            checkpoint_id=checkpoint_id,
            plan_id=plan_id,
            status="PENDING_APPROVAL",
            revision_count=0,
        )

    def approve_and_resume(
        self,
        *,
        checkpoint_id: str,
        plan_id: str,
        reviewer_id: str,
        approval_token: str,
        now_ms: int | None = None,
    ) -> HITLTransitionResult:
        """Atomically approve and consume a checkpoint with SoD and constant-time token check."""
        norm_reviewer = _nfkc_id(reviewer_id)
        if not norm_reviewer:
            raise PermissionError("reviewer_id must be non-empty")

        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        token_hash = hashlib.sha256(approval_token.encode("utf-8")).hexdigest()

        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT tenant_id, requester_id, approval_token_hash, checkpoint_signature,
                           status, revision_count, queue_expires_at_ms, token_expires_at_ms
                    FROM hitl_checkpoints
                    WHERE checkpoint_id = ? AND plan_id = ?
                    """,
                    (checkpoint_id, plan_id),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Checkpoint not found: {checkpoint_id}")

                if not self._verify_checkpoint_sig(
                    presented_sig=str(row["checkpoint_signature"]),
                    checkpoint_id=checkpoint_id,
                    plan_id=plan_id,
                    tenant_id=str(row["tenant_id"]),
                    requester_id=str(row["requester_id"]),
                    approval_token_hash=str(row["approval_token_hash"]),
                ):
                    raise PermissionError("Checkpoint HMAC signature tampered")

                if _nfkc_id(str(row["requester_id"])) == norm_reviewer:
                    raise PermissionError("Separation of duties violation: reviewer_id cannot equal requester_id")

                if ts_ms >= int(row["queue_expires_at_ms"]):
                    conn.execute(
                        "UPDATE hitl_checkpoints SET status = 'EXPIRED_VOIDED' WHERE checkpoint_id = ?",
                        (checkpoint_id,),
                    )
                    conn.commit()
                    raise TimeoutError("HITL review queue 24h TTL expired (EXPIRED_VOIDED)")

                if not hmac.compare_digest(token_hash, str(row["approval_token_hash"])):
                    raise PermissionError("Invalid approval token")

                cur = conn.execute(
                    """
                    UPDATE hitl_checkpoints
                    SET consumed_at_ms = ?, reviewer_id = ?, status = 'APPROVED'
                    WHERE plan_id = ?
                      AND checkpoint_id = ?
                      AND approval_token_hash = ?
                      AND consumed_at_ms IS NULL
                      AND status = 'PENDING_APPROVAL'
                      AND ? < token_expires_at_ms
                    """,
                    (ts_ms, reviewer_id, plan_id, checkpoint_id, token_hash, ts_ms),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("HITL CAS failed: checkpoint already consumed, expired, or invalid state")

                conn.execute(
                    """
                    INSERT INTO hitl_audit_events (checkpoint_id, plan_id, actor_id, outcome, recorded_at_ms)
                    VALUES (?, ?, ?, 'APPROVED', ?)
                    """,
                    (checkpoint_id, plan_id, reviewer_id, ts_ms),
                )
                conn.commit()
                rev_count = int(row["revision_count"])
            except Exception:
                if conn.in_transaction:
                    conn.rollback()
                raise

        return HITLTransitionResult(
            checkpoint_id=checkpoint_id,
            plan_id=plan_id,
            status="APPROVED",
            revision_count=rev_count,
        )

    def is_plan_approved(self, *, plan_id: str, tenant_id: str) -> bool:
        """Verify an APPROVED checkpoint exists for (plan_id, tenant_id) with valid SoD."""
        if not plan_id.strip() or not tenant_id.strip():
            return False
        with contextlib.closing(self._connect_ro()) as conn:
            row = conn.execute(
                """
                SELECT requester_id, reviewer_id
                FROM hitl_checkpoints
                WHERE plan_id = ? AND tenant_id = ? AND status = 'APPROVED'
                  AND consumed_at_ms IS NOT NULL
                LIMIT 1
                """,
                (plan_id, tenant_id),
            ).fetchone()
        if row is None or row["reviewer_id"] is None:
            return False
        return _nfkc_id(str(row["requester_id"])) != _nfkc_id(str(row["reviewer_id"]))

    def reject_with_feedback(
        self,
        *,
        checkpoint_id: str,
        plan_id: str,
        reviewer_id: str,
        feedback: str,
        now_ms: int | None = None,
    ) -> HITLTransitionResult:
        """Reject with feedback, enforcing SoD, CAS status=PENDING_APPROVAL, and MAX_HITL_REVISIONS."""
        norm_reviewer = _nfkc_id(reviewer_id)
        if not norm_reviewer:
            raise PermissionError("reviewer_id must be non-empty")

        ts_ms = now_ms if now_ms is not None else int(time.time() * 1000)
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT requester_id, status, revision_count FROM hitl_checkpoints WHERE checkpoint_id = ? AND plan_id = ?",
                    (checkpoint_id, plan_id),
                ).fetchone()
                if row is None:
                    raise KeyError(f"Checkpoint not found: {checkpoint_id}")
                if _nfkc_id(str(row["requester_id"])) == norm_reviewer:
                    raise PermissionError("Separation of duties violation: reviewer_id cannot equal requester_id")
                if str(row["status"]) not in {"PENDING_APPROVAL", "REJECTED_WITH_FEEDBACK"}:
                    raise RuntimeError(f"HITL CAS failed: checkpoint status is {row['status']}, cannot reject")

                new_rev = int(row["revision_count"]) + 1
                new_status = "ESCALATED_MANUAL_REVIEW" if new_rev >= MAX_HITL_REVISIONS else "REJECTED_WITH_FEEDBACK"
                cur = conn.execute(
                    """
                    UPDATE hitl_checkpoints
                    SET status = ?, revision_count = ?, feedback = ?, reviewer_id = ?, consumed_at_ms = ?
                    WHERE checkpoint_id = ? AND plan_id = ? AND status IN ('PENDING_APPROVAL', 'REJECTED_WITH_FEEDBACK')
                    """,
                    (new_status, new_rev, feedback, reviewer_id, ts_ms, checkpoint_id, plan_id),
                )
                if cur.rowcount != 1:
                    raise RuntimeError("HITL CAS failed: checkpoint already consumed or invalid state")
                conn.commit()
            except Exception:
                if conn.in_transaction:
                    conn.rollback()
                raise

        return HITLTransitionResult(
            checkpoint_id=checkpoint_id,
            plan_id=plan_id,
            status=new_status,
            revision_count=new_rev,
        )

    async def approve_and_resume_async(
        self,
        *,
        checkpoint_id: str,
        plan_id: str,
        reviewer_id: str,
        approval_token: str,
        now_ms: int | None = None,
    ) -> HITLTransitionResult:
        """Async wrapper offloading SQLite WAL write to asyncio.to_thread()."""
        return await asyncio.to_thread(
            self.approve_and_resume,
            checkpoint_id=checkpoint_id,
            plan_id=plan_id,
            reviewer_id=reviewer_id,
            approval_token=approval_token,
            now_ms=now_ms,
        )
