"""Iterative four-role LLM analyst debate workflow."""

from __future__ import annotations

import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, TypeVar, cast

from pydantic import BaseModel

from warroom.llm.client import LLMResponse
from warroom.llm.model_router import ModelRouter, ModelTier
from warroom.llm.structured_output import complete_structured_output
from warroom.models.enums import EvidenceCategory, RoleId, RuntimePhase, SpilloverChannel
from warroom.models.evidence import Evidence
from warroom.models.session import AnalystBrief, AnalystView, CriticReview, FinalReport, Snapshot
from warroom.prompts.loader import PromptContext, compose_prompt

Focus = Literal["macro", "geopolitical"]
TModel = TypeVar("TModel", bound=BaseModel)
LLMClientFactory = Callable[[], "TextGenerationClient"]


class TextGenerationClient(Protocol):
    last_response: LLMResponse | None

    def generate_text(
        self,
        prompt: str,
        *,
        tier: ModelTier = ModelTier.LOW_COST,
        system_instruction: str | None = None,
        response_mime_type: str = "application/json",
        max_tokens: int | None = None,
    ) -> LLMResponse: ...


@dataclass(frozen=True)
class IterativeDebateResult:
    macro_views: list[AnalystView]
    geopolitical_views: list[AnalystView]
    critic_reviews: list[CriticReview]
    final_report: FinalReport
    stopped_reason: str
    final_round_index: int


def run_iterative_debate(
    snapshot: Snapshot,
    llm_client_factory: LLMClientFactory,
    *,
    max_rounds: int = 3,
) -> IterativeDebateResult:
    """Run parallel analyst drafting plus critic-driven revisions."""

    if max_rounds < 1:
        raise ValueError("max_rounds must be at least 1")

    macro_view, geo_view = _run_pair_with_sequential_retry(
        lambda: build_initial_view_with_llm(
            snapshot,
            RoleId.MACRO_ANALYST,
            llm_client_factory(),
        ),
        lambda: build_initial_view_with_llm(
            snapshot,
            RoleId.GEOPOLITICAL_ANALYST,
            llm_client_factory(),
        ),
    )

    macro_views = [macro_view]
    geo_views = [geo_view]
    critic_reviews: list[CriticReview] = []
    stopped_reason = "max_rounds_reached"

    for round_index in range(max_rounds):
        critic = build_critic_review_for_views_with_llm(
            snapshot,
            macro_views[-1],
            geo_views[-1],
            llm_client_factory(),
            round_index=round_index,
        )
        critic_reviews.append(critic)
        if not critic.has_blocking_challenges:
            stopped_reason = "critic_clean"
            break
        if round_index >= max_rounds - 1:
            break
        revised_macro, revised_geo = _run_pair_with_sequential_retry(
            lambda: revise_view_with_llm(
                snapshot,
                macro_views[-1],
                critic,
                llm_client_factory(),
                round_index + 1,
            ),
            lambda: revise_view_with_llm(
                snapshot,
                geo_views[-1],
                critic,
                llm_client_factory(),
                round_index + 1,
            ),
        )
        macro_views.append(revised_macro)
        geo_views.append(revised_geo)

    final_round_index = len(critic_reviews) - 1
    final_report = build_final_report_from_views_with_llm(
        snapshot,
        macro_views[-1],
        geo_views[-1],
        critic_reviews[-1],
        llm_client_factory(),
        stopped_reason=stopped_reason,
    )
    return IterativeDebateResult(
        macro_views=macro_views,
        geopolitical_views=geo_views,
        critic_reviews=critic_reviews,
        final_report=final_report,
        stopped_reason=stopped_reason,
        final_round_index=final_round_index,
    )


def _run_pair_with_sequential_retry(
    first: Callable[[], AnalystView],
    second: Callable[[], AnalystView],
) -> tuple[AnalystView, AnalystView]:
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            first_future = executor.submit(first)
            second_future = executor.submit(second)
            return first_future.result(), second_future.result()
    except Exception:  # noqa: BLE001 - retry sequentially to absorb provider concurrency limits
        return first(), second()


