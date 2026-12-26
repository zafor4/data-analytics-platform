"""Task B3 — Curated Preset Analytical Insight Generators with Markdown LLM Narratives.

Implements three mandatory preset analytical workflows:
1. Dataset Overview: summary statistics, distributions, top/bottom N analysis.
2. Trend & Comparison Analysis: temporal YoY/monthly trajectory and regional/category benchmarks.
3. Anomaly & Outlier Report: IQR financial outliers and extreme loss-making/bulk orders.

Each workflow attaches deterministic tables for checking the generated commentary.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict

import pandas as pd

from src.data.profiler import detect_iqr_outliers_mask
from src.data.schema import DatasetSchema
from src.llm.client import LLMClient
from src.llm.prompts import build_insight_system_prompt


@dataclass
class InsightReport:
    """Result of a preset analytical insight generation run."""

    preset_key: str
    title: str
    markdown_narrative: str
    supporting_tables: Dict[str, pd.DataFrame]
    elapsed_seconds: float
    truncated: bool = False


def compute_overview_tables(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Compute curated summary, top/bottom N countries, and category distributions."""
    revenue = float(df.sales.sum())
    profit = float(df.profit.sum())
    kpis = pd.DataFrame(
        [
            {
                "Total Orders": int(df["order_id"].nunique()),
                "Total Sales ($)": round(revenue, 2),
                "Total Profit ($)": round(profit, 2),
                "Overall Profit Margin (%)": round(100 * profit / revenue, 2) if revenue > 0 else 0.0,
                "Avg Discount (%)": round(float(df["discount"].mean() * 100), 2),
                "Total Quantity": int(df["quantity"].sum()),
            }
        ]
    )
    by_category = (
        df.groupby("product_category", observed=True)
        .agg(
            orders=("order_id", "nunique"),
            sales=("sales", "sum"),
            profit=("profit", "sum"),
        )
        .assign(margin_pct=lambda t: 100 * t.profit / t.sales.where(t.sales > 0))
        .round(2)
        .reset_index()
        .sort_values("sales", ascending=False)
    )
    country_agg = (
        df.groupby("country", observed=True)
        .agg(sales=("sales", "sum"), profit=("profit", "sum"))
        .round(2)
        .reset_index()
        .sort_values("sales", ascending=False)
    )
    return {
        "KPI Summary": kpis,
        "Category Breakdown": by_category,
        "Top 5 Countries by Sales": country_agg.head(5),
        "Bottom 5 Countries by Profit": country_agg.sort_values("profit", ascending=True).head(5),
    }


