"""S5 physical-call budget, global lane, and ambiguous-timeout behavior."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from tests.research.s5_fixtures import review_inputs
from tests.research.test_llm_review import (
    analyst_payload,
    critic_payload,
    execute,
    make_claim,
)
from warroom.llm.client import LLMClientError, LLMProvider, LLMResponse
from warroom.research.llm_review import LLMReviewPipeline, ReviewStatus, packet_hash_for


def test_two_runs_and_two_keys_never_have_more_than_one_active_provider_call(
    tmp_path: Path,
) -> None:
    first = review_inputs(tmp_path / "first")
    second = review_inputs(tmp_path / "second")
    active = 0
    maximum = 0
    guard = threading.Lock()

    def slow_provider(provider: LLMProvider, prompt: str) -> LLMResponse:
        nonlocal active, maximum
        with guard:
            active += 1
            maximum = max(maximum, active)
        time.sleep(0.03)
        with guard:
            active -= 1
        selected = first if provider is LLMProvider.PRIMARY else second
        claim = make_claim(selected)
        packet = selected[1]
        payload = (
            analyst_payload(claim)
            if "Analyst v1" in prompt
            else critic_payload(claim, packet_hash_for(packet))
        )
        return LLMResponse(model="fake", provider=provider.value, text=json.dumps(payload), raw={})

    pipelines = [
        LLMReviewPipeline(first[0], provider_call=slow_provider, providers=(LLMProvider.PRIMARY,)),
        LLMReviewPipeline(second[0], provider_call=slow_provider, providers=(LLMProvider.NVIDIA,)),
    ]
    threads = [
        threading.Thread(
            target=execute, args=(pipelines[0], first), kwargs={"run_id": "run:first"}
        ),
        threading.Thread(
            target=execute, args=(pipelines[1], second), kwargs={"run_id": "run:second"}
        ),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert maximum == 1


def test_timeout_is_unknown_and_never_immediately_reissued_to_another_key(
    tmp_path: Path,
) -> None:
    inputs = review_inputs(tmp_path)
    calls: list[LLMProvider] = []

    def timeout_provider(provider: LLMProvider, _prompt: str) -> LLMResponse:
        calls.append(provider)
        raise LLMClientError("unknown execution", reason_code="timeout", retryable=True)

    pipeline = LLMReviewPipeline(
        inputs[0],
        provider_call=timeout_provider,
        providers=(LLMProvider.PRIMARY, LLMProvider.NVIDIA),
    )

    result = execute(pipeline, inputs, run_id="run:timeout")
    resumed = execute(pipeline, inputs, run_id="run:timeout")

    assert result.status is ReviewStatus.WAITING_RETRY
    assert resumed.status is ReviewStatus.WAITING_RETRY
    assert calls == [LLMProvider.PRIMARY]


def test_rate_limit_records_wait_before_any_future_attempt(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)

    def limited(_provider: LLMProvider, _prompt: str) -> LLMResponse:
        raise LLMClientError(
            "rate limited", reason_code="rate_limited", retryable=True, retry_after_seconds=60
        )

    result = execute(
        LLMReviewPipeline(inputs[0], provider_call=limited, providers=(LLMProvider.PRIMARY,)),
        inputs,
        run_id="run:limited",
    )

    assert result.status is ReviewStatus.WAITING_RETRY
    assert result.next_retry_at is not None
    assert result.attempts[0].reason_code == "rate_limited"


def test_auth_failure_uses_code_only_without_provider_fallback(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)
    calls: list[LLMProvider] = []

    def rejected(provider: LLMProvider, _prompt: str) -> LLMResponse:
        calls.append(provider)
        raise LLMClientError("auth", reason_code="auth_failed")

    result = execute(
        LLMReviewPipeline(
            inputs[0], provider_call=rejected, providers=(LLMProvider.PRIMARY, LLMProvider.NVIDIA)
        ),
        inputs,
        run_id="run:auth",
    )

    assert result.status is ReviewStatus.CODE_ONLY
    assert calls == [LLMProvider.PRIMARY]
