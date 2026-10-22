"""Evidence assembly, deterministic prose, charts, and atomic publication orchestration."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import UTC, date, datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Literal

from .analyze import build_standard_metrics, findings_from_metrics
from .contracts import (
    AsOfMode,
    ChartPoint,
    ChartSeries,
    ChartSpec,
    DerivedMetric,
    EvidencePacket,
    FinancialFact,
    Finding,
    Job,
    Observation,
    PublicationStatus,
    ReleaseMarker,
    ReportDocument,
    ReportSection,
    SignalEvent,
    Unit,
)
from .store import ResearchStore


class PublicationValidationError(ValueError):
    """Raised when a report would expose inconsistent evidence or calculation lineage."""


def format_decimal(value: Decimal, *, decimals: int = 2) -> str:
    """Apply presentation rounding only at the report boundary."""

    quantum = Decimal("1").scaleb(-decimals)
    return format(value.quantize(quantum, rounding=ROUND_HALF_UP), f".{decimals}f")


def charts_from_metrics(
    metrics: Sequence[DerivedMetric],
    observations: Sequence[Observation | FinancialFact] = (),
    *,
    as_of: datetime,
    source_ids: Sequence[str] = (),
) -> tuple[ChartSpec, ...]:
    """Create chart data directly from metric artifacts, never by recalculating values."""

    facts = {item.fact_id: item for item in observations}
    charts: list[ChartSpec] = []
    for metric in metrics:
        if not metric.points:
            continue
        metric_source_ids = tuple(
            sorted(
                {facts[fact_id].source_id for fact_id in metric.input_fact_ids if fact_id in facts}
            )
        )
        if not metric_source_ids:
            metric_source_ids = tuple(sorted(set(source_ids)))
        if not metric_source_ids:
            raise PublicationValidationError(f"Metric {metric.metric_id} has no source lineage")
        release_dates = {
            value
            for fact_id in metric.input_fact_ids
            if (fact := facts.get(fact_id)) is not None
            if (value := _provider_date(fact)) is not None
        }
        chart_type: Literal["line", "bar", "scatter", "table"] = (
            "bar"
            if metric.transformation
            in {"log_yoy_change_contribution", "panel_rank", "scenario_contribution"}
            else "line"
        )
        charts.append(
            ChartSpec(
                chart_id=f"chart:{metric.metric_id}",
                chart_type=chart_type,
                metric_ids=(metric.metric_id,),
                title=metric.name,
                x_label="Period",
                y_label=_unit_label(metric.unit),
                unit=metric.unit,
                series=(
                    ChartSeries(
                        name=metric.name,
                        metric_id=metric.metric_id,
                        points=tuple(
                            ChartPoint(x=point.period, value=point.value, status=point.value_status)
                            for point in metric.points
                        ),
                    ),
                ),
                as_of=as_of,
                source_ids=metric_source_ids,
                zero_line=metric.unit in {Unit.PERCENT, Unit.BASIS_POINTS},
                release_markers=tuple(
                    ReleaseMarker(date=value, label="Official release")
                    for value in sorted(release_dates)
                ),
            )
        )
    return tuple(charts)


def assemble_report(
    *,
    job: Job,
    signal: SignalEvent,
    issue_version: int,
    packet: EvidencePacket,
    observations: Sequence[Observation],
    metrics: Sequence[DerivedMetric],
    findings: Sequence[Finding],
    charts: Sequence[ChartSpec],
    partial_reasons: Sequence[str],
    now: datetime,
) -> ReportDocument:
    """Build only sections supported by deterministic metrics and findings."""

    validate_lineage(observations, metrics, findings, charts)
    source_ids = tuple(sorted({item.source_id for item in observations}))
    latest_levels = [item for item in metrics if item.transformation == "level"]
    if not latest_levels:
        raise PublicationValidationError("At least one validated level metric is required")

    fact_lines = tuple(
        f"{metric.name}: {format_decimal(_require_metric_value(metric))} {_unit_label(metric.unit)}"
        for metric in latest_levels
    )
    sections: list[ReportSection] = [
        ReportSection(
            kind="confirmed_facts",
            title="확인된 사실",
            body="\n".join(fact_lines),
            metric_ids=tuple(item.metric_id for item in latest_levels),
        )
    ]
    if findings:
        sections.append(
            ReportSection(
                kind="deterministic_interpretation",
                title="코드 기반 해석",
                body="\n".join(item.conclusion for item in findings),
                finding_ids=tuple(item.finding_id for item in findings),
                metric_ids=tuple(
                    dict.fromkeys(mid for item in findings for mid in item.metric_ids)
                ),
            )
        )
    sections.append(
        ReportSection(
            kind="invalidation",
            title="해석 한계와 다음 확인",
            body=(
                "통계적 변화는 인과관계나 매매 추천을 뜻하지 않는다. "
                "후속 공표의 정정 여부와 관련 시장 지표의 동행 여부를 다시 확인해야 한다."
            ),
        )
    )
    if partial_reasons:
        sections.append(
            ReportSection(
                kind="partial",
                title="계산하지 못한 항목",
                body="\n".join(sorted(set(partial_reasons))),
            )
        )

    summary = findings[0].conclusion if findings else fact_lines[0]
    report_id = f"report:{signal.issue_id}"
    status = (
        PublicationStatus.CORRECTED
        if issue_version > 1
        else PublicationStatus.PARTIAL
        if partial_reasons
        else PublicationStatus.PUBLISHED
    )
    corrected_from = f"{report_id}@{issue_version - 1}" if issue_version > 1 else None
    return ReportDocument(
        report_id=report_id,
        issue_id=signal.issue_id,
        signal_id=signal.signal_id,
        job_id=job.job_id,
        packet_id=packet.packet_id,
        version=issue_version,
        status=status,
        title=f"{signal.source_id} {signal.signal_type} 정량 분석",
        summary=summary,
        created_at=now,
        published_at=now,
        data_as_of=packet.as_of,
        source_ids=source_ids,
        fact_ids=packet.fact_ids,
        raw_hashes=packet.raw_hashes,
        chart_ids=tuple(item.chart_id for item in charts),
        metric_ids=tuple(item.metric_id for item in metrics),
        finding_ids=tuple(item.finding_id for item in findings),
        sections=tuple(sections),
        partial_reasons=tuple(sorted(set(partial_reasons))),
        corrected_from=corrected_from,
    )


class CodeResearchPipeline:
    """Worker job handler that publishes without user input or any LLM call."""

    def __init__(
        self,
        store: ResearchStore,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store
        self.clock = clock or (lambda: datetime.now(UTC))

    def __call__(self, job: Job) -> str:
        if job.dedupe_key is None:
            raise PublicationValidationError("Research job is missing its signal dedupe key")
        signal = self.store.get_signal_by_dedupe_key(job.dedupe_key)
        if signal is None:
            raise PublicationValidationError("Research job does not resolve to an immutable signal")
        issue = self.store.get_issue(signal.issue_id)
        if issue is None or signal.signal_id not in issue.signal_ids:
            raise PublicationValidationError("Signal is not present in its persisted issue")
        issue_version = issue.signal_ids.index(signal.signal_id) + 1
        snapshot_id = f"snapshot:{job.job_id}"
        existing_snapshot = self.store.get_snapshot(snapshot_id)
        if existing_snapshot is None:
            trigger_facts = self.store.get_facts_by_ids(signal.fact_ids)
            if not all(isinstance(item, Observation) for item in trigger_facts):
                raise PublicationValidationError("S3 code recipes currently require observations")
            facts = [
                item
                for item in self.store.select_facts(
                    mode=AsOfMode.RECORDED,
                    as_of=job.created_at,
                    source_id=signal.source_id,
                )
                if isinstance(item, Observation)
            ]
            facts_by_id = {item.fact_id: item for item in facts}
            if not set(signal.fact_ids).issubset(facts_by_id):
                raise PublicationValidationError("Signal facts were unavailable at the job cutoff")
            ordered = tuple(sorted(facts_by_id.values(), key=lambda item: item.fact_id))
            raw_hashes = tuple(sorted({item.raw_hash for item in ordered}))
            snapshot = self.store.save_snapshot(
                snapshot_id,
                raw_hashes=raw_hashes,
                fact_ids=tuple(item.fact_id for item in ordered),
                created_at=job.created_at,
            )
        else:
            snapshot = existing_snapshot
        snapshot_facts = self.store.get_facts_by_ids(snapshot.fact_ids)
        observations = tuple(item for item in snapshot_facts if isinstance(item, Observation))
        if not observations:
            raise PublicationValidationError("Snapshot has no analyzable observations")

        now = self.clock()
        metrics, partial_reasons = build_standard_metrics(observations, now=now)
        if not metrics:
            raise PublicationValidationError("No deterministic metric passed preflight")
        findings = findings_from_metrics(metrics, now=now)
        charts = charts_from_metrics(metrics, observations, as_of=job.created_at)
        packet = EvidencePacket(
            packet_id=f"packet:{signal.signal_id}",
            research_id=job.job_id,
            issue_id=signal.issue_id,
            signal_id=signal.signal_id,
            snapshot_id=snapshot.snapshot_id,
            as_of=job.created_at,
            fact_ids=snapshot.fact_ids,
            raw_hashes=snapshot.raw_hashes,
            metric_ids=tuple(item.metric_id for item in metrics),
            finding_ids=tuple(item.finding_id for item in findings),
            partial_reasons=partial_reasons,
        )
        report = assemble_report(
            job=job,
            signal=signal,
            issue_version=issue_version,
            packet=packet,
            observations=observations,
            metrics=metrics,
            findings=findings,
            charts=charts,
            partial_reasons=partial_reasons,
            now=now,
        )
        published = self.store.publish_report_once(
            packet=packet,
            metrics=metrics,
            findings=findings,
            charts=charts,
            report=report,
        )
        return f"{published.report_id}@{published.version}"


def validate_lineage(
    observations: Sequence[Observation | FinancialFact],
    metrics: Sequence[DerivedMetric],
    findings: Sequence[Finding],
    charts: Sequence[ChartSpec],
) -> None:
    facts = {item.fact_id: item for item in observations}
    metric_by_id = {item.metric_id: item for item in metrics}
    for metric in metrics:
        referenced = [facts.get(fact_id) for fact_id in metric.input_fact_ids]
        if any(item is None for item in referenced):
            raise PublicationValidationError(f"Metric {metric.metric_id} references a missing fact")
        actual_entities = {item.entity_id for item in referenced if item is not None}
        if actual_entities != set(metric.input_entity_ids):
            raise PublicationValidationError(
                f"Metric {metric.metric_id} mixes facts from another entity"
            )
    for finding in findings:
        if any(metric_id not in metric_by_id for metric_id in finding.metric_ids):
            raise PublicationValidationError(f"Finding {finding.finding_id} has a bad metric ref")
    if {item.chart_id for item in charts} != {f"chart:{item.metric_id}" for item in metrics}:
        raise PublicationValidationError("Every metric must have exactly one validated chart")


def _require_metric_value(metric: DerivedMetric) -> Decimal:
    if metric.value is None:
        raise PublicationValidationError(f"Metric {metric.metric_id} has no display value")
    return metric.value


def _provider_date(observation: Observation | FinancialFact) -> date | None:
    value = getattr(observation, "published_at", None) or observation.available_at
    if isinstance(value, datetime):
        return value.date()
    return value


def _unit_label(unit: Unit) -> str:
    return {
        Unit.PERCENT: "%",
        Unit.BASIS_POINTS: "bp",
        Unit.INDEX_POINTS: "index",
        Unit.CURRENCY: "currency",
        Unit.COUNT: "count",
        Unit.RATIO: "ratio",
    }[unit]
