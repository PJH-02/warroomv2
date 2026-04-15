"""Macro Regime Analyst pre-read node."""

from __future__ import annotations

from typing import Protocol

from warroom.agents.common import top_evidence_ids
from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.enums import PacketBucket, RoleId, RuntimePhase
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


def build_regime_brief(snapshot: Snapshot) -> RegimeBrief:
    """Build a read-only regime brief from frozen snapshot refs."""

    evidence_ids = top_evidence_ids(
        snapshot,
        (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        limit=4,
    )
    if not evidence_ids:
        raise ValueError("regime brief requires at least one snapshot evidence ref")

    labels = [item.title for item in snapshot.evidence_items if item.evidence_id in evidence_ids]
    driver_text = "; ".join(labels[:3]) if labels else "frozen macro evidence"
    return RegimeBrief(
        brief_id=f"{snapshot.session_id}:regime-brief",
        session_id=snapshot.session_id,
        summary=f"Frozen snapshot points to a cross-market regime shaped by {driver_text}.",
        regime_label="cross-market macro transition",
        key_drivers=labels[:3] or ["frozen snapshot evidence"],
        evidence_ids=evidence_ids,
        spillover_summary=(
            "U.S. rates, USD, trade, semiconductor, and risk-sentiment channels "
            "frame Korea spillover risk."
        ),
    )


def build_regime_brief_with_llm(
    snapshot: Snapshot,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> RegimeBrief:
    """Build an evidence-grounded regime brief using the configured LLM path."""

    evidence_ids = top_evidence_ids(
        snapshot,
        (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        limit=4,
    )
    if not evidence_ids:
        raise ValueError("regime brief requires at least one snapshot evidence ref")

    evidence_lines = []
    for item in snapshot.evidence_items:
        if item.evidence_id in evidence_ids:
            evidence_lines.append(
                f"- {item.evidence_id}: {item.title} | {item.summary}"
            )

    bundle = compose_prompt(
        RoleId.MACRO_REGIME_ANALYST,
        PromptContext(
            session_id=snapshot.session_id,
            room_id="macro-room",
            phase=RuntimePhase.MACRO_PRE_READ,
            snapshot_id=snapshot.snapshot_id,
        ),
        (
            "Return JSON only for the RegimeBrief schema. "
            "Use only the provided evidence refs. "
            "All evidence_ids must be selected from the provided refs.\n\n"
            "Evidence:\n"
            + "\n".join(evidence_lines)
        ),
    )
    router = model_router or ModelRouter()
    result = complete_structured_output(
        bundle.text,
        RegimeBrief,
        lambda tier, prompt: llm_client.generate_text(
            prompt,
            tier=tier,
            system_instruction="Return JSON only.",
        ).text,
        initial_tier=router.tier_for_phase(RuntimePhase.MACRO_PRE_READ),
        escalation_tier=ModelTier.SYNTHESIS,
    )
    brief = result.value
    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}
    if not brief.evidence_ids:
        raise ValueError("LLM regime brief must include at least one evidence ref")
    if not set(brief.evidence_ids).issubset(snapshot_refs):
        raise ValueError("LLM regime brief referenced evidence outside the frozen snapshot")
    return brief.model_copy(update={"session_id": snapshot.session_id})
