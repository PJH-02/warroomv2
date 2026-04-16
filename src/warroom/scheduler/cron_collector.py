"""12-hour cron collector for macro intelligence snapshots.

Run via: python -m warroom.scheduler.cron_collector
Or via cron / Task Scheduler / Docker.
"""

from __future__ import annotations

import json
import logging
import sched
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

from warroom.services.session_preparation import SnapshotPreparationService
from warroom.models.enums import DataMode

logger = logging.getLogger("warroom.scheduler")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

INTERVAL_SECONDS = 12 * 60 * 60  # 12 hours
SNAPSHOT_DIR = Path(".warroom/snapshots")
LOG_DIR = Path(".warroom/logs")


def collect_and_persist() -> None:
    """Run one collection cycle and persist the snapshot."""
    SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
    LOG_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now(UTC)
    session_id = f"cron-{timestamp.strftime('%Y%m%dT%H%M%SZ')}"
    logger.info("Starting scheduled collection: %s", session_id)

    service = SnapshotPreparationService()
    try:
        snapshot, metadata = service.prepare_snapshot(session_id, data_mode=DataMode.LIVE)
        snapshot_data = snapshot.model_dump(mode="json")
        snapshot_data["_preparation_metadata"] = metadata
        snapshot_data["_collected_at"] = timestamp.isoformat()

        snapshot_path = SNAPSHOT_DIR / f"{session_id}.json"
        snapshot_path.write_text(json.dumps(snapshot_data, indent=2, default=str))

        latest_path = SNAPSHOT_DIR / "latest.json"
        latest_path.write_text(json.dumps(snapshot_data, indent=2, default=str))

        logger.info(
            "Collection complete: %d evidence items. Saved to %s",
            len(snapshot.evidence_items),
            snapshot_path,
        )

        log_entry = {
            "session_id": session_id,
            "status": "success",
            "evidence_count": len(snapshot.evidence_items),
            "collected_at": timestamp.isoformat(),
            "fallback_reason": metadata.get("fallback_reason"),
        }
    except Exception as exc:
        logger.exception("Collection failed: %s", exc)
        log_entry = {
            "session_id": session_id,
            "status": "failed",
            "error": str(exc),
            "collected_at": timestamp.isoformat(),
        }

    log_path = LOG_DIR / f"collector-{timestamp.strftime('%Y%m%d')}.jsonl"
    with log_path.open("a") as fh:
        fh.write(json.dumps(log_entry) + "\n")


def run_loop() -> None:
    """Run the collector in a loop every 12 hours."""
    logger.info("Cron collector starting. Interval: %d seconds", INTERVAL_SECONDS)
    scheduler = sched.scheduler(time.time, time.sleep)

    def cycle() -> None:
        collect_and_persist()
        scheduler.enter(INTERVAL_SECONDS, 1, cycle)

    # Run immediately on start, then schedule next
    collect_and_persist()
    scheduler.enter(INTERVAL_SECONDS, 1, cycle)
    scheduler.run()


def run_once() -> None:
    """Run a single collection (for cron/task scheduler invocation)."""
    collect_and_persist()


if __name__ == "__main__":
    if "--once" in sys.argv:
        run_once()
    else:
        run_loop()
