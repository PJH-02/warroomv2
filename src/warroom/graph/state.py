"""Reducer-safe committee state."""

from __future__ import annotations

from typing import Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field

from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.rebuttal import Rebuttal
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import (
    ChallengeAssignment,
    Checkpoint,
    HouseView,
    RiskReview,
    Session,
    Snapshot,
    Verdict,
)


class CommitteeState(BaseModel):
    """JSON-native state with explicit replace-vs-append semantics."""

    model_config = ConfigDict(extra="forbid")

    REPLACE_FIELDS: ClassVar[frozenset[str]] = frozenset(
        {"session", "snapshot", "regime_brief", "risk_review", "house_view", "metadata"}
    )
    APPEND_FIELDS: ClassVar[frozenset[str]] = frozenset(
        {
            "claims",
            "challenge_assignments",
            "attacks",
            "rebuttals",
            "verdicts",
            "checkpoints",
            "errors",
        }
    )

    session: Session | None = None
    snapshot: Snapshot | None = None
    regime_brief: RegimeBrief | None = None
    risk_review: RiskReview | None = None
    house_view: HouseView | None = None
    claims: list[Claim] = Field(default_factory=list)
    challenge_assignments: list[ChallengeAssignment] = Field(default_factory=list)
    attacks: list[Attack] = Field(default_factory=list)
    rebuttals: list[Rebuttal] = Field(default_factory=list)
    verdicts: list[Verdict] = Field(default_factory=list)
    checkpoints: list[Checkpoint] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)

    def replace(self, field_name: str, value: object) -> Self:
        if field_name not in self.REPLACE_FIELDS:
            raise ValueError(f"{field_name!r} is not a replace field")
        return self.model_copy(update={field_name: value})

    def append(self, field_name: str, value: object) -> Self:
        if field_name not in self.APPEND_FIELDS:
            raise ValueError(f"{field_name!r} is not an append field")
        current = getattr(self, field_name)
        if not isinstance(current, list):
            raise TypeError(f"{field_name!r} is not list-backed")
        return self.model_copy(update={field_name: [*current, value]})
