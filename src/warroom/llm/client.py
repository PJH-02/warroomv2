"""Concrete MVP LLM client setup using the standard library."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, cast
from urllib.error import HTTPError
from urllib.parse import urlencode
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
    """Small concrete client for Google-compatible generateContent calls."""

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
            raise LLMClientError("WARROOM_LLM_API_KEY or GEMINI_API_KEY is required for LLM calls")

        model = self.router.model_for_tier(tier)
        endpoint = self._endpoint_for_model(model)
        payload: dict[str, object] = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": response_mime_type},
        }
        if system_instruction:
            payload["systemInstruction"] = {"parts": [{"text": system_instruction}]}

        request = Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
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

    def _endpoint_for_model(self, model: str) -> str:
        base = self.config.base_url.rstrip("/")
        query = urlencode({"key": self.config.api_key or ""})
        return f"{base}/models/{model}:generateContent?{query}"

    @staticmethod
    def _default_transport(request: Request, timeout_seconds: float) -> bytes:
        with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310 - configured HTTPS URL
            return cast(bytes, response.read())


def _extract_text(payload: Mapping[str, Any]) -> str:
    candidates = payload.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise LLMClientError("LLM response did not contain candidates")
    first = candidates[0]
    if not isinstance(first, Mapping):
        raise LLMClientError("LLM candidate was not an object")
    content = first.get("content")
    if not isinstance(content, Mapping):
        raise LLMClientError("LLM candidate did not contain content")
    parts = content.get("parts")
    if not isinstance(parts, list):
        raise LLMClientError("LLM content did not contain parts")
    texts = [part.get("text") for part in parts if isinstance(part, Mapping)]
    joined = "".join(text for text in texts if isinstance(text, str)).strip()
    if not joined:
        raise LLMClientError("LLM response text was empty")
    return joined
