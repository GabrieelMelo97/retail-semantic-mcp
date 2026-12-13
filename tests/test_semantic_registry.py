"""Tests for dbt Semantic Layer YAML registry and manifest lineage tracing."""

from __future__ import annotations

import pytest

from retail_semantic_mcp.config import get_settings
from retail_semantic_mcp.semantic.registry import SemanticRegistry


def test_registry_loads_semantic_models_and_metrics() -> None:
    settings = get_settings()
    reg = SemanticRegistry(settings.resolved_dbt_project_dir)

    assert "order_items_economics" in reg.semantic_models
    assert "daily_inventory_health" in reg.semantic_models
    assert len(reg.metrics) >= 12
    assert reg.get_metric("gross_margin_pct").metric_type == "ratio"
    assert reg.get_metric("stockout_revenue_at_risk").semi_additive is True


def test_unknown_metric_raises_helpful_error() -> None:
    settings = get_settings()
    reg = SemanticRegistry(settings.resolved_dbt_project_dir)
    with pytest.raises(KeyError, match="Unknown metric"):
        reg.get_metric("nonexistent_kpi")


def test_metric_lineage_reads_dbt_manifest() -> None:
    settings = get_settings()
    reg = SemanticRegistry(settings.resolved_dbt_project_dir)
    lineage = reg.get_lineage("net_revenue")

    assert lineage["backing_dbt_model"] == "fct_order_items"
    if lineage["manifest_loaded"]:
        names = {n["name"] for n in lineage["upstream_nodes"]}
        assert "fct_order_items" in names
        assert "int_order_item_economics" in names
        assert "stg_orders" in names
