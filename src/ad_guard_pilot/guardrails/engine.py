"""Deterministic GuardrailEngine: execution/rollback synthesis, quarantine, identity, RLIMIT_DATA."""

from __future__ import annotations

import sys
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.guardrails.crypto import IdempotencyCache, sign_plan
from ad_guard_pilot.guardrails.quarantine import build_quarantine_plan
from ad_guard_pilot.guardrails.risk_scorer import score_action_risk
from ad_guard_pilot.heuristics.rules import (
    normalize_nfkc,
    synthesize_execution_payload,
    synthesize_rollback_payload,
    validate_shift_safety_floors,
)
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.plans import RemediationPlan
from ad_guard_pilot.models.telemetry import CampaignTelemetry, quantize_usd
from ad_guard_pilot.reasoner.client import get_process_rss_mb

_IDENTITY_FIELDS = frozenset({"user_id", "role", "tenant_id", "entitled_tenant_ids"})


class PlatformIdentity(BaseModel):
    """Verified platform OAuth/OIDC or api_principals identity (never from LLM args)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    user_id: str = Field(min_length=1, max_length=128)
    role: str = Field(min_length=1, max_length=64)
    entitled_tenant_ids: tuple[str, ...] = Field(min_length=1)


def strip_and_inject_identity(tool_args: dict[str, Any], identity: PlatformIdentity) -> dict[str, Any]:
    """Discard LLM-emitted identity fields and inject verified platform session identity."""
    cleaned = {k: v for k, v in tool_args.items() if k not in _IDENTITY_FIELDS}
    cleaned["user_id"] = identity.user_id
    cleaned["role"] = identity.role
    cleaned["tenant_id"] = identity.entitled_tenant_ids[0]
    cleaned["entitled_tenant_ids"] = list(identity.entitled_tenant_ids)
    return cleaned


def enforce_worker_memory_ceiling(max_data_mb: int = 2048, *, watchdog_mb: int = 1750) -> tuple[bool, float]:
    """Apply POSIX RLIMIT_DATA (clamped via getrlimit) and check physical RSS."""
    if sys.platform != "win32":
        import resource  # type: ignore[import-not-found]

        limit_bytes = max_data_mb * 1024 * 1024
        soft, hard = resource.getrlimit(resource.RLIMIT_DATA)
        if hard != resource.RLIM_INFINITY:
            target_soft = min(limit_bytes, hard)
        else:
            target_soft = limit_bytes
        if soft == resource.RLIM_INFINITY or soft > target_soft:
            resource.setrlimit(resource.RLIMIT_DATA, (target_soft, hard))

    rss_mb = get_process_rss_mb()
    return rss_mb < float(watchdog_mb), rss_mb


class GuardrailEngine:
    """Deterministic guardrail engine overseeing plan synthesis, quarantine, and signing."""

    def __init__(
        self,
        *,
        signing_secret: str,
        key_id: str = "primary",
        idempotency_cache: IdempotencyCache | None = None,
    ) -> None:
        self._signing_secret = signing_secret
        self._key_id = key_id
        self._idempotency = idempotency_cache or IdempotencyCache()

    def build_and_seal_plan(
        self,
        *,
        plan_id: str,
        tenant_id: str,
        client_id: str,
        raw_action_type: str,
        target_campaign_id: str,
        delta_amount_usd: Decimal,
        total_budget_cap_usd: Decimal,
        rationale: str,
        idempotency_key: str,
        rolling_24h_usd: Decimal = Decimal("0.00"),
        telemetry: CampaignTelemetry | None = None,
        rollback_override: dict[str, Any] | None = None,
        dry_run: bool = False,
        ttl_seconds: int = 300,
    ) -> RemediationPlan:
        """Validate action, synthesize execution & rollback payloads, quarantine on violation, and sign."""
        cached = self._idempotency.get(idempotency_key)
        if cached is not None:
            return cached

        norm_tenant = normalize_nfkc(tenant_id)
        norm_client = normalize_nfkc(client_id)
        norm_campaign = normalize_nfkc(target_campaign_id)

        try:
            action_type = ActionType(normalize_nfkc(raw_action_type).upper())
        except ValueError:
            quarantined = build_quarantine_plan(
                plan_id=plan_id,
                tenant_id=norm_tenant or "unknown",
                client_id=norm_client or "unknown",
                target_campaign_id=norm_campaign or "unknown",
                reason_code="INVALID_ACTION_ENUM_TYPE",
                detail=f"Unallowlisted action_type '{raw_action_type}' rejected fail-closed.",
                idempotency_key=idempotency_key,
            )
            signed_q = sign_plan(quarantined, self._signing_secret, key_id=self._key_id)
            self._idempotency.put(signed_q)
            return signed_q

        # Safety floor enforcement for budget-mutating actions
        if action_type in {
            ActionType.REBALANCE_MICRO_BUDGET,
            ActionType.PROPOSE_BUDGET_SHIFT,
            ActionType.EXECUTE_MEDIA_BUY,
        }:
            floor_res = validate_shift_safety_floors(
                client_id=norm_client,
                campaign_id=norm_campaign,
                delta_amount_usd=delta_amount_usd,
                rolling_24h_usd=rolling_24h_usd,
            )
            if not floor_res.passed and action_type == ActionType.REBALANCE_MICRO_BUDGET:
                quarantined = build_quarantine_plan(
                    plan_id=plan_id,
                    tenant_id=norm_tenant,
                    client_id=norm_client,
                    target_campaign_id=norm_campaign,
                    reason_code=floor_res.reason_code or "SAFETY_FLOOR_VIOLATION",
                    detail=floor_res.detail,
                    idempotency_key=idempotency_key,
                )
                signed_q = sign_plan(quarantined, self._signing_secret, key_id=self._key_id)
                self._idempotency.put(signed_q)
                return signed_q

        risk_tier, requires_hitl = score_action_risk(
            action_type=action_type,
            delta_amount_usd=delta_amount_usd,
            rolling_24h_usd=rolling_24h_usd,
        )

        # Unconditional deterministic execution_payload overwrite
        execution_payload = synthesize_execution_payload(
            action_type=action_type,
            tenant_id=norm_tenant,
            client_id=norm_client,
            campaign_id=norm_campaign,
            delta_amount_usd=delta_amount_usd,
            dry_run=dry_run,
        )

        # Deterministic rollback synthesis (or explicit override check for Risk >= 3)
        if rollback_override is not None:
            rollback_payload = rollback_override
        else:
            rollback_payload = synthesize_rollback_payload(
                action_type=action_type,
                tenant_id=norm_tenant,
                client_id=norm_client,
                campaign_id=norm_campaign,
                delta_amount_usd=delta_amount_usd,
                telemetry=telemetry,
            )

        if risk_tier >= 3 and not rollback_payload:
            quarantined = build_quarantine_plan(
                plan_id=plan_id,
                tenant_id=norm_tenant,
                client_id=norm_client,
                target_campaign_id=norm_campaign,
                reason_code="MISSING_MANDATORY_ROLLBACK",
                detail=f"Risk tier {risk_tier} >= 3 requires non-empty rollback_payload.",
                idempotency_key=idempotency_key,
            )
            signed_q = sign_plan(quarantined, self._signing_secret, key_id=self._key_id)
            self._idempotency.put(signed_q)
            return signed_q

        now = datetime.now(UTC)
        plan = RemediationPlan(
            plan_id=plan_id,
            tenant_id=norm_tenant,
            client_id=norm_client,
            action_type=action_type,
            target_campaign_id=norm_campaign,
            delta_amount_usd=quantize_usd(delta_amount_usd),
            total_budget_cap_usd=quantize_usd(total_budget_cap_usd),
            risk_tier=risk_tier,
            requires_hitl=requires_hitl,
            idempotency_key=idempotency_key,
            rationale=rationale,
            execution_payload=execution_payload,
            rollback_payload=rollback_payload,
            issued_at=now,
            expires_at=now + timedelta(seconds=ttl_seconds),
        )
        signed = sign_plan(plan, self._signing_secret, key_id=self._key_id)
        self._idempotency.put(signed)
        return signed
