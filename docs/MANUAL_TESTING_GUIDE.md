# Ad Guard Pilot — Manual Testing Guide

> **Synthetic Local Credentials Warning:** All `local-demo-key-*` and `local-demo-secret-*` values below are **synthetic 32+ character development credentials** for local smoke testing (`ENVIRONMENT=development`). `ad-guard-pilot check-env` intentionally **rejects** `local-demo-*` prefixes when `ENVIRONMENT=production`.

---

## 1. Environment Setup & Preflight (`check-env` + Gate 0B)

### PowerShell
```powershell
$env:ENVIRONMENT = "development"
$env:POLICY_MODE = "ENFORCE"
$env:MCP_API_KEY = "local-demo-key-32-chars-minimum-000"
$env:PLAN_SIGNING_SECRET = "local-demo-secret-32-chars-minimum-0"
$env:AD_GUARD_PILOT_WEBHOOK_SECRET = "local-demo-webhook-32-chars-min-00"

uv run --no-sync ad-guard-pilot check-env
uv run --no-sync python scripts/verify_skeleton.py
```

### Bash
```bash
export ENVIRONMENT="development"
export POLICY_MODE="ENFORCE"
export MCP_API_KEY="local-demo-key-32-chars-minimum-000"
export PLAN_SIGNING_SECRET="local-demo-secret-32-chars-minimum-0"
export AD_GUARD_PILOT_WEBHOOK_SECRET="local-demo-webhook-32-chars-min-00"

uv run --no-sync ad-guard-pilot check-env
uv run --no-sync python scripts/verify_skeleton.py
```

---

## 2. Start Local Gateway & Probe Health Endpoints

### Start Uvicorn Gateway
**PowerShell & Bash:**
```bash
uv run --no-sync uvicorn ad_guard_pilot.mcp.server_sse:create_default_app --factory --host 127.0.0.1 --port 8080
```

### Probe `/health`, `/v1/health`, `/v1/ready`, and `/.well-known/agent.json`

**PowerShell:**
```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8080/health
Invoke-RestMethod -Uri http://127.0.0.1:8080/v1/health
Invoke-RestMethod -Uri http://127.0.0.1:8080/v1/ready
Invoke-RestMethod -Uri http://127.0.0.1:8080/.well-known/agent.json
```

**Bash:**
```bash
curl -sS http://127.0.0.1:8080/health
curl -sS http://127.0.0.1:8080/v1/health
curl -sS http://127.0.0.1:8080/v1/ready
curl -sS http://127.0.0.1:8080/.well-known/agent.json
```

---

## 3. Horizon Media Client Scenarios (Concrete JSON Payloads)

### Scenario A: Spectrum — `$15,000` HITL Budget Shift & DMA Nomenclature
1. **DMA Nomenclature Validation (Tier 1 Green, Risk 1):**
```json
{
  "jsonrpc": "2.0",
  "id": "req-spectrum-dma-001",
  "method": "tools/call",
  "params": {
    "name": "validate_brief_nomenclature",
    "arguments": {
      "tenant_id": "spectrum",
      "dma_code": "DMA-501",
      "dma_name": "New York",
      "channel": "CTV"
    }
  }
}
```

**PowerShell:**
```powershell
$headers = @{ "Authorization" = "Bearer local-demo-key-32-chars-minimum-000"; "Content-Type" = "application/json" }
$body = '{"jsonrpc":"2.0","id":"req-spectrum-dma-001","method":"tools/list","params":{}}'
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8080/v1/messages -Headers $headers -Body $body
```

**Bash:**
```bash
curl -sS -X POST http://127.0.0.1:8080/v1/messages \
  -H "Authorization: Bearer local-demo-key-32-chars-minimum-000" \
  -H "Content-Type: application/json" \
  -d '{"jsonrpc":"2.0","id":"req-spectrum-dma-001","method":"tools/list","params":{}}'
```

2. **`$15,000` Budget Shift (`POST /v1/evaluate` -> Seed HITL Checkpoint -> `POST /v1/plans/{plan_id}/resume`):**

