"""Attack draft node."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import RuntimePhase
from warroom.models.session import ChallengeAssignment, Snapshot
from warroom.prompts.loader import PromptContext, compose_prompt


class TextGenerationClient(Protocol):
    def generate_text(
        self,
        prompt: str,
        *,
        tier: ModelTier = ModelTier.LOW_COST,
        system_instruction: str | None = None,
        response_mime_type: str = "application/json",
    ) -> LLMResponse: ...


class AttackList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    attacks: list[Attack] = Field(min_length=1)


def build_attacks(
    assignments: list[ChallengeAssignment],
    claims: list[Claim],
    snapshot: Snapshot,
) -> list[Attack]:
    """Draft one cited attack for each fixed assignment."""

    claim_by_id = {claim.claim_id: claim for claim in claims}
    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}
    attacks: list[Attack] = []
    for assignment in assignments:
        claim = claim_by_id[assignment.target_claim_id]
        evidence_ids = [ref for ref in claim.support_evidence_ids if ref in snapshot_refs]
        if not evidence_ids:
            raise ValueError(f"attack target {claim.claim_id} has no snapshot evidence refs")
        attacks.append(
            Attack(
                attack_id=f"attack-{len(attacks) + 1}",
                attacker_manager_id=assignment.attacker_manager_id,
                target_claim_id=claim.claim_id,
                attack_type=assignment.required_attack_angle or "evidence_challenge",
                attack_text=(
                    "Challenge whether the cited evidence fully supports the thesis and whether "
                    "spillover transmission is explicit enough."
                ),
                evidence_ids=evidence_ids[:2],
                severity=min(1.0, max(0.1, assignment.challenge_priority)),
            )
        )
    return attacks


def build_attacks_with_llm(
    assignments: list[ChallengeAssignment],
    claims: list[Claim],
    snapshot: Snapshot,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> list[Attack]:
    """Draft one cited attack per assignment via LLM."""

    claim_by_id = {claim.claim_id: claim for claim in claims}
    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}
    router = model_router or ModelRouter()
    attacks: list[Attack] = []
    for index, assignment in enumerate(assignments, start=1):
        claim = claim_by_id[assignment.target_claim_id]
        evidence_ids = [ref for ref in claim.support_evidence_ids if ref in snapshot_refs]
        if not evidence_ids:
            raise ValueError(f"attack target {claim.claim_id} has no snapshot evidence refs")
        prompt = compose_prompt(
            assignment.attacker_manager_id,
            PromptContext(
                session_id=snapshot.session_id,
                room_id="macro-room",
                phase=RuntimePhase.ATTACK_DRAFTS,
                snapshot_id=snapshot.snapshot_id,
            ),
            (
                "Return JSON only for the AttackList schema with exactly one attack. "
                "Use only provided evidence refs.\n\n"
                f"Target claim id: {claim.claim_id}\n"
                f"Target thesis: {claim.thesis}\n"
                f"Attack angle: {assignment.required_attack_angle or 'evidence_challenge'}\n"
                f"Allowed evidence refs: {', '.join(evidence_ids[:2])}"
            ),
        )
        result = complete_structured_output(
            prompt.text,
            AttackList,
            lambda tier, user_prompt: llm_client.generate_text(
                user_prompt,
                tier=tier,
                system_instruction="Return JSON only.",
            ).text,
            initial_tier=router.tier_for_phase(RuntimePhase.ATTACK_DRAFTS),
            escalation_tier=ModelTier.SYNTHESIS,
        )
        attack = result.value.attacks[0]
        if not set(attack.evidence_ids).issubset(snapshot_refs):
            raise ValueError("LLM attack referenced evidence outside the frozen snapshot")
        attacks.append(
            attack.model_copy(
                update={
                    "attack_id": f"attack-{index}",
                    "attacker_manager_id": assignment.attacker_manager_id,
                    "target_claim_id": claim.claim_id,
                    "attack_type": assignment.required_attack_angle or attack.attack_type,
                    "severity": min(1.0, max(0.1, assignment.challenge_priority)),
                }
            )
        )
    return attacks
