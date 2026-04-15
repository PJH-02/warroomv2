from __future__ import annotations

import importlib
from urllib.parse import parse_qs, urlparse

import pytest

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket

gdelt = importlib.import_module("warroom.collectors.global.gdelt")
MAX_ARTICLES_PER_QUERY = gdelt.MAX_ARTICLES_PER_QUERY
SPACING_SECONDS = gdelt.SPACING_SECONDS
build_gdelt_query = gdelt.build_gdelt_query
collect_gdelt = gdelt.collect_gdelt
fetch_gdelt_family = gdelt.fetch_gdelt_family


def test_build_gdelt_query_templates_the_query_family() -> None:
    query = build_gdelt_query("fed OR inflation", country="South Korea")

    assert "(fed OR inflation)" in query
    assert "sourcelang:eng" in query
    assert '"South Korea"' in query


def test_fetch_gdelt_family_retries_then_succeeds() -> None:
    calls = {"count": 0}
    sleeps: list[float] = []

    def flaky_fetch(_url: str) -> dict[str, object]:
        calls["count"] += 1
        if calls["count"] < 3:
            raise RuntimeError("temporary failure")
        return {
            "articles": [
                {
                    "url": "https://example.com/article",
                    "title": "Fed spillover article",
                    "seendate": "20260409T010203Z",
                }
            ]
        }

    articles = fetch_gdelt_family(
        "fed spillover",
        fetch_json=flaky_fetch,
        sleep=sleeps.append,
    )

    assert len(articles) == 1
    assert calls["count"] == 3
    assert sleeps == [1, 2]


def test_collect_gdelt_enforces_article_cap_and_spacing() -> None:
    sleeps: list[float] = []

    def fake_fetch(url: str) -> dict[str, object]:
        params = parse_qs(urlparse(url).query)
        assert int(params["maxrecords"][0]) == MAX_ARTICLES_PER_QUERY
        return {
            "articles": [
                {
                    "url": f"https://example.com/{index}",
                    "title": f"Article {index}",
                    "seendate": "20260409T010203Z",
                }
                for index in range(100)
            ]
        }

    evidence_items = collect_gdelt(
        ["fed spillover", "korea exports"],
        fetch_json=fake_fetch,
        sleep=sleeps.append,
        article_cap=200,
    )

    assert len(evidence_items) == MAX_ARTICLES_PER_QUERY * 2
    assert sleeps.count(SPACING_SECONDS) == 1
    assert evidence_items[0].category is EvidenceCategory.NEWS
    assert evidence_items[0].country_scope is CountryScope.GLOBAL
    assert evidence_items[0].packet_targets == [PacketBucket.GLOBAL_SPILLOVER]


def test_collect_gdelt_rejects_more_than_six_query_families() -> None:
    with pytest.raises(ValueError, match="maximum of 6"):
        collect_gdelt(
            ["a", "b", "c", "d", "e", "f", "g"],
            fetch_json=lambda _url: {"articles": []},
        )
