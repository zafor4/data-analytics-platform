"""Task C2 — Complete 8-Chart Interactive Plotly Visualization Suite.

Implements all eight visualization families from the capstone specification:
1. Dual-axis time series (Monthly Sales bars + Profit Margin % line)
2. Geographic choropleth map (Country-level Sales / Profit)
3. Heatmap / Correlation matrix (Numeric correlation or Region x Category pivot)
4. Distribution plot (Violin + Box plot by Product Category)
5. Hierarchical flow (Sunburst hierarchy & Sankey revenue flow)
6. Animated transitioning time chart (Year-slider animated bubble chart)
7. Scatter plot with OLS regression line & 95% confidence interval band
8. Grouped / stacked bar chart with Category -> Sub-Category drill-down

Plus a dedicated Task D3 Anomaly Overlay scatter chart.
"""

from __future__ import annotations

from typing import Optional

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import statsmodels.api as sm
from plotly.subplots import make_subplots

from src.config import CHART_PALETTE, THEME_COLORS
from src.viz.theme import apply_consistent_theme


def build_dual_axis_time_series(df: pd.DataFrame) -> go.Figure:
    """Chart 1: Dual-axis monthly Sales (bars) + Profit Margin % (line)."""
    monthly = (
        df.groupby("order_month", observed=True)
        .agg(sales=("sales", "sum"), profit=("profit", "sum"))
        .reset_index()
        .sort_values("order_month")
    )
    monthly["margin_pct"] = np.where(
        monthly["sales"] > 0, (monthly["profit"] / monthly["sales"]) * 100.0, 0.0
    ).round(2)

    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(
        go.Bar(
            x=monthly["order_month"],
            y=monthly["sales"],
            name="Sales (USD)",
            marker_color="#6254E8",
            opacity=0.88,
            hovertemplate="<b>%{x}</b><br>Sales: $%{y:,.2f}<extra></extra>",
        ),
        secondary_y=False,
    )
    fig.add_trace(
        go.Scatter(
            x=monthly["order_month"],
            y=monthly["margin_pct"],
            name="Profit Margin (%)",
            mode="lines+markers",
            line=dict(color="#099B90", width=2.2),
            marker=dict(size=4.5, color="#099B90"),
            hovertemplate="<b>%{x}</b><br>Margin: %{y:.2f}%<extra></extra>",
        ),
        secondary_y=True,
    )
    fig = apply_consistent_theme(fig, "Monthly Revenue & Profit Margin")
    fig.update_xaxes(title_text="Month", type="category", nticks=8)
    fig.update_yaxes(title_text="Sales (USD)", secondary_y=False, showgrid=True, gridcolor="#F1F1EE")
    fig.update_yaxes(title_text="Profit Margin (%)", secondary_y=True, showgrid=False)
    return fig


def build_geographic_choropleth(df: pd.DataFrame, metric: str = "sales") -> go.Figure:
    """Chart 2: Country-level Choropleth Map (required for geographic datasets)."""
    geo = (
        df.groupby("country", observed=True)
        .agg(
            sales=("sales", "sum"),
            profit=("profit", "sum"),
            orders=("order_id", "nunique"),
            avg_margin=("profit_margin_pct", "mean"),
        )
        .round(2)
        .reset_index()
    )
    color_scale = "Teal" if metric == "sales" else "RdYlGn"
    label = "Total Sales ($)" if metric == "sales" else "Total Profit ($)"

    fig = px.choropleth(
        geo,
        locations="country",
        locationmode="country names",
        color=metric,
        hover_name="country",
        hover_data={"sales": ":,.2f", "profit": ":,.2f", "orders": ":,", "avg_margin": ":.2f"},
        color_continuous_scale=color_scale,
        labels={metric: label},
    )
    fig.update_geos(
        showcoastlines=True,
        coastlinecolor="#D4D4D8",
        showland=True,
        landcolor="#F4F4F2",
        showframe=False,
        projection_type="natural earth",
    )
    fig = apply_consistent_theme(fig, f"Sales & Profit by Country — {label}", height=460)
    return fig


