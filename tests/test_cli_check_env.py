"""Tests for `ad-guard-pilot check-env` preflight validation."""

from __future__ import annotations

import contextlib
import json
import sqlite3
from pathlib import Path

import pytest
from pydantic import SecretStr

from ad_guard_pilot.cli import main, run_check_env, run_replay_policy
from ad_guard_pilot.config import Settings
from ad_guard_pilot.ledger import LedgerStore


def test_check_env_passes_in_development(tmp_path: Path) -> None:
    """check-env passes in development when DB file does not yet exist."""
    settings = Settings(_env_file=None, environment="development", ledger_db_path=tmp_path / "missing.db")
    ok, lines = run_check_env(settings)
    assert ok is True
    assert "[check-env] PASS" in lines


def test_check_env_rejects_duplicate_previous_signing_secret(tmp_path: Path) -> None:
    """check-env fails closed if PLAN_SIGNING_SECRET_PREVIOUS equals PLAN_SIGNING_SECRET."""
    secret = "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6!"
    settings = Settings(
        _env_file=None,
        environment="development",
        ledger_db_path=tmp_path / "ledger.db",
        plan_signing_secret=SecretStr(secret),
        plan_signing_secret_previous=SecretStr(secret),
    )
    ok, lines = run_check_env(settings)
    assert ok is False
    assert any("PLAN_SIGNING_SECRET_PREVIOUS must differ" in line for line in lines)


def test_check_env_rejects_future_db_schema_version(tmp_path: Path) -> None:
    """check-env fails closed when SQLite PRAGMA user_version exceeds EXPECTED_SCHEMA_VERSION."""
    db_file = tmp_path / "future.db"
    with contextlib.closing(sqlite3.connect(str(db_file))) as conn:
        conn.execute("PRAGMA user_version = 999;")
    settings = Settings(_env_file=None, environment="development", ledger_db_path=db_file)
    ok, lines = run_check_env(settings)
    assert ok is False
    assert any("unsupported DB user_version=999" in line for line in lines)


def test_cli_check_env_exit_code(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """CLI `ad-guard-pilot check-env` returns 0 on valid dev config and 1 on invalid prod config."""
    dev_settings = Settings(_env_file=None, environment="development", ledger_db_path=tmp_path / "dev.db")
    monkeypatch.setattr("ad_guard_pilot.cli.get_settings", lambda: dev_settings)
    assert main(["check-env"]) == 0

    prod_settings = Settings(_env_file=None, environment="production", ledger_db_path=tmp_path / "prod.db")
    monkeypatch.setattr("ad_guard_pilot.cli.get_settings", lambda: prod_settings)
    assert main(["check-env"]) == 1


def test_replay_policy_cli_read_only_and_drift(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """replay-policy evaluates decision_ledger strictly read-only and detects policy drift."""
    db_path = tmp_path / "ledger.db"
    store = LedgerStore(db_path)
    secret = "TestSecretKeyForReplayPolicy123456!"

    # Row 1: Low-risk read -> ALLOW (matches Cedar permit-low-risk-tenant)
    store.append_decision(
        plan_id="PLAN-R1",
        tenant_id="spectrum",
        payload={
            "action_type": "READ_CAMPAIGN_PACING",
            "principal_role": "analyst",
            "principal_tenants": ["spectrum"],
            "risk_tier": 1,
            "hitl_approved": False,
            "cedar_decision": "ALLOW",
        },
        signing_secret=secret,
    )
    # Row 2: Unapproved high-risk recorded as ALLOW -> candidate Cedar DENY (drift=1)
    store.append_decision(
        plan_id="PLAN-R2",
        tenant_id="sharkninja",
        payload={
            "action_type": "EXECUTE_MEDIA_BUY",
            "principal_role": "analyst",
            "principal_tenants": ["sharkninja"],
            "risk_tier": 4,
            "hitl_approved": False,
            "cedar_decision": "ALLOW",
        },
        signing_secret=secret,
    )

    ok, _lines, summary = run_replay_policy(
        policy_file=Path("policies/ad_guard.cedar"),
        db_path=db_path,
    )
    assert ok is True
    assert summary["read_only_mode"] == "ro"
    assert summary["evaluated_rows"] == 2
    assert summary["allowed"] == 1
    assert summary["denied"] == 1
    assert summary["drift_count"] == 1
    assert summary["drifts"][0]["plan_id"] == "PLAN-R2"

    # CLI --json output and exit code 0
    monkeypatch.setattr(
        "ad_guard_pilot.cli.get_settings",
        lambda: Settings(_env_file=None, ledger_db_path=db_path),
    )
    assert main(["replay-policy", "--policy-file", "policies/ad_guard.cedar", "--json"]) == 0
    parsed = json.loads(capsys.readouterr().out)
    assert parsed["drift_count"] == 1

    # Missing DB fails closed with exit code 1
    assert (
        main(["replay-policy", "--policy-file", "policies/ad_guard.cedar", "--db-path", str(tmp_path / "nope.db")]) == 1
    )
