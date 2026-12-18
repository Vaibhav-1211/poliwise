"""Unit tests for OpenRouter hardening in backend/llm.py (mocked httpx, no network)."""

from __future__ import annotations

import asyncio
import os
import sys
from pathlib import Path
from typing import Any

import httpx
import pytest

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

os.environ.setdefault("OPENROUTER_API_KEY", "sk-or-v1-test-dummy")

import llm  # noqa: E402


def _make_response(
    status_code: int,
    json_data: dict[str, Any] | None = None,
    text: str = "",
) -> httpx.Response:
    request = httpx.Request("POST", f"{llm.OPENROUTER_BASE_URL}/chat/completions")
    if json_data is not None:
        return httpx.Response(status_code=status_code, json=json_data, request=request)
    return httpx.Response(status_code=status_code, text=text, request=request)


def test_null_content_raises_llm_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "OPENROUTER_MODEL", "primary/model")
    monkeypatch.setattr(llm, "OPENROUTER_FALLBACK_MODELS", [])

    async def fake_post(self, url, headers=None, json=None):
        return _make_response(
            200,
            {
                "choices": [
                    {
                        "finish_reason": "length",
                        "message": {"role": "assistant", "content": None},
                    }
                ]
            },
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    with pytest.raises(llm.LLMError) as exc_info:
        asyncio.run(llm.call_openrouter("system", "hello"))

    assert "Model returned no text" in str(exc_info.value)
    assert "length" in str(exc_info.value)


def test_429_then_success_retries_with_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "OPENROUTER_MODEL", "primary/model")
    monkeypatch.setattr(llm, "OPENROUTER_FALLBACK_MODELS", [])
    monkeypatch.setattr(llm, "OPENROUTER_DISABLE_REASONING", True)

    calls: list[dict[str, Any]] = []
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def fake_post(self, url, headers=None, json=None):
        calls.append(json)
        if len(calls) == 1:
            return _make_response(429, {"error": {"message": "rate limited"}})
        return _make_response(
            200,
            {
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {"role": "assistant", "content": "Draft reply"},
                    }
                ]
            },
        )

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = asyncio.run(llm.call_openrouter("system", "hello"))

    assert result == "Draft reply"
    assert len(calls) == 2
    assert sleeps == [2]
    assert calls[0]["reasoning"] == {"enabled": False}


def test_primary_failure_falls_back_to_next_model(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "OPENROUTER_MODEL", "primary/model")
    monkeypatch.setattr(llm, "OPENROUTER_FALLBACK_MODELS", ["fallback/model-a", "fallback/model-b"])

    models_called: list[str] = []
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def fake_post(self, url, headers=None, json=None):
        models_called.append(json["model"])
        if json["model"] == "primary/model":
            # Empty content triggers immediate fallback without retrying primary
            return _make_response(
                200,
                {"choices": [{"finish_reason": "length", "message": {"content": "   "}}]},
            )
        if json["model"] == "fallback/model-a":
            return _make_response(503, {"error": {"message": "unavailable"}})
        return _make_response(
            200,
            {"choices": [{"finish_reason": "stop", "message": {"content": "Fallback B reply"}}]},
        )

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = asyncio.run(llm.call_openrouter("system", "hello"))

    assert result == "Fallback B reply"
    assert models_called == [
        "primary/model",
        "fallback/model-a",
        "fallback/model-a",
        "fallback/model-a",
        "fallback/model-b",
    ]
    assert sleeps == [2, 4]


def test_401_does_not_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(llm, "OPENROUTER_MODEL", "primary/model")
    monkeypatch.setattr(llm, "OPENROUTER_FALLBACK_MODELS", [])

    call_count = 0
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)

    async def fake_post(self, url, headers=None, json=None):
        nonlocal call_count
        call_count += 1
        return _make_response(401, {"error": {"message": "Unauthorized"}})

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    with pytest.raises(httpx.HTTPStatusError) as exc_info:
        asyncio.run(llm.call_openrouter("system", "hello"))

    assert exc_info.value.response.status_code == 401
    assert call_count == 1
    assert sleeps == []


def test_400_mentioning_reasoning_retries_once_without_reasoning(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(llm, "OPENROUTER_MODEL", "primary/model")
    monkeypatch.setattr(llm, "OPENROUTER_FALLBACK_MODELS", [])
    monkeypatch.setattr(llm, "OPENROUTER_DISABLE_REASONING", True)

    payloads: list[dict[str, Any]] = []

    async def fake_post(self, url, headers=None, json=None):
        payloads.append(dict(json))
        if len(payloads) == 1:
            return _make_response(
                400,
                {"error": {"message": "Unsupported parameter: reasoning"}},
            )
        return _make_response(
            200,
            {"choices": [{"finish_reason": "stop", "message": {"content": "Recovered reply"}}]},
        )

    monkeypatch.setattr(httpx.AsyncClient, "post", fake_post)

    result = asyncio.run(llm.call_openrouter("system", "hello"))

    assert result == "Recovered reply"
    assert len(payloads) == 2
    assert "reasoning" in payloads[0]
    assert "reasoning" not in payloads[1]
