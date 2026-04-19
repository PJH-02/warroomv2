"""Deterministic backend-owned snapshot summary and export contract."""

from __future__ import annotations

from datetime import UTC, datetime
from itertools import combinations
from typing import Any, cast

from warroom.models.enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel
from warroom.models.evidence import Evidence
from warroom.models.session import Snapshot

COUNTRY_ORDER = [
    CountryScope.US,
    CountryScope.KR,
    CountryScope.EU,
    CountryScope.JP,
    CountryScope.CN,
    CountryScope.GLOBAL,
]

COUNTRY_NAMES = {
    CountryScope.US.value: "United States",
    CountryScope.KR.value: "South Korea",
    CountryScope.EU.value: "Eurozone",
    CountryScope.JP.value: "Japan",
    CountryScope.CN.value: "China",
    CountryScope.GLOBAL.value: "Global",
}

RELATIONSHIP_LABELS = {
    "alliance_cooperation": "Alliance / Cooperation",
    "hostility_war": "Hostility / War",
    "tension_conflict": "Tension / Conflict",
    "economy_trade": "Economy / Trade",
    "competition": "Competition",
}

CHANNEL_TO_RELATIONSHIP = {
    SpilloverChannel.RATES.value: "economy_trade",
    SpilloverChannel.USD.value: "economy_trade",
    SpilloverChannel.EXPORTS.value: "economy_trade",
    SpilloverChannel.TRADE.value: "economy_trade",
    SpilloverChannel.LIQUIDITY.value: "economy_trade",
    SpilloverChannel.RISK_SENTIMENT.value: "economy_trade",
    SpilloverChannel.COMMODITIES.value: "economy_trade",
    SpilloverChannel.SEMICONDUCTORS.value: "competition",
    SpilloverChannel.GEOPOLITICS.value: "tension_conflict",
}

SOURCE_STATUS_ORDER = {"verified": 0, "provisional": 1, "unsupported": 2, "missing": 3}


def summarize_snapshot(snapshot: Snapshot) -> dict[str, Any]:
    """Produce the canonical backend-owned snapshot summary contract."""

    countries = _build_country_sections(snapshot.evidence_items)
    headlines = _build_headline_section(snapshot.evidence_items)
    relationships = _build_relationship_entries(snapshot.evidence_items)
    freshness = _build_freshness_report(snapshot.evidence_items)
    coverage = _build_coverage(snapshot, countries)
    summary: dict[str, Any] = {
        "generated_at": datetime.now(UTC).isoformat(),
        "snapshot_id": snapshot.snapshot_id,
        "built_at": snapshot.built_at.isoformat(),
        "total_evidence": len(snapshot.evidence_items),
        "countries": countries,
        "country_sections": countries,
        "headlines": headlines,
        "relationships": relationships,
        "freshness": freshness,
        "coverage": coverage,
        "source_health": list(snapshot.metadata.get("source_health", [])),
    }
    summary["export_text"] = _format_export_text_from_summary(summary)
    return summary


def format_export_text(snapshot: Snapshot) -> str:
    """Generate clipboard-ready text for pasting into ChatGPT/Claude."""

    summary = summarize_snapshot(snapshot)
    return str(summary["export_text"])


def _build_country_sections(evidence: list[Evidence]) -> list[dict[str, Any]]:
    sections: list[dict[str, Any]] = []
    for scope in COUNTRY_ORDER:
        scope_items = [item for item in evidence if item.country_scope is scope]
        macro_items = [
            item
            for item in scope_items
            if item.category
            in {
                EvidenceCategory.MACRO_SERIES,
                EvidenceCategory.OFFICIAL_RELEASE,
                EvidenceCategory.MARKET_PROXY,
            }
        ]
        news_items = [item for item in scope_items if item.category is EvidenceCategory.NEWS]
        macro_items.sort(key=_sort_key, reverse=True)
        news_items.sort(key=_sort_key, reverse=True)
        statuses = [_source_status(item) for item in scope_items]
        status = _rollup_status(statuses)
        sections.append(
            {
                "country_scope": scope.value,
                "country_name": COUNTRY_NAMES[scope.value],
                "coverage_status": status,
                "coverage_label": status.title(),
                "coverage_notes": _coverage_notes(scope_items),
                "macro_item_count": len(macro_items),
                "headline_count": len(news_items),
                "last_observed_at": _latest_observed_at(scope_items),
                "items": [
                    {
                        "evidence_id": item.evidence_id,
                        "semantic_key": item.semantic_key,
                        "title": item.title,
                        "value": str(_observed_value(item)),
                        "summary": item.summary,
                        "source": item.provider,
                        "source_family": item.source_family,
                        "source_url": item.source_url,
                        "observed_at": item.observed_at.isoformat(),
                        "category": item.category.value,
                        "coverage_status": _source_status(item),
                    }
                    for item in macro_items
                ],
            }
        )
    return sections


