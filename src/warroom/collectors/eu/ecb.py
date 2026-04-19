"""ECB Statistical Data Warehouse collector — free, no API key."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], dict[str, object]]

ECB_SERIES: list[dict[str, str | list[str]]] = [
    {
        "key": "eu.ecb_deposit_rate",
        "label": "ECB deposit facility rate",
        "sdmx_key": "FM/M.U2.EUR.4F.KR.DFR.LEV",
        "packet_targets": ["EU_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "eu.hicp_headline",
        "label": "Eurozone HICP headline",
        "sdmx_key": "ICP/M.U2.N.000000.4.ANR",
        "packet_targets": ["EU_PACKET", "GLOBAL_SPILLOVER_PACKET"],
    },
    {
        "key": "eu.unemployment_rate",
        "label": "Eurozone unemployment rate",
        "sdmx_key": "STS/M.I8.S.UNEH.RTT000.4.000",
        "packet_targets": ["EU_PACKET"],
    },
]


def ecb_url(sdmx_key: str) -> str:
    return (
        f"https://data-api.ecb.europa.eu/service/data/{sdmx_key}"
        "?lastNObservations=1&format=jsondata"
    )


def _parse_ecb_jsondata(payload: dict[str, object]) -> dict[str, str]:
    """Extract the latest observation value and date from ECB JSONdata format."""
    try:
        data_sets = payload.get("dataSets", [])
        if not isinstance(data_sets, list) or not data_sets:
            raise ValueError("ECB payload has no dataSets")
        series_map = data_sets[0].get("series", {})
        if not isinstance(series_map, dict) or not series_map:
            raise ValueError("ECB payload has no series")
        first_series = next(iter(series_map.values()))
        if not isinstance(first_series, dict):
            raise ValueError("ECB series entry was not an object")
        obs = first_series.get("observations", {})
        if not isinstance(obs, dict) or not obs:
            raise ValueError("ECB series has no observations")
        last_key = max(obs.keys(), key=int)
        value = str(obs[last_key][0])
        structure = payload.get("structure", {})
        if not isinstance(structure, dict):
            raise ValueError("ECB payload structure was not an object")
        dimensions = structure.get("dimensions", {})
        if not isinstance(dimensions, dict):
            raise ValueError("ECB payload dimensions were not an object")
        observations = dimensions.get("observation", [])
        if not isinstance(observations, list):
            raise ValueError("ECB observation dimensions were not a list")
        time_dim = [d for d in observations if isinstance(d, dict) and d.get("id") == "TIME_PERIOD"]
        if time_dim and isinstance(time_dim[0].get("values"), list):
            period = time_dim[0]["values"][int(last_key)]["id"]
        else:
            period = datetime.now(UTC).strftime("%Y-%m")
        return {"value": value, "period": period}
    except (KeyError, IndexError, TypeError, StopIteration) as exc:
        raise ValueError(f"Failed to parse ECB response: {exc}") from exc


def fetch_ecb_series(
    series_spec: dict[str, str | list[str]],
    *,
    fetch_json: FetchJson,
) -> Evidence:
    sdmx_key = str(series_spec["sdmx_key"])
    key = str(series_spec["key"])
    label = str(series_spec["label"])
    packet_targets = series_spec["packet_targets"]

    url = ecb_url(sdmx_key)
    payload = fetch_json(url)
    parsed = _parse_ecb_jsondata(payload)
    period = parsed["period"]

    if "-" in period and len(period) == 7:
        observed_at = datetime.strptime(period, "%Y-%m").replace(tzinfo=UTC)
    elif "-" in period and len(period) == 10:
        observed_at = datetime.fromisoformat(period).replace(tzinfo=UTC)
    else:
        observed_at = datetime.now(UTC)

    return Evidence(
        evidence_id=f"ecb:{key}:{period}",
        semantic_key=key,
        provider="ECB",
        source_family="ecb",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=CountryScope.EU,
        title=label,
        summary=f"Latest value {parsed['value']} for period {period}.",
        observed_at=observed_at,
        source_url=f"https://data.ecb.europa.eu/data/{sdmx_key}",
        packet_targets=[PacketBucket(t) for t in packet_targets],
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata={"sdmx_key": sdmx_key, "observed_value": parsed["value"]},
    )


def collect_ecb(*, fetch_json: FetchJson) -> list[Evidence]:
    results: list[Evidence] = []
    for spec in ECB_SERIES:
        try:
            results.append(fetch_ecb_series(spec, fetch_json=fetch_json))
        except Exception:  # noqa: BLE001
            pass
    return results
