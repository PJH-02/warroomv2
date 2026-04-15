"""Attack artifact."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field

from .enums import RoleId


class Attack(BaseModel):
    """Structured attack against a selected claim."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    attack_id: str = Field(min_length=1)
    attacker_manager_id: RoleId
    target_claim_id: str = Field(min_length=1)
    attack_type: str = Field(min_length=1)
    attack_text: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)
    severity: float = Field(ge=0.0, le=1.0)
