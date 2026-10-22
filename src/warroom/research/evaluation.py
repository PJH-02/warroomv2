"""Sealed offline evaluation contracts; this module never invokes collection or an LLM."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Mapping, Sequence

from pydantic import Field, model_validator

from .contracts import ResearchModel


class EvaluationSplit(StrEnum):
    DEVELOPMENT = "development"
    HOLDOUT = "holdout"


class CaseStatus(StrEnum):
    PASSED = "passed"
    FAILED = "failed"
    NOT_EVALUATED = "not_evaluated"


class ExpectedCaseOutput(ResearchModel):
    """Independent checks recorded before reading a case result."""

    report_status: str
    metric_ids: tuple[str, ...] = ()
    chart_ids: tuple[str, ...] = ()
    forbidden_claim_fragments: tuple[str, ...] = ()


class EvaluationCase(ResearchModel):
    """One immutable signal case, whose event group cannot cross the split boundary."""

    case_id: str = Field(min_length=1)
    split: EvaluationSplit
    coverage: str = Field(min_length=1)
    event_group: str = Field(min_length=1)
    raw_hashes: tuple[str, ...] = ()
    expected: ExpectedCaseOutput


class CaseRun(ResearchModel):
    """The separately produced result evaluated against an ``EvaluationCase``."""

    case_id: str
    status: CaseStatus
    report_status: str | None = None
    metric_ids: tuple[str, ...] = ()
    chart_ids: tuple[str, ...] = ()
    report_text: str = ""
    raw_hashes: tuple[str, ...] = ()
    reason: str | None = None


class MutationRun(ResearchModel):
    """A mutation has its own denominator and may remain explicitly unassessed."""

    mutation_id: str = Field(min_length=1)
    case_id: str = Field(min_length=1)
    severity: str = Field(min_length=1)
    detected: bool | None = None


class CaseAssessment(ResearchModel):
    case_id: str
    status: CaseStatus
    failures: tuple[str, ...] = ()


class EvaluationSummary(ResearchModel):
    passed: int = Field(ge=0)
    failed: int = Field(ge=0)
    not_evaluated: int = Field(ge=0)
    mutation_detected: int = Field(ge=0)
    mutation_missed: int = Field(ge=0)
    mutation_not_evaluated: int = Field(ge=0)

    @property
    def evaluated_cases(self) -> int:
        return self.passed + self.failed

    @property
    def mutation_detection_rate(self) -> float | None:
        denominator = self.mutation_detected + self.mutation_missed
        return None if denominator == 0 else self.mutation_detected / denominator


class EvaluationManifest(ResearchModel):
    """A reproducible record without copying protected raw source data."""

    schema_version: str = "1.0"
    created_at: datetime
    code_version: str = Field(min_length=1)
    prompt_hashes: Mapping[str, str]
    selected_case_ids: tuple[str, ...]
    assessments: tuple[CaseAssessment, ...]
    summary: EvaluationSummary
    input_hash: str
    output_hash: str


class ForwardRegistration(ResearchModel):
    """A target is registered before its outcome is known; explanatory reports omit it."""

    report_id: str = Field(min_length=1)
    report_version: int = Field(ge=1)
    registered_at: datetime
    target_id: str | None = None
    horizon: str | None = None
    baseline_id: str | None = None
    metric: str | None = None

    @model_validator(mode="after")
    def require_complete_target_pair(self) -> ForwardRegistration:
        if (self.target_id is None) != (self.horizon is None):
            raise ValueError("target_id and horizon must be registered together")
        return self


class ForwardOutcome(ResearchModel):
    report_id: str
    report_version: int
    target_id: str
    horizon: str
    observed_at: datetime
    value: float


def validate_case_set(cases: Sequence[EvaluationCase]) -> None:
    """Forbid IDs and logical events from leaking across development and holdout."""

    by_id: set[str] = set()
    group_splits: dict[str, EvaluationSplit] = {}
    for case in cases:
        if case.case_id in by_id:
            raise ValueError(f"Duplicate evaluation case id: {case.case_id}")
        by_id.add(case.case_id)
        prior = group_splits.setdefault(case.event_group, case.split)
        if prior is not case.split:
            raise ValueError(f"Event group crosses evaluation split: {case.event_group}")


def select_cases(
    cases: Sequence[EvaluationCase], split: EvaluationSplit
) -> tuple[EvaluationCase, ...]:
    validate_case_set(cases)
    return tuple(case for case in cases if case.split is split)


def assess_case(case: EvaluationCase, run: CaseRun) -> CaseAssessment:
    """Compare deterministic IDs/hashes and prohibited claims without using model confidence."""

    if run.case_id != case.case_id:
        raise ValueError("Case run does not belong to the evaluated case")
    if run.status is CaseStatus.NOT_EVALUATED:
        return CaseAssessment(case_id=case.case_id, status=CaseStatus.NOT_EVALUATED)
    failures: list[str] = []
    if run.status is CaseStatus.FAILED:
        failures.append(run.reason or "runner marked the case failed")
    if run.report_status != case.expected.report_status:
        failures.append("report_status")
    if set(run.metric_ids) != set(case.expected.metric_ids):
        failures.append("metric_ids")
    if set(run.chart_ids) != set(case.expected.chart_ids):
        failures.append("chart_ids")
    if set(run.raw_hashes) != set(case.raw_hashes):
        failures.append("raw_hashes")
    lowered = run.report_text.casefold()
    for forbidden in case.expected.forbidden_claim_fragments:
        if forbidden.casefold() in lowered:
            failures.append(f"forbidden_claim:{forbidden}")
    return CaseAssessment(
        case_id=case.case_id,
        status=CaseStatus.FAILED if failures else CaseStatus.PASSED,
        failures=tuple(failures),
    )


def evaluate_offline(
    *,
    cases: Sequence[EvaluationCase],
    runs: Sequence[CaseRun],
    mutations: Sequence[MutationRun],
    split: EvaluationSplit,
    created_at: datetime,
    code_version: str,
    prompt_hashes: Mapping[str, str],
) -> EvaluationManifest:
    """Evaluate only preselected cases and record every unassessed denominator."""

    selected = select_cases(cases, split)
    run_by_id = {run.case_id: run for run in runs}
    unknown = set(run_by_id).difference(case.case_id for case in selected)
    if unknown:
        raise ValueError(f"Runs are outside the selected split: {sorted(unknown)}")
    assessments = tuple(
        assess_case(
            case,
            run_by_id.get(
                case.case_id, CaseRun(case_id=case.case_id, status=CaseStatus.NOT_EVALUATED)
            ),
        )
        for case in selected
    )
    selected_ids = {case.case_id for case in selected}
    selected_mutations = [item for item in mutations if item.case_id in selected_ids]
    summary = EvaluationSummary(
        passed=sum(item.status is CaseStatus.PASSED for item in assessments),
        failed=sum(item.status is CaseStatus.FAILED for item in assessments),
        not_evaluated=sum(item.status is CaseStatus.NOT_EVALUATED for item in assessments),
        mutation_detected=sum(item.detected is True for item in selected_mutations),
        mutation_missed=sum(item.detected is False for item in selected_mutations),
        mutation_not_evaluated=sum(item.detected is None for item in selected_mutations),
    )
    input_hash = canonical_hash(
        {
            "cases": [case.model_dump(mode="json") for case in selected],
            "runs": [run.model_dump(mode="json") for run in runs],
            "mutations": [item.model_dump(mode="json") for item in selected_mutations],
        }
    )
    output_payload = {
        "assessments": [item.model_dump(mode="json") for item in assessments],
        "summary": summary.model_dump(mode="json"),
    }
    return EvaluationManifest(
        created_at=created_at,
        code_version=code_version,
        prompt_hashes=dict(prompt_hashes),
        selected_case_ids=tuple(case.case_id for case in selected),
        assessments=assessments,
        summary=summary,
        input_hash=input_hash,
        output_hash=canonical_hash(output_payload),
    )


def validate_outcome(registration: ForwardRegistration, outcome: ForwardOutcome) -> None:
    """Prevent after-the-fact attachment of a target to an explanatory report."""

    if registration.target_id is None or registration.horizon is None:
        raise ValueError("Explanatory report has no registered outcome target")
    if (registration.report_id, registration.report_version) != (
        outcome.report_id,
        outcome.report_version,
    ):
        raise ValueError("Outcome belongs to another report version")
    if (registration.target_id, registration.horizon) != (outcome.target_id, outcome.horizon):
        raise ValueError("Outcome target or horizon differs from its registration")


def canonical_hash(value: object) -> str:
    """Hash JSON-compatible evaluation data with stable key order."""

    payload = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()
