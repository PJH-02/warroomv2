# Test Spec — WarRoomV2 House-View-First Globe Integration

## Goal
Verify the next implementation slice delivers a trustworthy house-view-first experience with 3D geographic context and artifact-backed traceability.

## Verification Strategy
## Consolidated Foundation Verification
These checks are now part of the primary test spec so future implementation can rely on one active verification pair.

### Foundation invariants
- Mode matrix and fallback policy are documented, implemented, and testable.
- Backend-owned snapshot preparation remains the normal truth path.
- Moderator remains deterministic in the first migration slice.
- At least one LLM-backed analyst role must be proven with evidence-grounded outputs before broader role rollout.
- Failure handling covers collector/provider/runtime degradation explicitly rather than implicitly.

- Unit: payload shaping, view-model derivation, relationship projection helpers
- Integration: prepare/run/artifact routes and backend projection flow
- Frontend integration: rendering of house report, consequence trace, and globe-linked selection state
- Manual/browser: end-to-end manual session with visible truth/coverage signals

## Test Phases
### Gate 0 — Contract and mode correctness
Verify:
- mode matrix exists in code/docs and invalid combinations are rejected or surfaced explicitly
- artifact bundle includes `house_report`, `debate_consequence_trace`, `geo_relationships`, and coverage metadata in the first milestone
- `country_briefs` are either absent by design before Phase 2 or present behind an explicit additive contract flag
- TypeScript contracts match backend response shapes
- legacy bundle loading remains safe or degrades explicitly

### Gate 1 — First-milestone thin globe + house report
Verify:
- primary panel renders final result report
- supporting evidence refs are visible and linked
- debate consequence trace is visible from the report surface
- a thin but real globe renders from backend-provided geo data in the same first milestone
- existing House View fields remain traceable or are intentionally migrated

### Gate 2 — Globe projection enrichment
Verify:
- globe nodes/arcs encode relation type/intensity
- selected node/arc links to evidence refs and trace items
- partial data still renders without misleading completeness
- country briefs attach cleanly once the enrichment phase lands

### Gate 3 — Cross-linking
Verify:
- selecting a report section highlights related debate consequences and countries
- selecting a debate trace item highlights linked evidence and globe entities
- selecting a country opens a brief with top evidence + consequences

### Gate 4 — Runtime truth UX
Verify:
- data mode / debate mode / fallback reason remain visible
- coverage metadata is computed from backend preparation/runtime state and shows partial trusted data honestly
- live-mode failures do not silently fall back to demo
- additive SSE milestones do not break current client event consumption during rollout

### Gate 5 — LLM migration and reliability
Verify:
- Moderator remains deterministic unless requirements explicitly change
- first LLM-backed analyst role emits valid evidence-grounded output in the house-view-first flow
- malformed LLM output, hallucinated citations, provider timeout, partial collector failure, packet insufficiency, rate-limit/budget exhaustion, persistence failure, and SSE disconnect paths are covered

## Concrete Checks
- API tests for `/prepare`, `/run`, and artifact bundle fetch
- frontend tests for `SessionViewModel` and panel rendering
- browser/manual session run from `Start manual session`
- targeted grep/assert that normal path does not revert to frontend fixture snapshots
- smoke verification that `.env.example` is unchanged during the work

## Required Evidence for Completion
1. Passing backend tests for contract additions, projection logic, and mode/fallback policy.
2. Passing frontend tests for house report, consequence trace, globe state, and truth indicators.
3. Manual/browser proof that a run shows report + evidence + trace + globe linkage.
4. Explicit proof that mode/coverage/fallback truth remains visible and no silent demo substitution occurred.
5. Explicit proof that the first LLM-backed analyst role path is real before broader role rollout.
6. Explicit proof that `.env.example` contents were preserved.
