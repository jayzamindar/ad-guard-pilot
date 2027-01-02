# Cloud Deployment Guide (`ad-guard-pilot`)

> **Target Profile:** Standard Enterprise Cloud (`AWS ECS` / `Azure Container Apps` / `GCP Cloud Run` / `Kubernetes`) | **Runtime:** `python:3.13-slim` (`@sha256:` pinned), CIS non-root `10001:10001`, `--read-only`, `2048MB` RAM ceiling, SQLite WAL + `filelock`.

---

## 1. Security & Packaging Baseline

Every `ad-guard-pilot` container image and deployment manifest enforces the following invariants (validated by `tests/test_deploy_manifests.py`):

- **Immutable Digest Pinning:** `Dockerfile` pins `FROM python:3.13-slim@sha256:...` and all GitHub Actions in `.github/workflows/ci.yml` and `.github/workflows/release-container.yml` are pinned to 40-character commit SHAs.
- **CIS Non-Root & Read-Only Filesystem:** Containers run as `10001:10001` with `read_only: true`, `cap_drop: ["ALL"]`, `no-new-privileges:true`, and explicit `uid=10001,gid=10001` on all `--tmpfs` / `emptyDir` mounts (`/tmp`, `/app/data`, `/app/audit_logs`).
- **Resource & Payload Ceilings:** Hard `2048MB` memory ceiling (`1750MB` RSS watchdog drop to deterministic heuristics), `10MB` (`10485760` bytes) streaming request cap (HTTP `413`), and `stop_grace_period: 30s` with bounded `SSE_DRAIN_TIMEOUT_SEC=15` so `PRAGMA wal_checkpoint(TRUNCATE);` completes before `SIGKILL`.

---

## 2. IAM, Workload Identity Federation (OIDC) & Terraform GitOps

`infra/main.tf` and `.github/workflows/terraform-{plan,apply,drift}.yml` enforce strict separation between CI/CD deployment identities and runtime container identities (zero long-lived static cloud keys):

| Cloud / Target | CI/CD Deploy Identity (OIDC / WIF) | Runtime Least-Privilege Identity |
|---|---|---|
| **AWS (`aws-ecr` / ECS)** | `aws-actions/configure-aws-credentials` assuming `vars.AWS_DEPLOY_ROLE_ARN` in `vars.AWS_REGION` | ECS Task Role (`deploy/aws-ecs-task-definition.json`) scoped to Secrets Manager + CloudWatch Logs |
| **Azure (`azure-acr` / ACA)** | `azure/login` via `vars.AZURE_CLIENT_ID`, `vars.AZURE_TENANT_ID`, `vars.AZURE_SUBSCRIPTION_ID` | Managed Identity (`deploy/azure-container-app.yaml`) scoped to Key Vault secret references |
| **GCP (`gcp-artifact-registry` / Cloud Run)** | `google-github-actions/auth` via `vars.GCP_WIF_PROVIDER` & `vars.GCP_WIF_SERVICE_ACCOUNT` (or `vars.GCP_DEPLOY_SA_EMAIL`) (`sa-deploy-<env>`) | `sa-runtime-<env>` (`deploy/gcp-cloud-run.yaml`, `deploy/vertex-agent-engine.yaml`) with zero deploy permissions |
| **Kubernetes** | OIDC-authenticated registry pull + `deploy/k8s-deployment.yaml` (`strategy: type: Recreate`) | `runAsUser: 10001`, `runAsGroup: 10001`, `ExternalSecrets` / K8s `Secret` injection |

### Required GitHub Repository / Environment Variables (Terraform GitOps)
Configure these non-secret GitHub Variables for live GCP Terraform runs (when `GCP_WIF_PROVIDER` is unset, CI automatically runs offline `fmt`/`init -backend=false`/`validate` only):
- `GCP_WIF_PROVIDER`: Full Workload Identity Pool Provider resource name (`projects/<num>/locations/global/workloadIdentityPools/github-actions-<env>/providers/github-oidc`).
- `GCP_WIF_SERVICE_ACCOUNT` *(or `GCP_DEPLOY_SA_EMAIL`)*: `sa-deploy-<env>@<project>.iam.gserviceaccount.com` (CI/CD Deploy SA bound via OIDC WIF; holds `roles/run.admin`, `roles/aiplatform.admin`, `roles/artifactregistry.writer`, `roles/iam.serviceAccountUser` on `sa-runtime-<env>`, and zero runtime data-plane access).
- `GCP_PROJECT_ID`: Target GCP Project ID (`TF_VAR_project_id`).
- `CONTAINER_IMAGE`: Default immutable `@sha256:` image reference (`TF_VAR_container_image`).
- *(Automatic)* `github.repository` is injected as `TF_VAR_github_repository` to lock the OIDC `attribute_condition`.
- **Duty Separation:** `sa-deploy-<env>` provisions infrastructure and impersonates `sa-runtime-<env>` only at deploy time, whereas `sa-runtime-<env>` is attached to Cloud Run (`service_account = google_service_account.runtime_sa.email`) with strictly least-privilege runtime roles (`roles/aiplatform.user`, `roles/cloudsql.client`, `roles/secretmanager.secretAccessor`, `roles/bigquery.dataViewer`).

