variable "project_id" {
  type        = string
  description = "GCP project ID."
}

variable "region" {
  type        = string
  description = "GCP region for Cloud Run and Artifact Registry."
}

variable "environment" {
  type        = string
  description = "Deployment environment."
}

variable "container_image" {
  type        = string
  description = "Container image URI for the MCP server and dbt runner."
}

variable "marts_dataset_id" {
  type        = string
  description = "BigQuery marts dataset ID."
}

variable "dbt_runner_sa_email" {
  type        = string
  description = "Service account for Cloud Run dbt Job."
}

variable "mcp_server_sa_email" {
  type        = string
  description = "Service account for Cloud Run MCP Service."
}

variable "labels" {
  type        = map(string)
  description = "Mandatory FinOps labels."
}

resource "google_artifact_registry_repository" "containers" {
  project       = var.project_id
  location      = var.region
  repository_id = "retail-semantic-mcp-${var.environment}"
  format        = "DOCKER"
  description   = "Container images for Retail Semantic MCP Server and dbt Jobs."
  labels        = var.labels
}

# Serverless Cloud Run Job for scheduled dbt build
resource "google_cloud_run_v2_job" "dbt_build" {
  name     = "retail-dbt-build-${var.environment}"
  project  = var.project_id
  location = var.region
  labels   = var.labels

  template {
    template {
      service_account = var.dbt_runner_sa_email
      containers {
        image   = var.container_image
        command = ["dbt", "build", "--target", "gcp", "--project-dir", "dbt_project", "--profiles-dir", "dbt_project"]

        env {
          name  = "GCP_PROJECT_ID"
          value = var.project_id
        }
        env {
          name  = "BQ_DATASET_MARTS"
          value = var.marts_dataset_id
        }

        resources {
          limits = {
            cpu    = "1"
            memory = "1Gi"
          }
        }
      }
    }
  }
}

# Serverless scale-to-zero Cloud Run Service hosting the Streamable HTTP MCP Server
resource "google_cloud_run_v2_service" "mcp_server" {
  name     = "retail-semantic-mcp-${var.environment}"
  project  = var.project_id
  location = var.region
  ingress  = "INGRESS_TRAFFIC_INTERNAL_LOAD_BALANCER"
  labels   = var.labels

  template {
    service_account = var.mcp_server_sa_email

    scaling {
      min_instance_count = 0
      max_instance_count = 5
    }

    containers {
      image = var.container_image

      ports {
        container_port = 8080
      }

      env {
        name  = "APP_ENV"
        value = var.environment
      }
      env {
        name  = "WAREHOUSE_BACKEND"
        value = "bigquery"
      }
      env {
        name  = "MCP_TRANSPORT"
        value = "streamable-http"
      }
      env {
        name  = "GCP_PROJECT_ID"
        value = var.project_id
      }
      env {
        name  = "BQ_DATASET_MARTS"
        value = var.marts_dataset_id
      }
      env {
        name  = "BQ_MAX_BYTES_BILLED"
        value = "1073741824"
      }

      resources {
        limits = {
          cpu    = "1"
          memory = "512Mi"
        }
        cpu_idle = true
      }
    }
  }
}

output "mcp_service_uri" {
  value = google_cloud_run_v2_service.mcp_server.uri
}

output "artifact_registry_id" {
  value = google_artifact_registry_repository.containers.id
}
