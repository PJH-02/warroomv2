# Fix List Against Final Goal

Updated: 2026-04-20

## Why this document exists

This file translates the current code-review findings into a practical fix list measured against the **final product goal** of this project, not just against local code style.

## Final goal (project target)

Based on `docs/warroomv2-original-order-plan.md`, the intended final product is:

1. A **consistent macro + news scraping / summarization system**
2. Covering **major countries**
3. Refreshing automatically on a **12-hour cadence** (and now also supporting faster news cadence where useful)
4. Showing:
   - macro indicators
   - important headlines
   - country-to-country relationships
   - freshness / coverage / degradation
   - source URL chunks
5. Remaining usable even when paid AI features are reduced, unavailable, or replaced by external AI tools
6. Keeping the debate/analyst workflow useful, but not allowing it to break the snapshot-first dashboard path

## Current state summary

The repo now has many important pieces in place:
- snapshot-first frontend boot path
- latest snapshot API routes
- manual session workflow
- source-health propagation
- deterministic fallback for regime-brief LLM failure
- GDELT collector path with BigQuery-first / DOC fallback logic
- globe/relationship backend data path

However, the codebase is **not yet fully aligned** with the final goal in terms of simplicity, trustworthiness, and end-to-end product behavior.

---

# Priority 1 — Final-goal blockers

These are the issues that most directly prevent the project from fully meeting its final purpose.

## 1. Make the 15-minute news collector affect the actual product path

### Problem
`src/warroom/scheduler/cron_collector.py` now starts a separate 15-minute news collection path, but that path currently logs/collects GDELT without clearly updating the same latest-snapshot product surface the user sees.

### Why it blocks the final goal
The final goal is not “collect data somewhere.”
It is “collect data and make it visible/useful in the dashboard and analyst flow.”

If 15-minute news collection does not update the actual app-visible state, then:
- the scheduler consumes resources without product value
- news freshness claims become misleading
- the user cannot trust that the latest important headlines reflect the most recent collection pass

### Files involved
- `src/warroom/scheduler/cron_collector.py`
- `src/warroom/services/session_preparation.py`
- `src/warroom/storage/snapshot_store.py`
- `apps/api/routes/snapshots.py`
- `src/warroom/summarizer/deterministic.py`
- `apps/web/src/App.tsx`

### Fix
Choose one clear product behavior:

#### Option A — Preferred
Treat the 15-minute collector as a real producer of app-visible news state.
- persist its output in a canonical store
- make latest snapshot summary consume that store
- make the dashboard visibly reflect the newer news layer

#### Option B
Disable the 15-minute path by default until the full integration exists.

### Acceptance criteria
- a 15-minute collector run changes app-visible headline freshness/content
- latest snapshot summary/export can prove the update happened
- no hidden side-channel only visible in logs

---

## 2. Remove or quarantine untrusted KR source definitions from the trusted path

### Problem
`spec/series_catalog.yaml` still includes many provisional/placeholder KR series IDs.
Examples include `KOSIS_*_TO_VERIFY` and many ECOS lines marked `verification_status: provisional_live_check_needed`.

### Why it blocks the final goal
The final goal is a **consistent** data system.
A data system is not consistent if the core country coverage still relies on placeholders or semi-verified identifiers.

This particularly matters because Korea is one of the primary intended countries in the project.

### Files involved
- `spec/series_catalog.yaml`
- `src/warroom/collectors/kr/ecos.py`
- `src/warroom/collectors/kr/kosis.py`
- `src/warroom/services/session_preparation.py`
- `src/warroom/summarizer/deterministic.py`

### Fix
Split KR series into three categories:
- **verified and trusted**
- **provisional but visibly degraded**
- **disabled / removed from trusted path**

Do not allow placeholder IDs to masquerade as ordinary supported series.