def select_evidence(snapshot: Snapshot, focus: Focus, limit: int = 12) -> list[Evidence]:
    """Select a compact evidence set for one analyst focus."""

    predicate = _is_macro_evidence if focus == "macro" else _is_geopolitical_evidence
    selected = [item for item in snapshot.evidence_items if predicate(item)]
    if len(selected) < min(limit, 3):
        selected = [*selected, *[item for item in snapshot.evidence_items if item not in selected]]
    ranked = sorted(
        selected,
        key=lambda item: (item.importance_score, item.source_quality_score, item.observed_at),
        reverse=True,
    )
    if focus == "macro":
        priority = _macro_priority_evidence(selected)
        ranked = [*priority, *[item for item in ranked if item not in priority]]
    return ranked[:limit]


def build_initial_view_with_llm(
    snapshot: Snapshot,
    analyst_id: RoleId,
    llm_client: TextGenerationClient,
) -> AnalystView:
    """Build one analyst's round-0 view."""

    focus: Focus = "macro" if analyst_id is RoleId.MACRO_ANALYST else "geopolitical"
    evidence = select_evidence(snapshot, focus, limit=24 if focus == "macro" else 18)
    task = (
        "Return JSON only for the AnalystView schema. "
        f"analyst_id must be {analyst_id.value}; round_index must be 0. "
        "Write a detailed Korean investment-research view. "
        "For macro, explicitly cover FX/USD, rates, inflation, growth, labor, and trade "
        "when those evidence categories are present. Also cover yield trends, spreads, "
        "major index/volatility moves, and near-term event risks when present. "
        "For geopolitics, explicitly cover Iran, Strait of Hormuz, Pakistan, Israel, "
        "oil/energy, sanctions, shipping, and semiconductor supply-chain channels when present. "
        "Use evidence_refs only from the provided refs.\n\n"
        "Evidence:\n"
        + _evidence_lines(evidence)
    )
    view = _complete(
        analyst_id,
        RuntimePhase.MACRO_PRE_READ
        if analyst_id is RoleId.MACRO_ANALYST
        else RuntimePhase.OPENING_CLAIMS,
        snapshot,
        AnalystView,
        task,
        llm_client,
        max_tokens=1800,
    )
    validated = _validated_view(
        view,
        analyst_id,
        0,
        {item.evidence_id for item in snapshot.evidence_items},
    )
    selected_refs = [item.evidence_id for item in evidence]
    return validated.model_copy(
        update={
            "evidence_refs": _normalize_refs(
                [*validated.evidence_refs, *selected_refs],
                {item.evidence_id for item in snapshot.evidence_items},
                fallback_limit=len(selected_refs),
            )
        }
    )


def revise_view_with_llm(
    snapshot: Snapshot,
    previous_view: AnalystView,
    critic_review: CriticReview,
    llm_client: TextGenerationClient,
    round_index: int,
) -> AnalystView:
    """Revise one analyst view using only critic-required updates."""

    required_updates = (
        critic_review.macro_required_updates
        if previous_view.analyst_id is RoleId.MACRO_ANALYST
        else critic_review.geopolitical_required_updates
    )
    task = (
        "Return JSON only for the AnalystView schema. "
        f"analyst_id must be {previous_view.analyst_id.value}; "
        f"round_index must be {round_index}. "
        "Revise the prior view only to address the critic's required updates. "
        "Do not invent evidence refs; use only refs already present in the prior view "
        "or critic review.\n\n"
        f"Previous view:\n{previous_view.model_dump_json()}\n\n"
        f"Required updates:\n{_json_list(required_updates)}\n\n"
        f"Blocking challenges:\n{_json_list(critic_review.blocking_challenges)}"
    )
    allowed_refs = set(previous_view.evidence_refs) | set(critic_review.evidence_refs)
    view = _complete(
        previous_view.analyst_id,
        RuntimePhase.MACRO_PRE_READ
        if previous_view.analyst_id is RoleId.MACRO_ANALYST
        else RuntimePhase.OPENING_CLAIMS,
        snapshot,
        AnalystView,
        task,
        llm_client,
        max_tokens=1600,
    )
    return _validated_view(view, previous_view.analyst_id, round_index, allowed_refs)


