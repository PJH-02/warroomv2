"""S6 worker failure/recovery behavior remains bounded and restartable."""

from __future__ import annotations

from pathlib import Path

from tests.research.test_worker import NOW, disabled_config, make_job
from warroom.research.collect import CollectionResult, CollectionStatus
from warroom.research.contracts import JobStatus
from warroom.research.store import ResearchStore
from warroom.research.worker import ResearchWorker


def test_repeated_handler_failure_becomes_terminal_without_infinite_retry(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    store.enqueue_job_once(make_job())
    worker = ResearchWorker(
        worker_id="recovery-worker",
        store=store,
        sources={"DISABLED": disabled_config()},
        source_runner=lambda _config: CollectionResult("DISABLED", CollectionStatus.DISABLED),
        detector=lambda _result, _now: [],
        clock=lambda: NOW,
        job_handler=lambda _job: _raise_failure(),
        max_job_attempts=1,
    )
    try:
        for _ in range(30):
            worker.tick()
            job = store.get_job("job-1")
            if job is not None and job.status is JobStatus.FAILED:
                break
        failed = store.get_job("job-1")
        assert failed is not None
        assert failed.status is JobStatus.FAILED
        assert failed.retry_at is None
        assert failed.result_ref == "error:RuntimeError"
    finally:
        worker.close()


def test_worker_rejects_nonpositive_retry_limit(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")

    try:
        ResearchWorker(
            worker_id="invalid-worker",
            store=store,
            sources={},
            source_runner=lambda _config: CollectionResult("unused", CollectionStatus.EMPTY),
            detector=lambda _result, _now: [],
            clock=lambda: NOW,
            max_job_attempts=0,
        )
    except ValueError as error:
        assert "max_job_attempts" in str(error)
    else:
        raise AssertionError("nonpositive retry limit must fail")


def _raise_failure() -> str:
    raise RuntimeError("fixture failure")
