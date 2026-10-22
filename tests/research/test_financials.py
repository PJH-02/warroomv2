"""S4-A accounting period, scope, owner, coverage, and exposure tests."""

from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from warroom.research.collect import CollectionError, normalize_opendart_financial_facts
from warroom.research.contracts import (
    AccountingScope,
    CheckStatus,
    FinancialDurationKind,
    FinancialFact,
    OwnerScope,
    PeriodKind,
    ReportingPeriod,
    StatementType,
    TimePrecision,
    Unit,
    ValueStatus,
)
from warroom.research.financials import (
    FinancialAmount,
    SegmentAmount,
    build_macro_exposure,
    calculate_financial_metrics,
    derive_single_quarters,
    financial_metric_to_derived,
    validate_balance_sheet,
    validate_segment_total,
)
from warroom.research.report import charts_from_metrics
from warroom.research.store import ResearchStore

NOW = datetime(2026, 9, 18, tzinfo=UTC)
RAW_HASH = "f" * 64


def financial_fact(
    fact_id: str,
    canonical_id: str,
    value: str,
    *,
    year: int = 2026,
    quarter: int = 2,
    duration_kind: FinancialDurationKind = FinancialDurationKind.YEAR_TO_DATE,
    scope: AccountingScope = AccountingScope.CFS,
    owner_scope: OwnerScope = OwnerScope.NOT_APPLICABLE,
    statement: StatementType = StatementType.INCOME_STATEMENT,
    scale: str = "1",
) -> FinancialFact:
    end_month = quarter * 3
    end_day = 31 if end_month in {3, 12} else 30
    period = ReportingPeriod(
        kind=PeriodKind.INSTANT
        if statement is StatementType.BALANCE_SHEET
        else PeriodKind.DURATION,
        instant=date(year, end_month, end_day)
        if statement is StatementType.BALANCE_SHEET
        else None,
        start=None if statement is StatementType.BALANCE_SHEET else date(year, 1, 1),
        end=None if statement is StatementType.BALANCE_SHEET else date(year, end_month, end_day),
    )
    return FinancialFact(
        fact_id=fact_id,
        source_record_id="dart-source",
        source_id="OpenDART",
        provider_natural_key="20260814000123",
        entity_id="KRX:005930",
        corp_code="00126380",
        receipt_id=f"receipt:{fact_id}",
        taxonomy=f"ifrs-full:{canonical_id}",
        canonical_id=canonical_id,
        context_id=f"FY{year}Q{quarter}:{scope}:{owner_scope}",
        statement=statement,
        scope=scope,
        period=period,
        fiscal_year=year,
        fiscal_quarter=quarter,
        duration_kind=FinancialDurationKind.NOT_APPLICABLE
        if statement is StatementType.BALANCE_SHEET
        else duration_kind,
        owner_scope=owner_scope,
        value=Decimal(value),
        unit=Unit.CURRENCY,
        currency="KRW",
        scale=Decimal(scale),
        value_status=ValueStatus.OBSERVED,
        available_at=NOW,
        available_time_precision=TimePrecision.TIMESTAMP,
        retrieved_at=NOW,
        raw_hash=RAW_HASH,
        provider_locator=f"20260814000123#{canonical_id}",
    )


def test_cumulative_single_quarter_q4_scope_owner_and_correction_guards() -> None:
    q1 = financial_fact("q1", "revenue", "100", quarter=1)
    q2 = financial_fact("q2", "revenue", "260", quarter=2)
    q3 = financial_fact("q3", "revenue", "390", quarter=3)
    q4 = financial_fact(
        "q4", "revenue", "550", quarter=4, duration_kind=FinancialDurationKind.ANNUAL
    )
    values = derive_single_quarters((q1, q2, q3, q4))
    assert [item.value for item in values] == [
        Decimal("100"),
        Decimal("160"),
        Decimal("130"),
        Decimal("160"),
    ]
    assert values[-1].input_fact_ids == ("q3", "q4")

    direct = financial_fact(
        "direct", "revenue", "165", quarter=4, duration_kind=FinancialDurationKind.SINGLE_QUARTER
    )
    direct_result = derive_single_quarters((q1, q2, q3, q4, direct))
    assert direct_result[-1].value == Decimal("165")
    assert direct_result[-1].derived is False

    wrong_scope = financial_fact(
        "wrong-scope", "revenue", "390", quarter=3, scope=AccountingScope.OFS
    )
    result = derive_single_quarters((q1, q2, wrong_scope, q4))
    assert result[-1].value_status is ValueStatus.UNKNOWN
    assert "compatible prior" in result[-1].unavailable_reason

    total_income = financial_fact(
        "total", "net_income", "100", quarter=1, owner_scope=OwnerScope.TOTAL
    )
    controlling_income = financial_fact(
        "owner", "net_income", "90", quarter=1, owner_scope=OwnerScope.CONTROLLING
    )
    owners = derive_single_quarters((total_income, controlling_income))
    assert {item.owner_scope for item in owners} == {OwnerScope.TOTAL, OwnerScope.CONTROLLING}


