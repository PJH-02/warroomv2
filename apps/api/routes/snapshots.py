"""Snapshot serving routes for the macro intelligence dashboard."""

from __future__ import annotations

from pathlib import Path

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


def _load_snapshot_json(path: Path) -> dict:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return read_snapshot_payload(path)


@router.get("/latest")
def get_latest_snapshot() -> dict:
    """Serve the most recent persisted snapshot."""
    return _load_snapshot_json(SNAPSHOT_DIR / "latest.json")


@router.get("/latest/summary")
def get_latest_summary() -> dict:
    """Serve a deterministic summary of the latest snapshot."""
    data = _load_snapshot_json(SNAPSHOT_DIR / "latest.json")
    try:
        snapshot = Snapshot.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse snapshot: {exc}") from exc
    return summarize_snapshot(snapshot)


@router.get("/latest/export", response_class=PlainTextResponse)
def get_latest_export() -> str:
    """Serve clipboard-ready formatted text for pasting into ChatGPT/Claude."""
    data = _load_snapshot_json(SNAPSHOT_DIR / "latest.json")
    try:
        snapshot = Snapshot.model_validate(data)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Failed to parse snapshot: {exc}") from exc
    return format_export_text(snapshot)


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
def get_snapshot(snapshot_id: str) -> dict:
    """Serve a specific historical snapshot."""
    return _load_snapshot_json(snapshot_path_for_id(snapshot_id, snapshot_dir=SNAPSHOT_DIR))
