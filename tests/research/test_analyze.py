"""Independent hand calculations and economic precondition tests for S3."""

import math
from datetime import timedelta
from decimal import Decimal

import pytest

from tests.research.s3_fixtures import NOW, make_observations
from warroom.research.analyze import (
    AnalysisUnavailable,
    annualized_three_month_metric,
    build_standard_metrics,
    findings_from_metrics,
    growth_metric,
    log_yoy_base_effect,
    yield_spread_metric,
)
from warroom.research.contracts import Unit


def test_growth_annualization_and_log_base_effect_match_hand_calculation() -> None:
    observations = make_observations(
        [
            "100",
            "101",
            "102",
            "103",
            "104",
            "105",
            "106",
            "107",
            "108",
            "109",
            "110",
            "111",
            "112",
            "114",
        ]
    )

    mom = growth_metric(observations, periods=1, metric_id="mom", now=NOW)
    yoy = growth_metric(observations, periods=12, metric_id="yoy", now=NOW)
    annualized = annualized_three_month_metric(observations, metric_id="ann3", now=NOW)
    base = log_yoy_base_effect(observations, metric_id="base", now=NOW)

    assert mom.value == (Decimal("114") / Decimal("112") - 1) * 100
    assert yoy.points[0].value == Decimal("12")
    assert annualized.value == ((Decimal("114") / Decimal("110")) ** 4 - 1) * 100
    expected_log_change = Decimal(str(100 * (math.log(114 / 101) - math.log(112 / 100))))
    actual_log_change = sum(point.value for point in base.points if point.value is not None)
    assert abs(actual_log_change - expected_log_change) < Decimal("0.000001")


def test_yield_spread_converts_percentage_points_to_basis_points() -> None:
    long_rates = make_observations(["4.25", "4.40"], metric_id="DGS10", unit=Unit.PERCENT)
    short_rates = make_observations(["4.50", "4.35"], metric_id="DGS2", unit=Unit.PERCENT)

    spread = yield_spread_metric(long_rates, short_rates, metric_id="spread", now=NOW)

    assert [point.value for point in spread.points] == [Decimal("-25.00"), Decimal("5.00")]
    assert spread.unit is Unit.BASIS_POINTS


def test_invalid_unit_history_zero_negative_gap_and_future_data_are_blocked() -> None:
    with pytest.raises(AnalysisUnavailable, match="positive denominator"):
        growth_metric(make_observations(["0", "1"]), periods=1, metric_id="bad", now=NOW)
    with pytest.raises(AnalysisUnavailable, match="positive levels"):
        annualized_three_month_metric(
            make_observations(["100", "99", "98", "-1"]), metric_id="bad", now=NOW
        )
    mixed = make_observations(["100", "101"])
    mixed[1] = mixed[1].model_copy(update={"unit": Unit.PERCENT})
    with pytest.raises(AnalysisUnavailable, match="mixes units"):
        growth_metric(mixed, periods=1, metric_id="bad", now=NOW)
    gap = make_observations(["100", "101"])
    gap[1] = gap[1].model_copy(
        update={
            "period": gap[1].period.model_copy(
                update={"instant": gap[1].period.instant.replace(month=3)}
            )
        }
    )
    with pytest.raises(AnalysisUnavailable, match="contiguous"):
        growth_metric(gap, periods=1, metric_id="bad", now=NOW)
    future = make_observations(["100", "101"], retrieved_at=NOW + timedelta(days=1))
    with pytest.raises(AnalysisUnavailable, match="after the analysis cutoff"):
        growth_metric(future, periods=1, metric_id="bad", now=NOW)


def test_three_month_annualization_rejects_nsa_or_mixed_adjustment() -> None:
    with pytest.raises(AnalysisUnavailable, match="requires one SA series"):
        annualized_three_month_metric(
            make_observations(["100", "101", "102", "103"], adjustment="NSA"),
            metric_id="bad",
            now=NOW,
        )


def test_findings_cover_acceleration_base_effect_persistence_breadth_and_range() -> None:
    first = make_observations([str(100 + index) for index in range(14)], metric_id="CPI_SA")
    second = make_observations(
        [str(200 + index * 2) for index in range(14)], metric_id="CORE_CPI_SA"
    )
    metrics, _partial = build_standard_metrics((*first, *second), now=NOW)

    findings = findings_from_metrics(metrics, now=NOW)
    finding_types = {item.finding_type for item in findings}

    assert {
        "acceleration",
        "base_effect",
        "persistence",
        "breadth",
        "historical_range",
    }.issubset(finding_types)
    assert all("매매 추천" in item.caveat for item in findings)
