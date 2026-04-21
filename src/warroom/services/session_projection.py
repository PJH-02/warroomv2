"""Backend-owned projections for house-view-first bundle fields."""

from __future__ import annotations

from collections import defaultdict
from math import sqrt
from typing import Any, NamedTuple

from warroom.graph.state import CommitteeState
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence
from warroom.models.session import (
    ClaimSurvival,
    CountryBrief,
    CoverageSummary,
    DebateConsequenceItem,
    DebateConsequenceTrace,
    DebateTrace,
    DeltaItem,
    GeoArc,
    GeoNode,
    GeoRelationships,
    HouseReport,
    Snapshot,
)


class SessionProjectionBundle(NamedTuple):
    house_report: HouseReport
    debate_consequence_trace: DebateConsequenceTrace
    geo_relationships: GeoRelationships
    coverage: CoverageSummary
    country_briefs: list[CountryBrief]


COUNTRY_METADATA = {
    CountryScope.US.value: ("United States", "North America", 38.0, -97.0),
    CountryScope.KR.value: ("South Korea", "East Asia", 36.2, 127.8),
    CountryScope.EU.value: ("Eurozone", "Europe", 50.1, 9.3),
    CountryScope.JP.value: ("Japan", "East Asia", 36.2, 139.7),
    CountryScope.CN.value: ("China", "East Asia", 35.9, 104.2),
}

_ALL_COUNTRY_SCOPES = {
    CountryScope.US,
    CountryScope.KR,
    CountryScope.EU,
    CountryScope.JP,
    CountryScope.CN,
}

# Multi-directional channel mapping: each channel can produce arcs
# between multiple country pairs. The list covers the primary directions.
CHANNEL_DIRECTIONS: dict[str, list[tuple[str, str, str]]] = {
    SpilloverChannel.RATES.value: [
        (CountryScope.US.value, CountryScope.KR.value, "rates"),
        (CountryScope.US.value, CountryScope.EU.value, "rates"),
        (CountryScope.US.value, CountryScope.JP.value, "rates"),
        (CountryScope.US.value, CountryScope.CN.value, "rates"),
    ],
    SpilloverChannel.USD.value: [
        (CountryScope.US.value, CountryScope.KR.value, "currency"),
        (CountryScope.US.value, CountryScope.EU.value, "currency"),
        (CountryScope.US.value, CountryScope.JP.value, "currency"),
        (CountryScope.US.value, CountryScope.CN.value, "currency"),
    ],
    SpilloverChannel.LIQUIDITY.value: [
        (CountryScope.US.value, CountryScope.KR.value, "liquidity"),
        (CountryScope.US.value, CountryScope.EU.value, "liquidity"),
        (CountryScope.US.value, CountryScope.JP.value, "liquidity"),
    ],
    SpilloverChannel.RISK_SENTIMENT.value: [
        (CountryScope.US.value, CountryScope.KR.value, "risk sentiment"),
        (CountryScope.US.value, CountryScope.EU.value, "risk sentiment"),
        (CountryScope.US.value, CountryScope.JP.value, "risk sentiment"),
        (CountryScope.US.value, CountryScope.CN.value, "risk sentiment"),
    ],
    SpilloverChannel.EXPORTS.value: [
        (CountryScope.KR.value, CountryScope.US.value, "exports"),
        (CountryScope.CN.value, CountryScope.US.value, "exports"),
        (CountryScope.EU.value, CountryScope.US.value, "exports"),
        (CountryScope.JP.value, CountryScope.US.value, "exports"),
        (CountryScope.KR.value, CountryScope.CN.value, "exports"),
    ],
    SpilloverChannel.SEMICONDUCTORS.value: [
        (CountryScope.KR.value, CountryScope.US.value, "semiconductors"),
        (CountryScope.KR.value, CountryScope.CN.value, "semiconductors"),
        (CountryScope.JP.value, CountryScope.US.value, "semiconductors"),
    ],
    SpilloverChannel.COMMODITIES.value: [
        (CountryScope.US.value, CountryScope.KR.value, "commodities"),
        (CountryScope.US.value, CountryScope.CN.value, "commodities"),
        (CountryScope.US.value, CountryScope.EU.value, "commodities"),
    ],
    SpilloverChannel.TRADE.value: [
        (CountryScope.US.value, CountryScope.CN.value, "trade"),
        (CountryScope.US.value, CountryScope.EU.value, "trade"),
        (CountryScope.KR.value, CountryScope.CN.value, "trade"),
        (CountryScope.KR.value, CountryScope.JP.value, "trade"),
    ],
    SpilloverChannel.GEOPOLITICS.value: [
        (CountryScope.US.value, CountryScope.CN.value, "geopolitics"),
        (CountryScope.KR.value, CountryScope.JP.value, "geopolitics"),
        (CountryScope.US.value, CountryScope.KR.value, "geopolitics"),
    ],
}


