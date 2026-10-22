"""Shared deterministic fixtures for S3 analysis and publication tests."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

from warroom.research.contracts import (
    Job,
    Observation,
    PeriodKind,
    ReportingPeriod,
    SignalEvent,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.detect import queue_signal
from warroom.research.store import ResearchStore

NOW = datetime(2026, 9, 17, 12, 0, tzinfo=UTC)


def month_date(start_year: int, start_month: int, offset: int) -> date:
    absolute = start_year * 12 + start_month - 1 + offset
    return date(absolute // 12, absolute % 12 + 1, 1)


def make_observations(
    values: list[str],
    *,
    metric_id: str = "CPI_INDEX",
    entity_id: str = "US",
    unit: Unit = Unit.INDEX_POINTS,
    adjustment: str = "SA",
    source_id: str = "BLS",
    retrieved_at: datetime = NOW,
) -> list[Observation]:
    raw_hash = "a" * 64
    return [
        Observation(
            fact_id=f"{entity_id}:{metric_id}:{index}",
            source_record_id=f"source:{entity_id}:{metric_id}",
            source_id=source_id,
            provider_natural_key=metric_id,
            entity_id=entity_id,
            metric_id=metric_id,
            period=ReportingPeriod(
                kind=PeriodKind.INSTANT,
                instant=month_date(2025, 1, index),
            ),
            value=Decimal(value),
            unit=unit,
            value_status=ValueStatus.OBSERVED,
            seasonal_adjustment=adjustment,
            published_at=month_date(2025, 1, index),
            published_time_precision=TimePrecision.DATE,
            available_at=month_date(2025, 1, index),
            available_time_precision=TimePrecision.DATE,
            retrieved_at=retrieved_at,
            raw_hash=raw_hash,
        )
        for index, value in enumerate(values)
    ]


def seed_series(
    store: ResearchStore,
    values: list[str],
    *,
    metric_id: str,
    entity_id: str,
    unit: Unit,
    adjustment: str = "SA",
    source_id: str = "BLS",
    retrieved_at: datetime = NOW,
) -> list[Observation]:
    record = store.put_raw(
        f"{source_id}:{entity_id}:{metric_id}:{values}".encode(),
        source_id=source_id,
        natural_key=f"{entity_id}:{metric_id}",
        source_url=f"https://example.test/{source_id}/{metric_id}",
        provider_locator=metric_id,
        rights_status="test-public",
        retrieved_at=retrieved_at,
        source_record_id=f"source:{entity_id}:{metric_id}",
    )
    observations = make_observations(
        values,
        metric_id=metric_id,
        entity_id=entity_id,
        unit=unit,
        adjustment=adjustment,
        source_id=source_id,
        retrieved_at=retrieved_at,
    )
    observations = [
        item.model_copy(
            update={
                "source_record_id": record.source_record_id,
                "raw_hash": record.raw_hash,
            }
        )
        for item in observations
    ]
    store.append_facts(observations)
    return observations


def queue_latest(
    store: ResearchStore, observations: list[Observation], *, suffix: str
) -> tuple[SignalEvent, Job]:
    latest = observations[-1]
    signal = SignalEvent(
        signal_id=f"signal:{suffix}",
        issue_id=f"issue:{suffix}",
        source_id=latest.source_id,
        signal_type="official_release" if latest.source_id == "BLS" else "market_move",
        observed_at=latest.retrieved_at,
        detected_at=NOW,
        detector_id="fixture-detector",
        detector_version="v1",
        dedupe_key=f"dedupe:{suffix}",
        priority_reason="fixture threshold",
        fact_ids=(latest.fact_id,),
        raw_hashes=(latest.raw_hash,),
        severity=3,
    )
    assert queue_signal(store, signal, now=NOW)
    job = store.get_job(f"research:{signal.signal_id}")
    assert job is not None
    return signal, job


def make_store(tmp_path: Path) -> ResearchStore:
    return ResearchStore(tmp_path / "research.sqlite")
