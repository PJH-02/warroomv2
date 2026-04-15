# PRD — WarRoomV2 House-View-First Globe Integration

## Status
Approved primary execution plan. This is the current source of truth for next work.

## Source of Truth
- Deep interview spec: `.omx/specs/deep-interview-warroomv2-frontend-next-steps.md`
- Frontend reference: `README_revised.md`, `front.html`
- Archived foundation reference: `.omx/plans/prd-live-data-ai-debate.md`
- Archived foundation verification reference: `.omx/plans/test-spec-live-data-ai-debate.md`

## RALPLAN-DR Summary
### Principles
1. House view is the product anchor; map and debate surfaces support it.
2. Backend owns runtime truth, frozen evidence, and debate/result artifacts.
3. Phase 1 may ship with partial but trusted live data, never silent demo substitution.
4. Geographic visualization must explain conclusions, not act as decorative chrome.
5. `.env.example` is immutable in this lane: preserve every existing line/value.

### Decision Drivers
1. User priority: phase-1 value is the macro/house result view with evidence + debate-consequence trace.
2. Existing code already has session, artifact, debate trace, and house-view plumbing that should be extended rather than replaced.
3. Current static world map is too weak for the intended geopolitics/macroeconomic narrative; the map must link geography to debate outcomes.

### Viable Options
#### Option A — House-view-first incremental integration on current React/FastAPI stack (**chosen**)
- Extend existing session/artifact APIs and React panels.
- Add GlobeView-based map and relationship overlays after house-view/report contract is defined.
- Pros: aligns with current code, smallest migration risk, preserves existing truth-path work.
- Cons: phase 1 globe may be less visually ambitious than a bespoke 3D engine.

#### Option B — Globe-first replatform around a new dedicated geo experience
- Build the 3D globe as the main app shell first, then fit debate/result views around it.
- Pros: strongest map wow-factor early.
- Cons: conflicts with stated priority, risks delaying trustworthy result UX and API stabilization.

#### Option C — Report-first without real globe in phase 1
- Finish house view + debate trace + live data first, keep current minimal map.
- Pros: fastest path to result transparency.
- Cons: violates requirement that the first meaningful milestone includes a real 3D Earth and country relationship rendering.

Invalidation rationale:
- Option B rejected because it optimizes spectacle over the explicitly prioritized house-view/report outcome.
- Option C rejected because it omits a required phase-1 capability.

## Problem Statement
The repo already supports manual sessions, frozen snapshots, debate traces, and a basic House View UI, but the frontend is still a minimal dashboard rather than the intended product experience. The next plan must converge existing backend truth-path work with a real 3D globe, country relationship rendering, debate trace visibility, and an evidence-rich macro/house result view.

## Users / Jobs To Be Done
- Operator: run one session and quickly understand the final macro stance, why it changed, and what evidence supports it.
- Analyst: inspect which debate turns, countries, and spillover links drove the final house conclusion.
- Reviewer: verify whether the result came from live data vs demo, and whether cited evidence is traceable.

## Consolidated Foundation Requirements
The following foundational runtime-truth requirements are now inherited into this primary plan from the older live-data/AI-debate migration pair so future work can follow one active plan pair.

### Runtime truth and mode policy
- Maintain an explicit mode matrix covering `live+llm`, `live+deterministic`, and `demo+deterministic`.
- Invalid or degraded runtime combinations must surface visible labels and fallback reasons.
- No silent downgrade from requested live/LLM execution into demo behavior.

### Backend-owned snapshot path
- Normal manual execution must continue to follow the backend-owned `create -> prepare -> run -> fetch bundle` flow.
- `SnapshotPreparationService` (or its successor) remains responsible for collector orchestration, packet sufficiency enforcement, provenance capture, and coverage computation.
- Frontend fixture snapshots must not become the normal path again.

### LLM migration constraints
- Moderator remains deterministic in the MVP / first migration slice unless product requirements explicitly change.
- LLM-backed role rollout remains incremental: first prove one analyst role end-to-end with evidence-grounded citations, then expand to additional roles.
- All generated outputs must cite only frozen snapshot evidence refs.

### Reliability and failure policy
- Provider timeouts, partial collector failures, packet insufficiency, malformed LLM output, hallucinated citations, rate-limit/budget exhaustion, persistence failure, and SSE disconnects must have explicit handling and verification.
- Truth, fallback, and coverage signals must remain visible in API, UI, artifacts, and logs throughout rollout.

## Product Requirements
### Phase-1 required experience
1. A real 3D Earth visualization in the React app.
2. Country-to-country relationship arcs and country-level emphasis tied to the current frozen snapshot.
3. A primary macro/house result view that shows:
   - final result report,
   - supporting evidence,
   - debate consequence trace.
4. A debate panel that allows drill-down into the reasoning chain behind the final result.
5. Live-data-backed runs with partial but trusted coverage.
6. Explicit runtime truth labels for data mode / debate mode / fallback state.

