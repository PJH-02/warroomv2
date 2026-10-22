"""Prompt loader that composes constitution, identity, session, and task layers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from warroom.config.roles import get_role_metadata
from warroom.config.spec_paths import resolve_spec_root
from warroom.models.enums import RoleId, RuntimePhase

SPEC_AGENTS_ROOT = resolve_spec_root() / "agents"
RESEARCH_REVIEW_PROMPTS_ROOT = resolve_spec_root() / "research"
_RESEARCH_REVIEW_PROMPT_NAMES = frozenset({"analyst", "critic", "revision", "common"})

CONSTITUTION_PROMPT = """You are participating in the AI Analyst War Room MVP.
Use only frozen snapshots, role-targeted packets, typed debate artifacts, and evidence refs.
Write debate-time prompts and persisted debate artifacts in English.
Do not invent evidence, browse, or persist embedded evidence copies; cite evidence by ref.
Respect each role's phase and output contract."""


@dataclass(frozen=True)
class PromptContext:
    """Runtime session layer values for prompt composition."""

    session_id: str
    room_id: str
    phase: RuntimePhase
    snapshot_id: str | None = None


@dataclass(frozen=True)
class RolePrompt:
    """Loaded role identity prompt and front-matter metadata."""

    role_id: RoleId
    display_name: str
    stage: str
    body: str


@dataclass(frozen=True)
class PromptBundle:
    """Composed prompt text with named layers for inspection."""

    role_id: RoleId
    layers: tuple[str, str, str, str]

    @property
    def text(self) -> str:
        return "\n\n".join(self.layers)


def load_role_prompt(role_id: RoleId, *, agents_root: Path = SPEC_AGENTS_ROOT) -> RolePrompt:
    """Load the current markdown prompt for one canonical role."""

    path = agents_root / f"{role_id.value}.md"
    raw = path.read_text(encoding="utf-8")
    metadata, body = _split_front_matter(raw)
    declared_role = metadata.get("role_id")
    if declared_role != role_id.value:
        raise ValueError(f"{path} declares role_id {declared_role!r}, expected {role_id.value!r}")
    display_name = metadata.get("display_name")
    stage = metadata.get("stage")
    if not display_name or not stage:
        raise ValueError(f"{path} is missing display_name or stage front matter")
    return RolePrompt(role_id=role_id, display_name=display_name, stage=stage, body=body.strip())


def compose_prompt(
    role_id: RoleId,
    context: PromptContext,
    task: str,
    *,
    agents_root: Path = SPEC_AGENTS_ROOT,
) -> PromptBundle:
    """Compose the four MVP prompt layers in deterministic order."""

    role = get_role_metadata(role_id)
    if context.phase not in role.allowed_phases:
        raise ValueError(
            f"{role_id.value} belongs to phases "
            f"{', '.join(phase.value for phase in role.allowed_phases)}, not {context.phase.value}"
        )
    identity = load_role_prompt(role_id, agents_root=agents_root)
    session_lines = [
        "# Session Layer",
        f"session_id: {context.session_id}",
        f"room_id: {context.room_id}",
        f"phase: {context.phase.value}",
    ]
    if context.snapshot_id:
        session_lines.append(f"snapshot_id: {context.snapshot_id}")
    session_lines.append(
        "Persist outputs as typed artifacts that reference snapshot evidence IDs only."
    )
    task_layer = f"# Task Layer\n{task.strip()}"
    return PromptBundle(
        role_id=role_id,
        layers=(
            f"# Constitution Layer\n{CONSTITUTION_PROMPT.strip()}",
            f"# Identity Layer\n{identity.body}",
            "\n".join(session_lines),
            task_layer,
        ),
    )


def load_research_review_prompt(
    name: str,
    *,
    prompts_root: Path = RESEARCH_REVIEW_PROMPTS_ROOT,
) -> str:
    """Load one versioned S5 research-review prompt without dynamic path input."""

    if name not in _RESEARCH_REVIEW_PROMPT_NAMES:
        raise ValueError(f"Unsupported research review prompt: {name}")
    text = (prompts_root / f"{name}.md").read_text(encoding="utf-8").strip()
    if not text:
        raise ValueError(f"Research review prompt is empty: {name}")
    return text


def _split_front_matter(raw: str) -> tuple[dict[str, str], str]:
    if not raw.startswith("---\n"):
        return {}, raw
    _, front_matter, body = raw.split("---", 2)
    metadata: dict[str, str] = {}
    for line in front_matter.splitlines():
        if not line.strip() or ":" not in line:
            continue
        key, value = line.split(":", 1)
        metadata[key.strip()] = value.strip()
    return metadata, body
