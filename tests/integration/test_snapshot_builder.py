from __future__ import annotations

from datetime import UTC, datetime

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence
from warroom.services.snapshot_builder import build_snapshot


def make_evidence(
    evidence_id: str,
    *,
    semantic_key: str,
    category: EvidenceCategory,
    packet_targets: list[PacketBucket],
    country_scope: CountryScope,
    language: str = "en",
    source_language: str | None = None,
    title: str | None = None,
    summary: str | None = None,
    spillover_channels: list[SpilloverChannel] | None = None,
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=semantic_key,
        provider="fixture",
        source_family="fixture",
        category=category,
        country_scope=country_scope,
        language=language,
        source_language=source_language,
        title=title or semantic_key,
        summary=summary or f"{semantic_key} summary",
        observed_at=datetime(2026, 4, 9, tzinfo=UTC),
        source_url=f"https://example.com/{evidence_id}",
        packet_targets=packet_targets,
        spillover_channels=spillover_channels or [],
        source_quality_score=0.0,
        importance_score=0.0,
    )


def test_snapshot_builder_runs_end_to_end_with_mocked_steps() -> None:
    evidence_items = [
        *[
            make_evidence(
                f"us-macro-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.US],
                country_scope=CountryScope.US,
            )
            for index, key in enumerate(
                [
                    "us.cpi_headline",
                    "us.cpi_core",
                    "us.pce_headline",
                    "us.pce_core",
                    "us.unemployment_rate",
                    "us.nonfarm_payrolls",
                    "us.initial_jobless_claims",
                    "us.real_gdp",
                ],
                start=1,
            )
        ],
        *[
            make_evidence(
                f"us-market-{index}",
                semantic_key=key,
                category=EvidenceCategory.MARKET_PROXY,
                packet_targets=[PacketBucket.US],
                country_scope=CountryScope.US,
            )
            for index, key in enumerate(
                ["us.sp500_index", "us.vix", "us.real_10y_yield", "us.ust_10y_yield"],
                start=1,
            )
        ],
        *[
            make_evidence(
                f"kr-macro-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.KR],
                country_scope=CountryScope.KR,
                language="ko",
                source_language="ko",
                title=f"{key} title ko",
            )
            for index, key in enumerate(
                [
                    "kr.cpi_headline",
                    "kr.policy_rate",
                    "kr.exports_total",
                    "kr.exports_semiconductors",
                    "kr.imports_total",
                    "kr.trade_balance",
                    "kr.industrial_production",
                    "kr.usdkrw_spot",
                ],
                start=1,
            )
        ],
        *[
            make_evidence(
                f"kr-market-{index}",
                semantic_key=key,
                category=EvidenceCategory.MARKET_PROXY,
                packet_targets=[PacketBucket.KR],
                country_scope=CountryScope.KR,
            )
            for index, key in enumerate(
                ["kr.kospi_index", "kr.kosdaq_index", "kr.govt_3y_yield", "kr.govt_10y_yield"],
                start=1,
            )
        ],
        *[
            make_evidence(
                f"global-{index}",
                semantic_key=key,
                category=EvidenceCategory.MACRO_SERIES,
                packet_targets=[PacketBucket.GLOBAL_SPILLOVER],
                country_scope=CountryScope.GLOBAL,
                spillover_channels=channels,
            )
                for index, (key, channels) in enumerate(
                    [
                        ("us.policy_rate_effective", [SpilloverChannel.RATES]),
                        ("us.ust_2y_yield", [SpilloverChannel.RATES]),
                        ("us.broad_dollar_index", [SpilloverChannel.USD]),
                        ("us.real_consumption", [SpilloverChannel.EXPORTS]),
                        ("us.industrial_production", [SpilloverChannel.SEMICONDUCTORS]),
                        ("us.real_10y_yield", [SpilloverChannel.RISK_SENTIMENT]),
                    ],
                    start=1,
                )
            ],
        make_evidence(
            "kr-failed-translation",
            semantic_key="kr.failed_translation_item",
            category=EvidenceCategory.NEWS,
            packet_targets=[PacketBucket.KR],
            country_scope=CountryScope.KR,
            language="ko",
            source_language="ko",
            title="실패 기사",
            summary="번역 실패",
        ),
    ]

    def primary_translator(text: str, language: str) -> str:
        if "실패" in text:
            raise RuntimeError("translation failure")
        return f"EN::{language}::{text}"

    snapshot = build_snapshot(
        "session-1",
        evidence_items,
        built_at=datetime(2026, 4, 9, tzinfo=UTC),
        primary_translator=primary_translator,
        fail_on_insufficient=False,
    )

    assert snapshot.session_id == "session-1"
    assert snapshot.metadata["pipeline"] == [
        "collect",
        "normalize",
        "translate",
        "dedupe",
        "score",
        "snapshot",
        "packets",
    ]
    assert snapshot.packet_sufficiency[PacketBucket.US].is_sufficient is True
    assert snapshot.packet_sufficiency[PacketBucket.KR].is_sufficient is True
    assert snapshot.packet_sufficiency[PacketBucket.GLOBAL_SPILLOVER].is_sufficient is True
    assert snapshot.packet_sufficiency[PacketBucket.EU].is_sufficient is False
    assert snapshot.packet_sufficiency[PacketBucket.JP].is_sufficient is False
    assert snapshot.packet_sufficiency[PacketBucket.CN].is_sufficient is False
    assert "kr-failed-translation" in snapshot.translation_failure_ids
    kr_packet = next(packet for packet in snapshot.packets if packet.bucket is PacketBucket.KR)
    assert "kr-failed-translation" not in kr_packet.evidence_ids
