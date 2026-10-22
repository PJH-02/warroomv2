"""Bounded official-source adapters that persist raw bytes before typed facts."""

from __future__ import annotations

import hashlib
import io
import json
import re
import time
import zipfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from enum import StrEnum
from pathlib import Path, PurePosixPath
from typing import Literal, Protocol, cast
from urllib.parse import urlencode

import requests  # type: ignore[import-untyped]
import yaml
from pydantic import BaseModel, ConfigDict, Field, model_validator

from warroom.config.environment import load_project_env

from .contracts import (
    AccountingScope,
    FinancialDurationKind,
    FinancialFact,
    Observation,
    OwnerScope,
    PeriodKind,
    ReportingPeriod,
    SourceRecord,
    StatementType,
    TimePrecision,
    Unit,
    ValueStatus,
)
from .store import ResearchStore, WatermarkAdvance


class CollectionStatus(StrEnum):
    """A collection attempt result without fixture fallback semantics."""

    SUCCESS = "success"
    EMPTY = "empty"
    FAILED = "failed"
    DISABLED = "disabled"
    UNSUPPORTED = "unsupported"


class SeriesConfig(BaseModel):
    """Typed series mapping used by an enabled official-source adapter."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider_series_id: str = Field(min_length=1)
    entity_id: str = Field(min_length=1)
    metric_id: str = Field(min_length=1)
    unit: Unit
    seasonal_adjustment: str = Field(min_length=1)
    frequency: Literal["daily", "monthly", "quarterly", "annual"]
    provider_options: dict[str, str] = Field(default_factory=dict)


class SourceConfig(BaseModel):
    """Versioned operational source configuration."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    source_id: str = Field(min_length=1)
    adapter: Literal["bls", "fred", "ecos", "kosis", "opendart", "disabled"]
    enabled: bool
    live_verified: bool
    disabled_reason: str | None = None
    endpoint: str = Field(min_length=1)
    rights_status: str = Field(min_length=1)
    credential_env: str | None = None
    interval_seconds: int = Field(ge=60)
    timeout_seconds: float = Field(gt=0, le=120)
    max_attempts: int = Field(ge=1, le=5)
    page_size: int = Field(default=100, ge=1, le=100_000)
    overlap_days: int = Field(default=7, ge=0, le=365)
    series: tuple[SeriesConfig, ...] = ()

    @model_validator(mode="after")
    def validate_activation(self) -> SourceConfig:
        if self.enabled and not self.live_verified:
            raise ValueError("Enabled sources must have live_verified=true")
        if not self.enabled and not self.disabled_reason:
            raise ValueError("Disabled sources require disabled_reason")
        if self.adapter in {"bls", "fred", "ecos", "kosis"} and not self.series:
            raise ValueError("Observation adapters require at least one series")
        return self


@dataclass(frozen=True)
class HttpRequest:
    """Minimal HTTP request description suitable for deterministic fixtures."""

    method: Literal["GET", "POST"]
    url: str
    timeout_seconds: float
    body: bytes | None = None
    headers: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class HttpResponse:
    """Raw HTTP result retained before parsing."""

    status_code: int
    body: bytes
    headers: Mapping[str, str]


class Requester(Protocol):
    def __call__(self, request: HttpRequest) -> HttpResponse: ...


Clock = Callable[[], datetime]
Sleeper = Callable[[float], None]


@dataclass(frozen=True)
class CollectionResult:
    """Explicit result for success, normal-empty, disabled, and failed attempts."""

    source_id: str
    status: CollectionStatus
    facts: tuple[Observation, ...] = ()
    prior_facts: tuple[Observation, ...] = ()
    source_records: tuple[SourceRecord, ...] = ()
    cursor: str | None = None
    attempts: int = 0
    is_backfill: bool = False
    error_code: str | None = None
    error_message: str | None = None


@dataclass(frozen=True)
class DartFiling:
    """One OpenDART list item before S4 financial normalization."""

    receipt_no: str
    report_name: str
    receipt_date: date
    correction_of: str | None
    raw_hash: str


@dataclass(frozen=True)
class DartCollectionResult:
    """Paginated OpenDART filing-list result."""

    status: CollectionStatus
    filings: tuple[DartFiling, ...]
    source_records: tuple[SourceRecord, ...]
    cursor: str | None
    attempts: int


@dataclass(frozen=True)
class ZipMember:
    """One safe member retained from an official-document ZIP."""

    name: str
    payload: bytes
    sha256: str


