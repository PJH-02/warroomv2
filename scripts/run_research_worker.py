"""Run the autonomous official-source collector and deterministic report worker."""

from __future__ import annotations

import argparse
import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from warroom.research.collect import load_source_configs
from warroom.research.contracts import SourceHealthStatus
from warroom.research.runtime import (
    create_research_worker,
    queue_existing_baselines,
    queue_stale_formula_reports,
)
from warroom.research.store import ResearchStore
from warroom.research.worker import ResearchWorker


def run_once(worker: ResearchWorker, *, max_seconds: float) -> bool:
    """Drain one due collection cycle and its resulting jobs."""

    deadline = time.monotonic() + max_seconds
    while True:
        worker.tick()
        idle = not worker.in_flight_sources and not worker.in_flight_jobs
        if idle and worker.store.queue_length() == 0:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.1)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=Path(".warroom/metadata.sqlite3"))
    parser.add_argument("--config", type=Path)
    parser.add_argument("--source", action="append", default=[], help="Limit to a source ID")
    parser.add_argument("--once", action="store_true", help="Collect once and drain generated jobs")
    parser.add_argument("--max-seconds", type=float, default=300)
    args = parser.parse_args()
    if args.max_seconds <= 0:
        parser.error("--max-seconds must be positive")
    configs = load_source_configs(args.config)
    unknown = set(args.source) - set(configs)
    if unknown:
        parser.error(f"Unknown source IDs: {', '.join(sorted(unknown))}")
    selected = {
        name: config for name, config in configs.items() if not args.source or name in args.source
    }
    store = ResearchStore(args.db)
    queue_existing_baselines(store, selected, now=datetime.now(UTC))
    queue_stale_formula_reports(store, selected, now=datetime.now(UTC))
    worker = create_research_worker(store=store, sources=selected)
    completed = True
    try:
        if args.once:
            completed = run_once(worker, max_seconds=args.max_seconds)
        else:
            worker.run_forever(threading.Event())
    except KeyboardInterrupt:
        pass
    finally:
        worker.close()
    health = {name: store.get_source_health(name) for name in selected}
    print(
        json.dumps(
            {
                "completed": completed,
                "sources": {
                    name: item.status.value if item is not None else "not_attempted"
                    for name, item in health.items()
                },
                "reports": len(store.list_reports()),
                "queue_length": store.queue_length(),
            },
            ensure_ascii=False,
        )
    )
    failed = any(
        item is not None and item.status is SourceHealthStatus.FAILED
        for name, item in health.items()
        if selected[name].enabled
    )
    return 0 if completed and not failed else 1


if __name__ == "__main__":
    raise SystemExit(main())
