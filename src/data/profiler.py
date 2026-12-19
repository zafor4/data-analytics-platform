"""Task A3 — Data quality profiling, IQR outlier analysis, and data cleaning pipeline.

Reports missing value percentages, exact duplicate rows, IQR-based outlier counts,
and column-level summary statistics. Implements deterministic, documented data
cleaning steps (date parsing, category standardization, missing imputation,
deduplication, and IQR outlier flagging) and exposes a before/after quality report
for the dashboard's Data Quality Summary Card.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd


@dataclass
class ColumnQualityStats:
    """Column-level quality and summary metrics."""

    column: str
    dtype: str
    missing_count: int
    missing_pct: float
    unique_count: int
    outlier_count_iqr: int = 0
    outlier_pct_iqr: float = 0.0
    mean: float | None = None
    std: float | None = None
    min_val: Any = None
    q25: float | None = None
    median: float | None = None
    q75: float | None = None
    max_val: Any = None


@dataclass
class DataQualityReport:
    """Dataset-level profiling summary for UI cards and report tables."""

    row_count: int
    column_count: int
    duplicate_rows: int
    duplicate_pct: float
    total_missing_cells: int
    total_missing_pct: float
    total_iqr_outlier_cells: int
    completeness_score_pct: float
    column_stats: List[ColumnQualityStats] = field(default_factory=list)
    cleaning_steps_applied: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize quality report to a dictionary."""
        return asdict(self)

    def to_dataframe(self) -> pd.DataFrame:
        """Return column-level quality stats as a tidy DataFrame."""
        return pd.DataFrame([asdict(c) for c in self.column_stats])


def detect_iqr_outliers_mask(series: pd.Series, multiplier: float = 1.5) -> pd.Series:
    """Return a boolean mask marking IQR outliers for a numeric Series."""
    numeric = pd.to_numeric(series, errors="coerce")
    q1 = numeric.quantile(0.25)
    q3 = numeric.quantile(0.75)
    iqr = q3 - q1
    if pd.isna(iqr) or iqr == 0:
        return pd.Series(False, index=series.index)
    lower = q1 - multiplier * iqr
    upper = q3 + multiplier * iqr
    return (numeric < lower) | (numeric > upper)


def profile_dataframe(
    df: pd.DataFrame,
    cleaning_steps: List[str] | None = None,
) -> DataQualityReport:
    """Profile a DataFrame for missing values, duplicates, IQR outliers, and stats."""
    n_rows = len(df)
    n_cols = len(df.columns)
    total_cells = max(n_rows * n_cols, 1)

    duplicate_rows = int(df.duplicated().sum())
    duplicate_pct = round((duplicate_rows / n_rows * 100.0) if n_rows else 0.0, 2)
    total_missing_cells = int(df.isna().sum().sum())
    total_missing_pct = round(total_missing_cells / total_cells * 100.0, 3)
    completeness_score_pct = round(100.0 - total_missing_pct, 2)

    col_stats: List[ColumnQualityStats] = []
    total_outliers = 0

    for col in df.columns:
        s = df[col]
        miss_cnt = int(s.isna().sum())
        miss_pct = round((miss_cnt / n_rows * 100.0) if n_rows else 0.0, 2)
        uniq_cnt = int(s.nunique(dropna=True))

        stat = ColumnQualityStats(
            column=col,
            dtype=str(s.dtype),
            missing_count=miss_cnt,
            missing_pct=miss_pct,
            unique_count=uniq_cnt,
        )

        if pd.api.types.is_numeric_dtype(s) and not pd.api.types.is_bool_dtype(s):
            non_null = s.dropna()
            if len(non_null) > 0:
                out_mask = detect_iqr_outliers_mask(s)
                out_cnt = int(out_mask.sum())
                total_outliers += out_cnt
                stat.outlier_count_iqr = out_cnt
                stat.outlier_pct_iqr = round((out_cnt / n_rows * 100.0) if n_rows else 0.0, 2)
                stat.mean = round(float(non_null.mean()), 3)
                stat.std = round(float(non_null.std()), 3)
                stat.min_val = round(float(non_null.min()), 3)
                stat.q25 = round(float(non_null.quantile(0.25)), 3)
                stat.median = round(float(non_null.median()), 3)
                stat.q75 = round(float(non_null.quantile(0.75)), 3)
                stat.max_val = round(float(non_null.max()), 3)
        elif pd.api.types.is_datetime64_any_dtype(s):
            non_null = s.dropna()
            if len(non_null) > 0:
                stat.min_val = non_null.min().strftime("%Y-%m-%d")
                stat.max_val = non_null.max().strftime("%Y-%m-%d")

        col_stats.append(stat)

    return DataQualityReport(
        row_count=n_rows,
        column_count=n_cols,
        duplicate_rows=duplicate_rows,
        duplicate_pct=duplicate_pct,
        total_missing_cells=total_missing_cells,
        total_missing_pct=total_missing_pct,
        total_iqr_outlier_cells=total_outliers,
        completeness_score_pct=completeness_score_pct,
        column_stats=col_stats,
        cleaning_steps_applied=cleaning_steps or [],
    )