def normalize_opendart_financial_facts(
    rows: Sequence[Mapping[str, object]],
    *,
    record: SourceRecord,
    entity_id: str,
    corp_code: str,
    receipt_id: str,
    available_at: date | datetime,
    available_time_precision: TimePrecision,
    retrieved_at: datetime,
    canonical_by_account_id: Mapping[str, str] | None = None,
    owner_scope_by_account_id: Mapping[str, OwnerScope] | None = None,
    scope: AccountingScope | None = None,
    periods_by_statement: Mapping[StatementType, ReportingPeriod] | None = None,
) -> tuple[FinancialFact, ...]:
    """Normalize actual OpenDART statement fields without name-substring mapping.

    OpenDART documents that interim IS/CIS ``thstrm_amount`` is a three-month value
    and ``thstrm_add_amount`` is a year-to-date value.  Both are retained as separate
    facts.  Cash-flow rows keep only an explicitly supplied cumulative amount because
    the guide does not make their current amount a single-quarter figure.
    """

    if record.source_id != "OpenDART":
        raise ValueError("OpenDART financial normalization requires an OpenDART source record")
    if record.raw_hash == "":
        raise ValueError("OpenDART financial normalization requires a raw manifest")
    canonical_map = canonical_by_account_id or {}
    owner_scope_map = owner_scope_by_account_id or {}
    facts: list[FinancialFact] = []
    for index, row in enumerate(rows):
        account_id = _optional_opendart_text(row, "account_id") or ""
        account_name = _required_opendart_text(row, "account_nm")
        statement = _opendart_statement(_required_opendart_text(row, "sj_div"))
        row_scope = _optional_opendart_text(row, "fs_div")
        resolved_scope = _opendart_scope(row_scope) if row_scope is not None else scope
        if resolved_scope is None:
            raise CollectionError(
                "invalid_scope",
                "OpenDART response omits fs_div; the requested scope must be supplied",
                attempts=1,
            )
        report_code = _required_opendart_text(row, "reprt_code")
        period_text = _optional_opendart_text(row, "thstrm_dt")
        period: ReportingPeriod | None
        if period_text is not None:
            period = _opendart_period(period_text, statement)
        else:
            period = (periods_by_statement or {}).get(statement)
        if period is None:
            raise CollectionError(
                "invalid_period",
                "OpenDART response omits thstrm_dt; an exact filing period must be supplied",
                attempts=1,
            )
        fiscal_year, fiscal_quarter = _opendart_fiscal_period(period, statement)
        currency = _required_opendart_text(row, "currency").upper()
        taxonomy = account_id if account_id else f"opendart-account:{account_name}"
        canonical_id = canonical_map.get(account_id)
        owner_scope = owner_scope_map.get(account_id, OwnerScope.NOT_APPLICABLE)
        base = {
            "source_record_id": record.source_record_id,
            "source_id": record.source_id,
            "provider_natural_key": receipt_id,
            "entity_id": entity_id,
            "corp_code": corp_code,
            "stock_code": _optional_opendart_text(row, "stock_code"),
            "receipt_id": receipt_id,
            "taxonomy": taxonomy,
            "canonical_id": canonical_id,
            "statement": statement,
            "scope": resolved_scope,
            "period": period,
            "fiscal_year": fiscal_year,
            "fiscal_quarter": fiscal_quarter,
            "owner_scope": owner_scope,
            "unit": Unit.CURRENCY,
            "currency": currency,
            "scale": Decimal("1"),
            "available_at": available_at,
            "available_time_precision": available_time_precision,
            "retrieved_at": retrieved_at,
            "raw_hash": record.raw_hash,
            "provider_locator": f"{receipt_id}#{statement.value}#{account_id or account_name}",
        }
        if statement is StatementType.BALANCE_SHEET:
            facts.append(
                FinancialFact.model_validate(
                    {
                        **base,
                        "fact_id": _opendart_fact_id(receipt_id, index, "instant", account_id),
                        "context_id": (
                            f"{receipt_id}:{resolved_scope.value}:{statement.value}:instant"
                        ),
                        "duration_kind": FinancialDurationKind.NOT_APPLICABLE,
                        "value": _opendart_decimal(row.get("thstrm_amount")),
                        "value_status": _opendart_value_status(row.get("thstrm_amount")),
                    }
                )
            )
            continue
        current = _opendart_decimal(row.get("thstrm_amount"))
        cumulative = _opendart_decimal(row.get("thstrm_add_amount"))
        if statement is not StatementType.CASH_FLOW and current is not None:
            facts.append(
                FinancialFact.model_validate(
                    {
                        **base,
                        "fact_id": _opendart_fact_id(receipt_id, index, "current", account_id),
                        "context_id": (
                            f"{receipt_id}:{resolved_scope.value}:{statement.value}:current"
                        ),
                        "duration_kind": (
                            FinancialDurationKind.ANNUAL
                            if report_code == "11011"
                            else FinancialDurationKind.SINGLE_QUARTER
                        ),
                        "value": current,
                        "value_status": ValueStatus.OBSERVED,
                    }
                )
            )
        if cumulative is not None and not (report_code == "11011" and current is not None):
            facts.append(
                FinancialFact.model_validate(
                    {
                        **base,
                        "fact_id": _opendart_fact_id(receipt_id, index, "cumulative", account_id),
                        "context_id": (
                            f"{receipt_id}:{resolved_scope.value}:{statement.value}:cumulative"
                        ),
                        "duration_kind": (
                            FinancialDurationKind.ANNUAL
                            if report_code == "11011"
                            else FinancialDurationKind.YEAR_TO_DATE
                        ),
                        "value": cumulative,
                        "value_status": ValueStatus.OBSERVED,
                    }
                )
            )
        if current is None and cumulative is None:
            facts.append(
                FinancialFact.model_validate(
                    {
                        **base,
                        "fact_id": _opendart_fact_id(receipt_id, index, "missing", account_id),
                        "context_id": (
                            f"{receipt_id}:{resolved_scope.value}:{statement.value}:missing"
                        ),
                        "duration_kind": FinancialDurationKind.YEAR_TO_DATE,
                        "value": None,
                        "value_status": ValueStatus.MISSING,
                    }
                )
            )
    return tuple(facts)


class CollectionError(RuntimeError):
    """A bounded adapter failure whose message contains no credential value."""

    def __init__(self, code: str, message: str, *, attempts: int) -> None:
        super().__init__(message)
        self.code = code
        self.attempts = attempts


def load_source_configs(path: Path | None = None) -> dict[str, SourceConfig]:
    """Load the small source registry used by the autonomous worker."""

    config_path = path or Path(__file__).parents[3] / "spec" / "research" / "config.yaml"
    loaded = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict) or not isinstance(loaded.get("sources"), list):
        raise ValueError("Research source config must contain a sources list")
    configs = [SourceConfig.model_validate(item) for item in loaded["sources"]]
    return {config.source_id: config for config in configs}


