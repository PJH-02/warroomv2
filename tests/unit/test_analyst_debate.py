from __future__ import annotations

import json
import time
from threading import Lock

from tests.api.helpers import make_snapshot
from warroom.agents.analyst_debate import (
    build_final_report_with_llm,
    build_macro_brief_with_llm,
    run_iterative_debate,
    select_evidence,
)
from warroom.llm.client import LLMResponse
from warroom.models.enums import (
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    RoleId,
    SpilloverChannel,
)
from warroom.models.evidence import Evidence
from warroom.models.session import AnalystBrief, CriticReview


class FakeLLM:
    def __init__(self, responses: list[dict[str, object]]) -> None:
        self.responses = responses
        self.last_response: LLMResponse | None = None

    def generate_text(self, *_args: object, **_kwargs: object) -> LLMResponse:
        payload = self.responses.pop(0)
        self.last_response = LLMResponse(
            model="fake-model",
            provider="fake-provider",
            text=json.dumps(payload),
            raw={},
        )
        return self.last_response


class SharedFakeLLM:
    def __init__(self, responses: list[dict[str, object]], delay: float = 0.0) -> None:
        self.responses = responses
        self.delay = delay
        self.lock = Lock()
        self.last_response: LLMResponse | None = None

    def generate_text(self, *_args: object, **_kwargs: object) -> LLMResponse:
        if self.delay:
            time.sleep(self.delay)
        with self.lock:
            payload = self.responses.pop(0)
        self.last_response = LLMResponse(
            model="fake-model",
            provider="fake-provider",
            text=json.dumps(payload),
            raw={},
        )
        return self.last_response


class FakeLLMFactory:
    def __init__(self, clients: list[FakeLLM | SharedFakeLLM]) -> None:
        self.clients = clients
        self.lock = Lock()

    def __call__(self) -> FakeLLM | SharedFakeLLM:
        with self.lock:
            return self.clients.pop(0)


def test_select_evidence_prefers_macro_channels() -> None:
    snapshot = make_snapshot("select-evidence")

    selected = select_evidence(snapshot, "macro", limit=4)

    assert len(selected) == 4
    assert any(SpilloverChannel.RATES in item.spillover_channels for item in selected)


def test_select_evidence_keeps_fx_proxy_in_macro_set() -> None:
    base_snapshot = make_snapshot("select-fx")
    snapshot = base_snapshot.model_copy(
        update={
            "evidence_items": [
                *base_snapshot.evidence_items,
                Evidence(
                    evidence_id="yfinance:KRW=X:2026-04-27",
                    semantic_key="krw=x",
                    provider="yfinance",
                    source_family="yfinance",
                    category=EvidenceCategory.MARKET_PROXY,
                    country_scope=CountryScope.KR,
                    title="KRW=X market proxy",
                    summary="Latest close 1471.09 for KRW=X.",
                    observed_at=base_snapshot.built_at,
                    source_url="https://finance.yahoo.com/quote/KRW=X",
                    packet_targets=[PacketBucket.KR, PacketBucket.GLOBAL_SPILLOVER],
                    spillover_channels=[SpilloverChannel.USD],
                    source_quality_score=0.0,
                    importance_score=0.0,
                ),
            ]
        }
    )

    selected = select_evidence(snapshot, "macro", limit=4)

    assert selected[0].semantic_key == "krw=x"


def test_macro_brief_llm_output_is_validated_and_role_pinned() -> None:
    snapshot = make_snapshot("macro-brief")
    llm = FakeLLM(
        [
            {
                "analyst_id": "macro_analyst",
                "round_index": 0,
                "thesis": "Macro summary",
                "evidence_refs": ["spillover-rates"],
                "accepted_critic_points": ["Rates matter"],
                "unresolved_risks": ["Fed surprise"],
                "revision_notes": ["Duration risk"],
            }
        ]
    )

    brief = build_macro_brief_with_llm(snapshot, llm)

    assert brief.analyst_id is RoleId.MACRO_ANALYST
    assert "spillover-rates" in brief.evidence_refs


def test_macro_brief_normalizes_unknown_evidence_ref() -> None:
    snapshot = make_snapshot("bad-ref")
    llm = FakeLLM(
        [
            {
                "analyst_id": "macro_analyst",
                "round_index": 0,
                "thesis": "Macro summary",
                "evidence_refs": ["not-in-snapshot"],
                "accepted_critic_points": [],
                "unresolved_risks": [],
                "revision_notes": [],
            }
        ]
    )

    brief = build_macro_brief_with_llm(snapshot, llm)

    assert brief.evidence_refs
    assert "not-in-snapshot" not in brief.evidence_refs


