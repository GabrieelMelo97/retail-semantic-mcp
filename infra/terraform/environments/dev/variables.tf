variable "project_id" {
  type        = string
  description = "GCP Project ID."
}

variable "project_number" {
  type        = string
  description = "GCP Project Number (optional, used for FinOps budget alert)."
  default     = ""
}

variable "billing_account_id" {
  type        = string
  description = "GCP Billing Account ID (optional, used for FinOps budget alert)."
  default     = ""
}

variable "region" {
  type        = string
  description = "GCP region."
  default     = "us-central1"
}

variable "bq_location" {
  type        = string
  description = "BigQuery location."
  default     = "US"
}

variable "environment" {
  type        = string
  description = "Environment name."
  default     = "dev"
}

variable "project_name" {
  type        = string
  description = "Short kebab-case project name."
  default     = "retail-semantic-mcp"
}

variable "github_repository" {
  type        = string
  description = "GitHub repository (owner/repo) allowed via Workload Identity Federation."
  default     = "GabrieelMelo97/retail-semantic-mcp"
}

variable "container_image" {
  type        = string
  description = "Container image URI for Cloud Run MCP Server and dbt Job."
  default     = "us-central1-docker.pkg.dev/example-project/retail-semantic-mcp-dev/server:latest"
}

variable "monthly_budget_usd" {
  type        = number
  description = "Monthly FinOps budget cap in USD."
  default     = 20
}
