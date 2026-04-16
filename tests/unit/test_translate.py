from __future__ import annotations

from datetime import UTC, datetime

from warroom.evidence.translate import (
    FALLBACK_PROVIDER,
    PRIMARY_PROVIDER,
    translate_evidence,
    translate_text,
)
from warroom.models.enums import CountryScope, EvidenceCategory, TranslationStatus
from warroom.models.evidence import Evidence


def make_non_english_evidence() -> Evidence:
    return Evidence(
        evidence_id="ev-ko-1",
        semantic_key="kr.cpi_headline",
        provider="ECOS",
        source_family="ecos",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=CountryScope.KR,
        language="ko",
        source_language="ko",
        title="한국 CPI 3.5%",
        summary="달러/원 1350에서 물가 압력이 이어진다.",
        observed_at=datetime(2026, 4, 9, tzinfo=UTC),
        source_url="https://example.com/ecos/kr-cpi",
        source_quality_score=0.95,
        importance_score=0.8,
    )


def test_translate_text_skips_english_items() -> None:
    outcome = translate_text("Fed funds at 4.5%", "en")

    assert outcome.text == "Fed funds at 4.5%"
    assert outcome.status is TranslationStatus.NOT_NEEDED
    assert outcome.provider is None


def test_translate_evidence_uses_primary_translator_first() -> None:
    evidence = make_non_english_evidence()

    translated = translate_evidence(
        evidence,
        source_language="ko",
        primary_translator=lambda text, _language: f"EN::{text}",
    )

    assert translated.translation_status is TranslationStatus.TRANSLATED
    assert translated.translation_provider == PRIMARY_PROVIDER
    assert translated.source_language == "ko"
    assert translated.original_title == "한국 CPI 3.5%"
    assert translated.title == "EN::한국 CPI 3.5%"


def test_translate_evidence_falls_back_when_primary_fails() -> None:
    evidence = make_non_english_evidence()

    def failing_primary(_text: str, _language: str) -> str:
        raise RuntimeError("primary unavailable")

    translated = translate_evidence(
        evidence,
        source_language="ko",
        primary_translator=failing_primary,
        fallback_translator=lambda text, _language: f"FALLBACK::{text}",
    )

    assert translated.translation_status is TranslationStatus.TRANSLATED
    assert translated.translation_provider == FALLBACK_PROVIDER
    assert translated.summary == "FALLBACK::달러/원 1350에서 물가 압력이 이어진다."


def test_translate_evidence_marks_failures_for_audit() -> None:
    evidence = make_non_english_evidence()

    def failing_translator(_text: str, _language: str) -> str:
        raise RuntimeError("translation failed")

    translated = translate_evidence(
        evidence,
        source_language="ko",
        primary_translator=failing_translator,
        fallback_translator=failing_translator,
    )

    assert translated.translation_status is TranslationStatus.FAILED
    assert translated.translation_provider == FALLBACK_PROVIDER
    assert translated.original_summary == evidence.summary
    assert translated.title == evidence.title
