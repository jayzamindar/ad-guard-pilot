# Serverless Container Blueprint (`ad-guard-pilot`)

> **Phase 8.2 Deliverable** | Aligned with [`governance/modules/packaging_and_release.md`](../governance/modules/packaging_and_release.md) and [`governance/modules/terraform_gitops.md`](../governance/modules/terraform_gitops.md).

## 1. Target Serverless Runtimes & Manifests
| Cloud Target | Manifest | Memory Ceiling | Non-Root UID/GID | Secret Injection |
|---|---|---|---|---|
| **AWS ECS Fargate** | [`deploy/aws-ecs-task-definition.json`](../deploy/aws-ecs-task-definition.json) | `2048` MB | `10001:10001` | AWS Secrets Manager (`secrets[].valueFrom`) |
| **Azure Container Apps** | [`deploy/azure-container-app.yaml`](../deploy/azure-container-app.yaml) | `2Gi` (`2048Mi`) | `10001:10001` | Azure Key Vault (`identity: system`) |
| **GCP Cloud Run (Gen2)** | [`deploy/gcp-cloud-run.yaml`](../deploy/gcp-cloud-run.yaml) | `2048Mi` | `10001:10001` | GCP Secret Manager (`secretKeyRef`) |
| **Vertex AI Agent Engine** | [`deploy/vertex-agent-engine.yaml`](../deploy/vertex-agent-engine.yaml) | `2048` MB | Managed Runtime SA | `sa-runtime-prod@PROJECT_ID.iam.gserviceaccount.com` |
| **Kubernetes (Single-Writer)** | [`deploy/k8s-deployment.yaml`](../deploy/k8s-deployment.yaml) | `2048Mi` | `10001:10001` | Kubernetes `secretKeyRef` |

## 2. Container Security & Graceful Drain Contract
1. **Immutable Base & Runtime Images:** Every `FROM` in `Dockerfile` and every cloud manifest references an immutable `@sha256:` manifest digest.
2. **CIS Non-Root Read-Only Filesystem:** Containers run as `10001:10001` with `readOnlyRootFilesystem: true` (or `read_only: true`), `cap_drop: ["ALL"]`, and `no-new-privileges`. Writable scratch paths (`/tmp`, `/app/data`, `/app/audit_logs`) are mounted as ephemeral `emptyDir` or `--tmpfs` with `uid=10001,gid=10001`.
3. **Preflight Gate (`ad-guard-pilot check-env`):** Every container entrypoint executes `ad-guard-pilot check-env` prior to binding port `8080`, failing closed if `MCP_API_KEY`, `PLAN_SIGNING_SECRET`, or `AD_GUARD_PILOT_WEBHOOK_SECRET` are missing, synthetic, or `< 32` characters in `ENVIRONMENT=production`.
4. **Bounded SSE Drain:** `stop_grace_period: 30s` / `terminationGracePeriodSeconds: 30` paired with `SSE_DRAIN_TIMEOUT_SEC=15` ensures active SSE streams drain cleanly and `PRAGMA wal_checkpoint(TRUNCATE);` completes before `SIGKILL`.

## 3. WIF OIDC & Service Account Isolation
- **CI/CD Deploy SA (`sa-deploy-<env>`):** Authenticates via keyless OIDC Workload Identity Federation (`google-github-actions/auth`, `aws-actions/configure-aws-credentials`, `azure/login`). Zero runtime data-plane access.
- **Runtime SA (`sa-runtime-<env>`):** Bound to the running container with strictly least-privilege secret-accessor and AI inference roles. Zero IAM or Terraform state write permissions.
