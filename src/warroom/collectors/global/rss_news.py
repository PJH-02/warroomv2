"""RSS/Atom news headline collector — free, no API key."""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from collections.abc import Callable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchText = Callable[[str], str]

RSS_FEEDS: list[dict[str, str | list[str]]] = [
    {
        "name": "bbc_world",
        "url": "http://feeds.bbci.co.uk/news/world/rss.xml",
        "country_scope": "global",
        "packet_targets": ["GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "name": "yahoo_finance",
        "url": "https://finance.yahoo.com/news/rssindex",
        "country_scope": "us",
        "packet_targets": ["US_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "name": "aljazeera_global",
        "url": "https://www.aljazeera.com/xml/rss/all.xml",
        "country_scope": "global",
        "packet_targets": ["GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "name": "yonhap_korea",
        "url": "https://en.yna.co.kr/RSS/news.xml",
        "country_scope": "kr",
        "packet_targets": ["KR_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "name": "nyt_world",
        "url": "https://rss.nytimes.com/services/xml/rss/nyt/World.xml",
        "country_scope": "global",
        "packet_targets": ["GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "name": "wsj_world",
        "url": "https://feeds.a.dj.com/rss/RSSWorldNews.xml",
        "country_scope": "global",
        "packet_targets": ["GLOBAL_SPILLOVER_PACKET"],
    },
]


def _parse_rss_items(xml_text: str, *, max_items: int = 10) -> list[dict[str, str]]:
    """Parse RSS/Atom XML into a list of headline dicts."""
    items: list[dict[str, str]] = []
    try:
        root = ET.fromstring(xml_text)  # noqa: S314
    except ET.ParseError:
        return items

    ns = {"atom": "http://www.w3.org/2005/Atom"}

    # Try RSS 2.0 format
    for item_el in root.iter("item"):
        title = item_el.findtext("title", "").strip()
        link = item_el.findtext("link", "").strip()
        pub_date = item_el.findtext("pubDate", "").strip()
        if title and link:
            items.append({"title": title, "url": link, "pub_date": pub_date})
        if len(items) >= max_items:
            break

    # Try Atom format if no RSS items found
    if not items:
        for entry in root.findall("atom:entry", ns):
            title = (entry.findtext("atom:title", "", ns) or "").strip()
            link_el = entry.find("atom:link", ns)
            link = (link_el.get("href", "") if link_el is not None else "").strip()
            updated = (entry.findtext("atom:updated", "", ns) or "").strip()
            if title and link:
                items.append({"title": title, "url": link, "pub_date": updated})
            if len(items) >= max_items:
                break

    return items


def _parse_pub_date(date_str: str) -> datetime:
    """Parse RSS pubDate or Atom updated timestamp."""
    if not date_str:
        return datetime.now(UTC)
    try:
        return parsedate_to_datetime(date_str).astimezone(UTC)
    except (ValueError, TypeError):
        pass
    try:
        return datetime.fromisoformat(date_str.replace("Z", "+00:00")).astimezone(UTC)
    except ValueError:
        return datetime.now(UTC)


def collect_rss_news(*, fetch_text: FetchText) -> list[Evidence]:
    """Collect headline evidence from configured RSS feeds."""
    evidence_items: list[Evidence] = []
    for feed_spec in [*RSS_FEEDS, *_env_rss_feeds()]:
        feed_name = str(feed_spec["name"])
        feed_url = str(feed_spec["url"])
        country_scope_str = str(feed_spec["country_scope"])
        packet_targets = feed_spec["packet_targets"]

        try:
            xml_text = fetch_text(feed_url)
        except Exception:  # noqa: BLE001
            continue

        for idx, item in enumerate(_parse_rss_items(xml_text)):
            observed_at = _parse_pub_date(item.get("pub_date", ""))
            evidence_items.append(
                Evidence(
                    evidence_id=f"rss:{feed_name}:{observed_at.strftime('%Y%m%dT%H%M%S')}:{idx}",
                    provider=f"RSS:{feed_name}",
                    source_family="rss",
                    category=EvidenceCategory.NEWS,
                    country_scope=CountryScope(country_scope_str),
                    title=item["title"],
                    summary=f"Headline from {feed_name}: {item['title']}",
                    observed_at=observed_at,
                    source_url=item["url"],
                    packet_targets=[PacketBucket(t) for t in packet_targets],
                    translation_status=TranslationStatus.NOT_NEEDED,
                    source_quality_score=0.0,
                    importance_score=0.0,
                    metadata={"feed": feed_name, "feed_url": feed_url},
                )
            )
    return evidence_items


def _env_rss_feeds() -> list[dict[str, str | list[str]]]:
    raw = os.getenv("WARROOM_RSS_FEEDS")
    if not raw:
        return []
    feeds: list[dict[str, str | list[str]]] = []
    for index, url in enumerate(part.strip() for part in raw.split(",") if part.strip()):
        feeds.append(
            {
                "name": f"custom_{index}",
                "url": url,
                "country_scope": "global",
                "packet_targets": ["GLOBAL_SPILLOVER_PACKET"],
            }
        )
    return feeds
