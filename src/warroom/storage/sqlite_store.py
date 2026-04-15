"""Concrete SQLite metadata store for local MVP sessions and artifacts."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from warroom.models.enums import SessionStatus
from warroom.models.session import Session


@dataclass(frozen=True)
class ArtifactMetadata:
    """Metadata row for one persisted JSON artifact."""

    artifact_id: str
    session_id: str
    artifact_name: str
    artifact_type: str
    uri: str
    created_at: datetime
    metadata: dict[str, Any]


class SQLiteStore:
    """Local SQLite session and artifact metadata store.

    This is intentionally concrete: no backend interface or cloud-oriented abstraction is
    introduced until a second real backend exists.
    """

    def __init__(self, database_path: str | Path) -> None:
        self.database_path: str | Path
        if str(database_path) == ":memory:":
            self.database_path = ":memory:"
        else:
            self.database_path = Path(database_path)
            self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize_schema()

    def create_session(self, session: Session) -> Session:
        """Persist a newly-created session metadata record."""

        with self._connect() as connection:
            try:
                connection.execute(
                    """
                    INSERT INTO sessions (
                        session_id, room_id, status, created_at, started_at,
                        completed_at, snapshot_id, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    self._session_values(session),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError(f"Session already exists: {session.session_id}") from exc
        return session

    def update_session(self, session: Session) -> Session:
        """Replace one existing session metadata record."""

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE sessions
                SET room_id = ?, status = ?, created_at = ?, started_at = ?,
                    completed_at = ?, snapshot_id = ?, metadata_json = ?
                WHERE session_id = ?
                """,
                (
                    session.room_id,
                    session.status.value,
                    self._format_datetime(session.created_at),
                    self._format_optional_datetime(session.started_at),
                    self._format_optional_datetime(session.completed_at),
                    session.snapshot_id,
                    self._dump_json(session.metadata),
                    session.session_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Unknown session_id: {session.session_id}")
        return session

    def get_session(self, session_id: str) -> Session | None:
        """Fetch one session metadata record."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT session_id, room_id, status, created_at, started_at,
                       completed_at, snapshot_id, metadata_json
                FROM sessions
                WHERE session_id = ?
                """,
                (session_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_session(row)

    def list_sessions(
        self,
        *,
        room_id: str | None = None,
        status: SessionStatus | None = None,
    ) -> list[Session]:
        """List sessions, optionally constrained by room and status."""

        clauses: list[str] = []
        params: list[str] = []
        if room_id is not None:
            clauses.append("room_id = ?")
            params.append(room_id)
        if status is not None:
            clauses.append("status = ?")
            params.append(status.value)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT session_id, room_id, status, created_at, started_at,
                       completed_at, snapshot_id, metadata_json
                FROM sessions
                {where}
                ORDER BY created_at ASC, session_id ASC
                """,
                tuple(params),
            ).fetchall()
        return [self._row_to_session(row) for row in rows]

    def delete_session(self, session_id: str) -> bool:
        """Delete one session metadata row. Artifact metadata cascades in SQLite."""

        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        return cursor.rowcount > 0

    def create_artifact_metadata(self, metadata: ArtifactMetadata) -> ArtifactMetadata:
        """Persist metadata for one JSON artifact."""

        with self._connect() as connection:
            try:
                connection.execute(
                    """
                    INSERT INTO artifact_metadata (
                        artifact_id, session_id, artifact_name, artifact_type,
                        uri, created_at, metadata_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    self._artifact_values(metadata),
                )
            except sqlite3.IntegrityError as exc:
                message = f"Artifact metadata already exists: {metadata.artifact_id}"
                raise ValueError(message) from exc
        return metadata

    def update_artifact_metadata(self, metadata: ArtifactMetadata) -> ArtifactMetadata:
        """Replace one existing artifact metadata row."""

        with self._connect() as connection:
            cursor = connection.execute(
                """
                UPDATE artifact_metadata
                SET session_id = ?, artifact_name = ?, artifact_type = ?, uri = ?,
                    created_at = ?, metadata_json = ?
                WHERE artifact_id = ?
                """,
                (
                    metadata.session_id,
                    metadata.artifact_name,
                    metadata.artifact_type,
                    metadata.uri,
                    self._format_datetime(metadata.created_at),
                    self._dump_json(metadata.metadata),
                    metadata.artifact_id,
                ),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Unknown artifact_id: {metadata.artifact_id}")
        return metadata

    def get_artifact_metadata(self, artifact_id: str) -> ArtifactMetadata | None:
        """Fetch one artifact metadata row."""

        with self._connect() as connection:
            row = connection.execute(
                """
                SELECT artifact_id, session_id, artifact_name, artifact_type,
                       uri, created_at, metadata_json
                FROM artifact_metadata
                WHERE artifact_id = ?
                """,
                (artifact_id,),
            ).fetchone()
        if row is None:
            return None
        return self._row_to_artifact_metadata(row)

    def list_artifact_metadata(
        self,
        *,
        session_id: str | None = None,
        artifact_type: str | None = None,
    ) -> list[ArtifactMetadata]:
        """List artifact metadata, optionally constrained by session and artifact type."""

        clauses: list[str] = []
        params: list[str] = []
        if session_id is not None:
            clauses.append("session_id = ?")
            params.append(session_id)
        if artifact_type is not None:
            clauses.append("artifact_type = ?")
            params.append(artifact_type)

        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        with self._connect() as connection:
            rows = connection.execute(
                f"""
                SELECT artifact_id, session_id, artifact_name, artifact_type,
                       uri, created_at, metadata_json
                FROM artifact_metadata
                {where}
                ORDER BY created_at ASC, artifact_id ASC
                """,
                tuple(params),
            ).fetchall()
        return [self._row_to_artifact_metadata(row) for row in rows]

    def delete_artifact_metadata(self, artifact_id: str) -> bool:
        """Delete one artifact metadata row."""

        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM artifact_metadata WHERE artifact_id = ?",
                (artifact_id,),
            )
        return cursor.rowcount > 0

    def _initialize_schema(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY,
                    room_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    started_at TEXT,
                    completed_at TEXT,
                    snapshot_id TEXT,
                    metadata_json TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS artifact_metadata (
                    artifact_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    artifact_name TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    uri TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    metadata_json TEXT NOT NULL,
                    FOREIGN KEY(session_id) REFERENCES sessions(session_id) ON DELETE CASCADE
                )
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_sessions_room_status
                ON sessions(room_id, status)
                """
            )
            connection.execute(
                """
                CREATE INDEX IF NOT EXISTS idx_artifact_metadata_session
                ON artifact_metadata(session_id, artifact_type)
                """
            )

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path)
        connection.execute("PRAGMA foreign_keys = ON")
        connection.row_factory = sqlite3.Row
        return connection

    @classmethod
    def _session_values(
        cls,
        session: Session,
    ) -> tuple[str, str, str, str, str | None, str | None, str | None, str]:
        return (
            session.session_id,
            session.room_id,
            session.status.value,
            cls._format_datetime(session.created_at),
            cls._format_optional_datetime(session.started_at),
            cls._format_optional_datetime(session.completed_at),
            session.snapshot_id,
            cls._dump_json(session.metadata),
        )

    @classmethod
    def _artifact_values(
        cls,
        metadata: ArtifactMetadata,
    ) -> tuple[str, str, str, str, str, str, str]:
        return (
            metadata.artifact_id,
            metadata.session_id,
            metadata.artifact_name,
            metadata.artifact_type,
            metadata.uri,
            cls._format_datetime(metadata.created_at),
            cls._dump_json(metadata.metadata),
        )

    @staticmethod
    def _row_to_session(row: sqlite3.Row) -> Session:
        return Session(
            session_id=cast(str, row["session_id"]),
            room_id=cast(str, row["room_id"]),
            status=SessionStatus(cast(str, row["status"])),
            created_at=SQLiteStore._parse_datetime(row["created_at"]),
            started_at=SQLiteStore._parse_optional_datetime(row["started_at"]),
            completed_at=SQLiteStore._parse_optional_datetime(row["completed_at"]),
            snapshot_id=cast(str | None, row["snapshot_id"]),
            metadata=SQLiteStore._load_object(row["metadata_json"]),
        )

    @staticmethod
    def _row_to_artifact_metadata(row: sqlite3.Row) -> ArtifactMetadata:
        return ArtifactMetadata(
            artifact_id=cast(str, row["artifact_id"]),
            session_id=cast(str, row["session_id"]),
            artifact_name=cast(str, row["artifact_name"]),
            artifact_type=cast(str, row["artifact_type"]),
            uri=cast(str, row["uri"]),
            created_at=SQLiteStore._parse_datetime(row["created_at"]),
            metadata=SQLiteStore._load_object(row["metadata_json"]),
        )

    @staticmethod
    def _format_datetime(value: datetime) -> str:
        return value.isoformat()

    @staticmethod
    def _format_optional_datetime(value: datetime | None) -> str | None:
        if value is None:
            return None
        return value.isoformat()

    @staticmethod
    def _parse_datetime(value: object) -> datetime:
        if not isinstance(value, str):
            raise ValueError("Stored datetime must be text")
        return datetime.fromisoformat(value)

    @staticmethod
    def _parse_optional_datetime(value: object) -> datetime | None:
        if value is None:
            return None
        return SQLiteStore._parse_datetime(value)

    @staticmethod
    def _dump_json(value: object) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"))

    @staticmethod
    def _load_object(value: object) -> dict[str, Any]:
        if not isinstance(value, str):
            raise ValueError("Stored JSON must be text")
        loaded = json.loads(value)
        if not isinstance(loaded, dict):
            raise ValueError("Stored metadata JSON must be an object")
        return cast(dict[str, Any], loaded)
