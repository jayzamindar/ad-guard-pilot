# Business Brief Clarification & Stakeholder Sign-Off (`docs/BUSINESS_BRIEF_QUESTIONS.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`) — Autonomous Media Campaign Operations & Agentic Buying Control Plane
**Target Platform:** HorizonOS Labs (`Agent Q` & `Blu`)
**Governance Standard:** `v1.9.4`

---

## Document Version & Stakeholder Revision History

| Version | Date | Author | Summary of Changes |
|---|---|---|---|
| `v1.0` | 2026-12-30 | Principal AI Architect | Initial Phase `-1` Gap Analysis (`Q1–Q5`) with Option B defaults approved (`Q1=B, Q2=B, Q3=B, Q4=B, Q5=B`). |

---

## Stakeholder Sign-Off (`CR-000`)

| Change ID | Stakeholder | Decision | Approved Options | Timestamp |
|---|---|---|---|---|
| `CR-000` | Product / Platform Owner | `APPROVED — Execute Phase 0` | `Q1=B, Q2=B, Q3=B, Q4=B, Q5=B` | 2026-12-30 |

---

## Clarification Questions & Approved Decisions (`Q1–Q5`)

### Q1 — Connector Execution Mode in Local Dev & CI
*Why it matters:* BigQuery, Cloud SQL (`pgvector`), Vertex AI Search, and Microsoft 365 / SharePoint Graph require live cloud credentials that cannot run in offline CI (`pytest`).
- [ ] **Option A:** Live GCP/M365 SDK calls only (requires cloud sandbox credentials for all tests).
- [x] **Option B (Architect Recommended Default):** Protocol-backed `ConnectorAdapter` interfaces with deterministic local/SQLite WAL + synthetic fixture adapters (`spectrum`, `sharkninja`, `tropical_smoothie`) for offline CI, and live GCP/M365 adapters enabled via environment flags in staging/prod.
- [ ] **Option C:** Mock HTTP server sidecars in Docker Compose for every external API.
> **Rationale:** Guarantees 100% deterministic offline CI/CD execution (`pytest -q`) with zero cloud credential leakage while keeping production GCP/M365 adapters strictly typed behind shared protocols.

### Q2 — HITL Materiality & Cumulative Velocity Cap
*Why it matters:* Prevents "salami-slicing" `$1,200` micro-rebalances to bypass the `$2,500` HITL gate.
- [ ] **Option A:** Per-action `$2,500` threshold only (no cumulative velocity cap).
- [x] **Option B (Architect Recommended Default):** Per-action `<= $2,500` **plus** rolling 24h cumulative cap `<= $5,000` per `client_id` + `campaign_id`, escalating excess to `hitl_checkpoints` (`POST /v1/plans/{plan_id}/resume`).
- [ ] **Option C:** Require HITL on 100% of budget shifts regardless of dollar amount.
> **Rationale:** Preserves autonomous micro-rebalancing for low-risk campaigns (`tropical_smoothie`) while blocking rapid-fire threshold evasion.

### Q3 — Telemetry Warehouse Scope (`BigQuery` vs. `Databricks`)
*Why it matters:* Avoids building unused connector boilerplate and extra dependencies.
- [ ] **Option A:** Build both BigQuery and Databricks Unity Catalog connectors in Phase 5.
- [x] **Option B (Architect Recommended Default):** BigQuery as primary telemetry warehouse (matching Sections 2–4 of `docs/BUSINESS_BRIEF.md`), keeping `databricks.md` as an optional disabled-by-default adapter.
- [ ] **Option C:** Databricks-first, BigQuery secondary.
> **Rationale:** Aligns directly with the GCP-native target stack (`BigQuery` + `Cloud Storage` + `Cloud SQL pgvector`) without inflating container size or dependencies.

### Q4 — Service Topology (`2048MB` Golden Path vs. 3-Service Split)
*Why it matters:* Directly impacts container RAM, cold-start latency, and `docker-compose.prod.yml` / `deploy/` complexity.
- [ ] **Option A:** 3 separate containers/services (`orchestrator`, `mcp-gateway`, `a2a-buying`) from Day 1.
- [x] **Option B (Architect Recommended Default):** Modular FastAPI/MCP routers (`read-gateway`, `ops-gateway`, `a2a-buying`) deployable as a single `2048MB` Golden Path container locally/Cloud Run *and* splittable into independent Cloud Run / K8s / Vertex Agent Engine services via config flags.
- [ ] **Option C:** Monolithic CLI-only without SSE/A2A endpoints.
> **Rationale:** Meets the `2048MB` RAM ceiling cleanly in local dev and single-container Cloud Run while preserving clean `read-gateway` vs. `ops-gateway` blast-radius boundaries.

### Q5 — Brand-Safety & Nomenclature Rule Strictness
*Why it matters:* Determines whether non-compliant campaign names or missing brand-safety exclusions quarantine or auto-fix.
- [ ] **Option A:** Warn-only on nomenclature drift; allow campaign creation.
- [x] **Option B (Architect Recommended Default):** Fail-closed quarantine (`INVALID_NOMENCLATURE` / `BRAND_SAFETY_VIOLATION`) on regex/taxonomy failure or missing exclusion lists, with structured remediation feedback.
- [ ] **Option C:** Allow LLM to rewrite campaign names without deterministic regex validation.
> **Rationale:** Enforces deterministic taxonomy governance so cross-publisher attribution never breaks silently.
