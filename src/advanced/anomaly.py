"""Task D3 — ML & Statistical Anomaly Detection with LLM Business Narrative Explanation.

Detects multivariate financial anomalies using scikit-learn's Isolation Forest, plus
univariate Z-score and IQR options. Computes category-level baselines and severity
scores, highlights anomalies visually in the dashboard, and uses the LLM to explain
each flagged anomaly in plain business terms.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Dict, List, Optional

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

from src.data.profiler import detect_iqr_outliers_mask
from src.llm.client import LLMClient, LLMError
from src.llm.insights import _df_to_markdown_safe

ANOMALY_FEATURES: List[str] = [
    "sales",
    "profit",
    "discount",
    "quantity",
    "shipping_cost",
    "profit_margin_pct",
]


@dataclass
class AnomalyDetectionResult:
    """Structured output of an anomaly detection run."""

    method: str
    contamination: float
    total_rows: int
    anomaly_count: int
    anomaly_pct: float
    scored_df: pd.DataFrame
    anomalies_df: pd.DataFrame
    elapsed_ms: float


def _classify_anomaly_driver(row: pd.Series, cat_means: Dict[str, Dict[str, float]]) -> str:
    """Assign a concise, interpretable business label for why a row was flagged."""
    cat = str(row.get("product_category", ""))
    base = cat_means.get(cat, {})
    avg_sales = base.get("sales", 1.0)
    avg_disc = base.get("discount", 0.1)

    if float(row.get("profit", 0.0)) < -200 and float(row.get("discount", 0.0)) >= max(0.35, avg_disc * 2):
        return "Deep Discount Margin Collapse"
    if float(row.get("sales", 0.0)) >= avg_sales * 4.0 and int(row.get("quantity", 1)) >= 12:
        return "Bulk High-Value Order Spike"
    if float(row.get("profit", 0.0)) < -100:
        return "Severe Negative Profit Outlier"
    if float(row.get("sales", 0.0)) >= avg_sales * 3.5:
        return "High-Revenue Outlier"
    if float(row.get("discount", 0.0)) >= 0.45:
        return "Excessive Promotional Discount"
    return "Multivariate Financial Anomaly"


def detect_anomalies(
    df: pd.DataFrame,
    method: str = "isolation_forest",
    contamination: float = 0.02,
    z_threshold: float = 3.0,
    random_state: int = 42,
) -> AnomalyDetectionResult:
    """Detect anomalies on the active dataset slice using Isolation Forest, Z-score, or IQR."""
    t0 = time.perf_counter()
    work = df.copy()
    features = [c for c in ANOMALY_FEATURES if c in work.columns]
    if len(work) < 10 or not features:
        work["is_anomaly"] = False
        work["anomaly_score"] = 0.0
        work["anomaly_driver"] = "Normal"
        return AnomalyDetectionResult(
            method=method,
            contamination=contamination,
            total_rows=len(work),
            anomaly_count=0,
            anomaly_pct=0.0,
            scored_df=work,
            anomalies_df=work.iloc[0:0].copy(),
            elapsed_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )

    X = work[features].astype(float).fillna(0.0).to_numpy()
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    if method == "isolation_forest":
        iso = IsolationForest(
            n_estimators=150,
            contamination=min(max(contamination, 0.005), 0.25),
            random_state=random_state,
            n_jobs=-1,
        )
        preds = iso.fit_predict(X_scaled)
        # Negate decision_function so higher score == more anomalous
        raw_scores = -iso.decision_function(X_scaled)
        is_anom = preds == -1
    elif method == "zscore":
        z_scores = np.abs(X_scaled)
        raw_scores = z_scores.max(axis=1)
        is_anom = raw_scores >= z_threshold
    elif method == "iqr":
        mask_sales = detect_iqr_outliers_mask(work["sales"], multiplier=2.0)
        mask_profit = detect_iqr_outliers_mask(work["profit"], multiplier=2.0)
        mask_disc = detect_iqr_outliers_mask(work["discount"], multiplier=2.0)
        is_anom = (mask_sales | mask_profit | mask_disc).to_numpy()
        raw_scores = np.abs(X_scaled).mean(axis=1)
    else:
        raise ValueError(f"Unsupported anomaly method '{method}'.")

    # Normalize scores to 0..100 severity index for intuitive dashboard display
    min_s, max_s = float(raw_scores.min()), float(raw_scores.max())
    if max_s > min_s:
        severity = np.round((raw_scores - min_s) / (max_s - min_s) * 100.0, 2)
    else:
        severity = np.zeros_like(raw_scores)

    work["is_anomaly"] = is_anom
    work["anomaly_score"] = severity

    # Category baselines for interpretable business labels
    cat_means_df = (
        work.groupby("product_category", observed=True)[["sales", "profit", "discount"]]
        .mean()
        .to_dict(orient="index")
    )
    cat_means = {str(k): {str(mk): float(mv) for mk, mv in v.items()} for k, v in cat_means_df.items()}

    work["anomaly_driver"] = "Normal"
    anom_indices = work.index[work["is_anomaly"]]
    if len(anom_indices) > 0:
        work.loc[anom_indices, "anomaly_driver"] = work.loc[anom_indices].apply(
            lambda r: _classify_anomaly_driver(r, cat_means), axis=1
        )

    anomalies_df = (
        work[work["is_anomaly"]]
        .sort_values("anomaly_score", ascending=False)
        .reset_index(drop=True)
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    anom_cnt = len(anomalies_df)
    anom_pct = round((anom_cnt / len(work) * 100.0) if len(work) else 0.0, 2)

    return AnomalyDetectionResult(
        method=method,
        contamination=contamination,
        total_rows=len(work),
        anomaly_count=anom_cnt,
        anomaly_pct=anom_pct,
        scored_df=work,
        anomalies_df=anomalies_df,
        elapsed_ms=elapsed_ms,
    )


def explain_anomalies_with_llm(
    detection: AnomalyDetectionResult,
    llm_client: LLMClient,
    top_n: int = 6,
    offset: int = 0,
) -> tuple[str, float]:
    """Generate a business-language Markdown narrative explaining top flagged anomalies."""
    if detection.anomalies_df.empty:
        return "No anomalies were flagged under the current sensitivity settings.", 0.0

    cols = [
        c
        for c in [
            "order_id",
            "order_date",
            "region",
            "country",
            "product_category",
            "sub_category",
            "sales",
            "quantity",
            "discount",
            "profit",
            "profit_margin_pct",
            "anomaly_score",
            "anomaly_driver",
        ]
        if c in detection.anomalies_df.columns
    ]
    top_df = detection.anomalies_df.iloc[offset:offset + top_n][cols].copy()
    if top_df.empty:
        raise ValueError("No flagged lines in that range.")
    top_df.insert(0, "rank", range(offset + 1, offset + len(top_df) + 1))
    if "order_date" in top_df.columns and pd.api.types.is_datetime64_any_dtype(top_df["order_date"]):
        top_df["order_date"] = top_df["order_date"].dt.strftime("%Y-%m-%d")

    baseline_df = (
        detection.scored_df.groupby("product_category", observed=True)
        .agg(
            avg_sales=("sales", "mean"),
            avg_profit=("profit", "mean"),
            avg_discount=("discount", "mean"),
            avg_margin_pct=("profit_margin_pct", "mean"),
        )
        .round(2)
        .reset_index()
    )

    system_msg = (
        "You are a senior retail finance & risk analyst explaining ML-flagged transaction "
        "anomalies to business stakeholders. Use a single Markdown bullet per flagged line, "
        "at most 45 words each. Include rank and exact order ID, compare one supplied value "
        "to its category baseline, suggest a possible cause and one action to verify it. "
        "Use only supplied numbers. Discounts are fractions. Finish with one short recommendation."
    )
    user_msg = (
        f"Detection Method: {detection.method} | Total Rows Scanned: {detection.total_rows:,} | "
        f"Flagged Anomalies: {detection.anomaly_count:,} ({detection.anomaly_pct}%)\n\n"
        f"### Category Baselines\n{_df_to_markdown_safe(baseline_df)}\n\n"
        f"### Flagged lines {offset + 1} to {offset + len(top_df)}\n{_df_to_markdown_safe(top_df)}"
    )
    resp = llm_client.chat(
        [{"role": "system", "content": system_msg}, {"role": "user", "content": user_msg}],
        temperature=0.2,
    )
    if resp.truncated:
        raise LLMError("The explanation was truncated. Try fewer lines per page.")
    return resp.content, resp.elapsed_seconds
