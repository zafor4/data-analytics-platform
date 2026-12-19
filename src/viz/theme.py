"""Task C2 — Unified Plotly styling helpers ensuring consistent typography and color scheme."""

from __future__ import annotations

import plotly.graph_objects as go

from src.config import CHART_PALETTE, THEME_COLORS


def apply_consistent_theme(
    fig: go.Figure,
    title: str,
    x_title: str | None = None,
    y_title: str | None = None,
    height: int = 440,
) -> go.Figure:
    """Apply the platform's unified color palette, typography, hover tooltips, and layout."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=16, color=THEME_COLORS["text_dark"], family="Inter, Segoe UI, sans-serif"),
            x=0.01,
            xanchor="left",
        ),
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color=THEME_COLORS["text_dark"]),
        colorway=CHART_PALETTE,
        template="plotly_white",
        height=height,
        margin=dict(l=48, r=32, t=58, b=48),
        hovermode="closest",
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(255,255,255,0.7)",
        ),
        paper_bgcolor="white",
        plot_bgcolor="white",
    )
    if x_title:
        fig.update_xaxes(title_text=x_title, showgrid=True, gridcolor="#E2E8F0")
    if y_title:
        fig.update_yaxes(title_text=y_title, showgrid=True, gridcolor="#E2E8F0")
    return fig
