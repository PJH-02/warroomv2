"""Release, market-unit, backfill, and issue-deduplication detector tests."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from warroom.research.contracts import (
    JobStatus,
    Observation,
    PeriodKind,
    ReportingPeriod,
    SourceRecord,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.detect import (
    ChangeKind,
    DetectorSpec,
    detect_market_move,
    detect_new_vintage,
    queue_signal,
)
from warroom.research.store import ResearchStore

NOW = datetime(2026, 9, 17, 9, 0, tzinfo=UTC)


def make_source(store: ResearchStore, record_id: str, payload: bytes) -> SourceRecord:
    return store.put_raw(
        payload,
        source_id="FRED",
        natural_key=record_id,
        source_url="https://example.test/fred",
        provider_locator=record_id,
        rights_status="fixture",
        retrieved_at=NOW,
        source_record_id=record_id,
    )


def make_observation(
    source: SourceRecord,
    *,
    fact_id: str,
    value: str,
    observed_date: date = date(2026, 9, 16),
    metric_id: str = "YIELD_10Y",
    entity_id: str = "US_TREASURY_10Y",
    unit: Unit = Unit.PERCENT,
    currency: str | None = None,
    vintage_id: str = "2026-09-17",
    retrieved_at: datetime = NOW,
) -> Observation:
    return Observation(
        fact_id=fact_id,
        source_record_id=source.source_record_id,
        source_id="FRED",
        provider_natural_key=metric_id,
        entity_id=entity_id,
        metric_id=metric_id,
        period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=observed_date),
        value=Decimal(value),
        unit=unit,
        currency=currency,
        value_status=ValueStatus.OBSERVED,
        seasonal_adjustment="not_applicable",
        vintage_id=vintage_id,
        available_at=date.fromisoformat(vintage_id),
        available_time_precision=TimePrecision.DATE,
        retrieved_at=retrieved_at,
        raw_hash=source.raw_hash,
    )


def test_duplicate_poll_has_no_signal_and_new_vintage_does(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    first_source = make_source(store, "raw-1", b"first")
    correction_source = make_source(store, "raw-2", b"correction")
    first = make_observation(first_source, fact_id="first", value="4.00")
    repeated = make_observation(first_source, fact_id="repeat", value="4.00")
    correction = make_observation(
        correction_source,
        fact_id="correction",
        value="4.05",
        vintage_id="2026-09-18",
        retrieved_at=NOW + timedelta(days=1),
    )

    duplicate = detect_new_vintage(
        repeated,
        first,
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )
    revised = detect_new_vintage(
        correction,
        first,
        detected_at=NOW + timedelta(days=1),
        live_monitoring_started_at=NOW - timedelta(days=1),
    )

    assert duplicate.signal is None
    assert duplicate.suppression_reason == "duplicate_poll"
    assert revised.signal is not None
    assert revised.signal.signal_type == "official_revision"
    assert revised.signal.revision_of == "first"


def test_backfill_and_stale_market_observation_are_suppressed(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store, "raw", b"market")
    old = make_observation(
        source,
        fact_id="old",
        value="100",
        observed_date=date(2020, 1, 1),
        unit=Unit.INDEX_POINTS,
    )
    previous = make_observation(
        source,
        fact_id="previous",
        value="99",
        observed_date=date(2019, 12, 31),
        unit=Unit.INDEX_POINTS,
    )
    spec = market_spec(ChangeKind.PERCENT_CHANGE)

    backfill = detect_market_move(
        old,
        previous,
        history(),
        spec,
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
        backfill=True,
    )
    stale = detect_market_move(
        old,
        previous,
        history(),
        spec,
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )

    assert backfill.suppression_reason == "history_backfill"
    assert stale.suppression_reason == "stale_observation"


def test_percent_basis_point_and_fx_quote_changes_are_not_mixed(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store, "raw", b"market")
    prior_date = date(2026, 9, 15)
    current_date = date(2026, 9, 16)

    price = detect_market_move(
        make_observation(
            source,
            fact_id="price-current",
            value="110",
            observed_date=current_date,
            unit=Unit.INDEX_POINTS,
        ),
        make_observation(
            source,
            fact_id="price-prior",
            value="100",
            observed_date=prior_date,
            unit=Unit.INDEX_POINTS,
        ),
        history(),
        market_spec(ChangeKind.PERCENT_CHANGE),
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )
    yield_move = detect_market_move(
        make_observation(source, fact_id="yield-current", value="4.10", observed_date=current_date),
        make_observation(source, fact_id="yield-prior", value="4.00", observed_date=prior_date),
        history(),
        market_spec(ChangeKind.BASIS_POINT_CHANGE),
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )
    fx = detect_market_move(
        make_observation(
            source,
            fact_id="fx-current",
            value="1350",
            observed_date=current_date,
            metric_id="USDKRW",
            entity_id="USD_KRW",
            unit=Unit.CURRENCY,
            currency="KRW",
        ),
        make_observation(
            source,
            fact_id="fx-prior",
            value="1300",
            observed_date=prior_date,
            metric_id="USDKRW",
            entity_id="USD_KRW",
            unit=Unit.CURRENCY,
            currency="KRW",
        ),
        history(),
        market_spec(ChangeKind.FX_QUOTE_PERCENT_CHANGE, quote="KRW per USD"),
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )

    assert price.change == Decimal("10.0")
    assert price.change_unit == "percent"
    assert yield_move.change == Decimal("10.00")
    assert yield_move.change_unit == "bp"
    assert fx.change_unit == "quote_percent"
    assert fx.signal is not None and "KRW per USD" in fx.signal.priority_reason


def test_minimum_sample_shortage_holds_decision(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    source = make_source(store, "raw", b"market")
    decision = detect_market_move(
        make_observation(source, fact_id="current", value="4.20"),
        make_observation(
            source,
            fact_id="previous",
            value="4.00",
            observed_date=date(2026, 9, 15),
        ),
        (Decimal("1"), Decimal("2")),
        market_spec(ChangeKind.BASIS_POINT_CHANGE),
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    )

    assert decision.signal is None
    assert decision.suppression_reason == "insufficient_history"


def test_issue_deduplicates_poll_and_versions_real_correction(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    first_source = make_source(store, "raw-1", b"first")
    correction_source = make_source(store, "raw-2", b"correction")
    first = make_observation(first_source, fact_id="first", value="4.00")
    correction = make_observation(
        correction_source,
        fact_id="correction",
        value="4.05",
        vintage_id="2026-09-18",
        retrieved_at=NOW + timedelta(days=1),
    )
    first_signal = detect_new_vintage(
        first,
        None,
        detected_at=NOW,
        live_monitoring_started_at=NOW - timedelta(days=1),
    ).signal
    correction_signal = detect_new_vintage(
        correction,
        first,
        detected_at=NOW + timedelta(days=1),
        live_monitoring_started_at=NOW - timedelta(days=1),
    ).signal
    assert first_signal is not None
    assert correction_signal is not None

    assert queue_signal(store, first_signal, now=NOW)
    assert not queue_signal(store, first_signal, now=NOW)
    assert queue_signal(store, correction_signal, now=NOW + timedelta(days=1))

    issue = store.get_issue(first_signal.issue_id)
    assert issue is not None
    assert issue.version == 2
    assert issue.signal_ids == (first_signal.signal_id, correction_signal.signal_id)
    assert store.queue_length() == 1
    first_job = store.get_job(f"research:{first_signal.signal_id}")
    correction_job = store.get_job(f"research:{correction_signal.signal_id}")
    assert first_job is not None and first_job.status is JobStatus.CANCELLED
    assert correction_job is not None and correction_job.status is JobStatus.QUEUED
    assert correction_job.source_id == "FRED"

    assert store.expire_due_issues(now=NOW + timedelta(days=4)) == 1
    expired = store.get_issue(first_signal.issue_id)
    assert expired is not None
    assert expired.status.value == "expired"
    assert expired.status_reason == "ttl_elapsed"


def market_spec(kind: ChangeKind, *, quote: str | None = None) -> DetectorSpec:
    return DetectorSpec(
        detector_id=f"detector-{kind.value}",
        version="v1",
        change_kind=kind,
        minimum_history=5,
        robust_z_threshold=Decimal("3"),
        absolute_change_threshold=Decimal("1"),
        max_age=timedelta(days=3),
        quote_convention=quote,
    )


def history() -> tuple[Decimal, ...]:
    return tuple(Decimal(value) for value in ("-1", "-0.5", "0", "0.5", "1"))
