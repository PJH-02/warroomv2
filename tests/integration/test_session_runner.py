from __future__ import annotations

from datetime import UTC, datetime, timedelta

from warroom.models.enums import (
    CountryScope,
    DataMode,
    DebateMode,
    EvidenceCategory,
    PacketBucket,
    SessionStatus,
    SpilloverChannel,
)
from warroom.models.evidence import Evidence
from warroom.models.session import (
    HouseView,
    Packet,
    PacketCoverage,
    PacketSufficiency,
    Session,
    Snapshot,
)
from warroom.services.session_runner import SessionRunner

BASE_TIME = datetime(2026, 4, 10, tzinfo=UTC)


class IncrementingClock:
    def __init__(self) -> None:
        self.calls = 0

    def __call__(self) -> datetime:
        timestamp = BASE_TIME + timedelta(minutes=self.calls)
        self.calls += 1
        return timestamp


class MemoryMetadataStore:
    def __init__(self) -> None:
        self.sessions: dict[str, Session] = {}

    def create_session(self, session: Session) -> Session:
        self.sessions[session.session_id] = session
        return session

    def update_session(self, session: Session) -> Session:
        self.sessions[session.session_id] = session
        return session

    def get_session(self, session_id: str) -> Session | None:
        return self.sessions.get(session_id)

    def list_sessions(
        self,
        *,
        room_id: str | None = None,
        status: SessionStatus | None = None,
    ) -> list[Session]:
        sessions = list(self.sessions.values())
        if room_id is not None:
            sessions = [session for session in sessions if session.room_id == room_id]
        if status is not None:
            sessions = [session for session in sessions if session.status is status]
        return sessions


class MemoryArtifactStore:
    def __init__(self) -> None:
        self.artifacts: dict[tuple[str, str], object] = {}

    def save_json(self, session_id: str, artifact_name: str, payload: object) -> str:
        self.artifacts[(session_id, artifact_name)] = payload
        return f"{session_id}/{artifact_name}.json"

    def load_json(self, session_id: str, artifact_name: str) -> object:
        return self.artifacts[(session_id, artifact_name)]


def make_evidence(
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


def make_snapshot(session_id: str) -> Snapshot:
    evidence_items = [
        make_evidence(
            "us-rates",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. rates evidence",
            importance_score=0.91,
        ),
        make_evidence(
            "us-dollar",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. dollar evidence",
            importance_score=0.89,
        ),
        make_evidence(
            "kr-exports",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea exports evidence",
            importance_score=0.87,
        ),
        make_evidence(
            "kr-fx",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea FX evidence",
            importance_score=0.86,
        ),
        make_evidence(
            "spillover-rates",
            bucket=PacketBucket.GLOBAL_SPILLOVER,
            country_scope=CountryScope.GLOBAL,
            title="Rates spillover evidence",
            importance_score=0.88,
            spillover_channels=[SpilloverChannel.RATES],
        ),
        make_evidence(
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


def test_session_runner_creates_and_fetches_session_metadata() -> None:
    metadata_store = MemoryMetadataStore()
    runner = SessionRunner(metadata_store, MemoryArtifactStore(), clock=IncrementingClock())

    session = runner.create_session(
        room_id="room-a",
        session_id="session-a",
        metadata={"trigger": "manual"},
    )

    assert session.status is SessionStatus.CREATED
    assert session.created_at == BASE_TIME
    assert session.metadata == {"trigger": "manual"}
    assert runner.fetch_session("session-a") == session
    assert metadata_store.sessions["session-a"] == session


def test_session_runner_runs_persists_and_fetches_completed_result() -> None:
    artifact_store = MemoryArtifactStore()
    runner = SessionRunner(MemoryMetadataStore(), artifact_store, clock=IncrementingClock())
    runner.create_session(room_id="room-a", session_id="session-a")

    result = runner.run_session("session-a", make_snapshot("session-a"), attack_budget=4)
    fetched = runner.fetch_result("session-a")

    assert result.session.status is SessionStatus.COMPLETED
    assert result.session.created_at == BASE_TIME
    assert result.session.started_at == BASE_TIME + timedelta(minutes=1)
    assert result.delta == []
    assert ("session-a", "snapshot") in artifact_store.artifacts
    assert ("session-a", "state") in artifact_store.artifacts
    assert ("session-a", "delta") in artifact_store.artifacts
    assert fetched.session == result.session
    assert fetched.house_view == result.house_view
    assert fetched.debate_trace.messages[-1].turn_index == len(fetched.debate_trace.messages) - 1


def test_session_runner_prepares_snapshot_and_can_run_without_inline_snapshot() -> None:
    artifact_store = MemoryArtifactStore()
    runner = SessionRunner(MemoryMetadataStore(), artifact_store, clock=IncrementingClock())
    runner.create_session(room_id="room-a", session_id="session-a")

    prepared = runner.prepare_session(
        "session-a",
        make_snapshot("session-a"),
        metadata_update={
            "data_mode": DataMode.DEMO.value,
            "debate_mode": DebateMode.DETERMINISTIC.value,
        },
    )
    result = runner.run_session("session-a", None, attack_budget=4)

    assert prepared.snapshot_id == "session-a:snapshot"
    assert prepared.metadata["data_mode"] == "demo"
    assert result.session.status is SessionStatus.COMPLETED
    assert result.snapshot.snapshot_id == "session-a:snapshot"


def test_session_runner_builds_delta_against_previous_completed_room_session() -> None:
    metadata_store = MemoryMetadataStore()
    artifact_store = MemoryArtifactStore()
    runner = SessionRunner(metadata_store, artifact_store, clock=IncrementingClock())
    previous_session = Session(
        session_id="previous",
        room_id="room-a",
        status=SessionStatus.COMPLETED,
        created_at=BASE_TIME - timedelta(days=2),
        completed_at=BASE_TIME - timedelta(days=1),
    )
    metadata_store.create_session(previous_session)
    artifact_store.save_json(
        "previous",
        "house_view",
        HouseView(
            session_id="previous",
            us_view="Older U.S. base case",
            kr_view="Older Korea base case",
            spillover_interpretation="Older spillover interpretation",
            dissent=["older dissent"],
        ).model_dump(mode="json"),
    )
    runner.create_session(room_id="room-a", session_id="current")

    result = runner.run_session("current", make_snapshot("current"), attack_budget=4)

    assert result.session.metadata["delta_baseline_session_id"] == "previous"
    assert {item.aspect for item in result.delta} == {
        "us_view",
        "kr_view",
        "spillover_interpretation",
        "dissent",
    }
    assert all(item.changed for item in result.delta)
    assert all("previous" in item.summary for item in result.delta)


def test_session_runner_rejects_snapshot_for_different_session() -> None:
    metadata_store = MemoryMetadataStore()
    runner = SessionRunner(metadata_store, MemoryArtifactStore(), clock=IncrementingClock())
    runner.create_session(room_id="room-a", session_id="session-a")

    try:
        runner.run_session("session-a", make_snapshot("session-b"))
    except ValueError as exc:
        assert "Snapshot session_id must match" in str(exc)
    else:
        raise AssertionError("Expected snapshot/session mismatch to fail")

    assert metadata_store.sessions["session-a"].status is SessionStatus.CREATED
