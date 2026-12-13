variable "project_id" {
  type        = string
  description = "GCP project ID."
}

variable "region" {
  type        = string
  description = "GCP region for GCS buckets."
}

variable "project_name" {
  type        = string
  description = "Project prefix for bucket naming."
}

variable "environment" {
  type        = string
  description = "Deployment environment (dev/prod)."
}

variable "labels" {
  type        = map(string)
  description = "Mandatory FinOps cost allocation labels."
}

resource "google_storage_bucket" "raw_lake" {
  name                        = "${var.project_id}-${var.project_name}-raw-${var.environment}"
  project                     = var.project_id
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = var.environment != "prod"
  labels                      = var.labels

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      age = 30
    }
    action {
      type          = "SetStorageClass"
      storage_class = "NEARLINE"
    }
  }

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type          = "SetStorageClass"
      storage_class = "COLDLINE"
    }
  }

  lifecycle_rule {
    condition {
      age = 365
    }
    action {
      type = "Delete"
    }
  }
}

resource "google_storage_bucket" "dbt_artifacts" {
  name                        = "${var.project_id}-${var.project_name}-dbt-artifacts-${var.environment}"
  project                     = var.project_id
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = var.environment != "prod"
  labels                      = var.labels

  lifecycle_rule {
    condition {
      age = 90
    }
    action {
      type = "Delete"
    }
  }
}

output "raw_bucket_name" {
  value = google_storage_bucket.raw_lake.name
}

output "dbt_artifacts_bucket_name" {
  value = google_storage_bucket.dbt_artifacts.name
}
