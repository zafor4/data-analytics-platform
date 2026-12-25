"""Main Flask REST API and Single-Command Web Application Server (Flask + React).

Single Run Command (per Section 7.2):
    python server.py

Serves:
1. Compiled React + Vite single-page application from `frontend/dist/` on http://localhost:5000
2. Full JSON REST API (`/api/*`) powering:
   - Task A: In-memory DuckDB + PyArrow data backend, schema inspection, quality profiling, sub-50ms filtering
   - Task B: Custom LLM client, schema-aware 3-phase NL-to-Code pipeline, AST sandbox, 5-turn memory, preset insights
   - Task C: 8 interactive Plotly visualizations, AI auto-chart engine + override, one-click PDF/DOCX/PNG/SVG exports
   - Task D: D3 Isolation Forest / Z-Score / IQR Anomaly Detection & D4 Custom Multi-Turn ReAct Reasoning Agent
"""

from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from flask import Flask, Response, jsonify, request, send_from_directory
from werkzeug.exceptions import BadRequest

from src.advanced.anomaly import detect_anomalies, explain_anomalies_with_llm
from src.advanced.react_agent import ReActAnalyticsAgent
from src.config import CHART_PALETTE, LLMConfig, PROJECT_ROOT
from src.data.loader import DataBackend, build_data_backend
from src.data.overview import summarize
from src.data.query_engine import QueryEngine
from src.llm.client import LLMClient, LLMError
from src.llm.insights import generate_preset_insight
from src.llm.memory import ConversationMemory, ConversationTurn
from src.llm.pipeline import NLQueryPipeline
from src.viz.auto_chart import render_ai_chart
from src.viz.charts import (
    build_animated_bubble_chart,
    build_anomaly_scatter_chart,
    build_correlation_or_pivot_heatmap,
    build_distribution_plot,
    build_dual_axis_time_series,
    build_geographic_choropleth,
    build_grouped_bar_drilldown,
    build_hierarchy_or_sankey,
    build_scatter_regression_ci,
)
from src.viz.exporter import (
    export_report_docx,
    export_report_pdf,
    figure_to_png_bytes,
    figure_to_svg_bytes,
)
from src.viz.theme import apply_consistent_theme

FRONTEND_DIST = PROJECT_ROOT / "frontend" / "dist"


def _fig_to_dict(fig: Optional[go.Figure]) -> Optional[Dict[str, Any]]:
    """Serialize a Plotly figure cleanly into a JSON-compatible dictionary."""
    if fig is None:
        return None
    return json.loads(fig.to_json())


def _df_to_safe_records(df: Optional[pd.DataFrame], max_rows: int = 100) -> Tuple[List[str], List[Dict[str, Any]]]:
    """Convert a pandas DataFrame into JSON-safe column list + row records."""
    if df is None or df.empty:
        return [], []
    sub = df.head(max_rows).copy()
    for col in sub.columns:
        if pd.api.types.is_datetime64_any_dtype(sub[col]):
            sub[col] = sub[col].dt.strftime("%Y-%m-%d")
        elif isinstance(sub[col].dtype, pd.CategoricalDtype):
            sub[col] = sub[col].astype(str)
    records = json.loads(sub.to_json(orient="records", date_format="iso"))
    return [str(c) for c in sub.columns], records


def _build_llm_config_from_payload(llm_payload: Optional[Dict[str, Any]]) -> LLMConfig:
    """Build a runtime LLMConfig merging UI overrides with environment defaults."""
    if not llm_payload:
        return LLMConfig()
    provider = str(llm_payload.get("provider") or os.getenv("LLM_PROVIDER", "openai")).strip().lower()
    defaults = LLMConfig(provider=provider)
    if provider not in {"openai", "openai_compatible", "anthropic", "ollama"}:
        raise BadRequest("Unknown model provider.")
    url = str(llm_payload.get("base_url") or defaults.base_url).strip().rstrip("/")
    if provider != "ollama" and url != defaults.base_url.rstrip("/") and not llm_payload.get("api_key"):
        raise BadRequest("Enter a separate API key for a custom endpoint.")
    return LLMConfig(
        provider=provider,
        api_key=str(llm_payload.get("api_key") or ""),
        model=str(llm_payload.get("model") or ""),
        base_url=url,
        timeout_seconds=float(llm_payload.get("timeout_seconds") or 45),
    )


