# Product Requirements Document (`docs/PRD.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`) | **Governance Standard:** `v1.9.4`

---

## 1. Product Objectives & KPIs
- **Zero Non-Deterministic Spend Drift:** `100%` of budget math uses `Decimal` (`SUM(channel_budgets) == total_cap`, `$0.00` drift).
- **Zero Cross-Tenant Leakage:** `ACL_LEAKAGE_RATE == 0.0` across `spectrum`, `sharkninja`, and `tropical_smoothie`.
- **100% Numerical Grounding:** Every `Spend`, `CPA`, `ROAS`, and `Impressions` figure in user responses traces to verified tool payloads via `after_model_callback`.
- **Latency & Resource Budget:** `p99 <= 3500 ms` (AI), `p99 <= 500 ms` (deterministic rules), `< 2048MB` RAM, `>= 90%` test coverage.

## 2. Functional Specifications (`FS-1` – `FS-8`)
| ID | Requirement | Acceptance Criteria |
|---|---|---|
| `FS-1` | **Platform-Injected Identity** | `user_id`, `role`, and `entitled_client_ids` come strictly from OAuth/OIDC JWT claims or `api_principals`; LLM tool-arg identity fields are stripped/overwritten. |
| `FS-2` | **Deterministic Nomenclature & Brand Safety** | Pure-Python regex/taxonomy validator rejects non-compliant campaign names (`INVALID_NOMENCLATURE`) or missing exclusion lists (`BRAND_SAFETY_VIOLATION`) fail-closed (`Q5=B`). |
| `FS-3` | **Hybrid ACL-Trimmed RAG & `ArtifactService`** | Pre-RRF ACL filtering across `Cloud SQL pgvector` / `Vertex AI Search` / `SharePoint` (`SQLite FTS5` in CI); large media plans stored out-of-band via `ArtifactService`; session compaction `< 4,000` tokens. |
| `FS-4` | **Model Tiering & `after_model_callback`** | `Gemini 3.8 Flash` (`gemini-3.8-flash-high`) escalates to `Gemini 3.8 Pro` / `Claude` (Vertex Model Garden) on `Risk >= 3` or confidence `< 0.75`; `after_model_callback` blocks ungrounded numbers (`UNGROUNDED_TOOL_CLAIM`). |
| `FS-5` | **Dual-Threshold HITL & Velocity Cap (`Q2=B`)** | Shifts `> $2,500` or rolling 24h cumulative shifts `> $5,000` per `(client_id, campaign_id)` pause in `hitl_checkpoints` (`<= 300s` execution token, SoD `reviewer_id != requester_id`). |
| `FS-6` | **Idempotent A2A Buying & LIFO Saga Rollback** | Outbound A2A calls (`max_attempts=3`, `hop_count <= 5`) require `idempotency_key` and paired LIFO compensating rollback tools (`SAGA_COMPENSATE` / `SAGA_DEAD_LETTER`). |
| `FS-7` | **Offline CI Adapters (`Q1=B`) & `BigQuery` Primary (`Q3=B`)** | Protocol-backed `ConnectorAdapter` runs deterministically offline in CI; `BigQuery` serves as primary telemetry store (`databricks.md` disabled by default). |
| `FS-8` | **Two-Tier Evals (`Recall@K`, `MRR`, `N >= 3`)** | Separate retrieval quality (`Recall@K >= 0.9`, `MRR >= 0.85`, `ACL_LEAKAGE_RATE == 0.0`) from `N >= 3` repeated-trial consistency/latency/cost variance gates. |
