"""Role-integrity and ref-based artifact validators."""

from __future__ import annotations

from collections.abc import Iterable

from warroom.config.roles import get_role_metadata
from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import CountryScope, RoleId, RuntimePhase
from warroom.models.evidence import Evidence
from warroom.models.rebuttal import Rebuttal
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import (
    ChallengeAssignment,
    DebateMessage,
    HouseView,
    RiskReview,
    Snapshot,
    Verdict,
)


class RoleIntegrityError(ValueError):
    """Raised when a role emits artifacts outside its MVP contract."""


ARTIFACT_OUTPUTS: dict[type[object], str] = {
    Evidence: "Evidence",
    Snapshot: "Snapshot",
    RegimeBrief: "RegimeBrief",
    Claim: "Claim",
    ChallengeAssignment: "ChallengeAssignment",
    Attack: "Attack",
    Rebuttal: "Rebuttal",
    RiskReview: "RiskReview",
    Verdict: "Verdict",
    HouseView: "HouseView",
}


def validate_role_phase(role_id: RoleId, phase: RuntimePhase) -> None:
    """Reject a role acting outside its allowed runtime phases."""

    metadata = get_role_metadata(role_id)
    if phase not in metadata.allowed_phases:
        allowed = ", ".join(item.value for item in metadata.allowed_phases)
        raise RoleIntegrityError(
            f"{role_id.value} cannot act during {phase.value}; allowed phases: {allowed}"
        )


def validate_role_output(role_id: RoleId, artifact: object) -> None:
    """Reject artifact types that are not allowed for the role."""

    output_name = _artifact_output_name(artifact)
    allowed = get_role_metadata(role_id).expected_outputs
    if output_name not in allowed:
        raise RoleIntegrityError(
            f"{role_id.value} cannot emit {output_name}; allowed outputs: {', '.join(allowed)}"
        )


def validate_evidence_refs_exist(refs: Iterable[str], snapshot: Snapshot) -> None:
    """Reject evidence refs that are not present in the frozen snapshot universe."""

    evidence_ids = {item.evidence_id for item in snapshot.evidence_items}
    missing = sorted({ref for ref in refs if ref not in evidence_ids})
    if missing:
        raise RoleIntegrityError("Unknown evidence refs: " + ", ".join(missing))


def validate_claim_integrity(claim: Claim, snapshot: Snapshot) -> None:
    """Validate a claim stays inside ref-based and Korea-spillover contracts."""

    validate_role_output(claim.manager_id, claim)
    validate_evidence_refs_exist(claim.support_evidence_ids, snapshot)
    if claim.country_scope is CountryScope.KR and not claim.us_spillover_reasoning:
        raise RoleIntegrityError("Korea-facing claims require U.S. spillover reasoning")
    if not claim.required_packets_present:
        raise RoleIntegrityError("Claims must self-report required packet sufficiency")


def validate_debate_message(message: DebateMessage, snapshot: Snapshot) -> None:
    """Validate conversation-panel messages retain role labels and evidence refs."""

    validate_role_phase(message.role, message.phase)
    validate_evidence_refs_exist(message.evidence_refs, snapshot)
    if not message.short_data_used_note.strip():
        raise RoleIntegrityError("Debate messages require short_data_used_note")


def _artifact_output_name(artifact: object) -> str:
    for artifact_type, output_name in ARTIFACT_OUTPUTS.items():
        if isinstance(artifact, artifact_type):
            return output_name
    raise RoleIntegrityError(f"Unsupported artifact type: {type(artifact).__name__}")
