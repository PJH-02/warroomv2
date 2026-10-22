"""Single-process autonomous monitor with bounded collection and persistent jobs."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timedelta

from .collect import CollectionResult, CollectionStatus, SourceConfig
from .contracts import Job, JobStatus, SignalEvent, SourceHealth, SourceHealthStatus
from .detect import queue_signal
from .store import ResearchStore

Clock = Callable[[], datetime]
SourceRunner = Callable[[SourceConfig], CollectionResult]
Detector = Callable[[CollectionResult, datetime], list[SignalEvent]]
JobHandler = Callable[[Job], str | None]


class WorkerAlreadyRunningError(RuntimeError):
    """Raised when another live worker owns the same research database."""


class ResearchWorker:
    """Keep source monitoring responsive while collection and research jobs run elsewhere."""

    def __init__(
        self,
        *,
        worker_id: str,
        store: ResearchStore,
        sources: Mapping[str, SourceConfig],
        source_runner: SourceRunner,
        detector: Detector,
        clock: Clock,
        job_handler: JobHandler | None = None,
        collection_workers: int = 2,
        max_job_attempts: int = 3,
        lock_timeout: timedelta = timedelta(minutes=2),
    ) -> None:
        if collection_workers < 1:
            raise ValueError("collection_workers must be positive")
        if max_job_attempts < 1:
            raise ValueError("max_job_attempts must be positive")
        self.worker_id = worker_id
        self.store = store
        self.sources = dict(sources)
        self.source_runner = source_runner
        self.detector = detector
        self.clock = clock
        self.job_handler = job_handler
        self.max_job_attempts = max_job_attempts
        self.lock_timeout = lock_timeout
        self._collection_executor = ThreadPoolExecutor(
            max_workers=collection_workers,
            thread_name_prefix="research-collect",
        )
        self._job_executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research-job")
        self._collection_futures: dict[str, Future[CollectionResult]] = {}
        self._job_futures: dict[str, tuple[Job, Future[str | None]]] = {}
        self._started = False
        self._closed = False

    def tick(self) -> None:
        """Advance heartbeat, completed futures, due collection, and one job without waiting."""

        if self._closed:
            raise RuntimeError("Worker is closed")
        now = self.clock()
        if not self._started:
            acquired = self.store.acquire_worker_lock(
                self.worker_id,
                now=now,
                stale_before=now - self.lock_timeout,
            )
            if not acquired:
                raise WorkerAlreadyRunningError("Another worker owns this research database")
            self.store.recover_interrupted_jobs(now=now)
            self._initialize_disabled_sources(now)
            self._started = True
        elif not self.store.acquire_worker_lock(
            self.worker_id,
            now=now,
            stale_before=now - self.lock_timeout,
        ):
            raise WorkerAlreadyRunningError("Worker lock was lost")

        self._drain_collection_futures(now)
        self._drain_job_futures(now)
        self._submit_due_sources(now)
        self._submit_one_job(now)

    def run_forever(
        self,
        stop_event: threading.Event,
        *,
        poll_interval_seconds: float = 1.0,
        sleeper: Callable[[float], None] = time.sleep,
    ) -> None:
        """Run short ticks until stopped; all long work stays in bounded executors."""

        while not stop_event.is_set():
            self.tick()
            sleeper(poll_interval_seconds)

    def close(self) -> None:
        """Release the single-worker lock and stop accepting new work."""

        if self._closed:
            return
        if self._started:
            self.store.release_worker_lock(self.worker_id)
        self._collection_executor.shutdown(wait=False, cancel_futures=True)
        self._job_executor.shutdown(wait=False, cancel_futures=True)
        self._closed = True

    @property
    def in_flight_sources(self) -> frozenset[str]:
        return frozenset(self._collection_futures)

    @property
    def in_flight_jobs(self) -> frozenset[str]:
        return frozenset(self._job_futures)

    def _initialize_disabled_sources(self, now: datetime) -> None:
        for config in self.sources.values():
            if not config.enabled:
                self.store.save_source_health(
                    SourceHealth(
                        source_id=config.source_id,
                        status=SourceHealthStatus.DISABLED,
                        next_due_at=None,
                        disabled_reason=config.disabled_reason,
                        queue_length=self.store.queue_length(),
                    )
                )

    def _submit_due_sources(self, now: datetime) -> None:
        for source_id, config in self.sources.items():
            if not config.enabled or source_id in self._collection_futures:
                continue
            health = self.store.get_source_health(source_id)
            if health is not None and health.next_due_at is not None and health.next_due_at > now:
                continue
            self.store.save_source_health(
                SourceHealth(
                    source_id=source_id,
                    status=health.status if health is not None else SourceHealthStatus.EMPTY,
                    last_attempt_at=now,
                    last_success_at=None if health is None else health.last_success_at,
                    freshest_observation_at=(
                        None if health is None else health.freshest_observation_at
                    ),
                    next_due_at=now + timedelta(seconds=config.interval_seconds),
                    failure_reason=None,
                    queue_length=self.store.queue_length(),
                )
            )
            self._collection_futures[source_id] = self._collection_executor.submit(
                self.source_runner, config
            )

    def _drain_collection_futures(self, now: datetime) -> None:
        for source_id, future in list(self._collection_futures.items()):
            if not future.done():
                continue
            config = self.sources[source_id]
            previous_health = self.store.get_source_health(source_id)
            try:
                result = future.result()
            except Exception as exc:
                completed_at = max(now, self.clock())
                self._save_collection_health(
                    config,
                    completed_at,
                    status=SourceHealthStatus.FAILED,
                    previous=previous_health,
                    failure_reason=_safe_exception_message(exc),
                )
            else:
                completed_at = max(
                    now,
                    self.clock(),
                    *(fact.retrieved_at for fact in result.facts),
                )
                status = {
                    CollectionStatus.SUCCESS: SourceHealthStatus.HEALTHY,
                    CollectionStatus.EMPTY: SourceHealthStatus.EMPTY,
                    CollectionStatus.FAILED: SourceHealthStatus.FAILED,
                    CollectionStatus.DISABLED: SourceHealthStatus.DISABLED,
                    CollectionStatus.UNSUPPORTED: SourceHealthStatus.UNSUPPORTED,
                }[result.status]
                self._save_collection_health(
                    config,
                    completed_at,
                    status=status,
                    previous=previous_health,
                    result=result,
                    failure_reason=result.error_message,
                )
                if result.status in {CollectionStatus.SUCCESS, CollectionStatus.EMPTY}:
                    for signal in self.detector(result, completed_at):
                        queue_signal(self.store, signal, now=completed_at)
                    refreshed = self.store.get_source_health(source_id)
                    if refreshed is not None:
                        self.store.save_source_health(
                            refreshed.model_copy(update={"queue_length": self.store.queue_length()})
                        )
            del self._collection_futures[source_id]

    def _save_collection_health(
        self,
        config: SourceConfig,
        now: datetime,
        *,
        status: SourceHealthStatus,
        previous: SourceHealth | None,
        result: CollectionResult | None = None,
        failure_reason: str | None = None,
    ) -> None:
        successful = status in {SourceHealthStatus.HEALTHY, SourceHealthStatus.EMPTY}
        freshest = None if previous is None else previous.freshest_observation_at
        if result is not None and result.facts:
            dates = [fact.period.instant or fact.period.end for fact in result.facts]
            freshest = max(value for value in dates if value is not None)
        self.store.save_source_health(
            SourceHealth(
                source_id=config.source_id,
                status=status,
                last_attempt_at=now,
                last_success_at=(
                    now if successful else None if previous is None else previous.last_success_at
                ),
                freshest_observation_at=freshest,
                next_due_at=now + timedelta(seconds=config.interval_seconds),
                failure_reason=failure_reason if not successful else None,
                disabled_reason=config.disabled_reason
                if status is SourceHealthStatus.DISABLED
                else None,
                queue_length=self.store.queue_length(),
            )
        )

    def _submit_one_job(self, now: datetime) -> None:
        if self.job_handler is None or self._job_futures:
            return
        job = self.store.claim_next_job(self.worker_id, now=now)
        if job is None:
            return
        self._job_futures[job.job_id] = (job, self._job_executor.submit(self.job_handler, job))

    def _drain_job_futures(self, now: datetime) -> None:
        for job_id, (job, future) in list(self._job_futures.items()):
            if not future.done():
                continue
            completed_at = max(now, self.clock(), job.created_at)
            try:
                result_ref = future.result()
            except Exception as exc:
                terminal = job.attempt >= self.max_job_attempts
                updated = job.model_copy(
                    update={
                        "status": JobStatus.FAILED if terminal else JobStatus.RETRYING,
                        "updated_at": completed_at,
                        "retry_at": None if terminal else completed_at + timedelta(minutes=5),
                        "lease_owner": None,
                        "result_ref": f"error:{type(exc).__name__}",
                    }
                )
            else:
                updated = job.model_copy(
                    update={
                        "status": JobStatus.SUCCEEDED,
                        "updated_at": completed_at,
                        "result_ref": result_ref,
                        "retry_at": None,
                        "lease_owner": None,
                    }
                )
            self.store.save_job(updated)
            del self._job_futures[job_id]


def _safe_exception_message(exc: Exception) -> str:
    name = type(exc).__name__
    return f"{name}: source attempt failed"
