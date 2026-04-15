# PRD — AI Analyst War Room MVP

## Status
Production-ready PRD for the current MVP slice.

## Binding references
- `ai-analyst-war-room-mvp-adopted-decisions-for-codex.md` — binding MVP contract
- `docs/SPEC.md` — product contract
- `docs/BUILD.md` — engineering contract
- `docs/test-spec-ai-analyst-war-room.md` — verification contract

This PRD does not reopen Gate A/B/C. For the current MVP, those decisions are already adopted and must be implemented as written.

## 1. Product goal
Build a local-first, single-user, manual-trigger macro war room that ingests U.S. and South Korea evidence, freezes one auditable snapshot, runs a bounded committee debate, stores typed artifacts, and exposes the debate record before the summary.

The MVP must prove that the product is a **committee-driven macro war room**, not a generic summarizer or chat assistant.

## 2. Locked implementation decisions

### 2.1 Gate A — code structure
Use **A1 domain-first** structure:

```text
apps/api
apps/web
src/warroom/
  config
  models
  collectors
  evidence
  llm
  prompts
  agents
  graph
  services
  storage
spec
tests
```

### 2.2 Gate B — data sources
#### Official macro sources
- `FRED` for U.S. macro series
- `BOK ECOS` for Korea official macro / rates / FX series
- `KOSIS` for Korea trade / labor / production / CPI where appropriate

#### News
- primary: `GDELT DOC 2.0`
- isolated fallback only: `Naver News crawl`

Fallback rules:
- Naver is not a primary source
- healthy GDELT coverage must not call Naver
- Naver fallback must live in one isolated module
- fallback news must normalize into the same `Evidence` shape as GDELT news

#### Market proxies
Adopt **M1**:
- default provider: `yfinance`
- fallback: CSV fixture for deterministic tests and degraded operation

Rules:
- daily data is sufficient for MVP
- `EWY` is allowed as a Korea proxy
- `EWZ` is forbidden

### 2.3 Gate C — AI data consumption
Adopt:
- **C1**: snapshot + role-targeted packets with refs
- **P1**: typed debate messages with `evidence_refs[]` and `short_data_used_note`

Persistence rule:
- persist refs as the contract
- materialize referenced evidence ephemerally only at prompt-invocation time
- do not persist embedded evidence copies as the canonical debate/storage contract

## 3. In-scope MVP outcomes
The MVP must complete one observable end-to-end run that:
1. collects approved evidence from the locked source set,
2. builds one frozen snapshot,
3. derives role-targeted packets,
4. executes a bounded debate across the canonical committee,
5. persists typed artifacts locally,
6. streams progress to the frontend,
7. renders the required five MVP panels,
8. starts only from an explicit user-triggered session action and never from implicit page load, polling, or background automation.

## 4. Explicit non-goals
Do not expand MVP into:
- a generic macro dashboard
- a generic chat assistant
- a live trading system
- a multi-user/authenticated product
- a plugin-based agent platform
- a full war-room workstation with all post-MVP dedicated views
- speculative backend/provider abstractions not required by current acceptance criteria

## 5. Core user job
A solo macro operator runs a session to see disagreement, challenge quality, U.S. -> Korea spillover, and final house views with drill-down back to evidence.

## 6. End-to-end system contract
The canonical MVP flow is:

```text
FRED / ECOS / KOSIS / GDELT / market API / isolated Naver fallback
-> Evidence
-> Snapshot
-> Packets (refs)
-> DebateMessage + typed debate artifacts (refs)
-> House View + Debate Detail + Delta
```

### 6.1 Preprocessing order
The preprocessing sequence is fixed:

```text
collect
-> normalize metadata
-> translate
-> dedupe
-> score
-> snapshot
-> packets
```

### 6.2 Preprocessing rules
- translation happens once during snapshot build, not during debate rounds
- failed translation items may be stored for audit but must not enter debate packets
- news scoring must be deterministic and code-auditable; do not rely on free-form LLM scoring
- the snapshot freezes before debate begins
- after snapshot freeze, no debate stage may re-fetch, re-translate, or create a second evidence universe

