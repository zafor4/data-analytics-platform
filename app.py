"""Main Streamlit application entry point for the AI-Powered Data Analytics Platform.

Single Run Command (per Section 7.2):
    streamlit run app.py

Wires together:
- Task A: In-memory DuckDB + PyArrow data backend, schema inspector, quality profiler, QueryEngine
- Task B: Schema-aware custom LLM pipeline, AST security sandbox, 5-turn memory, preset insights
- Task C: 4-tab responsive dashboard (1280px+), global filters, 8 Plotly charts, auto-viz, PDF/DOCX/PNG/SVG export
- Task D: D3 ML Anomaly Detection (Isolation Forest) & D4 Custom Multi-Turn ReAct Reasoning Agent
"""

from __future__ import annotations

import streamlit as st

from src.config import DATASET_NAME
from src.data.loader import DataBackend, build_data_backend
from src.data.query_engine import QueryEngine
from ui.sidebar import render_sidebar
from ui.tab_advanced import render_advanced_tab
from ui.tab_assistant import render_assistant_tab
from ui.tab_explore import render_exploration_tab
from ui.tab_overview import render_overview_tab


@st.cache_resource(show_spinner="Initializing in-memory DuckDB + PyArrow analytics backend...")
def get_data_backend() -> DataBackend:
    """Load, clean, profile, and cache the in-memory data backend once per server process."""
    return build_data_backend()


def inject_custom_css() -> None:
    """Apply clean, responsive visual polish optimized for 1280px+ desktop displays."""
    st.markdown(
        """
        <style>
            .block-container {
                padding-top: 1.4rem;
                padding-bottom: 2rem;
                max-width: 1480px;
            }
            div[data-testid="stMetric"] {
                background-color: #F8FAFC;
                border: 1px solid #E2E8F0;
                border-radius: 10px;
                padding: 12px 16px;
            }
            .hero-banner {
                background: linear-gradient(90deg, #0F172A 0%, #1E3A8A 65%, #0EA5E9 100%);
                color: white;
                padding: 18px 24px;
                border-radius: 12px;
                margin-bottom: 18px;
            }
            .hero-banner h1 {
                margin: 0;
                font-size: 1.65rem;
                font-weight: 700;
                color: white;
            }
            .hero-banner p {
                margin: 4px 0 0 0;
                font-size: 0.92rem;
                color: #E2E8F0;
            }
        </style>
        """,
        unsafe_allow_html=True,
    )


def main() -> None:
    """Configure page layout, load backend, apply global filters, and render the 4 dashboard tabs."""
    st.set_page_config(
        page_title="AI-Powered Data Analytics & Visualization Platform",
        page_icon="📊",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    inject_custom_css()

    backend = get_data_backend()
    engine = QueryEngine(backend)

    # Sidebar global filter panel + LLM runtime controls
    filtered_result, applied_filters, llm_config = render_sidebar(backend, engine)
    active_df = filtered_result.df

    # Top header banner
    st.markdown(
        f"""
        <div class="hero-banner">
            <h1>AI-Powered Data Analytics &amp; Visualization Platform</h1>
            <p>Dataset: <b>{DATASET_NAME}</b> &nbsp;|&nbsp; Backend: <b>DuckDB + PyArrow ({backend.load_time_ms:.0f}ms cold load)</b> &nbsp;|&nbsp; Active Slice: <b>{len(active_df):,} orders</b></p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    tab_overview, tab_explore, tab_assistant, tab_advanced = st.tabs(
        [
            "1. Overview & Data Quality",
            "2. Visual Exploration (8 Charts)",
            "3. AI Analytics Assistant",
            "4. Advanced Lab (Anomalies & ReAct)",
        ]
    )

    with tab_overview:
        render_overview_tab(active_df, backend, engine, applied_filters, llm_config)

    with tab_explore:
        render_exploration_tab(active_df)

    with tab_assistant:
        render_assistant_tab(active_df, backend, applied_filters, llm_config)

    with tab_advanced:
        render_advanced_tab(active_df, backend, applied_filters, llm_config)


if __name__ == "__main__":
    main()
