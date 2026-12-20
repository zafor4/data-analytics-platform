"""Task B5 / Milestone M3 / Report Section 6 — 10-Question Live LLM Benchmark Harness.

Evaluates the 3-phase NL Query Pipeline across 10 diverse benchmark questions
(covering aggregations, filters, time-series, synonyms, rankings, correlations,
and conversational follow-ups) and outputs a Markdown table for the written report.

Usage:
    python benchmarks/llm_benchmark.py
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Dict, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.config import LLMConfig
from src.data.loader import build_data_backend
from src.llm.client import LLMClient
from src.llm.memory import ConversationMemory
from src.llm.pipeline import NLQueryPipeline

BENCHMARK_QUESTIONS: List[Dict[str, str]] = [
    {"id": "Q1", "category": "Direct Aggregation", "question": "Which region generates the highest total sales and profit?"},
    {"id": "Q2", "category": "Synonym Resolution", "question": "What is the average profitability margin and total turnover by product line?"},
    {"id": "Q3", "category": "Filtered Query", "question": "Show the top 5 countries by net profit in Europe or EU market for orders placed in 2013 and 2014."},
    {"id": "Q4", "category": "Time Series", "question": "Show yearly revenue and profit growth from 2011 to 2014."},
    {"id": "Q5", "category": "Multi-Metric Ranking", "question": "Which 5 sub-categories have the lowest total earnings and what is their average promo discount?"},
    {"id": "Q6", "category": "Shipping & Operations", "question": "Compare average delivery lead time and freight cost across shipping methods."},
    {"id": "Q7", "category": "Segment Breakdown", "question": "How do Consumer, Corporate, and Home Office client types compare on average order value and units sold?"},
    {"id": "Q8", "category": "Correlation Analysis", "question": "Compute the correlation between discount, sales, and profit across all orders."},
    {"id": "Q9", "category": "Outlier / Loss Check", "question": "List the top 5 most unprofitable orders including country, sub-category, discount, and profit."},
    {"id": "Q10", "category": "Follow-Up Context", "question": "For the worst sub-category from the previous answer, break down its total loss by region."},
]


def run_llm_benchmark() -> None:
    """Run all 10 benchmark questions against the configured live LLM provider."""
    cfg = LLMConfig()
    if not cfg.is_configured:
        print(
            "LLM credentials are not configured in .env. Set OPENAI_API_KEY / ANTHROPIC_API_KEY "
            "or LLM_PROVIDER=ollama, then re-run `python benchmarks/llm_benchmark.py`."
        )
        return

    backend = build_data_backend()
    client = LLMClient(cfg)
    memory = ConversationMemory(max_turns=5)
    pipeline = NLQueryPipeline(llm_client=client, schema=backend.schema, memory=memory)

    print(f"\n=== 10-Question LLM Benchmark ({cfg.provider} / {cfg.model}) ===\n")
    print("| ID | Category | Exec Success | Auto-Retry | Rows | Format Compliance | Latency (s) |")
    print("| :---: | :--- | :---: | :---: | :---: | :---: | :---: |")

    passed = 0
    for item in BENCHMARK_QUESTIONS:
        res = pipeline.run(item["question"], backend.df)
        fmt_ok = bool(res.answer_markdown.strip() and res.caption.strip())
        if res.success and fmt_ok:
            passed += 1
        rows = len(res.result_df) if res.result_df is not None else 0
        print(
            f"| {item['id']} | {item['category']} | {'PASS' if res.success else 'FAIL'} | "
            f"{'Yes' if res.retried else 'No'} | {rows} | {'PASS' if fmt_ok else 'FAIL'} | {res.total_elapsed_s:.2f} |"
        )

    print(f"\nOverall Automated Pass Rate: {passed} / {len(BENCHMARK_QUESTIONS)}")
    backend.close()


if __name__ == "__main__":
    run_llm_benchmark()
