"""Read-only research report API, version, partial state, and legacy compatibility tests."""

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from tests.research.s3_fixtures import NOW, make_store, queue_latest, seed_series
from warroom.models.session import Session
from warroom.research.contracts import SignalEvent, SourceHealth, SourceHealthStatus, Unit
from warroom.research.detect import queue_signal
from warroom.research.report import CodeResearchPipeline
from warroom.storage import SQLiteStore


def test_report_detail_chart_sources_status_and_llm_bypass_guard(tmp_path: Path) -> None:
    database_path = tmp_path / "shared.sqlite"
    store = make_store(tmp_path)
    assert store.database_path == database_path.parent / "research.sqlite"
    observations = seed_series(
        store,
        [str(100 + index) for index in range(5)],
        metric_id="CPI_INDEX",
        entity_id="US",
        unit=Unit.INDEX_POINTS,
    )
    _signal, job = queue_latest(store, observations, suffix="api")
    pipeline = CodeResearchPipeline(store, clock=lambda: NOW)
    pipeline(job)
    corrected_signal = SignalEvent(
        signal_id="signal:api-correction",
        issue_id="issue:api",
        source_id="BLS",
        signal_type="official_revision",
        observed_at=NOW,
        detected_at=NOW,
        detector_id="fixture-detector",
        detector_version="v1",
        dedupe_key="dedupe:api-correction",
        priority_reason="official correction",
        fact_ids=(observations[-1].fact_id,),
        raw_hashes=(observations[-1].raw_hash,),
        severity=3,
        revision_of="signal:api",
    )
    assert queue_signal(store, corrected_signal, now=NOW)
    correction_job = store.get_job("research:signal:api-correction")
    assert correction_job is not None
    pipeline(correction_job)
    store.save_source_health(
        SourceHealth(
            source_id="BLS",
            status=SourceHealthStatus.HEALTHY,
            last_attempt_at=NOW,
            last_success_at=NOW,
            next_due_at=NOW,
            queue_length=0,
        )
    )
    legacy_store = SQLiteStore(database_path)
    legacy_store.create_session(Session(session_id="legacy-s3", room_id="room", created_at=NOW))
    app = create_app(
        database_path=database_path,
        research_database_path=store.database_path,
        artifact_root=tmp_path / "artifacts",
        autonomous_research=True,
    )
    client = TestClient(app)

    feed = client.get("/api/reports")
    assert feed.status_code == 200
    report = feed.json()[0]
    report_id = report["report_id"]
    assert report["version"] == 2
    assert report["status"] == "corrected"
    assert report["partial_reasons"]
    assert client.get(f"/api/reports/{report_id}").json()["version"] == 2
    original = client.get(f"/api/reports/{report_id}?version=1")
    assert original.status_code == 200
    assert original.json()["status"] == "partial"
    assert client.get(f"/api/reports/{report_id}/charts").json()[0]["series"]
    source = client.get(f"/api/reports/{report_id}/sources").json()[0]
    assert source["source_id"] == "BLS"
    assert source["export_allowed"] is True
    status = client.get("/api/research/status").json()
    assert status["sources"][0]["status"] == "healthy"

    legacy = client.get("/api/sessions/legacy-s3")
    assert legacy.status_code == 200
    blocked = client.post("/api/analyst-runs", json={})
    assert blocked.status_code == 409
    assert blocked.json()["detail"]["error_code"] == "autonomous_research_read_only"
