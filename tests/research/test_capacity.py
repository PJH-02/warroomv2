"""S6 capacity policy defers work before evidence deletion."""

from warroom.research.operations import CapacityAction, CapacityPolicy, decide_capacity
from warroom.research.store import StorageUsage


def test_capacity_policy_uses_cleanup_then_deferral() -> None:
    policy = CapacityPolicy(soft_ratio=0.8, hard_ratio=0.9)

    assert decide_capacity(StorageUsage(1, 79, 100), policy).action is CapacityAction.NORMAL
    assert decide_capacity(StorageUsage(1, 80, 100), policy).action is CapacityAction.CLEANUP_CACHE
    assert (
        decide_capacity(StorageUsage(1, 90, 100), policy).action
        is CapacityAction.DEFER_LARGE_BACKFILL
    )


def test_unlimited_capacity_does_not_invent_a_limit() -> None:
    decision = decide_capacity(StorageUsage(1, 10_000, None), CapacityPolicy())

    assert decision.action is CapacityAction.NORMAL
    assert decision.usage_ratio is None
