# Tier-2 Module: Google ADK, Enterprise Connectors & Multi-Provider Model Tiering (`gcp_adk_and_connectors.md`)

> **Loaded on Demand For:** Phases `2`, `3`, `5.14`, `7.8`, `8.1`, `8.5`, `9`, and `11` (`v1.9.4` — keeps [`GEMINI.md`](../../GEMINI.md) `<= 240` and [`Enterprise_Blueprint.md`](../../Enterprise_Blueprint.md) `<= 260` lines).

## 1. Google ADK & Vertex AI Agent Engine Primitives
1. **Typed ADK Agent Composition:** When using Google Agent Development Kit (ADK), compose agents using explicit `LlmAgent`, `SequentialAgent`, `ParallelAgent`, and `AgentTool` (Agent-as-a-Tool) primitives. Every agent input/output schema and `ToolContext` payload **MUST** enforce Pydantic v2 (`ConfigDict(extra="forbid", frozen=True)`) and pass through `GuardrailEngine` before external execution.
2. **Vertex AI Agent Engine Packaging & Health Parity:** When `--deploy-target vertex-agent-engine` (or Vertex AI deployment) is enabled, maintain `deploy/vertex-agent-engine.yaml` (declaring `ReasoningEngine` runtime, Python 3.13+, `2048MB` memory ceiling, non-root execution, and `/v1/health` + `/v1/ready` readiness parity with Cloud Run / Kubernetes) and validate manifests in `tests/test_deploy_manifests.py`.

## 2. Enterprise Data & Retrieval Connectors (GCP + M365/SharePoint)
Every connector **MUST** enforce read-only defaults, parameterized queries, `<untrusted_telemetry_data>` wrapping, and pre-RRF ACL security trimming:
1. **BigQuery:** Use parameterized SQL (`@param`), enforce `maximum_bytes_billed` cost caps and `LIMIT <= 500`, allowlist datasets/tables (`BIGQUERY_ALLOWED_TABLES`), and forbid LLM-synthesized DDL/DML.
2. **Cloud SQL (`pgvector`):** Authenticate via Cloud SQL IAM auth (no static passwords in prompts), use parameterized vector queries (`%s`), and enforce `WHERE tenant_id = %s` + `entitled_tenant_ids` ACL filtering inside SQL.
3. **Cloud Storage (GCS):** Enforce bucket/prefix allowlists (`GCS_ALLOWED_PREFIXES`), `Path`-safe object key validation, and bounded byte reads (`<= 46KB` per tool call).
4. **Vertex AI Search:** Validate datastore IDs against allowlists and construct structured `filter` expressions programmatically from verified `entitled_tenant_ids` (never interpolating raw user strings).
5. **Microsoft 365 / SharePoint / Microsoft Graph:** Enforce delegated user OAuth (preferred) or scoped app-only permissions with `SHAREPOINT_ALLOWED_SITES`, mandatory item-level ACL security trimming **before** RRF fusion, and bounded chunk ingestion (`< 4,000` tokens).

## 3. Multi-Provider Model Tiering & Confidence/Complexity Escalation
1. **Tiered Routing (`FLASH` → `PRO_REASONING`):** Support confidence- and complexity-based routing between fast/low-cost models (`GEMINI_FLASH_MODEL`, e.g., `gemini-3.8-flash-high`) and high-reasoning models (`GEMINI_PRO_MODEL` or Anthropic Claude via **Vertex AI Model Garden**, e.g., `vertex_ai/claude-sonnet-4-6`).
2. **Deterministic Escalation Triggers:** Escalate from `FLASH` to `PRO_REASONING` when: (a) task complexity/risk tier `>= 3`, (b) primary model confidence `< MODEL_ESCALATION_CONFIDENCE_THRESHOLD` (default `0.75`), or (c) schema/grounding retry triggers—respecting `MAX_SESSION_TOKEN_BUDGET` and `DAILY_API_COST_LIMIT_USD`.
3. **Per-Tier Telemetry:** Emit `model_tier`, `model_id`, `escalation_reason`, `latency_ms`, and `token_cost_usd` on every OpenTelemetry span and `decision_ledger` entry.
