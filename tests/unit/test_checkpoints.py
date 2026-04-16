from __future__ import annotations

from datetime import UTC, datetime

import pytest

from warroom.graph.state import CommitteeState
from warroom.models.enums import RuntimePhase, SessionStatus
from warroom.models.session import Session
from warroom.services.checkpoints import CheckpointService


def make_state() -> CommitteeState:
    session = Session(
        session_id="session-1",
        room_id="room-1",
        status=SessionStatus.RUNNING,
        created_at=datetime(2026, 4, 10, tzinfo=UTC),
    )
    return CommitteeState(session=session, metadata={"stage": "test"})


def test_checkpoint_save_and_restore_preserve_state_identity(tmp_path) -> None:  # type: ignore[no-untyped-def]
    service = CheckpointService(tmp_path)
    created_at = datetime(2026, 4, 10, 4, 0, tzinfo=UTC)

    saved = service.save(
        make_state(),
        RuntimePhase.OPENING_CLAIMS,
        checkpoint_id="session-1/openings:checkpoint",
        created_at=created_at,
        metadata={"reason": "after_openings"},
    )
    restored = service.restore("session-1/openings:checkpoint")

    assert saved.path.exists()
    assert restored.checkpoint.checkpoint_id == "session-1/openings:checkpoint"
    assert restored.checkpoint.created_at == created_at
    assert restored.state.session is not None
    assert restored.state.session.session_id == "session-1"
    assert restored.state.metadata == {"stage": "test"}
    assert restored.state.checkpoints == [restored.checkpoint]


def test_checkpoint_rejects_state_without_session(tmp_path) -> None:  # type: ignore[no-untyped-def]
    service = CheckpointService(tmp_path)

    with pytest.raises(ValueError, match="before a session exists"):
        service.save(CommitteeState(), RuntimePhase.SESSION_BUILD)
