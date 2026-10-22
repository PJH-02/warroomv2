"""Deterministic financial-statement normalization and accounting analysis."""

from __future__ import annotations

from collections import defaultdict
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Iterable, cast

from pydantic import Field

from .contracts import (
    AccountingScope,
    CheckStatus,
    DerivedMetric,
    FinancialDurationKind,
    FinancialFact,
    MetricPoint,
    OwnerScope,
    ResearchModel,
    StatementType,
    Unit,
    ValueStatus,
)


class FinancialAnalysisError(ValueError):
    """Raised when a proposed calculation would mix non-comparable filing facts."""


class FinancialAmount(ResearchModel):
    """A reported or safely derived single-quarter amount with full fact lineage."""

    entity_id: str
    canonical_id: str
    statement: StatementType
    scope: AccountingScope
    owner_scope: OwnerScope
    fiscal_year: int
    fiscal_quarter: int = Field(ge=1, le=4)
    period_end: date
    value: Decimal | None = None
    value_status: ValueStatus
    input_fact_ids: tuple[str, ...] = Field(min_length=1)
    derived: bool = False
    unavailable_reason: str | None = None


class AccountingCheck(ResearchModel):
    """A transparent accounting identity or coverage gate."""

    check_id: str
    status: CheckStatus
    fact_ids: tuple[str, ...] = ()
    observed_value: Decimal | None = None
    expected_value: Decimal | None = None
    tolerance: Decimal | None = None
    reason: str | None = None


class FinancialMetric(ResearchModel):
    """One ratio or classification produced from comparable financial amounts."""

    metric_id: str
    entity_id: str
    period: date
    value: Decimal | None = None
    unit: Unit
    value_status: ValueStatus
    input_fact_ids: tuple[str, ...] = Field(min_length=1)
    definition: str
    status: CheckStatus
    unavailable_reason: str | None = None


class SegmentAmount(ResearchModel):
    """A disclosed segment or elimination amount already tied to a filing locator."""

    segment_id: str
    entity_id: str
    period_end: date
    scope: AccountingScope
    canonical_id: str
    value: Decimal | None = None
    value_status: ValueStatus
    fact_id: str
    is_elimination: bool = False


class MacroExposure(ResearchModel):
    """A reported exposure ratio, deliberately separate from an earnings sensitivity."""

    entity_id: str
    exposure_id: str
    numerator_fact_ids: tuple[str, ...] = Field(min_length=1)
    denominator_fact_ids: tuple[str, ...] = Field(min_length=1)
    ratio: Decimal | None = None
    value_status: ValueStatus
    limitation: str


def derive_single_quarters(facts: Iterable[FinancialFact]) -> tuple[FinancialAmount, ...]:
    """Use direct quarters or compatible cumulative differences, never both implicitly.

    A year-to-date Q1 is its first quarter. Q2/Q3 are derived only from the previous
    compatible YTD fact, while annual Q4 is derived only from compatible Q3 YTD data.
    The caller must select the correct filing vintage before passing facts in.
    """

    direct: dict[tuple[object, ...], FinancialFact] = {}
    cumulative: dict[tuple[object, ...], FinancialFact] = {}
    for fact in facts:
        _require_financial_calculation_fact(fact)
        key = _quarter_key(fact)
        target = (
            direct if fact.duration_kind is FinancialDurationKind.SINGLE_QUARTER else cumulative
        )
        if key in target:
            raise FinancialAnalysisError(f"Duplicate financial context for {key}")
        target[key] = fact

    results: list[FinancialAmount] = []
    all_keys = sorted(set(direct) | set(cumulative), key=lambda item: tuple(map(str, item)))
    for key in all_keys:
        quarter = cast(int, key[-1])
        if key in direct:
            fact = direct[key]
            results.append(
                _amount_from_fact(
                    fact,
                    value=None if fact.value is None else _scaled_value(fact),
                    fact_ids=(fact.fact_id,),
                    derived=False,
                )
            )
            continue
        current = cumulative[key]
        if quarter == 1:
            results.append(
                _amount_from_fact(
                    current,
                    value=None if current.value is None else _scaled_value(current),
                    fact_ids=(current.fact_id,),
                    derived=True,
                )
            )
            continue
        previous_key = (*key[:-1], quarter - 1)
        previous = cumulative.get(previous_key)
        if previous is None:
            results.append(
                _unavailable_amount(current, "compatible prior cumulative fact is missing")
            )
            continue
        _require_same_cumulative_basis(current, previous)
        if current.value is None or previous.value is None:
            results.append(_unavailable_amount(current, "cumulative value is missing"))
            continue
        results.append(
            _amount_from_fact(
                current,
                value=_scaled_value(current) - _scaled_value(previous),
                fact_ids=(previous.fact_id, current.fact_id),
                derived=True,
            )
        )
    return tuple(results)