def derive_session_projections(
    snapshot: Snapshot,
    state: CommitteeState,
    claim_survival: list[ClaimSurvival],
    debate_trace: DebateTrace,
    delta: list[DeltaItem],
) -> SessionProjectionBundle:
    consequence_trace = derive_debate_consequence_trace(state, claim_survival, debate_trace)
    geo_relationships = derive_geo_relationships(snapshot, debate_trace, consequence_trace)
    return SessionProjectionBundle(
        house_report=derive_house_report(
            snapshot,
            state,
            claim_survival,
            debate_trace,
            consequence_trace,
            delta,
        ),
        debate_consequence_trace=consequence_trace,
        geo_relationships=geo_relationships,
        coverage=derive_coverage_summary(snapshot),
        country_briefs=derive_country_briefs(snapshot, geo_relationships, consequence_trace),
    )


def derive_house_report(
    snapshot: Snapshot,
    state: CommitteeState,
    claim_survival: list[ClaimSurvival],
    debate_trace: DebateTrace,
    consequence_trace: DebateConsequenceTrace,
    delta: list[DeltaItem],
) -> HouseReport:
    if state.house_view is None:
        raise ValueError("House report requires a final house view")

    evidence_by_id = {item.evidence_id: item for item in snapshot.evidence_items}
    survival_by_id = {item.claim_id: item for item in claim_survival}
    surviving_claims = [
        claim
        for claim in state.claims
        if survival_by_id.get(claim.claim_id) is not None
        and survival_by_id[claim.claim_id].surviving
    ]
    confidence = (
        sum(claim.confidence for claim in surviving_claims) / len(surviving_claims)
        if surviving_claims
        else 0.5
    )
    evidence_refs = _ordered_unique(
        [
            *(ref for item in consequence_trace.items for ref in item.evidence_refs),
            *(ref for message in debate_trace.messages[-3:] for ref in message.evidence_refs),
        ]
    )
    evidence_refs = sorted(
        evidence_refs,
        key=lambda ref: evidence_by_id[ref].importance_score if ref in evidence_by_id else 0.0,
        reverse=True,
    )[:6]
    changed_aspects = [item.aspect for item in delta if item.changed]
    final_call_parts = [
        f"The house stance is supported by {len(surviving_claims)} key analytical claims.",
        f"The final call was traced through {len(consequence_trace.items)} consequence paths.",
    ]
    if changed_aspects:
        final_call_parts.append("Views shifted historically in: " + ", ".join(changed_aspects))
    if snapshot.packet_sufficiency:
        packet_count = sum(
            1 for result in snapshot.packet_sufficiency.values() if result.is_sufficient
        )
        final_call_parts.append(f"{packet_count} verified packet(s) cleared sufficiency checks")

    summary = " ".join(
        [
            state.house_view.us_view,
            state.house_view.kr_view,
            state.house_view.spillover_interpretation,
        ]
    )
    return HouseReport(
        title="House View First Report",
        summary=summary,
        us_view=state.house_view.us_view,
        kr_view=state.house_view.kr_view,
        spillover_interpretation=state.house_view.spillover_interpretation,
        final_call="; ".join(final_call_parts),
        confidence=round(confidence, 3),
        dissent=state.house_view.dissent,
        evidence_refs=evidence_refs,
        consequence_ids=[item.id for item in consequence_trace.items],
    )


