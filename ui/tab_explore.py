"""Tab 2 — Interactive Visual Exploration Suite (All 8 Task C2 Visualization Types)."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from src.viz.charts import (
    build_animated_bubble_chart,
    build_correlation_or_pivot_heatmap,
    build_distribution_plot,
    build_dual_axis_time_series,
    build_geographic_choropleth,
    build_grouped_bar_drilldown,
    build_hierarchy_or_sankey,
    build_scatter_regression_ci,
)
from ui.helpers import render_chart_with_exports


def render_exploration_tab(df: pd.DataFrame) -> None:
    """Render all 8 interactive Plotly visualization families with PNG/SVG export buttons."""
    if df.empty:
        st.warning("No records match the active global filters. Adjust filters in the sidebar.")
        return

    st.subheader("Interactive Visualization Suite (8 Distinct Chart Types)")
    st.caption(
        "All charts react dynamically to the sidebar Global Filters and use a unified color palette. "
        "Use Prepare PNG / Prepare SVG beneath any chart to export publication-ready images."
    )

    # Row 1: Dual-Axis Time Series + Geographic Choropleth
    col1, col2 = st.columns(2)
    with col1:
        fig_ts = build_dual_axis_time_series(df)
        render_chart_with_exports(fig_ts, "viz_ts", "dual_axis_time_series")

    with col2:
        geo_metric = st.radio(
            "Choropleth Metric",
            options=["sales", "profit"],
            horizontal=True,
            format_func=lambda m: "Total Sales ($)" if m == "sales" else "Total Profit ($)",
            key="geo_metric_radio",
        )
        fig_geo = build_geographic_choropleth(df, metric=geo_metric)
        render_chart_with_exports(fig_geo, "viz_geo", f"choropleth_{geo_metric}")

    st.divider()

    # Row 2: Correlation/Pivot Heatmap + Distribution Plot
    col3, col4 = st.columns(2)
    with col3:
        hm_mode = st.radio(
            "Heatmap Mode",
            options=["correlation", "pivot"],
            horizontal=True,
            format_func=lambda m: "Feature Correlation Matrix" if m == "correlation" else "Region × Category Margin Heatmap",
            key="hm_mode_radio",
        )
        fig_hm = build_correlation_or_pivot_heatmap(df, mode=hm_mode)
        render_chart_with_exports(fig_hm, "viz_hm", f"heatmap_{hm_mode}")

    with col4:
        d_c1, d_c2 = st.columns(2)
        dist_metric = d_c1.selectbox(
            "Distribution Metric",
            options=["profit_margin_pct", "profit", "sales", "discount"],
            key="dist_metric_sel",
        )
        dist_kind = d_c2.selectbox(
            "Plot Type",
            options=["violin", "box", "histogram"],
            key="dist_kind_sel",
        )
        fig_dist = build_distribution_plot(df, metric=dist_metric, plot_kind=dist_kind)
        render_chart_with_exports(fig_dist, "viz_dist", f"distribution_{dist_kind}_{dist_metric}")

    st.divider()

    # Row 3: Sunburst/Sankey + Scatter with OLS Regression & 95% CI
    col5, col6 = st.columns(2)
    with col5:
        flow_mode = st.radio(
            "Hierarchy / Flow Chart",
            options=["sunburst", "sankey"],
            horizontal=True,
            format_func=lambda m: "Sunburst (Region -> Category -> Sub-Cat)" if m == "sunburst" else "Sankey (Segment -> Ship Mode -> Category)",
            key="flow_mode_radio",
        )
        fig_flow = build_hierarchy_or_sankey(df, mode=flow_mode)
        render_chart_with_exports(fig_flow, "viz_flow", f"flow_{flow_mode}")

    with col6:
        st.markdown("<div style='height:28px;'></div>", unsafe_allow_html=True)
        fig_reg = build_scatter_regression_ci(df)
        render_chart_with_exports(fig_reg, "viz_reg", "discount_vs_margin_ols_ci")

    st.divider()

    # Row 4: Animated Time Bubble Chart + Grouped/Stacked Bar with Drill-Down
    col7, col8 = st.columns(2)
    with col7:
        fig_anim = build_animated_bubble_chart(df)
        render_chart_with_exports(fig_anim, "viz_anim", "animated_country_evolution")

    with col8:
        dr_c1, dr_c2 = st.columns(2)
        cat_choices = ["All Categories"] + sorted(df["product_category"].astype(str).unique().tolist())
        drill_cat = dr_c1.selectbox("Drill Down into Category", options=cat_choices, key="drill_cat_sel")
        barmode = dr_c2.radio("Bar Mode", options=["group", "stack"], horizontal=True, key="bar_mode_radio")
        fig_bar = build_grouped_bar_drilldown(df, drill_category=drill_cat, barmode=barmode)
        render_chart_with_exports(fig_bar, "viz_bar", f"bar_drilldown_{barmode}")
