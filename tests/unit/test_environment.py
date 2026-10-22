"""Project .env loading is non-executable and never overrides exported values."""

from pathlib import Path

from warroom.config.environment import load_project_env
from warroom.llm.model_router import ModelRouterConfig


def test_loader_reads_simple_assignments_without_overriding_process_values(tmp_path: Path) -> None:
    path = tmp_path / ".env"
    path.write_text(
        "# comment\nWARROOM_LLM_API_KEY=from-file\nFRED_API_KEY='fred-file'\nBAD-NAME=x\n",
        encoding="utf-8",
    )
    environ = {"WARROOM_LLM_API_KEY": "exported"}

    result = load_project_env(path=path, environ=environ)

    assert result["WARROOM_LLM_API_KEY"] == "exported"
    assert result["FRED_API_KEY"] == "fred-file"
    assert "BAD-NAME" not in result


def test_model_router_uses_explicit_mapping_without_reading_project_file() -> None:
    config = ModelRouterConfig.from_env({"WARROOM_LLM_API_KEY": "test-key"})

    assert config.api_key == "test-key"
