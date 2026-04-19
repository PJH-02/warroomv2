from __future__ import annotations

import json
from email.message import Message
from urllib.error import HTTPError
from urllib.request import Request

import pytest

from warroom.llm.client import GenerativeLanguageClient, LLMClientError
from warroom.llm.model_router import ModelRouter, ModelRouterConfig, ModelTier
from warroom.models.enums import RuntimePhase


def test_model_router_is_config_driven_by_tier_and_phase() -> None:
    router = ModelRouter(
        ModelRouterConfig(low_cost_model="cheap-model", synthesis_model="smart-model")
    )

    assert router.model_for_tier(ModelTier.LOW_COST) == "cheap-model"
    assert router.model_for_phase(RuntimePhase.OPENING_CLAIMS) == "cheap-model"
    assert router.model_for_phase(RuntimePhase.ARBITRATION) == "smart-model"
    assert router.model_for_phase(RuntimePhase.PM_SYNTHESIS) == "smart-model"


def test_model_router_config_reads_environment_mapping() -> None:
    config = ModelRouterConfig.from_env(
        {
            "WARROOM_LOW_COST_MODEL": "flash-lite-custom",
            "WARROOM_SYNTHESIS_MODEL": "flash-custom",
            "ZAI_API_KEY": "secret",
            "WARROOM_LLM_BASE_URL": "https://llm.example/v1",
            "WARROOM_LLM_TIMEOUT_SECONDS": "7.5",
        }
    )

    assert config.low_cost_model == "flash-lite-custom"
    assert config.synthesis_model == "flash-custom"
    assert config.api_key == "secret"
    assert config.base_url == "https://llm.example/v1"
    assert config.timeout_seconds == 7.5


def test_client_builds_request_and_extracts_text() -> None:
    seen: dict[str, object] = {}

    def transport(request: Request, timeout: float) -> bytes:
        seen["url"] = request.full_url
        seen["timeout"] = timeout
        seen["headers"] = {key.lower(): value for key, value in request.header_items()}
        payload_bytes = request.data
        assert isinstance(payload_bytes, bytes)
        seen["payload"] = json.loads(payload_bytes)
        return json.dumps(
            {"choices": [{"message": {"content": '{"ok": true}'}}]}
        ).encode("utf-8")

    router = ModelRouter(
        ModelRouterConfig(
            low_cost_model="cheap-model",
            synthesis_model="smart-model",
            api_key="key-1",
            base_url="https://llm.example/v1/",
            timeout_seconds=3.0,
        )
    )
    client = GenerativeLanguageClient(router, transport=transport)

    response = client.generate_text(
        "Return JSON",
        tier=ModelTier.SYNTHESIS,
        system_instruction="System rules",
    )

    assert response.model == "smart-model"
    assert response.text == '{"ok": true}'
    assert seen["url"] == "https://llm.example/v1/chat/completions"
    assert seen["timeout"] == 3.0
    headers = seen["headers"]
    assert isinstance(headers, dict)
    assert headers["authorization"] == "Bearer key-1"
    payload = seen["payload"]
    assert isinstance(payload, dict)
    assert payload["model"] == "smart-model"
    assert payload["messages"] == [
        {"role": "system", "content": "System rules"},
        {"role": "user", "content": "Return JSON"},
    ]
    assert payload["response_format"] == {"type": "json_object"}
    assert response.raw == {"choices": [{"message": {"content": '{"ok": true}'}}]}


def test_client_leaves_plain_text_requests_in_default_text_mode() -> None:
    seen: dict[str, object] = {}

    def transport(request: Request, timeout: float) -> bytes:
        payload_bytes = request.data
        assert isinstance(payload_bytes, bytes)
        seen["payload"] = json.loads(payload_bytes)
        seen["timeout"] = timeout
        return json.dumps({"choices": [{"message": {"content": "plain text"}}]}).encode("utf-8")

    client = GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                low_cost_model="cheap-model",
                synthesis_model="smart-model",
                api_key="key-1",
            )
        ),
        transport=transport,
    )

    response = client.generate_text("Return text", response_mime_type="text/plain")

    assert response.text == "plain text"
    payload = seen["payload"]
    assert isinstance(payload, dict)
    assert "response_format" not in payload


def test_client_requires_api_key() -> None:
    client = GenerativeLanguageClient(
        ModelRouter(ModelRouterConfig(low_cost_model="cheap", synthesis_model="smart"))
    )

    with pytest.raises(LLMClientError, match="API_KEY"):
        client.generate_text("prompt")


def test_client_classifies_auth_failure_as_non_retryable() -> None:
    def transport(_request: Request, _timeout: float) -> bytes:
        raise HTTPError(
            url='https://llm.example/v1/chat/completions',
            code=401,
            msg='Unauthorized',
            hdrs=Message(),
            fp=None,
        )

    client = GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                low_cost_model='cheap',
                synthesis_model='smart',
                api_key='key-1',
            )
        ),
        transport=transport,
    )

    with pytest.raises(LLMClientError) as excinfo:
        client.generate_text('prompt')

    assert excinfo.value.reason_code == 'auth_failed'
    assert excinfo.value.retryable is False


def test_client_classifies_timeout_as_retryable() -> None:
    def transport(_request: Request, _timeout: float) -> bytes:
        raise TimeoutError('The read operation timed out')

    client = GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                low_cost_model='cheap',
                synthesis_model='smart',
                api_key='key-1',
            )
        ),
        transport=transport,
    )

    with pytest.raises(LLMClientError) as excinfo:
        client.generate_text('prompt')

    assert excinfo.value.reason_code == 'timeout'
    assert excinfo.value.retryable is True
