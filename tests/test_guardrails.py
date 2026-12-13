"""Tests for SQL AST guardrails preventing injection, DML/DDL, and unauthorized access."""

from __future__ import annotations

import pytest

from retail_semantic_mcp.semantic.guardrails import SQLGuardrailError, validate_and_rewrite_sql


def test_valid_marts_select_gets_limit_injected() -> None:
    sql = "SELECT channel_name, SUM(net_revenue) FROM main_marts.fct_order_items GROUP BY 1"
    rewritten = validate_and_rewrite_sql(sql, max_rows=50)
    assert "LIMIT 50" in rewritten.upper()


def test_excessive_limit_is_capped() -> None:
    sql = "SELECT * FROM main_marts.dim_products LIMIT 5000"
    rewritten = validate_and_rewrite_sql(sql, max_rows=100)
    assert "LIMIT 100" in rewritten.upper()


@pytest.mark.parametrize(
    "bad_sql",
    [
        "DROP TABLE main_marts.fct_order_items",
        "DELETE FROM main_marts.fct_order_items",
        "UPDATE main_marts.dim_products SET list_price = 1",
        "INSERT INTO main_marts.dim_channels VALUES ('x', 'y', 'z', 'r', 0)",
        "SELECT * FROM main_marts.dim_products; DROP TABLE main_marts.fct_order_items",
        "SELECT * FROM read_parquet('data/raw/orders.parquet')",
        "SELECT * FROM main_staging.stg_orders",
        "PRAGMA database_list",
        "",
    ],
)
def test_dangerous_or_unauthorized_sql_is_blocked(bad_sql: str) -> None:
    with pytest.raises(SQLGuardrailError):
        validate_and_rewrite_sql(bad_sql)


def test_cte_referencing_allowed_marts_table_passes() -> None:
    sql = """
    WITH channel_rev AS (
        SELECT channel_name, SUM(net_revenue) AS rev
        FROM main_marts.fct_order_items
        GROUP BY 1
    )
    SELECT channel_name, rev FROM channel_rev ORDER BY rev DESC
    """
    rewritten = validate_and_rewrite_sql(sql, max_rows=25)
    assert "LIMIT 25" in rewritten.upper()
