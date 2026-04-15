# Test Spec — AI Analyst War Room MVP

## Status
Production-ready verification contract paired with `prd-ai-analyst-war-room.md`.

## Binding references
- `ai-analyst-war-room-mvp-adopted-decisions-for-codex.md`
- `docs/prd-ai-analyst-war-room.md`
- `docs/SPEC.md`
- `docs/BUILD.md`

This test spec assumes Gate A/B/C are already locked for the current MVP and that runs are manual-trigger only.

## 1. Verification objective
Prove that the MVP delivers one end-to-end observable committee run with:
- locked source behavior,
- manual-trigger session start behavior,
- ordered preprocessing,
- frozen snapshot semantics,
- ref-based typed artifacts,
- bounded debate with two distinct critic passes,
- a frozen evidence snapshot,
- local persistence,
- SSE progress visibility,
- and the five required MVP UI panels.

## 2. Verification principles
- Verify the adopted contract, not a looser alternative.
- Prefer deterministic fixtures and mocks for automated tests.
- Treat provenance consistency between storage and UI as a release blocker.
- Treat fallback-path misuse as a release blocker.
- Keep verification layered: unit -> integration -> API/SSE -> frontend -> manual acceptance.

## 3. Test environments and fixtures
### Automated tests
- all upstream data sources mocked or fixture-backed
- market-proxy fixture path available for deterministic tests
- translation success/failure scenarios represented by fixtures
- no automated test should rely on live upstream availability

### Manual acceptance run
One manual or scripted demo run may use either:
- mocked end-to-end fixtures, or
- a controlled live-ish run if dependencies are available and stable

The acceptance artifact set must still be preserved locally.

## 4. Verification layers

### 4.1 Unit tests
Validate domain contracts in isolation:
- enums and canonical values
- `Evidence`, `Snapshot`, `Packet`, `DebateMessage`, and other artifact models
- preprocessing helpers: normalize / translate / dedupe / score
- packet sufficiency logic
- deterministic moderator logic
- validators and structured-output guardrails
- derived-artifact helpers such as Debate Trace / Claim Survival / Delta

### 4.2 Integration tests
Validate multi-module behavior:
- FRED / ECOS / KOSIS / GDELT collectors with mocked responses
- isolated Naver fallback behavior
- market-proxy default path and CSV fallback
- snapshot builder
- packet builder and routing
- workflow/session runner
- storage round-trip for session and artifact persistence
- artifact/UI DTO shaping where backend contracts exist

### 4.3 API / SSE tests
Validate the web-facing contract:
- session create/start endpoint
- session start is reachable only from explicit user action semantics, not implicit auto-start behavior
- session retrieval endpoint
- artifact retrieval endpoint
- SSE events endpoint
- in-progress stage visibility and completion signaling

### 4.4 Frontend tests
Validate the required MVP panels and drill-down behavior:
- minimal world map renders operational markers/regions only
- full recent-run conversation panel renders turn order and role labels
- `short_data_used_note` is visible per message
- short latest-analysis summary renders from completed run output
- final House View panel renders U.S. view, Korea view, and spillover interpretation
- debate detail drill-down renders typed debate detail without requiring a separate post-MVP workspace
- partial-run inspection works during SSE updates

### 4.5 Manual acceptance
Inspect one completed run and confirm:
- source/fallback policy behaved correctly
- one frozen snapshot exists and was persisted
- packets were built from snapshot refs
- debate order is preserved
- Risk Manager review is visible
- PM challenger pass occurs before final synthesis and remains distinct
- final House View, Dissent, Debate Trace / drill-down, Claim Survival, and Delta are visible or inspectable from MVP surfaces
- UI and persisted artifacts agree

## 5. Requirement-by-requirement test matrix

### 5.1 Source and collection contract
Validate:
- FRED covers required U.S. series keys used in the MVP slice
- ECOS/KOSIS cover required Korea series keys used in the MVP slice
- GDELT is the primary news path
- healthy GDELT coverage does not call Naver fallback
- Naver fallback is isolated and only used on insufficiency/failure conditions
- fallback news normalizes into the same `Evidence` shape as GDELT news
- yfinance default path works when selected
- CSV fallback works for deterministic/degraded mode
- `EWZ` is rejected

