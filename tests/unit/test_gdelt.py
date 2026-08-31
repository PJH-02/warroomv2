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
fetch_gdelt_bigquery_family = gdelt.fetch_gdelt_bigquery_family
build_gdelt_bigquery_sql = gdelt.build_gdelt_bigquery_sql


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
        source="doc_api",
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


def test_build_gdelt_bigquery_sql_targets_gdg_partitioned_last_15_minutes() -> None:
    sql = build_gdelt_bigquery_sql(
        "Federal Reserve inflation rates",
        article_cap=10,
        interval_minutes=15,
    )

    assert "gdelt-bq.gdeltv2.gdg_partitioned" in sql
    assert "INTERVAL 15 MINUTE" in sql
    assert "page_title" in sql
    assert "page_url" in sql
    assert "LIMIT 10" in sql


def test_fetch_gdelt_bigquery_family_uses_injected_query() -> None:
    seen = {}

    def fake_query(sql: str) -> list[dict[str, str]]:
        seen["sql"] = sql
        return [
            {
                "url": "https://example.com/a",
                "title": "Fed inflation article",
                "seendate": "20260409T010203Z",
            }
        ]

    articles = fetch_gdelt_bigquery_family(
        "Federal Reserve inflation rates",
        bigquery_query=fake_query,
        article_cap=5,
        interval_minutes=15,
    )

    assert len(articles) == 1
    assert "gdelt-bq.gdeltv2.gdg_partitioned" in seen["sql"]


def test_collect_gdelt_defaults_to_bigquery_and_falls_back_to_doc_api() -> None:
    def fake_bigquery(_sql: str) -> list[dict[str, str]]:
        raise RuntimeError("no adc")

    def fake_fetch(url: str) -> object:
        assert "gdeltproject.org" in url
        return {
            "articles": [
                {
                    "url": "https://example.com/article",
                    "title": "Fallback article",
                    "seendate": "20260409T010203Z",
                }
            ]
        }

    evidence_items = collect_gdelt(
        ["Federal Reserve inflation rates"],
        fetch_json=fake_fetch,
        bigquery_query=fake_bigquery,
    )

    assert len(evidence_items) == 1
    assert evidence_items[0].metadata["gdelt_backend"] == "doc_api"
    assert evidence_items[0].metadata["gdelt_bigquery_fallback_error"] == "no adc"


def test_gdelt_bigquery_auth_error_explains_adc_requirement(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def missing_adc(*_args: object, **_kwargs: object) -> tuple[object, str | None]:
        raise gdelt.DefaultCredentialsError("no default credentials")

    monkeypatch.setattr(gdelt.google.auth, "default", missing_adc)
    monkeypatch.setenv("WARROOM_GDELT_BIGQUERY_PROJECT_ID", "project-a")

    with pytest.raises(RuntimeError) as excinfo:
        gdelt._default_gdelt_bigquery_query("SELECT 1")

    message = str(excinfo.value)
    assert "Application Default Credentials" in message
    assert "WARROOM_GDELT_BIGQUERY_PROJECT_ID only selects" in message
    assert "GOOGLE_APPLICATION_CREDENTIALS" in message