### Non-goals
- Full global country/data completeness in phase 1.
- Rewriting the whole app or replacing the current FastAPI/React split.
- Editing `.env.example` content in any destructive way.
- Treating `todo.md` as input to this plan.
- Reviving frontend-posted demo snapshots as the normal execution path.
- Changing Moderator away from deterministic behavior in the first migration slice.

## Chosen Architecture
### Frontend
- Keep React + TypeScript.
- Replace the current `WorldMapPanel` card grid with a globe implementation built on **deck.gl `GlobeView`** with:
  - `GreatCircleLayer` for relationship arcs,
  - `ScatterplotLayer` for country markers sized by evidence/debate weight,
  - interaction state that selects a country and highlights linked evidence + debate items.
- Reorganize the page around a **house-view-first layout**:
  - top-level hero/status bar,
  - primary House Result Report panel,
  - globe panel with relationship overlays,
  - debate consequence timeline / trace,
  - country detail drawer tied to selected globe node/arc.

### Backend/API
- Preserve current `create -> prepare -> run -> artifacts` lifecycle.
- Extend prepared/run artifacts and bundle contracts rather than creating a parallel frontend-only model.
- Add explicit typed payloads for:
  - `house_report` (final report sections, confidence, dissent, allocations/result summary if present),
  - `debate_consequence_trace` (which turns changed/sustained the final view and why),
  - `geo_relationships` (country nodes, arcs, relation type, intensity, linked evidence refs, linked message ids),
  - `country_briefs` (country summary, tags, region, top evidence, top consequences).
- Continue using backend-owned snapshot preparation as the only normal data source.

### Data / Truth model
- Use current live collection pipeline as the first trusted source set (FRED, ECOS, KOSIS, market proxies, GDELT).
- Accept partial trusted data by surfacing coverage metadata in the UI and payloads.
- Coverage is computed on the backend during snapshot preparation from collected evidence + packet sufficiency results, persisted into session metadata and artifact bundle fields, and never inferred only in the frontend.
- No silent downgrade to demo when live/llm is requested.

## API Contract Direction
### Session bundle additions
Add to artifact bundle / contracts:
- `house_report: { title, summary, us_view, kr_view, spillover_interpretation, final_call, confidence, dissent[], evidence_refs[], consequence_ids[] }` where the initial version is derived from existing `house_view` + survival/delta artifacts and only later becomes the primary frontend shape.
- `debate_consequence_trace: { items: [{ id, type, label, summary, message_ids[], claim_ids[], evidence_refs[], affected_countries[] }] }` derived from `debate_trace`, verdicts, and claim survival outputs.
- `geo_relationships: { nodes: [...], arcs: [...] }` as backend-owned projections from frozen snapshot + debate outputs.
- `country_briefs: [{ country_code, country_name, region, summary, tags[], evidence_refs[], consequence_ids[] }]` added after the thin globe milestone.
- `coverage: { countries_covered, packet_status, missing_regions[], last_updated_at }` computed in backend preparation/runtime metadata.

### SSE additions
Emit milestones for:
- live_collection_started/completed
- snapshot_prepared
- geo_projection_built
- debate_trace_derived
- house_report_built
- session_completed/failed

Client compatibility note:
- preserve existing event names consumed by `App.tsx` during rollout, adding new events as additive milestones rather than replacing the current fixed list all at once.

## Implementation Phases
### Phase 0 — Contract merge and UX framing
- Merge deep-interview requirements with the foundational live-data / runtime-truth constraints into this single primary plan pair.
- Define the canonical frontend information architecture, payload schema additions, mode matrix, fallback policy, and migration boundaries.
- Exit gate: approved PRD + test spec + wireframe-level layout contract with one active source of truth.

### Phase 1 — Thin real globe + house report contract
- Extend backend artifacts/models/contracts for `house_report`, `debate_consequence_trace`, and coverage metadata.
- Define artifact evolution explicitly:
  - `house_report` is derived from and eventually supersedes direct UI dependence on `house_view`, while `house_view` remains persisted for compatibility during rollout.
  - `debate_consequence_trace` is derived from `debate_trace` plus claim/verdict survival artifacts, not produced as an unrelated parallel truth model.
  - artifact bundle loading remains backward-compatible by treating new fields as additive/optional until migration is complete.
- Implement a thin but real `geo_relationships` projection with a minimum viable globe: trusted nodes, a constrained set of arcs, and country selection.
- Refactor frontend view-model/builders so the house report becomes the primary narrative surface while the globe is already present in milestone 1.
- Exit gate: current app can render an evidence-backed result report + consequence trace alongside a real interactive globe with trusted minimal nodes/arcs.

### Phase 2 — Globe enrichment and country briefs
- Expand `geo_relationships` density and add `country_briefs` projection from frozen snapshot and debate artifacts.
- Replace the current `WorldMapPanel` fully with deck.gl globe, markers, arcs, and richer selection state.
- Exit gate: globe renders trusted nodes/arcs linked to evidence and debate items with country drill-down.

### Phase 3 — Debate/result cross-linking
- Connect globe selection ↔ debate trace ↔ house report ↔ country drawer.
- Add “why this matters” pathways from final report sections to supporting evidence and impacted countries.
- Exit gate: every major house-view claim can be traversed to trace + evidence + map context.

