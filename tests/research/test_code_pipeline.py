"""Two-signal autonomous code-only publication tests."""

from pathlib import Path

from tests.research.s3_fixtures import NOW, make_store, queue_latest, seed_series
from warroom.research.contracts import Unit
from warroom.research.report import CodeResearchPipeline


def test_two_distinct_signals_reach_raw_metrics_charts_and_publication_without_llm(
    tmp_path: Path,
) -> None:
    store = make_store(tmp_path)
    cpi = seed_series(
        store,
        [str(100 + index) for index in range(14)],
        metric_id="CPI_INDEX",
        entity_id="US_CPI",
        unit=Unit.INDEX_POINTS,
        source_id="BLS",
    )
    long_rates = seed_series(
        store,
        ["4.20", "4.25", "4.30", "4.35", "4.40"],
        metric_id="DGS10",
        entity_id="US_TREASURY_10Y",
        unit=Unit.PERCENT,
        source_id="FRED",
    )
    seed_series(
        store,
        ["4.50", "4.45", "4.40", "4.35", "4.30"],
        metric_id="DGS2",
        entity_id="US_TREASURY_2Y",
        unit=Unit.PERCENT,
        source_id="FRED",
    )
    seed_series(
        store,
        ["0.30", "0.20", "0.10", "0.00", "0.10"],
        metric_id="SPREAD_10Y_2Y",
        entity_id="US_TREASURY_CURVE",
        unit=Unit.PERCENT,
        source_id="FRED",
    )
    _cpi_signal, cpi_job = queue_latest(store, cpi, suffix="cpi-e2e")
    _rate_signal, rate_job = queue_latest(store, long_rates, suffix="rates-e2e")
    pipeline = CodeResearchPipeline(store, clock=lambda: NOW)

    cpi_ref = pipeline(cpi_job)
    rate_ref = pipeline(rate_job)

    reports = store.list_reports()
    assert len(reports) == 2
    assert {cpi_ref, rate_ref} == {f"{item.report_id}@{item.version}" for item in reports}
    rate_report = next(item for item in reports if item.signal_id == "signal:rates-e2e")
    rate_charts = store.get_report_charts(rate_report.report_id)
    spread = next(item for item in rate_charts if "yield_spread" in item.metric_ids[0])
    assert spread.unit is Unit.BASIS_POINTS
    assert spread.zero_line is True
    assert spread.series[0].points[-1].value == 10
    assert all(item.source_ids for item in reports)