def test_exact_balance_identity_rejects_current_assets_as_total_assets() -> None:
    current_assets = financial_fact(
        "current-assets", "current_assets", "90", statement=StatementType.BALANCE_SHEET
    )
    liabilities = financial_fact(
        "liabilities", "liabilities_total", "60", statement=StatementType.BALANCE_SHEET
    )
    equity = financial_fact("equity", "equity_total", "30", statement=StatementType.BALANCE_SHEET)
    unavailable = validate_balance_sheet((current_assets, liabilities, equity))
    assert unavailable[0].status is CheckStatus.UNAVAILABLE

    assets = financial_fact(
        "assets", "assets_total", "100", statement=StatementType.BALANCE_SHEET, scale="1000"
    )
    liabilities = financial_fact(
        "liabilities-ok",
        "liabilities_total",
        "60",
        statement=StatementType.BALANCE_SHEET,
        scale="1000",
    )
    equity = financial_fact(
        "equity-ok", "equity_total", "40", statement=StatementType.BALANCE_SHEET, scale="1000"
    )
    check = validate_balance_sheet((assets, liabilities, equity))[0]
    assert check.status is CheckStatus.PASSED
    assert check.tolerance == Decimal("1000")


def test_segment_reconciliation_financial_ratios_and_macro_exposure() -> None:
    consolidated = FinancialAmount(
        entity_id="KRX:005930",
        canonical_id="revenue",
        statement=StatementType.INCOME_STATEMENT,
        scope=AccountingScope.CFS,
        owner_scope=OwnerScope.NOT_APPLICABLE,
        fiscal_year=2026,
        fiscal_quarter=2,
        period_end=date(2026, 6, 30),
        value=Decimal("100"),
        value_status=ValueStatus.OBSERVED,
        input_fact_ids=("revenue",),
    )
    check = validate_segment_total(
        (
            SegmentAmount(
                segment_id="domestic",
                entity_id="KRX:005930",
                period_end=date(2026, 6, 30),
                scope=AccountingScope.CFS,
                canonical_id="revenue",
                value=Decimal("70"),
                value_status=ValueStatus.OBSERVED,
                fact_id="domestic",
            ),
            SegmentAmount(
                segment_id="foreign",
                entity_id="KRX:005930",
                period_end=date(2026, 6, 30),
                scope=AccountingScope.CFS,
                canonical_id="revenue",
                value=Decimal("35"),
                value_status=ValueStatus.OBSERVED,
                fact_id="foreign",
            ),
            SegmentAmount(
                segment_id="elimination",
                entity_id="KRX:005930",
                period_end=date(2026, 6, 30),
                scope=AccountingScope.CFS,
                canonical_id="revenue",
                value=Decimal("-5"),
                value_status=ValueStatus.OBSERVED,
                fact_id="elim",
                is_elimination=True,
            ),
        ),
        consolidated,
    )
    assert check.status is CheckStatus.PASSED
    exposure = build_macro_exposure(
        FinancialAmount(
            **{
                **consolidated.model_dump(),
                "canonical_id": "foreign_revenue",
                "value": Decimal("35"),
                "input_fact_ids": ("foreign",),
            }
        ),
        consolidated,
        exposure_id="foreign_revenue_share",
    )
    assert exposure.ratio == Decimal("0.35")
    assert "not an earnings sensitivity" not in exposure.limitation

    amounts = (
        FinancialAmount(
            **{
                **consolidated.model_dump(),
                "canonical_id": "operating_income",
                "value": Decimal("20"),
                "input_fact_ids": ("op",),
            }
        ),
        consolidated,
        FinancialAmount(
            **{
                **consolidated.model_dump(),
                "canonical_id": "operating_cash_flow",
                "value": Decimal("15"),
                "input_fact_ids": ("ocf",),
            }
        ),
        FinancialAmount(
            **{
                **consolidated.model_dump(),
                "canonical_id": "net_income",
                "value": Decimal("10"),
                "owner_scope": OwnerScope.TOTAL,
                "input_fact_ids": ("ni",),
            }
        ),
    )
    metrics = calculate_financial_metrics(amounts)
    assert next(item for item in metrics if "operating_margin" in item.metric_id).value == Decimal(
        "0.2"
    )
    assert next(item for item in metrics if "ocf_to_net_income" in item.metric_id).value == Decimal(
        "1.5"
    )


