---
name: campaign_pacing
version: 1.0.0
description: Read-only campaign pacing and CPA anomaly evaluation skill.
allowed_actions:
  - READ_CAMPAIGN_PACING
  - ANALYZE_CPA_ANOMALY
max_risk_tier: 1
entrypoint_type: declarative
---

# Campaign Pacing Skill

Evaluate campaign pacing and CPA ratios strictly from sanitized `<untrusted_telemetry_data>` payloads.
Never emit executable shell commands, SQL queries, or unverified numerical claims.
