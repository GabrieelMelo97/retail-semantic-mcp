# retail-semantic-mcp — Omnichannel Retail dbt Semantic Layer & Governed MCP Server

[![CI](https://github.com/GabrieelMelo97/retail-semantic-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/GabrieelMelo97/retail-semantic-mcp/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)
![dbt](https://img.shields.io/badge/dbt%20Core-1.12+-orange.svg)
![MCP](https://img.shields.io/badge/MCP-2.x%20(stdio%20%2B%20HTTP)-purple.svg)
![Cloud](https://img.shields.io/badge/GCP-BigQuery%20%2B%20Cloud%20Run-4285F4.svg)
![IaC](https://img.shields.io/badge/IaC-Terraform-7B42BC.svg)
![License](https://img.shields.io/badge/License-MIT-green.svg)

> **Executive Summary:** End-to-end **Analytics Engineering + AI Data Platform** that eliminates LLM SQL hallucination and cross-department KPI drift in omnichannel retail. Governed business metrics (GMV, Net Revenue, Gross Margin, Contribution Margin, Return Rate, Stockout Revenue at Risk) are modeled in **dbt Core** with enforced **Data Contracts**, exposed through a **Model Context Protocol (MCP) Server** protected by **`sqlglot` AST guardrails**, with **$0 local DuckDB reproducibility** and **GCP BigQuery + Cloud Run Terraform IaC**.

---

## 1. Business Context & Problem

- **Scenario:** An omnichannel retailer selling across **Web Direct, Mobile App, Marketplace, and Physical Stores** needs executives, category managers, and AI assistants (Claude Desktop, Cursor, Antigravity, Gemini) to answer margin, return, and stockout questions in seconds.
- **Core Pain Points:**
  1. **Metric Drift Across Teams:** Marketing reports **GMV** (pre-discount, pre-cancellation), while Finance reports **Net Revenue** and **Contribution Margin** (deducting discounts, returns, COGS, 16.5% Marketplace commissions, and shipping subsidies).
  2. **AI SQL Hallucination & Fan-Out:** Connecting LLMs directly to raw tables causes join fan-outs (`orders` × `order_items` × `returns`), double-counting of semi-additive inventory snapshots, and security/FinOps risks (unbounded scans or DDL/DML injection).
- **Target KPIs & Governance SLAs:**
  - Single governed definition for **15 retail KPIs** across 2 dbt Semantic Models (`order_items_economics` and `daily_inventory_health`).
  - **100% financial reconciliation** between line-item facts (`fct_order_items`) and daily channel marts (`mart_channel_margin_daily`).
  - **Zero unauthorized SQL execution** via AST allowlist + automatic `LIMIT` + BigQuery `maximum_bytes_billed` FinOps guard.

---

## 2. End-to-End Architecture

```mermaid
flowchart LR
    A["Deterministic Retail Generator\n(Pandera Contracts + Seed=42)"] --> B["Raw Landing\nLocal Parquet / GCS"]
    B --> C["dbt Staging & Snapshots\n(Deduplication + SCD Type 2)"]
    C --> D["dbt Intermediate & Marts\n(Enforced Contracts + Unit Tests)"]
    D --> E["dbt Semantic Layer\n(_semantic_models.yml + _metrics.yml + manifest.json)"]
    E --> F["Deterministic Semantic Compiler\n& sqlglot AST Guardrails"]
    F --> G["Governed MCP Server\n(stdio local / Cloud Run streamable-http)"]
    G --> H["AI Clients\n(Claude Desktop, Cursor, Antigravity, Gemini)"]
```

### Technology Stack

| Layer | Local-First ($0) | GCP Cloud-Ready (IaC) | Rationale |
| :--- | :--- | :--- | :--- |
| **Data & Contracts** | Python + Pandera + Parquet | GCS Medallion + Lifecycle | Deterministic synthetic data with controlled duplicates, returns, and stockout pressure. |
| **Transformation** | dbt Core + `dbt-duckdb` | Cloud Run Job + `dbt-bigquery` | Enforced Data Contracts, SCD Type 2 snapshots, singular financial tests, dbt unit tests. |
| **Semantic Layer** | dbt Semantic YAML + `manifest.json` | Same (MetricFlow-compatible) | Version-controlled KPI definitions, semi-additive guards, and DAG lineage inspection. |
| **MCP Server** | Python `mcp` 2.x (`stdio`) | Cloud Run Service (`streamable-http`) | Typed Tools, Resources, and Prompts with structured JSON audit logging. |
| **SQL Guardrails** | `sqlglot` AST Validator | `sqlglot` + `maximum_bytes_billed` | Blocks DML/DDL, multi-statements, file functions, and non-`marts` table access. |
| **IaC & FinOps** | Docker Compose / Makefile | Modular Terraform + Trivy | Least-privilege IAM, Workload Identity Federation (zero static keys), Budget Alerts. |

---

## 3. MCP Capabilities Exposed to AI Clients

### Governed Tools (8)
1. `list_metrics` — Discover all governed retail KPIs, owners, formulas, caveats, and allowed dimensions.
2. `query_metric` — Compile and execute fan-out-safe semantic queries by dimensions, time grain (`day`/`week`/`month`), and filters; returns **compiled SQL** for full auditability.
3. `compare_metric_periods` — Period-over-Period comparison with absolute delta, % change, and dimensional driver breakdown.
4. `diagnose_margin_leakage` — Full Gross-to-Net & Contribution Margin waterfall (`GMV → Cancelled → Discounts → Refunds → Net Revenue → COGS → Gross Profit → Commissions → Shipping Subsidies → Contribution Margin`).
5. `analyze_stockout_risk` — Surfaces `critical` and `warning` SKUs on the latest inventory snapshot, ranked by `stockout_revenue_at_risk (R$)` with DOH and `recommended_reorder_units`.
6. `audit_quarantined_records` — Audits Write-Audit-Publish (WAP) records rejected into `mart_quarantine_records` (negative refunds, orphan returns, negative stock).
7. `inspect_metric_lineage` — Traces upstream dbt DAG lineage and Data Contract enforcement directly from `dbt_project/target/manifest.json`.
8. `run_governed_sql` — AST-guarded read-only SQL escape hatch restricted to approved `marts` tables with hard row caps.

### Resources (3) & Prompts (2)
- **Resources:** `semantic://catalog/metrics`, `semantic://catalog/glossary`, `semantic://governance/health`
- **Prompts:** `executive_margin_review` (Minto Pyramid CFO briefing) and `stockout_war_room` (Supply Chain replenishment plan)

---

## 4. Architectural Decisions & Trade-offs (ADRs)

All key engineering and FinOps trade-offs are documented in [`docs/adr/`](./docs/adr/):
- **[ADR-001](./docs/adr/001-semantic-layer-via-mcp-vs-raw-text-to-sql.md):** Governed dbt Semantic Layer over MCP vs. Raw Text-to-SQL.
- **[ADR-002](./docs/adr/002-duckdb-local-bigquery-cloud-parity.md):** Local-First DuckDB & Cloud-Ready BigQuery Parity.
- **[ADR-003](./docs/adr/003-mcp-guardrails-and-gcp-finops-iac.md):** MCP Production Guardrails & GCP FinOps Terraform Architecture.

---

## 5. Data Quality, Governance & Real Execution Results

- **Write-Audit-Publish (WAP) & Dead-Letter Queue:** Controlled invalid records (negative refunds, orphan `order_item_id`, negative inventory) are quarantined into `mart_quarantine_records` instead of corrupting semantic KPIs.
- **Full Marts Governance:** **100% of `marts` models (6/6)** enforce `contract: {enforced: true}`, explicit `data_type`, `access: public`, and `group: platform`; `staging` and `intermediate` models are locked as `access: protected`.
- **Incremental + BigQuery FinOps:** `fct_order_items` and `fct_daily_inventory` run as idempotent incremental models (`delete+insert`, `on_schema_change='fail'`, lookback window for late-arriving returns) with conditional BigQuery `partition_by` and `cluster_by`.
- **Source Freshness & Anomaly Detection:** `loaded_at_field` + SLA thresholds (`warn_after: 24h`, `error_after: 48h`) in `_sources.yml` and daily order volume anomaly test (`assert_daily_order_volume_anomaly.sql`).
- **Pre-commit Hooks:** [`.pre-commit-config.yaml`](./.pre-commit-config.yaml) runs `detect-private-key`, `ruff`, `sqlfluff`, and `terraform_fmt`.
- **Static Quality Gates:** `ruff` (**0 errors**), `sqlfluff` (**0 errors**), `terraform fmt -check -recursive` (**0 errors**).

### Key Business Findings (from [`docs/assets/executive_summary.md`](./docs/assets/executive_summary.md))

| Channel | GMV (R\$) | Net Revenue (R\$) | Gross Margin (%) | Contribution Margin (%) | Return Rate (%) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| **Marketplace** | 2,012,048.35 | 1,439,531.21 | 31.04% | **10.77%** | **9.17%** |
| **Mobile App** | 1,034,738.62 | 883,427.86 | 38.59% | 35.37% | 5.96% |
| **Physical Store** | 939,680.25 | 810,512.73 | 38.48% | **38.48%** | 5.20% |
| **Web Direct** | 923,146.12 | 770,638.50 | 37.98% | 33.87% | 6.25% |

- **Insight 1 (Channel Margin Leakage):** Although **Marketplace** leads top-line GMV (R\$ 2.01M), its **Contribution Margin collapses to 10.77%** (nearly 28 pp below Physical Store) due to 16.5% commission, elevated discounting, shipping subsidies, and a 9.17% return rate.
- **Insight 2 (Category Return Pressure):** **Apparel** exhibits a **16.87% return rate** (3× the portfolio average), heavily driven by `Size / Fit Issue`.
- **Insight 3 (Immediate Stockout Risk):** **R\$ 39,373.67** in Net Revenue is at immediate risk on critical-tier SKUs, while **R\$ 1.44M** in working capital sits in healthy stock.

---

## 6. Quickstart Local (Cost \$0)

**Prerequisites:** Python 3.11+ and [`uv`](https://docs.astral.sh/uv/).

### Linux / macOS (`make`)
```bash
git clone https://github.com/GabrieelMelo97/retail-semantic-mcp.git
cd retail-semantic-mcp
cp .env.example .env

make setup   # Install dependencies into .venv
make run     # Generate data + dbt build + executive report
make lint    # ruff + sqlfluff
make test    # pytest unit, guardrail & MCP eval suite
make serve   # Start MCP server over stdio
```

### Windows (PowerShell)
```powershell
git clone https://github.com/GabrieelMelo97/retail-semantic-mcp.git
cd retail-semantic-mcp
Copy-Item .env.example .env

uv sync --python 3.11 --extra dev
.\scripts\run_all.ps1
```

### Connecting to Claude Desktop / Cursor / Antigravity (`mcp_config.json`)
```json
{
  "mcpServers": {
    "retail-semantic-mcp": {
      "command": "uv",
      "args": [
        "--directory",
        "/absolute/path/to/retail-semantic-mcp",
        "run",
        "retail-mcp",
        "serve",
        "--transport",
        "stdio"
      ]
    }
  }
}
```

---

## 7. Cloud Deployment (GCP Terraform IaC), Security & FinOps

- **IaC Structure:** Modular Terraform in [`infra/terraform/`](./infra/terraform/) (`modules/storage`, `modules/warehouse`, `modules/security`, `modules/compute`, `modules/finops`).
- **Least Privilege IAM:** `retail-dbt-runner-dev` writes to BigQuery transformation layers; `retail-mcp-server-dev` has **strict read-only (`roles/bigquery.dataViewer`) access exclusively on `retail_marts_dev`**.
- **Keyless CI/CD:** GitHub Actions Workload Identity Federation (OIDC) — zero static Service Account JSON keys.
- **FinOps Cost Estimate (Dev):** Scale-to-zero Cloud Run (`min_instance_count = 0`), GCS lifecycle transitions (Nearline 30d / Coldline 90d), BigQuery 1 GiB per-query cap, and `$20/month` Billing Budget Alert → estimated **< US\$ 5–10/month** under dev workload.

```bash
cd infra/terraform/environments/dev
cp terraform.tfvars.example terraform.tfvars
terraform init
terraform fmt -check -recursive
terraform validate
terraform plan
# terraform apply    # Provision GCP resources (requires explicit approval)
# terraform destroy  # Tear down all resources to zero out spend
```

---

## 8. Scaling to Production

- **Compute & Scale:** Swap `WAREHOUSE_BACKEND=bigquery` and schedule `retail-dbt-build` Cloud Run Job via Cloud Scheduler / Cloud Composer with incremental dbt models partitioned by `order_date` and clustered by `channel_name, category`.
- **Observability:** Route structured JSON MCP audit logs to Cloud Logging + BigQuery log sink to monitor top queried KPIs, tool latency p95, and blocked SQL attempts.
- **Governance:** Pair BigQuery Policy Tags (column-level masking) and Authorized Views with OAuth/IAP authentication on the Cloud Run `streamable-http` MCP endpoint.
