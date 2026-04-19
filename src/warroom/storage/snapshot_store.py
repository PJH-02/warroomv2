"""Helpers for persisting and loading snapshot history/latest payloads."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, cast

from warroom.models.session import Snapshot

DEFAULT_SNAPSHOT_DIR = Path(".warroom/snapshots")


@dataclass(frozen=True)
class PersistedSnapshot:
    """Filesystem paths written for one snapshot persist operation."""

    history_path: Path
    latest_path: Path
    payload: dict[str, Any]


def snapshot_file_stem(snapshot_id: str) -> str:
    """Return a filesystem-safe stem for a snapshot id."""

    sanitized = re.sub(r"[^A-Za-z0-9._-]+", "_", snapshot_id).strip("._")
    return sanitized or "snapshot"


def snapshot_path_for_id(
    snapshot_id: str,
    *,
    snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR,
) -> Path:
    """Resolve the persisted history file path for one snapshot id."""

    return snapshot_dir / f"{snapshot_file_stem(snapshot_id)}.json"


def build_snapshot_payload(
    snapshot: Snapshot,
    *,
    preparation_metadata: dict[str, Any] | None = None,
    collected_at: datetime | None = None,
) -> dict[str, Any]:
    """Create the JSON payload written to history/latest files."""

    payload = cast(dict[str, Any], snapshot.model_dump(mode="json"))
    payload["_collected_at"] = (collected_at or datetime.now(UTC)).isoformat()
    if preparation_metadata:
        payload["_preparation_metadata"] = preparation_metadata
    return payload


def persist_snapshot(
    snapshot: Snapshot,
    *,
    snapshot_dir: Path = DEFAULT_SNAPSHOT_DIR,
    preparation_metadata: dict[str, Any] | None = None,
    collected_at: datetime | None = None,
) -> PersistedSnapshot:
    """Persist one snapshot to timestamped history plus the stable latest pointer."""

    snapshot_dir.mkdir(parents=True, exist_ok=True)
    payload = build_snapshot_payload(
        snapshot,
        preparation_metadata=preparation_metadata,
        collected_at=collected_at,
    )
    history_path = snapshot_path_for_id(snapshot.snapshot_id, snapshot_dir=snapshot_dir)
    latest_path = snapshot_dir / "latest.json"
    encoded = json.dumps(payload, indent=2)
    history_path.write_text(encoded, encoding="utf-8")
    latest_path.write_text(encoded, encoding="utf-8")
    return PersistedSnapshot(history_path=history_path, latest_path=latest_path, payload=payload)


def read_snapshot_payload(path: Path) -> dict[str, Any]:
    """Read one persisted snapshot JSON payload."""

    return cast(dict[str, Any], json.loads(path.read_text(encoding="utf-8")))
