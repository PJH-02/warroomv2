"""Official-source adapter, pagination, retry, and atomic cursor tests."""

from __future__ import annotations

import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from _pytest.monkeypatch import MonkeyPatch

from warroom.research.collect import (
    CollectionError,
    CollectionStatus,
    HttpResponse,
    SeriesConfig,
    SourceConfig,
    collect_bls,
    collect_dart_filings,
    collect_ecos,
    collect_kosis,
    collect_source,
    extract_zip_members,
    load_source_configs,
)
from warroom.research.contracts import Unit
from warroom.research.detect import detect_collection_result, queue_signal
from warroom.research.store import ResearchStore, WatermarkAdvance

NOW = datetime(2026, 9, 17, 9, 0, tzinfo=UTC)


def bls_config(*, max_attempts: int = 3) -> SourceConfig:
    return SourceConfig(
        source_id="BLS",
        adapter="bls",
        enabled=True,
        live_verified=True,
        endpoint="https://api.bls.gov/publicAPI/v1/timeseries/data",
        rights_status="public_official",
        interval_seconds=86_400,
        timeout_seconds=10,
        max_attempts=max_attempts,
        series=(
            SeriesConfig(
                provider_series_id="CUSR0000SA0",
                entity_id="US",
                metric_id="CPI_INDEX_SA",
                unit=Unit.INDEX_POINTS,
                seasonal_adjustment="SA",
                frequency="monthly",
            ),
        ),
    )


def dart_config() -> SourceConfig:
    return SourceConfig(
        source_id="OpenDART",
        adapter="opendart",
        enabled=True,
        live_verified=True,
        endpoint="https://opendart.fss.or.kr/api/list.json",
        rights_status="public_official_terms_review_required",
        credential_env="DART_API_KEY",
        interval_seconds=900,
        timeout_seconds=10,
        max_attempts=2,
        page_size=100,
    )


def ecos_config() -> SourceConfig:
    return SourceConfig(
        source_id="ECOS",
        adapter="ecos",
        enabled=True,
        live_verified=True,
        endpoint="https://ecos.bok.or.kr/api",
        rights_status="official_terms_review_required",
        credential_env="ECOS_API_KEY",
        interval_seconds=86_400,
        timeout_seconds=10,
        max_attempts=2,
        page_size=1000,
        series=(
            SeriesConfig(
                provider_series_id="722Y001/0101000",
                entity_id="KR",
                metric_id="POLICY_RATE",
                unit=Unit.PERCENT,
                seasonal_adjustment="not_applicable",
                frequency="daily",
                provider_options={"start_period": "20250101"},
            ),
        ),
    )


def kosis_config() -> SourceConfig:
    return SourceConfig(
        source_id="KOSIS",
        adapter="kosis",
        enabled=True,
        live_verified=True,
        endpoint="https://kosis.kr/openapi",
        rights_status="official_terms_review_required",
        credential_env="KOSIS_API_KEY",
        interval_seconds=86_400,
        timeout_seconds=10,
        max_attempts=2,
        series=(
            SeriesConfig(
                provider_series_id="DT_1J22001",
                entity_id="KR",
                metric_id="CPI_INDEX_NSA",
                unit=Unit.INDEX_POINTS,
                seasonal_adjustment="NSA",
                frequency="monthly",
                provider_options={
                    "org_id": "101",
                    "item_id": "T",
                    "obj_l1": "T10",
                    "obj_l2": "0",
                    "start_period": "202001",
                },
            ),
        ),
    )


def bls_payload(data: list[dict[str, object]]) -> bytes:
    return json.dumps(
        {
            "status": "REQUEST_SUCCEEDED",
            "message": [],
            "Results": {"series": [{"seriesID": "CUSR0000SA0", "data": data}]},
        }
    ).encode()


