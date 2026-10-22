"""Minimal project-local .env loading without adding a runtime dependency."""

from __future__ import annotations

import os
from collections.abc import MutableMapping
from pathlib import Path


def load_project_env(
    *,
    path: Path | None = None,
    environ: MutableMapping[str, str] | None = None,
) -> MutableMapping[str, str]:
    """Load unquoted ``NAME=value`` lines, preserving already-exported process values.

    The parser intentionally supports the repository's simple secret file format only.
    It never logs values, expands shell expressions, or treats the file as executable code.
    """

    target = environ if environ is not None else os.environ
    env_path = path or Path.cwd() / ".env"
    try:
        lines = env_path.read_text(encoding="utf-8").splitlines()
    except FileNotFoundError:
        return target
    for line in lines:
        parsed = _parse_assignment(line)
        if parsed is None:
            continue
        name, value = parsed
        target.setdefault(name, value)
    return target


def _parse_assignment(line: str) -> tuple[str, str] | None:
    stripped = line.strip()
    if not stripped or stripped.startswith("#") or "=" not in stripped:
        return None
    name, value = stripped.split("=", maxsplit=1)
    name = name.strip()
    if not name or not (name[0].isalpha() or name[0] == "_"):
        return None
    if not all(character.isalnum() or character == "_" for character in name):
        return None
    return name, value.strip().strip('"').strip("'")
