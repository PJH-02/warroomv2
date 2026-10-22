"""Session snapshot preparation for demo and live modes."""

from __future__ import annotations

import importlib
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast
from urllib.request import Request, urlopen

from warroom.collectors.kr.ecos import ECOS_SERIES_CATALOG, fetch_ecos_series
from warroom.collectors.kr.kosis import KOSIS_SERIES_CATALOG, fetch_kosis_series
from warroom.collectors.providers.market_proxy import fetch_market_proxy
from warroom.collectors.providers.options_positioning import fetch_options_positioning
from warroom.collectors.us.fred import FRED_SERIES_CATALOG, fetch_fred_series
from warroom.evidence.translate import Translator
from warroom.models.enums import (
    CountryScope,
    DataMode,
    EvidenceCategory,
    PacketBucket,
    SpilloverChannel,
)
from warroom.models.evidence import Evidence
from warroom.models.session import Packet, PacketCoverage, PacketSufficiency, Snapshot
from warroom.services.snapshot_builder import build_snapshot

collect_gdelt = importlib.import_module("warroom.collectors.global.gdelt").collect_gdelt

FetchJson = Callable[[str], object]
FetchJsonWithHeaders = Callable[[str, dict[str, str]], object]
PriceFetcher = Callable[[str], dict[str, object]]
Clock = Callable[[], datetime]
NEWS_CACHE_PATH = ".warroom/news/latest.json"


