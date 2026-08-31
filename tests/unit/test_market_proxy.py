from __future__ import annotations

import pytest

from warroom.collectors.providers.market_proxy import fetch_market_proxy
from warroom.models.enums import CountryScope


def test_market_proxy_uses_configured_source_when_available() -> None:
    evidence = fetch_market_proxy(
        "SPY",
        price_fetcher=lambda symbol: {
            "symbol": symbol,
            "close": 510.25,
            "observed_at": "2026-04-09T00:00:00",
            "source_url": "https://example.com/yfinance/SPY",
        },
    )

    assert evidence.provider == "yfinance"
    assert evidence.country_scope is CountryScope.US
    assert evidence.metadata["close"] == "510.25"


def test_market_proxy_falls_back_to_csv_fixture() -> None:
    def failing_fetcher(_symbol: str) -> dict[str, object]:
        raise RuntimeError("upstream unavailable")

    evidence = fetch_market_proxy(
        "EWY",
        price_fetcher=failing_fetcher,
        csv_fetcher=lambda symbol: {
            "symbol": symbol,
            "close": 58.4,
            "observed_at": "2026-04-09T00:00:00",
            "source_url": "file:///fixtures/EWY.csv",
        },
    )

    assert evidence.provider == "csv_fixture"
    assert evidence.country_scope is CountryScope.KR
    assert evidence.source_url == "file:///fixtures/EWY.csv"


def test_market_proxy_allows_fx_symbols() -> None:
    evidence = fetch_market_proxy(
        "KRW=X",
        price_fetcher=lambda symbol: {
            "symbol": symbol,
            "close": 1425.5,
            "observed_at": "2026-04-09T00:00:00",
            "source_url": "https://finance.yahoo.com/quote/KRW=X",
        },
    )

    assert evidence.country_scope is CountryScope.KR
    assert evidence.semantic_key == "krw=x"
    assert evidence.title == "KRW=X market proxy"


def test_market_proxy_rejects_ewz() -> None:
    with pytest.raises(ValueError, match="EWZ is forbidden"):
        fetch_market_proxy(
            "EWZ",
            price_fetcher=lambda _symbol: {
                "close": 30.0,
                "observed_at": "2026-04-09T00:00:00",
            },
        )
