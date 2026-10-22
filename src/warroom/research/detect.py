"""Deterministic release, revision, and market-move detectors."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from statistics import median

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .collect import CollectionResult
from .contracts import Issue, Job, JobStatus, Observation, SignalEvent, SignalStatus, Unit
from .store import ResearchStore


class ChangeKind(StrEnum):
    """Economically distinct transformations used by market detectors."""

    PERCENT_CHANGE = "percent_change"
    BASIS_POINT_CHANGE = "basis_point_change"
    FX_QUOTE_PERCENT_CHANGE = "fx_quote_percent_change"


class DetectorSpec(BaseModel):
    """Versioned thresholds fixed before evaluating the current observation."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    detector_id: str = Field(min_length=1)
    version: str = Field(min_length=1)
    change_kind: ChangeKind
    minimum_history: int = Field(ge=3)
    robust_z_threshold: Decimal = Field(gt=0)
    absolute_change_threshold: Decimal = Field(gt=0)
    max_age: timedelta
    quote_convention: str | None = None

    @model_validator(mode="after")
    def validate_quote(self) -> DetectorSpec:
        if self.change_kind is ChangeKind.FX_QUOTE_PERCENT_CHANGE and not self.quote_convention:
            raise ValueError("FX detectors require quote_convention")
        return self


@dataclass(frozen=True)
class DetectionDecision:
    """A signal or a recorded reason why the detector held its decision."""

    signal: SignalEvent | None
    suppression_reason: str | None
    change: Decimal | None = None
    change_unit: str | None = None
    robust_z: Decimal | None = None


def detect_new_vintage(
    current: Observation,
    previous: Observation | None,
    *,
    detected_at: datetime,
    live_monitoring_started_at: datetime,
    detector_version: str = "official-v1",
    backfill: bool = False,
) -> DetectionDecision:
    """Detect a new official release/revision while suppressing polls and backfill."""

    if backfill or current.retrieved_at < live_monitoring_started_at:
        return DetectionDecision(None, "history_backfill")
    if previous is not None and _same_revision(previous, current):
        return DetectionDecision(None, "duplicate_poll")
    issue_key = _logical_event_key(current)
    revision = _revision_hash(current)
    dedupe_key = _hash_key(current.source_id, issue_key, revision, detector_version)
    revision_of = None if previous is None else previous.fact_id
    signal_type = "official_release" if previous is None else "official_revision"
    signal = _signal(
        current,
        issue_key=issue_key,
        dedupe_key=dedupe_key,
        signal_type=signal_type,
        detector_id="official-vintage",
        detector_version=detector_version,
        detected_at=detected_at,
        priority_reason="new official release" if previous is None else "official value revision",
        severity=4 if previous is not None else 3,
        revision_of=revision_of,
    )
    return DetectionDecision(signal, None)


def detect_market_move(
    current: Observation,
    previous: Observation,
    historical_changes: tuple[Decimal, ...],
    spec: DetectorSpec,
    *,
    detected_at: datetime,
    live_monitoring_started_at: datetime,
    backfill: bool = False,
) -> DetectionDecision:
    """Detect a market move using fixed absolute and robust-z thresholds."""

    if backfill or current.retrieved_at < live_monitoring_started_at:
        return DetectionDecision(None, "history_backfill")
    if current.period == previous.period and current.value == previous.value:
        return DetectionDecision(None, "stale_quote")
    observed_date = current.period.instant or current.period.end
    if observed_date is None or detected_at.date() - observed_date > spec.max_age:
        return DetectionDecision(None, "stale_observation")
    if current.value is None or previous.value is None:
        return DetectionDecision(None, "missing_value")
    if len(historical_changes) < spec.minimum_history:
        return DetectionDecision(None, "insufficient_history")
    change, change_unit = _market_change(current, previous, spec)
    center = median(historical_changes)
    mad = median(tuple(abs(value - center) for value in historical_changes))
    if mad == 0:
        return DetectionDecision(None, "zero_mad", change, change_unit)
    robust_z = (change - center) / (Decimal("1.4826") * mad)
    if abs(change) < spec.absolute_change_threshold:
        return DetectionDecision(None, "below_absolute_threshold", change, change_unit, robust_z)
    if abs(robust_z) < spec.robust_z_threshold:
        return DetectionDecision(None, "below_robust_z_threshold", change, change_unit, robust_z)

    issue_key = _logical_event_key(current)
    revision = _hash_key(str(current.value), str(previous.value), str(current.period.identity()))
    dedupe_key = _hash_key(current.source_id, issue_key, revision, spec.version)
    quote_note = f" ({spec.quote_convention})" if spec.quote_convention else ""
    signal = _signal(
        current,
        issue_key=issue_key,
        dedupe_key=dedupe_key,
        signal_type="market_move",
        detector_id=spec.detector_id,
        detector_version=spec.version,
        detected_at=detected_at,
        priority_reason=f"{change:+f} {change_unit}{quote_note}; robust z={robust_z:.3f}",
        severity=4 if abs(robust_z) >= spec.robust_z_threshold * 2 else 3,
    )
    return DetectionDecision(signal, None, change, change_unit, robust_z)


