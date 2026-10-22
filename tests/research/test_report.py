"""Evidence lineage, display rounding, chart parity, and publication tests."""

from decimal import Decimal
from pathlib import Path

import pytest

from tests.research.s3_fixtures import NOW, make_observations, make_store, queue_latest, seed_series
from warroom.research.analyze import level_metric
from warroom.research.contracts import ChartPoint, ChartSeries, ChartSpec, Unit, ValueStatus
from warroom.research.report import (
    CodeResearchPipeline,
    PublicationValidationError,
    charts_from_metrics,
    format_decimal,
    validate_lineage,
)


def test_display_rounding_is_half_up_without_changing_metric_value() -> None:
    assert format_decimal(Decimal("1.005")) == "1.01"
    assert format_decimal(Decimal("-1.005")) == "-1.01"


def test_same_number_from_another_entity_is_rejected() -> None:
    us = make_observations(["100"], entity_id="US")
    kr = make_observations(["100"], entity_id="KR")
    metric = level_metric(us, metric_id="US:CPI:level", now=NOW)
    wrong = metric.model_copy(
        update={"input_fact_ids": (kr[0].fact_id,), "points": metric.points}
    )
    chart = charts_from_metrics((metric,), us, as_of=NOW)[0]

    with pytest.raises(PublicationValidationError, match="another entity"):
        validate_lineage((*us, *kr), (wrong,), (), (chart,))


def test_bad_chart_values_or_refs_are_rejected() -> None:
    observations = make_observations(["100", "101"])
    metric = level_metric(observations, metric_id="US:CPI:level", now=NOW)
    chart = charts_from_metrics((metric,), observations, as_of=NOW)[0]
    wrong_chart = ChartSpec(
        **{
            **chart.model_dump(),
            "chart_id": "chart:wrong",
            "metric_ids": ("missing-metric",),
            "series": (
                ChartSeries(
                    name="wrong",
                    metric_id="missing-metric",
                    points=(
                        ChartPoint(
                            x=observations[-1].period.instant,
                            value=Decimal("999"),
                            status=ValueStatus.OBSERVED,
                        ),
                    ),
                ),
            ),
        }
    )

    with pytest.raises(PublicationValidationError, match="exactly one"):
        validate_lineage(observations, (metric,), (), (wrong_chart,))


def test_pipeline_publishes_only_after_complete_atomic_artifacts(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    observations = seed_series(
        store,
        [str(100 + index) for index in range(14)],
        metric_id="CPI_INDEX",
        entity_id="US",
        unit=Unit.INDEX_POINTS,
    )
    _signal, job = queue_latest(store, observations, suffix="cpi")

    result_ref = CodeResearchPipeline(store, clock=lambda: NOW)(job)

    reports = store.list_reports()
    assert result_ref == f"{reports[0].report_id}@1"
    assert reports[0].fact_ids
    assert reports[0].chart_ids
    assert store.get_report_charts(reports[0].report_id)
    assert store.get_report_sources(reports[0].report_id)[0].rights_status == "test-public"

    assert CodeResearchPipeline(store, clock=lambda: NOW)(job) == result_ref
    assert len(store.list_reports()) == 1


def test_chart_uses_exact_metric_points_without_display_recalculation() -> None:
    observations = make_observations(["100.001", "100.009"])
    metric = level_metric(observations, metric_id="level", now=NOW)
    chart = charts_from_metrics((metric,), observations, as_of=NOW)[0]

    assert [point.value for point in chart.series[0].points] == [
        Decimal("100.001"),
        Decimal("100.009"),
    ]
