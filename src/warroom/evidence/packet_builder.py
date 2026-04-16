"""Packet building and sufficiency checks for the frozen snapshot."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import cast

import yaml

from warroom.config.spec_paths import resolve_spec_file
from warroom.models.enums import EvidenceCategory, PacketBucket, TranslationStatus
from warroom.models.evidence import Evidence
from warroom.models.session import Packet, PacketCoverage, PacketSufficiency

_REGISTRY_PATH = resolve_spec_file("asset_scope_registry.yaml")


def _load_packet_bucket_rules() -> dict[str, dict[str, object]]:
    raw = yaml.safe_load(_REGISTRY_PATH.read_text())
    return dict(raw["packet_buckets"])


PACKET_BUCKET_RULES = _load_packet_bucket_rules()


def _eligible_evidence(evidence_items: list[Evidence]) -> list[Evidence]:
    return [
        item
        for item in evidence_items
        if item.translation_status is not TranslationStatus.FAILED
    ]


def _bucket_items(evidence_items: list[Evidence], bucket: PacketBucket) -> list[Evidence]:
    return [item for item in _eligible_evidence(evidence_items) if bucket in item.packet_targets]


def _coverage_for_bucket(bucket: PacketBucket, evidence_items: list[Evidence]) -> PacketCoverage:
    items = _bucket_items(evidence_items, bucket)
    spillover_channels = sorted(
        {channel.value for item in items for channel in item.spillover_channels}
    )
    required_series_present = sorted(
        {item.semantic_key for item in items if item.semantic_key is not None}
    )
    return PacketCoverage(
        official_or_release_items=sum(
            item.category in {EvidenceCategory.MACRO_SERIES, EvidenceCategory.OFFICIAL_RELEASE}
            for item in items
        ),
        market_proxy_items=sum(item.category is EvidenceCategory.MARKET_PROXY for item in items),
        total_items=len(items),
        spillover_channels=spillover_channels,
        required_series_present=required_series_present,
    )


def evaluate_packet_sufficiency(
    evidence_items: list[Evidence],
) -> dict[PacketBucket, PacketSufficiency]:
    sufficiency: dict[PacketBucket, PacketSufficiency] = {}
    for bucket_name, rule in PACKET_BUCKET_RULES.items():
        bucket = PacketBucket(bucket_name)
        coverage = _coverage_for_bucket(bucket, evidence_items)
        minimums = cast(dict[str, object], rule["minimum_requirements"])
        missing: list[str] = []

        minimum_official = cast(int | None, minimums.get("official_or_release_items"))
        if minimum_official is not None and coverage.official_or_release_items < minimum_official:
            missing.append(f"official_or_release_items<{minimum_official}")

        minimum_market_proxy = cast(int | None, minimums.get("market_proxy_items"))
        if minimum_market_proxy is not None and coverage.market_proxy_items < minimum_market_proxy:
            missing.append(f"market_proxy_items<{minimum_market_proxy}")

        minimum_total = cast(int | None, minimums.get("total_items"))
        if minimum_total is not None and coverage.total_items < minimum_total:
            missing.append(f"total_items<{minimum_total}")

        minimum_channels = cast(int | None, minimums.get("spillover_channels"))
        if minimum_channels is not None and len(coverage.spillover_channels) < minimum_channels:
            missing.append(f"spillover_channels<{minimum_channels}")

        required_series = cast(list[str], minimums.get("required_series_keys", []))
        missing_required_series = [
            series_key
            for series_key in required_series
            if series_key not in coverage.required_series_present
        ]
        if missing_required_series:
            missing.append("missing_required_series:" + ",".join(missing_required_series))

        required_cross_market_items = cast(
            list[str], minimums.get("required_cross_market_items", [])
        )
        missing_cross_market = [
            series_key
            for series_key in required_cross_market_items
            if series_key not in coverage.required_series_present
        ]
        if missing_cross_market:
            missing.append("missing_cross_market:" + ",".join(missing_cross_market))

        sufficiency[bucket] = PacketSufficiency(
            bucket=bucket,
            is_sufficient=not missing,
            missing_requirements=missing,
            coverage=coverage,
        )
    return sufficiency


def build_packets(
    session_id: str,
    snapshot_id: str,
    evidence_items: list[Evidence],
    *,
    generated_at: datetime | None = None,
    fail_on_insufficient: bool = True,
) -> tuple[list[Packet], dict[PacketBucket, PacketSufficiency]]:
    packet_sufficiency = evaluate_packet_sufficiency(evidence_items)
    if fail_on_insufficient:
        failed_buckets = [
            bucket.value
            for bucket, result in packet_sufficiency.items()
            if not result.is_sufficient
        ]
        if failed_buckets:
            raise ValueError(f"Packet sufficiency failed for: {', '.join(failed_buckets)}")

    timestamp = generated_at or datetime.now(UTC)
    packets: list[Packet] = []
    for bucket in PacketBucket:
        bucket_items = _bucket_items(evidence_items, bucket)
        packets.append(
            Packet(
                packet_id=f"{snapshot_id}:{bucket.value}",
                session_id=session_id,
                snapshot_id=snapshot_id,
                bucket=bucket,
                evidence_ids=[item.evidence_id for item in bucket_items],
                generated_at=timestamp,
            )
        )
    return packets, packet_sufficiency
