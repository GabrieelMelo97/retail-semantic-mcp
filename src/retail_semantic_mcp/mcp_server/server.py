"""Governed Model Context Protocol (MCP) Server for Omnichannel Retail dbt Semantic Layer.

Supports both local `stdio` transport (Claude Desktop, Cursor, Antigravity) and
cloud-native `streamable-http` transport (GCP Cloud Run).
"""

from __future__ import annotations

import json
import time
from typing import Any

from mcp.server.mcpserver import MCPServer

from retail_semantic_mcp.config import Settings, get_settings
from retail_semantic_mcp.logging_utils import get_logger
from retail_semantic_mcp.semantic.compiler import SemanticCompiler
from retail_semantic_mcp.semantic.guardrails import SQLGuardrailError, validate_and_rewrite_sql
from retail_semantic_mcp.semantic.registry import SemanticRegistry
from retail_semantic_mcp.warehouse import WarehouseAdapter, create_warehouse

logger = get_logger(__name__)


def _audit_log(tool_name: str, started_at: float, status: str, **extra: Any) -> None:
    duration_ms = round((time.perf_counter() - started_at) * 1000, 2)
    logger.info(
        f"MCP tool invocation: {tool_name}",
        extra={
            "extra_fields": {
                "event": "mcp_tool_call",
                "tool": tool_name,
                "status": status,
                "duration_ms": duration_ms,
                **extra,
            }
        },
    )


def _format_json(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, default=str)


