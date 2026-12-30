terraform {
  required_version = ">= 1.9.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }

  backend "gcs" {
    bucket = "ad-guard-pilot-tf-state"
    prefix = "terraform/state"
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# 1. Separate CI/CD Deploy Service Account (OIDC WIF only; zero runtime data-plane access)
resource "google_service_account" "deploy_sa" {
  account_id   = "sa-deploy-${var.environment}"
  display_name = "Ad Guard Pilot CI/CD Deploy SA (${var.environment})"
}

resource "google_project_iam_member" "deploy_roles" {
  for_each = toset([
    "roles/run.admin",
    "roles/aiplatform.admin",
    "roles/artifactregistry.writer",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.deploy_sa.email}"
}

resource "google_service_account_iam_member" "deploy_impersonate_runtime" {
  service_account_id = google_service_account.runtime_sa.name
  role               = "roles/iam.serviceAccountUser"
  member             = "serviceAccount:${google_service_account.deploy_sa.email}"
}

# 2. Separate Least-Privilege Runtime Service Account (zero IAM / Terraform state write access)
resource "google_service_account" "runtime_sa" {
  account_id   = "sa-runtime-${var.environment}"
  display_name = "Ad Guard Pilot Runtime SA (${var.environment})"
}

resource "google_project_iam_member" "runtime_roles" {
  for_each = toset([
    "roles/aiplatform.user",
    "roles/cloudsql.client",
  ])
  project = var.project_id
  role    = each.value
  member  = "serviceAccount:${google_service_account.runtime_sa.email}"
}

resource "google_secret_manager_secret_iam_member" "runtime_secret_access" {
  for_each = toset([
    "ad-guard-pilot-mcp-api-key-${var.environment}",
    "ad-guard-pilot-plan-signing-secret-${var.environment}",
    "ad-guard-pilot-webhook-secret-${var.environment}",
  ])
  project   = var.project_id
  secret_id = each.value
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.runtime_sa.email}"
}

resource "google_bigquery_dataset_iam_member" "runtime_bq_ads_viewer" {
  project    = var.project_id
  dataset_id = "horizon_prod_ads"
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.runtime_sa.email}"
}

# 3. Keyless Workload Identity Federation (OIDC) for GitHub Actions Deploy SA
resource "google_iam_workload_identity_pool" "github_pool" {
  workload_identity_pool_id = "github-actions-${var.environment}"
  display_name              = "GitHub Actions WIF Pool (${var.environment})"
}

resource "google_iam_workload_identity_pool_provider" "github_oidc" {
  workload_identity_pool_id          = google_iam_workload_identity_pool.github_pool.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  display_name                       = "GitHub Actions OIDC"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.repository" = "assertion.repository"
  }

  attribute_condition = "assertion.repository == '${var.github_repository}'"
}

resource "google_service_account_iam_member" "deploy_wif_binding" {
  service_account_id = google_service_account.deploy_sa.name
  role               = "roles/iam.workloadIdentityUser"
  member             = "principalSet://iam.googleapis.com/${google_iam_workload_identity_pool.github_pool.name}/attribute.repository/${var.github_repository}"
}

# 4. Cloud Run v2 Service bound strictly to Runtime SA with 2048Mi RAM ceiling
resource "google_cloud_run_v2_service" "ad_guard_pilot" {
  name     = "ad-guard-pilot-${var.environment}"
  location = var.region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_ONLY"

  template {
    service_account = google_service_account.runtime_sa.email
    timeout         = "300s"

    scaling {
      min_instance_count = 1
      max_instance_count = 1
    }

    containers {
      image = var.container_image

      resources {
        limits = {
          cpu    = "2"
          memory = "2048Mi"
        }
      }

      env {
        name  = "ENVIRONMENT"
        value = var.environment == "prod" ? "production" : var.environment
      }

      env {
        name  = "POLICY_MODE"
        value = "ENFORCE"
      }

      env {
        name  = "SHADOW_MODE"
        value = "false"
      }

      env {
        name = "MCP_API_KEY"
        value_source {
          secret_key_ref {
            secret  = "ad-guard-pilot-mcp-api-key-${var.environment}"
            version = "latest"
          }
        }
      }

      env {
        name = "PLAN_SIGNING_SECRET"
        value_source {
          secret_key_ref {
            secret  = "ad-guard-pilot-plan-signing-secret-${var.environment}"
            version = "latest"
          }
        }
      }

      env {
        name = "AD_GUARD_PILOT_WEBHOOK_SECRET"
        value_source {
          secret_key_ref {
            secret  = "ad-guard-pilot-webhook-secret-${var.environment}"
            version = "latest"
          }
        }
      }

      liveness_probe {
        http_get {
          path = "/v1/health"
        }
        period_seconds  = 30
        timeout_seconds = 5
      }
    }
  }
}
