"""Run small, secret-safe live checks for configured official sources and LLMs.

The command prints only schema/status metadata.  It never prints request URLs,
credentials, raw payloads, or generated text.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
import time
from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from functools import partial
from pathlib import Path
from typing import Any

import requests  # type: ignore[import-untyped]

from warroom.config.environment import load_project_env
from warroom.llm.client import GenerativeLanguageClient, LLMClientError, LLMProvider
from warroom.llm.model_router import ModelRouter, ModelRouterConfig, ModelTier
from warroom.research.collect import (
    CollectionStatus,
    collect_source,
    load_source_configs,
    normalize_opendart_financial_facts,
    requests_requester,
)
from warroom.research.contracts import (
    AccountingScope,
    PeriodKind,
    ReportingPeriod,
    StatementType,
    TimePrecision,
)
from warroom.research.store import ResearchStore

LiveCheck = Callable[[Mapping[str, str]], tuple[int | None, int | None, str]]


@dataclass(frozen=True)
class CheckResult:
    name: str
    status: str
    elapsed_ms: int
    http_status: int | None = None
    record_count: int | None = None
    detail: str | None = None


def _timed(name: str, check: Callable[[], tuple[int | None, int | None, str]]) -> CheckResult:
    started = time.perf_counter()
    try:
        http_status, record_count, detail = check()
    except Exception as exc:  # report boundary intentionally normalizes every provider failure
        detail = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        return CheckResult(
            name=name,
            status="failed",
            elapsed_ms=round((time.perf_counter() - started) * 1000),
            detail=detail,
        )
    return CheckResult(
        name=name,
        status="passed",
        elapsed_ms=round((time.perf_counter() - started) * 1000),
        http_status=http_status,
        record_count=record_count,
        detail=detail,
    )


def _json_response(response: requests.Response) -> Any:
    response.raise_for_status()
    return response.json()


def _fred_check(env: Mapping[str, str]) -> tuple[int, int, str]:
    response = requests.get(
        "https://api.stlouisfed.org/fred/series/observations",
        params={
            "api_key": env["FRED_API_KEY"],
            "file_type": "json",
            "series_id": "DGS10",
            "limit": 2,
            "sort_order": "desc",
        },
        timeout=20,
    )
    payload = _json_response(response)
    if not isinstance(payload, dict) or not isinstance(payload.get("observations"), list):
        raise ValueError("unexpected FRED schema")
    rows = payload["observations"]
    required = {"date", "value", "realtime_start", "realtime_end"}
    if not rows or not required.issubset(rows[0]):
        raise ValueError("FRED observation fields are missing")
    return response.status_code, len(rows), "observation_schema_ok"


def _dart_check(env: Mapping[str, str]) -> tuple[int, int, str]:
    response = requests.get(
        "https://opendart.fss.or.kr/api/list.json",
        params={
            "crtfc_key": env["DART_API_KEY"],
            "bgn_de": "20250101",
            "end_de": "20250110",
            "page_no": 1,
            "page_count": 1,
        },
        timeout=20,
    )
    payload = _json_response(response)
    if not isinstance(payload, dict):
        raise ValueError("unexpected OpenDART schema")
    status = payload.get("status")
    if status not in {"000", "013"}:  # 013 is the documented no-data response
        raise ValueError("OpenDART provider status was not successful")
    rows = payload.get("list", [])
    if not isinstance(rows, list):
        raise ValueError("OpenDART list is not an array")
    if rows and not {"rcept_no", "report_nm", "rcept_dt"}.issubset(rows[0]):
        raise ValueError("OpenDART filing fields are missing")

    financial_response = requests.get(
        "https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json",
        params={
            "crtfc_key": env["DART_API_KEY"],
            "corp_code": "00126380",
            "bsns_year": "2025",
            "reprt_code": "11011",
            "fs_div": "CFS",
        },
        timeout=20,
    )
    financial_payload = _json_response(financial_response)
    if not isinstance(financial_payload, dict) or financial_payload.get("status") != "000":
        raise ValueError("OpenDART financial provider status was not successful")
    financial_rows = financial_payload.get("list")
    required_financial = {
        "account_id",
        "account_nm",
        "currency",
        "reprt_code",
        "sj_div",
        "thstrm_amount",
    }
    if (
        not isinstance(financial_rows, list)
        or not financial_rows
        or not required_financial.issubset(financial_rows[0])
    ):
        raise ValueError("OpenDART financial fields are missing")
    now = datetime.now(UTC)
    duration = ReportingPeriod(
        kind=PeriodKind.DURATION,
        start=date(2025, 1, 1),
        end=date(2025, 12, 31),
    )
    periods = {
        StatementType.BALANCE_SHEET: ReportingPeriod(
            kind=PeriodKind.INSTANT,
            instant=date(2025, 12, 31),
        ),
        StatementType.INCOME_STATEMENT: duration,
        StatementType.COMPREHENSIVE_INCOME_STATEMENT: duration,
        StatementType.CASH_FLOW: duration,
        StatementType.STATEMENT_OF_CHANGES_EQUITY: duration,
    }
    with tempfile.TemporaryDirectory(prefix="warroom-dart-live-") as temp_dir:
        store = ResearchStore(Path(temp_dir) / "research.sqlite")
        record = store.put_raw(
            financial_response.content,
            source_id="OpenDART",
            natural_key="00126380|2025|11011|CFS",
            source_url="https://opendart.fss.or.kr/api/fnlttSinglAcntAll.json",
            provider_locator="00126380|2025|11011|CFS",
            rights_status="live-contract-check",
            retrieved_at=now,
            response_status=financial_response.status_code,
        )
        facts = normalize_opendart_financial_facts(
            financial_rows,
            record=record,
            entity_id="KRX:005930",
            corp_code="00126380",
            receipt_id="annual:00126380:2025:CFS",
            available_at=date(2026, 3, 1),
            available_time_precision=TimePrecision.DATE,
            retrieved_at=now,
            scope=AccountingScope.CFS,
            periods_by_statement=periods,
        )
    if not facts:
        raise ValueError("OpenDART financial normalization returned no facts")
    return (
        financial_response.status_code,
        len(facts),
        f"list_status_{status};financial_rows={len(financial_rows)};normalized_schema_ok",
    )


def _ecos_check(env: Mapping[str, str]) -> tuple[int, int, str]:
    with tempfile.TemporaryDirectory(prefix="warroom-ecos-live-") as temp_dir:
        store = ResearchStore(Path(temp_dir) / "research.sqlite")
        result = collect_source(
            load_source_configs()["ECOS"],
            store=store,
            requester=requests_requester,
            clock=lambda: datetime.now(UTC),
            credentials=env,
        )
    if result.status is not CollectionStatus.SUCCESS or not result.facts:
        raise RuntimeError(result.error_code or "ECOS returned no typed facts")
    return 200, len(result.facts), "typed_policy_rate_adapter_ok"


def _kosis_check(env: Mapping[str, str]) -> tuple[int, int, str]:
    response = requests.get(
        "https://kosis.kr/openapi/statisticsSearch.do",
        params={
            "method": "getList",
            "apiKey": env["KOSIS_API_KEY"],
            "searchNm": "소비자물가지수",
            "sort": "RANK",
            "startCount": 1,
            "resultCount": 5,
            "format": "json",
            "jsonVD": "Y",
        },
        timeout=20,
    )
    payload = _json_response(response)
    if isinstance(payload, dict) and payload.get("err"):
        raise ValueError("KOSIS provider error")
    if not isinstance(payload, list):
        raise ValueError("unexpected KOSIS search schema")
    if payload and not any(key in payload[0] for key in ("TBL_ID", "LINK_URL", "TITLE")):
        raise ValueError("KOSIS search result fields are missing")
    with tempfile.TemporaryDirectory(prefix="warroom-kosis-live-") as temp_dir:
        store = ResearchStore(Path(temp_dir) / "research.sqlite")
        result = collect_source(
            load_source_configs()["KOSIS"],
            store=store,
            requester=requests_requester,
            clock=lambda: datetime.now(UTC),
            credentials=env,
        )
    if result.status is not CollectionStatus.SUCCESS or not result.facts:
        raise RuntimeError(result.error_code or "KOSIS returned no typed facts")
    return response.status_code, len(result.facts), "search_and_typed_cpi_adapter_ok"


def _llm_check(env: Mapping[str, str], provider: LLMProvider) -> tuple[None, int, str]:
    config = ModelRouterConfig.from_env(env)
    client = GenerativeLanguageClient(ModelRouter(config))
    try:
        response = client.generate_text_for_provider(
            'Return one JSON object with exactly this content: {"status":"ok"}',
            provider=provider,
            tier=ModelTier.LOW_COST,
            max_tokens=256 if provider is LLMProvider.NVIDIA else 48,
        )
    except LLMClientError as exc:
        suffix = "" if exc.status_code is None else f":http_{exc.status_code}"
        raise RuntimeError(f"{exc.reason_code}{suffix}") from exc
    parsed = json.loads(response.text)
    if parsed != {"status": "ok"}:
        raise ValueError("LLM did not return the requested minimal schema")
    usage = response.raw.get("usage")
    token_count = 0
    if isinstance(usage, Mapping) and isinstance(usage.get("total_tokens"), int):
        token_count = int(usage["total_tokens"])
    return None, token_count, f"model={response.model}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--include-llm", action="store_true")
    parser.add_argument("--only", action="append", default=[])
    args = parser.parse_args()
    selected = {str(value).upper() for value in args.only}
    env = load_project_env(path=Path(__file__).parents[1] / ".env", environ={})
    checks: list[tuple[str, str, LiveCheck]] = [
        ("FRED", "FRED_API_KEY", _fred_check),
        ("OpenDART", "DART_API_KEY", _dart_check),
        ("ECOS", "ECOS_API_KEY", _ecos_check),
        ("KOSIS", "KOSIS_API_KEY", _kosis_check),
    ]
    results: list[CheckResult] = []
    for name, key, check in checks:
        if selected and name.upper() not in selected:
            continue
        if not env.get(key):
            results.append(CheckResult(name, "missing_credential", 0))
            continue
        results.append(_timed(name, partial(check, env)))
    if args.include_llm:
        for name, key, provider in (
            ("LLM_PRIMARY", "WARROOM_LLM_API_KEY", LLMProvider.PRIMARY),
            ("LLM_NVIDIA", "NVDA_LLM_API_KEY", LLMProvider.NVIDIA),
        ):
            if selected and name.upper() not in selected:
                continue
            if not env.get(key):
                results.append(CheckResult(name, "missing_credential", 0))
                continue
            results.append(_timed(name, partial(_llm_check, env, provider)))
    print(json.dumps([asdict(result) for result in results], ensure_ascii=False, indent=2))
    return 0 if all(result.status == "passed" for result in results) else 1


if __name__ == "__main__":
    sys.exit(main())