## 7. Canonical data objects and responsibilities

### 7.1 Evidence
`Evidence` is the smallest canonical fact-bearing object usable in debate.

Minimum responsibilities:
- stable provenance anchor
- canonical source/category/country scope
- English-normalized title/summary fields
- translation status
- auditable importance/source-quality scoring
- UI drill-back link to origin

Canonical categories are fixed:
- `macro_series`
- `official_release`
- `news`
- `x_post`
- `market_proxy`

### 7.2 Snapshot
`Snapshot` is the immutable evidence universe for one session.

It must:
- be built once per session
- store the canonical evidence universe
- record packet sufficiency status
- be the only evidence universe allowed during debate

### 7.3 Packets
A `Packet` is a role-targeted view over the frozen snapshot.

Adopted packet style:
- packets store refs, not embedded evidence copies

Required packet buckets:
- `US_PACKET`
- `KR_PACKET`
- `GLOBAL_SPILLOVER_PACKET`

Routing rules:
- U.S. managers use U.S. + spillover context
- Korea managers use Korea + U.S. + spillover context
- Korea routing must include at least one U.S. rates item and one USD item
- Risk / Arbiter / PM should prefer narrowed typed artifacts and refs rather than raw full packets by default
- debate may not start if packet sufficiency fails

### 7.4 DebateMessage (P1)
A `DebateMessage` is the typed conversation unit shown in the conversation panel.

Minimum fields:
- `id`
- `session_id`
- `turn_index`
- `role`
- `phase`
- `text`
- `evidence_refs[]`
- `short_data_used_note`

`short_data_used_note` is a short human-readable usage summary, not a replacement for provenance.

## 8. Canonical committee and runtime behavior

### 8.1 Required runtime roles
- Evidence Curator
- Macro Regime Analyst
- U.S. Equity Manager
- U.S. Growth-Tech Manager
- U.S. Rates Manager
- Korea Equity Manager
- Korea Rates-FX Manager
- Real Assets Manager
- EM / Spillover Manager
- Moderator
- Risk Manager
- Arbiter
- Portfolio Manager

### 8.2 Runtime rules
- `Macro Regime Analyst` is pre-read only
- `Moderator` is deterministic and rule-based in MVP
- `Arbiter` may not invent new evidence
- unlimited full-mesh debate is forbidden
- bounded rounds only
- debate-time prompts and persisted debate artifacts must be in English
- all debate artifacts remain typed and ref-linked to snapshot evidence

### 8.3 Critic-pass contract
Two explicit critic passes are required:
1. `Risk Manager` review
2. `Portfolio Manager challenger pass`

The PM challenger pass must:
- occur before final PM House View synthesis
- remain distinct from final House View synthesis
- challenge the debate record rather than silently collapsing into synthesis

## 9. Required outputs
Each completed session must produce:
- U.S. House View
- Korea House View
- explicit U.S. -> Korea spillover interpretation
- Dissent
- Debate Trace
- Claim Survival
- Delta vs previous completed session
- typed debate record with provenance refs

## 10. MVP UI contract
The MVP UI is intentionally narrow. Required panels are:
1. minimal world map
2. full recent-run conversation panel
3. short latest-analysis summary
4. final House View panel
5. debate detail drill-down panel

### UI rules
- debate structure appears before the summary
- pre-read content is visually distinct from debate rounds
- unresolved disputes and dissent remain visible
- Korea conclusions visibly reference U.S. spillover
- the user can inspect partial results while the session runs
- the map stays minimal: markers/highlighted regions only, no geo-analytics platform

### Post-MVP defer list
Do not require these dedicated surfaces for the first implementation slice:
- Committee Grid
- Debate Matrix
- Claim Board
- dedicated Debate Trace workspace
- full Evidence Drill-Down workspace

Those artifact concepts still exist in MVP data; only the dedicated richer surfaces are deferred.

