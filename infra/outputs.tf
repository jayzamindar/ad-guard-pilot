output "deploy_service_account_email" {
  description = "CI/CD Deploy Service Account (WIF OIDC only)"
  value       = google_service_account.deploy_sa.email
}

output "runtime_service_account_email" {
  description = "Least-privilege Runtime Service Account"
  value       = google_service_account.runtime_sa.email
}

output "cloud_run_service_uri" {
  description = "Internal Cloud Run service URI"
  value       = google_cloud_run_v2_service.ad_guard_pilot.uri
}
