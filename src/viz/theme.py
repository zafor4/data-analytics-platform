"""Task C2 — Unified Plotly styling helpers ensuring consistent typography and color scheme."""

from __future__ import annotations

import plotly.graph_objects as go

from src.config import CHART_PALETTE, THEME_COLORS


def apply_consistent_theme(
    fig: go.Figure,
    title: str,
    x_title: str | None = None,
    y_title: str | None = None,
    height: int = 430,
) -> go.Figure:
    """Apply the platform's restrained editorial color palette, typography, and layout."""
    fig.update_layout(
        title=dict(
            text=title,
            font=dict(size=14, color=THEME_COLORS["text_dark"], family="IBM Plex Sans, -apple-system, sans-serif"),
            x=0.0,
            xanchor="left",
            pad=dict(b=8),
        ) if title else None,
        font=dict(family="IBM Plex Sans, -apple-system, sans-serif", size=11.5, color="#3F3F46"),
        colorway=CHART_PALETTE,
        template="plotly_white",
        height=height,
        margin=dict(l=46, r=24, t=42 if title else 22, b=44),
        hovermode="closest",
        hoverlabel=dict(
            bgcolor="#18181B",
            bordercolor="#18181B",
            font=dict(family="IBM Plex Sans, sans-serif", size=12, color="#FAFAFA"),
        ),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=1.02,
            xanchor="right",
            x=1.0,
            bgcolor="rgba(255,255,255,0)",
            font=dict(size=11, color="#52525B"),
        ),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#FFFFFF",
    )
    if x_title:
        fig.update_xaxes(
            title_text=x_title,
            showgrid=False,
            linecolor="#E4E4E7",
            tickfont=dict(color="#71717A", size=11),
            title_font=dict(color="#52525B", size=11.5),
        )
    else:
        fig.update_xaxes(showgrid=False, linecolor="#E4E4E7", tickfont=dict(color="#71717A", size=11))
    if y_title:
        fig.update_yaxes(
            title_text=y_title,
            showgrid=True,
            gridcolor="#F1F1EE",
            zerolinecolor="#E4E4E7",
            tickfont=dict(color="#71717A", size=11),
            title_font=dict(color="#52525B", size=11.5),
        )
    else:
        fig.update_yaxes(showgrid=True, gridcolor="#F1F1EE", zerolinecolor="#E4E4E7", tickfont=dict(color="#71717A", size=11))
    return fig
