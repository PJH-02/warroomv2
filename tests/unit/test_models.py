from __future__ import annotations

from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from warroom.models.attack import Attack
from warroom.models.claim import Claim
from warroom.models.enums import (
    AssetScope,
    ClaimAction,
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    RoleId,
    RuntimePhase,
    SessionStatus,
    Stance,
)
from warroom.models.evidence import Evidence
from warroom.models.rebuttal import Rebuttal
from warroom.models.regime_brief import RegimeBrief
from warroom.models.session import (
    ChallengeAssignment,
    DebateMessage,
    Packet,
    PacketCoverage,
    PacketSufficiency,
    RiskReview,
    Session,
    Snapshot,
)


def test_evidence_validates_score_bounds() -> None:
    evidence = Evidence(
        evidence_id="ev-1",
        semantic_key="us.cpi_headline",
        provider="FRED",
        source_family="fred",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=CountryScope.US,
        title="Headline CPI",
        summary="Inflation eased month over month.",
        observed_at=datetime(2026, 4, 9, tzinfo=UTC),
        source_url="https://fred.test/series/CPIAUCSL",
        packet_targets=[PacketBucket.US],
        source_quality_score=0.95,
        importance_score=0.72,
    )

    assert evidence.source_quality_score == pytest.approx(0.95)
    assert evidence.importance_score == pytest.approx(0.72)

    with pytest.raises(ValidationError):
        Evidence.model_validate(
            {
                **evidence.model_dump(),
                "importance_score": 1.1,
            }
        )


def test_claim_requires_minimum_support_and_korea_spillover_reasoning() -> None:
    with pytest.raises(ValidationError):
        Claim(
            claim_id="claim-1",
            session_id="session-1",
            manager_id=RoleId.KOREA_EQUITY_MANAGER,
            country_scope=CountryScope.KR,
            asset_scope=AssetScope.KR_EQUITIES,
            thesis="Korean exporters face a stronger dollar headwind.",
            stance=Stance.BEARISH,
            confidence=0.62,
            support_evidence_ids=["ev-1", "ev-2"],
            expected_counterarguments=[],
            required_packets_present=True,
        )


def test_session_and_snapshot_models_cover_required_artifacts() -> None:
    session = Session(
        session_id="session-1",
        room_id="macro-room",
        status=SessionStatus.RUNNING,
        created_at=datetime(2026, 4, 9, tzinfo=UTC),
    )
    packet = Packet(
        packet_id="packet-1",
        session_id=session.session_id,
        snapshot_id="snapshot-1",
        bucket=PacketBucket.US,
        evidence_ids=["ev-1", "ev-2"],
        generated_at=datetime(2026, 4, 9, tzinfo=UTC),
    )
    sufficiency = PacketSufficiency(
        bucket=PacketBucket.US,
        is_sufficient=True,
        coverage=PacketCoverage(
            official_or_release_items=8,
            market_proxy_items=4,
            total_items=12,
            spillover_channels=[],
            required_series_present=[],
        ),
    )
    snapshot = Snapshot(
        snapshot_id="snapshot-1",
        session_id=session.session_id,
        built_at=datetime(2026, 4, 9, tzinfo=UTC),
        evidence_items=[],
        packets=[packet],
        packet_sufficiency={PacketBucket.US: sufficiency},
    )

    assert snapshot.packets[0].bucket is PacketBucket.US
    assert snapshot.packet_sufficiency[PacketBucket.US].is_sufficient is True


def test_debate_and_risk_artifacts_are_ref_linked() -> None:
    brief = RegimeBrief(
        brief_id="brief-1",
        session_id="session-1",
        summary="U.S. disinflation is colliding with Korea export sensitivity.",
        regime_label="late-cycle disinflation",
        key_drivers=["policy easing expectations", "chip exports"],
        evidence_ids=["ev-1", "ev-2"],
        spillover_summary="U.S. rates and USD remain the Korea transmission path.",
    )
    message = DebateMessage(
        id="msg-1",
        session_id="session-1",
        turn_index=0,
        role=RoleId.US_RATES_MANAGER,
        phase=RuntimePhase.OPENING_CLAIMS,
        text="Front-end rates are easing fast enough to support duration.",
        evidence_refs=["ev-1"],
        short_data_used_note="Used 2y and 10y Treasury evidence from the frozen snapshot.",
    )
    attack = Attack(
        attack_id="attack-1",
        attacker_manager_id=RoleId.RISK_MANAGER,
        target_claim_id="claim-1",
        attack_type="evidence_quality",
        attack_text="The thesis underweights USD spillover risk.",
        evidence_ids=["ev-3"],
        severity=0.7,
    )
    rebuttal = Rebuttal(
        rebuttal_id="rebuttal-1",
        target_claim_id="claim-1",
        rebuttal_text="We narrow the claim to exporters with USD hedges.",
        evidence_ids=["ev-1", "ev-3"],
        revised_confidence=0.55,
        resulting_action=ClaimAction.NARROW_SCOPE,
    )
    assignment = ChallengeAssignment(
        assignment_id="assignment-1",
        target_claim_id="claim-1",
        attacker_manager_id=RoleId.RISK_MANAGER,
        target_manager_id=RoleId.KOREA_EQUITY_MANAGER,
        challenge_priority=0.88,
    )
    risk_review = RiskReview(
        review_id="risk-1",
        session_id="session-1",
        top_portfolio_risks=["USD shock"],
        top_breakpoints=["Fed repricing"],
        top_correlation_shocks=["rates-equity correlation flip"],
        top_liquidity_or_funding_risks=["KRW funding squeeze"],
        top_policy_surprise_risks=["unexpected tariff escalation"],
        guardrail_notes=["Keep Korea exposure sized to dissent."],
    )

    assert brief.evidence_ids == ["ev-1", "ev-2"]
    assert message.evidence_refs == ["ev-1"]
    assert attack.evidence_ids == ["ev-3"]
    assert rebuttal.resulting_action is ClaimAction.NARROW_SCOPE
    assert assignment.challenge_priority == pytest.approx(0.88)
    assert risk_review.guardrail_notes == ["Keep Korea exposure sized to dissent."]
