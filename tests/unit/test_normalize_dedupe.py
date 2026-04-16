from __future__ import annotations

from datetime import UTC, datetime

from warroom.evidence.dedupe import dedupe_evidence
from warroom.evidence.normalize import normalize_evidence
from warroom.models.enums import CountryScope, EvidenceCategory
from warroom.models.evidence import Evidence


def make_evidence(**overrides: object) -> Evidence:
    payload: dict[str, object] = {
        "evidence_id": "ev-1",
        "semantic_key": "us.cpi_headline",
        "provider": "FRED",
        "source_family": "fred",
        "category": EvidenceCategory.MACRO_SERIES,
        "country_scope": CountryScope.US,
        "language": "EN",
        "title": "  U.S.   CPI   cools  ",
        "summary": " Inflation   eased   to  3.5%  at  USD/KRW  1350. ",
        "observed_at": datetime(2026, 4, 9, tzinfo=UTC),
        "source_url": " https://example.com/fred/us-cpi ",
        "source_quality_score": 0.95,
        "importance_score": 0.8,
    }
    payload.update(overrides)
    return Evidence.model_validate(payload)


def test_normalize_evidence_produces_canonical_text_fields() -> None:
    normalized = normalize_evidence(
        make_evidence(source_language="KO", language="EN", title="  Korea  CPI  3.5%  ")
    )

    assert normalized.title == "Korea CPI 3.5%"
    assert normalized.summary == "Inflation eased to 3.5% at USD/KRW 1350."
    assert normalized.source_url == "https://example.com/fred/us-cpi"
    assert normalized.language == "en"
    assert normalized.source_language == "ko"


def test_dedupe_evidence_prefers_best_scored_duplicate() -> None:
    weaker = make_evidence(evidence_id="ev-1", source_quality_score=0.9, importance_score=0.6)
    stronger = make_evidence(evidence_id="ev-2", source_quality_score=0.95, importance_score=0.8)

    deduped = dedupe_evidence([weaker, stronger])

    assert [item.evidence_id for item in deduped] == ["ev-2"]


def test_dedupe_evidence_is_deterministic_for_reordered_input() -> None:
    semantic = make_evidence(evidence_id="ev-2", semantic_key="us.cpi_headline")
    content_duplicate = make_evidence(
        evidence_id="ev-1",
        semantic_key=None,
        source_url="https://example.com/fred/us-cpi",
        title="U.S. CPI cools",
        summary="Inflation eased to 3.5% at USD/KRW 1350.",
    )
    distinct = make_evidence(
        evidence_id="ev-3",
        semantic_key="us.vix",
        title="VIX eases",
        summary="Volatility cooled.",
    )

    first = dedupe_evidence([semantic, content_duplicate, distinct])
    second = dedupe_evidence([distinct, content_duplicate, semantic])

    assert [item.evidence_id for item in first] == [item.evidence_id for item in second]
