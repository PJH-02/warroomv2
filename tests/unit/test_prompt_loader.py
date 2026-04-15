from __future__ import annotations

from pathlib import Path

import pytest

from warroom.models.enums import RoleId, RuntimePhase
from warroom.prompts.loader import PromptContext, compose_prompt, load_role_prompt


def test_load_role_prompt_reads_front_matter_and_body() -> None:
    role_prompt = load_role_prompt(RoleId.MACRO_REGIME_ANALYST)

    assert role_prompt.role_id is RoleId.MACRO_REGIME_ANALYST
    assert role_prompt.display_name == "Macro Regime Analyst"
    assert "pre-read regime frame" in role_prompt.body


def test_compose_prompt_orders_constitution_identity_session_and_task_layers() -> None:
    bundle = compose_prompt(
        RoleId.US_EQUITY_MANAGER,
        PromptContext(
            session_id="session-1",
            room_id="room-1",
            phase=RuntimePhase.OPENING_CLAIMS,
            snapshot_id="snapshot-1",
        ),
        "Produce cited opening claims.",
    )

    assert [layer.splitlines()[0] for layer in bundle.layers] == [
        "# Constitution Layer",
        "# Identity Layer",
        "# Session Layer",
        "# Task Layer",
    ]
    assert "Do not invent evidence" in bundle.layers[0]
    assert "U.S. Equity Manager" in bundle.layers[1]
    assert "snapshot_id: snapshot-1" in bundle.layers[2]
    assert bundle.layers[3].endswith("Produce cited opening claims.")


def test_compose_prompt_rejects_wrong_role_phase() -> None:
    with pytest.raises(ValueError, match="belongs to phase"):
        compose_prompt(
            RoleId.MODERATOR,
            PromptContext(
                session_id="session-1",
                room_id="room-1",
                phase=RuntimePhase.OPENING_CLAIMS,
            ),
            "Select challenges.",
        )


def test_compose_prompt_allows_manager_secondary_phase_from_role_metadata() -> None:
    bundle = compose_prompt(
        RoleId.US_EQUITY_MANAGER,
        PromptContext(
            session_id="session-1",
            room_id="room-1",
            phase=RuntimePhase.ATTACK_DRAFTS,
            snapshot_id="snapshot-1",
        ),
        "Draft cited attacks.",
    )

    assert "phase: attack_drafts" in bundle.layers[2]


def test_load_role_prompt_rejects_wrong_front_matter(tmp_path: Path) -> None:
    (tmp_path / "moderator.md").write_text(
        "---\nrole_id: arbiter\ndisplay_name: Arbiter\nstage: arbitration\n---\n# Bad\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="expected 'moderator'"):
        load_role_prompt(RoleId.MODERATOR, agents_root=tmp_path)
