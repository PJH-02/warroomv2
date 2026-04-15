# House-View-First Globe Integration Audit

This note bridges the approved primary plan pair with the current implementation so parallel workers can make changes against the same concrete baseline.

## Source of truth

- Product plan: `.omx/plans/prd-warroomv2-house-view-first.md`
- Test spec: `.omx/plans/test-spec-warroomv2-house-view-first.md`

## Current implementation snapshot

### Frontend

- `apps/web/src/App.tsx` still renders the older debate-first shell.
- `apps/web/src/components/WarRoomPanels.tsx` uses `WorldMapPanel`, which is a region-card grid labeled **Minimal world map**, not a real globe.
- `apps/web/src/viewModels/sessionViewModel.ts` only shapes:
  - `regions`
  - `conversation`
  - `latestAnalysis`
  - `houseView`
  - `claimSurvival`
  - `delta`
- There is no country selection model, no relationship-arc model, and no cross-linking between report sections, debate consequences, and geographic entities.

### Backend/API

- `apps/api/routes/artifacts.py` returns the legacy artifact bundle only:
  - `evidence`
  - `regime_brief`
  - `claims`
  - `challenge_assignments`
  - `attacks`
  - `rebuttals`
  - `risk_review`
  - `verdicts`
  - `claim_survival`
  - `debate_trace`
  - `house_view`
  - `delta`
- The approved additive contracts are not present yet:
  - `house_report`
  - `debate_consequence_trace`
  - `geo_relationships`
  - `country_briefs`
  - top-level `coverage`
- `src/warroom/services/session_preparation.py` already computes packet sufficiency and stores runtime mode/fallback metadata, so backend coverage/truth signals should extend that path rather than creating a frontend-only approximation.
- `src/warroom/services/debate_trace.py` already derives an ordered trace from typed state, which makes it the correct starting point for the future consequence-trace projection.

### Runtime truth and progress events

- `apps/web/src/App.tsx` subscribes to a fixed legacy event list ending with `house_view_completed` and `session_completed`.
- The new plan requires additive milestones such as:
  - `live_collection_started`
  - `live_collection_completed`
  - `snapshot_prepared`
  - `geo_projection_built`
  - `debate_trace_derived`
  - `house_report_built`
- Add new events without breaking the existing client flow during rollout.

## Gap summary against the approved plan

1. **Map surface gap** — the UI has a status grid, not a 3D Earth.
2. **Artifact contract gap** — the frontend cannot render the approved house-view-first narrative because the backend does not yet expose the new additive fields.
3. **Traceability gap** — the current drill-down is message-centric and does not yet model consequence links, affected countries, or report-section traversal.
4. **Coverage presentation gap** — packet sufficiency exists in backend artifacts, but the compact bundle does not yet promote an explicit coverage object for the house-view-first UI.
5. **Progress UX gap** — the event list still reflects the earlier MVP pipeline rather than the new globe/report milestones.

## Recommended implementation order

1. **Backend additive contracts first**
   - Extend Pydantic/session-facing artifact models with optional additive fields.
   - Keep `house_view` and `debate_trace` readable during migration.
2. **Bundle + TypeScript contract alignment**
   - Update `apps/api/routes/artifacts.py` and `apps/web/src/contracts/index.ts` together.
   - Preserve backward compatibility by making new fields optional until the frontend migration lands.
3. **View-model migration**
   - Move the main narrative surface from `houseView` alone to `houseReport + debateConsequenceTrace + coverage`.
   - Keep derived fallbacks explicit rather than silently fabricating missing data.
4. **Thin globe milestone**
   - Replace `WorldMapPanel` with a real globe component once backend `geo_relationships` exists.
   - First milestone should support trusted nodes/arcs and one country-selection path.
5. **Cross-linking and enrichment**
   - Add country drawer, relationship highlighting, and report ↔ trace ↔ globe linkage after the additive contract is stable.

## Review notes for parallel workers

- Prefer extending existing backend-owned truth paths over creating new frontend fixtures.
- Keep `house_view` persisted while the new `house_report` contract is introduced.
- Derive consequence-trace payloads from existing `debate_trace`, claim survival, verdicts, and related typed artifacts rather than inventing a disconnected model.
- Treat `packet_sufficiency`, collector provenance, and session metadata as the source for coverage/fallback messaging.
- Do not modify `.env.example` in this lane.

## Verification targets for this documentation lane

After implementation changes from other workers land, use this checklist to confirm the slice is on-plan:

- artifact bundle exposes additive contract fields without dropping legacy fields too early
- frontend types match backend payloads
- globe UI is backend-driven rather than fixture-driven
- runtime mode/fallback/coverage remain visibly honest
- additive SSE milestones do not break existing event consumption during rollout
