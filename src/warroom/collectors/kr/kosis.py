"""Minimal KOSIS collector driven by the versioned spec."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import cast
from urllib.parse import urlencode

import yaml

from warroom.config.spec_paths import resolve_spec_file
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], dict[str, object]]

_SPEC_PATH = resolve_spec_file("series_catalog.yaml")


def _load_kosis_series_catalog() -> dict[str, dict[str, object]]:
    raw = yaml.safe_load(_SPEC_PATH.read_text())
    catalog: dict[str, dict[str, object]] = {}
    for item in raw["series"]:
        if item["source_family"] == "kosis":
            catalog[item["key"]] = item
    return catalog


KOSIS_SERIES_CATALOG = _load_kosis_series_catalog()


def kosis_url(series_id: str, api_key: str) -> str:
    query = urlencode(
        {
            "method": "getList",
            "apiKey": api_key,
            "tblId": series_id,
            "format": "json",
        }
    )
    return f"https://kosis.kr/openapi/Param/statisticsParameterData.do?{query}"


def _latest_row(payload: dict[str, object]) -> dict[str, str]:
    rows = payload.get("data")
    if not isinstance(rows, list) or not rows:
        raise ValueError("KOSIS payload missing data rows")
    latest = rows[0]
    if not isinstance(latest, dict):
        raise ValueError("KOSIS row item must be a mapping")
    value = latest.get("DT")
    period = latest.get("PRD_DE")
    if not isinstance(value, str) or not isinstance(period, str):
        raise ValueError("KOSIS row must contain string DT and PRD_DE")
    return {"value": value, "period": period}


def _parse_period(value: str) -> datetime:
    if len(value) == 7 and "." in value:
        return datetime.strptime(value, "%Y.%m").replace(tzinfo=UTC)
    if len(value) == 10 and "-" in value:
        return datetime.strptime(value, "%Y-%m-%d").replace(tzinfo=UTC)
    return datetime.strptime(value, "%Y").replace(tzinfo=UTC)


def fetch_kosis_series(
    series_key: str,
    *,
    api_key: str,
    fetch_json: FetchJson,
) -> Evidence:
    spec_item = KOSIS_SERIES_CATALOG[series_key]
    provider_series_id = str(spec_item["provider_series_id"])
    packet_targets = cast(list[str], spec_item["packet_targets"])
    row = _latest_row(fetch_json(kosis_url(provider_series_id, api_key)))
    observed_at = _parse_period(row["period"])

    metadata = {
        "provider_series_id": provider_series_id,
        "frequency": spec_item["frequency"],
        "observed_value": row["value"],
    }
    if "availability" in spec_item:
        metadata["availability"] = spec_item["availability"]
    if "note" in spec_item:
        metadata["note"] = spec_item["note"]

    return Evidence(
        evidence_id=f"kosis:{series_key}:{row['period']}",
        semantic_key=series_key,
        provider="KOSIS",
        source_family="kosis",
        category=EvidenceCategory(str(spec_item["category"])),
        country_scope=CountryScope(str(spec_item["country_scope"])),
        language="ko",
        source_language="ko",
        title=str(spec_item["label"]),
        summary=f"Latest value {row['value']} observed at {row['period']}.",
        observed_at=observed_at,
        source_url=f"https://kosis.kr/statHtml/statHtml.do?orgId=101&tblId={provider_series_id}",
        packet_targets=[PacketBucket(target) for target in packet_targets],
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata=metadata,
    )
