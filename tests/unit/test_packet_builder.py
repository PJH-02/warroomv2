from __future__ import annotations

from datetime import UTC, datetime

import pytest

from warroom.evidence.packet_builder import build_packets, evaluate_packet_sufficiency
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence


def make_evidence(
    evidence_id: str,
    *,
    semantic_key: str,
    category: EvidenceCategory,
    packet_targets: list[PacketBucket],
    country_scope: CountryScope,
    spillover_channels: list[SpilloverChannel] | None = None,
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=semantic_key,
        provider="fixture",
        source_family="fixture",
        category=category,
        country_scope=country_scope,
        title=f"{semantic_key} title",
        summary=f"{semantic_key} summary",
        observed_at=datetime(2026, 4, 9, tzinfo=UTC),
        source_url=f"https://example.com/{evidence_id}",
        packet_targets=packet_targets,
        spillover_channels=spillover_channels or [],
        source_quality_score=0.5,
        importance_score=0.5,
    )


def test_build_packets_groups_evidence_refs_by_bucket() -> None:
    evidence_items = [
        make_evidence(
            "ev-us-1",
            semantic_key="us.cpi_headline",
            category=EvidenceCategory.MACRO_SERIES,
            packet_targets=[PacketBucket.US],
            country_scope=CountryScope.US,
        ),
        make_evidence(
            "ev-global-1",
            semantic_key="us.ust_2y_yield",
            category=EvidenceCategory.MACRO_SERIES,
            packet_targets=[PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER],
            country_scope=CountryScope.US,
            spillover_channels=[SpilloverChannel.RATES],
        ),
    ]

    packets, _ = build_packets(
        "session-1",
        "snapshot-1",
        evidence_items,
        generated_at=datetime(2026, 4, 9, tzinfo=UTC),
        fail_on_insufficient=False,
    )

    packet_map = {packet.bucket: packet for packet in packets}
    assert packet_map[PacketBucket.US].evidence_ids == ["ev-us-1", "ev-global-1"]
    assert packet_map[PacketBucket.GLOBAL_SPILLOVER].evidence_ids == ["ev-global-1"]


def test_packet_sufficiency_fails_fast_on_missing_requirements() -> None:
    insufficient_items = [
        make_evidence(
            "ev-us-1",
            semantic_key="us.cpi_headline",
            category=EvidenceCategory.MACRO_SERIES,
            packet_targets=[PacketBucket.US],
            country_scope=CountryScope.US,
        )
    ]

    with pytest.raises(ValueError, match="Packet sufficiency failed"):
        build_packets("session-1", "snapshot-1", insufficient_items)

    sufficiency = evaluate_packet_sufficiency(insufficient_items)
    assert sufficiency[PacketBucket.US].is_sufficient is False


def test_packet_sufficiency_passes_when_minimum_coverage_is_present() -> None:
    us_macro_keys = [
        "us.cpi_headline",
        "us.cpi_core",
        "us.pce_headline",
        "us.pce_core",
        "us.unemployment_rate",
        "us.nonfarm_payrolls",
        "us.initial_jobless_claims",
        "us.real_gdp",
    ]
    us_market_keys = ["us.sp500_index", "us.vix", "us.real_10y_yield", "us.ust_10y_yield"]
    kr_macro_keys = [
        "kr.cpi_headline",
        "kr.policy_rate",
        "kr.exports_total",
        "kr.exports_semiconductors",
        "kr.imports_total",
        "kr.trade_balance",
        "kr.industrial_production",
        "kr.usdkrw_spot",
    ]
    kr_market_keys = ["kr.kospi_index", "kr.kosdaq_index", "kr.govt_3y_yield", "kr.govt_10y_yield"]
    global_items = [
        ("us.ust_2y_yield", [SpilloverChannel.RATES]),
        ("us.broad_dollar_index", [SpilloverChannel.USD]),
        ("kr.exports_total", [SpilloverChannel.EXPORTS]),
        ("kr.exports_semiconductors", [SpilloverChannel.SEMICONDUCTORS]),
        ("us.vix", [SpilloverChannel.RISK_SENTIMENT]),
    ]

    evidence_items = [
        *[
            make_evidence(
                f"ev-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.US],
                country_scope=CountryScope.US,
            )
            for index, key in enumerate(us_macro_keys, start=1)
        ],
        *[
            make_evidence(
                f"ev-us-market-{index}",
                semantic_key=key,
                category=EvidenceCategory.MARKET_PROXY,
                packet_targets=[PacketBucket.US],
                country_scope=CountryScope.US,
            )
            for index, key in enumerate(us_market_keys, start=1)
        ],
        *[
            make_evidence(
                f"ev-kr-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.KR],
                country_scope=CountryScope.KR,
            )
            for index, key in enumerate(kr_macro_keys, start=1)
        ],
        *[
            make_evidence(
                f"ev-kr-market-{index}",
                semantic_key=key,
                category=EvidenceCategory.MARKET_PROXY,
                packet_targets=[PacketBucket.KR],
                country_scope=CountryScope.KR,
            )
            for index, key in enumerate(kr_market_keys, start=1)
        ],
        *[
            make_evidence(
                f"ev-global-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                country_scope=CountryScope.GLOBAL,
                spillover_channels=channels,
            )
            for index, (key, channels) in enumerate(global_items, start=1)
        ],
    ]

    _, sufficiency = build_packets(
        "session-1",
        "snapshot-1",
        evidence_items,
        generated_at=datetime(2026, 4, 9, tzinfo=UTC),
    )

    assert sufficiency[PacketBucket.US].is_sufficient is True
    assert sufficiency[PacketBucket.KR].is_sufficient is True
    assert sufficiency[PacketBucket.GLOBAL_SPILLOVER].is_sufficient is True
