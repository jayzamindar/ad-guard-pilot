"""Tests for SQLite WAL append-only decision_ledger and api_principals tenancy (Tasks 5.11, 6.3, 6.7)."""

from __future__ import annotations

import contextlib
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from ad_guard_pilot.ledger import GENESIS_HASH, LedgerStore
from ad_guard_pilot.ledger.store import SCHEMA_VERSION


def test_schema_migration_and_wal_mode(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    store = LedgerStore(db_path)

    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
        version = conn.execute("PRAGMA user_version;").fetchone()[0]
        tables = {
            str(r[0]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table', 'view')").fetchall()
        }

    assert str(mode).lower() == "wal"
    assert int(version) == SCHEMA_VERSION
    expected_tables = {
        "api_principals",
        "decision_ledger",
        "rag_chunks",
        "rag_chunks_fts",
        "hitl_checkpoints",
        "hitl_audit_events",
        "semantic_cache",
        "pii_token_vault",
        "saga_transactions",
        "saga_dead_letters",
        "long_term_memory",
    }
    assert expected_tables.issubset(tables)
    assert store.has_active_principals() is False


def test_api_principals_auth_revocation_and_expiry(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "ledger.db")

    with pytest.raises(ValueError, match="tenant_id"):
        store.register_principal(principal_id="bad", raw_key="secret-1", tenant_id="   ", role="analyst")

    rec = store.register_principal(
        principal_id="p-spec-1",
        raw_key="spec-key-123456",
        tenant_id="spectrum",
        role="controller",
    )
    assert rec.tenant_id == "spectrum"
    assert store.has_active_principals() is True

    authed = store.authenticate_principal("spec-key-123456")
    assert authed is not None
    assert authed.principal_id == "p-spec-1"
    assert store.authenticate_principal("wrong-key") is None

    # Immediate revocation (zero stale cache)
    assert store.revoke_principal("p-spec-1") is True
    assert store.authenticate_principal("spec-key-123456") is None

    # Expired principal rejected fail-closed
    past_ms = int(time.time() * 1000) - 1000
    store.register_principal(
        principal_id="p-exp",
        raw_key="exp-key-123456",
        tenant_id="sharkninja",
        role="analyst",
        expires_at_ms=past_ms,
    )
    assert store.authenticate_principal("exp-key-123456") is None


def test_decision_ledger_append_only_triggers_and_key_rotation(tmp_path: Path) -> None:
    db_path = tmp_path / "ledger.db"
    store = LedgerStore(db_path)

    secret_v1 = "secret-v1-32chars-minimum-entropy!"
    secret_v2 = "secret-v2-32chars-minimum-entropy!"

    e1 = store.append_decision(
        plan_id="PLAN-001",
        tenant_id="spectrum",
        payload={"action": "READ_CAMPAIGN_PACING", "delta": "0.00"},
        signing_secret=secret_v1,
    )
    e2 = store.append_decision(
        plan_id="PLAN-002",
        tenant_id="spectrum",
        payload={"action": "REBALANCE_MICRO_BUDGET", "delta": "25.00"},
        signing_secret=secret_v2,
    )

    assert e1.prev_entry_hash == GENESIS_HASH
    assert e2.prev_entry_hash == e1.entry_hash

    # Both active secrets verify all HMACs
    res_both = store.verify_ledger_chain(active_secrets=(secret_v2, secret_v1))
    assert res_both.valid is True
    assert res_both.checked_rows == 2
    assert res_both.hmac_verified_rows == 2

    # Retired secret_v1 still verifies full entry_hash chain without false failure
    res_v2_only = store.verify_ledger_chain(active_secrets=(secret_v2,))
    assert res_v2_only.valid is True
    assert res_v2_only.checked_rows == 2
    assert res_v2_only.hmac_verified_rows == 1

    # SQLite triggers block UPDATE and DELETE
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("UPDATE decision_ledger SET plan_id = 'TAMPERED' WHERE seq = 1;")
        with pytest.raises(sqlite3.DatabaseError, match="append-only"):
            conn.execute("DELETE FROM decision_ledger WHERE seq = 1;")

    listed = store.list_decisions(tenant_id="spectrum", limit=10)
    assert len(listed) == 2
    assert listed[0].plan_id == "PLAN-002"

    # Tampered HMAC detected when verifying with wrong secret of matching key_id? Test HMAC mismatch via wrong secret
    store.checkpoint_wal("PASSIVE")
    store.checkpoint_wal("TRUNCATE")


@pytest.mark.asyncio
async def test_parallel_writers_no_hash_chain_forks(tmp_path: Path) -> None:
    store = LedgerStore(tmp_path / "concurrent.db")
    secret = "parallel-writer-secret-32chars-min!"

    def _write_one(idx: int) -> int:
        entry = store.append_decision(
            plan_id=f"PLAN-{idx:03d}",
            tenant_id="spectrum",
            payload={"seq_idx": idx},
            signing_secret=secret,
        )
        return entry.seq

    with ThreadPoolExecutor(max_workers=12) as pool:
        seqs = list(pool.map(_write_one, range(12)))

    assert len(set(seqs)) == 12
    verification = store.verify_ledger_chain(active_secrets=(secret,))
    assert verification.valid is True
    assert verification.checked_rows == 12
    assert verification.hmac_verified_rows == 12

    await store.checkpoint_wal_async("TRUNCATE")
