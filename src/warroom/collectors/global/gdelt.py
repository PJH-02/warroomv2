"""GDELT collector with BigQuery-first default and DOC API fallback."""

from __future__ import annotations

import os
import re
from collections.abc import Callable
from datetime import UTC, datetime
from urllib.parse import urlencode

import google.auth
import requests  # type: ignore[import-untyped]
from google.auth.exceptions import DefaultCredentialsError
from google.auth.transport.requests import Request as GoogleAuthRequest

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], object]
BigQueryQuery = Callable[[str], list[dict[str, str]]]
SleepFn = Callable[[float], None]

MAX_QUERY_FAMILIES = 6
MAX_ARTICLES_PER_QUERY = 75
SPACING_SECONDS = 2.0
TIMEOUT_SECONDS = 30
MAX_RETRIES = 3
CACHE_TTL_HOURS = 6
DEFAULT_GDELT_SOURCE = "bigquery"
DEFAULT_BIGQUERY_INTERVAL_MINUTES = 15
BIGQUERY_SCOPE = "https://www.googleapis.com/auth/bigquery.readonly"
BIGQUERY_QUERY_URL = "https://bigquery.googleapis.com/bigquery/v2/projects/{project_id}/queries"
GDG_TABLE = "`gdelt-bq.gdeltv2.gdg_partitioned`"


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


def _articles_from_payload(payload: object, *, article_cap: int) -> list[dict[str, str]]:
    if not isinstance(payload, dict):
        return []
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


def _tokenize_query_family(query_family: str) -> list[str]:
    tokens = re.findall(r"[a-z0-9]+", query_family.lower())
    return [token for token in tokens if len(token) >= 4][:6]


def build_gdelt_bigquery_sql(query_family: str, *, article_cap: int, interval_minutes: int) -> str:
    tokens = _tokenize_query_family(query_family)
    if not tokens:
        raise ValueError("query_family must contain searchable tokens")
    clauses = [
        f"LOWER(page_title) LIKE '%{token}%' OR LOWER(page_url) LIKE '%{token}%'"
        for token in tokens
    ]
    where_clause = " OR ".join(f"({clause})" for clause in clauses)
    capped_articles = min(article_cap, MAX_ARTICLES_PER_QUERY)
    return f"""
SELECT
  page_url AS url,
  page_title AS title,
  FORMAT_TIMESTAMP('%Y%m%dT%H%M%SZ', fetchdate_check) AS seendate
FROM {GDG_TABLE}
WHERE fetchdate_check >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL {interval_minutes} MINUTE)
  AND status IN ('PAGE_TITLECHANGE', 'PAGE_TEXTCHANGE')
  AND ({where_clause})
QUALIFY ROW_NUMBER() OVER (PARTITION BY page_url ORDER BY fetchdate_check DESC) = 1
ORDER BY fetchdate_check DESC
LIMIT {capped_articles}
""".strip()