class SnapshotPreparationService:
    """Prepare backend-owned snapshots for demo or live session execution."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        fetch_json: FetchJson | None = None,
        fetch_json_with_headers: FetchJsonWithHeaders | None = None,
        price_fetcher: PriceFetcher | None = None,
        primary_translator: Translator | None = None,
        fallback_translator: Translator | None = None,
        include_news: bool = False,
    ) -> None:
        self.clock = clock or (lambda: datetime.now(UTC))
        self.fetch_json = fetch_json or _default_fetch_json
        self.fetch_json_with_headers = (
            fetch_json_with_headers or _default_fetch_json_with_headers
        )
        self.price_fetcher = price_fetcher or _default_price_fetcher
        self.primary_translator = primary_translator
        self.fallback_translator = fallback_translator
        self.include_news = include_news

    def prepare_snapshot(
        self,
        session_id: str,
        *,
        data_mode: DataMode,
    ) -> tuple[Snapshot, dict[str, Any]]:
        """Build one backend-owned snapshot plus provenance metadata."""

        if data_mode is DataMode.DEMO:
            snapshot = _build_demo_snapshot(session_id)
            return snapshot, {
                "data_mode": data_mode.value,
                "collector_sources_used": ["demo_fixture"],
                "fallback_reason": "operator_selected_demo",
            }

        evidence_items, source_health = self._collect_live_evidence()
        country_news_coverage = _build_country_news_coverage(evidence_items)
        snapshot = build_snapshot(
            session_id,
            evidence_items,
            built_at=self.clock(),
            primary_translator=self.primary_translator,
            fallback_translator=self.fallback_translator,
            fail_on_insufficient=False,
        )
        degraded_buckets = [
            bucket.value
            for bucket, result in snapshot.packet_sufficiency.items()
            if not result.is_sufficient
        ]
        fallback_reason = None
        if degraded_buckets:
            details = "; ".join(
                f"{bucket.value}: {', '.join(result.missing_requirements)}"
                for bucket, result in snapshot.packet_sufficiency.items()
                if not result.is_sufficient
            )
            fallback_reason = f"partial_live_coverage: {details}"
        preparation_metadata = {
            "data_mode": data_mode.value,
            "collector_sources_used": sorted({item.source_family for item in evidence_items}),
            "fallback_reason": fallback_reason,
            "source_health": source_health,
            "country_news_coverage": country_news_coverage,
        }
        snapshot = snapshot.model_copy(
            update={
                "metadata": {
                    **snapshot.metadata,
                    **preparation_metadata,
                }
            }
        )
        return snapshot, preparation_metadata

    def _collect_live_evidence(self) -> tuple[list[Evidence], list[dict[str, Any]]]:
        fred_api_key = _optional_env("FRED_API_KEY")
        ecos_api_key = _optional_env("ECOS_API_KEY")
        kosis_api_key = _optional_env("KOSIS_API_KEY")
        naver_client_id = _optional_env("NAVER_CLIENT_ID")
        naver_client_secret = _optional_env("NAVER_CLIENT_SECRET")
        telegram_bot_token = _optional_env("TELEGRAM_BOT_TOKEN")
        telegram_chat_ids = _env_csv("TELEGRAM_CHAT_IDS")
        telegram_allowed_updates = _env_csv("TELEGRAM_ALLOWED_UPDATES")
        telegram_offset_file = _optional_env("TELEGRAM_OFFSET_FILE")

        evidence_items: list[Evidence] = []
        errors: list[str] = []
        source_health: dict[str, dict[str, Any]] = {}

        def record_result(
            source_id: str,
            *,
            component_type: str,
            status: str | None = None,
            reason_code: str | None = None,
            retryable: bool = False,
            evidence_delta: int = 0,
            missing_api_key: bool = False,
        ) -> None:
            current = source_health.setdefault(
                source_id,
                {
                    "component_type": component_type,
                    "component_id": source_id,
                    "status": "healthy",
                    "reason_code": None,
                    "retryable": False,
                    "checked_at": self.clock().isoformat(),
                    "success_count": 0,
                    "failure_count": 0,
                    "evidence_count": 0,
                },
            )
            current["checked_at"] = self.clock().isoformat()
            current["evidence_count"] = int(current["evidence_count"]) + evidence_delta
            if missing_api_key:
                current["status"] = "disabled"
                current["reason_code"] = "missing_api_key"
                current["retryable"] = False
                return
            if status == "failure":
                current["failure_count"] = int(current["failure_count"]) + 1
                if current["success_count"]:
                    current["status"] = "degraded"
                else:
                    current["status"] = "failed"
                current["reason_code"] = reason_code
                current["retryable"] = retryable
            elif status == "success":
                current["success_count"] = int(current["success_count"]) + 1
                if current["status"] not in {"degraded", "provisional"}:
                    current["status"] = "healthy"
                    current["reason_code"] = None
                    current["retryable"] = False


        # --- U.S. FRED macro series ---
        if not fred_api_key:
            record_result("fred", component_type="macro_source", missing_api_key=True)
        if fred_api_key:
            for key in FRED_SERIES_CATALOG:
                try:
                    item = fetch_fred_series(
                        key,
                        api_key=fred_api_key,
                        fetch_json=self.fetch_json,
                    )
                    evidence_items.append(item)
                    record_result(
                        "fred",
                        component_type="macro_source",
                        status="success",
                        evidence_delta=1,
                    )
                except Exception as exc:  # noqa: BLE001 - aggregate for operator visibility
                    errors.append(f"fred:{key}: {exc}")
                    record_result(
                        "fred",
                        component_type="macro_source",
                        status="failure",
                        reason_code="collector_error",
                        retryable=True,
                    )

        # --- Korea ECOS macro series ---
        if not ecos_api_key:
            record_result("ecos", component_type="macro_source", missing_api_key=True)
        if ecos_api_key:
            for key in ECOS_SERIES_CATALOG:
                try:
                    item = fetch_ecos_series(
                        key,
                        api_key=ecos_api_key,
                        fetch_json=self.fetch_json,
                    )
                    evidence_items.append(item)
                    record_result(
                        "ecos",
                        component_type="macro_source",
                        status="success",
                        evidence_delta=1,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"ecos:{key}: {exc}")
                    record_result(
                        "ecos",
                        component_type="macro_source",
                        status="failure",
                        reason_code="collector_error",
                        retryable=True,
                    )

        # --- Korea KOSIS macro series ---
        if not kosis_api_key:
            record_result("kosis", component_type="macro_source", missing_api_key=True)
        if kosis_api_key:
            for key in KOSIS_SERIES_CATALOG:
                try:
                    item = fetch_kosis_series(
                        key,
                        api_key=kosis_api_key,
                        fetch_json=self.fetch_json,
                    )
                    evidence_items.append(item)
                    record_result(
                        "kosis",
                        component_type="macro_source",
                        status="success",
                        evidence_delta=1,
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"kosis:{key}: {exc}")
                    record_result(
                        "kosis",
                        component_type="macro_source",
                        status="failure",
                        reason_code="collector_error",
                        retryable=True,
                    )

        # --- EU ECB macro series (free, no key) ---
        try:
            collect_ecb = importlib.import_module("warroom.collectors.eu.ecb").collect_ecb
            items = collect_ecb(fetch_json=self.fetch_json)
            evidence_items.extend(items)
            record_result(
                "ecb",
                component_type="macro_source",
                status="success",
                evidence_delta=len(items),
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"ecb: {exc}")
            record_result(
                "ecb",
                component_type="macro_source",
                status="failure",
                reason_code="collector_error",
                retryable=True,
            )

        # --- JP/CN World Bank indicators (free, no key) ---
        try:
            collect_worldbank = importlib.import_module(
                "warroom.collectors.global.worldbank"
            ).collect_worldbank
            items = collect_worldbank(fetch_json=self.fetch_json)
            evidence_items.extend(items)
            if items:
                record_result(
                    "worldbank",
                    component_type="macro_source",
                    status="success",
                    evidence_delta=len(items),
                )
            else:
                record_result(
                    "worldbank",
                    component_type="macro_source",
                    status="failure",
                    reason_code="no_data",
                    retryable=False,
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"worldbank: {exc}")
            record_result(
                "worldbank",
                component_type="macro_source",
                status="failure",
                reason_code="collector_error",
                retryable=True,
            )

        # --- Global official macro sources (free, no key) ---
        for source_id, function_name in (
            ("imf", "collect_imf_datamapper"),
            ("oecd", "collect_oecd_sdmx"),
            ("bis", "collect_bis_sdmx"),
        ):
            try:
                collector = getattr(
                    importlib.import_module("warroom.collectors.global.official_macro"),
                    function_name,
                )
                items = collector(fetch_json=self.fetch_json, clock=self.clock)
                evidence_items.extend(items)
                if items:
                    record_result(
                        source_id,
                        component_type="macro_source",
                        status="success",
                        evidence_delta=len(items),
                    )
                else:
                    record_result(
                        source_id,
                        component_type="macro_source",
                        status="failure",
                        reason_code="no_data",
                        retryable=False,
                    )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"{source_id}: {exc}")
                record_result(
                    source_id,
                    component_type="macro_source",
                    status="failure",
                    reason_code="collector_error",
                    retryable=True,
                )

        # --- Market proxy ETFs (expanded coverage) ---
        for symbol in (
            "SPY",
            "QQQ",
            "TLT",
            "EWY",
            "GLD",
            "USO",
            "EWJ",
            "FXI",
            "VGK",
            "EEM",
            "^GSPC",
            "^IXIC",
            "^VIX",
            "^KS11",
            "^KQ11",
            "^NSEI",
            "^N225",
            "000001.SS",
            "KRW=X",
            "JPY=X",
            "CNY=X",
            "DX-Y.NYB",
        ):
            try:
                item = fetch_market_proxy(
                    symbol,
                    price_fetcher=self.price_fetcher,
                )
                evidence_items.append(item)
                record_result(
                    "yfinance",
                    component_type="macro_source",
                    status="success",
                    evidence_delta=1,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"market:{symbol}: {exc}")
                record_result(
                    "yfinance",
                    component_type="macro_source",
                    status="failure",
                    reason_code="collector_error",
                    retryable=True,
                )

        # --- Options positioning (put/call open interest) ---
        for symbol in ("SPY", "QQQ", "EWY"):
            try:
                item = fetch_options_positioning(
                    symbol,
                    fetch_json=self.fetch_json,
                    clock=self.clock,
                )
                evidence_items.append(item)
                record_result(
                    "cboe_options",
                    component_type="macro_source",
                    status="success",
                    evidence_delta=1,
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"options:{symbol}: {exc}")
                record_result(
                    "cboe_options",
                    component_type="macro_source",
                    status="failure",
                    reason_code="collector_error",
                    retryable=True,
                )

        if not self.include_news:
            if not evidence_items:
                raise ValueError("Live collection produced no evidence. " + "; ".join(errors[:5]))
            return (
                [_apply_live_annotations(item) for item in evidence_items],
                list(source_health.values()),
            )

        # --- Optional future news path: GDELT, Naver, RSS, and Telegram ---
        gdelt_queries = [
            "Federal Reserve inflation rates",
            "Bank of Korea won exports semiconductors",
            "ECB European Central Bank interest rates",
            "China trade tariffs sanctions",
            "Japan Bank of Japan monetary policy",
            "geopolitical risk conflict sanctions",
            "Iran Strait of Hormuz oil prices tanker shipping risk",
            "Israel Iran conflict oil market geopolitical risk",
            "Pakistan India conflict market risk",
            "Brent WTI crude oil supply risk",
            "S&P 500 Nasdaq VIX market selloff reason",
            "KOSPI KOSDAQ market move reason",
            "NIFTY India stock market move reason",
            "put call open interest VIX options market positioning",
            "FOMC rate decision forecast CPI payrolls economic calendar",
            "Bank of Korea rate decision inflation forecast",
        ]
        needs_naver_news = False
        try:
            items = collect_gdelt(
                gdelt_queries,
                fetch_json=self.fetch_json,
            )
            evidence_items.extend(items)
            gdelt_backend = next(
                (
                    str(item.metadata.get("gdelt_backend"))
                    for item in items
                    if isinstance(item.metadata.get("gdelt_backend"), str)
                ),
                "doc_api",
            )
            if items:
                record_result(
                    f"gdelt_{gdelt_backend}",
                    component_type="news_source",
                    status="success",
                    evidence_delta=len(items),
                )
            else:
                needs_naver_news = True
                record_result(
                    f"gdelt_{gdelt_backend}",
                    component_type="news_source",
                    status="failure",
                    reason_code="no_data",
                    retryable=False,
                )
        except Exception as exc:  # noqa: BLE001
            needs_naver_news = True
            errors.append(f"gdelt: {exc}")
            record_result(
                "gdelt_bigquery",
                component_type="news_source",
                status="failure",
                reason_code="collector_error",
                retryable=True,
            )

        if needs_naver_news:
            if not naver_client_id or not naver_client_secret:
                record_result(
                    "naver_news",
                    component_type="news_source",
                    missing_api_key=True,
                )
            else:
                try:
                    collect_naver_news = importlib.import_module(
                        "warroom.collectors.global.naver_news"
                    ).collect_naver_news
                    items = collect_naver_news(
                        gdelt_queries,
                        fetch_json_with_headers=self.fetch_json_with_headers,
                        client_id=naver_client_id,
                        client_secret=naver_client_secret,
                        clock=self.clock,
                    )
                    evidence_items.extend(items)
                    if items:
                        record_result(
                            "naver_news",
                            component_type="news_source",
                            status="success",
                            evidence_delta=len(items),
                        )
                    else:
                        record_result(
                            "naver_news",
                            component_type="news_source",
                            status="failure",
                            reason_code="no_data",
                            retryable=False,
                        )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"naver_news: {exc}")
                    record_result(
                        "naver_news",
                        component_type="news_source",
                        status="failure",
                        reason_code="collector_error",
                        retryable=True,
                    )

        # --- RSS news headlines (free, no key) ---
        try:
            collect_rss_news = importlib.import_module(
                "warroom.collectors.global.rss_news"
            ).collect_rss_news
            items = collect_rss_news(fetch_text=_default_fetch_text)
            evidence_items.extend(items)
            if items:
                record_result(
                    "rss",
                    component_type="news_source",
                    status="success",
                    evidence_delta=len(items),
                )
            else:
                record_result(
                    "rss",
                    component_type="news_source",
                    status="failure",
                    reason_code="no_data",
                    retryable=False,
                )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"rss: {exc}")
            record_result(
                "rss",
                component_type="news_source",
                status="failure",
                reason_code="collector_error",
                retryable=True,
            )

        # --- Telegram Bot API updates (operator-provided accessible chats only) ---
        if not telegram_bot_token:
            record_result("telegram", component_type="news_source", missing_api_key=True)
        else:
            try:
                collect_telegram_updates = importlib.import_module(
                    "warroom.collectors.global.telegram_bot"
                ).collect_telegram_updates
                items = collect_telegram_updates(
                    token=telegram_bot_token,
                    chat_ids=telegram_chat_ids,
                    fetch_json=self.fetch_json,
                    clock=self.clock,
                    allowed_updates=telegram_allowed_updates or None,
                    offset_file=telegram_offset_file,
                )
                evidence_items.extend(items)
                if items:
                    record_result(
                        "telegram",
                        component_type="news_source",
                        status="success",
                        evidence_delta=len(items),
                    )
                else:
                    record_result(
                        "telegram",
                        component_type="news_source",
                        status="failure",
                        reason_code="no_data",
                        retryable=False,
                    )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"telegram: {exc}")
                record_result(
                    "telegram",
                    component_type="news_source",
                    status="failure",
                    reason_code="collector_error",
                    retryable=True,
                )

        if not evidence_items:
            raise ValueError(
                "Live collection produced no evidence. "
                + "; ".join(errors[:5])
            )
        return (
            [_apply_live_annotations(item) for item in evidence_items],
            list(source_health.values()),
        )


def _build_demo_snapshot(session_id: str) -> Snapshot:
    built_at = datetime(2026, 4, 10, tzinfo=UTC)
    evidence_items = [
        _demo_evidence(
            "us-rates", PacketBucket.US, CountryScope.US, "U.S. rates evidence", 0.91, []
        ),
        _demo_evidence(
            "us-dollar",
            PacketBucket.US,
            CountryScope.US,
            "U.S. dollar evidence",
            0.89,
            [SpilloverChannel.USD],
        ),
        _demo_evidence(
            "kr-exports",
            PacketBucket.KR,
            CountryScope.KR,
            "Korea exports evidence",
            0.87,
            [SpilloverChannel.EXPORTS],
        ),
        _demo_evidence(
            "kr-fx",
            PacketBucket.KR,
            CountryScope.KR,
            "Korea FX evidence",
            0.86,
            [SpilloverChannel.USD],
        ),
        _demo_evidence(
            "spillover-rates",
            PacketBucket.GLOBAL_SPILLOVER,
            CountryScope.GLOBAL,
            "Rates spillover evidence",
            0.88,
            [SpilloverChannel.RATES],
        ),
        _demo_evidence(
            "spillover-usd",
            PacketBucket.GLOBAL_SPILLOVER,
            CountryScope.GLOBAL,
            "USD spillover evidence",
            0.85,
            [SpilloverChannel.USD, SpilloverChannel.RISK_SENTIMENT],
        ),
    ]
    snapshot_id = f"{session_id}:snapshot"
    return Snapshot(
        snapshot_id=snapshot_id,
        session_id=session_id,
        built_at=built_at,
        evidence_items=evidence_items,
        packets=[
            Packet(
                packet_id=f"{snapshot_id}:{bucket.value}",
                session_id=session_id,
                snapshot_id=snapshot_id,
                bucket=bucket,
                evidence_ids=[
                    item.evidence_id for item in evidence_items if bucket in item.packet_targets
                ],
                generated_at=built_at,
            )
            for bucket in (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER)
        ],
        packet_sufficiency={
            bucket: PacketSufficiency(
                bucket=bucket,
                is_sufficient=True,
                missing_requirements=[],
                coverage=PacketCoverage(
                    official_or_release_items=2,
                    market_proxy_items=0,
                    total_items=2,
                    spillover_channels=["rates", "usd"],
                    required_series_present=[],
                ),
            )
            for bucket in (PacketBucket.US, PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER)
        },
        translation_failure_ids=[],
        metadata={
            "trigger": "manual_demo_snapshot",
            "note": "Deterministic backend fixture used by the demo session path.",
        },
    )


def _demo_evidence(
    evidence_id: str,
    bucket: PacketBucket,
    country_scope: CountryScope,
    title: str,
    importance_score: float,
    spillover_channels: list[SpilloverChannel],
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=evidence_id,
        provider="backend-demo-fixture",
        source_family="fixture",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=country_scope,
        title=title,
        summary=f"{title} summary",
        observed_at=datetime(2026, 4, 10, tzinfo=UTC),
        source_url=f"https://example.com/{evidence_id}",
        packet_targets=[bucket],
        spillover_channels=spillover_channels,
        source_quality_score=0.8,
        importance_score=importance_score,
        metadata={"scope": country_scope.value},
    )


def _required_env(name: str) -> str:
    value = os.getenv(name)
    if not value:
        raise ValueError(f"{name} is required for live snapshot preparation")
    return value


def _optional_env(name: str) -> str | None:
    """Return env var value or None if not set."""
    return os.getenv(name) or None


def _env_csv(name: str) -> list[str]:
    raw = os.getenv(name)
    if not raw:
        return []
    return [item.strip() for item in raw.split(",") if item.strip()]


def _apply_live_annotations(evidence: Evidence) -> Evidence:
    semantic_key = evidence.semantic_key
    spillover_channels = list(evidence.spillover_channels)

    # --- Macro series enrichment (by semantic_key) ---
    if semantic_key in {
        "us.policy_rate_effective",
        "us.ust_2y_yield",
        "us.ust_10y_yield",
        "us.ust_10y_2y_spread",
        "us.ust_10y_3m_spread",
        "us.ust_30y_yield",
    }:
        spillover_channels.append(SpilloverChannel.RATES)
    if semantic_key in {
        "us.broad_dollar_index",
        "kr.usdkrw_spot",
        "krw=x",
        "jpy=x",
        "cny=x",
        "dx-y.nyb",
    }:
        spillover_channels.append(SpilloverChannel.USD)
    if semantic_key in {"^vix", "spy", "qqq", "^gspc", "^ixic", "ewy", "^ks11", "^kq11"}:
        spillover_channels.append(SpilloverChannel.RISK_SENTIMENT)
    if semantic_key in {"gld", "uso"}:
        spillover_channels.append(SpilloverChannel.COMMODITIES)
    if semantic_key in {"kr.exports_total", "kr.trade_balance"}:
        spillover_channels.append(SpilloverChannel.EXPORTS)
    if semantic_key == "kr.exports_semiconductors":
        spillover_channels.extend([SpilloverChannel.EXPORTS, SpilloverChannel.SEMICONDUCTORS])
    if semantic_key in {"us.vix", "us.real_10y_yield"}:
        spillover_channels.append(SpilloverChannel.RISK_SENTIMENT)

    # --- News enrichment (by title keywords) ---
    updates: dict[str, Any] = {}
    if evidence.category in {EvidenceCategory.NEWS, EvidenceCategory.X_POST}:
        title_lower = evidence.title.lower()
        spillover_channels.extend(_infer_channels_from_title(title_lower))
        inferred_country = _infer_country_from_news(evidence)
        if inferred_country is not None and inferred_country is not evidence.country_scope:
            updates["country_scope"] = inferred_country
            updates["packet_targets"] = _packet_targets_for_country(inferred_country)
            updates["metadata"] = {
                **evidence.metadata,
                "country_attribution": inferred_country.value,
                "country_attribution_method": "title_query_feed_heuristic",
            }

    unique_channels = list(dict.fromkeys(spillover_channels))
    if unique_channels != list(evidence.spillover_channels):
        updates["spillover_channels"] = unique_channels
    if not updates:
        return evidence
    return evidence.model_copy(update=updates)


# Keyword → channel mapping for news title analysis.
_NEWS_CHANNEL_KEYWORDS: list[tuple[list[str], SpilloverChannel]] = [
    (["rate", "fed", "interest", "yield", "treasury", "bond", "boj", "ecb", "pboc",
      "monetary policy", "central bank", "basis point"], SpilloverChannel.RATES),
    (["dollar", "currency", "forex", "fx", "won", "yen", "yuan", "euro",
      "exchange rate", "usd"], SpilloverChannel.USD),
    (["export", "import", "trade", "tariff", "customs", "surplus", "deficit",
      "trade war", "trade deal", "wto"], SpilloverChannel.TRADE),
    (["semiconductor", "chip", "memory", "samsung", "tsmc", "hynix", "nvidia",
      "wafer", "foundry", "ai chip"], SpilloverChannel.SEMICONDUCTORS),
    (["oil", "commodity", "crude", "gold", "metal", "wheat", "lng", "natural gas",
      "copper", "iron ore", "opec"], SpilloverChannel.COMMODITIES),
    (["risk", "volatility", "vix", "recession", "crash", "crisis", "panic",
      "fear", "uncertainty", "contagion", "selloff", "downturn"], SpilloverChannel.RISK_SENTIMENT),
    (["liquidity", "quantitative", "balance sheet", "repo", "funding",
      "credit", "lending", "money supply", "m2"], SpilloverChannel.LIQUIDITY),
    (["sanction", "geopolit", "conflict", "war", "military", "tension",
      "nuclear", "missile", "diplomacy", "alliance"], SpilloverChannel.GEOPOLITICS),
    (["export", "trade balance", "current account", "shipping",
      "supply chain", "logistics"], SpilloverChannel.EXPORTS),
]


def _infer_channels_from_title(title_lower: str) -> list[SpilloverChannel]:
    """Scan a lowered news title for keywords and return matching spillover channels."""
    channels: list[SpilloverChannel] = []
    for keywords, channel in _NEWS_CHANNEL_KEYWORDS:
        if any(kw in title_lower for kw in keywords):
            channels.append(channel)
    return channels


def _default_fetch_json(url: str) -> object:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; warroom-live-collector)",
            "Accept": "application/json",
        },
    )
    with urlopen(request, timeout=30) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
    return payload


def _default_fetch_json_with_headers(url: str, headers: dict[str, str]) -> object:
    request = Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; warroom-live-collector)",
            "Accept": "application/json",
            **headers,
        },
    )
    with urlopen(request, timeout=30) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
    return payload


def _default_price_fetcher(symbol: str) -> dict[str, object]:
    request = Request(
        f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=5d",
        headers={"User-Agent": "warroom-market-proxy"},
    )
    with urlopen(request, timeout=30) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
    chart = cast(dict[str, object], payload["chart"])
    result = cast(list[dict[str, object]], chart["result"])[0]
    meta = cast(dict[str, object], result["meta"])
    close = cast(float, meta["regularMarketPrice"])
    previous_close = cast(float | None, meta.get("chartPreviousClose"))
    change_pct = None
    if previous_close:
        change_pct = round((close - previous_close) / previous_close * 100, 2)
    timestamp = cast(list[int], result["timestamp"])[-1]
    return {
        "close": close,
        "previous_close": previous_close,
        "change_pct": change_pct,
        "observed_at": datetime.fromtimestamp(timestamp, tz=UTC).isoformat(),
        "source_url": f"https://finance.yahoo.com/quote/{symbol}",
    }


def _default_fetch_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": "warroom-rss-collector"})
    with urlopen(request, timeout=30) as response:  # noqa: S310
        return cast(str, response.read().decode("utf-8"))


_COUNTRY_NEWS_ALIASES: dict[CountryScope, list[str]] = {
    CountryScope.US: [
        "united states",
        "u.s.",
        "us ",
        "america",
        "federal reserve",
        "fed ",
        "treasury",
        "wall street",
        "nasdaq",
        "s&p",
    ],
    CountryScope.KR: [
        "south korea",
        "korea",
        "korean",
        "seoul",
        "bank of korea",
        "bok",
        "won",
        "samsung",
        "hynix",
        "kospi",
        "yonhap",
    ],
    CountryScope.EU: [
        "eurozone",
        "european",
        "europe",
        "ecb",
        "euro ",
        "brussels",
        "germany",
        "france",
    ],
    CountryScope.JP: [
        "japan",
        "japanese",
        "tokyo",
        "bank of japan",
        "boj",
        "yen",
        "nikkei",
    ],
    CountryScope.CN: [
        "china",
        "chinese",
        "beijing",
        "pboc",
        "yuan",
        "renminbi",
        "tariff",
        "shanghai",
    ],
}

_COUNTRY_PACKET = {
    CountryScope.US: PacketBucket.US,
    CountryScope.KR: PacketBucket.KR,
    CountryScope.EU: PacketBucket.EU,
    CountryScope.JP: PacketBucket.JP,
    CountryScope.CN: PacketBucket.CN,
}


def _infer_country_from_news(evidence: Evidence) -> CountryScope | None:
    haystack = " ".join(
        str(part).lower()
        for part in (
            evidence.title,
            evidence.summary,
            evidence.provider,
            evidence.source_family,
            evidence.metadata.get("query_family", ""),
            evidence.metadata.get("feed", ""),
        )
    )
    scores: dict[CountryScope, int] = {}
    for scope, aliases in _COUNTRY_NEWS_ALIASES.items():
        scores[scope] = sum(1 for alias in aliases if alias in haystack)
    best_scope, best_score = max(scores.items(), key=lambda item: item[1])
    if best_score <= 0:
        return evidence.country_scope if evidence.country_scope is not CountryScope.GLOBAL else None
    return best_scope


def _packet_targets_for_country(country: CountryScope) -> list[PacketBucket]:
    target = _COUNTRY_PACKET.get(country)
    if target is None:
        return [PacketBucket.GLOBAL_SPILLOVER]
    return [target, PacketBucket.GLOBAL_SPILLOVER]


def _build_country_news_coverage(evidence_items: list[Evidence]) -> dict[str, dict[str, Any]]:
    coverage: dict[str, dict[str, Any]] = {}
    for scope in (
        CountryScope.US,
        CountryScope.KR,
        CountryScope.EU,
        CountryScope.JP,
        CountryScope.CN,
    ):
        refs = [
            item.evidence_id
            for item in evidence_items
            if item.country_scope is scope
            and item.category in {EvidenceCategory.NEWS, EvidenceCategory.X_POST}
        ]
        mandatory = scope in {CountryScope.US, CountryScope.KR}
        visible = mandatory or bool(refs)
        coverage[scope.value] = {
            "country_code": scope.value,
            "news_count": len(refs),
            "evidence_refs": refs[:5],
            "visibility": "visible" if visible else "hidden",
            "degraded": mandatory and not refs,
            "reason": None if refs else "missing_country_relevant_news",
        }
    return coverage
