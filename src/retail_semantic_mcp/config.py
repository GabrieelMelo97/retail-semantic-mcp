"""Centralized environment-driven configuration for local DuckDB and GCP BigQuery parity."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: Literal["local", "dev", "prod"] = "local"
    warehouse_backend: Literal["duckdb", "bigquery"] = "duckdb"

    project_root: Path = Field(
        default_factory=lambda: Path(__file__).resolve().parents[2],
    )
    duckdb_path: Path = Path("data/warehouse/retail_semantic.duckdb")
    raw_data_dir: Path = Path("data/raw")
    dbt_project_dir: Path = Path("dbt_project")

    # GCP BigQuery settings
    gcp_project_id: str = "your-gcp-project-id"
    gcp_region: str = "us-central1"
    bq_dataset_marts: str = "retail_marts"
    bq_max_bytes_billed: int = 1_073_741_824  # 1 GiB FinOps guard

    # MCP Server settings
    mcp_transport: Literal["stdio", "streamable-http"] = "stdio"
    mcp_host: str = "0.0.0.0"
    mcp_port: int = 8080
    mcp_max_sql_rows: int = 200
    log_level: str = "INFO"

    def resolve_path(self, path: Path) -> Path:
        """Resolve relative paths against project_root."""
        return path if path.is_absolute() else (self.project_root / path)

    @property
    def resolved_duckdb_path(self) -> Path:
        return self.resolve_path(self.duckdb_path)

    @property
    def resolved_raw_data_dir(self) -> Path:
        return self.resolve_path(self.raw_data_dir)

    @property
    def resolved_dbt_project_dir(self) -> Path:
        return self.resolve_path(self.dbt_project_dir)


def get_settings() -> Settings:
    """Return a fresh Settings instance."""
    return Settings()
