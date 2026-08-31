from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

from warroom.graph.workflow import phase_sequence, run_committee_workflow
from warroom.models.enums import (
    CountryScope,
    DebateMode,
    EvidenceCategory,
    PacketBucket,
    RuntimePhase,
    SessionStatus,
    SpilloverChannel,
    VerdictOutcome,
)
from warroom.models.evidence import Evidence
from warroom.models.session import Packet, PacketCoverage, PacketSufficiency, Snapshot
from warroom.services.session_runner import run_session_from_snapshot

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
    return Snapshot(
        snapshot_id="snapshot-1",
        session_id="session-1",
        built_at=BASE_TIME,
        evidence_items=evidence_items,
        packets=[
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
        ],
        packet_sufficiency={
            bucket: PacketSufficiency(
                bucket=bucket,
                is_sufficient=True,
                coverage=PacketCoverage(
                    official_or_release_items=2,
                    market_proxy_items=0,
                    total_items=2,
                    spillover_channels=[
                        SpilloverChannel.RATES.value,
                        SpilloverChannel.USD.value,
                    ],
                    required_series_present=[],
                ),
            )
            for bucket in PacketBucket
        },
    )


def test_workflow_runs_from_snapshot_to_house_view_with_derived_artifacts() -> None:
    result = run_committee_workflow(make_snapshot(), attack_budget=4, started_at=BASE_TIME)

    assert result.state.session is not None
    assert result.state.session.status is SessionStatus.COMPLETED
    assert result.state.house_view is not None
    assert "U.S. base case" in result.house_view.us_view
    assert "Korea base case" in result.house_view.kr_view
    assert "spillover" in result.house_view.spillover_interpretation.lower()
    assert len(result.claim_survival) == len(result.state.claims)
    assert {item.verdict for item in result.claim_survival}.issubset(
        {VerdictOutcome.ACCEPTED, VerdictOutcome.WEAKENED}
    )

    turns = result.debate_trace.messages
    assert [message.turn_index for message in turns] == list(range(len(turns)))
    assert all(message.short_data_used_note for message in turns)
    assert RuntimePhase.MACRO_PRE_READ in phase_sequence(result)
    assert RuntimePhase.PM_CHALLENGER_PASS in phase_sequence(result)
    assert phase_sequence(result).index(RuntimePhase.PM_CHALLENGER_PASS) < phase_sequence(
        result
    ).index(RuntimePhase.PM_SYNTHESIS)


def test_workflow_emits_phase_progress_callbacks_in_order() -> None:
    progress_events: list[tuple[str, str, str]] = []

    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=4,
        started_at=BASE_TIME,
        progress_callback=lambda event_type, round_name, message: progress_events.append(
            (event_type, round_name, message)
        ),
    )

    assert result.state.session is not None
    assert [event[0] for event in progress_events] == [
        "session_started",
        "snapshot_built",
        "regime_brief_completed",
        "openings_completed",
        "challenge_assignments_completed",
        "attacks_completed",
        "rebuttals_completed",
        "risk_review_completed",
        "verdicts_completed",
        "house_view_completed",
    ]
    assert progress_events[-1][1] == "pm_synthesis"


def test_workflow_can_use_llm_for_regime_brief_openings_attacks_and_rebuttals() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls = 0

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            self.calls += 1
            if "Surviving claim ids:" in prompt:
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
            if "Claim evidence refs: " in prompt:
                refs_line = next(
                    line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
                )
                refs = [
                    part.strip()
                    for part in refs_line.split(": ", 1)[1].split(",")
                    if part.strip()
                ]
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
                                        "rationale": "LLM verdict rationale",
                                        "evidence_ids": refs[:1],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "RiskReview" in prompt:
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
            if "RebuttalList" in prompt:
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
                                        "rebuttal_text": "LLM rebuttal text",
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
            if "AttackList" in prompt:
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
                                        "attack_text": "LLM attack text",
                                        "evidence_ids": ["us-rates", "us-dollar"],
                                        "severity": 0.6,
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "ClaimList" in prompt:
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
                                        "thesis": "LLM claim 1",
                                        "stance": "bullish",
                                        "confidence": 0.7,
                                        "support_evidence_ids": ["us-rates", "us-dollar"],
                                        "expected_counterarguments": ["Counter 1"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                    {
                                        "claim_id": "placeholder-2",
                                        "session_id": "session-1",
                                        "manager_id": "us_equity_manager",
                                        "country_scope": "us",
                                        "asset_scope": "us_equities",
                                        "thesis": "LLM claim 2",
                                        "stance": "bullish",
                                        "confidence": 0.65,
                                        "support_evidence_ids": ["us-dollar", "spillover-usd"],
                                        "expected_counterarguments": ["Counter 2"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                ]
                            }
                        )
                    },
                )()
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM-generated regime brief.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and exports spill over into Korea.",
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
        llm_rollout_stage="full",
    )

    assert client.calls > 3
    assert result.state.rebuttals
    assert result.state.rebuttals[0].rebuttal_text == "LLM rebuttal text"
    assert result.state.risk_review is not None
    assert result.state.risk_review.top_portfolio_risks == ["Risk 1"]


