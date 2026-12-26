"""Task B5 — Provider-agnostic LLM HTTP client with response validation and reliability guards.

Built directly over `httpx` (no pre-built chatbot frameworks) supporting OpenAI,
Anthropic Claude, OpenAI-compatible endpoints (Groq, OpenRouter, LM Studio, Gemini),
and local Ollama. Validates empty responses, truncated outputs (finish_reason=length),
HTTP failures, and timeouts while measuring exact inference latency.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import httpx

from src.config import LLMConfig


class LLMError(RuntimeError):
    """Base exception for LLM client failures."""


class LLMConfigurationError(LLMError):
    """Raised when no valid API key or endpoint is configured."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM inference request exceeds the configured timeout."""


class LLMEmptyResponseError(LLMError):
    """Raised when the LLM returns an empty or whitespace-only completion."""


class LLMAPIError(LLMError):
    """Raised when the upstream LLM provider returns a non-200 HTTP status."""


@dataclass
class LLMResponse:
    """Validated response payload returned by LLMClient.chat()."""

    content: str
    model: str
    provider: str
    finish_reason: str
    truncated: bool
    elapsed_seconds: float
    prompt_tokens: Optional[int] = None
    completion_tokens: Optional[int] = None


class LLMClient:
    """Minimal, auditable HTTP client for live LLM inference with strict validation."""

    def __init__(self, config: Optional[LLMConfig] = None) -> None:
        self.config = config or LLMConfig()

    def chat(
        self,
        messages: List[Dict[str, str]],
        temperature: Optional[float] = None,
        max_tokens: Optional[int] = None,
        timeout_seconds: Optional[float] = None,
    ) -> LLMResponse:
        """Send a chat completion request and validate the response.

        Detects and handles:
        - Missing configuration
        - Request timeouts (httpx.TimeoutException)
        - Empty responses (LLMEmptyResponseError)
        - Truncated outputs (finish_reason == 'length' or 'max_tokens')
        """
        if not self.config.is_configured:
            raise LLMConfigurationError(
                f"LLM provider '{self.config.provider}' is not configured. "
                "Add your API key in the sidebar or .env file."
            )

        temp = self.config.temperature if temperature is None else temperature
        max_tok = self.config.max_tokens if max_tokens is None else max_tokens
        timeout = self.config.timeout_seconds if timeout_seconds is None else timeout_seconds

        t0 = time.perf_counter()
        try:
            if self.config.provider in {"openai", "openai_compatible"}:
                raw = self._call_openai_compatible(messages, temp, max_tok, timeout)
            elif self.config.provider == "anthropic":
                raw = self._call_anthropic(messages, temp, max_tok, timeout)
            elif self.config.provider == "ollama":
                raw = self._call_ollama(messages, temp, max_tok, timeout)
            else:
                raise LLMConfigurationError(f"Unsupported LLM provider: '{self.config.provider}'")
        except (ValueError, TypeError, AttributeError, IndexError, KeyError) as exc:
            raise LLMAPIError("Unexpected response from the model provider. Check the API base URL and model.") from exc
        except httpx.TimeoutException as exc:
            elapsed = round(time.perf_counter() - t0, 2)
            raise LLMTimeoutError(
                f"LLM request timed out after {elapsed:.1f}s (limit={timeout:.0f}s)."
            ) from exc
        except httpx.RequestError as exc:
            raise LLMAPIError(f"Network error contacting LLM endpoint: {exc}") from exc

        elapsed = round(time.perf_counter() - t0, 2)
        return self._validate_and_wrap(raw, elapsed)

    def _call_openai_compatible(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> Dict[str, Any]:
        """Invoke OpenAI /v1/chat/completions compatible API."""
        url = f"{self.config.base_url.rstrip('/')}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "messages": messages,
            "temperature": temperature,
        }
        if (self.config.base_url.rstrip("/") == "https://api.groq.com/openai/v1"
                and self.config.model in {"openai/gpt-oss-120b", "openai/gpt-oss-20b"}):
            # Reasoning and the final answer share the completion budget on Groq.
            payload.update(max_completion_tokens=max_tokens, reasoning_effort="low")
        else:
            payload["max_tokens"] = max_tokens
        with httpx.Client(timeout=timeout) as client:
            deadline = time.monotonic() + timeout
            for attempt in range(3):
                resp = client.post(url, headers=headers, json=payload)
                if resp.status_code != 429:
                    break
                try:
                    delay = float(resp.headers.get("retry-after", "5")) + 1
                except ValueError:
                    delay = 6
                if attempt == 2 or not 0 < delay < deadline - time.monotonic():
                    raise LLMAPIError("HTTP 429. Provider rate limit reached. Wait before retrying.")
                time.sleep(delay)
                client.timeout = max(0.1, deadline - time.monotonic())

        if resp.status_code == 401:
            raise LLMAPIError("HTTP 401. Check the API key for the selected model provider.")
        if resp.status_code >= 400:
            raise LLMAPIError(f"HTTP {resp.status_code} from {self.config.provider}: {resp.text[:300]}")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise LLMEmptyResponseError("LLM returned no choices in response payload.")

        choice = choices[0]
        content = (choice.get("message") or {}).get("content") or ""
        finish_reason = str(choice.get("finish_reason") or "stop")
        usage = data.get("usage") or {}
        return {
            "content": content,
            "finish_reason": finish_reason,
            "prompt_tokens": usage.get("prompt_tokens"),
            "completion_tokens": usage.get("completion_tokens"),
        }

    def _call_anthropic(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> Dict[str, Any]:
        """Invoke Anthropic /v1/messages API."""
        url = f"{self.config.base_url.rstrip('/')}/messages"
        headers = {
            "x-api-key": self.config.api_key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json",
        }
        system_parts = [m["content"] for m in messages if m.get("role") == "system"]
        convo_messages = [
            {"role": m["role"], "content": m["content"]}
            for m in messages
            if m.get("role") in {"user", "assistant"}
        ]
        payload: Dict[str, Any] = {
            "model": self.config.model,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": convo_messages,
        }
        if system_parts:
            payload["system"] = "\n\n".join(system_parts)

        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, headers=headers, json=payload)

        if resp.status_code >= 400:
            raise LLMAPIError(f"HTTP {resp.status_code} from Anthropic: {resp.text[:300]}")

        data = resp.json()
        blocks = data.get("content") or []
        text_parts = [b.get("text", "") for b in blocks if b.get("type") == "text"]
        content = "".join(text_parts)
        stop_reason = str(data.get("stop_reason") or "end_turn")
        # Normalize Anthropic max_tokens to 'length' for unified truncation detection
        finish_reason = "length" if stop_reason == "max_tokens" else stop_reason
        usage = data.get("usage") or {}
        return {
            "content": content,
            "finish_reason": finish_reason,
            "prompt_tokens": usage.get("input_tokens"),
            "completion_tokens": usage.get("output_tokens"),
        }

    def _call_ollama(
        self,
        messages: List[Dict[str, str]],
        temperature: float,
        max_tokens: int,
        timeout: float,
    ) -> Dict[str, Any]:
        """Invoke local Ollama /api/chat endpoint."""
        url = f"{self.config.base_url.rstrip('/')}/api/chat"
        payload = {
            "model": self.config.model,
            "messages": messages,
            "stream": False,
            "options": {
                "temperature": temperature,
                "num_predict": max_tokens,
            },
        }
        with httpx.Client(timeout=timeout) as client:
            resp = client.post(url, json=payload)

        if resp.status_code >= 400:
            raise LLMAPIError(f"HTTP {resp.status_code} from Ollama: {resp.text[:300]}")

        data = resp.json()
        content = (data.get("message") or {}).get("content") or ""
        done_reason = str(data.get("done_reason") or "stop")
        return {
            "content": content,
            "finish_reason": done_reason,
            "prompt_tokens": data.get("prompt_eval_count"),
            "completion_tokens": data.get("eval_count"),
        }

    def _validate_and_wrap(self, raw: Dict[str, Any], elapsed_seconds: float) -> LLMResponse:
        """Validate non-empty content and flag truncated outputs (finish_reason=length)."""
        content = str(raw.get("content") or "").strip()
        if not content:
            raise LLMEmptyResponseError("LLM returned an empty response.")

        finish_reason = str(raw.get("finish_reason") or "stop").lower()
        truncated = finish_reason in {"length", "max_tokens"}

        return LLMResponse(
            content=content,
            model=self.config.model,
            provider=self.config.provider,
            finish_reason=finish_reason,
            truncated=truncated,
            elapsed_seconds=elapsed_seconds,
            prompt_tokens=raw.get("prompt_tokens"),
            completion_tokens=raw.get("completion_tokens"),
        )
