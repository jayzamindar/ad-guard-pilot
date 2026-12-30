# Audit & Remediation Ledger (`AUDIT_REMEDIATION_LOG.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`)  
**Lead Architect:** Principal AI Systems Architect, Lead SRE & Staff Security Engineer  
**Status:** Living Engineering Plan & Feature / Remediation Ledger  
**Target Standard:** Tier-1 Enterprise Production Grade  

---

## 1. Purpose & Protocol

This document serves as the standardized, permanent audit and remediation ledger for `ad-guard-pilot`. While [`Blueprint_Debug_Log.md`](Blueprint_Debug_Log.md) tracks runtime incidents, build failures, and historical forensic loophole regressions, `AUDIT_REMEDIATION_LOG.md` tracks **proactive feature additions, post-audit security remediations, and master architectural enhancements** across the lifecycle of the project.

### Mandatory Update Protocol for Engineers and Autonomous Agents:
1. **Trigger Condition:** Whenever a new capability, architectural pattern, security control, CI/CD gate, or cross-model red-team finding is remediated or added, the engineer/agent must append a structured entry to this ledger.
2. **Atomic Verification:** Never log a feature or remediation as complete until verifiable automated tests pass cleanly and static analysis passes.
3. **Traceability:** Link every entry to its corresponding Phase, Task ID, or Adversarial Audit ID (e.g., `Phase 0.9`, `GEM-LH-025`, `EBP-LH-028`).
4. **Handoff Prerequisite:** Under the **Fresh-Session Handoff Protocol**, updating this ledger is a mandatory prerequisite prior to committing state and issuing the fresh-session handoff prompt.

---

## 2. Chronological Feature & Remediation Ledger