def validate_balance_sheet(
    facts: Iterable[FinancialFact],
    *,
    assets_id: str = "assets_total",
    liabilities_id: str = "liabilities_total",
    equity_id: str = "equity_total",
    tolerance_display_units: Decimal = Decimal("1"),
) -> tuple[AccountingCheck, ...]:
    """Apply assets = liabilities + equity with a tolerance tied to source scale."""

    if tolerance_display_units < 0:
        raise ValueError("tolerance_display_units must be non-negative")
    grouped: dict[tuple[str, AccountingScope, date], dict[str, FinancialFact]] = defaultdict(dict)
    for fact in facts:
        if fact.statement is not StatementType.BALANCE_SHEET or fact.canonical_id is None:
            continue
        if fact.period.instant is None:
            raise FinancialAnalysisError("Balance-sheet fact has no instant")
        if fact.canonical_id not in {assets_id, liabilities_id, equity_id}:
            continue
        key = (fact.entity_id, fact.scope, fact.period.instant)
        if fact.canonical_id in grouped[key]:
            raise FinancialAnalysisError("Duplicate balance-sheet canonical fact")
        grouped[key][fact.canonical_id] = fact

    checks: list[AccountingCheck] = []
    for key, values in grouped.items():
        required = (assets_id, liabilities_id, equity_id)
        if any(item not in values for item in required):
            checks.append(
                AccountingCheck(
                    check_id=f"balance:{key[0]}:{key[2].isoformat()}",
                    status=CheckStatus.UNAVAILABLE,
                    fact_ids=tuple(item.fact_id for item in values.values()),
                    reason="assets, liabilities, and equity require the same instant and scope",
                )
            )
            continue
        assets, liabilities, equity = (values[item] for item in required)
        if any(item.value is None for item in (assets, liabilities, equity)):
            checks.append(
                AccountingCheck(
                    check_id=f"balance:{key[0]}:{key[2].isoformat()}",
                    status=CheckStatus.UNAVAILABLE,
                    fact_ids=(assets.fact_id, liabilities.fact_id, equity.fact_id),
                    reason="balance-sheet identity has a missing component",
                )
            )
            continue
        expected = _scaled_value(liabilities) + _scaled_value(equity)
        observed = _scaled_value(assets)
        tolerance = max(assets.scale, liabilities.scale, equity.scale) * tolerance_display_units
        checks.append(
            AccountingCheck(
                check_id=f"balance:{key[0]}:{key[2].isoformat()}",
                status=CheckStatus.PASSED
                if abs(observed - expected) <= tolerance
                else CheckStatus.FAILED,
                fact_ids=(assets.fact_id, liabilities.fact_id, equity.fact_id),
                observed_value=observed,
                expected_value=expected,
                tolerance=tolerance,
                reason=None
                if abs(observed - expected) <= tolerance
                else "assets differ from liabilities plus equity",
            )
        )
    return tuple(checks)


