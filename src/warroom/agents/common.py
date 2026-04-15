"""Small shared helpers for deterministic debate-agent nodes."""

from __future__ import annotations

from dataclasses import dataclass

from warroom.models.claim import Claim
from warroom.models.enums import AssetScope, CountryScope, PacketBucket, RoleId, Stance
from warroom.models.evidence import Evidence
from warroom.models.session import PacketSufficiency, Snapshot


@dataclass(frozen=True)
class ManagerProfile:
    role_id: RoleId
    asset_scope: AssetScope
    country_scope: CountryScope
    packets: tuple[PacketBucket, ...]
    default_stance: Stance
    thesis_subject: str


MANAGER_PROFILES: dict[RoleId, ManagerProfile] = {
    RoleId.US_EQUITY_MANAGER: ManagerProfile(
        RoleId.US_EQUITY_MANAGER,
        AssetScope.US_EQUITIES,
        CountryScope.US,
        (PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        Stance.BULLISH,
        "U.S. equities",
    ),
    RoleId.US_GROWTH_TECH_MANAGER: ManagerProfile(
        RoleId.US_GROWTH_TECH_MANAGER,
        AssetScope.US_GROWTH_TECH,
        CountryScope.US,
        (PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        Stance.NEUTRAL,
        "long-duration growth and tech",
    ),
    RoleId.US_RATES_MANAGER: ManagerProfile(
        RoleId.US_RATES_MANAGER,
        AssetScope.US_RATES,
        CountryScope.US,
        (PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        Stance.FLATTENING,
        "U.S. rates",
    ),
    RoleId.KOREA_EQUITY_MANAGER: ManagerProfile(
        RoleId.KOREA_EQUITY_MANAGER,
        AssetScope.KR_EQUITIES,
        CountryScope.KR,
        (PacketBucket.KR, PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        Stance.NEUTRAL,
        "Korea equities",
    ),
    RoleId.KOREA_RATES_FX_MANAGER: ManagerProfile(
        RoleId.KOREA_RATES_FX_MANAGER,
        AssetScope.KR_RATES_FX,
        CountryScope.KR,
        (PacketBucket.KR, PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        Stance.TIGHTENING,
        "Korea rates and FX",
    ),
    RoleId.REAL_ASSETS_MANAGER: ManagerProfile(
        RoleId.REAL_ASSETS_MANAGER,
        AssetScope.REAL_ASSETS,
        CountryScope.GLOBAL,
        (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        Stance.NEUTRAL,
        "real assets",
    ),
    RoleId.EM_SPILLOVER_MANAGER: ManagerProfile(
        RoleId.EM_SPILLOVER_MANAGER,
        AssetScope.EM_SPILLOVER,
        CountryScope.GLOBAL,
        (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        Stance.NEUTRAL,
        "EM spillover",
    ),
}


def evidence_by_id(snapshot: Snapshot) -> dict[str, Evidence]:
    return {item.evidence_id: item for item in snapshot.evidence_items}


def packet_evidence_ids(snapshot: Snapshot, buckets: tuple[PacketBucket, ...]) -> list[str]:
    seen: set[str] = set()
    ids: list[str] = []
    for packet in snapshot.packets:
        if packet.bucket not in buckets:
            continue
        for evidence_id in packet.evidence_ids:
            if evidence_id not in seen:
                ids.append(evidence_id)
                seen.add(evidence_id)
    if len(ids) >= 2:
        return ids

    for item in snapshot.evidence_items:
        if item.evidence_id not in seen:
            ids.append(item.evidence_id)
            seen.add(item.evidence_id)
        if len(ids) >= 2:
            break
    return ids


def top_evidence_ids(
    snapshot: Snapshot,
    buckets: tuple[PacketBucket, ...],
    *,
    limit: int = 2,
) -> list[str]:
    ids = packet_evidence_ids(snapshot, buckets)
    evidence = evidence_by_id(snapshot)

    def score_tuple(evidence_id: str) -> tuple[float, float, str]:
        item = evidence.get(evidence_id)
        if item is None:
            return (0.0, 0.0, evidence_id)
        return (-item.importance_score, -item.source_quality_score, evidence_id)

    ordered = sorted(ids, key=score_tuple)
    return ordered[:limit]


def packet_is_sufficient(snapshot: Snapshot, bucket: PacketBucket) -> bool:
    sufficiency: PacketSufficiency | None = snapshot.packet_sufficiency.get(bucket)
    return sufficiency is not None and sufficiency.is_sufficient


def required_packets_present(snapshot: Snapshot, profile: ManagerProfile) -> bool:
    return all(packet_is_sufficient(snapshot, bucket) for bucket in profile.packets)


def claim_sort_key(claim: Claim) -> tuple[str, str]:
    return (claim.manager_id.value, claim.claim_id)
