from __future__ import annotations

import json
from datetime import UTC, datetime

from warroom.agents.arbiter import build_verdicts, build_verdicts_with_llm
from warroom.agents.attack import build_attacks, build_attacks_with_llm
from warroom.agents.macro_regime_analyst import build_regime_brief, build_regime_brief_with_llm
from warroom.agents.moderator import select_challenges
from warroom.agents.opening import (
    build_all_opening_claims,
    build_opening_claims,
    build_opening_claims_with_llm,
)
from warroom.agents.portfolio_manager import (
    build_house_view,
    build_house_view_with_llm,
    build_pm_challenger_pass,
)
from warroom.agents.rebuttal import build_rebuttals, build_rebuttals_with_llm
from warroom.agents.risk_manager import build_risk_review, build_risk_review_with_llm
from warroom.models.enums import (
    ClaimAction,
    CountryScope,
    EvidenceCategory,
    PacketBucket,
    RoleId,
    SpilloverChannel,
    VerdictOutcome,
)
from warroom.models.evidence import Evidence
from warroom.models.session import Packet, PacketCoverage, PacketSufficiency, Snapshot

BASE_TIME = datetime(2026, 4, 10, tzinfo=UTC)


def make_evidence(
    evidence_id: str,
    *,
    bucket: PacketBucket,
    country_scope: CountryScope,
    title: str,
    importance_score: float,
    spillover_channels: list[SpilloverChannel] | None = None,
) -> Evidence:
    return Evidence(
        evidence_id=evidence_id,
        semantic_key=evidence_id,
        provider="fixture",
        source_family="fixture",
        category=EvidenceCategory.MACRO_SERIES,
        country_scope=country_scope,
        title=title,
        summary=f"{title} summary",
        observed_at=BASE_TIME,
        source_url=f"https://example.com/{evidence_id}",
        packet_targets=[bucket],
        spillover_channels=spillover_channels or [],
        source_quality_score=0.8,
        importance_score=importance_score,
    )


def make_snapshot() -> Snapshot:
    evidence_items = [
        make_evidence(
            "us-rates",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. rates evidence",
            importance_score=0.91,
        ),
        make_evidence(
            "us-dollar",
            bucket=PacketBucket.US,
            country_scope=CountryScope.US,
            title="U.S. dollar evidence",
            importance_score=0.89,
        ),
        make_evidence(
            "kr-exports",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea exports evidence",
            importance_score=0.87,
        ),
        make_evidence(
            "kr-fx",
            bucket=PacketBucket.KR,
            country_scope=CountryScope.KR,
            title="Korea FX evidence",
            importance_score=0.86,
        ),
        make_evidence(
            "spillover-rates",
            bucket=PacketBucket.GLOBAL_SPILLOVER,
            country_scope=CountryScope.GLOBAL,
            title="Rates spillover evidence",
            importance_score=0.88,
            spillover_channels=[SpilloverChannel.RATES],
        ),
        make_evidence(
            "spillover-usd",
            bucket=PacketBucket.GLOBAL_SPILLOVER,
            country_scope=CountryScope.GLOBAL,
            title="USD spillover evidence",
            importance_score=0.85,
            spillover_channels=[SpilloverChannel.USD],
        ),
    ]
    packets = [
        Packet(
            packet_id=f"snapshot-1:{bucket.value}",
            session_id="session-1",
            snapshot_id="snapshot-1",
            bucket=bucket,
            evidence_ids=[
                item.evidence_id for item in evidence_items if bucket in item.packet_targets
            ],
            generated_at=BASE_TIME,
        )
        for bucket in PacketBucket
    ]
    sufficiency = {
        bucket: PacketSufficiency(
            bucket=bucket,
            is_sufficient=True,
            coverage=PacketCoverage(
                official_or_release_items=2,
                market_proxy_items=0,
                total_items=2,
                spillover_channels=[SpilloverChannel.RATES.value, SpilloverChannel.USD.value],
                required_series_present=[],
            ),
        )
        for bucket in PacketBucket
    }
    return Snapshot(
        snapshot_id="snapshot-1",
        session_id="session-1",
        built_at=BASE_TIME,
        evidence_items=evidence_items,
        packets=packets,
        packet_sufficiency=sufficiency,
    )


def test_regime_brief_is_read_only_and_ref_linked() -> None:
    brief = build_regime_brief(make_snapshot())

    assert brief.session_id == "session-1"
    assert brief.evidence_ids
    assert "U.S. rates" in brief.spillover_summary


