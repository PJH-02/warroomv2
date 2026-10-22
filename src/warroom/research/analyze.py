"""Pure deterministic time-series calculations for code-only research reports."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from decimal import Decimal, localcontext
from functools import partial
from statistics import median

from .contracts import (
    CheckStatus,
    DerivedMetric,
    Finding,
    MetricPoint,
    Observation,
    Unit,
    ValueStatus,
)

FORMULA_VERSION = "s3-v2"


class AnalysisUnavailable(ValueError):
    """Raised when a requested calculation would violate its economic preconditions."""


def level_metric(
    observations: Sequence[Observation], *, metric_id: str, now: datetime
) -> DerivedMetric:
    """Preserve observed levels as the canonical input series."""

    ordered = _ordered_observations(observations, as_of=now)
    points = tuple(_point(item, item.value) for item in ordered)
    latest = ordered[-1]
    return _metric(
        metric_id=metric_id,
        name=f"{latest.metric_id} level",
        transformation="level",
        unit=latest.unit,
        observations=ordered,
        points=points,
        now=now,
    )


def difference_metric(
    observations: Sequence[Observation], *, metric_id: str, now: datetime
) -> DerivedMetric:
    """Calculate first differences without changing the source unit."""

    ordered = _ordered_observations(observations, minimum=2, as_of=now)
    points = tuple(
        MetricPoint(
            period=_period(current),
            value=_require_value(current) - _require_value(previous),
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=(previous.fact_id, current.fact_id),
        )
        for previous, current in zip(ordered, ordered[1:])
    )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} change",
        transformation="difference",
        unit=ordered[-1].unit,
        observations=ordered,
        points=points,
        now=now,
    )


def daily_change_metric(
    observations: Sequence[Observation], *, metric_id: str, now: datetime
) -> DerivedMetric:
    """Compare consecutive valid market observations in bp or percent."""

    ordered = _ordered_observations(observations, minimum=2, as_of=now)
    source_unit = ordered[-1].unit
    if source_unit not in {Unit.PERCENT, Unit.INDEX_POINTS}:
        raise AnalysisUnavailable("daily change supports rate or index levels only")
    points: list[MetricPoint] = []
    for previous, current in zip(ordered, ordered[1:]):
        prior_value = _require_value(previous)
        current_value = _require_value(current)
        if source_unit is Unit.PERCENT:
            change = (current_value - prior_value) * Decimal("100")
        else:
            if prior_value <= 0:
                raise AnalysisUnavailable("index percent change requires a positive prior level")
            change = (current_value / prior_value - Decimal("1")) * Decimal("100")
        points.append(
            MetricPoint(
                period=_period(current),
                value=change,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=(previous.fact_id, current.fact_id),
            )
        )
    result_unit = Unit.BASIS_POINTS if source_unit is Unit.PERCENT else Unit.PERCENT
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} valid-observation change",
        transformation="daily_change",
        unit=result_unit,
        observations=ordered,
        points=tuple(points),
        now=now,
    )


def rolling_observation_mean_metric(
    observations: Sequence[Observation], *, window: int, metric_id: str, now: datetime
) -> DerivedMetric:
    """Average recent valid observations without claiming calendar-day regularity."""

    ordered = _ordered_observations(observations, minimum=window, as_of=now)
    points = tuple(
        MetricPoint(
            period=_period(ordered[end - 1]),
            value=sum(
                (_require_value(item) for item in ordered[end - window : end]),
                Decimal("0"),
            )
            / Decimal(window),
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=tuple(item.fact_id for item in ordered[end - window : end]),
        )
        for end in range(window, len(ordered) + 1)
    )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} {window}-observation mean",
        transformation="rolling_observation_mean",
        unit=ordered[-1].unit,
        observations=ordered,
        points=points,
        now=now,
        window=window,
    )


def growth_metric(
    observations: Sequence[Observation],
    *,
    periods: int,
    metric_id: str,
    now: datetime,
) -> DerivedMetric:
    """Calculate period growth in percent, rejecting invalid denominators and gaps."""

    if periods < 1:
        raise AnalysisUnavailable("growth periods must be positive")
    ordered = _ordered_observations(observations, minimum=periods + 1, as_of=now)
    _require_regular_monthly(ordered)
    points: list[MetricPoint] = []
    for index in range(periods, len(ordered)):
        previous = ordered[index - periods]
        current = ordered[index]
        denominator = _require_value(previous)
        if denominator <= 0:
            raise AnalysisUnavailable("growth requires a positive denominator")
        value = (_require_value(current) / denominator - Decimal("1")) * Decimal("100")
        points.append(
            MetricPoint(
                period=_period(current),
                value=value,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=(previous.fact_id, current.fact_id),
            )
        )
    label = "MoM" if periods == 1 else "YoY" if periods == 12 else f"{periods}m change"
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} {label}",
        transformation=f"growth_{periods}m",
        unit=Unit.PERCENT,
        observations=ordered,
        points=tuple(points),
        now=now,
        window=periods,
    )


def annualized_three_month_metric(
    observations: Sequence[Observation], *, metric_id: str, now: datetime
) -> DerivedMetric:
    """Calculate ``(x_t/x_t-3)^4-1`` on positive seasonally adjusted monthly levels."""

    ordered = _ordered_observations(observations, minimum=4, as_of=now)
    _require_regular_monthly(ordered)
    adjustments = {item.seasonal_adjustment.upper() for item in ordered}
    if adjustments != {"SA"}:
        raise AnalysisUnavailable("three-month annualization requires one SA series")
    points: list[MetricPoint] = []
    for index in range(3, len(ordered)):
        previous = ordered[index - 3]
        current = ordered[index]
        denominator = _require_value(previous)
        current_value = _require_value(current)
        if denominator <= 0 or current_value <= 0:
            raise AnalysisUnavailable("three-month annualization requires positive levels")
        value = ((current_value / denominator) ** 4 - Decimal("1")) * Decimal("100")
        points.append(
            MetricPoint(
                period=_period(current),
                value=value,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=(previous.fact_id, current.fact_id),
            )
        )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} 3m annualized",
        transformation="annualized_3m",
        unit=Unit.PERCENT,
        observations=ordered,
        points=tuple(points),
        now=now,
        window=3,
    )


def rolling_metric(
    observations: Sequence[Observation],
    *,
    window: int,
    statistic: str,
    metric_id: str,
    now: datetime,
) -> DerivedMetric:
    """Calculate a rolling mean trend or change volatility over regular observations."""

    if window < 2:
        raise AnalysisUnavailable("rolling window must be at least two")
    ordered = _ordered_observations(observations, minimum=window, as_of=now)
    _require_regular_monthly(ordered)
    points: list[MetricPoint] = []
    for end in range(window, len(ordered) + 1):
        sample = ordered[end - window : end]
        values = [_require_value(item) for item in sample]
        if statistic == "trend":
            value = sum(values, Decimal("0")) / Decimal(window)
            unit = ordered[-1].unit
        elif statistic == "volatility":
            changes = [values[index] - values[index - 1] for index in range(1, len(values))]
            mean = sum(changes, Decimal("0")) / Decimal(len(changes))
            variance = sum((item - mean) ** 2 for item in changes) / Decimal(len(changes))
            value = variance.sqrt()
            unit = ordered[-1].unit
        else:
            raise AnalysisUnavailable(f"unsupported rolling statistic: {statistic}")
        points.append(
            MetricPoint(
                period=_period(sample[-1]),
                value=value,
                value_status=ValueStatus.OBSERVED,
                input_fact_ids=tuple(item.fact_id for item in sample),
            )
        )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} rolling {statistic}",
        transformation=f"rolling_{statistic}",
        unit=unit,
        observations=ordered,
        points=tuple(points),
        now=now,
        window=window,
    )


def percentile_metric(
    observations: Sequence[Observation], *, minimum: int, metric_id: str, now: datetime
) -> DerivedMetric:
    """Return the latest empirical percentile with a fixed minimum sample."""

    ordered = _ordered_observations(observations, minimum=minimum, as_of=now)
    values = [_require_value(item) for item in ordered]
    current = values[-1]
    below = sum(value < current for value in values)
    equal = sum(value == current for value in values)
    percentile = (Decimal(below) + Decimal(equal) / 2) / Decimal(len(values)) * Decimal("100")
    point = MetricPoint(
        period=_period(ordered[-1]),
        value=percentile,
        value_status=ValueStatus.OBSERVED,
        input_fact_ids=tuple(item.fact_id for item in ordered),
    )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} percentile",
        transformation="percentile",
        unit=Unit.PERCENT,
        observations=ordered,
        points=(point,),
        now=now,
        window=len(values),
    )


def yield_spread_metric(
    long_rates: Sequence[Observation],
    short_rates: Sequence[Observation],
    *,
    metric_id: str,
    now: datetime,
) -> DerivedMetric:
    """Calculate long minus short percentage-point yields as basis points."""

    long_ordered = _ordered_observations(long_rates, as_of=now)
    short_ordered = _ordered_observations(short_rates, as_of=now)
    if {item.unit for item in (*long_ordered, *short_ordered)} != {Unit.PERCENT}:
        raise AnalysisUnavailable("yield spread inputs must be percent levels")
    long_by_date = {_period(item): item for item in long_ordered}
    short_by_date = {_period(item): item for item in short_ordered}
    common = sorted(long_by_date.keys() & short_by_date.keys())
    if not common:
        raise AnalysisUnavailable("yield spread requires overlapping dates")
    points = tuple(
        MetricPoint(
            period=period,
            value=(_require_value(long_by_date[period]) - _require_value(short_by_date[period]))
            * Decimal("100"),
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=(long_by_date[period].fact_id, short_by_date[period].fact_id),
        )
        for period in common
    )
    observations = tuple(long_ordered) + tuple(short_ordered)
    return _metric(
        metric_id=metric_id,
        name="Yield spread",
        transformation="yield_spread_long_minus_short",
        unit=Unit.BASIS_POINTS,
        observations=observations,
        points=points,
        now=now,
        entity_id="US_TREASURY_CURVE",
    )


def log_yoy_base_effect(
    observations: Sequence[Observation], *, metric_id: str, now: datetime
) -> DerivedMetric:
    """Decompose the change in log YoY into current-month and year-ago-month terms."""

    ordered = _ordered_observations(observations, minimum=14, as_of=now)
    _require_regular_monthly(ordered)
    values = [_require_value(item) for item in ordered]
    if any(value <= 0 for value in values[-14:]):
        raise AnalysisUnavailable("log YoY decomposition requires positive levels")
    current = Decimal(str(100 * math.log(float(values[-1] / values[-2]))))
    base = Decimal(str(-100 * math.log(float(values[-13] / values[-14]))))
    points = (
        MetricPoint(
            period=_period(ordered[-1]),
            value=current,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=(ordered[-2].fact_id, ordered[-1].fact_id),
        ),
        MetricPoint(
            period=_period(ordered[-1]),
            value=base,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=(ordered[-14].fact_id, ordered[-13].fact_id),
        ),
    )
    return _metric(
        metric_id=metric_id,
        name=f"{ordered[-1].metric_id} log YoY contribution",
        transformation="log_yoy_change_contribution",
        unit=Unit.PERCENT,
        observations=ordered,
        points=points,
        now=now,
        window=13,
    )


def findings_from_metrics(
    metrics: Sequence[DerivedMetric], *, now: datetime
) -> tuple[Finding, ...]:
    """Describe acceleration, persistence, and range without causal or trading claims."""

    findings: list[Finding] = []
    for metric in metrics:
        observed = [point for point in metric.points if point.value is not None]
        if metric.transformation == "daily_change" and metric.value is not None:
            unit_label = "bp" if metric.unit is Unit.BASIS_POINTS else "%"
            findings.append(
                _finding(
                    metric,
                    now,
                    finding_type="latest_market_change",
                    title=f"{metric.name} 최근 변화",
                    conclusion=(
                        f"최근 유효 관측치 대비 {metric.value:+.2f}{unit_label} 변했다. "
                        "결측일은 보간하지 않았다."
                    ),
                )
            )
        if (
            metric.transformation in {"growth_1m", "growth_12m", "annualized_3m"}
            and len(observed) >= 2
        ):
            previous = observed[-2].value
            current = observed[-1].value
            if previous is None or current is None:
                continue
            direction = "가속" if current > previous else "감속" if current < previous else "횡보"
            findings.append(
                _finding(
                    metric,
                    now,
                    finding_type="acceleration",
                    title=f"{metric.name} {direction}",
                    conclusion=(
                        f"최근 값 {current.quantize(Decimal('0.01'))}%는 직전 값 "
                        f"{previous.quantize(Decimal('0.01'))}% 대비 {direction}했다."
                    ),
                )
            )
        if metric.transformation == "percentile" and metric.value is not None:
            if metric.value >= 95 or metric.value <= 5:
                side = "상단" if metric.value >= 95 else "하단"
                findings.append(
                    _finding(
                        metric,
                        now,
                        finding_type="historical_range",
                        title=f"{metric.name} 과거 범위 {side}",
                        conclusion=(
                            f"현재 관측치는 표본 {metric.sample_count}개 중 "
                            f"{metric.value.quantize(Decimal('0.1'))} 백분위다."
                        ),
                    )
                )
        if metric.transformation == "log_yoy_change_contribution" and len(observed) == 2:
            current = observed[0].value
            base = observed[1].value
            if current is not None and base is not None:
                findings.append(
                    _finding(
                        metric,
                        now,
                        finding_type="base_effect",
                        title=f"{metric.name} 기저효과 분해",
                        conclusion=(
                            "log YoY 변화의 현재월 기여는 "
                            f"{current.quantize(Decimal('0.01'))}%p, 전년월 기저 기여는 "
                            f"{base.quantize(Decimal('0.01'))}%p다. 단순 YoY %p 분해가 아니다."
                        ),
                    )
                )
        if metric.transformation in {"growth_1m", "growth_12m", "annualized_3m"}:
            recent = [point.value for point in observed[-3:]]
            if len(recent) == 3 and all(value is not None for value in recent):
                numeric = [value for value in recent if value is not None]
                if all(value > 0 for value in numeric) or all(value < 0 for value in numeric):
                    direction = "양(+)" if numeric[-1] > 0 else "음(-)"
                    findings.append(
                        _finding(
                            metric,
                            now,
                            finding_type="persistence",
                            title=f"{metric.name} 방향 지속",
                            conclusion=f"최근 3개 관측이 모두 {direction} 방향으로 이어졌다.",
                        )
                    )

    breadth_candidates = [
        metric
        for metric in metrics
        if metric.transformation in {"growth_1m", "growth_12m"} and metric.value is not None
    ]
    if len(breadth_candidates) >= 2:
        positive = sum(
            metric.value > 0 for metric in breadth_candidates if metric.value is not None
        )
        evidence_ids = tuple(
            dict.fromkeys(
                fact_id for metric in breadth_candidates for fact_id in metric.input_fact_ids
            )
        )
        findings.append(
            Finding(
                finding_id="finding:cross_series_breadth:growth",
                title="성장률 방향의 폭",
                conclusion=(
                    f"검증된 성장률 계열 {len(breadth_candidates)}개 중 "
                    f"{positive}개가 양(+)의 변화를 보였다."
                ),
                evidence_fact_ids=evidence_ids,
                metric_ids=tuple(metric.metric_id for metric in breadth_candidates),
                finding_type="breadth",
                confidence=Decimal("1"),
                created_at=now,
                check_status=CheckStatus.PASSED,
            )
        )
    return tuple(findings)


def build_standard_metrics(
    observations: Sequence[Observation], *, now: datetime
) -> tuple[tuple[DerivedMetric, ...], tuple[str, ...]]:
    """Run the bounded S3 recipe and retain explicit unavailable reasons."""

    grouped: dict[tuple[str, str, Unit, str], list[Observation]] = defaultdict(list)
    for item in observations:
        grouped[(item.entity_id, item.metric_id, item.unit, item.seasonal_adjustment)].append(item)
    metrics: list[DerivedMetric] = []
    partial_reasons: list[str] = []
    for key, series in sorted(grouped.items()):
        entity_id, source_metric, _unit, _adjustment = key
        base = f"{entity_id}:{source_metric}"
        ordered_series = sorted(series, key=_period)
        last_missing = max(
            (
                index
                for index, item in enumerate(ordered_series)
                if item.value_status is not ValueStatus.OBSERVED or item.value is None
            ),
            default=-1,
        )
        if last_missing >= 0:
            if all(item.source_id == "FRED" for item in ordered_series):
                partial_reasons.append(
                    f"{base}: unobserved FRED dates excluded; changes compare valid observations"
                )
                series = [
                    item
                    for item in ordered_series
                    if item.value_status is ValueStatus.OBSERVED and item.value is not None
                ]
            else:
                partial_reasons.append(
                    f"{base}: unobserved provider period; calculations use later observations only"
                )
                series = ordered_series[last_missing + 1 :]
            grouped[key] = series
        if not series:
            continue
        recipes: tuple[tuple[str, Callable[[], DerivedMetric]], ...] = (
            (
                "level",
                partial(level_metric, series, metric_id=f"{base}:level", now=now),
            ),
            (
                "difference",
                partial(difference_metric, series, metric_id=f"{base}:diff", now=now),
            ),
            (
                "mom",
                partial(growth_metric, series, periods=1, metric_id=f"{base}:mom", now=now),
            ),
            (
                "yoy",
                partial(growth_metric, series, periods=12, metric_id=f"{base}:yoy", now=now),
            ),
            (
                "3m_annualized",
                partial(
                    annualized_three_month_metric,
                    series,
                    metric_id=f"{base}:3m_ann",
                    now=now,
                ),
            ),
            (
                "rolling_trend",
                partial(
                    rolling_metric,
                    series,
                    window=3,
                    statistic="trend",
                    metric_id=f"{base}:trend3",
                    now=now,
                ),
            ),
            (
                "rolling_volatility",
                partial(
                    rolling_metric,
                    series,
                    window=4,
                    statistic="volatility",
                    metric_id=f"{base}:vol4",
                    now=now,
                ),
            ),
            (
                "percentile",
                partial(
                    percentile_metric,
                    series,
                    minimum=5,
                    metric_id=f"{base}:pct",
                    now=now,
                ),
            ),
            (
                "base_effect",
                partial(
                    log_yoy_base_effect,
                    series,
                    metric_id=f"{base}:base",
                    now=now,
                ),
            ),
        )
        if all(item.source_id in {"FRED", "ECOS"} for item in series):
            recipes = (
                ("level", partial(level_metric, series, metric_id=f"{base}:level", now=now)),
                (
                    "valid_observation_change",
                    partial(daily_change_metric, series, metric_id=f"{base}:change", now=now),
                ),
                (
                    "mean_5_observations",
                    partial(
                        rolling_observation_mean_metric,
                        series,
                        window=5,
                        metric_id=f"{base}:mean5",
                        now=now,
                    ),
                ),
                (
                    "percentile",
                    partial(percentile_metric, series, minimum=5, metric_id=f"{base}:pct", now=now),
                ),
            )
        for recipe_name, recipe in recipes:
            try:
                metrics.append(recipe())
            except AnalysisUnavailable as exc:
                partial_reasons.append(f"{base}:{recipe_name}: {exc}")

    rate_series = [
        series
        for (_entity, source_metric, unit, _adjustment), series in grouped.items()
        if unit is Unit.PERCENT
        and series
        and re.fullmatch(r"(?:DGS\d+|YIELD_?\d+Y?)", source_metric.upper())
    ]
    if len(rate_series) >= 2:
        ordered_rates = sorted(rate_series, key=lambda items: _maturity_months(items[0].metric_id))
        try:
            metrics.append(
                yield_spread_metric(
                    ordered_rates[-1],
                    ordered_rates[0],
                    metric_id="yield_spread:long_minus_short",
                    now=now,
                )
            )
        except AnalysisUnavailable as exc:
            partial_reasons.append(f"yield_spread: {exc}")
    return tuple(metrics), tuple(sorted(set(partial_reasons)))


def _ordered_observations(
    observations: Sequence[Observation], *, minimum: int = 1, as_of: datetime | None = None
) -> tuple[Observation, ...]:
    if len(observations) < minimum:
        raise AnalysisUnavailable(f"minimum history is {minimum}, got {len(observations)}")
    ordered = tuple(sorted(observations, key=_period))
    if as_of is not None and any(item.retrieved_at > as_of for item in ordered):
        raise AnalysisUnavailable("series includes data retrieved after the analysis cutoff")
    dates = [_period(item) for item in ordered]
    if len(set(dates)) != len(dates):
        raise AnalysisUnavailable("series contains multiple vintages for the same period")
    units = {item.unit for item in ordered}
    adjustments = {item.seasonal_adjustment for item in ordered}
    if len(units) != 1:
        raise AnalysisUnavailable("series mixes units")
    if len(adjustments) != 1:
        raise AnalysisUnavailable("series mixes seasonal adjustments")
    for item in ordered:
        _require_value(item)
    return ordered


def _require_regular_monthly(observations: Sequence[Observation]) -> None:
    for previous, current in zip(observations, observations[1:]):
        expected_month = 1 if _period(previous).month == 12 else _period(previous).month + 1
        expected_year = _period(previous).year + (1 if _period(previous).month == 12 else 0)
        if (_period(current).year, _period(current).month) != (expected_year, expected_month):
            raise AnalysisUnavailable(
                "monthly calculation requires contiguous periods; no forward fill"
            )


def _metric(
    *,
    metric_id: str,
    name: str,
    transformation: str,
    unit: Unit,
    observations: Sequence[Observation],
    points: tuple[MetricPoint, ...],
    now: datetime,
    window: int | None = None,
    entity_id: str | None = None,
) -> DerivedMetric:
    latest = points[-1]
    value = latest.value
    if value is None:
        raise AnalysisUnavailable("latest metric value is unavailable")
    fact_ids = tuple(dict.fromkeys(fact_id for point in points for fact_id in point.input_fact_ids))
    return DerivedMetric(
        metric_id=metric_id,
        entity_id=entity_id or observations[-1].entity_id,
        input_entity_ids=tuple(sorted({item.entity_id for item in observations})),
        value=value,
        unit=unit,
        currency=observations[-1].currency if unit is Unit.CURRENCY else None,
        value_status=ValueStatus.OBSERVED,
        input_fact_ids=fact_ids,
        formula_version=FORMULA_VERSION,
        calculated_at=now,
        name=name,
        transformation=transformation,
        points=points,
        window=window,
        sample_count=len(observations),
        seasonal_adjustment=observations[-1].seasonal_adjustment,
        check_status=CheckStatus.PASSED,
    )


def _finding(
    metric: DerivedMetric,
    now: datetime,
    *,
    finding_type: str,
    title: str,
    conclusion: str,
) -> Finding:
    return Finding(
        finding_id=f"finding:{metric.metric_id}:{finding_type}",
        title=title,
        conclusion=conclusion,
        evidence_fact_ids=metric.input_fact_ids,
        metric_ids=(metric.metric_id,),
        finding_type=finding_type,
        confidence=Decimal("1"),
        created_at=now,
        check_status=CheckStatus.PASSED,
    )


def _point(observation: Observation, value: Decimal | None) -> MetricPoint:
    return MetricPoint(
        period=_period(observation),
        value=value,
        value_status=observation.value_status,
        input_fact_ids=(observation.fact_id,),
    )


def _period(observation: Observation) -> date:
    value = observation.period.instant or observation.period.end
    if value is None:
        raise AnalysisUnavailable("observation period is missing")
    return value


def _require_value(observation: Observation) -> Decimal:
    if observation.value_status is not ValueStatus.OBSERVED or observation.value is None:
        raise AnalysisUnavailable(f"fact {observation.fact_id} is not an observed value")
    if not observation.value.is_finite():
        raise AnalysisUnavailable(f"fact {observation.fact_id} is not finite")
    return observation.value


def _maturity_months(metric_id: str) -> int:
    """Order conventional yield identifiers without treating lexical order as maturity."""

    normalized = metric_id.upper()
    year_match = re.search(r"(?:DGS|YIELD_?)(\d+)(?:Y|$)", normalized)
    if year_match:
        return int(year_match.group(1)) * 12
    month_match = re.search(r"(\d+)M", normalized)
    if month_match:
        return int(month_match.group(1))
    number_match = re.search(r"(\d+)", normalized)
    return int(number_match.group(1)) * 12 if number_match else 0


def robust_z_score(values: Sequence[Decimal]) -> Decimal:
    """Expose a deterministic median/MAD helper for report diagnostics."""

    if len(values) < 5:
        raise AnalysisUnavailable("robust z-score requires at least five values")
    center = Decimal(str(median(values)))
    deviations = [abs(item - center) for item in values]
    mad = Decimal(str(median(deviations)))
    if mad == 0:
        raise AnalysisUnavailable("robust z-score MAD is zero")
    with localcontext() as context:
        context.prec = 28
        return Decimal("0.67448975") * (values[-1] - center) / mad


def utc_now() -> datetime:
    """Small injectable default used only at orchestration boundaries."""

    return datetime.now(UTC)
