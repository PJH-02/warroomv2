from __future__ import annotations

from urllib.parse import unquote, urlparse

from warroom.collectors.kr.ecos import ECOS_SERIES_CATALOG, fetch_ecos_series
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket


def test_ecos_catalog_contains_required_korea_keys() -> None:
    required_keys = {
        "kr.cpi_headline",
        "kr.policy_rate",
        "kr.usdkrw_spot",
        "kr.govt_3y_yield",
        "kr.kospi_index",
    }

    assert required_keys.issubset(ECOS_SERIES_CATALOG)


def test_fetch_ecos_series_builds_evidence_from_mocked_response() -> None:
    def fake_fetch(url: str) -> dict[str, object]:
        parsed = urlparse(url)
        assert "901Y009%2F0" in parsed.path
        return {
            "StatisticSearch": {
                "row": [
                    {
                        "TIME": "202604",
                        "DATA_VALUE": "3.1",
                    }
                ]
            }
        }

    evidence = fetch_ecos_series(
        "kr.cpi_headline",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.semantic_key == "kr.cpi_headline"
    assert evidence.category is EvidenceCategory.MACRO_SERIES
    assert evidence.country_scope is CountryScope.KR
    assert evidence.packet_targets == [PacketBucket.KR]
    assert evidence.metadata["observed_value"] == "3.1"


def test_fetch_ecos_series_preserves_spillover_targets_for_policy_rate() -> None:
    def fake_fetch(url: str) -> dict[str, object]:
        assert unquote(url).endswith("/722Y001/0101000")
        return {
            "StatisticSearch": {
                "row": [
                    {
                        "TIME": "20260409",
                        "DATA_VALUE": "3.50",
                    }
                ]
            }
        }

    evidence = fetch_ecos_series(
        "kr.policy_rate",
        api_key="demo-key",
        fetch_json=fake_fetch,
    )

    assert evidence.packet_targets == [
        PacketBucket.KR,
        PacketBucket.GLOBAL_SPILLOVER,
    ]
