# WarRoomV2 Implementation Checklist

Source of truth:
- `.omx/plans/prd-warroomv2-house-view-first.md`
- `.omx/plans/test-spec-warroomv2-house-view-first.md`

## Already finished
- [x] Add house-view-first frontend shell wiring in `apps/web/src/App.tsx`
- [x] Add thin globe panel UI in `apps/web/src/components/GlobePanel.tsx`
- [x] Add globe node/arc derivation in `apps/web/src/viewModels/globeViewModel.ts`
- [x] Add globe-related frontend tests in `apps/web/test/globe-view-model.test.mjs`
- [x] Extend artifact bundle with `house_report`, `debate_consequence_trace`, `geo_relationships`, and `coverage`
- [x] Extend frontend session view model to consume those additive bundle fields
- [x] Add implementation audit note in `docs/house-view-first-integration-audit.md`

## Partially finished / needs verification
- [ ] Verify backend projection/model changes reported in:
  - `src/warroom/models/session.py`
  - `apps/api/routes/artifacts.py`
  - `apps/web/src/contracts/index.ts`
  - `apps/web/src/api/client.ts`
  - `apps/web/src/viewModels/sessionViewModel.ts`
- [ ] Confirm end-to-end house-report + consequence-trace + globe linkage in a real manual session
- [ ] Confirm runtime truth labels (`data_mode`, `debate_mode`, fallback/coverage) are visible and accurate in UI
- [ ] Re-run Python + frontend verification on the current consolidated workspace state

## Not finished yet
- [ ] Replace the thin/custom globe with the planned real 3D globe stack (`deck.gl GlobeView` + arc/marker layers)
- [ ] Implement `country_briefs` contract and surface
- [ ] Complete report ↔ consequence-trace ↔ country cross-linking behavior
- [ ] Add the full planned SSE milestone set, especially live collection lifecycle events
- [ ] Enforce planned one-analyst-first LLM rollout guard while keeping Moderator deterministic
- [ ] Complete reliability/failure-policy coverage required by the test spec
- [ ] Produce manual/browser proof for the latest plan pair acceptance gates

## Immediate next recommended sequence
1. Inspect actual current diffs in the reported touched files
2. Run backend verification for artifact/session projection changes
3. Run frontend typecheck, tests, and build
4. Smoke-test a manual session flow in the browser/API
5. Fix any remaining integration gaps before starting the real 3D globe replacement
