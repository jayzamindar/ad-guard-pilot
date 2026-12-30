"""Deterministic Ad Guard Pilot safety floors, nomenclature, brand safety, and rollback synthesis."""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.guardrails.risk_scorer import (
    MICRO_REBALANCE_LIMIT_USD,
    ROLLING_24H_VELOCITY_CAP_USD,
)
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.telemetry import BriefNomenclaturePayload, CampaignTelemetry, quantize_usd

_NOMENCLATURE_RE = re.compile(r"^[A-Z0-9]+_[A-Z0-9]{2,16}_[A-Z0-9_]{3,64}$")
_BRAND_SAFETY_BLOCKLIST: frozenset[str] = frozenset(
    {
        "gambling",
        "adult",
        "counterfeit",
        "malware",
        "pharma_unverified",
        "illegal_weapons",
    }
)


class SafetyFloorResult(BaseModel):
    """Immutable result of deterministic safety-floor and nomenclature evaluation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    passed: bool
    reason_code: str | None = None
    detail: str = Field(default="")


def normalize_nfkc(value: str) -> str:
    """Normalize text via Unicode NFKC and strip surrounding whitespace."""
    return unicodedata.normalize("NFKC", value).strip()


def validate_shift_safety_floors(
    *,
    client_id: str,
    campaign_id: str,
    delta_amount_usd: Decimal,
    rolling_24h_usd: Decimal = Decimal("0.00"),
) -> SafetyFloorResult:
    """Enforce <= $2,500 per-action and <= $5,000/24h rolling shift caps per client+campaign."""
    norm_client = normalize_nfkc(client_id)
    norm_campaign = normalize_nfkc(campaign_id)
    if not norm_client or not norm_campaign:
        return SafetyFloorResult(passed=False, reason_code="INVALID_IDENTIFIER", detail="Empty client or campaign ID")

    abs_delta = quantize_usd(abs(delta_amount_usd))
    projected_24h = quantize_usd(abs(rolling_24h_usd) + abs_delta)

    if abs_delta > MICRO_REBALANCE_LIMIT_USD:
        return SafetyFloorResult(
            passed=False,
            reason_code="PER_ACTION_CAP_EXCEEDED",
            detail=f"Shift ${abs_delta} exceeds per-action floor ${MICRO_REBALANCE_LIMIT_USD}",
        )
    if projected_24h > ROLLING_24H_VELOCITY_CAP_USD:
        return SafetyFloorResult(
            passed=False,
            reason_code="ROLLING_24H_CAP_EXCEEDED",
            detail=(
                f"Projected 24h shift ${projected_24h} for {norm_client}:{norm_campaign} "
                f"exceeds ${ROLLING_24H_VELOCITY_CAP_USD}"
            ),
        )
    return SafetyFloorResult(passed=True)


def evaluate_brief_nomenclature(brief: BriefNomenclaturePayload) -> SafetyFloorResult:
    """Enforce NFKC fail-closed nomenclature regex and brand-safety checks."""
    norm_name = normalize_nfkc(brief.campaign_name).upper()
    norm_objective = normalize_nfkc(brief.objective).casefold()

    for blocked in _BRAND_SAFETY_BLOCKLIST:
        if blocked in norm_name.casefold() or blocked in norm_objective:
            return SafetyFloorResult(
                passed=False,
                reason_code="BRAND_SAFETY_VIOLATION",
                detail=f"Blocked brand-safety term '{blocked}' detected in brief {brief.brief_id}",
            )

    if not _NOMENCLATURE_RE.fullmatch(norm_name):
        return SafetyFloorResult(
            passed=False,
            reason_code="INVALID_NOMENCLATURE",
            detail=f"Campaign name '{norm_name}' violates <CLIENT>_<DMA>_<OBJECTIVE> nomenclature",
        )
    return SafetyFloorResult(passed=True)


def synthesize_execution_payload(
    *,
    action_type: ActionType,
    tenant_id: str,
    client_id: str,
    campaign_id: str,
    delta_amount_usd: Decimal,
    dry_run: bool = False,
) -> dict[str, Any]:
    """Deterministically synthesize execution_payload without LLM command generation."""
    norm_tenant = normalize_nfkc(tenant_id)
    norm_client = normalize_nfkc(client_id)
    norm_campaign = normalize_nfkc(campaign_id)
    quantized_delta = str(quantize_usd(delta_amount_usd))

    return {
        "action_type": action_type.value,
        "tenant_id": norm_tenant,
        "client_id": norm_client,
        "target_campaign_id": norm_campaign,
        "delta_amount_usd": quantized_delta,
        "dry_run": dry_run,
        "resource_uri": f"ad://{norm_tenant}/campaigns/{norm_campaign}",
    }


def synthesize_rollback_payload(
    *,
    action_type: ActionType,
    tenant_id: str,
    client_id: str,
    campaign_id: str,
    delta_amount_usd: Decimal,
    telemetry: CampaignTelemetry | None = None,
) -> dict[str, Any]:
    """Deterministically synthesize a compensating rollback_payload for any ActionType."""
    norm_tenant = normalize_nfkc(tenant_id)
    norm_client = normalize_nfkc(client_id)
    norm_campaign = normalize_nfkc(campaign_id)
    inverse_delta = str(quantize_usd(-delta_amount_usd))

    if action_type in {
        ActionType.READ_CAMPAIGN_PACING,
        ActionType.VALIDATE_BRIEF_NOMENCLATURE,
        ActionType.ANALYZE_CPA_ANOMALY,
    }:
        return {"mode": "READ_ONLY_NOOP", "target_campaign_id": norm_campaign}

    if action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION:
        return {"mode": "NOOP_QUARANTINE", "target_campaign_id": norm_campaign}

    return {
        "mode": "RESTORE_CAMPAIGN_BUDGET",
        "tenant_id": norm_tenant,
        "client_id": norm_client,
        "target_campaign_id": norm_campaign,
        "restore_delta_usd": inverse_delta,
        "prior_daily_budget_usd": str(telemetry.daily_budget_usd) if telemetry else "0.00",
    }
