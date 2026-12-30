variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "GCP Region"
  type        = string
  default     = "us-central1"
}

variable "environment" {
  description = "Deployment environment (dev, staging, prod)"
  type        = string
  default     = "dev"

  validation {
    condition     = contains(["dev", "staging", "prod"], var.environment)
    error_message = "environment must be one of dev, staging, or prod."
  }
}

variable "github_repository" {
  description = "GitHub repository slug (owner/repo) allowed via OIDC WIF"
  type        = string
}

variable "container_image" {
  description = "Immutable @sha256: container image reference"
  type        = string
}
