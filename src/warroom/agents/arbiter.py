"""Arbiter verdict node."""

from __future__ import annotations

from collections import defaultdict
from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import ClaimAction, CountryScope, RoleId, RuntimePhase, VerdictOutcome
from warroom.models.rebuttal import Rebuttal
from warroom.models.session import RiskReview, Verdict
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


class VerdictList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    verdicts: list[Verdict] = Field(min_length=1)


def build_verdicts(
    claims: list[Claim],
    attacks: list[Attack],
    rebuttals: list[Rebuttal],
    risk_review: RiskReview,
) -> list[Verdict]:
    """Assign one evidence-bounded verdict per claim."""

    _ = risk_review
    attacks_by_claim: dict[str, list[Attack]] = defaultdict(list)
    for attack in attacks:
        attacks_by_claim[attack.target_claim_id].append(attack)
    rebuttal_by_claim = {rebuttal.target_claim_id: rebuttal for rebuttal in rebuttals}

    verdicts: list[Verdict] = []
    for claim in sorted(claims, key=lambda item: item.claim_id):
        rebuttal = rebuttal_by_claim.get(claim.claim_id)
        claim_attacks = attacks_by_claim[claim.claim_id]
        invalid_reason = _invalid_reason(claim, rebuttal)
        if invalid_reason:
            outcome = VerdictOutcome.REJECTED
            rationale = invalid_reason
        elif rebuttal and rebuttal.resulting_action in {
            ClaimAction.REDUCE_CONFIDENCE,
            ClaimAction.NARROW_SCOPE,
        }:
            outcome = VerdictOutcome.WEAKENED
            rationale = "Rebuttal narrowed or reduced confidence after challenge."
        elif claim_attacks and max(attack.severity for attack in claim_attacks) >= 0.8:
            outcome = VerdictOutcome.UNRESOLVED
            rationale = "Severe challenge remains unresolved after rebuttal."
        else:
            outcome = VerdictOutcome.ACCEPTED
            rationale = "Typed claim survives evidence-bounded arbitration."
        verdicts.append(
            Verdict(
                verdict_id=f"verdict-{len(verdicts) + 1}",
                claim_id=claim.claim_id,
                verdict=outcome,
                rationale=rationale,
                evidence_ids=claim.support_evidence_ids,
            )
        )
    return verdicts


def build_verdicts_with_llm(
    claims: list[Claim],
    attacks: list[Attack],
    rebuttals: list[Rebuttal],
    risk_review: RiskReview,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> list[Verdict]:
    """Assign one evidence-bounded verdict per claim via LLM."""

    _ = risk_review
    attacks_by_claim: dict[str, list[Attack]] = defaultdict(list)
    for attack in attacks:
        attacks_by_claim[attack.target_claim_id].append(attack)
    rebuttal_by_claim = {rebuttal.target_claim_id: rebuttal for rebuttal in rebuttals}
    router = model_router or ModelRouter()
    verdicts: list[Verdict] = []
    for index, claim in enumerate(sorted(claims, key=lambda item: item.claim_id), start=1):
        rebuttal = rebuttal_by_claim.get(claim.claim_id)
        invalid_reason = _invalid_reason(claim, rebuttal)
        if invalid_reason:
            verdicts.append(
                Verdict(
                    verdict_id=f"verdict-{index}",
                    claim_id=claim.claim_id,
                    verdict=VerdictOutcome.REJECTED,
                    rationale=invalid_reason,
                    evidence_ids=claim.support_evidence_ids,
                )
            )
            continue
        claim_attacks = attacks_by_claim[claim.claim_id]
        attack_ids = ", ".join(attack.attack_id for attack in claim_attacks)
        prompt = compose_prompt(
            RoleId.ARBITER,
            PromptContext(
                session_id=claim.session_id,
                room_id="macro-room",
                phase=RuntimePhase.ARBITRATION,
                snapshot_id=f"{claim.session_id}:snapshot",
            ),
            (
                "Return JSON only for the VerdictList schema with exactly one verdict. "
                "Use only the provided claim, attacks, rebuttal, risk review, "
                "and evidence refs.\n\n"
                f"Claim id: {claim.claim_id}\n"
                f"Claim thesis: {claim.thesis}\n"
                f"Claim evidence refs: {', '.join(claim.support_evidence_ids)}\n"
                f"Attack ids: {attack_ids or 'none'}\n"
                f"Rebuttal action: {rebuttal.resulting_action.value if rebuttal else 'none'}\n"
                f"Risk notes: {'; '.join(risk_review.guardrail_notes)}"
            ),
        )
        result = complete_structured_output(
            prompt.text,
            VerdictList,
            lambda tier, user_prompt: llm_client.generate_text(
                user_prompt,
                tier=tier,
                system_instruction="Return JSON only.",
            ).text,
            initial_tier=router.tier_for_phase(RuntimePhase.ARBITRATION),
            escalation_tier=ModelTier.SYNTHESIS,
        )
        verdict = result.value.verdicts[0]
        if not set(verdict.evidence_ids).issubset(set(claim.support_evidence_ids)):
            raise ValueError("LLM verdict referenced evidence outside the claim support refs")
        verdicts.append(
            verdict.model_copy(
                update={
                    "verdict_id": f"verdict-{index}",
                    "claim_id": claim.claim_id,
                }
            )
        )
    return verdicts


def _invalid_reason(claim: Claim, rebuttal: Rebuttal | None) -> str | None:
    if len(claim.support_evidence_ids) < 2:
        return "Rejected: fewer than two support evidence refs."
    if not claim.required_packets_present:
        return "Rejected: required packets were not present."
    if claim.country_scope is CountryScope.KR and not claim.us_spillover_reasoning:
        return "Rejected: Korea claim lacks U.S. spillover reasoning."
    if rebuttal and rebuttal.resulting_action is ClaimAction.WITHDRAW:
        return "Rejected: claim was withdrawn during rebuttal."
    return None
