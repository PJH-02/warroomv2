"""S4-D rule tests for official status, thresholds, ties, exemptions, and missing data."""

from datetime import date
from decimal import Decimal

from warroom.research.contracts import CheckStatus
from warroom.research.rules import (
    RuleClause,
    RuleInput,
    RulePackage,
    diff_rule_packages,
    evaluate_rules,
)

HASH = "1" * 64


def package(**changes: object) -> RulePackage:
    values: dict[str, object] = {
        "package_id": "low-pbr-example",
        "version": 1,
        "source_hash": HASH,
        "source_url": "https://official.example/rule",
        "announced_on": date(2026, 9, 1),
        "effective_on": date(2026, 10, 1),
        "status": "final",
        "evidence_kind": "official",
        "validated": True,
        "universe_definition": "official point-in-time universe",
        "required_inputs": ("pbr", "eligible"),
        "eligibility_clauses": (
            RuleClause(
                clause_id="pbr",
                source_locator="article 2",
                input_id="pbr",
                operator="lt",
                threshold=Decimal("1"),
                tie_policy="excluded",
                description="PBR below threshold",
            ),
            RuleClause(
                clause_id="eligible",
                source_locator="article 3",
                input_id="eligible",
                operator="eq",
                threshold=True,
                tie_policy="included",
                description="universe eligibility",
            ),
        ),
        "exemption_clauses": (
            RuleClause(
                clause_id="exemption",
                source_locator="article 5",
                input_id="exemption",
                operator="eq",
                threshold=True,
                tie_policy="included",
                description="exemption filing",
            ),
        ),
        "notes": "fixture only; not an actual low-PBR rule",
    }
    values.update(changes)
    return RulePackage(**values)


def inputs(**overrides: RuleInput) -> dict[str, RuleInput]:
    result = {
        "pbr": RuleInput(input_id="pbr", value=Decimal("0.9"), known=True, fact_ids=("pbr-fact",)),
        "eligible": RuleInput(
            input_id="eligible", value=True, known=True, fact_ids=("universe-fact",)
        ),
        "exemption": RuleInput(
            input_id="exemption", value=False, known=True, fact_ids=("exemption-fact",)
        ),
    }
    result.update(overrides)
    return result


def test_final_validated_official_rule_has_trace_and_boundary_policy() -> None:
    decision = evaluate_rules(
        package(), entity_id="KRX:005930", inputs=inputs(), as_of=date(2026, 10, 1)
    )
    assert decision.status == "eligible"
    assert decision.check_status is CheckStatus.PASSED
    assert [item.status for item in decision.trace] == ["pass", "pass", "fail"]

    boundary = evaluate_rules(
        package(),
        entity_id="KRX:005930",
        inputs=inputs(
            pbr=RuleInput(input_id="pbr", value=Decimal("1"), known=True, fact_ids=("pbr-fact",))
        ),
        as_of=date(2026, 10, 1),
    )
    assert boundary.status == "ineligible"

    exemption = evaluate_rules(
        package(),
        entity_id="KRX:005930",
        inputs=inputs(
            exemption=RuleInput(
                input_id="exemption", value=True, known=True, fact_ids=("exemption-fact",)
            )
        ),
        as_of=date(2026, 10, 1),
    )
    assert exemption.status == "exemption_review"


def test_draft_synthetic_effective_date_and_missing_inputs_remain_unknown() -> None:
    before_effective = evaluate_rules(
        package(), entity_id="KRX:005930", inputs=inputs(), as_of=date(2026, 9, 30)
    )
    assert before_effective.status == "unknown"
    assert before_effective.check_status is CheckStatus.UNAVAILABLE
    assert (
        evaluate_rules(
            package(status="draft"),
            entity_id="KRX:005930",
            inputs=inputs(),
            as_of=date(2026, 10, 1),
        ).status
        == "unknown"
    )
    assert (
        evaluate_rules(
            package(evidence_kind="synthetic"),
            entity_id="KRX:005930",
            inputs=inputs(),
            as_of=date(2026, 10, 1),
        ).status
        == "unknown"
    )
    missing = evaluate_rules(
        package(), entity_id="KRX:005930", inputs={"pbr": inputs()["pbr"]}, as_of=date(2026, 10, 1)
    )
    assert missing.status == "unknown"


def test_changed_rule_document_is_reported_but_not_auto_executed() -> None:
    changed = package(version=2, source_hash="2" * 64, validated=False)
    diff = diff_rule_packages(package(), changed)
    assert "source_hash" in diff.changed_fields
    assert diff.execution_allowed is False
    assert "validation" in diff.reason
