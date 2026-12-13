"""Tests for deterministic synthetic retail dataset generation and Pandera contracts."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from retail_semantic_mcp.data_generator import generate_retail_dataset


def test_dataset_generation_is_deterministic(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    sum_a = generate_retail_dataset(dir_a, seed=42, num_days=30)
    sum_b = generate_retail_dataset(dir_b, seed=42, num_days=30)

    assert sum_a.orders_raw == sum_b.orders_raw
    assert sum_a.order_items == sum_b.order_items
    assert sum_a.returns == sum_b.returns
    assert sum_a.duplicate_orders_injected == 25
    assert sum_a.quarantine_anomalies_injected == 6

    df_a = pd.read_parquet(dir_a / "order_items.parquet")
    df_b = pd.read_parquet(dir_b / "order_items.parquet")
    pd.testing.assert_frame_equal(df_a, df_b)


def test_duplicate_orders_injected_for_dbt_deduplication(tmp_path: Path) -> None:
    summary = generate_retail_dataset(tmp_path, seed=7, num_days=20)
    orders = pd.read_parquet(tmp_path / "orders.parquet")
    assert len(orders) == summary.orders_raw
    assert orders["order_id"].nunique() == len(orders) - summary.duplicate_orders_injected
