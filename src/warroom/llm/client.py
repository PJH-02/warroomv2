"""Concrete MVP LLM client setup using direct HTTP calls."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from warroom.llm.model_router import ModelRouter, ModelRouterConfig, ModelTier

Transport = Callable[[Request, float], bytes]


class LLMProvider(StrEnum):
    PRIMARY = "primary"
    NVIDIA = "nvidia"


@dataclass(frozen=True)
class LLMResponse:
    """Normalized text response from the configured generation model."""

    model: str
    text: str
    raw: Mapping[str, Any]
    provider: str = LLMProvider.PRIMARY.value


class LLMClientError(RuntimeError):
    """Raised when the concrete model client cannot complete a request."""

    def __init__(
        self,
        message: str,
        *,
        reason_code: str = "unknown",
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.retryable = retryable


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
        self.last_response: LLMResponse | None = None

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
        providers = self._provider_attempts(tier)
        if not providers:
            raise LLMClientError(
                "WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required for LLM calls",
                reason_code="missing_api_key",
                retryable=False,
            )

        first_error: LLMClientError | None = None
        last_error: LLMClientError | None = None
        for provider, model, api_key, base_url in providers:
            try:
                response = self._generate_with_provider(
                    prompt,
                    tier=tier,
                    system_instruction=system_instruction,
                    response_mime_type=response_mime_type,
                    provider=provider,
                    model=model,
                    api_key=api_key,
                    base_url=base_url,
                )
            except LLMClientError as exc:
                first_error = first_error or exc
                last_error = exc
                if provider == LLMProvider.PRIMARY and exc.retryable:
                    continue
                raise exc
            self.last_response = response
            return response

        if last_error is not None:
            raise LLMClientError(
                f"LLM fallback providers failed: {last_error.reason_code}",
                reason_code=last_error.reason_code,
                retryable=last_error.retryable,
            ) from first_error
        raise LLMClientError("No LLM provider was available", reason_code="missing_api_key")

    def _provider_attempts(self, tier: ModelTier) -> list[tuple[LLMProvider, str, str, str]]:
        attempts: list[tuple[LLMProvider, str, str, str]] = []
        if self.config.api_key:
            attempts.append((
                LLMProvider.PRIMARY,
                self.router.model_for_tier(tier),
                self.config.api_key,
                self.config.base_url,
            ))
        if self.config.nvda_api_key:
            model = (
                self.config.nvda_synthesis_model
                if tier is ModelTier.SYNTHESIS
                else self.config.nvda_low_cost_model
            )
            attempts.append((
                LLMProvider.NVIDIA,
                model,
                self.config.nvda_api_key,
                self.config.nvda_base_url,
            ))
        return attempts

    def _generate_with_provider(
        self,
        prompt: str,
        *,
        tier: ModelTier,
        system_instruction: str | None,
        response_mime_type: str,
        provider: LLMProvider,
        model: str,
        api_key: str,
        base_url: str,
    ) -> LLMResponse:
        del tier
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
            self._endpoint(base_url),
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            raw_bytes = self._transport(request, self.config.timeout_seconds)
        except HTTPError as exc:
            detail = _safe_error_detail(exc)
            if exc.code in {401, 403}:
                reason_code = "auth_failed"
                retryable = False
            elif exc.code == 429:
                reason_code = "rate_limited"
                retryable = True
            elif exc.code >= 500:
                reason_code = "upstream_failure"
                retryable = True
            else:
                reason_code = "http_error"
                retryable = False
            raise LLMClientError(
                f"LLM provider {provider.value} failed with HTTP {exc.code}: {detail}",
                reason_code=reason_code,
                retryable=retryable,
            ) from exc
        except OSError as exc:
            timed_out = isinstance(exc, TimeoutError) or "timed out" in str(exc).lower()
            reason_code = "timeout" if timed_out else "network_error"
            raise LLMClientError(
                f"LLM provider {provider.value} failed: {exc}",
                reason_code=reason_code,
                retryable=True,
            ) from exc

        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise LLMClientError(
                "LLM response was not valid JSON",
                reason_code="response_shape",
                retryable=False,
            ) from exc
        if not isinstance(raw, dict):
            raise LLMClientError(
                "LLM response was not a JSON object",
                reason_code="response_shape",
                retryable=False,
            )
        return LLMResponse(model=model, text=_extract_text(raw), raw=raw, provider=provider.value)

    def _endpoint(self, base_url: str | None = None) -> str:
        return f"{(base_url or self.config.base_url).rstrip('/')}/chat/completions"

    @staticmethod
    def _default_transport(request: Request, timeout_seconds: float) -> bytes:
        with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310 - configured HTTPS URL
            return cast(bytes, response.read())


def _extract_text(payload: Mapping[str, Any]) -> str:
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise LLMClientError(
            "LLM response did not contain choices",
            reason_code="response_shape",
            retryable=False,
        )
    first = choices[0]
    if not isinstance(first, Mapping):
        raise LLMClientError(
            "LLM choice was not an object",
            reason_code="response_shape",
            retryable=False,
        )
    message = first.get("message")
    if not isinstance(message, Mapping):
        raise LLMClientError(
            "LLM choice did not contain message",
            reason_code="response_shape",
            retryable=False,
        )
    content = message.get("content")
    if not isinstance(content, str):
        raise LLMClientError(
            "LLM response content was not text",
            reason_code="response_shape",
            retryable=False,
        )
    text = content.strip()
    if not text:
        raise LLMClientError(
            "LLM response text was empty",
            reason_code="response_shape",
            retryable=False,
        )
    return text


def _safe_error_detail(exc: HTTPError) -> str:
    try:
        detail = exc.read().decode("utf-8", errors="replace")
    except Exception:  # noqa: BLE001
        return "<unavailable>"
    # Avoid propagating verbose provider payloads that may echo request metadata.
    return detail[:500].replace("Authorization", "[redacted]")
