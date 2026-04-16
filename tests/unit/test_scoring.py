from __future__ import annotations

from datetime import UTC, datetime

import pytest

from warroom.evidence.scoring import (
    compute_importance,
    compute_source_quality,
    score_evidence,
)
from warroom.models.enums import CountryScope, EvidenceCategory
from warroom.models.evidence import Evidence


def make_evidence(category: EvidenceCategory = EvidenceCategory.MACRO_SERIES) -> Evidence:
    return Evidence(
        evidence_id="ev-1",
        semantic_key="us.cpi_headline",
        provider="FRED",
        source_family="fred",
        category=category,
        country_scope=CountryScope.US,
        title="Headline CPI",
        summary="Inflation eased.",
        observed_at=datetime(2026, 4, 9, tzinfo=UTC),
        source_url="https://example.com/fred/cpi",
        source_quality_score=0.0,
        importance_score=0.0,
    )


def test_compute_source_quality_matches_spec_formula() -> None:
    score = compute_source_quality(
        EvidenceCategory.NEWS,
        primary_official_domain=True,
        corroborated=True,
        aggregator_or_repost=True,
    )

    assert score == pytest.approx(0.55 + 0.03 + 0.02 - 0.05)


def test_compute_source_quality_clamps_bounds() -> None:
    assert (
        compute_source_quality(
            EvidenceCategory.X_POST,
            aggregator_or_repost=True,
            low_trust_or_unverifiable=True,
        )
        == 0.15
    )
    assert (
        compute_source_quality(
            EvidenceCategory.MACRO_SERIES,
            primary_official_domain=True,
            corroborated=True,
        )
        == 1.0
    )


def test_compute_importance_matches_weighted_formula() -> None:
    score = compute_importance(
        surprise=1.0,
        spillover_relevance=0.8,
        asset_relevance=0.5,
        recency=0.4,
        confirmation=0.2,
    )

    assert score == pytest.approx(0.35 + 0.20 + 0.10 + 0.04 + 0.02)


def test_score_evidence_updates_both_scores() -> None:
    scored = score_evidence(
        make_evidence(EvidenceCategory.OFFICIAL_RELEASE),
        primary_official_domain=True,
        corroborated=True,
        surprise=0.6,
        spillover_relevance=0.7,
        asset_relevance=0.8,
        recency=0.9,
        confirmation=0.5,
    )

    assert scored.source_quality_score == pytest.approx(0.95)
    assert scored.importance_score == pytest.approx(0.685)
