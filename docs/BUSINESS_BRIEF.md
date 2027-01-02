Business Brief: Autonomous Media Campaign Operations & Agentic Buying Control Plane

Repository: ad-guard-pilot
Target Platform: HorizonOS Labs — Bridging Internal Agency Workflows (Agent Q) & Client Campaign Intelligence (Blu)
Tech Stack: Python 3.13 (Typed) | Google Agent Development Kit (ADK) | Vertex AI Agent Engine | Gemini 3.8 Pro / Gemini 3.8 Flash (gemini-3.8-flash-high) + Claude (Vertex Model Garden) | MCP (stdio/SSE) & A2A | FastAPI | Cloud Run | BigQuery | Cloud SQL (pgvector) | Cloud Storage | Vertex AI Search | Workload Identity Federation & Secret Manager | OpenTelemetry | Terraform GitOps

1. Executive Summary & Agency Problem

Horizon Media manages independent, isolated client data environments across hundreds of brands. Turning unstructured client briefs into live, pacing-compliant media campaigns across CTV, Paid Search, Social, and Retail Media requires coordinating internal knowledge repositories (SharePoint/M365 briefs and rate cards) with live ad-tech telemetry (BigQuery/Databricks impression and spend logs). [1] (https://www.horizonmedia.com/), [2] (https://adcurrent.ai/lists/horizon-media-and-independents)
Scaling LLM agents across multi-client agency workflows introduces four critical production risks:
1. Unstructured Brief-to-Taxonomy Drift: Client briefs in SharePoint/M365 contain ambiguous goals and inconsistent campaign naming conventions, breaking cross-publisher attribution.
2. Non-Deterministic Budget & Pacing Math: Relying on LLMs to calculate cross-channel budget shifts or pacing variances causes rounding errors and violates client spend caps.
3. Cross-Tenant Data Leakage & Prompt Injection: Malicious text inside an external brief or publisher feed could trick an agent into querying a competing client’s BigQuery dataset or executing unauthorized media buys.
4. Prototype-to-Platform Fragmentation: Bespoke client pilots stall before production without shared scaffolding for platform-enforced identity, session memory, model fallback routing, trajectory evaluations, and GitOps promotion.
Objective: Build ad-guard-pilot, a fail-closed, multi-agent Campaign Operations & Agentic Buying Control Plane on Google Cloud using Google ADK and Vertex AI Agent Engine, enforcing strict separation between LLM reasoning and deterministic policy/financial code.

2. Realistic Multi-Client Demo Scenarios (Synthetic Fixtures)

To demonstrate platform-enforced tenant isolation (entitled_client_ids injected via OAuth/OIDC claims, never from user prompts) and industry-specific business rules, the demo ships with three realistic agency workspaces:
1. Spectrum (client_id: "spectrum" — Telecom / High-Spend CTV & Search):
	• Workflow: Ingests a Q1 Fiber Internet expansion brief from SharePoint, validates regional DMA nomenclature codes, and queries BigQuery telemetry showing CTV under-pacing by 14% while Paid Search CPA spiked 18%.
	• Deterministic Guardrail & HITL: Proposes shifting $15,000 from Search to CTV. Because the shift exceeds the $2,500 auto-approval threshold, the agent suspends execution and routes a cryptographically signed Human-in-the-Loop (HITL) approval card to the Spectrum media trader before calling the A2A buying service.
2. SharkNinja (client_id: "sharkninja" — Consumer Goods / Retail Media & Social):
	• Workflow: Processes a product-launch brief for Ninja Creami across Retail Media (Amazon/Walmart) and TikTok, using Hybrid RAG (Cloud SQL pgvector + lexical search) to ground CPA targets in historical Q4 product launch benchmarks.
	• Model Tiering & Grounding Callback: Uses Gemini 3.8 Flash (gemini-3.8-flash-high) for brief extraction and escalates multi-channel attribution trade-offs to Claude via Vertex AI Model Garden. An after_model_callback verifies every CPA/ROAS figure in the final response traces back to a BigQuery tool payload.
3. Tropical Smoothie Cafe (client_id: "tropical_smoothie" — QSR / Seasonal LTO & Cross-Tenant Isolation Test):
	• Workflow: Evaluates a regional Summer LTO campaign brief with strict brand-safety exclusions and automated $1,200 micro-budget rebalancing (executed autonomously via idempotent A2A calls with bounded retries).
	• Adversarial Prompt-Injection Defense: Includes a golden red-team test where an injected brief payload attempts to exfiltrate Spectrum’s BigQuery spend rates while logged in under a Tropical Smoothie Cafe trader identity—blocked deterministically at the platform identity and MCP tool-scoping layer.
(Disclaimer: All client briefs, budgets, and campaign telemetry figures in ad-guard-pilot are synthetic mock fixtures created solely for architectural demonstration.)

3. Multi-Agent Architecture (Google ADK Patterns)

Built on reusable enterprise agent platform scaffolding, ad-guard-pilot orchestrates specialized agents via Google ADK:
• Root Orchestrator (Gemini 3.8 Pro):
	• Extracts verified user identity and entitled_client_ids strictly from platform auth context.
	• Manages Session State, Artifacts (generated JSON/Markdown media plans), and Long-Term User Memory (planner preferences) with context compaction.
• Brief & Nomenclature Specialist (Sub-Agent — Gemini 3.8 Flash / gemini-3.8-flash-high):
	• Queries SharePoint/Microsoft Graph and Cloud SQL (pgvector) + Vertex AI Search using permission-filtered hybrid retrieval.
	• Maps brief objectives into frozen Pydantic v2 schemas and invokes a Deterministic Nomenclature Validator (pure Python regex/rule engine) to guarantee naming compliance.
• Telemetry & Pacing Analyst (Agent-as-a-Tool — Gemini 3.8 Flash / gemini-3.8-flash-high -> Claude Escalation):
	• Queries partitioned BigQuery campaign delivery tables via read-only MCP tools (query_campaign_pacing, detect_cpa_anomalies) with parameterized SQL and strict row limits.
• Deterministic Guardrail & Grounding Engine (Model Callbacks + Pure Python):
	• after_model_callback: Parses numerical claims (Spend, CPA, ROAS, Impressions) from draft responses and verifies exact lineage against tool outputs; redacts or regenerates unsupported claims.
	• Financial & Policy Sandbox: Enforces pure-Python Decimal math (SUM(channel_budgets) == total_cap, $0.00 drift), brand-safety rules, and confidence-based clarification prompts.
• Agentic Buying Executor (A2A Service + HITL Gate):
	• Dispatches approved budget shifts to an A2A Publisher Activation Service with idempotency keys, bounded retry loops (max_attempts=3), and compensating rollback support.

4. Microservices & Backend Data Pipeline on Google Cloud

• Stateless Microservices (FastAPI + AsyncIO on Cloud Run & Vertex AI Agent Engine):
	• ad-guard-orchestrator: Hosts the Google ADK multi-agent runtime, session/memory store, and model callbacks.
	• mcp-enterprise-gateway: Exposes typed MCP servers for BigQuery, Cloud SQL (pgvector), Vertex AI Search, and Microsoft 365 / SharePoint / Graph with per-tool IAM scoping and actionable error schemas.
	• a2a-buying-service: Executes outbound A2A media-buy tasks, HITL webhook approvals, and idempotency tracking.
• Backend Data & Retrieval Pipeline (GCP):
	• Telemetry Ingestion Pipeline: Cloud Storage (daily publisher delivery drops) -> Cloud Run schema validator -> partitioned BigQuery (campaign_telemetry & immutable_audit_log).
	• Hybrid Knowledge Pipeline: SharePoint/M365 briefs & rate cards -> chunking & Vertex AI Embeddings -> Cloud SQL (PostgreSQL + pgvector) + Vertex AI Search lexical index with metadata ACL filtering.

5. Evaluation, Security & GitOps Delivery

• Two-Tier Evaluation Harness (Pytest + Golden Datasets):
	• Retrieval Evaluation: Measures Recall@K and MRR with tenant ACL filters independently from LLM generation quality.
	• Trajectory & Non-Determinism Regression Suite: Runs N=3 repeated trials per golden case in CI before every prompt or model change, validating tool-call sequence, prompt-injection resistance, format validity, latency P95, and token cost baselines.
• Zero-Trust GCP Security & GitOps:
	• Separate deploy vs. runtime GCP Service Accounts via Workload Identity Federation, Secret Manager credential injection, OpenTelemetry distributed tracing, and Terraform GitOps (plan-on-PR, apply-on-merge across dev, staging, prod with drift detection) plus docs/adr/ Architecture Decision Records and RUNBOOK.md.