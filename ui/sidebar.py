"""Task C1 — Persistent Global Filter Panel and Runtime LLM Provider Configuration Sidebar."""

from __future__ import annotations

from typing import Any, Dict, Tuple

import pandas as pd
import streamlit as st

from src.config import LLMConfig
from src.data.loader import DataBackend
from src.data.query_engine import QueryEngine, QueryResult


def render_sidebar(
    backend: DataBackend,
    engine: QueryEngine,
) -> Tuple[QueryResult, Dict[str, Any], LLMConfig]:
    """Render global filters (affecting all visualizations simultaneously) and LLM controls."""
    full_df = backend.df

    all_years = sorted(int(y) for y in full_df["order_year"].dropna().unique())
    min_yr, max_yr = min(all_years), max(all_years)
    all_regions = sorted(full_df["region"].astype(str).unique().tolist())
    all_categories = sorted(full_df["product_category"].astype(str).unique().tolist())
    all_segments = sorted(full_df["customer_segment"].astype(str).unique().tolist())
    all_ship_modes = sorted(full_df["ship_mode"].astype(str).unique().tolist())

    # Initialize persistent session state for global filters
    st.session_state.setdefault("flt_years", (min_yr, max_yr))
    st.session_state.setdefault("flt_regions", all_regions)
    st.session_state.setdefault("flt_categories", all_categories)
    st.session_state.setdefault("flt_segments", all_segments)
    st.session_state.setdefault("flt_ship_modes", all_ship_modes)

    with st.sidebar:
        st.markdown("## Global Controls")
        st.caption("Filters apply simultaneously across all charts, insights, and exports.")

        if st.button("Reset All Filters", use_container_width=True):
            st.session_state["flt_years"] = (min_yr, max_yr)
            st.session_state["flt_regions"] = all_regions
            st.session_state["flt_categories"] = all_categories
            st.session_state["flt_segments"] = all_segments
            st.session_state["flt_ship_modes"] = all_ship_modes
            st.rerun()

        year_range = st.slider(
            "Order Year Range",
            min_value=min_yr,
            max_value=max_yr,
            key="flt_years",
        )
        regions = st.multiselect("Region", options=all_regions, key="flt_regions")
        categories = st.multiselect("Product Category", options=all_categories, key="flt_categories")
        segments = st.multiselect("Customer Segment", options=all_segments, key="flt_segments")
        ship_modes = st.multiselect("Ship Mode", options=all_ship_modes, key="flt_ship_modes")

        # Execute parameterized in-memory DuckDB filter query
        cat_filters: Dict[str, Any] = {}
        if regions and len(regions) < len(all_regions):
            cat_filters["region"] = regions
        if categories and len(categories) < len(all_categories):
            cat_filters["product_category"] = categories
        if segments and len(segments) < len(all_segments):
            cat_filters["customer_segment"] = segments
        if ship_modes and len(ship_modes) < len(all_ship_modes):
            cat_filters["ship_mode"] = ship_modes

        range_filters = {"order_year": (int(year_range[0]), int(year_range[1]))}
        filtered_result = engine.filter_rows(
            categorical_filters=cat_filters,
            range_filters=range_filters,
        )

        # Fallback safeguard if user deselects everything
        if len(regions) == 0 or len(categories) == 0 or len(segments) == 0 or len(ship_modes) == 0:
            filtered_result = QueryResult(
                df=full_df.iloc[0:0].copy(),
                elapsed_ms=filtered_result.elapsed_ms,
                query_mode="filter_rows",
                sql=filtered_result.sql,
                row_count=0,
            )

        st.divider()
        st.markdown("### Active Slice")
        st.metric(
            "Filtered Orders",
            f"{filtered_result.row_count:,}",
            delta=f"{round(filtered_result.row_count / max(len(full_df), 1) * 100, 1)}% of total",
        )
        st.caption(f"Backend query latency: **{filtered_result.elapsed_ms:.2f} ms** ({backend.storage_mode})")

        st.divider()
        with st.expander("LLM Provider Settings", expanded=False):
            default_cfg = LLMConfig()
            providers = ["openai", "anthropic", "openai_compatible", "ollama"]
            default_idx = providers.index(default_cfg.provider) if default_cfg.provider in providers else 0

            provider = st.selectbox("Provider", options=providers, index=default_idx, key="llm_provider")
            temp_cfg = LLMConfig(provider=provider)
            model = st.text_input("Model Name", value=temp_cfg.model, key=f"llm_model_{provider}")
            base_url = st.text_input("Base URL", value=temp_cfg.base_url, key=f"llm_url_{provider}")
            api_key = ""
            if provider != "ollama":
                api_key = st.text_input(
                    "API Key",
                    value=temp_cfg.api_key if not temp_cfg.api_key.startswith("your-") else "",
                    type="password",
                    key=f"llm_key_{provider}",
                    help="Stored only in session memory; never written to disk.",
                )
            else:
                api_key = "ollama"

            timeout_s = st.number_input("Timeout (s)", min_value=10, max_value=120, value=45, step=5)
            llm_cfg = LLMConfig(
                provider=provider,
                api_key=api_key,
                model=model,
                base_url=base_url,
                timeout_seconds=float(timeout_s),
            )
            if llm_cfg.is_configured:
                st.success(f"Ready: `{llm_cfg.provider}` / `{llm_cfg.model}`")
            else:
                st.warning("Enter an API key or select local Ollama to enable live AI queries.")

    applied_filters_summary: Dict[str, Any] = {
        "Order Year Range": f"{year_range[0]} – {year_range[1]}",
        "Regions": ", ".join(regions) if regions else "None",
        "Product Categories": ", ".join(categories) if categories else "None",
        "Customer Segments": ", ".join(segments) if segments else "None",
        "Ship Modes": ", ".join(ship_modes) if ship_modes else "None",
    }
    return filtered_result, applied_filters_summary, llm_cfg
