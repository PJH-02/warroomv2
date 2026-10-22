"""Validated official-rule evaluation with clause-level pass/fail/unknown trace."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Literal, Mapping

from pydantic import Field, model_validator

from .contracts import CheckStatus, ResearchModel


class RuleEvaluationError(ValueError):
    """Raised for malformed rule packages rather than silently changing their meaning."""


class RuleInput(ResearchModel):
    """One evaluated input, including its known/missing state and source facts."""

    input_id: str
    value: Decimal | bool | None = None
    fact_ids: tuple[str, ...] = ()
    known: bool

    @model_validator(mode="after")
    def validate_known_value(self) -> RuleInput:
        if self.known and self.value is None:
            raise ValueError("Known rule inputs require a value")
        if not self.known and self.value is not None:
            raise ValueError("Unknown rule inputs cannot carry a value")
        return self


class RuleClause(ResearchModel):
    """A deterministic clause that compares one explicit input with a threshold."""

    clause_id: str
    source_locator: str
    input_id: str
    operator: Literal["lt", "lte", "gt", "gte", "eq", "neq"]
    threshold: Decimal | bool
    aggregation_window: str | None = None
    tie_policy: Literal["included", "excluded", "unknown"] = "unknown"
    description: str


class RulePackage(ResearchModel):
    """A versioned official or synthetic rule source, executable only when validated."""

    package_id: str
    version: int = Field(ge=1)
    source_hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    source_url: str
    announced_on: date
    effective_on: date | None = None
    status: Literal["draft", "final"]
    evidence_kind: Literal["official", "synthetic"]
    validated: bool
    universe_definition: str
    required_inputs: tuple[str, ...]
    eligibility_clauses: tuple[RuleClause, ...]
    exemption_clauses: tuple[RuleClause, ...] = ()
    notes: str


class ClauseTrace(ResearchModel):
    """Clause-level outcome that reveals threshold, tie, and missing-data handling."""

    clause_id: str
    status: Literal["pass", "fail", "unknown"]
    input_id: str
    actual: Decimal | bool | None = None
    threshold: Decimal | bool
    reason: str
    fact_ids: tuple[str, ...] = ()


class RuleDecision(ResearchModel):
    """Eligibility output with an audit trace, distinct from a price or return forecast."""

    package_id: str
    package_version: int
    entity_id: str
    status: Literal["eligible", "ineligible", "exemption_review", "unknown"]
    check_status: CheckStatus
    trace: tuple[ClauseTrace, ...]
    fact_ids: tuple[str, ...] = ()
    caveat: str = "정책 대상 판정이며 주가 상승 또는 투자 추천을 뜻하지 않는다."
    unavailable_reason: str | None = None


class RuleChange(ResearchModel):
    """A source-version comparison that reports changes without auto-executing a rule."""

    package_id: str
    changed_fields: tuple[str, ...]
    execution_allowed: bool
    reason: str


def evaluate_rules(
    package: RulePackage,
    *,
    entity_id: str,
    inputs: Mapping[str, RuleInput],
    as_of: date,
) -> RuleDecision:
    """Evaluate an official, final, effective, human-validated package only."""

    if package.evidence_kind != "official":
        return _unknown_decision(
            package, entity_id, "synthetic fixtures cannot make an official policy decision"
        )
    if not package.validated:
        return _unknown_decision(
            package, entity_id, "rule package has not been validated against its official text"
        )
    if package.status != "final":
        return _unknown_decision(
            package, entity_id, "draft rule package cannot make an official decision"
        )
    if package.effective_on is None or as_of < package.effective_on:
        return _unknown_decision(package, entity_id, "rule is not effective at the requested date")
    absent = [input_id for input_id in package.required_inputs if input_id not in inputs]
    if absent:
        return _unknown_decision(
            package, entity_id, f"required rule inputs are missing: {', '.join(absent)}"
        )
    eligibility_trace = tuple(
        _evaluate_clause(clause, inputs.get(clause.input_id))
        for clause in package.eligibility_clauses
    )
    exemption_trace = tuple(
        _evaluate_clause(clause, inputs.get(clause.input_id))
        for clause in package.exemption_clauses
    )
    trace = eligibility_trace + exemption_trace
    fact_ids = tuple(
        dict.fromkeys(fact_id for item in inputs.values() for fact_id in item.fact_ids)
    )
    if any(item.status == "unknown" for item in trace):
        return RuleDecision(
            package_id=package.package_id,
            package_version=package.version,
            entity_id=entity_id,
            status="unknown",
            check_status=CheckStatus.UNAVAILABLE,
            trace=trace,
            fact_ids=fact_ids,
            unavailable_reason="at least one clause has unknown input, tie treatment, or coverage",
        )
    if any(item.status == "pass" for item in exemption_trace):
        return RuleDecision(
            package_id=package.package_id,
            package_version=package.version,
            entity_id=entity_id,
            status="exemption_review",
            check_status=CheckStatus.PASSED,
            trace=trace,
            fact_ids=fact_ids,
        )
    if all(item.status == "pass" for item in eligibility_trace):
        return RuleDecision(
            package_id=package.package_id,
            package_version=package.version,
            entity_id=entity_id,
            status="eligible",
            check_status=CheckStatus.PASSED,
            trace=trace,
            fact_ids=fact_ids,
        )
    return RuleDecision(
        package_id=package.package_id,
        package_version=package.version,
        entity_id=entity_id,
        status="ineligible",
        check_status=CheckStatus.PASSED,
        trace=trace,
        fact_ids=fact_ids,
    )


def diff_rule_packages(previous: RulePackage, current: RulePackage) -> RuleChange:
    """Identify rule text/version changes and refuse execution until re-validation."""

    if previous.package_id != current.package_id:
        raise RuleEvaluationError("Only versions of the same package may be compared")
    fields = (
        "source_hash",
        "source_url",
        "announced_on",
        "effective_on",
        "status",
        "universe_definition",
        "required_inputs",
        "eligibility_clauses",
        "exemption_clauses",
    )
    changed = tuple(
        field for field in fields if getattr(previous, field) != getattr(current, field)
    )
    return RuleChange(
        package_id=current.package_id,
        changed_fields=changed,
        execution_allowed=current.evidence_kind == "official"
        and current.status == "final"
        and current.validated
        and not changed,
        reason="unchanged validated final official package"
        if not changed
        else "new or changed official text needs human validation before deterministic execution",
    )


def _evaluate_clause(clause: RuleClause, value: RuleInput | None) -> ClauseTrace:
    if value is None or not value.known:
        return ClauseTrace(
            clause_id=clause.clause_id,
            status="unknown",
            input_id=clause.input_id,
            threshold=clause.threshold,
            reason="required input is missing",
        )
    actual = value.value
    if actual is None or type(actual) is not type(clause.threshold):
        return ClauseTrace(
            clause_id=clause.clause_id,
            status="unknown",
            input_id=clause.input_id,
            threshold=clause.threshold,
            reason="input type does not match clause threshold",
            fact_ids=value.fact_ids,
        )
    if actual == clause.threshold and clause.tie_policy == "unknown":
        return ClauseTrace(
            clause_id=clause.clause_id,
            status="unknown",
            input_id=clause.input_id,
            actual=actual,
            threshold=clause.threshold,
            reason="tie handling is not validated",
            fact_ids=value.fact_ids,
        )
    passed = _compare(actual, clause.operator, clause.threshold)
    if actual == clause.threshold and clause.tie_policy == "included":
        passed = True
    if actual == clause.threshold and clause.tie_policy == "excluded":
        passed = False
    return ClauseTrace(
        clause_id=clause.clause_id,
        status="pass" if passed else "fail",
        input_id=clause.input_id,
        actual=actual,
        threshold=clause.threshold,
        reason=clause.description,
        fact_ids=value.fact_ids,
    )


def _compare(actual: Decimal | bool, operator: str, threshold: Decimal | bool) -> bool:
    if operator == "lt":
        return actual < threshold
    if operator == "lte":
        return actual <= threshold
    if operator == "gt":
        return actual > threshold
    if operator == "gte":
        return actual >= threshold
    if operator == "eq":
        return actual == threshold
    if operator == "neq":
        return actual != threshold
    raise RuleEvaluationError(f"Unsupported rule operator: {operator}")


def _unknown_decision(package: RulePackage, entity_id: str, reason: str) -> RuleDecision:
    return RuleDecision(
        package_id=package.package_id,
        package_version=package.version,
        entity_id=entity_id,
        status="unknown",
        check_status=CheckStatus.UNAVAILABLE,
        trace=(),
        unavailable_reason=reason,
    )