def compute_trend_comparison_tables(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Compute year-on-year growth and regional and sub-category comparisons."""
    df = df.assign(discount_pct=df.discount * 100)
    yearly = (
        df.groupby("order_year", observed=True)
        .agg(
            orders=("order_id", "nunique"),
            sales=("sales", "sum"),
            profit=("profit", "sum"),
            avg_discount_pct=("discount_pct", "mean"),
        )
        .round(2)
        .reset_index()
        .sort_values("order_year")
    )
    yearly["sales_yoy_pct"] = (yearly["sales"].pct_change() * 100.0).round(2)

    regional = (
        df.groupby("region", observed=True)
        .agg(
            orders=("order_id", "nunique"),
            sales=("sales", "sum"),
            profit=("profit", "sum"),
            avg_discount_pct=("discount_pct", "mean"),
        )
        .assign(margin_pct=lambda t: 100 * t.profit / t.sales.where(t.sales > 0))
        .round(2)
        .reset_index()
        .sort_values("sales", ascending=False)
    )

    subcat_margin = (
        df.groupby("sub_category", observed=True)
        .agg(sales=("sales", "sum"), profit=("profit", "sum"), avg_discount_pct=("discount_pct", "mean"))
        .round(2)
        .reset_index()
        .sort_values("profit", ascending=False)
    )
    return {
        "Yearly Trend": yearly,
        "Regional Comparison": regional,
        "Sub-Category Profitability (Top & Bottom)": pd.concat(
            [subcat_margin.head(5), subcat_margin.tail(5)], ignore_index=True
        ).drop_duplicates(),
    }


def compute_anomaly_tables(df: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Compute IQR outlier counts and top extreme negative-profit & high-sales orders."""
    sales_out = detect_iqr_outliers_mask(df["sales"])
    profit_out = detect_iqr_outliers_mask(df["profit"])
    disc_out = detect_iqr_outliers_mask(df["discount"])

    summary = pd.DataFrame(
        [
            {"Metric": "sales", "IQR Outlier Count": int(sales_out.sum()), "Pct of Rows": round(sales_out.mean() * 100, 2)},
            {"Metric": "profit", "IQR Outlier Count": int(profit_out.sum()), "Pct of Rows": round(profit_out.mean() * 100, 2)},
            {"Metric": "discount", "IQR Outlier Count": int(disc_out.sum()), "Pct of Rows": round(disc_out.mean() * 100, 2)},
        ]
    )

    cols = [
        "order_id",
        "order_date",
        "region",
        "country",
        "product_category",
        "sub_category",
        "sales",
        "discount",
        "profit",
        "quantity",
    ]
    worst_losses = df.nsmallest(8, "profit")[cols].copy()
    worst_losses["order_date"] = worst_losses["order_date"].dt.strftime("%Y-%m-%d")

    largest_orders = df.nlargest(8, "sales")[cols].copy()
    largest_orders["order_date"] = largest_orders["order_date"].dt.strftime("%Y-%m-%d")

    return {
        "IQR Outlier Summary": summary,
        "Lowest Profit Order Lines": worst_losses,
        "Highest Sales Order Lines": largest_orders,
    }


PRESET_CONFIG = {
    "overview": {
        "title": "Dataset Overview & Executive Summary",
        "builder": compute_overview_tables,
        "instruction": (
            "Write a structured Dataset Overview covering overall scale, category mix, "
            "top-performing countries vs. underperforming profit markets, and 3 strategic takeaways."
        ),
    },
    "trend_comparison": {
        "title": "Trend & Regional Comparison Analysis",
        "builder": compute_trend_comparison_tables,
        "instruction": (
            "Analyze the multi-year growth trajectory, compare regional sales vs. margin efficiency, "
            "highlight how discount rates affect top vs. bottom sub-categories, and recommend actions."
        ),
    },
    "anomaly_outlier": {
        "title": "Anomaly & Outlier Investigation Report",
        "builder": compute_anomaly_tables,
        "instruction": (
            "Explain the IQR outlier profile, diagnose the root causes behind the worst loss-making "
            "orders (discounting, product mix, regions) vs. bulk high-sales outliers, and propose guardrails."
        ),
    },
}


def _df_to_markdown_safe(df: pd.DataFrame) -> str:
    """Render a DataFrame as a Markdown table without requiring optional tabulate."""
    try:
        return df.to_markdown(index=False)
    except Exception:
        headers = [str(c) for c in df.columns]
        sep = ["---"] * len(headers)
        lines = [
            "| " + " | ".join(headers) + " |",
            "| " + " | ".join(sep) + " |",
        ]
        for _, row in df.iterrows():
            vals = [str(v).replace("|", "/") for v in row.tolist()]
            lines.append("| " + " | ".join(vals) + " |")
        return "\n".join(lines)


def generate_preset_insight(
    preset_key: str,
    df: pd.DataFrame,
    schema: DatasetSchema,
    llm_client: LLMClient,
) -> InsightReport:
    """Execute a curated Task B3 analytical preset and synthesize a Markdown LLM narrative."""
    if preset_key not in PRESET_CONFIG:
        raise ValueError(f"Unknown preset '{preset_key}'. Choose from {list(PRESET_CONFIG.keys())}.")

    cfg = PRESET_CONFIG[preset_key]
    tables: Dict[str, pd.DataFrame] = cfg["builder"](df)

    sections = [cfg["instruction"], "\nVerified Analytical Tables:"]
    for name, tbl in tables.items():
        sections.append(f"\n#### {name}\n{_df_to_markdown_safe(tbl)}")

    messages = [
        {"role": "system", "content": build_insight_system_prompt(schema)},
        {"role": "user", "content": "\n".join(sections)},
    ]
    resp = llm_client.chat(messages, temperature=0.2)

    return InsightReport(
        preset_key=preset_key,
        title=cfg["title"],
        markdown_narrative=resp.content,
        supporting_tables=tables,
        elapsed_seconds=resp.elapsed_seconds,
        truncated=resp.truncated,
    )
