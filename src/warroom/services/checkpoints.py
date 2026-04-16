"""Local checkpoint save/restore service for committee state."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from warroom.graph.state import CommitteeState
from warroom.models.enums import RuntimePhase
from warroom.models.session import Checkpoint


class CheckpointPayload(BaseModel):
    """Serialized checkpoint record written to disk."""

    model_config = ConfigDict(extra="forbid")

    checkpoint: Checkpoint
    state: CommitteeState


@dataclass(frozen=True)
class SavedCheckpoint:
    """Checkpoint result containing the file path and restored state shape."""

    checkpoint: Checkpoint
    state: CommitteeState
    path: Path


class CheckpointService:
    """Save and restore JSON checkpoints under one local directory."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def save(
        self,
        state: CommitteeState,
        phase: RuntimePhase,
        *,
        checkpoint_id: str | None = None,
        created_at: datetime | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> SavedCheckpoint:
        if state.session is None:
            raise ValueError("Cannot checkpoint state before a session exists")
        timestamp = created_at or datetime.now(UTC)
        resolved_id = checkpoint_id or (
            f"{state.session.session_id}:{phase.value}:{timestamp.isoformat()}"
        )
        checkpoint = Checkpoint(
            checkpoint_id=resolved_id,
            session_id=state.session.session_id,
            phase=phase,
            created_at=timestamp,
            metadata=metadata or {},
        )
        state_with_checkpoint = state.append("checkpoints", checkpoint)
        payload = CheckpointPayload(checkpoint=checkpoint, state=state_with_checkpoint)
        path = self.path_for(resolved_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(payload.model_dump_json(indent=2), encoding="utf-8")
        return SavedCheckpoint(checkpoint=checkpoint, state=state_with_checkpoint, path=path)

    def restore(self, checkpoint_id: str) -> SavedCheckpoint:
        path = self.path_for(checkpoint_id)
        payload = CheckpointPayload.model_validate_json(path.read_text(encoding="utf-8"))
        return SavedCheckpoint(checkpoint=payload.checkpoint, state=payload.state, path=path)

    def path_for(self, checkpoint_id: str) -> Path:
        safe_id = checkpoint_id.replace("/", "_").replace(":", "_")
        return self.root / f"{safe_id}.json"