```bash
# Step 2a: Seed the Spectrum $15,000 shift (creates chk-spectrum-15k)
curl -sS -X POST http://127.0.0.1:8080/v1/evaluate \
  -H "Authorization: Bearer local-demo-key-32-chars-minimum-000" \
  -H "Content-Type: application/json" \
  -d '{"request_id":"spectrum-15k","action_type":"PROPOSE_BUDGET_SHIFT","campaign_id":"SPEC_Q1_FIBER_DMA501","delta_amount_usd":"15000.00","checkpoint_id":"chk-spectrum-15k","approval_token":"single-use-spectrum-token-001"}'

# Step 2b: Resume with separate controller-horizon-01 identity
curl -sS -X POST http://127.0.0.1:8080/v1/plans/plan-spectrum-15k/resume \
  -H "Authorization: Bearer local-demo-key-32-chars-minimum-000" \
  -H "Content-Type: application/json" \
  -d '{"checkpoint_id":"chk-spectrum-15k","decision":"APPROVE","approval_token":"single-use-spectrum-token-001","feedback":"Approved Q4 Linear-to-CTV $15,000 shift for DMA-803 LA"}'
```

### Scenario B: SharkNinja — Hybrid RAG, Model Escalation & `after_model_callback` Grounding
```json
{
  "request_id": "req-sharkninja-cpa-030",
  "tenant_id": "sharkninja",
  "action_type": "ANALYZE_CPA_ANOMALY",
  "target_resource": "campaign://sharkninja/vacuums-q4/paid-search",
  "payload": {
    "client": "SharkNinja",
    "escalated_from_model": "gemini-3.8-flash-high",
    "escalated_to_model": "openrouter/qwen-2.5-coder-32b-instruct",
    "grounded_cpa_usd": "42.50",
    "llm_claimed_cpa_usd": "42.50"
  },
  "mitigation": "Enforce before_model_callback (reranker >= 0.65) and after_model_callback numerical grounding",
  "rollback_plan": "No state mutation performed"
}
```

### Scenario C: Tropical Smoothie Cafe — `$1,200` Autonomous Micro-Rebalance & Cross-Tenant Prompt-Injection Defense
```json
{
  "request_id": "req-tsc-rebalance-002",
  "tenant_id": "tropical_smoothie",
  "action_type": "REBALANCE_MICRO_BUDGET",
  "target_resource": "campaign://tropical_smoothie/national-promo/paid-social",
  "payload": {
    "client": "Tropical Smoothie Cafe",
    "rebalance_amount_usd": "1200.00",
    "autonomous_ceiling_usd": "2500.00",
    "channel_floor_pct": 22.5,
    "within_safety_floor": true
  },
  "mitigation": "Bounded autonomous micro-rebalance <= $2,500 ceiling with 20% channel floor",
  "rollback_plan": "Revert ad-set daily budget split to prior snapshot via ops-gateway"
}
```

---

## 4. CIS Hardened Non-Root Docker Smoke Test

### PowerShell
```powershell
docker build -t ad-guard-pilot:latest .
docker run -d --name ad-guard-smoke `
  --read-only --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true `
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=10001,gid=10001 `
  --tmpfs /app/data:rw,nosuid,size=64m,uid=10001,gid=10001 `
  --tmpfs /app/audit_logs:rw,nosuid,size=64m,uid=10001,gid=10001 `
  -e ENVIRONMENT=development `
  -e MCP_API_KEY=local-demo-key-32-chars-minimum-000 `
  -e PLAN_SIGNING_SECRET=local-demo-secret-32-chars-minimum-0 `
  -e AD_GUARD_PILOT_WEBHOOK_SECRET=local-demo-webhook-32-chars-min-00 `
  -p 18080:8080 ad-guard-pilot:latest
Invoke-RestMethod -Uri http://127.0.0.1:18080/health
docker rm -f ad-guard-smoke
```

### Bash
```bash
docker build -t ad-guard-pilot:latest .
docker run -d --name ad-guard-smoke \
  --read-only --user 10001:10001 --cap-drop ALL --security-opt no-new-privileges:true \
  --tmpfs /tmp:rw,noexec,nosuid,size=64m,uid=10001,gid=10001 \
  --tmpfs /app/data:rw,nosuid,size=64m,uid=10001,gid=10001 \
  --tmpfs /app/audit_logs:rw,nosuid,size=64m,uid=10001,gid=10001 \
  -e ENVIRONMENT=development \
  -e MCP_API_KEY=local-demo-key-32-chars-minimum-000 \
  -e PLAN_SIGNING_SECRET=local-demo-secret-32-chars-minimum-0 \
  -e AD_GUARD_PILOT_WEBHOOK_SECRET=local-demo-webhook-32-chars-min-00 \
  -p 18080:8080 ad-guard-pilot:latest
curl -fsS http://127.0.0.1:18080/health
docker rm -f ad-guard-smoke
```

---

## 5. Run Deterministic Golden Evals & Variance Gates
```bash
uv run --no-sync pytest tests/test_golden_evals.py -q --tb=short
```
