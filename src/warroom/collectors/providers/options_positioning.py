"""Options positioning collector using Cboe delayed option-chain JSON."""

from __future__ import annotations

import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence

FetchJson = Callable[[str], object]

OPTION_SYMBOL_SCOPES: dict[str, CountryScope] = {
    "SPY": CountryScope.US,
    "QQQ": CountryScope.US,
    "EWY": CountryScope.KR,
}


def yahoo_options_url(symbol: str) -> str:
    """Backward-compatible URL helper name for the configured options endpoint."""

    return cboe_options_url(symbol)


def cboe_options_url(symbol: str) -> str:
    return f"https://cdn.cboe.com/api/global/delayed_quotes/options/{quote(symbol)}.json"


def fetch_options_positioning(
    symbol: str,
    *,
    fetch_json: FetchJson,
    clock: Callable[[], datetime],
) -> Evidence:
    normalized_symbol = symbol.upper()
    if normalized_symbol not in OPTION_SYMBOL_SCOPES:
        raise ValueError(f"{normalized_symbol} is not configured for options positioning")
    payload = fetch_json(yahoo_options_url(normalized_symbol))
    stats = _extract_open_interest(payload)
    put_oi = stats["put_open_interest"]
    call_oi = stats["call_open_interest"]
    ratio = round(put_oi / call_oi, 3) if call_oi else None
    summary = (
        f"{normalized_symbol} listed options show put open interest {put_oi} and "
        f"call open interest {call_oi}; put/call open-interest ratio is "
        f"{ratio if ratio is not None else 'unavailable'}."
    )
    scope = OPTION_SYMBOL_SCOPES[normalized_symbol]
    return Evidence(
        evidence_id=f"cboe_options:{normalized_symbol}:{clock().date().isoformat()}",
        semantic_key=f"options.{normalized_symbol.lower()}.put_call_open_interest",
        provider="Cboe Delayed Quotes",
        source_family="cboe_options",
        category=EvidenceCategory.MARKET_PROXY,
        country_scope=scope,
        title=f"{normalized_symbol} put/call open interest",
        summary=summary,
        observed_at=clock().astimezone(UTC),
        source_url=cboe_options_url(normalized_symbol),
        packet_targets=_packet_targets(scope),
        spillover_channels=[SpilloverChannel.RISK_SENTIMENT],
        source_quality_score=0.55,
        importance_score=0.65,
        metadata={
            "symbol": normalized_symbol,
            "put_open_interest": put_oi,
            "call_open_interest": call_oi,
            "put_call_open_interest_ratio": ratio,
            "expiration": stats.get("expiration"),
        },
    )


def _extract_open_interest(payload: object) -> dict[str, Any]:
    if not isinstance(payload, dict):
        raise ValueError("Yahoo options payload must be a mapping")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise ValueError("Cboe options payload did not include data")
    options = data.get("options")
    if not isinstance(options, list):
        raise ValueError("Cboe options payload did not include options")
    puts = [row for row in options if _option_side(row) == "P"]
    calls = [row for row in options if _option_side(row) == "C"]
    return {
        "put_open_interest": _sum_open_interest(puts),
        "call_open_interest": _sum_open_interest(calls),
        "expiration": None,
    }


_OPTION_SIDE_RE = re.compile(r"\d{6}([CP])\d{8}$")


def _option_side(row: object) -> str | None:
    if not isinstance(row, dict):
        return None
    option = row.get("option")
    if not isinstance(option, str):
        return None
    match = _OPTION_SIDE_RE.search(option)
    if match is None:
        return None
    return match.group(1)


def _sum_open_interest(rows: list[object]) -> int:
    total = 0
    for row in rows:
        if isinstance(row, dict):
            value = row.get("open_interest", row.get("openInterest"))
            if isinstance(value, int | float):
                total += int(value)
    return total


def _packet_targets(scope: CountryScope) -> list[PacketBucket]:
    if scope is CountryScope.KR:
        return [PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER]
    if scope is CountryScope.US:
        return [PacketBucket.US, PacketBucket.GLOBAL_SPILLOVER]
    return [PacketBucket.GLOBAL_SPILLOVER]
