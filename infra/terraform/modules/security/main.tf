variable "project_id" {
  type        = string
  description = "GCP project ID."
}

variable "environment" {
  type        = string
  description = "Deployment environment."
}

variable "github_repository" {
  type        = string
  description = "GitHub repository in owner/repo format for Workload Identity Federation."
}

variable "labels" {
  type        = map(string)
  description = "Mandatory FinOps labels."
}

resource "google_service_account" "dbt_runner" {
  account_id   = "retail-dbt-runner-${var.environment}"
  display_name = "Retail dbt Transformation Runner (${var.environment})"
  project      = var.project_id
}

resource "google_service_account" "mcp_server" {
  account_id   = "retail-mcp-server-${var.environment}"
  display_name = "Retail Semantic MCP Server Read-Only (${var.environment})"
  project      = var.project_id
}

# Allow submitting BigQuery jobs (dataset read/write is scoped strictly in warehouse module)
resource "google_project_iam_member" "dbt_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.dbt_runner.email}"
}

resource "google_project_iam_member" "mcp_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.mcp_server.email}"
}

# Keyless CI/CD authentication via Workload Identity Federation (zero static JSON keys)
resource "google_iam_workload_identity_pool" "github" {
  project                   = var.project_id
  workload_identity_pool_id = "github-actions-pool-${var.environment}"
  display_name              = "GitHub Actions Pool (${var.environment})"
}

resource "google_iam_workload_identity_pool_provider" "github_oidc" {
  project                            = var.project_id
  workload_identity_pool_id          = google_iam_workload_identity_pool.github.workload_identity_pool_id
  workload_identity_pool_provider_id = "github-oidc"
  display_name                       = "GitHub OIDC Provider"

  attribute_mapping = {
    "google.subject"       = "assertion.sub"
    "attribute.actor"      = "assertion.actor"
    "attribute.repository" = "assertion.repository"
  }

  attribute_condition = "assertion.repository == '${var.github_repository}'"

  oidc {
    issuer_uri = "https://token.actions.githubusercontent.com"
  }
}

resource "google_secret_manager_secret" "mcp_api_token" {
  project   = var.project_id
  secret_id = "retail-mcp-auth-token-${var.environment}"
  labels    = var.labels

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "mcp_secret_accessor" {
  project   = var.project_id
  secret_id = google_secret_manager_secret.mcp_api_token.secret_id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.mcp_server.email}"
}

output "dbt_runner_sa_email" {
  value = google_service_account.dbt_runner.email
}

output "mcp_server_sa_email" {
  value = google_service_account.mcp_server.email
}

output "wif_provider_name" {
  value = google_iam_workload_identity_pool_provider.github_oidc.name
}
