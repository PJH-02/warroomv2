"""Derive ordered claim-survival artifacts from arbitration outputs."""

from __future__ import annotations

from warroom.models.claim import Claim
from warroom.models.enums import ClaimAction, VerdictOutcome
from warroom.models.rebuttal import Rebuttal
from warroom.models.session import ClaimSurvival, Verdict


def derive_claim_survival(
    claims: list[Claim],
    verdicts: list[Verdict],
    rebuttals: list[Rebuttal],
) -> list[ClaimSurvival]:
    """Return one survival artifact per claim in stable claim order."""

    verdict_by_claim = {verdict.claim_id: verdict for verdict in verdicts}
    rebuttal_by_claim = {rebuttal.target_claim_id: rebuttal for rebuttal in rebuttals}

    survival: list[ClaimSurvival] = []
    for claim in sorted(claims, key=lambda item: item.claim_id):
        verdict = verdict_by_claim.get(claim.claim_id)
        rebuttal = rebuttal_by_claim.get(claim.claim_id)
        outcome = verdict.verdict if verdict is not None else None
        survival.append(
            ClaimSurvival(
                claim_id=claim.claim_id,
                surviving=outcome in {VerdictOutcome.ACCEPTED, VerdictOutcome.WEAKENED},
                final_action=_final_action(outcome, rebuttal),
                verdict=outcome,
            )
        )
    return survival


def _final_action(
    outcome: VerdictOutcome | None,
    rebuttal: Rebuttal | None,
) -> ClaimAction:
    if rebuttal is not None:
        return rebuttal.resulting_action
    if outcome is VerdictOutcome.ACCEPTED:
        return ClaimAction.KEEP
    if outcome is VerdictOutcome.WEAKENED:
        return ClaimAction.REDUCE_CONFIDENCE
    if outcome is VerdictOutcome.REJECTED:
        return ClaimAction.WITHDRAW
    return ClaimAction.REDUCE_CONFIDENCE
