"""Assignment checks for privacy, KPI semantics, model scoring and pagination."""
import pandas as pd
import pytest

from benchmarks.llm_benchmark import grade
from data.prepare_dataset import normalize_external_csv
from server import create_app
from src.data.schema import extract_schema
from src.llm.client import LLMClient, LLMResponse
from src.llm.pipeline import NLQueryResult
from src.llm.prompts import identify_referenced_columns
from src.llm.sandbox import SandboxSecurityError, validate_code_ast


def test_import_keeps_grouping_but_removes_source_identifiers(tmp_path):
    raw = tmp_path / "external.csv"
    pd.DataFrame({
        "Order ID": ["secret-1", "secret-1", "secret-2"],
        "Customer ID": ["person-a", "person-a", "person-b"],
        "Order Date": "2013-07-05", "Ship Mode": "First Class", "Segment": "Consumer",
        "Country": "Canada", "Region": "West", "Category": "Technology",
        "Sub-Category": "Phones", "Sales": 100, "Quantity": 2, "Discount": .1,
        "Profit": 25, "Customer Name": "Private", "Postal Code": "12345"
    }).to_csv(raw, index=False)
    clean = normalize_external_csv(raw)
    assert clean.order_id.nunique() == clean.customer_id.nunique() == 2
    assert not {"postal_code", "Customer Name", "Postal Code"} & set(clean)
    assert "secret" not in clean.to_csv() and "person-" not in clean.to_csv()


def test_real_markets_are_distinct_from_regions():
    schema = extract_schema(pd.DataFrame({"region": ["Central"], "market": ["EU"]}))
    assert identify_referenced_columns("Compare markets", schema) == ["market"]


def test_benchmark_scores_precision_coverage_and_format_separately():
    expected = pd.DataFrame({"region":["A", "B"], "sales":[300., 50.]})
    result = NLQueryResult(question="Revenue?", success=True, answer_markdown="**A** leads",
                           result_df=expected.head(1), caption="A leads.",
                           phase_timings_s={"phase3_format_s": .1})
    assert grade(result, expected) == {"accuracy":100, "completeness":50, "format":True}
    result.truncated_warning = True
    result.result_df = pd.concat([expected, expected])
    assert grade(result, expected) == {"accuracy":50, "completeness":100, "format":False}


def test_sandbox_restricts_unapproved_methods():
    with pytest.raises(SandboxSecurityError):
        validate_code_ast("result = df.unapproved_method()")


def test_explanations_follow_selected_rows(monkeypatch):
    prompts = []
    def fake(self, messages, **kwargs):
        prompts.append(messages[-1]["content"])
        return LLMResponse("**Test explanation**", "test", "openai", "stop", False, .1)
    monkeypatch.setattr(LLMClient, "chat", fake)
    with create_app().test_client() as client:
        payload = {"method":"iqr", "offset":10, "top_n":2}
        data = client.post("/api/anomalies/detect", json=payload).get_json()
        assert [r["rank"] for r in data["anomalies"]] == [11, 12]
        assert client.post("/api/anomalies/explain", json=payload).status_code == 200
        assert all(r["order_id"] in prompts[0] for r in data["anomalies"])
        assert client.post("/api/anomalies/explain", json={"offset": -1}).status_code == 400
