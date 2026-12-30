"""Deterministic offline heuristic engine (Tertiary 100% uptime fallback)."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.telemetry import CampaignTelemetry


class HeuristicEvaluation(BaseModel):
    """Immutable deterministic heuristic evaluation result."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    recommended_action: ActionType
    cpa_ratio: Decimal
    rationale: str = Field(min_length=1, max_length=1000)


def evaluate_campaign_heuristics(telemetry: CampaignTelemetry) -> HeuristicEvaluation:
    """Evaluate campaign pacing and CPA health deterministically without an LLM."""
    if telemetry.target_cpa_usd <= Decimal("0.00"):
        return HeuristicEvaluation(
            recommended_action=ActionType.ANALYZE_CPA_ANOMALY,
            cpa_ratio=Decimal("0.00"),
            rationale="Target CPA is zero; routed to read-only anomaly analysis.",
        )

    cpa_ratio = (telemetry.cpa_usd / telemetry.target_cpa_usd).quantize(Decimal("0.01"))
    if cpa_ratio >= Decimal("1.50"):
        return HeuristicEvaluation(
            recommended_action=ActionType.ANALYZE_CPA_ANOMALY,
            cpa_ratio=cpa_ratio,
            rationale=f"CPA ratio {cpa_ratio}x exceeds 1.50x threshold; flagging anomaly.",
        )

    return HeuristicEvaluation(
        recommended_action=ActionType.READ_CAMPAIGN_PACING,
        cpa_ratio=cpa_ratio,
        rationale=f"Campaign pacing nominal (CPA ratio {cpa_ratio}x).",
    )
