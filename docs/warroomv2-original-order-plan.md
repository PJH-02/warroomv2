# WarRoomV2 Integrated Original-Order Planning Bundle

This file is a direct integration of the former planning sources that have now been consolidated here:

- `implementation_plan.md`
- `task.md`
- `.omx/plans/prd-warroomv2-original-order-completion.md`
- `.omx/plans/test-spec-warroomv2-original-order-completion.md`

---

## Source: `implementation_plan.md`

Original order requirement (source of truth)

I want to scrap more macro data and news data related to financial/macro/geographic issues from every major country. And make that scrapping work per every 12 hours. After scrapping and preprocessing finish from server(which will be later added), the frontend should show the relationship between countries (ex: Alliance / Cooperation, Hostility / War, Tension / Conflict, Economy / Trade, and Competition) and news headline by those data everytime.
Also, I don't have enough money to pay more token for ai analyst. So the ai analyst debate might be postponed or substituted by original codex. For this case, I might put every data scrapped from this program in web version of gpt or claude.
So, refactoring should set goal of this program to consistent data scrapping/summarization system that shows geographic relationship between countries, important headline and macro data, data source URL chunk.

# WarRoomV2 — Original-Order Completion Plan

## Status
This plan supersedes the Antigravity finish-only plan for the **default product path**.
The house-view/debate runtime can remain as an optional/manual lane, but it is no longer the thing that defines done.

## What “done” means now
The repo is done only when the default app behaves like a low-cost macro intelligence dashboard:
1. a backend collector refreshes multi-country macro + headline data every 12 hours,
2. the app opens on the latest persisted snapshot without needing a manual debate session,
3. users can inspect country relationships, headlines, macro indicators, freshness, and source URLs,
4. users can copy a clean text chunk into ChatGPT/Claude/manual Codex,
5. the product still works without paid LLM usage.

## Current codebase findings
The current tree contains useful partial work, but it does **not** satisfy the original order yet.

### Verified gaps
- `apps/web/src/App.tsx` still boots into the manual `create -> prepare -> run -> artifacts` debate flow instead of loading the latest snapshot on page open.
- `apps/web/src/api/client.ts` exposes session/debate APIs but no snapshot-facing client methods.
- `apps/api/routes/snapshots.py` already exists, so the backend has a partial snapshot-serving surface that the frontend is not using.
- `apps/web/src/components/MacroFeedPanel.tsx` and `ExportPanel.tsx` are fed from `artifactBundle.evidence`, so they are attached to session artifacts instead of persisted snapshots.
- `src/warroom/services/session_preparation.py` is not shippable: it currently contains a hard syntax error at `from warroom.collectors.global.worldbank import collect_worldbank` and mixes partial global-collector additions into the old session-preparation path.
- `src/warroom/services/session_projection.py` is still debate-centric and still hardcodes US/KR-only geography metadata, which blocks the requested major-country relationship view.
- `spec/series_catalog.yaml` still contains unresolved Korea placeholders such as `KOSIS_EXPORTS_TOTAL_TO_VERIFY`, so the new collector story is not yet trustworthy.
- `src/warroom/summarizer/deterministic.py` and `src/warroom/scheduler/cron_collector.py` exist, but they are only partial slices until the snapshot-first contract, verified source catalog, and frontend boot flow are aligned.

## RALPLAN-DR summary

### Principles
1. **Snapshot-first, not debate-first.** The default product must load the latest persisted macro snapshot, not require a manual committee run.
2. **Backend-owned truth.** Collection, freshness, summary, relationship classification, and export text must be produced on the backend from one persisted snapshot contract.
3. **No paid dependency on the happy path.** Paid LLM use is optional/manual, never required for the dashboard to work.
4. **Data trust before UI flourish.** Verified sources, freshness, and degradations matter more than a fancier globe.
5. **Keep legacy debate optional.** Reuse useful existing code, but do not let the debate pipeline block the original-order dashboard.

### Decision drivers
1. The original order explicitly prioritizes scheduled scraping, country relationships, headlines, macro data, and source URL chunks over AI debate.
2. The current implementation is split across two incompatible product directions: session/debate flow vs snapshot/dashboard flow.
3. The current snapshot path is incomplete in objective ways (syntax error, unresolved provider IDs, frontend not consuming snapshot APIs, US/KR-only relationship model).

