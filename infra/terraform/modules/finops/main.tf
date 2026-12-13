variable "billing_account_id" {
  type        = string
  description = "GCP Billing Account ID (leave empty to skip budget creation in dry runs)."
  default     = ""
}

variable "project_number" {
  type        = string
  description = "GCP Project Number for scoping budget alerts."
  default     = ""
}

variable "environment" {
  type        = string
  description = "Environment name."
}

variable "monthly_budget_usd" {
  type        = number
  description = "Monthly FinOps budget cap in USD."
  default     = 25
}

resource "google_billing_budget" "finops_guard" {
  count = var.billing_account_id != "" && var.project_number != "" ? 1 : 0

  billing_account = var.billing_account_id
  display_name    = "retail-semantic-mcp-${var.environment}-monthly-budget"

  budget_filter {
    projects = ["projects/${var.project_number}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.monthly_budget_usd)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }

  threshold_rules {
    threshold_percent = 0.8
  }

  threshold_rules {
    threshold_percent = 1.0
  }
}
