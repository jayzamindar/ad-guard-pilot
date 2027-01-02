# Ad Guard Pilot (`ad-guard-pilot`)

[![CI](https://img.shields.io/badge/CI-GitHub%20Actions-2088FF?logo=github-actions&logoColor=white)](.github/workflows/ci.yml)
[![Python 3.13+](https://img.shields.io/badge/Python-3.13%2B-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![Coverage >=90%](https://img.shields.io/badge/Coverage-%E2%89%A590%25-2EA44F)](pyproject.toml)
![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)
[![Release](https://img.shields.io/badge/Release-v1.0.3-blue)](Enterprise_Blueprint.md)

> **Ad Guard Pilot (`ad-guard-pilot`) is HorizonOS Labs' fail-closed Media Campaign Operations & Agentic Buying Control Plane—pairing Google ADK (`Gemini 3.8 Flash` (`gemini-3.8-flash-high`) + `Claude` on Vertex Model Garden) with deterministic `Decimal` guardrails, `after_model_callback` numerical grounding, OAuth/OIDC tenant isolation (`spectrum`, `sharkninja`, `tropical_smoothie`), and HMAC-SHA256 audit sealing inside a `2048MB` container.**

---

## 0. Plain-English Overview & Real-World Use Cases

### What This System Does
`Ad Guard Pilot` is an enterprise AI decision-and-execution service that evaluates incoming operational requests and recommends safe, policy-compliant actions. Instead of letting an AI model run commands directly, every proposal passes through deterministic safety checks, is sealed with a tamper-evident cryptographic signature, and falls back to offline rules if external AI services are unavailable.

### Who It Is Built For & Real-World Use Cases
- **Operations & Domain Operators:** Submit requests via CLI, HTTP, or MCP and receive clear, risk-scored action plans with built-in rollback steps and human approval gates for high-impact changes.
- **Platform & Reliability Engineers:** Run `Ad Guard Pilot` inside a strict `2048MB` memory footprint with automatic 3-tier AI fallback, non-blocking concurrent reads, and OpenTelemetry tracing.
- **Security & Compliance Reviewers:** Inspect a tamper-evident, append-only audit ledger where every approved or quarantined decision is cryptographically signed (`<=300s` expiry) and traced end-to-end.

### Real-World Example: How It Works in 30 Seconds (HorizonOS Labs Client Workspaces)
1. **The Request (`Spectrum` — High-Spend CTV & Search):** A Spectrum media trader (`entitled_client_ids=["spectrum"]` from OAuth/OIDC) submits a Q1 Fiber Internet brief. `Brief & Nomenclature Specialist` validates regional DMA naming via deterministic Python regex.
2. **Telemetry & Hybrid RAG (`SharkNinja` — Retail Media & Social):** `Telemetry & Pacing Analyst` queries parameterized BigQuery delivery logs (`CTV -14%`, `Paid Search CPA +18%`), while Hybrid RAG (`Cloud SQL pgvector` + `Vertex AI Search` / `SQLite FTS5` in CI) grounds Q4 CPA targets with pre-RRF ACL filtering.
3. **Model Tiering & Grounding Callback:** `Gemini 3.8 Flash` (`gemini-3.8-flash-high`) extracts the brief and escalates multi-channel attribution to `Claude` (Vertex Model Garden); `after_model_callback` verifies every `Spend`, `CPA`, and `ROAS` figure traces to verified tool payloads (`UNGROUNDED_TOOL_CLAIM` on mismatch).
4. **Safety, Velocity Cap & HITL (`Tropical Smoothie Cafe` vs. `Spectrum`):** Pure-Python `Decimal` math enforces `SUM(channel_budgets) == total_cap` (`$0.00` drift). Shifts `<= $2,500` (`Tropical Smoothie` `$1,200` micro-rebalance, `<= $5,000/24h` cap) execute via idempotent A2A; shifts `> $2,500` (`Spectrum` `$15,000` shift) pause in `hitl_checkpoints` (`POST /v1/plans/{plan_id}/resume`). Adversarial cross-tenant injections fail closed (`HTTP 403`).
5. **Verified Result:** The HMAC-SHA256 signed plan (`<= 300s` TTL) and append-only `decision_ledger` receipt (`data/ad_ledger.db`) are returned with deterministic LIFO Saga rollback steps.

### How RAG, MCP, and A2A Work Together
<!-- Domain Adaptation Note: Include ONLY the capabilities actually implemented in src/ad_guard_pilot/. Remove or mark N/A any row not used by the target project. -->

| Capability | Plain-English Meaning | How It Helps Here |
| :--- | :--- | :--- |
| **RAG** *(Retrieval-Augmented Generation)* | Look up approved company facts before answering | Grounds every AI proposal in verified local documents (`chunk_id` + character offsets) instead of guessing |
| **MCP** *(Model Context Protocol)* | A universal USB-C plug for AI tools | Lets any AI client or CLI call this service safely over `stdio` or authenticated HTTP/SSE (`ad://`) |
| **A2A** *(Agent-to-Agent)* | Agents handing off work to other agents | Allows external partner agents to discover capabilities (`/.well-known/agent.json`) and delegate tasks with loop & SSRF protection |

### Concrete Input → Signed Output Example
<!-- Domain Adaptation Note: Replace the sample input/output values below with a realistic domain-specific request and signed/quarantined response matching your ActionType Enum. -->

**Sample Request (`POST /evaluate` or MCP tool call — Spectrum Workspace):**
```json
{
  "request_id": "req-spectrum-2026-0042",
  "client_id": "spectrum",
  "intent": "Rebalance Q1 Fiber CTV and Paid Search budgets",
  "telemetry": {
    "campaign_id": "SPEC_Q1_FIBER_DMA501",
    "ctv_pacing_delta_pct": "-14.0",
    "search_cpa_delta_pct": "18.0",
    "proposed_shift_usd": "15000.00"
  }
}
```

**Deterministic, HMAC-Sealed Response (`Risk 3 -> HITL Checkpoint`):**
```json
{
  "plan_id": "plan-9f8e7d6c",
  "action_type": "PROPOSE_BUDGET_SHIFT",
  "risk_score": 3,
  "requires_hitl": true,
  "quarantined": false,
  "expires_at": "2026-12-30T00:10:00Z",
  "plan_signature": "7b9c2e4a8f10d3b5c6e1a2f4d8b0c9e7a1f3d5b7c9e2a4f6d8b0c1e3a5f7d9b1"
}
```

---

## 1. System Architecture & Message Flow

<!-- STRICT MERMAID DIAGRAM PRESERVATION & ATOMIC SYNC RULE: When generating README.md from README_TEMPLATE.md, you MUST preserve all 5 Mermaid diagrams (1a End-to-End Data & MCP Flow, 1c Main Workflow Orchestration Walkthrough, 1d Lifecycle State Machine, 1e End-to-End Sequence Diagram, and 1f Color-Coded N-Tier HITL Governance) plus the 1b Pipeline Task Summary Table. Collapsing 1b–1e into bullet points or prose summaries is strictly forbidden. Per the Simultaneous Atomic Doc, Diagram & Motion Studio Sync Guardrail, every phase build, feature addition, or retrofit must update code, affected .md files, these Mermaid diagrams/flows, and #view1-domain-config in project_motion_architecture_demo/architecture_motion_studio.html simultaneously in the same phase/commit (never deferred). -->

### 1a. Numbered End-to-End Data & MCP Flow (0–8)

```mermaid
flowchart LR
    C["0. Client / Partner Agent<br/>(CLI / [MCP] stdio-SSE / [A2A])"] -->|"1. Authenticated Request<br/>(<=10MB, HMAC / API Key)"| GW["2. FastAPI / [MCP] Gateway<br/>(Timing-Safe Auth & Body Cap)"]
    GW -->|"3. Sanitized Input + [RAG] Context<br/>(&lt;untrusted_telemetry_data&gt;)"| R["4. Primary LLM Reasoner<br/>(Gemini + responseSchema)"]
    R -.->|"4a. Cascade on Error/OOM"| FB["4b. Secondary / Tertiary<br/>(OpenRouter -> Heuristics)"]
    R -->|"5. Proposed Action Plan"| GE["6. GuardrailEngine<br/>(ActionType Enum & Overwrite)"]
    FB -->|"5. Fallback Plan"| GE
    GE -->|"7. Signed Plan (HMAC-SHA256)<br/>+ Quarantine Check"| DB["8. SQLite WAL Ledger<br/>(data/ad_ledger.db)"]
```

### 1b. Pipeline Task Summary Table (T001–T008)

| Task ID | Pipeline Stage | Primary Component | Security / Reliability Invariant |
| :--- | :--- | :--- | :--- |
| **T001** | Request Ingress & Auth | `src/ad_guard_pilot/mcp/` | Timing-safe `hmac.compare_digest()` + `SensitiveQueryParamFilter` |
| **T002** | Streaming Body Guard | `src/ad_guard_pilot/mcp/` | Dual-layer 10MB (`10,485,760` bytes) cap before heap buffering |
| **T003** | Input Normalization | `src/ad_guard_pilot/models/` | Unicode NFKC normalization + `<untrusted_telemetry_data>` tags |
| **T004** | Primary Reasoning | `src/ad_guard_pilot/reasoner/` | OpenAPI 3.0 sanitized `responseSchema`, capped at `8192` tokens |
| **T005** | Resilience Cascade | `src/ad_guard_pilot/reasoner/` | Total exception cascade + `1750MB` RAM ceiling watchdog |
| **T006** | Deterministic Guardrails | `src/ad_guard_pilot/guardrails/` | Canonical `ActionType` Enum allowlist + deterministic template overwrite |
| **T007** | Cryptographic Sealing | `src/ad_guard_pilot/guardrails/` | Canonical JSON HMAC-SHA256 signature + `<=300s` anti-replay TTL |
| **T008** | Audit Persistence | `src/ad_guard_pilot/ledger/` | SQLite WAL MVCC read-bypass + per-op `FileLock` on writes + JSONL rotation |

### 1c. T001 Main Workflow Orchestration Walkthrough (Media Campaign Operations & Budget Guardrail)

<!-- Domain Adaptation Note: Replace <Domain Workflow Name> with the project's primary workflow name (e.g., "Cloud FinOps Remediation" or "Clinical Triage Evaluation"). -->

```mermaid
flowchart TD
    S0["0. Receive Payload via CLI / [MCP] / [A2A]"] --> S1{"1. Body <= 10MB &<br/>API Key Valid?"}
    S1 -->|"No"| R1["1a. Reject Fail-Closed (HTTP 401 / 413)"]
    S1 -->|"Yes"| S2["2. Normalize NFKC, [RAG] Lookup & Idempotency"]
    S2 --> S3["3. Invoke Primary Reasoner (or Cascade to Tertiary)"]
    S3 --> S4{"4. Action in Allowlist &<br/>Risk &lt; 3 or Mitigated?"}
    S4 -->|"No"| Q1["4a. Quarantine Plan (quarantined=True)"]
    S4 -->|"Yes"| S5["5. Deterministically Overwrite Execution Payload"]
    Q1 --> S6["6. Seal with HMAC-SHA256 & Persist to SQLite WAL"]
    S5 --> S6
    S6 --> S7["7. Emit OpenTelemetry Span & Return Signed Response"]
```

**90-Second Interview Screen-Share Script (4 Clicks):**
- **Step 0–1 (Perimeter Defense):** Point to the 10MB streaming byte counter and `hmac.compare_digest()` auth gate that block DoS and timing attacks before any JSON parsing occurs.
- **Step 2–3 (Resilient Reasoning):** Highlight `<untrusted_telemetry_data>` prompt isolation, OpenAPI 3.0 `responseSchema` sanitization, and the 3-tier Gemini → OpenRouter → Deterministic Heuristics cascade.
- **Step 4–5 (Zero-Hallucination Guardrails):** Emphasize that LLM-generated commands are never executed directly; `GuardrailEngine` enforces the `ActionType` Enum and deterministically overwrites execution payloads.
- **Step 6–7 (Tamper-Evident Ledger):** Show the canonical JSON HMAC-SHA256 signature (`<=300s` TTL) written under per-operation `FileLock` while reads bypass locks via SQLite WAL MVCC.

### 1d. Campaign Action Plan Lifecycle State Machine

```mermaid
stateDiagram-v2
    [*] --> Received: 0. Request Accepted
    Received --> Validated: 1. Auth & 10MB Cap Passed
    Received --> Rejected: 1a. HTTP 401 / 413 Fail-Closed
    Validated --> Reasoned: 2. Primary / Fallback Plan Generated
    Reasoned --> Quarantined: 3a. Invalid Enum or Unmitigated Risk >= 3
    Reasoned --> Sealed: 3b. Deterministic Overwrite + HMAC-SHA256
    Quarantined --> Persisted: 4. Recorded in SQLite WAL Ledger
    Sealed --> Persisted: 4. Recorded in SQLite WAL Ledger
    Persisted --> [*]: 5. OTel Span Flushed & Response Sent
```

### 1e. End-to-End Sequence Diagram

```mermaid
sequenceDiagram
    autonumber
    participant Client as 0. Client / [MCP] / [A2A]
    participant Gateway as 1. FastAPI / [MCP] Gateway
    participant Reasoner as 2. Multi-Tier Reasoner + [RAG]
    participant Guardrail as 3. GuardrailEngine
    participant Ledger as 4. SQLite WAL Ledger

    Client->>Gateway: 0. Submit request (<=10MB, API Key)
    Gateway->>Gateway: 1. Verify HMAC/API Key & NFKC normalize
    Gateway->>Reasoner: 2. Evaluate wrapped telemetry + [RAG] context
    Reasoner-->>Gateway: 3. Return structured proposal (or cascade to Tertiary)
    Gateway->>Guardrail: 4. Validate ActionType Enum & risk score
    Guardrail->>Guardrail: 5. Overwrite payload & sign canonical JSON (HMAC-SHA256)
    Guardrail->>Ledger: 6. Acquire per-op FileLock & append signed plan
    Ledger-->>Client: 7. Return sealed plan + audit receipt
```

### 1f. Architecture & Agent Execution Graph Walkthrough (Color-Coded N-Tier HITL Governance)

<!-- Adaptive N-Tier Governance Instruction: Before finalizing README.md, the AI agent MUST inspect src/ad_guard_pilot/ (specifically models/, guardrails/risk_scorer.py, guardrails/quarantine.py, and any multi-agent graph or MCP orchestrator) to dynamically determine the exact number of governance/execution tiers (N = 3, 4, or 5 tiers) required by the domain. Never blindly hardcode a fixed tier count if the domain defines 4 or 5 distinct risk/approval paths. Update the Mermaid flowchart nodes, classDef legend, and Tier-by-Tier Governance Matrix Table below so N and every ActionType/risk threshold match the real shipped code. -->

```mermaid
flowchart TD
    N0["0. Ingress & Perimeter Gate<br/>([MCP] / [A2A] Auth, 10MB Cap, NFKC)"] --> N1["1. Multi-Tier Reasoner & [RAG] Context<br/>(Gemini -> OpenRouter -> Heuristics)"]
    N1 --> N2{"2. GuardrailEngine & Cedar Policy<br/>(policies/ad_guard.cedar default-deny)"}
    N2 -->|"GREEN (Risk 1): Read / Validate / Analyze"| T1["3. GREEN (Tier 1): Auto-Approved<br/>(READ_CAMPAIGN_PACING, VALIDATE_BRIEF_NOMENCLATURE,<br/>ANALYZE_CPA_ANOMALY)"]
    N2 -->|"YELLOW (Risk 2): Bounded Mutation"| T2["4. YELLOW (Tier 2): Policy & Decimal Gate<br/>(REBALANCE_MICRO_BUDGET <= $2,500)"]
    N2 -->|"RED (Risk 3): High-Impact Shift"| T3["5. RED (Tier 3): Controller HITL Gate<br/>(PROPOSE_BUDGET_SHIFT > $2,500, SoD)"]
    N2 -->|"CRITICAL (Risk 4): Live Media Buy"| T4["6. CRITICAL (Tier 4): Controller HITL + Saga<br/>(EXECUTE_MEDIA_BUY, <=300s Token, SoD)"]
    N2 -->|"QUARANTINE (Risk 5) / Unlisted / Forbid"| T5["7. QUARANTINE (Tier 5): Fail-Closed Reject<br/>(QUARANTINE_CAMPAIGN_ACTION, Zero Execution)"]
    T1 --> N8["8. SQLite WAL Ledger & OTel Audit Trail<br/>(Per-Op FileLock + JSONL Receipt)"]
    T2 --> N8
    T3 --> N8
    T4 --> N8
    T5 --> N8

    classDef ingress fill:#263238,stroke:#90a4ae,stroke-width:2px,color:#ffffff;
    classDef tier1Green fill:#1b5e20,stroke:#4caf50,stroke-width:2px,color:#ffffff;
    classDef tier2Yellow fill:#b26a00,stroke:#fbc02d,stroke-width:2px,color:#ffffff;
    classDef tier3Red fill:#c62828,stroke:#ef5350,stroke-width:2px,color:#ffffff;
    classDef tier4Critical fill:#8e0000,stroke:#ff5252,stroke-width:2px,color:#ffffff;
    classDef quarantine fill:#4a0007,stroke:#d32f2f,stroke-width:2px,color:#ffffff;

    class N0,N1,N2,N8 ingress;
    class T1 tier1Green;
    class T2 tier2Yellow;
    class T3 tier3Red;
    class T4 tier4Critical;
    class T5 quarantine;
```

| RiskTier (IntEnum) | Color Legend | Allowlisted `ActionType` Verbs (`src/ad_guard_pilot/models/actions.py`) | Cedar (`policies/ad_guard.cedar`) & HITL Gate | Audit Trail & Persistence |
| :--- | :--- | :--- | :--- | :--- |
| **`GREEN = 1`** | Green (`#1b5e20`) | `READ_CAMPAIGN_PACING`, `VALIDATE_BRIEF_NOMENCLATURE`, `ANALYZE_CPA_ANOMALY` | **100% Automated (`permit` for active tenant, `risk_tier <= 2`)** — Deterministic payload overwrite & canonical HMAC-SHA256 seal | Sealed plan + OTel span written to SQLite WAL ledger |
| **`YELLOW = 2`** | Yellow (`#b26a00`) | `REBALANCE_MICRO_BUDGET` | **Automated Policy & `Decimal` Math Gate (`permit` for active tenant, `risk_tier <= 2`)** — Enforces `$0.00` sum drift, `<= $2,500` micro-rebalance ceiling, & deterministic LIFO rollback | Signed plan (`<=300s` TTL) + rollback script persisted |
| **`RED = 3`** | Red (`#c62828`) | `PROPOSE_BUDGET_SHIFT` | **Controller HITL Sign-Off (`permit` only for `controller`/`admin` with `hitl_approved == true && policy_hash_match == true`; `forbid` otherwise)** — Pauses in SQLite WAL `hitl_checkpoints` and resumes via `POST /v1/plans/{plan_id}/resume` (`<=300s` single-use `approval_token`, SoD `reviewer_id != requester_id`) | Pending/approved HITL checkpoint + `reviewer_id` identity logged |
| **`CRITICAL = 4`** | Crimson (`#8e0000`) | `EXECUTE_MEDIA_BUY` | **Controller HITL + Idempotent Saga Gate (`permit` only for `controller`/`admin` with `hitl_approved == true && policy_hash_match == true`; `forbid` otherwise)** — Requires verified HITL approval (`reviewer_id != requester_id`), `idempotency_key`, & LIFO compensating rollback | Signed execution plan, `reviewer_id`, & Saga receipt persisted |
| **`QUARANTINE = 5`** | Dark Red (`#4a0007`) | `QUARANTINE_CAMPAIGN_ACTION` *(plus unlisted enums / `forbid-wins` violations)* | **Fail-Closed Hard Reject (`default-deny` / `forbid-wins`)** — Unconditionally blocks cross-tenant access (`tenant_match == false`), unapproved `Risk >= 3`, or missing rollback (`quarantined=True`, zero execution) | Quarantine reason code + raw proposal sealed in ledger |

> **Semantic Color-Harmony Guardrail (Traffic-Light Override Rule):**
> Preserve the default 4-tier palette above (`#1b5e20` Green, `#0d47a1` Blue, `#e65100` Amber, `#b71c1c` Red) for numeric/policy tiers. However, whenever a domain's governance tiers explicitly use Traffic-Light color names (`GREEN` / `YELLOW` / `RED` + `QUARANTINE`), the Mermaid `classDef` fills **MUST** match the named color 1:1—never rendering a `YELLOW` label in Blue or a `RED` label in Orange:
> - `classDef tier1Green fill:#1b5e20,stroke:#4caf50,color:#ffffff;`
> - `classDef tier2Yellow fill:#b26a00,stroke:#fbc02d,color:#ffffff;`
> - `classDef tier3Red fill:#c62828,stroke:#ef5350,color:#ffffff;`
> - `classDef quarantine fill:#4a0007,stroke:#d32f2f,color:#ffffff;`

---

## 2. Key Architectural Highlights

<!-- Mandatory Inventory Rule: Explicitly highlight the concrete AI frameworks, orchestration libraries, vector stores, databases, and observability tools actually installed in pyproject.toml and imported in src/. Never list any tool not used in the repository. -->

- **Zero-Hallucination Execution:** LLMs propose structured intent; `GuardrailEngine` validates against the strict `ActionType` Enum and deterministically overwrites all executable payloads.
- **3-Tier Evaluation Uptime:** Seamless fallback from Primary Gemini (`thinkingBudget=2048`, max `8192` output tokens) → Secondary OpenRouter → Tertiary offline Deterministic Heuristics.
- **Cryptographic Tamper-Evidence:** Canonical JSON serialization (`sort_keys=True, separators=(',', ':')`) sealed with `PLAN_SIGNING_SECRET` HMAC-SHA256 and `<=300s` anti-replay TTL.
- **MVCC Concurrency & 2048MB Footprint:** SQLite WAL mode with `FileLock` on writes only, thread-offloaded async I/O, and streaming 10MB request caps.

### 2a. AI Failure Modes & Guardrail Defense Matrix

| Failure Mode / Attack Vector | Deterministic Guardrail Defense | Verified Enforcement Location |
| :--- | :--- | :--- |
| **Hallucinated Action / Command** | Strict `ActionType` Enum allowlist validation, fail-closed quarantine on unknown actions, and deterministic payload template overwriting | `src/ad_guard_pilot/guardrails/` |
| **Prompt Injection & Homoglyph Bypass** | Unicode NFKC normalization, control-character stripping, and `<untrusted_telemetry_data>` XML delimiter isolation | `src/ad_guard_pilot/models/` & `src/ad_guard_pilot/reasoner/` |
| **Frontier LLM Outage / Rate Limit / OOM** | Total exception cascade (Gemini → OpenRouter → Deterministic Heuristics), `8192` output cap, and `1750MB` RAM ceiling watchdog | `src/ad_guard_pilot/reasoner/` & `src/ad_guard_pilot/heuristics/` |
| **Payload Replay or Tampering** | Canonical JSON HMAC-SHA256 sealing, constant-time `hmac.compare_digest()` verification, `<=300s` TTL, and monotonic `plan_id` idempotency check | `src/ad_guard_pilot/guardrails/` & `src/ad_guard_pilot/mcp/` |
| **Concurrent SQLite Write Contention** | SQLite WAL MVCC lock-free reads combined with per-operation `filelock.FileLock` on writes offloaded via `asyncio.to_thread()` | `src/ad_guard_pilot/ledger/` |
| **Multi-Step Trajectory Drift & Cross-Session Context Bloat** | Deterministic `ScriptedAnswerLLM` trajectory assertions, parallel eval grids, and bounded, PII-scrubbed `MemoryService` recall | `src/ad_guard_pilot/reasoner/` & `evals/` |
| **Ungrounded RAG Hallucination / Fabricated Citation** | Hybrid Retrieval (`SQLite FTS5` + vector similarity RRF, `k=60`) requiring exact `chunk_id` + `(start_offset, end_offset)` verification (`UNGROUNDED_CITATION` fail-closed quarantine) | `src/ad_guard_pilot/ledger/` & `src/ad_guard_pilot/guardrails/` |
| **Lost / Replayed Paused HITL Approvals** | Stateful SQLite WAL `hitl_checkpoints` (`checkpoint_id`, `plan_id`, `requester_id`, `reviewer_id`, `approval_token_hash`, `checkpoint_signature`, `<=300s` TTL) resumed atomically via `BEGIN IMMEDIATE` CAS on `POST /v1/plans/{plan_id}/resume` | `src/ad_guard_pilot/ledger/` & `src/ad_guard_pilot/mcp/` |
| **Stale / Cross-Tenant Semantic Cache Hits** | SQLite WAL `semantic_cache` partitioned by `(tenant_id, embedding_model_id, policy_version_hash)` with NFKC SHA-256 + cosine `>= 0.96`, `SEMANTIC_CACHE_TTL_SEC=3600`, `SEMANTIC_CACHE_MAX_ENTRIES=1000` (`SEMANTIC_CACHE_GLOBAL_MAX_ENTRIES=5000`), vector guards, and strict `Risk >= 3` bypass | `src/ad_guard_pilot/ledger/`, `reasoner/` & `guardrails/` |
| **Unverified Container / Rollback Supply Chain** | 4 Packaging Security Guardrails (CIS `10001:10001`, `read_only`, `cap_drop: ["ALL"]`, `no-new-privileges`), `.github/workflows/release-container.yml` (40-char SHA-pinned actions, `permissions:`, `/v1/health` live probe, `rollback_tag` semver + `sha256:` digest verification), and `tests/test_deploy_manifests.py` | `deploy/`, `.github/workflows/` & `tests/` |
| **Cedar Policy-as-Code, Tool Disclosure & Fleet Kill-Switch** | Externalized `policies/*.cedar` (`default-deny`, `forbid-wins`), FTS5 + cosine Progressive Tool Disclosure (`K = 2..3`), bidirectional tool-output `<untrusted_telemetry_data>`/PII guardrails, `config/agent_registry.yaml` (`ACTIVE` \| `QUARANTINED` kill-switch), & correlated `session_id` + W3C `traceparent` OTel tracing | `policies/*.cedar`, `config/agent_registry.yaml`, `mcp/` & `guardrails/` |

---

## 3. Tech Stack & Rationale

<!-- Mandatory Inventory Rule: List every concrete AI framework, orchestration library, vector store, database, and observability tool actually installed in pyproject.toml and imported in src/ (e.g., LangGraph, LangChain, LangSmith, CrewAI, AutoGen, Google ADK, MCP SDK, PostgreSQL + pgvector, Pinecone, Chroma, FAISS, OpenTelemetry), explaining why each was chosen over alternatives. Strictly forbid listing unused tools. -->

### 3a. Runtime AI, Data & Infrastructure Stack

| Layer | Technology (Verified in `pyproject.toml` & `src/`) | Architectural Rationale (Why Chosen Over Alternatives) |
| :--- | :--- | :--- |
| **Runtime** | Python 3.13+ (`python:3.13-slim`) | Modern typing, `asyncio` performance, minimal non-root container footprint |
| **Validation** | Pydantic v2 (`extra="forbid", frozen=True`) | Immutable data contracts and strict JSON Schema generation |
| **AI Orchestration** | Permits any multi-agent, RAG, or MCP orchestration framework (including LangChain, LangGraph, LlamaIndex, CrewAI, AutoGen, Google ADK, or direct typed SDKs) provided that all inter-agent messages, retrieval chunks, state schemas, and data contracts strictly enforce Pydantic v2 validation (extra='forbid', frozen=True) and all external actions/tools are encapsulated inside deterministic GuardrailEngine wrappers. | Typed multi-tier reasoning with cost and RAM circuit breakers |
| **API & MCP** | FastAPI + Uvicorn + Starlette SSE + `stdio` | Dual-transport MCP (`ad://`) with streaming 10MB body guard |
| **Persistence / Vector** | SQLite WAL + `filelock` + JSONL | Zero-infrastructure ACID audit ledger with non-blocking MVCC reads |
| **Observability** | OpenTelemetry API/SDK + JSON logs | Vendor-neutral tracing, metrics, and secret-scrubbed access logs |
| **Quality Gates** | `ruff`, `mypy`, `pytest-cov`, `pytest-timeout` | Enforces $\ge 90\%$ coverage, strict typing, and deadlock prevention |

### 3b. Production Engineering, Governance & Quality Toolchain

| Toolchain Component | Role in Production Pipeline | Engineering Justification |
| :--- | :--- | :--- |
| **Gemini 3.8 Flash + OpenRouter Cascade** | Primary constrained reasoner + secondary/tertiary fallback | Prevents single-provider outages, rate limits, and OOMs with deterministic offline heuristics |
| **Pydantic v2 + OpenAPI 3.0 Sanitizer** | Schema enforcement & `responseSchema` normalization | Strips unsupported JSON Schema keywords before Gemini decoding while keeping frozen contracts |
| **SQLite WAL + Per-Op FileLock** | Concurrent audit persistence (`data/ad_ledger.db`) | Eliminates Windows/Linux FD lock conflicts on writes while allowing lock-free MVCC reads |
| **OpenTelemetry API/SDK** | Distributed spans, golden metrics, and structured JSON logs | Provides vendor-neutral observability with deterministic `.shutdown()` teardown in tests |
| **`ruff` + `mypy` + `pytest-cov` ($\ge 90\%$) + `pytest-timeout`** | Static analysis, strict typing, coverage & hang protection (`asyncio_mode="auto"`, `datetime.now(timezone.utc)`) | Catches type regressions, formatting drift, deprecated UTC calls, and hung async/SQLite threads in CI/CD |
| **Optional A2A Interoperability** | `/.well-known/agent.json` & `/v1/a2a/tasks` perimeter | Enforces timing-safe auth, 10MB body cap, outbound SSRF blocking & `delegation_depth`/`visited_agents` cycle defense |
| **Cross-Model Red-Team & Golden Evals** | Adversarial prompt/bypass testing & `evals/golden_cases.json` | Verifies guardrail determinism, zero regressions, and fail-closed quarantine behavior |

---

## 4. Project Structure & Specifications Hub

### 4a. Annotated Repository Structure

```text
.
├── src/ad_guard_pilot/
│   ├── config.py                  # Fail-closed settings, secrets & resource limits
│   ├── models/                    # Frozen Pydantic v2 contracts & NFKC normalization
│   ├── guardrails/                # ActionType Enum allowlist, payload overwrite, HMAC & quarantine
│   ├── heuristics/                # Deterministic offline SRE/domain fallback engine
│   ├── reasoner/                  # Primary Gemini + OpenRouter cascade & RAM watchdog
│   ├── ledger/                    # SQLite WAL + per-op FileLock writes & JSONL rotation
│   ├── mcp/                       # FastAPI/SSE + stdio JSON-RPC 2.0 gateway & 10MB cap
│   ├── observability.py           # OpenTelemetry spans/metrics & secret-scrubbed JSON logs
│   └── cli.py                     # Argparse CLI entrypoint (ad-guard-pilot)
├── tests/                         # Unit, integration, concurrency & security test suites
├── evals/
│   └── golden_cases.json          # Deterministic golden evaluation & regression cases
├── prompts/
│   └── modules/                   # Versioned, path-traversal-guarded prompt modules
├── policies/                      # Externalized Cedar policy-as-code (*.cedar) for MCP Gateway
├── config/
│   └── agent_registry.yaml        # Governed agent/MCP allowlist & ACTIVE|QUARANTINED kill-switch
├── skills/                        # Portable capability manifests (SKILL.md)
├── docs/                          # URD, PRD, TRD, Architecture, Deployment & Testing guides (incl. architecture_motion_studio.html redirect)
├── scripts/
│   └── verify_skeleton.py         # Gate 0B walking-skeleton plumbing validator
├── project_motion_architecture_demo/
│   ├── architecture_motion_studio.html  # Offline 100vh HTML5/SVG Motion Studio (View 1 + View 2 Tab D)
│   └── README.md                  # Zero-build Motion Studio launch & Tab D walkthrough
├── deploy/                        # CIS non-root Dockerfile, cloud manifests & ad-guard-pilot-deploy.sh (--rollback)
├── infra/                         # Terraform IaC (main.tf, variables.tf, outputs.tf) for Cloud Run & WIF SA isolation
├── .github/workflows/             # ci.yml, release-container.yml, terraform-plan.yml, terraform-apply.yml & terraform-drift.yml
├── GEMINI.md                      # Master engineering & security handbook
├── Enterprise_Blueprint.md        # Phase-by-phase production build blueprint
├── CHEATSHEET.md                  # Executive study guide & architect Q&A
├── PROJECT_MAP.md                 # Compact module-to-symbol repository index
├── modular_prompt.md              # Centralized prompt registry
├── BUILD_PROMPT.md                # Replayable Phase -1 to Phase 12 build prompt chain
├── AUDIT_REMEDIATION_LOG.md       # Phase completion, FinOps & security remediation trail
└── Blueprint_Debug_Log.md         # Historical incident resolutions & edge-case traps
```

### 4b. Core Specifications & Governance Hub

#### Core Specifications (`docs/`)
- [User Requirements Document (`docs/URD.md`)](docs/URD.md) — Personas, domain workflows, and use cases.
- [Product Requirements Document (`docs/PRD.md`)](docs/PRD.md) — Functional capabilities, NFRs, and KPIs.
- [Technical Requirements Document (`docs/TRD.md`)](docs/TRD.md) — Data contracts, HMAC formulas, MCP schemas, and limits.
- [Stakeholder Brief Questions (`docs/BUSINESS_BRIEF_QUESTIONS.md`)](docs/BUSINESS_BRIEF_QUESTIONS.md) — Versioned Phase -1 plain-English `A / B / C` checkboxes & `CR-000` sign-off.
- [FDE Discovery Workshop (`docs/DISCOVERY_WORKSHOP_TEMPLATE.md`)](docs/DISCOVERY_WORKSHOP_TEMPLATE.md) — Working Backwards BRD, Pain-Point Matrix, As-Is vs. To-Be Mermaid, & Rules vs. AI vs. HITL table.
- [System Architecture (`docs/ARCHITECTURE.md`)](docs/ARCHITECTURE.md) — Numbered C4 diagrams, sequence flows, and subsystem boundaries.
- [Deployment Guide (`docs/Cloud_Deployment_Guide.md`)](docs/Cloud_Deployment_Guide.md) — Turnkey deployment runbook for Standard Enterprise Cloud (AWS / Azure / Kubernetes).
- [Monitoring & Observability (`docs/MONITORING_AND_OBSERVABILITY.md`)](docs/MONITORING_AND_OBSERVABILITY.md) — Four Golden Signals, telemetry, and alerting.
- [Day-1 SRE & Security Operations Runbook (`docs/DAY1_OPERATIONS_RUNBOOK.md`)](docs/DAY1_OPERATIONS_RUNBOOK.md) — `agent_registry.yaml` `QUARANTINED` kill-switch, `PLAN_SIGNING_SECRET_PREVIOUS` rotation, `verify_ledger_chain()`, & `replay-policy`.
- [Manual Testing & Live Data Guide](docs/MANUAL_TESTING_GUIDE.md) — Copy-pasteable PowerShell/Bash commands, sample JSON payloads, and end-to-end live walkthroughs.

#### Governance, Study Guides, Evals & Audit Logs
- [Tier-2 Modules Index (`governance/modules/README.md`)](governance/modules/README.md) — Hub for all 10 specialized Tier-2 governance modules.
- [Security & Stateful HITL Module (`governance/modules/security_and_hitl.md`)](governance/modules/security_and_hitl.md) — Canonical HMAC-SHA256, `<=300s` anti-replay, 10MB streaming cap, `<untrusted_telemetry_data>`, NFKC, & `hitl_checkpoints` CAS/SoD.
- [Hybrid RAG, Memory & Cache Module (`governance/modules/rag_and_memory.md`)](governance/modules/rag_and_memory.md) — `SQLite FTS5` + vector RRF (`k=60`, `UNGROUNDED_CITATION`), `MemoryService` (`tenant_id`), & `semantic_cache`.
- [MCP, A2A & SQLite Concurrency Module (`governance/modules/mcp_and_concurrency.md`)](governance/modules/mcp_and_concurrency.md) — `stdio`/SSE `/v1/` + `SSE_DRAIN_TIMEOUT_SEC`, A2A SSRF/cycle defense, WAL MVCC/`FileLock`, & `RLIMIT_DATA`.
- [LLM Cascade, Evals & Observability Module (`governance/modules/evals_and_observability.md`)](governance/modules/evals_and_observability.md) — 3-tier cascade + cost/RAM breakers, `ALLOWED_GEMINI_FIELDS`, `skills/`, `ScriptedAnswerLLM` evals, & Four Golden Signals.
- [Packaging & Release Module (`governance/modules/packaging_and_release.md`)](governance/modules/packaging_and_release.md) — Tier-2 supply-chain CI/CD, `@sha256:` pinning, `check-env`, & 1-click rollback runbook.
- [Tenancy & Ledger Module (`governance/modules/tenancy_and_ledger.md`)](governance/modules/tenancy_and_ledger.md) — Tier-2 `api_principals` (`X-Principal-Key`) tenancy & atomic hash-chained `decision_ledger`.
- [Databricks Governance Module (`governance/modules/databricks.md`)](governance/modules/databricks.md) — Optional Tier-2 Unity Catalog allowlisting, parameterized SQL & bounded warehouse/Spark caps.
- [AgentCore & Policy Governance Module (`governance/modules/agentcore_and_policy.md`)](governance/modules/agentcore_and_policy.md) — `policies/*.cedar` (`POLICY_MODE`, trace-replay CLI), Progressive Tool Disclosure (`K=2..3`), bidirectional guardrails, `24h` HITL/`<=300s` token, `pii_token_vault`, `RAG_INSUFFICIENT_EVIDENCE`, & `agent_registry.yaml` kill-switch.
- [Saga Rollback & Resilience Module (`governance/modules/saga_and_resilience.md`)](governance/modules/saga_and_resilience.md) — LIFO Saga compensating rollback + append-only `decision_ledger`, per-`(tenant_id, session_id)` rate limits/step caps, & `Decimal`-only math + verification sandbox.
- [Gateway Topology & Memory Module (`governance/modules/gateway_topology_and_memory.md`)](governance/modules/gateway_topology_and_memory.md) — Split `read-gateway`/`ops-gateway`, zero-secret JIT credential brokering, `A2ATaskEnvelope` (`hop_count <= 5`, `attenuated_scopes`), & `(tenant_id, user_id, agent_id)` `MemoryService`.
- [Active Domain Pack (`governance/domains/finops_reference.md`)](governance/domains/finops_reference.md) — Swappable `[DOMAIN REFERENCE: CLOUD FINOPS]` `ActionType` Enum, deterministic templates, & safety floors.
- [Accounting Close Domain Pack (`governance/domains/accounting_close_reference.md`)](governance/domains/accounting_close_reference.md) — CloseGuard AI (`10d -> 3d` KPIs, 4-agent workflow, `policies/close_guard.cedar`, & `data/mock_gl/`).
- [Master Engineering Handbook (`GEMINI.md`)](GEMINI.md) — Non-negotiable security invariants and engineering standards.
- [Master Production Blueprint (`Enterprise_Blueprint.md`)](Enterprise_Blueprint.md) — Phase-by-phase build checklist and Definition of Done.
- [Executive Study Cheatsheet (`CHEATSHEET.md`)](CHEATSHEET.md) — 45-second screen-share hook, quick-recall table, trade-offs, 21 Principal AI Architect Q&As, and 5-minute live screen-share demo guide.
- [Compact Repository Index (`PROJECT_MAP.md`)](PROJECT_MAP.md) — Module-to-symbol map for targeted context reads.
- [Prompt Registry (`modular_prompt.md`)](modular_prompt.md) — Centralized versioned prompt catalog.
- [Build Prompt Chain (`BUILD_PROMPT.md`)](BUILD_PROMPT.md) — Replayable Phase -1 to Phase 12 build prompt chain.
- [Golden Evaluation Dataset (`evals/golden_cases.json`)](evals/golden_cases.json) — Deterministic regression and guardrail verification cases.
- [Debug & Loophole Registry (`Blueprint_Debug_Log.md`)](Blueprint_Debug_Log.md) — Historical incident resolutions and edge-case traps.
- [Audit Remediation Log (`AUDIT_REMEDIATION_LOG.md`)](AUDIT_REMEDIATION_LOG.md) — Phase completion and security remediation trail.
- `Forensics.md` — On-demand read-only security and compliance forensics report (generated only during `AUDIT ONLY` runs).

---

<!-- STRICT STRUCTURE LOCK: Never delete or merge Section 5 (.env API Key Configuration Table) or Section 6 (Verification & Quality Gates) when customizing README.md. -->
## 5. Quickstart & Multi-Cloud Installation

### Environment Variables & Zero-Trust Secret Injection

> **3-Tier Zero-Trust Secret Boundary (Never Shared with AI Models):**
> - **Local Dev (`.env.example` vs. `.env`):** `.env.example` is the committed template containing safe placeholders. **`.env`** (strictly ignored by `.gitignore`, `.dockerignore`, `.claudeignore`, and `.cursorignore`) is the designated local file (`chmod 600` on POSIX) where developers place real API keys and secrets.
> - **AI Context & Build Firewalls:** `.dockerignore`, `.claudeignore`, and `.cursorignore` block `.env*`, `*.pem`, `*.key`, `data/`, `*.db*`, `audit_logs/`, and `Forensics.md` from Docker build contexts and AI assistant indexing.
> - **Production Cloud Secret Stores:** In production, secrets and DB connection strings are injected at container boot from **AWS Secrets Manager / SSM**, **Azure Key Vault**, **GCP Secret Manager**, or **Kubernetes External Secrets** (via native secret references or `0400` `tmpfs` mounts) and validated by `ad-guard-pilot check-env` before binding port `8080` (with `cosign` OIDC provenance & `tenancy_and_ledger.md` `api_principals` / `decision_ledger` integrity).
> - Copy `.env.example` to `.env` if not already created during bootstrap (`cp .env.example .env` on macOS/Linux or `Copy-Item .env.example .env` on Windows PowerShell).
>
> | Variable | Local Development (`ENVIRONMENT=development`) | Production (`ENVIRONMENT=production`) |
> |---|---|---|
> | `GEMINI_API_KEY` | Your Gemini API key (or leave blank for offline heuristics) | Required real Gemini API key from secret manager |
> | `OPENROUTER_API_KEY` | Optional secondary fallback API key | Required if secondary fallback is enabled |
> | `MCP_API_KEY` | `local-demo-key` (or custom dev key) | **32+ char** cryptographically random key (fail-closed) |
> | `PLAN_SIGNING_SECRET` | `local-demo-secret-32-chars-minimum` | **32+ char** cryptographically random HMAC secret (fail-closed) |
> | `PLAN_SIGNING_SECRET_PREVIOUS` | Optional (unset locally) | Optional **32+ char** previous HMAC secret during `>= 300s` dual-key rotation window |
> | `AD_GUARD_PILOT_WEBHOOK_SECRET` | `local-demo-webhook-secret` | **32+ char** cryptographically random webhook secret (fail-closed) |
> | `SHADOW_MODE` | `false` (`true` for Gate 5 shadow cutover) | `false` in live cutover (`shadow_mode: bool = False` in `config.py`) |

```bash
# 1. Create virtual environment and install in editable mode
python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -e ".[dev]"

# 2. Configure local .env (never commit .env to git)
cp .env.example .env        # Windows PowerShell: Copy-Item .env.example .env
# Edit .env to set your real GEMINI_API_KEY, MCP_API_KEY, PLAN_SIGNING_SECRET, etc.

# 3. Preflight secret & Gate 0B skeleton check, then run CLI, replay Cedar policy, or launch MCP server
ad-guard-pilot check-env
python scripts/verify_skeleton.py
ad-guard-pilot replay-policy --policy-file policies/ad_guard.cedar  # read-only (mode=ro) ledger replay
ad-guard-pilot --help
ad-guard-pilot run-mcp --transport sse --port 8080  # (alias: serve)
```

For production containerization (CIS non-root `python:3.13-slim` + `HEALTHCHECK`), GitHub Actions `workflow_dispatch` releases (`action`, `rollback_tag`, `target_cloud` with `sbom.spdx.json` + keyless Sigstore `cosign` OIDC attestation), and multi-cloud deployment (`Standard Enterprise Cloud (AWS / Azure / Kubernetes)` / AWS ECS, Azure Container Apps, GCP Cloud Run), follow the step-by-step browser deploy, live `v1.0.2 -> v1.0.3` upgrade, and 1-click rollback runbook in [docs/Cloud_Deployment_Guide.md](docs/Cloud_Deployment_Guide.md).

**Terraform GitOps Promotion & Rollback ([`infra/main.tf`](infra/main.tf), [`infra/variables.tf`](infra/variables.tf), [`infra/outputs.tf`](infra/outputs.tf)):**
- **PR Validation ([`.github/workflows/terraform-plan.yml`](.github/workflows/terraform-plan.yml)):** Runs `terraform fmt -check`, `validate`, and `plan` on pull requests touching `infra/**` or `deploy/**`. Validates cleanly offline (`$0` cloud spend) when `vars.GCP_WIF_PROVIDER` is unset, and switches to keyless OIDC (`sa-deploy-<env>` at deploy time vs. least-privilege `sa-runtime-<env>` on Cloud Run) when `GCP_WIF_PROVIDER`, `GCP_WIF_SERVICE_ACCOUNT`, `GCP_PROJECT_ID`, and `CONTAINER_IMAGE` are configured.
- **Sequential Promotion & `@sha256:` Rollback ([`.github/workflows/terraform-apply.yml`](.github/workflows/terraform-apply.yml)):** Promotes `dev` -> `staging` -> `prod` through GitHub Environment approval gates using OIDC Workload Identity Federation (`sa-deploy-<env>` at deploy time vs. least-privilege `sa-runtime-<env>` on Cloud Run), and supports `workflow_dispatch` rollback to any prior immutable `@sha256:` digest (validating offline `$0` when `vars.GCP_WIF_PROVIDER` is unset).
- **Drift Detection ([`.github/workflows/terraform-drift.yml`](.github/workflows/terraform-drift.yml)):** Runs daily scheduled drift checks at `0 6 * * *` (06:00 UTC) and on-demand `workflow_dispatch` against live infrastructure (or offline validation `$0` when `vars.GCP_WIF_PROVIDER` is unset); see [docs/Cloud_Deployment_Guide.md](docs/Cloud_Deployment_Guide.md) and [governance/modules/terraform_gitops.md](governance/modules/terraform_gitops.md).

```bash
# Offline Terraform format & validation ($0 cloud spend; no GCP creds needed)
terraform -chdir=infra fmt -check -recursive
terraform -chdir=infra init -backend=false
terraform -chdir=infra validate

# 1-Click immutable @sha256: promotion or rollback across dev -> staging -> prod
gh workflow run terraform-apply.yml -f container_image=ghcr.io/jayzamindar/ad-guard-pilot@sha256:<digest>

# On-demand Terraform drift check (also runs daily at 06:00 UTC)
gh workflow run terraform-drift.yml
```

---

<!-- STRICT STRUCTURE LOCK: Never delete or merge Section 5 (.env API Key Configuration Table) or Section 6 (Verification & Quality Gates) when customizing README.md. -->
## 6. Verification & Quality Gates

Run the consolidated local verification gate (plus Gate 0B walking-skeleton check) before every commit or phase sign-off:

```bash
python scripts/verify_skeleton.py && ruff check src/ tests/ scripts/ && ruff format --check src/ tests/ scripts/ && mypy src/ && pytest -q --tb=short --cov=src/ad_guard_pilot --cov-report=term:skip-covered --cov-fail-under=90
```

> **Golden Path Delivery & Parallelism:** Scale from `Gate 0A` (`evals/golden_cases.json`) and `Gate 0B` (`scripts/verify_skeleton.py`) to `Gate 5` (`SHADOW_MODE=true` asynchronous shadow validation) before live cutover, isolating parallel workers in dedicated `git worktree` branches with exclusive write-file ownership. Explore the full 6-role assembly line and 3-scenario Shadow/FinOps simulator offline in [project_motion_architecture_demo/architecture_motion_studio.html](project_motion_architecture_demo/architecture_motion_studio.html) (or via the [docs/architecture_motion_studio.html](docs/architecture_motion_studio.html) redirect, `Tab D · Golden Path & Build Lifecycle`).

```powershell
Start-Process project_motion_architecture_demo/architecture_motion_studio.html
```
