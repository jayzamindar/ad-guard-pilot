# Build Prompt Chain (`BUILD_PROMPT.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`)
**Package:** `src/ad_guard_pilot/`
**MCP URI Prefix:** `ad://`
**Governance Standard:** Enterprise AI Agent Blueprint `v1.9.3`
**Initialized:** 2026-12-30

> **Incremental Phase Ledger Rule:** At the end of **every phase** (`Phase -1` through `Phase 12`), before printing the 5-Part Fresh-Session Handoff Prompt in chat, append that phase's completed summary and next-phase 5-Part Handoff Prompt block to this file (`encoding="utf-8"`), cross-referenced to `Enterprise_Blueprint.md` and `AUDIT_REMEDIATION_LOG.md`.

---

## Phase -1: Interactive Architect PLAN Mode & Domain Bootstrapper

### Completed Summary
- Initialized `ad-guard-pilot` from Enterprise AI Agent Blueprint `v1.9.3`.
- Pending Phase -1 Gap Analysis, `docs/Business_Brief_Questions.md` (`A / B / C` checkboxes), Model Stack & Pricing Confirmation, Tech Stack Trade-Offs, FinOps Budget Table, and `APPROVED` Domain Contract Adaptation.

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase -1 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase -1 Bootstrap)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase -1 (Task `0.0`; `Enterprise_Blueprint.md` lines 35–40) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]` (or `[DEEP-REASONING TIER]` for optional `Phase -1.5` `AUDIT BRIEF` red-team pass).
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `docs/BUSINESS_BRIEF.md`, and `GEMINI.md` Phase -1 rules.
3. **Explicit Domain & Security Constraints:** Enforce Blank-Brief Guardrail, plain-English `A / B / C` checkboxes in `docs/Business_Brief_Questions.md`, explicit `encoding="utf-8"`, and HALT for `"APPROVED"` before modifying `[DOMAIN REFERENCE]` sections.
4. **TDD & Verification Gate:** Verify `docs/Business_Brief_Questions.md` and `AUDIT_REMEDIATION_LOG.md` Section 3 budget table are populated before `"APPROVED"` adaptation.
5. **Next Handoff Instruction:** Regardless of model family (Gemini, Claude, Qwen, DeepSeek, GPT, Cline, Cursor), append the completed Phase -1 summary and Phase 0 5-part handoff prompt to `BUILD_PROMPT.md` and emit it in chat upon completion.
```

---

## Phase 0: Requirements, Architecture & Navigation Hub (Completed)

### Completed Summary
- Saved finalized stakeholder sign-off (`CR-000`, `Q1–Q5 = Option B`) to `docs/BUSINESS_BRIEF_QUESTIONS.md`.
- Authored `docs/URD.md`, `docs/PRD.md`, `docs/TRD.md`, `docs/ARCHITECTURE.md` (with Mermaid flow & sequence diagrams), `docs/adr/ADR-0001..0003`, `docs/DEVIATION_LOG.md`, and updated `docs/DAY1_OPERATIONS_RUNBOOK.md` and `README.md` for Spectrum, SharkNinja, and Tropical Smoothie Cafe.
- Marked Phase 0 `[x]` in `Enterprise_Blueprint.md` and logged `CR-000` in `AUDIT_REMEDIATION_LOG.md`.

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 1 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 1 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 1 (Tasks `1.1–1.6`; `Enterprise_Blueprint.md` lines 53–59) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `docs/TRD.md`, `pyproject.toml`, and `.env.example`.
3. **Explicit Domain & Security Constraints:** Enforce Python 3.13+, `pydantic` v2 (`extra="forbid", frozen=True`), `uv lock --check`, `.env` firewall hygiene, `datetime.now(timezone.utc)`, and explicit `encoding="utf-8"`.
4. **TDD & Verification Gate:** Run `python scripts/verify_skeleton.py && ruff check src/ tests/ && ruff format --check src/ tests/ && mypy src/ && pytest -q --tb=short`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 1 summary + Phase 2 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```

---

## Phase 1: Foundation, Packaging & Environment Security (Completed)

### Completed Summary
- Updated `pyproject.toml` with `pyyaml>=6.0.2`, `types-PyYAML>=6.0.12`, and `[project.scripts]` (`ad-guard-pilot = "ad_guard_pilot.cli:main"`).
- Completed `.env.example` with `GEMINI_*`, `SEMANTIC_CACHE_*`, circuit breaker defaults, and `Copy-Item`/`.env` setup instructions; verified `.dockerignore`, `.claudeignore`, `.cursorignore`, and `.gitignore` (`git check-ignore -v .env`).
- Implemented `ad-guard-pilot check-env` in `src/ad_guard_pilot/cli.py` and unit tests in `tests/test_cli_check_env.py`.
- Generated and verified `uv.lock` (`uv lock --check`) and synced editable dev environment (`uv sync --all-extras`).

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 2 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 2 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 2 (Tasks `2.1–2.4`; `Enterprise_Blueprint.md` lines 60–65) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `docs/TRD.md`, `docs/ARCHITECTURE.md`, and `src/ad_guard_pilot/config.py`.
3. **Explicit Domain & Security Constraints:** Enforce Python 3.13+, `pydantic` v2 (`extra="forbid", frozen=True`), `Decimal` (`strict=True`, `.quantize(Decimal("0.01"))`) for financial amounts, canonical `ActionType` Enum (`READ_CAMPAIGN_PACING`, `VALIDATE_BRIEF_NOMENCLATURE`, `ANALYZE_CPA_ANOMALY`, `REBALANCE_MICRO_BUDGET`, `PROPOSE_BUDGET_SHIFT`, `EXECUTE_MEDIA_BUY`, `QUARANTINE_CAMPAIGN_ACTION`), `datetime.now(timezone.utc)`, and explicit `encoding="utf-8"`.
4. **TDD & Verification Gate:** Author `tests/test_schemas.py` and run `python scripts/verify_skeleton.py && ruff check src/ tests/ && ruff format --check src/ tests/ && mypy src/ && pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 2 summary + Phase 3 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 2: Package Decomposition, Domain Contracts & Walking Skeleton (Completed)

