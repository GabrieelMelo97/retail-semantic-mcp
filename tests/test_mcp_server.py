"""End-to-end MCP Eval Suite exercising all MCP Tools, Resources, and Prompts."""

from __future__ import annotations

import json
from typing import Any

import pytest

from retail_semantic_mcp.config import get_settings
from retail_semantic_mcp.mcp_server.server import create_mcp_server


def _extract_text(tool_result: Any) -> str:
    """Extract text payload from MCPServer.call_tool return value."""
    if isinstance(tool_result, tuple):
        content_list = tool_result[0]
    elif hasattr(tool_result, "content"):
        content_list = tool_result.content
    else:
        content_list = tool_result
    return "".join(getattr(item, "text", str(item)) for item in content_list)


@pytest.mark.asyncio
async def test_mcp_server_registers_expected_tools_resources_prompts() -> None:
    server = create_mcp_server(get_settings())
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert {
        "list_metrics",
        "query_metric",
        "compare_metric_periods",
        "diagnose_margin_leakage",
        "analyze_stockout_risk",
        "audit_quarantined_records",
        "inspect_metric_lineage",
        "run_governed_sql",
    }.issubset(tool_names)

    resources = await server.list_resources()
    resource_uris = {str(r.uri) for r in resources}
    assert "semantic://catalog/metrics" in resource_uris
    assert "semantic://catalog/glossary" in resource_uris
    assert "semantic://governance/health" in resource_uris

    prompts = await server.list_prompts()
    prompt_names = {p.name for p in prompts}
    assert {"executive_margin_review", "stockout_war_room"}.issubset(prompt_names)


@pytest.mark.asyncio
async def test_mcp_query_metric_and_margin_leakage_end_to_end() -> None:
    server = create_mcp_server(get_settings())

    raw_metrics = _extract_text(await server.call_tool("list_metrics", {}))
    parsed_metrics = json.loads(raw_metrics)
    assert parsed_metrics["count"] >= 12

    raw_query = _extract_text(
        await server.call_tool(
            "query_metric",
            {
                "metrics": ["gmv", "net_revenue", "contribution_margin_pct"],
                "dimensions": ["channel_name"],
            },
        )
    )
    parsed_query = json.loads(raw_query)
    assert parsed_query["row_count"] == 4
    # Business invariant: Net Revenue must always be <= GMV across all channels
    for row in parsed_query["rows"]:
        assert row["net_revenue"] <= row["gmv"]

    raw_leakage = _extract_text(
        await server.call_tool("diagnose_margin_leakage", {"dimension": "channel_name"})
    )
    parsed_leakage = json.loads(raw_leakage)
    assert len(parsed_leakage["waterfall_rows"]) == 4
    # Marketplace has 16.5% commission + higher subsidies -> lowest contribution margin %
    assert parsed_leakage["waterfall_rows"][0]["channel_name"] == "Marketplace"


@pytest.mark.asyncio
async def test_mcp_stockout_risk_and_period_comparison() -> None:
    server = create_mcp_server(get_settings())

    raw_stock = _extract_text(await server.call_tool("analyze_stockout_risk", {}))
    parsed_stock = json.loads(raw_stock)
    assert parsed_stock["sku_count"] >= 1
    assert parsed_stock["total_stockout_revenue_at_risk"] > 0

    raw_cmp = _extract_text(
        await server.call_tool(
            "compare_metric_periods",
            {
                "metric": "net_revenue",
                "current_start": "2026-11-01",
                "current_end": "2026-11-30",
                "previous_start": "2026-10-01",
                "previous_end": "2026-10-31",
                "breakdown_dimension": "category",
            },
        )
    )
    parsed_cmp = json.loads(raw_cmp)
    assert len(parsed_cmp["drivers"]) == 5


@pytest.mark.asyncio
async def test_mcp_sql_guardrail_blocks_injection_and_allows_marts() -> None:
    server = create_mcp_server(get_settings())

    blocked = json.loads(
        _extract_text(
            await server.call_tool(
                "run_governed_sql",
                {"sql": "DROP TABLE main_marts.fct_order_items"},
            )
        )
    )
    assert blocked["blocked"] is True

    allowed = json.loads(
        _extract_text(
            await server.call_tool(
                "run_governed_sql",
                {
                    "sql": (
                        "SELECT channel_name, count(*) AS cnt "
                        "FROM main_marts.dim_channels GROUP BY 1"
                    )
                },
            )
        )
    )
    assert allowed["row_count"] == 4


@pytest.mark.asyncio
async def test_mcp_audit_quarantined_records() -> None:
    server = create_mcp_server(get_settings())
    payload = json.loads(
        _extract_text(await server.call_tool("audit_quarantined_records", {"limit": 20}))
    )
    assert payload["total_quarantined_records"] == 6
    reasons = {r["rejection_reason"] for r in payload["summary_by_reason"]}
    assert {
        "negative_refund_amount",
        "orphan_order_item_id",
        "negative_on_hand_units",
    }.issubset(reasons)
