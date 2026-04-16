"""API test helpers for Phase 4 session runs."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from fastapi.testclient import TestClient

from apps.api.main import create_app
from warroom.models.enums import (
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    SpilloverChannel,
)
from warroom.models.evidence import Evidence
from warroom.models.session import Packet, PacketCoverage, PacketSufficiency, Snapshot

BASE_TIME = datetime(2026, 4, 10, tzinfo=UTC)


def make_client(tmp_path: Path) -> TestClient:
    """Create a TestClient backed by temp local SQLite/artifact stores."""

    app = create_app(
        database_path=tmp_path / "metadata.sqlite3",
        artifact_root=tmp_path / "artifacts",
    )
    return TestClient(app)


def make_snapshot(session_id: str) -> Snapshot:
    """Build a packet-sufficient frozen snapshot for API/session-run tests."""

    evidence_items = [
        _evidence(
            "us-rates",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. rates evidence",
            importance_score=0.91,
        ),
        _evidence(
            "us-dollar",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. dollar evidence",
            importance_score=0.89,
        ),
        _evidence(
            "kr-exports",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea exports evidence",
            importance_score=0.87,
        ),
        _evidence(
            "kr-fx",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea FX evidence",
            importance_score=0.86,
        ),
        _evidence(
            "spillover-rates",
            bucket=PacketBucket.GLOBAL_SPILLOVER,
            country_scope=CountryScope.GLOBAL,
            title="Rates spillover evidence",
            importance_score=0.88,
            spillover_channels=[SpilloverChannel.RATES],
        ),
        _evidence(
            "spillover-usd",
            bucket=PacketBucket.GLOBAL_SPILLOVER,
            country_scope=CountryScope.GLOBAL,
            title="USD spillover evidence",
            importance_score=0.85,
            spillover_channels=[SpilloverChannel.USD],
        ),
    ]
    return Snapshot(
        snapshot_id=f"{session_id}:snapshot",
        session_id=session_id,
        built_at=BASE_TIME,
        evidence_items=evidence_items,
        packets=[
            Packet(
                packet_id=f"{session_id}:snapshot:{bucket.value}",
                session_id=session_id,
                snapshot_id=f"{session_id}:snapshot",
                bucket=bucket,
                evidence_ids=[
                    item.evidence_id for item in evidence_items if bucket in item.packet_targets
                ],
                generated_at=BASE_TIME,
            )
            for bucket in PacketBucket
        ],
        packet_sufficiency={
            bucket: PacketSufficiency(
                bucket=bucket,
                is_sufficient=True,
                coverage=PacketCoverage(
                    official_or_release_items=2,
                    market_proxy_items=0,
                    total_items=2,
                    spillover_channels=[
                        SpilloverChannel.RATES.value,
                        SpilloverChannel.USD.value,
                    ],
                    required_series_present=[],
                ),
            )
            for bucket in PacketBucket
        },
    )


def run_completed_session(client: TestClient, session_id: str = "session-a") -> None:
    """Create and run one completed session for artifact/SSE tests."""

    create_response = client.post(
        "/api/sessions",
        json={"room_id": "room-a", "session_id": session_id},
    )
    assert create_response.status_code == 201
    run_response = client.post(
        f"/api/sessions/{session_id}/run",
        json={"snapshot": make_snapshot(session_id).model_dump(mode="json"), "attack_budget": 4},
    )
    assert run_response.status_code == 200


def _evidence(
    evidence_id: str,
    *,
    bucket: PacketBucket,
    country_scope: CountryScope,
    title: str,
    importance_score: float,
    spillover_channels: list[SpilloverChannel] | None = None,
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=evidence_id,
        provider="fixture",
        source_family="fixture",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=country_scope,
        title=title,
        summary=f"{title} summary",
        observed_at=BASE_TIME,
        source_url=f"https://example.com/{evidence_id}",
        packet_targets=[bucket],
        spillover_channels=spillover_channels or [],
        source_quality_score=0.8,
        importance_score=importance_score,
    )