def queue_signal(
    store: ResearchStore,
    signal: SignalEvent,
    *,
    now: datetime,
    ttl: timedelta = timedelta(days=2),
) -> bool:
    """Group a signal revision into one issue and enqueue exactly one research job."""

    existing = store.get_issue(signal.issue_id)
    if existing is None:
        issue = Issue(
            issue_id=signal.issue_id,
            dedupe_key=signal.issue_id,
            version=1,
            status=SignalStatus.QUEUED,
            signal_ids=(signal.signal_id,),
            created_at=now,
            updated_at=now,
            expires_at=now + ttl,
        )
    else:
        issue = existing.model_copy(
            update={
                "version": existing.version + 1,
                "status": SignalStatus.QUEUED,
                "signal_ids": (*existing.signal_ids, signal.signal_id),
                "updated_at": now,
                "expires_at": now + ttl,
                "status_reason": None,
            }
        )
    job = Job(
        job_id=f"research:{signal.signal_id}",
        step="research",
        status=JobStatus.QUEUED,
        attempt=0,
        created_at=now,
        updated_at=now,
        issue_id=signal.issue_id,
        source_id=signal.source_id,
        dedupe_key=signal.dedupe_key,
        priority=signal.severity,
        raw_hashes=signal.raw_hashes,
    )
    return store.record_signal_bundle(signal, issue, job)


def detect_collection_result(
    result: CollectionResult,
    *,
    detected_at: datetime,
    live_monitoring_started_at: datetime,
) -> list[SignalEvent]:
    """Detect official releases/revisions from one committed collection batch."""

    prior_by_revision = {fact.revision_key(): fact for fact in result.prior_facts}
    signals: list[SignalEvent] = []
    for fact in result.facts:
        decision = detect_new_vintage(
            fact,
            prior_by_revision.get(fact.revision_key()),
            detected_at=detected_at,
            live_monitoring_started_at=live_monitoring_started_at,
            backfill=result.is_backfill,
        )
        if decision.signal is not None:
            signals.append(decision.signal)
    return signals


def _market_change(
    current: Observation,
    previous: Observation,
    spec: DetectorSpec,
) -> tuple[Decimal, str]:
    if current.value is None or previous.value is None:
        raise ValueError("Market change requires observed values")
    if spec.change_kind is ChangeKind.BASIS_POINT_CHANGE:
        if current.unit is Unit.PERCENT and previous.unit is Unit.PERCENT:
            return (current.value - previous.value) * Decimal("100"), "bp"
        if current.unit is Unit.BASIS_POINTS and previous.unit is Unit.BASIS_POINTS:
            return current.value - previous.value, "bp"
        raise ValueError("Basis-point detector requires percent or basis-point observations")
    if current.unit is not previous.unit:
        raise ValueError("Percent-change detector requires matching units")
    if previous.value == 0:
        raise ValueError("Percent change is undefined from zero")
    change = (current.value / previous.value - Decimal("1")) * Decimal("100")
    if spec.change_kind is ChangeKind.FX_QUOTE_PERCENT_CHANGE:
        return change, "quote_percent"
    return change, "percent"


def _same_revision(previous: Observation, current: Observation) -> bool:
    return (
        previous.revision_key() == current.revision_key()
        and previous.value == current.value
        and previous.value_status is current.value_status
        and previous.vintage_id == current.vintage_id
    )


def _logical_event_key(fact: Observation) -> str:
    return "|".join((*fact.revision_key(),))


def _revision_hash(fact: Observation) -> str:
    return _hash_key(str(fact.value), fact.value_status.value, fact.vintage_id or "")


def _signal(
    fact: Observation,
    *,
    issue_key: str,
    dedupe_key: str,
    signal_type: str,
    detector_id: str,
    detector_version: str,
    detected_at: datetime,
    priority_reason: str,
    severity: int,
    revision_of: str | None = None,
) -> SignalEvent:
    issue_id = f"issue:{_hash_key(issue_key)[:20]}"
    return SignalEvent(
        signal_id=f"signal:{dedupe_key[:24]}",
        issue_id=issue_id,
        source_id=fact.source_id,
        signal_type=signal_type,
        observed_at=fact.retrieved_at,
        detected_at=detected_at,
        detector_id=detector_id,
        detector_version=detector_version,
        dedupe_key=dedupe_key,
        priority_reason=priority_reason,
        fact_ids=(fact.fact_id,),
        raw_hashes=(fact.raw_hash,),
        revision_of=revision_of,
        severity=severity,
    )


def _hash_key(*parts: str) -> str:
    return hashlib.sha256("|".join(parts).encode()).hexdigest()
