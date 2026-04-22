"""Portfolio Manager challenger and synthesis node."""

from __future__ import annotations

from typing import Protocol

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, RoleId, RuntimePhase, VerdictOutcome
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import HouseView, RiskReview, Snapshot, Verdict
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
        us_view="U.S. base case anchors on: "
        + (" ".join(us_claims) if us_claims else "No dominant U.S. macro signals."),
        kr_view="Korea base case anchors on: "
        + (" ".join(kr_claims) if kr_claims else "No dominant Korea macro signals."),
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
    snapshot: Snapshot | None = None,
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
    evidence_items = snapshot.evidence_items if snapshot is not None else []
    evidence_by_id = {item.evidence_id: item for item in evidence_items}
    surviving_ids = {claim.claim_id for claim in surviving}
    claim_details = []
    for claim in claims:
        verdict = verdict_by_claim.get(claim.claim_id)
        survival_status = "surviving" if claim.claim_id in surviving_ids else "not_surviving"
        evidence_lines = []
        for evidence_id in claim.support_evidence_ids:
            evidence = evidence_by_id.get(evidence_id)
            if evidence is None:
                evidence_lines.append(evidence_id)
                continue
            evidence_lines.append(f"{evidence_id}: {evidence.title} | {evidence.summary}")
        claim_details.append(
            "\n".join(
                [
                    f"- claim_id: {claim.claim_id}",
                    f"  survival_status: {survival_status}",
                    f"  thesis: {claim.thesis}",
                    f"  country_asset: {claim.country_scope.value}/{claim.asset_scope.value}",
                    f"  stance_confidence: {claim.stance.value}/{claim.confidence}",
                    "  expected_counterarguments: "
                    + ("; ".join(claim.expected_counterarguments) or "none"),
                    f"  evidence: {'; '.join(evidence_lines) or 'none'}",
                    f"  verdict: {verdict.verdict.value if verdict is not None else 'none'}",
                    f"  verdict_rationale: {verdict.rationale if verdict is not None else 'none'}",
                ]
            )
        )
    risk_lines = [
        "top_portfolio_risks: " + "; ".join(risk_review.top_portfolio_risks),
        "top_breakpoints: " + "; ".join(risk_review.top_breakpoints),
        "top_correlation_shocks: " + "; ".join(risk_review.top_correlation_shocks),
        "top_liquidity_or_funding_risks: "
        + "; ".join(risk_review.top_liquidity_or_funding_risks),
        "top_policy_surprise_risks: " + "; ".join(risk_review.top_policy_surprise_risks),
        "guardrail_notes: " + "; ".join(risk_review.guardrail_notes),
    ]
    issue_hints = _evidence_issue_hints(
        claims,
        risk_review,
        regime_brief,
        evidence_by_id,
    )
    evidence_inventory = _evidence_inventory(evidence_by_id)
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
            f"Regime drivers: {'; '.join(regime_brief.key_drivers)}\n"
            f"Regime spillover: {regime_brief.spillover_summary}\n"
            "Surviving claim details:\n"
            "Claims marked not_surviving are dissent context only.\n"
            + ("\n".join(claim_details) if claim_details else "- none")
            + "\nEvidence-derived issue hooks:\n"
            + ("\n".join(issue_hints) if issue_hints else "- none")
            + "\nEvidence inventory:\n"
            + ("\n".join(evidence_inventory) if evidence_inventory else "- none")
            + "\nRisk review:\n"
            + "\n".join(risk_lines)
            + "\nChallenger notes: "
            + "; ".join(challenger_notes)
        ),
    )
    try:
        setattr(llm_client, "pm_prompt", prompt.text)
    except Exception:
        pass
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


def _evidence_inventory(evidence_by_id: dict[str, object]) -> list[str]:
    return [
        (
            f"- {evidence_id}: {getattr(item, 'title', '')} | "
            f"{getattr(item, 'summary', '')}"
        )
        for evidence_id, item in sorted(evidence_by_id.items())
    ]


def _evidence_issue_hints(
    claims: list[Claim],
    risk_review: RiskReview,
    regime_brief: RegimeBrief,
    evidence_by_id: dict[str, object],
) -> list[str]:
    """Add compact issue hooks when prompt inputs imply a tradeable macro channel."""

    text_blob = " ".join(
        [
            *(claim.thesis for claim in claims),
            *(claim.asset_scope.value for claim in claims),
            *(claim.country_scope.value for claim in claims),
            *(counter for claim in claims for counter in claim.expected_counterarguments),
            *risk_review.top_portfolio_risks,
            *risk_review.top_breakpoints,
            *risk_review.top_correlation_shocks,
            *risk_review.top_liquidity_or_funding_risks,
            *risk_review.top_policy_surprise_risks,
            *risk_review.guardrail_notes,
            regime_brief.summary,
            regime_brief.spillover_summary,
            *(regime_brief.key_drivers),
            *(
                f"{getattr(item, 'title', '')} {getattr(item, 'summary', '')}"
                for item in evidence_by_id.values()
            ),
        ]
    ).lower()
    hints: list[str] = []
    if "treasury repricing" in text_blob or ("rates" in text_blob and "growth" in text_blob):
        hints.append("Treasury repricing supports quality growth leadership")
    if (
        ("korea" in text_blob or "krw" in text_blob)
        and ("export" in text_blob or "fx" in text_blob)
        and ("usd" in text_blob or "dollar" in text_blob)
    ):
        hints.append("Korea export margins are vulnerable to KRW dollar spillover")
    if "usd shock" in text_blob or "dollar" in text_blob:
        hints.append("USD shock could tighten conditions")
    return hints
