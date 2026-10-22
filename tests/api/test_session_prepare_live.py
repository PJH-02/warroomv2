from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from _pytest.monkeypatch import MonkeyPatch
from fastapi.testclient import TestClient

from apps.api.main import create_app
from warroom.llm.client import GenerativeLanguageClient
from warroom.llm.model_router import ModelRouter, ModelRouterConfig
from warroom.services.session_preparation import SnapshotPreparationService


def test_prepare_live_route_uses_backend_snapshot_service(
    tmp_path: Path,
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("FRED_API_KEY", "fred-test")
    monkeypatch.setenv("ECOS_API_KEY", "ecos-test")
    monkeypatch.setenv("KOSIS_API_KEY", "kosis-test")

    def fetch_json(url: str) -> object:
        if "stlouisfed.org" in url:
            return {"observations": [{"value": "1.0", "date": "2026-04-09"}]}
        if "ecos.bok.or.kr" in url:
            return {"StatisticSearch": {"row": [{"DATA_VALUE": "1.0", "TIME": "20260409"}]}}
        if "kosis.kr" in url:
            return {"data": [{"DT": "1.0", "PRD_DE": "2026.04"}]}
        if "gdeltproject.org" in url:
            return {
                "articles": [
                    {
                        "url": "https://example.com/news",
                        "title": "Spillover article",
                        "seendate": "20260409T000000Z",
                    }
                ]
            }
        raise AssertionError(f"Unexpected URL: {url}")

    def price_fetcher(symbol: str) -> dict[str, object]:
        return {
            "close": 100.0,
            "observed_at": datetime(2026, 4, 9, tzinfo=UTC).isoformat(),
            "source_url": f"https://example.com/{symbol}",
        }

    def translator(text: str, language: str) -> str:
        return f"EN::{language}::{text}"

    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
            snapshot_preparation_service=SnapshotPreparationService(
                clock=lambda: datetime(2026, 4, 9, tzinfo=UTC),
                fetch_json=fetch_json,
                price_fetcher=price_fetcher,
                primary_translator=translator,
            ),
        )
    )

    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-live"},
    )
    assert create_response.status_code == 201

    prepare_response = client.post(
        "/api/sessions/session-live/prepare",
        json={"data_mode": "live", "debate_mode": "deterministic"},
    )

    assert prepare_response.status_code == 200
    payload = prepare_response.json()
    assert payload["session"]["snapshot_id"] == "session-live:snapshot"
    assert payload["session"]["metadata"]["data_mode"] == "live"
    assert isinstance(payload["session"]["metadata"]["source_health"], list)
    assert any(
        item["component_id"] == "fred" for item in payload["session"]["metadata"]["source_health"]
    )
    assert set(payload["session"]["metadata"]["collector_sources_used"]) >= {
        "fred",
        "ecos",
        "kosis",
        "yfinance",
    }
    assert set(payload["session"]["metadata"]["collector_sources_used"]).isdisjoint(
        {
            "gdelt",
            "naver_news",
            "rss",
        }
    )
    assert payload["snapshot"]["session_id"] == "session-live"

    replay_response = client.get(
        "/api/sessions/session-live/events",
        params={"close_after_replay": "true"},
    )
    assert replay_response.status_code == 200
    assert "event: live_collection_started" in replay_response.text
    assert "event: live_collection_completed" in replay_response.text


def test_prepare_live_route_fails_clearly_when_required_keys_are_missing(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
            snapshot_preparation_service=SnapshotPreparationService(),
            llm_client=_empty_llm_client(),
        )
    )

    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-live-missing-keys"},
    )
    assert create_response.status_code == 201

    prepare_response = client.post(
        "/api/sessions/session-live-missing-keys/prepare",
        json={"data_mode": "live", "debate_mode": "llm"},
    )

    assert prepare_response.status_code == 400
    payload = prepare_response.json()
    assert payload["detail"]["error_code"] == "session_prepare_failed"
    assert (
        "WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required"
        in payload["detail"]["message"]
    )


def test_prepare_live_llm_route_fails_clearly_when_llm_key_is_missing(tmp_path: Path) -> None:
    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
            snapshot_preparation_service=SnapshotPreparationService(),
            llm_client=_empty_llm_client(),
        )
    )

    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-live-missing-llm-key"},
    )
    assert create_response.status_code == 201

    prepare_response = client.post(
        "/api/sessions/session-live-missing-llm-key/prepare",
        json={"data_mode": "demo", "debate_mode": "llm"},
    )

    assert prepare_response.status_code == 400
    payload = prepare_response.json()
    assert payload["detail"]["error_code"] == "session_prepare_failed"
    assert (
        "WARROOM_LLM_API_KEY, ZAI_API_KEY, or NVDA_LLM_API_KEY is required"
        in payload["detail"]["message"]
    )


def test_prepare_llm_route_accepts_nvidia_only_llm_key(tmp_path: Path) -> None:
    llm_client = GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                api_key=None,
                nvda_api_key="nvidia-key",
                nvda_base_url="https://integrate.api.nvidia.com/v1",
            )
        )
    )
    client = TestClient(
        create_app(
            database_path=tmp_path / "metadata.sqlite3",
            artifact_root=tmp_path / "artifacts",
            snapshot_preparation_service=SnapshotPreparationService(),
            llm_client=llm_client,
        )
    )
    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": "session-nvda-llm"},
    )
    assert create_response.status_code == 201

    prepare_response = client.post(
        "/api/sessions/session-nvda-llm/prepare",
        json={"data_mode": "demo", "debate_mode": "llm"},
    )

    assert prepare_response.status_code == 200
    assert prepare_response.json()["session"]["metadata"]["debate_mode"] == "llm"


def _empty_llm_client() -> GenerativeLanguageClient:
    return GenerativeLanguageClient(
        ModelRouter(
            ModelRouterConfig(
                api_key=None,
                nvda_api_key=None,
                nvda_base_url="https://integrate.api.nvidia.com/v1",
            )
        )
    )
