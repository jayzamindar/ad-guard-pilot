# Tier-2 Module: Terraform GitOps Lifecycle & Service Account Isolation (`terraform_gitops.md`)

> **Loaded on Demand For:** Phases `8.1`, `8.5`, `10.1`, and `11` (`v1.9.4` — keeps [`GEMINI.md`](../../GEMINI.md) `<= 240` and [`Enterprise_Blueprint.md`](../../Enterprise_Blueprint.md) `<= 260` lines).

## 1. Separate CI/CD Deploy vs. Runtime Service Accounts (Workload Identity Federation)
1. **Strict Privilege Separation:** Never share a single service account between CI/CD deployment and application runtime:
   - **CI/CD Deploy Service Account (`sa-deploy-<env>`):** Authenticated exclusively via keyless **Workload Identity Federation (OIDC)** (`google-github-actions/auth`, AWS OIDC, or Azure OIDC). Holds IaC/deploy permissions (`roles/run.admin`, `roles/aiplatform.admin`, `roles/iam.serviceAccountUser`, `roles/artifactregistry.writer`) and **zero** runtime data-plane access to customer PII/ledgers.
   - **Runtime Service Account (`sa-runtime-<env>`):** Bound to the running Cloud Run / GKE / Vertex AI Agent Engine workload. Holds strictly least-privilege runtime roles (`roles/secretmanager.secretAccessor`, `roles/aiplatform.user`, `roles/cloudsql.client`, `roles/bigquery.dataViewer` on allowlisted datasets) and **zero** IAM, Terraform state, or infrastructure write permissions.
2. **Zero Static Keys:** Long-lived JSON service-account keys (`*service-account*.json`) are strictly forbidden in Git, CI secrets, and container images.

## 2. Terraform / OpenTofu GitOps Lifecycle
1. **`plan`-on-PR (`.github/workflows/terraform-plan.yml`):** Every pull request touching `infra/` or `deploy/` **MUST** run `terraform fmt -check`, `terraform validate`, and (when `vars.GCP_WIF_PROVIDER` is set) `terraform plan -no-color` using OIDC WIF (`GCP_WIF_PROVIDER`, `GCP_WIF_SERVICE_ACCOUNT`, `GCP_PROJECT_ID`, `CONTAINER_IMAGE` -> `TF_VAR_*`).
2. **`apply`-on-Merge & `workflow_dispatch` Promotion/Rollback (`.github/workflows/terraform-apply.yml`):** Merges to `main` (or manual `workflow_dispatch` runs with an optional `container_image` `@sha256:` digest override) execute `terraform apply -auto-approve -input=false` against `dev`, then promote sequentially through `staging` and `prod` via GitHub Environments with required manual reviewer approvals.
3. **Scheduled Drift Detection (`.github/workflows/terraform-drift.yml`):** Run `terraform plan -detailed-exitcode` on a daily cron schedule (`0 6 * * *`); exit code `2` (drift detected) **MUST** fail the check and alert SRE/Security without auto-applying unreviewed changes.
4. **Remote State & Locking:** Store Terraform state in encrypted, versioned remote object storage (e.g., GCS bucket with uniform bucket-level access and state locking), never in local files or Git.
