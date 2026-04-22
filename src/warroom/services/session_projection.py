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
    AnalystRunSummary,
    ClaimSurvival,
    CountryBrief,
    CoverageSummary,
    DebateConsequenceItem,
    DebateConsequenceTrace,
    DebateTrace,
    DeltaItem,
    FinalCallBrief,
    FinalCallProvenance,
    GeoArc,
    GeoNode,
    GeoRelationships,
    HouseReport,
    LinkedEvidenceCard,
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
    macro_summary = _macro_summary(snapshot, state, surviving_claims)
    geopolitical_summary = _geopolitical_summary(snapshot, consequence_trace)
    debate_summary = _debate_generated_summary(state, debate_trace, surviving_claims)
    summary = " ".join([macro_summary, geopolitical_summary, debate_summary])
    evidence_cards = _build_linked_evidence_cards(snapshot, evidence_refs, limit=5)
    top_risks = _top_risk_notes(state)
    provenance = _final_call_provenance(state, debate_trace, surviving_claims)
    analyst_runs = _build_analyst_run_summaries(state, debate_trace)
    changed_aspects = [item.aspect for item in delta if item.changed]
    korean_final_call = _korean_final_call(
        macro_summary,
        geopolitical_summary,
        debate_summary,
        top_risks,
        confidence,
        provenance.generation_mode,
        changed_aspects,
    )
    return HouseReport(
        title="하우스 최종 콜",
        summary=summary,
        us_view=state.house_view.us_view,
        kr_view=state.house_view.kr_view,
        spillover_interpretation=state.house_view.spillover_interpretation,
        final_call=korean_final_call,
        confidence=round(confidence, 3),
        dissent=state.house_view.dissent,
        evidence_refs=evidence_refs[:5],
        consequence_ids=[item.id for item in consequence_trace.items],
        macro_summary=macro_summary,
        geopolitical_issue_summary=geopolitical_summary,
        debate_summary=debate_summary,
        analyst_run_summaries=analyst_runs,
        generation_mode=provenance.generation_mode,
        provenance=provenance,
        final_call_brief=FinalCallBrief(
            final_call=korean_final_call,
            macro_summary=macro_summary,
            geopolitical_summary=geopolitical_summary,
            geopolitical_issue_summary=geopolitical_summary,
            debate_summary=debate_summary,
            debate_synthesis=debate_summary,
            us_implication=_ensure_korean_prefix("미국 시사점", state.house_view.us_view),
            kr_implication=_ensure_korean_prefix("한국 시사점", state.house_view.kr_view),
            top_risks=top_risks,
            evidence_cards=evidence_cards,
            country_analysts=_build_country_analyst_briefs(snapshot, consequence_trace),
            analyst_runs=analyst_runs,
            analyst_run_summaries=analyst_runs,
            generation_mode=provenance.generation_mode,
            provenance=provenance,
        ),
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
                "source_urls": [],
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
                cast_urls = bucket["source_urls"]
                if isinstance(cast_urls, list):
                    cast_urls.append(item.source_url)

    arcs: list[GeoArc] = []
    for (source, target, relation_type), payload in sorted(arc_accumulator.items()):
        if source not in COUNTRY_METADATA or target not in COUNTRY_METADATA:
            continue
        intensity = min(1.0, float(payload["intensity"]))
        evidence_refs = _ordered_unique(list(payload["evidence_refs"]))[:6]
        message_ids = sorted(str(item) for item in payload["message_ids"])
        channel_values = sorted(str(item) for item in payload["channels"])
        channels = ", ".join(channel_values)
        category = _relationship_category(channel_values, relation_type)
        arcs.append(
            GeoArc(
                id=f"arc:{source}:{target}:{category}",
                source_country_code=source,
                target_country_code=target,
                relation_type=relation_type,
                relationship_category=category,
                channels=channel_values,
                intensity=round(intensity, 3),
                summary=(
                    f"{relation_type.title()} link carries "
                    f"{channels or relation_type} evidence."
                ),
                evidence_refs=evidence_refs,
                source_urls=_ordered_unique(list(payload["source_urls"]))[:6],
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
                relationship_category="economy_trade",
                channels=["rates", "usd"],
                intensity=0.5,
                summary="Fallback macro spillover bridge derived from the frozen snapshot.",
                evidence_refs=default_refs,
                source_urls=[
                    item.source_url
                    for item in snapshot.evidence_items
                    if item.evidence_id in default_refs
                ],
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
    country_visibility = _country_visibility(snapshot)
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
        visibility = country_visibility.get(
            node.country_code,
            {"visibility": "visible", "degraded": False, "reason": None},
        )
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
                visibility=str(visibility["visibility"]),
                degraded=bool(visibility["degraded"]),
                degraded_reason=(
                    visibility["reason"] if isinstance(visibility["reason"], str) else None
                ),
                evidence_cards=_build_linked_evidence_cards(snapshot, evidence_refs, limit=3),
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
    return str(labels.get(bucket, bucket.value))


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


def _macro_summary(
    snapshot: Snapshot,
    state: CommitteeState,
    surviving_claims: list[Claim],
) -> str:
    regime = state.regime_brief
    regime_text = (
        regime.summary if regime is not None else "Frozen snapshot macro regime was reviewed."
    )
    drivers = _ordered_unique(regime.key_drivers if regime is not None else [])[:3]
    macro_evidence = _top_evidence_by_filter(
        snapshot,
        lambda item: item.category.value
        in {"macro_series", "official_release", "market_proxy"}
        or bool(
            {channel.value for channel in item.spillover_channels}
            & {"rates", "usd", "liquidity", "commodities", "risk_sentiment"}
        ),
        limit=3,
    )
    evidence_text = _evidence_digest(macro_evidence)
    claim_text = _claim_digest(surviving_claims)
    parts = [regime_text]
    if drivers:
        parts.append("Key drivers: " + "; ".join(drivers) + ".")
    if evidence_text:
        parts.append("Evidence read-through: " + evidence_text)
    if claim_text:
        parts.append("Surviving debate claims: " + claim_text)
    return " ".join(parts)


def _geopolitical_summary(
    snapshot: Snapshot,
    consequence_trace: DebateConsequenceTrace,
) -> str:
    geopolitical_evidence = _top_evidence_by_filter(
        snapshot,
        lambda item: SpilloverChannel.GEOPOLITICS in item.spillover_channels
        or bool(
            {channel.value for channel in item.spillover_channels}
            & {"trade", "exports", "semiconductors", "commodities"}
        )
        or any(
            token in (item.title + " " + item.summary).lower()
            for token in (
                "geopolit",
                "sanction",
                "tariff",
                "trade",
                "conflict",
                "war",
                "semiconductor",
                "chip",
                "supply chain",
            )
        ),
        limit=4,
    )
    consequence_text = "; ".join(
        item.summary for item in consequence_trace.items if "geo" in item.type.lower()
    )
    evidence_text = _evidence_digest(geopolitical_evidence)
    if evidence_text and consequence_text:
        return (
            f"Geopolitical/trade issue summary: {evidence_text} "
            f"Consequence read-through: {consequence_text}"
        )
    if evidence_text:
        return f"Geopolitical/trade issue summary: {evidence_text}"
    return (
        "Geopolitical/trade issue summary: no high-confidence geopolitical shock "
        "dominated the frozen evidence; monitor trade, sanctions, energy, "
        "and semiconductor channels."
    )


def _debate_generated_summary(
    state: CommitteeState,
    debate_trace: DebateTrace,
    surviving_claims: list[Claim],
) -> str:
    pm_message = next(
        (
            message
            for message in reversed(debate_trace.messages)
            if message.phase.value == "pm_synthesis"
        ),
        None,
    )
    if state.house_view is not None:
        base = (
            f"Debate-generated synthesis: {state.house_view.us_view} "
            f"{state.house_view.kr_view} {state.house_view.spillover_interpretation}"
        )
    elif pm_message is not None:
        base = f"Debate-generated synthesis: {pm_message.text}"
    else:
        base = "Debate-generated synthesis: final PM synthesis is not available."
    if surviving_claims:
        base += f" The synthesis preserved {len(surviving_claims)} surviving claim(s)."
    return base


def _top_evidence_by_filter(
    snapshot: Snapshot,
    predicate: Any,
    *,
    limit: int,
) -> list[Evidence]:
    return sorted(
        [item for item in snapshot.evidence_items if predicate(item)],
        key=lambda item: (item.importance_score, item.source_quality_score, item.observed_at),
        reverse=True,
    )[:limit]


def _evidence_digest(items: list[Evidence]) -> str:
    return "; ".join(
        f"{item.title} — {item.summary}" for item in items if item.title and item.summary
    )


def _claim_digest(claims: list[Claim], *, limit: int = 4) -> str:
    return "; ".join(claim.thesis for claim in claims[:limit])


def _final_call_provenance(
    state: CommitteeState,
    debate_trace: DebateTrace,
    surviving_claims: list[Claim],
) -> FinalCallProvenance:
    metadata = state.session.metadata if state.session is not None else {}
    active_stages = [str(item) for item in metadata.get("llm_active_stages", [])]
    degraded_stages = [str(item) for item in metadata.get("llm_degraded_stages", [])]
    provider_by_stage = {
        str(key): str(value)
        for key, value in dict(metadata.get("llm_provider_by_stage", {})).items()
    }
    model_by_stage = {
        str(key): str(value)
        for key, value in dict(metadata.get("llm_model_by_stage", {})).items()
    }
    stage_failures = _coerce_stage_failure_map(metadata.get("llm_stage_failures", {}))
    debate_mode = str(metadata.get("debate_mode", "deterministic"))
    rollout_stage = metadata.get("llm_rollout_stage")
    if (
        debate_mode == "llm"
        and "pm_synthesis" in active_stages
        and "pm_synthesis" not in degraded_stages
    ):
        generation_mode = "llm_debate"
    elif debate_mode == "llm":
        generation_mode = "llm_degraded_deterministic_projection"
    else:
        generation_mode = "deterministic_projection"
    return FinalCallProvenance(
        generation_mode=generation_mode,
        generated_by_stage="pm_synthesis",
        debate_mode=debate_mode,
        llm_rollout_stage=str(rollout_stage) if rollout_stage is not None else None,
        source_message_ids=[message.id for message in debate_trace.messages],
        source_claim_ids=[claim.claim_id for claim in surviving_claims],
        llm_active_stages=active_stages,
        llm_degraded_stages=degraded_stages,
        llm_provider_by_stage=provider_by_stage,
        llm_model_by_stage=model_by_stage,
        llm_stage_failures=stage_failures,
    )


def _build_analyst_run_summaries(
    state: CommitteeState,
    debate_trace: DebateTrace,
) -> list[AnalystRunSummary]:
    metadata = state.session.metadata if state.session is not None else {}
    active_stages = {str(item) for item in metadata.get("llm_active_stages", [])}
    degraded_stages = {str(item) for item in metadata.get("llm_degraded_stages", [])}
    provider_by_stage = dict(metadata.get("llm_provider_by_stage", {}))
    model_by_stage = dict(metadata.get("llm_model_by_stage", {}))
    failures = dict(metadata.get("llm_stage_failures", {}))
    debate_mode = str(metadata.get("debate_mode", "deterministic"))
    runs: list[AnalystRunSummary] = []
    for message in debate_trace.messages:
        stage = _stage_for_phase(message.phase.value)
        degraded = stage in degraded_stages
        is_llm = debate_mode == "llm" and stage in active_stages and not degraded
        failure = failures.get(stage)
        degraded_reason = None
        if isinstance(failure, dict):
            degraded_reason = str(failure.get("reason_code") or failure.get("message") or "")
        runs.append(
            AnalystRunSummary(
                role=message.role,
                phase=message.phase,
                stage=stage,
                mode="llm" if is_llm else ("degraded" if degraded else "deterministic"),
                generation_mode=(
                    "llm" if is_llm else ("degraded" if degraded else "deterministic")
                ),
                status="degraded" if degraded else "completed",
                degraded=degraded,
                summary=message.text[:600],
                evidence_refs=message.evidence_refs[:6],
                message_id=message.id,
                provider=(
                    str(provider_by_stage.get(stage)) if provider_by_stage.get(stage) else None
                ),
                model=str(model_by_stage.get(stage)) if model_by_stage.get(stage) else None,
                degraded_reason=degraded_reason or None,
            )
        )
    return runs


def _stage_for_phase(phase: str) -> str:
    return {
        "macro_pre_read": "regime_brief",
        "opening_claims": "opening_claims",
        "moderator_selection": "moderator_selection",
        "attack_drafts": "attack_drafts",
        "rebuttals": "rebuttals",
        "risk_review": "risk_review",
        "arbitration": "arbitration",
        "pm_challenger_pass": "pm_challenger_pass",
        "pm_synthesis": "pm_synthesis",
    }.get(phase, phase)


def _coerce_stage_failure_map(value: object) -> dict[str, dict[str, Any]]:
    if not isinstance(value, dict):
        return {}
    failures: dict[str, dict[str, Any]] = {}
    for key, payload in value.items():
        if isinstance(payload, dict):
            failures[str(key)] = {
                str(item_key): item_value for item_key, item_value in payload.items()
            }
        else:
            failures[str(key)] = {"message": str(payload)}
    return failures


def _build_linked_evidence_cards(
    snapshot: Snapshot,
    evidence_refs: list[str],
    *,
    limit: int,
) -> list[LinkedEvidenceCard]:
    evidence_by_id = {item.evidence_id: item for item in snapshot.evidence_items}
    cards: list[LinkedEvidenceCard] = []
    for ref in evidence_refs:
        item = evidence_by_id.get(ref)
        if item is None:
            continue
        cards.append(
            LinkedEvidenceCard(
                evidence_id=item.evidence_id,
                title=item.title,
                provider=item.provider,
                source_family=item.source_family,
                observed_at=item.observed_at,
                published_at=item.published_at,
                country_scope=item.country_scope.value,
                country_name=COUNTRY_METADATA.get(
                    item.country_scope.value,
                    (item.country_scope.value.upper(), "", 0, 0),
                )[0],
                url=item.source_url,
                freshness=_freshness_label(item.observed_at),
                summary=item.summary,
            )
        )
        if len(cards) >= limit:
            break
    return cards


def _build_country_analyst_briefs(
    snapshot: Snapshot,
    consequence_trace: DebateConsequenceTrace,
) -> list[Any]:
    from warroom.models.session import CountryAnalystBrief

    visibility = _country_visibility(snapshot)
    cards: list[CountryAnalystBrief] = []
    for code in [
        CountryScope.US.value,
        CountryScope.KR.value,
        CountryScope.EU.value,
        CountryScope.JP.value,
        CountryScope.CN.value,
    ]:
        rule = visibility.get(code)
        if rule is None or rule["visibility"] == "hidden":
            continue
        refs = _country_news_refs(snapshot, code)
        if not refs:
            refs = _ordered_unique(
                [
                    ref
                    for item in consequence_trace.items
                    if code in item.affected_countries
                    for ref in item.evidence_refs
                ]
            )[:3]
        country_name = COUNTRY_METADATA[code][0]
        cards.append(
            CountryAnalystBrief(
                country_code=code,
                country_name=country_name,
                analyst_label=f"{country_name} analyst",
                visibility=str(rule["visibility"]),
                degraded=bool(rule["degraded"]),
                degraded_reason=rule["reason"] if isinstance(rule["reason"], str) else None,
                summary=(
                    f"{country_name} evidence is linked to the final call."
                    if refs
                    else (
                        f"{country_name} analyst remains visible, "
                        "but country-relevant news evidence is degraded."
                    )
                ),
                evidence_refs=refs,
                evidence_cards=_build_linked_evidence_cards(snapshot, refs, limit=3),
            )
        )
    return cards


def _country_visibility(snapshot: Snapshot) -> dict[str, dict[str, object]]:
    coverage = snapshot.metadata.get("country_news_coverage")
    if isinstance(coverage, dict):
        return {str(k): dict(v) for k, v in coverage.items() if isinstance(v, dict)}
    result: dict[str, dict[str, object]] = {}
    for scope in [
        CountryScope.US,
        CountryScope.KR,
        CountryScope.EU,
        CountryScope.JP,
        CountryScope.CN,
    ]:
        refs = _country_news_refs(snapshot, scope.value)
        mandatory = scope in {CountryScope.US, CountryScope.KR}
        result[scope.value] = {
            "visibility": "visible" if mandatory or refs else "hidden",
            "degraded": mandatory and not refs,
            "reason": None if refs else "missing_country_relevant_news",
            "news_count": len(refs),
        }
    return result


def _country_news_refs(snapshot: Snapshot, code: str) -> list[str]:
    return [
        item.evidence_id
        for item in sorted(
            snapshot.evidence_items,
            key=lambda item: (item.importance_score, item.observed_at),
            reverse=True,
        )
        if item.country_scope.value == code and item.category.value in {"news", "x_post"}
    ][:5]


def _top_risk_notes(state: CommitteeState) -> list[str]:
    review = state.risk_review
    if review is None:
        return ["리스크 검토가 제한적입니다. 증거 카드와 토론 추적을 함께 확인하세요."]
    notes = [
        *review.top_portfolio_risks,
        *review.top_breakpoints,
        *review.top_correlation_shocks,
        *review.top_liquidity_or_funding_risks,
        *review.top_policy_surprise_risks,
        *review.guardrail_notes,
    ]
    return _ordered_unique(notes)[:5] or ["중대한 추가 리스크는 제한적으로 식별되었습니다."]


def _korean_final_call(
    macro_summary: str,
    geopolitical_summary: str,
    debate_summary: str,
    top_risks: list[str],
    confidence: float,
    generation_mode: str,
    changed_aspects: list[str],
) -> str:
    confidence_pct = round(confidence * 100)
    risk_text = "; ".join(top_risks[:3]) if top_risks else "추가 리스크 신호는 제한적입니다."
    delta_text = (
        " 이전 세션 대비 변화: " + ", ".join(changed_aspects) + "."
        if changed_aspects
        else ""
    )
    return (
        f"최종 콜({generation_mode}): 토론에서 생존한 주장과 고정 증거를 기준으로 "
        f"{confidence_pct}% 신뢰도의 하우스 뷰를 제시합니다. "
        f"매크로 요약: {macro_summary} "
        f"지정학/무역 요약: {geopolitical_summary} "
        f"토론 결론: {debate_summary} "
        f"핵심 리스크: {risk_text}.{delta_text}"
    )


def _ensure_korean_prefix(label: str, text: str) -> str:
    return text if text.startswith(label) else f"{label}: {text}"


def _freshness_label(observed_at: Any) -> str:
    try:
        from datetime import UTC, datetime
        hours = (datetime.now(UTC) - observed_at).total_seconds() / 3600
    except Exception:
        return "unknown"
    if hours < 24:
        return "fresh"
    if hours < 72:
        return "recent"
    return "stale"


def _relationship_category(channels: list[str], relation_type: str) -> str:
    channel_set = set(channels)
    if "geopolitics" in channel_set:
        return "tension_conflict"
    if "semiconductors" in channel_set:
        return "competition"
    if channel_set & {"trade", "exports", "rates", "usd", "liquidity", "commodities"}:
        return "economy_trade"
    if "alliance" in relation_type.lower():
        return "alliance_cooperation"
    return "tension_conflict"
