"""Minimal market-proxy collector with configured source and CSV fallback."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, cast

import yaml

from warroom.config.spec_paths import resolve_spec_file
from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence

PriceFetcher = Callable[[str], dict[str, object]]
CsvFetcher = Callable[[str], dict[str, object]]

_SPEC_PATH = resolve_spec_file("series_catalog.yaml")


def _load_market_proxy_defaults() -> dict[str, object]:
    raw = yaml.safe_load(_SPEC_PATH.read_text())
    return dict(raw["market_proxy_defaults"])


MARKET_PROXY_DEFAULTS = _load_market_proxy_defaults()
ALLOWED_SYMBOLS = set(cast(list[str], MARKET_PROXY_DEFAULTS["allowed_symbols"]))
FORBIDDEN_SYMBOLS = set(cast(list[str], MARKET_PROXY_DEFAULTS["forbidden_symbols"]))

SYMBOL_COUNTRY_SCOPE: dict[str, CountryScope] = {
    "SPY": CountryScope.US,
    "QQQ": CountryScope.US,
    "TLT": CountryScope.US,
    "EWY": CountryScope.KR,
    "EWJ": CountryScope.JP,
    "FXI": CountryScope.CN,
    "VGK": CountryScope.EU,
    "EEM": CountryScope.GLOBAL,
    "GLD": CountryScope.GLOBAL,
    "USO": CountryScope.GLOBAL,
}


def _packet_targets_for_scope(country_scope: CountryScope) -> list[PacketBucket]:
    if country_scope is CountryScope.KR:
        return [PacketBucket.KR]
    if country_scope is CountryScope.EU:
        return [PacketBucket.EU]
    if country_scope is CountryScope.JP:
        return [PacketBucket.JP]
    if country_scope is CountryScope.CN:
        return [PacketBucket.CN]
    if country_scope is CountryScope.GLOBAL:
        return [PacketBucket.GLOBAL_SPILLOVER]
    return [PacketBucket.US]


def _build_market_proxy_evidence(
    *,
    symbol: str,
    provider: str,
    payload: dict[str, Any],
) -> Evidence:
    observed_at_value = payload["observed_at"]
    observed_at = datetime.fromisoformat(str(observed_at_value)).replace(tzinfo=UTC)
    close_value = str(payload["close"])
    country_scope = SYMBOL_COUNTRY_SCOPE[symbol]
    return Evidence(
        evidence_id=f"{provider}:{symbol}:{observed_at.date().isoformat()}",
        semantic_key=symbol.lower(),
        provider=provider,
        source_family=provider,
        category=EvidenceCategory.MARKET_PROXY,
        country_scope=country_scope,
        title=f"{symbol} market proxy",
        summary=f"Latest close {close_value} for {symbol} on {observed_at.date().isoformat()}.",
        observed_at=observed_at,
        source_url=str(payload.get("source_url", f"https://example.com/{provider}/{symbol}")),
        packet_targets=_packet_targets_for_scope(country_scope),
        translation_status=TranslationStatus.NOT_NEEDED,
        source_quality_score=0.0,
        importance_score=0.0,
        metadata={"symbol": symbol, "close": close_value},
    )


def fetch_market_proxy(
    symbol: str,
    *,
    provider: str | None = None,
    price_fetcher: PriceFetcher | None = None,
    csv_fetcher: CsvFetcher | None = None,
) -> Evidence:
    normalized_symbol = symbol.upper()
    if normalized_symbol in FORBIDDEN_SYMBOLS:
        raise ValueError(f"{normalized_symbol} is forbidden for MVP market proxies")
    if normalized_symbol not in ALLOWED_SYMBOLS:
        raise ValueError(f"{normalized_symbol} is not an allowed MVP market proxy symbol")

    selected_provider = provider or str(MARKET_PROXY_DEFAULTS["default_provider"])
    fallback_provider = str(MARKET_PROXY_DEFAULTS["fallback_provider"])

    if selected_provider == "yfinance":
        if price_fetcher is None:
            raise ValueError("price_fetcher is required for yfinance market proxy requests")
        try:
            payload = price_fetcher(normalized_symbol)
            return _build_market_proxy_evidence(
                symbol=normalized_symbol,
                provider=selected_provider,
                payload=payload,
            )
        except Exception:
            if csv_fetcher is None:
                raise

    if csv_fetcher is None:
        raise ValueError("csv_fetcher is required for csv fallback market proxy requests")

    payload = csv_fetcher(normalized_symbol)
    return _build_market_proxy_evidence(
        symbol=normalized_symbol,
        provider=fallback_provider,
        payload=payload,
    )
