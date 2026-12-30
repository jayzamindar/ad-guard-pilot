# ADR-0003: Platform-Injected Identity, Dual-Threshold HITL & MCP Tool Scoping

- **Status:** Accepted (`CR-000`)
- **Date:** 2026-12-30
- **Governance Standard:** `v1.9.4`

## Context
Multi-client agency workflows (`spectrum`, `sharkninja`, `tropical_smoothie`) face cross-tenant prompt-injection risks and rapid-fire micro-rebalance threshold evasion.

## Decision
1. **Platform-Injected OAuth/OIDC Claims:** `user_id`, `role`, and `entitled_client_ids` are injected exclusively from verified OAuth/OIDC JWT claims (or `api_principals` `X-Principal-Key`), stripping and overwriting any identity fields emitted in LLM tool arguments.
2. **Split `read-gateway` / `ops-gateway` + Cedar Policy:** `read-gateway` runs `mode=ro` with zero write credentials; `ops-gateway` enforces `policies/*.cedar` (`default-deny`, `forbid-wins`) and JIT credential brokering.
3. **Dual-Threshold HITL (`Q2=B`):** Enforce both per-action (`<= $2,500`) and rolling 24h cumulative (`<= $5,000` per `client_id` + `campaign_id`) caps before autonomous `REBALANCE_MICRO_BUDGET`, escalating excess to `hitl_checkpoints` (`POST /v1/plans/{plan_id}/resume`, `<= 300s` token, SoD `reviewer_id != requester_id`).

## Consequences
- Cross-tenant exfiltration attempts (e.g., `tropical_smoothie` probing `spectrum` BigQuery data) fail closed (`HTTP 403`) at the identity and MCP gateway layer.
