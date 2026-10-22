"""S4-C PIT universe, ranking, turnover, and event-time tests."""

from datetime import UTC, date, datetime
from decimal import Decimal

from warroom.research.contracts import CheckStatus, ValueStatus
from warroom.research.panels import (
    DailyReturn,
    EventSpec,
    PanelValue,
    RankingSpec,
    UniverseMember,
    calculate_turnover,
    event_window_metrics,
    rank_universe,
    ranking_metrics,
    study_event,
)
from warroom.research.report import charts_from_metrics

AS_OF = date(2026, 9, 18)


def member(
    instrument_id: str, *, listed: bool = True, sector: str | None = "tech"
) -> UniverseMember:
    return UniverseMember(
        instrument_id=instrument_id,
        entity_id=f"entity:{instrument_id}",
        as_of=AS_OF,
        listed=listed,
        security_type="common",
        sector_id=sector,
        delisted_on=None if listed else AS_OF,
    )


def panel_value(instrument_id: str, value: str | None, *, fresh: bool = True) -> PanelValue:
    return PanelValue(
        instrument_id=instrument_id,
        as_of=AS_OF,
        factor_id="value",
        value=None if value is None else Decimal(value),
        value_status=ValueStatus.MISSING if value is None else ValueStatus.OBSERVED,
        price_date=AS_OF if fresh else date(2026, 9, 17),
        price_adjusted_for_corporate_actions=True,
        fact_ids=(f"fact:{instrument_id}",),
    )


def test_ranking_preserves_delisted_stale_and_missing_as_exclusions() -> None:
    universe = (member("A"), member("B"), member("C", listed=False), member("D"), member("E"))
    values = (
        panel_value("A", "1"),
        panel_value("B", "2"),
        panel_value("C", "3"),
        panel_value("D", None),
        panel_value("E", "5", fresh=False),
    )
    spec = RankingSpec(
        factor_id="value",
        as_of=AS_OF,
        direction="ascending",
        quantiles=2,
        minimum_universe=2,
        sector_neutral=True,
        minimum_sector_size=3,
    )
    result = rank_universe(universe, values, spec)
    assert result.status is CheckStatus.PASSED
    passing = [item for item in result.members if item.status is CheckStatus.PASSED]
    assert [(item.instrument_id, item.rank, item.quantile) for item in passing] == [
        ("A", 1, 1),
        ("B", 2, 2),
    ]
    assert {item.reason for item in result.members if item.status is CheckStatus.UNAVAILABLE} == {
        "not listed at formation",
        "factor value is unavailable",
        "price is stale or not point-in-time",
    }


def test_minimum_coverage_turnover_and_cost_sensitivity_are_explicit() -> None:
    result = rank_universe(
        (member("A"), member("B")),
        (panel_value("A", "1"), panel_value("B", "2")),
        RankingSpec(factor_id="value", as_of=AS_OF, direction="descending", minimum_universe=3),
    )
    assert result.status is CheckStatus.UNAVAILABLE
    turnover = calculate_turnover(
        {"A": Decimal("0.6"), "B": Decimal("0.4")},
        {"A": Decimal("0.5"), "B": Decimal("0.5")},
        cost_bps=Decimal("10"),
    )
    assert turnover.turnover == Decimal("0.2")
    assert turnover.estimated_cost == Decimal("0.0002")
    assert "실현 수익" in turnover.caveat


def test_event_uses_next_tradable_close_and_marks_overlap() -> None:
    spec = EventSpec(
        event_id="earnings",
        instrument_id="A",
        tradable_from=datetime(2026, 9, 18, 18, 30, tzinfo=UTC),
        benchmark_id="KOSPI",
        window_before=0,
        window_after=1,
    )
    other = EventSpec(
        event_id="guidance",
        instrument_id="A",
        tradable_from=datetime(2026, 9, 20, 8, tzinfo=UTC),
        benchmark_id="KOSPI",
        window_before=0,
        window_after=1,
    )
    returns = (
        DailyReturn(
            instrument_id="A",
            trading_day=date(2026, 9, 18),
            market_close_at=datetime(2026, 9, 18, 15, 30, tzinfo=UTC),
            total_return=Decimal("0.1"),
            benchmark_return=Decimal("0"),
            adjusted_for_corporate_actions=True,
            value_status=ValueStatus.OBSERVED,
            fact_ids=("r18",),
        ),
        DailyReturn(
            instrument_id="A",
            trading_day=date(2026, 9, 19),
            market_close_at=datetime(2026, 9, 19, 15, 30, tzinfo=UTC),
            total_return=Decimal("0.02"),
            benchmark_return=Decimal("0.01"),
            adjusted_for_corporate_actions=True,
            value_status=ValueStatus.OBSERVED,
            fact_ids=("r19",),
        ),
        DailyReturn(
            instrument_id="A",
            trading_day=date(2026, 9, 20),
            market_close_at=datetime(2026, 9, 20, 15, 30, tzinfo=UTC),
            total_return=Decimal("0.03"),
            benchmark_return=Decimal("0.01"),
            adjusted_for_corporate_actions=True,
            value_status=ValueStatus.OBSERVED,
            fact_ids=("r20",),
        ),
    )
    result = study_event(spec, returns, all_events=(spec, other))
    assert result.status is CheckStatus.PASSED
    assert result.trade_date == date(2026, 9, 19)
    assert result.cumulative_return == Decimal("0.05")
    assert result.cumulative_abnormal_return == Decimal("0.03")
    assert result.overlapping_event_ids == ("guidance",)

    metrics = event_window_metrics(result, calculated_at=datetime(2026, 9, 21, tzinfo=UTC))
    charts = charts_from_metrics(
        metrics,
        as_of=datetime(2026, 9, 21, tzinfo=UTC),
        source_ids=("fixture",),
    )
    assert [chart.chart_type for chart in charts] == ["line", "line"]
    assert charts[0].series[0].points[0].value == Decimal("0.05")


def test_rank_chart_carries_pit_value_lineage_without_including_exclusions() -> None:
    result = rank_universe(
        (member("A"), member("B"), member("C", listed=False)),
        (panel_value("A", "1"), panel_value("B", "2"), panel_value("C", "3")),
        RankingSpec(factor_id="value", as_of=AS_OF, direction="ascending", minimum_universe=2),
    )
    metrics = ranking_metrics(result, calculated_at=datetime(2026, 9, 19, tzinfo=UTC))
    assert metrics[0].input_fact_ids == ("fact:A", "fact:B")
    chart = charts_from_metrics(
        metrics, as_of=datetime(2026, 9, 19, tzinfo=UTC), source_ids=("fixture",)
    )[0]
    assert chart.chart_type == "bar"
    assert len(chart.series[0].points) == 2
