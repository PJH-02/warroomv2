"""S6 raw retention protects all manifest-backed evidence and cleans only orphans."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from warroom.research.store import ResearchStore


def test_dry_run_and_delete_only_remove_orphan_raw_files(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    orphan_hash = "b" * 64
    orphan_path = store.raw_root / orphan_hash[:2] / f"{orphan_hash}.gz"
    orphan_path.parent.mkdir(parents=True)
    orphan_path.write_bytes(b"not-a-manifest")
    record = store.put_raw(
        b"protected evidence",
        source_id="fixture",
        natural_key="protected",
        source_url="https://example.test/protected",
        provider_locator="protected",
        rights_status="fixture",
        retrieved_at=datetime(2026, 9, 18, tzinfo=UTC),
    )

    planned = store.prune_orphan_raw()
    deleted = store.prune_orphan_raw(dry_run=False)

    assert planned.candidate_hashes == (orphan_hash,)
    assert planned.deleted_hashes == ()
    assert deleted.deleted_hashes == (orphan_hash,)
    assert not orphan_path.exists()
    assert store.get_raw(record.raw_hash) == b"protected evidence"


def test_cold_archive_evicts_reads_and_restores_with_hash_verification(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    record = store.put_raw(
        b"cold evidence",
        source_id="fixture",
        natural_key="cold",
        source_url="https://example.test/cold",
        provider_locator="cold",
        rights_status="fixture",
        retrieved_at=datetime(2026, 9, 18, tzinfo=UTC),
    )
    hot_path = store._raw_path(record.raw_hash)

    archived = store.archive_raw(record.raw_hash, tmp_path / "cold", evict_local=True)

    assert archived.local_evicted
    assert not hot_path.exists()
    assert store.storage_usage().object_count == 0
    assert store.get_raw(record.raw_hash) == b"cold evidence"
    assert store.restore_archived_raw(record.raw_hash) == hot_path
    assert hot_path.exists()
    assert store.storage_usage().object_count == 1

    archived.archive_path.write_bytes(b"corrupt")
    hot_path.unlink()
    with pytest.raises((OSError, ValueError)):
        store.get_raw(record.raw_hash)