def requests_requester(request: HttpRequest) -> HttpResponse:
    """Production HTTP boundary; adapters remain testable through an injected requester."""

    try:
        response = requests.request(
            request.method,
            request.url,
            data=request.body,
            headers=dict(request.headers),
            timeout=request.timeout_seconds,
        )
    except requests.Timeout as exc:
        raise TimeoutError("source request timed out") from exc
    except requests.ConnectionError as exc:
        raise ConnectionError("source connection failed") from exc
    return HttpResponse(
        status_code=response.status_code,
        body=response.content,
        headers={key: value for key, value in response.headers.items()},
    )


def collect_source(
    config: SourceConfig,
    *,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    credentials: Mapping[str, str] | None = None,
    sleeper: Sleeper = time.sleep,
) -> CollectionResult:
    """Dispatch one enabled source without substituting fixture or news data on failure."""

    if not config.enabled:
        return CollectionResult(
            source_id=config.source_id,
            status=CollectionStatus.DISABLED,
            error_code="source_disabled",
            error_message=config.disabled_reason,
        )
    try:
        available_credentials = load_project_env() if credentials is None else credentials
        credential = _credential_for(config, available_credentials)
        if config.adapter == "bls":
            return collect_bls(
                config, store=store, requester=requester, clock=clock, sleeper=sleeper
            )
        if config.adapter == "fred":
            return collect_fred(
                config,
                api_key=credential,
                store=store,
                requester=requester,
                clock=clock,
                sleeper=sleeper,
            )
        if config.adapter == "ecos":
            return collect_ecos(
                config,
                api_key=credential,
                store=store,
                requester=requester,
                clock=clock,
                sleeper=sleeper,
            )
        if config.adapter == "kosis":
            return collect_kosis(
                config,
                api_key=credential,
                store=store,
                requester=requester,
                clock=clock,
                sleeper=sleeper,
            )
    except CollectionError as exc:
        return CollectionResult(
            source_id=config.source_id,
            status=CollectionStatus.FAILED,
            attempts=exc.attempts,
            error_code=exc.code,
            error_message=str(exc),
        )
    return CollectionResult(
        source_id=config.source_id,
        status=CollectionStatus.UNSUPPORTED,
        error_code="unsupported_adapter",
        error_message=f"Adapter {config.adapter} is not an Observation collector",
    )


def collect_bls(
    config: SourceConfig,
    *,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    sleeper: Sleeper = time.sleep,
) -> CollectionResult:
    """Collect configured BLS series through the keyless public v1 API."""

    retrieved_at = clock()
    is_backfill = store.get_watermark(config.source_id) is None
    records: list[SourceRecord] = []
    candidates: list[Observation] = []
    attempts = 0
    for series in config.series:
        url = f"{config.endpoint.rstrip('/')}/{series.provider_series_id}"
        response, used_attempts = _request_with_retry(
            HttpRequest("GET", url, config.timeout_seconds),
            requester=requester,
            max_attempts=config.max_attempts,
            sleeper=sleeper,
        )
        attempts += used_attempts
        record = store.put_raw(
            response.body,
            source_id=config.source_id,
            natural_key=f"{series.provider_series_id}|{retrieved_at.isoformat()}",
            source_url=url,
            provider_locator=series.provider_series_id,
            rights_status=config.rights_status,
            retrieved_at=retrieved_at,
            response_status=response.status_code,
        )
        records.append(record)
        candidates.extend(_parse_bls_observations(response.body, series, record, retrieved_at))

    facts, prior_facts = _partition_new_observations(store, candidates)
    cursor = max(
        (fact.period.identity()[1] for fact in candidates), default=retrieved_at.date().isoformat()
    )
    store.append_facts(
        facts,
        watermark=WatermarkAdvance(config.source_id, cursor, retrieved_at),
    )
    return CollectionResult(
        source_id=config.source_id,
        status=CollectionStatus.SUCCESS if candidates else CollectionStatus.EMPTY,
        facts=tuple(facts),
        prior_facts=tuple(prior_facts),
        source_records=tuple(records),
        cursor=cursor,
        attempts=attempts,
        is_backfill=is_backfill,
    )


def collect_fred(
    config: SourceConfig,
    *,
    api_key: str,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    sleeper: Sleeper = time.sleep,
) -> CollectionResult:
    """Collect complete configured FRED/ALFRED pages with explicit real-time bounds."""

    if not api_key:
        raise CollectionError("missing_credential", "FRED credential is not configured", attempts=0)
    retrieved_at = clock()
    is_backfill = store.get_watermark(config.source_id) is None
    records: list[SourceRecord] = []
    candidates: list[Observation] = []
    attempts = 0
    for series in config.series:
        observation_start = series.provider_options.get("start_period")
        if observation_start:
            try:
                start_date = date.fromisoformat(observation_start)
            except ValueError as exc:
                raise CollectionError(
                    "invalid_config", "FRED start_period must be an ISO date", attempts=0
                ) from exc
            if start_date > retrieved_at.date():
                raise CollectionError(
                    "invalid_config", "FRED start_period cannot be in the future", attempts=0
                )
        else:
            start_date = retrieved_at.date() - timedelta(days=365 * 3)
        realtime_start = max(start_date, retrieved_at.date() - timedelta(days=365 * 3))
        offset = 0
        while True:
            parameters = {
                "series_id": series.provider_series_id,
                "api_key": api_key,
                "file_type": "json",
                "sort_order": "asc",
                "limit": config.page_size,
                "offset": offset,
                "realtime_start": realtime_start.isoformat(),
                "realtime_end": retrieved_at.date().isoformat(),
            }
            if observation_start:
                parameters["observation_start"] = observation_start
            query = urlencode(parameters)
            url = f"{config.endpoint}?{query}"
            response, used_attempts = _request_with_retry(
                HttpRequest("GET", url, config.timeout_seconds),
                requester=requester,
                max_attempts=config.max_attempts,
                sleeper=sleeper,
            )
            attempts += used_attempts
            payload = _load_json_object(response.body, "FRED")
            record = store.put_raw(
                response.body,
                source_id=config.source_id,
                natural_key=f"{series.provider_series_id}|offset={offset}|{retrieved_at.isoformat()}",
                source_url=url,
                provider_locator=f"{series.provider_series_id}:offset={offset}",
                rights_status=config.rights_status,
                retrieved_at=retrieved_at,
                response_status=response.status_code,
            )
            records.append(record)
            page = _parse_fred_observations(payload, series, record, retrieved_at)
            candidates.extend(page)
            total = _required_int(payload, "count", "FRED")
            page_offset = _required_int(payload, "offset", "FRED")
            page_limit = _required_int(payload, "limit", "FRED")
            offset = page_offset + page_limit
            if not page or offset >= total:
                break

    facts, prior_facts = _partition_new_observations(store, candidates)
    cursor = max(
        (fact.period.identity()[1] for fact in candidates), default=retrieved_at.date().isoformat()
    )
    store.append_facts(
        facts,
        watermark=WatermarkAdvance(config.source_id, cursor, retrieved_at),
    )
    return CollectionResult(
        source_id=config.source_id,
        status=CollectionStatus.SUCCESS if candidates else CollectionStatus.EMPTY,
        facts=tuple(facts),
        prior_facts=tuple(prior_facts),
        source_records=tuple(records),
        cursor=cursor,
        attempts=attempts,
        is_backfill=is_backfill,
    )


