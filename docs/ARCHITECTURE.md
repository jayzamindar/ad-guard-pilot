# System Architecture (`docs/ARCHITECTURE.md`)

**Project:** Ad Guard Pilot (`ad-guard-pilot`) | **Governance Standard:** `v1.9.4`

---

## 1. High-Level Google ADK & Split-Gateway Architecture
`ad-guard-pilot` pairs Google ADK multi-agent orchestration (`LlmAgent`, `SequentialAgent`, `ParallelAgent`, `AgentTool`) with deterministic `GuardrailEngine`, `before_model_callback`/`after_model_callback`, and a split `read-gateway` / `ops-gateway` MCP boundary.

```mermaid
flowchart TB
    U["0. Media Trader / Blu / A2A Peer<br/>(OAuth/OIDC JWT + entitled_client_ids)"] -->|"1. Authenticated Request (<=10MB)"| API["2. FastAPI / MCP / A2A Ingress<br/>(Platform Identity + Cedar Policy)"]
    API -->|"3. before_model_callback<br/>(PII Tokenize + <untrusted_telemetry_data>)"| ORCH["4. ADK Root Orchestrator<br/>(Gemini 3.8 Pro + Session/ArtifactService)"]
    ORCH -->|"5a. Brief & Nomenclature"| SUB1["5b. Brief Specialist (Gemini 3.8 Flash / gemini-3.8-flash-high)<br/>+ Regex Nomenclature Validator"]
    ORCH -->|"5c. Pacing & CPA (AgentTool)"| SUB2["5d. Pacing Analyst (Flash -> Claude)<br/>+ BigQuery / Hybrid RAG"]
    SUB1 --> RG["6. read-gateway (SQLite WAL mode=ro)<br/>Cloud SQL pgvector / Vertex Search / M365"]
    SUB2 --> RG
    ORCH -->|"7. after_model_callback<br/>(Tool-Payload Numerical Grounding)"| GE["8. GuardrailEngine & Decimal Sandbox<br/>(SUM(debits)==total_cap, $2.5k/$5k Cap)"]
    GE -->|"9a. Risk >= 3: Pause"| HITL["10a. hitl_checkpoints + decision_ledger<br/>(POST /v1/plans/{plan_id}/resume)"]
    GE -->|"9b. Approved: Execute"| OG["10b. ops-gateway (JIT Creds + Saga LIFO)<br/>-> A2A Buying Service"]
```

## 2. Multi-Client Data & Control Flow (`spectrum`, `sharkninja`, `tropical_smoothie`)
```mermaid
sequenceDiagram
    autonumber
    participant C as Trader / OIDC Gateway
    participant G as GuardrailEngine & Callbacks
    participant A as ADK Agents (Flash/Pro/Claude)
    participant R as read-gateway (BQ / RAG)
    participant O as ops-gateway (HITL / A2A)

    C->>G: Request + verified entitled_client_ids
    G->>G: Strip any LLM/prompt client_id; inject OIDC claims
    G->>A: before_model_callback (tokenize PII, compact <4k tok)
    A->>R: Parameterized BigQuery / ACL-filtered pgvector lookup
    R-->>A: Verified telemetry + [doc_id:section:chunk_hash]
    A-->>G: Draft plan + numerical claims
    G->>G: after_model_callback (verify numbers vs tool payloads)
    G->>G: Decimal sandbox + $2,500 / $5,000-24h velocity check
    alt Risk >= 3 (e.g., Spectrum $15,000 shift)
        G->>O: Persist hitl_checkpoints (PENDING_APPROVAL) & HALT
    else Risk <= 2 (e.g., Tropical Smoothie $1,200 rebalance)
        G->>O: Idempotent A2A dispatch + decision_ledger append
    end
```

## 3. SQLite WAL MVCC & Cloud Deployment Boundaries
- **Local / Golden Path (`2048MB`):** Single non-root (`10001:10001`) container hosting `read-gateway` (`mode=ro` MVCC reads) and `ops-gateway` (`filelock.FileLock` + `asyncio.to_thread()` writes) with `SQLite WAL` (`data/ad_ledger.db`) and out-of-band `ArtifactService`.
- **Cloud / Production:** Cloud Run / GKE (`Recreate` for SQLite WAL or Cloud SQL `pgvector` for multi-replica) and Vertex AI Agent Engine (`deploy/vertex-agent-engine.yaml`), provisioned via Terraform GitOps (`sa-deploy-*` WIF vs. least-privilege `sa-runtime-*`).
