"""S4-B scenario tests for arithmetic, signs, assumptions, and probability rejection."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from warroom.research.contracts import CheckStatus, Unit, ValueStatus
from warroom.research.report import charts_from_metrics
from warroom.research.scenarios import (
    ScenarioInput,
    ScenarioTerm,
    ShockSpec,
    apply_linear_shock,
    scenario_contribution_metrics,
)


def test_conditioned_scenario_keeps_observed_and_assumed_inputs_separate() -> None:
    result = apply_linear_shock(
        scenario_id="rates-up",
        entity_id="KRX:005930",
        inputs=(
            ScenarioInput(
                input_id="floating_debt",
                entity_id="KRX:005930",
                value=Decimal("1000"),
                unit=Unit.CURRENCY,
                status="observed",
                value_status=ValueStatus.OBSERVED,
                fact_ids=("debt",),
                description="reported floating-rate debt",
            ),
            ScenarioInput(
                input_id="repricing_share",
                entity_id="KRX:005930",
                value=Decimal("0.4"),
                unit=Unit.RATIO,
                status="assumption",
                value_status=ValueStatus.OBSERVED,
                description="share repricing over the horizon",
            ),
        ),
        shocks=(
            ShockSpec(
                shock_id="rate",
                factor_id="policy_rate",
                change=Decimal("0.01"),
                unit=Unit.PERCENT,
                horizon="one year",
                path_assumption="parallel +100bp path",
            ),
        ),
        terms=(
            ScenarioTerm(
                term_id="interest_cost",
                input_id="floating_debt",
                shock_id="rate",
                sensitivity=Decimal("1"),
                output_unit=Unit.CURRENCY,
                description="debt × rate shock",
            ),
            ScenarioTerm(
                term_id="repricing_adjustment",
                input_id="repricing_share",
                shock_id="rate",
                sensitivity=Decimal("0"),
                output_unit=Unit.CURRENCY,
                description="explicit non-imputation marker",
            ),
        ),
        output_unit=Unit.CURRENCY,
        conditions=(
            "floating share and repricing horizon remain as stated",
            "hedges are excluded unless separately supplied",
        ),
    )
    assert result.status is CheckStatus.PASSED
    assert result.total == Decimal("10.00")
    assert result.observed_fact_ids == ("debt",)
    assert result.assumption_ids == ("repricing_share",)
    assert "확률" in result.caveat


def test_scenario_missing_input_and_probability_field_are_rejected_or_unavailable() -> None:
    result = apply_linear_shock(
        scenario_id="missing",
        entity_id="entity",
        inputs=(
            ScenarioInput(
                input_id="debt",
                entity_id="entity",
                unit=Unit.CURRENCY,
                status="observed",
                value_status=ValueStatus.MISSING,
                fact_ids=("debt",),
                description="missing debt",
            ),
        ),
        shocks=(
            ShockSpec(
                shock_id="rate",
                factor_id="rate",
                change=Decimal("-0.01"),
                unit=Unit.PERCENT,
                horizon="one year",
                path_assumption="down",
            ),
        ),
        terms=(
            ScenarioTerm(
                term_id="cost",
                input_id="debt",
                shock_id="rate",
                sensitivity=Decimal("1"),
                output_unit=Unit.CURRENCY,
                description="sign check",
            ),
        ),
        output_unit=Unit.CURRENCY,
        conditions=("reported debt required",),
    )
    assert result.status is CheckStatus.UNAVAILABLE
    assert result.total is None
    assert result.contributions[0].unavailable_reason == "scenario input is not observed"

    with pytest.raises(ValidationError):
        ShockSpec(
            shock_id="bad",
            factor_id="rate",
            change=Decimal("1"),
            unit=Unit.PERCENT,
            horizon="one",
            path_assumption="x",
            probability=Decimal("0.5"),
        )


def test_scenario_requires_explicit_conditions_and_output_units() -> None:
    with pytest.raises(Exception, match="conditions"):
        apply_linear_shock(
            scenario_id="bad",
            entity_id="entity",
            inputs=(),
            shocks=(),
            terms=(),
            output_unit=Unit.CURRENCY,
            conditions=(),
        )


def test_observed_scenario_contribution_is_chart_ready() -> None:
    result = apply_linear_shock(
        scenario_id="chart",
        entity_id="entity",
        inputs=(
            ScenarioInput(
                input_id="debt",
                entity_id="entity",
                value=Decimal("100"),
                unit=Unit.CURRENCY,
                status="observed",
                value_status=ValueStatus.OBSERVED,
                fact_ids=("debt",),
                description="reported debt",
            ),
        ),
        shocks=(
            ShockSpec(
                shock_id="rate",
                factor_id="rate",
                change=Decimal("0.01"),
                unit=Unit.PERCENT,
                horizon="one year",
                path_assumption="parallel shift",
            ),
        ),
        terms=(
            ScenarioTerm(
                term_id="cost",
                input_id="debt",
                shock_id="rate",
                sensitivity=Decimal("1"),
                output_unit=Unit.CURRENCY,
                description="debt multiplied by rate shock",
            ),
        ),
        output_unit=Unit.CURRENCY,
        conditions=("reported debt remains outstanding",),
    )
    metric = scenario_contribution_metrics(
        result,
        as_of=date(2026, 9, 18),
        currency="KRW",
        calculated_at=datetime(2026, 9, 18, tzinfo=UTC),
    )[0]
    chart = charts_from_metrics(
        (metric,), as_of=datetime(2026, 9, 18, tzinfo=UTC), source_ids=("fixture",)
    )[0]
    assert chart.chart_type == "bar"
    assert chart.series[0].points[0].value == Decimal("1.00")