def collect_ecos(
    config: SourceConfig,
    *,
    api_key: str,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    sleeper: Sleeper = time.sleep,
) -> CollectionResult:
    """Collect bounded ECOS StatisticSearch series without persisting path credentials."""

    if not api_key:
        raise CollectionError("missing_credential", "ECOS credential is not configured", attempts=0)
    retrieved_at = clock()
    is_backfill = store.get_watermark(config.source_id) is None
    records: list[SourceRecord] = []
    candidates: list[Observation] = []
    attempts = 0
    for series in config.series:
        try:
            stat_code, item_code = series.provider_series_id.split("/", maxsplit=1)
        except ValueError as exc:
            raise CollectionError(
                "invalid_config",
                "ECOS provider_series_id must be STAT_CODE/ITEM_CODE1",
                attempts=0,
            ) from exc
        cycle = {"daily": "D", "monthly": "M", "quarterly": "Q", "annual": "A"}[
            series.frequency
        ]
        start_period = _incremental_start_period(config, series, store)
        if not start_period:
            raise CollectionError(
                "invalid_config", "ECOS series requires provider_options.start_period", attempts=0
            )
        end_period = _provider_period(retrieved_at.date(), series.frequency)
        url = (
            f"{config.endpoint.rstrip('/')}/StatisticSearch/{api_key}/json/kr/1/"
            f"{config.page_size}/{stat_code}/{cycle}/{start_period}/{end_period}/{item_code}"
        )
        response, used_attempts = _request_with_retry(
            HttpRequest("GET", url, config.timeout_seconds),
            requester=requester,
            max_attempts=config.max_attempts,
            sleeper=sleeper,
        )
        attempts += used_attempts
        payload = _load_json_object(response.body, "ECOS")
        search = payload.get("StatisticSearch")
        if not isinstance(search, dict):
            raise CollectionError(
                "invalid_payload", "ECOS StatisticSearch is missing", attempts=attempts
            )
        total = _required_int(search, "list_total_count", "ECOS")
        if total > config.page_size:
            raise CollectionError(
                "incomplete_page",
                "ECOS response exceeds configured page_size; narrow or paginate the series",
                attempts=attempts,
            )
        record = store.put_raw(
            response.body,
            source_id=config.source_id,
            natural_key=f"{series.provider_series_id}|{start_period}|{end_period}",
            source_url=f"{config.endpoint.rstrip('/')}/StatisticSearch",
            provider_locator=f"{series.provider_series_id}:{start_period}:{end_period}",
            rights_status=config.rights_status,
            retrieved_at=retrieved_at,
            response_status=response.status_code,
        )
        records.append(record)
        candidates.extend(_parse_ecos_observations(search, series, record, retrieved_at))
    return _finish_observation_collection(
        config,
        store=store,
        candidates=candidates,
        records=records,
        attempts=attempts,
        retrieved_at=retrieved_at,
        is_backfill=is_backfill,
    )