def validate_segment_total(
    segments: Iterable[SegmentAmount],
    consolidated: FinancialAmount,
    *,
    tolerance: Decimal = Decimal("0"),
) -> AccountingCheck:
    """Validate disclosed segment components plus explicit eliminations against total sales."""

    if consolidated.value is None:
        return AccountingCheck(
            check_id=f"segments:{consolidated.entity_id}:{consolidated.period_end.isoformat()}",
            status=CheckStatus.UNAVAILABLE,
            fact_ids=consolidated.input_fact_ids,
            reason="consolidated amount is missing",
        )
    values = tuple(segments)
    if not values or any(item.value is None for item in values):
        return AccountingCheck(
            check_id=f"segments:{consolidated.entity_id}:{consolidated.period_end.isoformat()}",
            status=CheckStatus.UNAVAILABLE,
            fact_ids=consolidated.input_fact_ids + tuple(item.fact_id for item in values),
            reason="segment coverage is incomplete",
        )
    if any(
        item.entity_id != consolidated.entity_id
        or item.period_end != consolidated.period_end
        or item.scope is not consolidated.scope
        for item in values
    ):
        raise FinancialAnalysisError("Segments must share entity, period, and statement scope")
    observed = sum((item.value for item in values if item.value is not None), Decimal("0"))
    return AccountingCheck(
        check_id=f"segments:{consolidated.entity_id}:{consolidated.period_end.isoformat()}",
        status=CheckStatus.PASSED
        if abs(observed - consolidated.value) <= tolerance
        else CheckStatus.FAILED,
        fact_ids=consolidated.input_fact_ids + tuple(item.fact_id for item in values),
        observed_value=observed,
        expected_value=consolidated.value,
        tolerance=tolerance,
        reason=None
        if abs(observed - consolidated.value) <= tolerance
        else "segments do not reconcile to consolidated total",
    )


def calculate_financial_metrics(
    amounts: Iterable[FinancialAmount],
    *,
    calculated_at: datetime | None = None,
) -> tuple[FinancialMetric, ...]:
    """Compute only interpretable ratios and label loss transitions instead of fake growth."""

    now = calculated_at or datetime.now(UTC)
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("calculated_at must include a timezone")
    by_key = {
        (item.entity_id, item.canonical_id, item.fiscal_year, item.fiscal_quarter): item
        for item in amounts
    }
    metrics: list[FinancialMetric] = []
    for amount in by_key.values():
        if amount.canonical_id == "revenue":
            prior = by_key.get(
                (amount.entity_id, "revenue", amount.fiscal_year - 1, amount.fiscal_quarter)
            )
            metrics.append(_growth_or_transition(amount, prior, "revenue_yoy"))
        if amount.canonical_id == "operating_income":
            revenue = by_key.get(
                (amount.entity_id, "revenue", amount.fiscal_year, amount.fiscal_quarter)
            )
            metrics.append(
                _ratio(amount, revenue, "operating_margin", "operating income / revenue")
            )
        if amount.canonical_id == "operating_cash_flow":
            income = by_key.get(
                (amount.entity_id, "net_income", amount.fiscal_year, amount.fiscal_quarter)
            )
            metrics.append(
                _ratio(amount, income, "ocf_to_net_income", "operating cash flow / net income")
            )
        if amount.canonical_id == "capex":
            revenue = by_key.get(
                (amount.entity_id, "revenue", amount.fiscal_year, amount.fiscal_quarter)
            )
            metrics.append(_ratio(amount, revenue, "capex_to_revenue", "capex / revenue"))
    return tuple(metrics)


def financial_metric_to_derived(
    metric: FinancialMetric,
    *,
    calculated_at: datetime,
) -> DerivedMetric:
    """Adapt a financial result to the S3 metric/chart/report artifact contract."""

    return DerivedMetric(
        metric_id=metric.metric_id,
        entity_id=metric.entity_id,
        input_entity_ids=(metric.entity_id,),
        value=metric.value,
        unit=metric.unit,
        value_status=metric.value_status,
        input_fact_ids=metric.input_fact_ids,
        formula_version="s4-financial-v1",
        calculated_at=calculated_at,
        name=metric.metric_id,
        transformation="financial_ratio",
        points=(
            MetricPoint(
                period=metric.period,
                value=metric.value,
                value_status=metric.value_status,
                input_fact_ids=metric.input_fact_ids,
            ),
        ),
        sample_count=1,
        check_status=metric.status,
        unavailable_reason=metric.unavailable_reason,
    )


