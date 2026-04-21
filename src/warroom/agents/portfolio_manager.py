"""Portfolio Manager challenger and synthesis node."""

from __future__ import annotations

from typing import Protocol

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, RoleId, RuntimePhase, VerdictOutcome
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import HouseView, RiskReview, Verdict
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


def build_pm_challenger_pass(verdicts: list[Verdict], risk_review: RiskReview) -> list[str]:
    """Keep the PM critic pass distinct from final synthesis."""

    challenged = [
        verdict.claim_id
        for verdict in verdicts
        if verdict.verdict is not VerdictOutcome.ACCEPTED
    ]
    notes = ["PM challenger pass reviewed verdicts before final synthesis."]
    if challenged:
        notes.append("Non-accepted claims preserved as dissent: " + ", ".join(challenged))
    notes.extend(risk_review.guardrail_notes[:2])
    return notes


def build_house_view(
    session_id: str,
    claims: list[Claim],
    verdicts: list[Verdict],
    risk_review: RiskReview,
    regime_brief: RegimeBrief,
    challenger_notes: list[str],
) -> HouseView:
    """Synthesize a final view from debate artifacts only."""

    verdict_by_claim = {verdict.claim_id: verdict for verdict in verdicts}
    surviving = [
        claim
        for claim in claims
        if verdict_by_claim.get(claim.claim_id)
        and verdict_by_claim[claim.claim_id].verdict
        in {VerdictOutcome.ACCEPTED, VerdictOutcome.WEAKENED}
    ]
    us_claims = [claim.thesis for claim in surviving if claim.country_scope is CountryScope.US]
    kr_claims = [claim.thesis for claim in surviving if claim.country_scope is CountryScope.KR]
    return HouseView(
        session_id=session_id,
        us_view="U.S. base case anchors on: " + (" ".join(us_claims) if us_claims else "No dominant U.S. macro signals."),
        kr_view="Korea base case anchors on: " + (" ".join(kr_claims) if kr_claims else "No dominant Korea macro signals."),
        spillover_interpretation=regime_brief.spillover_summary,
        dissent=[
            *challenger_notes,
            *risk_review.guardrail_notes,
            *[
                verdict.rationale
                for verdict in verdicts
                if verdict.verdict in {VerdictOutcome.UNRESOLVED, VerdictOutcome.REJECTED}
            ],
        ],
    )


def build_house_view_with_llm(
    session_id: str,
    claims: list[Claim],
    verdicts: list[Verdict],
    risk_review: RiskReview,
    regime_brief: RegimeBrief,
    challenger_notes: list[str],
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> HouseView:
    """Synthesize final house view via LLM using debate artifacts only."""

    verdict_by_claim = {verdict.claim_id: verdict for verdict in verdicts}
    surviving = [
        claim
        for claim in claims
        if verdict_by_claim.get(claim.claim_id)
        and verdict_by_claim[claim.claim_id].verdict
        in {VerdictOutcome.ACCEPTED, VerdictOutcome.WEAKENED}
    ]
    prompt = compose_prompt(
        RoleId.PORTFOLIO_MANAGER,
        PromptContext(
            session_id=session_id,
            room_id="macro-room",
            phase=RuntimePhase.PM_SYNTHESIS,
            snapshot_id=f"{session_id}:snapshot",
        ),
        (
            "Return JSON only for the HouseView schema. "
            "Use only surviving claims, challenger notes, risk review, and regime brief.\n\n"
            f"Surviving claim ids: {', '.join(claim.claim_id for claim in surviving) or 'none'}\n"
            f"Regime brief: {regime_brief.summary}\n"
            f"Risk notes: {'; '.join(risk_review.guardrail_notes)}\n"
            f"Challenger notes: {'; '.join(challenger_notes)}"
        ),
    )
    router = model_router or ModelRouter()
    result = complete_structured_output(
        prompt.text,
        HouseView,
        lambda tier, user_prompt: llm_client.generate_text(
            user_prompt,
            tier=tier,
            system_instruction="Return JSON only.",
        ).text,
        initial_tier=router.tier_for_phase(RuntimePhase.PM_SYNTHESIS),
        escalation_tier=ModelTier.SYNTHESIS,
    )
    return result.value.model_copy(update={"session_id": session_id})