def collect_kosis(
    config: SourceConfig,
    *,
    api_key: str,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    sleeper: Sleeper = time.sleep,
) -> CollectionResult:
    """Collect bounded KOSIS table cells with explicit item and classifier IDs."""

    if not api_key:
        raise CollectionError(
            "missing_credential", "KOSIS credential is not configured", attempts=0
        )
    retrieved_at = clock()
    is_backfill = store.get_watermark(config.source_id) is None
    records: list[SourceRecord] = []
    candidates: list[Observation] = []
    attempts = 0
    for series in config.series:
        options = series.provider_options
        required_options = ("org_id", "item_id", "obj_l1", "start_period")
        if any(not options.get(key) for key in required_options):
            raise CollectionError(
                "invalid_config",
                "KOSIS series requires org_id, item_id, obj_l1, and start_period",
                attempts=0,
            )
        period_code = {"daily": "D", "monthly": "M", "quarterly": "Q", "annual": "Y"}[
            series.frequency
        ]
        params = {
            "method": "getList",
            "apiKey": api_key,
            "format": "json",
            "jsonVD": "Y",
            "orgId": options["org_id"],
            "tblId": series.provider_series_id,
            "itmId": options["item_id"],
            "objL1": options["obj_l1"],
            "prdSe": period_code,
            "startPrdDe": _incremental_start_period(config, series, store),
            "endPrdDe": _provider_period(retrieved_at.date(), series.frequency),
        }
        for index in range(2, 9):
            value = options.get(f"obj_l{index}")
            if value:
                params[f"objL{index}"] = value
        endpoint = f"{config.endpoint.rstrip('/')}/Param/statisticsParameterData.do"
        url = f"{endpoint}?{urlencode(params)}"
        response, used_attempts = _request_with_retry(
            HttpRequest("GET", url, config.timeout_seconds),
            requester=requester,
            max_attempts=config.max_attempts,
            sleeper=sleeper,
        )
        attempts += used_attempts
        payload = _load_json_value(response.body, "KOSIS")
        if isinstance(payload, dict):
            raise CollectionError(
                "provider_error",
                f"KOSIS returned provider error {payload.get('err', 'unknown')}",
                attempts=attempts,
            )
        if not isinstance(payload, list):
            raise CollectionError(
                "invalid_payload", "KOSIS response must be an array", attempts=attempts
            )
        record = store.put_raw(
            response.body,
            source_id=config.source_id,
            natural_key=(
                f"{series.provider_series_id}|{options['item_id']}|"
                f"{params['startPrdDe']}|{params['endPrdDe']}"
            ),
            source_url=url,
            provider_locator=(
                f"{series.provider_series_id}:{options['item_id']}:"
                f"{options['obj_l1']}:{params['startPrdDe']}:{params['endPrdDe']}"
            ),
            rights_status=config.rights_status,
            retrieved_at=retrieved_at,
            response_status=response.status_code,
        )
        records.append(record)
        candidates.extend(_parse_kosis_observations(payload, series, record, retrieved_at))
    return _finish_observation_collection(
        config,
        store=store,
        candidates=candidates,
        records=records,
        attempts=attempts,
        retrieved_at=retrieved_at,
        is_backfill=is_backfill,
    )


def collect_dart_filings(
    config: SourceConfig,
    *,
    api_key: str,
    store: ResearchStore,
    requester: Requester,
    clock: Clock,
    sleeper: Sleeper = time.sleep,
) -> DartCollectionResult:
    """Collect every OpenDART list page; financial normalization remains S4 scope."""

    if not api_key:
        raise CollectionError(
            "missing_credential", "OpenDART credential is not configured", attempts=0
        )
    retrieved_at = clock()
    page_no = 1
    attempts = 0
    filings: list[DartFiling] = []
    records: list[SourceRecord] = []
    while True:
        query = urlencode(
            {"crtfc_key": api_key, "page_no": page_no, "page_count": config.page_size}
        )
        url = f"{config.endpoint}?{query}"
        response, used_attempts = _request_with_retry(
            HttpRequest("GET", url, config.timeout_seconds),
            requester=requester,
            max_attempts=config.max_attempts,
            sleeper=sleeper,
        )
        attempts += used_attempts
        payload = _load_json_object(response.body, "OpenDART")
        status = str(payload.get("status", ""))
        if status == "013":
            break
        if status != "000":
            raise CollectionError(
                "provider_error", "OpenDART returned a non-success status", attempts=attempts
            )
        record = store.put_raw(
            response.body,
            source_id=config.source_id,
            natural_key=f"filing-list|page={page_no}|{retrieved_at.isoformat()}",
            source_url=url,
            provider_locator=f"list.json:page={page_no}",
            rights_status=config.rights_status,
            retrieved_at=retrieved_at,
            response_status=response.status_code,
        )
        records.append(record)
        items = payload.get("list", [])
        if not isinstance(items, list):
            raise CollectionError(
                "invalid_payload", "OpenDART list must be an array", attempts=attempts
            )
        for item in items:
            if not isinstance(item, dict):
                raise CollectionError(
                    "invalid_payload", "OpenDART filing must be an object", attempts=attempts
                )
            receipt_no = _required_text(item, "rcept_no", "OpenDART")
            report_name = _required_text(item, "report_nm", "OpenDART")
            receipt_date = datetime.strptime(
                _required_text(item, "rcept_dt", "OpenDART"), "%Y%m%d"
            ).date()
            filings.append(
                DartFiling(
                    receipt_no=receipt_no,
                    report_name=report_name,
                    receipt_date=receipt_date,
                    correction_of=_correction_target(report_name),
                    raw_hash=record.raw_hash,
                )
            )
        total_page = _required_int(payload, "total_page", "OpenDART")
        if page_no >= total_page:
            break
        page_no += 1
    cursor = max((filing.receipt_no for filing in filings), default=None)
    store.append_facts(
        [],
        watermark=WatermarkAdvance(
            config.source_id,
            cursor or retrieved_at.date().isoformat(),
            retrieved_at,
        ),
    )
    return DartCollectionResult(
        status=CollectionStatus.SUCCESS if filings else CollectionStatus.EMPTY,
        filings=tuple(filings),
        source_records=tuple(records),
        cursor=cursor,
        attempts=attempts,
    )


def extract_zip_members(
    payload: bytes, *, max_total_bytes: int = 100_000_000
) -> tuple[ZipMember, ...]:
    """Return every safe non-directory member instead of selecting only the largest file."""

    members: list[ZipMember] = []
    total = 0
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        for info in archive.infolist():
            path = PurePosixPath(info.filename.replace("\\", "/"))
            if info.is_dir() or path.is_absolute() or ".." in path.parts:
                continue
            total += info.file_size
            if total > max_total_bytes:
                raise ValueError("OpenDART ZIP exceeds configured uncompressed size")
            content = archive.read(info)
            members.append(
                ZipMember(
                    name=path.as_posix(),
                    payload=content,
                    sha256=hashlib.sha256(content).hexdigest(),
                )
            )
    return tuple(members)


