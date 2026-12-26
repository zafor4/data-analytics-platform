"""Ten live Task B questions with independent reference answers and per-question scores."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.config import LLMConfig
from src.data.loader import build_data_backend
from src.llm.client import LLMClient
from src.llm.pipeline import NLQueryPipeline

RESULT_FILE = ROOT / "docs" / "live_results.json"
QUESTIONS = [
    "Which region has the highest total revenue?",
    "Show total turnover by product category.",
    "Which five countries generated the most sales in the EU market in 2013 and 2014?",
    "Show annual earnings in chronological order.",
    "Rank the five sub-categories with the lowest total profit, worst first.",
    "Compare average freight cost per order line across shipping methods.",
    "How many units were sold to each customer segment?",
    "What is the Pearson correlation between discount and profit for all lines?",
    "Which product category has the lowest total profit?",
    "For that category, what are the five regions with the lowest total profit?",
]


def references(df):
    """Compute the expected answers independently of the generated code."""
    def grouped(data, key, metric, function="sum"):
        return data.groupby(key, observed=True)[metric].agg(function).sort_index().reset_index()

    categories = grouped(df, "product_category", "profit").nsmallest(1, "profit")
    worst = categories.iloc[0].product_category
    subset = df[(df["market"] == "EU") & df.order_year.isin([2013, 2014])]
    return [
        grouped(df, "region", "sales").nlargest(1, "sales"),
        grouped(df, "product_category", "sales"),
        grouped(subset, "country", "sales").nlargest(5, "sales"),
        grouped(df, "order_year", "profit"),
        grouped(df, "sub_category", "profit").nsmallest(5, "profit"),
        grouped(df, "ship_mode", "shipping_cost", "mean"),
        grouped(df, "customer_segment", "quantity"),
        pd.DataFrame({"correlation": [df.discount.corr(df.profit)]}),
        categories,
        grouped(df[df.product_category == worst], "region", "profit").nsmallest(5, "profit"),
    ]


def grade(result, expected):
    """Score row precision, coverage of expected rows and formatted narrative separately."""
    actual = result.result_df
    matches = 0
    remaining = expected.copy().reset_index(drop=True)
    if result.success and actual is not None and list(actual.columns) == list(expected.columns):
        metric = expected.columns[-1]
        for row in actual.to_dict("records"):
            try:
                candidates = remaining[(remaining[metric] - float(row[metric])).abs() <= .010001]
            except (TypeError, ValueError):
                continue
            if len(expected.columns) == 2:
                group = expected.columns[0]
                candidates = candidates[candidates[group].astype(str) == str(row[group])]
            if not candidates.empty:
                matches += 1
                remaining = remaining.drop(candidates.index[0])
    formatted = (result.success and not result.truncated_warning and "phase3_format_s" in result.phase_timings_s
                 and result.caption and not result.caption.startswith("Visualization summarizing query results")
                 and re.search(r"(?m)^#{1,4} |^[-*] |\*\*[^*]+\*\*", result.answer_markdown))
    return {
        "accuracy": round(100 * matches / max(1, len(actual) if actual is not None else 0), 1),
        "completeness": round(100 * matches / max(1, len(expected)), 1),
        "format": bool(formatted),
    }


def run_llm_benchmark():
    """Save live evidence only when a configured model actually returns completions."""
    cfg = LLMConfig()
    if not cfg.is_configured:
        raise SystemExit("Configure a live model in .env first. No scores were generated.")
    backend = build_data_backend()
    try:
        if "market" not in backend.df or backend.schema.dataset_name != "Superstore import":
            raise SystemExit("Import the real D1 data before running the assessment.")
        pipeline = NLQueryPipeline(LLMClient(cfg), backend.schema)
        records = []
        for i, (question, expected) in enumerate(zip(QUESTIONS, references(backend.df)), 1):
            if i != 10:
                pipeline.memory.reset()
            contract = " Return exactly these columns in this order: " + ", ".join(expected.columns) + "."
            result = pipeline.run(question + contract, backend.df)
            score = grade(result, expected)
            row = dict(id=i, question=question, prompt=question + contract, **score, success=result.success,
                       error=result.error_message, initial_error=result.initial_error,
                       phases=result.phase_timings_s, truncated=result.truncated_warning,
                       seconds=result.total_elapsed_s, retried=result.retried,
                       code=result.generated_code, answer=result.answer_markdown if result.success else "",
                       caption=result.caption, expected=expected.round(2).to_dict("records"),
                       actual=json.loads(result.result_df.head(25).to_json(orient="records"))
                       if result.result_df is not None else [])
            records.append(row)
            print(f"Q{i} {score} ({result.total_elapsed_s:.2f}s)", flush=True)
            if i == 1 and not result.success and not result.generated_code:
                raise SystemExit("First request failed before code generation. Check the provider and quota.")
        if not any(r["code"] for r in records):
            raise SystemExit("No generated code received. Check the provider connection.")
        evidence = {"provider": cfg.provider, "model": cfg.model, "rows": len(backend.df),
                    "source": (ROOT / "data/raw/global_ecommerce_sales.source").read_text().strip(),
                    "questions": records}
        if RESULT_FILE.exists():
            RESULT_FILE.replace(RESULT_FILE.with_name("live_results.previous.json"))
        RESULT_FILE.write_text(json.dumps(evidence, indent=2, default=str), encoding="utf-8")
        print("Review the answers and business claims in", RESULT_FILE)
    finally:
        backend.close()


if __name__ == "__main__":
    run_llm_benchmark()