## 11. API and streaming contract
The backend must provide, at minimum:
- manual session creation/start and retrieval
- artifact retrieval for a completed or in-progress session
- SSE progress/events stream for one active run

Minimum API surface to support implementation planning:
- `POST /sessions` — create/start a session only from an explicit user action
- `GET /sessions/{session_id}` — fetch session status/summary
- `GET /sessions/{session_id}/artifacts` — fetch typed artifacts for drill-down
- `GET /sessions/{session_id}/events` — SSE progress stream

### Manual-trigger requirement
- the MVP must not auto-start a run on page load, refresh, hydration, polling, or background scheduling
- a run begins only when the user explicitly invokes the start action for a session
- the API/web contract must make the manual trigger boundary obvious and testable

### Progress visibility requirements
The stream must make these stages observable enough for partial-run inspection:
- collection started/completed
- snapshot built
- packets built / sufficiency result
- regime brief ready
- debate rounds progressing
- risk review complete
- arbiter complete
- PM challenger pass complete
- final House View complete
- persistence complete

## 12. Storage contract
Persistence is local-first:
- SQLite for session/artifact metadata
- filesystem artifact storage for typed JSON artifacts/checkpoints as needed

Storage must preserve ref-based consistency between:
- snapshot evidence universe
- packets
- debate messages and typed debate artifacts
- final outputs shown in the UI

## 13. Delivery phases
### Phase 0 — planning freeze
- treat the adopted-decisions file as binding
- keep PRD and test spec aligned to that contract

### Phase 1 — bootstrap and specs
- monorepo skeleton
- FastAPI health route
- Vite shell
- lint/typecheck/test baseline
- versioned spec files and role prompt files

### Phase 2 — models and graph state
- canonical enums and artifact models
- JSON-native committee state
- debate/provenance message contracts

### Phase 3 — evidence plane
- collectors for FRED / ECOS / KOSIS / GDELT / market proxy / isolated Naver fallback
- translation / normalization / dedupe / scoring
- snapshot builder
- packet builder and sufficiency checks

### Phase 4 — runtime
- model router and structured output helpers
- prompt loader
- validators
- regime/opening/moderator/attack/rebuttal/risk/arbiter/PM challenge/synthesis
- workflow/session runner

### Phase 5 — storage / API / SSE
- SQLite store
- artifact store
- session/artifact/events routes
- SSE progress streaming

### Phase 6 — frontend MVP
- five required MVP panels
- partial-run inspectability
- drill-down from House View/debate detail to typed artifacts/evidence refs

### Phase 7 — acceptance hardening
- prove artifact/UI consistency
- prove source-policy compliance
- close remaining acceptance gaps only

## 14. Acceptance criteria
1. One run completes from explicit user-trigger to persisted House View without violating locked source/fallback rules.
2. Evidence, Snapshot, Packet, DebateMessage, and final outputs stay ref-linked and provenance-inspectable.
3. The preprocessing order is preserved exactly, and the snapshot freezes before debate.
4. Packet sufficiency blocks debate when required coverage is missing.
5. The canonical role roster is present, with Macro Regime Analyst pre-read only and deterministic Moderator behavior.
6. Risk Manager review and PM challenger pass both occur, and the PM challenger pass is distinct from final synthesis.
7. The frontend renders all five required MVP panels and exposes debate-first navigation.
8. Completed UI state matches persisted typed artifacts.
9. Korea-facing outputs explicitly include U.S. -> Korea spillover.
10. No speculative abstraction layers are introduced beyond those already justified by BUILD.
11. The product remains manual-trigger: no run starts without an explicit user action.

## 15. Primary risks and mitigations
- **Spec/plan drift** -> keep the adopted-decisions file as the binding source of truth for this slice
- **UI scope creep** -> enforce the five-panel MVP and defer richer dedicated surfaces
- **fallback-path sprawl** -> isolate Naver fallback in one module and keep GDELT primary
- **provenance drift** -> enforce ref-based contracts and artifact/UI consistency checks
- **critic-pass collapse** -> implement and test PM challenger as a separate runtime stage


The frontend must include a Final House View panel.
