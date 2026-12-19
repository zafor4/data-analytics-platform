"""Unit tests for Task A — Data Layer, Schema Extraction, Profiling, Query Engine, and <500ms Latency."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.data.loader import build_data_backend
from src.data.query_engine import QueryEngine


@pytest.fixture(scope="module")
def backend(tmp_path_factory: pytest.TempPathFactory):
    """Build an isolated in-memory DataBackend for Task A verification."""
    tmp = tmp_path_factory.mktemp("data_layer")
    csv_path = Path(tmp) / "test_ecommerce.csv"
    pq_path = Path(tmp) / "test_ecommerce.parquet"
    be = build_data_backend(raw_csv_path=csv_path, parquet_path=pq_path, force_rebuild=True)
    yield be
    be.close()


def test_a1_schema_extraction_and_json(backend) -> None:
    """Task A1: Verify schema extraction produces complete JSON with samples, nulls, and types."""
    schema = backend.schema
    assert schema.row_count >= 15_000
    assert schema.column_count >= 15
    parsed = json.loads(schema.to_json())
    assert parsed["row_count"] == schema.row_count
    assert len(parsed["columns"]) == schema.column_count
    for col in parsed["columns"]:
        assert "name" in col and "dtype" in col and "unique_count" in col and "null_count" in col
        assert isinstance(col["sample_values"], list)


def test_a3_data_quality_and_cleaning(backend) -> None:
    """Task A3: Verify profiling captures raw issues and cleaning resolves duplicates & missing values."""
    assert backend.raw_quality.duplicate_rows > 0
    assert backend.raw_quality.total_missing_cells > 0
    assert backend.clean_quality.duplicate_rows == 0
    assert backend.clean_quality.total_missing_cells == 0
    assert backend.clean_quality.total_iqr_outlier_cells > 0
    assert len(backend.clean_quality.cleaning_steps_applied) >= 2


def test_a2_five_sample_queries_and_a4_latency(backend) -> None:
    """Task A2 & A4: Run 5 diverse queries across both modes and verify <500ms execution."""
    engine = QueryEngine(backend)

    # 1. Direct aggregation: multi-metric by region
    q1 = engine.direct_aggregation(group_by=["region"], target_column="sales")
    assert len(q1.df) == 5
    assert {"sales_count", "sales_sum", "sales_mean", "sales_min", "sales_max"}.issubset(q1.df.columns)
    assert q1.elapsed_ms < 500.0

    # 2. Direct aggregation: profit by product_category
    q2 = engine.direct_aggregation(group_by=["product_category"], target_column="profit")
    assert len(q2.df) == 3
    assert q2.elapsed_ms < 500.0

    # 3. Filtered query: categorical + range filter
    q3 = engine.filtered_query(
        group_by=["sub_category"],
        target_column="sales",
        categorical_filters={"region": ["North America", "Europe"]},
        range_filters={"order_year": (2022, 2024), "discount": (0.0, 0.3)},
        limit=10,
    )
    assert 0 < len(q3.df) <= 10
    assert q3.elapsed_ms < 500.0

    # 4. Filtered query: multi-column groupby
    q4 = engine.filtered_query(
        group_by=["region", "customer_segment"],
        target_column="profit",
        categorical_filters={"product_category": ["Technology"]},
    )
    assert len(q4.df) > 0
    assert q4.elapsed_ms < 500.0

    # 5. Filtered query: country ranking with high discount filter
    q5 = engine.filtered_query(
        group_by=["country"],
        target_column="profit",
        range_filters={"discount": (0.2, 0.8)},
        order_by_metric="mean",
        descending=False,
        limit=5,
    )
    assert len(q5.df) == 5
    assert q5.elapsed_ms < 500.0
    assert len(engine.query_log) == 5
