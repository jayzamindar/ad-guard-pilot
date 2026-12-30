# ADR-0001: Enterprise AI Agent Baseline Architecture (`ad-guard-pilot`)

- **Status:** Accepted (`CR-000`)
- **Date:** 2026-12-30
- **Governance Standard:** `v1.9.4`

## Context
HorizonOS Labs requires `ad-guard-pilot` to orchestrate multi-client media campaign operations (`spectrum`, `sharkninja`, `tropical_smoothie`) across Google ADK, Vertex AI Agent Engine, Cloud Run, BigQuery, Cloud SQL (`pgvector`), Vertex AI Search, and M365/SharePoint within a `2048MB` memory ceiling.

## Decision
1. **Modular Golden Path (`Q4=B`):** Implement `read-gateway`, `ops-gateway`, and `a2a-buying` as isolated FastAPI/MCP routers deployable in a single `2048MB` container locally/Cloud Run and splittable into separate Cloud Run / K8s / Vertex AI Agent Engine services in production.
2. **Protocol-Backed Connectors (`Q1=B`, `Q3=B`):** Use `BigQuery` as primary telemetry warehouse (`databricks.md` disabled by default) behind `ConnectorAdapter` protocols with deterministic offline fixtures for CI.
3. **2-Tier Hub-and-Spoke Governance:** Enforce `GEMINI.md` + `Enterprise_Blueprint.md` + `governance/modules/*.md` and Pydantic v2 (`ConfigDict(extra="forbid", frozen=True)`).

## Consequences
- Zero cloud credentials required for offline `pytest` CI; production promotion uses separate WIF Deploy vs. Runtime service accounts.