def derive_debate_consequence_trace(
    state: CommitteeState,
    claim_survival: list[ClaimSurvival],
    debate_trace: DebateTrace,
) -> DebateConsequenceTrace:
    survival_by_id = {item.claim_id: item for item in claim_survival}
    verdict_by_claim = {item.claim_id: item for item in state.verdicts}
    items: list[DebateConsequenceItem] = []

    for idx, claim in enumerate(state.claims):
        survival = survival_by_id.get(claim.claim_id)
        verdict = verdict_by_claim.get(claim.claim_id)
        message_ids = [
            message.id
            for message in debate_trace.messages
            if message.role is claim.manager_id
            or bool(set(message.evidence_refs) & set(claim.support_evidence_ids))
        ]
        evidence_refs = _ordered_unique(
            [
                *claim.support_evidence_ids,
                *(verdict.evidence_ids if verdict is not None else []),
            ]
        )
        final_action = survival.final_action.value if survival is not None else "unknown"
        status = "survived" if survival is not None and survival.surviving else "fell out"
        items.append(
            DebateConsequenceItem(
                id=f"path-{idx+1}",
                type="claim_shift" if final_action != "keep" else "claim_support",
                label=_format_claim_label(claim),
                summary=(
                    f"Claim {status} with action '{final_action}'. "
                    f"Arbiter verdict: {verdict.verdict.value if verdict is not None else 'none'}."
                ),
                message_ids=message_ids,
                claim_ids=[claim.claim_id],
                evidence_refs=evidence_refs,
                affected_countries=[claim.country_scope.value],
            )
        )

    if state.house_view is not None:
        items.append(
            DebateConsequenceItem(
                id="consequence:house-synthesis",
                type="synthesis",
                label="Final synthesis",
                summary=state.house_view.spillover_interpretation,
                message_ids=[message.id for message in debate_trace.messages[-2:]],
                claim_ids=[claim.claim_id for claim in state.claims],
                evidence_refs=_ordered_unique(
                    [ref for message in debate_trace.messages[-3:] for ref in message.evidence_refs]
                ),
                affected_countries=[CountryScope.US.value, CountryScope.KR.value],
            )
        )

    return DebateConsequenceTrace(items=items)


def derive_geo_relationships(
    snapshot: Snapshot,
    debate_trace: DebateTrace,
    consequence_trace: DebateConsequenceTrace,
) -> GeoRelationships:
    evidence_by_country: dict[str, list[Evidence]] = defaultdict(list)
    for item in snapshot.evidence_items:
        if item.country_scope in _ALL_COUNTRY_SCOPES:
            evidence_by_country[item.country_scope.value].append(item)

    consequence_by_country: dict[str, list[DebateConsequenceItem]] = defaultdict(list)
    for item in consequence_trace.items:
        for country in item.affected_countries:
            consequence_by_country[country].append(item)

    nodes: list[GeoNode] = []
    for country_code, evidence_items in evidence_by_country.items():
        country_name, region, latitude, longitude = COUNTRY_METADATA[country_code]
        evidence_ids = {item.evidence_id for item in evidence_items}
        importance_total = sum(item.importance_score for item in evidence_items)
        top_channels = _ordered_unique(
            [channel.value for item in evidence_items for channel in item.spillover_channels]
        )
        message_ids = [
            message.id
            for message in debate_trace.messages
            if any(ref in evidence_ids for ref in message.evidence_refs)
        ]
        summary = (
            consequence_by_country[country_code][0].summary
            if consequence_by_country[country_code]
            else f"{country_name} has trusted evidence in the frozen snapshot."
        )
        nodes.append(
            GeoNode(
                country_code=country_code,
                country_name=country_name,
                region=region,
                latitude=latitude,
                longitude=longitude,
                weight=min(1.0, 0.25 + sqrt(max(importance_total, 0.0)) / 2.0),
                summary=summary,
                evidence_refs=[item.evidence_id for item in evidence_items[:6]],
                message_ids=message_ids,
                top_channels=top_channels[:4],
            )
        )

    arc_accumulator: dict[tuple[str, str, str], dict[str, Any]] = {}
    for item in snapshot.evidence_items:
        for channel in item.spillover_channels:
            directions = CHANNEL_DIRECTIONS.get(channel.value)
            if directions is None:
                continue
            for source, target, relation_type in directions:
                key = (source, target, relation_type)
                bucket = arc_accumulator.setdefault(
                    key,
                    {
                        "intensity": 0.0,
                        "evidence_refs": [],
                        "message_ids": set(),
                        "channels": set(),
                    },
                )
                bucket["intensity"] = float(bucket["intensity"]) + item.importance_score
                cast_refs = bucket["evidence_refs"]
                if isinstance(cast_refs, list):
                    cast_refs.append(item.evidence_id)
                cast_messages = bucket["message_ids"]
                if isinstance(cast_messages, set):
                    cast_messages.update(
                        message.id
                        for message in debate_trace.messages
                        if item.evidence_id in message.evidence_refs
                    )
                cast_channels = bucket["channels"]
                if isinstance(cast_channels, set):
                    cast_channels.add(channel.value)

    arcs: list[GeoArc] = []
    for (source, target, relation_type), payload in sorted(arc_accumulator.items()):
        if source not in COUNTRY_METADATA or target not in COUNTRY_METADATA:
            continue
        intensity = min(1.0, float(payload["intensity"]))
        evidence_refs = _ordered_unique(list(payload["evidence_refs"]))[:6]
        message_ids = sorted(str(item) for item in payload["message_ids"])
        channels = ", ".join(sorted(str(item) for item in payload["channels"]))
        arcs.append(
            GeoArc(
                id=f"arc:{source}:{target}:{relation_type}",
                source_country_code=source,
                target_country_code=target,
                relation_type=relation_type,
                intensity=round(intensity, 3),
                summary=(
                    f"{relation_type.title()} link carries "
                    f"{channels or relation_type} evidence."
                ),
                evidence_refs=evidence_refs,
                message_ids=message_ids,
            )
        )

    if not arcs and len(nodes) >= 2:
        default_refs = _ordered_unique(
            [
                item.evidence_id
                for item in snapshot.evidence_items
                if item.country_scope is CountryScope.GLOBAL
            ]
        )[:4]
        arcs.append(
            GeoArc(
                id="arc:us:kr:macro-spillover",
                source_country_code=CountryScope.US.value,
                target_country_code=CountryScope.KR.value,
                relation_type="macro spillover",
                intensity=0.5,
                summary="Fallback macro spillover bridge derived from the frozen snapshot.",
                evidence_refs=default_refs,
                message_ids=[message.id for message in debate_trace.messages[-2:]],
            )
        )

    return GeoRelationships(nodes=nodes, arcs=arcs)


