"""Fail-closed quarantine decision builder for Ad Guard Pilot."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.actions import ActionType, RiskTier
from ad_guard_pilot.models.plans import RemediationPlan


class QuarantineDecision(BaseModel):
    """Immutable quarantine record emitted on policy or grounding violation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    plan_id: str = Field(min_length=1, max_length=128)
    tenant_id: str = Field(min_length=1, max_length=64)
    reason_code: str = Field(min_length=1, max_length=64)
    detail: str = Field(min_length=1, max_length=1000)
    quarantined_at: datetime = Field(default_factory=lambda: datetime.now(UTC))


def build_quarantine_plan(
    *,
    plan_id: str,
    tenant_id: str,
    client_id: str,
    target_campaign_id: str,
    reason_code: str,
    detail: str,
    idempotency_key: str,
) -> RemediationPlan:
    """Construct a fail-closed Risk-5 quarantine RemediationPlan."""
    now = datetime.now(UTC)
    return RemediationPlan(
        plan_id=plan_id,
        tenant_id=tenant_id,
        client_id=client_id,
        action_type=ActionType.QUARANTINE_CAMPAIGN_ACTION,
        target_campaign_id=target_campaign_id,
        delta_amount_usd=Decimal("0.00"),
        total_budget_cap_usd=Decimal("0.00"),
        risk_tier=int(RiskTier.QUARANTINE),
        requires_hitl=True,
        idempotency_key=idempotency_key,
        rationale=f"[{reason_code}] {detail}",
        execution_payload={"mode": "QUARANTINE", "reason_code": reason_code},
        rollback_payload={"mode": "NOOP_QUARANTINE"},
        issued_at=now,
        expires_at=now + timedelta(seconds=300),
    )
