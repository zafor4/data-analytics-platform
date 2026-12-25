"""Check access controls without sending prompts or depending on a provider."""
from types import SimpleNamespace
import pytest
from flask import Flask, request
import demo


def test_demo_metadata_and_access(monkeypatch, tmp_path):
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(RuntimeError):
        demo.create_demo()
    monkeypatch.setenv("DEMO_PASSWORD", "test-only")
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setattr(demo, "RAW_CSV_PATH", tmp_path)
    monkeypatch.setattr(demo, "build_data_backend", lambda: SimpleNamespace(
        schema=SimpleNamespace(dataset_name="Superstore import"), df=range(51290)))
    app = Flask(__name__)
    app.add_url_rule("/api/health", "health", lambda: {"status":"ok"})
    app.add_url_rule("/api/query", "query", lambda: request.get_json(), methods=["POST"])
    monkeypatch.setattr(demo, "create_app", lambda backend: app)
    auth = ("assessor","test-only")
    with demo.create_demo().test_client() as client:
        assert client.get("/api/health").status_code == 200
        assert client.post("/api/query", json={}).status_code == 401
        assert client.post("/api/query", json={"llm":{"base_url":"invalid"}}, auth=auth).status_code == 400
        assert client.post("/api/query", json={"llm":{}, "value":1}, auth=auth).get_json() == {"value":1}
