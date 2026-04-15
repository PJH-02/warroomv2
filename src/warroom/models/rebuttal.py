"""Rebuttal artifact."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .enums import ClaimAction


class Rebuttal(BaseModel):
    """Structured rebuttal emitted after attacks are known."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    rebuttal_id: str = Field(min_length=1)
    target_claim_id: str = Field(min_length=1)
    rebuttal_text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)
    revised_confidence: float = Field(ge=0.0, le=1.0)
    resulting_action: ClaimAction
    child_claim_ids: list[str] = Field(default_factory=list)