def _build_headline_section(
    evidence: list[Evidence],
    *,
    max_headlines: int = 20,
) -> list[dict[str, Any]]:
    news_items = [item for item in evidence if item.category is EvidenceCategory.NEWS]
    news_items.sort(key=_sort_key, reverse=True)
    return [
        {
            "evidence_id": item.evidence_id,
            "title": item.title,
            "summary": item.summary,
            "source": item.provider,
            "source_url": item.source_url,
            "country_scope": item.country_scope.value,
            "country_name": COUNTRY_NAMES[item.country_scope.value],
            "observed_at": item.observed_at.isoformat(),
            "age": _format_age(item.observed_at),
            "coverage_status": _source_status(item),
        }
        for item in news_items[:max_headlines]
    ]


def _build_relationship_entries(evidence: list[Evidence]) -> list[dict[str, Any]]:
    evidence_by_scope: dict[str, list[Evidence]] = {
        scope.value: [item for item in evidence if item.country_scope is scope]
        for scope in COUNTRY_ORDER
    }
    relationships: list[dict[str, Any]] = []
    non_global_scopes = [scope.value for scope in COUNTRY_ORDER if scope is not CountryScope.GLOBAL]
    global_items = evidence_by_scope[CountryScope.GLOBAL.value]

    for left, right in combinations(non_global_scopes, 2):
        pair_items = [
            *evidence_by_scope[left],
            *evidence_by_scope[right],
            *global_items,
        ]
        channels = sorted(
            {
                channel.value
                for item in pair_items
                for channel in item.spillover_channels
                if channel.value in CHANNEL_TO_RELATIONSHIP
            }
        )
        if not channels:
            continue

        categories: dict[str, list[str]] = {}
        for channel in channels:
            categories.setdefault(CHANNEL_TO_RELATIONSHIP[channel], []).append(channel)

        for category, category_channels in categories.items():
            supporting_items = [
                item
                for item in pair_items
                if set(category_channels)
                & {channel.value for channel in item.spillover_channels}
            ]
            supporting_items.sort(key=_sort_key, reverse=True)
            evidence_refs = _dedupe([item.evidence_id for item in supporting_items])
            source_urls = _dedupe([item.source_url for item in supporting_items])
            relationship_id = f"{left}-{right}-{category}"
            relationships.append(
                {
                    "relationship_id": relationship_id,
                    "category": category,
                    "label": RELATIONSHIP_LABELS[category],
                    "countries": [left, right],
                    "country_names": [COUNTRY_NAMES[left], COUNTRY_NAMES[right]],
                    "channels": category_channels,
                    "summary": (
                        f"{COUNTRY_NAMES[left]} and {COUNTRY_NAMES[right]} share "
                        f"{RELATIONSHIP_LABELS[category].lower()} signals via "
                        f"{', '.join(category_channels)}."
                    ),
                    "evidence_refs": evidence_refs,
                    "source_urls": source_urls,
                    "coverage_status": _rollup_status(
                        [_source_status(item) for item in supporting_items]
                    ),
                }
            )

    return sorted(relationships, key=lambda item: (item["countries"], item["category"]))


def _build_freshness_report(evidence: list[Evidence]) -> dict[str, Any]:
    now = datetime.now(UTC)
    non_news = [item for item in evidence if item.category is not EvidenceCategory.NEWS]
    statuses = []
    items: list[dict[str, str]] = []
    for item in sorted(non_news, key=_sort_key, reverse=True):
        hours = (now - item.observed_at).total_seconds() / 3600
        if hours < 12:
            status = "fresh"
        elif hours < 48:
            status = "recent"
        else:
            status = "stale"
        statuses.append(status)
        items.append(
            {
                "key": item.semantic_key or item.evidence_id,
                "title": item.title,
                "age": _format_age(item.observed_at),
                "status": status,
            }
        )

    overall_status = "unknown"
    if items:
        if any(item["status"] == "stale" for item in items):
            overall_status = "stale"
        elif any(item["status"] == "recent" for item in items):
            overall_status = "recent"
        else:
            overall_status = "fresh"

    return {
        "overall_status": overall_status,
        "latest_observed_at": _latest_observed_at(evidence),
        "items": items,
    }


def _build_coverage(snapshot: Snapshot, countries: list[dict[str, Any]]) -> dict[str, Any]:
    packet_status = {
        bucket.value: snapshot.packet_sufficiency.get(bucket).is_sufficient
        if snapshot.packet_sufficiency.get(bucket) is not None
        else False
        for bucket in PacketBucket
    }
    all_packets_sufficient = all(packet_status.values()) if packet_status else False
    country_statuses = [section["coverage_status"] for section in countries]
    if (
        all_packets_sufficient
        and all(status == "verified" for status in country_statuses if status != "missing")
        and not any(status == "missing" for status in country_statuses)
    ):
        overall_status = "verified"
    elif any(status == "verified" for status in country_statuses) or any(
        status == "provisional" for status in country_statuses
    ) or any(not status for status in packet_status.values()):
        overall_status = "provisional"
    else:
        overall_status = "missing"

    return {
        "overall_status": overall_status,
        "countries": [
            {
                "country_scope": section["country_scope"],
                "country_name": section["country_name"],
                "status": section["coverage_status"],
                "notes": section["coverage_notes"],
            }
            for section in countries
        ],
        "packet_status": packet_status,
        "missing_countries": [
            section["country_scope"]
            for section in countries
            if section["coverage_status"] == "missing"
        ],
    }


