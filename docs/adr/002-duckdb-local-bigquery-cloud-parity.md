# ADR-002: Local-First DuckDB & Cloud-Ready BigQuery Parity

- **Status:** Accepted
- **Date:** 2026-12-13

## Context
Portfolio reviewers and engineers need to run the entire data platform and MCP server locally in minutes at **$0 cost**, while production deployments on Google Cloud require a serverless, petabyte-scale warehouse (**BigQuery**) with partitioning, clustering, and IAM governance.

## Decision
We implement a **Dual-Target Warehouse Architecture**:
1. **Local (`APP_ENV=local`, `WAREHOUSE_BACKEND=duckdb`):** Raw Parquet files are generated deterministically (`seed=42`) into `data/raw/`, transformed by `dbt-duckdb` into `data/warehouse/retail_semantic.duckdb`, and queried by the MCP server over `stdio` or `streamable-http`.
2. **Cloud (`APP_ENV=dev|prod`, `WAREHOUSE_BACKEND=bigquery`):** The exact same dbt SQL models run via `dbt-bigquery` inside a **Cloud Run Job**, materializing partitioned/clustered tables in BigQuery, while the MCP server runs on **Cloud Run Service** using `WarehouseAdapter` with `maximum_bytes_billed` FinOps protection.
3. All dbt SQL models use ANSI-standard SQL compatible with both DuckDB and BigQuery (avoiding engine-specific dialects where possible).

## Alternatives Considered
1. **BigQuery-only:** Forces every reviewer to create a GCP project, enable billing, and configure credentials just to test the repo. Rejected.
2. **PostgreSQL in Docker:** Requires running a container daemon for basic local tests and diverges more from BigQuery's columnar analytical behavior than DuckDB. Rejected.

## Consequences & Trade-offs
- **Positive:** One-command local execution (`$0` cost); fast CI runs (< 30 seconds for full `dbt build` + MCP evals); clean abstraction boundary (`WarehouseAdapter`) for switching backends via environment variables.
- **Negative / Risks:** Minor SQL syntax differences (e.g., `DATE_TRUNC` argument order or `SAFE_DIVIDE` vs `NULLIF`) must be handled via standard ANSI SQL (`CASE WHEN denom = 0 THEN NULL ELSE ... END`) and tested in CI.
