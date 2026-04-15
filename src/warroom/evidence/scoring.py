"""Deterministic evidence scoring for the MVP."""

from __future__ import annotations

from warroom.models.enums import EvidenceCategory
from warroom.models.evidence import Evidence

BASE_SOURCE_QUALITY: dict[EvidenceCategory, float] = {
    EvidenceCategory.MACRO_SERIES: 0.95,
    EvidenceCategory.OFFICIAL_RELEASE: 0.90,
    EvidenceCategory.MARKET_PROXY: 0.75,
    EvidenceCategory.NEWS: 0.55,
    EvidenceCategory.X_POST: 0.30,
}


def clamp_score(value: float) -> float:
    return max(0.0, min(1.0, value))


def compute_source_quality(
    category: EvidenceCategory,
    *,
    primary_official_domain: bool = False,
    corroborated: bool = False,
    aggregator_or_repost: bool = False,
    low_trust_or_unverifiable: bool = False,
) -> float:
    score = BASE_SOURCE_QUALITY[category]
    if primary_official_domain:
        score += 0.03
    if corroborated:
        score += 0.02
    if aggregator_or_repost:
        score -= 0.05
    if low_trust_or_unverifiable:
        score -= 0.10
    return clamp_score(score)


def compute_importance(
    *,
    surprise: float,
    spillover_relevance: float,
    asset_relevance: float,
    recency: float,
    confirmation: float,
) -> float:
    weighted_score = (
        0.35 * surprise
        + 0.25 * spillover_relevance
        + 0.20 * asset_relevance
        + 0.10 * recency
        + 0.10 * confirmation
    )
    return clamp_score(weighted_score)


def score_evidence(
    evidence: Evidence,
    *,
    primary_official_domain: bool = False,
    corroborated: bool = False,
    aggregator_or_repost: bool = False,
    low_trust_or_unverifiable: bool = False,
    surprise: float = 0.0,
    spillover_relevance: float = 0.0,
    asset_relevance: float = 0.0,
    recency: float = 0.0,
    confirmation: float = 0.0,
) -> Evidence:
    return evidence.model_copy(
        update={
            "source_quality_score": compute_source_quality(
                evidence.category,
                primary_official_domain=primary_official_domain,
                corroborated=corroborated,
                aggregator_or_repost=aggregator_or_repost,
                low_trust_or_unverifiable=low_trust_or_unverifiable,
            ),
            "importance_score": compute_importance(
                surprise=surprise,
                spillover_relevance=spillover_relevance,
                asset_relevance=asset_relevance,
                recency=recency,
                confirmation=confirmation,
            ),
        }
    )
