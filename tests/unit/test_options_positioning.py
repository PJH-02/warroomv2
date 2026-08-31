from __future__ import annotations

from datetime import UTC, datetime

import pytest

from warroom.collectors.providers.options_positioning import (
    fetch_options_positioning,
    yahoo_options_url,
)
from warroom.models.enums import CountryScope, SpilloverChannel


def test_yahoo_options_url_escapes_symbol() -> None:
    assert yahoo_options_url("SPY").endswith("/SPY.json")


def test_fetch_options_positioning_sums_put_call_open_interest() -> None:
    evidence = fetch_options_positioning(
        "SPY",
        fetch_json=lambda _url: {
            "data": {
                "options": [
                    {"option": "SPY260427P00500000", "open_interest": 10},
                    {"option": "SPY260427P00490000", "open_interest": 5},
                    {"option": "SPY260427C00500000", "open_interest": 20},
                    {"option": "SPY260427C00510000", "open_interest": 10},
                ]
            }
        },
        clock=lambda: datetime(2026, 4, 27, tzinfo=UTC),
    )

    assert evidence.country_scope is CountryScope.US
    assert evidence.metadata["put_open_interest"] == 15
    assert evidence.metadata["call_open_interest"] == 30
    assert evidence.metadata["put_call_open_interest_ratio"] == 0.5
    assert SpilloverChannel.RISK_SENTIMENT in evidence.spillover_channels


def test_fetch_options_positioning_rejects_unconfigured_symbol() -> None:
    with pytest.raises(ValueError, match="not configured"):
        fetch_options_positioning(
            "EWZ",
            fetch_json=lambda _url: {},
            clock=lambda: datetime(2026, 4, 27, tzinfo=UTC),
        )