### 5.1b Manual-trigger contract
Validate:
- no run starts on initial page load, refresh, hydration, or passive polling
- starting a run requires an explicit user action routed through the session start contract
- SSE/events for a run do not appear before the explicit start action

### 5.2 Preprocessing contract
Validate:
- sequence is exactly `collect -> normalize metadata -> translate -> dedupe -> score -> snapshot -> packets`
- translation occurs once during snapshot build
- translation failures remain auditable but do not enter packets
- news scoring is deterministic and auditable in code
- snapshot freeze occurs before debate starts
- no debate stage re-fetches or re-translates evidence after freeze

### 5.3 Packet and routing contract
Validate:
- required packet buckets exist: `US_PACKET`, `KR_PACKET`, `GLOBAL_SPILLOVER_PACKET`
- packet contract is ref-based, not embedded-evidence based
- Korea routing includes Korea + U.S. + spillover context
- Korea routing includes at least one U.S. rates item and one USD item
- packet sufficiency failure blocks debate startup

### 5.4 Debate and artifact contract
Validate:
- canonical role roster exists
- Macro Regime Analyst is pre-read only
- Moderator is deterministic/rule-based
- Arbiter does not invent new evidence
- bounded rounds are enforced
- debate artifacts remain typed and ref-linked
- each `DebateMessage` carries `evidence_refs[]` and `short_data_used_note`
- Risk Manager pass exists
- PM challenger pass exists and is distinct from final synthesis
- final House View is built from the debate record, regime brief, and delta context

### 5.5 API / persistence contract
Validate:
- session metadata persists in SQLite
- typed artifacts persist locally and reload cleanly
- artifact retrieval preserves refs and ordering
- SSE stream exposes required progress milestones
- resumed/inspected state remains consistent with persisted artifacts

### 5.6 Frontend contract
Validate:
- all five required MVP panels render
- debate appears before summary in the information hierarchy
- pre-read is visually distinct from debate rounds
- unresolved disputes and dissent remain visible
- Korea outputs explicitly show U.S. -> Korea spillover
- map scope stays minimal and does not grow into a geo-analytics surface
- drill-down from final/debate views to typed artifacts or evidence refs is possible

## 6. Failure conditions
Fail the MVP slice if any of the following occur:
- Gate A/B/C behavior drifts from the adopted decisions
- a run auto-starts without explicit user action
- live or fixture source handling violates the locked fallback policy
- snapshot freeze is missing or occurs after debate starts
- packets embed canonical evidence copies instead of refs
- packet sufficiency is ignored and debate starts anyway
- Arbiter invents new evidence
- PM challenger pass is merged into final synthesis with no distinct challenge step
- conversation loses order, role labels, evidence refs, or `short_data_used_note`
- any required MVP panel is missing
- UI and stored artifacts disagree on session outputs
- Korea-facing outputs omit explicit U.S. -> Korea spillover
- implementation introduces prohibited speculative abstractions that are not justified by BUILD

## 7. Evidence to collect during implementation
- lint output
- typecheck output
- unit/integration/frontend/API test output
- one end-to-end run artifact set
- screenshots or captured UI evidence for the five MVP panels
- notes confirming source-path behavior and critic-pass separation

## 8. Suggested verification commands
Use the smallest relevant commands as implementation lands, then the full project gate before completion.

Expected categories:
- Python lint/typecheck/tests
- web typecheck/tests
- targeted integration/API/SSE tests
- one end-to-end session verification command or manual run checklist

Exact commands should be finalized with the implementation scaffold, but completion requires the repo-standard lint/typecheck/test set plus the targeted acceptance checks above.

## 9. Exit criteria
### Planning is execution-ready when
1. the PRD and this test spec both reflect the adopted-decisions file,
2. Gate A/B/C are treated as locked,
3. the requirement/test mapping above is intact,
4. no candidate-only language remains that reopens settled MVP choices.

### Implementation is complete when
1. all planned verification layers pass,
2. the five MVP panels are visible and operational,
3. typed artifacts remain consistent with UI and persistence,
4. one end-to-end run proves the locked source/manual-trigger/preprocessing/debate contracts,
5. zero known acceptance-criterion violations remain.


C1 + P1 remains the required persisted contract.

PM challenger pass occurs before final House View synthesis.
