"""Tab 4 — Task D Advanced Features Lab (D3 Anomaly Detection + D4 Multi-Turn ReAct Studio)."""

from __future__ import annotations

from typing import Any, Dict

import pandas as pd
import plotly.express as px
import streamlit as st

from src.advanced.anomaly import detect_anomalies, explain_anomalies_with_llm
from src.advanced.react_agent import ReActAnalyticsAgent
from src.config import CHART_PALETTE, LLMConfig
from src.data.loader import DataBackend
from src.llm.client import LLMClient, LLMError
from src.viz.auto_chart import render_ai_chart
from src.viz.charts import build_anomaly_scatter_chart
from src.viz.exporter import export_report_docx, export_report_pdf
from src.viz.theme import apply_consistent_theme
from ui.helpers import render_chart_with_exports, run_with_elapsed_timer


def render_advanced_tab(
    df: pd.DataFrame,
    backend: DataBackend,
    applied_filters: Dict[str, Any],
    llm_config: LLMConfig,
) -> None:
    """Render Task D3 (ML/Statistical Anomaly Detection) and Task D4 (ReAct Reasoning Lab)."""
    if df.empty:
        st.warning("No records match the current global filters. Adjust filters in the sidebar.")
        return

    sec_d3, sec_d4 = st.tabs([
        "D3: Anomaly Detection & LLM Narratives",
        "D4: Multi-Turn ReAct Reasoning Agent",
    ])

    # ==========================================================================
    # TASK D3 — Anomaly Detection
    # ==========================================================================
    with sec_d3:
        st.subheader("ML & Statistical Anomaly Detection Studio (Task D3)")
        st.caption(
            "Flags unusual transactions using scikit-learn Isolation Forest, Z-Score, or IQR, "
            "highlights them interactively, and uses the LLM to explain each anomaly in business terms."
        )

        ctrl1, ctrl2, ctrl3 = st.columns([1.8, 2.0, 1.5])
        method = ctrl1.selectbox(
            "Detection Algorithm",
            options=["isolation_forest", "zscore", "iqr"],
            format_func=lambda m: {
                "isolation_forest": "Isolation Forest (Multivariate ML)",
                "zscore": "Standardized Z-Score (Statistical)",
                "iqr": "Interquartile Range — 2.0×IQR",
            }[m],
            key="anom_method",
        )
        contamination = ctrl2.slider(
            "Expected Anomaly Rate (Isolation Forest Contamination)",
            min_value=0.005,
            max_value=0.08,
            value=0.02,
            step=0.005,
            disabled=(method != "isolation_forest"),
            key="anom_contamination",
        )
        z_thresh = ctrl3.slider(
            "Z-Score Threshold",
            min_value=2.0,
            max_value=5.0,
            value=3.0,
            step=0.25,
            disabled=(method != "zscore"),
            key="anom_zthresh",
        )

        detection = detect_anomalies(
            df,
            method=method,
            contamination=contamination,
            z_threshold=z_thresh,
        )

        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Rows Scanned", f"{detection.total_rows:,}")
        m2.metric("Anomalies Flagged", f"{detection.anomaly_count:,}")
        m3.metric("Anomaly Rate", f"{detection.anomaly_pct:.2f}%")
        m4.metric("Detection Latency", f"{detection.elapsed_ms:.1f} ms")

        viz_c1, viz_c2 = st.columns([1.4, 1.0])
        with viz_c1:
            anom_fig = build_anomaly_scatter_chart(detection.scored_df)
            render_chart_with_exports(anom_fig, "d3_anom_scatter", "anomaly_detection_scatter")
        with viz_c2:
            if not detection.anomalies_df.empty:
                drv = (
                    detection.anomalies_df["anomaly_driver"]
                    .value_counts()
                    .reset_index()
                )
                drv.columns = ["Anomaly Driver", "Count"]
                drv_fig = px.bar(
                    drv,
                    x="Count",
                    y="Anomaly Driver",
                    orientation="h",
                    color="Anomaly Driver",
                    color_discrete_sequence=CHART_PALETTE,
                )
                drv_fig.update_layout(showlegend=False)
                drv_fig = apply_consistent_theme(drv_fig, "Flagged Anomalies by Business Driver", x_title="Order Count", height=450)
                render_chart_with_exports(drv_fig, "d3_anom_drivers", "anomaly_drivers_bar")

        st.markdown("#### Top Flagged Anomalous Orders")
        display_cols = [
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
        st.dataframe(detection.anomalies_df[display_cols].head(50), use_container_width=True, hide_index=True)

        top_n_explain = st.slider("Number of Top Anomalies to Explain with LLM", 3, 10, 5, key="anom_top_n")
        if st.button("Generate LLM Business Explanation for Flagged Anomalies", type="primary"):
            client = LLMClient(llm_config)
            try:
                (narrative, llm_s), _ = run_with_elapsed_timer(
                    explain_anomalies_with_llm,
                    detection,
                    client,
                    top_n=top_n_explain,
                    label="Synthesizing business explanations for flagged anomalies...",
                )
                st.session_state["d3_anom_narrative"] = (narrative, llm_s)
            except LLMError as exc:
                st.error(f"LLM explanation error: {exc}")

        if "d3_anom_narrative" in st.session_state:
            nar_text, nar_s = st.session_state["d3_anom_narrative"]
            with st.container(border=True):
                st.markdown("### LLM Business Anomaly Briefing")
                st.caption(f"Generated in {nar_s:.2f}s | Method: `{method}`")
                st.markdown(nar_text)

                dataset_meta = {
                    "Dataset": backend.schema.dataset_name,
                    "Active Rows": f"{len(df):,} / {len(backend.df):,}",
                    "Anomaly Method": method,
                    "Flagged Anomalies": f"{detection.anomaly_count:,} ({detection.anomaly_pct}%)",
                }
                ec1, ec2, _ = st.columns([1.4, 1.4, 4.2])
                with ec1:
                    if st.button("Prepare Anomaly PDF", key="d3_prep_pdf", use_container_width=True):
                        st.session_state["d3_pdf"] = export_report_pdf(
                            title="ML Anomaly Detection & Business Explanation Report",
                            narrative_markdown=nar_text,
                            dataset_metadata=dataset_meta,
                            applied_filters=applied_filters,
                            chart_figures=[("Anomaly Detection Map", anom_fig)],
                            result_df=detection.anomalies_df[display_cols].head(15),
                        )
                    if "d3_pdf" in st.session_state:
                        st.download_button(
                            "Download Anomaly PDF",
                            data=st.session_state["d3_pdf"],
                            file_name="anomaly_detection_report.pdf",
                            mime="application/pdf",
                            use_container_width=True,
                        )
                with ec2:
                    if st.button("Prepare Anomaly Word (.docx)", key="d3_prep_docx", use_container_width=True):
                        st.session_state["d3_docx"] = export_report_docx(
                            title="ML Anomaly Detection & Business Explanation Report",
                            narrative_markdown=nar_text,
                            dataset_metadata=dataset_meta,
                            applied_filters=applied_filters,
                            chart_figures=[("Anomaly Detection Map", anom_fig)],
                            result_df=detection.anomalies_df[display_cols].head(15),
                        )
                    if "d3_docx" in st.session_state:
                        st.download_button(
                            "Download Anomaly Word",
                            data=st.session_state["d3_docx"],
                            file_name="anomaly_detection_report.docx",
                            mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                            use_container_width=True,
                        )

    # ==========================================================================
    # TASK D4 — Multi-Turn ReAct Reasoning Lab
    # ==========================================================================
    with sec_d4:
        st.subheader("Multi-Turn ReAct Agent Workbench (Task D4)")
        st.caption(
            "Custom Thought -> Action -> Observation loop built from scratch with 4 analytical tools: "
            "`inspect_schema`, `query_data`, `detect_anomalies`, and `visualize_result`."
        )

        st.markdown(
            """
| Tool | Responsibility |
| :--- | :--- |
| `inspect_schema` | Checks exact column types, ranges, and category names before querying |
| `query_data` | Executes AST-audited sandboxed pandas analytics code on live data |
| `detect_anomalies` | Runs Isolation Forest anomaly detection on any requested slice |
| `visualize_result` | Selects & configures an interactive Plotly chart for the latest observation |
"""
        )

        preset_react_queries = [
            "Find which product category has the lowest profit margin, inspect its anomalies using detect_anomalies, and visualize sub-category profitability.",
            "Compare revenue growth across regions for the selected years, identify the fastest growing market, and chart the trend.",
            "Investigate whether high-discount orders in EMEA or Southeast Asia are driving severe losses and visualize the worst sub-categories.",
        ]
        p_cols = st.columns(3)
        chosen_q = None
        for i, pq in enumerate(preset_react_queries):
            if p_cols[i].button(f"Multi-Step Demo #{i + 1}", key=f"react_preset_{i}", help=pq, use_container_width=True):
                chosen_q = pq

        with st.form("react_lab_form"):
            custom_react_q = st.text_area(
                "Enter a complex multi-step analytical task:",
                value=chosen_q or "",
                placeholder="e.g., Identify the most unprofitable sub-category, run anomaly detection on it, and recommend pricing guardrails.",
                height=80,
            )
            max_steps = st.slider("Max Reasoning Steps", 2, 6, 5)
            run_react = st.form_submit_button("Run ReAct Agent", type="primary")

        final_q = chosen_q or (custom_react_q.strip() if run_react and custom_react_q.strip() else None)
        if final_q:
            client = LLMClient(llm_config)
            agent = ReActAnalyticsAgent(llm_client=client, schema=backend.schema, max_steps=max_steps)
            res, _ = run_with_elapsed_timer(
                agent.run,
                final_q,
                df,
                label="Executing Multi-Turn ReAct Reasoning Loop...",
            )
            st.session_state["last_react_lab_run"] = res

        if "last_react_lab_run" in st.session_state:
            run_res = st.session_state["last_react_lab_run"]
            with st.container(border=True):
                st.markdown(f"### Final Answer ({len(run_res.steps)} steps in {run_res.total_elapsed_s:.2f}s)")
                st.markdown(run_res.final_answer)

                if run_res.result_df is not None and not run_res.result_df.empty:
                    spec = render_ai_chart(
                        run_res.result_df,
                        override_type=run_res.recommended_chart_type or "auto",
                        title="ReAct Agent Supporting Visualization",
                    )
                    if spec.figure is not None:
                        render_chart_with_exports(
                            spec.figure,
                            key_prefix="d4_react_fig",
                            filename_stem="react_agent_chart",
                            caption=run_res.chart_caption,
                        )

                with st.expander(f"Collapsible Reasoning Chain Debug Panel ({len(run_res.steps)} steps)", expanded=True):
                    for step in run_res.steps:
                        st.markdown(
                            f"**Step {step.step_number}** · Tool: `{step.action}` · Latency: `{step.elapsed_seconds:.2f}s`"
                        )
                        if step.thought:
                            st.markdown(f"> **Thought:** {step.thought}")
                        if step.action_input:
                            st.code(step.action_input, language="python" if step.action == "query_data" else "text")
                        st.markdown(f"**Observation:**\n{step.observation}")
                        st.divider()
