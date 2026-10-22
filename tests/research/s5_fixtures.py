"""Small immutable evidence packets used by S5 fake-provider tests."""

from __future__ import annotations

from pathlib import Path
from typing import TypeAlias

from tests.research.s3_fixtures import NOW as NOW
from tests.research.s3_fixtures import make_store, seed_series
from warroom.research.analyze import build_standard_metrics, findings_from_metrics
from warroom.research.contracts import (
    DerivedMetric,
    EvidencePacket,
    Finding,
    Observation,
    Unit,
)
from warroom.research.store import ResearchStore

ReviewInputs: TypeAlias = tuple[
    ResearchStore,
    EvidencePacket,
    tuple[Observation, ...],
    tuple[DerivedMetric, ...],
    tuple[Finding, ...],
    tuple[str, ...],
]


def review_inputs(tmp_path: Path) -> ReviewInputs:
    store = make_store(tmp_path)
    facts = seed_series(
        store,
        [str(100 + index) for index in range(14)],
        metric_id="CPI_INDEX",
        entity_id="US_CPI",
        unit=Unit.INDEX_POINTS,
    )
    metrics, partial_reasons = build_standard_metrics(facts, now=NOW)
    findings = findings_from_metrics(metrics, now=NOW)
    packet = EvidencePacket(
        packet_id="packet:s5",
        research_id="research:s5",
        issue_id="issue:s5",
        signal_id="signal:s5",
        snapshot_id="snapshot:s5",
        as_of=NOW,
        fact_ids=tuple(item.fact_id for item in facts),
        raw_hashes=(facts[0].raw_hash,),
        metric_ids=tuple(item.metric_id for item in metrics),
        finding_ids=tuple(item.finding_id for item in findings),
        partial_reasons=partial_reasons,
    )
    chart_ids = tuple(f"chart:{item.metric_id}" for item in metrics)
    return store, packet, tuple(facts), metrics, findings, chart_ids