### Acceptance criteria
- no `_TO_VERIFY` series is treated as fully healthy/trusted
- summary/coverage labels clearly reflect provisional status
- the final trusted path for KR is small but reliable, not broad but fake

---

## 3. Make relationship rendering depend on evidence-native truth, not mixed legacy assumptions

### Problem
The repo now has a usable relationship path, but some relationship logic still sits near older debate-centric/manual-session assumptions.
The project goal is broader: major-country relationship visibility based on collected data itself.

### Why it blocks the final goal
The final goal is a country relationship system built from data.
If relationship derivation is still partly tied to session/debate artifacts, then the dashboard can drift away from the actual data collection pipeline.

### Files involved
- `src/warroom/summarizer/deterministic.py`
- `src/warroom/services/session_projection.py`
- `apps/web/src/components/GlobePanel.tsx`
- `apps/web/src/viewModels/*`

### Fix
Push relationship derivation toward one explicit source of truth:
- evidence items
- spillover channels
- classified relationship categories
- source URLs
- freshness

Keep manual debate as an enhancer, not the owner of relationship truth.

### Acceptance criteria
- latest snapshot alone is enough to derive the relationship panel meaningfully
- globe/relationship rendering does not require a manual debate session to be useful
- source URLs behind relationship edges are inspectable

---

# Priority 2 — Simplicity / maintainability gaps (KISS, YAGNI, DRY)

## 4. Refactor `_collect_live_evidence()` into smaller pieces

### Problem
`src/warroom/services/session_preparation.py` currently centralizes too many concerns:
- env handling
- collector execution
- failure classification
- source-health tracking
- news/macro mixing
- result accumulation

It also repeats the same `try / append / record_result` pattern many times.

### Rule impact
- **KISS:** weak
- **DRY:** weak

### Why it matters to the final goal
The project’s final goal includes expanding and maintaining country/data coverage over time.
That will be painful if the main collection function stays monolithic.

### Fix
Introduce a very small helper for collector runs, for example:
- `run_source(...)`
- `record_success(...)`
- `record_failure(...)`

Do **not** over-abstract it into a huge platform. Keep it small.

### Acceptance criteria
- duplicated source-run patterns are materially reduced
- per-source behavior stays easy to read
- no new dependency added

---

## 5. Simplify the GDELT collector into clear layers

### Problem
`src/warroom/collectors/global/gdelt.py` now owns:
- tokenizing queries
- SQL generation
- BigQuery REST auth/transport
- response parsing
- retry logic
- fallback logic
- evidence generation

### Rule impact
- **KISS:** weak
- **YAGNI:** at risk

### Why it matters to the final goal
GDELT is important, but not important enough to justify turning one collector file into a mini-framework unless that complexity is clearly contained.

### Fix
Split the file into conceptual layers without overengineering:
- query building
- backend execution
- result normalization
- evidence conversion
- backend selection / fallback

Keep it in one module if necessary, but separate responsibilities clearly.

### Acceptance criteria
- BigQuery-first + DOC fallback remains intact
- code is easier to read/extend
- tests still cover both backends

---

## 6. Normalize snapshot metadata behavior across routes

### Problem
`apps/api/routes/snapshots.py` returns:
- raw persisted snapshot JSON at `/latest`
- normalized/merged snapshot model for `/latest/summary` and `/latest/export`

This means there are subtly different metadata semantics across routes.

### Why it matters to the final goal
The final dashboard must be trustworthy.
If metadata handling differs per route, frontend/debugging behavior becomes harder to reason about.

### Fix
Pick one contract strategy and document it:
- either all routes expose raw persisted shape
- or all routes expose normalized logical shape

### Acceptance criteria
- route semantics are documented and consistent
- frontend/client expectations are stable

---

## 7. Remove dead or premature config from the user-facing setup

### Problem
`.env.example` currently includes config like `DART_API_KEY` even though it is not active in the current app behavior.

### Rule impact
- **YAGNI:** weak