def test_workflow_can_use_llm_through_risk_review() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls = 0

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            self.calls += 1
            if "Surviving claim ids:" in prompt:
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
            if "Claim evidence refs: " in prompt:
                refs_line = next(
                    line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
                )
                refs = [
                    part.strip()
                    for part in refs_line.split(": ", 1)[1].split(",")
                    if part.strip()
                ]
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
                                        "rationale": "LLM verdict rationale",
                                        "evidence_ids": refs[:1],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "RiskReview" in prompt:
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
            if "RebuttalList" in prompt:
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
                                        "rebuttal_text": "LLM rebuttal text",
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
            if "AttackList" in prompt:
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
                                        "attack_text": "LLM attack text",
                                        "evidence_ids": ["us-rates", "us-dollar"],
                                        "severity": 0.6,
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "ClaimList" in prompt:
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
                                        "thesis": "LLM claim 1",
                                        "stance": "bullish",
                                        "confidence": 0.7,
                                        "support_evidence_ids": ["us-rates", "us-dollar"],
                                        "expected_counterarguments": ["Counter 1"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                    {
                                        "claim_id": "placeholder-2",
                                        "session_id": "session-1",
                                        "manager_id": "us_equity_manager",
                                        "country_scope": "us",
                                        "asset_scope": "us_equities",
                                        "thesis": "LLM claim 2",
                                        "stance": "bullish",
                                        "confidence": 0.65,
                                        "support_evidence_ids": ["us-dollar", "spillover-usd"],
                                        "expected_counterarguments": ["Counter 2"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                ]
                            }
                        )
                    },
                )()
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM-generated regime brief.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and exports spill over into Korea.",
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
        llm_rollout_stage="full",
    )

    assert client.calls > 4
    assert result.state.risk_review is not None
    assert result.state.risk_review.top_portfolio_risks == ["Risk 1"]


def test_workflow_can_use_llm_through_arbiter() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls = 0

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            self.calls += 1
            if "Surviving claim ids:" in prompt:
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
            if "Claim evidence refs: " in prompt:
                refs_line = next(
                    line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
                )
                refs = [
                    part.strip()
                    for part in refs_line.split(": ", 1)[1].split(",")
                    if part.strip()
                ]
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
                                        "rationale": "LLM verdict rationale",
                                        "evidence_ids": refs[:1],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "RiskReview" in prompt:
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
            if "RebuttalList" in prompt:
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
                                        "rebuttal_text": "LLM rebuttal text",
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
            if "AttackList" in prompt:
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
                                        "attack_text": "LLM attack text",
                                        "evidence_ids": ["us-rates", "us-dollar"],
                                        "severity": 0.6,
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "ClaimList" in prompt:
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
                                        "thesis": "LLM claim 1",
                                        "stance": "bullish",
                                        "confidence": 0.7,
                                        "support_evidence_ids": ["us-rates", "us-dollar"],
                                        "expected_counterarguments": ["Counter 1"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                    {
                                        "claim_id": "placeholder-2",
                                        "session_id": "session-1",
                                        "manager_id": "us_equity_manager",
                                        "country_scope": "us",
                                        "asset_scope": "us_equities",
                                        "thesis": "LLM claim 2",
                                        "stance": "bullish",
                                        "confidence": 0.65,
                                        "support_evidence_ids": ["us-dollar", "spillover-usd"],
                                        "expected_counterarguments": ["Counter 2"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                ]
                            }
                        )
                    },
                )()
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM-generated regime brief.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and exports spill over into Korea.",
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
        llm_rollout_stage="full",
    )

    assert client.calls > 5
    assert result.state.verdicts
    assert result.state.verdicts[0].rationale == "LLM verdict rationale"