### Viable options
#### Option A — Snapshot-first salvage pivot while preserving debate as optional/manual (**chosen**)
- Finish the existing partial macro intelligence dashboard as the default app experience and keep the debate runtime behind a manual/advanced entry point.
- Pros: matches the original order, reuses useful work already landed, minimizes wasted effort.
- Cons: requires careful untangling of currently mixed session/snapshot responsibilities.

#### Option B — Finish the Antigravity debate/verification plan first, then revisit the original order later
- Pros: smaller near-term scope.
- Cons: delivers the wrong default product and risks more debate-first code that will be demoted later.

#### Option C — Remove the debate runtime entirely right now
- Pros: simplest mental model.
- Cons: throws away reusable work and creates unnecessary churn while the user only asked to postpone/substitute, not fully delete, the AI lane.

### Invalidation rationale
- Option B is rejected because it optimizes the wrong finish line.
- Option C is rejected because the existing debate/session code can remain as an optional/manual path and still provide value.

## Problem statement
WarRoomV2 currently behaves like a partially migrated debate tool with some unfinished dashboard additions. The original order requires a different default behavior: dependable 12-hour collection, persisted macro/news snapshots, relationship views across major countries, headline + source visibility, and exportable briefing chunks that users can feed into external AI tools manually.

## Product scope

### In scope
- Multi-country macro + headline collection using free sources
- Tier-1 country set for first ship: `us`, `kr`, `eu`, `jp`, `cn`, and `global`
- one-shot snapshot build → persist → serve latest → render on startup
- 12-hour scheduled snapshot persistence after the one-shot path works
- Snapshot summary/export generation without paid LLM calls
- Snapshot-first API and frontend boot path
- Country-relationship data and UI for the requested relationship categories
- Truth/freshness/degradation visibility
- Keeping the debate/session runtime as a secondary/manual workflow

### Out of scope for this plan
- Making the LLM debate runtime the default experience
- Broadening into paid always-on analyst automation
- Chasing 3D globe polish before the data contract and snapshot flow are correct
- Deleting the legacy debate pipeline before the new default dashboard path is complete

## Acceptance criteria
1. The app opens directly into the latest persisted snapshot via `/api/snapshots/latest` (or equivalent summary/export endpoints) with no required manual session click.
2. One-shot snapshot preparation works end-to-end before scheduler rollout: build snapshot, persist history, update latest pointer, serve snapshot, render snapshot.
3. The backend can then collect and persist snapshots on a 12-hour cadence, with timestamped history, a latest pointer, and operator-visible failure logs.
4. The data model covers the Tier-1 country set with verified or explicitly-audited provisional sources and no silent placeholder IDs on the trusted path.
5. The dashboard shows per-country macro indicators, important headlines, freshness, source URLs, and a relationship surface using categories aligned with the original order (Alliance/Cooperation, Hostility/War, Tension/Conflict, Economy/Trade, Competition).
6. The first relationship MVP can be a matrix/list/card view; globe/graph polish is secondary.
7. The export panel is backend-shaped and copy-ready for manual ChatGPT/Claude use.
8. The default product path works with no paid LLM key configured.
9. The legacy manual session/debate flow remains available only as an optional/manual tool and does not gate the default dashboard load.
10. Automated + manual verification proves the snapshot-first path, degraded-source behavior, relationship visibility, and export usability.

## Salvage vs replace map
### Salvage / finish
- `apps/api/routes/snapshots.py`
- `src/warroom/scheduler/cron_collector.py`
- `src/warroom/summarizer/deterministic.py`
- `apps/web/src/components/MacroFeedPanel.tsx`
- `apps/web/src/components/ExportPanel.tsx`
- expanded frontend country enums/contracts already added in `apps/web/src/contracts/index.ts`

### Rewrite / isolate
- `apps/web/src/App.tsx` bootstrap flow
- `apps/web/src/api/client.ts` snapshot client surface
- `src/warroom/services/session_preparation.py` startup-critical live-prep path
- `src/warroom/services/session_projection.py` debate-derived relationship logic
- any default route/view-model logic that still assumes debate artifacts are the primary source

## Execution plan

### Phase 0 — Requirement lock and salvage map
**Goal:** stop mixing the old Antigravity finish target with the original-order dashboard target.

