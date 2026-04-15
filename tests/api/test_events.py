from __future__ import annotations

import time
from pathlib import Path
from threading import Thread
from typing import Any, cast

from apps.api.routes.events import EventLog
from tests.api.helpers import make_client, run_completed_session
from warroom.models.enums import SessionStatus


def test_events_route_replays_after_last_event_id_and_sends_keep_alive(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    run_completed_session(client)

    response = client.get(
        "/api/sessions/session-a/events",
        params={"close_after_replay": True},
        headers={"Last-Event-Id": "session-a:10"},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert "id: session-a:11" in response.text
    assert "event: checkpoint_saved" in response.text
    assert "id: session-a:12" in response.text
    assert "event: session_completed" in response.text
    assert "id: session-a:10" not in response.text
    assert ": keep-alive" in response.text


def test_event_log_keeps_last_100_events_with_monotonic_sequence(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    app_with_state = cast(Any, client.app)
    event_log = cast(EventLog, app_with_state.state.event_log)

    for index in range(105):
        event_log.append(
            session_id="session-a",
            room_id="room-a",
            status=SessionStatus.RUNNING,
            event_type="checkpoint_saved",
            message=f"checkpoint {index}",
        )

    replay = event_log.replay("session-a")

    assert len(replay) == 100
    assert replay[0].sequence == 6
    assert replay[-1].sequence == 105
    assert [event.sequence for event in event_log.replay("session-a", "session-a:103")] == [
        104,
        105,
    ]


def test_event_log_waits_for_events_appended_after_subscription(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    app_with_state = cast(Any, client.app)
    event_log = cast(EventLog, app_with_state.state.event_log)
    observed_event_types: list[str] = []

    def wait_for_events() -> None:
        observed_event_types.extend(
            event.event_type
            for event in event_log.wait_for_new_events("session-live", timeout_seconds=1.0)
        )

    waiter = Thread(target=wait_for_events, daemon=True)
    waiter.start()

    time.sleep(0.1)
    event_log.append(
        session_id="session-live",
        room_id="room-a",
        status=SessionStatus.RUNNING,
        event_type="session_started",
        message="Manual session run started.",
    )
    event_log.append(
        session_id="session-live",
        room_id="room-a",
        status=SessionStatus.COMPLETED,
        event_type="session_completed",
        message="Session completed.",
    )

    waiter.join(timeout=2)
    assert not waiter.is_alive()
    assert observed_event_types == ["session_started", "session_completed"]
