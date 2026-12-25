"""Task A2 — In-memory Query Engine supporting Direct Aggregation and Filtered Queries.

All queries run against the in-memory DuckDB / PyArrow table (no external DB server)
and return pandas DataFrames with logged execution latency in milliseconds.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

import pandas as pd

from src.data.loader import DataBackend

logger = logging.getLogger(__name__)

ALLOWED_METRICS = ("count", "sum", "mean", "min", "max")


@dataclass
class QueryResult:
    """Structured output returned by every QueryEngine invocation."""

    df: pd.DataFrame
    elapsed_ms: float
    query_mode: str
    sql: str
    row_count: int
    applied_filters: Dict[str, Any] = field(default_factory=dict)


class QueryEngine:
    """Safe, parameterized analytical query engine over the in-memory DuckDB table."""

    def __init__(self, backend: DataBackend) -> None:
        self.backend = backend
        self.valid_columns = set(backend.schema.column_names())
        self.query_log: List[Dict[str, Any]] = []

    def _validate_column(self, col: str) -> str:
        """Ensure referenced identifier exists in the registered dataset schema."""
        if col not in self.valid_columns:
            raise ValueError(f"Unknown column '{col}'. Valid columns: {sorted(self.valid_columns)}")
        return f'"{col}"'

    def _build_where_clause(
        self,
        categorical_filters: Optional[Dict[str, Sequence[Any]]] = None,
        range_filters: Optional[Dict[str, Tuple[Any, Any]]] = None,
    ) -> Tuple[str, List[Any]]:
        """Build a parameterized SQL WHERE clause for categorical and range filters."""
        clauses: List[str] = []
        params: List[Any] = []

        if categorical_filters:
            for col, values in categorical_filters.items():
                if values is None or len(values) == 0:
                    continue
                quoted = self._validate_column(col)
                placeholders = ", ".join(["?"] * len(values))
                clauses.append(f"{quoted} IN ({placeholders})")
                params.extend(list(values))

        if range_filters:
            for col, bounds in range_filters.items():
                if bounds is None:
                    continue
                low, high = bounds
                quoted = self._validate_column(col)
                if low is not None:
                    clauses.append(f"{quoted} >= ?")
                    params.append(low)
                if high is not None:
                    clauses.append(f"{quoted} <= ?")
                    params.append(high)

        if not clauses:
            return "", params
        return "WHERE " + " AND ".join(clauses), params

    def direct_aggregation(
        self,
        group_by: Sequence[str],
        target_column: str,
        metrics: Sequence[str] = ALLOWED_METRICS,
        order_by_metric: Optional[str] = "sum",
        descending: bool = True,
        limit: Optional[int] = None,
    ) -> QueryResult:
        """Mode 1 (Task A2): Direct groupby aggregation with multi-metric output.

        Computes count, sum, mean, min, and max (or a requested subset) over the
        full in-memory table without pre-filtering.
        """
        return self._run_aggregation(
            group_by=group_by,
            target_column=target_column,
            metrics=metrics,
            categorical_filters=None,
            range_filters=None,
            order_by_metric=order_by_metric,
            descending=descending,
            limit=limit,
            query_mode="direct_aggregation",
        )

    def filtered_query(
        self,
        group_by: Sequence[str],
        target_column: str,
        categorical_filters: Optional[Dict[str, Sequence[Any]]] = None,
        range_filters: Optional[Dict[str, Tuple[Any, Any]]] = None,
        metrics: Sequence[str] = ALLOWED_METRICS,
        order_by_metric: Optional[str] = "sum",
        descending: bool = True,
        limit: Optional[int] = None,
    ) -> QueryResult:
        """Mode 2 (Task A2): Apply categorical and range filters before aggregation."""
        return self._run_aggregation(
            group_by=group_by,
            target_column=target_column,
            metrics=metrics,
            categorical_filters=categorical_filters,
            range_filters=range_filters,
            order_by_metric=order_by_metric,
            descending=descending,
            limit=limit,
            query_mode="filtered_query",
        )

    def filter_rows(
        self,
        categorical_filters: Optional[Dict[str, Sequence[Any]]] = None,
        range_filters: Optional[Dict[str, Tuple[Any, Any]]] = None,
    ) -> QueryResult:
        """Return filtered rows as a pandas DataFrame (used by global dashboard filters)."""
        where_sql, params = self._build_where_clause(categorical_filters, range_filters)
        sql = f"SELECT * FROM {self.backend.table_name} {where_sql}".strip()

        t0 = time.perf_counter()
        # Fetch before releasing the shared connection to another Flask request.
        with self.backend.query_lock:
            df = self.backend.conn.execute(sql, params).df()
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        self._record_log("filter_rows", elapsed_ms, len(df))
        return QueryResult(
            df=df,
            elapsed_ms=elapsed_ms,
            query_mode="filter_rows",
            sql=sql,
            row_count=len(df),
            applied_filters={
                "categorical": categorical_filters or {},
                "range": range_filters or {},
            },
        )

    def _run_aggregation(
        self,
        group_by: Sequence[str],
        target_column: str,
        metrics: Sequence[str],
        categorical_filters: Optional[Dict[str, Sequence[Any]]],
        range_filters: Optional[Dict[str, Tuple[Any, Any]]],
        order_by_metric: Optional[str],
        descending: bool,
        limit: Optional[int],
        query_mode: str,
    ) -> QueryResult:
        """Internal DuckDB aggregation builder with latency logging."""
        if not group_by:
            raise ValueError("group_by must contain at least one column.")
        quoted_groups = [self._validate_column(c) for c in group_by]
        quoted_target = self._validate_column(target_column)

        agg_exprs: List[str] = []
        valid_aliases: List[str] = []
        for m in metrics:
            m_lower = m.lower()
            if m_lower not in ALLOWED_METRICS:
                raise ValueError(f"Unsupported metric '{m}'. Allowed: {ALLOWED_METRICS}")
            alias = f"{target_column}_{m_lower}"
            valid_aliases.append(alias)
            if m_lower == "count":
                agg_exprs.append(f"COUNT({quoted_target}) AS \"{alias}\"")
            elif m_lower == "sum":
                agg_exprs.append(f"ROUND(SUM({quoted_target}), 2) AS \"{alias}\"")
            elif m_lower == "mean":
                agg_exprs.append(f"ROUND(AVG({quoted_target}), 2) AS \"{alias}\"")
            elif m_lower == "min":
                agg_exprs.append(f"ROUND(MIN({quoted_target}), 2) AS \"{alias}\"")
            elif m_lower == "max":
                agg_exprs.append(f"ROUND(MAX({quoted_target}), 2) AS \"{alias}\"")

        where_sql, params = self._build_where_clause(categorical_filters, range_filters)
        group_sql = ", ".join(quoted_groups)
        select_sql = ", ".join(quoted_groups + agg_exprs)

        order_sql = ""
        if order_by_metric:
            ord_alias = f"{target_column}_{order_by_metric.lower()}"
            if ord_alias in valid_aliases:
                direction = "DESC" if descending else "ASC"
                order_sql = f'ORDER BY "{ord_alias}" {direction}'

        limit_sql = f"LIMIT {int(limit)}" if limit is not None and limit > 0 else ""
        sql = (
            f"SELECT {select_sql} "
            f"FROM {self.backend.table_name} "
            f"{where_sql} "
            f"GROUP BY {group_sql} "
            f"{order_sql} "
            f"{limit_sql}"
        ).strip()

        t0 = time.perf_counter()
        # Fetch before releasing the shared connection to another Flask request.
        with self.backend.query_lock:
            df = self.backend.conn.execute(sql, params).df()
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        self._record_log(query_mode, elapsed_ms, len(df))
        return QueryResult(
            df=df,
            elapsed_ms=elapsed_ms,
            query_mode=query_mode,
            sql=sql,
            row_count=len(df),
            applied_filters={
                "categorical": categorical_filters or {},
                "range": range_filters or {},
            },
        )

    def _record_log(self, mode: str, elapsed_ms: float, rows: int) -> None:
        """Append query metrics to the in-memory query log and emit debug log."""
        entry = {"mode": mode, "elapsed_ms": elapsed_ms, "rows": rows}
        self.query_log.append(entry)
        del self.query_log[:-500]
        logger.info("QueryEngine [%s]: %d rows in %.2f ms", mode, rows, elapsed_ms)
