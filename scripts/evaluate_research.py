"""Create a hashable offline evaluation manifest from separately stored cases and runs."""

from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path
from typing import Any

from warroom.research.evaluation import (
    CaseRun,
    EvaluationCase,
    EvaluationSplit,
    MutationRun,
    evaluate_offline,
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cases", type=Path, required=True, help="independent case definitions JSON"
    )
    parser.add_argument(
        "--runs", type=Path, required=True, help="separately generated run results JSON"
    )
    parser.add_argument("--output", type=Path, required=True, help="evaluation manifest JSON")
    parser.add_argument("--split", choices=["development", "holdout"], default="development")
    parser.add_argument("--code-version", required=True)
    parser.add_argument("--created-at", required=True, help="ISO-8601 timestamp with offset")
    arguments = parser.parse_args()

    case_payload = _read_json(arguments.cases)
    run_payload = _read_json(arguments.runs)
    cases = tuple(EvaluationCase.model_validate(item) for item in case_payload["cases"])
    runs = tuple(CaseRun.model_validate(item) for item in run_payload.get("runs", []))
    mutations = tuple(MutationRun.model_validate(item) for item in run_payload.get("mutations", []))
    manifest = evaluate_offline(
        cases=cases,
        runs=runs,
        mutations=mutations,
        split=EvaluationSplit(arguments.split),
        created_at=datetime.fromisoformat(arguments.created_at),
        code_version=arguments.code_version,
        prompt_hashes={
            str(key): str(value) for key, value in case_payload.get("prompt_hashes", {}).items()
        },
    )
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(manifest.model_dump_json(indent=2), encoding="utf-8")
    return 0


def _read_json(path: Path) -> dict[str, Any]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise ValueError(f"Expected a JSON object: {path}")
    return loaded


if __name__ == "__main__":
    raise SystemExit(main())
