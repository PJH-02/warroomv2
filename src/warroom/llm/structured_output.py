"""Structured-output validation, repair, and escalation helpers."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from pydantic import BaseModel, ValidationError

from warroom.llm.model_router import ModelTier

TModel = TypeVar("TModel", bound=BaseModel)
StructuredInvoker = Callable[[ModelTier, str], str]


class StructuredOutputError(ValueError):
    """Raised when structured output cannot be validated after escalation."""


@dataclass(frozen=True)
class StructuredOutputAttempt:
    """One validation attempt made by the structured-output helper."""

    tier: ModelTier
    prompt: str
    raw_text: str
    error: str | None = None


@dataclass(frozen=True)
class StructuredOutputResult(Generic[TModel]):
    """Validated object plus the attempts needed to produce it."""

    value: TModel
    attempts: tuple[StructuredOutputAttempt, ...]


def validate_structured_output(
    raw_text: str,
    schema: type[TModel],
    *,
    reject_unknown_fields: bool = False,
) -> TModel:
    """Parse JSON text and validate it against a Pydantic schema."""

    normalized = _json_text(raw_text)
    try:
        payload = json.loads(normalized)
    except json.JSONDecodeError as exc:
        raise StructuredOutputError(f"Invalid JSON: {exc.msg}") from exc
    if isinstance(payload, dict) and not reject_unknown_fields:
        payload = {key: value for key, value in payload.items() if key in schema.model_fields}
    try:
        return schema.model_validate(payload)
    except ValidationError as exc:
        raise StructuredOutputError(str(exc)) from exc


def _json_text(raw_text: str) -> str:
    text = raw_text.strip()
    if text.startswith("```"):
        first_newline = text.find("\n")
        if first_newline != -1:
            text = text[first_newline + 1 :]
        if text.endswith("```"):
            text = text[:-3]
    return text.strip()


def complete_structured_output(
    prompt: str,
    schema: type[TModel],
    invoke: StructuredInvoker,
    *,
    initial_tier: ModelTier = ModelTier.LOW_COST,
    escalation_tier: ModelTier = ModelTier.SYNTHESIS,
) -> StructuredOutputResult[TModel]:
    """Validate an LLM response, repair once, then escalate once if needed."""

    attempts: list[StructuredOutputAttempt] = []

    raw = invoke(initial_tier, prompt)
    try:
        value = validate_structured_output(raw, schema)
    except StructuredOutputError as exc:
        attempts.append(StructuredOutputAttempt(initial_tier, prompt, raw, str(exc)))
    else:
        attempts.append(StructuredOutputAttempt(initial_tier, prompt, raw))
        return StructuredOutputResult(value=value, attempts=tuple(attempts))

    repair_prompt = _repair_prompt(prompt, schema, attempts[-1].raw_text, attempts[-1].error or "")
    raw = invoke(initial_tier, repair_prompt)
    try:
        value = validate_structured_output(raw, schema)
    except StructuredOutputError as exc:
        attempts.append(StructuredOutputAttempt(initial_tier, repair_prompt, raw, str(exc)))
    else:
        attempts.append(StructuredOutputAttempt(initial_tier, repair_prompt, raw))
        return StructuredOutputResult(value=value, attempts=tuple(attempts))

    escalation_prompt = _escalation_prompt(
        prompt, schema, attempts[-1].raw_text, attempts[-1].error or ""
    )
    raw = invoke(escalation_tier, escalation_prompt)
    try:
        value = validate_structured_output(raw, schema)
    except StructuredOutputError as exc:
        attempts.append(StructuredOutputAttempt(escalation_tier, escalation_prompt, raw, str(exc)))
        raise StructuredOutputError("Structured output failed after repair and escalation") from exc

    attempts.append(StructuredOutputAttempt(escalation_tier, escalation_prompt, raw))
    return StructuredOutputResult(value=value, attempts=tuple(attempts))


def _repair_prompt(original_prompt: str, schema: type[BaseModel], raw_text: str, error: str) -> str:
    schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
    return (
        f"{original_prompt}\n\n"
        "Repair the previous response so it is valid JSON for the schema below. "
        "Return JSON only.\n"
        f"Schema: {schema_json}\n"
        f"Previous response: {raw_text}\n"
        f"Validation error: {error}"
    )


def _escalation_prompt(
    original_prompt: str, schema: type[BaseModel], raw_text: str, error: str
) -> str:
    schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
    return (
        f"{original_prompt}\n\n"
        "The low-cost model failed structured validation. Produce a final corrected JSON object "
        "that strictly satisfies the schema. Return JSON only.\n"
        f"Schema: {schema_json}\n"
        f"Last invalid response: {raw_text}\n"
        f"Validation error: {error}"
    )
