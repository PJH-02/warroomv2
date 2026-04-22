"""FastAPI artifact fetch routes."""

from __future__ import annotations

from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException

from warroom.graph.state import CommitteeState
from warroom.models.session import ClaimSurvival, DebateTrace, DeltaItem, Snapshot
from warroom.services.session_projection import derive_session_projections
from warroom.services.session_runner import SessionRunner

from .dependencies import get_session_runner

router = APIRouter(prefix="/api", tags=["artifacts"])


@router.get("/sessions/{session_id}/artifacts")
def fetch_artifacts_bundle(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> dict[str, Any]:
    """Fetch a compact bundle of typed artifacts for drill-down clients."""

    state = _load_state(runner, session_id)
    snapshot = _load_snapshot(runner, session_id)
    claim_survival = [
        ClaimSurvival.model_validate(item)
        for item in _load_list_json(runner, session_id, "claim_survival")
    ]
    debate_trace = DebateTrace.model_validate(_load_json(runner, session_id, "debate_trace"))
    delta = [
        DeltaItem.model_validate(item)
        for item in _load_list_json(runner, session_id, "delta")
    ]
    projections = derive_session_projections(snapshot, state, claim_survival, debate_trace, delta)
    house_report = _load_json_or_none(runner, session_id, "house_report")
    final_call = _load_json_or_none(runner, session_id, "final_call")
    debate_consequence_trace = _load_json_or_none(
        runner, session_id, "debate_consequence_trace"
    )
    geo_relationships = _load_json_or_none(runner, session_id, "geo_relationships")
    coverage = _load_json_or_none(runner, session_id, "coverage")
    country_briefs = _load_json_or_none(runner, session_id, "country_briefs")
    return {
        "evidence": [item.model_dump(mode="json") for item in snapshot.evidence_items],
        "regime_brief": _dump_optional(state.regime_brief),
        "claims": [item.model_dump(mode="json") for item in state.claims],
        "challenge_assignments": [
            item.model_dump(mode="json") for item in state.challenge_assignments
        ],
        "attacks": [item.model_dump(mode="json") for item in state.attacks],
        "rebuttals": [item.model_dump(mode="json") for item in state.rebuttals],
        "risk_review": _dump_optional(state.risk_review),
        "verdicts": [item.model_dump(mode="json") for item in state.verdicts],
        "claim_survival": [item.model_dump(mode="json") for item in claim_survival],
        "debate_trace": debate_trace.model_dump(mode="json"),
        "house_view": _load_json(runner, session_id, "house_view"),
        "delta": [item.model_dump(mode="json") for item in delta],
        "house_report": house_report or projections.house_report.model_dump(mode="json"),
        "final_call": final_call
        or (
            projections.house_report.final_call_brief.model_dump(mode="json")
            if projections.house_report.final_call_brief is not None
            else {"final_call": projections.house_report.final_call}
        ),
        "debate_consequence_trace": debate_consequence_trace
        or projections.debate_consequence_trace.model_dump(mode="json"),
        "geo_relationships": geo_relationships
        or projections.geo_relationships.model_dump(mode="json"),
        "coverage": coverage or projections.coverage.model_dump(mode="json"),
        "country_briefs": country_briefs
        or [item.model_dump(mode="json") for item in projections.country_briefs],
    }


@router.get("/sessions/{session_id}/evidence")
def fetch_session_evidence(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    """Fetch evidence refs for one session snapshot."""

    snapshot = _load_snapshot(runner, session_id)
    return [item.model_dump(mode="json") for item in snapshot.evidence_items]


@router.get("/evidence/{evidence_id}")
def fetch_evidence(
    evidence_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> dict[str, Any]:
    """Fetch one evidence item from persisted completed/in-progress snapshots."""

    for session in runner.metadata_store.list_sessions():
        try:
            snapshot = _load_snapshot(runner, session.session_id)
        except HTTPException:
            continue
        for evidence in snapshot.evidence_items:
            if evidence.evidence_id == evidence_id:
                return cast(dict[str, Any], evidence.model_dump(mode="json"))
    raise _api_error("evidence_not_found", f"Unknown evidence_id: {evidence_id}", 404)


@router.get("/sessions/{session_id}/regime-brief")
def fetch_regime_brief(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> dict[str, Any]:
    state = _load_state(runner, session_id)
    if state.regime_brief is None:
        raise _api_error("artifact_not_found", "regime_brief is not available", 404, session_id)
    return cast(dict[str, Any], state.regime_brief.model_dump(mode="json"))


@router.get("/sessions/{session_id}/claims")
def fetch_claims(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in _load_state(runner, session_id).claims]


@router.get("/sessions/{session_id}/challenge-assignments")
def fetch_challenge_assignments(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    return [
        item.model_dump(mode="json")
        for item in _load_state(runner, session_id).challenge_assignments
    ]


@router.get("/sessions/{session_id}/attacks")
def fetch_attacks(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in _load_state(runner, session_id).attacks]


@router.get("/sessions/{session_id}/rebuttals")
def fetch_rebuttals(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in _load_state(runner, session_id).rebuttals]


@router.get("/sessions/{session_id}/risk-review")
def fetch_risk_review(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> dict[str, Any]:
    state = _load_state(runner, session_id)
    if state.risk_review is None:
        raise _api_error("artifact_not_found", "risk_review is not available", 404, session_id)
    return cast(dict[str, Any], state.risk_review.model_dump(mode="json"))


@router.get("/sessions/{session_id}/verdicts")
def fetch_verdicts(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> list[dict[str, Any]]:
    return [item.model_dump(mode="json") for item in _load_state(runner, session_id).verdicts]


@router.get("/sessions/{session_id}/claim-survival")
def fetch_claim_survival(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> object:
    return _load_json(runner, session_id, "claim_survival")


@router.get("/sessions/{session_id}/debate-trace")
def fetch_debate_trace(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> object:
    return _load_json(runner, session_id, "debate_trace")


@router.get("/sessions/{session_id}/house-view")
def fetch_house_view(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> object:
    return _load_json(runner, session_id, "house_view")


@router.get("/sessions/{session_id}/delta")
def fetch_delta(
    session_id: str,
    runner: Annotated[SessionRunner, Depends(get_session_runner)],
) -> object:
    return _load_json(runner, session_id, "delta")


def _load_snapshot(runner: SessionRunner, session_id: str) -> Snapshot:
    return Snapshot.model_validate(_load_json(runner, session_id, "snapshot"))


def _load_state(runner: SessionRunner, session_id: str) -> CommitteeState:
    return CommitteeState.model_validate(_load_json(runner, session_id, "state"))


def _load_list_json(runner: SessionRunner, session_id: str, artifact_name: str) -> list[object]:
    loaded = _load_json(runner, session_id, artifact_name)
    if not isinstance(loaded, list):
        raise TypeError(f"Artifact {artifact_name!r} must be a JSON list")
    return loaded


def _load_json(runner: SessionRunner, session_id: str, artifact_name: str) -> object:
    try:
        return runner.artifact_store.load_json(session_id, artifact_name)
    except FileNotFoundError as exc:
        raise _api_error(
            "artifact_not_found",
            f"Artifact {artifact_name!r} is not available for session {session_id}",
            404,
            session_id,
        ) from exc
    except KeyError as exc:
        raise _api_error(
            "artifact_not_found",
            f"Artifact {artifact_name!r} is not available for session {session_id}",
            404,
            session_id,
        ) from exc


def _load_json_or_none(
    runner: SessionRunner,
    session_id: str,
    artifact_name: str,
) -> object | None:
    try:
        return runner.artifact_store.load_json(session_id, artifact_name)
    except (FileNotFoundError, KeyError):
        return None


def _dump_optional(value: Any) -> dict[str, Any] | None:
    if value is None:
        return None
    if hasattr(value, "model_dump"):
        return cast(dict[str, Any], value.model_dump(mode="json"))
    raise TypeError("Expected pydantic model or None")


def _api_error(
    error_code: str,
    message: str,
    http_status: int,
    session_id: str | None = None,
) -> HTTPException:
    return HTTPException(
        status_code=http_status,
        detail={
            "error_code": error_code,
            "message": message,
            "session_id": session_id,
            "retryable": False,
        },
    )
