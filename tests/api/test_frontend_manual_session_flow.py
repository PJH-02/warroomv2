from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from tests.api.test_analyst_runs import FakeLLM, FakeLLMFactory, FakePreparationService
from warroom.services.analyst_run_service import AnalystRunService
from warroom.storage import FileSystemArtifactStore, SQLiteStore


def test_legacy_frontend_demo_snapshot_session_flow_still_runs_end_to_end(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
        )
    )

    create_response = client.post(
        "/api/sessions",
        json={
            "room_id": "macro-room",
            "session_id": "frontend-demo",
            "metadata": {"operator": "frontend"},
        },
    )
    assert create_response.status_code == 201

    session_id = create_response.json()["session_id"]
    prepare_response = client.post(
        f"/api/sessions/{session_id}/prepare",
        json={"data_mode": "demo", "debate_mode": "deterministic"},
    )
    assert prepare_response.status_code == 200

    run_response = client.post(
        f"/api/sessions/{session_id}/run",
        json={"attack_budget": 4},
    )
    assert run_response.status_code == 200
    assert run_response.json()["session"]["status"] == "completed"

    artifacts_response = client.get(f"/api/sessions/{session_id}/artifacts")
    assert artifacts_response.status_code == 200
    bundle = artifacts_response.json()
    assert bundle["house_view"]["session_id"] == session_id
    assert len(bundle["debate_trace"]["messages"]) > 0
    assert len(bundle["evidence"]) == 6
    assert bundle["house_report"]["consequence_ids"]
    assert bundle["geo_relationships"]["nodes"]
    assert bundle["coverage"]["packet_status"]["US_PACKET"] is True
    assert bundle["country_briefs"]


def test_frontend_primary_analyst_run_returns_summary_markdown_bundle(tmp_path: Path) -> None:
    metadata_store = SQLiteStore(tmp_path / "metadata.sqlite3")
    artifact_store = FileSystemArtifactStore(tmp_path / "artifacts")
    service = AnalystRunService(
        metadata_store,
        artifact_store,
        FakePreparationService(),
        FakeLLM({}),
        llm_client_factory=FakeLLMFactory(),
    )
    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
            analyst_run_service=service,
        )
    )

    response = client.post("/api/analyst-runs", json={"session_id": "frontend-primary"})
    assert response.status_code == 200

    payload = response.json()
    assert "frontend-primary/summary.md" in payload["artifact_refs"]

    bundle_response = client.get("/api/sessions/frontend-primary/artifacts")
    assert bundle_response.status_code == 200
    bundle = bundle_response.json()
    assert bundle["final_report"]["title"] == "market report"
    assert bundle["summary_markdown"].startswith("# market report")
    assert bundle["house_report"]["kr_view"] == "geo"
    assert bundle["house_report"]["spillover_interpretation"] == "summary"
    assert bundle["house_view"]["kr_view"] == "geo"
    assert bundle["house_view"]["spillover_interpretation"] == "summary"
    assert bundle["house_report"]["final_call_brief"]["macro_summary"] == "macro"
    assert bundle["house_report"]["final_call_brief"]["geopolitical_summary"] == "geo"
    assert bundle["house_report"]["final_call_brief"]["debate_summary"] == "critic"
    assert (
        bundle["house_report"]["final_call_brief"]["provenance"]["generation_mode"] == "llm_debate"
    )
