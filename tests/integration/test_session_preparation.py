from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from _pytest.monkeypatch import MonkeyPatch

from warroom.models.enums import DataMode
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.summarizer.deterministic import summarize_snapshot


def test_snapshot_preparation_service_live_mode_calls_collectors_and_builds_snapshot(
    monkeypatch: MonkeyPatch,
) -> None:
    monkeypatch.setenv("FRED_API_KEY", "fred-test")
    monkeypatch.setenv("ECOS_API_KEY", "ecos-test")
    monkeypatch.setenv("KOSIS_API_KEY", "kosis-test")
    monkeypatch.setenv("WARROOM_GDELT_SOURCE", "doc_api")

    news_cache = Path(".warroom/news/latest.json")
    if news_cache.exists():
        news_cache.unlink()

    calls: dict[str, int] = {"fred": 0, "ecos": 0, "kosis": 0, "gdelt": 0, "market": 0}

    def fetch_json(url: str) -> object:
        if "stlouisfed.org" in url:
            calls["fred"] += 1
            return {"observations": [{"value": "1.0", "date": "2026-04-09"}]}
        if "ecos.bok.or.kr" in url:
            calls["ecos"] += 1
            return {"StatisticSearch": {"row": [{"DATA_VALUE": "1.0", "TIME": "20260409"}]}}
        if "kosis.kr" in url:
            calls["kosis"] += 1
            return {"data": [{"DT": "1.0", "PRD_DE": "2026.04"}]}
        if "gdeltproject.org" in url:
            calls["gdelt"] += 1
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
        calls["market"] += 1
        return {
            "close": 100.0,
            "observed_at": datetime(2026, 4, 9, tzinfo=UTC).isoformat(),
            "source_url": f"https://example.com/{symbol}",
        }

    def translator(text: str, language: str) -> str:
        return f"EN::{language}::{text}"

    service = SnapshotPreparationService(
        clock=lambda: datetime(2026, 4, 9, tzinfo=UTC),
        fetch_json=fetch_json,
        price_fetcher=price_fetcher,
        primary_translator=translator,
    )

    snapshot, metadata = service.prepare_snapshot("session-live", data_mode=DataMode.LIVE)

    assert calls["fred"] > 0
    assert calls["ecos"] > 0
    assert calls["kosis"] > 0
    assert any(item.source_family == "gdelt" for item in snapshot.evidence_items)
    assert calls["market"] == 10
    assert snapshot.session_id == "session-live"
    assert metadata["data_mode"] == "live"
    assert str(metadata["fallback_reason"]).startswith("partial_live_coverage:")
    assert any(item["component_id"] == "fred" for item in metadata["source_health"])
    assert any(item["component_id"].startswith("gdelt_") for item in metadata["source_health"])
    summary = summarize_snapshot(snapshot)
    assert summary["coverage"]["overall_status"] == "provisional"
    assert any(item["component_id"] == "fred" for item in summary["source_health"])
    assert any(item["component_id"].startswith("gdelt_") for item in summary["source_health"])
    assert set(metadata["collector_sources_used"]) >= {
        "fred",
        "ecos",
        "kosis",
        "gdelt",
        "yfinance",
    }