def test_workflow_can_use_llm_through_pm_synthesis() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls = 0
            self.pm_prompt = ""

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            self.calls += 1
            if "Surviving claim ids:" in prompt:
                self.pm_prompt = prompt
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
            if "Claim evidence refs: " in prompt:
                refs_line = next(
                    line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
                )
                refs = [
                    part.strip()
                    for part in refs_line.split(": ", 1)[1].split(",")
                    if part.strip()
                ]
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
                                        "rationale": "LLM verdict rationale",
                                        "evidence_ids": refs[:1],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "RiskReview" in prompt:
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
            if "RebuttalList" in prompt:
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
                                        "rebuttal_text": "LLM rebuttal text",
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
            if "AttackList" in prompt:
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
                                        "attack_text": "LLM attack text",
                                        "evidence_ids": ["us-rates", "us-dollar"],
                                        "severity": 0.6,
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "ClaimList" in prompt:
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
                                        "thesis": "LLM claim 1",
                                        "stance": "bullish",
                                        "confidence": 0.7,
                                        "support_evidence_ids": ["us-rates", "us-dollar"],
                                        "expected_counterarguments": ["Counter 1"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                    {
                                        "claim_id": "placeholder-2",
                                        "session_id": "session-1",
                                        "manager_id": "us_equity_manager",
                                        "country_scope": "us",
                                        "asset_scope": "us_equities",
                                        "thesis": "LLM claim 2",
                                        "stance": "bullish",
                                        "confidence": 0.65,
                                        "support_evidence_ids": ["us-dollar", "spillover-usd"],
                                        "expected_counterarguments": ["Counter 2"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                ]
                            }
                        )
                    },
                )()
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM-generated regime brief.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and exports spill over into Korea.",
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
    )

    assert client.calls > 6
    assert result.state.house_view is not None
    assert "Surviving claim details:" in client.pm_prompt
    assert "thesis: LLM claim 1" in client.pm_prompt
    assert "us-rates: U.S. rates evidence" in client.pm_prompt
    assert "Risk review:" in client.pm_prompt
    assert result.state.house_view.us_view == "LLM U.S. view"


def test_pm_synthesis_prompt_includes_surviving_claim_substance_not_only_ids() -> None:
    class CapturingLlmClient:
        def __init__(self) -> None:
            self.pm_synthesis_prompt = ""

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            if "Return JSON only for the HouseView schema" in prompt:
                self.pm_synthesis_prompt = prompt
                return type(
                    "Resp",
                    (),
                    {
                        "text": json.dumps(
                            {
                                "session_id": "session-1",
                                "us_view": "LLM PM view cites the rates repricing thesis.",
                                "kr_view": "LLM PM view cites the KRW export-margin thesis.",
                                "spillover_interpretation": (
                                    "Rates and USD evidence connect the claims."
                                ),
                                "dissent": ["Preserve challenger dissent."],
                            }
                        )
                    },
                )()
            if "Claim evidence refs: " in prompt:
                refs_line = next(
                    line for line in prompt.splitlines() if line.startswith("Claim evidence refs: ")
                )
                refs = [
                    part.strip()
                    for part in refs_line.split(": ", 1)[1].split(",")
                    if part.strip()
                ]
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
                                        "verdict": "accepted",
                                        "rationale": "Rates repricing thesis remains supported.",
                                        "evidence_ids": refs[:1],
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "RiskReview" in prompt:
                return type(
                    "Resp",
                    (),
                    {
                        "text": json.dumps(
                            {
                                "review_id": "placeholder",
                                "session_id": "session-1",
                                "top_portfolio_risks": ["USD shock"],
                                "top_breakpoints": ["Treasury repricing accelerates"],
                                "top_correlation_shocks": ["Equity/rates correlation flips"],
                                "top_liquidity_or_funding_risks": ["KRW funding basis widens"],
                                "top_policy_surprise_risks": ["Fed reprices terminal rate"],
                                "guardrail_notes": ["Use frozen evidence only."],
                            }
                        )
                    },
                )()
            if "RebuttalList" in prompt:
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
                                        "rebuttal_text": (
                                            "USD evidence narrows but does not erase the thesis."
                                        ),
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
            if "AttackList" in prompt:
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
                                            "Dollar evidence could undermine rates thesis sizing."
                                        ),
                                        "evidence_ids": ["us-rates", "us-dollar"],
                                        "severity": 0.6,
                                    }
                                ]
                            }
                        )
                    },
                )()
            if "ClaimList" in prompt:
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
                                        "thesis": (
                                            "Treasury repricing supports quality growth leadership"
                                        ),
                                        "stance": "bullish",
                                        "confidence": 0.7,
                                        "support_evidence_ids": ["us-rates", "us-dollar"],
                                        "expected_counterarguments": [
                                            "USD shock could tighten conditions"
                                        ],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": None,
                                    },
                                    {
                                        "claim_id": "placeholder-2",
                                        "session_id": "session-1",
                                        "manager_id": "korea_rates_fx_manager",
                                        "country_scope": "kr",
                                        "asset_scope": "kr_fx",
                                        "thesis": (
                                            "Korea export margins are vulnerable "
                                            "to KRW dollar spillover"
                                        ),
                                        "stance": "bearish",
                                        "confidence": 0.65,
                                        "support_evidence_ids": ["kr-fx", "spillover-usd"],
                                        "expected_counterarguments": ["Exports may offset FX drag"],
                                        "required_packets_present": True,
                                        "us_spillover_reasoning": (
                                            "USD pressure transmits into KRW funding."
                                        ),
                                    },
                                ]
                            }
                        )
                    },
                )()
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "Regime brief names rates, exports, and USD evidence.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and USD spill into Korea FX.",
                        }
                    )
                },
            )()

    client = CapturingLlmClient()
    run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
        llm_rollout_stage="full",
    )

    prompt = client.pm_synthesis_prompt
    assert "Surviving claim ids:" in prompt
    assert "Treasury repricing supports quality growth leadership" in prompt
    assert "Korea export margins are vulnerable to KRW dollar spillover" in prompt
    assert "us-rates" in prompt
    assert "spillover-usd" in prompt
    assert "USD shock could tighten conditions" in prompt