def create_app(backend: Optional[DataBackend] = None) -> Flask:
    """Application factory creating the configured Flask server with in-memory DuckDB backend."""
    app = Flask(__name__, static_folder=str(FRONTEND_DIST), static_url_path="")
    app.json.sort_keys = False
    app.config["MAX_CONTENT_LENGTH"] = 16 * 1024 * 1024

    @app.errorhandler(BadRequest)
    def invalid_request(error):
        return jsonify(error=error.description), 400


    data_backend = backend if backend is not None else build_data_backend()
    engine = QueryEngine(data_backend)
    full_df = data_backend.df

    # Per-session sliding-window 5-turn conversation memories (Task B4)
    session_memories: Dict[str, ConversationMemory] = {}
    memory_lock = threading.Lock()

    all_years = sorted(int(y) for y in full_df["order_year"].dropna().unique())
    all_regions = sorted(full_df["region"].astype(str).unique().tolist())
    all_categories = sorted(full_df["product_category"].astype(str).unique().tolist())
    all_segments = sorted(full_df["customer_segment"].astype(str).unique().tolist())
    all_ship_modes = sorted(full_df["ship_mode"].astype(str).unique().tolist())
    all_markets = (
        sorted(full_df["market"].astype(str).unique().tolist()) if "market" in full_df.columns else []
    )

    def get_session_memory(session_id: str) -> ConversationMemory:
        with memory_lock:
            if session_id not in session_memories:
                session_memories[session_id] = ConversationMemory(max_turns=5)
            return session_memories[session_id]

    def apply_filters(filters: Optional[Dict[str, Any]]) -> Tuple[pd.DataFrame, float, Dict[str, Any]]:
        """Apply global dashboard filters through DuckDB QueryEngine and return (df, ms, human_summary)."""
        flt = filters or {}
        if not isinstance(flt, dict):
            raise BadRequest("Invalid filters.")
        cat_filters: Dict[str, Any] = {}
        range_filters: Dict[str, Tuple[Any, Any]] = {}

        try:
            year_min = int(flt.get("year_min", min(all_years)))
            year_max = int(flt.get("year_max", max(all_years)))
        except (ValueError, TypeError):
            raise BadRequest("Years must be integers.")
        if year_min > year_max:
            raise BadRequest("Invalid year range.")
        range_filters["order_year"] = (year_min, year_max)

        filter_defs = [
            ("regions", "region", all_regions, "Regions"),
            ("categories", "product_category", all_categories, "Product Categories"),
            ("segments", "customer_segment", all_segments, "Customer Segments"),
            ("ship_modes", "ship_mode", all_ship_modes, "Ship Modes"),
        ]
        if all_markets:
            filter_defs.insert(0, ("markets", "market", all_markets, "Markets"))

        summary: Dict[str, Any] = {"Order Year Range": f"{year_min} – {year_max}"}
        empty_requested = False

        for key, col_name, full_opts, label in filter_defs:
            vals = flt.get(key)
            if vals is None:
                summary[label] = "All"
                continue
            if not isinstance(vals, list) or any(v not in full_opts for v in vals):
                raise BadRequest(f"Invalid selection for {label}.")
            vals = list(dict.fromkeys(vals))
            if len(vals) == 0:
                empty_requested = True
                summary[label] = "None"
            elif len(vals) < len(full_opts):
                cat_filters[col_name] = vals
                summary[label] = ", ".join(str(v) for v in vals)
            else:
                summary[label] = "All"

        if empty_requested:
            return full_df.iloc[0:0].copy(), 0.0, summary

        qres = engine.filter_rows(categorical_filters=cat_filters, range_filters=range_filters)
        return qres.df, qres.elapsed_ms, summary

    def build_dashboard_chart(chart_id: str, df: pd.DataFrame, options: Dict[str, Any]) -> go.Figure:
        """Dispatch to one of the 8 Task C2 Plotly visualization builders."""
        if chart_id == "dual_axis":
            return build_dual_axis_time_series(df)
        if chart_id == "choropleth":
            return build_geographic_choropleth(df, metric=str(options.get("metric", "sales")))
        if chart_id == "heatmap":
            return build_correlation_or_pivot_heatmap(df, mode=str(options.get("mode", "correlation")))
        if chart_id == "distribution":
            return build_distribution_plot(
                df,
                metric=str(options.get("metric", "profit_margin_pct")),
                plot_kind=str(options.get("plot_kind", "violin")),
            )
        if chart_id == "hierarchy":
            return build_hierarchy_or_sankey(df, mode=str(options.get("mode", "sunburst")))
        if chart_id == "animated":
            return build_animated_bubble_chart(df)
        if chart_id == "regression":
            return build_scatter_regression_ci(df)
        if chart_id == "bar_drilldown":
            return build_grouped_bar_drilldown(
                df,
                drill_category=options.get("drill_category"),
                barmode=str(options.get("barmode", "group")),
            )
        raise ValueError(f"Unknown chart_id '{chart_id}'.")

    # ==========================================================================
    # API ROUTES
    # ==========================================================================

    @app.get("/api/health")
    def api_health() -> Response:
        return jsonify({"status": "ok", "rows": len(full_df), "storage_mode": data_backend.storage_mode})

    @app.get("/api/bootstrap")
    def api_bootstrap() -> Response:
        default_cfg = LLMConfig()
        return jsonify(
            {
                "dataset_name": data_backend.schema.dataset_name,
                "storage_mode": data_backend.storage_mode,
                "load_time_ms": data_backend.load_time_ms,
                "total_rows": len(full_df),
                "total_columns": len(full_df.columns),
                "memory_mb": data_backend.schema.memory_mb,
                "filter_options": {
                    "min_year": min(all_years),
                    "max_year": max(all_years),
                    "markets": all_markets,
                    "regions": all_regions,
                    "categories": all_categories,
                    "segments": all_segments,
                    "ship_modes": all_ship_modes,
                },
                "schema": data_backend.schema.to_dict(),
                "raw_quality": data_backend.raw_quality.to_dict(),
                "clean_quality": data_backend.clean_quality.to_dict(),
                "default_llm": {
                    "provider": default_cfg.provider,
                    "model": default_cfg.model,
                    "base_url": default_cfg.base_url,
                    "is_configured": default_cfg.is_configured,
                },
            }
        )

    @app.post("/api/overview")
    def api_overview() -> Response:
        payload = request.get_json(silent=True) or {}
        df, elapsed_ms, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify(
                {
                    "row_count": 0,
                    "elapsed_ms": elapsed_ms,
                    "kpis": {
                        "orders": 0,
                        "total_sales": 0.0,
                        "total_profit": 0.0,
                        "margin_pct": 0.0,
                        "avg_discount_pct": 0.0,
                        "countries": 0,
                    },
                    "preview_chart": None,
                    "category_summary": [],
                    "monthly": [],
                    "regions": [],
                }
            )

        total_sales = float(df["sales"].sum())
        total_profit = float(df["profit"].sum())
        margin_pct = (total_profit / total_sales * 100.0) if total_sales > 0 else 0.0
        avg_discount_pct = float(df["discount"].mean() * 100.0)

        cat_records = summarize(df, "product_category")

        return jsonify(
            {
                "row_count": len(df),
                "total_rows": len(full_df),
                "elapsed_ms": elapsed_ms,
                "kpis": {
                    "orders": int(df["order_id"].nunique()),
                    "total_sales": round(total_sales, 2),
                    "total_profit": round(total_profit, 2),
                    "margin_pct": round(margin_pct, 2),
                    "avg_discount_pct": round(avg_discount_pct, 2),
                    "countries": int(df["country"].nunique()),
                },
                "preview_chart": _fig_to_dict(build_dual_axis_time_series(df)),
                "category_summary": cat_records,
                "monthly": summarize(df, "order_month"),
                "regions": summarize(df, "region"),
            }
        )

    @app.post("/api/charts/<chart_id>")
    def api_chart(chart_id: str) -> Response:
        payload = request.get_json(silent=True) or {}
        df, elapsed_ms, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify({"figure": None, "row_count": 0, "elapsed_ms": elapsed_ms})
        try:
            fig = build_dashboard_chart(chart_id, df, payload.get("options") or {})
        except ValueError as exc:
            return jsonify({"error": str(exc)}), 400
        return jsonify({"figure": _fig_to_dict(fig), "row_count": len(df), "elapsed_ms": elapsed_ms})

    @app.post("/api/charts/export")
    def api_chart_export() -> Response:
        payload = request.get_json(silent=True) or {}
        fmt = str(payload.get("format", "png")).lower()
        if fmt not in {"png", "svg"}:
            return jsonify({"error": "Format must be 'png' or 'svg'."}), 400

        fig_json = payload.get("figure")
        chart_id = payload.get("chart_id")
        if fig_json is not None:
            fig = go.Figure(fig_json)
        elif chart_id:
            df, _, _ = apply_filters(payload.get("filters"))
            if df.empty:
                return jsonify({"error": "No data available for active filters."}), 400
            fig = build_dashboard_chart(str(chart_id), df, payload.get("options") or {})
        else:
            return jsonify({"error": "Provide either `chart_id` or `figure`."}), 400

        data = figure_to_png_bytes(fig) if fmt == "png" else figure_to_svg_bytes(fig)
        mime = "image/png" if fmt == "png" else "image/svg+xml"
        fname = f"{payload.get('filename', chart_id or 'chart')}.{fmt}"
        return Response(
            data,
            mimetype=mime,
            headers={"Content-Disposition": f'attachment; filename="{fname}"'},
        )

    @app.post("/api/llm/test")
    def api_llm_test() -> Response:
        payload = request.get_json(silent=True) or {}
        cfg = _build_llm_config_from_payload(payload.get("llm"))
        client = LLMClient(cfg)
        try:
            resp = client.chat(
                [{"role": "user", "content": "Reply strictly with OK."}],
                temperature=0.0,
                # Allow reasoning models room to produce the visible reply.
                max_tokens=256,
            )
            return jsonify(
                {
                    "ok": True,
                    "provider": resp.provider,
                    "model": resp.model,
                    "elapsed_seconds": resp.elapsed_seconds,
                    "reply": resp.content,
                }
            )
        except LLMError as exc:
            return jsonify({"ok": False, "error": str(exc)}), 400

    @app.post("/api/insights")
    def api_insights() -> Response:
        payload = request.get_json(silent=True) or {}
        preset_key = str(payload.get("preset", "overview"))
        df, _, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify({"error": "No rows match the active filters."}), 400

        cfg = _build_llm_config_from_payload(payload.get("llm"))
        client = LLMClient(cfg)
        try:
            rep = generate_preset_insight(preset_key, df, data_backend.schema, client)
        except (LLMError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        tables_payload = []
        for tname, tdf in rep.supporting_tables.items():
            cols, rows = _df_to_safe_records(tdf, max_rows=20)
            tables_payload.append({"name": tname, "columns": cols, "rows": rows})

        return jsonify(
            {
                "preset_key": rep.preset_key,
                "title": rep.title,
                "markdown_narrative": rep.markdown_narrative,
                "supporting_tables": tables_payload,
                "elapsed_seconds": rep.elapsed_seconds,
                "truncated": rep.truncated,
                "model": cfg.model,
            }
        )

    @app.post("/api/assistant/query")
    def api_assistant_query() -> Response:
        payload = request.get_json(silent=True) or {}
        question = str(payload.get("question") or "").strip()
        if not question:
            return jsonify({"error": "Question cannot be empty."}), 400

        mode = str(payload.get("mode", "pipeline")).lower()
        session_id = str(payload.get("session_id") or "default")
        df, _, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify({"error": "No rows match the active filters."}), 400

        cfg = _build_llm_config_from_payload(payload.get("llm"))
        client = LLMClient(cfg)
        memory = get_session_memory(session_id)

        if mode == "react":
            max_steps = max(1, min(8, int(payload.get("max_steps", 5))))
            agent = ReActAnalyticsAgent(llm_client=client, schema=data_backend.schema, max_steps=max_steps)
            context = memory.to_formatting_context()
            res = agent.run(f"Previous exchanges:\n{context}\nCurrent question: {question}" if len(memory) else question, df)
            if res.success:
                memory.add_turn(ConversationTurn(question, "", res.final_answer[:450], res.final_answer, res.chart_caption))
            cols, rows = _df_to_safe_records(res.result_df, max_rows=100)
            spec = (
                render_ai_chart(
                    res.result_df,
                    override_type=res.recommended_chart_type or "auto",
                    title=f"AI Chart: {question[:72]}",
                )
                if res.result_df is not None and not res.result_df.empty
                else None
            )
            return jsonify(
                {
                    "mode": "react",
                    "question": question,
                    "success": res.success,
                    "answer_markdown": res.final_answer,
                    "caption": res.chart_caption,
                    "result_columns": cols,
                    "result_rows": rows,
                    "recommended_chart_type": spec.recommended_type if spec else "table",
                    "rendered_chart_type": spec.rendered_type if spec else "table",
                    "chart_reason": spec.reason if spec else "",
                    "chart_figure": _fig_to_dict(spec.figure) if spec else None,
                    "react_steps": [asdict(s) for s in res.steps],
                    "total_elapsed_s": res.total_elapsed_s,
                    "error_message": res.error_message,
                    "memory_turns": len(memory),
                    "memory_max_turns": memory.max_turns,
                }
            )

        pipeline = NLQueryPipeline(llm_client=client, schema=data_backend.schema, memory=memory)
        res = pipeline.run(question, df)
        cols, rows = _df_to_safe_records(res.result_df, max_rows=100)
        spec = (
            render_ai_chart(
                res.result_df,
                override_type="auto",
                title=f"AI Chart: {question[:72]}",
            )
            if res.result_df is not None and not res.result_df.empty
            else None
        )
        return jsonify(
            {
                "mode": "pipeline",
                "question": question,
                "success": res.success,
                "answer_markdown": res.answer_markdown,
                "caption": res.caption,
                "generated_code": res.generated_code,
                "retried": res.retried,
                "initial_error": res.initial_error,
                "error_message": res.error_message,
                "truncated_warning": res.truncated_warning,
                "identified_columns": res.identified_columns,
                "phase_timings_s": res.phase_timings_s,
                "total_elapsed_s": res.total_elapsed_s,
                "result_columns": cols,
                "result_rows": rows,
                "recommended_chart_type": spec.recommended_type if spec else "table",
                "rendered_chart_type": spec.rendered_type if spec else "table",
                "chart_reason": spec.reason if spec else "",
                "chart_figure": _fig_to_dict(spec.figure) if spec else None,
                "memory_turns": len(memory),
                "memory_max_turns": memory.max_turns,
            }
        )

    @app.post("/api/assistant/rechart")
    def api_assistant_rechart() -> Response:
        """Task C3: Instantly re-render an AI query result with a user-selected chart override."""
        payload = request.get_json(silent=True) or {}
        rows = payload.get("rows") or []
        override = str(payload.get("override_type", "auto"))
        title = str(payload.get("title", "AI Query Visualization"))
        if not rows:
            return jsonify({"rendered_chart_type": "table", "chart_figure": None})
        res_df = pd.DataFrame(rows)
        spec = render_ai_chart(res_df, override_type=override, title=title)
        return jsonify(
            {
                "recommended_chart_type": spec.recommended_type,
                "rendered_chart_type": spec.rendered_type,
                "chart_reason": spec.reason,
                "chart_figure": _fig_to_dict(spec.figure),
            }
        )

    @app.post("/api/assistant/reset")
    def api_assistant_reset() -> Response:
        payload = request.get_json(silent=True) or {}
        session_id = str(payload.get("session_id") or "default")
        mem = get_session_memory(session_id)
        mem.reset()
        return jsonify({"ok": True, "memory_turns": 0, "memory_max_turns": mem.max_turns})

    def anomaly_range(payload):
        try:
            offset, count = int(payload.get("offset", 0)), int(payload.get("top_n", 5))
        except (ValueError, TypeError):
            raise BadRequest("Invalid anomaly range.")
        if offset < 0 or not 1 <= count <= 10:
            raise BadRequest("Choose one to ten flagged lines.")
        return offset, count

    @app.post("/api/anomalies/detect")
    def api_anomalies_detect() -> Response:
        payload = request.get_json(silent=True) or {}
        df, _, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify({"total_rows": 0, "anomaly_count": 0, "anomaly_pct": 0.0, "anomalies": []})

        method = str(payload.get("method", "isolation_forest"))
        if method not in {"isolation_forest", "zscore", "iqr"}:
            raise BadRequest("Unknown anomaly method.")
        contamination = float(payload.get("contamination", 0.02))
        z_threshold = float(payload.get("z_threshold", 3.0))

        det = detect_anomalies(df, method=method, contamination=contamination, z_threshold=z_threshold)
        scatter_fig = build_anomaly_scatter_chart(det.scored_df)

        drivers_fig = None
        if not det.anomalies_df.empty:
            drv = det.anomalies_df["anomaly_driver"].value_counts().reset_index()
            drv.columns = ["Anomaly Driver", "Count"]
            drivers_fig = px.bar(
                drv,
                x="Count",
                y="Anomaly Driver",
                orientation="h",
                color="Anomaly Driver",
                color_discrete_sequence=CHART_PALETTE,
            )
            drivers_fig.update_layout(showlegend=False)
            drivers_fig = apply_consistent_theme(
                drivers_fig, "Flagged Anomalies by Business Driver", x_title="Order Count", height=450
            )

        keep_cols = [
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
            if c in det.anomalies_df.columns
        ]
        offset, count = anomaly_range(payload)
        page = det.anomalies_df.iloc[offset:offset + count][keep_cols].copy()
        page.insert(0, "rank", range(offset + 1, offset + len(page) + 1))
        cols, rows = _df_to_safe_records(page, max_rows=count)
        return jsonify(
            {
                "method": det.method,
                "total_rows": det.total_rows,
                "anomaly_count": det.anomaly_count,
                "anomaly_pct": det.anomaly_pct,
                "elapsed_ms": det.elapsed_ms,
                "scatter_figure": _fig_to_dict(scatter_fig),
                "drivers_figure": _fig_to_dict(drivers_fig),
                "columns": cols,
                "anomalies": rows,
            }
        )

    @app.post("/api/anomalies/explain")
    def api_anomalies_explain() -> Response:
        payload = request.get_json(silent=True) or {}
        df, _, _ = apply_filters(payload.get("filters"))
        if df.empty:
            return jsonify({"error": "No rows match the active filters."}), 400

        method = str(payload.get("method", "isolation_forest"))
        if method not in {"isolation_forest", "zscore", "iqr"}:
            raise BadRequest("Unknown anomaly method.")
        contamination = float(payload.get("contamination", 0.02))
        z_threshold = float(payload.get("z_threshold", 3.0))
        offset, top_n = anomaly_range(payload)

        det = detect_anomalies(df, method=method, contamination=contamination, z_threshold=z_threshold)
        cfg = _build_llm_config_from_payload(payload.get("llm"))
        client = LLMClient(cfg)
        try:
            narrative, elapsed_s = explain_anomalies_with_llm(det, client, top_n=top_n, offset=offset)
        except (LLMError, ValueError) as exc:
            return jsonify({"error": str(exc)}), 400

        return jsonify({"markdown_narrative": narrative, "elapsed_seconds": elapsed_s, "model": cfg.model})

    @app.post("/api/export/report")
    def api_export_report() -> Response:
        """Task C4: One-click direct download of formatted PDF or Word (.docx) analytical reports."""
        payload = request.get_json(silent=True) or {}
        fmt = str(payload.get("format", "pdf")).lower()
        if fmt not in {"pdf", "docx"}:
            return jsonify({"error": "Format must be 'pdf' or 'docx'."}), 400

        df, _, filter_summary = apply_filters(payload.get("filters"))
        title = str(payload.get("title") or "AI Analytical Report")
        narrative = str(payload.get("narrative_markdown") or "")
        question = payload.get("question")
        llm_label = str(payload.get("llm_label") or LLMConfig().model)

        dataset_meta = {
            "Dataset": data_backend.schema.dataset_name,
            "Active Rows": f"{len(df):,} / {len(full_df):,}",
            "Columns": data_backend.schema.column_count,
            "LLM Model": llm_label,
        }

        chart_figs: List[Tuple[str, go.Figure]] = []
        raw_figs = payload.get("charts") or []
        for item in raw_figs:
            fig_obj = item.get("figure")
            if fig_obj:
                chart_figs.append((str(item.get("caption") or ""), go.Figure(fig_obj)))
        if not chart_figs and not df.empty and payload.get("include_default_chart"):
            chart_figs.append(("Monthly Revenue & Margin Trend", build_dual_axis_time_series(df)))

        res_rows = payload.get("result_rows") or []
        res_df = pd.DataFrame(res_rows) if res_rows else None

        if not chart_figs and not df.empty and question:
            chart_figs.append(("Filtered sales and margin for context", build_dual_axis_time_series(df)))
        if fmt == "pdf":
            blob = export_report_pdf(
                title=title,
                narrative_markdown=narrative,
                dataset_metadata=dataset_meta,
                applied_filters=filter_summary,
                chart_figures=chart_figs,
                result_df=res_df,
                question=question,
            )
            return Response(
                blob,
                mimetype="application/pdf",
                headers={"Content-Disposition": 'attachment; filename="ai_analytics_report.pdf"'},
            )

        blob = export_report_docx(
            title=title,
            narrative_markdown=narrative,
            dataset_metadata=dataset_meta,
            applied_filters=filter_summary,
            chart_figures=chart_figs,
            result_df=res_df,
            question=question,
        )
        return Response(
            blob,
            mimetype="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            headers={"Content-Disposition": 'attachment; filename="ai_analytics_report.docx"'},
        )

    # ==========================================================================
    # FRONTEND SPA SERVING (Single Run Command: `python server.py`)
    # ==========================================================================
    @app.get("/")
    def serve_index() -> Response:
        if (FRONTEND_DIST / "index.html").exists():
            return send_from_directory(str(FRONTEND_DIST), "index.html")
        return jsonify(
            {
                "message": "Frontend bundle not built yet. Run `npm run build` inside `frontend/`.",
                "api_health": "/api/health",
            }
        )

    @app.errorhandler(404)
    def spa_fallback(_err: Any) -> Response:
        if request.path.startswith("/api/"):
            return jsonify({"error": f"API route not found: {request.path}"}), 404
        if (FRONTEND_DIST / "index.html").exists():
            return send_from_directory(str(FRONTEND_DIST), "index.html")
        return jsonify({"error": "Not found"}), 404

    return app


def main() -> None:
    """Launch the integrated Flask + React web application on a single command."""
    port = int(os.getenv("PORT", "5000"))
    host = os.getenv("HOST", "127.0.0.1")
    app = create_app()
    print(f"\n  AI-Powered Data Analytics & Visualization Platform")
    print(f"  Running on http://{host}:{port}\n")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
