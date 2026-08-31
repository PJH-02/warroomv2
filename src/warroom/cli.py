"""Small backend CLI entrypoints."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from warroom.llm.client import GenerativeLanguageClient
from warroom.services.analyst_run_service import AnalystRunResult, AnalystRunService
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.storage import FileSystemArtifactStore, SQLiteStore


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m warroom.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)
    run_parser = subparsers.add_parser("run-analyst-debate")
    run_parser.add_argument("--live", action="store_true", help="Run with live data collection.")
    run_parser.add_argument("--llm", action="store_true", help="Run with configured LLM providers.")
    run_parser.add_argument("--session-id", default=None)
    run_parser.add_argument("--max-rounds", type=int, default=3)
    args = parser.parse_args()

    if args.command == "run-analyst-debate":
        if not args.live or not args.llm:
            parser.error("run-analyst-debate requires --live --llm")
        result = _run_analyst_debate(args.session_id, max_rounds=args.max_rounds)
        print(
            json.dumps(
                {
                    "session_id": result.session.session_id,
                    "artifact_refs": result.artifact_refs,
                    "final_report_title": result.final_report.title,
                    "generation_mode": result.final_report.generation_mode,
                    "debate_rounds": result.debate_rounds,
                    "final_round_index": result.final_round_index,
                    "stopped_reason": result.stopped_reason,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


def _run_analyst_debate(session_id: str | None, *, max_rounds: int) -> AnalystRunResult:
    metadata_store = SQLiteStore(Path(".warroom/metadata.sqlite3"))
    artifact_store = FileSystemArtifactStore(Path(".warroom/artifacts"))
    service = AnalystRunService(
        metadata_store,
        artifact_store,
        SnapshotPreparationService(),
        GenerativeLanguageClient(),
        llm_client_factory=GenerativeLanguageClient,
    )
    return service.run_live_llm(session_id=session_id, max_rounds=max_rounds)


if __name__ == "__main__":
    main()
