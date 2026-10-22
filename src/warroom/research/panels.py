"""Point-in-time universe ranking, turnover, and event-window calculations."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Literal, Sequence

from pydantic import Field, model_validator

from .contracts import (
    CheckStatus,
    DerivedMetric,
    MetricPoint,
    ResearchModel,
    Unit,
    ValueStatus,
)


class PanelAnalysisError(ValueError):
    """Raised when a panel would use an unavailable, stale, or non-PIT value."""


class UniverseMember(ResearchModel):
    """Security membership as known on a specific formation date."""

    instrument_id: str
    entity_id: str
    as_of: date
    listed: bool
    delisted_on: date | None = None
    security_type: str
    sector_id: str | None = None

    @model_validator(mode="after")
    def validate_delisting(self) -> UniverseMember:
        if self.delisted_on is not None and self.delisted_on < self.as_of and self.listed:
            raise ValueError("A delisted security cannot be marked listed at the formation date")
        return self


class PanelValue(ResearchModel):
    """A factor value with its source and observed trade date."""

    instrument_id: str
    as_of: date
    factor_id: str
    value: Decimal | None = None
    value_status: ValueStatus
    price_date: date
    price_adjusted_for_corporate_actions: bool
    fact_ids: tuple[str, ...] = Field(min_length=1)


class RankingSpec(ResearchModel):
    """A fixed cross-sectional ranking definition rather than a post-hoc screen."""

    factor_id: str
    as_of: date
    direction: Literal["ascending", "descending"]
    quantiles: int = Field(default=5, ge=2, le=20)
    minimum_universe: int = Field(default=100, ge=1)
    sector_neutral: bool = False
    minimum_sector_size: int = Field(default=20, ge=1)
    small_sector_fallback: Literal["market", "unavailable"] = "market"


class RankedMember(ResearchModel):
    """A rank result that preserves exclusions instead of assigning them zero."""

    instrument_id: str
    entity_id: str
    status: CheckStatus
    rank: int | None = None
    quantile: int | None = None
    comparison_group: str | None = None
    reason: str | None = None
    fact_ids: tuple[str, ...] = ()


class RankingResult(ResearchModel):
    """Ranked and excluded constituents with full coverage counts."""

    spec_id: str
    status: CheckStatus
    universe_count: int
    eligible_count: int
    excluded_count: int
    members: tuple[RankedMember, ...]
    reason: str | None = None


class PortfolioTurnover(ResearchModel):
    """Research turnover and cost sensitivity, explicitly not realized trading P&L."""

    turnover: Decimal
    cost_bps: Decimal
    estimated_cost: Decimal
    target_weight_sum: Decimal
    prior_weight_sum: Decimal
    caveat: str = "비용 민감도이며 실현 수익이나 체결 가능성을 뜻하지 않는다."


class EventSpec(ResearchModel):
    """An event window with the earliest time the event could be traded."""

    event_id: str
    instrument_id: str
    tradable_from: datetime
    window_before: int = Field(default=1, ge=0)
    window_after: int = Field(default=1, ge=0)
    benchmark_id: str

    @model_validator(mode="after")
    def validate_tradable_from(self) -> EventSpec:
        if self.tradable_from.tzinfo is None or self.tradable_from.utcoffset() is None:
            raise ValueError("tradable_from must include a timezone")
        return self


class DailyReturn(ResearchModel):
    """A daily total-return input that can only be used when it is adjusted and fresh."""

    instrument_id: str
    trading_day: date
    market_close_at: datetime
    total_return: Decimal | None = None
    benchmark_return: Decimal | None = None
    adjusted_for_corporate_actions: bool
    value_status: ValueStatus
    fact_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_close_time(self) -> DailyReturn:
        if self.market_close_at.tzinfo is None or self.market_close_at.utcoffset() is None:
            raise ValueError("market_close_at must include a timezone")
        return self


class EventResult(ResearchModel):
    """Predeclared event-window result and overlap warning."""

    event_id: str
    status: CheckStatus
    trade_date: date | None = None
    cumulative_return: Decimal | None = None
    cumulative_abnormal_return: Decimal | None = None
    observations: int = 0
    overlapping_event_ids: tuple[str, ...] = ()
    fact_ids: tuple[str, ...] = ()
    caveat: str
    unavailable_reason: str | None = None


def rank_universe(
    universe: Sequence[UniverseMember],
    values: Sequence[PanelValue],
    spec: RankingSpec,
) -> RankingResult:
    """Rank valid PIT inputs; stale, missing, delisted, and wrong-date rows stay excluded."""

    members = {item.instrument_id: item for item in universe if item.as_of == spec.as_of}
    if len(members) != len([item for item in universe if item.as_of == spec.as_of]):
        raise PanelAnalysisError("Universe has duplicate instruments at the formation date")
    values_by_id = {
        item.instrument_id: item
        for item in values
        if item.factor_id == spec.factor_id and item.as_of == spec.as_of
    }
    if len(values_by_id) != len(
        [item for item in values if item.factor_id == spec.factor_id and item.as_of == spec.as_of]
    ):
        raise PanelAnalysisError("Panel has duplicate factor values at the formation date")

    ranked: list[RankedMember] = []
    eligible: list[tuple[UniverseMember, PanelValue]] = []
    for instrument_id, member in members.items():
        value = values_by_id.get(instrument_id)
        reason = _exclusion_reason(member, value, spec.as_of)
        if reason:
            ranked.append(
                RankedMember(
                    instrument_id=instrument_id,
                    entity_id=member.entity_id,
                    status=CheckStatus.UNAVAILABLE,
                    reason=reason,
                    fact_ids=() if value is None else value.fact_ids,
                )
            )
        elif value is not None:
            eligible.append((member, value))

    if len(eligible) < spec.minimum_universe:
        ranked.extend(
            RankedMember(
                instrument_id=member.instrument_id,
                entity_id=member.entity_id,
                status=CheckStatus.UNAVAILABLE,
                reason="universe below minimum coverage",
                fact_ids=value.fact_ids,
            )
            for member, value in eligible
        )
        return RankingResult(
            spec_id=f"ranking:{spec.factor_id}:{spec.as_of.isoformat()}",
            status=CheckStatus.UNAVAILABLE,
            universe_count=len(members),
            eligible_count=len(eligible),
            excluded_count=len(ranked),
            members=tuple(ranked),
            reason=f"requires {spec.minimum_universe} eligible securities",
        )

    groups: dict[str, list[tuple[UniverseMember, PanelValue]]] = {"market": eligible}
    if spec.sector_neutral:
        groups = {}
        for item in eligible:
            sector = item[0].sector_id or "unknown_sector"
            groups.setdefault(sector, []).append(item)
    for group_id, group in groups.items():
        use_market = (
            spec.sector_neutral
            and len(group) < spec.minimum_sector_size
            and spec.small_sector_fallback == "market"
        )
        if (
            spec.sector_neutral
            and len(group) < spec.minimum_sector_size
            and spec.small_sector_fallback == "unavailable"
        ):
            ranked.extend(
                RankedMember(
                    instrument_id=member.instrument_id,
                    entity_id=member.entity_id,
                    status=CheckStatus.UNAVAILABLE,
                    reason="sector below minimum coverage",
                    fact_ids=value.fact_ids,
                )
                for member, value in group
            )
            continue
        comparison = eligible if use_market else group
        ranked.extend(
            _rank_group(
                comparison,
                spec,
                "market" if use_market else group_id,
                only={member.instrument_id for member, _ in group},
            )
        )
    return RankingResult(
        spec_id=f"ranking:{spec.factor_id}:{spec.as_of.isoformat()}",
        status=CheckStatus.PASSED,
        universe_count=len(members),
        eligible_count=len(eligible),
        excluded_count=sum(item.status is not CheckStatus.PASSED for item in ranked),
        members=tuple(sorted(ranked, key=lambda item: item.instrument_id)),
    )


def calculate_turnover(
    target_weights: dict[str, Decimal],
    prior_weights: dict[str, Decimal],
    *,
    cost_bps: Decimal,
) -> PortfolioTurnover:
    """Compute Σ|target - pre-trade| and an explicit one-way cost sensitivity."""

    if cost_bps < 0:
        raise ValueError("cost_bps must be non-negative")
    instruments = set(target_weights) | set(prior_weights)
    if any(weight < 0 for weight in (*target_weights.values(), *prior_weights.values())):
        raise PanelAnalysisError("Long-only research turnover does not accept negative weights")
    turnover = sum(
        (
            abs(target_weights.get(item, Decimal("0")) - prior_weights.get(item, Decimal("0")))
            for item in instruments
        ),
        Decimal("0"),
    )
    return PortfolioTurnover(
        turnover=turnover,
        cost_bps=cost_bps,
        estimated_cost=turnover * cost_bps / Decimal("10000"),
        target_weight_sum=sum(target_weights.values(), Decimal("0")),
        prior_weight_sum=sum(prior_weights.values(), Decimal("0")),
    )


def ranking_metrics(
    result: RankingResult,
    *,
    calculated_at: datetime | None = None,
) -> tuple[DerivedMetric, ...]:
    """Convert a PIT ranking to chart data without turning exclusions into ranks."""

    observed = [item for item in result.members if item.status is CheckStatus.PASSED]
    fact_ids = tuple(dict.fromkeys(fact_id for item in observed for fact_id in item.fact_ids))
    if not observed or not fact_ids:
        return ()
    period = result.spec_id.rsplit(":", maxsplit=1)[-1]
    try:
        as_of = date.fromisoformat(period)
    except ValueError as error:
        raise PanelAnalysisError(
            "Ranking result has an invalid formation-date identifier"
        ) from error
    now = calculated_at or datetime.now(UTC)
    points = tuple(
        MetricPoint(
            period=as_of,
            value=Decimal(item.quantile),
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=item.fact_ids,
        )
        for item in sorted(observed, key=lambda item: item.instrument_id)
        if item.quantile is not None
    )
    if not points:
        return ()
    return (
        DerivedMetric(
            metric_id=f"{result.spec_id}:quantile",
            entity_id=result.spec_id,
            input_entity_ids=tuple(sorted({item.entity_id for item in observed})),
            value=points[-1].value,
            unit=Unit.COUNT,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=fact_ids,
            formula_version="s4-panel-v1",
            calculated_at=now,
            name=f"{result.spec_id} quantile assignment",
            transformation="panel_rank",
            points=points,
            sample_count=len(points),
        ),
    )


def study_event(
    spec: EventSpec,
    returns: Sequence[DailyReturn],
    *,
    all_events: Sequence[EventSpec] = (),
) -> EventResult:
    """Use the first market close after disclosure and retain benchmark/overlap trace."""

    rows = sorted(
        (item for item in returns if item.instrument_id == spec.instrument_id),
        key=lambda item: item.trading_day,
    )
    eligible = [item for item in rows if item.market_close_at >= spec.tradable_from]
    if not eligible:
        return EventResult(
            event_id=spec.event_id,
            status=CheckStatus.UNAVAILABLE,
            caveat="공시 이후 거래 가능한 일별 수익률이 없다.",
            unavailable_reason="no trading day after tradable_from",
        )
    center = rows.index(eligible[0])
    low, high = max(0, center - spec.window_before), min(len(rows), center + spec.window_after + 1)
    window = rows[low:high]
    if len(window) != spec.window_before + spec.window_after + 1:
        return EventResult(
            event_id=spec.event_id,
            status=CheckStatus.UNAVAILABLE,
            trade_date=eligible[0].trading_day,
            caveat="사전 지정 event window가 완전하지 않다.",
            unavailable_reason="trading window is incomplete",
        )
    if any(
        not item.adjusted_for_corporate_actions
        or item.value_status is not ValueStatus.OBSERVED
        or item.total_return is None
        or item.benchmark_return is None
        for item in window
    ):
        return EventResult(
            event_id=spec.event_id,
            status=CheckStatus.UNAVAILABLE,
            trade_date=eligible[0].trading_day,
            caveat="기업행위 조정과 benchmark가 검증된 수익률만 사용한다.",
            unavailable_reason="unadjusted or missing return input",
        )
    window_days = {item.trading_day for item in window}
    overlap = tuple(
        other.event_id
        for other in all_events
        if other.event_id != spec.event_id
        and other.instrument_id == spec.instrument_id
        and _first_tradable_day(other, rows) in window_days
    )
    return EventResult(
        event_id=spec.event_id,
        status=CheckStatus.PASSED,
        trade_date=eligible[0].trading_day,
        cumulative_return=sum(
            (item.total_return for item in window if item.total_return is not None), Decimal("0")
        ),
        cumulative_abnormal_return=sum(
            (
                (item.total_return - item.benchmark_return)
                for item in window
                if item.total_return is not None and item.benchmark_return is not None
            ),
            Decimal("0"),
        ),
        observations=len(window),
        overlapping_event_ids=overlap,
        fact_ids=tuple(dict.fromkeys(fact_id for item in window for fact_id in item.fact_ids)),
        caveat="사건 비교이며 무작위 대조 실험이나 인과 추정이 아니다.",
    )


def event_window_metrics(
    result: EventResult,
    *,
    calculated_at: datetime | None = None,
) -> tuple[DerivedMetric, ...]:
    """Expose completed event-window returns as report metrics with their raw-return lineage."""

    if (
        result.status is not CheckStatus.PASSED
        or result.trade_date is None
        or result.cumulative_return is None
        or result.cumulative_abnormal_return is None
        or not result.fact_ids
    ):
        return ()
    now = calculated_at or datetime.now(UTC)
    entity_id = f"event:{result.event_id}"
    return (
        DerivedMetric(
            metric_id=f"event:{result.event_id}:cumulative_return",
            entity_id=entity_id,
            input_entity_ids=(entity_id,),
            value=result.cumulative_return,
            unit=Unit.PERCENT,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=result.fact_ids,
            formula_version="s4-event-v1",
            calculated_at=now,
            name=f"{result.event_id} cumulative return",
            transformation="event_window_return",
            points=(
                MetricPoint(
                    period=result.trade_date,
                    value=result.cumulative_return,
                    value_status=ValueStatus.OBSERVED,
                    input_fact_ids=result.fact_ids,
                ),
            ),
            sample_count=result.observations,
        ),
        DerivedMetric(
            metric_id=f"event:{result.event_id}:cumulative_abnormal_return",
            entity_id=entity_id,
            input_entity_ids=(entity_id,),
            value=result.cumulative_abnormal_return,
            unit=Unit.PERCENT,
            value_status=ValueStatus.OBSERVED,
            input_fact_ids=result.fact_ids,
            formula_version="s4-event-v1",
            calculated_at=now,
            name=f"{result.event_id} cumulative abnormal return",
            transformation="event_window_return",
            points=(
                MetricPoint(
                    period=result.trade_date,
                    value=result.cumulative_abnormal_return,
                    value_status=ValueStatus.OBSERVED,
                    input_fact_ids=result.fact_ids,
                ),
            ),
            sample_count=result.observations,
        ),
    )


def _exclusion_reason(member: UniverseMember, value: PanelValue | None, as_of: date) -> str | None:
    if not member.listed or (member.delisted_on is not None and member.delisted_on <= as_of):
        return "not listed at formation"
    if value is None:
        return "factor value is missing"
    if value.value_status is not ValueStatus.OBSERVED or value.value is None:
        return "factor value is unavailable"
    if value.price_date != as_of:
        return "price is stale or not point-in-time"
    if not value.price_adjusted_for_corporate_actions:
        return "price lacks corporate-action adjustment"
    return None


def _rank_group(
    group: Sequence[tuple[UniverseMember, PanelValue]],
    spec: RankingSpec,
    comparison_group: str,
    *,
    only: set[str],
) -> list[RankedMember]:
    ordered = sorted(
        group,
        key=lambda item: (item[1].value, item[0].instrument_id),
        reverse=spec.direction == "descending",
    )
    position = {member.instrument_id: index + 1 for index, (member, _) in enumerate(ordered)}
    size = len(ordered)
    result: list[RankedMember] = []
    for member, value in ordered:
        if member.instrument_id not in only:
            continue
        rank = position[member.instrument_id]
        quantile = min(spec.quantiles, ((rank - 1) * spec.quantiles) // size + 1)
        result.append(
            RankedMember(
                instrument_id=member.instrument_id,
                entity_id=member.entity_id,
                status=CheckStatus.PASSED,
                rank=rank,
                quantile=quantile,
                comparison_group=comparison_group,
                fact_ids=value.fact_ids,
            )
        )
    return result


def _first_tradable_day(spec: EventSpec, rows: Sequence[DailyReturn]) -> date | None:
    return next(
        (item.trading_day for item in rows if item.market_close_at >= spec.tradable_from), None
    )
