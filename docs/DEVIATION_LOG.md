# Architecture & Security Deviation Log (`docs/DEVIATION_LOG.md`)

> **Purpose:** Record any intentional platform workarounds, waived governance controls, compensating controls, expiry dates, and approver sign-offs. Never silently bypass a Tier-1 or Tier-2 invariant.

| Deviation ID | Control / Module | Reason for Deviation | Compensating Control | Approver | Expiry / Review Date | Status |
|---|---|---|---|---|---|---|
| `DEV-000` | *Template Baseline* | *No active deviations at initialization* | *N/A* | *Principal Architect* | *N/A* | `CLOSED` |
| `DEV-001` | `gcp_adk_and_connectors.md` (`Q1=B`) | Offline CI lacks live GCP/M365 credentials for BigQuery, Cloud SQL, Vertex AI Search, and SharePoint. | Protocol-backed `ConnectorAdapter` with deterministic synthetic fixtures (`spectrum`, `sharkninja`, `tropical_smoothie`) in CI; live adapters gated by `ENVIRONMENT` + WIF in staging/prod. | Stakeholder (`CR-000`) | Phase 8 Production Cutover | `ACTIVE` |
