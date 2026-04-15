"""Deterministic evidence deduplication."""

from __future__ import annotations

from collections import defaultdict

from warroom.evidence.normalize import normalize_text
from warroom.models.evidence import Evidence


def dedupe_key(evidence: Evidence) -> tuple[str, ...]:
    if evidence.semantic_key is not None:
        return ("semantic", evidence.semantic_key)
    return (
        "content",
        evidence.provider.lower(),
        evidence.source_family.lower(),
        evidence.category.value,
        evidence.country_scope.value,
        evidence.source_url.strip().lower(),
        normalize_text(evidence.title).lower(),
    )


def _rank(evidence: Evidence) -> tuple[float, float, str, str]:
    observed_at = evidence.observed_at.isoformat()
    return (
        evidence.source_quality_score,
        evidence.importance_score,
        observed_at,
        evidence.evidence_id,
    )


def dedupe_evidence(items: list[Evidence]) -> list[Evidence]:
    """Select one representative per dedupe key deterministically."""

    grouped: dict[tuple[str, ...], list[Evidence]] = defaultdict(list)
    for item in items:
        grouped[dedupe_key(item)].append(item)

    selected: list[Evidence] = []
    for key in sorted(grouped):
        best = max(grouped[key], key=_rank)
        selected.append(best)
    return selected

