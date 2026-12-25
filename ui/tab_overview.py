"""Tab 1 — Executive Overview, Task A3 Data Quality Summary Card, and Task B3 Preset Insights."""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import streamlit as st

from src.config import LLMConfig
from src.data.loader import DataBackend
from src.data.query_engine import QueryEngine
from src.llm.client import LLMClient, LLMError
from src.llm.insights import PRESET_CONFIG, generate_preset_insight
from src.viz.charts import build_dual_axis_time_series, build_geographic_choropleth
from src.viz.exporter import export_report_docx, export_report_pdf
from ui.helpers import run_with_elapsed_timer


def render_overview_tab(
    df: pd.DataFrame,
    backend: DataBackend,
    engine: QueryEngine,
    applied_filters: Dict[str, Any],
    llm_config: LLMConfig,
) -> None:
    """Render KPI metrics, Data Quality Summary Card, Schema viewer, and Preset LLM Insights."""
    if df.empty:
        st.warning("No records match the current global filters. Adjust filters in the sidebar.")
        return

    # 1. Executive KPI Strip
    total_sales = float(df["sales"].sum())
    total_profit = float(df["profit"].sum())
    margin_pct = (total_profit / total_sales * 100.0) if total_sales > 0 else 0.0
    avg_discount = float(df["discount"].mean() * 100.0)

    k1, k2, k3, k4, k5 = st.columns(5)
    k1.metric("Orders", f"{df['order_id'].nunique():,}")
    k2.metric("Total Revenue", f"${total_sales:,.0f}")
    k3.metric("Total Profit", f"${total_profit:,.0f}")
    k4.metric("Overall Margin", f"{margin_pct:.2f}%")
    k5.metric("Avg Discount", f"{avg_discount:.1f}%")

    st.divider()

    # 2. Task A3: Data Quality Summary Card (Raw vs. Cleaned)
    st.subheader("Data Quality & Validation Summary Card (Task A3)")
    raw_q = backend.raw_quality
    clean_q = backend.clean_quality

    with st.container(border=True):
        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric(
            "Completeness Score",
            f"{clean_q.completeness_score_pct:.2f}%",
            delta=f"+{clean_q.completeness_score_pct - raw_q.completeness_score_pct:.2f}% cleaned",
        )
        c2.metric(
            "Duplicate Rows",
            f"{clean_q.duplicate_rows:,}",
            delta=f"-{raw_q.duplicate_rows - clean_q.duplicate_rows:,} removed",
            delta_color="inverse",
        )
        c3.metric(
            "Missing Cells",
            f"{clean_q.total_missing_cells:,}",
            delta=f"-{raw_q.total_missing_cells - clean_q.total_missing_cells:,} imputed",
            delta_color="inverse",
        )
        c4.metric("IQR Outlier Cells", f"{clean_q.total_iqr_outlier_cells:,}")
        c5.metric("In-Memory Footprint", f"{backend.schema.memory_mb:.2f} MB")

        st.markdown("**Cleaning Pipeline Applied:**")
        for step in clean_q.cleaning_steps_applied:
            st.markdown(f"- {step}")

        col_exp1, col_exp2 = st.columns(2)
        with col_exp1:
            with st.expander("Column-Level Profiling Statistics (IQR Outliers & Missing %)"):
                st.dataframe(clean_q.to_dataframe(), use_container_width=True, hide_index=True)
        with col_exp2:
            with st.expander("Structured Schema JSON Passed to LLM (Task A1)"):
                st.code(backend.schema.to_json(indent=2), language="json")

    st.divider()

    # 3. Task B3: Preset Analytical Insights (Curated Aggregations + Markdown LLM Narrative)
    st.subheader("Automated AI Executive Insights (Task B3)")
    st.caption(
        "Each preset computes deterministic aggregations on your active filtered slice and "
        "asks the LLM to synthesize a formatted Markdown briefing."
    )

    b1, b2, b3 = st.columns(3)
    clicked_preset = None
    if b1.button("Generate Dataset Overview", use_container_width=True, type="primary"):
        clicked_preset = "overview"
    if b2.button("Generate Trend & Comparison", use_container_width=True, type="primary"):
        clicked_preset = "trend_comparison"
    if b3.button("Generate Anomaly & Outlier Report", use_container_width=True, type="primary"):
        clicked_preset = "anomaly_outlier"

    if clicked_preset:
        client = LLMClient(llm_config)
        try:
            report, elapsed = run_with_elapsed_timer(
                generate_preset_insight,
                clicked_preset,
                df,
                backend.schema,
                client,
                label=f"Generating {PRESET_CONFIG[clicked_preset]['title']}...",
            )
            st.session_state["last_preset_insight"] = report
        except LLMError as exc:
            st.error(f"Could not generate insight: {exc}")

    if "last_preset_insight" in st.session_state:
        rep = st.session_state["last_preset_insight"]
        with st.container(border=True):
            st.markdown(f"### {rep.title}")
            st.caption(f"Completed in {rep.elapsed_seconds:.2f}s | Model: `{llm_config.model}`")
            if rep.truncated:
                st.warning("Output was truncated due to max token limit (`finish_reason=length`).")
            st.markdown(rep.markdown_narrative)

            with st.expander("Supporting Verified Aggregation Tables"):
                for tbl_name, tbl_df in rep.supporting_tables.items():
                    st.markdown(f"**{tbl_name}**")
                    st.dataframe(tbl_df, use_container_width=True, hide_index=True)

            # One-click PDF / Word export of Preset Insight (Task C4)
            dataset_meta = {
                "Dataset": backend.schema.dataset_name,
                "Active Rows": f"{len(df):,} / {len(backend.df):,}",
                "Columns": backend.schema.column_count,
                "LLM Model": f"{llm_config.provider} / {llm_config.model}",
            }
            exp_col1, exp_col2, _ = st.columns([1.4, 1.4, 4.2])
            with exp_col1:
                if st.button("Prepare Insight PDF", key="prep_preset_pdf", use_container_width=True):
                    figs = [
                        ("Monthly Revenue & Margin Trend", build_dual_axis_time_series(df)),
                        ("Geographic Distribution", build_geographic_choropleth(df)),
                    ]
                    st.session_state["preset_pdf_bytes"] = export_report_pdf(
                        title=rep.title,
                        narrative_markdown=rep.markdown_narrative,
                        dataset_metadata=dataset_meta,
                        applied_filters=applied_filters,
                        chart_figures=figs,
                    )
                if "preset_pdf_bytes" in st.session_state:
                    st.download_button(
                        "Download PDF",
                        data=st.session_state["preset_pdf_bytes"],
                        file_name=f"{rep.preset_key}_report.pdf",
                        mime="application/pdf",
                        use_container_width=True,
                    )
            with exp_col2:
                if st.button("Prepare Insight Word (.docx)", key="prep_preset_docx", use_container_width=True):
                    figs = [
                        ("Monthly Revenue & Margin Trend", build_dual_axis_time_series(df)),
                        ("Geographic Distribution", build_geographic_choropleth(df)),
                    ]
                    st.session_state["preset_docx_bytes"] = export_report_docx(
                        title=rep.title,
                        narrative_markdown=rep.markdown_narrative,
                        dataset_metadata=dataset_meta,
                        applied_filters=applied_filters,
                        chart_figures=figs,
                    )
                if "preset_docx_bytes" in st.session_state:
                    st.download_button(
                        "Download Word (.docx)",
                        data=st.session_state["preset_docx_bytes"],
                        file_name=f"{rep.preset_key}_report.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        use_container_width=True,
                    )