def build_correlation_or_pivot_heatmap(df: pd.DataFrame, mode: str = "correlation") -> go.Figure:
    """Chart 3: Numeric Correlation Matrix or Region × Category Profit Margin Heatmap."""
    if mode == "pivot":
        piv = (
            df.pivot_table(
                index="region",
                columns="product_category",
                values="profit_margin_pct",
                aggfunc="mean",
                observed=True,
            )
            .round(2)
        )
        fig = px.imshow(
            piv,
            text_auto=".1f",
            color_continuous_scale="RdYlGn",
            aspect="auto",
            labels=dict(x="Product Category", y="Region", color="Avg Margin (%)"),
        )
        return apply_consistent_theme(fig, "Region × Category Average Profit Margin (%) Heatmap")

    num_cols = [
        c
        for c in ["sales", "quantity", "discount", "profit", "shipping_cost", "profit_margin_pct", "delivery_days"]
        if c in df.columns
    ]
    corr = df[num_cols].corr().round(2)
    fig = px.imshow(
        corr,
        text_auto=".2f",
        zmin=-1,
        zmax=1,
        color_continuous_scale="RdBu",
        aspect="auto",
        labels=dict(x="Metric", y="Metric", color="Pearson r"),
    )
    return apply_consistent_theme(fig, "Financial & Operational Feature Correlation Matrix")


def build_distribution_plot(
    df: pd.DataFrame,
    metric: str = "profit_margin_pct",
    plot_kind: str = "violin",
) -> go.Figure:
    """Chart 4: Distribution plot (Violin, Box, or Histogram) grouped by Product Category."""
    label_map = {
        "profit_margin_pct": "Profit Margin (%)",
        "profit": "Order Profit ($)",
        "sales": "Order Sales ($)",
        "discount": "Discount Rate",
    }
    y_label = label_map.get(metric, metric)

    # Trim extreme 1% tails only visually for readability on skewed monetary distributions
    q_low, q_high = df[metric].quantile([0.01, 0.99])
    plot_df = df[(df[metric] >= q_low) & (df[metric] <= q_high)]

    if plot_kind == "box":
        fig = px.box(
            plot_df,
            x="product_category",
            y=metric,
            color="product_category",
            color_discrete_sequence=CHART_PALETTE,
            points="outliers",
        )
    elif plot_kind == "histogram":
        fig = px.histogram(
            plot_df,
            x=metric,
            color="product_category",
            barmode="overlay",
            nbins=40,
            opacity=0.68,
            color_discrete_sequence=CHART_PALETTE,
        )
        return apply_consistent_theme(
            fig, f"{y_label} Distribution Histogram by Category", x_title=y_label, y_title="Order Count"
        )
    else:
        fig = px.violin(
            plot_df,
            x="product_category",
            y=metric,
            color="product_category",
            box=True,
            color_discrete_sequence=CHART_PALETTE,
        )

    return apply_consistent_theme(
        fig,
        f"{y_label} Distribution Across Product Categories ({plot_kind.title()} Plot)",
        x_title="Product Category",
        y_title=y_label,
    )


def build_hierarchy_or_sankey(df: pd.DataFrame, mode: str = "sunburst") -> go.Figure:
    """Chart 5: Hierarchical Sunburst (Region -> Category -> Sub-Category) or Sankey Flow."""
    if mode == "sankey":
        seg_mode = (
            df.groupby(["customer_segment", "ship_mode"], observed=True)["sales"]
            .sum()
            .reset_index()
        )
        mode_cat = (
            df.groupby(["ship_mode", "product_category"], observed=True)["sales"]
            .sum()
            .reset_index()
        )
        labels = (
            list(seg_mode["customer_segment"].astype(str).unique())
            + list(seg_mode["ship_mode"].astype(str).unique())
            + list(mode_cat["product_category"].astype(str).unique())
        )
        idx = {name: i for i, name in enumerate(labels)}

        sources = [idx[str(s)] for s in seg_mode["customer_segment"]] + [
            idx[str(s)] for s in mode_cat["ship_mode"]
        ]
        targets = [idx[str(t)] for t in seg_mode["ship_mode"]] + [
            idx[str(t)] for t in mode_cat["product_category"]
        ]
        values = [round(float(v), 2) for v in seg_mode["sales"]] + [
            round(float(v), 2) for v in mode_cat["sales"]
        ]

        node_colors = [CHART_PALETTE[i % len(CHART_PALETTE)] for i in range(len(labels))]
        fig = go.Figure(
            go.Sankey(
                node=dict(
                    pad=18,
                    thickness=20,
                    line=dict(color="#E2E8F0", width=0.5),
                    label=labels,
                    color=node_colors,
                ),
                link=dict(
                    source=sources,
                    target=targets,
                    value=values,
                    color="rgba(14, 165, 233, 0.28)",
                    hovertemplate="%{source.label} -> %{target.label}<br>Sales: $%{value:,.2f}<extra></extra>",
                ),
            )
        )
        return apply_consistent_theme(fig, "Revenue Flow: Customer Segment -> Ship Mode -> Product Category", height=460)

    hier = (
        df.groupby(["region", "product_category", "sub_category"], observed=True)
        .agg(sales=("sales", "sum"), profit=("profit", "sum"))
        .round(2)
        .reset_index()
    )
    hier = hier[hier["sales"] > 0]
    fig = px.sunburst(
        hier,
        path=["region", "product_category", "sub_category"],
        values="sales",
        color="profit",
        color_continuous_scale="RdYlGn",
        hover_data={"sales": ":,.2f", "profit": ":,.2f"},
    )
    return apply_consistent_theme(fig, "Hierarchical Sales & Profit Sunburst (Region -> Category -> Sub-Category)", height=460)


