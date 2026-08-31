"""Small concrete role metadata map for the MVP runtime."""

from __future__ import annotations

from dataclasses import dataclass

from warroom.models.enums import PacketBucket, RoleId, RuntimePhase


@dataclass(frozen=True)
class RoleMetadata:
    """Static metadata needed by prompt assembly and role-integrity checks."""

    role_id: RoleId
    display_name: str
    phase: RuntimePhase
    required_packets: tuple[PacketBucket, ...]
    expected_outputs: tuple[str, ...]
    read_only: bool = False
    allowed_phases: tuple[RuntimePhase, ...] = ()

    def __post_init__(self) -> None:
        if not self.allowed_phases:
            object.__setattr__(self, "allowed_phases", (self.phase,))


MANAGER_ALLOWED_PHASES = (
    RuntimePhase.OPENING_CLAIMS,
    RuntimePhase.ATTACK_DRAFTS,
    RuntimePhase.REBUTTALS,
)
MANAGER_OUTPUTS = ("Claim", "Attack", "Rebuttal")


ROLE_METADATA: dict[RoleId, RoleMetadata] = {
    RoleId.EVIDENCE_CURATOR: RoleMetadata(
        role_id=RoleId.EVIDENCE_CURATOR,
        display_name="Evidence Curator",
        phase=RuntimePhase.SESSION_BUILD,
        required_packets=(),
        expected_outputs=("Evidence", "Snapshot"),
        read_only=True,
    ),
    RoleId.MACRO_REGIME_ANALYST: RoleMetadata(
        role_id=RoleId.MACRO_REGIME_ANALYST,
        display_name="Macro Regime Analyst",
        phase=RuntimePhase.MACRO_PRE_READ,
        required_packets=(PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=("RegimeBrief",),
        read_only=True,
    ),
    RoleId.US_EQUITY_MANAGER: RoleMetadata(
        role_id=RoleId.US_EQUITY_MANAGER,
        display_name="U.S. Equity Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.US_GROWTH_TECH_MANAGER: RoleMetadata(
        role_id=RoleId.US_GROWTH_TECH_MANAGER,
        display_name="U.S. Growth-Tech Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.US_RATES_MANAGER: RoleMetadata(
        role_id=RoleId.US_RATES_MANAGER,
        display_name="U.S. Rates Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.KOREA_EQUITY_MANAGER: RoleMetadata(
        role_id=RoleId.KOREA_EQUITY_MANAGER,
        display_name="Korea Equity Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.KR, PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.KOREA_RATES_FX_MANAGER: RoleMetadata(
        role_id=RoleId.KOREA_RATES_FX_MANAGER,
        display_name="Korea Rates-FX Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.KR, PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.REAL_ASSETS_MANAGER: RoleMetadata(
        role_id=RoleId.REAL_ASSETS_MANAGER,
        display_name="Real Assets Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.EM_SPILLOVER_MANAGER: RoleMetadata(
        role_id=RoleId.EM_SPILLOVER_MANAGER,
        display_name="EM / Spillover Manager",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=MANAGER_OUTPUTS,
        allowed_phases=MANAGER_ALLOWED_PHASES,
    ),
    RoleId.MODERATOR: RoleMetadata(
        role_id=RoleId.MODERATOR,
        display_name="Moderator",
        phase=RuntimePhase.MODERATOR_SELECTION,
        required_packets=(),
        expected_outputs=("ChallengeAssignment",),
    ),
    RoleId.RISK_MANAGER: RoleMetadata(
        role_id=RoleId.RISK_MANAGER,
        display_name="Risk Manager",
        phase=RuntimePhase.RISK_REVIEW,
        required_packets=(),
        expected_outputs=("RiskReview",),
    ),
    RoleId.ARBITER: RoleMetadata(
        role_id=RoleId.ARBITER,
        display_name="Arbiter",
        phase=RuntimePhase.ARBITRATION,
        required_packets=(),
        expected_outputs=("Verdict",),
    ),
    RoleId.PORTFOLIO_MANAGER: RoleMetadata(
        role_id=RoleId.PORTFOLIO_MANAGER,
        display_name="Portfolio Manager",
        phase=RuntimePhase.PM_SYNTHESIS,
        required_packets=(),
        expected_outputs=("HouseView",),
        allowed_phases=(RuntimePhase.PM_CHALLENGER_PASS, RuntimePhase.PM_SYNTHESIS),
    ),
    RoleId.MACRO_ANALYST: RoleMetadata(
        role_id=RoleId.MACRO_ANALYST,
        display_name="Macro Analyst",
        phase=RuntimePhase.MACRO_PRE_READ,
        required_packets=(PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER),
        expected_outputs=("AnalystBrief",),
        read_only=True,
    ),
    RoleId.GEOPOLITICAL_ANALYST: RoleMetadata(
        role_id=RoleId.GEOPOLITICAL_ANALYST,
        display_name="Geopolitical Analyst",
        phase=RuntimePhase.OPENING_CLAIMS,
        required_packets=(PacketBucket.GLOBAL_SPILLOVER,),
        expected_outputs=("AnalystBrief",),
        read_only=True,
    ),
    RoleId.CRITIC: RoleMetadata(
        role_id=RoleId.CRITIC,
        display_name="Critic",
        phase=RuntimePhase.ARBITRATION,
        required_packets=(),
        expected_outputs=("CriticReview",),
        read_only=True,
    ),
    RoleId.REPORT_WRITER: RoleMetadata(
        role_id=RoleId.REPORT_WRITER,
        display_name="Report Writer",
        phase=RuntimePhase.PM_SYNTHESIS,
        required_packets=(),
        expected_outputs=("FinalReport",),
    ),
}


def get_role_metadata(role_id: RoleId) -> RoleMetadata:
    """Return metadata for a canonical MVP role."""

    return ROLE_METADATA[role_id]


def roles_for_phase(phase: RuntimePhase) -> tuple[RoleMetadata, ...]:
    """Return roles assigned to a runtime phase in stable role-id order."""

    return tuple(metadata for metadata in ROLE_METADATA.values() if metadata.phase is phase)