**Actions**
- Record that the original order is the product requirement and that the default runtime path is now snapshot-first.
- Treat `implementation_plan.md`, `task.md`, and the new `.omx/plans/*` pair as the current planning source of truth.
- Keep Antigravity docs as historical reference only.
- Preserve the current working-tree evidence and note known breakage (especially the `session_preparation.py` syntax error).
- Mark components explicitly as salvage/finish vs rewrite/isolate.

### Phase 1 — Shippability unblockers
**Goal:** make the live snapshot path compile and boot before broadening scope.

**Actions**
- Fix structural breakage in `src/warroom/services/session_preparation.py`, especially invalid import/package usage and overly mixed responsibilities.
- Remove or isolate startup dependence on debate-only paths where it blocks the snapshot-first default path.
- Keep changes minimal, reviewable, and reversible.

### Phase 2 — Snapshot contract and source hardening
**Goal:** make the free-source collection layer trustworthy enough to power the first shipped dashboard.

**Actions**
- Define one canonical snapshot contract for macro indicators, headlines, relationship entries, source URLs, freshness, and export chunk content.
- Audit `spec/series_catalog.yaml` and `spec/asset_scope_registry.yaml` into three states: verified, provisional-but-auditable, and unsupported.
- Replace placeholder Korea IDs on the trusted path or explicitly downgrade those items out of trusted sufficiency until verified.
- Normalize Tier-1 country coverage around one shared registry (`us`, `kr`, `eu`, `jp`, `cn`, `global`).
- Make per-source failure reporting explicit so partial collection yields auditable degradation instead of silent trust inflation.

### Phase 3 — One-shot deterministic snapshot pipeline
**Goal:** prove the end-to-end product slice before automating it.

**Actions**
- Separate “prepare one snapshot” from “run one debate session” more cleanly.
- Build a snapshot once, persist timestamped history plus a stable latest pointer, and generate deterministic summary/export from that snapshot.
- Ensure the runtime distinguishes: success, partial success with explicit degradation, and failure.

### Phase 4 — Snapshot-first API/frontend MVP
**Goal:** make the app open on the latest snapshot and show the requested information immediately.

**Actions**
- Add snapshot client methods in `apps/web/src/api/client.ts`.
- Rework `apps/web/src/App.tsx` so app-open loads latest snapshot/summary/export state first.
- Keep “Start manual session” only as an optional refresh/advanced action.
- Rebind `MacroFeedPanel`, `ExportPanel`, and overview surfaces to snapshot/summary data instead of debate artifacts.
- Ship the first relationship MVP as a deterministic matrix/list/card view backed by the snapshot contract.
- Surface truth labels clearly: snapshot age, data freshness, degraded sources, coverage holes, last successful run.

### Phase 5 — 12-hour scheduler rollout
**Goal:** automate the working one-shot slice instead of automating failure.

**Actions**
- Harden the scheduler for one-shot + scheduled use.
- Persist collection metadata and failure logs.
- Prove 12-hour cadence via cron/task-scheduler/container once the one-shot path already works.

### Phase 6 — Relationship graph/globe enhancement
**Goal:** improve the relationship visualization after the relationship data model is already correct and visible.

**Actions**
- Replace debate-derived relationship logic with evidence-derived relationship logic where needed.
- Expand beyond US/KR-only country metadata.
- Upgrade the relationship MVP into richer graph/globe UX only after matrix/list truth is proven.

### Phase 7 — Legacy debate isolation and closeout verification
**Goal:** preserve useful debate tooling without letting it define the default app.

**Actions**
- Keep the session/debate flow behind an explicit manual action.
- Ensure the snapshot-first dashboard does not depend on debate artifacts.
- Clearly label optional LLM/debate runs as secondary/manual analysis.
- Reuse export output so the user can choose external AI analysis instead of in-app paid inference.
- Run the final automated/manual/browser verification matrix.

## Delivery order
1. Phase 0 planning pivot
2. Phase 1 shippability unblockers
3. Phase 2 snapshot contract + source hardening
4. Phase 3 one-shot deterministic snapshot pipeline
5. Phase 4 snapshot-first API/frontend MVP
6. Phase 5 12-hour scheduler rollout
7. Phase 6 relationship graph/globe enhancement
8. Phase 7 legacy debate isolation + verification

