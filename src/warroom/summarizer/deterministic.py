"""Deterministic template-based summarizer — no LLM required."""

from __future__ import annotations

from datetime import UTC, datetime

from warroom.models.enums import CountryScope, EvidenceCategory
from warroom.models.evidence import Evidence
from warroom.models.session import Snapshot


def summarize_snapshot(snapshot: Snapshot) -> dict[str, object]:
    """Produce a complete deterministic summary from a frozen snapshot."""
    evidence = snapshot.evidence_items
    country_sections = _build_country_sections(evidence)
    headlines = _build_headline_section(evidence)
    relationships = _build_relationship_matrix(evidence)
    freshness = _build_freshness_report(evidence)

    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "snapshot_id": snapshot.snapshot_id,
        "total_evidence": len(evidence),
        "country_sections": country_sections,
        "headlines": headlines,
        "relationships": relationships,
        "freshness": freshness,
    }


def format_export_text(snapshot: Snapshot) -> str:
    """Generate clipboard-ready text for pasting into ChatGPT/Claude."""
    summary = summarize_snapshot(snapshot)
    lines: list[str] = []
    lines.append(f"=== MACRO INTELLIGENCE BRIEFING ({summary['generated_at']}) ===")
    lines.append(f"Snapshot: {summary['snapshot_id']}")
    lines.append(f"Total evidence items: {summary['total_evidence']}")
    lines.append("")

    for section in summary["country_sections"]:
        lines.append(f"## {section['country_name']} ({section['country_scope']})")
        for item in section["items"]:
            lines.append(f"  - {item['title']}: {item['value']}  [{item['source']}]")
            lines.append(f"    Source: {item['source_url']}")
        lines.append("")

    lines.append("## Headlines")
    for idx, headline in enumerate(summary["headlines"], 1):
        lines.append(f"  {idx}. \"{headline['title']}\"")
        lines.append(f"     [{headline['source']}, {headline['age']}]")
        lines.append(f"     {headline['source_url']}")
    lines.append("")

    lines.append("## Cross-Country Relationships")
    for rel in summary["relationships"]:
        channels_str = ", ".join(rel["channels"])
        lines.append(f"  - {rel['from']}→{rel['to']}: {channels_str}")
    lines.append("")

    lines.append("## Data Freshness")
    for item in summary["freshness"]:
        lines.append(f"  - {item['key']}: {item['age']} ({item['status']})")

    return "\n".join(lines)


COUNTRY_NAMES = {
    "us": "United States",
    "kr": "South Korea",
    "eu": "Eurozone",
    "jp": "Japan",
    "cn": "China",
    "global": "Global",
}


def _build_country_sections(evidence: list[Evidence]) -> list[dict[str, object]]:
    """Group macro data by country scope."""
    sections: list[dict[str, object]] = []
    scopes = sorted({item.country_scope.value for item in evidence})

    for scope in scopes:
        country_items = [
            item for item in evidence
            if item.country_scope.value == scope
            and item.category in {EvidenceCategory.MACRO_SERIES, EvidenceCategory.OFFICIAL_RELEASE, EvidenceCategory.MARKET_PROXY}
        ]
        if not country_items:
            continue

        formatted_items = []
        for item in country_items:
            value = item.metadata.get("observed_value", item.summary.split("value ")[-1].split(" ")[0] if "value " in item.summary else "—")
            formatted_items.append({
                "title": item.title,
                "value": str(value),
                "source": item.provider,
                "source_url": item.source_url,
                "observed_at": item.observed_at.isoformat() if item.observed_at else "unknown",
                "category": item.category.value,
            })

        sections.append({
            "country_scope": scope,
            "country_name": COUNTRY_NAMES.get(scope, scope.upper()),
            "item_count": len(formatted_items),
            "items": formatted_items,
        })

    return sections


def _build_headline_section(evidence: list[Evidence], *, max_headlines: int = 20) -> list[dict[str, str]]:
    """Extract top N news headlines sorted by recency."""
    news_items = [
        item for item in evidence
        if item.category is EvidenceCategory.NEWS
    ]
    news_items.sort(key=lambda x: x.observed_at or datetime.min.replace(tzinfo=UTC), reverse=True)

    headlines = []
    for item in news_items[:max_headlines]:
        age = _format_age(item.observed_at)
        headlines.append({
            "title": item.title,
            "source": item.provider,
            "source_url": item.source_url,
            "age": age,
            "country_scope": item.country_scope.value,
        })
    return headlines


def _build_relationship_matrix(evidence: list[Evidence]) -> list[dict[str, object]]:
    """Build cross-country spillover relationships from evidence channels."""
    country_channels: dict[str, set[str]] = {}
    for item in evidence:
        scope = item.country_scope.value
        for channel in item.spillover_channels:
            country_channels.setdefault(scope, set()).add(channel.value)

    relationships = []
    scopes = sorted(country_channels.keys())
    for i, src in enumerate(scopes):
        for dst in scopes[i + 1:]:
            shared = country_channels.get(src, set()) & country_channels.get(dst, set())
            if shared:
                relationships.append({
                    "from": COUNTRY_NAMES.get(src, src),
                    "to": COUNTRY_NAMES.get(dst, dst),
                    "channels": sorted(shared),
                })

    return relationships


def _build_freshness_report(evidence: list[Evidence]) -> list[dict[str, str]]:
    """Report staleness of each data point."""
    now = datetime.now(UTC)
    report = []
    for item in evidence:
        if item.category is EvidenceCategory.NEWS:
            continue
        age = _format_age(item.observed_at)
        hours = (now - item.observed_at).total_seconds() / 3600 if item.observed_at else float("inf")
        if hours < 12:
            status = "fresh"
        elif hours < 48:
            status = "recent"
        else:
            status = "stale"
        report.append({
            "key": item.semantic_key or item.evidence_id,
            "title": item.title,
            "age": age,
            "status": status,
        })

    return report


def _format_age(observed_at: datetime | None) -> str:
    if not observed_at:
        return "unknown"
    now = datetime.now(UTC)
    delta = now - observed_at
    hours = delta.total_seconds() / 3600
    if hours < 1:
        return f"{int(delta.total_seconds() / 60)}m ago"
    if hours < 24:
        return f"{int(hours)}h ago"
    days = delta.days
    return f"{days}d ago"
