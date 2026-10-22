"""Typed, time-aware contracts for sourced quantitative research data."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class TimePrecision(StrEnum):
    """Precision actually supplied by a provider for an event time."""

    TIMESTAMP = "timestamp"
    DATE = "date"
    UNKNOWN = "unknown"


class ValueStatus(StrEnum):
    """Whether a reported value is observed or intentionally non-numeric."""

    OBSERVED = "observed"
    MISSING = "missing"
    NOT_APPLICABLE = "not_applicable"
    UNKNOWN = "unknown"
    ESTIMATED = "estimated"


class Unit(StrEnum):
    """Supported measurement units for the initial research vertical."""

    PERCENT = "percent"
    BASIS_POINTS = "basis_points"
    INDEX_POINTS = "index_points"
    CURRENCY = "currency"
    COUNT = "count"
    RATIO = "ratio"


class AccountingScope(StrEnum):
    """Consolidated and separate-company financial statement scope."""

    CFS = "CFS"
    OFS = "OFS"
    NOT_APPLICABLE = "not_applicable"


class StatementType(StrEnum):
    """Financial statement type."""

    BALANCE_SHEET = "BS"
    INCOME_STATEMENT = "IS"
    COMPREHENSIVE_INCOME_STATEMENT = "CIS"
    CASH_FLOW = "CF"
    STATEMENT_OF_CHANGES_EQUITY = "SCE"


class FinancialDurationKind(StrEnum):
    """How a duration fact is expressed in the source filing."""

    SINGLE_QUARTER = "single_quarter"
    YEAR_TO_DATE = "year_to_date"
    ANNUAL = "annual"
    NOT_APPLICABLE = "not_applicable"


class OwnerScope(StrEnum):
    """Profit or equity ownership scope; never infer one from another."""

    TOTAL = "total"
    CONTROLLING = "controlling"
    NON_CONTROLLING = "non_controlling"
    NOT_APPLICABLE = "not_applicable"


class PeriodKind(StrEnum):
    """Whether a value refers to an instant or a duration."""

    INSTANT = "instant"
    DURATION = "duration"


class AsOfMode(StrEnum):
    """Available views of a revised time series."""

    CURRENT = "current"
    HISTORICAL = "historical"
    RECORDED = "recorded"


class JobStatus(StrEnum):
    """Persisted worker job status."""

    QUEUED = "queued"
    RUNNING = "running"
    RETRYING = "retrying"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"


class SignalStatus(StrEnum):
    """Lifecycle state for a detected event."""

    DETECTED = "detected"
    QUEUED = "queued"
    MERGED = "merged"
    SUPPRESSED = "suppressed"
    DEFERRED = "deferred"
    EXPIRED = "expired"


class SourceHealthStatus(StrEnum):
    """Operational state of one configured source."""

    HEALTHY = "healthy"
    EMPTY = "empty"
    FAILED = "failed"
    DISABLED = "disabled"
    UNSUPPORTED = "unsupported"


class CheckStatus(StrEnum):
    """Validation state for deterministic analysis output."""

    PASSED = "passed"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class PublicationStatus(StrEnum):
    """Externally visible state of a deterministic research report."""

    PENDING = "pending"
    PUBLISHED = "published"
    PARTIAL = "partial"
    CORRECTED = "corrected"
    FAILED = "failed"


class ResearchModel(BaseModel):
    """Base configuration shared by concrete public contracts."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class ReportingPeriod(ResearchModel):
    """A provider period without converting an instant into a duration, or vice versa."""

    kind: PeriodKind
    instant: date | None = None
    start: date | None = None
    end: date | None = None

    @model_validator(mode="after")
    def validate_shape(self) -> ReportingPeriod:
        if self.kind is PeriodKind.INSTANT:
            if self.instant is None or self.start is not None or self.end is not None:
                raise ValueError("An instant period requires only instant")
        elif self.instant is not None or self.start is None or self.end is None:
            raise ValueError("A duration period requires start and end only")
        elif self.end < self.start:
            raise ValueError("A duration period end must not precede its start")
        return self

    def identity(self) -> tuple[str, str, str]:
        """Return a stable period component for persistence identity keys."""

        if self.instant is not None:
            return (self.kind.value, self.instant.isoformat(), "")
        if self.start is None or self.end is None:
            raise ValueError("Validated duration period is missing bounds")
        return (
            self.kind.value,
            self.start.isoformat(),
            self.end.isoformat(),
        )


