"""Session-level typed artifacts."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .claim import Claim
from .enums import ClaimAction, PacketBucket, RoleId, RuntimePhase, SessionStatus, VerdictOutcome
from .evidence import Evidence
from .regime_brief import RegimeBrief


class Session(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=1)
    room_id: str = Field(min_length=1)
    status: SessionStatus = SessionStatus.CREATED
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None
    snapshot_id: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PacketCoverage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    official_or_release_items: int = Field(ge=0)
    market_proxy_items: int = Field(ge=0)
    total_items: int = Field(ge=0)
    spillover_channels: list[str] = Field(default_factory=list)
    required_series_present: list[str] = Field(default_factory=list)


class PacketSufficiency(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    bucket: PacketBucket
    is_sufficient: bool
    missing_requirements: list[str] = Field(default_factory=list)
    coverage: PacketCoverage


class Packet(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    packet_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    snapshot_id: str = Field(min_length=1)
    bucket: PacketBucket
    evidence_ids: list[str] = Field(default_factory=list)
    generated_at: datetime


class Snapshot(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    snapshot_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    built_at: datetime
    evidence_items: list[Evidence] = Field(default_factory=list)
    packets: list[Packet] = Field(default_factory=list)
    packet_sufficiency: dict[PacketBucket, PacketSufficiency] = Field(default_factory=dict)
    translation_failure_ids: list[str] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class DebateMessage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    turn_index: int = Field(ge=0)
    role: RoleId
    phase: RuntimePhase
    text: str = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    short_data_used_note: str = Field(min_length=1)


class ChallengeAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    assignment_id: str = Field(min_length=1)
    target_claim_id: str = Field(min_length=1)
    attacker_manager_id: RoleId
    target_manager_id: RoleId
    challenge_priority: float = Field(ge=0.0, le=1.0)
    required_attack_angle: str | None = None


class RiskReview(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    review_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    top_portfolio_risks: list[str] = Field(default_factory=list)
    top_breakpoints: list[str] = Field(default_factory=list)
    top_correlation_shocks: list[str] = Field(default_factory=list)
    top_liquidity_or_funding_risks: list[str] = Field(default_factory=list)
    top_policy_surprise_risks: list[str] = Field(default_factory=list)
    guardrail_notes: list[str] = Field(default_factory=list)


class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    verdict_id: str = Field(min_length=1)
    claim_id: str = Field(min_length=1)
    verdict: VerdictOutcome
    rationale: str = Field(min_length=1)
    evidence_ids: list[str] = Field(default_factory=list)


class ClaimSurvival(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    claim_id: str = Field(min_length=1)
    surviving: bool
    final_action: ClaimAction
    verdict: VerdictOutcome | None = None


class DebateTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=1)
    messages: list[DebateMessage] = Field(default_factory=list)


class HouseView(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    session_id: str = Field(min_length=1)
    us_view: str = Field(min_length=1)
    kr_view: str = Field(min_length=1)
    spillover_interpretation: str = Field(min_length=1)
    dissent: list[str] = Field(default_factory=list)


class HouseReport(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    us_view: str = Field(min_length=1)
    kr_view: str = Field(min_length=1)
    spillover_interpretation: str = Field(min_length=1)
    final_call: str = Field(min_length=1)
    confidence: float = Field(ge=0.0, le=1.0)
    dissent: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    consequence_ids: list[str] = Field(default_factory=list)


class DebateConsequenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    type: str = Field(min_length=1)
    label: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    message_ids: list[str] = Field(default_factory=list)
    claim_ids: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    affected_countries: list[str] = Field(default_factory=list)


class DebateConsequenceTrace(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    items: list[DebateConsequenceItem] = Field(default_factory=list)


class GeoNode(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    country_code: str = Field(min_length=1)
    country_name: str = Field(min_length=1)
    region: str = Field(min_length=1)
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    weight: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    message_ids: list[str] = Field(default_factory=list)
    top_channels: list[str] = Field(default_factory=list)


class GeoArc(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(min_length=1)
    source_country_code: str = Field(min_length=1)
    target_country_code: str = Field(min_length=1)
    relation_type: str = Field(min_length=1)
    intensity: float = Field(ge=0.0, le=1.0)
    summary: str = Field(min_length=1)
    evidence_refs: list[str] = Field(default_factory=list)
    message_ids: list[str] = Field(default_factory=list)


class GeoRelationships(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    nodes: list[GeoNode] = Field(default_factory=list)
    arcs: list[GeoArc] = Field(default_factory=list)


class CoverageSummary(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    countries_covered: list[str] = Field(default_factory=list)
    packet_status: dict[str, bool] = Field(default_factory=dict)
    missing_regions: list[str] = Field(default_factory=list)
    last_updated_at: datetime


class CountryBrief(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    country_code: str = Field(min_length=1)
    country_name: str = Field(min_length=1)
    region: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    tags: list[str] = Field(default_factory=list)
    evidence_refs: list[str] = Field(default_factory=list)
    consequence_ids: list[str] = Field(default_factory=list)
    message_ids: list[str] = Field(default_factory=list)


class DeltaItem(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    aspect: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    changed: bool


class Checkpoint(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    checkpoint_id: str = Field(min_length=1)
    session_id: str = Field(min_length=1)
    phase: RuntimePhase
    created_at: datetime
    metadata: dict[str, Any] = Field(default_factory=dict)


class SessionArtifacts(BaseModel):
    """Convenience bundle for session-shaped state transitions."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    session: Session
    snapshot: Snapshot | None = None
    regime_brief: RegimeBrief | None = None
    claims: list[Claim] = Field(default_factory=list)