def test_workflow_explicit_one_analyst_llm_rollout_limits_llm_to_regime_brief() -> None:
    class FakeLlmClient:
        def __init__(self) -> None:
            self.calls = 0

        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = "application/json",
        ) -> object:
            self.calls += 1
            return type(
                "Resp",
                (),
                {
                    "text": json.dumps(
                        {
                            "brief_id": "session-1:regime-brief",
                            "session_id": "session-1",
                            "summary": "LLM-generated regime brief.",
                            "regime_label": "cross-market macro transition",
                            "key_drivers": ["U.S. rates evidence", "Korea exports evidence"],
                            "evidence_ids": ["us-rates", "kr-exports"],
                            "spillover_summary": "Rates and exports spill over into Korea.",
                        }
                    )
                },
            )()

    client = FakeLlmClient()
    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=client,
        llm_rollout_stage="one_analyst",
    )

    assert client.calls == 1
    assert result.state.session is not None
    assert result.state.session.metadata["moderator_mode"] == "deterministic"
    assert result.state.session.metadata["llm_rollout_stage"] == "one_analyst"
    assert result.state.session.metadata["llm_active_stages"] == ["regime_brief"]


def test_session_runner_returns_complete_session_bundle() -> None:
    result = run_session_from_snapshot(make_snapshot(), attack_budget=4)

    assert result.session.status is SessionStatus.COMPLETED
    assert result.snapshot.snapshot_id == "snapshot-1"
    assert result.house_view == result.state.house_view
    assert result.claim_survival
    assert result.debate_trace.messages[-1].phase is RuntimePhase.PM_SYNTHESIS


def test_workflow_degrades_regime_brief_to_deterministic_fallback_on_llm_timeout() -> None:
    class TimeoutLlmClient:
        def generate_text(
            self,
            prompt: str,
            *,
            tier: Any,
            system_instruction: str | None = None,
            response_mime_type: str = 'application/json',
        ) -> object:
            raise TimeoutError('The read operation timed out')

    events: list[tuple[str, str, str]] = []

    result = run_committee_workflow(
        make_snapshot(),
        attack_budget=1,
        started_at=BASE_TIME,
        debate_mode=DebateMode.LLM,
        llm_client=TimeoutLlmClient(),
        llm_rollout_stage='one_analyst',
        progress_callback=lambda event_type, round_name, message: events.append(
            (event_type, round_name, message)
        ),
    )

    assert result.state.session is not None
    assert result.state.session.status is SessionStatus.COMPLETED
    assert result.state.regime_brief is not None
    assert result.state.regime_brief.regime_label == 'cross-market macro transition'
    metadata = result.state.session.metadata
    assert metadata['llm_regime_brief_contract'] == 'deterministic_fallback_and_continue'
    assert metadata['llm_degraded_stages'] == ['regime_brief']
    failure = metadata['llm_stage_failures']['regime_brief']
    assert failure['reason_code'] == 'timeout'
    assert failure['retryable'] is True
    assert any(event_type == 'regime_brief_degraded' for event_type, _, _ in events)
