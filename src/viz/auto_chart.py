"""Task C3 — AI-Driven Chart Type Auto-Selection and Override Renderer.

Inspects the schema and shape of any DataFrame returned by the NL query engine
and automatically picks the most informative visualization:
- `line`: temporal column (datetime, year, month) + numeric metric
- `bar`: categorical column + numeric metric (rankings & comparisons)
- `scatter`: two or more numeric columns without low-cardinality category grouping
- `table`: wide multi-column results, single-row KPIs, or non-plottable outputs

Users can override the auto-selected chart type seamlessly in the UI.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Optional

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

from src.config import CHART_PALETTE
from src.viz.theme import apply_consistent_theme

TEMPORAL_HINTS = ("date", "year", "month", "quarter", "time", "day", "week")


@dataclass
class AutoChartSpec:
    """Resolved chart recommendation and rendered Plotly figure (or None for table)."""

    recommended_type: str
    rendered_type: str
    figure: Optional[go.Figure]
    reason: str


def _is_temporal_column(df: pd.DataFrame, col: str) -> bool:
    """Detect whether a column represents time (datetime dtype or temporal name)."""
    series = df[col]
    if pd.api.types.is_datetime64_any_dtype(series):
        return True
    col_lower = str(col).lower()
    if any(h in col_lower for h in TEMPORAL_HINTS):
        return True
    return False


def recommend_chart_type(df: pd.DataFrame) -> tuple[str, str]:
    """Heuristically select `line`, `bar`, `scatter`, or `table` for a query DataFrame."""
    if df is None or df.empty or len(df) == 1:
        return "table", "Single-row summary or empty result is clearest as a table."

    cols = list(df.columns)
    if len(cols) > 6:
        return "table", f"Multi-column result ({len(cols)} columns) is best inspected as an interactive table."

    numeric_cols = [c for c in cols if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])]
    temporal_cols = [c for c in cols if _is_temporal_column(df, c)]
    non_num_cols = [c for c in cols if c not in numeric_cols]

    # Exclude temporal integer cols like order_year from y-axis metrics
    metric_cols = [c for c in numeric_cols if c not in temporal_cols]

    if temporal_cols and metric_cols:
        return "line", f"Detected time dimension (`{temporal_cols[0]}`) with numeric metric (`{metric_cols[0]}`)."

    if non_num_cols and metric_cols and len(df) <= 35:
        return "bar", f"Categorical comparison across `{non_num_cols[0]}` measured by `{metric_cols[0]}`."

    if len(numeric_cols) >= 2 and len(df) >= 5:
        return "scatter", f"Two numeric dimensions (`{numeric_cols[0]}` vs `{numeric_cols[1]}`) suited for correlation scatter."

    if len(numeric_cols) == 1 and len(non_num_cols) >= 1:
        return "bar", f"Comparing `{numeric_cols[0]}` across `{non_num_cols[0]}`."

    return "table", "Structured multi-attribute output displayed as a data table."


def render_ai_chart(
    df: pd.DataFrame,
    override_type: str = "auto",
    title: str = "AI Query Visualization",
) -> AutoChartSpec:
    """Build a Plotly chart from an NL result DataFrame with optional user override."""
    rec_type, reason = recommend_chart_type(df)
    chosen = rec_type if override_type == "auto" else override_type.lower()

    if df is None or df.empty or chosen == "table":
        return AutoChartSpec(
            recommended_type=rec_type,
            rendered_type="table",
            figure=None,
            reason=reason,
        )

    cols = list(df.columns)
    numeric_cols: List[str] = [
        c for c in cols if pd.api.types.is_numeric_dtype(df[c]) and not pd.api.types.is_bool_dtype(df[c])
    ]
    temporal_cols = [c for c in cols if _is_temporal_column(df, c)]
    non_num_cols = [c for c in cols if c not in numeric_cols]
    metric_cols = [c for c in numeric_cols if c not in temporal_cols] or numeric_cols

    plot_df = df.head(40).copy()

    if chosen == "line":
        x_col = temporal_cols[0] if temporal_cols else (non_num_cols[0] if non_num_cols else cols[0])
        y_cols = [c for c in metric_cols if c != x_col][:3]
        if not y_cols:
            return AutoChartSpec(rec_type, "table", None, "No numeric y-axis available for line chart.")
        plot_df = plot_df.sort_values(x_col)
        color_col = non_num_cols[0] if (non_num_cols and non_num_cols[0] != x_col and len(y_cols) == 1) else None
        if color_col:
            fig = px.line(plot_df, x=x_col, y=y_cols[0], color=color_col, markers=True, color_discrete_sequence=CHART_PALETTE)
        else:
            fig = px.line(plot_df, x=x_col, y=y_cols, markers=True, color_discrete_sequence=CHART_PALETTE)
        fig = apply_consistent_theme(fig, title, x_title=str(x_col), y_title=", ".join(map(str, y_cols)))
        return AutoChartSpec(rec_type, "line", fig, reason)

    if chosen == "bar":
        x_col = non_num_cols[0] if non_num_cols else cols[0]
        y_cols = [c for c in metric_cols if c != x_col][:2]
        if not y_cols:
            return AutoChartSpec(rec_type, "table", None, "No numeric metric available for bar chart.")
        color_col = non_num_cols[1] if len(non_num_cols) > 1 else None
        if color_col and len(y_cols) == 1:
            fig = px.bar(
                plot_df,
                x=x_col,
                y=y_cols[0],
                color=color_col,
                barmode="group",
                color_discrete_sequence=CHART_PALETTE,
            )
        elif len(y_cols) == 1:
            fig = px.bar(
                plot_df,
                x=x_col,
                y=y_cols[0],
                color=x_col,
                color_discrete_sequence=CHART_PALETTE,
            )
            fig.update_layout(showlegend=False)
        else:
            fig = px.bar(
                plot_df,
                x=x_col,
                y=y_cols,
                barmode="group",
                color_discrete_sequence=CHART_PALETTE,
            )
        fig = apply_consistent_theme(fig, title, x_title=str(x_col), y_title=", ".join(map(str, y_cols)))
        return AutoChartSpec(rec_type, "bar", fig, reason)

    if chosen == "scatter":
        if len(numeric_cols) < 2:
            return AutoChartSpec(rec_type, "table", None, "Scatter plot requires at least two numeric columns.")
        x_col, y_col = numeric_cols[0], numeric_cols[1]
        color_col = non_num_cols[0] if non_num_cols else None
        fig = px.scatter(
            df.head(1500),
            x=x_col,
            y=y_col,
            color=color_col,
            color_discrete_sequence=CHART_PALETTE,
        )
        fig = apply_consistent_theme(fig, title, x_title=str(x_col), y_title=str(y_col))
        return AutoChartSpec(rec_type, "scatter", fig, reason)

    return AutoChartSpec(rec_type, "table", None, reason)
