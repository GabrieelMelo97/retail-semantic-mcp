output "raw_bucket_name" {
  value = module.storage.raw_bucket_name
}

output "bigquery_datasets" {
  value = module.warehouse.dataset_ids
}

output "mcp_service_uri" {
  value = module.compute.mcp_service_uri
}

output "wif_provider_name" {
  value = module.security.wif_provider_name
}
