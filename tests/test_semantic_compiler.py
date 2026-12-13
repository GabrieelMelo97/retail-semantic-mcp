"""Tests for the deterministic Semantic SQL Compiler."""

from __future__ import annotations

import pytest

from retail_semantic_mcp.config import get_settings
from retail_semantic_mcp.semantic.compiler import SemanticCompiler
from retail_semantic_mcp.semantic.registry import SemanticRegistry


@pytest.fixture
def compiler() -> SemanticCompiler:
    reg = SemanticRegistry(get_settings().resolved_dbt_project_dir)
    return SemanticCompiler(reg, warehouse_backend="duckdb")


def test_compile_ratio_and_simple_metrics_with_time_grain(compiler: SemanticCompiler) -> None:
    res = compiler.compile_query(
        metrics=["net_revenue", "gross_margin_pct", "return_rate_pct"],
        dimensions=["channel_name"],
        time_grain="month",
        start_date="2026-06-01",
        end_date="2026-11-30",
    )
    assert "main_marts.fct_order_items" in res.sql
    assert "date_trunc('month', order_date)" in res.sql
    assert "as gross_margin_pct" in res.sql
    assert "group by metric_period, channel_name" in res.sql


def test_semi_additive_inventory_metric_auto_filters_latest_snapshot(
    compiler: SemanticCompiler,
) -> None:
    res = compiler.compile_query(
        metrics=["stockout_revenue_at_risk"],
        dimensions=["category"],
    )
    assert "snapshot_date = (select max(snapshot_date)" in res.sql


def test_mixing_semantic_models_is_rejected(compiler: SemanticCompiler) -> None:
    with pytest.raises(ValueError, match="Cannot mix metrics from different semantic models"):
        compiler.compile_query(metrics=["net_revenue", "stockout_revenue_at_risk"])


def test_invalid_dimension_is_rejected(compiler: SemanticCompiler) -> None:
    with pytest.raises(ValueError, match="is not valid for semantic model"):
        compiler.compile_query(metrics=["net_revenue"], dimensions=["warehouse_region"])
