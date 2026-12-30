"""Application configuration loaded from environment variables and .env."""

from __future__ import annotations

from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

_PLACEHOLDER_PREFIXES = ("changeme", "local-demo", "replace-me", "placeholder")


class Settings(BaseSettings):
    """Typed runtime configuration for Ad Guard Pilot."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Runtime & Server
    environment: Literal["development", "staging", "production"] = "development"
    port: int = Field(default=8080, ge=1, le=65535)
    log_level: str = "INFO"
    require_auth: bool = True
    sse_drain_timeout_sec: int = Field(default=15, ge=1)

    # Primary LLM (Google Gemini)
    gemini_api_key: SecretStr | None = None
    gemini_model_name: str = "gemini-3.8-flash-high"
    gemini_thinking_budget: int = Field(default=2048, ge=0)
    gemini_max_output_tokens: int = Field(default=8192, ge=1, le=8192)

    # Secondary Fallback LLM (OpenRouter)
    openrouter_api_key: SecretStr | None = None
    openrouter_fallback_model: str = "openrouter/qwen-2.5-coder-32b-instruct"

    # Zero-Trust Security & Signing Secrets
    mcp_api_key: SecretStr | None = None
    allow_shared_mcp_key_fallback: bool = False
    plan_signing_secret: SecretStr | None = None
    plan_signing_secret_previous: SecretStr | None = None
    plan_signing_rotation_max_age_hours: int = Field(default=24, ge=1)
    ad_guard_pilot_webhook_secret: SecretStr | None = None

    # Policy, Shadow Mode & Persistence
    policy_mode: Literal["ENFORCE", "LOG_ONLY"] = "ENFORCE"
    shadow_mode: bool = False
    ledger_db_path: Path = Path("data/ad_ledger.db")
    audit_log_dir: Path = Path("audit_logs")
    filelock_timeout_sec: float = Field(default=10.0, gt=0.0)

    # Circuit Breakers & Step Caps
    ram_watchdog_mb: int = Field(default=1750, ge=256)
    max_session_token_budget: int = Field(default=500_000, ge=1)
    daily_api_cost_limit_usd: Decimal = Field(default=Decimal("10.00"))
    max_agent_steps: int = Field(default=12, ge=1)
    max_tool_calls_per_turn: int = Field(default=6, ge=1)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()


def validate_production_secrets(settings: Settings) -> list[str]:
    """Return a list of configuration errors for fail-closed environment checks."""
    errors: list[str] = []
    if settings.environment != "production":
        return errors

    if settings.policy_mode == "LOG_ONLY":
        errors.append("POLICY_MODE=LOG_ONLY is forbidden in production (must be ENFORCE)")

    required_secrets: tuple[tuple[str, SecretStr | None], ...] = (
        ("MCP_API_KEY", settings.mcp_api_key),
        ("PLAN_SIGNING_SECRET", settings.plan_signing_secret),
        ("AD_GUARD_PILOT_WEBHOOK_SECRET", settings.ad_guard_pilot_webhook_secret),
    )
    for env_name, secret in required_secrets:
        if secret is None:
            errors.append(f"{env_name} is missing in production")
            continue
        raw = secret.get_secret_value().strip()
        if len(raw) < 32:
            errors.append(f"{env_name} must be at least 32 characters in production")
        elif raw.lower().startswith(_PLACEHOLDER_PREFIXES):
            errors.append(f"{env_name} uses a placeholder prefix in production")
        elif len(set(raw)) < 10:
            errors.append(f"{env_name} has insufficient character diversity/entropy in production")
    return errors
