"""Phase 4 unit tests for deterministic heuristics, safety floors, and reference catalog."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from ad_guard_pilot.heuristics.catalog import CatalogNotFoundError, load_reference_catalog
from ad_guard_pilot.heuristics.engine import evaluate_campaign_heuristics
from ad_guard_pilot.heuristics.rules import (
    evaluate_brief_nomenclature,
    normalize_nfkc,
    synthesize_execution_payload,
    synthesize_rollback_payload,
    validate_shift_safety_floors,
)
from ad_guard_pilot.models.actions import ActionType
from ad_guard_pilot.models.telemetry import BriefNomenclaturePayload, CampaignTelemetry


def test_load_reference_catalog_and_catalog_not_found_error(tmp_path: Path) -> None:
    catalog = load_reference_catalog(Path("config/ad_benchmarks.json"))
    assert "paid_search" in catalog
    assert catalog["paid_search"].max_cpa_usd == Decimal("45.00")

    with pytest.raises(CatalogNotFoundError):
        load_reference_catalog(tmp_path / "missing.json")

    bad_file = tmp_path / "corrupt.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(CatalogNotFoundError):
        load_reference_catalog(bad_file)


def test_nfkc_and_shift_safety_floors() -> None:
    assert normalize_nfkc("  ｓｐｅｃｔｒｕｍ  ") == "spectrum"

    ok = validate_shift_safety_floors(
        client_id="spectrum_biz",
        campaign_id="camp_001",
        delta_amount_usd=Decimal("2500.00"),
        rolling_24h_usd=Decimal("2500.00"),
    )
    assert ok.passed is True

    over_action = validate_shift_safety_floors(
        client_id="spectrum_biz",
        campaign_id="camp_001",
        delta_amount_usd=Decimal("2500.01"),
        rolling_24h_usd=Decimal("0.00"),
    )
    assert over_action.passed is False
    assert over_action.reason_code == "PER_ACTION_CAP_EXCEEDED"

    over_24h = validate_shift_safety_floors(
        client_id="spectrum_biz",
        campaign_id="camp_001",
        delta_amount_usd=Decimal("1000.00"),
        rolling_24h_usd=Decimal("4500.00"),
    )
    assert over_24h.passed is False
    assert over_24h.reason_code == "ROLLING_24H_CAP_EXCEEDED"


def test_brief_nomenclature_and_brand_safety_checks() -> None:
    good_brief = BriefNomenclaturePayload(
        tenant_id="spectrum",
        client_id="spectrum_biz",
        brief_id="b_001",
        campaign_name="ＳＰＥＣＴＲＵＭ_DMA501_ACQ_Q4",
        dma_code="501",
        objective="acquisition",
        planned_budget_usd=Decimal("10000.00"),
    )
    assert evaluate_brief_nomenclature(good_brief).passed is True

    bad_nomenclature = good_brief.model_copy(update={"campaign_name": "invalid name"})
    res_bad = evaluate_brief_nomenclature(bad_nomenclature)
    assert res_bad.passed is False
    assert res_bad.reason_code == "INVALID_NOMENCLATURE"

    brand_unsafe = good_brief.model_copy(update={"campaign_name": "SPECTRUM_DMA501_GAMBLING_PROMO"})
    res_unsafe = evaluate_brief_nomenclature(brand_unsafe)
    assert res_unsafe.passed is False
    assert res_unsafe.reason_code == "BRAND_SAFETY_VIOLATION"


def test_deterministic_execution_and_rollback_synthesis_and_heuristics() -> None:
    telemetry = CampaignTelemetry(
        tenant_id="sharkninja",
        client_id="shark_us",
        campaign_id="camp_ninja_01",
        channel="ctv",
        daily_budget_usd=Decimal("3000.00"),
        spend_to_date_usd=Decimal("1200.00"),
        cpa_usd=Decimal("90.00"),
        target_cpa_usd=Decimal("45.00"),
        impressions=5000,
        clicks=200,
        conversions=10,
    )
    heuristic = evaluate_campaign_heuristics(telemetry)
    assert heuristic.recommended_action == ActionType.ANALYZE_CPA_ANOMALY

    exec_payload = synthesize_execution_payload(
        action_type=ActionType.REBALANCE_MICRO_BUDGET,
        tenant_id="sharkninja",
        client_id="shark_us",
        campaign_id="camp_ninja_01",
        delta_amount_usd=Decimal("500.00"),
        dry_run=True,
    )
    assert exec_payload["dry_run"] is True
    assert exec_payload["resource_uri"] == "ad://sharkninja/campaigns/camp_ninja_01"

    rollback = synthesize_rollback_payload(
        action_type=ActionType.REBALANCE_MICRO_BUDGET,
        tenant_id="sharkninja",
        client_id="shark_us",
        campaign_id="camp_ninja_01",
        delta_amount_usd=Decimal("500.00"),
        telemetry=telemetry,
    )
    assert rollback["mode"] == "RESTORE_CAMPAIGN_BUDGET"
    assert rollback["restore_delta_usd"] == "-500.00"
    assert rollback["prior_daily_budget_usd"] == "3000.00"
