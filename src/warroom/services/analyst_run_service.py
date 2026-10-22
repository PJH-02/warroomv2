"""Backend-owned live LLM analyst debate runner."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from warroom.agents.analyst_debate import (
    IterativeDebateResult,
    analyst_view_markdown,
    critic_review_markdown,
    final_report_markdown,
    run_iterative_debate,
    select_evidence,
)
from warroom.models.enums import DataMode, DebateMode, RoleId, RuntimePhase, SessionStatus
from warroom.models.session import (
    AnalystBrief,
    AnalystView,
    CriticReview,
    DebateMessage,
    DebateTrace,
    FinalReport,
    HouseReport,
    Session,
    Snapshot,
)
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.services.session_runner import JsonArtifactStore, SessionMetadataStore
from warroom.storage.snapshot_store import persist_snapshot


@dataclass(frozen=True)
class AnalystRunResult:
    session: Session
    snapshot: Snapshot
    macro_brief: AnalystBrief
    geopolitical_brief: AnalystBrief
    critic_review: CriticReview
    final_report: FinalReport
    debate_trace: DebateTrace
    artifact_refs: list[str]
    debate_rounds: int
    final_round_index: int
    stopped_reason: str


Clock = Callable[[], datetime]


class AnalystRunService:
    """Create, run, and persist the simple four-role analyst debate."""

    def __init__(
        self,
        metadata_store: SessionMetadataStore,
        artifact_store: JsonArtifactStore,
        snapshot_preparation_service: SnapshotPreparationService,
        llm_client: Any,
        *,
        llm_client_factory: Callable[[], Any] | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.metadata_store = metadata_store
        self.artifact_store = artifact_store
        self.snapshot_preparation_service = snapshot_preparation_service
        self.llm_client = llm_client
        self.llm_client_factory = llm_client_factory or (lambda: llm_client)
        self.clock = clock or (lambda: datetime.now(UTC))

    def run_live_llm(
        self,
        session_id: str | None = None,
        *,
        max_rounds: int = 3,
    ) -> AnalystRunResult:
        """Run one live LLM analyst debate and persist its artifacts."""

        created_at = self.clock()
        session = Session(
            session_id=session_id or f"analyst-{created_at.strftime('%Y%m%dT%H%M%SZ')}",
            room_id="analyst-room",
            status=SessionStatus.CREATED,
            created_at=created_at,
            metadata={
                "trigger": "backend_analyst_run",
                "data_mode": DataMode.LIVE.value,
                "debate_mode": DebateMode.LLM.value,
                "workflow": "four_role_analyst_debate",
                "max_rounds": max_rounds,
            },
        )
        session = self.metadata_store.create_session(session)
        running = session.model_copy(
            update={"status": SessionStatus.RUNNING, "started_at": self.clock()}
        )
        self.metadata_store.update_session(running)

        try:
            snapshot, preparation_metadata = self.snapshot_preparation_service.prepare_snapshot(
                session.session_id,
                data_mode=DataMode.LIVE,
            )
            persist_snapshot(snapshot, preparation_metadata=preparation_metadata)
            stage_failures: dict[str, str] = {}
            try:
                debate_result = run_iterative_debate(
                    snapshot,
                    self.llm_client_factory,
                    max_rounds=max_rounds,
                )
            except Exception as exc:  # noqa: BLE001 - degraded report must still persist
                stage_failures["iterative_debate"] = str(exc)
                debate_result = _fallback_debate_result(snapshot, stage_failures)
            macro_brief = _brief_from_view(debate_result.macro_views[-1])
            geopolitical_brief = _brief_from_view(debate_result.geopolitical_views[-1])
            critic_review = debate_result.critic_reviews[-1]
            final_report = debate_result.final_report
            debate_trace = _build_debate_trace(snapshot.session_id, debate_result)
            completed = running.model_copy(
                update={
                    "status": SessionStatus.COMPLETED,
                    "completed_at": self.clock(),
                    "snapshot_id": snapshot.snapshot_id,
                    "metadata": {
                        **running.metadata,
                        **preparation_metadata,
                        "generation_mode": final_report.generation_mode,
                        "llm_provider": final_report.provider,
                        "llm_model": final_report.model,
                        "debate_rounds": len(debate_result.critic_reviews),
                        "final_round_index": debate_result.final_round_index,
                        "stopped_reason": debate_result.stopped_reason,
                        "llm_degraded_stages": list(stage_failures),
                        "llm_stage_failures": stage_failures,
                    },
                }
            )
            artifact_refs = self._save_artifacts(
                completed,
                snapshot,
                macro_brief,
                geopolitical_brief,
                critic_review,
                final_report,
                debate_trace,
                debate_result,
            )
            self.metadata_store.update_session(completed)
            return AnalystRunResult(
                session=completed,
                snapshot=snapshot,
                macro_brief=macro_brief,
                geopolitical_brief=geopolitical_brief,
                critic_review=critic_review,
                final_report=final_report,
                debate_trace=debate_trace,
                artifact_refs=artifact_refs,
                debate_rounds=len(debate_result.critic_reviews),
                final_round_index=debate_result.final_round_index,
                stopped_reason=debate_result.stopped_reason,
            )
        except Exception as exc:
            failed = running.model_copy(
                update={
                    "status": SessionStatus.FAILED,
                    "metadata": {**running.metadata, "error": str(exc)},
                }
            )
            self.metadata_store.update_session(failed)
            raise

    def _save_artifacts(
        self,
        session: Session,
        snapshot: Snapshot,
        macro_brief: AnalystBrief,
        geopolitical_brief: AnalystBrief,
        critic_review: CriticReview,
        final_report: FinalReport,
        debate_trace: DebateTrace,
        debate_result: IterativeDebateResult,
    ) -> list[str]:
        artifacts: list[tuple[str, object]] = [
            ("snapshot", snapshot.model_dump(mode="json")),
            ("macro_brief", macro_brief.model_dump(mode="json")),
            ("geopolitical_brief", geopolitical_brief.model_dump(mode="json")),
            ("critic_review", critic_review.model_dump(mode="json")),
            ("final_report", final_report.model_dump(mode="json")),
            ("debate_trace", debate_trace.model_dump(mode="json")),
            ("house_report", _house_report_from_final(final_report).model_dump(mode="json")),
        ]
        refs = [
            self.artifact_store.save_json(session.session_id, name, payload)
            for name, payload in artifacts
        ]
        for view in debate_result.macro_views:
            name = f"macro_view_round_{view.round_index}"
            refs.append(
                self.artifact_store.save_json(
                    session.session_id,
                    name,
                    view.model_dump(mode="json"),
                )
            )
            refs.append(
                self.artifact_store.save_text(
                    session.session_id,
                    name,
                    analyst_view_markdown(view),
                )
            )
        for view in debate_result.geopolitical_views:
            name = f"geopolitical_view_round_{view.round_index}"
            refs.append(
                self.artifact_store.save_json(
                    session.session_id,
                    name,
                    view.model_dump(mode="json"),
                )
            )
            refs.append(
                self.artifact_store.save_text(
                    session.session_id,
                    name,
                    analyst_view_markdown(view),
                )
            )
        for index, review in enumerate(debate_result.critic_reviews):
            name = f"critic_review_round_{index}"
            refs.append(
                self.artifact_store.save_json(
                    session.session_id,
                    name,
                    review.model_dump(mode="json"),
                )
            )
            refs.append(
                self.artifact_store.save_text(
                    session.session_id,
                    name,
                    critic_review_markdown(review, index),
                )
            )
        refs.append(
            self.artifact_store.save_text(
                session.session_id,
                "summary",
                final_report_markdown(final_report),
            )
        )
        return refs


def _build_debate_trace(
    session_id: str,
    debate_result: IterativeDebateResult,
) -> DebateTrace:
    rows: list[tuple[RoleId, RuntimePhase, str, list[str], str]] = []
    max_views = max(len(debate_result.macro_views), len(debate_result.geopolitical_views))
    for index in range(max_views):
        if index < len(debate_result.macro_views):
            view = debate_result.macro_views[index]
            rows.append(
                (
                    RoleId.MACRO_ANALYST,
                    RuntimePhase.MACRO_PRE_READ if index == 0 else RuntimePhase.REBUTTALS,
                    view.thesis,
                    view.evidence_refs,
                    f"Macro analyst view round {view.round_index}.",
                )
            )
        if index < len(debate_result.geopolitical_views):
            view = debate_result.geopolitical_views[index]
            rows.append(
                (
                    RoleId.GEOPOLITICAL_ANALYST,
                    RuntimePhase.OPENING_CLAIMS if index == 0 else RuntimePhase.REBUTTALS,
                    view.thesis,
                    view.evidence_refs,
                    f"Geopolitical analyst view round {view.round_index}.",
                )
            )
        if index < len(debate_result.critic_reviews):
            review = debate_result.critic_reviews[index]
            rows.append(
                (
                    RoleId.CRITIC,
                    RuntimePhase.ARBITRATION,
                    review.summary,
                    review.evidence_refs,
                    f"Critic review round {index}.",
                )
            )
    rows.append(
        (
            RoleId.REPORT_WRITER,
            RuntimePhase.PM_SYNTHESIS,
            debate_result.final_report.executive_summary,
            debate_result.final_report.evidence_refs,
            "Generated final report from final analyst views and critic review.",
        )
    )
    return DebateTrace(
        session_id=session_id,
        messages=[
            DebateMessage(
                id=f"{session_id}:analyst-turn-{index}",
                session_id=session_id,
                turn_index=index,
                role=role,
                phase=phase,
                text=text,
                evidence_refs=evidence_refs,
                short_data_used_note=note,
            )
            for index, (role, phase, text, evidence_refs, note) in enumerate(rows)
        ],
    )


def _fallback_brief(snapshot: Snapshot, role_id: RoleId) -> AnalystBrief:
    focus = "macro" if role_id is RoleId.MACRO_ANALYST else "geopolitical"
    evidence = select_evidence(snapshot, focus, limit=6)
    titles = [item.title for item in evidence[:4]]
    summary = (
        "LLM analyst call degraded; this brief summarizes collected evidence instead: "
        + "; ".join(titles or ["no focused evidence available"])
    )
    return AnalystBrief(
        analyst_id=role_id,
        summary=summary,
        key_points=titles[:3],
        market_implications=[
            "Treat this as degraded evidence synthesis until LLM analysis succeeds."
        ],
        risks=["LLM analyst stage did not complete."],
        evidence_refs=[item.evidence_id for item in evidence],
    )


def _fallback_view(snapshot: Snapshot, role_id: RoleId) -> AnalystView:
    brief = _fallback_brief(snapshot, role_id)
    return AnalystView(
        analyst_id=role_id,
        round_index=0,
        thesis=brief.summary,
        evidence_refs=brief.evidence_refs,
        accepted_critic_points=brief.key_points,
        unresolved_risks=brief.risks,
        revision_notes=brief.market_implications,
    )


def _brief_from_view(view: AnalystView) -> AnalystBrief:
    return AnalystBrief(
        analyst_id=view.analyst_id,
        summary=view.thesis,
        key_points=view.accepted_critic_points,
        market_implications=view.revision_notes,
        risks=view.unresolved_risks,
        evidence_refs=view.evidence_refs,
    )


def _fallback_critic_review(
    macro_brief: AnalystBrief,
    geopolitical_brief: AnalystBrief,
) -> CriticReview:
    return CriticReview(
        summary=(
            "LLM critic stage degraded; review is limited to checking that both briefs "
            "cite collected evidence."
        ),
        accepted_points=[
            (
                "Macro brief cites evidence."
                if macro_brief.evidence_refs
                else "Macro evidence is thin."
            ),
            (
                "Geopolitical brief cites evidence."
                if geopolitical_brief.evidence_refs
                else "Geopolitical evidence is thin."
            ),
        ],
        challenged_points=[
            "LLM debate quality could not be verified because a provider call failed."
        ],
        missing_evidence=[],
        evidence_refs=list(
            dict.fromkeys([*macro_brief.evidence_refs, *geopolitical_brief.evidence_refs])
        )[:6],
    )


def _fallback_final_report(
    snapshot: Snapshot,
    macro_brief: AnalystBrief,
    geopolitical_brief: AnalystBrief,
    critic_review: CriticReview,
    stage_failures: dict[str, str],
) -> FinalReport:
    evidence_refs = list(
        dict.fromkeys(
            [
                *macro_brief.evidence_refs,
                *geopolitical_brief.evidence_refs,
                *critic_review.evidence_refs,
            ]
        )
    )[:8]
    failed = ", ".join(stage_failures) or "unknown"
    return FinalReport(
        session_id=snapshot.session_id,
        title="Degraded Analyst Market Issue Report",
        executive_summary=(
            "LLM analyst debate did not fully complete, so this report is a degraded "
            "evidence-based synthesis. Failed stages: " + failed + "."
        ),
        macro_section=macro_brief.summary,
        geopolitical_section=geopolitical_brief.summary,
        critic_section=critic_review.summary,
        market_implications=[
            *macro_brief.market_implications[:2],
            *geopolitical_brief.market_implications[:2],
        ],
        top_risks=[*macro_brief.risks[:2], *geopolitical_brief.risks[:2]],
        watch_items=["Retry LLM analyst debate after provider latency/auth is resolved."],
        evidence_refs=evidence_refs,
        generation_mode="deterministic_degraded",
        provider=None,
        model=None,
    )


def _fallback_debate_result(
    snapshot: Snapshot,
    stage_failures: dict[str, str],
) -> IterativeDebateResult:
    macro_view = _fallback_view(snapshot, RoleId.MACRO_ANALYST)
    geo_view = _fallback_view(snapshot, RoleId.GEOPOLITICAL_ANALYST)
    critic_review = _fallback_critic_review(
        _brief_from_view(macro_view),
        _brief_from_view(geo_view),
    )
    final_report = _fallback_final_report(
        snapshot,
        _brief_from_view(macro_view),
        _brief_from_view(geo_view),
        critic_review,
        stage_failures,
    )
    return IterativeDebateResult(
        macro_views=[macro_view],
        geopolitical_views=[geo_view],
        critic_reviews=[critic_review],
        final_report=final_report,
        stopped_reason="degraded_fallback",
        final_round_index=0,
    )


def _house_report_from_final(final_report: FinalReport) -> HouseReport:
    summary = " ".join(
        [
            final_report.executive_summary,
            final_report.macro_section,
            final_report.geopolitical_section,
            final_report.critic_section,
        ]
    )
    provenance = {
        "generation_mode": final_report.generation_mode,
        "generated_by_stage": "report_writer",
        "debate_mode": "llm",
        "source_message_ids": [],
        "source_claim_ids": [],
        "llm_active_stages": ["iterative_debate", "report_writer"],
        "llm_degraded_stages": [],
        "llm_provider_by_stage": (
            {"report_writer": final_report.provider} if final_report.provider else {}
        ),
        "llm_model_by_stage": ({"report_writer": final_report.model} if final_report.model else {}),
        "llm_stage_failures": {},
    }
    final_call_brief = {
        "final_call": final_report.executive_summary,
        "macro_summary": final_report.macro_section,
        "geopolitical_summary": final_report.geopolitical_section,
        "geopolitical_issue_summary": final_report.geopolitical_section,
        "debate_summary": final_report.critic_section,
        "debate_synthesis": final_report.critic_section,
        "us_implication": f"미국 시사점: {final_report.macro_section}",
        "kr_implication": f"한국 시사점: {final_report.geopolitical_section}",
        "top_risks": final_report.top_risks,
        "evidence_cards": [],
        "country_analysts": [],
        "analyst_runs": [],
        "analyst_run_summaries": [],
        "generation_mode": final_report.generation_mode,
        "provenance": provenance,
    }
    return HouseReport(
        title=final_report.title,
        summary=summary,
        us_view=final_report.macro_section,
        kr_view=final_report.geopolitical_section,
        spillover_interpretation=final_report.executive_summary,
        final_call=final_report.executive_summary,
        confidence=0.75 if final_report.generation_mode == "llm_debate" else 0.25,
        dissent=final_report.top_risks,
        evidence_refs=final_report.evidence_refs,
        macro_summary=final_report.macro_section,
        geopolitical_issue_summary=final_report.geopolitical_section,
        debate_summary=final_report.critic_section,
        generation_mode=final_report.generation_mode,
        provenance=provenance,
        final_call_brief=final_call_brief,
    )
