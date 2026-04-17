"""Concrete MVP LLM client setup using direct HTTP calls."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from warroom.llm.model_router import ModelRouter, ModelRouterConfig, ModelTier

Transport = Callable[[Request, float], bytes]


@dataclass(frozen=True)
class LLMResponse:
    """Normalized text response from the configured generation model."""

    model: str
    text: str
    raw: Mapping[str, Any]


class LLMClientError(RuntimeError):
    """Raised when the concrete model client cannot complete a request."""


class GenerativeLanguageClient:
    """Small concrete client for Z.AI-compatible chat completion calls."""

    def __init__(
        self,
        router: ModelRouter | None = None,
        *,
        transport: Transport | None = None,
    ) -> None:
        self.router = router or ModelRouter()
        self._transport = transport or self._default_transport

    @property
    def config(self) -> ModelRouterConfig:
        return self.router.config

    def generate_text(
        self,
        prompt: str,
        *,
        tier: ModelTier = ModelTier.LOW_COST,
        system_instruction: str | None = None,
        response_mime_type: str = "application/json",
    ) -> LLMResponse:
        if not self.config.api_key:
            raise LLMClientError("WARROOM_LLM_API_KEY or ZAI_API_KEY is required for LLM calls")

        model = self.router.model_for_tier(tier)
        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
        }
        if response_mime_type == "application/json":
            payload["response_format"] = {"type": "json_object"}

        request = Request(
            self._endpoint(),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {self.config.api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            raw_bytes = self._transport(request, self.config.timeout_seconds)
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise LLMClientError(f"LLM request failed with HTTP {exc.code}: {detail}") from exc
        except OSError as exc:
            raise LLMClientError(f"LLM request failed: {exc}") from exc

        raw = json.loads(raw_bytes.decode("utf-8"))
        if not isinstance(raw, dict):
            raise LLMClientError("LLM response was not a JSON object")
        return LLMResponse(model=model, text=_extract_text(raw), raw=raw)

    def _endpoint(self) -> str:
        return f"{self.config.base_url.rstrip('/')}/chat/completions"

    @staticmethod
    def _default_transport(request: Request, timeout_seconds: float) -> bytes:
        with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310 - configured HTTPS URL
            return cast(bytes, response.read())


def _extract_text(payload: Mapping[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMClientError("LLM response did not contain choices")
    first = choices[0]
    if not isinstance(first, Mapping):
        raise LLMClientError("LLM choice was not an object")
    message = first.get("message")
    if not isinstance(message, Mapping):
        raise LLMClientError("LLM choice did not contain message")
    content = message.get("content")
    if not isinstance(content, str):
        raise LLMClientError("LLM response content was not text")
    text = content.strip()
    if not text:
        raise LLMClientError("LLM response text was empty")
    return text
