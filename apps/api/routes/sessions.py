"""FastAPI session lifecycle routes."""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field

from warroom.llm.client import GenerativeLanguageClient
from warroom.models.enums import DataMode, DebateMode, SessionStatus
from warroom.models.session import Session, Snapshot
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.services.session_runner import SessionRunner
from warroom.storage.snapshot_store import persist_snapshot

from .dependencies import (
    get_event_log,
    get_llm_client,
    get_session_runner,
    get_snapshot_preparation_service,
)
from .events import EventEnvelope, EventLog

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


class CreateSessionRequest(BaseModel):
    """Manual session creation request."""

    model_config = ConfigDict(extra="forbid")

    room_id: str = Field(default="macro-room", min_length=1)
    session_id: str | None = Field(default=None, min_length=1)
    metadata: dict[str, Any] = Field(default_factory=dict)
    data_mode: DataMode = DataMode.DEMO
    debate_mode: DebateMode = DebateMode.DETERMINISTIC


class RunSessionRequest(BaseModel):
    """Manual run request with a caller-provided frozen snapshot."""

    model_config = ConfigDict(extra="forbid")

    snapshot: Snapshot | None = None
    attack_budget: int = Field(default=10, ge=1)


class PrepareSessionRequest(BaseModel):
    """Backend snapshot preparation request."""

    model_config = ConfigDict(extra="forbid")

    data_mode: DataMode = DataMode.DEMO
    debate_mode: DebateMode = DebateMode.DETERMINISTIC


class PrepareSessionResponse(BaseModel):
    """Response returned after preparing a backend-owned snapshot."""

    model_config = ConfigDict(extra="forbid")

    session: Session
    snapshot: Snapshot


