"""Naver news search collector used as a GDELT fallback."""

from __future__ import annotations

import html
import re
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urlencode

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence

FetchJsonWithHeaders = Callable[[str, dict[str, str]], object]

NAVER_NEWS_URL = "https://openapi.naver.com/v1/search/news.json"
DEFAULT_DISPLAY = 20


def naver_news_url(query: str, *, display: int = DEFAULT_DISPLAY, sort: str = "date") -> str:
    """Build a Naver news search URL."""

    if not query.strip():
        raise ValueError("query must not be empty")
    return NAVER_NEWS_URL + "?" + urlencode(
        {
            "query": query,
            "display": max(1, min(display, 100)),
            "sort": sort,
        }
    )


def fetch_naver_news_family(
    query_family: str,
    *,
    fetch_json_with_headers: FetchJsonWithHeaders,
    client_id: str,
    client_secret: str,
    display: int = DEFAULT_DISPLAY,
) -> list[dict[str, str]]:
    """Fetch and normalize one Naver news query family."""

    payload = fetch_json_with_headers(
        naver_news_url(query_family, display=display),
        {
            "X-Naver-Client-Id": client_id,
            "X-Naver-Client-Secret": client_secret,
        },
    )
    if not isinstance(payload, dict):
        return []
    items = payload.get("items")
    if not isinstance(items, list):
        return []
    normalized: list[dict[str, str]] = []
    for item in items[:display]:
        if not isinstance(item, dict):
            continue
        title = _strip_html(str(item.get("title", "")))
        description = _strip_html(str(item.get("description", "")))
        source_url = str(item.get("originallink") or item.get("link") or "")
        published_at = str(item.get("pubDate") or "")
        if title and source_url and published_at:
            normalized.append(
                {
                    "title": title,
                    "description": description or title,
                    "url": source_url,
                    "published_at": published_at,
                }
            )
    return normalized


def collect_naver_news(
    query_families: list[str],
    *,
    fetch_json_with_headers: FetchJsonWithHeaders,
    client_id: str,
    client_secret: str,
    clock: Callable[[], datetime] | None = None,
    display: int = DEFAULT_DISPLAY,
) -> list[Evidence]:
    """Collect Naver news families into canonical Evidence objects."""

    observed_at = (clock or (lambda: datetime.now(UTC)))()
    evidence_items: list[Evidence] = []
    for query_family in query_families:
        articles = fetch_naver_news_family(
            query_family,
            fetch_json_with_headers=fetch_json_with_headers,
            client_id=client_id,
            client_secret=client_secret,
            display=display,
        )
        for article in articles:
            published_at = _parse_pubdate(article["published_at"]) or observed_at
            channels = _infer_channels(f"{article['title']} {article['description']}")
            evidence_items.append(
                Evidence(
                    evidence_id=(
                        f"naver_news:{query_family}:{published_at.isoformat()}:{len(evidence_items)}"
                    ),
                    provider="Naver News Search",
                    source_family="naver_news",
                    category=EvidenceCategory.NEWS,
                    country_scope=CountryScope.GLOBAL,
                    language="ko",
                    source_language="ko",
                    title=article["title"],
                    summary=article["description"],
                    observed_at=observed_at,
                    published_at=published_at,
                    source_url=article["url"],
                    packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                    spillover_channels=channels,
                    source_quality_score=0.55,
                    importance_score=0.55,
                    metadata={"query_family": query_family},
                )
            )
    return evidence_items


def _strip_html(value: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def _parse_pubdate(value: str) -> datetime | None:
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _infer_channels(text: str) -> list[SpilloverChannel]:
    lowered = text.lower()
    channels: list[SpilloverChannel] = []
    keyword_map = (
        (
            ("금리", "연준", "fed", "fomc", "물가", "인플레이션", "환율", "달러"),
            SpilloverChannel.RATES,
        ),
        (("환율", "달러", "원화", "usd", "fx"), SpilloverChannel.USD),
        (("무역", "관세", "수출", "수입", "trade", "tariff"), SpilloverChannel.TRADE),
        (
            ("반도체", "엔비디아", "삼성전자", "하이닉스", "chip", "semiconductor"),
            SpilloverChannel.SEMICONDUCTORS,
        ),
        (
            ("전쟁", "제재", "지정학", "분쟁", "geopolit", "sanction", "war"),
            SpilloverChannel.GEOPOLITICS,
        ),
        (("유가", "원유", "금", "에너지", "oil", "commodity"), SpilloverChannel.COMMODITIES),
    )
    for keywords, channel in keyword_map:
        if any(keyword in lowered for keyword in keywords):
            channels.append(channel)
    return list(dict.fromkeys(channels))
