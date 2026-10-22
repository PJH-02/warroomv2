"""Config-driven model routing for MVP LLM calls."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from warroom.config.environment import load_project_env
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
    timeout_seconds: float = 300.0
    connect_timeout_seconds: float = 12.0
    low_cost_max_tokens: int = 1200
    synthesis_max_tokens: int = 3500
    temperature: float = 0.0
    response_format_json: bool = True
    disable_primary_thinking: bool = True
    nvda_api_key: str | None = None
    nvda_base_url: str = "https://integrate.api.nvidia.com/v1"
    nvda_low_cost_model: str = "z-ai/glm-5.3-flash"
    nvda_synthesis_model: str = "moonshotai/kimi-k2.6"
    nvda_response_format_json: bool = False

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "ModelRouterConfig":
        source = load_project_env() if environ is None else environ
        timeout = source.get("WARROOM_LLM_TIMEOUT_SECONDS")
        connect_timeout = source.get("WARROOM_LLM_CONNECT_TIMEOUT_SECONDS")
        low_cost_max_tokens = source.get("WARROOM_LOW_COST_MAX_TOKENS")
        synthesis_max_tokens = source.get("WARROOM_SYNTHESIS_MAX_TOKENS")
        temperature = source.get("WARROOM_LLM_TEMPERATURE")
        return cls(
            low_cost_model=source.get("WARROOM_LOW_COST_MODEL", cls.low_cost_model),
            synthesis_model=source.get("WARROOM_SYNTHESIS_MODEL", cls.synthesis_model),
            api_key=source.get("WARROOM_LLM_API_KEY") or source.get("ZAI_API_KEY"),
            base_url=source.get("WARROOM_LLM_BASE_URL", cls.base_url),
            timeout_seconds=float(timeout) if timeout is not None else cls.timeout_seconds,
            connect_timeout_seconds=(
                float(connect_timeout)
                if connect_timeout is not None
                else cls.connect_timeout_seconds
            ),
            low_cost_max_tokens=(
                int(low_cost_max_tokens)
                if low_cost_max_tokens is not None
                else cls.low_cost_max_tokens
            ),
            synthesis_max_tokens=(
                int(synthesis_max_tokens)
                if synthesis_max_tokens is not None
                else cls.synthesis_max_tokens
            ),
            temperature=float(temperature) if temperature is not None else cls.temperature,
            response_format_json=_env_bool(
                source.get("WARROOM_LLM_RESPONSE_FORMAT_JSON"), cls.response_format_json
            ),
            disable_primary_thinking=_env_bool(
                source.get("WARROOM_LLM_DISABLE_THINKING"), cls.disable_primary_thinking
            ),
            nvda_api_key=source.get("NVDA_LLM_API_KEY"),
            nvda_base_url=source.get("NVDA_LLM_BASE_URL", cls.nvda_base_url),
            nvda_low_cost_model=source.get(
                "NVDA_LOW_COST_MODEL", cls.nvda_low_cost_model
            ),
            nvda_synthesis_model=source.get(
                "NVDA_SYNTHESIS_MODEL", cls.nvda_synthesis_model
            ),
            nvda_response_format_json=_env_bool(
                source.get("NVDA_RESPONSE_FORMAT_JSON"), cls.nvda_response_format_json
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


def _env_bool(value: str | None, default: bool) -> bool:
    """Parse a permissive boolean env value."""

    if value is None:
        return default
    normalized = value.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    return default
