# WarRoomV2 snapshot-first handoff — 2026-04-16

## What this note is
This is the current-state handoff for the snapshot-first refactor described in:
- `/mnt/c/Users/박제형/Desktop/warroomv2/.omx/plans/prd-warroomv2-kiss-yagni-dry-snapshot-first.md`
- `/mnt/c/Users/박제형/Desktop/warroomv2/.omx/plans/test-spec-warroomv2-kiss-yagni-dry-snapshot-first.md`
- `/mnt/c/Users/박제형/Desktop/warroomv2/docs/LOCAL_RUN.md`
- `/mnt/c/Users/박제형/Desktop/warroomv2/docs/warroomv2-original-order-plan.md`

## Latest verified state
The repo is materially closer to the snapshot-first target than the older original-order plan now suggests.

### Verified now
- The frontend default path in `apps/web/src/App.tsx` loads the latest persisted snapshot, summary, and export text on app boot.
- The frontend API client in `apps/web/src/api/client.ts` has snapshot-first methods for:
  - `/api/snapshots/latest`
  - `/api/snapshots/latest/summary`
  - `/api/snapshots/latest/export`
- Snapshot-serving routes exist in `apps/api/routes/snapshots.py` and shape the backend-owned summary/export contract through `src/warroom/summarizer/deterministic.py`.
- The backend live preparation path in `src/warroom/services/session_preparation.py` is importable/shippable again and is covered by passing API/integration tests.
- The scheduler entrypoint exists in `src/warroom/scheduler/cron_collector.py` and persists snapshot history plus `latest.json` via `src/warroom/storage/snapshot_store.py`.
- The relationship MVP is already rendered on the default path as a snapshot-backed list/card panel, while the globe stays in the optional manual session lane.
- Manual debate/session flow is still available, but it no longer defines the intended default dashboard path.

## Verification evidence run on 2026-04-16
### PASS — backend/API/spec regression slice
Command:
```bash
python3 -m pytest \
  tests/integration/test_snapshot_builder.py \
  tests/integration/test_session_preparation.py \
  tests/api/test_session_prepare_live.py \
  tests/api/test_frontend_static.py \
  tests/api/test_frontend_manual_session_flow.py \
  tests/spec/test_phase1_spec_contracts.py
```
Result:
- `14 passed in 6.17s`

### PASS — web tests
Command:
```bash
pnpm -C apps/web test
```
Result:
- `9` tests passed
- snapshot API client tests passed
- globe/manual-session support tests passed

### PASS — web typecheck/build
Command:
```bash
pnpm -C apps/web typecheck
pnpm -C apps/web build
```
Result:
- Typecheck passed
- Production build passed via Vite

### PASS — modified file diagnostics
Check:
- `tests/integration/test_snapshot_builder.py` via diagnostics
Result:
- no errors reported

## Small targeted fix made during verification
`tests/integration/test_snapshot_builder.py` was stale against the expanded packet model.

What changed:
- The test now builds the snapshot with `fail_on_insufficient=False` so it matches the current snapshot-first partial-coverage behavior.
- The test now explicitly asserts that `EU_PACKET`, `JP_PACKET`, and `CN_PACKET` are currently insufficient in that fixture, while `US_PACKET`, `KR_PACKET`, and `GLOBAL_SPILLOVER_PACKET` still pass.

Why this was needed:
- The repo now defines Tier-1 packet coverage beyond the old US/KR/global fixture.
- The failing test was an outdated expectation, not evidence that the current snapshot-first path is broken.

## What works now
1. **Snapshot-first frontend boot path exists and is tested.**
   - The app code requests latest snapshot data immediately on load.
   - The snapshot overview, relationship MVP, macro feed, and export panel are wired to snapshot summary data.

2. **Backend-owned summary/export contract exists.**
   - Countries, headlines, relationships, freshness, coverage, and export text are shaped on the backend.
   - The frontend is not reconstructing export text on its own.

3. **Manual session path still works as a secondary lane.**
   - Demo manual session prepare/run/artifacts flow is still covered by tests.
   - Globe/manual-debate UI remains optional instead of being the only visible path.

4. **Live preparation path is at least testable/importable again.**
   - The earlier startup-critical syntax/import problem in `session_preparation.py` is no longer blocking tests.

## Known gaps / honest status
1. **Original-order planning doc is partly stale relative to the current branch state.**
   - It still describes some items as missing that now exist (notably snapshot-first frontend boot and snapshot API client methods).
   - Keep using it for goals and acceptance criteria, but not as a literal line-by-line status report.

2. **Source trust hardening is not finished.**
   - `spec/series_catalog.yaml` still contains provisional Korea placeholders such as `KOSIS_EXPORTS_TOTAL_TO_VERIFY` and related `_TO_VERIFY` IDs.
   - This means the trusted-path data story is still only partially hardened.

3. **Relationship logic is only MVP-complete, not final-complete.**
   - The default path has a usable snapshot-backed relationship panel.
   - The richer globe / graph lane remains tied to older manual-session/debate projections.
   - `src/warroom/services/session_projection.py` still looks debate-centric and not yet like the final evidence-native major-country relationship model.

4. **Scheduler/operator proof is not fully closed by this run.**
   - The scheduler entrypoint exists, but this handoff run did not execute a real forced collector cycle and inspect emitted `.warroom/snapshots` + log artifacts end-to-end.

5. **No browser/manual proof was collected in this worker run.**
   - Automated evidence is strong.
   - Browser screenshots/manual UI proof for the default latest-snapshot path still need a dedicated pass.

## Exact next work for the next run
Do these in order.

### 1) Prove the real one-shot snapshot operator path
Run and capture evidence for:
```bash
python3 -m warroom.scheduler.cron_collector --once
```
Then verify:
- `.warroom/snapshots/latest.json` exists and updates
- timestamped snapshot history file is written
- `.warroom/logs/collector-YYYYMMDD.jsonl` records success/failure honestly
- `/api/snapshots/latest`, `/summary`, and `/export` reflect the newest snapshot

### 2) Close the source-trust gap in Korea series catalog
Audit and either replace or explicitly downgrade the remaining placeholder/provisional KOSIS IDs in:
- `spec/series_catalog.yaml`

Minimum expectation:
- no placeholder Korea IDs on the trusted path
- clear verified/provisional/unsupported treatment remains visible in summary coverage

### 3) Finish evidence-native relationship ownership
Target:
- keep the current snapshot relationship MVP on the default path
- move richer relationship semantics away from manual-session/debate assumptions

Focus files:
- `src/warroom/summarizer/deterministic.py`
- `src/warroom/services/session_projection.py`
- any frontend relationship/globe view-model code that still depends on debate artifacts for the richer visualization

### 4) Collect a manual/browser proof bundle
Using `docs/LOCAL_RUN.md`, capture:
- API boot proof
- app-open proof showing immediate latest-snapshot rendering
- relationship panel visible on default path
- freshness/coverage/degradation labels
- export text copy proof

### 5) Refresh stale status wording in docs/plans if desired
Do this only after the operator-path proof is captured.
The key mismatch today is that the original-order planning doc still lists some already-landed items as absent.

## Recommended interpretation for the leader
- Treat the snapshot-first refactor as **functionally landed in core code paths**, but **not fully closed** on source trust, scheduler proof, and browser evidence.
- Treat the remaining work as **verification/hardening/cleanup**, not as a fresh greenfield implementation.
- The safest next slice is: **forced scheduler proof + source catalog hardening + browser evidence**.
