"""Live-shaped worker wiring without a KRX dependency or synthetic live fallback."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from _pytest.monkeypatch import MonkeyPatch
from fastapi.testclient import TestClient

import warroom.research.analyze as analyze
from apps.api.main import create_app
from warroom.research.analyze import build_standard_metrics
from warroom.research.collect import (
    CollectionResult,
    CollectionStatus,
    HttpRequest,
    HttpResponse,
    SourceConfig,
    collect_fred,
    collect_source,
    load_source_configs,
)
from warroom.research.contracts import SourceHealthStatus
from warroom.research.report import CodeResearchPipeline
from warroom.research.runtime import (
    create_research_worker,
    queue_existing_baselines,
    queue_stale_formula_reports,
)
from warroom.research.store import ResearchStore
from warroom.research.worker import ResearchWorker

NOW = datetime(2026, 9, 26, 9, tzinfo=UTC)


def _bls_response(request: HttpRequest) -> HttpResponse:
    series_id = request.url.rsplit("/", 1)[-1]
    data = [
        {
            "year": str(2025 + month // 12),
            "period": f"M{month % 12 + 1:02d}",
            "value": "-" if month == 9 else str(100 + month),
        }
        for month in range(15)
    ]
    return HttpResponse(
        200,
        json.dumps(
            {
                "status": "REQUEST_SUCCEEDED",
                "message": [],
                "Results": {"series": [{"seriesID": series_id, "data": data}]},
            }
        ).encode(),
        {},
    )


def _drain(worker: ResearchWorker, store: ResearchStore) -> None:
    for _ in range(100):
        worker.tick()
        if not worker.in_flight_sources and not worker.in_flight_jobs and store.queue_length() == 0:
            return
        time.sleep(0.02)
    raise AssertionError("Research worker did not drain")


def test_non_krx_worker_collects_and_publishes_sourced_report(tmp_path: Path) -> None:
    configs = load_source_configs()
    store = ResearchStore(tmp_path / "research.sqlite")
    requested: list[str] = []

    def requester(request: HttpRequest) -> HttpResponse:
        requested.append(request.url)
        return _bls_response(request)

    worker = create_research_worker(
        store=store,
        sources={name: configs[name] for name in ("BLS", "KRX")},
        clock=lambda: NOW,
        requester=requester,
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()

    assert len(requested) == 2
    assert all("bls.gov" in url for url in requested)
    assert store.get_source_health("BLS").status is SourceHealthStatus.HEALTHY
    assert store.get_source_health("KRX").status is SourceHealthStatus.DISABLED
    reports = store.list_reports()
    assert len(reports) == 1
    report = reports[0]
    assert report.source_ids == ("BLS",)
    assert report.signal_id.startswith("signal:baseline:")
    assert report.raw_hashes
    assert store.get_report_charts(report.report_id)
    assert all(store.get_raw(raw_hash) for raw_hash in report.raw_hashes)

    app = create_app(
        database_path=tmp_path / "metadata.sqlite3",
        research_database_path=store.database_path,
        artifact_root=tmp_path / "artifacts",
        autonomous_research=True,
    )
    response = TestClient(app).get("/api/reports")
    assert response.status_code == 200
    assert response.json()[0]["report_id"] == report.report_id


def test_unavailable_fred_does_not_block_bls_report(tmp_path: Path) -> None:
    configs = load_source_configs()
    store = ResearchStore(tmp_path / "research.sqlite")

    def requester(request: HttpRequest) -> HttpResponse:
        if "bls.gov" in request.url:
            return _bls_response(request)
        assert "api.stlouisfed.org" in request.url
        return HttpResponse(401, b'{"error":"unauthorized"}', {})

    worker = create_research_worker(
        store=store,
        sources={name: configs[name] for name in ("BLS", "FRED", "KRX")},
        clock=lambda: NOW,
        requester=requester,
        credentials={"FRED_API_KEY": "fixture-secret"},
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()

    assert store.get_source_health("FRED").status is SourceHealthStatus.FAILED
    assert store.get_source_health("BLS").status is SourceHealthStatus.HEALTHY
    assert store.get_source_health("KRX").status is SourceHealthStatus.DISABLED
    assert [report.source_ids for report in store.list_reports()] == [("BLS",)]


def test_previously_collected_facts_get_one_baseline_report(tmp_path: Path) -> None:
    config = load_source_configs()["BLS"]
    store = ResearchStore(tmp_path / "research.sqlite")
    result = collect_source(config, store=store, requester=_bls_response, clock=lambda: NOW)
    assert result.status is CollectionStatus.SUCCESS
    assert queue_existing_baselines(store, {"BLS": config}, now=NOW) == 1
    assert queue_existing_baselines(store, {"BLS": config}, now=NOW) == 0

    worker = create_research_worker(
        store=store, sources={"BLS": config}, clock=lambda: NOW, requester=_bls_response
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()
    assert len(store.list_reports()) == 1


def test_transient_connection_error_is_retried(tmp_path: Path) -> None:
    config = load_source_configs()["BLS"]
    attempts = 0

    def requester(request: HttpRequest) -> HttpResponse:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise ConnectionError("transient fixture failure")
        return _bls_response(request)

    result = collect_source(
        config,
        store=ResearchStore(tmp_path / "research.sqlite"),
        requester=requester,
        clock=lambda: NOW,
        sleeper=lambda _delay: None,
    )
    assert result.status is CollectionStatus.SUCCESS
    assert result.attempts == 3


def test_worker_job_cutoff_never_precedes_collected_fact(tmp_path: Path) -> None:
    config = load_source_configs()["BLS"]
    store = ResearchStore(tmp_path / "research.sqlite")

    def clock() -> datetime:
        name = threading.current_thread().name
        if name.startswith("research-collect"):
            return NOW + timedelta(seconds=1)
        if name.startswith("research-job"):
            return NOW + timedelta(seconds=2)
        return NOW

    worker = create_research_worker(
        store=store, sources={"BLS": config}, clock=clock, requester=_bls_response
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()
    report = store.list_reports()[0]
    signal = store.get_signal(report.signal_id)
    assert signal is not None
    trigger = store.get_facts_by_ids(signal.fact_ids)[0]
    job = store.get_job(report.job_id)
    assert job is not None
    assert job.created_at >= trigger.retrieved_at


def test_fred_worker_report_uses_market_change_not_monthly_growth(tmp_path: Path) -> None:
    config = load_source_configs()["FRED"]
    config = config.model_copy(update={"series": (config.series[0],)})
    store = ResearchStore(tmp_path / "research.sqlite")
    values = ("3.70", "3.71", ".", "3.73", "3.74", "3.75")

    def requester(_request: HttpRequest) -> HttpResponse:
        return HttpResponse(
            200,
            json.dumps(
                {
                    "count": len(values),
                    "offset": 0,
                    "limit": 1000,
                    "observations": [
                        {
                            "date": f"2026-09-{day:02d}",
                            "realtime_start": "2026-09-25",
                            "realtime_end": "9999-12-31",
                            "value": value,
                        }
                        for day, value in enumerate(values, start=18)
                    ],
                }
            ).encode(),
            {},
        )

    worker = create_research_worker(
        store=store,
        sources={"FRED": config},
        clock=lambda: NOW,
        requester=requester,
        credentials={"FRED_API_KEY": "fixture-secret"},
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()
    report = store.list_reports()[0]
    assert report.source_ids == ("FRED",)
    assert any("bp" in section.body for section in report.sections)
    assert not any(":mom:" in reason for reason in report.partial_reasons)
    assert any("unobserved FRED dates" in reason for reason in report.partial_reasons)
    assert len(store.get_report_charts(report.report_id)) == 4


def test_formula_upgrade_publishes_corrected_version(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    config = load_source_configs()["BLS"]
    store = ResearchStore(tmp_path / "research.sqlite")
    with monkeypatch.context() as patch:
        patch.setattr(analyze, "FORMULA_VERSION", "s3-v1")
        worker = create_research_worker(
            store=store, sources={"BLS": config}, clock=lambda: NOW, requester=_bls_response
        )
        try:
            _drain(worker, store)
        finally:
            worker.close()
    original = store.list_reports()[0]
    assert {item.formula_version for item in store.get_report_metrics(original.report_id)} == {
        "s3-v1"
    }
    assert queue_stale_formula_reports(
        store, {"BLS": config}, now=NOW + timedelta(seconds=1)
    ) == 1
    assert queue_stale_formula_reports(
        store, {"BLS": config}, now=NOW + timedelta(seconds=1)
    ) == 0

    worker = ResearchWorker(
        worker_id="formula-refresh",
        store=store,
        sources={},
        source_runner=_no_collection,
        detector=lambda _result, _now: [],
        clock=lambda: NOW + timedelta(seconds=2),
        job_handler=CodeResearchPipeline(store, clock=lambda: NOW + timedelta(seconds=2)),
    )
    try:
        _drain(worker, store)
    finally:
        worker.close()
    corrected = store.get_report(original.report_id)
    assert corrected is not None
    assert corrected.version == 2
    assert corrected.corrected_from == f"{original.report_id}@1"
    assert {item.formula_version for item in store.get_report_metrics(corrected.report_id)} == {
        "s3-v2"
    }
    assert queue_existing_baselines(store, {"BLS": config}, now=NOW + timedelta(seconds=3)) == 0


def _no_collection(_config: SourceConfig) -> CollectionResult:
    raise AssertionError("No source collection is expected during formula refresh")


def test_fred_config_bounds_history_without_losing_realtime_metadata(tmp_path: Path) -> None:
    config = load_source_configs()["FRED"]
    assert config.series
    assert all(series.provider_options["start_period"] == "2025-01-01" for series in config.series)
    config = config.model_copy(update={"series": (config.series[0],)})
    requested: list[str] = []

    def requester(request: HttpRequest) -> HttpResponse:
        requested.append(request.url)
        return HttpResponse(
            200,
            json.dumps(
                {
                    "count": 4,
                    "offset": 0,
                    "limit": 1000,
                    "observations": [
                        {
                            "date": "2026-09-21",
                            "realtime_start": "2026-09-25",
                            "realtime_end": "9999-12-31",
                            "value": "3.70",
                        },
                        {
                            "date": "2026-09-22",
                            "realtime_start": "2026-09-25",
                            "realtime_end": "9999-12-31",
                            "value": ".",
                        },
                        {
                            "date": "2026-09-23",
                            "realtime_start": "2026-09-25",
                            "realtime_end": "9999-12-31",
                            "value": "3.72",
                        },
                        {
                            "date": "2026-09-24",
                            "realtime_start": "2026-09-25",
                            "realtime_end": "9999-12-31",
                            "value": "3.75",
                        }
                    ],
                }
            ).encode(),
            {},
        )

    result = collect_fred(
        config,
        api_key="fixture-secret",
        store=ResearchStore(tmp_path / "research.sqlite"),
        requester=requester,
        clock=lambda: NOW,
    )
    assert len(result.facts) == 4
    params = parse_qs(urlparse(requested[0]).query)
    assert params["observation_start"] == ["2025-01-01"]
    assert params["realtime_start"] == ["2025-01-01"]
    assert params["realtime_end"] == ["2026-09-26"]
    assert "fixture-secret" not in str(result.source_records[0].source_url)
    metrics, partial_reasons = build_standard_metrics(result.facts, now=NOW)
    level = next(metric for metric in metrics if metric.transformation == "level")
    assert len(level.points) == 3
    daily_change = next(metric for metric in metrics if metric.transformation == "daily_change")
    assert daily_change.value == 3
    assert daily_change.unit.value == "basis_points"
    assert all("mom" not in reason for reason in partial_reasons)
    assert any("unobserved FRED dates" in reason for reason in partial_reasons)
