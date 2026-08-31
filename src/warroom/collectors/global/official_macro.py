"""Free official macro source collectors for IMF, OECD, and BIS."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], object]
Clock = Callable[[], datetime]

_COUNTRIES = {
    "USA": CountryScope.US,
    "KOR": CountryScope.KR,
    "CHN": CountryScope.CN,
    "JPN": CountryScope.JP,
    "DEU": CountryScope.EU,
}

_IMF_INDICATORS = {
    "NGDP_RPCH": "Real GDP growth",
    "PCPIPCH": "Consumer price inflation",
    "BCA_NGDPD": "Current account balance (% GDP)",
}

_OECD_INDICATORS = {
    "CLI": "Composite leading indicator",
    "CPI": "Consumer price index",
}

_BIS_INDICATORS = {
    "credit_to_private_non_financial_sector": "Credit to private non-financial sector",
    "policy_rates": "Central bank policy rates",
}


def collect_imf_datamapper(*, fetch_json: FetchJson, clock: Clock) -> list[Evidence]:
    """Collect selected IMF DataMapper indicators."""

    items: list[Evidence] = []
    for indicator, title in _IMF_INDICATORS.items():
        url = f"https://www.imf.org/external/datamapper/api/v1/{indicator}"
        payload = fetch_json(url)
        values = _extract_datamapper_values(payload, indicator)
        for country, scope in _COUNTRIES.items():
            latest = _latest_value(values.get(country, {}))
            if latest is None:
                continue
            year, value = latest
            items.append(
                _macro_evidence(
                    evidence_id=f"imf:{indicator.lower()}:{country}:{year}",
                    provider="IMF DataMapper",
                    source_family="imf",
                    title=f"{country} {title}",
                    summary=f"Latest {title} value {value} for {country} in {year}.",
                    scope=scope,
                    observed_at=clock(),
                    url=url,
                    metadata={"indicator": indicator, "country": country, "period": year},
                )
            )
    return items


def collect_oecd_sdmx(*, fetch_json: FetchJson, clock: Clock) -> list[Evidence]:
    """Collect selected OECD API indicators from a compact mocked/JSON-compatible shape."""

    items: list[Evidence] = []
    for indicator, title in _OECD_INDICATORS.items():
        url = f"https://sdmx.oecd.org/public/rest/v1/data/OECD.SDD.STES,DSD_STES@DF_FINMARK/{indicator}"
        payload = fetch_json(url)
        values = _extract_country_values(payload)
        for country, scope in _COUNTRIES.items():
            latest = _latest_value(values.get(country, {}))
            if latest is None:
                continue
            period, value = latest
            items.append(
                _macro_evidence(
                    evidence_id=f"oecd:{indicator.lower()}:{country}:{period}",
                    provider="OECD Data API",
                    source_family="oecd",
                    title=f"{country} {title}",
                    summary=f"Latest {title} value {value} for {country} in {period}.",
                    scope=scope,
                    observed_at=clock(),
                    url=url,
                    metadata={"indicator": indicator, "country": country, "period": period},
                )
            )
    return items


def collect_bis_sdmx(*, fetch_json: FetchJson, clock: Clock) -> list[Evidence]:
    """Collect selected BIS statistics from a compact mocked/JSON-compatible shape."""

    items: list[Evidence] = []
    for indicator, title in _BIS_INDICATORS.items():
        url = f"https://stats.bis.org/api/v2/data/{indicator}"
        payload = fetch_json(url)
        values = _extract_country_values(payload)
        for country, scope in _COUNTRIES.items():
            latest = _latest_value(values.get(country, {}))
            if latest is None:
                continue
            period, value = latest
            items.append(
                _macro_evidence(
                    evidence_id=f"bis:{indicator}:{country}:{period}",
                    provider="BIS Statistics",
                    source_family="bis",
                    title=f"{country} {title}",
                    summary=f"Latest {title} value {value} for {country} in {period}.",
                    scope=scope,
                    observed_at=clock(),
                    url=url,
                    metadata={"indicator": indicator, "country": country, "period": period},
                )
            )
    return items


def _extract_datamapper_values(payload: object, indicator: str) -> dict[str, dict[str, float]]:
    if not isinstance(payload, dict):
        return {}
    values = payload.get("values")
    if isinstance(values, dict):
        nested = values.get(indicator, values)
        if isinstance(nested, dict):
            return _extract_country_values(nested)
    return _extract_country_values(payload)


def _extract_country_values(payload: object) -> dict[str, dict[str, float]]:
    if not isinstance(payload, dict):
        return {}
    result: dict[str, dict[str, float]] = {}
    for country, series in payload.items():
        if country not in _COUNTRIES or not isinstance(series, dict):
            continue
        points: dict[str, float] = {}
        for period, value in series.items():
            if isinstance(value, int | float):
                points[str(period)] = float(value)
        result[country] = points
    return result


def _latest_value(points: dict[str, float]) -> tuple[str, float] | None:
    if not points:
        return None
    period = sorted(points)[-1]
    return period, points[period]


def _macro_evidence(
    *,
    evidence_id: str,
    provider: str,
    source_family: str,
    title: str,
    summary: str,
    scope: CountryScope,
    observed_at: datetime,
    url: str,
    metadata: dict[str, Any],
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=evidence_id,
        provider=provider,
        source_family=source_family,
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=scope,
        title=title,
        summary=summary,
        observed_at=observed_at.astimezone(UTC),
        source_url=url,
        packet_targets=_packet_targets(scope),
        spillover_channels=[SpilloverChannel.RATES, SpilloverChannel.LIQUIDITY],
        source_quality_score=0.9,
        importance_score=0.75,
        metadata=metadata,
    )


def _packet_targets(scope: CountryScope) -> list[PacketBucket]:
    mapping = {
        CountryScope.US: PacketBucket.US,
        CountryScope.KR: PacketBucket.KR,
        CountryScope.EU: PacketBucket.EU,
        CountryScope.JP: PacketBucket.JP,
        CountryScope.CN: PacketBucket.CN,
    }
    target = mapping.get(scope)
    if target is None:
        return [PacketBucket.GLOBAL_SPILLOVER]
    return [target, PacketBucket.GLOBAL_SPILLOVER]
