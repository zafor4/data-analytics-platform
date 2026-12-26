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


def test_groq_connection_uses_server_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "openai_compatible")
    monkeypatch.setenv("OPENAI_COMPAT_BASE_URL", "https://api.groq.com/openai/v1/")
    monkeypatch.setenv("OPENAI_COMPAT_MODEL", "openai/gpt-oss-120b")
    monkeypatch.setenv("OPENAI_COMPAT_API_KEY", "test-only")

    def post(self, url, *, json, headers):
        assert url == "https://api.groq.com/openai/v1/chat/completions"
        assert headers["Authorization"] == "Bearer test-only"
        assert json["model"] == "openai/gpt-oss-120b"
        assert json["max_completion_tokens"] == 256 and "max_tokens" not in json
        assert json["reasoning_effort"] == "low"
        return httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]})

    monkeypatch.setattr(httpx.Client, "post", post)
    result = LLMClient().chat([{"role": "user", "content": "Reply strictly with OK."}], max_tokens=256)
    assert result.content == "OK"


def test_invalid_key_error_does_not_echo_provider_response(monkeypatch):
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **kw: httpx.Response(401, text="Rejected test-only"))
    client = LLMClient(LLMConfig(provider="openai_compatible", api_key="test-only"))
    with pytest.raises(LLMAPIError, match="401") as error:
        client.chat([{"role": "user", "content": "Reply strictly with OK."}])
    assert "test-only" not in str(error.value)


def test_retry_after_is_bounded(monkeypatch):
    delays = []
    replies = iter([httpx.Response(429, headers={"retry-after": "2"}),
                    httpx.Response(200, json={"choices": [{"message": {"content": "OK"}}]}),
                    httpx.Response(429, headers={"retry-after": "900"})])
    monkeypatch.setattr("src.llm.client.time.sleep", delays.append)
    monkeypatch.setattr(httpx.Client, "post", lambda *a, **kw: next(replies))
    client = LLMClient(LLMConfig(provider="openai_compatible", api_key="test", timeout_seconds=15))
    messages = [{"role": "user", "content": "Reply strictly with OK."}]
    assert client.chat(messages).content == "OK"
    with pytest.raises(LLMAPIError, match="429"):
        client.chat(messages)
    assert delays == [3]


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
