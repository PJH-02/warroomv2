from __future__ import annotations

from pathlib import Path

from tests.api.helpers import make_client, make_snapshot


def test_session_routes_create_list_fetch_and_run_manual_session(tmp_path: Path) -> None:
    client = make_client(tmp_path)

    create_response = client.post(
        "/api/sessions",
        json={
            "room_id": "room-a",
            "session_id": "session-a",
            "metadata": {"operator": "test"},
        },
    )

    assert create_response.status_code == 201
    created = create_response.json()
    assert created["session_id"] == "session-a"
    assert created["status"] == "created"
    assert created["metadata"] == {
        "trigger": "manual",
        "operator": "test",
        "data_mode": "demo",
        "debate_mode": "deterministic",
        "moderator_mode": "deterministic",
        "llm_rollout_stage": "disabled",
    }

    list_response = client.get("/api/sessions", params={"room_id": "room-a"})
    assert list_response.status_code == 200
    assert [item["session_id"] for item in list_response.json()] == ["session-a"]

    fetch_response = client.get("/api/sessions/session-a")
    assert fetch_response.status_code == 200
    assert fetch_response.json()["status"] == "created"

    run_response = client.post(
        "/api/sessions/session-a/run",
        json={"snapshot": make_snapshot("session-a").model_dump(mode="json"), "attack_budget": 4},
    )

    assert run_response.status_code == 200
    run_payload = run_response.json()
    assert run_payload["session"]["status"] == "completed"
    assert run_payload["artifact_refs"] == [
        "session-a/snapshot.json",
        "session-a/state.json",
        "session-a/house_view.json",
        "session-a/claim_survival.json",
        "session-a/debate_trace.json",
        "session-a/delta.json",
        "session-a/house_report.json",
        "session-a/final_call.json",
        "session-a/debate_consequence_trace.json",
        "session-a/geo_relationships.json",
        "session-a/coverage.json",
        "session-a/country_briefs.json",
    ]
    assert [event["sequence"] for event in run_payload["events"]] == list(range(1, 16))
    assert run_payload["events"][0]["event_type"] == "session_started"
    assert run_payload["events"][-1]["event_type"] == "session_completed"

    completed_response = client.get("/api/sessions/session-a")
    assert completed_response.status_code == 200
    assert completed_response.json()["status"] == "completed"


def test_session_prepare_route_persists_backend_demo_snapshot(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-prepared"},
    )
    assert create_response.status_code == 201

    prepare_response = client.post(
        "/api/sessions/session-prepared/prepare",
        json={"data_mode": "demo", "debate_mode": "deterministic"},
    )

    assert prepare_response.status_code == 200
    prepared = prepare_response.json()
    assert prepared["session"]["snapshot_id"] == "session-prepared:snapshot"
    assert prepared["session"]["metadata"]["data_mode"] == "demo"
    assert prepared["session"]["metadata"]["debate_mode"] == "deterministic"
    assert prepared["snapshot"]["metadata"]["trigger"] == "manual_demo_snapshot"

    run_response = client.post(
        "/api/sessions/session-prepared/run",
        json={"attack_budget": 4},
    )
    assert run_response.status_code == 200
    assert run_response.json()["session"]["status"] == "completed"


def test_session_run_rejects_snapshot_for_different_session(tmp_path: Path) -> None:
    client = make_client(tmp_path)
    client.post("/api/sessions", json={"room_id": "room-a", "session_id": "session-a"})

    response = client.post(
        "/api/sessions/session-a/run",
        json={"snapshot": make_snapshot("other-session").model_dump(mode="json")},
    )

    assert response.status_code == 400
    assert response.json()["detail"]["error_code"] == "session_run_failed"
    assert "Snapshot session_id must match" in response.json()["detail"]["message"]