def build_macro_exposure(
    numerator: FinancialAmount,
    denominator: FinancialAmount,
    *,
    exposure_id: str,
) -> MacroExposure:
    """Return a disclosed exposure ratio without converting it into an earnings forecast."""

    if numerator.entity_id != denominator.entity_id:
        raise FinancialAnalysisError("Exposure components must belong to the same entity")
    if numerator.value is None or denominator.value is None or denominator.value <= 0:
        return MacroExposure(
            entity_id=numerator.entity_id,
            exposure_id=exposure_id,
            numerator_fact_ids=numerator.input_fact_ids,
            denominator_fact_ids=denominator.input_fact_ids,
            value_status=ValueStatus.UNKNOWN,
            limitation=(
                "reported exposure is unavailable because a positive denominator is missing; "
                "it is not an earnings sensitivity"
            ),
        )
    return MacroExposure(
        entity_id=numerator.entity_id,
        exposure_id=exposure_id,
        numerator_fact_ids=numerator.input_fact_ids,
        denominator_fact_ids=denominator.input_fact_ids,
        ratio=numerator.value / denominator.value,
        value_status=ValueStatus.OBSERVED,
        limitation=(
            "reported exposure only; input cost currency, hedging, pricing, and volume "
            "paths are not inferred"
        ),
    )


def _require_financial_calculation_fact(fact: FinancialFact) -> None:
    if fact.statement is StatementType.BALANCE_SHEET:
        raise FinancialAnalysisError("Single-quarter transformation applies only to IS or CF facts")
    if fact.canonical_id is None:
        raise FinancialAnalysisError("Financial calculation requires an exact canonical_id")
    if fact.fiscal_year is None or fact.fiscal_quarter is None:
        raise FinancialAnalysisError(
            "Financial calculation requires fiscal_year and fiscal_quarter"
        )
    if fact.owner_scope is OwnerScope.NOT_APPLICABLE and fact.canonical_id in {
        "net_income",
        "equity_total",
    }:
        raise FinancialAnalysisError("Net income and equity require an explicit owner_scope")


def _quarter_key(fact: FinancialFact) -> tuple[object, ...]:
    if fact.canonical_id is None or fact.fiscal_year is None or fact.fiscal_quarter is None:
        raise FinancialAnalysisError("Incomplete financial key")
    return (
        fact.entity_id,
        fact.canonical_id,
        fact.statement,
        fact.scope,
        fact.owner_scope,
        fact.fiscal_year,
        fact.fiscal_quarter,
    )


def _amount_from_fact(
    fact: FinancialFact,
    *,
    value: Decimal | None,
    fact_ids: tuple[str, ...],
    derived: bool,
) -> FinancialAmount:
    if (
        fact.period.end is None
        or fact.canonical_id is None
        or fact.fiscal_year is None
        or fact.fiscal_quarter is None
    ):
        raise FinancialAnalysisError("Duration fact is missing a normalized financial period")
    return FinancialAmount(
        entity_id=fact.entity_id,
        canonical_id=fact.canonical_id,
        statement=fact.statement,
        scope=fact.scope,
        owner_scope=fact.owner_scope,
        fiscal_year=fact.fiscal_year,
        fiscal_quarter=fact.fiscal_quarter,
        period_end=fact.period.end,
        value=value,
        value_status=ValueStatus.OBSERVED if value is not None else fact.value_status,
        input_fact_ids=fact_ids,
        derived=derived,
        unavailable_reason=None if value is not None else "reported value is missing",
    )


def _unavailable_amount(fact: FinancialFact, reason: str) -> FinancialAmount:
    return _amount_from_fact(fact, value=None, fact_ids=(fact.fact_id,), derived=True).model_copy(
        update={"value_status": ValueStatus.UNKNOWN, "unavailable_reason": reason}
    )