def _parse_bls_observations(
    body: bytes,
    series: SeriesConfig,
    record: SourceRecord,
    retrieved_at: datetime,
) -> list[Observation]:
    payload = _load_json_object(body, "BLS")
    if payload.get("status") != "REQUEST_SUCCEEDED":
        raise CollectionError("provider_error", "BLS returned a non-success status", attempts=1)
    results = payload.get("Results")
    if not isinstance(results, dict) or not isinstance(results.get("series"), list):
        raise CollectionError("invalid_payload", "BLS Results.series is missing", attempts=1)
    facts: list[Observation] = []
    for series_payload in results["series"]:
        if not isinstance(series_payload, dict):
            raise CollectionError("invalid_payload", "BLS series must be an object", attempts=1)
        if series_payload.get("seriesID") != series.provider_series_id:
            continue
        rows = series_payload.get("data", [])
        if not isinstance(rows, list):
            raise CollectionError("invalid_payload", "BLS series data must be an array", attempts=1)
        for row in rows:
            if not isinstance(row, dict):
                raise CollectionError(
                    "invalid_payload", "BLS observation must be an object", attempts=1
                )
            period = _required_text(row, "period", "BLS")
            if not period.startswith("M") or period == "M13":
                continue
            observed_date = date(int(_required_text(row, "year", "BLS")), int(period[1:]), 1)
            value, value_status = _parse_decimal_status(row.get("value"))
            fact_id = _fact_id(
                "BLS",
                series.provider_series_id,
                observed_date.isoformat(),
                value_status.value,
                str(value),
            )
            facts.append(
                Observation(
                    fact_id=fact_id,
                    source_record_id=record.source_record_id,
                    source_id="BLS",
                    provider_natural_key=series.provider_series_id,
                    entity_id=series.entity_id,
                    metric_id=series.metric_id,
                    period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=observed_date),
                    value=value,
                    display_value=None if value is None else str(value),
                    unit=series.unit,
                    value_status=value_status,
                    seasonal_adjustment=series.seasonal_adjustment,
                    retrieved_at=retrieved_at,
                    raw_hash=record.raw_hash,
                )
            )
    return facts


def _parse_fred_observations(
    payload: dict[str, object],
    series: SeriesConfig,
    record: SourceRecord,
    retrieved_at: datetime,
) -> list[Observation]:
    rows = payload.get("observations")
    if not isinstance(rows, list):
        raise CollectionError("invalid_payload", "FRED observations is missing", attempts=1)
    facts: list[Observation] = []
    for row in rows:
        if not isinstance(row, dict):
            raise CollectionError(
                "invalid_payload", "FRED observation must be an object", attempts=1
            )
        observed_date = date.fromisoformat(_required_text(row, "date", "FRED"))
        realtime_start = date.fromisoformat(_required_text(row, "realtime_start", "FRED"))
        value, value_status = _parse_decimal_status(row.get("value"))
        fact_id = _fact_id(
            "FRED",
            series.provider_series_id,
            observed_date.isoformat(),
            realtime_start.isoformat(),
            value_status.value,
            str(value),
        )
        facts.append(
            Observation(
                fact_id=fact_id,
                source_record_id=record.source_record_id,
                source_id="FRED",
                provider_natural_key=series.provider_series_id,
                entity_id=series.entity_id,
                metric_id=series.metric_id,
                period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=observed_date),
                value=value,
                display_value=None if value is None else str(value),
                unit=series.unit,
                value_status=value_status,
                seasonal_adjustment=series.seasonal_adjustment,
                vintage_id=realtime_start.isoformat(),
                available_at=realtime_start,
                available_time_precision=TimePrecision.DATE,
                retrieved_at=retrieved_at,
                raw_hash=record.raw_hash,
            )
        )
    return facts


def _parse_ecos_observations(
    search: Mapping[str, object],
    series: SeriesConfig,
    record: SourceRecord,
    retrieved_at: datetime,
) -> list[Observation]:
    rows = search.get("row")
    if not isinstance(rows, list):
        raise CollectionError("invalid_payload", "ECOS rows are missing", attempts=1)
    facts: list[Observation] = []
    for row in rows:
        if not isinstance(row, dict):
            raise CollectionError("invalid_payload", "ECOS row must be an object", attempts=1)
        observed_date = _provider_date(_required_text(row, "TIME", "ECOS"), series.frequency)
        value, value_status = _parse_decimal_status(row.get("DATA_VALUE"))
        fact_id = _fact_id(
            "ECOS",
            series.provider_series_id,
            observed_date.isoformat(),
            value_status.value,
            str(value),
        )
        facts.append(
            Observation(
                fact_id=fact_id,
                source_record_id=record.source_record_id,
                source_id="ECOS",
                provider_natural_key=series.provider_series_id,
                entity_id=series.entity_id,
                metric_id=series.metric_id,
                period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=observed_date),
                value=value,
                display_value=None if value is None else str(value),
                unit=series.unit,
                value_status=value_status,
                seasonal_adjustment=series.seasonal_adjustment,
                retrieved_at=retrieved_at,
                raw_hash=record.raw_hash,
            )
        )
    return facts


