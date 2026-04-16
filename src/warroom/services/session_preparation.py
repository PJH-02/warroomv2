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
from warroom.collectors.us.fred import FRED_SERIES_CATALOG, fetch_fred_series
from warroom.evidence.packet_builder import evaluate_packet_sufficiency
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

FetchJson = Callable[[str], dict[str, object]]
PriceFetcher = Callable[[str], dict[str, object]]
Clock = Callable[[], datetime]


class SnapshotPreparationService:
    """Prepare backend-owned snapshots for demo or live session execution."""

    def __init__(
        self,
        *,
        clock: Clock | None = None,
        fetch_json: FetchJson | None = None,
        price_fetcher: PriceFetcher | None = None,
        primary_translator: Translator | None = None,
        fallback_translator: Translator | None = None,
    ) -> None:
        self.clock = clock or (lambda: datetime.now(UTC))
        self.fetch_json = fetch_json or _default_fetch_json
        self.price_fetcher = price_fetcher or _default_price_fetcher
        self.primary_translator = primary_translator
        self.fallback_translator = fallback_translator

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

        evidence_items = self._collect_live_evidence()
        try:
            snapshot = build_snapshot(
                session_id,
                evidence_items,
                built_at=self.clock(),
                primary_translator=self.primary_translator,
                fallback_translator=self.fallback_translator,
            )
        except ValueError as exc:
            if "Packet sufficiency failed" not in str(exc):
                raise
            sufficiency = evaluate_packet_sufficiency(evidence_items)
            details = "; ".join(
                f"{bucket.value}: {', '.join(result.missing_requirements)}"
                for bucket, result in sufficiency.items()
                if not result.is_sufficient
            )
            fallback_snapshot = _build_demo_snapshot(session_id)
            return fallback_snapshot, {
                "data_mode": DataMode.DEMO.value,
                "collector_sources_used": sorted({item.source_family for item in evidence_items}),
                "fallback_reason": f"Packet sufficiency failed. Details: {details}",
            }
        return snapshot, {
            "data_mode": data_mode.value,
            "collector_sources_used": sorted({item.source_family for item in evidence_items}),
            "fallback_reason": None,
        }

    def _collect_live_evidence(self) -> list[Evidence]:
        fred_api_key = _optional_env("FRED_API_KEY")
        ecos_api_key = _optional_env("ECOS_API_KEY")
        kosis_api_key = _optional_env("KOSIS_API_KEY")

        evidence_items: list[Evidence] = []
        errors: list[str] = []

        # --- U.S. FRED macro series ---
        if fred_api_key:
            for key in FRED_SERIES_CATALOG:
                try:
                    evidence_items.append(
                        fetch_fred_series(
                            key,
                            api_key=fred_api_key,
                            fetch_json=self.fetch_json,
                        )
                    )
                except Exception as exc:  # noqa: BLE001 - aggregate for operator visibility
                    errors.append(f"fred:{key}: {exc}")

        # --- Korea ECOS macro series ---
        if ecos_api_key:
            for key in ECOS_SERIES_CATALOG:
                try:
                    evidence_items.append(
                        fetch_ecos_series(
                            key,
                            api_key=ecos_api_key,
                            fetch_json=self.fetch_json,
                        )
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"ecos:{key}: {exc}")

        # --- Korea KOSIS macro series ---
        if kosis_api_key:
            for key in KOSIS_SERIES_CATALOG:
                try:
                    evidence_items.append(
                        fetch_kosis_series(
                            key,
                            api_key=kosis_api_key,
                            fetch_json=self.fetch_json,
                        )
                    )
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"kosis:{key}: {exc}")

        # --- EU ECB macro series (free, no key) ---
        try:
            from warroom.collectors.eu.ecb import collect_ecb
            evidence_items.extend(collect_ecb(fetch_json=self.fetch_json))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"ecb: {exc}")

        # --- JP/CN World Bank indicators (free, no key) ---
        try:
            from warroom.collectors.global.worldbank import collect_worldbank
            evidence_items.extend(collect_worldbank(fetch_json=self.fetch_json))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"worldbank: {exc}")

        # --- Market proxy ETFs (expanded coverage) ---
        for symbol in ("SPY", "QQQ", "TLT", "EWY", "GLD", "USO", "EWJ", "FXI", "VGK", "EEM"):
            try:
                evidence_items.append(
                    fetch_market_proxy(
                        symbol,
                        price_fetcher=self.price_fetcher,
                    )
                )
            except Exception as exc:  # noqa: BLE001
                errors.append(f"market:{symbol}: {exc}")

        # --- GDELT news (expanded geopolitics/trade queries) ---
        try:
            evidence_items.extend(
                collect_gdelt(
                    [
                        "Federal Reserve inflation rates",
                        "Bank of Korea won exports semiconductors",
                        "ECB European Central Bank interest rates",
                        "China trade tariffs sanctions",
                        "Japan Bank of Japan monetary policy",
                        "geopolitical risk conflict sanctions",
                    ],
                    fetch_json=self.fetch_json,
                )
            )
        except Exception as exc:  # noqa: BLE001
            errors.append(f"gdelt: {exc}")

        # --- RSS news headlines (free, no key) ---
        try:
            from warroom.collectors.global.rss_news import collect_rss_news
            evidence_items.extend(collect_rss_news(fetch_text=_default_fetch_text))
        except Exception as exc:  # noqa: BLE001
            errors.append(f"rss: {exc}")

        if not evidence_items:
            raise ValueError(
                "Live collection produced no evidence. "
                + "; ".join(errors[:5])
            )
        return [_apply_live_annotations(item) for item in evidence_items]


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


def _apply_live_annotations(evidence: Evidence) -> Evidence:
    semantic_key = evidence.semantic_key
    spillover_channels = list(evidence.spillover_channels)
    if semantic_key in {"us.policy_rate_effective", "us.ust_2y_yield", "us.ust_10y_yield"}:
        spillover_channels.append(SpilloverChannel.RATES)
    if semantic_key in {"us.broad_dollar_index", "kr.usdkrw_spot"}:
        spillover_channels.append(SpilloverChannel.USD)
    if semantic_key in {"kr.exports_total", "kr.trade_balance"}:
        spillover_channels.append(SpilloverChannel.EXPORTS)
    if semantic_key == "kr.exports_semiconductors":
        spillover_channels.extend([SpilloverChannel.EXPORTS, SpilloverChannel.SEMICONDUCTORS])
    if semantic_key in {"us.vix", "us.real_10y_yield"}:
        spillover_channels.append(SpilloverChannel.RISK_SENTIMENT)
    unique_channels = list(dict.fromkeys(spillover_channels))
    if unique_channels == list(evidence.spillover_channels):
        return evidence
    return evidence.model_copy(update={"spillover_channels": unique_channels})


def _default_fetch_json(url: str) -> dict[str, object]:
    request = Request(url, headers={"User-Agent": "warroom-live-collector"})
    with urlopen(request, timeout=30) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("collector response was not a JSON object")
    return cast(dict[str, object], payload)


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
    timestamp = cast(list[int], result["timestamp"])[-1]
    return {
        "close": close,
        "observed_at": datetime.fromtimestamp(timestamp, tz=UTC).isoformat(),
        "source_url": f"https://finance.yahoo.com/quote/{symbol}",
    }


def _default_fetch_text(url: str) -> str:
    request = Request(url, headers={"User-Agent": "warroom-rss-collector"})
    with urlopen(request, timeout=30) as response:  # noqa: S310
        return response.read().decode("utf-8")

