variable "project_id" {
  type        = string
  description = "GCP project ID."
}

variable "location" {
  type        = string
  description = "BigQuery multi-region or regional location."
}

variable "environment" {
  type        = string
  description = "Environment name."
}

variable "labels" {
  type        = map(string)
  description = "Mandatory FinOps labels."
}

variable "dbt_runner_sa_email" {
  type        = string
  description = "Service account email for dbt transformation jobs."
}

variable "mcp_server_sa_email" {
  type        = string
  description = "Read-only service account email for the MCP server."
}

locals {
  datasets = {
    raw          = "retail_raw_${var.environment}"
    staging      = "retail_staging_${var.environment}"
    intermediate = "retail_intermediate_${var.environment}"
    marts        = "retail_marts_${var.environment}"
    snapshots    = "retail_snapshots_${var.environment}"
  }
}

resource "google_bigquery_dataset" "layers" {
  for_each = local.datasets

  dataset_id                  = each.value
  project                     = var.project_id
  location                    = var.location
  description                 = "Omnichannel Retail Semantic Layer - ${each.key} layer (${var.environment})"
  delete_contents_on_destroy  = var.environment != "prod"
  default_table_expiration_ms = each.key == "staging" ? 2592000000 : null # 30d expiry for staging
  labels                      = var.labels
}

# Least-privilege IAM: dbt runner writes to all transformation layers
resource "google_bigquery_dataset_iam_member" "dbt_editor" {
  for_each = google_bigquery_dataset.layers

  project    = var.project_id
  dataset_id = each.value.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${var.dbt_runner_sa_email}"
}

# Least-privilege IAM: MCP server has STRICT READ-ONLY access ONLY to the marts dataset
resource "google_bigquery_dataset_iam_member" "mcp_marts_viewer" {
  project    = var.project_id
  dataset_id = google_bigquery_dataset.layers["marts"].dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${var.mcp_server_sa_email}"
}

output "marts_dataset_id" {
  value = google_bigquery_dataset.layers["marts"].dataset_id
}

output "dataset_ids" {
  value = { for k, v in google_bigquery_dataset.layers : k => v.dataset_id }
}
