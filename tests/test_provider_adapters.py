"""Exercise the real provider adapters without credentials or external requests."""
import httpx
import pytest

from src.config import LLMConfig
from src.llm.client import LLMAPIError, LLMClient, LLMTimeoutError


@pytest.mark.parametrize("provider", ["openai", "openai_compatible", "anthropic", "ollama"])
def test_chat_protocols(provider, monkeypatch):
    def post(self, url, *, json, headers=None):
        assert json["model"] == "test-model"
        assert json["messages"][-1]["content"] == "Sales?"
        if provider == "anthropic":
            assert url.endswith("/messages") and headers["x-api-key"] == "test"
            assert len(json["messages"]) == 1 and json["system"] == "Analyst"
            body = {"content": [{"type": "text", "text": "Answer"}], "stop_reason": "max_tokens"}
        elif provider == "ollama":
            assert url.endswith("/api/chat") and not json["stream"]
            assert json["options"]["num_predict"] == 64
            body = {"message": {"content": "Answer"}, "done_reason": "length"}
        else:
            assert url.endswith("/chat/completions") and headers["Authorization"] == "Bearer test"
            assert json["max_tokens"] == 64
            body = {"choices": [{"message": {"content": "Answer"}, "finish_reason": "length"}]}
        return httpx.Response(200, json=body)

    monkeypatch.setattr(httpx.Client, "post", post)
    client = LLMClient(LLMConfig(provider=provider, model="test-model", api_key="test"))
    result = client.chat([{"role": "system", "content": "Analyst"},
                          {"role": "user", "content": "Sales?"}], max_tokens=64)
    assert result.truncated and result.provider == provider and result.content == "Answer"


@pytest.mark.parametrize("failure", ["timeout", "invalid", "http"])
def test_failed_inference(failure, monkeypatch):
    def post(*args, **kwargs):
        if failure == "timeout":
            raise httpx.ReadTimeout("Request timed out")
        return httpx.Response(200 if failure == "invalid" else 503, text="Unavailable")

    monkeypatch.setattr(httpx.Client, "post", post)
    client = LLMClient(LLMConfig(provider="openai", api_key="test"))
    with pytest.raises(LLMTimeoutError if failure == "timeout" else LLMAPIError):
        client.chat([{"role": "user", "content": "Sales?"}])
