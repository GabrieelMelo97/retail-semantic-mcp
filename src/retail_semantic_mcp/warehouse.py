"""Warehouse abstraction layer providing DuckDB (local) and BigQuery (GCP) parity."""

from __future__ import annotations

from typing import Any, Protocol

import duckdb

from retail_semantic_mcp.config import Settings
from retail_semantic_mcp.logging_utils import get_logger

logger = get_logger(__name__)


class WarehouseAdapter(Protocol):
    """Unified query execution interface for semantic and governed SQL queries."""

    backend: str

    def execute(self, sql: str) -> list[dict[str, Any]]:
        """Execute a read-only SQL query and return a list of row dicts."""
        ...

    def list_tables(self) -> list[str]:
        """Return available table/view names in the analytical warehouse."""
        ...


class DuckDBWarehouse:
    """Local DuckDB read-only warehouse adapter."""

    backend = "duckdb"

    def __init__(self, settings: Settings) -> None:
        self.db_path = settings.resolved_duckdb_path

    def _connect(self) -> duckdb.DuckDBPyConnection:
        if not self.db_path.exists():
            raise FileNotFoundError(
                f"DuckDB warehouse not found at {self.db_path}. "
                "Run data generation and dbt build first."
            )
        return duckdb.connect(str(self.db_path), read_only=True)

    def execute(self, sql: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            cursor = conn.execute(sql)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            return [dict(zip(columns, row, strict=False)) for row in rows]

    def list_tables(self) -> list[str]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                select table_schema || '.' || table_name as full_name
                from information_schema.tables
                where table_schema not in ('information_schema', 'pg_catalog')
                order by 1
                """
            ).fetchall()
            return [r[0] for r in rows]


class BigQueryWarehouse:
    """GCP BigQuery warehouse adapter with FinOps maximum_bytes_billed guard."""

    backend = "bigquery"

    def __init__(self, settings: Settings) -> None:
        self.project_id = settings.gcp_project_id
        self.dataset_marts = settings.bq_dataset_marts
        self.max_bytes_billed = settings.bq_max_bytes_billed

    def execute(self, sql: str) -> list[dict[str, Any]]:
        try:
            from google.cloud import bigquery  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "google-cloud-bigquery is not installed. Install with `uv sync --extra gcp`."
            ) from exc

        client = bigquery.Client(project=self.project_id)
        job_config = bigquery.QueryJobConfig(
            maximum_bytes_billed=self.max_bytes_billed,
            default_dataset=f"{self.project_id}.{self.dataset_marts}",
        )
        job = client.query(sql, job_config=job_config)
        return [dict(row.items()) for row in job.result()]

    def list_tables(self) -> list[str]:
        try:
            from google.cloud import bigquery  # type: ignore[import-untyped]
        except ImportError as exc:
            raise RuntimeError(
                "google-cloud-bigquery is not installed. Install with `uv sync --extra gcp`."
            ) from exc

        client = bigquery.Client(project=self.project_id)
        tables = client.list_tables(f"{self.project_id}.{self.dataset_marts}")
        return [f"{t.dataset_id}.{t.table_id}" for t in tables]


def create_warehouse(settings: Settings) -> WarehouseAdapter:
    """Factory returning the configured warehouse adapter."""
    if settings.warehouse_backend == "bigquery":
        return BigQueryWarehouse(settings)
    return DuckDBWarehouse(settings)
