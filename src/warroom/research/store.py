"""Small SQLite and content-addressed raw store for typed research records."""

from __future__ import annotations

import gzip
import hashlib
import json
import os
import shutil
import sqlite3
from collections.abc import Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any, Iterator, Mapping, TypeAlias, cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from pydantic import HttpUrl

from .contracts import (
    Artifact,
    AsOfMode,
    ChartSpec,
    DerivedMetric,
    EvidencePacket,
    FinancialFact,
    Finding,
    Issue,
    Job,
    JobStatus,
    Observation,
    ReportDocument,
    SignalEvent,
    SignalStatus,
    SourceHealth,
    SourceRecord,
    TimePrecision,
)
from .evaluation import ForwardOutcome, ForwardRegistration, validate_outcome

Fact: TypeAlias = Observation | FinancialFact
SCHEMA_VERSION = 6
_SENSITIVE_QUERY_KEYS = frozenset(
    {
        "api_key",
        "apikey",
        "token",
        "access_token",
        "key",
        "authorization",
        "auth",
        "client_secret",
        "crtfc_key",
    }
)


@dataclass(frozen=True)
class WatermarkAdvance:
    """A source cursor that advances only in the fact transaction that succeeded."""

    source_id: str
    cursor: str
    updated_at: datetime


@dataclass(frozen=True)
class StorageUsage:
    """Unique raw-object usage used for a conservative capacity pre-check."""

    object_count: int
    compressed_bytes: int
    limit_bytes: int | None

    @property
    def has_capacity(self) -> bool:
        return self.limit_bytes is None or self.compressed_bytes <= self.limit_bytes


@dataclass(frozen=True)
class OrphanRawPruneResult:
    """Dry-run or completed deletion of raw files absent from the SQLite manifest."""

    candidate_hashes: tuple[str, ...]
    deleted_hashes: tuple[str, ...]
    dry_run: bool


@dataclass(frozen=True)
class ColdArchiveResult:
    """A verified cold copy and whether the local compressed object was evicted."""

    raw_hash: str
    archive_path: Path
    compressed_bytes: int
    local_evicted: bool


@dataclass(frozen=True)
class SnapshotManifest:
    """The immutable source references used for one historical research snapshot."""

    snapshot_id: str
    created_at: datetime
    raw_hashes: tuple[str, ...]
    fact_ids: tuple[str, ...]


class CapacityExceededError(RuntimeError):
    """Raised before writing a new raw object beyond the configured local capacity."""


