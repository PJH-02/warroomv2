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

    low_cost_model: str = "glm-4.5-flash"
    synthesis_model: str = "glm-4.7-flash"
    api_key: str | None = None
    base_url: str = "https://api.z.ai/api/paas/v4/"
    timeout_seconds: float = 30.0
    nvda_api_key: str | None = None
    nvda_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvda_low_cost_model: str = "meta/llama3-8b-instruct"
    nvda_synthesis_model: str = "meta/llama3-70b-instruct"

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "ModelRouterConfig":
        source = os.environ if environ is None else environ
        timeout = source.get("WARROOM_LLM_TIMEOUT_SECONDS")
        return cls(
            low_cost_model=source.get("WARROOM_LOW_COST_MODEL", cls.low_cost_model),
            synthesis_model=source.get("WARROOM_SYNTHESIS_MODEL", cls.synthesis_model),
            api_key=source.get("WARROOM_LLM_API_KEY") or source.get("ZAI_API_KEY"),
            base_url=source.get("WARROOM_LLM_BASE_URL", cls.base_url),
            timeout_seconds=float(timeout) if timeout is not None else cls.timeout_seconds,
            nvda_api_key=source.get("NVDA_LLM_API_KEY"),
            nvda_base_url=source.get("NVDA_LLM_BASE_URL", cls.nvda_base_url),
            nvda_low_cost_model=source.get(
                "NVDA_LOW_COST_MODEL", cls.nvda_low_cost_model
            ),
            nvda_synthesis_model=source.get(
                "NVDA_SYNTHESIS_MODEL", cls.nvda_synthesis_model
            ),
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
