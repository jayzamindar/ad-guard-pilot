"""Gate 0B Walking Skeleton & Plumbing Validation for Ad Guard Pilot."""

from __future__ import annotations

import argparse
import sys
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

_SRC_DIR = str(Path(__file__).resolve().parent.parent / "src")
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

from ad_guard_pilot.config import Settings, get_settings, validate_production_secrets  # noqa: E402
from ad_guard_pilot.models import ActionType, CampaignTelemetry  # noqa: E402
from ad_guard_pilot.observability import emit_structured_event  # noqa: E402


class _SkeletonContractProbe(BaseModel):
    """Fail-closed Pydantic v2 contract probe for Gate 0B."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    record_id: str = Field(min_length=1)
    tenant_id: str = Field(min_length=1)
    amount: Decimal
    observed_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


_SkeletonContractProbe.model_rebuild(_types_namespace={"Decimal": Decimal, "datetime": datetime})


def check_config_and_secrets(
    settings: Settings,
    *,
    require_secrets: bool = False,
) -> tuple[bool, list[str]]:
    """Validate runtime config and secret presence without printing secret values."""
    messages: list[str] = []
    ok = True

    messages.append(
        f"[config] environment={settings.environment} "
        f"policy_mode={settings.policy_mode} "
        f"shadow_mode={settings.shadow_mode} "
        f"port={settings.port}"
    )

    secret_fields = (
        ("MCP_API_KEY", settings.mcp_api_key),
        ("PLAN_SIGNING_SECRET", settings.plan_signing_secret),
        ("AD_GUARD_PILOT_WEBHOOK_SECRET", settings.ad_guard_pilot_webhook_secret),
    )
    for name, secret in secret_fields:
        is_present = secret is not None and bool(secret.get_secret_value().strip())
        status = "PRESENT" if is_present else "MISSING"
        messages.append(f"[iam-secret] {name}={status}")
        if require_secrets and not is_present:
            ok = False
            messages.append(f"[iam-secret] FAIL: {name} is required but missing")

    prod_errors = validate_production_secrets(settings)
    if prod_errors:
        ok = False
        for err in prod_errors:
            messages.append(f"[iam-secret] FAIL: {err}")

    return ok, messages


def check_gateway_config(settings: Settings) -> tuple[bool, list[str]]:
    """Validate gateway port, auth, and persistence path configuration."""
    messages: list[str] = []
    ok = True

    if not (1 <= settings.port <= 65535):
        ok = False
        messages.append(f"[gateway] FAIL: invalid port {settings.port}")
    if not str(settings.ledger_db_path).strip():
        ok = False
        messages.append("[gateway] FAIL: ledger_db_path is empty")
    if not str(settings.audit_log_dir).strip():
        ok = False
        messages.append("[gateway] FAIL: audit_log_dir is empty")

    if ok:
        messages.append(
            f"[gateway] OK: port={settings.port} "
            f"require_auth={settings.require_auth} "
            f"ledger_db={settings.ledger_db_path}"
        )
    return ok, messages


def check_observability() -> tuple[bool, list[str]]:
    """Validate observability runtime readiness."""
    payload = emit_structured_event(event_name="gate_0b_probe", tenant_id="tenant-skeleton")
    if '"event_name": "gate_0b_probe"' not in payload:
        return False, ["[observability] FAIL: emit_structured_event returned malformed JSON"]
    return True, ["[observability] OK: telemetry runtime hook ready (ad-guard-pilot-skeleton)"]


def check_pydantic_contracts() -> tuple[bool, list[str]]:
    """Validate fail-closed Pydantic v2 contracts (extra='forbid', frozen=True)."""
    messages: list[str] = []
    _ = ActionType.READ_CAMPAIGN_PACING
    _ = CampaignTelemetry(
        tenant_id="tenant-skeleton",
        client_id="spectrum",
        campaign_id="CMP-001",
        channel="paid_search",
        daily_budget_usd=Decimal("1000.00"),
        spend_to_date_usd=Decimal("250.00"),
        cpa_usd=Decimal("12.50"),
        target_cpa_usd=Decimal("15.00"),
        impressions=1000,
        clicks=100,
        conversions=8,
    )
    probe = _SkeletonContractProbe(
        record_id="REC-SKELETON-001",
        tenant_id="tenant-skeleton",
        amount=Decimal("100.00"),
    )

    try:
        _SkeletonContractProbe.model_validate(
            {
                "record_id": "REC-SKELETON-002",
                "tenant_id": "tenant-skeleton",
                "amount": "100.00",
                "unexpected_extra": "must-fail",
            }
        )
    except ValidationError:
        pass
    else:
        messages.append("[contracts] FAIL: extra='forbid' did not reject unknown field")
        return False, messages

    try:
        probe.tenant_id = "mutated"  # type: ignore[misc]
    except ValidationError:
        pass
    else:
        messages.append("[contracts] FAIL: frozen=True did not reject mutation")
        return False, messages

    messages.append("[contracts] OK: extra='forbid' and frozen=True verified")
    return True, messages


def run_skeleton_checks(
    settings: Settings | None = None,
    *,
    require_secrets: bool = False,
) -> tuple[bool, list[str]]:
    """Run all Gate 0B walking-skeleton checks and return (passed, log_lines)."""
    active_settings = settings if settings is not None else get_settings()
    all_messages: list[str] = []
    checks = (
        check_config_and_secrets(active_settings, require_secrets=require_secrets),
        check_gateway_config(active_settings),
        check_observability(),
        check_pydantic_contracts(),
    )
    passed = True
    for check_ok, lines in checks:
        all_messages.extend(lines)
        if not check_ok:
            passed = False
    status_line = "GATE 0B SKELETON: PASS" if passed else "GATE 0B SKELETON: FAIL"
    all_messages.append(status_line)
    return passed, all_messages


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for Gate 0B walking-skeleton validation."""
    parser = argparse.ArgumentParser(description="Gate 0B Walking Skeleton Check")
    parser.add_argument(
        "--require-secrets",
        action="store_true",
        help="Fail if MCP_API_KEY, PLAN_SIGNING_SECRET, or AD_GUARD_PILOT_WEBHOOK_SECRET is unset.",
    )
    args = parser.parse_args(argv)
    passed, lines = run_skeleton_checks(require_secrets=args.require_secrets)
    for line in lines:
        print(line)
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
