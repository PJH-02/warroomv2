"""Typed research records and local persistence for the quant analyst pipeline."""

from .collect import CollectionResult, CollectionStatus, SourceConfig
from .contracts import (
    Artifact,
    ChartPoint,
    ChartSeries,
    ChartSpec,
    CheckStatus,
    DerivedMetric,
    EvidencePacket,
    FinancialDurationKind,
    FinancialFact,
    Finding,
    Issue,
    Job,
    Observation,
    OwnerScope,
    PublicationStatus,
    ReleaseMarker,
    ReportDocument,
    ReportSection,
    ResearchSpec,
    SignalEvent,
    SourceHealth,
    SourceRecord,
)
from .detect import DetectionDecision, DetectorSpec
from .report import CodeResearchPipeline
from .store import ResearchStore
from .worker import ResearchWorker

__all__ = [
    "Artifact",
    "ChartPoint",
    "ChartSeries",
    "ChartSpec",
    "CheckStatus",
    "CodeResearchPipeline",
    "DerivedMetric",
    "EvidencePacket",
    "FinancialFact",
    "FinancialDurationKind",
    "Finding",
    "Issue",
    "Job",
    "Observation",
    "OwnerScope",
    "PublicationStatus",
    "ReleaseMarker",
    "ReportDocument",
    "ReportSection",
    "ResearchSpec",
    "ResearchStore",
    "ResearchWorker",
    "SignalEvent",
    "SourceConfig",
    "SourceHealth",
    "SourceRecord",
    "CollectionResult",
    "CollectionStatus",
    "DetectionDecision",
    "DetectorSpec",
]
