"""Read-only API for autonomously published deterministic research reports."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from warroom.research.contracts import ChartSpec, ReportDocument, SourceHealth
from warroom.research.store import ResearchStore

from .dependencies import get_research_store

router = APIRouter(tags=["research-reports"])


class ResearchStatus(BaseModel):
    """Small operational view used by polling clients."""

    model_config = ConfigDict(extra="forbid")

    queue_length: int = Field(ge=0)
    worker_status: str
    sources: list[SourceHealth]


class ResearchSource(BaseModel):
    """A report source manifest with an explicit export permission decision."""

    model_config = ConfigDict(extra="forbid")

    source_record_id: str
    source_id: str
    source_url: str
    provider_locator: str
    rights_status: str
    response_status: int
    raw_hash: str
    retrieved_at: str
    export_allowed: bool


@router.get("/api/reports", response_model=list[ReportDocument])
def list_reports(
    store: Annotated[ResearchStore, Depends(get_research_store)],
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
) -> list[ReportDocument]:
    """List latest published versions; no route can create a report."""

    reports: list[ReportDocument] = store.list_reports()
    return reports[:limit]


@router.get("/api/reports/{report_id}", response_model=ReportDocument)
def get_report(
    report_id: str,
    store: Annotated[ResearchStore, Depends(get_research_store)],
    version: Annotated[int | None, Query(ge=1)] = None,
) -> ReportDocument:
    report = store.get_report(report_id, version)
    if report is None:
        raise HTTPException(status_code=404, detail="Unknown research report")
    return report


@router.get("/api/reports/{report_id}/charts", response_model=list[ChartSpec])
def get_report_charts(
    report_id: str,
    store: Annotated[ResearchStore, Depends(get_research_store)],
    version: Annotated[int | None, Query(ge=1)] = None,
) -> list[ChartSpec]:
    try:
        charts: list[ChartSpec] = store.get_report_charts(report_id, version)
        return charts
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown research report") from exc


@router.get("/api/reports/{report_id}/sources", response_model=list[ResearchSource])
def get_report_sources(
    report_id: str,
    store: Annotated[ResearchStore, Depends(get_research_store)],
    version: Annotated[int | None, Query(ge=1)] = None,
) -> list[ResearchSource]:
    try:
        sources = store.get_report_sources(report_id, version)
        return [
            ResearchSource(
                source_record_id=source.source_record_id,
                source_id=source.source_id,
                source_url=source.source_url.unicode_string(),
                provider_locator=source.provider_locator,
                rights_status=source.rights_status,
                response_status=source.response_status,
                raw_hash=source.raw_hash,
                retrieved_at=source.retrieved_at.isoformat(),
                export_allowed=source.rights_status.lower()
                in {"public", "public_official", "test-public"},
            )
            for source in sources
        ]
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Unknown research report") from exc


@router.get("/api/research/status", response_model=ResearchStatus)
def get_research_status(
    store: Annotated[ResearchStore, Depends(get_research_store)],
) -> ResearchStatus:
    sources = store.list_source_health()
    return ResearchStatus(
        queue_length=store.queue_length(),
        worker_status="active" if sources else "not_observed",
        sources=sources,
    )
