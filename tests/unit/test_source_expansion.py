from __future__ import annotations

import importlib
from datetime import UTC, datetime

from pytest import MonkeyPatch

official_macro = importlib.import_module("warroom.collectors.global.official_macro")
rss_news = importlib.import_module("warroom.collectors.global.rss_news")
telegram_bot = importlib.import_module("warroom.collectors.global.telegram_bot")


def fixed_clock() -> datetime:
    return datetime(2026, 4, 27, tzinfo=UTC)


def test_official_macro_collectors_normalize_evidence() -> None:
    def fetch_json(url: str) -> object:
        if "datamapper" in url:
            return {"values": {"NGDP_RPCH": {"USA": {"2025": 2.1}}}}
        return {"USA": {"2025-Q4": 101.2}}

    imf = official_macro.collect_imf_datamapper(fetch_json=fetch_json, clock=fixed_clock)
    oecd = official_macro.collect_oecd_sdmx(fetch_json=fetch_json, clock=fixed_clock)
    bis = official_macro.collect_bis_sdmx(fetch_json=fetch_json, clock=fixed_clock)

    assert imf[0].source_family == "imf"
    assert oecd[0].source_family == "oecd"
    assert bis[0].source_family == "bis"
    assert imf[0].provider == "IMF DataMapper"


def test_telegram_url_and_normalization() -> None:
    url = telegram_bot.telegram_updates_url(
        "token",
        offset=10,
        allowed_updates=["channel_post"],
    )

    assert "offset=10" in url
    assert "allowed_updates" in url

    def fetch_json(_url: str) -> object:
        return {
            "ok": True,
            "result": [
                {
                    "update_id": 11,
                    "channel_post": {
                        "message_id": 7,
                        "date": 1777248000,
                        "chat": {"id": -1001, "title": "Macro", "username": "macro"},
                        "text": "Policy signal from channel",
                    },
                }
            ],
        }

    items = telegram_bot.collect_telegram_updates(
        token="token",
        chat_ids=["-1001"],
        fetch_json=fetch_json,
        clock=fixed_clock,
    )

    assert len(items) == 1
    assert items[0].source_family == "telegram"
    assert items[0].provider == "Telegram Bot API"
    assert items[0].metadata["chat_id"] == "-1001"


def test_rss_reads_env_configured_feeds(monkeypatch: MonkeyPatch) -> None:
    monkeypatch.setenv("WARROOM_RSS_FEEDS", "https://example.com/feed.xml")

    def fetch_text(url: str) -> str:
        if url != "https://example.com/feed.xml":
            raise RuntimeError("skip built-in feed")
        return """
        <rss><channel><item>
          <title>Custom macro headline</title>
          <link>https://example.com/a</link>
          <pubDate>Mon, 27 Apr 2026 00:00:00 GMT</pubDate>
        </item></channel></rss>
        """

    items = rss_news.collect_rss_news(fetch_text=fetch_text)

    assert len(items) == 1
    assert items[0].metadata["feed"] == "custom_0"