## Risks and mitigations
- **Risk:** provider IDs remain placeholder or flaky.
  - **Mitigation:** classify verified/provisional/unsupported explicitly and never count placeholders as trusted.
- **Risk:** snapshot and session concepts stay entangled.
  - **Mitigation:** force the default product path to consume snapshot APIs only.
- **Risk:** relationship categories become hand-wavy.
  - **Mitigation:** derive them from explicit evidence metadata/headline classification with auditable source URLs.
- **Risk:** UI work runs ahead of data truth.
  - **Mitigation:** finish shippability + contract + one-shot pipeline before scheduler/globe polish.
- **Risk:** debate-first code keeps warping requirements.
  - **Mitigation:** preserve it, but isolate it behind a clearly secondary manual path early at the bootstrap boundary.

## ADR
### Decision
Pivot WarRoomV2 to a snapshot-first macro intelligence dashboard that fulfills the original order, while preserving the existing debate/session runtime as an optional manual lane.

### Drivers
- The original order explicitly prioritizes scheduled scraping, relationship display, headline/source visibility, and low-cost external-AI handoff.
- The current codebase already contains partial snapshot, scheduler, summary, and dashboard slices that are reusable.
- The present default app/runtime still optimizes the wrong workflow.

### Alternatives considered
- Finish Antigravity debate/verification plan first.
- Delete the debate/session runtime immediately.

### Why chosen
This path reaches the requested product fastest without throwing away useful current work.

### Consequences
- Some recently added debate-first finish work becomes secondary rather than primary.
- The frontend boot path and projection layer need real rewiring.
- Source verification becomes a gating concern before UI polish.

### Follow-ups
- Produce matching task list and test spec.
- Use a separate implementation lane to execute this plan once approved.

## Available agent types roster
- `planner` — keep phase sequencing and scope boundaries aligned with the original order
- `architect` — review snapshot/session boundaries and relationship-model design
- `critic` — verify the plan stays faithful to the original order and current codebase evidence
- `executor` — implement phase slices
- `test-engineer` — build the collection/snapshot/frontend verification matrix
- `verifier` — confirm latest-snapshot boot path, source visibility, and export usability
- `debugger` / `build-fixer` — resolve broken collector/runtime/build paths during implementation

---

## Source: `task.md`

# WarRoomV2 — Original-Order Task List

## Phase 0 — Requirement lock and salvage map
- [x] Treat the `Original order` in `implementation_plan.md` as the product requirement
- [x] Rewrite the plan around a snapshot-first macro dashboard
- [x] Create matching PRD + test-spec planning artifacts under `.omx/plans/`
- [ ] Mark older Antigravity finish-only docs as historical/superseded where useful
- [ ] Mark current implementation as salvage/finish vs rewrite/isolate

## Phase 1 — Shippability unblockers
- [ ] Fix `src/warroom/services/session_preparation.py` structural breakage and invalid import path usage
- [ ] Remove bootstrap-blocking dependence on debate-only paths where needed
- [ ] Prove the live snapshot path compiles/runs again before widening scope

## Phase 2 — Snapshot contract and source hardening
- [ ] Define one canonical snapshot contract for macro indicators, headlines, relationships, freshness, source URLs, and export chunk content
- [ ] Bound Tier-1 country coverage to `us`, `kr`, `eu`, `jp`, `cn`, `global`
- [ ] Audit/repair `spec/series_catalog.yaml` provider IDs and remove trusted placeholders
- [ ] Audit/repair `spec/asset_scope_registry.yaml` sufficiency rules for real source availability
- [ ] Classify source coverage as verified / provisional / unsupported
- [ ] Ensure multi-country collection errors are explicit and auditable

## Phase 3 — One-shot deterministic snapshot pipeline
- [ ] Separate snapshot preparation concerns from session/debate execution concerns
- [ ] Persist timestamped snapshots, latest pointer, and collection metadata for a one-shot run
- [ ] Generate deterministic summary/export from the persisted snapshot
- [ ] Prove build → persist → serve latest → render latest once before scheduler rollout

## Phase 4 — Snapshot-first API/frontend MVP
- [ ] Add snapshot API client methods
- [ ] Load latest snapshot on app open in `apps/web/src/App.tsx`
- [ ] Keep manual session start as optional/manual only
- [ ] Rewire MacroFeed/Export UI to snapshot data instead of artifact-bundle evidence
- [ ] Show relationship MVP as matrix/list/cards backed by snapshot evidence
- [ ] Show freshness, coverage, and degraded-source truth labels clearly

