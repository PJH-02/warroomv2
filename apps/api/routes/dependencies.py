"""FastAPI dependency helpers for concrete local API services."""

from __future__ import annotations

from typing import cast

from fastapi import Request

from warroom.llm.client import GenerativeLanguageClient
from warroom.research.store import ResearchStore
from warroom.services.analyst_run_service import AnalystRunService
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.services.session_runner import SessionRunner

from .events import EventLog


def get_session_runner(request: Request) -> SessionRunner:
    """Return the app-scoped local session runner."""

    return cast(SessionRunner, request.app.state.session_runner)


def get_event_log(request: Request) -> EventLog:
    """Return the app-scoped in-memory SSE event log."""

    return cast(EventLog, request.app.state.event_log)


def get_snapshot_preparation_service(request: Request) -> SnapshotPreparationService:
    """Return the app-scoped snapshot preparation service."""

    return cast(SnapshotPreparationService, request.app.state.snapshot_preparation_service)


def get_llm_client(request: Request) -> GenerativeLanguageClient:
    """Return the app-scoped LLM client."""

    return cast(GenerativeLanguageClient, request.app.state.llm_client)


def get_analyst_run_service(request: Request) -> AnalystRunService:
    """Return the app-scoped analyst-run service."""

    return cast(AnalystRunService, request.app.state.analyst_run_service)


def get_research_store(request: Request) -> ResearchStore:
    """Return the app-scoped deterministic research store."""

    return cast(ResearchStore, request.app.state.research_store)
