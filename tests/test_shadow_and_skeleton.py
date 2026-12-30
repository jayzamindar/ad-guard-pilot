"""Tests for Gate 5 shadow_mode config parsing and Gate 0B verify_skeleton.py."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest
from pydantic import SecretStr

from ad_guard_pilot.config import Settings


def _load_verify_skeleton() -> ModuleType:
    """Load scripts/verify_skeleton.py as a module without mutating sys.path."""
    script_path = Path(__file__).resolve().parent.parent / "scripts" / "verify_skeleton.py"
    spec = importlib.util.spec_from_file_location("verify_skeleton", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_shadow_mode_defaults_to_false(monkeypatch: pytest.MonkeyPatch) -> None:
    """shadow_mode defaults to False without altering policy_mode."""
    monkeypatch.delenv("SHADOW_MODE", raising=False)
    monkeypatch.delenv("POLICY_MODE", raising=False)
    settings = Settings(_env_file=None)
    assert settings.shadow_mode is False
    assert settings.policy_mode == "ENFORCE"


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        ("true", True),
        ("True", True),
        ("1", True),
        ("false", False),
        ("False", False),
        ("0", False),
    ],
)
def test_shadow_mode_env_parsing(
    monkeypatch: pytest.MonkeyPatch,
    raw_value: str,
    expected: bool,
) -> None:
    """SHADOW_MODE environment variable parses cleanly into bool."""
    monkeypatch.setenv("SHADOW_MODE", raw_value)
    settings = Settings(_env_file=None)
    assert settings.shadow_mode is expected
    assert settings.policy_mode == "ENFORCE"


def test_env_example_documents_shadow_mode() -> None:
    """Verify .env.example includes SHADOW_MODE=false."""
    env_example = Path(__file__).resolve().parent.parent / ".env.example"
    content = env_example.read_text(encoding="utf-8")
    assert "SHADOW_MODE=false" in content


def test_verify_skeleton_passes_and_redacts_secrets() -> None:
    """Gate 0B skeleton passes in development and never prints secret values."""
    mod = _load_verify_skeleton()
    sentinel_secret = "super-secret-value-never-print-9876543210"
    settings = Settings(
        _env_file=None,
        environment="development",
        shadow_mode=True,
        mcp_api_key=SecretStr(sentinel_secret),
        plan_signing_secret=SecretStr(sentinel_secret),
        ad_guard_pilot_webhook_secret=SecretStr(sentinel_secret),
    )
    passed, lines = mod.run_skeleton_checks(settings, require_secrets=True)
    joined = "\n".join(lines)
    assert passed is True
    assert "GATE 0B SKELETON: PASS" in lines
    assert "shadow_mode=True" in joined
    assert "[iam-secret] MCP_API_KEY=PRESENT" in joined
    assert sentinel_secret not in joined


def test_verify_skeleton_fails_when_required_secrets_missing() -> None:
    """Gate 0B skeleton fails closed when require_secrets=True and secrets are absent."""
    mod = _load_verify_skeleton()
    settings = Settings(_env_file=None, environment="development")
    passed, lines = mod.run_skeleton_checks(settings, require_secrets=True)
    joined = "\n".join(lines)
    assert passed is False
    assert "GATE 0B SKELETON: FAIL" in lines
    assert "MCP_API_KEY=MISSING" in joined


def test_verify_skeleton_fails_on_invalid_production_secrets() -> None:
    """Gate 0B skeleton fails closed in production when secrets are missing/placeholder."""
    mod = _load_verify_skeleton()
    settings = Settings(
        _env_file=None,
        environment="production",
        policy_mode="LOG_ONLY",
    )
    passed, lines = mod.run_skeleton_checks(settings, require_secrets=False)
    joined = "\n".join(lines)
    assert passed is False
    assert "GATE 0B SKELETON: FAIL" in lines
    assert "POLICY_MODE=LOG_ONLY is forbidden in production" in joined


def test_verify_skeleton_fails_on_low_entropy_or_placeholder_secret() -> None:
    """Gate 0B skeleton rejects placeholder-prefixed and low-entropy secrets in production."""
    mod = _load_verify_skeleton()
    placeholder_settings = Settings(
        _env_file=None,
        environment="production",
        policy_mode="ENFORCE",
        mcp_api_key=SecretStr("placeholder-secret-value-at-least-32-chars"),
        plan_signing_secret=SecretStr("A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6!"),
        ad_guard_pilot_webhook_secret=SecretStr("Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4!"),
    )
    passed_p, lines_p = mod.run_skeleton_checks(placeholder_settings, require_secrets=True)
    assert passed_p is False
    assert "GATE 0B SKELETON: FAIL" in lines_p
    assert "placeholder prefix in production" in "\n".join(lines_p)

    low_entropy_settings = Settings(
        _env_file=None,
        environment="production",
        policy_mode="ENFORCE",
        mcp_api_key=SecretStr("aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"),
        plan_signing_secret=SecretStr("A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6!"),
        ad_guard_pilot_webhook_secret=SecretStr("Z9y8X7w6V5u4T3s2R1q0P9o8N7m6L5k4!"),
    )
    passed_e, lines_e = mod.run_skeleton_checks(low_entropy_settings, require_secrets=True)
    assert passed_e is False
    assert "GATE 0B SKELETON: FAIL" in lines_e
    assert "insufficient character diversity/entropy" in "\n".join(lines_e)


def test_verify_skeleton_cli_main_exit_codes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """CLI main() returns 0 on pass and 1 on --require-secrets failure."""
    mod = _load_verify_skeleton()
    monkeypatch.delenv("MCP_API_KEY", raising=False)
    monkeypatch.delenv("PLAN_SIGNING_SECRET", raising=False)
    monkeypatch.delenv("AD_GUARD_PILOT_WEBHOOK_SECRET", raising=False)
    monkeypatch.setattr(mod, "get_settings", lambda: Settings(_env_file=None))

    fail_code = mod.main(["--require-secrets"])
    fail_out = capsys.readouterr().out
    assert fail_code == 1
    assert "GATE 0B SKELETON: FAIL" in fail_out

    pass_code = mod.main([])
    pass_out = capsys.readouterr().out
    assert pass_code == 0
    assert "GATE 0B SKELETON: PASS" in pass_out
