locals {
  common_labels = {
    project    = var.project_name
    env        = var.environment
    managed_by = "terraform"
    domain     = "omnichannel-retail"
  }
}

module "security" {
  source = "../../modules/security"

  project_id        = var.project_id
  environment       = var.environment
  github_repository = var.github_repository
  labels            = local.common_labels
}

module "storage" {
  source = "../../modules/storage"

  project_id   = var.project_id
  region       = var.region
  project_name = var.project_name
  environment  = var.environment
  labels       = local.common_labels
}

module "warehouse" {
  source = "../../modules/warehouse"

  project_id          = var.project_id
  location            = var.bq_location
  environment         = var.environment
  labels              = local.common_labels
  dbt_runner_sa_email = module.security.dbt_runner_sa_email
  mcp_server_sa_email = module.security.mcp_server_sa_email
}

module "compute" {
  source = "../../modules/compute"

  project_id          = var.project_id
  region              = var.region
  environment         = var.environment
  container_image     = var.container_image
  marts_dataset_id    = module.warehouse.marts_dataset_id
  dbt_runner_sa_email = module.security.dbt_runner_sa_email
  mcp_server_sa_email = module.security.mcp_server_sa_email
  labels              = local.common_labels
}

module "finops" {
  source = "../../modules/finops"

  billing_account_id = var.billing_account_id
  project_number     = var.project_number
  environment        = var.environment
  monthly_budget_usd = var.monthly_budget_usd
}