class SourceRecord(ResearchModel):
    """One retrieval manifest, including its immutable raw-object reference."""

    schema_version: Literal["1.0"] = "1.0"
    source_record_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    natural_key: str = Field(min_length=1)
    source_url: HttpUrl
    provider_locator: str = Field(min_length=1)
    rights_status: str = Field(min_length=1)
    response_status: int = Field(ge=100, le=599)
    raw_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    retrieved_at: datetime

    @model_validator(mode="after")
    def validate_retrieval_time(self) -> SourceRecord:
        _require_aware(self.retrieved_at, "retrieved_at")
        return self


class Observation(ResearchModel):
    """An economic or market observation with its provider vintage and timing."""

    schema_version: Literal["1.0"] = "1.0"
    kind: Literal["observation"] = "observation"
    fact_id: str = Field(min_length=1)
    source_record_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    provider_natural_key: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    metric_id: str = Field(min_length=1)
    period: ReportingPeriod
    value: Decimal | None = None
    display_value: str | None = None
    unit: Unit
    currency: str | None = None
    scale: Decimal = Decimal("1")
    value_status: ValueStatus
    seasonal_adjustment: str = Field(min_length=1)
    vintage_id: str | None = None
    published_at: date | datetime | None = None
    published_time_precision: TimePrecision = TimePrecision.UNKNOWN
    available_at: date | datetime | None = None
    available_time_precision: TimePrecision = TimePrecision.UNKNOWN
    retrieved_at: datetime
    raw_hash: str = Field(pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_value_and_times(self) -> Observation:
        _validate_measurement(self.value, self.unit, self.currency, self.value_status, self.scale)
        _validate_provider_time(
            self.published_at,
            self.published_time_precision,
            "published_at",
        )
        _validate_provider_time(
            self.available_at,
            self.available_time_precision,
            "available_at",
        )
        _require_aware(self.retrieved_at, "retrieved_at")
        return self

    def revision_key(self) -> tuple[str, ...]:
        """Return the identity shared by different provider vintages of one observation."""

        kind, first, second = self.period.identity()
        return (
            self.kind,
            self.source_id,
            self.provider_natural_key,
            self.entity_id,
            self.metric_id,
            kind,
            first,
            second,
            self.seasonal_adjustment,
        )


class FinancialFact(ResearchModel):
    """A financial-statement fact retaining filing, taxonomy, context, and scope."""

    schema_version: Literal["1.0"] = "1.0"
    kind: Literal["financial_fact"] = "financial_fact"
    fact_id: str = Field(min_length=1)
    source_record_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    provider_natural_key: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    corp_code: str = Field(min_length=1)
    stock_code: str | None = None
    receipt_id: str = Field(min_length=1)
    taxonomy: str = Field(min_length=1)
    canonical_id: str | None = None
    context_id: str = Field(min_length=1)
    statement: StatementType
    scope: AccountingScope
    period: ReportingPeriod
    fiscal_year: int | None = Field(default=None, ge=1900, le=9999)
    fiscal_quarter: int | None = Field(default=None, ge=1, le=4)
    duration_kind: FinancialDurationKind = FinancialDurationKind.NOT_APPLICABLE
    owner_scope: OwnerScope = OwnerScope.NOT_APPLICABLE
    value: Decimal | None = None
    display_value: str | None = None
    unit: Unit = Unit.CURRENCY
    currency: str | None = None
    scale: Decimal = Decimal("1")
    value_status: ValueStatus
    available_at: date | datetime | None = None
    available_time_precision: TimePrecision = TimePrecision.UNKNOWN
    retrieved_at: datetime
    correction_of: str | None = None
    raw_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    provider_locator: str = Field(min_length=1)

    @model_validator(mode="after")
    def validate_financial_fact(self) -> FinancialFact:
        _validate_measurement(self.value, self.unit, self.currency, self.value_status, self.scale)
        _validate_provider_time(
            self.available_at,
            self.available_time_precision,
            "available_at",
        )
        _require_aware(self.retrieved_at, "retrieved_at")
        if self.scope is AccountingScope.NOT_APPLICABLE:
            raise ValueError("Financial statements require CFS or OFS scope")
        if (
            self.statement is StatementType.BALANCE_SHEET
            and self.period.kind is not PeriodKind.INSTANT
        ):
            raise ValueError("Balance-sheet facts require an instant period")
        if (
            self.statement is not StatementType.BALANCE_SHEET
            and self.period.kind is not PeriodKind.DURATION
        ):
            raise ValueError("Non-balance-sheet facts require a duration period")
        if self.statement is StatementType.BALANCE_SHEET:
            if self.duration_kind is not FinancialDurationKind.NOT_APPLICABLE:
                raise ValueError("Balance-sheet facts cannot have a duration_kind")
        elif self.duration_kind is FinancialDurationKind.NOT_APPLICABLE:
            raise ValueError("Non-balance-sheet facts require duration_kind")
        if self.fiscal_quarter is not None and self.fiscal_year is None:
            raise ValueError("fiscal_quarter requires fiscal_year")
        return self

    def revision_key(self) -> tuple[str, ...]:
        """Return the identity shared by amendments to one financial statement fact."""

        kind, first, second = self.period.identity()
        return (
            self.kind,
            self.source_id,
            self.entity_id,
            self.taxonomy,
            self.context_id,
            self.statement.value,
            self.scope.value,
            kind,
            first,
            second,
        )


class MetricPoint(ResearchModel):
    """One plotted value produced by the same calculation used in report prose."""

    period: date
    value: Decimal | None = None
    value_status: ValueStatus
    input_fact_ids: tuple[str, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def validate_point(self) -> MetricPoint:
        if self.value_status is ValueStatus.OBSERVED and self.value is None:
            raise ValueError("Observed metric points require a value")
        if self.value_status is not ValueStatus.OBSERVED and self.value is not None:
            raise ValueError("Unavailable metric points must not carry a value")
        return self


class DerivedMetric(ResearchModel):
    """A deterministic calculation whose input facts remain inspectable."""

    schema_version: Literal["1.0"] = "1.0"
    metric_id: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    input_entity_ids: tuple[str, ...] = Field(min_length=1)
    value: Decimal | None = None
    unit: Unit
    currency: str | None = None
    value_status: ValueStatus
    input_fact_ids: tuple[str, ...] = Field(min_length=1)
    formula_version: str = Field(min_length=1)
    calculated_at: datetime
    name: str = Field(default="derived metric", min_length=1)
    transformation: str = Field(default="level", min_length=1)
    points: tuple[MetricPoint, ...] = ()
    window: int | None = Field(default=None, ge=1)
    sample_count: int = Field(default=1, ge=0)
    seasonal_adjustment: str = Field(default="not_applicable", min_length=1)
    check_status: CheckStatus = CheckStatus.PASSED
    unavailable_reason: str | None = None

    @model_validator(mode="after")
    def validate_metric(self) -> DerivedMetric:
        _validate_measurement(self.value, self.unit, self.currency, self.value_status, Decimal("1"))
        _require_aware(self.calculated_at, "calculated_at")
        if (
            self.check_status is CheckStatus.PASSED
            and self.value_status is not ValueStatus.OBSERVED
        ):
            raise ValueError("Passed metrics require an observed value")
        if self.check_status is not CheckStatus.PASSED and not self.unavailable_reason:
            raise ValueError("Unavailable or failed metrics require a reason")
        return self


class Finding(ResearchModel):
    """A code-supported finding to be reviewed before a trading conclusion."""

    schema_version: Literal["1.0"] = "1.0"
    finding_id: str = Field(min_length=1)
    title: str = Field(min_length=1)
    conclusion: str = Field(min_length=1)
    evidence_fact_ids: tuple[str, ...] = Field(min_length=1)
    confidence: Decimal = Field(ge=0, le=1)
    created_at: datetime
    metric_ids: tuple[str, ...] = ()
    finding_type: str = Field(default="descriptive", min_length=1)
    check_status: CheckStatus = CheckStatus.PASSED
    caveat: str = "통계적 기술이며 인과관계나 매매 추천이 아니다."

    @model_validator(mode="after")
    def validate_created_at(self) -> Finding:
        _require_aware(self.created_at, "created_at")
        return self


class SignalEvent(ResearchModel):
    """A detected event, deliberately separate from any investment recommendation."""

    schema_version: Literal["1.0"] = "1.0"
    signal_id: str = Field(min_length=1)
    issue_id: str = Field(min_length=1)
    source_id: str = Field(min_length=1)
    signal_type: str = Field(min_length=1)
    observed_at: datetime
    detected_at: datetime
    detector_id: str = Field(min_length=1)
    detector_version: str = Field(min_length=1)
    dedupe_key: str = Field(min_length=1)
    priority_reason: str = Field(min_length=1)
    fact_ids: tuple[str, ...] = Field(min_length=1)
    raw_hashes: tuple[str, ...] = Field(min_length=1)
    finding_ids: tuple[str, ...] = ()
    status: SignalStatus = SignalStatus.DETECTED
    revision_of: str | None = None
    severity: int = Field(ge=1, le=5)

    @model_validator(mode="after")
    def validate_observed_at(self) -> SignalEvent:
        _require_aware(self.observed_at, "observed_at")
        _require_aware(self.detected_at, "detected_at")
        _validate_hashes(self.raw_hashes)
        return self


class Issue(ResearchModel):
    """A stable grouping of related signal revisions."""

    schema_version: Literal["1.0"] = "1.0"
    issue_id: str = Field(min_length=1)
    dedupe_key: str = Field(min_length=1)
    version: int = Field(ge=1)
    status: SignalStatus
    signal_ids: tuple[str, ...] = Field(min_length=1)
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None
    status_reason: str | None = None

    @model_validator(mode="after")
    def validate_times(self) -> Issue:
        _require_aware(self.created_at, "created_at")
        _require_aware(self.updated_at, "updated_at")
        if self.expires_at is not None:
            _require_aware(self.expires_at, "expires_at")
        return self


class SourceHealth(ResearchModel):
    """Persisted collection status for scheduling and operational inspection."""

    schema_version: Literal["1.0"] = "1.0"
    source_id: str = Field(min_length=1)
    status: SourceHealthStatus
    last_attempt_at: datetime | None = None
    last_success_at: datetime | None = None
    freshest_observation_at: date | datetime | None = None
    next_due_at: datetime | None = None
    failure_reason: str | None = None
    disabled_reason: str | None = None
    queue_length: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_health_times(self) -> SourceHealth:
        for field_name in ("last_attempt_at", "last_success_at", "next_due_at"):
            value = getattr(self, field_name)
            if value is not None:
                _require_aware(value, field_name)
        if isinstance(self.freshest_observation_at, datetime):
            _require_aware(self.freshest_observation_at, "freshest_observation_at")
        if self.status is SourceHealthStatus.DISABLED and not self.disabled_reason:
            raise ValueError("Disabled sources require disabled_reason")
        return self


class ResearchSpec(ResearchModel):
    """The bounded evidence selection used for one research run."""

    schema_version: Literal["1.0"] = "1.0"
    research_id: str = Field(min_length=1)
    subject: str = Field(min_length=1)
    as_of_mode: AsOfMode
    as_of: datetime | None = None
    fact_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_as_of(self) -> ResearchSpec:
        if self.as_of_mode is AsOfMode.CURRENT and self.as_of is not None:
            _require_aware(self.as_of, "as_of")
        elif self.as_of_mode is not AsOfMode.CURRENT:
            if self.as_of is None:
                raise ValueError("Historical and recorded research require an as_of cutoff")
            _require_aware(self.as_of, "as_of")
        return self


class EvidencePacket(ResearchModel):
    """Manifest of immutable inputs and deterministic outputs for one report version."""

    packet_id: str = Field(min_length=1)
    research_id: str = Field(min_length=1)
    issue_id: str = Field(min_length=1)
    signal_id: str = Field(min_length=1)
    snapshot_id: str = Field(min_length=1)
    as_of: datetime
    fact_ids: tuple[str, ...] = Field(min_length=1)
    raw_hashes: tuple[str, ...] = Field(min_length=1)
    metric_ids: tuple[str, ...] = ()
    finding_ids: tuple[str, ...] = ()
    partial_reasons: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_packet(self) -> EvidencePacket:
        _require_aware(self.as_of, "as_of")
        _validate_hashes(self.raw_hashes)
        return self


class ChartPoint(ResearchModel):
    """Serializable chart point; gaps remain explicit rather than forward-filled."""

    x: date
    value: Decimal | None = None
    status: ValueStatus

    @model_validator(mode="after")
    def validate_chart_point(self) -> ChartPoint:
        if self.status is ValueStatus.OBSERVED and self.value is None:
            raise ValueError("Observed chart points require a value")
        if self.status is not ValueStatus.OBSERVED and self.value is not None:
            raise ValueError("Gap chart points must not carry a value")
        return self


class ChartSeries(ResearchModel):
    """One named series in a deterministic chart."""

    name: str = Field(min_length=1)
    metric_id: str = Field(min_length=1)
    points: tuple[ChartPoint, ...] = Field(min_length=1)


class ReleaseMarker(ResearchModel):
    """A provider release marker shown without inventing missing timestamps."""

    date: date
    label: str = Field(min_length=1)


class ReportSection(ResearchModel):
    """A section included only when its deterministic evidence exists."""

    kind: str = Field(min_length=1)
    title: str = Field(min_length=1)
    body: str = Field(min_length=1)
    finding_ids: tuple[str, ...] = ()
    metric_ids: tuple[str, ...] = ()


class ChartSpec(ResearchModel):
    """A deterministic chart request with a traceable source series."""

    schema_version: Literal["2.0"] = "2.0"
    chart_id: str = Field(min_length=1)
    chart_type: Literal["line", "bar", "scatter", "table"]
    metric_ids: tuple[str, ...] = Field(min_length=1)
    title: str = Field(min_length=1)
    x_label: str = Field(min_length=1)
    y_label: str = Field(min_length=1)
    unit: Unit
    series: tuple[ChartSeries, ...] = Field(min_length=1)
    as_of: datetime
    source_ids: tuple[str, ...] = Field(min_length=1)
    zero_line: bool = False
    release_markers: tuple[ReleaseMarker, ...] = ()
    missing_policy: Literal["gap"] = "gap"

    @model_validator(mode="after")
    def validate_chart(self) -> ChartSpec:
        _require_aware(self.as_of, "as_of")
        if tuple(series.metric_id for series in self.series) != self.metric_ids:
            raise ValueError("Chart series and metric_ids must have identical order")
        return self


class ReportDocument(ResearchModel):
    """Report metadata and evidence references, without duplicating raw data."""

    schema_version: Literal["2.0"] = "2.0"
    report_id: str = Field(min_length=1)
    issue_id: str = Field(min_length=1)
    signal_id: str = Field(min_length=1)
    job_id: str = Field(min_length=1)
    packet_id: str = Field(min_length=1)
    version: int = Field(ge=1)
    status: PublicationStatus
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    created_at: datetime
    published_at: datetime
    data_as_of: datetime
    source_ids: tuple[str, ...] = Field(min_length=1)
    fact_ids: tuple[str, ...] = ()
    raw_hashes: tuple[str, ...] = ()
    chart_ids: tuple[str, ...] = ()
    metric_ids: tuple[str, ...] = ()
    finding_ids: tuple[str, ...] = ()
    sections: tuple[ReportSection, ...] = Field(min_length=1)
    partial_reasons: tuple[str, ...] = ()
    corrected_from: str | None = None

    @model_validator(mode="after")
    def validate_report(self) -> ReportDocument:
        _require_aware(self.created_at, "created_at")
        _require_aware(self.published_at, "published_at")
        _require_aware(self.data_as_of, "data_as_of")
        _validate_hashes(self.raw_hashes)
        if self.status is PublicationStatus.PARTIAL and not self.partial_reasons:
            raise ValueError("Partial reports require partial_reasons")
        return self


class Job(ResearchModel):
    """A restartable unit of work and the raw objects it must keep pinned."""

    schema_version: Literal["1.0"] = "1.0"
    job_id: str = Field(min_length=1)
    step: str = Field(min_length=1)
    status: JobStatus
    attempt: int = Field(ge=0)
    created_at: datetime
    updated_at: datetime
    retry_at: datetime | None = None
    result_ref: str | None = None
    issue_id: str | None = None
    source_id: str | None = None
    dedupe_key: str | None = None
    priority: int = Field(default=0, ge=0)
    lease_owner: str | None = None
    raw_hashes: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_job(self) -> Job:
        _require_aware(self.created_at, "created_at")
        _require_aware(self.updated_at, "updated_at")
        if self.retry_at is not None:
            _require_aware(self.retry_at, "retry_at")
        _validate_hashes(self.raw_hashes)
        return self


class Artifact(ResearchModel):
    """A persisted report, chart, or supporting artifact with source pins."""

    schema_version: Literal["1.0"] = "1.0"
    artifact_id: str = Field(min_length=1)
    kind: Literal["report", "chart", "dataset", "other"]
    created_at: datetime
    payload_ref: str = Field(min_length=1)
    raw_hashes: tuple[str, ...] = ()
    fact_ids: tuple[str, ...] = ()

    @model_validator(mode="after")
    def validate_artifact(self) -> Artifact:
        _require_aware(self.created_at, "created_at")
        _validate_hashes(self.raw_hashes)
        return self


def _require_aware(value: datetime, field_name: str) -> None:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone")


def _validate_provider_time(
    value: datetime | date | None,
    precision: TimePrecision,
    field_name: str,
) -> None:
    if value is None and precision is not TimePrecision.UNKNOWN:
        raise ValueError(f"{field_name} precision requires a supplied time")
    if value is not None and precision is TimePrecision.UNKNOWN:
        raise ValueError(f"{field_name} requires a known precision")
    if precision is TimePrecision.TIMESTAMP and not isinstance(value, datetime):
        raise ValueError(f"{field_name} timestamp precision requires a datetime")
    if precision is TimePrecision.DATE and isinstance(value, datetime):
        raise ValueError(f"{field_name} date precision requires a date without a time")
    if isinstance(value, datetime):
        _require_aware(value, field_name)


def _validate_measurement(
    value: Decimal | None,
    unit: Unit,
    currency: str | None,
    value_status: ValueStatus,
    scale: Decimal,
) -> None:
    if scale <= 0:
        raise ValueError("scale must be positive")
    if value_status is ValueStatus.OBSERVED and value is None:
        raise ValueError("Observed values require a Decimal value")
    if value_status is not ValueStatus.OBSERVED and value is not None:
        raise ValueError("Non-observed values must not carry a numeric value")
    if unit is Unit.CURRENCY and not currency:
        raise ValueError("Currency measurements require a currency code")
    if unit is not Unit.CURRENCY and currency is not None:
        raise ValueError("Only currency measurements may carry a currency code")


def _validate_hashes(raw_hashes: tuple[str, ...]) -> None:
    for raw_hash in raw_hashes:
        if len(raw_hash) != 64 or any(
            character not in "0123456789abcdef" for character in raw_hash
        ):
            raise ValueError("raw_hashes must contain lowercase SHA-256 hashes")
