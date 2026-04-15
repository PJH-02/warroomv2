from __future__ import annotations

from urllib.parse import parse_qs, urlparse

from warroom.collectors.kr.kosis import KOSIS_SERIES_CATALOG, fetch_kosis_series
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket


def test_kosis_catalog_contains_required_korea_keys() -> None:
    required_keys = {
        "kr.cpi_core",
        "kr.exports_total",
        "kr.exports_semiconductors",
        "kr.trade_balance",
        "kr.unemployment_rate",
    }

    assert required_keys.issubset(KOSIS_SERIES_CATALOG)


def test_fetch_kosis_series_builds_evidence_from_mocked_response() -> None:
    def fake_fetch(url: str) -> dict[str, object]:
        parsed = urlparse(url)
        params = parse_qs(parsed.query)
        assert params["tblId"] == ["KOSIS_EXPORTS_TOTAL_TO_VERIFY"]
        return {
            "data": [
                {
                    "PRD_DE": "2026.04",
                    "DT": "58213",
                }
            ]
        }

    evidence = fetch_kosis_series(
        "kr.exports_total",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.semantic_key == "kr.exports_total"
    assert evidence.category is EvidenceCategory.MACRO_SERIES
    assert evidence.country_scope is CountryScope.KR
    assert evidence.packet_targets == [
        PacketBucket.KR,
        PacketBucket.GLOBAL_SPILLOVER,
    ]
    assert evidence.metadata["observed_value"] == "58213"


def test_fetch_kosis_series_keeps_conditional_availability_metadata() -> None:
    def fake_fetch(_url: str) -> dict[str, object]:
        return {
            "data": [
                {
                    "PRD_DE": "2026.04",
                    "DT": "2.4",
                }
            ]
        }

    evidence = fetch_kosis_series(
        "kr.cpi_core",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.packet_targets == [PacketBucket.KR]
    assert evidence.metadata["availability"] == "conditional"
    assert "official source exists" in str(evidence.metadata["note"])
