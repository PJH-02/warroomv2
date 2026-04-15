from __future__ import annotations

from io import StringIO
from typing import Iterable

import pytest

from tests.api.helpers import make_snapshot
from warroom.graph.workflow import run_committee_workflow
from warroom.logging import configure_logging, get_logger
from warroom.models.claim import Claim
from warroom.models.enums import AssetScope, CountryScope, RoleId, Stance
from warroom.models.session import HouseView


def test_korea_claims_require_explicit_us_spillover_reasoning() -> None:
    with pytest.raises(ValueError, match="U.S. spillover reasoning"):
        Claim(
            claim_id="claim-without-spillover",
            session_id="session-a",
            manager_id=RoleId.KOREA_EQUITY_MANAGER,
            country_scope=CountryScope.KR,
            asset_scope=AssetScope.KR_EQUITIES,
            thesis="Korea equities need spillover support.",
            stance=Stance.NEUTRAL,
            confidence=0.6,
            support_evidence_ids=["kr-exports", "kr-fx"],
            required_packets_present=True,
        )


def test_workflow_does_not_invent_evidence_refs() -> None:
    snapshot = make_snapshot("session-regression")
    result = run_committee_workflow(snapshot, attack_budget=8)
    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}

    assert result.state.regime_brief is not None
    assert _artifact_refs(result.state.regime_brief.evidence_ids) <= snapshot_refs
    assert _artifact_refs(
        ref for claim in result.state.claims for ref in claim.support_evidence_ids
    ) <= snapshot_refs
    assert _artifact_refs(
        ref for attack in result.state.attacks for ref in attack.evidence_ids
    ) <= snapshot_refs
    assert _artifact_refs(
        ref for rebuttal in result.state.rebuttals for ref in rebuttal.evidence_ids
    ) <= snapshot_refs
    assert _artifact_refs(
        ref for verdict in result.state.verdicts for ref in verdict.evidence_ids
    ) <= snapshot_refs
    assert _artifact_refs(
        ref for message in result.debate_trace.messages for ref in message.evidence_refs
    ) <= snapshot_refs


def test_house_view_preserves_dissent_and_challenger_context() -> None:
    result = run_committee_workflow(make_snapshot("session-dissent"), attack_budget=8)
    house_view = result.house_view

    assert isinstance(house_view, HouseView)
    assert house_view.dissent
    assert any("PM challenger pass" in note for note in house_view.dissent)
    assert any("Attacked claims" in note for note in house_view.dissent)
    assert any("Rebutted claims" in note for note in house_view.dissent)


def test_logging_configuration_is_repeatable_and_scoped_to_warroom_logger() -> None:
    first_stream = StringIO()
    logger = configure_logging("DEBUG", stream=first_stream)
    get_logger("regression").debug("first message")

    assert logger.name == "warroom"
    assert len(logger.handlers) == 1
    assert "DEBUG warroom.regression first message" in first_stream.getvalue()

    second_stream = StringIO()
    logger = configure_logging("INFO", stream=second_stream)
    get_logger("regression").info("second message")

    assert len(logger.handlers) == 1
    assert "second message" not in first_stream.getvalue()
    assert "INFO warroom.regression second message" in second_stream.getvalue()


def _artifact_refs(refs: Iterable[str]) -> set[str]:
    return set(refs)