## Phase 5 — 12-hour scheduler rollout
- [ ] Harden `src/warroom/scheduler/cron_collector.py` for one-shot + scheduled use
- [ ] Persist failure logs and operator-visible scheduler metadata
- [ ] Prove 12-hour cadence can be operated via cron/task-scheduler/container

## Phase 6 — Relationship graph/globe enhancement
- [ ] Replace debate-derived relationship logic with evidence-derived relationship logic
- [ ] Expand beyond US/KR-only country metadata
- [ ] Implement the original-order relationship categories in the richer graph view
- [ ] Upgrade the relationship MVP into richer graph/globe UI only after truth is proven

## Phase 7 — Optional legacy debate lane and verification
- [ ] Keep session/debate runtime accessible as an optional/manual workflow
- [ ] Ensure default dashboard path works with no LLM key configured
- [ ] Reuse export output for external AI/manual analysis flow
- [ ] Add collector + snapshot persistence automated tests
- [ ] Add summary/export API tests
- [ ] Add frontend latest-snapshot boot tests
- [ ] Run browser proof: open latest snapshot, inspect relationships/headlines/source URLs, copy export chunk
- [ ] Run scheduler proof: force a new collection and confirm latest snapshot updates

---

## Source: `.omx/plans/prd-warroomv2-original-order-completion.md`

# PRD — WarRoomV2 Original-Order Completion

## Status
Drafted via ralplan on 2026-04-16.
This PRD supersedes the Antigravity finish-only plan for the default product path.

## Source inputs
- `implementation_plan.md` original-order requirement block
- current repo state across `apps/`, `src/`, `spec/`, `docs/`
- verified codebase findings captured in `.omx/context/original-order-complete-plan-20260416T053900Z.md`

## RALPLAN-DR Summary
### Principles
1. Snapshot-first by default.
2. Backend-owned summary/export truth.
3. No paid LLM required on the happy path.
4. Data trust and degradations before visual polish.
5. Debate/manual AI stays optional.

### Decision drivers
1. The original order demands scheduled multi-country scraping, relationship display, headlines, macro data, and source URL chunks.
2. The current codebase is split between debate-first and snapshot-first directions.
3. The current snapshot direction is partial and objectively blocked by source/catalog/runtime issues.

### Viable options
- **A. Snapshot-first salvage pivot with optional debate lane (chosen)**
- **B. Finish debate-first Antigravity scope first, then pivot later**
- **C. Remove debate runtime entirely immediately**

### Why A
It matches the original order while preserving useful current code.

## Problem statement
WarRoomV2 currently defaults to a manual session/debate workflow and only partially exposes a macro dashboard. The original order instead requires a dependable macro intelligence dashboard that refreshes every 12 hours, displays country relationships/headlines/macro data/source URLs, and supports cheap manual AI handoff.

## Users and jobs to be done
- **Operator / researcher** wants to open the app and immediately see the latest trusted snapshot.
- **Cost-sensitive analyst** wants exportable structured text to paste into ChatGPT/Claude without paying for an always-on in-app analyst.
- **Reviewer** wants explicit freshness, degradation, and source provenance.

## Functional requirements
1. Collect macro + news data for major countries on a 12-hour cadence.
2. First ship on a bounded Tier-1 set: `US, KR, EU, JP, CN, Global`.
3. Persist timestamped snapshots plus a stable latest pointer.
4. Produce deterministic summary/export output from the persisted snapshot.
5. Render per-country macro indicators, important headlines, relationship entries/categories, source URLs, and freshness.
6. Keep legacy session/debate runtime available as an optional/manual workflow.

## Non-functional requirements
- No new paid dependency on default path.
- Degradations must be explicit, not silent.
- Source IDs and trust level must be auditable.
- Default dashboard load must not require a manual session trigger.
- One-shot snapshot generation must work before scheduler rollout.