def _parse_kosis_observations(
    rows: Sequence[object],
    series: SeriesConfig,
    record: SourceRecord,
    retrieved_at: datetime,
) -> list[Observation]:
    facts: list[Observation] = []
    for row in rows:
        if not isinstance(row, dict):
            raise CollectionError("invalid_payload", "KOSIS row must be an object", attempts=1)
        observed_date = _provider_date(_required_text(row, "PRD_DE", "KOSIS"), series.frequency)
        value, value_status = _parse_decimal_status(row.get("DT"))
        changed_text = row.get("LST_CHN_DE")
        changed_at = (
            date.fromisoformat(changed_text)
            if isinstance(changed_text, str) and changed_text
            else None
        )
        vintage_id = None if changed_at is None else changed_at.isoformat()
        fact_id = _fact_id(
            "KOSIS",
            series.provider_series_id,
            observed_date.isoformat(),
            vintage_id or "unknown",
            value_status.value,
            str(value),
        )
        facts.append(
            Observation(
                fact_id=fact_id,
                source_record_id=record.source_record_id,
                source_id="KOSIS",
                provider_natural_key=series.provider_series_id,
                entity_id=series.entity_id,
                metric_id=series.metric_id,
                period=ReportingPeriod(kind=PeriodKind.INSTANT, instant=observed_date),
                value=value,
                display_value=None if value is None else str(value),
                unit=series.unit,
                value_status=value_status,
                seasonal_adjustment=series.seasonal_adjustment,
                vintage_id=vintage_id,
                available_at=changed_at,
                available_time_precision=(
                    TimePrecision.DATE if changed_at is not None else TimePrecision.UNKNOWN
                ),
                retrieved_at=retrieved_at,
                raw_hash=record.raw_hash,
            )
        )
    return facts


def _finish_observation_collection(
    config: SourceConfig,
    *,
    store: ResearchStore,
    candidates: list[Observation],
    records: list[SourceRecord],
    attempts: int,
    retrieved_at: datetime,
    is_backfill: bool,
) -> CollectionResult:
    facts, prior_facts = _partition_new_observations(store, candidates)
    cursor = max(
        (fact.period.identity()[1] for fact in candidates), default=retrieved_at.date().isoformat()
    )
    store.append_facts(
        facts,
        watermark=WatermarkAdvance(config.source_id, cursor, retrieved_at),
    )
    return CollectionResult(
        source_id=config.source_id,
        status=CollectionStatus.SUCCESS if candidates else CollectionStatus.EMPTY,
        facts=tuple(facts),
        prior_facts=tuple(prior_facts),
        source_records=tuple(records),
        cursor=cursor,
        attempts=attempts,
        is_backfill=is_backfill,
    )


def _provider_period(value: date, frequency: str) -> str:
    if frequency == "daily":
        return value.strftime("%Y%m%d")
    if frequency == "monthly":
        return value.strftime("%Y%m")
    if frequency == "quarterly":
        return f"{value.year}{((value.month - 1) // 3) + 1:02d}"
    if frequency == "annual":
        return str(value.year)
    raise CollectionError("invalid_config", f"Unsupported frequency {frequency}", attempts=0)


def _incremental_start_period(
    config: SourceConfig,
    series: SeriesConfig,
    store: ResearchStore,
) -> str:
    configured = series.provider_options.get("start_period")
    if not configured:
        raise CollectionError(
            "invalid_config",
            f"{config.source_id} series requires provider_options.start_period",
            attempts=0,
        )
    watermark = store.get_watermark(config.source_id)
    if watermark is None:
        return configured
    try:
        overlapping = date.fromisoformat(watermark.cursor) - timedelta(days=config.overlap_days)
    except ValueError as exc:
        raise CollectionError(
            "invalid_cursor", f"{config.source_id} watermark is not an ISO date", attempts=0
        ) from exc
    return max(configured, _provider_period(overlapping, series.frequency))


def _provider_date(value: str, frequency: str) -> date:
    try:
        if frequency == "daily":
            return datetime.strptime(value.replace(".", "").replace("-", ""), "%Y%m%d").date()
        if frequency == "monthly":
            return datetime.strptime(value.replace(".", "").replace("-", ""), "%Y%m").date()
        if frequency == "quarterly":
            compact = value.replace("Q", "").replace(".", "")
            year, quarter = int(compact[:4]), int(compact[-1])
            return date(year, (quarter - 1) * 3 + 1, 1)
        if frequency == "annual":
            return date(int(value[:4]), 1, 1)
    except (TypeError, ValueError) as exc:
        raise CollectionError("invalid_period", "Provider period is invalid", attempts=1) from exc
    raise CollectionError("invalid_config", f"Unsupported frequency {frequency}", attempts=0)


def _partition_new_observations(
    store: ResearchStore,
    candidates: list[Observation],
) -> tuple[list[Observation], list[Observation]]:
    existing = [fact for fact in store.select_facts() if isinstance(fact, Observation)]
    existing_ids = {fact.fact_id for fact in existing}
    existing_by_revision = {fact.revision_key(): fact for fact in existing}
    unique: dict[str, Observation] = {}
    prior: dict[str, Observation] = {}
    for candidate in candidates:
        if candidate.fact_id not in existing_ids:
            unique.setdefault(candidate.fact_id, candidate)
            prior_fact = existing_by_revision.get(candidate.revision_key())
            if prior_fact is not None:
                prior.setdefault(candidate.fact_id, prior_fact)
    return list(unique.values()), list(prior.values())


def _request_with_retry(
    request: HttpRequest,
    *,
    requester: Requester,
    max_attempts: int,
    sleeper: Sleeper,
) -> tuple[HttpResponse, int]:
    for attempt in range(1, max_attempts + 1):
        try:
            response = requester(request)
        except (TimeoutError, ConnectionError) as exc:
            if attempt == max_attempts:
                raise CollectionError(
                    "timeout" if isinstance(exc, TimeoutError) else "connection_error",
                    "Source request timed out"
                    if isinstance(exc, TimeoutError)
                    else "Source connection failed",
                    attempts=attempt,
                ) from exc
            sleeper(min(float(2 ** (attempt - 1)), 5.0))
            continue
        if response.status_code == 429 or 500 <= response.status_code <= 599:
            if attempt == max_attempts:
                raise CollectionError(
                    "rate_limited" if response.status_code == 429 else "upstream_error",
                    f"Source returned HTTP {response.status_code}",
                    attempts=attempt,
                )
            retry_after = response.headers.get("Retry-After")
            delay = (
                float(retry_after) if retry_after and retry_after.isdigit() else 2 ** (attempt - 1)
            )
            sleeper(min(delay, 30.0))
            continue
        if not 200 <= response.status_code <= 299:
            raise CollectionError(
                "http_error", f"Source returned HTTP {response.status_code}", attempts=attempt
            )
        return response, attempt
    raise AssertionError("Retry loop exhausted without a result")


