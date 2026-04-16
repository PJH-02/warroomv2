"""Minimal ECOS collector driven by the versioned spec."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast
from urllib.parse import quote

import yaml

from warroom.config.spec_paths import resolve_spec_file
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], dict[str, object]]

_SPEC_PATH = resolve_spec_file("series_catalog.yaml")


def _load_ecos_series_catalog() -> dict[str, dict[str, object]]:
    raw = yaml.safe_load(_SPEC_PATH.read_text())
    catalog: dict[str, dict[str, object]] = {}
    for item in raw["series"]:
        if item["source_family"] == "ecos":
            catalog[item["key"]] = item
    return catalog


ECOS_SERIES_CATALOG = _load_ecos_series_catalog()


def ecos_url(series_id: str, api_key: str) -> str:
    encoded_series_id = quote(series_id, safe="")
    return (
        "https://ecos.bok.or.kr/api/StatisticSearch/"
        f"{api_key}/json/en/1/1/{encoded_series_id}"
    )


def _latest_row(payload: dict[str, object]) -> dict[str, str]:
    search = payload.get("StatisticSearch")
    if not isinstance(search, dict):
        raise ValueError("ECOS payload missing StatisticSearch")
    rows = search.get("row")
    if not isinstance(rows, list) or not rows:
        raise ValueError("ECOS payload missing row items")
    latest = rows[0]
    if not isinstance(latest, dict):
        raise ValueError("ECOS row item must be a mapping")
    value = latest.get("DATA_VALUE")
    time = latest.get("TIME")
    if not isinstance(value, str) or not isinstance(time, str):
        raise ValueError("ECOS row must contain string TIME and DATA_VALUE")
    return {"value": value, "time": time}


def _parse_time(value: str) -> datetime:
    if len(value) == 8:
        return datetime.strptime(value, "%Y%m%d").replace(tzinfo=UTC)
    if len(value) == 6:
        return datetime.strptime(value, "%Y%m").replace(tzinfo=UTC)
    return datetime.strptime(value, "%Y").replace(tzinfo=UTC)


def fetch_ecos_series(
    series_key: str,
    *,
    api_key: str,
    fetch_json: FetchJson,
) -> Evidence:
    spec_item = ECOS_SERIES_CATALOG[series_key]
    provider_series_id = str(spec_item["provider_series_id"])
    packet_targets = cast(list[str], spec_item["packet_targets"])
    row = _latest_row(fetch_json(ecos_url(provider_series_id, api_key)))
    observed_at = _parse_time(row["time"])

    return Evidence(
        evidence_id=f"ecos:{series_key}:{row['time']}",
        semantic_key=series_key,
        provider="BOK ECOS",
        source_family="ecos",
        category=EvidenceCategory(str(spec_item["category"])),
        country_scope=CountryScope(str(spec_item["country_scope"])),
        language="ko",
        source_language="ko",
        title=str(spec_item["label"]),
        summary=f"Latest value {row['value']} observed at {row['time']}.",
        observed_at=observed_at,
        source_url=f"https://ecos.bok.or.kr/#{provider_series_id}",
        packet_targets=[PacketBucket(target) for target in packet_targets],
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata={
            "provider_series_id": provider_series_id,
            "frequency": spec_item["frequency"],
            "observed_value": row["value"],
        },
    )
