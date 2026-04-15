"""Rebuttal node."""

from __future__ import annotations

from collections import defaultdict
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import ClaimAction, RuntimePhase
from warroom.models.rebuttal import Rebuttal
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


class RebuttalList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    rebuttals: list[Rebuttal] = Field(min_length=1)


def build_rebuttals(claims: list[Claim], attacks: list[Attack]) -> list[Rebuttal]:
    """Build deterministic rebuttals routed to original claim authors."""

    attacks_by_claim: dict[str, list[Attack]] = defaultdict(list)
    for attack in attacks:
        attacks_by_claim[attack.target_claim_id].append(attack)

    claim_by_id = {claim.claim_id: claim for claim in claims}
    rebuttals: list[Rebuttal] = []
    for claim_id in sorted(attacks_by_claim):
        claim = claim_by_id[claim_id]
        claim_attacks = attacks_by_claim[claim_id]
        max_severity = max(attack.severity for attack in claim_attacks)
        if max_severity >= 0.75:
            action = ClaimAction.REDUCE_CONFIDENCE
        elif max_severity >= 0.55:
            action = ClaimAction.NARROW_SCOPE
        else:
            action = ClaimAction.KEEP
        revised_confidence = round(max(0.0, claim.confidence - (max_severity * 0.15)), 4)
        evidence_ids = sorted({ref for attack in claim_attacks for ref in attack.evidence_ids})
        rebuttals.append(
            Rebuttal(
                rebuttal_id=f"rebuttal-{len(rebuttals) + 1}",
                target_claim_id=claim_id,
                rebuttal_text=(
                    "Original author responds within the allowed action set and keeps refs "
                    "inspectable."
                ),
                evidence_ids=evidence_ids,
                revised_confidence=revised_confidence,
                resulting_action=action,
            )
        )
    return rebuttals


def build_rebuttals_with_llm(
    claims: list[Claim],
    attacks: list[Attack],
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> list[Rebuttal]:
    """Build rebuttals via LLM, one per attacked claim."""

    attacks_by_claim: dict[str, list[Attack]] = defaultdict(list)
    for attack in attacks:
        attacks_by_claim[attack.target_claim_id].append(attack)

    claim_by_id = {claim.claim_id: claim for claim in claims}
    router = model_router or ModelRouter()
    rebuttals: list[Rebuttal] = []
    for index, claim_id in enumerate(sorted(attacks_by_claim), start=1):
        claim = claim_by_id[claim_id]
        claim_attacks = attacks_by_claim[claim_id]
        evidence_ids = sorted({ref for attack in claim_attacks for ref in attack.evidence_ids})
        prompt = compose_prompt(
            claim.manager_id,
            PromptContext(
                session_id=claim.session_id,
                room_id="macro-room",
                phase=RuntimePhase.REBUTTALS,
                snapshot_id=f"{claim.session_id}:snapshot",
            ),
            (
                "Return JSON only for the RebuttalList schema with exactly one rebuttal. "
                "Use only provided evidence refs and allowed claim actions.\n\n"
                f"Target claim id: {claim.claim_id}\n"
                f"Target thesis: {claim.thesis}\n"
                f"Allowed evidence refs: {', '.join(evidence_ids)}"
            ),
        )
        result = complete_structured_output(
            prompt.text,
            RebuttalList,
            lambda tier, user_prompt: llm_client.generate_text(
                user_prompt,
                tier=tier,
                system_instruction="Return JSON only.",
            ).text,
            initial_tier=router.tier_for_phase(RuntimePhase.REBUTTALS),
            escalation_tier=ModelTier.SYNTHESIS,
        )
        rebuttal = result.value.rebuttals[0]
        if not set(rebuttal.evidence_ids).issubset(set(evidence_ids)):
            raise ValueError("LLM rebuttal referenced evidence outside the allowed attack refs")
        rebuttals.append(
            rebuttal.model_copy(
                update={
                    "rebuttal_id": f"rebuttal-{index}",
                    "target_claim_id": claim_id,
                }
            )
        )
    return rebuttals
