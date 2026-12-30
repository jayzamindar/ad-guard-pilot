# Monitoring, Observability & Policy Telemetry Guide (`docs/MONITORING_AND_OBSERVABILITY.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`)  
**Scope:** Phase 11 (`Tasks 11.1–11.8`) — Four Golden Signals, AI Governance Telemetry, W3C `traceparent` Tracing, Cedar `POLICY_MODE`, Offline `replay-policy`, & Gate 5 `SHADOW_MODE`  
**Runtime:** Python 3.13+ | FastAPI + Uvicorn SSE | SQLite WAL | OpenTelemetry  

---

## 1. Infrastructure & Container Health (`Task 11.2`)

| Signal | Target / Ceiling | Alert Threshold | Automated / SRE Action |
|---|---|---|---|
| **Container Memory (`RSS` / `RLIMIT_DATA`)** | `2048 MB` hard limit | `> 1750 MB` (`RAM_WATCHDOG_MB`, ~85–88%) | `enforce_worker_memory_ceiling()` clamps POSIX `RLIMIT_DATA`; `PrimaryReasonerClient` drops active reasoning round and cascades to Secondary / Tertiary Heuristics. |
| **SQLite WAL Size (`*.db-wal`)** | `< 50 MB` | `> 50 MB` (`WAL_AUTO_TRUNCATE_BYTES`) | `LedgerStore._maybe_checkpoint_large_wal()` or SRE runs `PRAGMA wal_checkpoint(TRUNCATE);` under `FileLock`. |
| **Audit JSONL Disk Usage (`audit_logs/`)** | `<= 500 MB` total, `<= 50 MB`/file, `30 d` retention | `> 500 MB` or file age `> 30 d` | `AuditLogExporter` rotates `audit-YYYY-MM-DD.jsonl` (`audit-YYYY-MM-DD.<seq>.jsonl`) and prunes expired/oldest files automatically. |
| **Container Liveness & Drain** | `/health` & `/v1/health` HTTP `200` | Non-200 or graceful drain timeout | `SSE_DRAIN_TIMEOUT_SEC=15` (`stop_grace_period: 30s` in `docker-compose.prod.yml`) drains active SSE streams before SIGKILL. |

---

## 2. API, MCP & HITL `/v1/plans/{plan_id}/resume` Telemetry (`Task 11.3`)

1. **Latency (`Four Golden Signals`):**
   - **AI Reasoning Path:** `p99 <= 3500 ms` (alert if `p99 > 3500 ms` over 5 min).
   - **Deterministic Heuristics Path:** `p99 <= 500 ms` (alert if `p99 > 500 ms` over 5 min).
2. **Error Budget & Traffic:**
   - **5xx / Unexpected 4xx Error Rate:** `< 0.1%` over a rolling 5-minute window.
   - **Traffic Surge:** Alert on `10x` RPS spike or active SSE stream saturation; enforce per-`(tenant_id, session_id)` token-bucket rate limits.
3. **Boundary Rejections:**
   - **HTTP `413` / JSON-RPC `-32600`:** Triggered by `10 MB` (`10,485,760` bytes) streaming body cap.
   - **HTTP `401`:** Triggered by missing/invalid `X-Principal-Key`, `Bearer`, `X-API-Key`, or `?apiKey=` credentials (redacted via `SensitiveQueryParamFilter` as `?apiKey=***`).
   - **HITL Resume (`POST /v1/plans/{plan_id}/resume`):** Track `hitl_approvals_total`, `24h` (`HITL_QUEUE_TTL_SEC=86400`) queue expiration (`EXPIRED_VOIDED`), and `<= 300s` (`current_time >= expires_at`) single-use execution token consumption.

---

## 3. AI Governance Telemetry (`Task 11.4`)

| Governance Signal | Metric / Event | Threshold / Condition | Enforcement & Remediation |
|---|---|---|---|
| **Token & Cost Ceilings** | `tokens_used_total`, `thinkingBudget` (`2048`), `maxOutputTokens` (`8192`) | `> 8192` output tokens, `MAX_SESSION_TOKEN_BUDGET=500000`, or `DAILY_API_COST_LIMIT_USD=$10.00` | Circuit breaker halts frontier LLM calls and falls back to Tertiary Deterministic Heuristics. |
| **Schema Sanitization (`responseSchema`)** | OpenAPI 3.0 `clean_gemini_schema()` | Any `$ref`/`anyOf` or non-`ALLOWED_GEMINI_FIELDS` leakage | Strip unsupported keys before Gemini call; `execution_payload` is synthesized deterministically post-inference. |
| **Upstream Retries & Cascade** | `cascade_fallbacks_total`, HTTP `429`/`503` | Cascade fallback rate `> 2.0%` | Exponential backoff + full jitter (3 attempts), then cascade Primary -> Secondary (`<think>` stripped) -> Tertiary. |
| **Quarantine & Grounding** | `quarantined=True`, `UNGROUNDED_CITATION`, `RAG_INSUFFICIENT_EVIDENCE` | `> 0` ungrounded citations or `RERANKER_MIN_SCORE < 0.65` | Fail closed before external execution; verify Hybrid FTS5 + vector RRF (`k=60`) provenance `[doc_id:section:chunk_hash]`. |
| **HITL SoD (`HTTP 403`)** | Separation of Duties violation | Requester == Reviewer on `POST /v1/plans/{plan_id}/resume` | Reject `HTTP 403` (`HITL_SOD_VIOLATION`) and append immutable `hitl_audit_events` + `decision_ledger` row. |
| **Semantic Cache** | `(tenant_id, embedding_model_id, policy_version_hash)` | `Risk >= 3` or `hitl_approved` bypass | `Risk >= 3` actions always bypass semantic cache to guarantee fresh policy/HITL evaluation. |