---

## 3. 3-Tier Zero-Trust Secret Boundary & `check-env` Preflight

Secrets and database connection strings are **never** hardcoded in images, manifests, or AI model context/prompts (`.dockerignore`, `.claudeignore`, `.cursorignore` block `.env*`, `*.pem`, `*.key`, `data/`, `*.db*`, `audit_logs/`):

1. **Tier 1 — Local Development:** Untracked `.env` (`chmod 600` on POSIX) copied from `.env.example`.
2. **Tier 2 — CI/CD:** Encrypted GitHub Environment Secrets + keyless OIDC federation (zero `${{ secrets.* }}` inside GitHub Actions `if:` expressions).
3. **Tier 3 — Production:** AWS Secrets Manager / SSM, Azure Key Vault, GCP Secret Manager, or Kubernetes External Secrets injected at boot.

### Mandatory Entrypoint Preflight (`ad-guard-pilot check-env`)
Before binding port `8080`, the container runs `ad-guard-pilot check-env` to fail closed if:
- `MCP_API_KEY`, `PLAN_SIGNING_SECRET`, or `AD_GUARD_PILOT_WEBHOOK_SECRET` are missing, `< 32` chars, or contain synthetic placeholders (`local-demo-`, `changeme`, `placeholder`) in `ENVIRONMENT=production`.
- `PLAN_SIGNING_SECRET_PREVIOUS == PLAN_SIGNING_SECRET` (forbidden; rotation window must be `>= 300s` and `<= PLAN_SIGNING_ROTATION_MAX_AGE_HOURS=24`).
- `PRAGMA user_version` in `data/ad_ledger.db` is ahead of the binary's supported schema version.

---

## 4. SBOM & Keyless Sigstore `cosign` OIDC Provenance

Every release build in `.github/workflows/release-container.yml` (`timeout-minutes: 15`, `cleanup: false` on `docker/setup-buildx-action` for ephemeral runners):
1. Generates an SPDX SBOM (`sbom.spdx.json`) from the pushed `@sha256:` OCI manifest using `anchore/sbom-action`.
2. Attests the SBOM using keyless Sigstore OIDC (`cosign attest --yes --type spdxjson --predicate sbom.spdx.json "${IMAGE_REF}"`).
3. Verifies provenance with both `--certificate-oidc-issuer https://token.actions.githubusercontent.com` and `--certificate-identity-regexp` pinned to `.github/workflows/release-container.yml`, and publishes a verification table to `$GITHUB_STEP_SUMMARY`.

---

## 5. GitHub UI Deployment, Live Upgrade & 1-Click Rollback Runbook

### Part 1 — Browser Deployment (`Actions -> Multi-Cloud OCI Container Build & GitHub Release -> Run workflow`)
1. Open the repository on GitHub and click the **Actions** tab.
2. In the left sidebar, select **Multi-Cloud OCI Container Build & GitHub Release** (`.github/workflows/release-container.yml`).
3. Click **Run workflow**:
   - **Use workflow from:** `Branch: main`
   - **`action`:** `deploy`
   - **`rollback_tag`:** *(leave blank)*
   - **`target_cloud`:** Choose `ghcr-universal`, `aws-ecr`, `azure-acr`, or `gcp-artifact-registry`.
4. Click **Run workflow** and open the active run.
5. Verify the **Build, Smoke Probe, SBOM & Cosign Attest** job logs show:
   - `Smoke probe passed: /v1/health returned HTTP 200` (running non-root `10001:10001`, `--read-only`, `--tmpfs ...uid=10001,gid=10001`).
   - `sbom.spdx.json` generation and `cosign verify-attestation` passing with `https://token.actions.githubusercontent.com`.
   - OCI image pushed to the target registry with its immutable `@sha256:` digest.

