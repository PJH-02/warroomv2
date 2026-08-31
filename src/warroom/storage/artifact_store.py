"""Concrete local filesystem JSON artifact store."""

from __future__ import annotations

import json
import os
from pathlib import Path


class FileSystemArtifactStore:
    """Persist and reload JSON-native session artifacts on the local filesystem."""

    def __init__(self, root_path: str | Path) -> None:
        self.root_path = Path(root_path)
        self.root_path.mkdir(parents=True, exist_ok=True)

    def save_json(self, session_id: str, artifact_name: str, payload: object) -> str:
        """Save one JSON artifact atomically and return its relative local reference."""

        artifact_path = self._artifact_path(session_id, artifact_name)
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = artifact_path.with_name(f".{artifact_path.name}.tmp")
        with temp_path.open("w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(temp_path, artifact_path)
        return artifact_path.relative_to(self.root_path).as_posix()

    def load_json(self, session_id: str, artifact_name: str) -> object:
        """Load one JSON artifact by session and artifact name."""

        artifact_path = self._artifact_path(session_id, artifact_name)
        with artifact_path.open(encoding="utf-8") as handle:
            return json.load(handle)

    def load_text(self, session_id: str, artifact_name: str) -> str:
        """Load one UTF-8 text artifact by session and artifact name."""

        artifact_path = self._artifact_path(session_id, artifact_name, suffix=".md")
        return artifact_path.read_text(encoding="utf-8")

    def save_text(self, session_id: str, artifact_name: str, content: str) -> str:
        """Save one UTF-8 text artifact atomically and return its relative reference."""

        artifact_path = self._artifact_path(session_id, artifact_name, suffix=".md")
        artifact_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = artifact_path.with_name(f".{artifact_path.name}.tmp")
        temp_path.write_text(content, encoding="utf-8")
        os.replace(temp_path, artifact_path)
        return artifact_path.relative_to(self.root_path).as_posix()

    def delete_json(self, session_id: str, artifact_name: str) -> bool:
        """Delete one artifact file if it exists."""

        artifact_path = self._artifact_path(session_id, artifact_name)
        if not artifact_path.exists():
            return False
        artifact_path.unlink()
        return True

    def _artifact_path(self, session_id: str, artifact_name: str, *, suffix: str = ".json") -> Path:
        session_segment = self._safe_segment(session_id)
        artifact_segment = self._safe_segment(artifact_name)
        return self.root_path / session_segment / f"{artifact_segment}{suffix}"

    @staticmethod
    def _safe_segment(value: str) -> str:
        if not value or value in {".", ".."}:
            raise ValueError("Storage path segment must be non-empty and local")
        if "/" in value or "\\" in value:
            raise ValueError("Storage path segment must not contain path separators")
        return value