### Why it matters to the final goal
The final goal emphasizes a dependable and low-cost product. Unused config makes the setup look larger/more confusing than it really is.

### Fix
- remove unused keys from `.env.example`
- or clearly mark them as future / inactive

### Acceptance criteria
- `.env.example` only shows what the current product actually uses

---

# Priority 3 — Product truth / operator clarity

## 8. Make source-health more actionable to users, not just technically correct

### Problem
The code now propagates `source_health`, which is good, but the UX can still feel too implementation-oriented.

### Why it matters to the final goal
The final product is for interpreting macro/news conditions, not debugging internals.
Health should help the user understand trust/freshness, not just show raw component states.

### Fix
Translate health into simple user-facing summaries such as:
- verified
- provisional
- degraded
- missing
- what this means for the visible country panels

### Acceptance criteria
- latest snapshot screen clearly communicates data confidence to a non-developer
- degraded state never looks like full confidence

---

## 9. Add a dedicated operator proof path for real browser visual QA

### Problem
Backend/data QA is strong, but real browser visual proof of the globe/relationship UX was not fully automated in-session.

### Why it matters to the final goal
The final goal includes showing country relationships clearly in the frontend.
That is not only a backend concern.

### Fix
Add one reproducible visual QA lane:
- Playwright screenshot test, or
- documented browser manual QA checklist tied to specific selectors/panels

### Acceptance criteria
- relationship/globe panel can be visually checked repeatably
- no dependence on ad-hoc human memory

---

# Priority 4 — Performance / bottlenecks

## 10. Revisit sequential live collection strategy

### Problem
Live collection is still mostly sequential in `session_preparation.py`.
That is simple, but it may become slow as more sources/countries are added.

### Why it matters to the final goal
The final goal expects regular automatic collection and usable refresh behavior.
If collection time grows too much, snapshot freshness and scheduler reliability degrade.

### Fix
Only after correctness is stable:
- measure per-source time
- optimize the slowest sources first
- consider bounded concurrency where safe

### Acceptance criteria
- evidence-based performance tuning
- no speculative concurrency added early

### KISS/YAGNI note
Do **not** parallelize everything immediately. First measure.

---

## 11. Avoid doing repeated no-op news work every 15 minutes

### Problem
If the 15-minute path runs but the snapshot/dashboard doesn’t materially change, it becomes a background bottleneck with low user value.

### Fix
- ensure news work either updates visible state or stays disabled
- avoid needless scheduled churn

---

# Recommended execution order

## Phase A — Trust and product correctness
1. Fix 15-minute news path so it updates product-visible state or disable it by default
2. Clean KR source catalog / trusted path
3. Make relationship logic evidence-native

## Phase B — Simplicity and maintainability
4. Refactor `_collect_live_evidence()`
5. Simplify `gdelt.py`
6. Normalize snapshot route metadata behavior
7. Remove unused config from `.env.example`

## Phase C — UX and operational proof
8. Improve source-health UX wording
9. Add repeatable visual QA path

## Phase D — Performance tuning
10. Measure and optimize collection latency
11. Eliminate repeated no-op scheduled work

---

# KISS / YAGNI / DRY scorecard

## KISS
**Partial fail**
- good in some runtime paths
- weak in `gdelt.py` and `session_preparation.py`

## YAGNI
**Partial fail**
- BigQuery-first default may be ahead of full product wiring
- some config/docs still describe more than the app currently needs

## DRY
**Partial fail**
- repeated collector execution pattern in `session_preparation.py`
- duplicated README maintenance burden between English/Korean docs

---

# Definition of done for this fix list

This fix list is complete only when:
- latest snapshot and 15-minute news behavior are aligned
- KR trusted data path is auditable and not placeholder-heavy
- relationship rendering is clearly evidence-native
- major collector/runtime code is simpler than now
- setup/docs only expose what the real product needs
- visual QA for the relationship UI is reproducible
