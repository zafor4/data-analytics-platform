"""Aggregations for the dashboard. Each group counts distinct orders."""
import pandas as pd


def summarize(df: pd.DataFrame, dimension: str) -> list[dict]:
    groups = df.groupby(dimension, observed=True).agg(
        orders=("order_id", "nunique"),
        sales=("sales", "sum"),
        profit=("profit", "sum"),
        avg_discount=("discount", "mean"),
    )
    groups["margin_pct"] = (100 * groups.profit / groups.sales.where(groups.sales > 0)).fillna(0)
    groups["avg_discount"] *= 100
    if dimension == "order_month":
        groups = groups.sort_index()
    else:
        groups = groups.sort_values("sales", ascending=False)
    return groups.round(2).reset_index().to_dict("records")
