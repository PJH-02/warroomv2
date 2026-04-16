from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from warroom.models.enums import SessionStatus
from warroom.models.session import Session
from warroom.storage.sqlite_store import ArtifactMetadata, SQLiteStore

BASE_TIME = datetime(2026, 4, 10, tzinfo=UTC)


def make_session(session_id: str, *, room_id: str = "room-a") -> Session:
    return Session(
        session_id=session_id,
        room_id=room_id,
        status=SessionStatus.CREATED,
        created_at=BASE_TIME,
        metadata={"trigger": "manual"},
    )


def make_store(tmp_path: Path) -> SQLiteStore:
    return SQLiteStore(tmp_path / "warroom.sqlite3")


def test_sqlite_store_creates_updates_lists_and_deletes_sessions(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    session = make_session("session-a")

    created = store.create_session(session)

    assert created == session
    assert store.get_session("session-a") == session

    with pytest.raises(ValueError, match="Session already exists"):
        store.create_session(session)

    completed = session.model_copy(
        update={
            "status": SessionStatus.COMPLETED,
            "started_at": BASE_TIME + timedelta(minutes=1),
            "completed_at": BASE_TIME + timedelta(minutes=9),
            "snapshot_id": "snapshot-a",
            "metadata": {"trigger": "manual", "delta_baseline_session_id": None},
        }
    )
    store.update_session(completed)
    store.create_session(make_session("session-b", room_id="room-b"))

    assert store.get_session("session-a") == completed
    assert store.list_sessions(room_id="room-a") == [completed]
    assert store.list_sessions(status=SessionStatus.COMPLETED) == [completed]
    assert store.delete_session("session-a") is True
    assert store.get_session("session-a") is None
    assert store.delete_session("session-a") is False


def test_sqlite_store_reopens_existing_database(tmp_path: Path) -> None:
    database_path = tmp_path / "nested" / "warroom.sqlite3"
    first_store = SQLiteStore(database_path)
    first_store.create_session(make_session("session-a"))

    second_store = SQLiteStore(database_path)

    assert second_store.get_session("session-a") == make_session("session-a")


def test_sqlite_store_crud_for_artifact_metadata(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.create_session(make_session("session-a"))
    metadata = ArtifactMetadata(
        artifact_id="artifact-a",
        session_id="session-a",
        artifact_name="house_view",
        artifact_type="debate_artifact",
        uri="session-a/house_view.json",
        created_at=BASE_TIME,
        metadata={"phase": "pm_synthesis"},
    )

    created = store.create_artifact_metadata(metadata)

    assert created == metadata
    assert store.get_artifact_metadata("artifact-a") == metadata
    assert store.list_artifact_metadata(session_id="session-a") == [metadata]
    assert store.list_artifact_metadata(artifact_type="debate_artifact") == [metadata]

    updated = replace(
        metadata,
        uri="session-a/house_view-v2.json",
        metadata={"phase": "pm_synthesis", "version": 2},
    )
    store.update_artifact_metadata(updated)

    assert store.get_artifact_metadata("artifact-a") == updated
    assert store.delete_artifact_metadata("artifact-a") is True
    assert store.get_artifact_metadata("artifact-a") is None
    assert store.delete_artifact_metadata("artifact-a") is False


def test_sqlite_store_cascades_artifact_metadata_when_session_deleted(tmp_path: Path) -> None:
    store = make_store(tmp_path)
    store.create_session(make_session("session-a"))
    store.create_artifact_metadata(
        ArtifactMetadata(
            artifact_id="artifact-a",
            session_id="session-a",
            artifact_name="checkpoint_session_build",
            artifact_type="checkpoint",
            uri="session-a/checkpoint_session_build.json",
            created_at=BASE_TIME,
            metadata={},
        )
    )

    assert store.delete_session("session-a") is True

    assert store.get_artifact_metadata("artifact-a") is None
