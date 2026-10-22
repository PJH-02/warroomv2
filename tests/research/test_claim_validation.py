"""S5 claim gate rejects invented references, stale approvals, and missing reviews."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.research.s5_fixtures import review_inputs
from tests.research.test_llm_review import (
    FakeProvider,
    analyst_payload,
    critic_payload,
    execute,
    make_claim,
    make_pipeline,
)
from warroom.research.llm_review import (
    AnalystOutput,
    ClaimDisposition,
    ClaimReview,
    CriticOutput,
    ReviewError,
    RevisionOutput,
    packet_hash_for,
)


def test_unknown_metric_reference_is_rejected_not_repaired(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)
    claim = make_claim(inputs).model_copy(update={"metric_ids": ("metric:invented",)})
    provider = FakeProvider([analyst_payload(claim)])

    with pytest.raises(ReviewError, match="Unknown claim reference"):
        execute(make_pipeline(inputs, provider), inputs, run_id="run:unknown-ref")

    assert len(provider.calls) == 1


def test_same_numeric_value_from_another_entity_is_rejected(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)
    claim = make_claim(inputs).model_copy(update={"entity_id": "OTHER_ENTITY"})
    provider = FakeProvider([analyst_payload(claim)])

    with pytest.raises(ReviewError, match="another entity"):
        execute(make_pipeline(inputs, provider), inputs, run_id="run:wrong-entity")


def test_all_four_critic_errors_remain_in_manifest_even_when_summary_is_short(
    tmp_path: Path,
) -> None:
    inputs = review_inputs(tmp_path)
    base = make_claim(inputs)
    claims = tuple(
        base.model_copy(update={"claim_id": f"claim:{index}", "content": f"claim {index}"})
        for index in range(4)
    )
    analyst = AnalystOutput(
        claims=claims,
        counter_explanations=(),
        missing_data=(),
        watch_conditions=(),
        ordered_blocks=("interpretation",),
    )
    packet_hash = packet_hash_for(inputs[1])
    critic = CriticOutput(
        claim_reviews=tuple(
            ClaimReview(
                claim_id=claim.claim_id,
                content_hash=claim.content_hash,
                packet_hash=packet_hash,
                disposition=ClaimDisposition.UNSUPPORTED,
                reason=f"error {index}",
            )
            for index, claim in enumerate(claims)
        ),
        critical_issues=("summary one", "summary two", "summary three"),
        retained_claim_ids=(),
        counterevidence=(),
        unsupported_claim_ids=tuple(claim.claim_id for claim in claims),
        unresolved_disagreements=(),
    )
    provider = FakeProvider([analyst.model_dump(mode="json"), critic.model_dump(mode="json")])

    result = execute(make_pipeline(inputs, provider), inputs, run_id="run:four-errors")

    assert not result.published_claims
    assert len(result.critic.claim_reviews) == 4


def test_same_claim_id_with_changed_content_invalidates_old_approval(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)
    initial = make_claim(inputs, content="initial content")
    changed = make_claim(inputs, content="changed meaning")
    packet_hash = packet_hash_for(inputs[1])
    stale_review = critic_payload(initial, packet_hash)
    provider = FakeProvider(
        [
            analyst_payload(initial),
            critic_payload(initial, packet_hash, revision=True),
            RevisionOutput(
                resolutions=("changed",),
                claims=(changed,),
                ordered_blocks=("interpretation",),
            ).model_dump(mode="json"),
            stale_review,
        ]
    )

    with pytest.raises(ReviewError, match="meaning changed"):
        execute(make_pipeline(inputs, provider), inputs, run_id="run:stale-approval")


def test_unreviewed_claim_cannot_be_retained(tmp_path: Path) -> None:
    inputs = review_inputs(tmp_path)
    claim = make_claim(inputs)
    packet_hash = packet_hash_for(inputs[1])
    critic = CriticOutput(
        claim_reviews=(
            ClaimReview(
                claim_id=claim.claim_id,
                content_hash=claim.content_hash,
                packet_hash=packet_hash,
                disposition=ClaimDisposition.UNREVIEWED,
                reason="not checked",
            ),
        ),
        critical_issues=(),
        retained_claim_ids=(claim.claim_id,),
        counterevidence=(),
        unsupported_claim_ids=(claim.claim_id,),
        unresolved_disagreements=(),
    )
    provider = FakeProvider([analyst_payload(claim), critic.model_dump(mode="json")])

    with pytest.raises(ReviewError, match="retained an unsupported"):
        execute(make_pipeline(inputs, provider), inputs, run_id="run:unreviewed")
