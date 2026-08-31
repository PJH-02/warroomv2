from enum import StrEnum

from warroom.models.enums import (
    AssetScope,
    ClaimAction,
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    RoleId,
    RuntimePhase,
    SessionStatus,
    SpilloverChannel,
    Stance,
    TranslationStatus,
    VerdictOutcome,
)


def _values(enum_type: type[StrEnum]) -> set[str]:
    return {member.value for member in enum_type}


def test_country_and_evidence_enums_match_spec_contract() -> None:
    assert _values(CountryScope) == {"us", "kr", "eu", "jp", "cn", "global"}
    assert _values(EvidenceCategory) == {
        "macro_series",
        "official_release",
        "news",
        "x_post",
        "market_proxy",
    }
    assert _values(PacketBucket) == {
        "US_PACKET",
        "KR_PACKET",
        "EU_PACKET",
        "JP_PACKET",
        "CN_PACKET",
        "GLOBAL_SPILLOVER_PACKET",
    }


def test_runtime_taxonomy_enums_match_spec_contract() -> None:
    assert _values(RuntimePhase) == {
        "session_build",
        "macro_pre_read",
        "opening_claims",
        "moderator_selection",
        "attack_drafts",
        "rebuttals",
        "risk_review",
        "arbitration",
        "pm_challenger_pass",
        "pm_synthesis",
    }
    assert _values(AssetScope) == {
        "us_equities",
        "us_growth_tech",
        "us_rates",
        "kr_equities",
        "kr_rates_fx",
        "real_assets",
        "em_spillover",
    }
    assert _values(SpilloverChannel) == {
        "rates",
        "usd",
        "exports",
        "semiconductors",
        "risk_sentiment",
        "liquidity",
        "commodities",
        "trade",
        "geopolitics",
    }


def test_role_and_action_enums_match_spec_contract() -> None:
    assert _values(RoleId) == {
        "evidence_curator",
        "macro_regime_analyst",
        "us_equity_manager",
        "us_growth_tech_manager",
        "us_rates_manager",
        "korea_equity_manager",
        "korea_rates_fx_manager",
        "real_assets_manager",
        "em_spillover_manager",
        "moderator",
        "risk_manager",
        "arbiter",
        "portfolio_manager",
        "macro_analyst",
        "geopolitical_analyst",
        "critic",
        "report_writer",
    }
    assert _values(Stance) == {
        "bullish",
        "bearish",
        "neutral",
        "steepening",
        "flattening",
        "easing",
        "tightening",
    }
    assert _values(ClaimAction) == {
        "keep",
        "reduce_confidence",
        "partial_retract",
        "split_claim",
        "add_evidence",
        "narrow_scope",
        "withdraw",
    }
    assert _values(VerdictOutcome) == {"accepted", "weakened", "unresolved", "rejected"}
    assert _values(SessionStatus) == {
        "created",
        "running",
        "completed",
        "failed",
        "needs_manual_review",
    }
    assert _values(TranslationStatus) == {"not_needed", "translated", "failed"}