def derive_coverage_summary(snapshot: Snapshot) -> CoverageSummary:
    packet_status = {
        bucket.value: result.is_sufficient
        for bucket, result in snapshot.packet_sufficiency.items()
    }
    missing_regions = [
        _packet_label(bucket)
        for bucket in PacketBucket
        if bucket.value not in packet_status or not packet_status[bucket.value]
    ]
    countries_covered = sorted(
        {
            item.country_scope.value
            for item in snapshot.evidence_items
            if item.country_scope in (_ALL_COUNTRY_SCOPES | {CountryScope.GLOBAL})
        }
    )
    return CoverageSummary(
        countries_covered=countries_covered,
        packet_status=packet_status,
        missing_regions=missing_regions,
        last_updated_at=snapshot.built_at,
    )


def derive_country_briefs(
    snapshot: Snapshot,
    geo_relationships: GeoRelationships,
    consequence_trace: DebateConsequenceTrace,
) -> list[CountryBrief]:
    evidence_by_id = {item.evidence_id: item for item in snapshot.evidence_items}
    briefs: list[CountryBrief] = []
    for node in geo_relationships.nodes:
        linked_consequences = [
            item for item in consequence_trace.items if node.country_code in item.affected_countries
        ]
        evidence_refs = _ordered_unique(node.evidence_refs)[:6]
        message_ids = _ordered_unique(
            [
                *node.message_ids,
                *(message_id for item in linked_consequences for message_id in item.message_ids),
            ]
        )[:8]
        top_evidence_titles = [
            evidence_by_id[ref].title for ref in evidence_refs if ref in evidence_by_id
        ][:2]
        summary_parts = [node.summary]
        if top_evidence_titles:
            summary_parts.append("Top refs: " + "; ".join(top_evidence_titles))
        briefs.append(
            CountryBrief(
                country_code=node.country_code,
                country_name=node.country_name,
                region=node.region,
                summary=" ".join(summary_parts),
                tags=node.top_channels[:4],
                evidence_refs=evidence_refs,
                consequence_ids=[item.id for item in linked_consequences],
                message_ids=message_ids,
            )
        )
    return briefs


def _packet_label(bucket: PacketBucket) -> str:
    labels = {
        PacketBucket.US: "United States",
        PacketBucket.KR: "South Korea",
        PacketBucket.EU: "Eurozone",
        PacketBucket.JP: "Japan",
        PacketBucket.CN: "China",
        PacketBucket.GLOBAL_SPILLOVER: "Global spillover",
    }
    return labels.get(bucket, bucket.value)


def _format_claim_label(claim: Claim) -> str:
    asset = claim.asset_scope.value.replace("_", " ")
    country = claim.country_scope.value.upper()
    return f"{country} · {asset}"


def _ordered_unique(items: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for item in items:
        if item and item not in seen:
            seen.add(item)
            ordered.append(item)
    return ordered
