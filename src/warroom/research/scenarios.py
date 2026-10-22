"""Conditioned sensitivity scenarios that keep facts separate from assumptions."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal, Sequence

from .contracts import (
    CheckStatus,
    DerivedMetric,
    MetricPoint,
    ResearchModel,
    Unit,
    ValueStatus,
)


class ScenarioAnalysisError(ValueError):
    """Raised for unsupported probabilistic or unit-inconsistent scenario inputs."""


class ScenarioInput(ResearchModel):
    """A measured exposure or an explicit assumption; the two never share a status."""

    input_id: str
    entity_id: str
    value: Decimal | None = None
    unit: Unit
    status: Literal["observed", "assumption"]
    value_status: ValueStatus
    fact_ids: tuple[str, ...] = ()
    description: str


class ShockSpec(ResearchModel):
    """A named shock path with no invented probability."""

    shock_id: str
    factor_id: str
    change: Decimal
    unit: Unit
    horizon: str
    path_assumption: str


class ScenarioTerm(ResearchModel):
    """One transparent linear term: exposure × shock × explicit sensitivity."""

    term_id: str
    input_id: str
    shock_id: str
    sensitivity: Decimal
    output_unit: Unit
    description: str


class ScenarioContribution(ResearchModel):
    """One calculated contribution with the reported fact and assumption references."""

    term_id: str
    value: Decimal | None = None
    output_unit: Unit
    status: CheckStatus
    observed_fact_ids: tuple[str, ...] = ()
    assumption_ids: tuple[str, ...] = ()
    unavailable_reason: str | None = None


class ScenarioResult(ResearchModel):
    """A conditional sensitivity result, never an ungrounded probability forecast."""

    scenario_id: str
    entity_id: str
    output_unit: Unit
    total: Decimal | None = None
    status: CheckStatus
    contributions: tuple[ScenarioContribution, ...]
    observed_fact_ids: tuple[str, ...] = ()
    assumption_ids: tuple[str, ...] = ()
    conditions: tuple[str, ...]
    caveat: str = "조건부 민감도이며 발생 확률, 인과관계, 자산수익률 전망을 뜻하지 않는다."
    unavailable_reason: str | None = None


def apply_linear_shock(
    *,
    scenario_id: str,
    entity_id: str,
    inputs: Sequence[ScenarioInput],
    shocks: Sequence[ShockSpec],
    terms: Sequence[ScenarioTerm],
    output_unit: Unit,
    conditions: Sequence[str],
) -> ScenarioResult:
    """Apply an explicitly specified sensitivity equation without hidden defaults.

    A term computes ``input.value * shock.change * sensitivity``. The caller must
    include such matters as floating-rate share, hedge ratio, and pass-through as
    an observed input or named assumption; this function never supplies them.
    """

    if not conditions:
        raise ScenarioAnalysisError("Scenario requires explicit conditions")
    input_by_id = {item.input_id: item for item in inputs}
    shock_by_id = {item.shock_id: item for item in shocks}
    if len(input_by_id) != len(inputs) or len(shock_by_id) != len(shocks):
        raise ScenarioAnalysisError("Scenario inputs and shocks must have unique ids")
    contributions: list[ScenarioContribution] = []
    observed_fact_ids: list[str] = []
    assumption_ids: list[str] = []
    for term in terms:
        if term.output_unit is not output_unit:
            raise ScenarioAnalysisError("All scenario terms must use the declared output unit")
        input_value = input_by_id.get(term.input_id)
        shock = shock_by_id.get(term.shock_id)
        if input_value is None or shock is None:
            contributions.append(
                ScenarioContribution(
                    term_id=term.term_id,
                    output_unit=term.output_unit,
                    status=CheckStatus.UNAVAILABLE,
                    unavailable_reason="required input or shock is missing",
                )
            )
            continue
        if input_value.entity_id != entity_id:
            raise ScenarioAnalysisError("Scenario inputs must belong to the requested entity")
        if input_value.value is None or input_value.value_status is not ValueStatus.OBSERVED:
            contributions.append(
                ScenarioContribution(
                    term_id=term.term_id,
                    output_unit=term.output_unit,
                    status=CheckStatus.UNAVAILABLE,
                    observed_fact_ids=input_value.fact_ids
                    if input_value.status == "observed"
                    else (),
                    assumption_ids=(input_value.input_id,)
                    if input_value.status == "assumption"
                    else (),
                    unavailable_reason="scenario input is not observed",
                )
            )
            continue
        if input_value.status == "observed":
            observed_fact_ids.extend(input_value.fact_ids)
        else:
            assumption_ids.append(input_value.input_id)
        contributions.append(
            ScenarioContribution(
                term_id=term.term_id,
                value=input_value.value * shock.change * term.sensitivity,
                output_unit=term.output_unit,
                status=CheckStatus.PASSED,
                observed_fact_ids=input_value.fact_ids if input_value.status == "observed" else (),
                assumption_ids=(input_value.input_id,)
                if input_value.status == "assumption"
                else (),
            )
        )
    complete = all(
        item.status is CheckStatus.PASSED and item.value is not None for item in contributions
    )
    return ScenarioResult(
        scenario_id=scenario_id,
        entity_id=entity_id,
        output_unit=output_unit,
        total=sum((item.value for item in contributions if item.value is not None), Decimal("0"))
        if complete
        else None,
        status=CheckStatus.PASSED if complete else CheckStatus.UNAVAILABLE,
        contributions=tuple(contributions),
        observed_fact_ids=tuple(dict.fromkeys(observed_fact_ids)),
        assumption_ids=tuple(dict.fromkeys(assumption_ids)),
        conditions=tuple(conditions),
        unavailable_reason=None
        if complete
        else "one or more explicitly required scenario inputs are unavailable",
    )


def scenario_contribution_metrics(
    result: ScenarioResult,
    *,
    as_of: date,
    currency: str | None = None,
    calculated_at: datetime | None = None,
) -> tuple[DerivedMetric, ...]:
    """Build separately auditable scenario-contribution chart inputs.

    Assumption-only terms deliberately have no chart metric: the report layer only
    accepts metric artifacts with at least one observed fact as lineage.
    """

    if result.output_unit is Unit.CURRENCY and currency is None:
        raise ScenarioAnalysisError("Currency scenario charts require an explicit currency code")
    now = calculated_at or datetime.now(UTC)
    metrics: list[DerivedMetric] = []
    for contribution in result.contributions:
        if (
            contribution.status is not CheckStatus.PASSED
            or contribution.value is None
            or not contribution.observed_fact_ids
        ):
            continue
        metrics.append(
            DerivedMetric(
                metric_id=f"scenario:{result.scenario_id}:{contribution.term_id}",
                entity_id=result.entity_id,
                input_entity_ids=(result.entity_id,),
                value=contribution.value,
                unit=contribution.output_unit,
                currency=currency,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=contribution.observed_fact_ids,
                formula_version="s4-scenario-v1",
                calculated_at=now,
                name=f"{result.scenario_id}: {contribution.term_id}",
                transformation="scenario_contribution",
                points=(
                    MetricPoint(
                        period=as_of,
                        value=contribution.value,
                        value_status=ValueStatus.OBSERVED,
                        input_fact_ids=contribution.observed_fact_ids,
                    ),
                ),
                sample_count=1,
            )
        )
    return tuple(metrics)
