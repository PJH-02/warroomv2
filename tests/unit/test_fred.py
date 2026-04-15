from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from warroom.collectors.us.fred import FRED_SERIES_CATALOG, fetch_fred_series
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket


def test_fred_catalog_contains_required_us_keys() -> None:
    required_keys = {
        "us.cpi_headline",
        "us.unemployment_rate",
        "us.ust_2y_yield",
        "us.broad_dollar_index",
        "us.sp500_index",
        "us.vix",
    }

    assert required_keys.issubset(FRED_SERIES_CATALOG)


def test_fetch_fred_series_builds_evidence_from_mocked_response() -> None:
    def fake_fetch(url: str) -> dict[str, object]:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        assert params["series_id"] == ["CPIAUCSL"]
        return {
            "observations": [
                {
                    "date": "2026-04-01",
                    "value": "319.799",
                }
            ]
        }

    evidence = fetch_fred_series(
        "us.cpi_headline",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.semantic_key == "us.cpi_headline"
    assert evidence.category is EvidenceCategory.MACRO_SERIES
    assert evidence.country_scope is CountryScope.US
    assert evidence.packet_targets == [PacketBucket.US]
    assert evidence.metadata["observed_value"] == "319.799"


def test_fetch_fred_series_preserves_spillover_packet_targets_for_rates() -> None:
    def fake_fetch(_url: str) -> dict[str, object]:
        return {
            "observations": [
                {
                    "date": "2026-04-09",
                    "value": "4.12",
                }
            ]
        }

    evidence = fetch_fred_series(
        "us.ust_2y_yield",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.packet_targets == [
        PacketBucket.US,
        PacketBucket.GLOBAL_SPILLOVER,
    ]