---

## 4. Security & Alert Routing (`Task 11.5`)

- **Critical Security Triggers (`P1` / Immediate Page):**
  - `> 0` HMAC-SHA256 verification failures (`PLAN_SIGNING_SECRET` / `PLAN_SIGNING_SECRET_PREVIOUS`) or `decision_ledger` hash-chain mismatch (`verify_ledger_chain()`).
  - `> 5` authentication failures (`HTTP 401`) per minute from a single source.
  - Indirect prompt-injection quarantine events (`<untrusted_telemetry_data>` delimiter breach or `AGENT_QUARANTINED` kill-switch trigger in `config/agent_registry.yaml`).
- **Alert Routing Channels:**
  - **OTLP / CloudWatch Metrics & Logs:** Export OpenTelemetry spans/counters (`ad_guard_requests_total`, `ad_guard_errors_total`) and rotated `audit_logs/audit-YYYY-MM-DD.jsonl`.
  - **Slack (`#ad-guard-ops-alerts`):** Warning-level alerts (`*.db-wal > 40MB`, cascade `> 2%`, `LOG_ONLY` drift in staging).
  - **PagerDuty (`P1` On-Call):** Production HMAC failures, `LedgerStore` tamper detection, `RAM > 1750MB` sustained saturation, or `> 0.1%` 5xx error budget breach.

---

## 5. Correlated Cross-Tier `session_id` & W3C `traceparent` OTel Tracing (`Task 11.6`)

`src/ad_guard_pilot/observability.py` propagates W3C `traceparent` (`00-<32-hex-trace_id>-<16-hex-span_id>-<flags>`) and `session_id` across every execution boundary:

`Tier-1 Orchestrator / A2A (/.well-known/agent.json, /v1/a2a/tasks)` → `MCP Gateway (Cedar + Tool Router)` → `Tier-2 MCP / Databricks SQL` → `decision_ledger`

- **Helpers:** `parse_traceparent(header)` validates incoming W3C `traceparent` headers (rejecting `ff` version and all-zero `trace_id`/`parent_id`), and `build_traceparent(trace_id=..., span_id=...)` constructs outbound propagation headers.
- **Structured Span & JSONL Attributes:** `ObservabilityManager.record_operation()` records `tenant.id`, `tenant_id`, `session_id`, `traceparent`, `agent_id`, `policy_version_hash`, `cedar_decision`, `selected_tools_count`, and `shadow_mode` on both the active OpenTelemetry span and `TelemetryRecord` JSONL lines.
- **Clean Teardown:** `ObservabilityManager.shutdown()` idempotently flushes and shuts down `TracerProvider` and `MeterProvider` instances.

---

## 6. `POLICY_MODE=ENFORCE | LOG_ONLY` & Offline `replay-policy` CLI (`Task 11.7`)

1. **Production Fail-Closed Guard (`src/ad_guard_pilot/config.py`):**
   - `POLICY_MODE` defaults to `ENFORCE`.
   - Setting `POLICY_MODE=LOG_ONLY` when `ENVIRONMENT=production` fails closed immediately in `validate_production_secrets()` and `ad-guard-pilot check-env` (`exit 1`).
2. **Offline Read-Only Trace Replay (`ad-guard-pilot replay-policy`):**
   - Evaluates historical `decision_ledger` rows against a candidate `policies/*.cedar` file using SQLite **strictly read-only** (`?mode=ro`) without mutating any production ledger row:
   ```bash
   ad-guard-pilot replay-policy --policy-file policies/ad_guard.cedar --db-path data/ad_ledger.db
   ad-guard-pilot replay-policy --policy-file policies/ad_guard.cedar --db-path data/ad_ledger.db --json
   ```

---

## 7. Gate 5: Shadow Mode Cutover (`SHADOW_MODE=true`) (`Task 11.8`)

Before enabling live external campaign mutations, run asynchronously with `SHADOW_MODE=true` (`shadow_mode: bool = False` in `src/ad_guard_pilot/config.py`) alongside `POLICY_MODE=ENFORCE`:

- **Behavior:** `GuardrailEngine` / `ops-gateway` evaluates Cedar policies, synthesizes deterministic payloads, logs AI decisions, confidence scores, latency, and FinOps token/USD cost with `shadow_mode=True` (`SHADOW_AUDIT_ONLY`), and short-circuits all external write/mutation tools.
- **Cutover Verification:**
  ```powershell
  $env:SHADOW_MODE = "true"
  $env:POLICY_MODE = "ENFORCE"
  uv run --no-sync ad-guard-pilot check-env
  uv run --no-sync python scripts/verify_skeleton.py
  ```
- **Promotion Criteria:** `0` ungrounded citations, `0` HMAC/schema errors, `p99 <= 3500 ms`, cascade fallback `<= 2.0%`, and `0` unexpected Cedar policy drifts in `ad-guard-pilot replay-policy`.
