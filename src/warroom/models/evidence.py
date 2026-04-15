"""Canonical evidence models."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from .enums import CountryScope, EvidenceCategory, PacketBucket, SpilloverChannel, TranslationStatus


class Evidence(BaseModel):
    """Smallest canonical fact-bearing object used by the MVP."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    evidence_id: str = Field(min_length=1)
    semantic_key: str | None = None
    provider: str = Field(min_length=1)
    source_family: str = Field(min_length=1)
    category: EvidenceCategory
    country_scope: CountryScope
    language: str = Field(default="en", min_length=2)
    source_language: str | None = None
    title: str = Field(min_length=1)
    summary: str = Field(min_length=1)
    original_title: str | None = None
    original_summary: str | None = None
    translation_status: TranslationStatus = TranslationStatus.NOT_NEEDED
    translation_provider: str | None = None
    observed_at: datetime
    published_at: datetime | None = None
    source_url: str = Field(min_length=1)
    packet_targets: list[PacketBucket] = Field(default_factory=list)
    spillover_channels: list[SpilloverChannel] = Field(default_factory=list)
    source_quality_score: float = Field(default=0.0, ge=0.0, le=1.0)
    importance_score: float = Field(default=0.0, ge=0.0, le=1.0)
    metadata: dict[str, Any] = Field(default_factory=dict)
