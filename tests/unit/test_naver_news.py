from __future__ import annotations

import importlib
from datetime import UTC, datetime

from warroom.models.enums import EvidenceCategory

naver_news = importlib.import_module("warroom.collectors.global.naver_news")
collect_naver_news = naver_news.collect_naver_news
fetch_naver_news_family = naver_news.fetch_naver_news_family
naver_news_url = naver_news.naver_news_url


def test_naver_news_url_encodes_query_and_caps_display() -> None:
    url = naver_news_url("금리 환율", display=200)

    assert url.startswith("https://openapi.naver.com/v1/search/news.json?")
    assert "query=%EA%B8%88%EB%A6%AC+%ED%99%98%EC%9C%A8" in url
    assert "display=100" in url
    assert "sort=date" in url


def test_fetch_naver_news_family_uses_auth_headers_and_normalizes_html() -> None:
    seen: dict[str, object] = {}

    def fetch_json(url: str, headers: dict[str, str]) -> object:
        seen["url"] = url
        seen["headers"] = headers
        return {
            "items": [
                {
                    "title": "<b>Fed</b> 금리",
                    "description": "달러 &amp; 환율",
                    "originallink": "https://news.example/a",
                    "pubDate": "Mon, 22 Apr 2026 10:30:00 +0900",
                }
            ]
        }

    rows = fetch_naver_news_family(
        "Fed 금리",
        fetch_json_with_headers=fetch_json,
        client_id="client-id",
        client_secret="client-secret",
    )

    assert seen["headers"] == {
        "X-Naver-Client-Id": "client-id",
        "X-Naver-Client-Secret": "client-secret",
    }
    assert rows == [
        {
            "title": "Fed 금리",
            "description": "달러 & 환율",
            "url": "https://news.example/a",
            "published_at": "Mon, 22 Apr 2026 10:30:00 +0900",
        }
    ]


def test_collect_naver_news_builds_news_evidence() -> None:
    def fetch_json(_url: str, _headers: dict[str, str]) -> object:
        return {
            "items": [
                {
                    "title": "반도체 수출 제재",
                    "description": "지정학 리스크 확대",
                    "link": "https://news.example/b",
                    "pubDate": "Mon, 22 Apr 2026 10:30:00 +0900",
                }
            ]
        }

    items = collect_naver_news(
        ["반도체 제재"],
        fetch_json_with_headers=fetch_json,
        client_id="client-id",
        client_secret="client-secret",
        clock=lambda: datetime(2026, 4, 22, tzinfo=UTC),
    )

    assert len(items) == 1
    assert items[0].provider == "Naver News Search"
    assert items[0].source_family == "naver_news"
    assert items[0].category is EvidenceCategory.NEWS
    assert items[0].metadata["query_family"] == "반도체 제재"