### Completed Summary
- Decomposed `src/ad_guard_pilot/` into `models/` (`ActionType` `StrEnum`, `RiskTier`, `CampaignTelemetry`, `BriefNomenclaturePayload`, `RemediationPlan` with `<=300s` TTL, `HITLCheckpoint` with SoD, `A2ATaskEnvelope`, `AuditEvent`, `CitationSpan`), `guardrails/` (`risk_scorer.py`, `quarantine.py`), `heuristics/` (`engine.py`), `reasoner/` (`client.py`, `openrouter.py`, `prompt_compiler.py`), `ledger/` (`store.py`), `mcp/` (`server_stdio.py`, `server_sse.py`), and `observability.py`.
- Preserved backward-compatibility aliases (`AdActionType`, `AdRemediationPlan`, `PilotSettings`) in `src/ad_guard_pilot/__init__.py` and `models/__init__.py`.
- Updated `scripts/verify_skeleton.py` (Gate 0B) and authored `tests/test_schemas.py` (`97.00%` coverage across `src/ad_guard_pilot/`).
- Marked Phase 2 `[x]` in `Enterprise_Blueprint.md` and updated `AUDIT_REMEDIATION_LOG.md` Section 3 & `PROJECT_MAP.md`.

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 3 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 3 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 3 (Tasks `3.1–3.15`; `Enterprise_Blueprint.md` lines 66–81) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `governance/modules/evals_and_observability.md`, `governance/modules/rag_and_memory.md`, `governance/modules/agentcore_and_policy.md`, and `src/ad_guard_pilot/reasoner/`.
3. **Explicit Domain & Security Constraints:** Enforce 3-tier LLM cascade (`PrimaryReasonerClient` -> `OpenRouterFallbackClient` -> `evaluate_campaign_heuristics`), `500k`/`$10` circuit breakers, `1750MB` RAM watchdog, `clean_gemini_schema()` (`ALLOWED_GEMINI_FIELDS`), `<untrusted_telemetry_data>` + NFKC sanitization, `skills/<name>/SKILL.md` (`exec()`/`eval()` & symlink ban), SQLite FTS5 + vector RRF (`k=60`, `UNGROUNDED_CITATION`), tenant-scoped semantic cache (`Risk >= 3` bypass), pre-LLM PII tokenization (`pii_token_vault`), `RAG_INSUFFICIENT_EVIDENCE`, and `before_model_callback`/`after_model_callback` (`UNGROUNDED_TOOL_CLAIM`).
4. **TDD & Verification Gate:** Author `tests/test_reasoner.py` and run `uv run python scripts/verify_skeleton.py && uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/ && uv run mypy src/ && uv run pytest -q --tb=short --ignore=tests/test_init_project.py --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 3 summary + Phase 4 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 3: Gemini 3.8 Flash High Reasoner, Skills, RAG & Semantic Cache (Completed)

### Completed Summary
- Implemented 3-tier LLM cascade (`PrimaryReasonerClient` -> `OpenRouterFallbackClient` -> `evaluate_campaign_heuristics`) in `src/ad_guard_pilot/reasoner/client.py` and `openrouter.py` with 3-attempt exponential backoff + full jitter (429/503), `<think>` + fence stripping, `500k`/`$10` `SessionBudgetTracker`, and `1750MB` RSS RAM watchdog.
- Implemented `clean_gemini_schema()` (`ALLOWED_GEMINI_FIELDS`, `$defs` inlining, `anyOf` collapse, `object` preservation, `execution_payload` exclusion) in `reasoner/schema.py`, PromptOps sync (`prompts/modules/`), and `skills/campaign_pacing/SKILL.md` loader (`reasoner/skills.py`) with symlink/traversal/`exec()`/`eval()` bans.
- Implemented SQLite WAL `HybridRetriever` (FTS5 sanitization + vector RRF `k=60`, NFKC offsets, `UNGROUNDED_CITATION`) and `TenantSemanticCache` (`Risk >= 3` bypass, cosine `>= 0.96`, HMAC re-sealing) in `src/ad_guard_pilot/rag/`.
- Implemented bidirectional tool-output guardrails (`guardrails/tool_output.py`), `PIITokenVault` (`guardrails/pii_vault.py`), `before_model_callback`/`after_model_callback` (`RAG_INSUFFICIENT_EVIDENCE`, `UNGROUNDED_TOOL_CLAIM`), `ArtifactService`, and `compact_session_history()` (`reasoner/callbacks.py`).
- Authored `tests/test_reasoner.py` (`36 passed`, `91.01%` coverage, `0 warnings`).

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 4 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 4 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 4 (Tasks `4.1–4.14`; `Enterprise_Blueprint.md` lines 82–97) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `governance/domains/finops_reference.md`, `governance/modules/security_and_hitl.md`, `governance/modules/agentcore_and_policy.md`, `governance/modules/saga_and_resilience.md`, and `src/ad_guard_pilot/guardrails/`.
3. **Explicit Domain & Security Constraints:** Enforce NFKC normalization + `Ad Guard Pilot` safety floors, deterministic `execution_payload` & `rollback_payload` synthesis (`GuardrailEngine`), `CatalogNotFoundError` -> Tertiary fallback, `INVALID_ACTION_ENUM_TYPE` & `MISSING_MANDATORY_ROLLBACK` quarantine, canonical JSON HMAC-SHA256 (`hmac.compare_digest()`, `<=300s` TTL, `idempotency_key`), `--dry-run`, `hitl_checkpoints` CAS + SoD (`24h` queue / `<=300s` token), POSIX `RLIMIT_DATA`, `policies/*.cedar` (`default-deny`, `forbid-wins`), `Decimal` sandbox + LIFO Saga compensators, and platform-injected identity.
4. **TDD & Verification Gate:** Author `tests/test_heuristics.py` and `tests/test_guardrails.py`, then run `uv run python scripts/verify_skeleton.py && uv run ruff check src/ tests/ && uv run ruff format --check src/ tests/ && uv run mypy src/ && uv run pytest -q --tb=short --ignore=tests/test_init_project.py --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 4 summary + Phase 5 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 4: Deterministic Heuristics, Guardrails, Cedar, Saga & HITL (Completed)

### Completed Summary
- Implemented NFKC safety floors (`<= $2,500` per-action, `<= $5,000`/24h rolling shift per `client_id + campaign_id`), nomenclature regex, brand-safety checks, deterministic execution/rollback payload synthesis, and `config/ad_benchmarks.json` + `CatalogNotFoundError` in `src/ad_guard_pilot/heuristics/`.
- Implemented `GuardrailEngine` (`INVALID_ACTION_ENUM_TYPE` & `MISSING_MANDATORY_ROLLBACK` quarantine, `--dry-run`, platform-injected identity, `RLIMIT_DATA` ceiling), canonical JSON HMAC-SHA256 + `IdempotencyCache` (`<= 300s` TTL), `HITLStore` (`24h` queue / `<= 300s` CAS resume + SoD), `policies/ad_guard.cedar` (`default-deny`, `forbid-wins`), and `Decimal` verification sandbox + LIFO `SagaCoordinator` in `src/ad_guard_pilot/guardrails/`.
- Registered `master_template` pytest marker in `pyproject.toml` and added `skipif` in `tests/test_init_project.py` so `pytest` runs cleanly without `--ignore`.
- Authored `tests/test_heuristics.py` and `tests/test_guardrails.py` (`46 passed, 33 skipped`, `91.34%` coverage, `0 warnings`).

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 5 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 5 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 5 (Tasks `5.1–5.14`; `Enterprise_Blueprint.md` lines 98–113) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `governance/modules/mcp_and_concurrency.md`, `governance/modules/tenancy_and_ledger.md`, `governance/modules/gateway_topology_and_memory.md`, `src/ad_guard_pilot/mcp/`, and `src/ad_guard_pilot/ledger/`.
3. **Explicit Domain & Security Constraints:** Enforce `stdio` JSON-RPC 2.0 (10MB `-32600` cap, `BrokenPipeError`), authenticated SSE (`/v1/sse`, `/v1/messages`, `/v1/health`, `hmac.compare_digest()`, `SensitiveQueryParamFilter`, `SSE_DRAIN_TIMEOUT_SEC`, `wal_checkpoint(TRUNCATE)`), `ad://` tenant-isolated resources, optional A2A (`/.well-known/agent.json`, `/v1/a2a/tasks` SSRF & `hop_count <= 5`), `POST /v1/plans/{plan_id}/resume`, `api_principals` (`X-Principal-Key`), progressive tool disclosure (`K=2..3`) + `config/agent_registry.yaml` kill-switch, and split `read-gateway`/`ops-gateway` + JIT creds.
4. **TDD & Verification Gate:** Author `tests/test_mcp.py` and `tests/test_ledger.py`, then run `uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 5 summary + Phase 6 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 5: Dual-Transport MCP, Optional A2A, Tenancy & Connectors (Completed)

### Completed Summary
- Fixed `.pre-commit-config.yaml` YAML colon-quoting syntax error (`entry: >-`) and verified 3 hooks parse cleanly.
- Implemented `LedgerStore` in `src/ad_guard_pilot/ledger/store.py` with SQLite WAL mode, `PRAGMA user_version=1` migrations, `api_principals` (`X-Principal-Key`, SHA-256 + `hmac.compare_digest()`, immediate revocation/expiry, non-empty `tenant_id`), append-only `decision_ledger` (`BEFORE UPDATE`/`DELETE` abort triggers, `"0"*64` genesis, key-epoch `hmac_key_id`), per-op `FileLock` + `BEGIN IMMEDIATE` writes, lock-free MVCC reads, and `wal_checkpoint(TRUNCATE)`.
- Implemented `ProgressiveToolRouter` (`K=2..3`), `AgentRegistry` (`config/agent_registry.yaml` `ACTIVE`/`QUARANTINED` kill-switch), split `read-gateway`/`ops-gateway` enforcement, `JITCredentialBroker`, and `TokenBucketRateLimiter` in `src/ad_guard_pilot/mcp/tool_registry.py`.
- Implemented `serve_stdio` & `MCPDispatcher` (`src/ad_guard_pilot/mcp/server_stdio.py`) and FastAPI `create_sse_app` (`src/ad_guard_pilot/mcp/server_sse.py`) with `/v1/sse`, `/v1/messages`, `/v1/health`, `/v1/ready` + root aliases, 10MB HTTP 413 / `-32600` caps, `SensitiveQueryParamFilter`, `/.well-known/agent.json`, `/v1/a2a/tasks` (HMAC, SSRF, `hop_count <= 5`, `visited_agents`, `attenuated_scopes`), and `POST /v1/plans/{plan_id}/resume`.
- Implemented Protocol-backed `ConnectorAdapter`s (BigQuery, Cloud SQL `pgvector`, GCS, Vertex AI Search, M365/SharePoint) with Horizon Media offline fixtures (`spectrum`, `sharkninja`, `tropical_smoothie_cafe`) + strict `entitled_client_ids` ACL filtering, ADK primitives, and `ModelTierRouter` in `src/ad_guard_pilot/connectors/`.
- Authored `tests/test_ledger.py` and `tests/test_mcp.py` (`90.62%` coverage, `ruff`, `mypy`, `verify_skeleton.py` all passing).

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 6 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 6 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 6 (Tasks `6.1–6.8`; `Enterprise_Blueprint.md` lines 115–123) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `governance/modules/rag_and_memory.md`, `governance/modules/tenancy_and_ledger.md`, `governance/modules/gateway_topology_and_memory.md`, `governance/modules/evals_and_observability.md`, `src/ad_guard_pilot/observability.py`, `src/ad_guard_pilot/ledger/store.py`, and `src/ad_guard_pilot/rag/`.
3. **Explicit Domain & Security Constraints:** Implement thread-safe audit metrics, daily `audit-YYYY-MM-DD.jsonl` rotation (`50MB`/file, `30d`, `500MB` cap), OpenTelemetry `.shutdown()` teardown, `(tenant_id, user_id, agent_id)` `MemoryService` with Cedar gating, write/recall PII/injection scrubbing, `<untrusted_telemetry_data>` recall wrapping, `top_k <= 5` (`< 1,500` tokens), `TTL=90d`, `PRAGMA user_version` migrations for `FTS5`/`hitl_checkpoints`/`semantic_cache`/`pii_token_vault` (`<= 3600s` TTL)/`saga_transactions`/`saga_dead_letters`, and `>= 10` parallel-writer `decision_ledger` verification.
4. **TDD & Verification Gate:** Author `tests/test_observability_and_memory.py` (or expand `tests/test_ledger.py` & `tests/test_reasoner.py`), then run `uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 6 summary + Phase 7 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 6: Enterprise Observability, Memory & Persistent Ledger (Completed)

### Completed Summary
- Implemented thread-safe `AuditMetrics` (`AuditMetricsSnapshot` with strict `Decimal` savings), daily `AuditLogExporter` (`audit-YYYY-MM-DD.jsonl`, `50MB`/file rotation, `30d` retention, `500MB` cap), and `ObservabilityManager` (OpenTelemetry spans/counters + explicit idempotent `.shutdown()` teardown) in `src/ad_guard_pilot/observability.py`.
- Implemented `(tenant_id, user_id, agent_id)`-partitioned `MemoryService` in `src/ad_guard_pilot/rag/memory.py` (exported from `src/ad_guard_pilot/rag/__init__.py`) with Cedar policy gating, write/recall PII tokenization + prompt-injection scrubbing, NFKC normalization, `<untrusted_telemetry_data>` recall wrapping, `top_k <= 5` (`< 1,500` tokens), `TTL=90d`, `FileLock` + `asyncio.to_thread()` writes, and lock-free MVCC reads.
- Upgraded `LedgerStore._migrate()` in `src/ad_guard_pilot/ledger/store.py` (`SCHEMA_VERSION = 2`) and `EXPECTED_SCHEMA_VERSION = 2` in `src/ad_guard_pilot/cli.py` to provision `rag_chunks`, `rag_chunks_fts` (FTS5), `hitl_checkpoints`, `hitl_audit_events`, `semantic_cache`, `pii_token_vault`, `saga_transactions`, `saga_dead_letters`, and `long_term_memory` under `PRAGMA user_version`.
- Authored `tests/test_observability_and_memory.py` and updated `tests/test_ledger.py` (`91.08%` coverage, `verify_skeleton.py`, `ruff`, `mypy`, `pytest` all passing).

### Next-Phase 5-Part Handoff Prompt (Copy-Paste into Phase 7 Session)
```markdown
### Fresh-Session Handoff Prompt (Phase 7 Execution)
1. **Role & Phase Scope:** Act as Principal AI Systems Architect. Execute Phase 7 (Tasks `7.1–7.8`; `Enterprise_Blueprint.md` lines 125–133) for `Ad Guard Pilot` (`ad-guard-pilot`). `Recommended Model Tier:` `[BUILDER TIER]`.
2. **Targeted Context Reads:** Read ONLY `PROJECT_MAP.md`, `governance/modules/evals_and_observability.md`, `governance/modules/packaging_and_release.md`, `evals/golden_cases.json`, `.github/workflows/ci.yml`, and `tests/test_observability_and_memory.py`.
3. **Explicit Domain & Security Constraints:** Enforce `>= 90%` pytest coverage, multi-version GitHub Actions CI (Python `3.13` blocking + `3.14` `continue-on-error: true`, `uv lock --check`, `ruff`, `mypy`, `pytest`, `pip-audit`, PEP 639 license check, scoped secret-scan, 40-char SHA-pinned Node 24 actions, OIDC `permissions:`, SBOM/`cosign`), multi-stage non-root `<75MB` `Dockerfile` (`FROM ...@sha256:`, `10001:10001`, `--tmpfs uid=10001,gid=10001`), `docs/MANUAL_TESTING_GUIDE.md` (PowerShell + Bash + `local-demo-key`/`local-demo-secret`), `EVAL-001`–`EVAL-030` `ScriptedAnswerLLM` trajectory + model-grid scorecard (`pass_rate == 1.0`, `trajectory_accuracy == 1.0`), and decoupled retrieval + `N >= 3` variance gates against `evals/baseline_metrics.json`.
4. **TDD & Verification Gate:** Author `tests/test_golden_evals.py` (and retrieval/variance checks), then run `uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90`.
5. **Next Handoff Instruction:** Update `AUDIT_REMEDIATION_LOG.md` Sec 3, `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and append the Phase 7 summary + Phase 8 5-part handoff prompt to `BUILD_PROMPT.md` before emitting it in chat.
```


---

## Phase 7 Summary (Tasks 7.1–7.8)
- Built `EVAL-001`–`EVAL-030` in `evals/golden_cases.json` covering Spectrum (`$15,000` HITL budget shift & DMA nomenclature), SharkNinja (Hybrid RAG + model escalation + `after_model_callback` numerical grounding), and Tropical Smoothie Cafe (`$1,200` autonomous micro-rebalance + cross-tenant prompt-injection defense).
- Authored `tests/test_golden_evals.py` covering `ScriptedAnswerLLM` parallel model-grid (`pass_rate == 1.0`, `trajectory_accuracy == 1.0`), decoupled retrieval (`Recall@K`, `MRR`, `ACL_LEAKAGE_RATE == 0.0`), `N >= 3` variance gates against `evals/baseline_metrics.json`, semantic cache isolation, 12-writer ledger concurrency, and `create_default_app()` health endpoint.
- Authored multi-stage CIS `10001:10001` `@sha256:` `Dockerfile` and verified live `/health` HTTP 200 under `--read-only --cap-drop ALL --security-opt no-new-privileges:true --tmpfs ...uid=10001,gid=10001`.
- Hardened `.github/workflows/ci.yml` (Python `3.13` blocking + `3.14` `continue-on-error: true`, `uv lock --check`, `ruff`, `mypy`, `pytest --cov-fail-under=90`, `pip-audit`, PEP 639 license check, scoped secret-scan, 40-char SHA-pinned Node 24 actions, OIDC `permissions:`, SBOM/`cosign`) and authored `docs/MANUAL_TESTING_GUIDE.md`.

### Phase 8 Handoff Prompt (`[BUILDER TIER]`)
```text
1. Role & Phase Scope: Act as Principal AI Systems Architect. Execute Phase 8 (Tasks 8.1–8.5; Enterprise_Blueprint.md lines 135–140) for Ad Guard Pilot (ad-guard-pilot). Recommended Model Tier: [BUILDER TIER].
2. Targeted Context Reads: Read ONLY PROJECT_MAP.md, governance/modules/packaging_and_release.md, governance/modules/terraform_gitops.md, Dockerfile, and .github/workflows/ci.yml.
3. Explicit Domain & Security Constraints: Author deploy/ad-guard-pilot-deploy.sh (--rollback --tag <v*>), docker-compose.prod.yml (mem_limit: 2048m, uid=10001,gid=10001, stop_grace_period: 30s), deploy/aws-ecs-task-definition.json, deploy/azure-container-app.yaml, deploy/gcp-cloud-run.yaml, deploy/k8s-deployment.yaml (Recreate, runAsUser: 10001), .github/workflows/release-container.yml (40-char SHA-pinned actions, sbom.spdx.json + cosign OIDC, /v1/health smoke probe, --tmpfs uid=10001,gid=10001), Terraform GitOps workflows + deploy/vertex-agent-engine.yaml (terraform_gitops.md), and serverless/ephemeral ledger blueprints.
4. TDD & Verification Gate: Author tests/test_deploy_manifests.py validating all 4 Packaging Guardrails and packaging_and_release.md Sec 1–6, then run: uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
5. Next Handoff Instruction: Update AUDIT_REMEDIATION_LOG.md Sec 3, PROJECT_MAP.md, Enterprise_Blueprint.md, and append the Phase 8 summary + Phase 9 5-part handoff prompt to BUILD_PROMPT.md before emitting it in chat.
```


---

## Phase 8 Summary (Tasks 8.1–8.5)
- Fixed `.github/workflows/ci.yml` exit code 2 on `ubuntu-latest` and `windows-latest` by replacing `uv sync --frozen --dev` with `uv sync --frozen --extra dev` (matching `[project.optional-dependencies].dev` in `pyproject.toml`).
- Authored multi-cloud production deployment manifests: `docker-compose.prod.yml` (`mem_limit: 2048m`, `10001:10001`, `stop_grace_period: 30s`, `tmpfs` with `uid=10001,gid=10001`), `deploy/ad-guard-pilot-deploy.sh` (`--rollback --tag <v*>`, semver validation, `cosign` OIDC verify, `/v1/health` probe), `deploy/aws-ecs-task-definition.json`, `deploy/azure-container-app.yaml`, `deploy/gcp-cloud-run.yaml`, and `deploy/k8s-deployment.yaml` (`Recreate`, `runAsUser: 10001`).
- Authored `.github/workflows/release-container.yml` (40-char SHA-pinned Node 24 actions, `sbom.spdx.json` + `cosign` OIDC attestation, `/v1/health` non-root smoke probe, and 1-click semver `rollback` job).
- Authored `infra/` (`main.tf`, `variables.tf`, `outputs.tf`) enforcing separate WIF OIDC Deploy SA (`sa-deploy-<env>`) vs. least-privilege Runtime SA (`sa-runtime-<env>`) and updated `.github/workflows/terraform-{plan,apply,drift}.yml`, plus `docs/SERVERLESS_BLUEPRINT.md` and `docs/EPHEMERAL_LEDGER_ARCHITECTURE.md`.
- Authored `tests/test_deploy_manifests.py` validating all 4 Packaging Guardrails, Terraform GitOps SA isolation, and `packaging_and_release.md` Sec 1–6.

### Phase 9 Handoff Prompt (`[DEEP-REASONING TIER]`)
```text
1. Role & Phase Scope: Act as Principal AI Systems Architect. Execute Phase 9 (Tasks 9.1–9.22; Enterprise_Blueprint.md lines 142–144) for Ad Guard Pilot (ad-guard-pilot). Recommended Model Tier: [DEEP-REASONING TIER].
2. Targeted Context Reads: Read ONLY PROJECT_MAP.md, governance/modules/security_and_hitl.md, governance/modules/evals_and_observability.md, src/ad_guard_pilot/guardrails/crypto.py, src/ad_guard_pilot/guardrails/engine.py, src/ad_guard_pilot/mcp/server_sse.py, and src/ad_guard_pilot/reasoner/schema.py.
3. Explicit Domain & Security Constraints: Harden and verify all 22 enterprise security & zero-hallucination controls (SSE auth + 10MB chunk counter + asyncio.to_thread(), canonical JSON HMAC signing + PLAN_SIGNING_SECRET_PREVIOUS, domain pacing/spend/ROAS floors, quarantine on missing rollback/invalid enum, responseSchema OpenAPI 3.0 anyOf collapse + ALLOWED_GEMINI_FIELDS sanitizer, <think> block stripping, SensitiveQueryParamFilter (?apiKey=***), anti-replay TTL current_time >= expires_at, NFKC normalization, hmac.compare_digest() fail-closed auth, and CatalogNotFoundError).
4. TDD & Verification Gate: Author tests/test_phase9_hardening.py covering all 22 controls and run: uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
5. Next Handoff Instruction: Update AUDIT_REMEDIATION_LOG.md Sec 3, PROJECT_MAP.md, Enterprise_Blueprint.md, and append the Phase 9 summary + Phase 10 5-part handoff prompt to BUILD_PROMPT.md before emitting it in chat.
```


---

## Phase 9 Summary (Tasks 9.1–9.22)
- Hardened `src/ad_guard_pilot/mcp/server_sse.py` to support `?apiKey=` authentication alongside `Bearer` / `X-API-Key` / `X-Principal-Key` and automatically attach `SensitiveQueryParamFilter` to `uvicorn.access`.
- Added `verify_plan_with_rotation()` in `src/ad_guard_pilot/guardrails/crypto.py` for explicit `PLAN_SIGNING_SECRET_PREVIOUS` dual-key rotation over canonical JSON HMAC-SHA256 payloads.
- Authored `tests/test_phase9_hardening.py` verifying all 22 Phase 9 security & zero-hallucination controls (SSE 10MB chunk counter, `asyncio.to_thread()`, canonical HMAC + rotation, domain pacing/spend floors, `RLIMIT_DATA`, quarantine on invalid enum / missing rollback, `clean_gemini_schema()` `$ref`/`anyOf`/`ALLOWED_GEMINI_FIELDS`/Protobuf object safety, `<think>` stripping, `current_time >= expires_at`, NFKC, `hmac.compare_digest()` fail-closed auth, `CatalogNotFoundError`, `SensitiveQueryParamFilter`, and WAL ledger hash-chain durability).

### Phase 10 Handoff Prompt (`[BUILDER TIER]`)
```text
1. Role & Phase Scope: Act as Principal AI Systems Architect & Lead SRE. Execute Phase 10 (Tasks 10.1–10.3; Enterprise_Blueprint.md lines 146–149) for Ad Guard Pilot (ad-guard-pilot). Recommended Model Tier: [BUILDER TIER].
2. Targeted Context Reads: Read ONLY PROJECT_MAP.md, governance/modules/packaging_and_release.md, deploy/ad-guard-pilot-deploy.sh, .github/workflows/release-container.yml, and README.md.
3. Explicit Domain & Security Constraints: Author docs/Cloud_Deployment_Guide.md (IAM, 3-tier secrets/check-env, PLAN_SIGNING_SECRET_PREVIOUS, SBOM/cosign, OIDC, 3-part GitHub UI deploy, v1.0.0 -> v1.0.1 upgrade, 1-click rollback), docs/DAY1_OPERATIONS_RUNBOOK.md (agent_registry.yaml QUARANTINED kill-switch, verify_ledger_chain(), replay-policy ops), and Blueprint_Production_Readiness_Report.md (8 pillars, 100/100 PASS). Enforce the Simultaneous Atomic Doc, Diagram & Motion Studio Sync Guardrail (README.md Mermaid diagrams + project_motion_architecture_demo/architecture_motion_studio.html #view1-domain-config in sync).
4. TDD & Verification Gate: Run full test suite (< 15s) and verify zero dead links or stubs: uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
5. Next Handoff Instruction: Update AUDIT_REMEDIATION_LOG.md Sec 3, PROJECT_MAP.md, Enterprise_Blueprint.md, and append the Phase 10 summary + Phase 11 5-part handoff prompt to BUILD_PROMPT.md before emitting it in chat.
```


---

## Phase 10 Summary (Tasks 10.1–10.3)
- Authored `docs/Cloud_Deployment_Guide.md` covering IAM/WIF OIDC separation (`infra/main.tf`), 3-tier secrets (`ad-guard-pilot check-env`, `PLAN_SIGNING_SECRET_PREVIOUS`), `sbom.spdx.json` + keyless Sigstore `cosign` OIDC provenance, and the 3-part GitHub UI browser deploy / `v1.0.0 -> v1.0.1` live upgrade / 1-click rollback runbook.
- Verified and aligned `docs/DAY1_OPERATIONS_RUNBOOK.md` (`config/agent_registry.yaml` `QUARANTINED` kill-switch, `LedgerStore.verify_ledger_chain()`, Cedar policy evaluation + `SHADOW_MODE` Gate 5 verification, and SQLite WAL/Postgres PITR backup & failover).
- Authored `Blueprint_Production_Readiness_Report.md` (8 SRE Production Readiness Pillars, 100/100 PASS) and synchronized `#view1-domain-config` `proofChips` in `project_motion_architecture_demo/architecture_motion_studio.html`.

### Phase 11 Handoff Prompt (`[BUILDER TIER]`)
```text
1. Role & Phase Scope: Act as Principal AI Systems Architect & Lead SRE. Execute Phase 11 (Tasks 11.1–11.8; Enterprise_Blueprint.md line 145) for Ad Guard Pilot (ad-guard-pilot). Recommended Model Tier: [BUILDER TIER].
2. Targeted Context Reads: Read ONLY PROJECT_MAP.md, governance/modules/evals_and_observability.md, governance/modules/agentcore_and_policy.md, src/ad_guard_pilot/observability.py, src/ad_guard_pilot/cli.py, and src/ad_guard_pilot/config.py.
3. Explicit Domain & Security Constraints: Author docs/MONITORING_AND_OBSERVABILITY.md covering infra/container health (2048MB/1750MB, *.db-wal > 50MB, audit_logs/ > 500MB/30d), API/MCP & /v1/plans/{plan_id}/resume telemetry (p99, <0.1% errors, HTTP 413/401, SSE), AI governance telemetry (tokens, responseSchema, 429/503, >2% cascade, quarantine, RRF UNGROUNDED_CITATION, HITL SoD 403, semantic cache), security/alert routing, correlated cross-tier session_id & W3C traceparent OTel tracing, POLICY_MODE=ENFORCE|LOG_ONLY (forbidden in prod) + offline mode=ro decision_ledger replay-policy CLI subcommand in cli.py, and Gate 5 SHADOW_MODE=true validation.
4. TDD & Verification Gate: Add unit tests for the replay-policy CLI subcommand and OTel traceparent/observability telemetry, then run: uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
5. Next Handoff Instruction: Update AUDIT_REMEDIATION_LOG.md Sec 3, PROJECT_MAP.md, Enterprise_Blueprint.md, and append the Phase 11 summary + Phase 12 5-part handoff prompt to BUILD_PROMPT.md before emitting it in chat.
```


---

## Phase 11 Summary (Tasks 11.1–11.8)
- Fixed cross-platform `mypy` `[unused-ignore]` in `src/ad_guard_pilot/guardrails/engine.py` by removing `# type: ignore[import-not-found]` inside `if sys.platform != "win32":` so `mypy src/` passes cleanly on both Windows and Linux.
- Authored `docs/MONITORING_AND_OBSERVABILITY.md` covering Infra/Container Health (`2048MB`/`1750MB`, `*.db-wal > 50MB`, `audit_logs/ > 500MB`/30d), API/MCP & `/v1/plans/{plan_id}/resume` telemetry (`p99`, `<0.1%` errors, HTTP `413`/`401`, SSE), AI Governance telemetry, Security & Alert Routing, correlated cross-tier `session_id` & W3C `traceparent` OTel tracing, `POLICY_MODE=ENFORCE|LOG_ONLY`, offline `mode=ro` `replay-policy` CLI, and Gate 5 `SHADOW_MODE=true` validation.
- Enhanced `src/ad_guard_pilot/observability.py` with `parse_traceparent()`, `build_traceparent()`, and correlated `session_id`, `traceparent`, `agent_id`, `policy_version_hash`, `cedar_decision`, `selected_tools_count`, and `shadow_mode` span/JSONL attributes.
- Added `ad-guard-pilot replay-policy` (`--policy-file`, `--db-path`, `--json`) in `src/ad_guard_pilot/cli.py` opening SQLite `decision_ledger` strictly read-only (`?mode=ro`).
- Added unit tests in `tests/test_cli_check_env.py` and `tests/test_observability_and_memory.py`; all checks passed (`verify_skeleton.py`, `ruff`, `mypy`, `pytest` `91.29%` coverage).

### Phase 12 Handoff Prompt (`[DEEP-REASONING TIER]`)
```text
1. Role & Phase Scope: Act as Principal AI Systems Architect & Red-Team Lead. Execute Phase 12 (Tasks 12.1–12.5; Enterprise_Blueprint.md line 148) for Ad Guard Pilot (ad-guard-pilot). Recommended Model Tier: [DEEP-REASONING TIER].
2. Targeted Context Reads: Read ONLY PROJECT_MAP.md, governance/modules/evals_and_observability.md, evals/golden_cases.json, tests/test_golden_evals.py, README.md, and Blueprint_Production_Readiness_Report.md.
3. Explicit Domain & Security Constraints: Export/inspect schemas, prompts, guardrails, and docs; execute multi-model red-team review + LLM-as-a-Judge 1–5 rubric (Tool Selection Accuracy, Citation Groundedness, Policy Adherence) across evals/golden_cases.json; convert any confirmed adversarial findings into automated regression tests in tests/; verify README.md integrity gate (zero dead links or TBD/Planned stubs) and full cross-doc sync (README.md, CHEATSHEET.md, PROJECT_MAP.md, AUDIT_REMEDIATION_LOG.md Sec 3 Final FinOps Totals, Blueprint_Production_Readiness_Report.md, docs/*.md, modular_prompt.md, BUILD_PROMPT.md) before tagging v1.0.0.
4. TDD & Verification Gate: Run full verification gate: uv run --no-sync python scripts/verify_skeleton.py && uv run --no-sync ruff check src/ tests/ && uv run --no-sync ruff format --check src/ tests/ && uv run --no-sync mypy src/ && uv run --no-sync pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
5. Next Handoff Instruction: Finalize AUDIT_REMEDIATION_LOG.md Sec 3 (Initial Estimate vs. Final Cumulative Tokens & USD Cost), PROJECT_MAP.md, Enterprise_Blueprint.md, and BUILD_PROMPT.md, then commit cleanly and tag v1.0.0.
```


---

## Phase 12 Summary (Tasks 12.1–12.5) — `v1.0.0` Release Ready
- Exported and verified all core Pydantic v2 schemas (`RemediationPlan`, `CampaignTelemetry`, `AuditEvent`, `PlatformIdentity`) through `clean_gemini_schema()` (`ALLOWED_GEMINI_FIELDS` allowlist, zero `$defs`/`$ref`/`anyOf`/`additionalProperties`/`execution_payload`).
- Executed multi-model red-team review and 1–5 LLM-as-a-Judge rubric (*Tool Selection Accuracy*, *Citation Groundedness*, *Policy Adherence*) across `EVAL-001`–`EVAL-030` (`Spectrum`, `SharkNinja`, `Tropical Smoothie Cafe`) and authored automated regression tests in `tests/test_phase12_redteam.py`.
- Cleared `README.md` (`<Domain ...>` stubs) and `CHEATSHEET.md` (`TBD` stubs + added HorizonOS Labs / Google ADK Q&A #17 + synced Section 5 FinOps summary), finalized `AUDIT_REMEDIATION_LOG.md` Section 3 FinOps totals, and synced `PROJECT_MAP.md`, `Enterprise_Blueprint.md`, and `Blueprint_Production_Readiness_Report.md`.
- Verified full gate (`verify_skeleton.py`, `ruff check`, `ruff format --check`, `mypy`, `pytest --cov-fail-under=90`) and prepared `v1.0.0` release tagging (`git tag -a v1.0.0 -m "Release v1.0.0: Ad Guard Pilot"` && `git push origin main --tags`).
