"""Minimal GDELT DOC 2.0 collector with safe defaults."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import urlencode

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], dict[str, object]]
SleepFn = Callable[[float], None]

MAX_QUERY_FAMILIES = 6
MAX_ARTICLES_PER_QUERY = 75
SPACING_SECONDS = 2.0
TIMEOUT_SECONDS = 30
MAX_RETRIES = 3
CACHE_TTL_HOURS = 6


def build_gdelt_query(query_family: str, *, country: str | None = None) -> str:
    terms = query_family.strip()
    if not terms:
        raise ValueError("query_family must not be empty")
    parts = [f"({terms})", "sourcelang:eng"]
    if country is not None:
        parts.append(f'"{country}"')
    return " ".join(parts)


def gdelt_doc_url(query: str, *, article_cap: int = MAX_ARTICLES_PER_QUERY) -> str:
    capped_articles = min(article_cap, MAX_ARTICLES_PER_QUERY)
    return (
        "https://api.gdeltproject.org/api/v2/doc/doc?"
        + urlencode(
            {
                "query": query,
                "mode": "ArtList",
                "format": "json",
                "maxrecords": capped_articles,
            }
        )
    )


def _articles_from_payload(payload: dict[str, object], *, article_cap: int) -> list[dict[str, str]]:
    articles = payload.get("articles")
    if not isinstance(articles, list):
        return []
    normalized: list[dict[str, str]] = []
    for item in articles[: min(article_cap, MAX_ARTICLES_PER_QUERY)]:
        if not isinstance(item, dict):
            continue
        url = item.get("url")
        title = item.get("title")
        seen_date = item.get("seendate")
        if isinstance(url, str) and isinstance(title, str) and isinstance(seen_date, str):
            normalized.append({"url": url, "title": title, "seendate": seen_date})
    return normalized


def fetch_gdelt_family(
    query_family: str,
    *,
    fetch_json: FetchJson,
    sleep: SleepFn | None = None,
    article_cap: int = MAX_ARTICLES_PER_QUERY,
    retries: int = MAX_RETRIES,
) -> list[dict[str, str]]:
    query = build_gdelt_query(query_family)
    url = gdelt_doc_url(query, article_cap=article_cap)
    attempt = 0
    while True:
        try:
            return _articles_from_payload(fetch_json(url), article_cap=article_cap)
        except Exception:
            if attempt >= retries:
                raise
            if sleep is not None:
                sleep(2**attempt)
            attempt += 1


def collect_gdelt(
    query_families: list[str],
    *,
    fetch_json: FetchJson,
    sleep: SleepFn | None = None,
    article_cap: int = MAX_ARTICLES_PER_QUERY,
) -> list[Evidence]:
    if len(query_families) > MAX_QUERY_FAMILIES:
        raise ValueError("GDELT query families exceed MVP maximum of 6")

    evidence_items: list[Evidence] = []
    for index, query_family in enumerate(query_families):
        if index > 0 and sleep is not None:
            sleep(SPACING_SECONDS)
        articles = fetch_gdelt_family(
            query_family,
            fetch_json=fetch_json,
            sleep=sleep,
            article_cap=article_cap,
        )
        for article in articles:
            observed_at = datetime.strptime(article["seendate"], "%Y%m%dT%H%M%SZ").replace(
                tzinfo=UTC
            )
            evidence_items.append(
                Evidence(
                    evidence_id=f"gdelt:{query_family}:{article['seendate']}:{len(evidence_items)}",
                    provider="GDELT DOC 2.0",
                    source_family="gdelt",
                    category=EvidenceCategory.NEWS,
                    country_scope=CountryScope.GLOBAL,
                    title=article["title"],
                    summary=f"GDELT article captured for {query_family}.",
                    observed_at=observed_at,
                    source_url=article["url"],
                    packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                    translation_status=TranslationStatus.NOT_NEEDED,
                    source_quality_score=0.0,
                    importance_score=0.0,
                    metadata={"query_family": query_family},
                )
            )
    return evidence_items