def build_animated_bubble_chart(df: pd.DataFrame) -> go.Figure:
    """Chart 6: Slider-driven time-animated Country performance chart across years."""
    yearly_country = (
        df.groupby(["order_year", "region", "country"], observed=True)
        .agg(
            sales=("sales", "sum"),
            profit=("profit", "sum"),
            orders=("order_id", "nunique"),
            avg_discount=("discount", "mean"),
        )
        .round(2)
        .reset_index()
        .sort_values(["order_year", "region"])
    )
    if yearly_country.empty:
        return apply_consistent_theme(go.Figure(), "Annual Country Sales vs. Profit Evolution (No Data)")

    x_max = float(yearly_country["sales"].max()) * 1.12
    y_min = float(yearly_country["profit"].min()) * 1.15
    y_max = float(yearly_country["profit"].max()) * 1.15

    fig = px.scatter(
        yearly_country,
        x="sales",
        y="profit",
        animation_frame="order_year",
        animation_group="country",
        size="orders",
        color="region",
        hover_name="country",
        size_max=42,
        range_x=[0, max(x_max, 100)],
        range_y=[min(y_min, -100), max(y_max, 100)],
        color_discrete_sequence=CHART_PALETTE,
        labels={"sales": "Annual Sales ($)", "profit": "Annual Profit ($)", "orders": "Orders"},
    )
    fig = apply_consistent_theme(
        fig,
        "Animated Year-by-Year Country Sales vs. Profit Evolution",
        x_title="Annual Sales (USD)",
        y_title="Annual Profit (USD)",
        height=470,
    )
    return fig


def build_scatter_regression_ci(df: pd.DataFrame, max_points: int = 2500) -> go.Figure:
    """Chart 7: Scatter plot of Discount vs. Profit Margin with OLS regression & 95% CI band."""
    sample_df = df.sample(n=min(len(df), max_points), random_state=42) if len(df) > max_points else df.copy()
    sample_df = sample_df[["discount", "profit_margin_pct", "product_category", "sales", "profit", "sub_category"]].dropna()

    fig = go.Figure()
    for i, (cat, grp) in enumerate(sample_df.groupby("product_category", observed=True)):
        fig.add_trace(
            go.Scatter(
                x=grp["discount"] * 100.0,
                y=grp["profit_margin_pct"],
                mode="markers",
                name=str(cat),
                marker=dict(color=CHART_PALETTE[i % len(CHART_PALETTE)], size=6, opacity=0.45),
                customdata=np.stack([grp["sub_category"].astype(str), grp["sales"], grp["profit"]], axis=-1),
                hovertemplate=(
                    "<b>%{customdata[0]}</b><br>"
                    "Discount: %{x:.1f}%<br>"
                    "Margin: %{y:.1f}%<br>"
                    "Sales: $%{customdata[1]:,.2f} | Profit: $%{customdata[2]:,.2f}<extra></extra>"
                ),
            )
        )

    # Fit OLS regression with 95% confidence interval via statsmodels
    if len(sample_df) >= 15 and sample_df["discount"].nunique() >= 2:
        x_vals = sample_df["discount"].to_numpy(dtype=float) * 100.0
        y_vals = sample_df["profit_margin_pct"].to_numpy(dtype=float)
        X_design = sm.add_constant(x_vals)
        model = sm.OLS(y_vals, X_design).fit()

        x_grid = np.linspace(float(x_vals.min()), float(x_vals.max()), 100)
        pred_summary = model.get_prediction(sm.add_constant(x_grid)).summary_frame(alpha=0.05)

        # Shaded 95% CI ribbon
        fig.add_trace(
            go.Scatter(
                x=np.concatenate([x_grid, x_grid[::-1]]),
                y=np.concatenate([pred_summary["mean_ci_upper"], pred_summary["mean_ci_lower"][::-1]]),
                fill="toself",
                fillcolor="rgba(239, 68, 68, 0.16)",
                line=dict(color="rgba(255,255,255,0)"),
                hoverinfo="skip",
                name="95% Confidence Interval",
            )
        )
        fig.add_trace(
            go.Scatter(
                x=x_grid,
                y=pred_summary["mean"],
                mode="lines",
                line=dict(color=THEME_COLORS["danger"], width=2.8),
                name=f"OLS Trend (R² = {model.rsquared:.2f})",
                hovertemplate="Discount: %{x:.1f}%<br>Predicted Margin: %{y:.2f}%<extra></extra>",
            )
        )

    return apply_consistent_theme(
        fig,
        "Discount Impact on Profit Margin (OLS Regression & 95% CI)",
        x_title="Discount (%)",
        y_title="Profit Margin (%)",
    )


