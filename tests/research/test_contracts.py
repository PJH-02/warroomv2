"""Contract tests for sourced quantitative research records."""

from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from warroom.research.contracts import (
    AccountingScope,
    FinancialDurationKind,
    FinancialFact,
    Observation,
    PeriodKind,
    ReportingPeriod,
    StatementType,
    TimePrecision,
    Unit,
    ValueStatus,
)

RAW_HASH = "a" * 64
TIME = datetime(2026, 9, 17, 1, 0, tzinfo=UTC)


def make_observation(**changes: object) -> Observation:
    values: dict[str, object] = {
        "fact_id": "obs-1",
        "source_record_id": "source-1",
        "source_id": "FRED",
        "provider_natural_key": "CPIAUCSL",
        "entity_id": "US",
        "metric_id": "CPI_INDEX",
        "period": ReportingPeriod(kind=PeriodKind.INSTANT, instant=date(2026, 8, 1)),
        "value": Decimal("319.1"),
        "unit": Unit.INDEX_POINTS,
        "value_status": ValueStatus.OBSERVED,
        "seasonal_adjustment": "SA",
        "available_at": TIME,
        "available_time_precision": TimePrecision.TIMESTAMP,
        "retrieved_at": TIME,
        "raw_hash": RAW_HASH,
    }
    values.update(changes)
    return Observation(**values)


def make_financial_fact(**changes: object) -> FinancialFact:
    values: dict[str, object] = {
        "fact_id": "financial-1",
        "source_record_id": "source-1",
        "source_id": "OpenDART",
        "provider_natural_key": "20260814000123",
        "entity_id": "KRX:005930",
        "corp_code": "00126380",
        "stock_code": "005930",
        "receipt_id": "20260814000123",
        "taxonomy": "ifrs-full:Revenue",
        "context_id": "CY2026Q2",
        "statement": StatementType.INCOME_STATEMENT,
        "scope": AccountingScope.CFS,
        "duration_kind": FinancialDurationKind.SINGLE_QUARTER,
        "period": ReportingPeriod(
            kind=PeriodKind.DURATION, start=date(2026, 4, 1), end=date(2026, 6, 30)
        ),
        "value": Decimal("74000000000000"),
        "unit": Unit.CURRENCY,
        "currency": "KRW",
        "value_status": ValueStatus.OBSERVED,
        "available_at": TIME,
        "available_time_precision": TimePrecision.TIMESTAMP,
        "retrieved_at": TIME,
        "raw_hash": RAW_HASH,
        "provider_locator": "20260814000123#Revenue",
    }
    values.update(changes)
    return FinancialFact(**values)


def test_contract_rejects_unknown_fields_and_invalid_unit() -> None:
    with pytest.raises(ValidationError):
        make_observation(unexpected="field")
    with pytest.raises(ValidationError):
        make_observation(unit="not-a-unit")


def test_contract_rejects_scope_and_period_mismatches() -> None:
    with pytest.raises(ValidationError, match="CFS or OFS"):
        make_financial_fact(scope=AccountingScope.NOT_APPLICABLE)
    with pytest.raises(ValidationError, match="Balance-sheet facts require an instant period"):
        make_financial_fact(
            statement=StatementType.BALANCE_SHEET,
            period=ReportingPeriod(
                kind=PeriodKind.DURATION, start=date(2026, 1, 1), end=date(2026, 3, 31)
            ),
        )


def test_contract_distinguishes_missing_from_zero() -> None:
    missing = make_observation(value=None, value_status=ValueStatus.MISSING)
    zero = make_observation(
        fact_id="obs-zero", value=Decimal("0"), value_status=ValueStatus.OBSERVED
    )

    assert missing.value is None
    assert missing.value_status is ValueStatus.MISSING
    assert zero.value == Decimal("0")


def test_same_numeric_value_for_different_entities_stays_distinct() -> None:
    samsung = make_observation(fact_id="samsung", entity_id="KRX:005930", value=Decimal("1.2"))
    hyundai = make_observation(fact_id="hyundai", entity_id="KRX:005380", value=Decimal("1.2"))

    assert samsung.entity_id != hyundai.entity_id
    assert samsung.revision_key() != hyundai.revision_key()