def test_bls_fixture_collects_raw_facts_and_advances_cursor(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")

    def requester(_request):  # type: ignore[no-untyped-def]
        return HttpResponse(
            200,
            bls_payload(
                [
                    {"year": "2026", "period": "M08", "value": "334.131"},
                    {"year": "2026", "period": "M07", "value": "333.294"},
                ]
            ),
            {},
        )

    first = collect_bls(bls_config(), store=store, requester=requester, clock=lambda: NOW)
    second = collect_bls(bls_config(), store=store, requester=requester, clock=lambda: NOW)

    assert first.status is CollectionStatus.SUCCESS
    assert len(first.facts) == 2
    assert second.facts == ()
    assert store.get_watermark("BLS") == WatermarkAdvance("BLS", "2026-08-01", NOW)
    assert store.get_raw(first.source_records[0].raw_hash).startswith(b'{"status"')


def test_fixture_pipeline_baseline_then_correction_creates_one_job(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    value = ["334.131"]
    clock = [NOW]

    def requester(_request):  # type: ignore[no-untyped-def]
        return HttpResponse(
            200,
            bls_payload([{"year": "2026", "period": "M08", "value": value[0]}]),
            {},
        )

    baseline = collect_bls(bls_config(), store=store, requester=requester, clock=lambda: clock[0])
    assert (
        detect_collection_result(
            baseline,
            detected_at=clock[0],
            live_monitoring_started_at=NOW,
        )
        == []
    )

    value[0] = "334.200"
    clock[0] = NOW.replace(day=18)
    correction = collect_bls(bls_config(), store=store, requester=requester, clock=lambda: clock[0])
    signals = detect_collection_result(
        correction,
        detected_at=clock[0],
        live_monitoring_started_at=NOW,
    )

    assert len(signals) == 1
    assert signals[0].signal_type == "official_revision"
    assert queue_signal(store, signals[0], now=clock[0])
    assert store.queue_length() == 1


def test_ecos_typed_adapter_stores_daily_policy_rate_without_path_key(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    body = json.dumps(
        {
            "StatisticSearch": {
                "list_total_count": 2,
                "row": [
                    {
                        "STAT_CODE": "722Y001",
                        "ITEM_CODE1": "0101000",
                        "TIME": "20250916",
                        "DATA_VALUE": "2.50",
                    },
                    {
                        "STAT_CODE": "722Y001",
                        "ITEM_CODE1": "0101000",
                        "TIME": "20250917",
                        "DATA_VALUE": "2.50",
                    },
                ],
            }
        }
    ).encode()

    result = collect_ecos(
        ecos_config(),
        api_key="ecos-secret",
        store=store,
        requester=lambda _request: HttpResponse(200, body, {}),
        clock=lambda: NOW,
    )

    assert result.status is CollectionStatus.SUCCESS
    assert len(result.facts) == 2
    assert result.facts[0].metric_id == "POLICY_RATE"
    assert result.facts[0].period.instant is not None
    assert result.facts[0].period.instant.isoformat() == "2025-09-16"
    assert "ecos-secret" not in result.source_records[0].source_url.unicode_string()
    assert store.get_watermark("ECOS") == WatermarkAdvance("ECOS", "2025-09-17", NOW)


def test_kosis_typed_adapter_preserves_revision_date_and_redacts_key(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    request_urls: list[str] = []
    body = json.dumps(
        [
            {
                "ORG_ID": "101",
                "TBL_ID": "DT_1J22001",
                "ITM_ID": "T",
                "C1": "T10",
                "C2": "0",
                "PRD_SE": "M",
                "PRD_DE": "202401",
                "UNIT_NM": "2020=100",
                "DT": "113.17",
                "LST_CHN_DE": "2024-06-26",
            }
        ]
    ).encode()

    def requester(request):  # type: ignore[no-untyped-def]
        request_urls.append(request.url)
        return HttpResponse(200, body, {})

    result = collect_kosis(
        kosis_config(),
        api_key="kosis-secret",
        store=store,
        requester=requester,
        clock=lambda: NOW,
    )
    second = collect_kosis(
        kosis_config(),
        api_key="kosis-secret",
        store=store,
        requester=requester,
        clock=lambda: NOW,
    )

    assert result.status is CollectionStatus.SUCCESS
    assert len(result.facts) == 1
    fact = result.facts[0]
    assert fact.value is not None and str(fact.value) == "113.17"
    assert fact.vintage_id == "2024-06-26"
    assert fact.available_time_precision.value == "date"
    assert "kosis-secret" not in result.source_records[0].source_url.unicode_string()
    assert store.get_watermark("KOSIS") == WatermarkAdvance("KOSIS", "2024-01-01", NOW)
    assert second.facts == ()
    assert parse_qs(urlparse(request_urls[1]).query)["startPrdDe"] == ["202312"]


def test_enabled_source_missing_credential_returns_failure_instead_of_raising(
    tmp_path: Path,
) -> None:
    result = collect_source(
        ecos_config(),
        store=ResearchStore(tmp_path / "research.sqlite"),
        requester=lambda _request: HttpResponse(500, b"not called", {}),
        clock=lambda: NOW,
        credentials={},
    )

    assert result.status is CollectionStatus.FAILED
    assert result.error_code == "missing_credential"
    assert result.attempts == 0


def test_normal_empty_response_is_distinct_and_advances_cursor(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")

    result = collect_bls(
        bls_config(),
        store=store,
        requester=lambda _request: HttpResponse(200, bls_payload([]), {}),
        clock=lambda: NOW,
    )

    assert result.status is CollectionStatus.EMPTY
    assert store.get_watermark("BLS") == WatermarkAdvance("BLS", "2026-09-17", NOW)


@pytest.mark.parametrize("failure", ["timeout", "rate_limit"])
def test_timeout_and_429_are_bounded_without_fixture_fallback(tmp_path: Path, failure: str) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    attempts = 0

    def requester(_request):  # type: ignore[no-untyped-def]
        nonlocal attempts
        attempts += 1
        if failure == "timeout":
            raise TimeoutError
        return HttpResponse(429, b"rate limited", {"Retry-After": "1"})

    result = collect_source(
        bls_config(max_attempts=2),
        store=store,
        requester=requester,
        clock=lambda: NOW,
        sleeper=lambda _seconds: None,
    )

    assert result.status is CollectionStatus.FAILED
    assert result.error_code in {"timeout", "rate_limited"}
    assert result.attempts == 2
    assert attempts == 2
    assert store.get_watermark("BLS") is None


def test_storage_failure_leaves_existing_cursor_unchanged(
    tmp_path: Path, monkeypatch: MonkeyPatch
) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")
    old = WatermarkAdvance("BLS", "old", NOW)
    store.append_facts([], watermark=old)

    def fail_append(*_args, **_kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("synthetic storage failure")

    monkeypatch.setattr(store, "append_facts", fail_append)
    with pytest.raises(RuntimeError, match="synthetic storage failure"):
        collect_bls(
            bls_config(),
            store=store,
            requester=lambda _request: HttpResponse(
                200,
                bls_payload([{"year": "2026", "period": "M08", "value": "334.131"}]),
                {},
            ),
            clock=lambda: NOW,
        )
    assert store.get_watermark("BLS") == old


def test_dart_paginates_101_filings_keeps_correction_and_redacts_key(tmp_path: Path) -> None:
    store = ResearchStore(tmp_path / "research.sqlite")

    def requester(request):  # type: ignore[no-untyped-def]
        query = parse_qs(urlparse(request.url).query)
        page = int(query["page_no"][0])
        start = 0 if page == 1 else 100
        count = 100 if page == 1 else 1
        items = [
            {
                "rcept_no": f"20260917{start + index:06d}",
                "report_nm": "[정정]사업보고서" if start + index == 100 else "사업보고서",
                "rcept_dt": "20260917",
            }
            for index in range(count)
        ]
        body = json.dumps(
            {"status": "000", "page_no": page, "total_page": 2, "list": items}
        ).encode()
        return HttpResponse(200, body, {})

    result = collect_dart_filings(
        dart_config(),
        api_key="very-secret-key",
        store=store,
        requester=requester,
        clock=lambda: NOW,
        sleeper=lambda _seconds: None,
    )

    assert len(result.filings) == 101
    assert result.filings[-1].correction_of == "prior-filing-unspecified"
    assert len(result.source_records) == 2
    assert all(
        "very-secret-key" not in record.source_url.unicode_string()
        for record in result.source_records
    )
    assert store.get_watermark("OpenDART") == WatermarkAdvance("OpenDART", result.cursor, NOW)


def test_dart_zip_keeps_all_safe_attachments() -> None:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("report/main.xml", "main")
        archive.writestr("report/note.xml", "note")
        archive.writestr("../unsafe.xml", "unsafe")

    members = extract_zip_members(buffer.getvalue())

    assert [member.name for member in members] == ["report/main.xml", "report/note.xml"]
    assert all(len(member.sha256) == 64 for member in members)


def test_source_registry_enables_live_verified_observation_sources_and_has_no_news() -> None:
    configs = load_source_configs()

    assert {source_id for source_id, config in configs.items() if config.enabled} == {
        "BLS",
        "ECOS",
        "FRED",
        "KOSIS",
    }
    assert not {"GDELT", "Naver", "RSS", "Telegram"}.intersection(configs)
    assert configs["FRED"].live_verified
    assert configs["FRED"].disabled_reason is None
    assert configs["OpenDART"].live_verified
    assert configs["ECOS"].live_verified
    assert configs["KOSIS"].live_verified


def test_collection_error_never_formats_credential_value() -> None:
    error = CollectionError(
        "missing_credential", "Credential alias FRED_API_KEY is missing", attempts=0
    )

    assert "actual-secret" not in str(error)
