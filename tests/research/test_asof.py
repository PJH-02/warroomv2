"""As-of selection tests for original, corrected, and imprecise provider vintages."""

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from warroom.research.contracts import (
    AsOfMode,
    Observation,
    PeriodKind,
    ReportingPeriod,
    SourceRecord,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.store import ResearchStore

BASE_TIME = datetime(2026, 9, 1, 12, 0, tzinfo=UTC)


def make_source(
    store: ResearchStore,
    record_id: str,
    payload: bytes,
    retrieved_at: datetime,
) -> SourceRecord:
    return store.put_raw(
        payload,
        source_id="FRED",
        natural_key=f"CPIAUCSL|{record_id}",
        source_url="https://example.test/series/CPIAUCSL",
        provider_locator="CPIAUCSL",
        rights_status="public",
        retrieved_at=retrieved_at,
        source_record_id=record_id,
    )


def make_vintage(
    source: SourceRecord,
    fact_id: str,
    value: str,
    available_at: datetime | date | None,
    precision: TimePrecision,
    retrieved_at: datetime,
) -> Observation:
    return Observation(
        fact_id=fact_id,
        source_record_id=source.source_record_id,
        source_id="FRED",
        provider_natural_key="CPIAUCSL",
        entity_id="US",
        metric_id="CPI_INDEX",
        period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=date(2026, 8, 1)),
        value=Decimal(value),
        unit=Unit.INDEX_POINTS,
        value_status=ValueStatus.OBSERVED,
        seasonal_adjustment="SA",
        available_at=available_at,
        available_time_precision=precision,
        retrieved_at=retrieved_at,
        raw_hash=source.raw_hash,
    )


def test_current_historical_and_recorded_asof_choose_different_vintages(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    original_source = make_source(store, "source-original", b"original", BASE_TIME)
    correction_source = make_source(
        store, "source-correction", b"correction", BASE_TIME + timedelta(days=10)
    )
    later_source = make_source(store, "source-later", b"later", BASE_TIME + timedelta(days=20))
    original = make_vintage(
        original_source,
        "original",
        "319.1",
        BASE_TIME,
        TimePrecision.TIMESTAMP,
        BASE_TIME,
    )
    correction = make_vintage(
        correction_source,
        "correction",
        "319.4",
        BASE_TIME + timedelta(days=10),
        TimePrecision.TIMESTAMP,
        BASE_TIME + timedelta(days=11),
    )
    later = make_vintage(
        later_source,
        "later",
        "319.6",
        BASE_TIME + timedelta(days=20),
        TimePrecision.TIMESTAMP,
        BASE_TIME + timedelta(days=21),
    )
    store.append_facts([original, correction, later])

    assert [fact.fact_id for fact in store.select_facts()] == ["later"]
    assert [
        fact.fact_id
        for fact in store.select_facts(
            mode=AsOfMode.HISTORICAL, as_of=BASE_TIME + timedelta(days=1)
        )
    ] == ["original"]
    assert [
        fact.fact_id
        for fact in store.select_facts(mode=AsOfMode.RECORDED, as_of=BASE_TIME + timedelta(days=1))
    ] == ["original"]
    assert [
        fact.fact_id
        for fact in store.select_facts(
            mode=AsOfMode.HISTORICAL,
            as_of=BASE_TIME + timedelta(days=12),
        )
    ] == ["correction"]


def test_strict_historical_asof_holds_imprecisely_timed_fact(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store, "source-date-only", b"date-only", BASE_TIME)
    imprecise = make_vintage(
        source,
        "date-only",
        "319.1",
        BASE_TIME.date(),
        TimePrecision.DATE,
        BASE_TIME,
    )
    store.append_facts([imprecise])

    permissive = store.select_facts(mode=AsOfMode.HISTORICAL, as_of=BASE_TIME + timedelta(days=1))
    strict = store.select_facts(
        mode=AsOfMode.HISTORICAL,
        as_of=BASE_TIME + timedelta(days=1),
        strict_time_precision=True,
    )

    assert [fact.fact_id for fact in permissive] == ["date-only"]
    assert strict == []
