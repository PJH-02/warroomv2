"""FastAPI route for backend-owned analyst debate runs."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict

from warroom.models.enums import DataMode, DebateMode
from warroom.models.session import FinalReport, Session
from warroom.services.analyst_run_service import AnalystRunService

from .dependencies import get_analyst_run_service

router = APIRouter(prefix="/api/analyst-runs", tags=["analyst-runs"])


class AnalystRunRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    data_mode: DataMode = DataMode.LIVE
    debate_mode: DebateMode = DebateMode.LLM
    session_id: str | None = None
    max_rounds: int = 3


class AnalystRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session: Session
    artifact_refs: list[str]
    final_report: FinalReport
    debate_rounds: int
    final_round_index: int
    stopped_reason: str


@router.post("")
def run_analyst_debate(
    request: AnalystRunRequest,
    http_request: Request,
    service: Annotated[AnalystRunService, Depends(get_analyst_run_service)],
) -> AnalystRunResponse:
    """Run a backend-owned live LLM analyst debate."""

    if bool(getattr(http_request.app.state, "autonomous_research", False)):
        raise HTTPException(
            status_code=409,
            detail={
                "error_code": "autonomous_research_read_only",
                "message": "Autonomous research mode accepts reports only from the worker.",
            },
        )
    if request.data_mode is not DataMode.LIVE or request.debate_mode is not DebateMode.LLM:
        raise HTTPException(
            status_code=400,
            detail={
                "error_code": "unsupported_analyst_run_mode",
                "message": (
                    "Analyst runs currently support only data_mode=live "
                    "and debate_mode=llm."
                ),
            },
        )
    try:
        result = service.run_live_llm(
            session_id=request.session_id,
            max_rounds=request.max_rounds,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail={"error_code": "analyst_run_failed", "message": str(exc)},
        ) from exc
    except Exception as exc:  # noqa: BLE001 - surface provider/runtime failures to operator
        raise HTTPException(
            status_code=502,
            detail={"error_code": "analyst_run_failed", "message": str(exc)},
        ) from exc
    return AnalystRunResponse(
        session=result.session,
        artifact_refs=result.artifact_refs,
        final_report=result.final_report,
        debate_rounds=result.debate_rounds,
        final_round_index=result.final_round_index,
        stopped_reason=result.stopped_reason,
    )