def clean_ecommerce_dataframe(raw_df: pd.DataFrame) -> Tuple[pd.DataFrame, List[str]]:
    """Apply documented cleaning transformations to the raw e-commerce dataset.

    Cleaning steps:
    1. Exact deduplication (removes duplicate order rows).
    2. Strict datetime parsing for order_date and ship_date + derived calendar fields.
    3. Category standardization (trim whitespace, normalize title case, preserve acronyms).
    4. Domain-aware missing value handling (median shipping_cost, 0.0 discount, mode segment).
    5. IQR outlier flagging across financial columns (sales, profit, discount) while
       preserving genuine high-value/deep-loss records for anomaly investigation.
    6. Memory-efficient dtype optimization (category & compact numeric types).
    """
    df = raw_df.copy()
    steps: List[str] = []

    # Step 1: Remove exact duplicate rows
    before_dups = len(df)
    df = df.drop_duplicates().reset_index(drop=True)
    removed_dups = before_dups - len(df)
    steps.append(f"Deduplication: removed {removed_dups:,} exact duplicate rows.")

    # Step 2: Strict date parsing and derived temporal features
    df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
    df["ship_date"] = pd.to_datetime(df["ship_date"], errors="coerce")
    invalid_dates = int(df["order_date"].isna().sum())
    if invalid_dates > 0:
        df = df.dropna(subset=["order_date"]).reset_index(drop=True)
    df["ship_date"] = df["ship_date"].fillna(df["order_date"] + pd.to_timedelta(3, unit="D"))
    df["order_year"] = df["order_date"].dt.year.astype("int16")
    df["order_month"] = df["order_date"].dt.strftime("%Y-%m")
    df["delivery_days"] = (
        (df["ship_date"] - df["order_date"]).dt.days.clip(lower=0, upper=30).astype("int16")
    )
    steps.append(
        "Date parsing: parsed order_date & ship_date to datetime64 and derived "
        "order_year, order_month, and delivery_days."
    )

    # Step 3: Category standardization
    canonical_title_cols = [
        "ship_mode",
        "customer_segment",
        "country",
        "product_category",
        "sub_category",
    ]
    for col in canonical_title_cols:
        if col in df.columns:
            cleaned = df[col].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
            df[col] = cleaned.str.title()

    if "region" in df.columns:
        region_clean = df["region"].astype("string").str.strip()
        acronym_fix = {"Latam": "LATAM", "Emea": "EMEA", "Apac": "APAC"}
        df["region"] = region_clean.str.title().replace(acronym_fix)

    steps.append(
        "Category standardization: stripped whitespace and normalized casing across "
        "ship_mode, customer_segment, country, region, product_category, and sub_category."
    )

    # Step 4: Missing value imputation
    missing_handled = 0
    if df["customer_segment"].isna().any():
        mode_seg = df["customer_segment"].mode(dropna=True)[0]
        cnt = int(df["customer_segment"].isna().sum())
        df["customer_segment"] = df["customer_segment"].fillna(mode_seg)
        missing_handled += cnt
    if df["discount"].isna().any():
        cnt = int(df["discount"].isna().sum())
        df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0.0)
        missing_handled += cnt
    if df["shipping_cost"].isna().any():
        cnt = int(df["shipping_cost"].isna().sum())
        med_ship = float(pd.to_numeric(df["shipping_cost"], errors="coerce").median())
        df["shipping_cost"] = pd.to_numeric(df["shipping_cost"], errors="coerce").fillna(med_ship)
        missing_handled += cnt

    # Ensure numeric columns have valid dtypes and domain bounds
    df["sales"] = pd.to_numeric(df["sales"], errors="coerce").fillna(0.0).clip(lower=0.0)
    df["profit"] = pd.to_numeric(df["profit"], errors="coerce").fillna(0.0)
    df["quantity"] = pd.to_numeric(df["quantity"], errors="coerce").fillna(1).clip(lower=1).astype("int32")
    df["discount"] = pd.to_numeric(df["discount"], errors="coerce").fillna(0.0).clip(lower=0.0, upper=0.95)
    df["shipping_cost"] = pd.to_numeric(df["shipping_cost"], errors="coerce").fillna(0.0).clip(lower=0.0)

    # Derived financial KPI: profit margin (%)
    df["profit_margin_pct"] = np.where(
        df["sales"] > 0,
        np.round((df["profit"] / df["sales"]) * 100.0, 2),
        0.0,
    )
    steps.append(
        f"Missing value handling: imputed {missing_handled:,} missing values "
        "(mode for customer_segment, 0.0 for discount, median for shipping_cost) "
        "and computed profit_margin_pct."
    )

    # Step 5: IQR outlier flagging (preserves business anomalies while tagging them)
    outlier_mask = (
        detect_iqr_outliers_mask(df["sales"])
        | detect_iqr_outliers_mask(df["profit"])
        | detect_iqr_outliers_mask(df["discount"])
    )
    df["is_outlier"] = outlier_mask.astype(bool)
    steps.append(
        f"Outlier handling (IQR method): flagged {int(outlier_mask.sum()):,} financial outlier rows "
        "in `is_outlier` while preserving records for anomaly inspection."
    )

    # Step 6: Optimize column dtypes for in-memory performance
    for cat_col in ["ship_mode", "customer_segment", "country", "region", "product_category", "sub_category"]:
        df[cat_col] = df[cat_col].astype("category")
    for float_col in ["sales", "discount", "profit", "shipping_cost", "profit_margin_pct"]:
        df[float_col] = df[float_col].astype("float64")

    return df, steps
