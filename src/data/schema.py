"""Task A1 — Structured schema inspection and serialization for LLM context injection.

Extracts column names, data types, unique value counts, null counts/percentages,
numeric ranges, and representative sample values into typed dataclasses that
serialize cleanly to JSON for Task B prompt engineering.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional

import pandas as pd

from src.config import COLUMN_DESCRIPTIONS, DATASET_BUSINESS_CONTEXT, DATASET_NAME


@dataclass
class ColumnSchema:
    """Metadata and statistical summary for a single dataset column."""

    name: str
    dtype: str
    logical_type: str
    unique_count: int
    null_count: int
    null_pct: float
    sample_values: List[Any] = field(default_factory=list)
    description: str = ""
    min_value: Optional[Any] = None
    max_value: Optional[Any] = None
    mean_value: Optional[float] = None


@dataclass
class DatasetSchema:
    """Structured dataset schema passed to LLM prompts and documented in reports."""

    dataset_name: str
    business_context: str
    row_count: int
    column_count: int
    memory_mb: float
    columns: List[ColumnSchema] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert schema dataclass to a JSON-serializable dictionary."""
        return asdict(self)

    def to_json(self, indent: int = 2) -> str:
        """Serialize schema to a formatted JSON string."""
        return json.dumps(self.to_dict(), indent=indent, default=str)

    def column_names(self) -> List[str]:
        """Return ordered list of column names."""
        return [c.name for c in self.columns]

    def to_llm_prompt_block(self) -> str:
        """Render a concise, token-efficient schema summary for system prompts."""
        lines = [
            f"Dataset: {self.dataset_name}",
            f"Rows: {self.row_count:,} | Columns: {self.column_count}",
            f"Business Context: {self.business_context}",
            "",
            "Columns:",
        ]
        for col in self.columns:
            samples_str = ", ".join(repr(v) for v in col.sample_values[:5])
            range_str = ""
            if col.min_value is not None and col.max_value is not None:
                range_str = f" | range=[{col.min_value}, {col.max_value}]"
            lines.append(
                f"- `{col.name}` ({col.logical_type}, dtype={col.dtype}, "
                f"unique={col.unique_count:,}, nulls={col.null_count:,}){range_str}: "
                f"{col.description} Samples: [{samples_str}]"
            )
        return "\n".join(lines)


def _infer_logical_type(series: pd.Series) -> str:
    """Classify a pandas Series into a high-level analytical type."""
    if pd.api.types.is_bool_dtype(series):
        return "boolean"
    if pd.api.types.is_datetime64_any_dtype(series):
        return "datetime"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "float"
    if isinstance(series.dtype, pd.CategoricalDtype) or series.nunique(dropna=True) <= 50:
        return "categorical"
    return "text"


def _clean_scalar(val: Any) -> Any:
    """Convert numpy/pandas scalars to native Python JSON-safe primitives."""
    if pd.isna(val):
        return None
    if isinstance(val, pd.Timestamp):
        return val.strftime("%Y-%m-%d")
    if hasattr(val, "item"):
        val = val.item()
    if isinstance(val, float):
        return round(val, 4)
    return val


def extract_schema(
    df: pd.DataFrame,
    dataset_name: str = DATASET_NAME,
    business_context: str = DATASET_BUSINESS_CONTEXT,
    descriptions: Optional[Dict[str, str]] = None,
    max_samples: int = 5,
) -> DatasetSchema:
    """Inspect a DataFrame and return a structured DatasetSchema dataclass."""
    desc_map = descriptions or COLUMN_DESCRIPTIONS
    row_count = len(df)
    memory_mb = round(float(df.memory_usage(deep=True).sum()) / (1024 * 1024), 3)

    columns_meta: List[ColumnSchema] = []
    for col_name in df.columns:
        series = df[col_name]
        logical_type = _infer_logical_type(series)
        null_count = int(series.isna().sum())
        null_pct = round((null_count / row_count * 100.0) if row_count else 0.0, 2)
        unique_count = int(series.nunique(dropna=True))

        non_null = series.dropna()
        if len(non_null) > 0:
            if logical_type in {"categorical", "boolean"}:
                raw_samples = non_null.value_counts().head(max_samples).index.tolist()
            else:
                raw_samples = non_null.drop_duplicates().head(max_samples).tolist()
            sample_values = [_clean_scalar(v) for v in raw_samples]
        else:
            sample_values = []

        min_val = None
        max_val = None
        mean_val = None
        if logical_type in {"integer", "float"} and len(non_null) > 0:
            min_val = _clean_scalar(non_null.min())
            max_val = _clean_scalar(non_null.max())
            mean_val = _clean_scalar(float(non_null.mean()))
        elif logical_type == "datetime" and len(non_null) > 0:
            min_val = _clean_scalar(non_null.min())
            max_val = _clean_scalar(non_null.max())

        columns_meta.append(
            ColumnSchema(
                name=col_name,
                dtype=str(series.dtype),
                logical_type=logical_type,
                unique_count=unique_count,
                null_count=null_count,
                null_pct=null_pct,
                sample_values=sample_values,
                description=desc_map.get(col_name, f"Column '{col_name}' ({logical_type})."),
                min_value=min_val,
                max_value=max_val,
                mean_value=mean_val,
            )
        )

    return DatasetSchema(
        dataset_name=dataset_name,
        business_context=business_context,
        row_count=row_count,
        column_count=len(df.columns),
        memory_mb=memory_mb,
        columns=columns_meta,
    )
