# ADR-003: MCP Production Guardrails & GCP FinOps Terraform Architecture

- **Status:** Accepted
- **Date:** 2026-12-13

## Context
Exposing an enterprise warehouse to AI agents over MCP introduces three production risks:
1. **Security / Data Integrity:** Prompt injection attempting DDL/DML (`DROP TABLE`, `COPY TO`), unauthorized access to raw/PII tables, or unbounded `SELECT *` queries.
2. **Cost Runaway (FinOps):** Agents issuing repeated full-table scans on BigQuery or idle always-on compute servers.
3. **IAM Over-Permissioning:** Static service account JSON keys leaked in CI/CD or a single overly broad `roles/owner` identity.

## Decision
We enforce defense-in-depth at both the **application layer** and **GCP IaC layer**:
1. **Application Guardrails (`guardrails.py`):**
   - `sqlglot` AST parsing rejects multi-statement queries, non-`SELECT` statements, forbidden DuckDB/BigQuery functions (`read_csv`, `copy`, `attach`), and tables outside the approved `marts` allowlist.
   - Automatic `LIMIT` injection (capped at `MCP_MAX_SQL_ROWS=200`) and BigQuery `maximum_bytes_billed` cap (default 1 GB per query).
   - Structured JSON audit logging of every MCP tool invocation (tool name, arguments, row count, latency).
2. **GCP Terraform Modular IaC (`infra/terraform/`):**
   - **Least Privilege IAM:** Separate Service Accounts for `dbt-runner` (read raw GCS + write BigQuery datasets) and `mcp-server` (read-only BigQuery `marts` dataset + `bigquery.jobUser`).
   - **Keyless CI/CD:** Workload Identity Federation (WIF) pool & provider module for GitHub Actions (zero static JSON keys).
   - **FinOps by Design:** Scale-to-zero Cloud Run Service (`min_instance_count = 0`), GCS Lifecycle policies (Nearline at 30d, Coldline at 90d, delete temp at 180d), mandatory cost labels on 100% of resources, and a `google_billing_budget` module with 50%/80%/100% alert thresholds.

## Alternatives Considered
1. **Regex-only SQL filtering:** Easily bypassed by SQL comments, CTEs, or nested subqueries. AST parsing via `sqlglot` is strictly stronger.
2. **GKE / Compute Engine for MCP Server:** Higher operational overhead and fixed baseline cost compared to serverless Cloud Run with `streamable-http` transport.

## Consequences & Trade-offs
- **Positive:** Production-ready security posture; predictable sub-\$15/month dev cloud footprint; automated IaC compliance checks (`terraform fmt`, `terraform validate`, `trivy`) in CI.
- **Negative / Risks:** Cloud Run scale-to-zero introduces ~1–2s cold-start latency on the first MCP request after idle periods (mitigable in prod by setting `min_instance_count = 1` when latency SLA requires it).
