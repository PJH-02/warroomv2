from __future__ import annotations

import pytest
from pydantic import BaseModel, ConfigDict, Field

from warroom.llm.model_router import ModelTier
from warroom.llm.structured_output import (
    StructuredOutputError,
    complete_structured_output,
    validate_structured_output,
)


class TinyOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answer: str = Field(min_length=1)


def test_validate_structured_output_accepts_schema() -> None:
    value = validate_structured_output('{"answer": "yes"}', TinyOutput)

    assert value.answer == "yes"


def test_validate_structured_output_accepts_json_fence() -> None:
    value = validate_structured_output('```json\n{"answer": "yes"}\n```', TinyOutput)

    assert value.answer == "yes"


def test_validate_structured_output_ignores_top_level_extra_fields() -> None:
    value = validate_structured_output('{"answer": "yes", "notes": "ignored"}', TinyOutput)

    assert value.answer == "yes"


def test_complete_structured_output_repairs_once_on_low_cost_tier() -> None:
    calls: list[tuple[ModelTier, str]] = []

    def invoke(tier: ModelTier, prompt: str) -> str:
        calls.append((tier, prompt))
        if len(calls) == 1:
            return "not-json"
        return '{"answer": "fixed"}'

    result = complete_structured_output("Task", TinyOutput, invoke)

    assert result.value.answer == "fixed"
    assert [tier for tier, _ in calls] == [ModelTier.LOW_COST, ModelTier.LOW_COST]
    assert len(result.attempts) == 2
    assert result.attempts[0].error is not None


def test_complete_structured_output_escalates_once_after_repair_failure() -> None:
    calls: list[tuple[ModelTier, str]] = []

    def invoke(tier: ModelTier, prompt: str) -> str:
        calls.append((tier, prompt))
        if tier is ModelTier.SYNTHESIS:
            return '{"answer": "escalated"}'
        return '{"answer": ""}'

    result = complete_structured_output("Task", TinyOutput, invoke)

    assert result.value.answer == "escalated"
    assert [tier for tier, _ in calls] == [
        ModelTier.LOW_COST,
        ModelTier.LOW_COST,
        ModelTier.SYNTHESIS,
    ]


def test_complete_structured_output_fails_after_escalation() -> None:
    def invoke(_tier: ModelTier, _prompt: str) -> str:
        return '{}'

    with pytest.raises(StructuredOutputError, match="failed after repair and escalation"):
        complete_structured_output("Task", TinyOutput, invoke)
