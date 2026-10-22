"""Run a fixed, accelerated one-day replay of the local research pipeline."""

from __future__ import annotations

import argparse
import json
import statistics
import tempfile
import time
import tracemalloc
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from warroom.research.contracts import (
    JobStatus,
    Observation,
    PeriodKind,
    ReportingPeriod,
    SignalEvent,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.detect import queue_signal
from warroom.research.report import CodeResearchPipeline
from warroom.research.store import ResearchStore

REPLAY_START = datetime(2026, 9, 17, tzinfo=UTC)
SOURCES = ("BLS", "FRED", "ECOS", "KOSIS")


@dataclass(frozen=True)
class StageMeasurement:
    count: int
    p50_ms: float
    p95_ms: float
    total_ms: float


def _summarize(samples: list[float]) -> StageMeasurement:
    ordered = sorted(samples)
    p95_index = min(len(ordered) - 1, max(0, int(len(ordered) * 0.95) - 1))
    return StageMeasurement(
        count=len(ordered),
        p50_ms=round(statistics.median(ordered), 3),
        p95_ms=round(ordered[p95_index], 3),
        total_ms=round(sum(ordered), 3),
    )


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000


def _measure_report_read(store: ResearchStore) -> float:
    started = time.perf_counter()
    store.list_reports()
    return _elapsed_ms(started)


def _seed_source(store: ResearchStore, source_id: str, history: int) -> list[Observation]:
    retrieved_at = REPLAY_START
    record = store.put_raw(
        f"{source_id}:fixed-history:{history}".encode(),
        source_id=source_id,
        natural_key=f"{source_id}:fixed-history",
        source_url=f"https://example.test/{source_id.lower()}/fixed-history",
        provider_locator="fixed-history",
        rights_status="benchmark_fixture",
        retrieved_at=retrieved_at,
    )
    observations = [
        Observation(
            fact_id=f"{source_id}:BENCHMARK:{offset}",
            source_record_id=record.source_record_id,
            source_id=source_id,
            provider_natural_key="BENCHMARK_INDEX",
            entity_id=f"{source_id}:ENTITY",
            metric_id="BENCHMARK_INDEX",
            period=ReportingPeriod(
                kind=PeriodKind.INSTANT,
                instant=date(2023, 1, 1) + timedelta(days=offset),
            ),
            value=Decimal(100) + Decimal(offset) / Decimal(10),
            unit=Unit.INDEX_POINTS,
            value_status=ValueStatus.OBSERVED,
            seasonal_adjustment="SA",
            published_at=date(2023, 1, 1) + timedelta(days=offset),
            published_time_precision=TimePrecision.DATE,
            available_at=date(2023, 1, 1) + timedelta(days=offset),
            available_time_precision=TimePrecision.DATE,
            retrieved_at=retrieved_at,
            raw_hash=record.raw_hash,
        )
        for offset in range(history)
    ]
    store.append_facts(observations)
    return observations


def run_replay(*, hours: int, history: int) -> dict[str, object]:
    with tempfile.TemporaryDirectory(prefix="warroom-benchmark-") as directory:
        store = ResearchStore(Path(directory) / "research.sqlite")
        tracemalloc.start()
        ingest_samples: list[float] = []
        queue_samples: list[float] = []
        analysis_samples: list[float] = []
        read_samples: list[float] = []
        observations_by_source: dict[str, list[Observation]] = {}
        for source_id in SOURCES:
            started = time.perf_counter()
            observations_by_source[source_id] = _seed_source(store, source_id, history)
            ingest_samples.append(_elapsed_ms(started))
        for hour in range(hours):
            for source_id in SOURCES:
                latest = observations_by_source[source_id][-1]
                signal = SignalEvent(
                    signal_id=f"signal:{source_id}:{hour}",
                    issue_id=f"issue:{source_id}:{hour}",
                    source_id=source_id,
                    signal_type="official_release",
                    observed_at=latest.retrieved_at,
                    detected_at=REPLAY_START + timedelta(hours=hour),
                    detector_id="accelerated-replay",
                    detector_version="v1",
                    dedupe_key=f"dedupe:{source_id}:{hour}",
                    priority_reason="fixed accelerated replay",
                    fact_ids=(latest.fact_id,),
                    raw_hashes=(latest.raw_hash,),
                    severity=1 + hour % 5,
                )
                started = time.perf_counter()
                if not queue_signal(store, signal, now=signal.detected_at):
                    raise RuntimeError("fixed replay unexpectedly deduplicated a signal")
                queue_samples.append(_elapsed_ms(started))
        pipeline = CodeResearchPipeline(store, clock=lambda: REPLAY_START + timedelta(days=1))
        claim_time = REPLAY_START + timedelta(days=1)
        processed_sources: list[str] = []
        with ThreadPoolExecutor(max_workers=1) as readers:
            while True:
                job = store.claim_next_job("benchmark", now=claim_time)
                if job is None:
                    break
                processed_sources.append(job.source_id or "legacy")
                read_future = readers.submit(_measure_report_read, store)
                started = time.perf_counter()
                result_ref = pipeline(job)
                analysis_samples.append(_elapsed_ms(started))
                store.save_job(
                    job.model_copy(
                        update={
                            "status": JobStatus.SUCCEEDED,
                            "updated_at": claim_time,
                            "lease_owner": None,
                            "result_ref": result_ref,
                        }
                    )
                )
                read_samples.append(read_future.result())
                claim_time += timedelta(milliseconds=1)
        first_source = SOURCES[0]
        first_hash = observations_by_source[first_source][0].raw_hash
        started = time.perf_counter()
        archived = store.archive_raw(first_hash, Path(directory) / "cold", evict_local=True)
        archive_ms = _elapsed_ms(started)
        started = time.perf_counter()
        store.restore_archived_raw(first_hash)
        restore_ms = _elapsed_ms(started)
        _, peak_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        first_round = processed_sources[: len(SOURCES)]
        fair_prefix = len(first_round) == len(SOURCES) and set(first_round) == set(SOURCES)
        return {
            "fixture": {
                "hours": hours,
                "sources": len(SOURCES),
                "history_per_source": history,
                "jobs": hours * len(SOURCES),
                "accelerated_replay_only": True,
            },
            "measurements": {
                "ingest": asdict(_summarize(ingest_samples)),
                "queue": asdict(_summarize(queue_samples)),
                "analysis_chart_publish": asdict(_summarize(analysis_samples)),
                "concurrent_read": asdict(_summarize(read_samples)),
                "archive_ms": round(archive_ms, 3),
                "restore_ms": round(restore_ms, 3),
                "peak_tracemalloc_bytes": peak_bytes,
                "hot_storage_bytes": store.storage_usage().compressed_bytes,
                "cold_object_bytes": archived.compressed_bytes,
            },
            "checks": {
                "all_jobs_processed": len(processed_sources) == hours * len(SOURCES),
                "first_round_source_fair": fair_prefix,
                "queue_empty": store.queue_length() == 0,
                "reports": len(store.list_reports()),
            },
        }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--hours", type=int, default=24)
    parser.add_argument("--history", type=int, default=120)
    args = parser.parse_args()
    if args.hours < 1 or args.history < 12:
        parser.error("hours must be positive and history must be at least 12")
    result = run_replay(hours=args.hours, history=args.history)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    checks = result["checks"]
    return 0 if isinstance(checks, dict) and all(checks.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