def test_regime_brief_can_be_generated_via_llm_with_snapshot_refs() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls: list[tuple[str, str | None]] = []

        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            self.calls.append((prompt, system_instruction))
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM regime summary based on frozen evidence.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": (
                                "Rates and exports are the main spillover channels."
                            ),
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    brief = build_regime_brief_with_llm(make_snapshot(), client)

    assert brief.session_id == "session-1"
    assert brief.evidence_ids == ["us-rates", "kr-exports"]
    assert client.calls


def test_opening_claims_are_cited_and_korea_claims_include_spillover() -> None:
    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_opening_claims(snapshot, RoleId.KOREA_EQUITY_MANAGER, brief)

    assert len(claims) == 2
    assert all(len(claim.support_evidence_ids) == 2 for claim in claims)
    assert all(claim.us_spillover_reasoning for claim in claims)
    assert all(claim.required_packets_present for claim in claims)


def test_opening_claims_can_be_generated_via_llm_for_one_manager() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "claims": [
                                {
                                    "claim_id": "placeholder-1",
                                    "session_id": "session-1",
                                    "manager_id": "us_equity_manager",
                                    "country_scope": "us",
                                    "asset_scope": "us_equities",
                                    "thesis": "U.S. equities benefit from easing rate pressure.",
                                    "stance": "bullish",
                                    "confidence": 0.72,
                                    "support_evidence_ids": ["us-rates", "us-dollar"],
                                    "expected_counterarguments": ["Growth may still slow."],
                                    "required_packets_present": True,
                                    "us_spillover_reasoning": None,
                                },
                                {
                                    "claim_id": "placeholder-2",
                                    "session_id": "session-1",
                                    "manager_id": "us_equity_manager",
                                    "country_scope": "us",
                                    "asset_scope": "us_equities",
                                    "thesis": "Dollar stability supports risk assets.",
                                    "stance": "bullish",
                                    "confidence": 0.68,
                                    "support_evidence_ids": ["us-dollar", "spillover-usd"],
                                    "expected_counterarguments": [
                                            "Dollar strength could tighten conditions."
                                        ],
                                    "required_packets_present": True,
                                    "us_spillover_reasoning": None,
                                },
                            ]
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_opening_claims_with_llm(
        snapshot,
        RoleId.US_EQUITY_MANAGER,
        brief,
        FakeLlmClient(),
    )

    assert len(claims) == 2
    assert claims[0].manager_id is RoleId.US_EQUITY_MANAGER
    assert all(len(claim.support_evidence_ids) >= 2 for claim in claims)


def test_moderator_is_deterministic_and_respects_budget_caps() -> None:
    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)

    first = select_challenges(claims, attack_budget=5, per_manager_cap=2)
    second = select_challenges(claims, attack_budget=5, per_manager_cap=2)

    assert first == second
    assert len(first) == 5
    assert sum(1 for item in first if "korea" in item.target_manager_id.value) >= 2
    assert all(item.attacker_manager_id is not item.target_manager_id for item in first)


def test_attack_rebuttal_risk_arbiter_and_pm_outputs_stay_ref_bounded() -> None:
    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=4)
    attacks = build_attacks(assignments, claims, snapshot)
    rebuttals = build_rebuttals(claims, attacks)
    risk_review = build_risk_review(snapshot.session_id, claims, attacks, rebuttals)
    verdicts = build_verdicts(claims, attacks, rebuttals, risk_review)
    challenger_notes = build_pm_challenger_pass(verdicts, risk_review)
    house_view = build_house_view(
        snapshot.session_id,
        claims,
        verdicts,
        risk_review,
        brief,
        challenger_notes,
    )

    snapshot_refs = {item.evidence_id for item in snapshot.evidence_items}
    assert attacks
    assert all(set(attack.evidence_ids).issubset(snapshot_refs) for attack in attacks)
    assert {rebuttal.target_claim_id for rebuttal in rebuttals} == {
        assignment.target_claim_id for assignment in assignments
    }
    assert risk_review.guardrail_notes
    assert len(verdicts) == len(claims)
    assert {verdict.verdict for verdict in verdicts}.issubset(set(VerdictOutcome))
    assert challenger_notes[0].startswith("PM challenger pass")
    assert house_view.session_id == snapshot.session_id
    assert house_view.dissent


