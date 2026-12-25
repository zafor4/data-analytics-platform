"""Cross-layer checks for data correctness, concurrent requests and AI behavior."""
import concurrent.futures
import time

import pandas as pd
import pytest

from data.prepare_dataset import ensure_raw_dataset
from server import create_app
from src.data import loader
from src.data.overview import summarize
from src.data.query_engine import QueryEngine
from src.llm.client import LLMClient, LLMResponse
from src.llm.sandbox import execute_sandboxed_code


@pytest.fixture(scope="module")
def backend(tmp_path_factory):
    root = tmp_path_factory.mktemp("dashboard")
    raw = ensure_raw_dataset(root / "orders.csv", n_rows=800)
    be = loader.build_data_backend(raw, root / "orders.parquet")
    yield be
    be.close()


def test_margin_and_order_lines():
    df = pd.DataFrame(dict(region=["A", "A"], sales=[9, 1], profit=[3, -1],
                           order_id=["order", "order"], discount=[.20, .10]))
    row = summarize(df, "region")[0]
    assert row["orders"] == 1
    assert row["margin_pct"] == 20
    assert row["avg_discount"] == 15


def test_changed_source_refreshes_lazy_view(tmp_path, monkeypatch):
    raw, cache = tmp_path / "input.csv", tmp_path / "test.parquet"
    ensure_raw_dataset(raw, n_rows=200)
    initial = loader.build_data_backend(raw, cache)
    assert initial.schema.dataset_name == "Sample sales"
    initial.close()
    ensure_raw_dataset(raw, n_rows=300, force=True)
    monkeypatch.setattr(loader, "LAZY_LOADING_ROW_THRESHOLD", 100)
    changed = loader.build_data_backend(raw, cache)
    try:
        assert changed.lazy_mode and changed.arrow_table is None
        assert QueryEngine(changed).filter_rows().row_count == len(changed.df) == 300
    finally:
        changed.close()


def test_simultaneous_overviews_and_filter_limits(backend):
    app = create_app(backend)
    def fetch(year):
        with app.test_client() as client:
            response = client.post("/api/overview", json={"filters": {"year_min": year, "year_max": year}})
            assert response.status_code == 200
            rows = response.get_json()
            assert all(m["order_month"].startswith(str(year)) for m in rows["monthly"])
            assert rows["row_count"] == (backend.df.order_year == year).sum()
            assert sum(m["sales"] for m in rows["monthly"]) == pytest.approx(rows["kpis"]["total_sales"])
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        list(pool.map(fetch, [2020, 2022, 2023, 2024] * 2))
    with app.test_client() as client:
        for filters in [{"year_min": 2024, "year_max": 2020}, {"regions": ["missing"]}]:
            assert client.post("/api/overview", json={"filters": filters}).status_code == 400
        assert client.post("/api/overview", json={"filters": {"regions": []}}).get_json()["row_count"] == 0


def test_assistant_filtered_results_and_reset(backend, monkeypatch):
    answers = iter(["result = df.groupby('order_year')['sales'].sum().reset_index()",
                    "Sales summary\nCAPTION: Sales by year.", "Summary", "Outlier report"])
    def scripted(self, *args, **kwargs):
        return LLMResponse(next(answers), "mock", "openai", "stop", False, .01)
    monkeypatch.setattr(LLMClient, "chat", scripted)
    with create_app(backend).test_client() as client:
        payload = {"session_id": "A", "question": "Sales by year", "filters": {"year_min": 2024}}
        result = client.post("/api/assistant/query", json=payload).get_json()
        assert result["success"], result.get("error_message")
        assert result["result_rows"][0]["order_year"] == 2024
        assert len(result["result_rows"]) == 1 and result["memory_turns"] == 1
        assert client.post("/api/assistant/reset", json=payload).get_json()["memory_turns"] == 0
        assert client.post("/api/insights", json=payload).get_json()["supporting_tables"]
        assert client.post("/api/anomalies/explain", json=payload).get_json()["markdown_narrative"]


def test_worker_deadline():
    start = time.monotonic()
    result = execute_sandboxed_code("result = sum(range(500000000))", pd.DataFrame({"a": [1]}), .1)
    assert not result.success and "timed out" in result.error
    assert time.monotonic() - start < 3