def build_grouped_bar_drilldown(
    df: pd.DataFrame,
    drill_category: Optional[str] = None,
    barmode: str = "group",
) -> go.Figure:
    """Chart 8: Grouped/Stacked bar chart by Region & Category with Sub-Category drill-down."""
    if drill_category and drill_category != "All Categories":
        sub = df[df["product_category"].astype(str) == drill_category]
        agg = (
            sub.groupby(["sub_category", "region"], observed=True)
            .agg(sales=("sales", "sum"), profit=("profit", "sum"))
            .round(2)
            .reset_index()
        )
        fig = px.bar(
            agg,
            x="sub_category",
            y="sales",
            color="region",
            barmode=barmode,
            hover_data={"profit": ":,.2f"},
            color_discrete_sequence=CHART_PALETTE,
            labels={"sub_category": "Sub-Category", "sales": "Total Sales ($)", "region": "Region"},
        )
        return apply_consistent_theme(
            fig,
            f"Drill-Down: {drill_category} Sub-Category Sales by Region ({barmode.title()})",
            x_title="Sub-Category",
            y_title="Total Sales (USD)",
        )

    agg = (
        df.groupby(["region", "product_category"], observed=True)
        .agg(sales=("sales", "sum"), profit=("profit", "sum"))
        .round(2)
        .reset_index()
    )
    fig = px.bar(
        agg,
        x="region",
        y="sales",
        color="product_category",
        barmode=barmode,
        hover_data={"profit": ":,.2f"},
        color_discrete_sequence=CHART_PALETTE,
        labels={"region": "Region", "sales": "Total Sales ($)", "product_category": "Category"},
    )
    return apply_consistent_theme(
        fig,
        f"Regional Sales by Product Category ({barmode.title()} Bar — Select Category to Drill Down)",
        x_title="Region",
        y_title="Total Sales (USD)",
    )


def build_anomaly_scatter_chart(scored_df: pd.DataFrame) -> go.Figure:
    """Task D3 visual: Sales vs. Profit highlighting ML-flagged anomalies in red."""
    normal = scored_df[~scored_df["is_anomaly"]]
    anomalies = scored_df[scored_df["is_anomaly"]]

    if len(normal) > 3000:
        normal = normal.sample(n=3000, random_state=42)

    fig = go.Figure()
    fig.add_trace(
        go.Scatter(
            x=normal["sales"],
            y=normal["profit"],
            mode="markers",
            name="Normal Orders",
            marker=dict(color=THEME_COLORS["secondary"], size=5, opacity=0.35),
            hovertemplate="Sales: $%{x:,.2f}<br>Profit: $%{y:,.2f}<extra></extra>",
        )
    )
    if not anomalies.empty:
        fig.add_trace(
            go.Scatter(
                x=anomalies["sales"],
                y=anomalies["profit"],
                mode="markers",
                name=f"Flagged Anomalies ({len(anomalies):,})",
                marker=dict(
                    color=THEME_COLORS["danger"],
                    size=9,
                    symbol="diamond",
                    line=dict(color="white", width=0.8),
                ),
                customdata=np.stack(
                    [
                        anomalies["order_id"].astype(str),
                        anomalies["sub_category"].astype(str),
                        anomalies["discount"] * 100.0,
                        anomalies["anomaly_score"],
                        anomalies["anomaly_driver"].astype(str),
                    ],
                    axis=-1,
                ),
                hovertemplate=(
                    "<b>%{customdata[0]}</b> (%{customdata[1]})<br>"
                    "Driver: %{customdata[4]}<br>"
                    "Sales: $%{x:,.2f} | Profit: $%{y:,.2f}<br>"
                    "Discount: %{customdata[2]:.1f}% | Severity: %{customdata[3]:.1f}/100<extra></extra>"
                ),
            )
        )

    return apply_consistent_theme(
        fig,
        "Anomaly Detection Map: Order Sales vs. Profit",
        x_title="Order Sales (USD)",
        y_title="Order Profit (USD)",
        height=450,
    )