def build_critic_review_for_views_with_llm(
    snapshot: Snapshot,
    macro_view: AnalystView,
    geo_view: AnalystView,
    llm_client: TextGenerationClient,
    *,
    round_index: int,
) -> CriticReview:
    """Evaluate the latest analyst views and decide whether debate can stop."""

    task = (
        "Return JSON only for the CriticReview schema. Write concise Korean review. "
        "Set has_blocking_challenges=false only when no material unresolved issue remains. "
        "Use evidence_refs only from the analyst views.\n\n"
        f"round_index: {round_index}\n"
        f"Macro view:\n{macro_view.model_dump_json()}\n\n"
        f"Geopolitical view:\n{geo_view.model_dump_json()}"
    )
    review = _complete(
        RoleId.CRITIC,
        RuntimePhase.ARBITRATION,
        snapshot,
        CriticReview,
        task,
        llm_client,
        max_tokens=1000,
    )
    allowed_refs = set(macro_view.evidence_refs) | set(geo_view.evidence_refs)
    return review.model_copy(
        update={"evidence_refs": _normalize_refs(review.evidence_refs, allowed_refs)}
    )


def build_final_report_from_views_with_llm(
    snapshot: Snapshot,
    macro_view: AnalystView,
    geo_view: AnalystView,
    critic_review: CriticReview,
    llm_client: TextGenerationClient,
    *,
    stopped_reason: str,
) -> FinalReport:
    """Write final report from the final analyst views and final critic review."""

    allowed_refs = _allowed_final_refs_from_views(macro_view, geo_view, critic_review)
    style_guide = _load_report_style_prompt_guide()
    task = (
        "Return JSON only for the FinalReport schema. Write the report in Korean. "
        "This must be a finished, detailed market issue report, not a debate transcript. "
        "Follow the report style guide below, but do not cite it as evidence.\n\n"
        f"Report style guide:\n{style_guide}\n\n"
        "Use exact values only when they are present in the evidence summaries. "
        "Do not keep it artificially short. Explain current conditions, economic meaning, "
        "evidence, transmission channels, and forward scenarios in enough detail for a human "
        "research user to act on the document. "
        "When the final views contain FX/USD, rates, inflation, growth, labor, or trade "
        "evidence, include those macro channels explicitly in the finished report. "
        "Include yield curves/spreads, Korea/U.S. policy-rate evidence, major index and VIX "
        "moves, oil/geopolitical shocks, options positioning, and near-term macro events "
        "when available in the provided evidence. "
        "If any allowed evidence ref starts with cboe_options:, the market_moves_section "
        "and evidence_section must explicitly discuss put/call open interest and what the "
        "ratio implies for risk appetite or hedging demand. "
        "If stopped_reason is max_rounds_reached, include remaining dissent in top_risks. "
        "Use evidence_refs only from the provided refs.\n\n"
        f"session_id: {snapshot.session_id}\n"
        f"stopped_reason: {stopped_reason}\n"
        f"Allowed evidence_refs: {_json_list(allowed_refs)}\n\n"
        f"Macro final view: {_clip(macro_view.thesis, 1800)}\n"
        f"Macro unresolved_risks: {_json_list(_clip_items(macro_view.unresolved_risks, 8))}\n\n"
        f"Geopolitical final view: {_clip(geo_view.thesis, 1800)}\n"
        "Geopolitical unresolved_risks: "
        f"{_json_list(_clip_items(geo_view.unresolved_risks, 8))}\n\n"
        f"Critic final summary: {_clip(critic_review.summary, 1400)}\n"
        f"Blocking challenges: {_json_list(_clip_items(critic_review.blocking_challenges, 8))}\n"
        f"Non-blocking notes: {_json_list(_clip_items(critic_review.non_blocking_notes, 8))}"
    )
    report = _complete(
        RoleId.REPORT_WRITER,
        RuntimePhase.PM_SYNTHESIS,
        snapshot,
        FinalReport,
        task,
        llm_client,
        max_tokens=4200,
    )
    response = getattr(llm_client, "last_response", None)
    return report.model_copy(
        update={
            "session_id": snapshot.session_id,
            "evidence_refs": _normalize_refs(
                [*report.evidence_refs, *allowed_refs],
                set(allowed_refs),
            ),
            "generation_mode": "llm_debate",
            "provider": getattr(response, "provider", None),
            "model": getattr(response, "model", None),
        }
    )


