"""Production wiring for the autonomous, code-only research worker."""

from __future__ import annotations

import hashlib
from collections.abc import Callable, Mapping
from datetime import UTC, datetime

from .analyze import FORMULA_VERSION
from .collect import (
    CollectionResult,
    CollectionStatus,
    Requester,
    SourceConfig,
    collect_source,
    requests_requester,
)
from .contracts import AsOfMode, Observation, SignalEvent
from .detect import detect_collection_result, queue_signal
from .report import CodeResearchPipeline
from .store import ResearchStore
from .worker import ResearchWorker


def bootstrap_signal(result: CollectionResult, *, detected_at: datetime) -> SignalEvent | None:
    """Create one clearly labelled baseline report after an initial historical load."""

    if not result.is_backfill or not result.facts:
        return None
    latest: dict[tuple[str, str, str], Observation] = {}
    for fact in result.facts:
        key = (fact.entity_id, fact.metric_id, fact.seasonal_adjustment)
        previous = latest.get(key)
        if previous is None or fact.period.identity() > previous.period.identity():
            latest[key] = fact
    selected = tuple(sorted(latest.values(), key=lambda fact: fact.fact_id))
    identity = "baseline-v2|" + result.source_id + "|" + "|".join(
        fact.fact_id for fact in selected
    )
    digest = hashlib.sha256(
        identity.encode()
    ).hexdigest()
    issue_hash = hashlib.sha256(f"baseline|{result.source_id}|{digest}".encode()).hexdigest()[:20]
    return SignalEvent(
        signal_id=f"signal:baseline:{digest[:20]}",
        issue_id=f"issue:{issue_hash}",
        source_id=result.source_id,
        signal_type="baseline_snapshot",
        observed_at=max(fact.retrieved_at for fact in selected),
        detected_at=detected_at,
        detector_id="baseline-snapshot",
        detector_version="v1",
        dedupe_key=digest,
        priority_reason="initial sourced history; not a new official release",
        fact_ids=tuple(fact.fact_id for fact in selected),
        raw_hashes=tuple(sorted({fact.raw_hash for fact in selected})),
        severity=1,
    )


def queue_existing_baselines(
    store: ResearchStore,
    sources: Mapping[str, SourceConfig],
    *,
    now: datetime,
) -> int:
    """Publish an initial snapshot when facts were collected before the worker started."""

    queued = 0
    reported_baselines: set[str] = set()
    for report in store.list_reports():
        issue = store.get_issue(report.issue_id)
        if (
            len(report.source_ids) == 1
            and issue is not None
            and any(signal_id.startswith("signal:baseline:") for signal_id in issue.signal_ids)
        ):
            reported_baselines.add(report.source_ids[0])
    for config in sources.values():
        if (
            not config.enabled
            or config.source_id in reported_baselines
            or store.get_watermark(config.source_id) is None
        ):
            continue
        facts = tuple(
            item
            for item in store.select_facts(source_id=config.source_id)
            if isinstance(item, Observation)
        )
        signal = bootstrap_signal(
            CollectionResult(
                source_id=config.source_id,
                status=CollectionStatus.SUCCESS,
                facts=facts,
                is_backfill=True,
            ),
            detected_at=now,
        )
        if signal is not None and store.get_issue(signal.issue_id) is None:
            queued += int(queue_signal(store, signal, now=now))
    return queued


def queue_stale_formula_reports(
    store: ResearchStore,
    sources: Mapping[str, SourceConfig],
    *,
    now: datetime,
) -> int:
    """Reanalyze published reports when their deterministic formula version changed."""

    queued = 0
    enabled = {config.source_id for config in sources.values() if config.enabled}
    for report in store.list_reports():
        if len(report.source_ids) != 1 or report.source_ids[0] not in enabled:
            continue
        metrics = store.get_report_metrics(report.report_id, report.version)
        if not metrics or all(metric.formula_version == FORMULA_VERSION for metric in metrics):
            continue
        facts = [
            item
            for item in store.select_facts(source_id=report.source_ids[0])
            if isinstance(item, Observation)
        ]
        if not facts:
            continue
        latest = max(facts, key=lambda fact: (fact.period.identity(), fact.fact_id))
        digest = hashlib.sha256(
            f"formula|{report.issue_id}|{FORMULA_VERSION}".encode()
        ).hexdigest()
        signal = SignalEvent(
            signal_id=f"signal:formula:{digest[:20]}",
            issue_id=report.issue_id,
            source_id=latest.source_id,
            signal_type="methodology_revision",
            observed_at=latest.retrieved_at,
            detected_at=now,
            detector_id="formula-version",
            detector_version=FORMULA_VERSION,
            dedupe_key=digest,
            priority_reason="deterministic analysis formula version changed",
            fact_ids=(latest.fact_id,),
            raw_hashes=(latest.raw_hash,),
            revision_of=report.signal_id,
            severity=2,
        )
        queued += int(queue_signal(store, signal, now=now))
    return queued


def create_research_worker(
    *,
    store: ResearchStore,
    sources: Mapping[str, SourceConfig],
    clock: Callable[[], datetime] | None = None,
    requester: Requester = requests_requester,
    credentials: Mapping[str, str] | None = None,
    worker_id: str = "local-research",
) -> ResearchWorker:
    """Wire approved sources to collection, detection, and report publication."""

    current_time = clock or (lambda: datetime.now(UTC))
    started_at = current_time()

    def run_source(config: SourceConfig) -> CollectionResult:
        return collect_source(
            config,
            store=store,
            requester=requester,
            clock=current_time,
            credentials=credentials,
        )

    def detect(result: CollectionResult, now: datetime) -> list[SignalEvent]:
        signals = detect_collection_result(
            result,
            detected_at=now,
            live_monitoring_started_at=started_at,
        )
        baseline = None
        if result.is_backfill:
            current_facts = tuple(
                item
                for item in store.select_facts(
                    mode=AsOfMode.RECORDED,
                    as_of=now,
                    source_id=result.source_id,
                )
                if isinstance(item, Observation)
            )
            baseline = bootstrap_signal(
                CollectionResult(
                    source_id=result.source_id,
                    status=result.status,
                    facts=current_facts,
                    is_backfill=True,
                ),
                detected_at=now,
            )
        if baseline is not None:
            signals.append(baseline)
        return signals

    return ResearchWorker(
        worker_id=worker_id,
        store=store,
        sources=sources,
        source_runner=run_source,
        detector=detect,
        clock=current_time,
        job_handler=CodeResearchPipeline(store, clock=current_time),
    )