def _default_gdelt_bigquery_query(sql: str) -> list[dict[str, str]]:
    configured_project_id = (
        os.getenv("WARROOM_GDELT_BIGQUERY_PROJECT_ID") or os.getenv("GOOGLE_CLOUD_PROJECT")
    )
    try:
        credentials, detected_project_id = google.auth.default(scopes=[BIGQUERY_SCOPE])
    except DefaultCredentialsError as exc:
        raise RuntimeError(
            "GDELT BigQuery authentication failed: create Application Default "
            "Credentials with `gcloud auth application-default login` or set "
            "GOOGLE_APPLICATION_CREDENTIALS to a service-account JSON path. "
            "WARROOM_GDELT_BIGQUERY_PROJECT_ID only selects the BigQuery project; "
            "it is not an auth credential."
        ) from exc
    project_id = configured_project_id or detected_project_id
    if not project_id:
        raise ValueError("BigQuery project id is required for GDELT BigQuery queries")
    credentials.refresh(GoogleAuthRequest())  # type: ignore[no-untyped-call]
    response = requests.post(
        BIGQUERY_QUERY_URL.format(project_id=project_id),
        headers={
            "Authorization": f"Bearer {credentials.token}",
            "Content-Type": "application/json",
        },
        json={
            "query": sql,
            "useLegacySql": False,
            "timeoutMs": TIMEOUT_SECONDS * 1000,
            "maxResults": MAX_ARTICLES_PER_QUERY,
        },
        timeout=TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    payload = response.json()
    rows = payload.get("rows", [])
    fields = [field.get("name") for field in payload.get("schema", {}).get("fields", [])]
    normalized: list[dict[str, str]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        cols = row.get("f", [])
        if not isinstance(cols, list):
            continue
        values = {}
        for field_name, col in zip(fields, cols):
            if isinstance(field_name, str) and isinstance(col, dict):
                value = col.get("v")
                if isinstance(value, str):
                    values[field_name] = value
        if {"url", "title", "seendate"} <= set(values):
            normalized.append(
                {
                    "url": values["url"],
                    "title": values["title"],
                    "seendate": values["seendate"],
                }
            )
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


def fetch_gdelt_bigquery_family(
    query_family: str,
    *,
    bigquery_query: BigQueryQuery | None = None,
    article_cap: int = MAX_ARTICLES_PER_QUERY,
    interval_minutes: int = DEFAULT_BIGQUERY_INTERVAL_MINUTES,
    retries: int = MAX_RETRIES,
    sleep: SleepFn | None = None,
) -> list[dict[str, str]]:
    sql = build_gdelt_bigquery_sql(
        query_family,
        article_cap=article_cap,
        interval_minutes=interval_minutes,
    )
    query_fn = bigquery_query or _default_gdelt_bigquery_query
    attempt = 0
    while True:
        try:
            return query_fn(sql)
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
    bigquery_query: BigQueryQuery | None = None,
    source: str | None = None,
    interval_minutes: int = DEFAULT_BIGQUERY_INTERVAL_MINUTES,
) -> list[Evidence]:
    if len(query_families) > MAX_QUERY_FAMILIES:
        raise ValueError("GDELT query families exceed MVP maximum of 6")

    selected_source = source or os.getenv("WARROOM_GDELT_SOURCE", DEFAULT_GDELT_SOURCE)
    evidence_items: list[Evidence] = []
    for index, query_family in enumerate(query_families):
        if index > 0 and sleep is not None:
            sleep(SPACING_SECONDS)
        backend = selected_source
        bigquery_error: str | None = None
        try:
            if selected_source == "bigquery":
                articles = fetch_gdelt_bigquery_family(
                    query_family,
                    bigquery_query=bigquery_query,
                    article_cap=article_cap,
                    interval_minutes=interval_minutes,
                    sleep=sleep,
                )
            else:
                articles = fetch_gdelt_family(
                    query_family,
                    fetch_json=fetch_json,
                    sleep=sleep,
                    article_cap=article_cap,
                )
        except Exception as exc:
            if selected_source == "bigquery":
                backend = "doc_api"
                bigquery_error = _safe_bigquery_error(exc)
                articles = fetch_gdelt_family(
                    query_family,
                    fetch_json=fetch_json,
                    sleep=sleep,
                    article_cap=article_cap,
                )
            else:
                raise

        for article in articles:
            observed_at = datetime.strptime(article["seendate"], "%Y%m%dT%H%M%SZ").replace(
                tzinfo=UTC
            )
            evidence_items.append(
                Evidence(
                    evidence_id=(
                        f"gdelt:{backend}:{query_family}:{article['seendate']}:{len(evidence_items)}"
                    ),
                    provider=(
                        "GDELT BigQuery" if backend == "bigquery" else "GDELT DOC 2.0"
                    ),
                    source_family="gdelt",
                    category=EvidenceCategory.NEWS,
                    country_scope=CountryScope.GLOBAL,
                    title=article["title"],
                    summary=f"GDELT article captured for {query_family} via {backend}.",
                    observed_at=observed_at,
                    source_url=article["url"],
                    packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                    translation_status=TranslationStatus.NOT_NEEDED,
                    source_quality_score=0.0,
                    importance_score=0.0,
                    metadata={
                        "query_family": query_family,
                        "gdelt_backend": backend,
                        "gdelt_bigquery_fallback_error": bigquery_error,
                    },
                )
            )
    return evidence_items


def _safe_bigquery_error(exc: Exception) -> str:
    """Return a short auth/debug hint without propagating request secrets."""

    message = str(exc).replace("Authorization", "[redacted]")
    return message[:500] or exc.__class__.__name__
