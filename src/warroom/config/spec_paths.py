"""Resolve contract/spec paths in source and installed runtime layouts."""

from __future__ import annotations

from pathlib import Path


def resolve_spec_root() -> Path:
    """Return the spec root for source-tree and installed-app layouts."""

    candidates = [
        Path.cwd() / "spec",
        Path(__file__).resolve().parents[3] / "spec",
        Path(__file__).resolve().parents[4] / "spec",
    ]
    for candidate in candidates:
        if candidate.is_dir():
            return candidate
    raise FileNotFoundError("Unable to locate spec/ directory for runtime contracts")


def resolve_spec_file(*parts: str) -> Path:
    """Resolve one file under the spec root."""

    path = resolve_spec_root().joinpath(*parts)
    if not path.is_file():
        raise FileNotFoundError(f"Missing spec file: {path}")
    return path
