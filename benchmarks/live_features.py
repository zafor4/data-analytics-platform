"""Exercise real AI workflows through Flask using the current model and the D1 import."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from server import create_app
from src.config import LLMConfig
from src.data.loader import build_data_backend
from src.llm.insights import PRESET_CONFIG


def run():
    """Check live responses, save local evidence, and fail on incomplete workflows."""
    cfg = LLMConfig()
    if not cfg.is_configured:
        raise SystemExit("Configure a server-side model first.")
    backend = build_data_backend()
    checks = {}
    try:
        if backend.schema.dataset_name != "Superstore import" or len(backend.df) != 51290:
            raise SystemExit("Import the full D1 dataset first.")
        client = create_app(backend).test_client()
        output = ROOT / "docs/live_features.json"

        def check(name, endpoint, payload, validate):
            response = client.post("/api/" + endpoint, json=payload)
            data = response.get_json(silent=True) or {}
            ok = bool(response.status_code == 200 and validate(data))
            checks[name] = {"passed": ok, "status": response.status_code,
                            "narrative": data.get("markdown_narrative") or data.get("answer_markdown"),
                            "caption": data.get("caption"), "error": data.get("error_message") or data.get("error"),
                            "tables": data.get("supporting_tables") or data.get("result_rows"),
                            "actions": [s["action"] for s in data.get("react_steps", [])]}
            output.write_text(json.dumps({"model": cfg.model, "checks": checks}, indent=2))
            print(name, "PASS" if ok else "FAIL", response.status_code, flush=True)
            return data

        for preset in PRESET_CONFIG:
            check(preset, "insights", {"preset": preset},
                  lambda d: d.get("supporting_tables") and d.get("markdown_narrative") and not d["truncated"])

        page = {"method": "isolation_forest", "top_n": 2}
        rows = client.post("/api/anomalies/detect", json=page).get_json()["anomalies"]
        check("explanation", "anomalies/explain", page,
              lambda d: len(rows) == 2 and all(row["order_id"] in d["markdown_narrative"] for row in rows))

        def matches(data, field):
            expected = backend.df.groupby("product_category", observed=True)[field].sum().to_dict()
            actual = data.get("result_rows", [])
            return (data.get("success") and data.get("chart_figure") and data.get("caption")
                    and data.get("rendered_chart_type") == "bar" and len(actual) == len(expected)
                    and all(any(r.get("product_category") == key and isinstance(r.get(field), (int, float))
                                and abs(r[field] - value) <= .01 for r in actual) for key, value in expected.items()))

        query = {"question": "Compare total sales by category. Return columns product_category and sales."}
        result = check("chart", "assistant/query", query, lambda d: matches(d, "sales")
                       and not d["truncated_warning"] and "phase3_format_s" in d["phase_timings_s"]
                       and not d["caption"].startswith("Visualization summarizing") and d["memory_turns"] == 1)
        check("override", "assistant/rechart", {"override_type": "table", "rows": result.get("result_rows", [])},
              lambda d: d["rendered_chart_type"] == "table" and not d["chart_figure"])
        check("reset", "assistant/reset", {}, lambda d: d["memory_turns"] == 0)
        check("agent", "assistant/query", {"mode": "react",
              "question": "Calculate total profit by category. Return product_category and profit. "
                          "Use visualize_result for a bar chart and name the least profitable category."},
              lambda d: matches(d, "profit") and {"query_data", "visualize_result"}.issubset(
                  step["action"] for step in d["react_steps"]) and
              backend.df.groupby("product_category", observed=True).profit.sum().idxmin() in d["answer_markdown"])
        if not all(row["passed"] for row in checks.values()):
            raise SystemExit("Review failed checks in docs/live_features.json")
    finally:
        backend.close()


if __name__ == "__main__":
    run()
