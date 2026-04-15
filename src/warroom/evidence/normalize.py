"""Evidence normalization helpers."""

from __future__ import annotations

import re

from warroom.models.evidence import Evidence

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_text(value: str) -> str:
    """Collapse internal whitespace without altering numbers or symbols."""

    return _WHITESPACE_RE.sub(" ", value).strip()


def normalize_evidence(evidence: Evidence) -> Evidence:
    """Return a metadata-normalized evidence item with canonical text fields."""

    normalized_title = normalize_text(evidence.title)
    normalized_summary = normalize_text(evidence.summary)
    normalized_url = evidence.source_url.strip()
    normalized_language = evidence.language.lower()
    normalized_source_language = (
        evidence.source_language.lower() if evidence.source_language is not None else None
    )
    return evidence.model_copy(
        update={
            "title": normalized_title,
            "summary": normalized_summary,
            "source_url": normalized_url,
            "language": normalized_language,
            "source_language": normalized_source_language,
        }
    )

