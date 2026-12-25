"""Task A1 & A4 — High-performance data ingestion, Parquet persistence, and DuckDB/PyArrow backend.

Loads raw CSV data, executes the Task A3 cleaning pipeline, persists a columnar
Parquet artifact for fast cold-starts, registers the PyArrow table in an
in-memory DuckDB instance (zero external DB server), and automatically activates
lazy Parquet scanning if the dataset exceeds 1,000,000 rows (Task A4).
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import NamedTemporaryFile
from threading import Lock
from typing import Optional

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq

from data.prepare_dataset import ensure_raw_dataset
from src.config import (
    LAZY_LOADING_ROW_THRESHOLD,
    PROCESSED_PARQUET_PATH,
    RAW_CSV_PATH,
)
from src.data.profiler import DataQualityReport, clean_ecommerce_dataframe, profile_dataframe
from src.data.schema import DatasetSchema, extract_schema


@dataclass
class DataBackend:
    """Container holding the active in-memory DuckDB connection, Arrow table, DataFrame, and metadata."""

    conn: duckdb.DuckDBPyConnection
    arrow_table: Optional[pa.Table]
    df: pd.DataFrame
    schema: DatasetSchema
    raw_quality: DataQualityReport
    clean_quality: DataQualityReport
    table_name: str = "sales_data"
    storage_mode: str = "in_memory_arrow_duckdb"
    load_time_ms: float = 0.0
    lazy_mode: bool = False
    query_lock: Lock = field(default_factory=Lock, repr=False)

    def close(self) -> None:
        """Close the in-memory DuckDB connection cleanly."""
        try:
            self.conn.close()
        except Exception:
            pass


def build_data_backend(
    raw_csv_path: Path = RAW_CSV_PATH,
    parquet_path: Path = PROCESSED_PARQUET_PATH,
    force_rebuild: bool = False,
) -> DataBackend:
    """Ingest, clean, profile, and load the dataset into an in-memory DuckDB + PyArrow backend.

    If a cached Parquet file already exists (and raw CSV is unchanged), it is still
    accompanied by raw profiling so the Data Quality Summary Card displays accurate
    before-and-after cleaning metrics.
    """
    t0 = time.perf_counter()

    # Ensure raw CSV exists (generates deterministic D1 dataset if not already downloaded)
    ensure_raw_dataset(output_path=raw_csv_path)
    raw_df = pd.read_csv(raw_csv_path, low_memory=False)
    raw_quality = profile_dataframe(raw_df)

    # Run cleaning steps and cache typed Parquet for columnar storage efficiency
    parquet_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df, cleaning_steps = clean_ecommerce_dataframe(raw_df)
    clean_quality = profile_dataframe(clean_df, cleaning_steps=cleaning_steps)

    if clean_df.empty:
        raise ValueError("The dataset contains no valid order dates.")

    # Tie the cache to both the input and the cleaning rules.
    with raw_csv_path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    fingerprint = f"v2:{digest}".encode()
    cached = None
    if not force_rebuild and parquet_path.exists():
        try:
            cached = (pq.read_metadata(parquet_path).metadata or {}).get(b"source")
        except (OSError, pa.ArrowInvalid):
            pass
    if cached != fingerprint:
        table = pa.Table.from_pandas(clean_df, preserve_index=False)
        table = table.replace_schema_metadata({**(table.schema.metadata or {}), b"source": fingerprint})
        with NamedTemporaryFile(dir=parquet_path.parent, delete=False) as tmp:
            temp_path = Path(tmp.name)
        try:
            pq.write_table(table, temp_path, compression="snappy")
            temp_path.replace(parquet_path)
        finally:
            temp_path.unlink(missing_ok=True)

    # Task A4: Switch to lazy Parquet relation when dataset exceeds 1,000,000 rows
    conn = duckdb.connect(database=":memory:")
    parquet_meta = pq.read_metadata(parquet_path)
    row_count = parquet_meta.num_rows
    lazy_mode = row_count > LAZY_LOADING_ROW_THRESHOLD

    if lazy_mode:
        # Lazy out-of-core Parquet view (scans only needed columns/row groups per query)
        conn.read_parquet(str(parquet_path)).create_view("sales_data")
        arrow_table = None
        storage_mode = "lazy_parquet_duckdb_view"
    else:
        arrow_table = pq.read_table(parquet_path)
        conn.register("sales_data", arrow_table)
        storage_mode = "in_memory_arrow_duckdb"

    marker = raw_csv_path.with_suffix(".source")
    source = marker.read_text(encoding="ascii").strip() if marker.exists() else ""
    generated = source == f"sample {digest}"
    if generated:
        name = "Sample sales"
    elif source == f"import {digest}" and "market" in clean_df:
        name = "Superstore import"
    else:
        name = "Local sales"
    years = clean_df["order_year"]
    context = (
        f"{'Synthetic' if generated else 'Local'} retail transactions from "
        f"{years.min()} to {years.max()} across {clean_df['country'].nunique()} countries. "
        "Rows are order lines. Count unique order_id values for orders. "
        "Sales, profit and shipping_cost are in USD. Discount is a fraction. "
        "Overall profit margin is 100 times total profit divided by total sales."
    )
    schema = extract_schema(clean_df, dataset_name=name, business_context=context)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

    return DataBackend(
        conn=conn,
        arrow_table=arrow_table,
        df=clean_df,
        schema=schema,
        raw_quality=raw_quality,
        clean_quality=clean_quality,
        table_name="sales_data",
        storage_mode=storage_mode,
        load_time_ms=elapsed_ms,
        lazy_mode=lazy_mode,
    )
