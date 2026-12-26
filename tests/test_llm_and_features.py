"""End-to-end unit tests for Task B (B1–B5), Task C (C3–C4), and Task D (D3–D4)."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import pandas as pd
import pytest

from src.advanced.anomaly import detect_anomalies, explain_anomalies_with_llm
from src.advanced.react_agent import ReActAnalyticsAgent
from src.config import LLMConfig
from src.data.loader import build_data_backend
from src.llm.client import LLMClient, LLMEmptyResponseError, LLMError, LLMResponse
from src.llm.memory import ConversationMemory, ConversationTurn
from src.llm.insights import compute_overview_tables, compute_trend_comparison_tables
from src.llm.pipeline import NLQueryPipeline
from src.llm.prompts import identify_referenced_columns
from src.viz.auto_chart import recommend_chart_type, render_ai_chart
from src.viz.charts import build_dual_axis_time_series
from src.viz.exporter import (
    export_report_docx,
    export_report_pdf,
    figure_to_png_bytes,
    figure_to_svg_bytes,
)


class ScriptedMockLLM(LLMClient):
    """Deterministic LLMClient double for testing pipeline auto-retry, memory, and ReAct loops."""

    def __init__(self, responses: List[LLMResponse]) -> None:
        super().__init__(LLMConfig(provider="openai", api_key="test-key", model="mock-gpt"))
        self._responses = list(responses)
        self.calls: List[List[Dict[str, str]]] = []

    def chat(self, messages, temperature=None, max_tokens=None, timeout_seconds=None) -> LLMResponse:
        self.calls.append(messages)
        if not self._responses:
            raise AssertionError("ScriptedMockLLM ran out of scripted responses.")
        return self._responses.pop(0)


@pytest.fixture(scope="module")
def backend(tmp_path_factory: pytest.TempPathFactory):
    tmp = tmp_path_factory.mktemp("full_suite")
    be = build_data_backend(
        raw_csv_path=Path(tmp) / "raw.csv",
        parquet_path=Path(tmp) / "clean.parquet",
        force_rebuild=True,
    )
    yield be
    be.close()


@pytest.mark.parametrize(
    "phrasing,expected_cols",
    [
        ("Which market generates the highest revenue?", {"region", "sales"}),
        ("Show total earnings by nation.", {"profit", "country"}),
        ("What is the average promo markdown across product lines?", {"discount", "product_category"}),
        ("Compare top line turnover by client type.", {"sales", "customer_segment"}),
        ("How many units were sold by shipping method?", {"quantity", "ship_mode"}),
        ("Which department has the best profitability margin?", {"product_category", "profit_margin_pct"}),
        ("Show yearly freight cost trends.", {"order_year", "shipping_cost"}),
        ("What is the average delivery lead time per territory?", {"delivery_days", "region"}),
        ("Rank product types by bottom line net income.", {"sub_category", "profit"}),
        ("Show monthly volume of items sold in each area.", {"order_month", "quantity", "region"}),
    ],
)
def test_b1_ten_nl_phrasings_column_identification(backend, phrasing: str, expected_cols: set[str]) -> None:
    """Task B1: Verify accurate column resolution across 10 varied natural-language phrasings."""
    matched = set(identify_referenced_columns(phrasing, backend.schema))
    assert expected_cols.issubset(matched), f"Expected {expected_cols} in {matched} for '{phrasing}'"


def test_b2_pipeline_auto_retry_and_b4_memory(backend) -> None:
    """Task B2 & B4: Verify single auto-retry recovery and 5-turn sliding-window memory."""
    mock_llm = ScriptedMockLLM(
        [
            # Phase 1: Deliberately faulty column name to trigger Phase 2 auto-retry
            LLMResponse(
                content="```python\nresult = df.groupby('nonexistent_col')['sales'].sum()\n```",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
            # Phase 2 Auto-Retry: Corrected pandas code
            LLMResponse(
                content="```python\nresult = df.groupby('region', observed=True)['sales'].sum().reset_index()\n```",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
            # Phase 3: Markdown + CAPTION
            LLMResponse(
                content="### Regional Revenue\n- **North America** leads revenue.\n\nCAPTION: North America leads global sales across all five regions.",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
        ]
    )
    mem = ConversationMemory(max_turns=5)
    pipe = NLQueryPipeline(llm_client=mock_llm, schema=backend.schema, memory=mem)
    res = pipe.run("Show total revenue by market", backend.df)

    assert res.success is True
    assert res.retried is True
    assert res.initial_error is not None
    assert res.result_df is not None and len(res.result_df) == 5
    assert "North America" in res.caption
    assert len(mem) == 1

    # Verify sliding window enforces max 5 turns & reset clears it
    for i in range(7):
        mem.add_turn(ConversationTurn(f"Q{i}", "result = 1", "1", f"A{i}"))
    assert len(mem) == 5
    mem.reset()
    assert len(mem) == 0


def test_b5_response_validation_empty_and_truncated() -> None:
    """Task B5: Verify empty response rejection and finish_reason=length truncation flag."""
    client = LLMClient(LLMConfig(provider="openai", api_key="test-key", model="gpt-4o-mini"))
    with pytest.raises(LLMEmptyResponseError):
        client._validate_and_wrap({"content": "   ", "finish_reason": "stop"}, 0.2)

    trunc = client._validate_and_wrap({"content": "Partial answer...", "finish_reason": "length"}, 0.4)
    assert trunc.truncated is True
    assert trunc.finish_reason == "length"


def test_c3_auto_chart_selection() -> None:
    """Task C3: Verify heuristic chart auto-selection across line, bar, scatter, and table."""
    ts_df = pd.DataFrame({"order_year": [2020, 2021, 2022], "sales": [100, 150, 210]})
    assert recommend_chart_type(ts_df)[0] == "line"

    cat_df = pd.DataFrame({"region": ["NA", "EU", "APAC"], "profit": [50, 40, 30]})
    assert recommend_chart_type(cat_df)[0] == "bar"

    scat_df = pd.DataFrame({"discount": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5], "profit": [80, 60, 30, 5, -20, -60]})
    assert recommend_chart_type(scat_df)[0] == "scatter"

    wide_df = pd.DataFrame({f"c{i}": [1, 2] for i in range(8)})
    assert recommend_chart_type(wide_df)[0] == "table"

    spec = render_ai_chart(cat_df, override_type="auto", title="Test Bar")
    assert spec.figure is not None


def test_c4_pdf_docx_png_svg_exports(backend) -> None:
    """Task C4: Verify PDF, Word (.docx), PNG, and SVG exports produce valid binary payloads."""
    fig = build_dual_axis_time_series(backend.df)
    png = figure_to_png_bytes(fig, width=600, height=320, scale=1.0)
    svg = figure_to_svg_bytes(fig, width=600, height=320)
    assert png.startswith(b"\x89PNG")
    assert b"<svg" in svg

    meta = {"Dataset": "Global E-Commerce Sales (D1)", "Rows": len(backend.df)}
    filters = {"Year Range": "2020 - 2024"}
    sample_tbl = backend.df[["region", "sales", "profit"]].head(5)

    pdf_bytes = export_report_pdf(
        title="Test Report",
        narrative_markdown="### Summary\n- **Revenue** grew strongly.",
        dataset_metadata=meta,
        applied_filters=filters,
        chart_figures=[("Monthly Trend", fig)],
        result_df=sample_tbl,
    )
    assert pdf_bytes.startswith(b"%PDF")

    docx_bytes = export_report_docx(
        title="Test Report",
        narrative_markdown="### Summary\n- **Revenue** grew strongly.",
        dataset_metadata=meta,
        applied_filters=filters,
        chart_figures=[("Monthly Trend", fig)],
        result_df=sample_tbl,
    )
    assert docx_bytes.startswith(b"PK")


def test_d3_anomaly_detection_methods(backend) -> None:
    """Task D3: Verify Isolation Forest, Z-Score, and IQR anomaly detectors flag outliers cleanly."""
    for method in ("isolation_forest", "zscore", "iqr"):
        det = detect_anomalies(backend.df, method=method, contamination=0.02)
        assert det.total_rows == len(backend.df)
        assert det.anomaly_count > 0
        assert "anomaly_driver" in det.anomalies_df.columns


def test_d4_react_agent_multi_step_reasoning(backend) -> None:
    """Task D4: Verify custom ReAct loop invokes 3+ tools and records a complete reasoning chain."""
    mock_llm = ScriptedMockLLM(
        [
            LLMResponse(
                content="Thought: First check exact category names.\nAction: inspect_schema\nAction Input: product_category",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
            LLMResponse(
                content="Thought: Now compute profit margin by category.\nAction: query_data\nAction Input: result = df.groupby('product_category', observed=True)['profit_margin_pct'].mean().round(2).reset_index()",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
            LLMResponse(
                content="Thought: Attach a bar chart for visual clarity.\nAction: visualize_result\nAction Input: bar | Average profit margin across product categories.",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
            LLMResponse(
                content="Thought: I have verified all numbers and prepared the chart.\nFinal Answer: ### Category Margin Findings\n- **Furniture** shows the tightest margin due to deeper discounting.",
                model="mock",
                provider="openai",
                finish_reason="stop",
                truncated=False,
                elapsed_seconds=0.1,
            ),
        ]
    )
    agent = ReActAnalyticsAgent(llm_client=mock_llm, schema=backend.schema, max_steps=5)
    run = agent.run("Which category has the lowest profit margin?", backend.df)

    assert run.success is True
    assert len(run.steps) == 4
    tools_used = {s.action for s in run.steps}
    assert {"inspect_schema", "query_data", "visualize_result", "final_answer"}.issubset(tools_used)
    assert run.result_df is not None and len(run.result_df) == 3
    assert run.recommended_chart_type == "bar"


@pytest.mark.parametrize("step", ["tool", "final", "limit"])
def test_agent_rejects_truncated_responses(backend, step):
    query = "Action: query_data\nAction Input: result = df.head(3)"
    partial = query if step == "tool" else "Final Answer: Some incomplete"
    responses = [LLMResponse(partial, "mock", "openai", "length", True, .01)]
    if step != "tool":
        responses.insert(0, LLMResponse(query, "mock", "openai", "stop", False, .01))
    agent = ReActAnalyticsAgent(ScriptedMockLLM(responses), backend.schema, 1 if step == "limit" else 3)
    result = agent.run("Show orders", backend.df)
    assert not result.success and "truncated" in result.error_message
    assert len(result.steps) == (0 if step == "tool" else 1)


def test_agent_rejects_unsupported_claim_and_bad_filters(backend):
    response = LLMResponse("Final Answer: Sales rose.", "mock", "openai", "stop", False, .01)
    agent = ReActAnalyticsAgent(ScriptedMockLLM([response]), backend.schema)
    assert not agent.run("What happened?", backend.df).success
    for params in ['{"region": "nowhere"}', '{"contamination": "bad"}', '{"typo": 0}', '{']:
        observation, table, _ = agent._execute_tool("detect_anomalies", params, backend.df, None)
        assert observation.startswith("ERROR") and table is None


def test_preset_margins_agree_with_dashboard():
    df = pd.DataFrame({"sales":[10., 90.], "profit":[5., 9.], "quantity":[1, 1],
                       "region":["West"] * 2, "country":["Canada"] * 2, "order_id":["a", "a"],
                       "product_category":["A"] * 2, "sub_category":["B"] * 2,
                       "order_year":[2014, 2014], "discount":[0.1, 0.2]})
    summary = compute_overview_tables(df)
    trend = compute_trend_comparison_tables(df)
    assert summary["KPI Summary"].iloc[0]["Overall Profit Margin (%)"] == 14
    assert summary["Category Breakdown"].iloc[0].margin_pct == 14
    assert trend["Regional Comparison"].iloc[0].margin_pct == 14
    assert trend["Yearly Trend"].iloc[0].avg_discount_pct == 15
    assert len(trend["Sub-Category Profitability (Top & Bottom)"]) == 1


def test_truncated_anomaly_explanation_is_actionable(backend):
    client = ScriptedMockLLM([LLMResponse("Partial", "mock", "openai", "length", True, .01)])
    with pytest.raises(LLMError, match="truncated"):
        explain_anomalies_with_llm(detect_anomalies(backend.df, method="iqr"), client, top_n=2)
