"""Minimal FRED collector driven by the versioned spec."""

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


def _load_fred_series_catalog() -> dict[str, dict[str, object]]:
    raw = yaml.safe_load(_SPEC_PATH.read_text())
    catalog: dict[str, dict[str, object]] = {}
    for item in raw["series"]:
        if item["source_family"] == "fred":
            catalog[item["key"]] = item
    return catalog


FRED_SERIES_CATALOG = _load_fred_series_catalog()


def fred_observations_url(series_id: str, api_key: str) -> str:
    query = urlencode(
        {
            "series_id": series_id,
            "api_key": api_key,
            "file_type": "json",
            "sort_order": "desc",
            "limit": 5,
        }
    )
    return f"https://api.stlouisfed.org/fred/series/observations?{query}"


def _latest_observation(payload: dict[str, object]) -> dict[str, str]:
    observations = payload.get("observations")
    if not isinstance(observations, list) or not observations:
        raise ValueError("FRED payload did not include observations")
    latest = observations[0]
    if not isinstance(latest, dict):
        raise ValueError("FRED observation item must be a mapping")
    value = latest.get("value")
    date = latest.get("date")
    if not isinstance(value, str) or not isinstance(date, str):
        raise ValueError("FRED observation must contain string date/value")
    return {"value": value, "date": date}


def _trend_summary(payload: dict[str, object]) -> tuple[str | None, dict[str, object]]:
    observations = payload.get("observations")
    if not isinstance(observations, list) or len(observations) < 2:
        return None, {}
    latest = observations[0]
    prior = observations[-1]
    if not isinstance(latest, dict) or not isinstance(prior, dict):
        return None, {}
    latest_value = _to_float(latest.get("value"))
    prior_value = _to_float(prior.get("value"))
    latest_date = latest.get("date")
    prior_date = prior.get("date")
    if latest_value is None or prior_value is None or not latest_date or not prior_date:
        return None, {}
    change = latest_value - prior_value
    change_pct = (change / prior_value * 100) if prior_value else None
    trend = (
        f" Change over sampled window since {prior_date}: {change:+.3f}"
        + (f" ({change_pct:+.2f}%)." if change_pct is not None else ".")
    )
    return trend, {
        "sample_start_date": prior_date,
        "sample_start_value": prior_value,
        "sample_change": round(change, 6),
        "sample_change_pct": round(change_pct, 4) if change_pct is not None else None,
    }


def _to_float(value: object) -> float | None:
    try:
        return float(str(value))
    except (TypeError, ValueError):
        return None


def fetch_fred_series(
    series_key: str,
    *,
    api_key: str,
    fetch_json: FetchJson,
) -> Evidence:
    spec_item = FRED_SERIES_CATALOG[series_key]
    provider_series_id = str(spec_item["provider_series_id"])
    packet_targets = cast(list[str], spec_item["packet_targets"])
    observations_url = fred_observations_url(provider_series_id, api_key)
    payload = fetch_json(observations_url)
    observation = _latest_observation(payload)
    trend_text, trend_metadata = _trend_summary(payload)
    observed_at = datetime.fromisoformat(observation["date"]).replace(tzinfo=UTC)

    return Evidence(
        evidence_id=f"fred:{series_key}:{observation['date']}",
        semantic_key=series_key,
        provider="FRED",
        source_family="fred",
        category=EvidenceCategory(str(spec_item["category"])),
        country_scope=CountryScope(str(spec_item["country_scope"])),
        title=str(spec_item["label"]),
        summary=(
            f"Latest value {observation['value']} observed on {observation['date']}."
            + (trend_text or "")
        ),
        observed_at=observed_at,
        source_url=f"https://fred.stlouisfed.org/series/{provider_series_id}",
        packet_targets=[PacketBucket(target) for target in packet_targets],
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata={
            "provider_series_id": provider_series_id,
            "frequency": spec_item["frequency"],
            "observed_value": observation["value"],
            **trend_metadata,
        },
    )
