"""SSE session events route and in-memory replay log."""

from __future__ import annotations

import asyncio
import json
from collections import defaultdict, deque
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import UTC, datetime
from threading import Condition
from typing import Annotated, Any, Deque

from fastapi import APIRouter, Depends, Header, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from warroom.models.enums import SessionStatus

router = APIRouter(prefix="/api/sessions", tags=["events"])


class EventEnvelope(BaseModel):
    """SSE event envelope required by the Phase 4 API contract."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    event_id: str = Field(min_length=1)
    sequence: int = Field(ge=1)
    event_type: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    room_id: str = Field(min_length=1)
    status: SessionStatus
    timestamp: datetime
    round_name: str | None = None
    artifact_refs: list[str] = Field(default_factory=list)
    message: str | None = None
    retry_ms: int | None = None


@dataclass
class EventLog:
    """Small in-memory event log with per-session last-100 replay."""

    max_events_per_session: int = 100
    _events_by_session: dict[str, Deque[EventEnvelope]] = field(
        default_factory=lambda: defaultdict(deque)
    )
    _next_sequence_by_session: dict[str, int] = field(default_factory=dict)
    _conditions_by_session: dict[str, Condition] = field(
        default_factory=lambda: defaultdict(Condition)
    )

    def append(
        self,
        *,
        session_id: str,
        room_id: str,
        status: SessionStatus,
        event_type: str,
        round_name: str | None = None,
        artifact_refs: list[str] | None = None,
        message: str | None = None,
        retry_ms: int | None = None,
        timestamp: datetime | None = None,
    ) -> EventEnvelope:
        """Append one monotonic event and return the persisted envelope."""

        condition = self._conditions_by_session[session_id]
        with condition:
            sequence = self._next_sequence_by_session.get(session_id, 1)
            self._next_sequence_by_session[session_id] = sequence + 1
            envelope = EventEnvelope(
                event_id=f"{session_id}:{sequence}",
                sequence=sequence,
                event_type=event_type,
                session_id=session_id,
                room_id=room_id,
                status=status,
                timestamp=timestamp or datetime.now(UTC),
                round_name=round_name,
                artifact_refs=artifact_refs or [],
                message=message,
                retry_ms=retry_ms,
            )
            events = self._events_by_session[session_id]
            events.append(envelope)
            while len(events) > self.max_events_per_session:
                events.popleft()
            condition.notify_all()
            return envelope

    def replay(self, session_id: str, last_event_id: str | None = None) -> list[EventEnvelope]:
        """Return replayable events after Last-Event-Id, retaining only last 100."""

        with self._conditions_by_session[session_id]:
            events = list(self._events_by_session.get(session_id, deque()))
        last_sequence = self._sequence_from_event_id(last_event_id)
        if last_sequence is None:
            return events
        return [event for event in events if event.sequence > last_sequence]

    def wait_for_new_events(
        self,
        session_id: str,
        last_event_id: str | None = None,
        *,
        timeout_seconds: float = 15.0,
    ) -> list[EventEnvelope]:
        """Block until new replayable events arrive or the timeout expires."""

        last_sequence = self._sequence_from_event_id(last_event_id) or 0
        condition = self._conditions_by_session[session_id]
        with condition:
            condition.wait_for(
                lambda: self._next_sequence_by_session.get(session_id, 1) - 1 > last_sequence,
                timeout=timeout_seconds,
            )
            events = list(self._events_by_session.get(session_id, deque()))
        return [event for event in events if event.sequence > last_sequence]

    @staticmethod
    def _sequence_from_event_id(last_event_id: str | None) -> int | None:
        if not last_event_id:
            return None
        try:
            return int(last_event_id.rsplit(":", 1)[1])
        except (IndexError, ValueError):
            return None


def get_event_log_dependency() -> EventLog:
    """Placeholder overridden by app-level dependency injection."""

    raise RuntimeError("EventLog dependency was not configured")


@router.get("/{session_id}/events")
def stream_session_events(
    session_id: str,
    event_log: Annotated[EventLog, Depends(get_event_log_dependency)],
    last_event_id: Annotated[str | None, Header(alias="Last-Event-Id")] = None,
    close_after_replay: Annotated[bool, Query()] = False,
) -> StreamingResponse:
    """Stream replayable session events as Server-Sent Events."""

    async def event_stream() -> AsyncIterator[str]:
        next_event_id = last_event_id
        for event in event_log.replay(session_id, next_event_id):
            next_event_id = event.event_id
            yield _format_sse(event)
        yield ": keep-alive\n\n"
        if close_after_replay:
            return
        while True:
            for event in await asyncio.to_thread(
                event_log.wait_for_new_events,
                session_id,
                next_event_id,
            ):
                next_event_id = event.event_id
                yield _format_sse(event)
            yield ": keep-alive\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


def emit_session_progress_events(
    event_log: EventLog,
    *,
    session_id: str,
    room_id: str,
    status: SessionStatus,
    artifact_refs: list[str],
) -> list[EventEnvelope]:
    """Emit the required coarse progress milestones for one completed local run."""

    events: list[EventEnvelope] = []
    for event_type, round_name, message in [
        ("session_started", "session", "Manual session run started."),
        ("snapshot_built", "snapshot", "Frozen snapshot is available."),
        ("regime_brief_completed", "macro_pre_read", "Regime brief completed."),
        ("openings_completed", "opening_claims", "Opening claims completed."),
        (
            "challenge_assignments_completed",
            "moderator_selection",
            "Challenge assignments completed.",
        ),
        ("attacks_completed", "attack_drafts", "Attacks completed."),
        ("rebuttals_completed", "rebuttals", "Rebuttals completed."),
        ("risk_review_completed", "risk_review", "Risk review completed."),
        ("verdicts_completed", "arbitration", "Arbiter verdicts completed."),
        ("house_view_completed", "pm_synthesis", "Final House View completed."),
        ("checkpoint_saved", "persistence", "Run artifacts persisted locally."),
        ("session_completed", "session", "Session completed."),
    ]:
        events.append(
            event_log.append(
                session_id=session_id,
                room_id=room_id,
                status=status,
                event_type=event_type,
                round_name=round_name,
                artifact_refs=artifact_refs,
                message=message,
            )
        )
    return events


def _format_sse(event: EventEnvelope) -> str:
    data: dict[str, Any] = event.model_dump(mode="json")
    return (
        f"id: {event.event_id}\n"
        f"event: {event.event_type}\n"
        f"data: {json.dumps(data, sort_keys=True)}\n\n"
    )
