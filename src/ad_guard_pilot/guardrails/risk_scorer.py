"""Deterministic risk scoring for Ad Guard Pilot actions."""

from __future__ import annotations

from decimal import Decimal

from ad_guard_pilot.models.actions import ACTION_RISK_TIER, ActionType, RiskTier
from ad_guard_pilot.models.telemetry import quantize_usd

MICRO_REBALANCE_LIMIT_USD = Decimal("2500.00")
ROLLING_24H_VELOCITY_CAP_USD = Decimal("5000.00")


def score_action_risk(
    action_type: ActionType,
    delta_amount_usd: Decimal,
    rolling_24h_usd: Decimal = Decimal("0.00"),
) -> tuple[int, bool]:
    """Return (risk_tier, requires_hitl) using deterministic budget & velocity thresholds."""
    base_tier = ACTION_RISK_TIER[action_type]
    abs_delta = quantize_usd(abs(delta_amount_usd))
    projected_24h = quantize_usd(abs(rolling_24h_usd) + abs_delta)

    if action_type == ActionType.QUARANTINE_CAMPAIGN_ACTION:
        return int(RiskTier.QUARANTINE), True

    if action_type == ActionType.REBALANCE_MICRO_BUDGET and (
        abs_delta > MICRO_REBALANCE_LIMIT_USD or projected_24h > ROLLING_24H_VELOCITY_CAP_USD
    ):
        return int(RiskTier.RED), True

    tier_value = int(base_tier)
    requires_hitl = tier_value >= int(RiskTier.RED)
    return tier_value, requires_hitl
