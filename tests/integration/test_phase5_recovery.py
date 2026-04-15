from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from apps.api.routes.events import EventLog
from tests.api.helpers import make_client, make_snapshot
from warroom.graph.workflow import run_committee_workflow
from warroom.models.enums import RuntimePhase, SessionStatus
from warroom.services.checkpoints import CheckpointService
from warroom.services.claim_survival import derive_claim_survival
from warroom.services.debate_trace import derive_debate_trace


def test_checkpoint_restore_recovers_inspectable_completed_state(tmp_path: Path) -> None:
    result = run_committee_workflow(make_snapshot("session-recovery"), attack_budget=8)
    service = CheckpointService(tmp_path / "checkpoints")

    saved = service.save(
        result.state,
        RuntimePhase.PM_SYNTHESIS,
        checkpoint_id="session-recovery/final",
        metadata={"reason": "phase5_recovery_regression"},
    )
    restored = service.restore("session-recovery/final")

    assert saved.path.exists()
    assert restored.checkpoint.metadata == {"reason": "phase5_recovery_regression"}
    assert restored.state.session is not None
    assert restored.state.session.status is SessionStatus.COMPLETED
    assert restored.state.house_view == result.house_view
    assert derive_debate_trace(restored.state).messages[-1].phase is RuntimePhase.PM_SYNTHESIS
    assert derive_claim_survival(
        restored.state.claims,
        restored.state.verdicts,
        restored.state.rebuttals,
    ) == result.claim_survival


def test_partial_run_metadata_and_sse_replay_remain_inspectable(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-partial"},
    )
    app_with_state = cast(Any, client.app)
    app_event_log = cast(EventLog, app_with_state.state.event_log)
    app_event_log.append(
        session_id="session-partial",
        room_id="room-a",
        status=SessionStatus.RUNNING,
        event_type="session_started",
        round_name="session",
        message="Manual run started before artifact persistence.",
    )

    assert create_response.status_code == 201
    session_response = client.get("/api/sessions/session-partial")
    missing_artifact_response = client.get("/api/sessions/session-partial/house-view")
    replay_response = client.get(
        "/api/sessions/session-partial/events",
        params={"close_after_replay": True},
    )

    assert session_response.status_code == 200
    assert session_response.json()["status"] == "created"
    assert missing_artifact_response.status_code == 404
    assert missing_artifact_response.json()["detail"]["error_code"] == "artifact_not_found"
    assert replay_response.status_code == 200
    assert "event: session_started" in replay_response.text
    assert ": keep-alive" in replay_response.text