def _credential_for(config: SourceConfig, credentials: Mapping[str, str]) -> str:
    if config.credential_env is None:
        return ""
    credential = credentials.get(config.credential_env, "")
    if config.enabled and not credential:
        raise CollectionError(
            "missing_credential",
            f"Credential alias {config.credential_env} is not configured",
            attempts=0,
        )
    return credential


def _load_json_value(body: bytes, provider: str) -> object:
    try:
        return json.loads(body)
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CollectionError(
            "invalid_json", f"{provider} returned invalid JSON", attempts=1
        ) from exc


def _load_json_object(body: bytes, provider: str) -> dict[str, object]:
    payload = _load_json_value(body, provider)
    if not isinstance(payload, dict):
        raise CollectionError(
            "invalid_payload", f"{provider} response must be an object", attempts=1
        )
    return cast(dict[str, object], payload)


def _required_text(payload: Mapping[str, object], key: str, provider: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value:
        raise CollectionError("invalid_payload", f"{provider} field {key} is missing", attempts=1)
    return value


def _required_opendart_text(payload: Mapping[str, object], key: str) -> str:
    value = payload.get(key)
    if not isinstance(value, str) or not value.strip():
        raise CollectionError("invalid_payload", f"OpenDART field {key} is missing", attempts=1)
    return value.strip()


def _optional_opendart_text(payload: Mapping[str, object], key: str) -> str | None:
    value = payload.get(key)
    return value.strip() if isinstance(value, str) and value.strip() else None


def _opendart_statement(value: str) -> StatementType:
    mapping = {
        "BS": StatementType.BALANCE_SHEET,
        "IS": StatementType.INCOME_STATEMENT,
        "CIS": StatementType.COMPREHENSIVE_INCOME_STATEMENT,
        "CF": StatementType.CASH_FLOW,
        "SCE": StatementType.STATEMENT_OF_CHANGES_EQUITY,
    }
    try:
        return mapping[value]
    except KeyError as exc:
        raise CollectionError(
            "unsupported_statement",
            f"OpenDART statement division {value} is not supported for financial facts",
            attempts=1,
        ) from exc


def _opendart_scope(value: str) -> AccountingScope:
    mapping = {"CFS": AccountingScope.CFS, "OFS": AccountingScope.OFS}
    try:
        return mapping[value]
    except KeyError as exc:
        raise CollectionError(
            "invalid_scope", f"OpenDART scope {value} is not CFS or OFS", attempts=1
        ) from exc


def _opendart_period(value: str, statement: StatementType) -> ReportingPeriod:
    matches = re.findall(r"(\d{4})[.\-/](\d{2})[.\-/](\d{2})", value)
    dates = [date(int(year), int(month), int(day)) for year, month, day in matches]
    if statement is StatementType.BALANCE_SHEET:
        if len(dates) != 1:
            raise CollectionError(
                "invalid_period", "OpenDART balance sheet must have one instant date", attempts=1
            )
        return ReportingPeriod(kind=PeriodKind.INSTANT, instant=dates[0])
    if len(dates) != 2:
        raise CollectionError(
            "invalid_period", "OpenDART duration fact must have start and end dates", attempts=1
        )
    return ReportingPeriod(kind=PeriodKind.DURATION, start=dates[0], end=dates[1])


def _opendart_fiscal_period(period: ReportingPeriod, statement: StatementType) -> tuple[int, int]:
    end = period.instant if statement is StatementType.BALANCE_SHEET else period.end
    if end is None:
        raise CollectionError("invalid_period", "OpenDART fact has no period end", attempts=1)
    return end.year, (end.month - 1) // 3 + 1


def _opendart_decimal(value: object) -> Decimal | None:
    if value is None or not isinstance(value, str) or value.strip() in {"", "-"}:
        return None
    try:
        return Decimal(value.replace(",", "").strip())
    except InvalidOperation as exc:
        raise CollectionError(
            "invalid_value", "OpenDART amount is not decimal", attempts=1
        ) from exc


def _opendart_value_status(value: object) -> ValueStatus:
    return ValueStatus.OBSERVED if _opendart_decimal(value) is not None else ValueStatus.MISSING


def _opendart_fact_id(receipt_id: str, row_index: int, value_kind: str, account_id: str) -> str:
    digest = hashlib.sha256(
        f"{receipt_id}|{row_index}|{value_kind}|{account_id}".encode()
    ).hexdigest()[:24]
    return f"financial:{digest}"


def _required_int(payload: Mapping[str, object], key: str, provider: str) -> int:
    value = payload.get(key)
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    raise CollectionError("invalid_payload", f"{provider} field {key} is missing", attempts=1)


def _parse_decimal_status(value: object) -> tuple[Decimal | None, ValueStatus]:
    if value is None or str(value).strip() in {"", ".", "-"}:
        return None, ValueStatus.MISSING
    try:
        return Decimal(str(value)), ValueStatus.OBSERVED
    except InvalidOperation as exc:
        raise CollectionError("invalid_value", "Provider value is not decimal", attempts=1) from exc


def _fact_id(*parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:24]
    return f"observation:{digest}"


def _correction_target(report_name: str) -> str | None:
    return "prior-filing-unspecified" if report_name.startswith("[정정]") else None
