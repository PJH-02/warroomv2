from __future__ import annotations

import json
from email.message import Message
from typing import cast
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from warroom.llm.client import GenerativeLanguageClient, LLMClientError
from warroom.llm.model_router import ModelRouter, ModelRouterConfig, ModelTier


def make_client(
    calls: list[dict[str, object]],
    *,
    fail_primary: Exception | None = None,
) -> GenerativeLanguageClient:
    def transport(request: Request, timeout: float) -> bytes:
        payload = json.loads(cast(bytes, request.data or b"{}"))
        headers = {key.lower(): value for key, value in request.header_items()}
        calls.append(
            {
                "url": request.full_url,
                "headers": headers,
                "payload": payload,
                "timeout": timeout,
            }
        )
        if len(calls) == 1 and fail_primary is not None:
            raise fail_primary
        return json.dumps({"choices": [{"message": {"content": '{"ok": true}'}}]}).encode()

    return GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                low_cost_model="glm-low",
                synthesis_model="glm-smart",
                api_key="primary-key",
                base_url="https://primary.example/v1",
                nvda_api_key="nvidia-key",
                nvda_base_url="https://integrate.api.nvidia.com/v1",
                nvda_low_cost_model="nv-low",
                nvda_synthesis_model="nv-smart",
                timeout_seconds=4,
            )
        ),
        transport=transport,
    )


def test_primary_success_does_not_call_nvidia() -> None:
    calls: list[dict[str, object]] = []
    client = make_client(calls)

    response = client.generate_text("prompt", tier=ModelTier.LOW_COST)

    assert len(calls) == 1
    assert response.provider == "primary"
    assert response.model == "glm-low"
    assert calls[0]["url"] == "https://primary.example/v1/chat/completions"


def test_primary_rate_limit_falls_back_to_nvidia() -> None:
    calls: list[dict[str, object]] = []
    client = make_client(
        calls,
        fail_primary=HTTPError(
            url="https://primary.example/v1/chat/completions",
            code=429,
            msg="rate limited",
            hdrs=Message(),
            fp=None,
        ),
    )

    response = client.generate_text("prompt", tier=ModelTier.SYNTHESIS)

    assert len(calls) == 2
    assert response.provider == "nvidia"
    assert response.model == "nv-smart"
    assert calls[1]["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"
    headers = calls[1]["headers"]
    assert isinstance(headers, dict)
    assert headers["authorization"] == "Bearer nvidia-key"


def test_primary_auth_failure_falls_back_to_nvidia() -> None:
    calls: list[dict[str, object]] = []
    client = make_client(
        calls,
        fail_primary=HTTPError(
            url="https://primary.example/v1/chat/completions",
            code=401,
            msg="unauthorized",
            hdrs=Message(),
            fp=None,
        ),
    )

    response = client.generate_text("prompt", tier=ModelTier.LOW_COST)

    assert len(calls) == 2
    assert response.provider == "nvidia"
    assert response.model == "nv-low"
    assert calls[1]["url"] == "https://integrate.api.nvidia.com/v1/chat/completions"


def test_primary_timeout_falls_back_to_nvidia() -> None:
    calls: list[dict[str, object]] = []
    client = make_client(calls, fail_primary=TimeoutError("timed out"))

    response = client.generate_text("prompt", tier=ModelTier.LOW_COST)

    assert len(calls) == 2
    assert response.provider == "nvidia"
    assert response.model == "nv-low"


def test_all_provider_failures_are_sanitized_and_aggregated() -> None:
    calls: list[dict[str, object]] = []

    def transport(request: Request, timeout: float) -> bytes:
        payload = json.loads(cast(bytes, request.data or b"{}"))
        calls.append({"url": request.full_url, "payload": payload, "timeout": timeout})
        code = 401 if len(calls) == 1 else 410
        raise HTTPError(
            url=request.full_url,
            code=code,
            msg="failed",
            hdrs=Message(),
            fp=None,
        )

    client = GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                low_cost_model="glm-low",
                api_key="primary-key",
                nvda_api_key="nvidia-key",
                nvda_low_cost_model="nv-low",
            )
        ),
        transport=transport,
    )

    with pytest.raises(LLMClientError) as excinfo:
        client.generate_text("prompt", tier=ModelTier.LOW_COST)

    assert len(calls) == 2
    assert excinfo.value.reason_code == "http_error"
    assert "primary=auth_failed" in str(excinfo.value)
    assert "nvidia=http_error" in str(excinfo.value)
    assert "primary-key" not in str(excinfo.value)
    assert "nvidia-key" not in str(excinfo.value)
