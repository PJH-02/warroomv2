"""Frozen snapshot builder for the MVP evidence plane."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from warroom.evidence.dedupe import dedupe_evidence
from warroom.evidence.normalize import normalize_evidence
from warroom.evidence.packet_builder import build_packets
from warroom.evidence.scoring import score_evidence
from warroom.evidence.translate import Translator, translate_evidence
from warroom.models.evidence import Evidence
from warroom.models.session import Snapshot

LanguageResolver = Callable[[Evidence], str]


def build_snapshot(
    session_id: str,
    evidence_items: list[Evidence],
    *,
    snapshot_id: str | None = None,
    built_at: datetime | None = None,
    language_resolver: LanguageResolver | None = None,
    primary_translator: Translator | None = None,
    fallback_translator: Translator | None = None,
    score_inputs: dict[str, dict[str, bool | float]] | None = None,
    fail_on_insufficient: bool = True,
) -> Snapshot:
    timestamp = built_at or datetime.now(UTC)
    resolved_snapshot_id = snapshot_id or f"{session_id}:snapshot"

    normalized = [normalize_evidence(item) for item in evidence_items]
    translated = [
        translate_evidence(
            item,
            source_language=(
                language_resolver(item)
                if language_resolver is not None
                else item.source_language or item.language
            ),
            primary_translator=primary_translator,
            fallback_translator=fallback_translator,
        )
        for item in normalized
    ]
    deduped = dedupe_evidence(translated)

    scoring_inputs = score_inputs or {}
    scored: list[Evidence] = []
    for item in deduped:
        inputs = scoring_inputs.get(item.evidence_id, {})
        scored.append(
            score_evidence(
                item,
                primary_official_domain=bool(inputs.get("primary_official_domain", False)),
                corroborated=bool(inputs.get("corroborated", False)),
                aggregator_or_repost=bool(inputs.get("aggregator_or_repost", False)),
                low_trust_or_unverifiable=bool(
                    inputs.get("low_trust_or_unverifiable", False)
                ),
                surprise=float(inputs.get("surprise", 0.0)),
                spillover_relevance=float(inputs.get("spillover_relevance", 0.0)),
                asset_relevance=float(inputs.get("asset_relevance", 0.0)),
                recency=float(inputs.get("recency", 0.0)),
                confirmation=float(inputs.get("confirmation", 0.0)),
            )
        )

    packets, packet_sufficiency = build_packets(
        session_id,
        resolved_snapshot_id,
        scored,
        generated_at=timestamp,
        fail_on_insufficient=fail_on_insufficient,
    )

    return Snapshot(
        snapshot_id=resolved_snapshot_id,
        session_id=session_id,
        built_at=timestamp,
        evidence_items=scored,
        packets=packets,
        packet_sufficiency=packet_sufficiency,
        translation_failure_ids=[
            item.evidence_id
            for item in scored
            if item.translation_status.value == "failed"
        ],
        metadata={
            "pipeline": [
                "collect",
                "normalize",
                "translate",
                "dedupe",
                "score",
                "snapshot",
                "packets",
            ]
        },
    )
