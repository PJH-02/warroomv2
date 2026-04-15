from __future__ import annotations

import json
from pathlib import Path

import pytest

from warroom.storage.artifact_store import FileSystemArtifactStore


def test_filesystem_artifact_store_saves_and_loads_json_artifacts(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    payload = {
        "session_id": "session-a",
        "kind": "house_view",
        "refs": ["evidence-1", "evidence-2"],
        "nested": {"dissent": ["risk manager disagrees"]},
    }

    uri = store.save_json("session-a", "house_view", payload)

    assert uri == "session-a/house_view.json"
    assert store.load_json("session-a", "house_view") == payload
    assert json.loads((tmp_path / "artifacts" / uri).read_text(encoding="utf-8")) == payload


def test_filesystem_artifact_store_overwrites_atomically(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")

    store.save_json("session-a", "checkpoint", {"phase": "session_build"})
    store.save_json("session-a", "checkpoint", {"phase": "pm_synthesis"})

    assert store.load_json("session-a", "checkpoint") == {"phase": "pm_synthesis"}
    assert not list((tmp_path / "artifacts" / "session-a").glob("*.tmp"))


def test_filesystem_artifact_store_deletes_json_artifacts(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")
    store.save_json("session-a", "delta", [])

    assert store.delete_json("session-a", "delta") is True
    assert store.delete_json("session-a", "delta") is False


def test_filesystem_artifact_store_rejects_path_traversal(tmp_path: Path) -> None:
    store = FileSystemArtifactStore(tmp_path / "artifacts")

    with pytest.raises(ValueError, match="path separators"):
        store.save_json("session-a", "../house_view", {})

    with pytest.raises(ValueError, match="non-empty"):
        store.load_json(".", "house_view")
