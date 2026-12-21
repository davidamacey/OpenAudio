"""The read engine against a fake OpenAI-compatible server (understanding plan A10): an answer, a
timeout, a refused key, a server that stays down, and the engine switched off."""

from __future__ import annotations

import json
from collections.abc import Callable

import httpx2
import pytest

from app.core.config import Settings
from app.ml.runners.text_llm import RETRY_WAITS_S, TextLlm, TextLlmError

Handler = Callable[[httpx2.Request], httpx2.Response]


def settings(**extra: object) -> Settings:
    return Settings.model_validate(
        {
            "postgres_password": "p1",
            "redis_password": "r1",
            "text_llm_url": "http://llm.test/v1",
            "text_llm_timeout_s": 5,
            **extra,
        }
    )


def engine(handler: Handler, waits: list[float], **extra: object) -> TextLlm:
    client = httpx2.Client(transport=httpx2.MockTransport(handler))
    return TextLlm(settings(**extra), http_client=client, sleep=waits.append)


def answer(text: str) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "id": "c1",
            "object": "chat.completion",
            "created": 1,
            "model": "muse-glimmer-gptq",
            "choices": [
                {
                    "index": 0,
                    "finish_reason": "stop",
                    "message": {"role": "assistant", "content": text},
                }
            ],
        },
    )


def models() -> httpx2.Response:
    return httpx2.Response(
        200, json={"object": "list", "data": [{"id": "muse-glimmer-gptq", "object": "model"}]}
    )


def test_answers_from_the_context_with_the_first_listed_model() -> None:
    seen: list[dict[str, object]] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.url.path.endswith("/models"):
            return models()
        seen.append(json.loads(request.content))
        return answer("Two people speak.")

    llm = engine(handler, [])
    llm.load()
    assert llm.generate(None, "How many people speak?", "Speakers: Ann, Bob.") == (
        "Two people speak."
    )
    body = seen[0]
    assert body["model"] == "muse-glimmer-gptq" and body["reasoning_effort"] == "low"
    messages = body["messages"]
    assert isinstance(messages, list)
    assert "did not hear the audio" in messages[0]["content"]
    assert "Speakers: Ann, Bob." in messages[1]["content"]
    assert llm.revision == "muse-glimmer-gptq"


def test_a_timeout_ends_with_the_setting_named() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ReadTimeout("slow", request=request)

    llm = engine(handler, [], text_llm_model="m")
    llm.load()
    with pytest.raises(TextLlmError, match="TEXT_LLM_TIMEOUT_S"):
        llm.generate(None, "q", "ctx")


def test_a_refused_key_is_not_retried() -> None:
    waits: list[float] = []
    llm = engine(
        lambda _r: httpx2.Response(401, json={"error": {"message": "bad key"}}),
        waits,
        text_llm_model="m",
    )
    llm.load()
    with pytest.raises(TextLlmError, match="TEXT_LLM_API_KEY"):
        llm.generate(None, "q", "ctx")
    assert waits == []


def test_a_reloading_server_is_retried_then_answers() -> None:
    calls = {"n": 0}
    waits: list[float] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        calls["n"] += 1
        if calls["n"] <= 2:
            raise httpx2.ConnectError("refused", request=request)
        return answer("ok")

    llm = engine(handler, waits, text_llm_model="m")
    llm.load()
    assert llm.generate(None, "q", "ctx") == "ok"
    assert waits == list(RETRY_WAITS_S[:2])


def test_a_server_that_stays_down_says_it_is_not_reachable() -> None:
    waits: list[float] = []
    llm = engine(
        lambda _r: httpx2.Response(503, json={"error": "loading"}), waits, text_llm_model="m"
    )
    llm.load()
    with pytest.raises(TextLlmError, match="not reachable"):
        llm.generate(None, "q", "ctx")
    assert waits == list(RETRY_WAITS_S)


def test_off_without_a_url_and_never_takes_audio() -> None:
    llm = TextLlm(settings(text_llm_url=""))
    with pytest.raises(TextLlmError, match="TEXT_LLM_URL"):
        llm.load()
    import numpy as np

    with pytest.raises(ValueError, match="no audio"):
        llm.generate(np.zeros(10, np.float32), "q", "ctx")
