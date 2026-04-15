"""Minimal evidence translation flow for the MVP."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from warroom.models.enums import TranslationStatus
from warroom.models.evidence import Evidence

Translator = Callable[[str, str], str]

PRIMARY_PROVIDER = "google_v3"
FALLBACK_PROVIDER = "flash_lite"


@dataclass(frozen=True)
class TranslationOutcome:
    text: str
    status: TranslationStatus
    provider: str | None
    source_language: str | None


def translate_text(
    text: str,
    source_language: str,
    *,
    primary_translator: Translator | None = None,
    fallback_translator: Translator | None = None,
) -> TranslationOutcome:
    normalized_language = source_language.lower()
    if normalized_language == "en":
        return TranslationOutcome(
            text=text,
            status=TranslationStatus.NOT_NEEDED,
            provider=None,
            source_language="en",
        )

    if primary_translator is not None:
        try:
            return TranslationOutcome(
                text=primary_translator(text, normalized_language),
                status=TranslationStatus.TRANSLATED,
                provider=PRIMARY_PROVIDER,
                source_language=normalized_language,
            )
        except Exception:
            pass

    if fallback_translator is not None:
        try:
            return TranslationOutcome(
                text=fallback_translator(text, normalized_language),
                status=TranslationStatus.TRANSLATED,
                provider=FALLBACK_PROVIDER,
                source_language=normalized_language,
            )
        except Exception:
            return TranslationOutcome(
                text=text,
                status=TranslationStatus.FAILED,
                provider=FALLBACK_PROVIDER,
                source_language=normalized_language,
            )

    provider = PRIMARY_PROVIDER if primary_translator is not None else None
    return TranslationOutcome(
        text=text,
        status=TranslationStatus.FAILED,
        provider=provider,
        source_language=normalized_language,
    )


def translate_evidence(
    evidence: Evidence,
    *,
    source_language: str,
    primary_translator: Translator | None = None,
    fallback_translator: Translator | None = None,
) -> Evidence:
    title_result = translate_text(
        evidence.title,
        source_language,
        primary_translator=primary_translator,
        fallback_translator=fallback_translator,
    )
    summary_result = translate_text(
        evidence.summary,
        source_language,
        primary_translator=primary_translator,
        fallback_translator=fallback_translator,
    )

    if (
        title_result.status == TranslationStatus.FAILED
        or summary_result.status == TranslationStatus.FAILED
    ):
        failed_provider = summary_result.provider or title_result.provider
        failed_source_language = (
            summary_result.source_language
            or title_result.source_language
            or source_language.lower()
        )
        return evidence.model_copy(
            update={
                "translation_status": TranslationStatus.FAILED,
                "translation_provider": failed_provider,
                "source_language": failed_source_language,
                "original_title": evidence.title,
                "original_summary": evidence.summary,
            }
        )

    if title_result.status == TranslationStatus.NOT_NEEDED:
        return evidence.model_copy(
            update={
                "translation_status": TranslationStatus.NOT_NEEDED,
                "source_language": "en",
            }
        )

    provider = summary_result.provider or title_result.provider
    translated_source_language = (
        summary_result.source_language
        or title_result.source_language
        or source_language.lower()
    )
    return evidence.model_copy(
        update={
            "title": title_result.text,
            "summary": summary_result.text,
            "language": "en",
            "source_language": translated_source_language,
            "translation_status": TranslationStatus.TRANSLATED,
            "translation_provider": provider,
            "original_title": evidence.title,
            "original_summary": evidence.summary,
        }
    )
