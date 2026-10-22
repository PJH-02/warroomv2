from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

SPEC_ROOT = Path("spec")
AGENTS_ROOT = SPEC_ROOT / "agents"

REQUIRED_US_SERIES_KEYS = {
    "us.cpi_headline",
    "us.cpi_core",
    "us.pce_headline",
    "us.pce_core",
    "us.unemployment_rate",
    "us.nonfarm_payrolls",
    "us.initial_jobless_claims",
    "us.real_gdp",
    "us.real_consumption",
    "us.industrial_production",
    "us.policy_rate_effective",
    "us.ust_2y_yield",
    "us.ust_10y_yield",
    "us.ust_10y_2y_spread",
    "us.real_10y_yield",
    "us.broad_dollar_index",
    "us.sp500_index",
    "us.vix",
}

REQUIRED_KR_SERIES_KEYS = {
    "kr.cpi_headline",
    "kr.policy_rate",
    "kr.exports_total",
    "kr.exports_semiconductors",
    "kr.imports_total",
    "kr.trade_balance",
    "kr.industrial_production",
    "kr.manufacturing_production",
    "kr.unemployment_rate",
    "kr.consumer_sentiment",
    "kr.usdkrw_spot",
    "kr.govt_3y_yield",
    "kr.govt_10y_yield",
    "kr.kospi_index",
    "kr.kosdaq_index",
}

OPTIONAL_KR_SERIES_KEYS = {"kr.cpi_core"}

REQUIRED_PACKET_BUCKETS = {
    "US_PACKET",
    "KR_PACKET",
    "GLOBAL_SPILLOVER_PACKET",
}

REQUIRED_EVIDENCE_CATEGORIES = {
    "macro_series",
    "official_release",
    "news",
    "x_post",
    "market_proxy",
}

REQUIRED_RUNTIME_PHASE_TAGS = {
    "session_build",
    "macro_pre_read",
    "opening_claims",
    "moderator_selection",
    "attack_drafts",
    "rebuttals",
    "risk_review",
    "arbitration",
    "pm_challenger_pass",
    "pm_synthesis",
}

MVP_ROLES = {
    "Evidence Curator",
    "Macro Regime Analyst",
    "U.S. Equity Manager",
    "U.S. Growth-Tech Manager",
    "U.S. Rates Manager",
    "Korea Equity Manager",
    "Korea Rates-FX Manager",
    "Real Assets Manager",
    "EM / Spillover Manager",
    "Moderator",
    "Risk Manager",
    "Arbiter",
    "Portfolio Manager",
}

MVP_ROLE_IDS = {
    "evidence_curator",
    "macro_regime_analyst",
    "us_equity_manager",
    "us_growth_tech_manager",
    "us_rates_manager",
    "korea_equity_manager",
    "korea_rates_fx_manager",
    "real_assets_manager",
    "em_spillover_manager",
    "moderator",
    "risk_manager",
    "arbiter",
    "portfolio_manager",
}

LEGACY_COMPAT_ROLE_IDS = {
    "critic",
    "geopolitical_analyst",
    "macro_analyst",
    "report_writer",
}


def load_yaml(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def iter_strings(node: Any) -> set[str]:
    strings: set[str] = set()

    if isinstance(node, dict):
        for key, value in node.items():
            if isinstance(key, str):
                strings.add(key)
            strings.update(iter_strings(value))
    elif isinstance(node, list):
        for value in node:
            strings.update(iter_strings(value))
    elif isinstance(node, str):
        strings.add(node)

    return strings


def first_heading(path: Path) -> str:
    for line in path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            return stripped.lstrip("#").strip()
    return ""


def test_versioned_spec_files_load() -> None:
    for relative_path in (
        Path("series_catalog.yaml"),
        Path("asset_scope_registry.yaml"),
        Path("tag_registry.yaml"),
    ):
        payload = load_yaml(SPEC_ROOT / relative_path)

        assert isinstance(payload, dict)
        assert payload


def test_series_catalog_covers_mvp_series_and_proxy_rules() -> None:
    payload = load_yaml(SPEC_ROOT / "series_catalog.yaml")
    strings = iter_strings(payload)

    assert REQUIRED_US_SERIES_KEYS <= strings
    assert REQUIRED_KR_SERIES_KEYS <= strings
    assert "EWY" in strings

    market_proxy_defaults = payload["market_proxy_defaults"]
    assert "EWY" in market_proxy_defaults["allowed_symbols"]
    assert "EWZ" in market_proxy_defaults["forbidden_symbols"]

    assert OPTIONAL_KR_SERIES_KEYS <= strings or OPTIONAL_KR_SERIES_KEYS.isdisjoint(strings)


def test_asset_scope_registry_covers_packet_and_spillover_contract() -> None:
    payload = load_yaml(SPEC_ROOT / "asset_scope_registry.yaml")
    strings = iter_strings(payload)

    assert REQUIRED_PACKET_BUCKETS <= strings
    assert {"us", "kr"} <= strings
    spillover_channels = set(payload["asset_scopes"][-1]["spillover_channels"])
    assert {"usd", "exports", "semiconductors"} <= spillover_channels

    global_spillover_requirements = payload["packet_buckets"]["GLOBAL_SPILLOVER_PACKET"][
        "minimum_requirements"
    ]
    assert global_spillover_requirements["spillover_channels"] == 2


def test_tag_registry_covers_categories_roles_and_debate_phases() -> None:
    payload = load_yaml(SPEC_ROOT / "tag_registry.yaml")
    strings = iter_strings(payload)

    assert REQUIRED_EVIDENCE_CATEGORIES <= strings
    assert MVP_ROLE_IDS <= strings
    assert REQUIRED_RUNTIME_PHASE_TAGS <= strings


def test_role_prompt_files_match_the_current_mvp_roster_only() -> None:
    agent_files = sorted(AGENTS_ROOT.glob("*.md"))
    current_agent_files = [path for path in agent_files if path.stem in MVP_ROLE_IDS]

    assert len(current_agent_files) == len(MVP_ROLES)
    assert {path.stem for path in agent_files} - MVP_ROLE_IDS == LEGACY_COMPAT_ROLE_IDS

    matched_roles: dict[str, Path] = {}
    for path in current_agent_files:
        heading = first_heading(path)
        matches = [role for role in MVP_ROLES if role.lower() in heading.lower()]

        assert heading, f"{path} is missing a markdown heading"
        assert len(matches) == 1, (
            f"{path} should identify exactly one MVP role in its first heading"
        )

        role = matches[0]
        assert role not in matched_roles, f"duplicate role prompt for {role}"
        matched_roles[role] = path

    assert set(matched_roles) == MVP_ROLES
