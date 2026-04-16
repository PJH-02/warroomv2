from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from warroom.models.claim import Claim
from warroom.models.enums import (
    AssetScope,
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    RoleId,
    RuntimePhase,
    Stance,
)
from warroom.models.evidence import Evidence
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import DebateMessage, Snapshot
from warroom.services.validators import (
    RoleIntegrityError,
    validate_claim_integrity,
    validate_debate_message,
    validate_evidence_refs_exist,
    validate_role_output,
    validate_role_phase,
)


def make_snapshot() -> Snapshot:
    observed_at = datetime(2026, 4, 10, tzinfo=UTC)
    evidence = [
        Evidence(
            evidence_id="ev-1",
            semantic_key="us.cpi_headline",
            provider="fixture",
            source_family="fixture",
            category=EvidenceCategory.MACRO_SERIES,
            country_scope=CountryScope.US,
            title="US CPI",
            summary="Inflation cooled.",
            observed_at=observed_at,
            source_url="https://example.com/ev-1",
            packet_targets=[PacketBucket.US],
        ),
        Evidence(
            evidence_id="ev-2",
            semantic_key="kr.usdkrw_spot",
            provider="fixture",
            source_family="fixture",
            category=EvidenceCategory.MARKET_PROXY,
            country_scope=CountryScope.KR,
            title="USD/KRW",
            summary="KRW strengthened.",
            observed_at=observed_at,
            source_url="https://example.com/ev-2",
            packet_targets=[PacketBucket.KR],
        ),
    ]
    return Snapshot(
        snapshot_id="snapshot-1",
        session_id="session-1",
        built_at=observed_at,
        evidence_items=evidence,
    )


def test_role_phase_rejects_invalid_behavior() -> None:
    validate_role_phase(RoleId.US_EQUITY_MANAGER, RuntimePhase.ATTACK_DRAFTS)

    with pytest.raises(RoleIntegrityError, match="cannot act"):
        validate_role_phase(RoleId.MODERATOR, RuntimePhase.OPENING_CLAIMS)


def test_role_output_rejects_invalid_artifact_type() -> None:
    brief = RegimeBrief(
        brief_id="brief-1",
        session_id="session-1",
        summary="Regime summary",
        regime_label="soft landing",
        spillover_summary="US rates support Korea risk appetite.",
    )

    validate_role_output(RoleId.MACRO_REGIME_ANALYST, brief)
    with pytest.raises(RoleIntegrityError, match="cannot emit"):
        validate_role_output(RoleId.US_EQUITY_MANAGER, brief)


def test_unknown_evidence_refs_are_rejected() -> None:
    with pytest.raises(RoleIntegrityError, match="Unknown evidence refs: ev-missing"):
        validate_evidence_refs_exist(["ev-1", "ev-missing"], make_snapshot())


def test_claim_integrity_requires_ref_based_support_and_packet_sufficiency() -> None:
    claim = Claim(
        claim_id="claim-1",
        session_id="session-1",
        manager_id=RoleId.US_EQUITY_MANAGER,
        country_scope=CountryScope.US,
        asset_scope=AssetScope.US_EQUITIES,
        thesis="US equities grind higher as inflation cools.",
        stance=Stance.BULLISH,
        confidence=0.7,
        support_evidence_ids=["ev-1", "ev-2"],
        required_packets_present=True,
    )

    validate_claim_integrity(claim, make_snapshot())

    insufficient = claim.model_copy(update={"required_packets_present": False})
    with pytest.raises(RoleIntegrityError, match="packet sufficiency"):
        validate_claim_integrity(insufficient, make_snapshot())

    with pytest.raises(ValidationError, match="spillover"):
        claim.model_copy(
            update={"country_scope": CountryScope.KR, "asset_scope": AssetScope.KR_EQUITIES}
        ).model_validate(
            {
                **claim.model_dump(),
                "country_scope": CountryScope.KR,
                "asset_scope": AssetScope.KR_EQUITIES,
            }
        )


def test_debate_message_keeps_role_phase_and_refs() -> None:
    message = DebateMessage(
        id="msg-1",
        session_id="session-1",
        turn_index=1,
        role=RoleId.US_EQUITY_MANAGER,
        phase=RuntimePhase.OPENING_CLAIMS,
        text="Opening claim text",
        evidence_refs=["ev-1"],
        short_data_used_note="Used US CPI ref ev-1.",
    )

    validate_debate_message(message, make_snapshot())

    wrong_phase = message.model_copy(update={"phase": RuntimePhase.ARBITRATION})
    with pytest.raises(RoleIntegrityError, match="cannot act"):
        validate_debate_message(wrong_phase, make_snapshot())
