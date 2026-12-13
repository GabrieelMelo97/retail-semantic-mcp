"""AST-based SQL guardrails using sqlglot to prevent injection, DML/DDL, and runaway scans."""

from __future__ import annotations

import sqlglot
from sqlglot import exp

ALLOWED_MARTS_TABLES: frozenset[str] = frozenset(
    {
        "fct_order_items",
        "fct_daily_inventory",
        "mart_channel_margin_daily",
        "mart_quarantine_records",
        "dim_products",
        "dim_channels",
    }
)

FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "read_csv",
        "read_csv_auto",
        "read_parquet",
        "read_json",
        "read_json_auto",
        "read_text",
        "glob",
        "copy",
        "attach",
        "detach",
        "pragma",
        "load_aws_credentials",
        "http_get",
    }
)


class SQLGuardrailError(ValueError):
    """Raised when a SQL query violates read-only, allowlist, or safety policies."""


def validate_and_rewrite_sql(
    sql: str,
    *,
    max_rows: int = 200,
    allowed_tables: frozenset[str] = ALLOWED_MARTS_TABLES,
    dialect: str = "duckdb",
) -> str:
    """Validate SQL via AST inspection and enforce a hard LIMIT clause.

    Rules enforced:
    1. Single statement only (blocks semicolon-stacked injection).
    2. Root statement must be a read-only SELECT / UNION (blocks DROP, DELETE, INSERT,
       UPDATE, ALTER, CREATE, COPY, ATTACH, PRAGMA, etc.).
    3. Disallows file-reading or system functions (read_parquet, read_csv, glob, etc.).
    4. Every referenced non-CTE table must be in the approved `marts` allowlist.
    5. Injects or caps LIMIT to `max_rows`.
    """
    stripped = sql.strip()
    if not stripped:
        raise SQLGuardrailError("SQL query cannot be empty.")

    try:
        statements = sqlglot.parse(stripped, read=dialect)
    except sqlglot.errors.ParseError as exc:
        raise SQLGuardrailError(f"Invalid SQL syntax: {exc}") from exc

    statements = [stmt for stmt in statements if stmt is not None]
    if len(statements) != 1:
        raise SQLGuardrailError("Exactly one SQL statement is allowed per request.")

    tree = statements[0]
    if not isinstance(tree, (exp.Select, exp.Union)):
        raise SQLGuardrailError(
            f"Only read-only SELECT queries are permitted; got {type(tree).__name__}."
        )

    # Block any nested DML/DDL/Command expressions
    forbidden_nodes = (
        exp.Insert,
        exp.Update,
        exp.Delete,
        exp.Drop,
        exp.Create,
        exp.Alter,
        exp.Command,
        exp.Copy,
        exp.Merge,
        exp.Pragma,
    )
    for node in tree.walk():
        if isinstance(node, forbidden_nodes):
            raise SQLGuardrailError(
                f"Forbidden SQL operation detected: {type(node).__name__}."
            )

    # Block dangerous DuckDB / file-access functions
    for func in tree.find_all(exp.Anonymous, exp.Func):
        func_name = (func.name or func.sql_name() or "").lower()
        if func_name in FORBIDDEN_FUNCTIONS:
            raise SQLGuardrailError(f"Forbidden SQL function detected: {func_name}.")

    # Collect CTE names so they are not flagged as external tables
    cte_names = {
        cte.alias_or_name.lower()
        for cte in tree.find_all(exp.CTE)
        if cte.alias_or_name
    }

    referenced_tables = [
        table for table in tree.find_all(exp.Table) if table.name
    ]
    if not referenced_tables:
        raise SQLGuardrailError("Query must reference at least one governed marts table.")

    for table in referenced_tables:
        table_name = table.name.lower()
        if table_name in cte_names:
            continue
        if table_name not in allowed_tables:
            raise SQLGuardrailError(
                f"Table '{table.sql()}' is not in the governed marts allowlist: "
                f"{sorted(allowed_tables)}."
            )

    # Enforce or cap LIMIT
    existing_limit = tree.args.get("limit")
    if existing_limit is None:
        tree = tree.limit(max_rows)
    else:
        try:
            limit_expr = existing_limit.expression
            if isinstance(limit_expr, exp.Literal) and limit_expr.is_int:
                requested = int(limit_expr.this)
                if requested > max_rows or requested <= 0:
                    tree = tree.limit(max_rows)
            else:
                tree = tree.limit(max_rows)
        except Exception:
            tree = tree.limit(max_rows)

    return tree.sql(dialect=dialect)
