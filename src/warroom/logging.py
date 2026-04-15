"""Small local logging helpers for the MVP runtime.

The project is local-first and single-user, so logging stays deliberately simple:
callers can configure the ``warroom`` logger once for CLI/API entry points and tests can
inject a stream without touching global stdout/stderr.
"""

from __future__ import annotations

import logging
import os
from typing import TextIO

DEFAULT_LOG_FORMAT = "%(asctime)s %(levelname)s %(name)s %(message)s"
DEFAULT_LOG_LEVEL = "INFO"


def configure_logging(
    level: str | int | None = None,
    *,
    stream: TextIO | None = None,
) -> logging.Logger:
    """Configure and return the package logger without duplicate handlers."""

    logger = logging.getLogger("warroom")
    logger.handlers.clear()
    logger.setLevel(_resolve_level(level))
    logger.propagate = False

    handler = logging.StreamHandler(stream)
    handler.setFormatter(logging.Formatter(DEFAULT_LOG_FORMAT))
    logger.addHandler(handler)
    return logger


def get_logger(name: str | None = None) -> logging.Logger:
    """Return a child of the package logger for local runtime modules."""

    if name is None or not name.strip():
        return logging.getLogger("warroom")
    return logging.getLogger(f"warroom.{name.strip()}")


def _resolve_level(level: str | int | None) -> int:
    if isinstance(level, int):
        return level
    requested = (level or os.getenv("WARROOM_LOG_LEVEL") or DEFAULT_LOG_LEVEL).upper()
    resolved = logging.getLevelName(requested)
    if isinstance(resolved, int):
        return resolved
    raise ValueError(f"Unknown WARROOM_LOG_LEVEL: {requested}")
