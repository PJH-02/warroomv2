"""Risk Manager critic pass."""

from __future__ import annotations

from typing import Protocol

from warroom.agents.moderator import challenge_priority
from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import RoleId, RuntimePhase
from warroom.models.rebuttal import Rebuttal
from warroom.models.session import RiskReview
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


def build_risk_review(
    session_id: str,
    claims: list[Claim],
    attacks: list[Attack],
    rebuttals: list[Rebuttal],
) -> RiskReview:
    """Review high-priority and unresolved exposures without adding evidence."""

    priorities = {claim.claim_id: challenge_priority(claim, claims) for claim in claims}
    reviewed_claim_ids = [
        claim_id for claim_id, priority in sorted(priorities.items()) if priority >= 0.60
    ][:10]
    attacked_ids = sorted({attack.target_claim_id for attack in attacks})
    rebutted_ids = sorted({rebuttal.target_claim_id for rebuttal in rebuttals})
    return RiskReview(
        review_id=f"{session_id}:risk-review",
        session_id=session_id,
        top_portfolio_risks=[f"High-priority claims under review: {', '.join(reviewed_claim_ids)}"],
        top_breakpoints=["Rates or USD repricing can break cross-market conclusions."],
        top_correlation_shocks=["Equity-rate correlation can flip during liquidity stress."],
        top_liquidity_or_funding_risks=["KRW and dollar funding stress may amplify spillover."],
        top_policy_surprise_risks=[
            "Central-bank or fiscal surprise can invalidate stale confidence."
        ],
        guardrail_notes=[
            f"Attacked claims: {', '.join(attacked_ids)}",
            f"Rebutted claims: {', '.join(rebutted_ids)}",
        ],
    )


def build_risk_review_with_llm(
    session_id: str,
    claims: list[Claim],
    attacks: list[Attack],
    rebuttals: list[Rebuttal],
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> RiskReview:
    """Build risk review via LLM using typed artifacts only."""

    priorities = {claim.claim_id: challenge_priority(claim, claims) for claim in claims}
    reviewed_claim_ids = [
        claim_id for claim_id, priority in sorted(priorities.items()) if priority >= 0.60
    ][:10]
    attacked_ids = sorted({attack.target_claim_id for attack in attacks})
    rebutted_ids = sorted({rebuttal.target_claim_id for rebuttal in rebuttals})
    bundle = compose_prompt(
        RoleId.RISK_MANAGER,
        PromptContext(
            session_id=session_id,
            room_id="macro-room",
            phase=RuntimePhase.RISK_REVIEW,
            snapshot_id=f"{session_id}:snapshot",
        ),
        (
            "Return JSON only for the RiskReview schema. "
            "Stay grounded in typed claims, attacks, rebuttals, and evidence refs.\n\n"
            f"Reviewed claim ids: {', '.join(reviewed_claim_ids)}\n"
            f"Attacked claim ids: {', '.join(attacked_ids)}\n"
            f"Rebutted claim ids: {', '.join(rebutted_ids)}"
        ),
    )
    router = model_router or ModelRouter()
    result = complete_structured_output(
        bundle.text,
        RiskReview,
        lambda tier, prompt: llm_client.generate_text(
            prompt,
            tier=tier,
            system_instruction="Return JSON only.",
        ).text,
        initial_tier=router.tier_for_phase(RuntimePhase.RISK_REVIEW),
        escalation_tier=ModelTier.SYNTHESIS,
    )
    return result.value.model_copy(
        update={
            "review_id": f"{session_id}:risk-review",
            "session_id": session_id,
        }
    )
