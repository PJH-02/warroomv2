"""Macro pre-read artifact."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class RegimeBrief(BaseModel):
    """Read-only regime artifact emitted before the debate starts."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    brief_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    regime_label: str = Field(min_length=1)
    key_drivers: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    spillover_summary: str = Field(min_length=1)