def test_attacks_can_be_generated_via_llm() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "attacks": [
                                {
                                    "attack_id": "placeholder",
                                    "attacker_manager_id": "us_growth_tech_manager",
                                    "target_claim_id": "session-1:us_equity_manager:claim-1",
                                    "attack_type": "evidence_challenge",
                                    "attack_text": (
                                        "The evidence does not fully support the thesis."
                                    ),
                                    "evidence_ids": ["us-rates", "us-dollar"],
                                    "severity": 0.6,
                                }
                            ]
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=1)
    attacks = build_attacks_with_llm(assignments, claims, snapshot, FakeLlmClient())

    assert len(attacks) == 1
    assert attacks[0].target_claim_id == assignments[0].target_claim_id
    assert set(attacks[0].evidence_ids).issubset(
        {item.evidence_id for item in snapshot.evidence_items}
    )


def test_rebuttals_can_be_generated_via_llm() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "rebuttals": [
                                {
                                    "rebuttal_id": "placeholder",
                                    "target_claim_id": "session-1:us_equity_manager:claim-1",
                                    "rebuttal_text": "The claim is narrowed but still supported.",
                                    "evidence_ids": ["us-rates", "us-dollar"],
                                    "revised_confidence": 0.6,
                                    "resulting_action": "narrow_scope",
                                    "child_claim_ids": [],
                                }
                            ]
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=1)
    attacks = build_attacks(assignments, claims, snapshot)
    rebuttals = build_rebuttals_with_llm(claims, attacks, FakeLlmClient())

    assert len(rebuttals) == 1
    assert rebuttals[0].target_claim_id == attacks[0].target_claim_id
    assert rebuttals[0].resulting_action is ClaimAction.NARROW_SCOPE


def test_risk_review_can_be_generated_via_llm() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "review_id": "placeholder",
                            "session_id": "session-1",
                            "top_portfolio_risks": ["Risk 1"],
                            "top_breakpoints": ["Breakpoint 1"],
                            "top_correlation_shocks": ["Correlation 1"],
                            "top_liquidity_or_funding_risks": ["Liquidity 1"],
                            "top_policy_surprise_risks": ["Policy 1"],
                            "guardrail_notes": ["Guardrail 1"],
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=1)
    attacks = build_attacks(assignments, claims, snapshot)
    rebuttals = build_rebuttals(claims, attacks)
    review = build_risk_review_with_llm(
        snapshot.session_id,
        claims,
        attacks,
        rebuttals,
        FakeLlmClient(),
    )

    assert review.session_id == snapshot.session_id
    assert review.top_portfolio_risks == ["Risk 1"]


def test_verdicts_can_be_generated_via_llm() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            refs_line = next(
                line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
            )
            refs = [part.strip() for part in refs_line.split(": ", 1)[1].split(",") if part.strip()]
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "verdicts": [
                                {
                                    "verdict_id": "placeholder",
                                    "claim_id": "session-1:us_equity_manager:claim-1",
                                    "verdict": "weakened",
                                    "rationale": "Challenge remains material after rebuttal.",
                                    "evidence_ids": refs[:1],
                                }
                            ]
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=1)
    attacks = build_attacks(assignments, claims, snapshot)
    rebuttals = build_rebuttals(claims, attacks)
    risk_review = build_risk_review(snapshot.session_id, claims, attacks, rebuttals)
    verdicts = build_verdicts_with_llm(
        claims,
        attacks,
        rebuttals,
        risk_review,
        FakeLlmClient(),
    )

    assert len(verdicts) == len(claims)
    assert verdicts[0].verdict is VerdictOutcome.WEAKENED


def test_house_view_can_be_generated_via_llm() -> None:
    class FakeLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier,
            system_instruction=None,
            response_mime_type="application/json",
        ):
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "session_id": "session-1",
                            "us_view": "LLM U.S. view",
                            "kr_view": "LLM Korea view",
                            "spillover_interpretation": "LLM spillover interpretation",
                            "dissent": ["LLM dissent"],
                        }
                    )
                },
            )()

    snapshot = make_snapshot()
    brief = build_regime_brief(snapshot)
    claims = build_all_opening_claims(snapshot, brief)
    assignments = select_challenges(claims, attack_budget=1)
    attacks = build_attacks(assignments, claims, snapshot)
    rebuttals = build_rebuttals(claims, attacks)
    risk_review = build_risk_review(snapshot.session_id, claims, attacks, rebuttals)
    verdicts = build_verdicts(claims, attacks, rebuttals, risk_review)
    challenger_notes = build_pm_challenger_pass(verdicts, risk_review)
    house_view = build_house_view_with_llm(
        snapshot.session_id,
        claims,
        verdicts,
        risk_review,
        brief,
        challenger_notes,
        FakeLlmClient(),
    )

    assert house_view.session_id == snapshot.session_id
    assert house_view.us_view == "LLM U.S. view"