def create_mcp_server(
    settings: Settings | None = None,
    warehouse: WarehouseAdapter | None = None,
    registry: SemanticRegistry | None = None,
) -> MCPServer:
    """Build and configure the governed Retail Semantic Layer MCP server."""
    cfg = settings or get_settings()
    wh = warehouse or create_warehouse(cfg)
    reg = registry or SemanticRegistry(cfg.resolved_dbt_project_dir)
    compiler = SemanticCompiler(reg, warehouse_backend=wh.backend)

    server = MCPServer(
        name="retail-semantic-mcp",
        title="Omnichannel Retail dbt Semantic Layer MCP",
        description=(
            "Governed Model Context Protocol server exposing dbt Semantic Layer metrics, "
            "margin leakage diagnostics, stockout risk analysis, and dbt lineage."
        ),
        instructions=(
            "Always prefer governed semantic tools (`list_metrics`, `query_metric`, "
            "`compare_metric_periods`, `diagnose_margin_leakage`, `analyze_stockout_risk`) "
            "over ad-hoc SQL so KPI definitions match Finance and Operations exactly. "
            "Never confuse GMV (pre-discount/pre-return demand) with Net Revenue."
        ),
        version="0.1.0",
    )

    # ------------------------------------------------------------------
    # TOOLS
    # ------------------------------------------------------------------

    @server.tool()
    def list_metrics(semantic_model: str | None = None) -> str:
        """List governed dbt semantic metrics with owners, definitions, units, and dimensions."""
        started = time.perf_counter()
        metrics = reg.list_metrics()
        if semantic_model:
            metrics = [m for m in metrics if m["semantic_model"] == semantic_model]
        _audit_log("list_metrics", started, "ok", count=len(metrics))
        return _format_json({"count": len(metrics), "metrics": metrics})

    @server.tool()
    def query_metric(
        metrics: list[str],
        dimensions: list[str] | None = None,
        time_grain: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        filters: dict[str, str] | None = None,
        limit: int = 50,
    ) -> str:
        """Query one or more governed dbt metrics sliced by approved dimensions and time grain.

        Args:
            metrics: List of metric names (e.g. ["net_revenue", "gross_margin_pct"]).
            dimensions: Optional dimensions (e.g. ["channel_name", "category"]).
            time_grain: Optional time rollup: "day", "week", or "month".
            start_date: Optional inclusive ISO date filter (YYYY-MM-DD).
            end_date: Optional inclusive ISO date filter (YYYY-MM-DD).
            filters: Optional equality filters, e.g. {"channel_name": "Marketplace"}.
            limit: Max rows to return (capped at 200).
        """
        started = time.perf_counter()
        try:
            compiled = compiler.compile_query(
                metrics=metrics,
                dimensions=dimensions,
                time_grain=time_grain,
                start_date=start_date,
                end_date=end_date,
                filters=filters,
                limit=min(limit, cfg.mcp_max_sql_rows),
            )
            rows = wh.execute(compiled.sql)
            metric_notes = {
                m: {
                    "label": reg.get_metric(m).label,
                    "unit": reg.get_metric(m).unit,
                    "owner": reg.get_metric(m).owner,
                    "caveat": reg.get_metric(m).caveat,
                }
                for m in metrics
            }
            _audit_log(
                "query_metric",
                started,
                "ok",
                metrics=metrics,
                dimensions=dimensions or [],
                row_count=len(rows),
            )
            return _format_json(
                {
                    "semantic_model": compiled.semantic_model,
                    "metrics_metadata": metric_notes,
                    "row_count": len(rows),
                    "rows": rows,
                    "compiled_sql": compiled.sql,
                }
            )
        except Exception as exc:
            _audit_log("query_metric", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def compare_metric_periods(
        metric: str,
        current_start: str,
        current_end: str,
        previous_start: str,
        previous_end: str,
        breakdown_dimension: str | None = None,
    ) -> str:
        """Compare a governed metric across two date periods with optional driver breakdown."""
        started = time.perf_counter()
        try:
            dims = [breakdown_dimension] if breakdown_dimension else []
            curr_q = compiler.compile_query(
                metrics=[metric],
                dimensions=dims,
                start_date=current_start,
                end_date=current_end,
            )
            prev_q = compiler.compile_query(
                metrics=[metric],
                dimensions=dims,
                start_date=previous_start,
                end_date=previous_end,
            )
            curr_rows = wh.execute(curr_q.sql)
            prev_rows = wh.execute(prev_q.sql)

            if not breakdown_dimension:
                curr_val = float(curr_rows[0][metric]) if curr_rows else 0.0
                prev_val = float(prev_rows[0][metric]) if prev_rows else 0.0
                delta = round(curr_val - prev_val, 2)
                pct_change = round((delta / prev_val) * 100.0, 2) if prev_val else None
                payload: dict[str, Any] = {
                    "metric": metric,
                    "unit": reg.get_metric(metric).unit,
                    "current_period": {
                        "start": current_start,
                        "end": current_end,
                        "value": curr_val,
                    },
                    "previous_period": {
                        "start": previous_start,
                        "end": previous_end,
                        "value": prev_val,
                    },
                    "absolute_delta": delta,
                    "pct_change": pct_change,
                }
            else:
                curr_map = {str(r[breakdown_dimension]): float(r[metric]) for r in curr_rows}
                prev_map = {str(r[breakdown_dimension]): float(r[metric]) for r in prev_rows}
                keys = sorted(set(curr_map) | set(prev_map))
                drivers = []
                for k in keys:
                    cv = curr_map.get(k, 0.0)
                    pv = prev_map.get(k, 0.0)
                    d = round(cv - pv, 2)
                    pct = round((d / pv) * 100.0, 2) if pv else None
                    drivers.append(
                        {
                            breakdown_dimension: k,
                            "current_value": cv,
                            "previous_value": pv,
                            "absolute_delta": d,
                            "pct_change": pct,
                        }
                    )
                drivers.sort(key=lambda x: x["absolute_delta"])
                payload = {
                    "metric": metric,
                    "unit": reg.get_metric(metric).unit,
                    "breakdown_dimension": breakdown_dimension,
                    "current_period": {"start": current_start, "end": current_end},
                    "previous_period": {"start": previous_start, "end": previous_end},
                    "drivers": drivers,
                }

            _audit_log("compare_metric_periods", started, "ok", metric=metric)
            return _format_json(payload)
        except Exception as exc:
            _audit_log("compare_metric_periods", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def diagnose_margin_leakage(
        dimension: str = "channel_name",
        start_date: str | None = None,
        end_date: str | None = None,
    ) -> str:
        """Decompose Gross-to-Net Revenue & Margin Leakage by channel, category, or region.

        Args:
            dimension: Grouping dimension ("channel_name", "category", or "region").
            start_date: Optional start date (YYYY-MM-DD).
            end_date: Optional end date (YYYY-MM-DD).
        """
        started = time.perf_counter()
        allowed_dims = {"channel_name", "category", "region", "channel_type"}
        if dimension not in allowed_dims:
            return _format_json(
                {"error": f"Invalid dimension '{dimension}'. Allowed: {sorted(allowed_dims)}"}
            )

        table_ref = (
            "`fct_order_items`" if wh.backend == "bigquery" else "main_marts.fct_order_items"
        )
        where_parts: list[str] = []
        if start_date:
            safe_s = start_date.replace("'", "''")
            where_parts.append(f"order_date >= date '{safe_s}'")
        if end_date:
            safe_e = end_date.replace("'", "''")
            where_parts.append(f"order_date <= date '{safe_e}'")
        where_sql = f"where {' and '.join(where_parts)}" if where_parts else ""

        sql = f"""
        select
            {dimension},
            round(sum(gross_merchandise_value), 2) as gmv,
            round(
                sum(case when is_completed = 0 then gross_merchandise_value else 0 end), 2
            ) as cancelled_gmv,
            round(sum(discount_amount), 2) as discounts,
            round(sum(refund_amount), 2) as return_refunds,
            round(sum(net_revenue), 2) as net_revenue,
            round(sum(total_cogs), 2) as total_cogs,
            round(sum(gross_profit), 2) as gross_profit,
            round(sum(channel_commission), 2) as channel_commissions,
            round(sum(shipping_subsidy), 2) as shipping_subsidies,
            round(sum(contribution_margin), 2) as contribution_margin,
            round(
                case when sum(net_revenue) > 0
                then (sum(gross_profit) / sum(net_revenue)) * 100.0
                else 0.0 end, 2
            ) as gross_margin_pct,
            round(
                case when sum(net_revenue) > 0
                then (sum(contribution_margin) / sum(net_revenue)) * 100.0
                else 0.0 end, 2
            ) as contribution_margin_pct,
            round(
                case when sum(case when is_completed = 1 then quantity else 0 end) > 0
                then (
                    sum(returned_quantity)
                    / cast(sum(case when is_completed = 1 then quantity else 0 end) as double)
                ) * 100.0
                else 0.0 end, 2
            ) as return_rate_pct
        from {table_ref}
        {where_sql}
        group by {dimension}
        order by contribution_margin_pct asc
        """
        try:
            rows = wh.execute(sql)
            _audit_log(
                "diagnose_margin_leakage",
                started,
                "ok",
                dimension=dimension,
                row_count=len(rows),
            )
            return _format_json(
                {
                    "dimension": dimension,
                    "period": {"start_date": start_date, "end_date": end_date},
                    "waterfall_rows": rows,
                    "interpretation_note": (
                        "Rows are sorted by lowest contribution_margin_pct first to spotlight "
                        "the highest margin leakage segments."
                    ),
                }
            )
        except Exception as exc:
            _audit_log("diagnose_margin_leakage", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def analyze_stockout_risk(
        risk_tiers: list[str] | None = None,
        category: str | None = None,
        limit: int = 15,
    ) -> str:
        """Identify high-velocity SKUs at risk of stockout on the latest inventory snapshot.

        Returns Days of Inventory on Hand (DOH), supplier lead time, projected lost revenue (R$),
        and recommended reorder quantities.
        """
        started = time.perf_counter()
        tiers = risk_tiers or ["critical", "warning"]
        valid_tiers = {"critical", "warning", "healthy"}
        if any(t not in valid_tiers for t in tiers):
            return _format_json(
                {"error": f"Invalid risk tier. Allowed: {sorted(valid_tiers)}"}
            )

        table_ref = (
            "`fct_daily_inventory`"
            if wh.backend == "bigquery"
            else "main_marts.fct_daily_inventory"
        )
        tier_list = ", ".join(f"'{t}'" for t in tiers)
        cat_filter = ""
        if category:
            safe_cat = category.replace("'", "''")
            cat_filter = f"and category = '{safe_cat}'"

        safe_limit = max(1, min(int(limit), 50))
        sql = f"""
        with latest as (
            select max(snapshot_date) as max_date from {table_ref}
        )
        select
            i.snapshot_date,
            i.sku,
            i.product_name,
            i.category,
            i.warehouse_region,
            i.on_hand_units,
            i.in_transit_units,
            i.avg_daily_units_14d,
            i.days_of_inventory_on_hand,
            i.supplier_lead_time_days,
            i.stockout_risk_tier,
            i.projected_shortfall_units,
            i.stockout_revenue_at_risk,
            i.recommended_reorder_units
        from {table_ref} as i
        inner join latest as l
            on i.snapshot_date = l.max_date
        where i.stockout_risk_tier in ({tier_list})
        {cat_filter}
        order by i.stockout_revenue_at_risk desc, i.days_of_inventory_on_hand asc
        limit {safe_limit}
        """
        try:
            rows = wh.execute(sql)
            total_risk = round(sum(float(r["stockout_revenue_at_risk"]) for r in rows), 2)
            _audit_log(
                "analyze_stockout_risk",
                started,
                "ok",
                sku_count=len(rows),
                total_revenue_at_risk=total_risk,
            )
            return _format_json(
                {
                    "risk_tiers": tiers,
                    "sku_count": len(rows),
                    "total_stockout_revenue_at_risk": total_risk,
                    "at_risk_skus": rows,
                }
            )
        except Exception as exc:
            _audit_log("analyze_stockout_risk", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def audit_quarantined_records(limit: int = 50) -> str:
        """Inspect Write-Audit-Publish (WAP) records quarantined before publishing marts."""
        started = time.perf_counter()
        table_ref = (
            "`mart_quarantine_records`"
            if wh.backend == "bigquery"
            else "main_marts.mart_quarantine_records"
        )
        safe_limit = max(1, min(int(limit), 200))
        summary_sql = f"""
        select
            source_table,
            rejection_reason,
            count(*) as rejected_count
        from {table_ref}
        group by source_table, rejection_reason
        order by rejected_count desc
        """
        detail_sql = f"""
        select
            source_table,
            record_id,
            rejection_reason,
            event_date,
            numeric_value,
            detected_at
        from {table_ref}
        order by event_date desc, source_table asc
        limit {safe_limit}
        """
        try:
            summary_rows = wh.execute(summary_sql)
            detail_rows = wh.execute(detail_sql)
            total = sum(int(r["rejected_count"]) for r in summary_rows)
            _audit_log("audit_quarantined_records", started, "ok", total_quarantined=total)
            return _format_json(
                {
                    "total_quarantined_records": total,
                    "summary_by_reason": summary_rows,
                    "sample_records": detail_rows,
                }
            )
        except Exception as exc:
            _audit_log("audit_quarantined_records", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def inspect_metric_lineage(metric_name: str) -> str:
        """Inspect upstream dbt DAG lineage and Data Contract enforcement for a governed metric."""
        started = time.perf_counter()
        try:
            lineage = reg.get_lineage(metric_name)
            _audit_log("inspect_metric_lineage", started, "ok", metric=metric_name)
            return _format_json(lineage)
        except Exception as exc:
            _audit_log("inspect_metric_lineage", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    @server.tool()
    def run_governed_sql(sql: str) -> str:
        """Execute a read-only SQL query against approved dbt marts tables (AST-guarded).

        Blocked automatically: DML/DDL, multi-statements, file functions, non-marts tables.
        Hard row limit is enforced automatically.
        """
        started = time.perf_counter()
        dialect = "bigquery" if wh.backend == "bigquery" else "duckdb"
        try:
            safe_sql = validate_and_rewrite_sql(
                sql,
                max_rows=cfg.mcp_max_sql_rows,
                dialect=dialect,
            )
            rows = wh.execute(safe_sql)
            _audit_log("run_governed_sql", started, "ok", row_count=len(rows))
            return _format_json(
                {
                    "row_count": len(rows),
                    "executed_sql": safe_sql,
                    "rows": rows,
                }
            )
        except SQLGuardrailError as exc:
            _audit_log("run_governed_sql", started, "blocked", reason=str(exc))
            return _format_json({"blocked": True, "reason": str(exc)})
        except Exception as exc:
            _audit_log("run_governed_sql", started, "error", error=str(exc))
            return _format_json({"error": str(exc)})

    # ------------------------------------------------------------------
    # RESOURCES
    # ------------------------------------------------------------------

    @server.resource("semantic://catalog/metrics")
    def resource_metrics_catalog() -> str:
        """Full JSON catalog of all governed dbt semantic metrics."""
        return _format_json({"metrics": reg.list_metrics()})

    @server.resource("semantic://catalog/glossary")
    def resource_business_glossary() -> str:
        """Executive glossary resolving common omnichannel metric disputes."""
        glossary = {
            "GMV_vs_Net_Revenue": (
                "GMV measures gross item value at list price across all orders (including "
                "cancelled orders and pre-discount prices). Net Revenue is the Finance metric "
                "counting only completed orders minus promotional discounts and return refunds."
            ),
            "Gross_Margin_vs_Contribution_Margin": (
                "Gross Margin = (Net Revenue - Net COGS) / Net Revenue. "
                "Contribution Margin further deducts channel commissions (e.g., 16.5% Marketplace "
                "take rate) and shipping subsidies — revealing true channel profitability."
            ),
            "Semi_Additive_Inventory_Metrics": (
                "stockout_revenue_at_risk and inventory_on_hand_value are periodic snapshots "
                "and must NEVER be summed across multiple days. "
                "Always query the latest snapshot_date."
            ),
        }
        return _format_json(glossary)

    @server.resource("semantic://governance/health")
    def resource_governance_health() -> str:
        """Current dbt build health, semantic model counts, and warehouse table inventory."""
        health = reg.get_governance_health()
        try:
            health["warehouse_backend"] = wh.backend
            health["warehouse_tables"] = wh.list_tables()
        except Exception as exc:
            health["warehouse_error"] = str(exc)
        return _format_json(health)

    # ------------------------------------------------------------------
    # PROMPTS
    # ------------------------------------------------------------------

    @server.prompt()
    def executive_margin_review(period_label: str = "last 30 days") -> str:
        """Minto Pyramid executive briefing prompt for omnichannel margin & return review."""
        return (
            f"You are a Staff Analytics Engineer briefing the CFO and VP of Merchandising "
            f"on omnichannel margin performance for the {period_label}.\n"
            "Follow these steps strictly using the governed MCP tools:\n"
            "1. Call `diagnose_margin_leakage(dimension='channel_name')` and "
            "`diagnose_margin_leakage(dimension='category')`.\n"
            "2. Call `compare_metric_periods` for `contribution_margin_pct` and `return_rate_pct` "
            "comparing the last 30 days against the prior 30 days.\n"
            "3. Present your findings using the Minto Pyramid (Executive Conclusion first, "
            "followed by quantified R$ leakage drivers and 3 prioritized actions).\n"
            "Never confuse GMV with Net Revenue."
        )

    @server.prompt()
    def stockout_war_room(category: str = "all") -> str:
        """Operational Supply Chain war-room prompt prioritizing SKU replenishment."""
        cat_arg = f"category='{category}'" if category != "all" else "no category filter"
        return (
            f"You are leading the weekly Supply Chain Stockout War Room ({cat_arg}).\n"
            "1. Call `analyze_stockout_risk` for `critical` and `warning` tiers.\n"
            "2. Call `query_metric` for `inventory_on_hand_value` by `category` to check "
            "working capital concentration.\n"
            "3. Produce an immediate purchase-order priority table ranked by "
            "`stockout_revenue_at_risk` with exact `recommended_reorder_units`."
        )

    return server
