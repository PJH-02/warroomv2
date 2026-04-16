"""Snapshot serving routes for the macro intelligence dashboard."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse

from warroom.summarizer.deterministic import format_export_text
from warroom.models.session import Snapshot

from .dependencies import get_session_runner

router = APIRouter(prefix="/api/snapshots", tags=["snapshots"])

SNAPSHOT_DIR = Path(".warroom/snapshots")


def _load_snapshot_json(path: Path) -> dict:
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Snapshot not found")
    return json.loads(path.read_text())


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
    from warroom.summarizer.deterministic import summarize_snapshot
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
    """List available snapshot files."""
    if not SNAPSHOT_DIR.is_dir():
        return []
    return sorted(
        [f.stem for f in SNAPSHOT_DIR.glob("*.json") if f.name != "latest.json"],
        reverse=True,
    )


@router.get("/{snapshot_id}")
def get_snapshot(snapshot_id: str) -> dict:
    """Serve a specific historical snapshot."""
    return _load_snapshot_json(SNAPSHOT_DIR / f"{snapshot_id}.json")
