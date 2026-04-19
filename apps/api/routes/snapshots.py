"""Snapshot serving routes for the macro intelligence dashboard."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

from fastapi import APIRouter, HTTPException
from fastapi.responses import PlainTextResponse

from warroom.models.session import Snapshot
from warroom.storage.snapshot_store import (
    DEFAULT_SNAPSHOT_DIR,
    read_snapshot_payload,
    snapshot_path_for_id,
)
from warroom.summarizer.deterministic import format_export_text, summarize_snapshot

router = APIRouter(prefix="/api/snapshots", tags=["snapshots"])

SNAPSHOT_DIR = DEFAULT_SNAPSHOT_DIR


def _load_snapshot_json(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return cast(dict[str, Any], read_snapshot_payload(path))


def _load_snapshot_model(path: Path) -> Snapshot:
    data = _load_snapshot_json(path)
    try:
        snapshot_payload = {key: value for key, value in data.items() if not key.startswith('_')}
        snapshot = Snapshot.model_validate(snapshot_payload)
        preparation_metadata = data.get('_preparation_metadata')
        if isinstance(preparation_metadata, dict):
            snapshot = snapshot.model_copy(
                update={
                    'metadata': {
                        **snapshot.metadata,
                        **preparation_metadata,
                    }
                }
            )
        return snapshot
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse snapshot: {exc}") from exc


@router.get("/latest")
def get_latest_snapshot() -> dict[str, Any]:
    """Serve the most recent persisted snapshot."""
    return _load_snapshot_json(SNAPSHOT_DIR / "latest.json")


@router.get("/latest/summary")
def get_latest_summary() -> dict[str, Any]:
    """Serve a deterministic summary of the latest snapshot."""
    snapshot = _load_snapshot_model(SNAPSHOT_DIR / "latest.json")
    return cast(dict[str, Any], summarize_snapshot(snapshot))


@router.get("/latest/export", response_class=PlainTextResponse)
def get_latest_export() -> str:
    """Serve clipboard-ready formatted text for pasting into ChatGPT/Claude."""
    snapshot = _load_snapshot_model(SNAPSHOT_DIR / "latest.json")
    return cast(str, format_export_text(snapshot))


@router.get("/list")
def list_snapshots() -> list[str]:
    """List available snapshot ids."""
    if not SNAPSHOT_DIR.is_dir():
        return []
    snapshot_ids: list[str] = []
    for path in sorted(SNAPSHOT_DIR.glob("*.json"), reverse=True):
        if path.name == "latest.json":
            continue
        payload = read_snapshot_payload(path)
        snapshot_ids.append(str(payload.get("snapshot_id", path.stem)))
    return snapshot_ids


@router.get("/{snapshot_id}")
def get_snapshot(snapshot_id: str) -> dict[str, Any]:
    """Serve a specific historical snapshot."""
    return _load_snapshot_json(snapshot_path_for_id(snapshot_id, snapshot_dir=SNAPSHOT_DIR))
