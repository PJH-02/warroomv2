from __future__ import annotations

from warroom.config.roles import ROLE_METADATA, get_role_metadata, roles_for_phase
from warroom.models.enums import PacketBucket, RoleId, RuntimePhase


def test_role_metadata_covers_current_roster_without_registry_service() -> None:
    assert set(ROLE_METADATA) == set(RoleId)
    assert get_role_metadata(RoleId.MACRO_REGIME_ANALYST).read_only is True
    assert get_role_metadata(RoleId.KOREA_EQUITY_MANAGER).required_packets == (
        PacketBucket.KR,
        PacketBucket.US,
        PacketBucket.GLOBAL_SPILLOVER,
    )
    assert get_role_metadata(RoleId.REPORT_WRITER).expected_outputs == ("FinalReport",)


def test_roles_for_phase_returns_opening_managers_only() -> None:
    opening_roles = {metadata.role_id for metadata in roles_for_phase(RuntimePhase.OPENING_CLAIMS)}

    assert RoleId.US_EQUITY_MANAGER in opening_roles
    assert RoleId.KOREA_RATES_FX_MANAGER in opening_roles
    assert RoleId.GEOPOLITICAL_ANALYST in opening_roles
    assert RoleId.MODERATOR not in opening_roles
