"""12-hour cron collector for macro intelligence snapshots.

Run via: python -m warroom.scheduler.cron_collector
Or via cron / Task Scheduler / Docker.
"""

from __future__ import annotations

import importlib
import json
import logging
import os
import sched
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from warroom.models.enums import DataMode
from warroom.services.session_preparation import SnapshotPreparationService
from warroom.storage.snapshot_store import DEFAULT_SNAPSHOT_DIR, persist_snapshot

collect_gdelt: Any = importlib.import_module("warroom.collectors.global.gdelt").collect_gdelt

logger = logging.getLogger("warroom.scheduler")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

DEFAULT_MACRO_INTERVAL_SECONDS = 12 * 60 * 60  # 12 hours
DEFAULT_NEWS_INTERVAL_SECONDS = 15 * 60  # 15 minutes
INTERVAL_SECONDS = int(
    os.getenv('WARROOM_MACRO_INTERVAL_SECONDS', str(DEFAULT_MACRO_INTERVAL_SECONDS))
)
NEWS_INTERVAL_SECONDS = int(
    os.getenv('WARROOM_NEWS_INTERVAL_SECONDS', str(DEFAULT_NEWS_INTERVAL_SECONDS))
)
NEWS_COLLECTION_ENABLED = os.getenv(
    'WARROOM_ENABLE_NEWS_INTERVAL', '1'
).lower() in {'1', 'true', 'yes', 'on'}
SNAPSHOT_DIR = DEFAULT_SNAPSHOT_DIR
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
        persisted = persist_snapshot(
            snapshot,
            snapshot_dir=SNAPSHOT_DIR,
            preparation_metadata=metadata,
            collected_at=timestamp,
        )

        logger.info(
            "Collection complete: %d evidence items. Saved to %s",
            len(snapshot.evidence_items),
            persisted.history_path,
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



def collect_news_only() -> None:
    """Collect high-frequency GDELT news using the default collector path.

    BigQuery is attempted first by default, with DOC API fallback inside
    the GDELT collector when BigQuery is unavailable.
    """

    timestamp = datetime.now(UTC)
    logger.info("Starting scheduled news collection at %s", timestamp.isoformat())
    service = SnapshotPreparationService()
    try:
        items = collect_gdelt(
            [
                "Federal Reserve inflation rates",
                "Bank of Korea won exports semiconductors",
                "ECB European Central Bank interest rates",
                "China trade tariffs sanctions",
                "Japan Bank of Japan monetary policy",
                "geopolitical risk conflict sanctions",
            ],
            fetch_json=service.fetch_json,
        )
        logger.info("News-only collection complete: %d GDELT evidence items", len(items))
    except Exception as exc:
        logger.exception("News-only collection failed: %s", exc)


def _configure_cycles(scheduler: sched.scheduler) -> None:
    def macro_cycle() -> None:
        collect_and_persist()
        scheduler.enter(INTERVAL_SECONDS, 1, macro_cycle)

    scheduler.enter(INTERVAL_SECONDS, 1, macro_cycle)

    if NEWS_COLLECTION_ENABLED:
        def news_cycle() -> None:
            collect_news_only()
            scheduler.enter(NEWS_INTERVAL_SECONDS, 1, news_cycle)

        scheduler.enter(NEWS_INTERVAL_SECONDS, 1, news_cycle)


def run_loop() -> None:
    """Run the collector in a loop every 12 hours."""
    logger.info(
        (
            "Cron collector starting. macro_interval=%d seconds, "
            "news_interval=%d seconds, news_enabled=%s"
        ),
        INTERVAL_SECONDS,
        NEWS_INTERVAL_SECONDS,
        NEWS_COLLECTION_ENABLED,
    )
    scheduler = sched.scheduler(time.time, time.sleep)

    # Run macro collection immediately on start, then schedule next cycles.
    collect_and_persist()
    _configure_cycles(scheduler)
    scheduler.run()


def run_once() -> None:
    """Run a single collection (for cron/task scheduler invocation)."""
    collect_and_persist()


if __name__ == "__main__":
    if "--once" in sys.argv:
        run_once()
    else:
        run_loop()
