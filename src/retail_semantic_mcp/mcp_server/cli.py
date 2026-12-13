"""CLI entrypoint for data generation, semantic verification, and running the MCP server."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from retail_semantic_mcp.config import get_settings
from retail_semantic_mcp.data_generator import generate_retail_dataset
from retail_semantic_mcp.logging_utils import get_logger
from retail_semantic_mcp.mcp_server.server import create_mcp_server
from retail_semantic_mcp.semantic.compiler import SemanticCompiler
from retail_semantic_mcp.semantic.registry import SemanticRegistry
from retail_semantic_mcp.warehouse import create_warehouse

logger = get_logger(__name__)


def _cmd_generate_data(seed: int, days: int) -> None:
    settings = get_settings()
    summary = generate_retail_dataset(
        output_dir=settings.resolved_raw_data_dir,
        seed=seed,
        num_days=days,
    )
    print(json.dumps(summary.to_dict(), indent=2))


def _cmd_generate_report(output_path: Path) -> None:
    """Execute governed semantic queries and write an executive markdown report."""
    settings = get_settings()
    wh = create_warehouse(settings)
    reg = SemanticRegistry(settings.resolved_dbt_project_dir)
    compiler = SemanticCompiler(reg, warehouse_backend=wh.backend)

    channel_q = compiler.compile_query(
        metrics=[
            "gmv",
            "net_revenue",
            "gross_margin_pct",
            "contribution_margin_pct",
            "return_rate_pct",
        ],
        dimensions=["channel_name"],
        order_by_metric="net_revenue",
    )
    channel_rows = wh.execute(channel_q.sql)

    category_q = compiler.compile_query(
        metrics=[
            "net_revenue",
            "gross_margin_pct",
            "contribution_margin_pct",
            "return_rate_pct",
        ],
        dimensions=["category"],
        order_by_metric="net_revenue",
    )
    category_rows = wh.execute(category_q.sql)

    stockout_q = compiler.compile_query(
        metrics=["stockout_revenue_at_risk", "inventory_on_hand_value"],
        dimensions=["stockout_risk_tier"],
        order_by_metric="stockout_revenue_at_risk",
    )
    stockout_rows = wh.execute(stockout_q.sql)

    lines = [
        "# Omnichannel Retail Executive Summary (Auto-Generated via Governed Semantic Layer)",
        "",
        "## 1. Channel Unit Economics (180 Days)",
        "",
        "| Channel | GMV (R$) | Net Revenue (R$) | Gross Margin (%) "
        "| Contribution Margin (%) | Return Rate (%) |",
        "| :--- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for r in channel_rows:
        lines.append(
            f"| {r['channel_name']} | {r['gmv']:,.2f} | {r['net_revenue']:,.2f} | "
            f"{r['gross_margin_pct']:.2f}% | {r['contribution_margin_pct']:.2f}% | "
            f"{r['return_rate_pct']:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 2. Category Profitability & Return Pressure",
            "",
            "| Category | Net Revenue (R$) | Gross Margin (%) "
            "| Contribution Margin (%) | Return Rate (%) |",
            "| :--- | ---: | ---: | ---: | ---: |",
        ]
    )
    for r in category_rows:
        lines.append(
            f"| {r['category']} | {r['net_revenue']:,.2f} | {r['gross_margin_pct']:.2f}% | "
            f"{r['contribution_margin_pct']:.2f}% | {r['return_rate_pct']:.2f}% |"
        )

    lines.extend(
        [
            "",
            "## 3. Inventory Health & Stockout Risk (Latest Snapshot)",
            "",
            "| Stockout Risk Tier | Stockout Revenue at Risk (R$) | Inventory On-Hand Value (R$) |",
            "| :--- | ---: | ---: |",
        ]
    )
    for r in stockout_rows:
        lines.append(
            f"| {r['stockout_risk_tier']} | {r['stockout_revenue_at_risk']:,.2f} | "
            f"{r['inventory_on_hand_value']:,.2f} |"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Executive report written to {output_path}")


def _cmd_serve(transport: str | None) -> None:
    settings = get_settings()
    selected_transport = transport or settings.mcp_transport
    server = create_mcp_server(settings)
    logger.info(
        "Starting Retail Semantic Layer MCP Server",
        extra={
            "extra_fields": {
                "transport": selected_transport,
                "warehouse_backend": settings.warehouse_backend,
            }
        },
    )
    if selected_transport == "streamable-http":
        server.run(transport="streamable-http")
    else:
        server.run(transport="stdio")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="retail-mcp",
        description="Omnichannel Retail dbt Semantic Layer & Governed MCP Server CLI",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate-data", help="Generate deterministic retail Parquet dataset")
    gen.add_argument("--seed", type=int, default=42)
    gen.add_argument("--days", type=int, default=180)

    rep = sub.add_parser("report", help="Generate executive markdown summary from semantic layer")
    rep.add_argument("--output", type=Path, default=Path("docs/assets/executive_summary.md"))

    srv = sub.add_parser("serve", help="Run the governed MCP server (stdio or streamable-http)")
    srv.add_argument("--transport", choices=["stdio", "streamable-http"], default=None)

    args = parser.parse_args()
    if args.command == "generate-data":
        _cmd_generate_data(args.seed, args.days)
    elif args.command == "report":
        _cmd_generate_report(args.output)
    elif args.command == "serve":
        _cmd_serve(args.transport)


if __name__ == "__main__":
    main()
