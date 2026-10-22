"""S4-B relation tests for transform guards, PIT lags, stability, and OOS."""

from datetime import UTC, date, datetime

import pytest

from warroom.research.contracts import CheckStatus
from warroom.research.relations import (
    RelationAnalysisError,
    RelationPoint,
    RelationSpec,
    estimate_relation,
    rolling_relation_metrics,
)
from warroom.research.report import charts_from_metrics


def monthly_points(
    series_id: str, values: list[float], *, availability_delay_days: int = 0
) -> list[RelationPoint]:
    result: list[RelationPoint] = []
    for index, value in enumerate(values):
        absolute = 2020 * 12 + index
        year, month = divmod(absolute, 12)
        period = date(year, month + 1, 1)
        result.append(
            RelationPoint(
                series_id=series_id,
                period=period,
                available_at=datetime(
                    year, month + 1, min(28, 2 + availability_delay_days), tzinfo=UTC
                ),
                value=value,
                frequency="monthly",
                fact_ids=(f"{series_id}:{index}",),
            )
        )
    return result


def test_level_common_trend_is_rejected_without_stationarity_review() -> None:
    with pytest.raises(ValueError, match="stationarity"):
        RelationSpec(
            relation_id="bad-level",
            x_series_id="x",
            y_series_id="y",
            economic_hypothesis="two trending levels",
            x_transform="level",
            y_transform="level",
            alignment="economic_period",
        )


def test_predictive_alignment_blocks_future_availability_and_requires_samples() -> None:
    x = monthly_points("x", [float(index) for index in range(8)], availability_delay_days=10)
    y = monthly_points("y", [float(index) for index in range(8)])
    spec = RelationSpec(
        relation_id="pit",
        x_series_id="x",
        y_series_id="y",
        economic_hypothesis="registered test",
        x_transform="difference",
        y_transform="difference",
        alignment="predictive_available_at",
        min_samples=3,
        rolling_window=3,
        train_size=3,
        test_size=2,
    )
    result = estimate_relation(x, y, spec)[0]
    assert result.status is CheckStatus.UNAVAILABLE
    assert result.sample_count == 0


def test_lag_stability_and_oos_are_reported_without_causal_claim() -> None:
    x_values = [float(index) for index in range(20)]
    y_values = [0.0] + [value * 2 for value in x_values[:-1]]
    spec = RelationSpec(
        relation_id="lag",
        x_series_id="x",
        y_series_id="y",
        economic_hypothesis="x precedes y by one reported month",
        x_transform="growth",
        y_transform="growth",
        alignment="economic_period",
        lags=(1,),
        min_samples=10,
        rolling_window=5,
        train_size=10,
        test_size=5,
        bootstrap_samples=100,
        block_length=3,
        seed=4,
    )
    result = estimate_relation(monthly_points("x", x_values), monthly_points("y", y_values), spec)[
        0
    ]
    assert result.status is CheckStatus.PASSED
    assert result.sample_count == 19
    assert result.slope is not None and result.slope > 1.9
    assert result.bootstrap_ci is not None
    assert result.oos is not None and result.oos.improves_baseline
    assert any("인과관계" in caveat for caveat in result.caveats)


def test_gap_is_not_forward_filled_for_lag_alignment() -> None:
    x = monthly_points("x", [1, 2, 3, 4, 5, 6])
    y = monthly_points("y", [1, 2, 3, 4, 5, 6])
    x.pop(2)
    spec = RelationSpec(
        relation_id="gap",
        x_series_id="x",
        y_series_id="y",
        economic_hypothesis="gap test",
        x_transform="difference",
        y_transform="difference",
        alignment="economic_period",
        lags=(1,),
        min_samples=3,
        rolling_window=3,
        train_size=3,
        test_size=1,
    )
    result = estimate_relation(x, y, spec)[0]
    assert result.sample_count == 4
    assert result.status is CheckStatus.PASSED

    with pytest.raises(RelationAnalysisError, match="same declared frequency"):
        estimate_relation(
            monthly_points("x", [1, 2, 3]),
            [
                RelationPoint(
                    series_id="y",
                    period=date(2020, 1, 1),
                    available_at=datetime(2020, 1, 1, tzinfo=UTC),
                    value=1,
                    frequency="daily",
                    fact_ids=("y",),
                )
            ],
            spec,
        )


def test_rolling_relation_metric_is_chart_ready_and_keeps_all_input_fact_ids() -> None:
    x = monthly_points("x", [float(index) for index in range(8)])
    y = monthly_points("y", [float(index * 2) for index in range(8)])
    spec = RelationSpec(
        relation_id="chart",
        x_series_id="x",
        y_series_id="y",
        economic_hypothesis="registered chart test",
        x_transform="growth",
        y_transform="growth",
        alignment="economic_period",
        rolling_window=3,
        min_samples=3,
        train_size=3,
        test_size=1,
    )
    metric = rolling_relation_metrics(
        x, y, spec, calculated_at=datetime(2026, 9, 18, tzinfo=UTC)
    )[0]
    assert metric.points and metric.input_fact_ids[0] == "x:0"
    chart = charts_from_metrics(
        (metric,), as_of=datetime(2026, 9, 18, tzinfo=UTC), source_ids=("fixture",)
    )[0]
    assert chart.chart_type == "line"
    assert len(chart.series[0].points) == 6
