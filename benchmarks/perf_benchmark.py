"""Task A4 — Reproducible Performance & Memory Benchmark (CSV/pandas vs. Parquet/DuckDB+PyArrow).

Demonstrates sub-500ms filtered aggregation query latency over the full dataset and
generates a Markdown benchmark table ready for Section 5 of the written report.

Usage:
    python benchmarks/perf_benchmark.py
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import PROCESSED_PARQUET_PATH, RAW_CSV_PATH
from src.data.loader import build_data_backend
from src.data.query_engine import QueryEngine


def run_benchmark(n_iterations: int = 20) -> None:
    """Measure file size, cold load time, RAM footprint, and filtered aggregation latency."""
    backend = build_data_backend(force_rebuild=True)
    engine = QueryEngine(backend)

    # 1. File sizes on disk
    csv_kb = RAW_CSV_PATH.stat().st_size / 1024.0
    pq_kb = PROCESSED_PARQUET_PATH.stat().st_size / 1024.0

    # 2. Cold load: CSV -> pandas (raw object dtypes) vs. Parquet -> PyArrow + DuckDB
    t0 = time.perf_counter()
    raw_pd = pd.read_csv(RAW_CSV_PATH, low_memory=False)
    csv_load_ms = (time.perf_counter() - t0) * 1000.0
    raw_mem_mb = raw_pd.memory_usage(deep=True).sum() / (1024 * 1024)

    t1 = time.perf_counter()
    pq_pd = pd.read_parquet(PROCESSED_PARQUET_PATH)
    pq_load_ms = (time.perf_counter() - t1) * 1000.0
    opt_mem_mb = backend.df.memory_usage(deep=True).sum() / (1024 * 1024)
    arrow_mem_mb = backend.arrow_table.nbytes / (1024 * 1024) if backend.arrow_table is not None else 0.0

    # 3. Filtered aggregation latency (20 iterations) using dynamic year bounds
    max_yr = int(backend.df["order_year"].max())
    min_yr = max(int(backend.df["order_year"].min()), max_yr - 2)
    duckdb_times = []
    pandas_times = []
    for _ in range(n_iterations):
        res = engine.filtered_query(
            group_by=["region", "product_category"],
            target_column="sales",
            categorical_filters={"customer_segment": ["Consumer", "Corporate"]},
            range_filters={"order_year": (min_yr, max_yr), "discount": (0.0, 0.35)},
        )
        duckdb_times.append(res.elapsed_ms)

        tp = time.perf_counter()
        sub = pq_pd[
            pq_pd["customer_segment"].isin(["Consumer", "Corporate"])
            & (pq_pd["order_year"] >= min_yr)
            & (pq_pd["order_year"] <= max_yr)
            & (pq_pd["discount"] >= 0.0)
            & (pq_pd["discount"] <= 0.35)
        ]
        _ = sub.groupby(["region", "product_category"], observed=True)["sales"].agg(
            ["count", "sum", "mean", "min", "max"]
        )
        pandas_times.append((time.perf_counter() - tp) * 1000.0)

    duck_avg = sum(duckdb_times) / len(duckdb_times)
    duck_max = max(duckdb_times)
    pd_avg = sum(pandas_times) / len(pandas_times)

    print("\n=== Task A4 Performance & Memory Trade-Off Benchmark ===")
    print(f"Dataset Rows: {len(backend.df):,} | Columns: {len(backend.df.columns)}")
    verdict = "PASS" if duck_max < 500 else "FAIL"
    print(f"Target SLA: < 500.0 ms -> {verdict} (DuckDB+Arrow avg = {duck_avg:.2f} ms, max = {duck_max:.2f} ms)\n")
    print("| Storage / Engine | Disk Size (KB) | Load Time (ms) | In-Memory Footprint (MB) | Filtered Agg Avg (ms) |")
    print("| :--- | :---: | :---: | :---: | :---: |")
    print(f"| Raw CSV + pandas (unoptimized) | {csv_kb:,.1f} | {csv_load_ms:.2f} | {raw_mem_mb:.2f} | {pd_avg:.2f} |")
    print(f"| Snappy Parquet + PyArrow + DuckDB | {pq_kb:,.1f} | {pq_load_ms:.2f} | {arrow_mem_mb:.2f} (Arrow) / {opt_mem_mb:.2f} (pandas) | **{duck_avg:.2f}** |")

    if backend.schema.dataset_name == "Superstore import":
        evidence = {
            "rows": len(backend.df), "columns": len(backend.df.columns),
            "source": RAW_CSV_PATH.with_suffix(".source").read_text().strip(),
            "iterations": n_iterations, "csv_kb": csv_kb, "parquet_kb": pq_kb,
            "csv_ms": csv_load_ms, "parquet_ms": pq_load_ms, "raw_mb": raw_mem_mb,
            "clean_mb": opt_mem_mb, "arrow_mb": arrow_mem_mb,
            "duck_avg": duck_avg, "duck_max": duck_max, "pandas_avg": pd_avg,
        }
        (PROJECT_ROOT / "docs/performance.json").write_text(
            json.dumps(evidence, default=float, indent=2) + "\n", encoding="utf-8"
        )
    backend.close()
    if verdict == "FAIL":
        raise SystemExit(1)


if __name__ == "__main__":
    run_benchmark()