def test_final_report_uses_provider_metadata_and_schema() -> None:
    snapshot = make_snapshot("final-report")
    macro = AnalystBrief(
        analyst_id=RoleId.MACRO_ANALYST,
        summary="Macro",
        evidence_refs=["spillover-rates"],
    )
    geo = AnalystBrief(
        analyst_id=RoleId.GEOPOLITICAL_ANALYST,
        summary="Geo",
        evidence_refs=["spillover-usd"],
    )
    critic = CriticReview(summary="Critic", evidence_refs=["spillover-rates"])
    llm = FakeLLM(
        [
            {
                "session_id": "wrong",
                "title": "시장 이슈 리포트",
                "executive_summary": "요약",
                "macro_section": "매크로",
                "geopolitical_section": "지정학",
                "critic_section": "비판",
                "market_implications": ["주식"],
                "top_risks": ["리스크"],
                "watch_items": ["지표"],
                "evidence_refs": ["spillover-rates"],
                "generation_mode": "llm_debate",
                "provider": None,
                "model": None,
            }
        ]
    )

    report = build_final_report_with_llm(snapshot, macro, geo, critic, llm)

    assert report.session_id == "final-report"
    assert report.generation_mode == "llm_debate"
    assert report.provider == "fake-provider"
    assert report.model == "fake-model"


def test_iterative_debate_stops_when_critic_has_no_blocking_challenges() -> None:
    snapshot = make_snapshot("iterative-clean")
    factory = FakeLLMFactory(
        [
            FakeLLM([_view_payload("macro_analyst", 0, "Macro", ["spillover-rates"])]),
            FakeLLM([_view_payload("geopolitical_analyst", 0, "Geo", ["spillover-usd"])]),
            FakeLLM([_critic_payload(False)]),
            FakeLLM([_report_payload("iterative-clean")]),
        ]
    )

    result = run_iterative_debate(snapshot, factory, max_rounds=3)

    assert result.stopped_reason == "critic_clean"
    assert result.final_round_index == 0
    assert len(result.critic_reviews) == 1
    assert result.final_report.generation_mode == "llm_debate"


def test_iterative_debate_revises_until_max_rounds() -> None:
    snapshot = make_snapshot("iterative-max")
    factory = FakeLLMFactory(
        [
            FakeLLM([_view_payload("macro_analyst", 0, "Macro 0", ["spillover-rates"])]),
            FakeLLM([_view_payload("geopolitical_analyst", 0, "Geo 0", ["spillover-usd"])]),
            FakeLLM([_critic_payload(True)]),
            FakeLLM([_view_payload("macro_analyst", 1, "Macro 1", ["spillover-rates"])]),
            FakeLLM([_view_payload("geopolitical_analyst", 1, "Geo 1", ["spillover-usd"])]),
            FakeLLM([_critic_payload(True)]),
            FakeLLM([_report_payload("iterative-max")]),
        ]
    )

    result = run_iterative_debate(snapshot, factory, max_rounds=2)

    assert result.stopped_reason == "max_rounds_reached"
    assert result.final_round_index == 1
    assert len(result.macro_views) == 2
    assert len(result.critic_reviews) == 2


def test_initial_macro_and_geopolitical_views_run_in_parallel() -> None:
    snapshot = make_snapshot("iterative-parallel")
    factory = FakeLLMFactory(
        [
            SharedFakeLLM(
                [_view_payload("macro_analyst", 0, "Macro", ["spillover-rates"])],
                delay=0.15,
            ),
            SharedFakeLLM(
                [_view_payload("geopolitical_analyst", 0, "Geo", ["spillover-usd"])],
                delay=0.15,
            ),
            FakeLLM([_critic_payload(False)]),
            FakeLLM([_report_payload("iterative-parallel")]),
        ]
    )

    started = time.perf_counter()
    run_iterative_debate(snapshot, factory, max_rounds=1)
    elapsed = time.perf_counter() - started

    assert elapsed < 0.55


def _view_payload(
    analyst_id: str,
    round_index: int,
    thesis: str,
    evidence_refs: list[str],
) -> dict[str, object]:
    return {
        "analyst_id": analyst_id,
        "round_index": round_index,
        "thesis": thesis,
        "evidence_refs": evidence_refs,
        "accepted_critic_points": ["accepted"],
        "unresolved_risks": ["risk"],
        "revision_notes": ["note"],
    }


def _critic_payload(has_blocking_challenges: bool) -> dict[str, object]:
    return {
        "summary": "Critic",
        "accepted_points": ["accepted"],
        "challenged_points": ["challenge"],
        "missing_evidence": [],
        "evidence_refs": ["spillover-rates"],
        "has_blocking_challenges": has_blocking_challenges,
        "macro_required_updates": ["tighten macro"] if has_blocking_challenges else [],
        "geopolitical_required_updates": (
            ["tighten geo"] if has_blocking_challenges else []
        ),
        "blocking_challenges": ["blocking"] if has_blocking_challenges else [],
        "non_blocking_notes": [],
    }


def _report_payload(session_id: str) -> dict[str, object]:
    return {
        "session_id": session_id,
        "title": "Final",
        "executive_summary": "Summary",
        "macro_section": "Macro",
        "geopolitical_section": "Geo",
        "critic_section": "Critic",
        "market_implications": ["Implication"],
        "top_risks": ["Risk"],
        "watch_items": ["Watch"],
        "evidence_refs": ["spillover-rates"],
        "generation_mode": "llm_debate",
        "provider": None,
        "model": None,
    }
