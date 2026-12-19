"""Shared UI helpers: live elapsed-time inference indicator and individual chart export controls."""

from __future__ import annotations

import concurrent.futures
import time
from typing import Any, Callable, Tuple, TypeVar

import plotly.graph_objects as go
import streamlit as st

from src.viz.exporter import figure_to_png_bytes, figure_to_svg_bytes

T = TypeVar("T")


def run_with_elapsed_timer(fn: Callable[..., T], *args: Any, label: str = "Running LLM inference...", **kwargs: Any) -> Tuple[T, float]:
    """Execute a blocking call in a worker thread while showing live elapsed time in Streamlit."""
    placeholder = st.empty()
    t0 = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        future = pool.submit(fn, *args, **kwargs)
        while not future.done():
            elapsed = time.perf_counter() - t0
            placeholder.info(f"⏳ {label} — **{elapsed:.1f}s** elapsed")
            time.sleep(0.15)
        result = future.result()
    total_s = round(time.perf_counter() - t0, 2)
    placeholder.empty()
    return result, total_s


def render_chart_with_exports(
    fig: go.Figure,
    key_prefix: str,
    filename_stem: str,
    caption: str | None = None,
) -> None:
    """Display a Plotly figure with responsive width and on-demand PNG / SVG export buttons (Task C4)."""
    st.plotly_chart(fig, use_container_width=True, key=f"{key_prefix}_plot")
    if caption:
        st.caption(caption)

    col_png, col_svg, _ = st.columns([1.3, 1.3, 5.4])
    png_state_key = f"{key_prefix}_png_bytes"
    svg_state_key = f"{key_prefix}_svg_bytes"

    with col_png:
        if st.button("Prepare PNG", key=f"{key_prefix}_prep_png", use_container_width=True):
            try:
                st.session_state[png_state_key] = figure_to_png_bytes(fig)
            except Exception as exc:
                st.error(f"PNG export error: {exc}")
        if png_state_key in st.session_state:
            st.download_button(
                "Download PNG",
                data=st.session_state[png_state_key],
                file_name=f"{filename_stem}.png",
                mime="image/png",
                key=f"{key_prefix}_dl_png",
                use_container_width=True,
            )

    with col_svg:
        if st.button("Prepare SVG", key=f"{key_prefix}_prep_svg", use_container_width=True):
            try:
                st.session_state[svg_state_key] = figure_to_svg_bytes(fig)
            except Exception as exc:
                st.error(f"SVG export error: {exc}")
        if svg_state_key in st.session_state:
            st.download_button(
                "Download SVG",
                data=st.session_state[svg_state_key],
                file_name=f"{filename_stem}.svg",
                mime="image/svg+xml",
                key=f"{key_prefix}_dl_svg",
                use_container_width=True,
            )