class RunSessionResponse(BaseModel):
    """Response returned after a local deterministic session run."""

    model_config = ConfigDict(extra="forbid")

    session: Session
    artifact_refs: list[str]
    events: list[EventEnvelope]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_session(
    request: CreateSessionRequest,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> Session:
    """Create a session metadata record without starting a run."""

    try:
        return runner.create_session(
            room_id=request.room_id,
            session_id=request.session_id,
            metadata={
                "trigger": "manual",
                "data_mode": request.data_mode.value,
                "debate_mode": request.debate_mode.value,
                "moderator_mode": "deterministic",
                "llm_rollout_stage": (
                    str(request.metadata.get("llm_rollout_stage", "full"))
                    if request.debate_mode is DebateMode.LLM
                    else "disabled"
                ),
                **request.metadata,
            },
        )
    except ValueError as exc:
        raise _api_error("session_conflict", str(exc), status.HTTP_409_CONFLICT) from exc


@router.get("")
def list_sessions(
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
    room_id: Annotated[str | None, Query()] = None,
    status_filter: Annotated[SessionStatus | None, Query(alias="status")] = None,
) -> list[Session]:
    """List persisted session metadata records."""

    return cast(
        list[Session],
        runner.metadata_store.list_sessions(room_id=room_id, status=status_filter),
    )


@router.get("/{session_id}")
def fetch_session(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> Session:
    """Fetch one session metadata record."""

    session = runner.fetch_session(session_id)
    if session is None:
        raise _api_error("session_not_found", f"Unknown session_id: {session_id}", 404)
    return session


@router.post("/{session_id}/run")
def run_session(
    session_id: str,
    request: RunSessionRequest,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
    event_log: Annotated[EventLog, Depends(get_event_log)],
) -> RunSessionResponse:
    """Run a manually-created session from a frozen snapshot."""

    artifact_refs = [
        f"{session_id}/snapshot.json",
        f"{session_id}/state.json",
        f"{session_id}/house_view.json",
        f"{session_id}/claim_survival.json",
        f"{session_id}/debate_trace.json",
        f"{session_id}/delta.json",
        f"{session_id}/house_report.json",
        f"{session_id}/final_call.json",
        f"{session_id}/debate_consequence_trace.json",
        f"{session_id}/geo_relationships.json",
        f"{session_id}/coverage.json",
        f"{session_id}/country_briefs.json",
    ]
    events: list[EventEnvelope] = []
    suppress_terminal_events_from_runner = True

    def emit_progress(event_type: str, round_name: str, message: str) -> None:
        nonlocal suppress_terminal_events_from_runner
        if (
            suppress_terminal_events_from_runner
            and event_type in {"checkpoint_saved", "session_completed"}
        ):
            return
        status_for_event = event_status[0]
        if event_type == "session_failed":
            status_for_event = SessionStatus.FAILED
        elif event_type in {"checkpoint_saved", "session_completed"}:
            status_for_event = SessionStatus.COMPLETED
        events.append(
            event_log.append(
                session_id=session_id,
                room_id=session.room_id,
                status=status_for_event,
                event_type=event_type,
                round_name=round_name,
                artifact_refs=artifact_refs,
                message=message,
            )
        )

    session = runner.fetch_session(session_id)
    if session is None:
        raise _api_error("session_not_found", f"Unknown session_id: {session_id}", 404)
    event_status = [SessionStatus.RUNNING]

    try:
        result = runner.run_session(
            session_id,
            request.snapshot,
            attack_budget=request.attack_budget,
            progress_callback=emit_progress,
        )
    except ValueError as exc:
        event_status[0] = SessionStatus.FAILED
        raise _api_error("session_run_failed", str(exc), 400, session_id=session_id) from exc
    except Exception as exc:  # noqa: BLE001 - prepared snapshot missing or runtime failure
        event_status[0] = SessionStatus.FAILED
        raise _api_error("session_run_failed", str(exc), 500, session_id=session_id) from exc
    emit_progress("debate_trace_derived", "trace", "Debate consequence trace derived.")
    emit_progress("geo_projection_built", "geo", "Thin globe relationships projected.")
    emit_progress("house_report_built", "report", "House report projection built.")
    event_status[0] = result.session.status
    suppress_terminal_events_from_runner = False
    emit_progress("checkpoint_saved", "persistence", "Run artifacts persisted locally.")
    emit_progress("session_completed", "session", "Session completed.")
    return RunSessionResponse(session=result.session, artifact_refs=artifact_refs, events=events)


@router.post("/{session_id}/prepare")
def prepare_session(
    session_id: str,
    request: PrepareSessionRequest,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
    preparation_service: Annotated[
        SnapshotPreparationService, Depends(get_snapshot_preparation_service)
    ],
    llm_client: Annotated[GenerativeLanguageClient, Depends(get_llm_client)],
    event_log: Annotated[EventLog, Depends(get_event_log)],
) -> PrepareSessionResponse:
    """Prepare a backend-owned snapshot for one session."""

    session = runner.fetch_session(session_id)
    if session is None:
        raise _api_error("session_not_found", f"Unknown session_id: {session_id}", 404)
    if (
        request.debate_mode is DebateMode.LLM
        and not llm_client.config.api_key
        and not llm_client.config.nvda_api_key
    ):
        raise _api_error(
            "session_prepare_failed",
            "WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required for debate_mode=llm",
            400,
            session_id=session_id,
        )

    try:
        if request.data_mode is DataMode.LIVE:
            event_log.append(
                session_id=session_id,
                room_id=session.room_id,
                status=session.status,
                event_type="live_collection_started",
                round_name="collection",
                artifact_refs=[],
                message="Live collector lifecycle started.",
            )
        snapshot, preparation_metadata = preparation_service.prepare_snapshot(
            session_id,
            data_mode=request.data_mode,
        )
        updated_session = runner.prepare_session(
            session_id,
            snapshot,
            metadata_update={
                **preparation_metadata,
                "debate_mode": request.debate_mode.value,
                "moderator_mode": "deterministic",
                "llm_rollout_stage": (
                    str(session.metadata.get("llm_rollout_stage", "full"))
                    if request.debate_mode is DebateMode.LLM
                    else "disabled"
                ),
            },
        )
        persist_snapshot(snapshot, preparation_metadata=preparation_metadata)
    except ValueError as exc:
        raise _api_error("session_prepare_failed", str(exc), 400, session_id=session_id) from exc
    except Exception as exc:  # noqa: BLE001 - provider/network/runtime failure surfaced to caller
        raise _api_error("session_prepare_failed", str(exc), 502, session_id=session_id) from exc

    if request.data_mode is DataMode.LIVE:
        event_log.append(
            session_id=session_id,
            room_id=updated_session.room_id,
            status=updated_session.status,
            event_type="live_collection_completed",
            round_name="collection",
            artifact_refs=[f"{session_id}/snapshot.json"],
            message="Live collector lifecycle completed with a trusted frozen snapshot.",
        )
    event_log.append(
        session_id=session_id,
        room_id=updated_session.room_id,
        status=updated_session.status,
        event_type="snapshot_prepared",
        round_name="snapshot",
        artifact_refs=[f"{session_id}/snapshot.json"],
        message="Backend snapshot prepared for manual run.",
    )
    return PrepareSessionResponse(session=updated_session, snapshot=snapshot)


def _api_error(
    error_code: str,
    message: str,
    http_status: int,
    *,
    session_id: str | None = None,
    retryable: bool = False,
) -> HTTPException:
    return HTTPException(
        status_code=http_status,
        detail={
            "error_code": error_code,
            "message": message,
            "session_id": session_id,
            "retryable": retryable,
        },
    )
