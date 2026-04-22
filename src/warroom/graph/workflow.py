"""Deterministic Phase 3 workflow from frozen snapshot to House View."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Callable

from warroom.agents.arbiter import build_verdicts, build_verdicts_with_llm
from warroom.agents.attack import build_attacks, build_attacks_with_llm
from warroom.agents.macro_regime_analyst import build_regime_brief, build_regime_brief_with_llm
from warroom.agents.moderator import select_challenges
from warroom.agents.opening import (
    build_all_opening_claims,
    build_all_opening_claims_with_llm,
)
from warroom.agents.portfolio_manager import (
    build_house_view,
    build_house_view_with_llm,
    build_pm_challenger_pass,
)
from warroom.agents.rebuttal import build_rebuttals, build_rebuttals_with_llm
from warroom.agents.risk_manager import build_risk_review, build_risk_review_with_llm
from warroom.graph.state import CommitteeState
from warroom.llm.client import LLMClientError
from warroom.llm.structured_output import StructuredOutputError
from warroom.models.enums import DebateMode, RuntimePhase, SessionStatus
from warroom.models.session import ClaimSurvival, DebateTrace, HouseView, Session, Snapshot
from warroom.services.claim_survival import derive_claim_survival
from warroom.services.debate_trace import derive_debate_trace
from warroom.services.validators import validate_debate_message

ProgressCallback = Callable[[str, str, str], None]


@dataclass(frozen=True)
class WorkflowResult:
    """Complete runtime output for one deterministic committee run."""

    state: CommitteeState
    claim_survival: list[ClaimSurvival]
    debate_trace: DebateTrace

    @property
    def house_view(self) -> HouseView:
        if self.state.house_view is None:
            raise ValueError("Workflow result has no House View")
        return self.state.house_view


def run_committee_workflow(
    snapshot: Snapshot,
    *,
    room_id: str = "macro-room",
    attack_budget: int = 10,
    started_at: datetime | None = None,
    progress_callback: ProgressCallback | None = None,
    debate_mode: DebateMode = DebateMode.DETERMINISTIC,
    llm_client: object | None = None,
    llm_rollout_stage: str = "full",
) -> WorkflowResult:
    """Run bounded committee rounds from a frozen snapshot to final synthesis."""

    def emit(event_type: str, round_name: str, message: str) -> None:
        if progress_callback is not None:
            progress_callback(event_type, round_name, message)

    effective_llm_rollout_stage = (
        llm_rollout_stage if llm_rollout_stage in {"one_analyst", "full"} else "full"
    )

    def llm_enabled(stage: str) -> bool:
        if debate_mode is not DebateMode.LLM or llm_client is None:
            return False
        if effective_llm_rollout_stage == "full":
            return True
        return stage == "regime_brief"

    llm_debate_stages = [
        "regime_brief",
        "opening_claims",
        "attack_drafts",
        "rebuttals",
        "risk_review",
        "arbitration",
        "pm_synthesis",
    ]

    def active_llm_stages() -> list[str]:
        if debate_mode is not DebateMode.LLM:
            return []
        if effective_llm_rollout_stage == "full":
            return llm_debate_stages
        return ["regime_brief"]

    def stage_failure(stage: str, exc: Exception, fallback: str) -> dict[str, object]:
        if isinstance(exc, TimeoutError) or "timed out" in str(exc).lower():
            reason_code = "timeout"
            retryable = True
        else:
            reason_code = getattr(exc, "reason_code", stage + "_failed")
            retryable = bool(getattr(exc, "retryable", False))
        return {
            "stage": stage,
            "reason_code": str(reason_code),
            "retryable": retryable,
            "message": str(exc),
            "fallback": fallback,
        }

    def response_metadata() -> tuple[str | None, str | None]:
        response = getattr(llm_client, "last_response", None)
        provider = getattr(response, "provider", None)
        model = getattr(response, "model", None)
        return (str(provider) if provider else None, str(model) if model else None)

    timestamp = started_at or datetime.now(UTC)
    session = Session(
        session_id=snapshot.session_id,
        room_id=room_id,
        status=SessionStatus.RUNNING,
        created_at=timestamp,
        started_at=timestamp,
        snapshot_id=snapshot.snapshot_id,
        metadata={
            "workflow": "phase3_deterministic",
            "moderator_mode": "deterministic",
            "llm_rollout_stage": effective_llm_rollout_stage,
            "llm_active_stages": active_llm_stages(),
            "llm_provider_by_stage": {},
            "llm_model_by_stage": {},
            "llm_degraded_stages": [],
            "llm_stage_failures": {},
        },
    )
    state = CommitteeState(session=session, snapshot=snapshot)

    def update_session_metadata(
        *,
        stage: str | None = None,
        failure: dict[str, object] | None = None,
    ) -> None:
        nonlocal session, state
        metadata = dict(session.metadata)
        if stage is not None and failure is None:
            provider, model = response_metadata()
            if provider:
                metadata["llm_provider_by_stage"] = {
                    **dict(metadata.get("llm_provider_by_stage", {})),
                    stage: provider,
                }
            if model:
                metadata["llm_model_by_stage"] = {
                    **dict(metadata.get("llm_model_by_stage", {})),
                    stage: model,
                }
        if failure is not None and stage is not None:
            degraded = list(metadata.get("llm_degraded_stages", []))
            if stage not in degraded:
                degraded.append(stage)
            metadata["llm_degraded_stages"] = degraded
            metadata["llm_stage_failures"] = {
                **dict(metadata.get("llm_stage_failures", {})),
                stage: failure,
            }
        session = session.model_copy(update={"metadata": metadata})
        state = state.replace("session", session)

    emit("session_started", "session", "Manual session run started.")
    emit("snapshot_built", "snapshot", "Frozen snapshot is available.")

    if llm_enabled("regime_brief"):
        try:
            regime_brief = build_regime_brief_with_llm(snapshot, llm_client)
            update_session_metadata(stage="regime_brief")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("regime_brief", exc, "deterministic_regime_brief")
            regime_brief = build_regime_brief(snapshot)
            update_session_metadata(stage="regime_brief", failure=failure)
            session = session.model_copy(
                update={
                    "metadata": {
                        **session.metadata,
                        "llm_regime_brief_contract": "deterministic_fallback_and_continue",
                    }
                }
            )
            state = state.replace("session", session)
            state = state.append("errors", f"regime_brief degraded: {exc}")
            emit(
                "regime_brief_degraded",
                "macro_pre_read",
                "Regime brief degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        regime_brief = build_regime_brief(snapshot)
    state = state.replace("regime_brief", regime_brief)
    emit("regime_brief_completed", "macro_pre_read", "Regime brief completed.")

    if llm_enabled("opening_claims"):
        try:
            opening_claims = build_all_opening_claims_with_llm(
                snapshot, regime_brief, llm_client
            )
            update_session_metadata(stage="opening_claims")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("opening_claims", exc, "deterministic_opening_claims")
            opening_claims = build_all_opening_claims(snapshot, regime_brief)
            update_session_metadata(stage="opening_claims", failure=failure)
            state = state.append("errors", f"opening_claims degraded: {exc}")
            emit(
                "opening_claims_degraded",
                "opening_claims",
                "Opening claims degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        opening_claims = build_all_opening_claims(snapshot, regime_brief)
    for claim in opening_claims:
        state = state.append("claims", claim)
    emit("openings_completed", "opening_claims", "Opening claims completed.")

    for assignment in select_challenges(state.claims, attack_budget=attack_budget):
        state = state.append("challenge_assignments", assignment)
    emit(
        "challenge_assignments_completed",
        "moderator_selection",
        "Challenge assignments completed.",
    )

    if llm_enabled("attack_drafts"):
        try:
            attacks = build_attacks_with_llm(
                state.challenge_assignments, state.claims, snapshot, llm_client
            )
            update_session_metadata(stage="attack_drafts")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("attack_drafts", exc, "deterministic_attacks")
            attacks = build_attacks(state.challenge_assignments, state.claims, snapshot)
            update_session_metadata(stage="attack_drafts", failure=failure)
            state = state.append("errors", f"attack_drafts degraded: {exc}")
            emit(
                "attack_drafts_degraded",
                "attack_drafts",
                "Attack drafts degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        attacks = build_attacks(state.challenge_assignments, state.claims, snapshot)
    for attack in attacks:
        state = state.append("attacks", attack)
    emit("attacks_completed", "attack_drafts", "Attacks completed.")

    if llm_enabled("rebuttals"):
        try:
            rebuttals = build_rebuttals_with_llm(state.claims, state.attacks, llm_client)
            update_session_metadata(stage="rebuttals")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("rebuttals", exc, "deterministic_rebuttals")
            rebuttals = build_rebuttals(state.claims, state.attacks)
            update_session_metadata(stage="rebuttals", failure=failure)
            state = state.append("errors", f"rebuttals degraded: {exc}")
            emit(
                "rebuttals_degraded",
                "rebuttals",
                "Rebuttals degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        rebuttals = build_rebuttals(state.claims, state.attacks)
    for rebuttal in rebuttals:
        state = state.append("rebuttals", rebuttal)
    emit("rebuttals_completed", "rebuttals", "Rebuttals completed.")

    if llm_enabled("risk_review"):
        try:
            risk_review = build_risk_review_with_llm(
                snapshot.session_id,
                state.claims,
                state.attacks,
                state.rebuttals,
                llm_client,
            )
            update_session_metadata(stage="risk_review")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("risk_review", exc, "deterministic_risk_review")
            risk_review = build_risk_review(
                snapshot.session_id,
                state.claims,
                state.attacks,
                state.rebuttals,
            )
            update_session_metadata(stage="risk_review", failure=failure)
            state = state.append("errors", f"risk_review degraded: {exc}")
            emit(
                "risk_review_degraded",
                "risk_review",
                "Risk review degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        risk_review = build_risk_review(
            snapshot.session_id,
            state.claims,
            state.attacks,
            state.rebuttals,
        )
    state = state.replace("risk_review", risk_review)
    emit("risk_review_completed", "risk_review", "Risk review completed.")

    if llm_enabled("arbitration"):
        try:
            verdicts = build_verdicts_with_llm(
                state.claims,
                state.attacks,
                state.rebuttals,
                risk_review,
                llm_client,
            )
            update_session_metadata(stage="arbitration")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("arbitration", exc, "deterministic_verdicts")
            verdicts = build_verdicts(
                state.claims, state.attacks, state.rebuttals, risk_review
            )
            update_session_metadata(stage="arbitration", failure=failure)
            state = state.append("errors", f"arbitration degraded: {exc}")
            emit(
                "arbitration_degraded",
                "arbitration",
                "Arbitration degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        verdicts = build_verdicts(state.claims, state.attacks, state.rebuttals, risk_review)
    for verdict in verdicts:
        state = state.append("verdicts", verdict)
    emit("verdicts_completed", "arbitration", "Arbiter verdicts completed.")

    challenger_notes = build_pm_challenger_pass(state.verdicts, risk_review)
    state = state.replace("metadata", {"pm_challenger_notes": challenger_notes})

    if llm_enabled("pm_synthesis"):
        try:
            house_view = build_house_view_with_llm(
                snapshot.session_id,
                state.claims,
                state.verdicts,
                risk_review,
                regime_brief,
                challenger_notes,
                llm_client,
                snapshot=snapshot,
            )
            update_session_metadata(stage="pm_synthesis")
        except (LLMClientError, StructuredOutputError, ValueError, TimeoutError, OSError) as exc:
            failure = stage_failure("pm_synthesis", exc, "deterministic_house_view")
            house_view = build_house_view(
                snapshot.session_id,
                state.claims,
                state.verdicts,
                risk_review,
                regime_brief,
                challenger_notes,
            )
            update_session_metadata(stage="pm_synthesis", failure=failure)
            state = state.append("errors", f"pm_synthesis degraded: {exc}")
            emit(
                "pm_synthesis_degraded",
                "pm_synthesis",
                "PM synthesis degraded to deterministic fallback "
                f"({failure['reason_code']}).",
            )
    else:
        house_view = build_house_view(
            snapshot.session_id,
            state.claims,
            state.verdicts,
            risk_review,
            regime_brief,
            challenger_notes,
        )
    state = state.replace("house_view", house_view)
    emit("house_view_completed", "pm_synthesis", "Final House View completed.")
    state = state.replace(
        "session",
        session.model_copy(
            update={"status": SessionStatus.COMPLETED, "completed_at": datetime.now(UTC)}
        ),
    )

    claim_survival = derive_claim_survival(state.claims, state.verdicts, state.rebuttals)
    debate_trace = derive_debate_trace(state)
    for message in debate_trace.messages:
        validate_debate_message(message, snapshot)

    return WorkflowResult(
        state=state,
        claim_survival=claim_survival,
        debate_trace=debate_trace,
    )


def phase_sequence(result: WorkflowResult) -> list[RuntimePhase]:
    """Expose trace phase order for tests and progress reporting."""

    return [message.phase for message in result.debate_trace.messages]
