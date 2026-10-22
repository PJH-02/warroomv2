"""S6 publication visibility: invalid artifacts never advance the report pointer."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.research.s3_fixtures import NOW, queue_latest, seed_series
from warroom.research.contracts import Unit
from warroom.research.report import (
    CodeResearchPipeline,
    PublicationValidationError,
    charts_from_metrics,
)
from warroom.research.store import ResearchStore


def test_invalid_chart_stays_private_until_a_complete_version_is_published(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    observations = seed_series(
        store,
        [str(100 + index) for index in range(14)],
        metric_id="CPI_INDEX",
        entity_id="US",
        unit=Unit.INDEX_POINTS,
    )
    _signal, job = queue_latest(store, observations, suffix="publication")

    def incomplete_charts(*args, **kwargs):  # type: ignore[no-untyped-def]
        del args, kwargs
        return ()

    monkeypatch.setattr("warroom.research.report.charts_from_metrics", incomplete_charts)
    with pytest.raises(PublicationValidationError, match="Every metric"):
        CodeResearchPipeline(store, clock=lambda: NOW)(job)

    assert store.list_reports() == []
    assert store.get_report("report:issue:publication") is None

    monkeypatch.setattr("warroom.research.report.charts_from_metrics", charts_from_metrics)
    result_ref = CodeResearchPipeline(store, clock=lambda: NOW)(job)
    report = store.get_report("report:issue:publication")

    assert result_ref == "report:issue:publication@1"
    assert report is not None
    assert store.get_report_charts(report.report_id, report.version)
