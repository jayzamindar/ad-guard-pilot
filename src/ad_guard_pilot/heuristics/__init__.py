"""Deterministic heuristics, reference catalog, and safety floor rules."""

from __future__ import annotations

from ad_guard_pilot.heuristics.catalog import CatalogNotFoundError, ChannelBenchmark, load_reference_catalog
from ad_guard_pilot.heuristics.engine import HeuristicEvaluation, evaluate_campaign_heuristics
from ad_guard_pilot.heuristics.rules import (
    SafetyFloorResult,
    evaluate_brief_nomenclature,
    normalize_nfkc,
    synthesize_execution_payload,
    synthesize_rollback_payload,
    validate_shift_safety_floors,
)

__all__ = [
    "CatalogNotFoundError",
    "ChannelBenchmark",
    "HeuristicEvaluation",
    "SafetyFloorResult",
    "evaluate_brief_nomenclature",
    "evaluate_campaign_heuristics",
    "load_reference_catalog",
    "normalize_nfkc",
    "synthesize_execution_payload",
    "synthesize_rollback_payload",
    "validate_shift_safety_floors",
]
