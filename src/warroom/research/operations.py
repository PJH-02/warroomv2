"""Small, deterministic S6 operational policies for one local research store."""

from __future__ import annotations

from enum import StrEnum

from pydantic import Field, model_validator

from .contracts import ResearchModel
from .store import StorageUsage


class CapacityAction(StrEnum):
    NORMAL = "normal"
    CLEANUP_CACHE = "cleanup_cache"
    DEFER_LARGE_BACKFILL = "defer_large_backfill"


class CapacityPolicy(ResearchModel):
    """Soft/hard storage thresholds expressed as fractions of an explicit limit."""

    soft_ratio: float = Field(default=0.80, gt=0, lt=1)
    hard_ratio: float = Field(default=0.90, gt=0, lt=1)

    @model_validator(mode="after")
    def validate_threshold_order(self) -> CapacityPolicy:
        if self.soft_ratio >= self.hard_ratio:
            raise ValueError("soft_ratio must be lower than hard_ratio")
        return self


class CapacityDecision(ResearchModel):
    action: CapacityAction
    usage_ratio: float | None = Field(default=None, ge=0)
    reason: str


def decide_capacity(usage: StorageUsage, policy: CapacityPolicy) -> CapacityDecision:
    """Select cleanup before deferral; never recommend deletion of evidence raw data."""

    if usage.limit_bytes is None:
        return CapacityDecision(
            action=CapacityAction.NORMAL,
            reason="no local storage limit is configured",
        )
    if usage.limit_bytes == 0:
        return CapacityDecision(
            action=CapacityAction.DEFER_LARGE_BACKFILL,
            usage_ratio=1.0,
            reason="configured storage capacity is zero",
        )
    ratio = usage.compressed_bytes / usage.limit_bytes
    if ratio >= policy.hard_ratio:
        return CapacityDecision(
            action=CapacityAction.DEFER_LARGE_BACKFILL,
            usage_ratio=ratio,
            reason="hard capacity threshold reached; preserve evidence and defer large backfill",
        )
    if ratio >= policy.soft_ratio:
        return CapacityDecision(
            action=CapacityAction.CLEANUP_CACHE,
            usage_ratio=ratio,
            reason="soft capacity threshold reached; only disposable cache may be cleaned",
        )
    return CapacityDecision(
        action=CapacityAction.NORMAL,
        usage_ratio=ratio,
        reason="storage usage is below the soft threshold",
    )