def _require_same_cumulative_basis(current: FinancialFact, previous: FinancialFact) -> None:
    fields = (
        "entity_id",
        "canonical_id",
        "statement",
        "scope",
        "owner_scope",
        "fiscal_year",
        "currency",
    )
    if any(getattr(current, field) != getattr(previous, field) for field in fields):
        raise FinancialAnalysisError(
            "Cumulative difference mixes accounting basis, scope, owner, or currency"
        )
    if current.period.start != previous.period.start:
        raise FinancialAnalysisError("Cumulative difference requires the same fiscal-year start")


def _scaled_value(fact: FinancialFact) -> Decimal:
    if fact.value is None:
        raise FinancialAnalysisError("Reported financial value is missing")
    return fact.value * fact.scale


def _growth_or_transition(
    current: FinancialAmount, prior: FinancialAmount | None, metric_id: str
) -> FinancialMetric:
    if prior is None or current.value is None or prior.value is None:
        return _unavailable_metric(current, metric_id, "same-quarter prior-year value is missing")
    fact_ids = current.input_fact_ids + prior.input_fact_ids
    if prior.value > 0 and current.value > 0:
        return FinancialMetric(
            metric_id=f"{current.entity_id}:{metric_id}:{current.fiscal_year}Q{current.fiscal_quarter}",
            entity_id=current.entity_id,
            period=current.period_end,
            value=(current.value / prior.value - Decimal("1")) * Decimal("100"),
            unit=Unit.PERCENT,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=fact_ids,
            definition="(current / prior-year same quarter - 1) * 100",
            status=CheckStatus.PASSED,
        )
    transition = (
        "profit_turnaround"
        if current.value >= 0 and prior.value < 0
        else "loss_widening"
        if current.value < prior.value
        else "loss_narrowing"
    )
    return FinancialMetric(
        metric_id=f"{current.entity_id}:{metric_id}:{current.fiscal_year}Q{current.fiscal_quarter}",
        entity_id=current.entity_id,
        period=current.period_end,
        unit=Unit.PERCENT,
        value_status=ValueStatus.NOT_APPLICABLE,
        input_fact_ids=fact_ids,
        definition=f"growth rate withheld; {transition}",
        status=CheckStatus.UNAVAILABLE,
        unavailable_reason=(
            "growth is not mechanically meaningful with a non-positive prior or current value"
        ),
    )


def _ratio(
    numerator: FinancialAmount, denominator: FinancialAmount | None, metric_id: str, definition: str
) -> FinancialMetric:
    if (
        denominator is None
        or numerator.value is None
        or denominator.value is None
        or denominator.value == 0
    ):
        return _unavailable_metric(numerator, metric_id, "required non-zero denominator is missing")
    return FinancialMetric(
        metric_id=f"{numerator.entity_id}:{metric_id}:{numerator.fiscal_year}Q{numerator.fiscal_quarter}",
        entity_id=numerator.entity_id,
        period=numerator.period_end,
        value=numerator.value / denominator.value,
        unit=Unit.RATIO,
        value_status=ValueStatus.OBSERVED,
        input_fact_ids=numerator.input_fact_ids + denominator.input_fact_ids,
        definition=definition,
        status=CheckStatus.PASSED,
    )


def _unavailable_metric(amount: FinancialAmount, metric_id: str, reason: str) -> FinancialMetric:
    return FinancialMetric(
        metric_id=f"{amount.entity_id}:{metric_id}:{amount.fiscal_year}Q{amount.fiscal_quarter}",
        entity_id=amount.entity_id,
        period=amount.period_end,
        unit=Unit.RATIO,
        value_status=ValueStatus.UNKNOWN,
        input_fact_ids=amount.input_fact_ids,
        definition=metric_id,
        status=CheckStatus.UNAVAILABLE,
        unavailable_reason=reason,
    )
