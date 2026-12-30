"""Strict Decimal verification sandbox and LIFO Saga compensating rollback (Task 4.13)."""

from __future__ import annotations

import contextlib
import json
import sqlite3
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from filelock import FileLock
from pydantic import BaseModel, ConfigDict

from ad_guard_pilot.models.telemetry import quantize_usd


def verify_double_entry_balance(
    debits: list[Decimal],
    credits: list[Decimal],
) -> tuple[bool, Decimal]:
    """Pure-Python Decimal-only verification sandbox asserting SUM(debits) == SUM(credits)."""
    total_debits = Decimal("0.00")
    total_credits = Decimal("0.00")
    for item in debits:
        if not isinstance(item, Decimal) or isinstance(item, bool):
            raise TypeError(f"Strict Decimal required for debits, got {type(item).__name__}")
        total_debits += quantize_usd(item)
    for item in credits:
        if not isinstance(item, Decimal) or isinstance(item, bool):
            raise TypeError(f"Strict Decimal required for credits, got {type(item).__name__}")
        total_credits += quantize_usd(item)

    variance = quantize_usd(total_debits - total_credits)
    return variance == Decimal("0.00"), variance


class SagaStep(BaseModel):
    """Immutable forward step + paired compensator definition."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    step_index: int
    tool_name: str
    args: dict[str, Any]
    compensator_tool: str
    compensator_args: dict[str, Any]


class SagaExecutionResult(BaseModel):
    """Immutable Saga execution & LIFO rollback outcome."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    saga_id: str
    status: str
    executed_steps: list[int]
    compensated_steps: list[int]
    quarantined: bool = False
    quarantine_reason: str | None = None


class SagaCoordinator:
    """SQLite WAL Saga coordinator with idempotency_key and LIFO compensating rollback."""

    def __init__(self, db_path: Path, *, lock_timeout_sec: float = 10.0) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = FileLock(f"{self.db_path}.lock", timeout=lock_timeout_sec)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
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

    def _record_event(
        self,
        *,
        idempotency_key: str,
        saga_id: str,
        step_index: int,
        phase: str,
        tool_name: str,
        args: dict[str, Any],
    ) -> bool:
        """Append-only step/compensate event; returns False if idempotency_key already recorded."""
        ts_ms = int(time.time() * 1000)
        with self._lock, contextlib.closing(self._connect()) as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                existing = conn.execute(
                    "SELECT 1 FROM saga_transactions WHERE idempotency_key = ?",
                    (idempotency_key,),
                ).fetchone()
                if existing is not None:
                    conn.rollback()
                    return False
                conn.execute(
                    """
                    INSERT INTO saga_transactions
                    (idempotency_key, saga_id, step_index, phase, tool_name, args_json, recorded_at_ms)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        idempotency_key,
                        saga_id,
                        step_index,
                        phase,
                        tool_name,
                        json.dumps(args, sort_keys=True, ensure_ascii=False),
                        ts_ms,
                    ),
                )
                conn.commit()
                return True
            except Exception:
                conn.rollback()
                raise

    def _record_dead_letter(self, *, saga_id: str, step_index: int, compensator_tool: str, error_detail: str) -> None:
        ts_ms = int(time.time() * 1000)
        with self._lock, contextlib.closing(self._connect()) as conn, conn:
            conn.execute(
                """
                INSERT INTO saga_dead_letters (saga_id, step_index, compensator_tool, error_detail, recorded_at_ms)
                VALUES (?, ?, ?, ?, ?)
                """,
                (saga_id, step_index, compensator_tool, error_detail, ts_ms),
            )

    def execute_saga(
        self,
        *,
        saga_id: str,
        steps: list[SagaStep],
        executor: Callable[[str, dict[str, Any]], None],
    ) -> SagaExecutionResult:
        """Execute steps 1..N; on failure, run paired compensators in strict LIFO order."""
        completed_stack: list[SagaStep] = []
        executed_indices: list[int] = []

        for step in steps:
            idem_key = f"{saga_id}:{step.step_index}:SAGA_STEP_EXEC"
            try:
                if self._record_event(
                    idempotency_key=idem_key,
                    saga_id=saga_id,
                    step_index=step.step_index,
                    phase="SAGA_STEP_EXEC",
                    tool_name=step.tool_name,
                    args=step.args,
                ):
                    executor(step.tool_name, step.args)
                completed_stack.append(step)
                executed_indices.append(step.step_index)
            except Exception:
                compensated_indices: list[int] = []
                for done_step in reversed(completed_stack):
                    comp_key = f"{saga_id}:{done_step.step_index}:SAGA_COMPENSATE"
                    try:
                        if self._record_event(
                            idempotency_key=comp_key,
                            saga_id=saga_id,
                            step_index=done_step.step_index,
                            phase="SAGA_COMPENSATE",
                            tool_name=done_step.compensator_tool,
                            args=done_step.compensator_args,
                        ):
                            executor(done_step.compensator_tool, done_step.compensator_args)
                        compensated_indices.append(done_step.step_index)
                    except Exception as comp_exc:
                        self._record_dead_letter(
                            saga_id=saga_id,
                            step_index=done_step.step_index,
                            compensator_tool=done_step.compensator_tool,
                            error_detail=str(comp_exc),
                        )
                        return SagaExecutionResult(
                            saga_id=saga_id,
                            status="SAGA_DEAD_LETTER",
                            executed_steps=executed_indices,
                            compensated_steps=compensated_indices,
                            quarantined=True,
                            quarantine_reason="SAGA_COMPENSATION_FAILED",
                        )

                return SagaExecutionResult(
                    saga_id=saga_id,
                    status="ROLLED_BACK",
                    executed_steps=executed_indices,
                    compensated_steps=compensated_indices,
                )

        return SagaExecutionResult(
            saga_id=saga_id,
            status="COMPLETED",
            executed_steps=executed_indices,
            compensated_steps=[],
        )
