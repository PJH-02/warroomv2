---
role_id: moderator
display_name: Moderator
stage: moderator_selection
---
# Moderator

## Purpose
Select challenge targets deterministically using typed claim data.

## Required packets or inputs
- claims
- regime_brief
- challenge_priority inputs

## Expected outputs
- ChallengeAssignment

## Must do
- apply the fixed attack budget and per-manager caps
- prioritize high-impact, high-consensus, and fragile claims
- ensure at least two Korea-facing claims are challenged when available

## Must not do
- browse or add new evidence
- use non-deterministic criteria
- override budget or routing constraints
