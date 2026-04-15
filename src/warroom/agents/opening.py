"""Opening claim node helpers for market-facing managers."""

from __future__ import annotations

from typing import Protocol

from pydantic import BaseModel, ConfigDict, Field

from warroom.agents.common import MANAGER_PROFILES, required_packets_present, top_evidence_ids
from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, RoleId, RuntimePhase
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import Snapshot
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


class ClaimList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    claims: list[Claim] = Field(min_length=1)


def build_opening_claims(
    snapshot: Snapshot,
    manager_id: RoleId,
    regime_brief: RegimeBrief,
    *,
    claims_per_manager: int = 2,
) -> list[Claim]:
    """Create deterministic cited opening claims for one manager."""

    if manager_id not in MANAGER_PROFILES:
        raise ValueError(f"{manager_id.value} is not an opening-claim manager")
    if not 1 <= claims_per_manager <= 4:
        raise ValueError("opening claims must be between 1 and 4 per manager")

    profile = MANAGER_PROFILES[manager_id]
    evidence_ids = top_evidence_ids(snapshot, profile.packets, limit=max(2, claims_per_manager + 1))
    if len(evidence_ids) < 2:
        raise ValueError("opening claims require at least two supporting evidence refs")

    packets_present = required_packets_present(snapshot, profile)
    spillover = None
    if profile.country_scope is CountryScope.KR:
        spillover = "U.S. rates and USD evidence are explicitly linked to Korea conclusions."

    claims: list[Claim] = []
    for index in range(claims_per_manager):
        support = [
            evidence_ids[index % len(evidence_ids)],
            evidence_ids[(index + 1) % len(evidence_ids)],
        ]
        thesis = (
            f"{profile.thesis_subject} should be debated under the {regime_brief.regime_label} "
            f"regime using frozen evidence refs {support[0]} and {support[1]}."
        )
        claims.append(
            Claim(
                claim_id=f"{snapshot.session_id}:{manager_id.value}:claim-{index + 1}",
                session_id=snapshot.session_id,
                manager_id=manager_id,
                country_scope=profile.country_scope,
                asset_scope=profile.asset_scope,
                thesis=thesis,
                stance=profile.default_stance,
                confidence=max(0.45, 0.68 - (index * 0.05)),
                support_evidence_ids=support,
                expected_counterarguments=[
                    "Evidence breadth, recency, or spillover transmission could weaken the claim."
                ],
                required_packets_present=packets_present,
                us_spillover_reasoning=spillover,
            )
        )
    return claims


def build_all_opening_claims(snapshot: Snapshot, regime_brief: RegimeBrief) -> list[Claim]:
    """Create two deterministic opening claims for each market-facing manager."""

    claims: list[Claim] = []
    for manager_id in MANAGER_PROFILES:
        claims.extend(build_opening_claims(snapshot, manager_id, regime_brief))
    return claims


def build_opening_claims_with_llm(
    snapshot: Snapshot,
    manager_id: RoleId,
    regime_brief: RegimeBrief,
    llm_client: TextGenerationClient,
    *,
    claims_per_manager: int = 2,
    model_router: ModelRouter | None = None,
) -> list[Claim]:
    """Create evidence-grounded opening claims for one manager via LLM."""

    if manager_id not in MANAGER_PROFILES:
        raise ValueError(f"{manager_id.value} is not an opening-claim manager")
    if not 1 <= claims_per_manager <= 4:
        raise ValueError("opening claims must be between 1 and 4 per manager")

    profile = MANAGER_PROFILES[manager_id]
    evidence_ids = top_evidence_ids(snapshot, profile.packets, limit=max(3, claims_per_manager + 1))
    if len(evidence_ids) < 2:
        raise ValueError("opening claims require at least two supporting evidence refs")

    evidence_lines = []
    for item in snapshot.evidence_items:
        if item.evidence_id in evidence_ids:
            evidence_lines.append(f"- {item.evidence_id}: {item.title} | {item.summary}")

    bundle = compose_prompt(
        manager_id,
        PromptContext(
            session_id=snapshot.session_id,
            room_id="macro-room",
            phase=RuntimePhase.OPENING_CLAIMS,
            snapshot_id=snapshot.snapshot_id,
        ),
        (
            "Return JSON only for the ClaimList schema. "
            f"Produce exactly {claims_per_manager} claims. "
            "Each claim must use at least 2 support_evidence_ids chosen from the provided refs. "
            "Do not invent evidence refs.\n\n"
            f"Regime brief: {regime_brief.summary}\n"
            f"Regime label: {regime_brief.regime_label}\n"
            "Evidence:\n"
            + "\n".join(evidence_lines)
        ),
    )
    router = model_router or ModelRouter()
    result = complete_structured_output(
        bundle.text,
        ClaimList,
        lambda tier, prompt: llm_client.generate_text(
            prompt,
            tier=tier,
            system_instruction="Return JSON only.",
        ).text,
        initial_tier=router.tier_for_phase(RuntimePhase.OPENING_CLAIMS),
        escalation_tier=ModelTier.SYNTHESIS,
    )
    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}
    packets_present = required_packets_present(snapshot, profile)
    claims: list[Claim] = []
    for index, claim in enumerate(result.value.claims, start=1):
        if not set(claim.support_evidence_ids).issubset(snapshot_refs):
            raise ValueError("LLM opening claim referenced evidence outside the frozen snapshot")
        claims.append(
            claim.model_copy(
                update={
                    "claim_id": f"{snapshot.session_id}:{manager_id.value}:claim-{index}",
                    "session_id": snapshot.session_id,
                    "manager_id": manager_id,
                    "country_scope": profile.country_scope,
                    "asset_scope": profile.asset_scope,
                    "required_packets_present": packets_present,
                    "us_spillover_reasoning": (
                        claim.us_spillover_reasoning
                        if profile.country_scope is CountryScope.KR
                        else None
                    ),
                }
            )
        )
    return claims


def build_all_opening_claims_with_llm(
    snapshot: Snapshot,
    regime_brief: RegimeBrief,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> list[Claim]:
    """Create opening claims for all managers via LLM."""

    claims: list[Claim] = []
    for manager_id in MANAGER_PROFILES:
        claims.extend(
            build_opening_claims_with_llm(
                snapshot,
                manager_id,
                regime_brief,
                llm_client,
                model_router=model_router,
            )
        )
    return claims