class ResearchStore:
    """Persist research facts without changing the legacy session/artifact store.

    Every method opens its own short-lived SQLite connection.  Raw bytes are keyed by a
    SHA-256 digest computed before gzip compression; each retrieval still gets a distinct
    ``SourceRecord`` manifest.
    """

    def __init__(self, database_path: str | Path, *, max_storage_bytes: int | None = None) -> None:
        if max_storage_bytes is not None and max_storage_bytes < 0:
            raise ValueError("max_storage_bytes must be non-negative")
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.raw_root = self.database_path.parent / "raw"
        self.raw_root.mkdir(parents=True, exist_ok=True)
        self.max_storage_bytes = max_storage_bytes
        self._initialize_schema()

    def put_raw(
        self,
        payload: bytes,
        *,
        source_id: str,
        natural_key: str,
        source_url: str,
        provider_locator: str,
        rights_status: str,
        retrieved_at: datetime,
        response_status: int = 200,
        source_record_id: str | None = None,
    ) -> SourceRecord:
        """Store raw response bytes and a retrieval manifest.

        The object is deduplicated by uncompressed bytes.  A caller-supplied record ID makes
        retries idempotent; otherwise every retrieval receives a new manifest ID.
        """

        raw_hash = hashlib.sha256(payload).hexdigest()
        compressed = gzip.compress(payload, mtime=0)
        object_path = self._raw_path(raw_hash)
        if not object_path.exists():
            self._ensure_capacity(len(compressed))
            object_path.parent.mkdir(parents=True, exist_ok=True)
            temporary_path = object_path.with_name(f".{object_path.name}.{uuid4().hex}.tmp")
            temporary_path.write_bytes(compressed)
            os.replace(temporary_path, object_path)

        record = SourceRecord(
            source_record_id=source_record_id or str(uuid4()),
            source_id=source_id,
            natural_key=natural_key,
            source_url=cast(HttpUrl, _redact_url(source_url)),
            provider_locator=_redact_url(provider_locator),
            rights_status=rights_status,
            response_status=response_status,
            raw_hash=raw_hash,
            retrieved_at=retrieved_at,
        )
        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    INSERT INTO raw_objects (
                        raw_hash, compression, original_size, compressed_size,
                        relative_path, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(raw_hash) DO NOTHING
                    """,
                    (
                        raw_hash,
                        "gzip",
                        len(payload),
                        len(compressed),
                        object_path.relative_to(self.database_path.parent).as_posix(),
                        _format_datetime(retrieved_at),
                    ),
                )
                existing = connection.execute(
                    "SELECT manifest_json FROM source_records WHERE source_record_id = ?",
                    (record.source_record_id,),
                ).fetchone()
                manifest_json = _dump_model(record)
                if existing is None:
                    connection.execute(
                        """
                        INSERT INTO source_records (
                            source_record_id, source_id, natural_key, raw_hash,
                            retrieved_at, manifest_json
                        ) VALUES (?, ?, ?, ?, ?, ?)
                        """,
                        (
                            record.source_record_id,
                            record.source_id,
                            record.natural_key,
                            record.raw_hash,
                            _format_datetime(record.retrieved_at),
                            manifest_json,
                        ),
                    )
                elif str(existing["manifest_json"]) != manifest_json:
                    raise ValueError(
                        "Source record already exists with different content: "
                        f"{record.source_record_id}"
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return record

    def get_raw(self, raw_hash: str) -> bytes:
        """Restore and verify one compressed raw object by its pre-compression hash."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT raw_objects.relative_path, raw_archives.archive_path
                FROM raw_objects
                LEFT JOIN raw_archives USING (raw_hash)
                WHERE raw_objects.raw_hash = ?
                """,
                (raw_hash,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown raw hash: {raw_hash}")
        relative_path = row["relative_path"]
        if not isinstance(relative_path, str):
            raise ValueError("Stored raw path must be text")
        local_path = self.database_path.parent / relative_path
        selected_path = local_path
        if not local_path.is_file():
            archive_path = row["archive_path"]
            if not isinstance(archive_path, str):
                raise FileNotFoundError(
                    f"Raw object is not available locally or in cold storage: {raw_hash}"
                )
            selected_path = Path(archive_path)
        payload = gzip.decompress(selected_path.read_bytes())
        if hashlib.sha256(payload).hexdigest() != raw_hash:
            raise ValueError(f"Raw object hash mismatch: {raw_hash}")
        return payload

    def append_facts(
        self,
        facts: Sequence[Fact],
        *,
        watermark: WatermarkAdvance | None = None,
    ) -> int:
        """Idempotently append typed fact vintages and then advance an optional watermark."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            inserted = 0
            try:
                for fact in facts:
                    payload_json = _dump_model(fact)
                    source_row = connection.execute(
                        "SELECT raw_hash FROM source_records WHERE source_record_id = ?",
                        (fact.source_record_id,),
                    ).fetchone()
                    if source_row is None:
                        raise KeyError(f"Unknown source record: {fact.source_record_id}")
                    if str(source_row["raw_hash"]) != fact.raw_hash:
                        raise ValueError("Fact raw_hash must match its source record")
                    existing = connection.execute(
                        "SELECT payload_json FROM facts WHERE fact_id = ?", (fact.fact_id,)
                    ).fetchone()
                    if existing is not None:
                        if str(existing["payload_json"]) != payload_json:
                            raise ValueError(
                                f"Fact already exists with different content: {fact.fact_id}"
                            )
                        continue
                    kind, first_period, second_period = fact.period.identity()
                    connection.execute(
                        """
                        INSERT INTO facts (
                            fact_id, fact_kind, source_record_id, source_id, entity_id, metric_id,
                            statement, scope, taxonomy, context_id, period_kind, first_period,
                            second_period, available_at, available_precision, retrieved_at,
                            revision_key, payload_json
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        _fact_row(fact, kind, first_period, second_period, payload_json),
                    )
                    inserted += 1
                if watermark is not None:
                    connection.execute(
                        """
                        INSERT INTO watermarks (source_id, cursor, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(source_id) DO UPDATE SET
                            cursor = excluded.cursor,
                            updated_at = excluded.updated_at
                        """,
                        (
                            watermark.source_id,
                            watermark.cursor,
                            _format_datetime(watermark.updated_at),
                        ),
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return inserted

    def select_facts(
        self,
        *,
        mode: AsOfMode = AsOfMode.CURRENT,
        as_of: datetime | None = None,
        source_id: str | None = None,
        entity_id: str | None = None,
        metric_id: str | None = None,
        strict_time_precision: bool = False,
    ) -> list[Fact]:
        """Select current, official-available, or system-recorded fact vintages.

        ``HISTORICAL`` includes only facts available by the cutoff. In strict mode, a date-only
        or unknown provider availability time is excluded so it cannot silently drive a decision.
        ``RECORDED`` instead answers what this system had retrieved by the cutoff.
        """

        if mode is not AsOfMode.CURRENT and as_of is None:
            raise ValueError("Historical and recorded queries require as_of")
        if as_of is not None and (as_of.tzinfo is None or as_of.utcoffset() is None):
            raise ValueError("as_of must include a timezone")

        clauses: list[str] = []
        params: list[str] = []
        for column, value in (
            ("source_id", source_id),
            ("entity_id", entity_id),
            ("metric_id", metric_id),
        ):
            if value is not None:
                clauses.append(f"{column} = ?")
                params.append(value)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT revision_key, available_at, available_precision, retrieved_at, payload_json
                FROM facts
                {where}
                """,
                tuple(params),
            ).fetchall()

        selected: dict[str, Fact] = {}
        for row in rows:
            fact = _fact_from_json(str(row["payload_json"]))
            if not _eligible(fact, mode, as_of, strict_time_precision):
                continue
            revision_key = str(row["revision_key"])
            existing = selected.get(revision_key)
            if existing is None or _is_newer(fact, existing, mode):
                selected[revision_key] = fact
        return sorted(selected.values(), key=lambda fact: fact.fact_id)

    def get_facts_by_ids(self, fact_ids: Sequence[str]) -> list[Fact]:
        """Return exact fact vintages in caller order and fail on missing references."""

        if not fact_ids:
            return []
        unique_ids = tuple(dict.fromkeys(fact_ids))
        placeholders = ",".join("?" for _ in unique_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT fact_id, payload_json FROM facts WHERE fact_id IN ({placeholders})",
                unique_ids,
            ).fetchall()
        by_id = {str(row["fact_id"]): _fact_from_json(str(row["payload_json"])) for row in rows}
        missing = [fact_id for fact_id in unique_ids if fact_id not in by_id]
        if missing:
            raise KeyError(f"Unknown fact ids: {', '.join(missing)}")
        return [by_id[fact_id] for fact_id in unique_ids]

    def save_job(self, job: Job) -> Job:
        """Persist or replace a restartable job and its raw-object pins."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._require_raw_hashes(connection, job.raw_hashes)
                connection.execute(
                    """
                    INSERT INTO jobs (
                        job_id, step, status, attempt, created_at, updated_at, retry_at,
                        issue_id, dedupe_key, priority, lease_owner, raw_hashes_json, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET
                        step = excluded.step,
                        status = excluded.status,
                        attempt = excluded.attempt,
                        updated_at = excluded.updated_at,
                        retry_at = excluded.retry_at,
                        issue_id = excluded.issue_id,
                        dedupe_key = excluded.dedupe_key,
                        priority = excluded.priority,
                        lease_owner = excluded.lease_owner,
                        raw_hashes_json = excluded.raw_hashes_json,
                        payload_json = excluded.payload_json
                    """,
                    (
                        job.job_id,
                        job.step,
                        job.status.value,
                        job.attempt,
                        _format_datetime(job.created_at),
                        _format_datetime(job.updated_at),
                        _format_optional_datetime(job.retry_at),
                        job.issue_id,
                        job.dedupe_key,
                        job.priority,
                        job.lease_owner,
                        _dump_json(list(job.raw_hashes)),
                        _dump_model(job),
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return job

    def get_job(self, job_id: str) -> Job | None:
        """Return one persisted job."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM jobs WHERE job_id = ?", (job_id,)
            ).fetchone()
        return None if row is None else Job.model_validate_json(str(row["payload_json"]))

    def enqueue_job_once(self, job: Job) -> bool:
        """Insert a queued job once without replacing an existing result or lease."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._require_raw_hashes(connection, job.raw_hashes)
                inserted = self._insert_job_once(connection, job)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return inserted

    def claim_next_job(self, worker_id: str, *, now: datetime) -> Job | None:
        """Atomically claim one due queued/retrying job for a single worker."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                rows = connection.execute(
                    """
                    SELECT payload_json FROM jobs
                    WHERE status IN (?, ?) AND (retry_at IS NULL OR retry_at <= ?)
                    """,
                    (JobStatus.QUEUED.value, JobStatus.RETRYING.value, _format_datetime(now)),
                ).fetchall()
                if not rows:
                    connection.commit()
                    return None
                eligible = [Job.model_validate_json(str(row["payload_json"])) for row in rows]
                history_rows = connection.execute(
                    "SELECT payload_json FROM jobs WHERE status IN (?, ?, ?)",
                    (
                        JobStatus.RUNNING.value,
                        JobStatus.SUCCEEDED.value,
                        JobStatus.FAILED.value,
                    ),
                ).fetchall()
                last_dispatch: dict[str, datetime] = {}
                for history_row in history_rows:
                    historical = Job.model_validate_json(str(history_row["payload_json"]))
                    source = historical.source_id or "__legacy__"
                    previous = last_dispatch.get(source)
                    if previous is None or historical.updated_at > previous:
                        last_dispatch[source] = historical.updated_at
                never_dispatched = datetime.min.replace(tzinfo=now.tzinfo)
                queued = min(
                    eligible,
                    key=lambda item: (
                        last_dispatch.get(item.source_id or "__legacy__", never_dispatched),
                        -item.priority,
                        item.created_at,
                        item.job_id,
                    ),
                )
                claimed = queued.model_copy(
                    update={
                        "status": JobStatus.RUNNING,
                        "attempt": queued.attempt + 1,
                        "updated_at": now,
                        "lease_owner": worker_id,
                    }
                )
                self._update_job(connection, claimed)
                connection.commit()
                return claimed
            except Exception:
                connection.rollback()
                raise

    def recover_interrupted_jobs(self, *, now: datetime) -> int:
        """Return all jobs left running by a stopped process to the retry queue."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                rows = connection.execute(
                    "SELECT payload_json FROM jobs WHERE status = ?",
                    (JobStatus.RUNNING.value,),
                ).fetchall()
                for row in rows:
                    running = Job.model_validate_json(str(row["payload_json"]))
                    recovered = running.model_copy(
                        update={
                            "status": JobStatus.RETRYING,
                            "updated_at": now,
                            "retry_at": now,
                            "lease_owner": None,
                        }
                    )
                    self._update_job(connection, recovered)
                connection.commit()
                return len(rows)
            except Exception:
                connection.rollback()
                raise

    def queue_length(self) -> int:
        """Return the number of queued, retrying, or running jobs."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) AS count FROM jobs WHERE status IN (?, ?, ?)",
                (JobStatus.QUEUED.value, JobStatus.RETRYING.value, JobStatus.RUNNING.value),
            ).fetchone()
        return 0 if row is None else int(row["count"])

    def record_signal_bundle(self, signal: SignalEvent, issue: Issue, job: Job) -> bool:
        """Atomically persist a new signal, its issue version, and one research job."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                duplicate = connection.execute(
                    "SELECT 1 FROM signals WHERE dedupe_key = ?", (signal.dedupe_key,)
                ).fetchone()
                if duplicate is not None:
                    connection.commit()
                    return False
                self._require_raw_hashes(connection, signal.raw_hashes)
                superseded_rows = connection.execute(
                    """
                    SELECT payload_json FROM jobs
                    WHERE issue_id = ? AND status IN (?, ?)
                    """,
                    (signal.issue_id, JobStatus.QUEUED.value, JobStatus.RETRYING.value),
                ).fetchall()
                for row in superseded_rows:
                    superseded = Job.model_validate_json(str(row["payload_json"]))
                    self._update_job(
                        connection,
                        superseded.model_copy(
                            update={
                                "status": JobStatus.CANCELLED,
                                "updated_at": signal.detected_at,
                                "retry_at": None,
                                "lease_owner": None,
                                "result_ref": f"superseded:{job.job_id}",
                            }
                        ),
                    )
                connection.execute(
                    """
                    INSERT INTO signals (
                        signal_id, dedupe_key, issue_id, status, detected_at, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        signal.signal_id,
                        signal.dedupe_key,
                        signal.issue_id,
                        signal.status.value,
                        _format_datetime(signal.detected_at),
                        _dump_model(signal),
                    ),
                )
                connection.execute(
                    """
                    INSERT INTO issues (
                        issue_id, dedupe_key, version, status, updated_at, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(issue_id) DO UPDATE SET
                        version = excluded.version,
                        status = excluded.status,
                        updated_at = excluded.updated_at,
                        payload_json = excluded.payload_json
                    """,
                    (
                        issue.issue_id,
                        issue.dedupe_key,
                        issue.version,
                        issue.status.value,
                        _format_datetime(issue.updated_at),
                        _dump_model(issue),
                    ),
                )
                self._insert_job_once(connection, job)
                connection.commit()
                return True
            except Exception:
                connection.rollback()
                raise

    def get_issue(self, issue_id: str) -> Issue | None:
        """Return one persisted issue."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM issues WHERE issue_id = ?", (issue_id,)
            ).fetchone()
        return None if row is None else Issue.model_validate_json(str(row["payload_json"]))

    def get_issue_by_dedupe_key(self, dedupe_key: str) -> Issue | None:
        """Return the current version of an issue grouping key."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM issues WHERE dedupe_key = ?", (dedupe_key,)
            ).fetchone()
        return None if row is None else Issue.model_validate_json(str(row["payload_json"]))

    def get_signal(self, signal_id: str) -> SignalEvent | None:
        """Return one immutable detected signal."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM signals WHERE signal_id = ?", (signal_id,)
            ).fetchone()
        return None if row is None else SignalEvent.model_validate_json(str(row["payload_json"]))

    def get_signal_by_dedupe_key(self, dedupe_key: str) -> SignalEvent | None:
        """Resolve the exact signal that created a job, not the latest issue revision."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM signals WHERE dedupe_key = ?", (dedupe_key,)
            ).fetchone()
        return None if row is None else SignalEvent.model_validate_json(str(row["payload_json"]))

    def expire_due_issues(self, *, now: datetime) -> int:
        """Transition expired issues with a reason while preserving their history."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                rows = connection.execute("SELECT payload_json FROM issues").fetchall()
                expired_count = 0
                for row in rows:
                    issue = Issue.model_validate_json(str(row["payload_json"]))
                    if (
                        issue.expires_at is None
                        or issue.expires_at > now
                        or issue.status is SignalStatus.EXPIRED
                    ):
                        continue
                    expired = issue.model_copy(
                        update={
                            "status": SignalStatus.EXPIRED,
                            "updated_at": now,
                            "status_reason": "ttl_elapsed",
                        }
                    )
                    connection.execute(
                        """
                        UPDATE issues SET status = ?, updated_at = ?, payload_json = ?
                        WHERE issue_id = ?
                        """,
                        (
                            expired.status.value,
                            _format_datetime(now),
                            _dump_model(expired),
                            expired.issue_id,
                        ),
                    )
                    expired_count += 1
                connection.commit()
                return expired_count
            except Exception:
                connection.rollback()
                raise

    def save_source_health(self, health: SourceHealth) -> SourceHealth:
        """Persist the latest operational state for one source."""

        with self._write_connection() as connection:
            connection.execute(
                """
                INSERT INTO source_health (source_id, status, next_due_at, payload_json)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(source_id) DO UPDATE SET
                    status = excluded.status,
                    next_due_at = excluded.next_due_at,
                    payload_json = excluded.payload_json
                """,
                (
                    health.source_id,
                    health.status.value,
                    _format_optional_datetime(health.next_due_at),
                    _dump_model(health),
                ),
            )
        return health

    def get_source_health(self, source_id: str) -> SourceHealth | None:
        """Return the latest source health record."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM source_health WHERE source_id = ?", (source_id,)
            ).fetchone()
        return None if row is None else SourceHealth.model_validate_json(str(row["payload_json"]))

    def list_source_health(self) -> list[SourceHealth]:
        """Return operational source state in stable source order."""

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload_json FROM source_health ORDER BY source_id"
            ).fetchall()
        return [SourceHealth.model_validate_json(str(row["payload_json"])) for row in rows]

    def acquire_worker_lock(
        self,
        owner_id: str,
        *,
        now: datetime,
        stale_before: datetime,
    ) -> bool:
        """Acquire or refresh the single-worker lock for this research database."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                row = connection.execute(
                    "SELECT owner_id, heartbeat_at FROM worker_lock WHERE lock_id = 1"
                ).fetchone()
                if row is None:
                    connection.execute(
                        "INSERT INTO worker_lock (lock_id, owner_id, acquired_at, heartbeat_at) "
                        "VALUES (1, ?, ?, ?)",
                        (owner_id, _format_datetime(now), _format_datetime(now)),
                    )
                    acquired = True
                else:
                    heartbeat_at = _parse_datetime(str(row["heartbeat_at"]))
                    acquired = str(row["owner_id"]) == owner_id or heartbeat_at < stale_before
                    if acquired:
                        connection.execute(
                            "UPDATE worker_lock SET owner_id = ?, heartbeat_at = ? "
                            "WHERE lock_id = 1",
                            (owner_id, _format_datetime(now)),
                        )
                connection.commit()
                return acquired
            except Exception:
                connection.rollback()
                raise

    def release_worker_lock(self, owner_id: str) -> None:
        """Release the lock only when owned by this worker."""

        with self._write_connection() as connection:
            connection.execute(
                "DELETE FROM worker_lock WHERE lock_id = 1 AND owner_id = ?", (owner_id,)
            )

    def save_artifact(self, artifact: Artifact | ReportDocument) -> Artifact | ReportDocument:
        """Persist a report or generic artifact and pin its referenced raw objects."""

        artifact_id = (
            artifact.report_id if isinstance(artifact, ReportDocument) else artifact.artifact_id
        )
        artifact_kind = "report" if isinstance(artifact, ReportDocument) else artifact.kind
        raw_hashes = artifact.raw_hashes
        created_at = artifact.created_at
        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._require_raw_hashes(connection, raw_hashes)
                connection.execute(
                    """
                    INSERT INTO artifacts (
                        artifact_id, artifact_kind, created_at, raw_hashes_json, payload_json
                    )
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(artifact_id) DO UPDATE SET
                        artifact_kind = excluded.artifact_kind,
                        created_at = excluded.created_at,
                        raw_hashes_json = excluded.raw_hashes_json,
                        payload_json = excluded.payload_json
                    """,
                    (
                        artifact_id,
                        artifact_kind,
                        _format_datetime(created_at),
                        _dump_json(list(raw_hashes)),
                        _dump_model(artifact),
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return artifact

    def save_llm_review_checkpoint(
        self,
        run_id: str,
        payload: Mapping[str, Any],
        *,
        updated_at: datetime,
    ) -> None:
        """Persist one resumable S5 review state without storing provider credentials."""

        with self._write_connection() as connection:
            connection.execute(
                """
                INSERT INTO llm_review_runs (run_id, updated_at, payload_json)
                VALUES (?, ?, ?)
                ON CONFLICT(run_id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    payload_json = excluded.payload_json
                """,
                (run_id, _format_datetime(updated_at), _dump_json(payload)),
            )

    def get_llm_review_checkpoint(self, run_id: str) -> dict[str, Any] | None:
        """Return a serialized S5 checkpoint, if one exists."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM llm_review_runs WHERE run_id = ?", (run_id,)
            ).fetchone()
        return None if row is None else cast(dict[str, Any], json.loads(str(row["payload_json"])))

    def save_forward_registration(self, registration: ForwardRegistration) -> ForwardRegistration:
        """Persist a pre-outcome target once; it cannot be silently changed later."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                payload_json = _dump_json(registration.model_dump(mode="json"))
                existing = connection.execute(
                    "SELECT payload_json FROM forward_registrations "
                    "WHERE report_id = ? AND report_version = ?",
                    (registration.report_id, registration.report_version),
                ).fetchone()
                if existing is not None and str(existing["payload_json"]) != payload_json:
                    raise ValueError("Forward registration is immutable for a report version")
                connection.execute(
                    """
                    INSERT INTO forward_registrations
                        (report_id, report_version, registered_at, payload_json)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(report_id, report_version) DO NOTHING
                    """,
                    (
                        registration.report_id,
                        registration.report_version,
                        _format_datetime(registration.registered_at),
                        payload_json,
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return registration

    def get_forward_registration(
        self, report_id: str, report_version: int
    ) -> ForwardRegistration | None:
        """Get the immutable target that was recorded before its observed outcome."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload_json FROM forward_registrations "
                "WHERE report_id = ? AND report_version = ?",
                (report_id, report_version),
            ).fetchone()
        return (
            None
            if row is None
            else ForwardRegistration.model_validate_json(str(row["payload_json"]))
        )

    def save_forward_outcome(self, outcome: ForwardOutcome) -> ForwardOutcome:
        """Attach an outcome only to its pre-registered report target and horizon."""

        registration = self.get_forward_registration(outcome.report_id, outcome.report_version)
        if registration is None:
            raise KeyError("No forward registration exists for this report version")
        validate_outcome(registration, outcome)
        with self._write_connection() as connection:
            connection.execute(
                """
                INSERT INTO forward_outcomes
                    (report_id, report_version, target_id, horizon, observed_at, payload_json)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(report_id, report_version, target_id, horizon) DO UPDATE SET
                    observed_at = excluded.observed_at,
                    payload_json = excluded.payload_json
                """,
                (
                    outcome.report_id,
                    outcome.report_version,
                    outcome.target_id,
                    outcome.horizon,
                    _format_datetime(outcome.observed_at),
                    _dump_json(outcome.model_dump(mode="json")),
                ),
            )
        return outcome

    def save_snapshot(
        self,
        snapshot_id: str,
        *,
        raw_hashes: tuple[str, ...],
        fact_ids: tuple[str, ...],
        created_at: datetime,
    ) -> SnapshotManifest:
        """Persist an immutable research manifest rather than copying its source data."""

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._require_raw_hashes(connection, raw_hashes)
                connection.execute(
                    """
                    INSERT INTO snapshots (snapshot_id, created_at, raw_hashes_json, fact_ids_json)
                    VALUES (?, ?, ?, ?)
                    """,
                    (
                        snapshot_id,
                        _format_datetime(created_at),
                        _dump_json(list(raw_hashes)),
                        _dump_json(list(fact_ids)),
                    ),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return SnapshotManifest(snapshot_id, created_at, raw_hashes, fact_ids)

    def publish_report_once(
        self,
        *,
        packet: EvidencePacket,
        metrics: Sequence[DerivedMetric],
        findings: Sequence[Finding],
        charts: Sequence[ChartSpec],
        report: ReportDocument,
    ) -> ReportDocument:
        """Validate and atomically publish an immutable report version and its artifacts."""

        metric_by_id = {item.metric_id: item for item in metrics}
        finding_by_id = {item.finding_id: item for item in findings}
        chart_by_id = {item.chart_id: item for item in charts}
        if len(metric_by_id) != len(metrics) or len(finding_by_id) != len(findings):
            raise ValueError("Metric and finding ids must be unique")
        if len(chart_by_id) != len(charts):
            raise ValueError("Chart ids must be unique")
        if report.packet_id != packet.packet_id:
            raise ValueError("Report packet reference does not match publication packet")
        for actual, expected, label in (
            (set(report.fact_ids), set(packet.fact_ids), "fact"),
            (set(report.raw_hashes), set(packet.raw_hashes), "raw"),
            (set(report.metric_ids), set(metric_by_id), "metric"),
            (set(report.finding_ids), set(finding_by_id), "finding"),
            (set(report.chart_ids), set(chart_by_id), "chart"),
        ):
            if actual != expected:
                raise ValueError(f"Report {label} references are incomplete")
        fact_by_id = {item.fact_id: item for item in self.get_facts_by_ids(packet.fact_ids)}
        for metric in metrics:
            referenced = [fact_by_id.get(fact_id) for fact_id in metric.input_fact_ids]
            if any(item is None for item in referenced):
                raise ValueError(f"Metric {metric.metric_id} references an unknown fact")
            actual_entities = {item.entity_id for item in referenced if item is not None}
            if actual_entities != set(metric.input_entity_ids):
                raise ValueError(f"Metric {metric.metric_id} mixes another entity's facts")
        for finding in findings:
            if not set(finding.metric_ids).issubset(metric_by_id):
                raise ValueError(f"Finding {finding.finding_id} references an unknown metric")
            if not set(finding.evidence_fact_ids).issubset(packet.fact_ids):
                raise ValueError(f"Finding {finding.finding_id} references an unknown fact")
        for chart in charts:
            if not set(chart.metric_ids).issubset(metric_by_id):
                raise ValueError(f"Chart {chart.chart_id} references an unknown metric")
            for series in chart.series:
                metric = metric_by_id[series.metric_id]
                expected_points = tuple(
                    (point.period, point.value, point.value_status) for point in metric.points
                )
                actual_points = tuple(
                    (point.x, point.value, point.status) for point in series.points
                )
                if actual_points != expected_points:
                    raise ValueError(f"Chart {chart.chart_id} diverges from metric artifact")

        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                self._require_raw_hashes(connection, packet.raw_hashes)
                self._require_fact_ids(connection, packet.fact_ids)
                snapshot = connection.execute(
                    "SELECT fact_ids_json, raw_hashes_json FROM snapshots WHERE snapshot_id = ?",
                    (packet.snapshot_id,),
                ).fetchone()
                if snapshot is None:
                    raise KeyError(f"Unknown snapshot: {packet.snapshot_id}")
                if set(_load_strings(str(snapshot["fact_ids_json"]))) != set(packet.fact_ids):
                    raise ValueError("Packet facts differ from its immutable snapshot")
                if set(_load_hashes(str(snapshot["raw_hashes_json"]))) != set(packet.raw_hashes):
                    raise ValueError("Packet raw objects differ from its immutable snapshot")

                report_json = _dump_model(report)
                existing_job = connection.execute(
                    "SELECT payload_json FROM research_reports WHERE job_id = ?", (report.job_id,)
                ).fetchone()
                if existing_job is not None:
                    if str(existing_job["payload_json"]) != report_json:
                        raise ValueError("Job already published a different immutable report")
                    connection.rollback()
                    return ReportDocument.model_validate_json(str(existing_job["payload_json"]))

                connection.execute(
                    """
                    INSERT INTO research_reports (
                        report_id, version, issue_id, signal_id, job_id, status,
                        published_at, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        report.report_id,
                        report.version,
                        report.issue_id,
                        report.signal_id,
                        report.job_id,
                        report.status.value,
                        _format_datetime(report.published_at),
                        report_json,
                    ),
                )
                artifact_groups: tuple[tuple[str, Sequence[object]], ...] = (
                    ("metric", metrics),
                    ("finding", findings),
                    ("chart", charts),
                    ("packet", (packet,)),
                )
                for kind, objects in artifact_groups:
                    for item in objects:
                        artifact_id = _research_artifact_id(
                            cast(DerivedMetric | Finding | ChartSpec | EvidencePacket, item)
                        )
                        connection.execute(
                            """
                            INSERT INTO research_artifacts (
                                artifact_id, artifact_kind, report_id, report_version, payload_json
                            ) VALUES (?, ?, ?, ?, ?)
                            """,
                            (
                                artifact_id,
                                kind,
                                report.report_id,
                                report.version,
                                _dump_model(
                                    cast(
                                        DerivedMetric | Finding | ChartSpec | EvidencePacket,
                                        item,
                                    )
                                ),
                            ),
                        )
                current = connection.execute(
                    "SELECT version FROM research_latest_reports WHERE report_id = ?",
                    (report.report_id,),
                ).fetchone()
                if current is None or int(current["version"]) < report.version:
                    connection.execute(
                        """
                        INSERT INTO research_latest_reports (report_id, version)
                        VALUES (?, ?)
                        ON CONFLICT(report_id) DO UPDATE SET version = excluded.version
                        """,
                        (report.report_id, report.version),
                    )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return report

    def list_reports(self) -> list[ReportDocument]:
        """Return latest published versions newest first."""

        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT reports.payload_json
                FROM research_latest_reports AS latest
                JOIN research_reports AS reports
                  ON reports.report_id = latest.report_id AND reports.version = latest.version
                ORDER BY reports.published_at DESC, reports.report_id
                """
            ).fetchall()
        return [ReportDocument.model_validate_json(str(row["payload_json"])) for row in rows]

    def get_report(self, report_id: str, version: int | None = None) -> ReportDocument | None:
        """Return the latest or one exact immutable report version."""

        with self._connect() as connection:
            if version is None:
                row = connection.execute(
                    """
                    SELECT reports.payload_json
                    FROM research_latest_reports AS latest
                    JOIN research_reports AS reports
                      ON reports.report_id = latest.report_id AND reports.version = latest.version
                    WHERE latest.report_id = ?
                    """,
                    (report_id,),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT payload_json FROM research_reports WHERE report_id = ? AND version = ?",
                    (report_id, version),
                ).fetchone()
        return None if row is None else ReportDocument.model_validate_json(str(row["payload_json"]))

    def get_report_charts(self, report_id: str, version: int | None = None) -> list[ChartSpec]:
        """Return charts belonging to the selected published report version."""

        report = self.get_report(report_id, version)
        if report is None:
            raise KeyError(f"Unknown report: {report_id}")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT artifact_id, payload_json FROM research_artifacts
                WHERE report_id = ? AND report_version = ? AND artifact_kind = 'chart'
                """,
                (report.report_id, report.version),
            ).fetchall()
        by_id = {
            str(row["artifact_id"]): ChartSpec.model_validate_json(str(row["payload_json"]))
            for row in rows
        }
        return [by_id[chart_id] for chart_id in report.chart_ids]

    def get_report_metrics(self, report_id: str, version: int | None = None) -> list[DerivedMetric]:
        """Read the immutable formula versions used by a published report."""

        report = self.get_report(report_id, version)
        if report is None:
            raise KeyError(f"Unknown report: {report_id}")
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT artifact_id, payload_json FROM research_artifacts
                WHERE report_id = ? AND report_version = ? AND artifact_kind = 'metric'
                """,
                (report.report_id, report.version),
            ).fetchall()
        by_id = {
            str(row["artifact_id"]): DerivedMetric.model_validate_json(str(row["payload_json"]))
            for row in rows
        }
        return [by_id[metric_id] for metric_id in report.metric_ids]

    def get_report_sources(self, report_id: str, version: int | None = None) -> list[SourceRecord]:
        """Return retrieval manifests for the selected report's exact facts."""

        report = self.get_report(report_id, version)
        if report is None:
            raise KeyError(f"Unknown report: {report_id}")
        placeholders = ",".join("?" for _ in report.fact_ids)
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT DISTINCT sources.source_record_id, sources.manifest_json
                FROM facts
                JOIN source_records AS sources
                  ON sources.source_record_id = facts.source_record_id
                WHERE facts.fact_id IN ({placeholders})
                ORDER BY sources.source_record_id
                """,
                report.fact_ids,
            ).fetchall()
        return [SourceRecord.model_validate_json(str(row["manifest_json"])) for row in rows]

    def get_snapshot(self, snapshot_id: str) -> SnapshotManifest | None:
        """Return one immutable manifest without re-selecting later fact vintages."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT snapshot_id, created_at, raw_hashes_json, fact_ids_json
                FROM snapshots WHERE snapshot_id = ?
                """,
                (snapshot_id,),
            ).fetchone()
        if row is None:
            return None
        return SnapshotManifest(
            snapshot_id=str(row["snapshot_id"]),
            created_at=_parse_datetime(str(row["created_at"])),
            raw_hashes=tuple(sorted(_load_hashes(str(row["raw_hashes_json"])))),
            fact_ids=tuple(_load_strings(str(row["fact_ids_json"]))),
        )

    def get_watermark(self, source_id: str) -> WatermarkAdvance | None:
        """Read the last successfully committed source cursor."""

        with self._connect() as connection:
            row = connection.execute(
                "SELECT source_id, cursor, updated_at FROM watermarks WHERE source_id = ?",
                (source_id,),
            ).fetchone()
        if row is None:
            return None
        return WatermarkAdvance(
            source_id=str(row["source_id"]),
            cursor=str(row["cursor"]),
            updated_at=_parse_datetime(str(row["updated_at"])),
        )

    def pinned_raw_hashes(self) -> set[str]:
        """Return raw objects referenced by snapshots, artifacts, or active jobs."""

        pinned: set[str] = set()
        with self._connect() as connection:
            for table in ("snapshots", "artifacts"):
                rows = connection.execute(f"SELECT raw_hashes_json FROM {table}").fetchall()
                for row in rows:
                    pinned.update(_load_hashes(str(row["raw_hashes_json"])))
            rows = connection.execute(
                """
                SELECT raw_hashes_json FROM jobs
                WHERE status IN (?, ?, ?)
                """,
                (JobStatus.QUEUED.value, JobStatus.RUNNING.value, JobStatus.RETRYING.value),
            ).fetchall()
            for row in rows:
                pinned.update(_load_hashes(str(row["raw_hashes_json"])))
        return pinned

    def storage_usage(self) -> StorageUsage:
        """Report compressed objects currently resident in local hot storage."""

        with self._connect() as connection:
            rows = connection.execute(
                "SELECT relative_path, compressed_size FROM raw_objects"
            ).fetchall()
        resident = [
            int(row["compressed_size"])
            for row in rows
            if (self.database_path.parent / str(row["relative_path"])).is_file()
        ]
        return StorageUsage(
            object_count=len(resident),
            compressed_bytes=sum(resident),
            limit_bytes=self.max_storage_bytes,
        )

    def archive_raw(
        self,
        raw_hash: str,
        archive_root: Path,
        *,
        evict_local: bool = False,
        archived_at: datetime | None = None,
    ) -> ColdArchiveResult:
        """Copy one compressed object to cold storage and verify its content hash.

        The archive mapping is committed before optional local eviction. ``get_raw`` can
        continue to read the verified cold copy, so evidence references remain valid.
        """

        with self._connect() as connection:
            row = connection.execute(
                "SELECT relative_path FROM raw_objects WHERE raw_hash = ?", (raw_hash,)
            ).fetchone()
        if row is None:
            raise KeyError(f"Unknown raw hash: {raw_hash}")
        local_path = self.database_path.parent / str(row["relative_path"])
        if not local_path.is_file():
            raise FileNotFoundError(f"Raw object is not present in hot storage: {raw_hash}")
        archive_path = archive_root.resolve() / raw_hash[:2] / f"{raw_hash}.gz"
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = archive_path.with_name(f".{archive_path.name}.{uuid4().hex}.tmp")
        shutil.copyfile(local_path, temporary)
        payload = gzip.decompress(temporary.read_bytes())
        if hashlib.sha256(payload).hexdigest() != raw_hash:
            temporary.unlink(missing_ok=True)
            raise ValueError(f"Cold archive hash mismatch: {raw_hash}")
        os.replace(temporary, archive_path)
        timestamp = archived_at or datetime.now(UTC)
        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                connection.execute(
                    """
                    INSERT INTO raw_archives (raw_hash, archive_path, archived_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(raw_hash) DO UPDATE SET
                        archive_path = excluded.archive_path,
                        archived_at = excluded.archived_at
                    """,
                    (raw_hash, str(archive_path), _format_datetime(timestamp)),
                )
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        if evict_local:
            local_path.unlink()
        return ColdArchiveResult(raw_hash, archive_path, archive_path.stat().st_size, evict_local)

    def restore_archived_raw(self, raw_hash: str) -> Path:
        """Restore a cold object to its canonical hot path after hash verification."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT raw_objects.relative_path, raw_archives.archive_path
                FROM raw_objects JOIN raw_archives USING (raw_hash)
                WHERE raw_objects.raw_hash = ?
                """,
                (raw_hash,),
            ).fetchone()
        if row is None:
            raise KeyError(f"Raw object has no cold archive: {raw_hash}")
        archive_path = Path(str(row["archive_path"]))
        compressed = archive_path.read_bytes()
        payload = gzip.decompress(compressed)
        if hashlib.sha256(payload).hexdigest() != raw_hash:
            raise ValueError(f"Cold archive hash mismatch: {raw_hash}")
        local_path = self.database_path.parent / str(row["relative_path"])
        local_path.parent.mkdir(parents=True, exist_ok=True)
        temporary = local_path.with_name(f".{local_path.name}.{uuid4().hex}.tmp")
        temporary.write_bytes(compressed)
        os.replace(temporary, local_path)
        return local_path

    def prune_orphan_raw(self, *, dry_run: bool = True) -> OrphanRawPruneResult:
        """Remove only files with no raw-object manifest after a locked recheck.

        Referenced raw evidence is never a candidate: all manifest-backed files stay
        intact regardless of report age, snapshot retention, or job state.
        """

        candidates = tuple(sorted(self._orphan_raw_hashes()))
        if dry_run or not candidates:
            return OrphanRawPruneResult(candidates, (), dry_run=True)
        deleted: list[str] = []
        with self._write_connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            try:
                for raw_hash in candidates:
                    exists = connection.execute(
                        "SELECT 1 FROM raw_objects WHERE raw_hash = ?", (raw_hash,)
                    ).fetchone()
                    path = self._raw_path(raw_hash)
                    if exists is None and path.is_file():
                        path.unlink()
                        deleted.append(raw_hash)
                connection.commit()
            except Exception:
                connection.rollback()
                raise
        return OrphanRawPruneResult(candidates, tuple(deleted), dry_run=False)

    def _initialize_schema(self) -> None:
        with self._connect() as connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS research_schema_migrations "
                "(version INTEGER PRIMARY KEY)"
            )
            row = connection.execute(
                "SELECT MAX(version) AS version FROM research_schema_migrations"
            ).fetchone()
            current_version = 0 if row is None or row["version"] is None else int(row["version"])
            if current_version > SCHEMA_VERSION:
                raise RuntimeError("Research database schema is newer than this application")
            if current_version < 1:
                self._migrate_to_v1(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (1)")
                current_version = 1
            if current_version < 2:
                self._migrate_to_v2(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (2)")
                current_version = 2
            if current_version < 3:
                self._migrate_to_v3(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (3)")
                current_version = 3
            if current_version < 4:
                self._migrate_to_v4(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (4)")
                current_version = 4
            if current_version < 5:
                self._migrate_to_v5(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (5)")
                current_version = 5
            if current_version < 6:
                self._migrate_to_v6(connection)
                connection.execute("INSERT INTO research_schema_migrations (version) VALUES (6)")

    @staticmethod
    def _migrate_to_v1(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS raw_objects (
                raw_hash TEXT PRIMARY KEY,
                compression TEXT NOT NULL,
                original_size INTEGER NOT NULL,
                compressed_size INTEGER NOT NULL,
                relative_path TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_records (
                source_record_id TEXT PRIMARY KEY,
                source_id TEXT NOT NULL,
                natural_key TEXT NOT NULL,
                raw_hash TEXT NOT NULL REFERENCES raw_objects(raw_hash),
                retrieved_at TEXT NOT NULL,
                manifest_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS facts (
                fact_id TEXT PRIMARY KEY,
                fact_kind TEXT NOT NULL,
                source_record_id TEXT NOT NULL REFERENCES source_records(source_record_id),
                source_id TEXT NOT NULL,
                entity_id TEXT NOT NULL,
                metric_id TEXT NOT NULL,
                statement TEXT,
                scope TEXT,
                taxonomy TEXT,
                context_id TEXT,
                period_kind TEXT NOT NULL,
                first_period TEXT NOT NULL,
                second_period TEXT NOT NULL,
                available_at TEXT,
                available_precision TEXT NOT NULL,
                retrieved_at TEXT NOT NULL,
                revision_key TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS watermarks (
                source_id TEXT PRIMARY KEY,
                cursor TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS snapshots (
                snapshot_id TEXT PRIMARY KEY,
                created_at TEXT NOT NULL,
                raw_hashes_json TEXT NOT NULL,
                fact_ids_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS jobs (
                job_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                raw_hashes_json TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS artifacts (
                artifact_id TEXT PRIMARY KEY,
                artifact_kind TEXT NOT NULL,
                created_at TEXT NOT NULL,
                raw_hashes_json TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS idx_facts_asof
                ON facts (source_id, entity_id, metric_id, available_at, retrieved_at);
            CREATE INDEX IF NOT EXISTS idx_facts_revision
                ON facts (revision_key, available_at, retrieved_at);
            CREATE INDEX IF NOT EXISTS idx_source_records_natural_key
                ON source_records (source_id, natural_key, retrieved_at);
            CREATE INDEX IF NOT EXISTS idx_jobs_status_updated
                ON jobs (status, updated_at);
            """
        )

    @staticmethod
    def _migrate_to_v2(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            ALTER TABLE jobs ADD COLUMN step TEXT NOT NULL DEFAULT 'unknown';
            ALTER TABLE jobs ADD COLUMN attempt INTEGER NOT NULL DEFAULT 0;
            ALTER TABLE jobs ADD COLUMN created_at TEXT NOT NULL DEFAULT '';
            ALTER TABLE jobs ADD COLUMN retry_at TEXT;
            ALTER TABLE jobs ADD COLUMN issue_id TEXT;
            ALTER TABLE jobs ADD COLUMN dedupe_key TEXT;
            ALTER TABLE jobs ADD COLUMN priority INTEGER NOT NULL DEFAULT 0;
            ALTER TABLE jobs ADD COLUMN lease_owner TEXT;
            CREATE UNIQUE INDEX IF NOT EXISTS idx_jobs_dedupe
                ON jobs (dedupe_key) WHERE dedupe_key IS NOT NULL;
            CREATE INDEX IF NOT EXISTS idx_jobs_claim
                ON jobs (status, retry_at, priority, created_at);
            CREATE TABLE IF NOT EXISTS signals (
                signal_id TEXT PRIMARY KEY,
                dedupe_key TEXT NOT NULL UNIQUE,
                issue_id TEXT NOT NULL,
                status TEXT NOT NULL,
                detected_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS issues (
                issue_id TEXT PRIMARY KEY,
                dedupe_key TEXT NOT NULL UNIQUE,
                version INTEGER NOT NULL,
                status TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS source_health (
                source_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                next_due_at TEXT,
                payload_json TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS worker_lock (
                lock_id INTEGER PRIMARY KEY CHECK(lock_id = 1),
                owner_id TEXT NOT NULL,
                acquired_at TEXT NOT NULL,
                heartbeat_at TEXT NOT NULL
            );
            """
        )

    @staticmethod
    def _migrate_to_v3(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS research_reports (
                report_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                issue_id TEXT NOT NULL,
                signal_id TEXT NOT NULL,
                job_id TEXT NOT NULL UNIQUE,
                status TEXT NOT NULL,
                published_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (report_id, version)
            );
            CREATE TABLE IF NOT EXISTS research_latest_reports (
                report_id TEXT PRIMARY KEY,
                version INTEGER NOT NULL
            );
            CREATE TABLE IF NOT EXISTS research_artifacts (
                artifact_id TEXT NOT NULL,
                artifact_kind TEXT NOT NULL,
                report_id TEXT NOT NULL,
                report_version INTEGER NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (artifact_id, report_id, report_version),
                FOREIGN KEY (report_id, report_version)
                    REFERENCES research_reports(report_id, version)
                    DEFERRABLE INITIALLY DEFERRED
            );
            CREATE INDEX IF NOT EXISTS ix_research_reports_published
                ON research_reports(published_at DESC);
            CREATE INDEX IF NOT EXISTS ix_research_artifacts_report
                ON research_artifacts(report_id, report_version, artifact_kind);
            """
        )

    @staticmethod
    def _migrate_to_v4(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS llm_review_runs (
                run_id TEXT PRIMARY KEY,
                updated_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );
            """
        )

    @staticmethod
    def _migrate_to_v5(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS forward_registrations (
                report_id TEXT NOT NULL,
                report_version INTEGER NOT NULL,
                registered_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (report_id, report_version)
            );
            CREATE TABLE IF NOT EXISTS forward_outcomes (
                report_id TEXT NOT NULL,
                report_version INTEGER NOT NULL,
                target_id TEXT NOT NULL,
                horizon TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                PRIMARY KEY (report_id, report_version, target_id, horizon),
                FOREIGN KEY (report_id, report_version)
                    REFERENCES forward_registrations(report_id, report_version)
            );
            """
        )

    @staticmethod
    def _migrate_to_v6(connection: sqlite3.Connection) -> None:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS raw_archives (
                raw_hash TEXT PRIMARY KEY REFERENCES raw_objects(raw_hash),
                archive_path TEXT NOT NULL,
                archived_at TEXT NOT NULL
            );
            """
        )

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            yield connection
        finally:
            connection.close()

    @contextmanager
    def _write_connection(self) -> Iterator[sqlite3.Connection]:
        with self._connect() as connection:
            yield connection

    def _raw_path(self, raw_hash: str) -> Path:
        return self.raw_root / raw_hash[:2] / f"{raw_hash}.gz"

    def _orphan_raw_hashes(self) -> set[str]:
        with self._connect() as connection:
            known = {
                str(row["raw_hash"])
                for row in connection.execute("SELECT raw_hash FROM raw_objects").fetchall()
            }
        orphaned: set[str] = set()
        for path in self.raw_root.rglob("*.gz"):
            raw_hash = path.stem
            if len(raw_hash) == 64 and raw_hash not in known:
                orphaned.add(raw_hash)
        return orphaned

    def _ensure_capacity(self, additional_compressed_bytes: int) -> None:
        if self.max_storage_bytes is None:
            return
        usage = self.storage_usage()
        if usage.compressed_bytes + additional_compressed_bytes > self.max_storage_bytes:
            raise CapacityExceededError("Configured raw storage capacity would be exceeded")

    @staticmethod
    def _require_raw_hashes(connection: sqlite3.Connection, raw_hashes: tuple[str, ...]) -> None:
        for raw_hash in raw_hashes:
            row = connection.execute(
                "SELECT 1 FROM raw_objects WHERE raw_hash = ?", (raw_hash,)
            ).fetchone()
            if row is None:
                raise KeyError(f"Cannot pin unknown raw hash: {raw_hash}")

    @staticmethod
    def _require_fact_ids(connection: sqlite3.Connection, fact_ids: tuple[str, ...]) -> None:
        if not fact_ids:
            return
        placeholders = ",".join("?" for _ in fact_ids)
        rows = connection.execute(
            f"SELECT fact_id FROM facts WHERE fact_id IN ({placeholders})", fact_ids
        ).fetchall()
        present = {str(row["fact_id"]) for row in rows}
        missing = set(fact_ids) - present
        if missing:
            raise KeyError(f"Unknown fact ids: {', '.join(sorted(missing))}")

    @staticmethod
    def _insert_job_once(connection: sqlite3.Connection, job: Job) -> bool:
        cursor = connection.execute(
            """
            INSERT INTO jobs (
                job_id, step, status, attempt, created_at, updated_at, retry_at,
                issue_id, dedupe_key, priority, lease_owner, raw_hashes_json, payload_json
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT DO NOTHING
            """,
            _job_row(job),
        )
        return cursor.rowcount > 0

    @staticmethod
    def _update_job(connection: sqlite3.Connection, job: Job) -> None:
        connection.execute(
            """
            UPDATE jobs SET
                step = ?, status = ?, attempt = ?, updated_at = ?, retry_at = ?,
                issue_id = ?, dedupe_key = ?, priority = ?, lease_owner = ?,
                raw_hashes_json = ?, payload_json = ?
            WHERE job_id = ?
            """,
            (
                job.step,
                job.status.value,
                job.attempt,
                _format_datetime(job.updated_at),
                _format_optional_datetime(job.retry_at),
                job.issue_id,
                job.dedupe_key,
                job.priority,
                job.lease_owner,
                _dump_json(list(job.raw_hashes)),
                _dump_model(job),
                job.job_id,
            ),
        )


def _fact_row(
    fact: Fact,
    period_kind: str,
    first_period: str,
    second_period: str,
    payload_json: str,
) -> tuple[
    str,
    str,
    str,
    str,
    str,
    str,
    str | None,
    str | None,
    str | None,
    str | None,
    str,
    str,
    str,
    str | None,
    str,
    str,
    str,
    str,
]:
    if isinstance(fact, Observation):
        return (
            fact.fact_id,
            fact.kind,
            fact.source_record_id,
            fact.source_id,
            fact.entity_id,
            fact.metric_id,
            None,
            None,
            None,
            None,
            period_kind,
            first_period,
            second_period,
            _format_optional_datetime(fact.available_at),
            fact.available_time_precision.value,
            _format_datetime(fact.retrieved_at),
            _dump_json(list(fact.revision_key())),
            payload_json,
        )
    return (
        fact.fact_id,
        fact.kind,
        fact.source_record_id,
        fact.source_id,
        fact.entity_id,
        fact.taxonomy,
        fact.statement.value,
        fact.scope.value,
        fact.taxonomy,
        fact.context_id,
        period_kind,
        first_period,
        second_period,
        _format_optional_datetime(fact.available_at),
        fact.available_time_precision.value,
        _format_datetime(fact.retrieved_at),
        _dump_json(list(fact.revision_key())),
        payload_json,
    )


def _research_artifact_id(
    item: DerivedMetric | Finding | ChartSpec | EvidencePacket,
) -> str:
    if isinstance(item, DerivedMetric):
        return item.metric_id
    if isinstance(item, Finding):
        return item.finding_id
    if isinstance(item, ChartSpec):
        return item.chart_id
    if isinstance(item, EvidencePacket):
        return item.packet_id
    raise TypeError(f"Unsupported research artifact: {type(item).__name__}")


def _job_row(job: Job) -> tuple[object, ...]:
    return (
        job.job_id,
        job.step,
        job.status.value,
        job.attempt,
        _format_datetime(job.created_at),
        _format_datetime(job.updated_at),
        _format_optional_datetime(job.retry_at),
        job.issue_id,
        job.dedupe_key,
        job.priority,
        job.lease_owner,
        _dump_json(list(job.raw_hashes)),
        _dump_model(job),
    )


def _fact_from_json(payload_json: str) -> Fact:
    payload = json.loads(payload_json)
    if not isinstance(payload, dict):
        raise ValueError("Stored fact payload must be an object")
    kind = payload.get("kind")
    if kind == "observation":
        return Observation.model_validate(payload)
    if kind == "financial_fact":
        return FinancialFact.model_validate(payload)
    raise ValueError(f"Unsupported stored fact kind: {kind!r}")


def _eligible(
    fact: Fact,
    mode: AsOfMode,
    as_of: datetime | None,
    strict_time_precision: bool,
) -> bool:
    if mode is AsOfMode.CURRENT:
        return True
    if as_of is None:
        return False
    if mode is AsOfMode.RECORDED:
        return fact.retrieved_at <= as_of
    if fact.available_at is None or not _available_by_cutoff(fact.available_at, as_of):
        return False
    return not strict_time_precision or fact.available_time_precision is TimePrecision.TIMESTAMP


def _is_newer(candidate: Fact, existing: Fact, mode: AsOfMode) -> bool:
    if mode is AsOfMode.RECORDED:
        return candidate.retrieved_at > existing.retrieved_at
    candidate_time = _ordering_time(candidate.available_at or candidate.retrieved_at)
    existing_time = _ordering_time(existing.available_at or existing.retrieved_at)
    return (candidate_time, candidate.retrieved_at, candidate.fact_id) > (
        existing_time,
        existing.retrieved_at,
        existing.fact_id,
    )


def _redact_url(value: str) -> str:
    parts = urlsplit(value)
    filtered_query = [
        (key, item)
        for key, item in parse_qsl(parts.query, keep_blank_values=True)
        if key.lower() not in _SENSITIVE_QUERY_KEYS
    ]
    return urlunsplit(
        (parts.scheme, parts.netloc, parts.path, urlencode(filtered_query), parts.fragment)
    )


def _dump_model(
    model: Artifact
    | ChartSpec
    | DerivedMetric
    | EvidencePacket
    | Fact
    | Finding
    | Issue
    | Job
    | ReportDocument
    | SignalEvent
    | SourceHealth
    | SourceRecord,
) -> str:
    return model.model_dump_json(by_alias=False, exclude_none=False)


def _dump_json(value: object) -> str:
    return json.dumps(value, separators=(",", ":"), sort_keys=True)


def _load_hashes(value: str) -> set[str]:
    return set(_load_strings(value))


def _load_strings(value: str) -> list[str]:
    loaded = json.loads(value)
    if not isinstance(loaded, list) or not all(isinstance(item, str) for item in loaded):
        raise ValueError("Stored manifest values must be a JSON string list")
    return loaded


def _format_datetime(value: datetime | date) -> str:
    return value.isoformat()


def _available_by_cutoff(available_at: datetime | date, cutoff: datetime) -> bool:
    if isinstance(available_at, datetime):
        return available_at <= cutoff
    return available_at <= cutoff.date()


def _ordering_time(value: datetime | date) -> datetime:
    if isinstance(value, datetime):
        return value
    return datetime.combine(value, time.min, tzinfo=UTC)


def _format_optional_datetime(value: datetime | date | None) -> str | None:
    return None if value is None else _format_datetime(value)


def _parse_datetime(value: str) -> datetime:
    return datetime.fromisoformat(value)
