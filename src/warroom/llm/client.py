"""Concrete MVP LLM client setup using direct HTTP calls."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from io import BytesIO
from typing import Any, cast
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import requests  # type: ignore[import-untyped]
from requests import RequestException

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
        retry_after_seconds: float | None = None,
        status_code: int | None = None,
    ) -> None:
        super().__init__(message)
        self.reason_code = reason_code
        self.retryable = retryable
        self.retry_after_seconds = retry_after_seconds
        self.status_code = status_code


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
        max_tokens: int | None = None,
    ) -> LLMResponse:
        providers = self._provider_attempts(tier)
        if not providers:
            raise LLMClientError(
                "WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required for LLM calls",
                reason_code="missing_api_key",
                retryable=False,
            )

        provider_errors: list[tuple[LLMProvider, LLMClientError]] = []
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
                    max_tokens=max_tokens,
                )
            except LLMClientError as exc:
                provider_errors.append((provider, exc))
                if len(provider_errors) < len(providers):
                    continue
                if len(provider_errors) == 1:
                    raise exc
                raise _combined_provider_error(provider_errors) from exc
            self.last_response = response
            return response

        if provider_errors:
            raise _combined_provider_error(provider_errors) from provider_errors[-1][1]
        raise LLMClientError("No LLM provider was available", reason_code="missing_api_key")

    def configured_providers(self, tier: ModelTier) -> tuple[LLMProvider, ...]:
        """Return configured aliases without exposing credentials to a scheduler."""

        return tuple(provider for provider, *_ in self._provider_attempts(tier))

    def generate_text_for_provider(
        self,
        prompt: str,
        *,
        provider: LLMProvider,
        tier: ModelTier = ModelTier.LOW_COST,
        system_instruction: str | None = None,
        response_mime_type: str = "application/json",
        max_tokens: int | None = None,
    ) -> LLMResponse:
        """Make exactly one provider request for the autonomous research scheduler.

        Legacy ``generate_text`` retains its existing fallback behavior for the
        session product.  New autonomous research code must use this method so
        every physical attempt is visible to its single-lane budget.
        """

        attempt = next(
            (item for item in self._provider_attempts(tier) if item[0] is provider), None
        )
        if attempt is None:
            raise LLMClientError(
                f"Provider alias is not configured: {provider.value}",
                reason_code="missing_api_key",
            )
        selected_provider, model, api_key, base_url = attempt
        response = self._generate_with_provider(
            prompt,
            tier=tier,
            system_instruction=system_instruction,
            response_mime_type=response_mime_type,
            provider=selected_provider,
            model=model,
            api_key=api_key,
            base_url=base_url,
            max_tokens=max_tokens,
        )
        self.last_response = response
        return response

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
        max_tokens: int | None,
    ) -> LLMResponse:
        messages: list[dict[str, str]] = []
        if system_instruction:
            messages.append({"role": "system", "content": system_instruction})
        messages.append({"role": "user", "content": prompt})
        payload: dict[str, object] = {
            "model": model,
            "messages": messages,
            "max_tokens": max_tokens or self._max_tokens_for_tier(tier),
            "temperature": self.config.temperature,
        }
        if provider is LLMProvider.PRIMARY and self.config.disable_primary_thinking:
            payload["thinking"] = {"type": "disabled"}
        if response_mime_type == "application/json" and _provider_supports_json_response_format(
            provider, self.config
        ):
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
            retry_after = _retry_after_seconds(exc) if exc.code == 429 else None
            raise LLMClientError(
                f"LLM provider {provider.value} failed with HTTP {exc.code}: {detail}",
                reason_code=reason_code,
                retryable=retryable,
                retry_after_seconds=retry_after,
                status_code=exc.code,
            ) from exc
        except OSError as exc:
            timed_out = isinstance(exc, TimeoutError) or "timed out" in str(exc).lower()
            reason_code = "timeout" if timed_out else "network_error"
            raise LLMClientError(
                f"LLM provider {provider.value} failed: {exc}",
                reason_code=reason_code,
                retryable=True,
            ) from exc
        except RequestException as exc:
            timed_out = (
                "timeout" in exc.__class__.__name__.lower()
                or "timed out" in str(exc).lower()
            )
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

    def _max_tokens_for_tier(self, tier: ModelTier) -> int:
        if tier is ModelTier.SYNTHESIS:
            return int(self.config.synthesis_max_tokens)
        return int(self.config.low_cost_max_tokens)

    def _default_transport(self, request: Request, timeout_seconds: float) -> bytes:
        if requests is None:  # pragma: no cover - requests is a runtime dependency
            with urlopen(request, timeout=timeout_seconds) as response:  # noqa: S310
                return cast(bytes, response.read())
        session = requests.Session()
        session.trust_env = False
        response = session.request(
            request.get_method(),
            request.full_url,
            data=request.data,
            headers=dict(request.header_items()),
            timeout=(min(self.config.connect_timeout_seconds, timeout_seconds), timeout_seconds),
        )
        status_code = cast(int, response.status_code)
        content = cast(bytes, response.content)
        if status_code >= 400:
            raise HTTPError(
                request.full_url,
                status_code,
                cast(str, response.reason),
                response.headers,
                BytesIO(content),
            )
        return content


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


def _retry_after_seconds(exc: HTTPError) -> float | None:
    """Read a numeric Retry-After value when a provider supplied one."""

    value = exc.headers.get("Retry-After") if exc.headers is not None else None
    try:
        return max(0.0, float(value)) if value is not None else None
    except ValueError:
        return None


def _provider_supports_json_response_format(
    provider: LLMProvider, config: ModelRouterConfig
) -> bool:
    if provider is LLMProvider.NVIDIA:
        return bool(config.nvda_response_format_json)
    return bool(config.response_format_json)


def _combined_provider_error(errors: list[tuple[LLMProvider, LLMClientError]]) -> LLMClientError:
    summary = "; ".join(
        f"{provider.value}={error.reason_code}" for provider, error in errors
    )
    retryable = any(error.retryable for _, error in errors)
    last_reason = errors[-1][1].reason_code if errors else "unknown"
    return LLMClientError(
        f"All configured LLM providers failed ({summary}). "
        "See prior provider detail in run metadata; no API keys are included.",
        reason_code=last_reason,
        retryable=retryable,
    )
