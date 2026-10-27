from __future__ import annotations

import asyncio

import httpx
import pytest
from anthropic import APITimeoutError, AuthenticationError

from app import llm


def _timeout() -> APITimeoutError:
    return APITimeoutError(request=httpx.Request("POST", "https://api.example"))


@pytest.fixture(autouse=True)
def no_sleep(monkeypatch):
    async def instant(_seconds):
        return None

    monkeypatch.setattr(llm.asyncio, "sleep", instant)


def test_transient_errors_are_retried():
    calls = {"n": 0}

    @llm._retry_transient
    async def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise _timeout()
        return "ok"

    assert asyncio.run(flaky()) == "ok"
    assert calls["n"] == 3


def test_retries_give_up_after_the_limit():
    @llm._retry_transient
    async def always():
        raise _timeout()

    with pytest.raises(APITimeoutError):
        asyncio.run(always())


def test_auth_errors_are_not_retried():
    calls = {"n": 0}
    response = httpx.Response(401, request=httpx.Request("POST", "https://api.example"))

    @llm._retry_transient
    async def denied():
        calls["n"] += 1
        raise AuthenticationError("bad key", response=response, body=None)

    with pytest.raises(AuthenticationError):
        asyncio.run(denied())
    assert calls["n"] == 1


@pytest.mark.parametrize("provider", ["anthropic", "harvard"])
def test_real_clients_construct(monkeypatch, provider):
    monkeypatch.setattr(llm.config, "PROVIDER", provider)
    monkeypatch.setattr(llm.config, "load_api_key", lambda: "sk-ant-test")
    assert isinstance(llm.default_llm(), llm.AnthropicLLM)