## Acceptance criteria
1. App boot loads latest snapshot successfully.
2. One-shot snapshot build → persist → serve latest → render latest works end-to-end.
3. Scheduler persists snapshots every 12 hours (or via equivalent forced run proof) after the one-shot path is proven.
4. Dashboard shows requested macro/headline/relationship/source data.
5. Relationship MVP is visible in the first shipped dashboard even if globe polish comes later.
6. Export chunk is backend-owned and copy-ready.
7. Default path works without LLM credentials.
8. Relationship model is not limited to debate-derived US/KR links.

## Salvage / replace guidance
### Salvage / finish
- `apps/api/routes/snapshots.py`
- `src/warroom/scheduler/cron_collector.py`
- `src/warroom/summarizer/deterministic.py`
- `apps/web/src/components/MacroFeedPanel.tsx`
- `apps/web/src/components/ExportPanel.tsx`
- expanded country contracts/types already present in frontend

### Rewrite / isolate
- `apps/web/src/App.tsx` bootstrap path
- `apps/web/src/api/client.ts` snapshot methods
- `src/warroom/services/session_preparation.py` live-prep path
- `src/warroom/services/session_projection.py` debate-centric relationship shaping
- any default UI/view model still assuming debate artifacts are primary

## Execution phases
1. Requirement lock and salvage map.
2. Shippability unblockers.
3. Snapshot contract and source hardening.
4. One-shot deterministic snapshot pipeline.
5. Snapshot-first API/frontend MVP.
6. 12-hour scheduler rollout.
7. Relationship graph/globe enhancement.
8. Legacy debate isolation and verification.

## ADR
### Decision
Adopt a snapshot-first macro dashboard as the primary product and demote the debate/session flow to optional/manual status.

### Drivers
Original requirement fit, code reuse, cost control.

### Alternatives considered
Finish debate-first scope first; remove debate runtime entirely.

### Consequences
Frontend/API/runtime contracts must pivot around persisted snapshots, with one-shot proof before scheduler automation.

### Follow-ups
Execute implementation by phase and verify with the paired test spec.

## Available agent types roster
- planner
- architect
- critic
- executor
- test-engineer
- verifier
- debugger
- build-fixer

---

## Source: `.omx/plans/test-spec-warroomv2-original-order-completion.md`

# Test Spec — WarRoomV2 Original-Order Completion

## Goal
Prove the repo satisfies the original-order snapshot-first macro dashboard behavior.

## Verification matrix

### Gate A — Shippability unblockers
Verify:
- broken collector imports/runtime syntax errors are removed
- the live snapshot path can compile/run again
- default startup is no longer blocked by debate-only assumptions

### Gate B — Collection contract trust
Verify:
- no trusted-path placeholder provider IDs remain
- Tier-1 country set is explicit (`US, KR, EU, JP, CN, Global`)
- per-source degradation is explicit
- verified/provisional/unsupported states are documented

### Gate C — One-shot snapshot pipeline
Verify:
- one collection/preparation run writes a timestamped snapshot file
- `latest` pointer updates correctly
- collection metadata is persisted
- deterministic summary/export can be derived from that persisted snapshot

### Gate D — Frontend snapshot-first boot
Verify:
- app opens on latest snapshot without clicking Start manual session
- UI truth labels show freshness / degraded-source / coverage state
- MacroFeed and Export surfaces use snapshot-backed data
- relationship MVP is visible on the default path

### Gate E — Scheduler rollout
Verify:
- scheduled/forced collector updates latest snapshot correctly
- failure logs are persisted
- repeated runs do not corrupt history

### Gate F — Relationship view
Verify:
- relationship categories map to the original-order vocabulary
- country coverage is not limited to US/KR when data exists
- relationship rows/arcs/cards are source-backed and explainable
- graph/globe enhancement does not replace the underlying truth surface

### Gate G — Optional debate lane isolation
Verify:
- default dashboard path works with no LLM key configured
- manual session/debate path is still reachable explicitly
- dashboard does not depend on debate artifacts to render

### Gate H — Manual/browser proof
Verify in browser:
- latest snapshot loads automatically
- headlines and source URLs are visible/clickable
- relationship surface is visible and understandable
- export chunk copies cleanly for external AI/manual use

## Required automated checks
- Python tests for collectors/shippability/snapshot persistence/summary/export
- API tests for snapshot routes
- frontend tests for latest-snapshot boot and export behavior

## Required manual checks
- force one collection run and inspect generated files
- open app and confirm latest snapshot view
- click source URLs and inspect copy/export output
- verify default path still works with no LLM key

---
