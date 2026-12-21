"""The "read" engine: a text model behind an OpenAI-compatible server (vLLM) at TEXT_LLM_URL.

It never hears the audio; it answers from the analysis that `app/analysis/ask_context.py` builds.
openai 3.74.1: `OpenAI(base_url, api_key, timeout, max_retries)`, `models.list()`,
`chat.completions.create(model, messages, reasoning_effort, ...)`. The served model can be reloading
for several minutes, which outlasts the SDK's own short retries, so connection failures and 5xx
answers are retried here on a longer schedule and then end with a plain "not reachable" message.
https://docs.vllm.ai/en/stable/serving/openai_compatible_server.html
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from app.analysis.ask_context import read_messages
from app.core.config import Settings
from app.db.enums import ModelTask

log = logging.getLogger(__name__)
# About six and a half minutes in all: long enough for the server to reload its model.
RETRY_WAITS_S = (10.0, 20.0, 40.0, 80.0, 120.0, 120.0)
MAX_ANSWER_TOKENS = 800


class TextLlmError(RuntimeError):
    """The read engine could not answer; the message is safe to show."""


class TextLlm:
    key = "text-llm"
    task = ModelTask.captioning
    licence = "service"
    vram_gb = 0.0
    sample_rate = 16000
    max_audio_s = 0.0

    def __init__(
        self,
        settings: Settings,
        http_client: Any = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.settings = settings
        self._http_client = http_client
        self._sleep = sleep
        self._client: Any = None
        self._model = settings.text_llm_model

    @property
    def revision(self) -> str:
        return self._model or "unresolved"

    def _name(self) -> str:
        return self._model or "the text model"

    def load(self) -> None:
        from openai import OpenAI

        if not self.settings.text_llm_url:
            raise TextLlmError("TEXT_LLM_URL is not set; the read engine is off")
        self._client = OpenAI(
            base_url=self.settings.text_llm_url,
            api_key=self.settings.text_llm_api_key or "none",
            timeout=self.settings.text_llm_timeout_s,
            max_retries=0,
            http_client=self._http_client,
        )
        if not self._model:
            models = self._call(lambda: self._client.models.list())
            ids = [m.id for m in models.data]
            if not ids:
                raise TextLlmError("the server at TEXT_LLM_URL lists no models")
            self._model = ids[0]

    def unload(self) -> None:
        if self._client is not None:
            self._client.close()
        self._client = None

    def _call(self, request: Callable[[], Any]) -> Any:
        import openai

        for attempt, wait in enumerate((*RETRY_WAITS_S, None)):
            try:
                return request()
            except openai.APITimeoutError as exc:
                raise TextLlmError(
                    f"{self._name()} did not answer within {self.settings.text_llm_timeout_s:.0f} s "
                    "(TEXT_LLM_TIMEOUT_S)"
                ) from exc
            except openai.AuthenticationError as exc:
                raise TextLlmError(
                    f"the server at TEXT_LLM_URL refused the key ({exc.status_code}); "
                    "check TEXT_LLM_API_KEY"
                ) from exc
            except (openai.APIConnectionError, openai.InternalServerError) as exc:
                if wait is None:
                    raise TextLlmError(
                        f"{self._name()} is not reachable at TEXT_LLM_URL after {attempt + 1} tries; "
                        "it may be reloading, so ask again in a few minutes"
                    ) from exc
                log.warning("read engine unreachable (%s); retrying in %.0f s", exc, wait)
                self._sleep(wait)
            except openai.APIStatusError as exc:
                raise TextLlmError(
                    f"the server at TEXT_LLM_URL answered {exc.status_code}: {exc.message}"
                ) from exc
        raise AssertionError("unreachable")

    def generate(self, audio: np.ndarray | None, prompt: str, context: str) -> str:
        if audio is not None:
            raise ValueError("the read engine takes no audio")
        messages = read_messages(prompt, context)
        reply = self._call(
            lambda: self._client.chat.completions.create(
                model=self._model,
                messages=messages,
                temperature=0.2,
                max_tokens=MAX_ANSWER_TOKENS,
                reasoning_effort="low",
            )
        )
        text = (reply.choices[0].message.content or "").strip() if reply.choices else ""
        if not text:
            raise TextLlmError(f"{self._name()} gave an empty answer")
        return text
