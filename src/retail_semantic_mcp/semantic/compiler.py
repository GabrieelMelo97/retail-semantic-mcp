"""Deterministic Semantic SQL Compiler translating governed dbt metrics into safe SQL."""

from __future__ import annotations

from dataclasses import dataclass

from retail_semantic_mcp.semantic.registry import (
    MetricDefinition,
    SemanticModelDefinition,
    SemanticRegistry,
)

VALID_TIME_GRAINS = {"day", "week", "month"}


@dataclass(frozen=True)
class SemanticQueryResult:
    """Compiled SQL and metadata for a governed semantic query."""

    sql: str
    semantic_model: str
    metrics: list[str]
    dimensions: list[str]
    time_grain: str | None


class SemanticCompiler:
    """Compiles governed metric requests into deterministic, fan-out-safe SQL."""

    def __init__(self, registry: SemanticRegistry, warehouse_backend: str = "duckdb") -> None:
        self.registry = registry
        self.warehouse_backend = warehouse_backend

    def _qualify_table(self, dbt_model: str) -> str:
        if self.warehouse_backend == "bigquery":
            return f"`{dbt_model}`"
        return f"main_marts.{dbt_model}"

    def _measure_sql(self, sm: SemanticModelDefinition, measure_name: str) -> str:
        measure = sm.measures[measure_name]
        if measure.agg == "sum":
            return f"coalesce(sum({measure.expr}), 0.0)"
        if measure.agg == "count_distinct":
            return f"count(distinct {measure.expr})"
        if measure.agg == "avg":
            return f"avg({measure.expr})"
        if measure.agg == "count":
            return f"count({measure.expr})"
        raise ValueError(f"Unsupported measure aggregation: {measure.agg}")

    def _metric_sql(self, metric: MetricDefinition, sm: SemanticModelDefinition) -> str:
        if metric.metric_type == "simple":
            assert metric.measure is not None
            return f"round({self._measure_sql(sm, metric.measure)}, 2)"

        if metric.metric_type == "ratio":
            assert metric.numerator is not None and metric.denominator is not None
            num_metric = self.registry.get_metric(metric.numerator)
            den_metric = self.registry.get_metric(metric.denominator)
            num_sql = self._measure_sql(sm, num_metric.measure or "")
            den_sql = self._measure_sql(sm, den_metric.measure or "")
            scale = " * 100.0" if metric.unit == "percentage" else ""
            return (
                f"round(case when ({den_sql}) = 0 then 0.0 "
                f"else (({num_sql}) / cast(({den_sql}) as double)){scale} end, 2)"
            )

        raise ValueError(f"Unsupported metric type: {metric.metric_type}")

    def _time_trunc_sql(self, column: str, grain: str) -> str:
        if self.warehouse_backend == "bigquery":
            return f"date_trunc({column}, {grain})"
        return f"cast(date_trunc('{grain}', {column}) as date)"

    @staticmethod
    def _escape_literal(value: str) -> str:
        return value.replace("'", "''")

    def compile_query(
        self,
        metrics: list[str],
        dimensions: list[str] | None = None,
        *,
        time_grain: str | None = None,
        start_date: str | None = None,
        end_date: str | None = None,
        filters: dict[str, str] | None = None,
        order_by_metric: str | None = None,
        limit: int = 100,
    ) -> SemanticQueryResult:
        """Compile a governed semantic query ensuring single-model consistency."""
        if not metrics:
            raise ValueError("At least one metric must be specified.")

        metric_defs = [self.registry.get_metric(m) for m in metrics]
        model_names = {m.semantic_model for m in metric_defs}
        if len(model_names) > 1:
            raise ValueError(
                f"Cannot mix metrics from different semantic models in one query: "
                f"{sorted(model_names)}. Query each semantic model separately."
            )

        sm_name = next(iter(model_names))
        sm = self.registry.get_semantic_model(sm_name)
        dims = list(dimensions or [])

        for dim in dims:
            if dim not in sm.dimensions:
                raise ValueError(
                    f"Dimension '{dim}' is not valid for semantic model '{sm.name}'. "
                    f"Allowed: {sorted(sm.dimensions.keys())}"
                )

        if time_grain and time_grain not in VALID_TIME_GRAINS:
            raise ValueError(
                f"Invalid time_grain '{time_grain}'. Allowed: {sorted(VALID_TIME_GRAINS)}"
            )

        select_parts: list[str] = []
        group_by_parts: list[str] = []

        time_col = sm.agg_time_dimension
        if time_grain:
            trunc_expr = self._time_trunc_sql(time_col, time_grain)
            select_parts.append(f"{trunc_expr} as metric_period")
            group_by_parts.append("metric_period")

        for dim in dims:
            select_parts.append(dim)
            group_by_parts.append(dim)

        for mdef in metric_defs:
            expr = self._metric_sql(mdef, sm)
            select_parts.append(f"{expr} as {mdef.name}")

        where_clauses: list[str] = []
        if start_date:
            where_clauses.append(f"{time_col} >= date '{self._escape_literal(start_date)}'")
        if end_date:
            where_clauses.append(f"{time_col} <= date '{self._escape_literal(end_date)}'")

        # Protect semi-additive inventory metrics when no explicit date filter or snapshot_date dim
        if (
            any(m.semi_additive for m in metric_defs)
            and not start_date
            and not end_date
            and time_col not in dims
            and not time_grain
        ):
            table_ref = self._qualify_table(sm.dbt_model)
            where_clauses.append(f"{time_col} = (select max({time_col}) from {table_ref})")

        for f_dim, f_val in (filters or {}).items():
            if f_dim not in sm.dimensions:
                raise ValueError(
                    f"Filter dimension '{f_dim}' is not valid for semantic model '{sm.name}'."
                )
            where_clauses.append(f"{f_dim} = '{self._escape_literal(str(f_val))}'")

        table_ref = self._qualify_table(sm.dbt_model)
        sql_lines = [
            "select",
            "    " + ",\n    ".join(select_parts),
            f"from {table_ref}",
        ]
        if where_clauses:
            sql_lines.append("where " + "\n  and ".join(where_clauses))
        if group_by_parts:
            sql_lines.append("group by " + ", ".join(group_by_parts))

        order_col = order_by_metric if order_by_metric in metrics else None
        if time_grain:
            sql_lines.append("order by metric_period asc")
        elif order_col:
            sql_lines.append(f"order by {order_col} desc")
        elif dims:
            sql_lines.append(f"order by {metrics[0]} desc")

        safe_limit = max(1, min(int(limit), 200))
        sql_lines.append(f"limit {safe_limit}")

        return SemanticQueryResult(
            sql="\n".join(sql_lines),
            semantic_model=sm.name,
            metrics=metrics,
            dimensions=dims,
            time_grain=time_grain,
        )