| Date / Version | Phase / Audit ID | Feature / Remediation Added | Files Modified | Verification Proof (Tests / CI / Commit) |
|---|---|---|---|---|
| 2026-12-30 / `v1.0.0` | Phase 0.0 (Project Initialized) | Initialized project governance suite from universal template for `ad-guard-pilot`. | `GEMINI.md`, `Enterprise_Blueprint.md`, `README.md` | Master constitutional invariants, 12-phase roadmap, and remediation ledger seeded; ready for Phase -1 & Phase 0.1. |
| 2026-12-30 / `v1.9.4` | Phase -1 & Phase 0 (`CR-000`) | Approved `Q1–Q5 = Option B`; generated `docs/BUSINESS_BRIEF_QUESTIONS.md`, `URD.md`, `PRD.md`, `TRD.md`, `ARCHITECTURE.md`, `ADR-0001..0003`, `DEVIATION_LOG.md`, and synced `README.md` for Spectrum, SharkNinja, and Tropical Smoothie Cafe. | `docs/*.md`, `docs/adr/*.md`, `README.md`, `Enterprise_Blueprint.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, `pytest` all passing. |
| 2026-12-30 / `v1.9.4` | Phase 1 (Tasks `1.1–1.6`) | Added `pyyaml>=6.0.2`, `types-PyYAML>=6.0.12`, `[project.scripts]` (`ad-guard-pilot`) in `pyproject.toml`; completed `.env.example`; implemented `ad-guard-pilot check-env` in `src/ad_guard_pilot/cli.py` + `tests/test_cli_check_env.py`; generated `uv.lock` and verified editable install & firewalls. | `pyproject.toml`, `.env.example`, `src/ad_guard_pilot/cli.py`, `tests/test_cli_check_env.py`, `uv.lock`, `Enterprise_Blueprint.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `uv lock --check`, `ruff`, `mypy`, and `ad-guard-pilot check-env` pass. |
| 2026-12-30 / `v1.9.4` | Phase 3 (Tasks `3.1–3.15`) | Implemented 3-tier LLM cascade (`PrimaryReasonerClient` -> `OpenRouterFallbackClient` -> `evaluate_campaign_heuristics`), `500k`/`$10` & `1750MB` circuit breakers, `clean_gemini_schema()`, PromptOps (`prompts/modules/`), `skills/campaign_pacing/SKILL.md` loader, Hybrid FTS5+RRF (`k=60`) RAG, `TenantSemanticCache` (`Risk>=3` bypass), bidirectional tool-output guardrails, `PIITokenVault`, `before_model_callback`/`after_model_callback`, `ArtifactService`, and session compaction. | `src/ad_guard_pilot/reasoner/*.py`, `src/ad_guard_pilot/rag/*.py`, `src/ad_guard_pilot/guardrails/tool_output.py`, `src/ad_guard_pilot/guardrails/pii_vault.py`, `prompts/modules/*.md`, `skills/campaign_pacing/SKILL.md`, `tests/test_reasoner.py`, `Enterprise_Blueprint.md`, `PROJECT_MAP.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, and `pytest` (`36 passed`, `91.01%` coverage). |
| 2026-12-30 / `v1.9.4` | Phase 4 (Tasks `4.1–4.14`) | Implemented NFKC safety floors (`<=$2,500` per-action, `<=$5,000`/24h), nomenclature & brand-safety checks, `config/ad_benchmarks.json` + `CatalogNotFoundError`, `GuardrailEngine` (execution/rollback synthesis, quarantine, `--dry-run`, platform-injected identity, `RLIMIT_DATA`), canonical HMAC-SHA256 + idempotency, `HITLStore` (`24h` queue / `<=300s` CAS + SoD), `policies/ad_guard.cedar` (`default-deny`, `forbid-wins`), `Decimal` sandbox + LIFO `SagaCoordinator`, and `master_template` pytest marker hygiene. | `src/ad_guard_pilot/heuristics/*.py`, `src/ad_guard_pilot/guardrails/*.py`, `config/ad_benchmarks.json`, `policies/ad_guard.cedar`, `pyproject.toml`, `tests/test_init_project.py`, `tests/test_heuristics.py`, `tests/test_guardrails.py`, `Enterprise_Blueprint.md`, `PROJECT_MAP.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, and `pytest` (`46 passed, 33 skipped`, `91.34%` coverage). |
| 2026-12-30 / `v1.9.4` | Phase 6 (Tasks `6.1–6.8`) | Implemented thread-safe `AuditMetrics`, daily `AuditLogExporter` (`audit-YYYY-MM-DD.jsonl`, `50MB`/file, `30d`, `500MB` cap), and `ObservabilityManager` with explicit `.shutdown()` teardown in `src/ad_guard_pilot/observability.py`; implemented `(tenant_id, user_id, agent_id)` `MemoryService` with Cedar gating, write/recall PII/injection scrubbing, `<untrusted_telemetry_data>` recall wrapping, `top_k <= 5` (`< 1,500` tokens), and `TTL=90d` in `src/ad_guard_pilot/rag/memory.py`; upgraded `LedgerStore._migrate()` (`PRAGMA user_version = 2`) and `cli.py` to provision `FTS5`, `hitl_checkpoints`, `semantic_cache`, `pii_token_vault`, `saga_transactions`, `saga_dead_letters`, and `long_term_memory`. | `src/ad_guard_pilot/observability.py`, `src/ad_guard_pilot/rag/memory.py`, `src/ad_guard_pilot/rag/__init__.py`, `src/ad_guard_pilot/ledger/store.py`, `src/ad_guard_pilot/cli.py`, `tests/test_ledger.py`, `tests/test_observability_and_memory.py`, `Enterprise_Blueprint.md`, `PROJECT_MAP.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, and `pytest` (`91.08%` coverage). |
| 2026-12-30 / `v1.9.4` | Phase 7 (Tasks `7.1–7.8`) | Built `EVAL-001`–`EVAL-030` in `evals/golden_cases.json` for Spectrum, SharkNinja, and Tropical Smoothie Cafe; authored `tests/test_golden_evals.py` (`ScriptedAnswerLLM` parallel model-grid, decoupled retrieval `Recall@K`/`MRR`/`ACL_LEAKAGE_RATE==0.0`, `N >= 3` variance gates, semantic cache isolation, 12-writer ledger concurrency); added `create_default_app()` in `server_sse.py`; authored multi-stage CIS `10001:10001` `@sha256:` `Dockerfile` and verified live `/health` HTTP 200; hardened `.github/workflows/ci.yml` (Python `3.13` + `3.14` `continue-on-error: true`, `uv lock --check`, `pip-audit`, PEP 639 license check, secret-scan, 40-char SHA-pinned actions, SBOM/`cosign`); authored `docs/MANUAL_TESTING_GUIDE.md`. | `evals/golden_cases.json`, `tests/test_golden_evals.py`, `src/ad_guard_pilot/mcp/server_sse.py`, `src/ad_guard_pilot/mcp/__init__.py`, `Dockerfile`, `.github/workflows/ci.yml`, `docs/MANUAL_TESTING_GUIDE.md`, `Enterprise_Blueprint.md`, `PROJECT_MAP.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, `pytest` (`>= 90%` cov), and Docker `/health` HTTP 200 pass. |
| 2026-12-30 / `v1.9.4` | Phase 9 (Tasks `9.1–9.22`) | Hardened `?apiKey=` auth + `uvicorn.access` `SensitiveQueryParamFilter` attachment in `server_sse.py` and `verify_plan_with_rotation()` (`PLAN_SIGNING_SECRET_PREVIOUS`) in `crypto.py`; authored `tests/test_phase9_hardening.py` verifying all 22 enterprise security & zero-hallucination controls (SSE 10MB chunk counter, `asyncio.to_thread()`, canonical HMAC, domain pacing/spend floors, quarantine on invalid enum/missing rollback, `clean_gemini_schema` `$ref`/`anyOf`/`ALLOWED_GEMINI_FIELDS`, `<think>` stripping, `current_time >= expires_at`, NFKC, `hmac.compare_digest()`, `CatalogNotFoundError`, WAL hash chain). | `src/ad_guard_pilot/mcp/server_sse.py`, `src/ad_guard_pilot/guardrails/crypto.py`, `tests/test_phase9_hardening.py`, `Enterprise_Blueprint.md`, `PROJECT_MAP.md`, `BUILD_PROMPT.md` | `verify_skeleton.py`, `ruff`, `mypy`, and `pytest` (`>= 90%` cov) pass. |

---

## 3. Build Token & Cost FinOps Ledger

> **Protocol:** Populated upfront in **Phase -1** after confirming active coding model(s) and per-1M input/output token rates (`[User-Confirmed Rate]` or `[Estimated Planning Rate]`). Updated at the end of every phase alongside the 5-Part Fresh-Session Handoff Block using exact IDE/API dashboard numbers or deterministic `chars // 4` file-I/O measurements (`[Est. chars//4]`), and finalized in **Phase 12.5** (*Initial Estimate vs. Final Cumulative Tokens & USD Cost*).

| Phase | Active Model | Est. Input Tokens | Est. Output Tokens | Actual/Measured Tokens | Rate ($/1M In / Out) | Est. Cost (USD) | Actual Cost (USD) | Source (Measured vs. Est.) |
|---|---|---|---|---|---|---|---|---|
| Phase -1 | Builder Tier | 25,000 | 6,000 | ~24,000 | `$0.30 / $2.50` | $0.02 | $0.02 | `[Est. chars//4]` |
| Phase 0 | Builder Tier | 60,000 | 25,000 | ~55,000 | `$0.30 / $2.50` | $0.08 | $0.07 | `[Est. chars//4]` |
| Phase 1 | Builder Tier | 30,000 | 8,000 | ~28,000 | `$0.30 / $2.50` | $0.03 | $0.03 | `[Est. chars//4]` |
| Phase 2 | Builder Tier | 35,000 | 10,000 | ~32,000 | `$0.30 / $2.50` | $0.04 | $0.04 | `[Est. chars//4]` |
| Phase 3 | Builder Tier | 45,000 | 14,000 | ~48,000 | `$0.30 / $2.50` | $0.05 | $0.05 | `[Est. chars//4]` |
| Phase 4 | Builder Tier | 45,000 | 15,000 | ~46,000 | `$0.30 / $2.50` | $0.05 | $0.05 | `[Est. chars//4]` |
| Phase 5 | Builder Tier | 45,000 | 15,000 | ~44,000 | `$0.30 / $2.50` | $0.05 | $0.05 | `[Est. chars//4]` |
| Phase 6 | Builder Tier | 35,000 | 10,000 | ~31,000 | `$0.30 / $2.50` | $0.04 | $0.03 | `[Est. chars//4]` |
| Phase 7 | Builder Tier | 45,000 | 15,000 | ~42,000 | `$0.30 / $2.50` | $0.05 | $0.04 | `[Est. chars//4]` |
| Phase 8 | Builder Tier | 35,000 | 12,000 | ~38,000 | `$0.30 / $2.50` | $0.04 | $0.04 | `[Est. chars//4]` |
| Phase 9 | Deep-Reasoning Tier | 35,000 | 10,000 | ~34,000 | `$0.30 / $2.50` | $0.04 | $0.04 | `[Est. chars//4]` |
| Phase 10 | _Pending Phase -1_ | 0 | 0 | — | — | $0.00 | — | `[Pending]` |
| Phase 11 | _Pending Phase -1_ | 0 | 0 | — | — | $0.00 | — | `[Pending]` |
| Phase 12 | _Pending Phase -1_ | 0 | 0 | — | — | $0.00 | — | `[Pending]` |
| **Cumulative Total** | **All Phases** | **435,000** | **140,000** | **~422,000** | **—** | **$0.49** | **$0.46** | **Initial Est. vs. Final Actual** |
