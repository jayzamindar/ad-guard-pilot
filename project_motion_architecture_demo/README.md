# Ad Guard Pilot (`ad-guard-pilot` `v1.0.3`) — Interactive Architecture Motion Studio

> **Zero-Build, 100% Offline Architecture Visualizer**
> Includes **View 1 (`Ad Guard Pilot v1.0.3` — 4-Act Guardrail Flight Simulator)** and **View 2 (`Enterprise AI Agent Blueprint v1.9.4` — 2-Tier Blueprint-to-Production Factory)** inside a single zero-scroll `100vh` HTML5/SVG studio (`external_cdn_refs: 0`).

---

## 1. 1-Command Quick Launch (Zero Server, Zero Build, 100% Offline)

- **Windows (PowerShell):**
  ```powershell
  Start-Process project_motion_architecture_demo/architecture_motion_studio.html
  ```
- **macOS:**
  ```bash
  open project_motion_architecture_demo/architecture_motion_studio.html
  ```
- **Linux:**
  ```bash
  xdg-open project_motion_architecture_demo/architecture_motion_studio.html
  ```

> **Tip:** Press **`F11`** in Chrome or Edge for zero-scroll `100vh` full-screen mode (`1920x1080` recommended). GitHub renders `.html` files as raw source code, so always launch [`architecture_motion_studio.html`](./architecture_motion_studio.html) locally.

---

## 2. View 1 & View 2 Overview

| View | Target | What It Demonstrates |
|---|---|---|
| **View 1** | **4-Act Guardrail Flight Simulator (`#view1-domain-config`)** | Driven by `<script id="view1-domain-config" type="application/json">` (proof chips, 11 node titles/subtitles/`NODE_INFO`, PII masking examples, Act 1–4 flows, and `Deterministic Verification Sandbox`). Includes the **Horizon Media Client Scenarios Strip** (`Spectrum`, `SharkNinja`, `Tropical Smoothie`, plus `Simulate Cross-Tenant Prompt Injection (403)`), the **5-Tier Traffic-Light Risk Pill Strip** covering all **7 allowlisted `ActionType`s** (`READ_CAMPAIGN_PACING`, `VALIDATE_BRIEF_NOMENCLATURE`, `ANALYZE_CPA_ANOMALY`, `REBALANCE_MICRO_BUDGET`, `PROPOSE_BUDGET_SHIFT`, `EXECUTE_MEDIA_BUY`, `QUARANTINE_CAMPAIGN_ACTION`) and **5 `RiskTier`s** (`GREEN=1`, `YELLOW=2`, `RED=3`, `CRITICAL=4`, `QUARANTINE=5`), the **Interactive Fleet Kill-Switch (`ACTIVE ↔ QUARANTINED`)** wired to `config/agent_registry.yaml` (`build_quarantine_plan` + Cedar `forbid-wins`), Split MCP Gateways, and canonical JSON HMAC-SHA256 `decision_ledger` receipts. |
| **View 2** | **2-Tier Blueprint-to-Production Factory (`Tabs A–D`)** | 5-Stage Blueprint Assembly Pipeline (`1160x165` SVG + `🔁 Auto-Loop`), **12 Tier-2 Modules & 3 Domain Packs** (`Tab A`), **6 Architectures & 6 Industries** (`Tab B`), **Anti-Laziness & Token Guardrails** (`Tab C`), and **Tab D · Golden Path & Build Lifecycle**. |

> **Simultaneous Atomic Doc, Diagram & Motion Studio Sync Guardrail:** Every phase build, feature addition, or retrofit must update code, all affected `.md` files (`README.md`, `PROJECT_MAP.md`, `AUDIT_REMEDIATION_LOG.md`, `BUILD_PROMPT.md`), all Mermaid diagrams/flows in `README.md`, and `#view1-domain-config` in [`architecture_motion_studio.html`](./architecture_motion_studio.html) simultaneously in the same phase/commit (never deferred), while keeping View 2 (`#view-2` / `tab-a`–`tab-d`) intact.
>
> **XSS & Script-Block Escaping Rule (`#view1-domain-config`):** All dynamic strings from `#view1-domain-config` or `V2_ITEMS` interpolated into `innerHTML` (`brandTitle`, `proofStrip`, `nodeDetailText`, `v2CardPitch`) must pass through `escapeHtml(...)` so literal `<...>` tags (such as `</untrusted_telemetry_data>`) are never stripped or parsed as HTML. Additionally, any literal `</script>` sequence inside the `#view1-domain-config` JSON block must be escaped as `<\/script>` so the HTML parser never prematurely closes the `<script type="application/json">` tag.

---

## 3. View 2 · Tab D: Golden Path & Build Lifecycle

Click **Tab D · Golden Path & Build Lifecycle** inside View 2 of [`architecture_motion_studio.html`](./architecture_motion_studio.html) to walk through:
1. **6-Role Gold-Standard Assembly Line (Git Worktree Isolated):** Interactive SVG + role cards for `1. Memory` (`GEMINI.md` / `PROJECT_MAP.md`), `2. Orchestrator` (`CR-000` / `Enterprise_Blueprint.md`), `3. Worker` (`git worktree add ../ad-guard-pilot-*`), `4. Verifier` (`ruff` / `mypy` / `pytest >=90%`), `5. Evals & Judge` (`evals/golden_cases.json`), and `6. Human Gate` (`AUDIT ONLY` / `SHADOW_MODE`).
2. **Enterprise Delivery Gates Stepper (`Phase -1` → `Gate 5` → `Cutover`):** Fail-closed progression through `Phase -1` (`Business_Brief_Questions.md`), `Gate 0A` (`evals/golden_cases.json`), `Gate 0B` (`scripts/verify_skeleton.py`), `Phase 1..4` (`src/ad_guard_pilot/`), `Gate 5` (`SHADOW_MODE=true`), and `Cutover` (`POLICY_MODE=ENFORCE`).
3. **Before vs. After Engineering Comparison Matrix:** Contrasts ad-hoc vibe coding (`QUARANTINE`) against the governed assembly line (`ENFORCE`) across Context & Memory, Scope & Handoff, Parallel Isolation, Verification & Math, and Release & Rollback.
4. **Interactive Shadow-to-Production & FinOps Simulator:** Click **Scenario A — Routine Execution** (`GREEN #1b5e20`, `97%` confidence, `$0.004`, auto-promote), **Scenario B — Edge-Case Ambiguity** (`YELLOW #b26a00`, `81%` confidence, `$0.018`, hold in `SHADOW_MODE` / HITL), or **Scenario C — Prompt Injection / Runaway Loop** (`RED #c62828 / QUARANTINE #4a0007`, `max_session_token_budget` `500,000` breach / forbidden tool call, fail-closed circuit breaker + LIFO Saga rollback) synced with `src/ad_guard_pilot/config.py` FinOps defaults.
5. **Terraform GitOps Promotion & `@sha256:` Rollback (`dev` → `staging` → `prod`):** Interactive 5-stage pipeline (`PR: terraform plan`, `apply (dev)`, `promote (staging)` with `SHADOW_MODE=true`, `promote (prod)` with `POLICY_MODE=ENFORCE`, and daily `06:00 UTC` Drift Detection + 1-click `@sha256:` / `--tag v1.0.3` rollback) illustrating keyless GCP WIF OIDC separation between `sa-deploy-<env>` and `sa-runtime-<env>`.
