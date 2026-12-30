"""Tests for `ad-guard-pilot check-env` preflight validation."""

from __future__ import annotations

import contextlib
import sqlite3
from pathlib import Path

import pytest
from pydantic import SecretStr

from ad_guard_pilot.cli import main, run_check_env
from ad_guard_pilot.config import Settings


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
