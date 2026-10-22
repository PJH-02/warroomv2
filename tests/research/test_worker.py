"""Autonomous worker isolation, restart, lock, claim, and heartbeat tests."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from warroom.research.collect import (
    CollectionResult,
    CollectionStatus,
    SeriesConfig,
    SourceConfig,
)
from warroom.research.contracts import Job, JobStatus, SourceHealthStatus, Unit
from warroom.research.store import ResearchStore
from warroom.research.worker import ResearchWorker, WorkerAlreadyRunningError

NOW = datetime(2026, 9, 17, 9, 0, tzinfo=UTC)


class MutableClock:
    def __init__(self, value: datetime) -> None:
        self.value = value

    def __call__(self) -> datetime:
        return self.value


def source_config(source_id: str) -> SourceConfig:
    return SourceConfig(
        source_id=source_id,
        adapter="bls",
        enabled=True,
        live_verified=True,
        endpoint=f"https://example.test/{source_id}",
        rights_status="fixture",
        interval_seconds=60,
        timeout_seconds=5,
        max_attempts=1,
        series=(
            SeriesConfig(
                provider_series_id=f"{source_id}_SERIES",
                entity_id="US",
                metric_id=f"{source_id}_METRIC",
                unit=Unit.INDEX_POINTS,
                seasonal_adjustment="SA",
                frequency="monthly",
            ),
        ),
    )


def disabled_config() -> SourceConfig:
    return SourceConfig(
        source_id="DISABLED",
        adapter="disabled",
        enabled=False,
        live_verified=False,
        disabled_reason="fixture-disabled",
        endpoint="https://example.invalid/disabled",
        rights_status="fixture",
        interval_seconds=60,
        timeout_seconds=5,
        max_attempts=1,
    )


def test_failed_source_does_not_block_unrelated_source(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    release_a = threading.Event()
    finished_a = threading.Event()
    finished_b = threading.Event()

    def runner(config: SourceConfig) -> CollectionResult:
        if config.source_id == "A":
            release_a.wait(1)
            finished_a.set()
            raise RuntimeError("source A failed")
        finished_b.set()
        return CollectionResult(config.source_id, CollectionStatus.SUCCESS)

    worker = ResearchWorker(
        worker_id="worker-1",
        store=store,
        sources={"A": source_config("A"), "B": source_config("B")},
        source_runner=runner,
        detector=lambda _result, _now: [],
        clock=lambda: NOW,
    )
    try:
        worker.tick()
        assert finished_b.wait(1)
        _tick_until(
            worker, lambda: store.get_source_health("B").status is SourceHealthStatus.HEALTHY
        )
        assert "A" in worker.in_flight_sources
        release_a.set()
        assert finished_a.wait(1)
        _tick_until(
            worker, lambda: store.get_source_health("A").status is SourceHealthStatus.FAILED
        )
        assert store.get_source_health("B").status is SourceHealthStatus.HEALTHY
    finally:
        release_a.set()
        worker.close()


def test_restart_recovers_running_job_to_retry_queue(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    store.save_job(make_job(status=JobStatus.RUNNING, lease_owner="dead-worker"))
    worker = ResearchWorker(
        worker_id="replacement",
        store=store,
        sources={"DISABLED": disabled_config()},
        source_runner=lambda _config: CollectionResult("DISABLED", CollectionStatus.DISABLED),
        detector=lambda _result, _now: [],
        clock=lambda: NOW,
    )
    try:
        worker.tick()
        recovered = store.get_job("job-1")
        assert recovered is not None
        assert recovered.status is JobStatus.RETRYING
        assert recovered.lease_owner is None
    finally:
        worker.close()


def test_job_is_claimed_once_under_concurrent_claimers(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    store.enqueue_job_once(make_job())
    barrier = threading.Barrier(2)

    def claim(worker_id: str) -> Job | None:
        barrier.wait()
        return store.claim_next_job(worker_id, now=NOW)

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(claim, ("worker-a", "worker-b")))

    claimed = [result for result in results if result is not None]
    assert len(claimed) == 1
    assert claimed[0].attempt == 1


def test_claim_rotates_sources_before_draining_one_source(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    for job in (
        make_job(job_id="a-high", source_id="A", priority=100),
        make_job(job_id="a-low", source_id="A", priority=1),
        make_job(job_id="b", source_id="B", priority=10),
    ):
        store.enqueue_job_once(job)

    first = store.claim_next_job("worker", now=NOW)
    assert first is not None and first.job_id == "a-high"
    store.save_job(first.model_copy(update={"status": JobStatus.SUCCEEDED, "updated_at": NOW}))
    second = store.claim_next_job("worker", now=NOW + timedelta(seconds=1))

    assert second is not None and second.job_id == "b"


def test_second_worker_is_blocked_while_long_job_allows_heartbeat_and_collection(
    tmp_path: Path,
) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    store.enqueue_job_once(make_job())
    clock = MutableClock(NOW)
    job_started = threading.Event()
    release_job = threading.Event()
    job_finished = threading.Event()
    collection_finished = threading.Event()

    def handle_job(_job: Job) -> str:
        job_started.set()
        release_job.wait(1)
        job_finished.set()
        return "result:job-1"

    def runner(config: SourceConfig) -> CollectionResult:
        collection_finished.set()
        return CollectionResult(config.source_id, CollectionStatus.SUCCESS)

    first = ResearchWorker(
        worker_id="worker-1",
        store=store,
        sources={"BLS": source_config("BLS")},
        source_runner=runner,
        detector=lambda _result, _now: [],
        clock=clock,
        job_handler=handle_job,
    )
    second = ResearchWorker(
        worker_id="worker-2",
        store=store,
        sources={"DISABLED": disabled_config()},
        source_runner=lambda _config: CollectionResult("DISABLED", CollectionStatus.DISABLED),
        detector=lambda _result, _now: [],
        clock=clock,
    )
    try:
        first.tick()
        assert job_started.wait(1)
        assert collection_finished.wait(1)
        clock.value += timedelta(seconds=30)
        _tick_until(
            first,
            lambda: store.get_source_health("BLS").status is SourceHealthStatus.HEALTHY,
        )
        assert "job-1" in first.in_flight_jobs
        with pytest.raises(WorkerAlreadyRunningError):
            second.tick()
        release_job.set()
        assert job_finished.wait(1)
        _tick_until(first, lambda: store.get_job("job-1").status is JobStatus.SUCCEEDED)
        assert store.get_job("job-1").result_ref == "result:job-1"
    finally:
        release_job.set()
        second.close()
        first.close()


def make_job(
    *,
    job_id: str = "job-1",
    source_id: str | None = None,
    priority: int = 0,
    status: JobStatus = JobStatus.QUEUED,
    lease_owner: str | None = None,
) -> Job:
    return Job(
        job_id=job_id,
        step="research",
        status=status,
        attempt=0,
        created_at=NOW,
        updated_at=NOW,
        source_id=source_id,
        dedupe_key=f"job-dedupe:{job_id}",
        priority=priority,
        lease_owner=lease_owner,
    )


def _tick_until(worker: ResearchWorker, condition, attempts: int = 50) -> None:  # type: ignore[no-untyped-def]
    for _ in range(attempts):
        worker.tick()
        if condition():
            return
        threading.Event().wait(0.005)
    raise AssertionError("worker condition was not reached")
