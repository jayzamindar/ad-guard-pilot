# Ephemeral Ledger Architecture Guide (`ad-guard-pilot`)

> **Phase 8.3 Deliverable** | Aligned with [`governance/modules/mcp_and_concurrency.md`](../governance/modules/mcp_and_concurrency.md), [`governance/modules/tenancy_and_ledger.md`](../governance/modules/tenancy_and_ledger.md), and [`governance/modules/packaging_and_release.md`](../governance/modules/packaging_and_release.md).

## 1. The Ephemeral Container Challenge
Serverless platforms (AWS ECS Fargate, Azure Container Apps, GCP Cloud Run) and Kubernetes `emptyDir` volumes provide **ephemeral local storage** that is destroyed on container replacement, scale-to-zero, or node preemption. Because `ad-guard-pilot` maintains:
- `data/ad_ledger.db` (SQLite WAL mode: `decision_ledger`, `hitl_checkpoints`, `api_principals`, `semantic_cache`, `PRAGMA user_version`)
- `audit_logs/` (JSONL structured audit trail)

deployments must choose the appropriate persistence topology for their replica count.

## 2. Supported Persistence Topologies

### Topology A — Single-Writer SQLite WAL + Persistent Volume (`Recreate`)
- **Use Case:** Single-replica production (`docker-compose.prod.yml`, `deploy/k8s-deployment.yaml`).
- **Invariants:**
  - `strategy: type: Recreate` (never `RollingUpdate` with `maxSurge > 0`) so two writers never contend on the same SQLite WAL file.
  - Persistent volume mounted at `/app/data` (`ad_guard_data` in Compose; PVC in K8s).
  - On `SIGTERM`, bounded `SSE_DRAIN_TIMEOUT_SEC=15` (`<= stop_grace_period - 10s`) cancels stalled streams and runs `PRAGMA wal_checkpoint(TRUNCATE);` before exit.
  - Per-write `filelock.FileLock` + `BEGIN IMMEDIATE`, with lock-free MVCC reads via `asyncio.to_thread()`.

### Topology B — Ephemeral Serverless Container + Externalized Ledger / Snapshot Sync
- **Use Case:** Stateless serverless containers (`aws-ecs-task-definition.json`, `azure-container-app.yaml`, `gcp-cloud-run.yaml`, `minScale=1, maxScale=1`).
- **Invariants:**
  - Local `/app/data` and `/app/audit_logs` operate as bounded ephemeral scratch (`tmpfs` / `emptyDir` owned by `10001:10001`) for low-latency local WAL caching.
  - Durable audit continuity is preserved by:
    1. Streaming immutable `decision_ledger` entries (`entry_hash` SHA-256 chain from `"0"*64` genesis + `hmac_key_id`) to an external append-only sink (Cloud SQL Postgres / Litestream-backed object store / OTLP + S3/GCS WORM bucket).
    2. Never allowing `update` or `delete` on `decision_ledger` (enforced by SQLite `BEFORE UPDATE` / `BEFORE DELETE` abort triggers).

## 3. Pre-Upgrade & Rollback Ledger Verification
1. Execute `PRAGMA wal_checkpoint(TRUNCATE);` and snapshot `data/ad_ledger.db` before promoting a new `@sha256:` image digest.
2. Maintain `N` and `N-1` expand-and-contract `PRAGMA user_version` schema compatibility so 1-click rollback (`--rollback --tag v1.0.0`) never fails on schema drift.
3. Verify `verify_ledger_chain()` and HTTP `200` on `/v1/health` and `/v1/ready` immediately after cutover or rollback.