def test_financial_metric_reuses_the_s3_chart_artifact_path() -> None:
    revenue = financial_fact(
        "revenue-q", "revenue", "100", duration_kind=FinancialDurationKind.SINGLE_QUARTER
    )
    operating_income = financial_fact(
        "op-q", "operating_income", "20", duration_kind=FinancialDurationKind.SINGLE_QUARTER
    )
    amounts = derive_single_quarters((revenue, operating_income))
    metric = next(
        item
        for item in calculate_financial_metrics(amounts)
        if "operating_margin" in item.metric_id
    )
    derived = financial_metric_to_derived(metric, calculated_at=NOW)
    chart = charts_from_metrics((derived,), (revenue, operating_income), as_of=NOW)[0]
    assert chart.metric_ids == (derived.metric_id,)
    assert chart.series[0].points[0].value == Decimal("0.2")


def test_opendart_normalizer_preserves_cfs_scope_period_field_and_exact_mapping(
    tmp_path: Path,
) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    record = store.put_raw(
        b'{"status":"000"}',
        source_id="OpenDART",
        natural_key="20260814000123",
        source_url="https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json",
        provider_locator="20260814000123",
        rights_status="test-public",
        retrieved_at=NOW,
    )
    rows = (
        {
            "account_id": "ifrs-full_Revenue",
            "account_nm": "매출액",
            "sj_div": "IS",
            "fs_div": "CFS",
            "reprt_code": "11012",
            "thstrm_dt": "2026.01.01 ~ 2026.06.30",
            "thstrm_amount": "160",
            "thstrm_add_amount": "260",
            "currency": "KRW",
            "stock_code": "005930",
        },
    )
    facts = normalize_opendart_financial_facts(
        rows,
        record=record,
        entity_id="KRX:005930",
        corp_code="00126380",
        receipt_id="20260814000123",
        available_at=NOW,
        available_time_precision=TimePrecision.TIMESTAMP,
        retrieved_at=NOW,
        canonical_by_account_id={"ifrs-full_Revenue": "revenue"},
    )
    assert {item.duration_kind for item in facts} == {
        FinancialDurationKind.SINGLE_QUARTER,
        FinancialDurationKind.YEAR_TO_DATE,
    }
    assert {item.scope for item in facts} == {AccountingScope.CFS}
    assert {item.canonical_id for item in facts} == {"revenue"}
    assert all(item.period.end == date(2026, 6, 30) for item in facts)


def test_opendart_actual_shape_requires_explicit_request_scope_and_period(
    tmp_path: Path,
) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    record = store.put_raw(
        b'{"status":"000","list":[]}',
        source_id="OpenDART",
        natural_key="20260401000001",
        source_url="https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json",
        provider_locator="20260401000001",
        rights_status="test-public",
        retrieved_at=NOW,
    )
    actual_shape = (
        {
            "rcept_no": "20260401000001",
            "account_id": "ifrs-full_Revenue",
            "account_nm": "매출액",
            "sj_div": "IS",
            "reprt_code": "11011",
            "bsns_year": "2025",
            "thstrm_amount": "300",
            "currency": "KRW",
        },
        {
            "rcept_no": "20260401000001",
            "account_id": "ifrs-full_Equity",
            "account_nm": "자본",
            "sj_div": "SCE",
            "reprt_code": "11011",
            "bsns_year": "2025",
            "thstrm_amount": "100",
            "currency": "KRW",
        },
    )

    with pytest.raises(CollectionError, match="requested scope"):
        normalize_opendart_financial_facts(
            actual_shape,
            record=record,
            entity_id="KRX:005930",
            corp_code="00126380",
            receipt_id="20260401000001",
            available_at=NOW,
            available_time_precision=TimePrecision.TIMESTAMP,
            retrieved_at=NOW,
        )

    facts = normalize_opendart_financial_facts(
        actual_shape,
        record=record,
        entity_id="KRX:005930",
        corp_code="00126380",
        receipt_id="20260401000001",
        available_at=NOW,
        available_time_precision=TimePrecision.TIMESTAMP,
        retrieved_at=NOW,
        scope=AccountingScope.CFS,
        periods_by_statement={
            StatementType.INCOME_STATEMENT: ReportingPeriod(
                kind=PeriodKind.DURATION,
                start=date(2025, 1, 1),
                end=date(2025, 12, 31),
            ),
            StatementType.STATEMENT_OF_CHANGES_EQUITY: ReportingPeriod(
                kind=PeriodKind.DURATION,
                start=date(2025, 1, 1),
                end=date(2025, 12, 31),
            ),
        },
    )

    assert len(facts) == 2
    assert {fact.statement for fact in facts} == {
        StatementType.INCOME_STATEMENT,
        StatementType.STATEMENT_OF_CHANGES_EQUITY,
    }
    assert all(fact.scope is AccountingScope.CFS for fact in facts)
    assert all(fact.period.start == date(2025, 1, 1) for fact in facts)
    assert all(fact.period.end == date(2025, 12, 31) for fact in facts)
