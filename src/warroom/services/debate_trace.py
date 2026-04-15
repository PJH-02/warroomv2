"""Derive ordered debate trace messages from typed committee state."""

from __future__ import annotations

from warroom.graph.state import CommitteeState
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import RoleId, RuntimePhase
from warroom.models.rebuttal import Rebuttal
from warroom.models.session import DebateMessage, DebateTrace, Verdict


def derive_debate_trace(state: CommitteeState) -> DebateTrace:
    """Build a complete, ordered trace from the artifacts currently in state."""

    if state.session is None:
        raise ValueError("Debate trace requires a session")
    session_id = state.session.session_id
    messages: list[DebateMessage] = []

    if state.regime_brief is not None:
        messages.append(
            _message(
                session_id,
                RoleId.MACRO_REGIME_ANALYST,
                RuntimePhase.MACRO_PRE_READ,
                state.regime_brief.summary,
                state.regime_brief.evidence_ids,
                "Used frozen snapshot refs for the macro pre-read.",
            )
        )

    for claim in sorted(state.claims, key=lambda item: item.claim_id):
        messages.append(_claim_message(session_id, claim))

    for assignment in sorted(state.challenge_assignments, key=lambda item: item.assignment_id):
        messages.append(
            _message(
                session_id,
                RoleId.MODERATOR,
                RuntimePhase.MODERATOR_SELECTION,
                (
                    f"Assigned {assignment.attacker_manager_id.value} to challenge "
                    f"{assignment.target_claim_id}."
                ),
                [],
                "Used typed opening claims and moderator budget rules.",
            )
        )

    for attack in sorted(state.attacks, key=lambda item: item.attack_id):
        messages.append(_attack_message(session_id, attack))

    claim_by_id = {claim.claim_id: claim for claim in state.claims}
    for rebuttal in sorted(state.rebuttals, key=lambda item: item.rebuttal_id):
        messages.append(_rebuttal_message(session_id, rebuttal, claim_by_id))

    if state.risk_review is not None:
        messages.append(
            _message(
                session_id,
                RoleId.RISK_MANAGER,
                RuntimePhase.RISK_REVIEW,
                "; ".join(state.risk_review.top_portfolio_risks),
                [],
                "Used attacks, rebuttals, and typed claims; no new evidence.",
            )
        )

    for verdict in sorted(state.verdicts, key=lambda item: item.verdict_id):
        messages.append(_verdict_message(session_id, verdict))

    challenger_notes = state.metadata.get("pm_challenger_notes", [])
    if isinstance(challenger_notes, list) and challenger_notes:
        messages.append(
            _message(
                session_id,
                RoleId.PORTFOLIO_MANAGER,
                RuntimePhase.PM_CHALLENGER_PASS,
                " ".join(str(note) for note in challenger_notes),
                [],
                "Used verdicts and risk review before final synthesis.",
            )
        )

    if state.house_view is not None:
        messages.append(
            _message(
                session_id,
                RoleId.PORTFOLIO_MANAGER,
                RuntimePhase.PM_SYNTHESIS,
                (
                    f"{state.house_view.us_view} {state.house_view.kr_view} "
                    f"{state.house_view.spillover_interpretation}"
                ),
                [],
                "Used surviving claims, dissent, risk review, and regime brief.",
            )
        )

    ordered = [
        message.model_copy(
            update={
                "id": f"{session_id}:turn-{turn_index}",
                "turn_index": turn_index,
            }
        )
        for turn_index, message in enumerate(messages)
    ]
    return DebateTrace(session_id=session_id, messages=ordered)


def _message(
    session_id: str,
    role: RoleId,
    phase: RuntimePhase,
    text: str,
    evidence_refs: list[str],
    short_data_used_note: str,
) -> DebateMessage:
    return DebateMessage(
        id=f"{session_id}:trace-placeholder",
        session_id=session_id,
        turn_index=0,
        role=role,
        phase=phase,
        text=text,
        evidence_refs=evidence_refs,
        short_data_used_note=short_data_used_note,
    )


def _claim_message(session_id: str, claim: Claim) -> DebateMessage:
    return _message(
        session_id,
        claim.manager_id,
        RuntimePhase.OPENING_CLAIMS,
        claim.thesis,
        claim.support_evidence_ids,
        "Used cited support evidence from role-targeted packets.",
    )


def _attack_message(session_id: str, attack: Attack) -> DebateMessage:
    return _message(
        session_id,
        attack.attacker_manager_id,
        RuntimePhase.ATTACK_DRAFTS,
        attack.attack_text,
        attack.evidence_ids,
        "Used target claim refs and frozen snapshot evidence.",
    )


def _rebuttal_message(
    session_id: str,
    rebuttal: Rebuttal,
    claim_by_id: dict[str, Claim],
) -> DebateMessage:
    claim = claim_by_id[rebuttal.target_claim_id]
    return _message(
        session_id,
        claim.manager_id,
        RuntimePhase.REBUTTALS,
        rebuttal.rebuttal_text,
        rebuttal.evidence_ids,
        "Used attacks against the original claim and allowed claim actions.",
    )


def _verdict_message(session_id: str, verdict: Verdict) -> DebateMessage:
    return _message(
        session_id,
        RoleId.ARBITER,
        RuntimePhase.ARBITRATION,
        verdict.rationale,
        verdict.evidence_ids,
        "Used typed claim, attack, rebuttal, and risk-review refs only.",
    )
