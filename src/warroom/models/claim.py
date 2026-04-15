"""Opening claim model."""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .enums import AssetScope, CountryScope, RoleId, Stance


class Claim(BaseModel):
    """Typed market-facing claim."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    claim_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    manager_id: RoleId
    country_scope: CountryScope
    asset_scope: AssetScope
    thesis: str = Field(min_length=1)
    stance: Stance
    confidence: float = Field(ge=0.0, le=1.0)
    support_evidence_ids: list[str] = Field(min_length=2)
    expected_counterarguments: list[str] = Field(default_factory=list)
    required_packets_present: bool
    us_spillover_reasoning: str | None = None

    @model_validator(mode="after")
    def validate_korea_spillover_requirement(self) -> "Claim":
        if self.country_scope is CountryScope.KR and not self.us_spillover_reasoning:
            raise ValueError("Korea-facing claims must include U.S. spillover reasoning")
        return self
