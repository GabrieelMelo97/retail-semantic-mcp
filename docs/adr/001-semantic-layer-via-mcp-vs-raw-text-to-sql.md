# ADR-001: Governed dbt Semantic Layer over MCP vs. Raw Text-to-SQL

- **Status:** Accepted
- **Date:** 2026-12-13

## Context
Omnichannel retail organizations face severe KPI drift when executives, analysts, and AI assistants query raw warehouse tables directly:
- **Marketing** reports GMV (gross item value before discounts, cancellations, and returns).
- **Finance** reports Net Revenue (excluding cancelled orders, returns, and promotional discounts) and Gross Margin %.
- **Operations** tracks Return Rate, Days of Inventory on Hand (DOH), and Stockout Revenue at Risk.

Connecting an LLM directly to raw SQL tables (naive Text-to-SQL) frequently causes silent fan-out errors (joining `orders` with `order_items` and `returns` without respecting grain), inconsistent filters (forgetting `order_status != 'cancelled'`), and non-reproducible KPI formulas.

## Decision
We adopt a **dbt Semantic Layer exposed via a Model Context Protocol (MCP) Server**:
1. All canonical entities, dimensions, measures, and metrics are declared as version-controlled YAML inside `dbt_project/models/semantic/` following the dbt MetricFlow specification (`semantic_models:` and `metrics:`).
2. A deterministic Python `SemanticRegistry` + `SemanticCompiler` reads those dbt semantic specs and `dbt_project/target/manifest.json` to compile fan-out-safe, read-only SQL dynamically.
3. AI clients (Claude Desktop, Cursor, Antigravity, Gemini agents) interact exclusively through typed MCP Tools (`query_metric`, `compare_metric_periods`, `diagnose_margin_leakage`, `analyze_stockout_risk`, `inspect_metric_lineage`) and Resources (`semantic://catalog/metrics`, `semantic://catalog/glossary`).
4. An escape-hatch SQL tool (`run_governed_sql`) is strictly guarded by a `sqlglot` AST validator that allows only `SELECT` statements on `marts` tables with mandatory row limits.

## Alternatives Considered
1. **Naive Text-to-SQL over raw warehouse tables:** Fast to prototype, but high hallucination rate, zero metric governance, and prone to join fan-out bugs. Rejected.
2. **Hosted dbt Cloud Semantic Layer (GraphQL/JDBC API):** Excellent in enterprise dbt Cloud setups, but requires a paid dbt Cloud license and prevents zero-cost local reproducibility for reviewers. Our YAML spec remains MetricFlow-compatible so migration to dbt Cloud / MetricFlow Server is seamless.

## Consequences & Trade-offs
- **Positive:** Single source of truth for KPIs across BI and AI; 100% auditable compiled SQL returned on every tool call; zero dependency on paid SaaS licenses to evaluate locally.
- **Negative / Risks:** Custom compiler supports a focused subset of MetricFlow semantics (simple, derived, and ratio metrics + period comparisons). Complex cumulative/semi-additive window metrics would require extending the compiler or delegating to dbt Cloud MetricFlow in enterprise scale.
