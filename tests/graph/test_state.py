from __future__ import annotations

from datetime import UTC, datetime

import pytest

from warroom.graph.state import CommitteeState
from warroom.models.claim import Claim
from warroom.models.enums import AssetScope, CountryScope, RoleId, SessionStatus, Stance
from warroom.models.session import Session


def test_committee_state_replace_and_append_semantics() -> None:
    state = CommitteeState()
    session = Session(
        session_id="session-1",
        room_id="room-1",
        status=SessionStatus.CREATED,
        created_at=datetime(2026, 4, 9, tzinfo=UTC),
    )
    claim = Claim(
        claim_id="claim-1",
        session_id="session-1",
        manager_id=RoleId.US_EQUITY_MANAGER,
        country_scope=CountryScope.US,
        asset_scope=AssetScope.US_EQUITIES,
        thesis="U.S. equities can grind higher on easing inflation.",
        stance=Stance.BULLISH,
        confidence=0.61,
        support_evidence_ids=["ev-1", "ev-2"],
        expected_counterarguments=["valuation is rich"],
        required_packets_present=True,
    )

    updated = state.replace("session", session).append("claims", claim)

    assert updated.session == session
    assert updated.claims == [claim]
    assert state.session is None
    assert state.claims == []


def test_committee_state_json_round_trip() -> None:
    state = CommitteeState(metadata={"pipeline": "session_build"})
    payload = state.model_dump_json()
    round_tripped = CommitteeState.model_validate_json(payload)

    assert round_tripped.metadata == {"pipeline": "session_build"}


def test_invalid_reducer_operation_raises() -> None:
    state = CommitteeState()

    with pytest.raises(ValueError):
        state.replace("claims", [])

    with pytest.raises(ValueError):
        state.append("session", "bad")
