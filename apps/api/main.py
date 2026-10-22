"""FastAPI app wiring for the local AI Analyst War Room API."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from warroom.llm.client import GenerativeLanguageClient
from warroom.research.store import ResearchStore
from warroom.services.analyst_run_service import AnalystRunService
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.services.session_runner import SessionRunner
from warroom.storage import FileSystemArtifactStore, SQLiteStore

from .routes import analyst_runs, artifacts, events, research_reports, sessions, snapshots
from .routes.dependencies import (
    get_analyst_run_service,
    get_event_log,
    get_llm_client,
    get_research_store,
    get_session_runner,
    get_snapshot_preparation_service,
)
from .routes.events import EventLog, get_event_log_dependency


def create_app(
    *,
    database_path: str | Path = ".warroom/metadata.sqlite3",
    artifact_root: str | Path = ".warroom/artifacts",
    frontend_dist: str | Path = "apps/web/dist",
    session_runner: SessionRunner | None = None,
    event_log: EventLog | None = None,
    snapshot_preparation_service: SnapshotPreparationService | None = None,
    llm_client: GenerativeLanguageClient | None = None,
    analyst_run_service: AnalystRunService | None = None,
    research_database_path: str | Path | None = None,
    autonomous_research: bool = False,
) -> FastAPI:
    """Create an API app with concrete local storage-backed services."""

    app = FastAPI(title="AI Analyst War Room API")
    resolved_llm_client = llm_client or GenerativeLanguageClient()
    resolved_runner = session_runner or SessionRunner(
        SQLiteStore(database_path),
        FileSystemArtifactStore(artifact_root),
        llm_client=resolved_llm_client,
    )
    resolved_event_log = event_log or EventLog()
    resolved_snapshot_preparation_service = (
        snapshot_preparation_service or SnapshotPreparationService()
    )
    resolved_analyst_run_service = analyst_run_service or AnalystRunService(
        resolved_runner.metadata_store,
        resolved_runner.artifact_store,
        resolved_snapshot_preparation_service,
        resolved_llm_client,
        llm_client_factory=None if llm_client is not None else GenerativeLanguageClient,
    )
    app.state.session_runner = resolved_runner
    app.state.event_log = resolved_event_log
    app.state.snapshot_preparation_service = resolved_snapshot_preparation_service
    app.state.llm_client = resolved_llm_client
    app.state.analyst_run_service = resolved_analyst_run_service
    resolved_research_store = ResearchStore(research_database_path or database_path)
    app.state.research_store = resolved_research_store
    app.state.autonomous_research = autonomous_research

    app.dependency_overrides[get_session_runner] = lambda: resolved_runner
    app.dependency_overrides[get_event_log] = lambda: resolved_event_log
    app.dependency_overrides[get_event_log_dependency] = lambda: resolved_event_log
    app.dependency_overrides[get_snapshot_preparation_service] = (
        lambda: resolved_snapshot_preparation_service
    )
    app.dependency_overrides[get_llm_client] = lambda: resolved_llm_client
    app.dependency_overrides[get_analyst_run_service] = lambda: resolved_analyst_run_service
    app.dependency_overrides[get_research_store] = lambda: resolved_research_store

    app.include_router(analyst_runs.router)
    app.include_router(sessions.router)
    app.include_router(artifacts.router)
    app.include_router(events.router)
    app.include_router(snapshots.router)
    app.include_router(research_reports.router)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    frontend_root = Path(frontend_dist)
    assets_root = frontend_root / "assets"
    index_path = frontend_root / "index.html"
    if assets_root.is_dir():
        app.mount("/assets", StaticFiles(directory=assets_root), name="frontend-assets")
    world_geojson_path = frontend_root / "world-countries.geojson"
    if world_geojson_path.is_file():
        @app.get("/world-countries.geojson")
        def frontend_world_countries() -> FileResponse:
            return FileResponse(world_geojson_path, media_type="application/geo+json")

    if index_path.is_file():
        @app.get("/")
        def frontend_index() -> FileResponse:
            return FileResponse(index_path)

    return app


app = create_app()
