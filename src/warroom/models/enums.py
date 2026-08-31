"""Canonical enums copied from the locked MVP contracts."""

from __future__ import annotations

from enum import StrEnum


class CountryScope(StrEnum):
    US = "us"
    KR = "kr"
    EU = "eu"
    JP = "jp"
    CN = "cn"
    GLOBAL = "global"


class EvidenceCategory(StrEnum):
    MACRO_SERIES = "macro_series"
    OFFICIAL_RELEASE = "official_release"
    NEWS = "news"
    X_POST = "x_post"
    MARKET_PROXY = "market_proxy"


class PacketBucket(StrEnum):
    US = "US_PACKET"
    KR = "KR_PACKET"
    EU = "EU_PACKET"
    JP = "JP_PACKET"
    CN = "CN_PACKET"
    GLOBAL_SPILLOVER = "GLOBAL_SPILLOVER_PACKET"


class RuntimePhase(StrEnum):
    SESSION_BUILD = "session_build"
    MACRO_PRE_READ = "macro_pre_read"
    OPENING_CLAIMS = "opening_claims"
    MODERATOR_SELECTION = "moderator_selection"
    ATTACK_DRAFTS = "attack_drafts"
    REBUTTALS = "rebuttals"
    RISK_REVIEW = "risk_review"
    ARBITRATION = "arbitration"
    PM_CHALLENGER_PASS = "pm_challenger_pass"
    PM_SYNTHESIS = "pm_synthesis"


class AssetScope(StrEnum):
    US_EQUITIES = "us_equities"
    US_GROWTH_TECH = "us_growth_tech"
    US_RATES = "us_rates"
    KR_EQUITIES = "kr_equities"
    KR_RATES_FX = "kr_rates_fx"
    REAL_ASSETS = "real_assets"
    EM_SPILLOVER = "em_spillover"


class SpilloverChannel(StrEnum):
    RATES = "rates"
    USD = "usd"
    EXPORTS = "exports"
    SEMICONDUCTORS = "semiconductors"
    RISK_SENTIMENT = "risk_sentiment"
    LIQUIDITY = "liquidity"
    COMMODITIES = "commodities"
    TRADE = "trade"
    GEOPOLITICS = "geopolitics"


class Stance(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    STEEPENING = "steepening"
    FLATTENING = "flattening"
    EASING = "easing"
    TIGHTENING = "tightening"


class RoleId(StrEnum):
    EVIDENCE_CURATOR = "evidence_curator"
    MACRO_REGIME_ANALYST = "macro_regime_analyst"
    US_EQUITY_MANAGER = "us_equity_manager"
    US_GROWTH_TECH_MANAGER = "us_growth_tech_manager"
    US_RATES_MANAGER = "us_rates_manager"
    KOREA_EQUITY_MANAGER = "korea_equity_manager"
    KOREA_RATES_FX_MANAGER = "korea_rates_fx_manager"
    REAL_ASSETS_MANAGER = "real_assets_manager"
    EM_SPILLOVER_MANAGER = "em_spillover_manager"
    MODERATOR = "moderator"
    RISK_MANAGER = "risk_manager"
    ARBITER = "arbiter"
    PORTFOLIO_MANAGER = "portfolio_manager"
    MACRO_ANALYST = "macro_analyst"
    GEOPOLITICAL_ANALYST = "geopolitical_analyst"
    CRITIC = "critic"
    REPORT_WRITER = "report_writer"


class TranslationStatus(StrEnum):
    NOT_NEEDED = "not_needed"
    TRANSLATED = "translated"
    FAILED = "failed"


class SessionStatus(StrEnum):
    CREATED = "created"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    NEEDS_MANUAL_REVIEW = "needs_manual_review"


class DataMode(StrEnum):
    DEMO = "demo"
    LIVE = "live"


class DebateMode(StrEnum):
    DETERMINISTIC = "deterministic"
    LLM = "llm"


class ClaimAction(StrEnum):
    KEEP = "keep"
    REDUCE_CONFIDENCE = "reduce_confidence"
    PARTIAL_RETRACT = "partial_retract"
    SPLIT_CLAIM = "split_claim"
    ADD_EVIDENCE = "add_evidence"
    NARROW_SCOPE = "narrow_scope"
    WITHDRAW = "withdraw"


class VerdictOutcome(StrEnum):
    ACCEPTED = "accepted"
    WEAKENED = "weakened"
    UNRESOLVED = "unresolved"
    REJECTED = "rejected"
