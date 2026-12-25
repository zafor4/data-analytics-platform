"""Tab 3 — Conversational AI Assistant (Task B2/B4/B5, Task C3 Auto-Viz, Task C4 Export, Task D4 ReAct)."""

from __future__ import annotations

from typing import Any, Dict, List

import pandas as pd
import streamlit as st

from src.advanced.react_agent import ReActAnalyticsAgent
from src.config import LLMConfig
from src.data.loader import DataBackend
from src.llm.client import LLMClient
from src.llm.memory import ConversationMemory
from src.llm.pipeline import NLQueryPipeline
from src.viz.auto_chart import render_ai_chart
from src.viz.exporter import export_report_docx, export_report_pdf
from ui.helpers import render_chart_with_exports, run_with_elapsed_timer

SAMPLE_QUESTIONS: List[str] = [
    "Which region has the highest total revenue and average margin?",
    "Show yearly turnover and earnings trends for the selected years.",
    "Compare top 8 sub-categories by net profit and average promo discount.",
    "Break down that top region by product category and show profit margin.",
    "Is there a correlation between discount and profit across orders?",
]


def _ensure_assistant_state() -> None:
    """Initialize persistent session state for conversational memory and chat log."""
    if "conv_memory" not in st.session_state:
        st.session_state["conv_memory"] = ConversationMemory(max_turns=5)
    if "assistant_history" not in st.session_state:
        st.session_state["assistant_history"] = []