### Phase 4 — Partial-live-data polish, LLM expansion, and truth UX
- Surface coverage gaps, last-updated timestamps, and fallback reasons in UI.
- Improve empty/error states and manual-run troubleshooting.
- Prove one LLM-backed analyst role end-to-end under the house-view-first experience while keeping Moderator deterministic.
- Exit gate: operator can tell what data is present, what is missing, whether the result is trustworthy, and whether the role path is genuinely live/evidence-grounded.

### Phase 5 — Reliability controls and broader role rollout
- Add explicit timeout, retry, rate-limit/budget, persistence-failure, and SSE-disconnect handling where still missing.
- Expand analyst-role migration only after the first LLM-backed role is verified.
- Exit gate: failure policy exists, is tested, and expanded role rollout does not violate evidence-grounding constraints.

## Files / Modules Likely Touched
### Frontend
- `apps/web/src/App.tsx`
- `apps/web/src/components/WarRoomPanels.tsx`
- `apps/web/src/viewModels/sessionViewModel.ts`
- `apps/web/src/contracts/index.ts`
- `apps/web/src/styles/warroom.css`
- likely new globe/geo components under `apps/web/src/components/`

### Backend
- `apps/api/routes/sessions.py`
- `apps/api/routes/artifacts.py`
- `src/warroom/services/session_preparation.py`
- `src/warroom/services/session_runner.py`
- `src/warroom/services/debate_trace.py`
- `src/warroom/models/session.py`
- possible new geo-projection service/module under `src/warroom/services/`

## Acceptance Criteria
1. Plan chooses a concrete 3D globe stack and ties it to current React code.
2. The first meaningful milestone includes a thin but real 3D globe with trusted minimal nodes/arcs.
3. Plan defines backend-owned payloads for house report, debate consequence trace, globe relationships, and country briefs.
4. Plan explicitly states how new payloads derive from existing `house_view` / `debate_trace` artifacts and remain backward-compatible during rollout.
5. Plan prioritizes macro/house result UX before globe polish.
6. Plan preserves partial-trusted-live-data as acceptable phase-1 scope.
7. Plan explicitly records `.env.example` immutability for this lane.
8. Plan preserves the existing `prepare -> run -> fetch bundle` truth path and extends it rather than bypassing it.
9. Plan includes the mode matrix, fallback policy, first-role LLM migration constraint, and Moderator deterministic rule inside the primary pair.
10. Plan includes explicit reliability/failure-policy coverage for provider failures, packet insufficiency, malformed output, and SSE/runtime issues.

## ADR
### Decision
Adopt a house-view-first incremental plan on the existing React/FastAPI architecture, using deck.gl GlobeView for 3D Earth rendering and extending the current session/artifact flow with result, consequence-trace, and geo-relationship contracts.

### Drivers
- User prioritized result view over globe/debate polish.
- Repo already has working session, snapshot, and debate artifact plumbing.
- README/front.html explicitly call for globe + relationships, but current product gap is result UX integration.

### Alternatives considered
- Globe-first replatform around a new geo shell.
- Report-first without a real globe in phase 1.

### Why chosen
It satisfies all mandatory scope items while minimizing architecture churn and aligning with the user’s forced priority ordering.

### Consequences
- Backend model work must happen before the globe UI is fully meaningful.
- Globe delivery is phase-1 required but should be shaped around report and trace contracts.
- Existing frontend components will be substantially reorganized, though not fully rewritten.

### Follow-ups
- Produce matching test spec.
- If approved for execution, start with contract/model work before globe rendering.

## Available Agent Types Roster
- `planner` — phase decomposition, acceptance criteria, rollout
- `architect` — API shape, data-flow, UI/backend boundary review
- `critic` — plan quality and testability review
- `executor` — implementation
- `test-engineer` — verification strategy and test authoring
- `verifier` — completion evidence and claim validation
- `designer` — layout and interaction refinements
- `debugger` / `build-fixer` — failures during implementation

## Staffing Guidance
### Ralph lane
- Leader: `executor` (high)
- Verification support: `test-engineer` then `verifier`
- Optional focused consult: `designer` for house-view information hierarchy

### Team lane
- Lane 1: `executor` (high) — backend contracts/artifacts/services
- Lane 2: `executor` (high) — frontend house report/debate trace refactor
- Lane 3: `executor` or `designer` (medium/high) — globe rendering and interaction design
- Lane 4: `test-engineer` (medium) — API/UI/integration verification harness
- Final pass: `verifier` (high)

## Launch Hints
- Ralph: `$ralph .omx/plans/prd-warroomv2-house-view-first.md`
- Team: `$team .omx/plans/prd-warroomv2-house-view-first.md`

## Team Verification Path
1. Backend contract tests for new artifact payloads.
2. Frontend component/view-model tests for house report and consequence trace.
3. Browser/manual session verification for prepare/run/artifact flow.
4. Globe interaction checks: selection, arc highlighting, country drawer linkage.
5. Truth UX verification: mode badges, coverage/fallback visibility, no silent demo substitution.