def build_macro_brief_with_llm(
    snapshot: Snapshot,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> AnalystBrief:
    """Backward-compatible wrapper that returns a brief from the macro view."""

    del model_router
    return _brief_from_view(build_initial_view_with_llm(snapshot, RoleId.MACRO_ANALYST, llm_client))


def build_geopolitical_brief_with_llm(
    snapshot: Snapshot,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> AnalystBrief:
    """Backward-compatible wrapper that returns a brief from the geopolitical view."""

    del model_router
    return _brief_from_view(
        build_initial_view_with_llm(snapshot, RoleId.GEOPOLITICAL_ANALYST, llm_client)
    )


def build_critic_review_with_llm(
    snapshot: Snapshot,
    macro_brief: AnalystBrief,
    geo_brief: AnalystBrief,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> CriticReview:
    """Backward-compatible critic review wrapper for existing tests/API callers."""

    del model_router
    macro_view = _view_from_brief(macro_brief, 0)
    geo_view = _view_from_brief(geo_brief, 0)
    return build_critic_review_for_views_with_llm(
        snapshot,
        macro_view,
        geo_view,
        llm_client,
        round_index=0,
    )


def build_final_report_with_llm(
    snapshot: Snapshot,
    macro_brief: AnalystBrief,
    geo_brief: AnalystBrief,
    critic_review: CriticReview,
    llm_client: TextGenerationClient,
    *,
    model_router: ModelRouter | None = None,
) -> FinalReport:
    """Backward-compatible final report wrapper for existing tests/API callers."""

    del model_router
    return build_final_report_from_views_with_llm(
        snapshot,
        _view_from_brief(macro_brief, 0),
        _view_from_brief(geo_brief, 0),
        critic_review,
        llm_client,
        stopped_reason="critic_clean",
    )


def analyst_view_markdown(view: AnalystView) -> str:
    return (
        f"# {view.analyst_id.value} round {view.round_index}\n\n"
        f"## Thesis\n{view.thesis}\n\n"
        f"## Evidence refs\n{_markdown_list(view.evidence_refs)}\n\n"
        f"## Accepted critic points\n{_markdown_list(view.accepted_critic_points)}\n\n"
        f"## Unresolved risks\n{_markdown_list(view.unresolved_risks)}\n\n"
        f"## Revision notes\n{_markdown_list(view.revision_notes)}\n"
    )


def critic_review_markdown(review: CriticReview, round_index: int) -> str:
    return (
        f"# critic round {round_index}\n\n"
        f"## Summary\n{review.summary}\n\n"
        f"## Blocking challenges\n{_markdown_list(review.blocking_challenges)}\n\n"
        f"## Macro required updates\n{_markdown_list(review.macro_required_updates)}\n\n"
        "## Geopolitical required updates\n"
        f"{_markdown_list(review.geopolitical_required_updates)}\n\n"
        f"## Non-blocking notes\n{_markdown_list(review.non_blocking_notes)}\n"
    )


def final_report_markdown(report: FinalReport) -> str:
    return (
        f"# {report.title}\n\n"
        f"## Executive Summary\n{report.executive_summary}\n\n"
        f"## Current Situation\n{report.current_situation}\n\n"
        f"## Macro\n{report.macro_section}\n\n"
        f"## Rates And Yield Curve\n{report.rates_section}\n\n"
        f"## Market Moves\n{report.market_moves_section}\n\n"
        f"## Geopolitical\n{report.geopolitical_section}\n\n"
        f"## Evidence Base\n{report.evidence_section}\n\n"
        f"## Scenarios\n{report.scenario_section}\n\n"
        f"## Event Watch\n{report.event_watch_section}\n\n"
        f"## Critic\n{report.critic_section}\n\n"
        f"## Market Implications\n{_markdown_list(report.market_implications)}\n\n"
        f"## Top Risks\n{_markdown_list(report.top_risks)}\n\n"
        f"## Watch Items\n{_markdown_list(report.watch_items)}\n\n"
        f"## Scenario List\n{_markdown_list(report.scenarios)}\n\n"
        f"## Upcoming Events\n{_markdown_list(report.upcoming_events)}\n"
    )


def _complete(
    role_id: RoleId,
    phase: RuntimePhase,
    snapshot: Snapshot,
    schema: type[TModel],
    task: str,
    llm_client: TextGenerationClient,
    *,
    max_tokens: int | None = None,
) -> TModel:
    prompt = compose_prompt(
        role_id,
        PromptContext(
            session_id=snapshot.session_id,
            room_id="macro-room",
            phase=phase,
            snapshot_id=snapshot.snapshot_id,
        ),
        task,
    )
    schema_json = json.dumps(schema.model_json_schema(), sort_keys=True)
    typed_prompt = (
        f"{prompt.text}\n\n"
        "Output contract: return one JSON object that satisfies this schema exactly. "
        "Do not include markdown, comments, or fields not listed in the schema.\n"
        f"Schema: {schema_json}"
    )
    result = complete_structured_output(
        typed_prompt,
        schema,
        lambda tier, user_prompt: llm_client.generate_text(
            user_prompt,
            tier=tier,
            system_instruction="Return JSON only.",
            max_tokens=max_tokens,
        ).text,
        initial_tier=ModelTier.LOW_COST,
        escalation_tier=ModelTier.SYNTHESIS,
    )
    return cast(TModel, result.value)


def _load_report_style_prompt_guide() -> str:
    reference_path = (
        Path(__file__).resolve().parents[3]
        / "spec"
        / "research"
        / "macro_report_style_reference.md"
    )
    fallback = (
        "Write a professional macro strategy report with executive house view, "
        "current regime, macro/rates/FX, geopolitics, cross-asset market moves, "
        "evidence, scenarios, watch items, and critic/dissent."
    )
    try:
        text = reference_path.read_text(encoding="utf-8")
    except OSError:
        return fallback
    start = "<!-- PROMPT_GUIDE_START -->"
    end = "<!-- PROMPT_GUIDE_END -->"
    if start not in text or end not in text:
        return fallback
    return text.split(start, 1)[1].split(end, 1)[0].strip()


def _validated_view(
    view: AnalystView,
    analyst_id: RoleId,
    round_index: int,
    allowed_refs: set[str],
) -> AnalystView:
    return view.model_copy(
        update={
            "analyst_id": analyst_id,
            "round_index": round_index,
            "evidence_refs": _normalize_refs(view.evidence_refs, allowed_refs),
        }
    )


def _view_from_brief(brief: AnalystBrief, round_index: int) -> AnalystView:
    return AnalystView(
        analyst_id=brief.analyst_id,
        round_index=round_index,
        thesis=brief.summary,
        evidence_refs=brief.evidence_refs,
        accepted_critic_points=brief.key_points,
        unresolved_risks=brief.risks,
        revision_notes=brief.market_implications,
    )


def _brief_from_view(view: AnalystView) -> AnalystBrief:
    return AnalystBrief(
        analyst_id=view.analyst_id,
        summary=view.thesis,
        key_points=view.accepted_critic_points,
        market_implications=view.revision_notes,
        risks=view.unresolved_risks,
        evidence_refs=view.evidence_refs,
    )


def _allowed_final_refs_from_views(
    macro_view: AnalystView,
    geo_view: AnalystView,
    critic_review: CriticReview,
) -> list[str]:
    return list(
        dict.fromkeys(
            [
                *macro_view.evidence_refs,
                *geo_view.evidence_refs,
                *critic_review.evidence_refs,
            ]
        )
    )[:24]


def _allowed_final_refs(
    macro_brief: AnalystBrief,
    geo_brief: AnalystBrief,
    critic_review: CriticReview,
) -> list[str]:
    return list(
        dict.fromkeys(
            [
                *macro_brief.evidence_refs,
                *geo_brief.evidence_refs,
                *critic_review.evidence_refs,
            ]
        )
    )[:24]


def _macro_priority_evidence(evidence: list[Evidence]) -> list[Evidence]:
    priority_semantic_keys = (
        "krw=x",
        "us.broad_dollar_index",
        "dx-y.nyb",
        "jpy=x",
        "cny=x",
        "us.policy_rate_effective",
        "us.ust_10y_yield",
        "us.ust_10y_2y_spread",
        "us.ust_10y_3m_spread",
        "us.ust_30y_yield",
        "us.real_10y_yield",
        "us.cpi_headline",
        "us.real_gdp",
        "us.unemployment_rate",
        "^vix",
        "^gspc",
        "^ks11",
        "^kq11",
        "^nsei",
        "options.spy.put_call_open_interest",
        "options.qqq.put_call_open_interest",
        "options.ewy.put_call_open_interest",
        "uso",
        "gld",
    )
    priority: list[Evidence] = []
    by_key = {str(item.semantic_key or ""): item for item in evidence}
    for key in priority_semantic_keys:
        item = by_key.get(key)
        if item is not None:
            priority.append(item)
    trade_item = next(
        (
            item
            for item in evidence
            if "trade" in str(item.semantic_key or "")
            or "current account" in f"{item.title} {item.summary}".lower()
        ),
        None,
    )
    if trade_item is not None:
        priority.append(trade_item)
    unique: list[Evidence] = []
    for item in priority:
        if item not in unique:
            unique.append(item)
    return unique


def _json_list(items: list[str]) -> str:
    return json.dumps(items, ensure_ascii=False)


def _clip(value: str, limit: int = 450) -> str:
    text = " ".join(value.split())
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + "..."


def _clip_items(items: list[str], limit: int) -> list[str]:
    return [_clip(item, 220) for item in items[:limit]]


def _validate_refs(refs: list[str], allowed_refs: set[str]) -> None:
    unknown = sorted(set(refs) - allowed_refs)
    if unknown:
        raise ValueError(f"LLM referenced evidence outside allowed refs: {', '.join(unknown)}")


def _normalize_refs(
    refs: list[str],
    allowed_refs: set[str],
    *,
    fallback_limit: int = 6,
) -> list[str]:
    """Keep LLM refs auditable without failing a whole debate on invented citations."""

    valid_refs = [ref for ref in refs if ref in allowed_refs]
    if valid_refs:
        return list(dict.fromkeys(valid_refs))
    return sorted(allowed_refs)[:fallback_limit]


def _evidence_lines(evidence: list[Evidence]) -> str:
    return "\n".join(
        f"- {item.evidence_id}: {item.title} | {item.summary}" for item in evidence
    )


def _markdown_list(items: list[str]) -> str:
    if not items:
        return "- None"
    return "\n".join(f"- {item}" for item in items)


def _is_macro_evidence(item: Evidence) -> bool:
    macro_channels = {
        SpilloverChannel.RATES,
        SpilloverChannel.USD,
        SpilloverChannel.LIQUIDITY,
        SpilloverChannel.RISK_SENTIMENT,
        SpilloverChannel.COMMODITIES,
    }
    return item.category in {
        EvidenceCategory.MACRO_SERIES,
        EvidenceCategory.OFFICIAL_RELEASE,
        EvidenceCategory.MARKET_PROXY,
    } or bool(set(item.spillover_channels) & macro_channels)


def _is_geopolitical_evidence(item: Evidence) -> bool:
    geo_channels = {
        SpilloverChannel.GEOPOLITICS,
        SpilloverChannel.TRADE,
        SpilloverChannel.EXPORTS,
        SpilloverChannel.SEMICONDUCTORS,
        SpilloverChannel.COMMODITIES,
    }
    text = f"{item.title} {item.summary}".lower()
    return (
        item.category is EvidenceCategory.NEWS
        or bool(set(item.spillover_channels) & geo_channels)
        or any(
            token in text
            for token in (
                "sanction",
                "tariff",
                "war",
                "conflict",
                "trade",
                "supply chain",
                "iran",
                "hormuz",
                "israel",
                "pakistan",
                "oil",
                "shipping",
                "tanker",
                "brent",
                "wti",
            )
        )
    )