def _format_export_text_from_summary(summary: dict[str, Any]) -> str:
    lines: list[str] = []
    lines.append(f"=== MACRO INTELLIGENCE BRIEFING ({summary['generated_at']}) ===")
    lines.append(f"Snapshot: {summary['snapshot_id']}")
    lines.append(f"Total evidence items: {summary['total_evidence']}")
    lines.append("")

    for section in summary["countries"]:
        if not section["items"]:
            continue
        lines.append(
            f"## {section['country_name']} ({section['coverage_label']})"
        )
        for item in section["items"]:
            lines.append(f"  - {item['title']}: {item['value']}  [{item['source']}]")
            lines.append(f"    Source: {item['source_url']}")
        lines.append("")

    if summary["headlines"]:
        lines.append("## Headlines")
        for index, headline in enumerate(summary["headlines"], 1):
            lines.append(f"  {index}. \"{headline['title']}\"")
            lines.append(
                f"     [{headline['source']}, {headline['country_name']}, {headline['age']}]"
            )
            lines.append(f"     {headline['source_url']}")
        lines.append("")

    if summary["relationships"]:
        lines.append("## Country Relationships")
        for relationship in summary["relationships"]:
            names = " ↔ ".join(relationship["country_names"])
            lines.append(
                f"  - {names}: {relationship['label']} ({', '.join(relationship['channels'])})"
            )
            for source_url in relationship["source_urls"][:3]:
                lines.append(f"    Source: {source_url}")
        lines.append("")

    if summary.get("source_health"):
        lines.append("## Source Health")
        for item in summary["source_health"]:
            suffix = f" ({item['reason_code']})" if item.get('reason_code') else ""
            lines.append(f"  - {item['component_id']}: {item['status']}{suffix}")
        lines.append("")

    lines.append("## Coverage")
    for country in summary["coverage"]["countries"]:
        lines.append(
            f"  - {country['country_name']}: {country['status']}"
            + (f" ({'; '.join(country['notes'])})" if country["notes"] else "")
        )
    lines.append("")

    lines.append("## Data Freshness")
    for item in summary["freshness"]["items"]:
        lines.append(f"  - {item['key']}: {item['age']} ({item['status']})")
    return "\n".join(lines)


def _observed_value(item: Evidence) -> Any:
    return item.metadata.get(
        "observed_value",
        item.metadata.get("close", "—"),
    )


def _source_status(item: Evidence) -> str:
    provider_series_id = str(item.metadata.get("provider_series_id", "")).upper()
    verification_status = str(item.metadata.get("verification_status", "")).lower()
    availability = str(item.metadata.get("availability", "")).lower()
    if not item.source_url:
        return "unsupported"
    if "TO_VERIFY" in provider_series_id or "OFFICIAL_IF_AVAILABLE" in provider_series_id:
        return "provisional"
    if verification_status.startswith("provisional") or availability == "conditional":
        return "provisional"
    return "verified"


def _coverage_notes(evidence: list[Evidence]) -> list[str]:
    notes: list[str] = []
    for item in evidence:
        provider_series_id = str(item.metadata.get("provider_series_id", ""))
        verification_status = str(item.metadata.get("verification_status", ""))
        availability = str(item.metadata.get("availability", ""))
        if provider_series_id and (
            "TO_VERIFY" in provider_series_id.upper()
            or "OFFICIAL_IF_AVAILABLE" in provider_series_id.upper()
        ):
            notes.append(f"placeholder provider id: {provider_series_id}")
        if verification_status:
            notes.append(f"verification_status={verification_status}")
        if availability:
            notes.append(f"availability={availability}")
    return _dedupe(notes)


def _rollup_status(statuses: list[str]) -> str:
    if not statuses:
        return "missing"
    return sorted(statuses, key=lambda status: SOURCE_STATUS_ORDER.get(status, 99))[0]


def _latest_observed_at(evidence: list[Evidence]) -> str | None:
    observed_values = [item.observed_at for item in evidence if item.observed_at is not None]
    if not observed_values:
        return None
    return cast(str, max(observed_values).isoformat())


def _sort_key(item: Evidence) -> tuple[float, datetime]:
    return (item.importance_score, item.observed_at)


def _dedupe(values: list[str]) -> list[str]:
    return list(dict.fromkeys(values))


def _format_age(observed_at: datetime | None) -> str:
    if observed_at is None:
        return "unknown"
    now = datetime.now(UTC)
    delta = now - observed_at
    hours = delta.total_seconds() / 3600
    if hours < 1:
        return f"{int(delta.total_seconds() / 60)}m ago"
    if hours < 24:
        return f"{int(hours)}h ago"
    return f"{delta.days}d ago"