def render_assistant_tab(
    df: pd.DataFrame,
    backend: DataBackend,
    applied_filters: Dict[str, Any],
    llm_config: LLMConfig,
) -> None:
    """Render the live Natural Language Analytics Assistant with auto-viz and PDF/Word export."""
    _ensure_assistant_state()
    memory: ConversationMemory = st.session_state["conv_memory"]

    if df.empty:
        st.warning("No records match the active global filters. Adjust filters in the sidebar.")
        return

    # Header bar: engine mode, 5-turn memory indicator, and Reset Session button (Task B4)
    h1, h2, h3 = st.columns([3.2, 1.5, 1.3])
    with h1:
        engine_mode = st.radio(
            "Reasoning Mode",
            options=["Standard 3-Phase Pipeline (Task B2)", "ReAct Multi-Turn Agent (Task D4)"],
            horizontal=True,
            key="ai_engine_mode",
        )
    with h2:
        st.metric("Session Memory", f"{len(memory)} / {memory.max_turns} turns")
    with h3:
        st.markdown("<div style='height:14px;'></div>", unsafe_allow_html=True)
        if st.button("Reset Session", use_container_width=True, help="Clears 5-turn conversation history and chat log"):
            memory.reset()
            st.session_state["assistant_history"] = []
            st.rerun()

    if not llm_config.is_configured:
        st.info(
            "Configure an LLM API key (or local Ollama) in the **Sidebar → LLM Provider Settings** "
            "or your `.env` file to run live natural-language queries."
        )

    # Quick-start example prompt chips
    st.caption("Quick sample questions (click to run — includes synonym & follow-up examples):")
    q_cols = st.columns(len(SAMPLE_QUESTIONS))
    selected_sample = None
    for idx, q_text in enumerate(SAMPLE_QUESTIONS):
        short_label = q_text[:34] + "..." if len(q_text) > 34 else q_text
        if q_cols[idx].button(short_label, key=f"sample_q_{idx}", help=q_text, use_container_width=True):
            selected_sample = q_text

    # Natural language input box
    with st.form("nl_query_form", clear_on_submit=True):
        user_q = st.text_input(
            "Ask a plain-English question about the active dataset slice:",
            placeholder="e.g., Which country generated the highest revenue in Technology?",
        )
        submitted = st.form_submit_button("Ask AI Analyst", type="primary")

    question_to_run = selected_sample or (user_q.strip() if submitted and user_q.strip() else None)

    if question_to_run:
        client = LLMClient(llm_config)
        if "ReAct" in engine_mode:
            agent = ReActAnalyticsAgent(llm_client=client, schema=backend.schema, max_steps=5)
            res, elapsed = run_with_elapsed_timer(
                agent.run,
                question_to_run,
                df,
                label="Running ReAct Multi-Turn Reasoning Agent...",
            )
            st.session_state["assistant_history"].append(
                {
                    "mode": "react",
                    "question": question_to_run,
                    "filters": dict(applied_filters),
                    "row_count": len(df),
                    "model": f"{llm_config.provider} / {llm_config.model}",
                    "success": res.success,
                    "answer_markdown": res.final_answer,
                    "caption": res.chart_caption,
                    "result_df": res.result_df,
                    "preferred_chart": res.recommended_chart_type or "auto",
                    "react_steps": res.steps,
                    "total_elapsed_s": res.total_elapsed_s or elapsed,
                    "truncated_warning": False,
                    "retried": False,
                    "generated_code": "",
                }
            )
        else:
            pipeline = NLQueryPipeline(llm_client=client, schema=backend.schema, memory=memory)
            res, elapsed = run_with_elapsed_timer(
                pipeline.run,
                question_to_run,
                df,
                label="Executing 3-Phase NL-to-Code Pipeline...",
            )
            st.session_state["assistant_history"].append(
                {
                    "mode": "pipeline",
                    "question": question_to_run,
                    "filters": dict(applied_filters),
                    "row_count": len(df),
                    "model": f"{llm_config.provider} / {llm_config.model}",
                    "success": res.success,
                    "answer_markdown": res.answer_markdown,
                    "caption": res.caption,
                    "result_df": res.result_df,
                    "preferred_chart": "auto",
                    "generated_code": res.generated_code,
                    "retried": res.retried,
                    "initial_error": res.initial_error,
                    "identified_columns": res.identified_columns,
                    "phase_timings_s": res.phase_timings_s,
                    "total_elapsed_s": res.total_elapsed_s or elapsed,
                    "truncated_warning": res.truncated_warning,
                }
            )

    # Render conversation history (newest first for immediate visibility)
    history = st.session_state["assistant_history"]
    if not history:
        st.markdown(
            "Ask any question above to see **schema-aware code generation**, **sandboxed execution**, "
            "**auto-selected interactive visualizations**, and **one-click PDF/Word reporting**."
        )
        return

    for idx in range(len(history) - 1, -1, -1):
        entry = history[idx]
        with st.container(border=True):
            badge = "ReAct Agent" if entry["mode"] == "react" else "3-Phase Pipeline"
            st.markdown(f"#### Q{idx + 1}: {entry['question']}")
            meta_parts = [f"Mode: **{badge}**", f"Elapsed: **{entry['total_elapsed_s']:.2f}s**"]
            if entry.get("retried"):
                meta_parts.append("Auto-Retry: **Recovered after initial error**")
            if entry.get("identified_columns"):
                meta_parts.append(f"Matched Columns: `{', '.join(entry['identified_columns'])}`")
            st.caption(" | ".join(meta_parts))

            if entry.get("truncated_warning"):
                st.warning("LLM output hit `finish_reason=length` (truncated). Consider asking a narrower question.")

            st.markdown(entry["answer_markdown"])

            # Task C3: AI-Driven Auto Visualization + User Override + 1-sentence LLM Caption
            res_df: pd.DataFrame | None = entry.get("result_df")
            rendered_fig = None
            if res_df is not None and not res_df.empty:
                st.divider()
                v_c1, v_c2 = st.columns([3.5, 1.5])
                with v_c2:
                    override = st.selectbox(
                        "Chart Type Override",
                        options=["auto", "bar", "line", "scatter", "table"],
                        index=["auto", "bar", "line", "scatter", "table"].index(
                            entry.get("preferred_chart", "auto")
                        ),
                        key=f"chart_override_{idx}",
                    )
                spec = render_ai_chart(
                    res_df,
                    override_type=override,
                    title=f"AI Chart: {entry['question'][:70]}",
                )
                with v_c1:
                    st.caption(
                        f"Auto-selection: **{spec.recommended_type.upper()}** "
                        f"({spec.reason})"
                    )

                if spec.figure is not None:
                    rendered_fig = spec.figure
                    render_chart_with_exports(
                        spec.figure,
                        key_prefix=f"ai_chart_{idx}",
                        filename_stem=f"ai_query_{idx + 1}",
                        caption=f"AI Caption: {entry.get('caption', '')}",
                    )
                else:
                    st.dataframe(res_df, use_container_width=True, hide_index=True)
                    if entry.get("caption"):
                        st.caption(f"AI Caption: {entry['caption']}")

                with st.expander("View Query Result Data Table"):
                    st.dataframe(res_df, use_container_width=True, hide_index=True)

            # Technical transparency panels
            if entry["mode"] == "pipeline" and entry.get("generated_code"):
                with st.expander("Generated Code, Sandbox Security & Phase Timings"):
                    st.code(entry["generated_code"], language="python")
                    if entry.get("retried") and entry.get("initial_error"):
                        st.info(f"Initial execution error auto-corrected: `{entry['initial_error']}`")
                    if entry.get("phase_timings_s"):
                        st.json(entry["phase_timings_s"])

            if entry["mode"] == "react" and entry.get("react_steps"):
                with st.expander(f"ReAct Reasoning Chain Debug Panel ({len(entry['react_steps'])} steps)", expanded=False):
                    for step in entry["react_steps"]:
                        st.markdown(f"**Step {step.step_number}** ({step.elapsed_seconds:.2f}s) — Tool: `{step.action}`")
                        if step.thought:
                            st.markdown(f"- **Thought:** {step.thought}")
                        if step.action_input:
                            st.code(step.action_input, language="python" if step.action == "query_data" else "text")
                        st.markdown(f"- **Observation:**\n{step.observation}")
                        st.divider()

            # Task C4: One-click PDF & Word (.docx) Export of AI Assistant Response
            dataset_meta = {
                "Dataset": backend.schema.dataset_name,
                "Active Rows": f"{entry['row_count']:,} / {len(backend.df):,}",
                "Columns": backend.schema.column_count,
                "LLM Model": entry["model"],
            }
            chart_list = [(entry.get("caption", ""), rendered_fig)] if rendered_fig is not None else []
            ex1, ex2, _ = st.columns([1.4, 1.4, 4.2])
            with ex1:
                if st.button("Export PDF Report", key=f"prep_pdf_{idx}", use_container_width=True):
                    st.session_state[f"pdf_bytes_{idx}"] = export_report_pdf(
                        title=f"AI Analytical Report — Query #{idx + 1}",
                        question=entry["question"],
                        narrative_markdown=entry["answer_markdown"],
                        dataset_metadata=dataset_meta,
                        applied_filters=entry["filters"],
                        chart_figures=chart_list,
                        result_df=res_df,
                    )
                if f"pdf_bytes_{idx}" in st.session_state:
                    st.download_button(
                        "Download PDF",
                        data=st.session_state[f"pdf_bytes_{idx}"],
                        file_name=f"ai_analytics_report_q{idx + 1}.pdf",
                        mime="application/pdf",
                        key=f"dl_pdf_{idx}",
                        use_container_width=True,
                    )
            with ex2:
                if st.button("Export Word (.docx)", key=f"prep_docx_{idx}", use_container_width=True):
                    st.session_state[f"docx_bytes_{idx}"] = export_report_docx(
                        title=f"AI Analytical Report — Query #{idx + 1}",
                        question=entry["question"],
                        narrative_markdown=entry["answer_markdown"],
                        dataset_metadata=dataset_meta,
                        applied_filters=entry["filters"],
                        chart_figures=chart_list,
                        result_df=res_df,
                    )
                if f"docx_bytes_{idx}" in st.session_state:
                    st.download_button(
                        "Download Word (.docx)",
                        data=st.session_state[f"docx_bytes_{idx}"],
                        file_name=f"ai_analytics_report_q{idx + 1}.docx",
                        mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                        key=f"dl_docx_{idx}",
                        use_container_width=True,
                    )
