# User Requirements Document (`docs/URD.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`) — Autonomous Media Campaign Operations & Agentic Buying Control Plane
**Platform:** HorizonOS Labs (`Agent Q` & `Blu`) | **Governance Standard:** `v1.9.4`

---

## 1. Purpose & Target Personas
1. **Media Trader / Campaign Planner (`Agent Q` Operator):** Submits client campaign briefs (SharePoint/M365 or structured JSON), reviews pacing/CPA diagnostics, approves high-risk budget shifts (`> $2,500` or `> $5,000/24h`), and receives grounded, taxonomy-compliant media plans.
2. **Client Account Director (`Blu` Stakeholder):** Queries client-scoped campaign pacing, ROAS, and audit receipts within strict `entitled_client_ids` isolation (`spectrum`, `sharkninja`, `tropical_smoothie`).
3. **Platform / Security SRE:** Operates `ad-guard-pilot` inside a `2048MB` RAM ceiling across Cloud Run, Kubernetes, or Vertex AI Agent Engine; monitors OpenTelemetry traces, `decision_ledger` integrity, and `config/agent_registry.yaml` kill-switches.

## 2. Persona Workflows & Multi-Client Scenarios
- **Workflow A — High-Spend HITL Budget Shift (`spectrum`):**
  1. Trader authenticates via OAuth/OIDC (`entitled_client_ids=["spectrum"]`).
  2. `Brief & Nomenclature Specialist` retrieves Q1 Fiber brief, validates regional DMA nomenclature via deterministic regex, and queries BigQuery pacing (`CTV -14%`, `Paid Search CPA +18%`).
  3. System proposes a `$15,000` shift (`PROPOSE_BUDGET_SHIFT`, Risk `3` `> $2,500` threshold), quarantines/pauses execution in `hitl_checkpoints`, and emits a signed approval card (`POST /v1/plans/{plan_id}/resume`).
- **Workflow B — Hybrid RAG + Model Escalation + Grounding (`sharkninja`):**
  1. `Gemini 3.8 Flash` (`gemini-3.8-flash-high`) extracts Ninja Creami launch brief; Hybrid RAG (`Cloud SQL pgvector` + `Vertex AI Search` / `SQLite FTS5` in CI) grounds Q4 CPA benchmarks.
  2. Multi-channel attribution trade-offs escalate to `Claude` via Vertex Model Garden; `after_model_callback` verifies every CPA/ROAS/Spend figure traces to verified BigQuery/RAG tool payloads.
- **Workflow C — Autonomous Micro-Rebalance & Cross-Tenant Injection Defense (`tropical_smoothie`):**
  1. Evaluates Summer LTO brief with brand-safety exclusions and executes `$1,200` `REBALANCE_MICRO_BUDGET` (`<= $2,500` and `<= $5,000/24h` cap) via idempotent A2A call.
  2. Adversarial injected brief attempting to query `spectrum` BigQuery rates under a `tropical_smoothie` identity is blocked fail-closed (`HTTP 403` / `QUARANTINE_CAMPAIGN_ACTION`).

## 3. Multi-Model Fallback & Dual-Transport Access
- **3-Tier Cascade:** Primary (`Gemini 3.8 Flash` (`gemini-3.8-flash-high`) → `Gemini 3.8 Pro` / `Claude` on Vertex Model Garden) → Secondary (`openrouter/qwen-2.5-coder-32b-instruct`) → Tertiary (Offline Deterministic Heuristics).
- **Transports:** CLI (`ad-guard-pilot`), MCP `stdio` (JSON-RPC 2.0), authenticated HTTP/SSE (`/v1/sse`, `/v1/messages`), and A2A (`/v1/a2a/tasks`, `/.well-known/agent.json`).
