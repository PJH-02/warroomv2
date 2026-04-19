"""World Bank Open Data collector — free, no API key."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], object]

WORLDBANK_INDICATORS: list[dict[str, str | list[str]]] = [
    {
        "key": "jp.gdp_growth",
        "label": "Japan GDP growth (annual %)",
        "indicator": "NY.GDP.MKTP.KD.ZG",
        "country_code": "JP",
        "country_scope": "jp",
        "packet_targets": ["JP_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "cn.gdp_growth",
        "label": "China GDP growth (annual %)",
        "indicator": "NY.GDP.MKTP.KD.ZG",
        "country_code": "CN",
        "country_scope": "cn",
        "packet_targets": ["CN_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "jp.trade_pct_gdp",
        "label": "Japan trade (% of GDP)",
        "indicator": "NE.TRD.GNFS.ZS",
        "country_code": "JP",
        "country_scope": "jp",
        "packet_targets": ["JP_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "cn.trade_pct_gdp",
        "label": "China trade (% of GDP)",
        "indicator": "NE.TRD.GNFS.ZS",
        "country_code": "CN",
        "country_scope": "cn",
        "packet_targets": ["CN_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "cn.cpi_inflation",
        "label": "China CPI inflation (annual %)",
        "indicator": "FP.CPI.TOTL.ZG",
        "country_code": "CN",
        "country_scope": "cn",
        "packet_targets": ["CN_PACKET"],
    },
    {
        "key": "jp.cpi_inflation",
        "label": "Japan CPI inflation (annual %)",
        "indicator": "FP.CPI.TOTL.ZG",
        "country_code": "JP",
        "country_scope": "jp",
        "packet_targets": ["JP_PACKET"],
    },
]


def worldbank_url(indicator: str, country_code: str) -> str:
    return (
        f"https://api.worldbank.org/v2/country/{country_code}"
        f"/indicator/{indicator}?format=json&per_page=1&mrv=1"
    )


def _parse_worldbank_response(payload: object) -> dict[str, str]:
    """Parse the World Bank API v2 JSON response."""
    if isinstance(payload, list) and len(payload) >= 2:
        records = payload[1]
        if isinstance(records, list) and records:
            record = records[0]
            value = record.get("value")
            date = record.get("date", "")
            return {"value": str(value) if value is not None else "N/A", "date": str(date)}
    raise ValueError("World Bank response has no data records")


def fetch_worldbank_indicator(
    spec: dict[str, str | list[str]],
    *,
    fetch_json: FetchJson,
) -> Evidence:
    indicator = str(spec["indicator"])
    country_code = str(spec["country_code"])
    key = str(spec["key"])
    label = str(spec["label"])
    country_scope_str = str(spec["country_scope"])
    packet_targets = spec["packet_targets"]

    url = worldbank_url(indicator, country_code)
    payload = fetch_json(url)
    parsed = _parse_worldbank_response(payload)
    date_str = parsed["date"]

    observed_at = (
        datetime.strptime(date_str, "%Y").replace(tzinfo=UTC)
        if len(date_str) == 4
        else datetime.now(UTC)
    )

    return Evidence(
        evidence_id=f"worldbank:{key}:{date_str}",
        semantic_key=key,
        provider="World Bank",
        source_family="worldbank",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=CountryScope(country_scope_str),
        title=label,
        summary=f"{label}: {parsed['value']} ({date_str}).",
        observed_at=observed_at,
        source_url=f"https://data.worldbank.org/indicator/{indicator}?locations={country_code}",
        packet_targets=[PacketBucket(t) for t in packet_targets],
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata={
            "indicator": indicator,
            "country_code": country_code,
            "observed_value": parsed["value"],
        },
    )


def collect_worldbank(*, fetch_json: FetchJson) -> list[Evidence]:
    results: list[Evidence] = []
    for spec in WORLDBANK_INDICATORS:
        try:
            results.append(fetch_worldbank_indicator(spec, fetch_json=fetch_json))
        except Exception:  # noqa: BLE001
            pass
    return results
