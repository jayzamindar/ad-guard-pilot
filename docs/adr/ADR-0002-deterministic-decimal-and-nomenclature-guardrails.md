# ADR-0002: Deterministic `Decimal` Math, Nomenclature & Grounding Guardrails

- **Status:** Accepted (`CR-000`)
- **Date:** 2026-12-30
- **Governance Standard:** `v1.9.4`

## Context
LLM-calculated cross-channel media budget shifts introduce IEEE-754 floating-point drift, taxonomy/nomenclature drift breaks cross-publisher attribution, and unverified numbers in responses risk financial misreporting.

## Decision
1. **Zero-`float` `Decimal` Sandbox:** All currency, CPA, ROAS, and budget-shift fields use `decimal.Decimal` (`strict=True`), fixed-scale `.quantize(Decimal("0.01"))` canonical JSON serialization (banning `Decimal.normalize()`), and SQLite `TEXT` storage (`SUM(channel_budgets) == total_cap`, `$0.00` drift).
2. **Fail-Closed Nomenclature & Brand Safety (`Q5=B`):** Pure-Python regex/DMA taxonomy validation quarantines non-compliant briefs (`INVALID_NOMENCLATURE` / `BRAND_SAFETY_VIOLATION`) rather than permitting LLM auto-rewrites.
3. **Model Callbacks (`after_model_callback`):** Deterministically verify every `Spend`, `CPA`, `ROAS`, and `Impressions` claim in draft responses against verified tool call payloads (`UNGROUNDED_TOOL_CLAIM` on mismatch).

## Consequences
- Eliminates silent attribution drift and fabricated campaign metrics before user or A2A exposure.
