"""S7 split, mutation, outcome, and reproducibility tests."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import pytest

from warroom.research.evaluation import (
    CaseRun,
    CaseStatus,
    EvaluationCase,
    EvaluationSplit,
    ExpectedCaseOutput,
    ForwardOutcome,
    ForwardRegistration,
    MutationRun,
    evaluate_offline,
    validate_case_set,
    validate_outcome,
)
from warroom.research.store import ResearchStore

NOW = datetime(2026, 9, 18, tzinfo=UTC)
RAW = "a" * 64


def case(case_id: str, split: EvaluationSplit, event_group: str) -> EvaluationCase:
    return EvaluationCase(
        case_id=case_id,
        split=split,
        coverage="time",
        event_group=event_group,
        raw_hashes=(RAW,),
        expected=ExpectedCaseOutput(
            report_status="published", metric_ids=("metric:one",), chart_ids=("chart:one",)
        ),
    )


def passing_run(case_id: str) -> CaseRun:
    return CaseRun(
        case_id=case_id,
        status=CaseStatus.PASSED,
        report_status="published",
        metric_ids=("metric:one",),
        chart_ids=("chart:one",),
        raw_hashes=(RAW,),
    )


def test_event_group_cannot_cross_development_and_holdout() -> None:
    with pytest.raises(ValueError, match="crosses"):
        validate_case_set(
            (
                case("DEV-1", EvaluationSplit.DEVELOPMENT, "event-1"),
                case("HOLD-1", EvaluationSplit.HOLDOUT, "event-1"),
            )
        )


def test_offline_evaluation_keeps_not_evaluated_and_mutation_denominators_separate() -> None:
    dev = case("DEV-1", EvaluationSplit.DEVELOPMENT, "event-1")
    holdout = case("HOLD-1", EvaluationSplit.HOLDOUT, "event-2")
    manifest = evaluate_offline(
        cases=(dev, holdout),
        runs=(passing_run("DEV-1"),),
        mutations=(
            MutationRun(mutation_id="m1", case_id="DEV-1", severity="critical", detected=True),
            MutationRun(mutation_id="m2", case_id="DEV-1", severity="critical", detected=False),
            MutationRun(mutation_id="m3", case_id="DEV-1", severity="minor"),
        ),
        split=EvaluationSplit.DEVELOPMENT,
        created_at=NOW,
        code_version="test",
        prompt_hashes={"analyst": "hash"},
    )

    assert manifest.summary.passed == 1
    assert manifest.summary.not_evaluated == 0
    assert manifest.summary.mutation_detection_rate == 0.5
    assert manifest.summary.mutation_not_evaluated == 1
    assert manifest.input_hash and manifest.output_hash


def test_holdout_run_cannot_be_evaluated_in_development_profile() -> None:
    with pytest.raises(ValueError, match="outside"):
        evaluate_offline(
            cases=(
                case("DEV-1", EvaluationSplit.DEVELOPMENT, "event-1"),
                case("HOLD-1", EvaluationSplit.HOLDOUT, "event-2"),
            ),
            runs=(passing_run("HOLD-1"),),
            mutations=(),
            split=EvaluationSplit.DEVELOPMENT,
            created_at=NOW,
            code_version="test",
            prompt_hashes={},
        )


def test_forward_outcome_requires_pre_registered_target_and_matching_horizon() -> None:
    registration = ForwardRegistration(
        report_id="report:one",
        report_version=1,
        registered_at=NOW,
        target_id="CPI",
        horizon="1m",
        baseline_id="last_value",
    )
    outcome = ForwardOutcome(
        report_id="report:one",
        report_version=1,
        target_id="CPI",
        horizon="1m",
        observed_at=NOW,
        value=2.1,
    )
    validate_outcome(registration, outcome)
    with pytest.raises(ValueError, match="target or horizon"):
        validate_outcome(registration, outcome.model_copy(update={"horizon": "3m"}))
    with pytest.raises(ValueError, match="no registered"):
        validate_outcome(
            ForwardRegistration(report_id="report:two", report_version=1, registered_at=NOW),
            outcome,
        )


def test_store_keeps_forward_registration_immutable_before_outcome(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    registration = ForwardRegistration(
        report_id="report:one",
        report_version=1,
        registered_at=NOW,
        target_id="CPI",
        horizon="1m",
    )
    outcome = ForwardOutcome(
        report_id="report:one",
        report_version=1,
        target_id="CPI",
        horizon="1m",
        observed_at=NOW,
        value=2.1,
    )

    assert store.save_forward_registration(registration) == registration
    assert store.get_forward_registration("report:one", 1) == registration
    assert store.save_forward_outcome(outcome) == outcome
    with pytest.raises(ValueError, match="immutable"):
        store.save_forward_registration(registration.model_copy(update={"horizon": "3m"}))
