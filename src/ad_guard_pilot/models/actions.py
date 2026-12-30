"""Canonical action types and risk tier mappings for Ad Guard Pilot."""

from __future__ import annotations

from enum import IntEnum, StrEnum


class ActionType(StrEnum):
    """Canonical Ad Guard Pilot action types."""

    READ_CAMPAIGN_PACING = "READ_CAMPAIGN_PACING"
    VALIDATE_BRIEF_NOMENCLATURE = "VALIDATE_BRIEF_NOMENCLATURE"
    ANALYZE_CPA_ANOMALY = "ANALYZE_CPA_ANOMALY"
    REBALANCE_MICRO_BUDGET = "REBALANCE_MICRO_BUDGET"
    PROPOSE_BUDGET_SHIFT = "PROPOSE_BUDGET_SHIFT"
    EXECUTE_MEDIA_BUY = "EXECUTE_MEDIA_BUY"
    QUARANTINE_CAMPAIGN_ACTION = "QUARANTINE_CAMPAIGN_ACTION"


class RiskTier(IntEnum):
    """Traffic-light risk tiers for action governance."""

    GREEN = 1
    YELLOW = 2
    RED = 3
    CRITICAL = 4
    QUARANTINE = 5


ACTION_RISK_TIER: dict[ActionType, RiskTier] = {
    ActionType.READ_CAMPAIGN_PACING: RiskTier.GREEN,
    ActionType.VALIDATE_BRIEF_NOMENCLATURE: RiskTier.GREEN,
    ActionType.ANALYZE_CPA_ANOMALY: RiskTier.GREEN,
    ActionType.REBALANCE_MICRO_BUDGET: RiskTier.YELLOW,
    ActionType.PROPOSE_BUDGET_SHIFT: RiskTier.RED,
    ActionType.EXECUTE_MEDIA_BUY: RiskTier.CRITICAL,
    ActionType.QUARANTINE_CAMPAIGN_ACTION: RiskTier.QUARANTINE,
}