### Part 2 — Live Production Upgrade (`v1.0.2` -> `v1.0.3`)
1. **Verify Green CI:** Confirm `.github/workflows/ci.yml` is green on `main` (`ruff`, `mypy`, `pytest --cov-fail-under=90`, `uv lock --check`, `pip-audit`).
2. **Publish Release Tag `v1.0.3`:**
   - **GitHub UI:** Go to **Releases** -> **Draft a new release** -> **Choose a tag** -> type `v1.0.3` (**Create new tag: `v1.0.3` on publish**) -> **Publish release**.
   - **CLI Equivalent:** `git tag -a v1.0.3 -m "Release v1.0.3" && git push origin v1.0.3`.
3. **Pre-Upgrade Backup & WAL Checkpoint:**
   ```bash
   sqlite3 data/ad_ledger.db "PRAGMA wal_checkpoint(TRUNCATE);"
   cp data/ad_ledger.db "backups/ad_ledger-pre-v1.0.3-$(date -u +%Y%m%dT%H%M%SZ).db"
   ```
4. **Preflight & Expand-and-Contract Check:** Run `ad-guard-pilot check-env` against the target environment's injected secret store to verify `PLAN_SIGNING_SECRET` / `PLAN_SIGNING_SECRET_PREVIOUS` and `PRAGMA user_version` (`N` and `N-1` compatibility).
5. **Immutable `@sha256:` Promotion & Graceful Drain:**
   - For single-writer SQLite WAL (`deploy/k8s-deployment.yaml` `Recreate` or `docker-compose.prod.yml`), send `SIGTERM` so `SSE_DRAIN_TIMEOUT_SEC=15` (`<= stop_grace_period - 10s`) drains active `/v1/` SSE streams and flushes WAL before starting the new `@sha256:` container.
   - Or run `bash deploy/ad-guard-pilot-deploy.sh --deploy --tag v1.0.3 --target-cloud ghcr-universal`.
6. **Post-Cutover Verification:** Confirm HTTP `200` on `/v1/health` and `/v1/ready`, and verify `decision_ledger` integrity via `LedgerStore.verify_ledger_chain()` (see [docs/DAY1_OPERATIONS_RUNBOOK.md](DAY1_OPERATIONS_RUNBOOK.md)).

### Part 3 — 1-Click Rollback (`action: rollback` + `rollback_tag`)
1. **GitHub UI 1-Click Rollback:**
   - Open **Actions** -> **Multi-Cloud OCI Container Build & GitHub Release** -> **Run workflow**.
   - Keep **Use workflow from:** `Branch: main`.
   - Set **`action`:** `rollback`.
   - Set **`rollback_tag`:** `v1.0.1`.
   - Select **`target_cloud`** (`ghcr-universal`, `aws-ecr`, `azure-acr`, or `gcp-artifact-registry`) and click **Run workflow**.
2. **CLI Equivalent:**
   ```bash
   bash deploy/ad-guard-pilot-deploy.sh --rollback --tag v1.0.1 --target-cloud ghcr-universal
   ```
3. **What the Rollback Automation Enforces:**
   - Validates `rollback_tag` against strict semver `^v[0-9]+\.[0-9]+\.[0-9]+(-[a-zA-Z0-9.]+)?$`.
   - Resolves the immutable `@sha256:` manifest digest via `docker buildx imagetools inspect`.
   - Verifies keyless Sigstore `cosign` OIDC provenance (`--certificate-oidc-issuer https://token.actions.githubusercontent.com` + `--certificate-identity-regexp`).
   - Re-tags `:latest` to the verified `@sha256:` digest without rebuilding broken code and asserts HTTP `200` on `/v1/health` inside a `--read-only --user 10001:10001` container.

### Part 4 — Terraform GitOps `@sha256:` Digest Promotion & Rollback (`dev` -> `staging` -> `prod`)
Alongside `.github/workflows/release-container.yml` (which builds, attests, and tags OCI images), use `.github/workflows/terraform-apply.yml` to roll out or roll back an immutable `@sha256:` digest on Cloud Run across environments:
1. Open **Actions** -> **Terraform Apply (Merge & Promote)** -> **Run workflow** (`Branch: main`).
2. Set **`container_image`** to the target immutable `@sha256:` digest (e.g., `us-central1-docker.pkg.dev/<project>/ad-guard-pilot/ad-guard-pilot@sha256:<digest>`). When omitted, Terraform defaults to `vars.CONTAINER_IMAGE`.
3. Click **Run workflow** — `apply-dev` applies first, then `apply-staging` and `apply-prod` promote sequentially through GitHub Environment approval gates using `sa-deploy-<env>` via OIDC WIF while Cloud Run continues executing under `sa-runtime-<env>`.
