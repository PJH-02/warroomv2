"""Raw object, transaction, concurrency, and legacy storage tests."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from warroom.models.session import Session
from warroom.research.contracts import (
    Artifact,
    Job,
    JobStatus,
    Observation,
    PeriodKind,
    ReportingPeriod,
    SourceRecord,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.store import ResearchStore, WatermarkAdvance
from warroom.storage.sqlite_store import SQLiteStore

TIME = datetime(2026, 9, 17, 1, 0, tzinfo=UTC)


def make_source(store: ResearchStore, *, record_id: str = "source-1") -> SourceRecord:
    return store.put_raw(
        b'{"series":"CPI","value":319.1}',
        source_id="FRED",
        natural_key="CPIAUCSL|2026-08-01",
        source_url="https://example.test/series?api_key=secret&series=CPIAUCSL",
        provider_locator="CPIAUCSL",
        rights_status="public",
        retrieved_at=TIME,
        source_record_id=record_id,
    )


def make_observation(source: SourceRecord, **changes: object) -> Observation:
    values: dict[str, object] = {
        "fact_id": "obs-1",
        "source_record_id": source.source_record_id,
        "source_id": "FRED",
        "provider_natural_key": "CPIAUCSL",
        "entity_id": "US",
        "metric_id": "CPI_INDEX",
        "period": ReportingPeriod(kind=PeriodKind.INSTANT, instant=date(2026, 8, 1)),
        "value": Decimal("319.1"),
        "unit": Unit.INDEX_POINTS,
        "value_status": ValueStatus.OBSERVED,
        "seasonal_adjustment": "SA",
        "available_at": TIME,
        "available_time_precision": TimePrecision.TIMESTAMP,
        "retrieved_at": TIME,
        "raw_hash": source.raw_hash,
    }
    values.update(changes)
    return Observation(**values)


def test_raw_bytes_deduplicate_gzip_roundtrip_and_redact_manifest(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    first = make_source(store, record_id="source-1")
    second = store.put_raw(
        b'{"series":"CPI","value":319.1}',
        source_id="FRED",
        natural_key="CPIAUCSL|2026-08-01|retry",
        source_url="https://example.test/series?token=secret&series=CPIAUCSL",
        provider_locator="CPIAUCSL",
        rights_status="public",
        retrieved_at=TIME + timedelta(minutes=1),
        source_record_id="source-2",
    )

    assert first.source_record_id != second.source_record_id
    assert store.get_raw(second.raw_hash) == b'{"series":"CPI","value":319.1}'
    usage = store.storage_usage()
    assert usage.object_count == 1
    assert "secret" not in second.source_url.unicode_string()


def test_append_is_idempotent_and_only_advances_watermark_on_success(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store)
    fact = make_observation(source)
    first_watermark = WatermarkAdvance("FRED", "cursor-1", TIME)

    assert store.append_facts([fact], watermark=first_watermark) == 1
    assert store.append_facts([fact], watermark=first_watermark) == 0
    assert store.get_watermark("FRED") == first_watermark

    invalid = make_observation(
        source.model_copy(update={"source_record_id": "missing-source"}),
        fact_id="obs-invalid",
    )
    with pytest.raises(Exception):
        store.append_facts(
            [invalid],
            watermark=WatermarkAdvance("FRED", "cursor-2", TIME + timedelta(minutes=1)),
        )
    assert store.get_watermark("FRED") == first_watermark


def test_short_writer_completes_while_reader_uses_own_connection(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store)

    def read_repeatedly() -> int:
        for _ in range(30):
            store.select_facts(metric_id="CPI_INDEX")
        return 30

    with ThreadPoolExecutor(max_workers=2) as executor:
        reader = executor.submit(read_repeatedly)
        assert store.append_facts([make_observation(source)]) == 1
        assert reader.result(timeout=5) == 30


def test_snapshot_artifact_and_active_job_pin_referenced_raw_objects(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store)
    store.append_facts([make_observation(source)])
    snapshot = store.save_snapshot(
        "snapshot-1",
        raw_hashes=(source.raw_hash,),
        fact_ids=("obs-1",),
        created_at=TIME,
    )
    correction_source = make_source(store, record_id="source-correction")
    correction = make_observation(
        correction_source,
        fact_id="obs-correction",
        value=Decimal("319.4"),
        available_at=TIME + timedelta(days=1),
        retrieved_at=TIME + timedelta(days=1),
    )
    store.append_facts([correction])
    assert store.get_snapshot("snapshot-1") == snapshot
    artifact = Artifact(
        artifact_id="report-1",
        kind="report",
        created_at=TIME,
        payload_ref="reports/report-1.md",
        raw_hashes=(source.raw_hash,),
        fact_ids=("obs-1",),
    )
    store.save_artifact(artifact)
    job = Job(
        job_id="job-1",
        step="report",
        status=JobStatus.RUNNING,
        attempt=1,
        created_at=TIME,
        updated_at=TIME,
        raw_hashes=(source.raw_hash,),
    )
    assert store.save_job(job) == job
    assert store.get_job("job-1") == job
    assert store.pinned_raw_hashes() == {source.raw_hash}


def test_research_schema_migration_keeps_legacy_sqlite_sessions_readable(tmp_path: Path) -> None:
    database_path = tmp_path / "shared.sqlite"
    legacy_store = SQLiteStore(database_path)
    legacy_session = Session(session_id="legacy-1", room_id="room", created_at=TIME)
    legacy_store.create_session(legacy_session)

    ResearchStore(database_path)

    assert legacy_store.get_session("legacy-1") == legacy_session
