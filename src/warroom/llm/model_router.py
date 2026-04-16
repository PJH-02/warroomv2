"""Config-driven model routing for MVP LLM calls."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from warroom.models.enums import RuntimePhase


class ModelTier(StrEnum):
    """Small set of model tiers required by the MVP runtime."""

    LOW_COST = "low_cost"
    SYNTHESIS = "synthesis"


@dataclass(frozen=True)
class ModelRouterConfig:
    """Environment-backed model IDs and client parameters."""

    low_cost_model: str = "gemini-2.5-flash"
    synthesis_model: str = "gemini-2.5-flash"
    api_key: str | None = None
    base_url: str = "https://generativelanguage.googleapis.com/v1beta"
    timeout_seconds: float = 30.0

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "ModelRouterConfig":
        source = os.environ if environ is None else environ
        timeout = source.get("WARROOM_LLM_TIMEOUT_SECONDS")
        return cls(
            low_cost_model=source.get("WARROOM_LOW_COST_MODEL", cls.low_cost_model),
            synthesis_model=source.get("WARROOM_SYNTHESIS_MODEL", cls.synthesis_model),
            api_key=source.get("WARROOM_LLM_API_KEY") or source.get("GEMINI_API_KEY"),
            base_url=source.get("WARROOM_LLM_BASE_URL", cls.base_url),
            timeout_seconds=float(timeout) if timeout is not None else cls.timeout_seconds,
        )


SYNTHESIS_PHASES = frozenset(
    {
        RuntimePhase.ARBITRATION,
        RuntimePhase.PM_CHALLENGER_PASS,
        RuntimePhase.PM_SYNTHESIS,
    }
)


class ModelRouter:
    """Choose concrete model IDs without hardcoding them inside workflow nodes."""

    def __init__(self, config: ModelRouterConfig | None = None) -> None:
        self.config = config or ModelRouterConfig.from_env()

    def model_for_tier(self, tier: ModelTier) -> str:
        if tier is ModelTier.LOW_COST:
            return self.config.low_cost_model
        if tier is ModelTier.SYNTHESIS:
            return self.config.synthesis_model
        raise ValueError(f"Unsupported model tier: {tier}")

    def tier_for_phase(self, phase: RuntimePhase) -> ModelTier:
        if phase in SYNTHESIS_PHASES:
            return ModelTier.SYNTHESIS
        return ModelTier.LOW_COST

    def model_for_phase(self, phase: RuntimePhase) -> str:
        return self.model_for_tier(self.tier_for_phase(phase))
