from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from warroom.models.claim import Claim
from warroom.models.enums import (
    AssetScope,
    CountryScope,
    EvidenceCategory,
    RoleId,
    Stance,
    TranslationStatus,
)
from warroom.models.evidence import Evidence
from warroom.models.regime_brief import RegimeBrief

BASE_TIME = datetime(2026, 4, 9, 7, 15, tzinfo=UTC)


def make_evidence(**overrides: object) -> Evidence:
    payload: dict[str, object] = {
        "evidence_id": "ev-1",
        "semantic_key": "us.cpi_headline",
        "provider": "FRED",
        "source_family": "fred",
        "category": EvidenceCategory.MACRO_SERIES,
        "country_scope": CountryScope.US,
        "title": "U.S. CPI headline cools",
        "summary": "Inflation eased month over month.",
        "observed_at": BASE_TIME,
        "source_url": "https://example.com/fred/us-cpi",
        "translation_status": TranslationStatus.NOT_NEEDED,
        "source_quality_score": 0.95,
        "importance_score": 0.82,
    }
    payload.update(overrides)
    return Evidence.model_validate(payload)


def test_evidence_accepts_required_fields_and_score_bounds() -> None:
    evidence = make_evidence()

    assert evidence.category == EvidenceCategory.MACRO_SERIES
    assert evidence.source_quality_score == pytest.approx(0.95)
    assert evidence.importance_score == pytest.approx(0.82)


def test_evidence_rejects_out_of_range_scores() -> None:
    with pytest.raises(ValidationError):
        make_evidence(source_quality_score=1.5)

    with pytest.raises(ValidationError):
        make_evidence(importance_score=-0.1)


def test_translated_evidence_keeps_translation_metadata_fields() -> None:
    translated = make_evidence(
        translation_status=TranslationStatus.TRANSLATED,
        translation_provider="google_v3",
        language="en",
        original_title="미국 CPI 헤드라인 둔화",
        original_summary="전월 대비 인플레이션 둔화",
    )

    assert translated.translation_provider == "google_v3"
    assert translated.original_title == "미국 CPI 헤드라인 둔화"


def test_regime_brief_requires_evidence_refs() -> None:
    brief = RegimeBrief(
        brief_id="brief-1",
        session_id="session-1",
        summary="U.S. disinflation is easing pressure on Korea.",
        regime_label="late-cycle disinflation",
        key_drivers=["policy easing expectations", "dollar sensitivity"],
        evidence_ids=["ev-1", "ev-2"],
        spillover_summary="Rates and dollar remain the main U.S. to Korea channels.",
    )

    assert brief.evidence_ids == ["ev-1", "ev-2"]


def test_claim_requires_supporting_evidence_and_korea_spillover_reasoning() -> None:
    claim = Claim(
        claim_id="claim-1",
        session_id="session-1",
        manager_id=RoleId.US_RATES_MANAGER,
        country_scope=CountryScope.US,
        asset_scope=AssetScope.US_RATES,
        thesis="Front-end yields remain restrictive enough to slow demand.",
        stance=Stance.BEARISH,
        confidence=0.74,
        support_evidence_ids=["ev-1", "ev-2"],
        expected_counterarguments=["Labor resilience could delay easing."],
        required_packets_present=True,
    )

    assert claim.confidence == pytest.approx(0.74)

    with pytest.raises(ValidationError):
        Claim(
            claim_id="claim-2",
            session_id="session-1",
            manager_id=RoleId.KOREA_EQUITY_MANAGER,
            country_scope=CountryScope.KR,
            asset_scope=AssetScope.KR_EQUITIES,
            thesis="Korea exporters face dollar headwinds.",
            stance=Stance.BEARISH,
            confidence=0.6,
            support_evidence_ids=["ev-1", "ev-2"],
            expected_counterarguments=["Semiconductor demand could offset FX pressure."],
            required_packets_present=True,
        )
