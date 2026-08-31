from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from apps.api.main import create_app
from tests.api.helpers import make_snapshot
from warroom.llm.client import LLMResponse
from warroom.models.enums import DataMode
from warroom.services.analyst_run_service import AnalystRunService
from warroom.storage import FileSystemArtifactStore, SQLiteStore


class FakePreparationService:
    def prepare_snapshot(
        self,
        session_id: str,
        *,
        data_mode: DataMode,
    ) -> tuple[object, dict[str, Any]]:
        assert data_mode is DataMode.LIVE
        return make_snapshot(session_id), {
            "collector_sources_used": ["fixture"],
            "data_mode": "live",
        }


class FakeLLM:
    def __init__(self, payload: dict[str, object]) -> None:
        self.payload = payload
        self.last_response: LLMResponse | None = None

    def generate_text(self, *_args: object, **_kwargs: object) -> LLMResponse:
        self.last_response = LLMResponse(
            model="fake-model",
            provider="fake-provider",
            text=json.dumps(self.payload),
            raw={},
        )
        return self.last_response


class FakeLLMFactory:
    def __init__(self) -> None:
        self.payloads: list[dict[str, object]] = [
            {
                "analyst_id": "macro_analyst",
                "round_index": 0,
                "thesis": "macro view",
                "evidence_refs": ["spillover-rates"],
                "accepted_critic_points": ["rates"],
                "unresolved_risks": ["fed"],
                "revision_notes": ["initial"],
            },
            {
                "analyst_id": "geopolitical_analyst",
                "round_index": 0,
                "thesis": "geo view",
                "evidence_refs": ["spillover-usd"],
                "accepted_critic_points": ["trade"],
                "unresolved_risks": ["tariff"],
                "revision_notes": ["initial"],
            },
            {
                "summary": "critic clean",
                "accepted_points": ["ok"],
                "challenged_points": [],
                "missing_evidence": [],
                "evidence_refs": ["spillover-rates"],
                "has_blocking_challenges": False,
                "macro_required_updates": [],
                "geopolitical_required_updates": [],
                "blocking_challenges": [],
                "non_blocking_notes": [],
            },
            {
                "session_id": "ignored",
                "title": "market report",
                "executive_summary": "summary",
                "macro_section": "macro",
                "geopolitical_section": "geo",
                "critic_section": "critic",
                "market_implications": ["stocks"],
                "top_risks": ["policy"],
                "watch_items": ["FOMC"],
                "evidence_refs": ["spillover-rates"],
                "generation_mode": "llm_debate",
                "provider": None,
                "model": None,
            },
        ]

    def __call__(self) -> FakeLLM:
        return FakeLLM(self.payloads.pop(0))


def test_analyst_run_route_completes_and_persists_final_report(tmp_path: Path) -> None:
    metadata_store = SQLiteStore(tmp_path / "metadata.sqlite3")
    artifact_store = FileSystemArtifactStore(tmp_path / "artifacts")
    service = AnalystRunService(
        metadata_store,
        artifact_store,
        FakePreparationService(),
        FakeLLM({}),
        llm_client_factory=FakeLLMFactory(),
    )
    app = create_app(
        database_path=tmp_path / "metadata.sqlite3",
        artifact_root=tmp_path / "artifacts",
        analyst_run_service=service,
    )
    client = TestClient(app)

    response = client.post("/api/analyst-runs", json={"session_id": "analyst-api"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["session"]["status"] == "completed"
    assert payload["final_report"]["generation_mode"] == "llm_debate"
    assert payload["debate_rounds"] == 1
    assert payload["stopped_reason"] == "critic_clean"
    assert "analyst-api/final_report.json" in payload["artifact_refs"]
    assert "analyst-api/summary.md" in payload["artifact_refs"]
    assert (tmp_path / "artifacts" / "analyst-api" / "final_report.json").exists()
    assert (tmp_path / "artifacts" / "analyst-api" / "summary.md").exists()

    bundle_response = client.get("/api/sessions/analyst-api/artifacts")
    assert bundle_response.status_code == 200
    bundle = bundle_response.json()
    assert bundle["final_report"]["title"] == "market report"
    assert bundle["summary_markdown"].startswith("# market report")
    assert bundle["final_call"]["generation_mode"] == "llm_debate"
    assert bundle["claim_survival"] == []
