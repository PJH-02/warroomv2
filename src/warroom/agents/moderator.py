"""Deterministic moderator challenge-selection logic."""

from __future__ import annotations

from collections import Counter
from typing import cast

from warroom.agents.common import MANAGER_PROFILES
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, RoleId
from warroom.models.session import ChallengeAssignment

ATTACKER_ROTATION: tuple[RoleId, ...] = tuple(MANAGER_PROFILES)


def challenge_priority(claim: Claim, claims: list[Claim]) -> float:
    """Score challenge priority from typed claim fields only."""

    same_asset = [item for item in claims if item.asset_scope is claim.asset_scope]
    same_stance = [item for item in same_asset if item.stance is claim.stance]
    consensus_score = len(same_stance) / max(len(same_asset), 1)
    evidence_breadth = min(len(claim.support_evidence_ids) / 4.0, 1.0)
    fragility_prior = 1.0 - evidence_breadth
    impact_score = 0.75 if claim.country_scope is CountryScope.KR else 0.65
    priority = (
        (0.35 * claim.confidence)
        + (0.25 * impact_score)
        + (0.20 * consensus_score)
        + (0.20 * fragility_prior)
    )
    return cast(float, round(min(priority, 1.0), 4))


def select_challenges(
    claims: list[Claim],
    *,
    attack_budget: int = 10,
    per_manager_cap: int = 2,
) -> list[ChallengeAssignment]:
    """Select challenge assignments with deterministic budget and cap rules."""

    if attack_budget < 1:
        return []

    priority_by_id = {claim.claim_id: challenge_priority(claim, claims) for claim in claims}
    ordered_claims = sorted(
        claims,
        key=lambda claim: (
            claim.country_scope is not CountryScope.KR,
            -priority_by_id[claim.claim_id],
            claim.manager_id.value,
            claim.claim_id,
        ),
    )
    outgoing = Counter[RoleId]()
    incoming = Counter[str]()
    assignments: list[ChallengeAssignment] = []

    for claim in ordered_claims:
        if len(assignments) >= attack_budget:
            break
        for attacker in ATTACKER_ROTATION:
            if attacker is claim.manager_id:
                continue
            if outgoing[attacker] >= per_manager_cap or incoming[claim.claim_id] >= 2:
                continue
            assignments.append(
                ChallengeAssignment(
                    assignment_id=f"assignment-{len(assignments) + 1}",
                    target_claim_id=claim.claim_id,
                    attacker_manager_id=attacker,
                    target_manager_id=claim.manager_id,
                    challenge_priority=priority_by_id[claim.claim_id],
                    required_attack_angle="test evidence breadth and spillover linkage",
                )
            )
            outgoing[attacker] += 1
            incoming[claim.claim_id] += 1
            break
    return assignments
