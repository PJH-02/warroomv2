"""Session-runner facade for local create/run/fetch flows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import uuid4

from warroom.graph.state import CommitteeState
from warroom.graph.workflow import run_committee_workflow
from warroom.models.enums import DebateMode, SessionStatus
from warroom.models.session import (
    ClaimSurvival,
    DebateTrace,
    DeltaItem,
    HouseView,
    Session,
    Snapshot,
)


class SessionMetadataStore(Protocol):
    """Small storage-lane contract used by the service runner."""

    def create_session(self, session: Session) -> Session:
        """Persist a newly-created session."""

    def update_session(self, session: Session) -> Session:
        """Persist a status or metadata update for an existing session."""

    def get_session(self, session_id: str) -> Session | None:
        """Fetch one session metadata record."""

    def list_sessions(
        self,
        *,
        room_id: str | None = None,
        status: SessionStatus | None = None,
    ) -> list[Session]:
        """List sessions, optionally constrained by room and status."""


class JsonArtifactStore(Protocol):
    """Small artifact-store contract used by the service runner."""

    def save_json(self, session_id: str, artifact_name: str, payload: object) -> str:
        """Save one JSON-native artifact and return its local reference/path."""

    def load_json(self, session_id: str, artifact_name: str) -> object:
        """Load one JSON-native artifact."""

    def load_text(self, session_id: str, artifact_name: str) -> str:
        """Load one text artifact."""

    def save_text(self, session_id: str, artifact_name: str, content: str) -> str:
        """Save one text artifact and return its local reference/path."""


@dataclass(frozen=True)
class SessionRunResult:
    """Convenience bundle returned by the local session runner."""

    session: Session
    snapshot: Snapshot
    state: CommitteeState
    house_view: HouseView
    claim_survival: list[ClaimSurvival]
    debate_trace: DebateTrace
    delta: list[DeltaItem] = field(default_factory=list)


Clock = Callable[[], datetime]
ProgressCallback = Callable[[str, str, str], None]


class SessionRunner:
    """Create, run, fetch, and delta-baseline local committee sessions."""

    def __init__(
        self,
        metadata_store: SessionMetadataStore,
        artifact_store: JsonArtifactStore,
        *,
        clock: Clock | None = None,
        llm_client: Any | None = None,
    ) -> None:
        self.metadata_store = metadata_store
        self.artifact_store = artifact_store
        self.clock = clock or (lambda: datetime.now(UTC))
        self.llm_client = llm_client

    def create_session(
        self,
        *,
        room_id: str = "macro-room",
        session_id: str | None = None,
        metadata: dict[str, object] | None = None,
    ) -> Session:
        """Create and persist one manual-trigger session metadata record."""

        session = Session(
            session_id=session_id or f"session-{uuid4().hex}",
            room_id=room_id,
            status=SessionStatus.CREATED,
            created_at=self.clock(),
            metadata=dict(metadata or {}),
        )
        return self.metadata_store.create_session(session)

    def fetch_session(self, session_id: str) -> Session | None:
        """Fetch one persisted session metadata record."""

        return self.metadata_store.get_session(session_id)

    def fetch_result(self, session_id: str) -> SessionRunResult:
        """Reload a completed session bundle from persisted metadata and artifacts."""

        session = self._require_session(session_id)
        snapshot = Snapshot.model_validate(self.artifact_store.load_json(session_id, "snapshot"))
        state = CommitteeState.model_validate(self.artifact_store.load_json(session_id, "state"))
        house_view = HouseView.model_validate(
            self.artifact_store.load_json(session_id, "house_view")
        )
        claim_survival = [
            ClaimSurvival.model_validate(item)
            for item in self._require_list_artifact(session_id, "claim_survival")
        ]
        debate_trace = DebateTrace.model_validate(
            self.artifact_store.load_json(session_id, "debate_trace")
        )
        delta = [
            DeltaItem.model_validate(item)
            for item in self._require_list_artifact(session_id, "delta")
        ]
        return SessionRunResult(
            session=session,
            snapshot=snapshot,
            state=state,
            house_view=house_view,
            claim_survival=claim_survival,
            debate_trace=debate_trace,
            delta=delta,
        )

    def fetch_snapshot(self, session_id: str) -> Snapshot:
        """Reload the prepared snapshot artifact for one session."""

        return Snapshot.model_validate(self.artifact_store.load_json(session_id, "snapshot"))

    def prepare_session(
        self,
        session_id: str,
        snapshot: Snapshot,
        *,
        metadata_update: dict[str, object] | None = None,
    ) -> Session:
        """Persist a prepared snapshot and update session metadata before run."""

        existing = self._require_session(session_id)
        if snapshot.session_id != session_id:
            raise ValueError("Prepared snapshot session_id must match the target session")
        self.artifact_store.save_json(
            session_id,
            "snapshot",
            snapshot.model_dump(mode="json"),
        )
        updated = existing.model_copy(
            update={
                "snapshot_id": snapshot.snapshot_id,
                "metadata": {
                    **existing.metadata,
                    **(metadata_update or {}),
                },
            }
        )
        self.metadata_store.update_session(updated)
        return updated

    def run_session(
        self,
        session_id: str,
        snapshot: Snapshot | None,
        *,
        attack_budget: int = 10,
        progress_callback: ProgressCallback | None = None,
    ) -> SessionRunResult:
        """Run a created session from a frozen snapshot and persist typed artifacts."""

        existing = self._require_session(session_id)
        resolved_snapshot = snapshot or self.fetch_snapshot(session_id)
        if resolved_snapshot.session_id != session_id:
            raise ValueError("Snapshot session_id must match the session being run")

        started_at = self.clock()
        running = existing.model_copy(
            update={"status": SessionStatus.RUNNING, "started_at": started_at}
        )
        self.metadata_store.update_session(running)

        try:
            workflow_result = run_committee_workflow(
                resolved_snapshot,
                room_id=existing.room_id,
                attack_budget=attack_budget,
                started_at=started_at,
                progress_callback=progress_callback,
                debate_mode=DebateMode(
                    existing.metadata.get("debate_mode", DebateMode.DETERMINISTIC.value)
                ),
                llm_client=self.llm_client,
                llm_rollout_stage=str(existing.metadata.get("llm_rollout_stage", "full")),
            )
        except Exception as exc:
            failed = running.model_copy(
                update={
                    "status": SessionStatus.FAILED,
                    "metadata": {
                        **running.metadata,
                        "error": str(exc),
                    },
                }
            )
            self.metadata_store.update_session(failed)
            if progress_callback is not None:
                progress_callback(
                    "session_failed",
                    "session",
                    f"Session failed: {exc}",
                )
            raise

        workflow_session = workflow_result.state.session
        if workflow_session is None:
            raise ValueError("Workflow completed without a session")

        completed = workflow_session.model_copy(
            update={
                "created_at": existing.created_at,
                "started_at": started_at,
                "completed_at": self.clock(),
                "metadata": {
                    **existing.metadata,
                    **workflow_session.metadata,
                },
            }
        )
        delta = self.build_delta(completed, workflow_result.house_view)
        completed = completed.model_copy(
            update={
                "metadata": {
                    **completed.metadata,
                    "delta_baseline_session_id": self._baseline_session_id(
                        completed,
                        workflow_result.house_view,
                    ),
                }
            }
        )
        state = workflow_result.state.replace("session", completed)
        result = SessionRunResult(
            session=completed,
            snapshot=resolved_snapshot,
            state=state,
            house_view=workflow_result.house_view,
            claim_survival=workflow_result.claim_survival,
            debate_trace=workflow_result.debate_trace,
            delta=delta,
        )
        self._save_result(result)
        if progress_callback is not None:
            progress_callback(
                "checkpoint_saved",
                "persistence",
                "Run artifacts persisted locally.",
            )
        self.metadata_store.update_session(completed)
        if progress_callback is not None:
            progress_callback(
                "session_completed",
                "session",
                "Session completed.",
            )
        return result

    def build_delta(
        self,
        current_session: Session,
        current_house_view: HouseView,
    ) -> list[DeltaItem]:
        """Compare against the latest previous completed session in the same room."""

        baseline = self._baseline_session(current_session, current_house_view)
        if baseline is None:
            return []

        previous_session, previous_house_view = baseline
        comparisons = {
            "us_view": (previous_house_view.us_view, current_house_view.us_view),
            "kr_view": (previous_house_view.kr_view, current_house_view.kr_view),
            "spillover_interpretation": (
                previous_house_view.spillover_interpretation,
                current_house_view.spillover_interpretation,
            ),
            "dissent": (previous_house_view.dissent, current_house_view.dissent),
        }
        return [
            DeltaItem(
                aspect=aspect,
                summary=self._delta_summary(
                    aspect,
                    previous_session.session_id,
                    previous_value,
                    current_value,
                ),
                changed=previous_value != current_value,
            )
            for aspect, (previous_value, current_value) in comparisons.items()
        ]

    def _save_result(self, result: SessionRunResult) -> None:
        from warroom.services.session_projection import derive_session_projections

        self.artifact_store.save_json(
            result.session.session_id,
            "snapshot",
            result.snapshot.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "state",
            result.state.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "house_view",
            result.house_view.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "claim_survival",
            [item.model_dump(mode="json") for item in result.claim_survival],
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "debate_trace",
            result.debate_trace.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "delta",
            [item.model_dump(mode="json") for item in result.delta],
        )
        projections = derive_session_projections(
            result.snapshot,
            result.state,
            result.claim_survival,
            result.debate_trace,
            result.delta,
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "house_report",
            projections.house_report.model_dump(mode="json"),
        )
        if projections.house_report.final_call_brief is not None:
            self.artifact_store.save_json(
                result.session.session_id,
                "final_call",
                projections.house_report.final_call_brief.model_dump(mode="json"),
            )
        self.artifact_store.save_json(
            result.session.session_id,
            "debate_consequence_trace",
            projections.debate_consequence_trace.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "geo_relationships",
            projections.geo_relationships.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "coverage",
            projections.coverage.model_dump(mode="json"),
        )
        self.artifact_store.save_json(
            result.session.session_id,
            "country_briefs",
            [item.model_dump(mode="json") for item in projections.country_briefs],
        )

    def _baseline_session_id(
        self,
        current_session: Session,
        current_house_view: HouseView,
    ) -> str | None:
        baseline = self._baseline_session(current_session, current_house_view)
        if baseline is None:
            return None
        return str(baseline[0].session_id)

    def _baseline_session(
        self,
        current_session: Session,
        current_house_view: HouseView,
    ) -> tuple[Session, HouseView] | None:
        candidates = [
            session
            for session in self.metadata_store.list_sessions(
                room_id=current_session.room_id,
                status=SessionStatus.COMPLETED,
            )
            if session.session_id != current_session.session_id
        ]
        candidates.sort(
            key=lambda session: session.completed_at or session.created_at,
            reverse=True,
        )
        for candidate in candidates:
            try:
                house_view = HouseView.model_validate(
                    self.artifact_store.load_json(candidate.session_id, "house_view")
                )
            except (FileNotFoundError, ValueError):
                continue
            if house_view.session_id == current_house_view.session_id:
                continue
            return candidate, house_view
        return None

    @staticmethod
    def _delta_summary(
        aspect: str,
        baseline_session_id: str,
        previous_value: object,
        current_value: object,
    ) -> str:
        if previous_value == current_value:
            return f"{aspect} unchanged from baseline session {baseline_session_id}."
        return f"{aspect} changed from baseline session {baseline_session_id}."

    def _require_session(self, session_id: str) -> Session:
        session = self.metadata_store.get_session(session_id)
        if session is None:
            raise ValueError(f"Unknown session_id: {session_id}")
        return session

    def _require_list_artifact(self, session_id: str, artifact_name: str) -> list[object]:
        loaded = self.artifact_store.load_json(session_id, artifact_name)
        if not isinstance(loaded, list):
            raise ValueError(f"{artifact_name} artifact must be a JSON list")
        return loaded


def run_session_from_snapshot(
    snapshot: Snapshot,
    *,
    room_id: str = "macro-room",
    attack_budget: int = 10,
    debate_mode: DebateMode = DebateMode.DETERMINISTIC,
    llm_client: Any | None = None,
) -> SessionRunResult:
    """Run one mocked/local session from an already frozen snapshot."""

    workflow_result = run_committee_workflow(
        snapshot,
        room_id=room_id,
        attack_budget=attack_budget,
        debate_mode=debate_mode,
        llm_client=llm_client,
    )
    session = workflow_result.state.session
    if session is None:
        raise ValueError("Workflow completed without a session")

    return SessionRunResult(
        session=session,
        snapshot=snapshot,
        state=workflow_result.state,
        house_view=workflow_result.house_view,
        claim_survival=workflow_result.claim_survival,
        debate_trace=workflow_result.debate_trace,
    )
