# BUILD — Lean Architecture and Delivery Plan

This file is the authoritative engineering contract for MVP.

## 1. Scope

This build plan covers only the engineering work needed for the current MVP:
- local-first session execution
- typed debate runtime
- FastAPI backend
- React/Vite frontend
- SQLite + filesystem persistence
- SSE progress streaming

## 2. Non-goals

Do not build the following into MVP unless a current acceptance criterion explicitly requires them:
- cloud storage backends
- repository interfaces for hypothetical future backends
- provider factories for hypothetical model vendors
- plugin systems
- generic registries or manager frameworks
- generic workflow DSLs
- vector DB or RAG infrastructure
- WebSockets
- background schedulers
- multi-user auth
- admin UI
- cloud adapter stubs
- broad cleanup unrelated to the current slice

## 3. Constraints

- one repo
- one FastAPI app
- one React/Vite app
- one LangGraph workflow
- one JSON-native committee state
- local-first persistence in MVP
- English-normalized debate artifacts
- no hardcoded model IDs in workflow nodes
- no paid data vendors in MVP
- tasks should stay small, direct, and reversible

## 4. Simplicity / design principles

### Decision order
**KISS > YAGNI > DRY**.

### KISS
- Prefer the smallest viable module set.
- Prefer concrete domain modules over reusable infrastructure.
- Prefer functions and plain modules over framework-like classes.
- Prefer modifying the current file or module before adding a new one.

### YAGNI
- Build only what current acceptance criteria need now.
- Defer portability work until a second real backend or provider actually exists.
- Defer generic shared utilities until real duplication appears.

### DRY
Apply DRY only after the rule of three.
- two similar call sites may remain duplicated
- extract only on the third real repetition, or when current duplication already causes defects

### Allowed abstractions now
Only the following abstractions are justified by current MVP behavior:
1. **translation module** — because the product already requires a primary path plus one fallback path
2. **market-proxy module** — because the product already requires one default source plus one CSV fixture fallback
3. **model router** — because the product already requires low-cost and synthesis model tiers

Everything else should stay concrete until direct need appears.

### Abstraction gate
Before adding any new abstraction, all of the following must be true:
1. the task cannot be solved cleanly inside the current file or module boundary
2. there are at least 3 real call sites now, or 2 materially different consumers now
3. the abstraction removes more complexity than it introduces
4. the name is tied to current domain behavior, not hypothetical future reuse
5. the shared behavior can be proven with tests or direct checks now

If any item fails, keep the code direct.

### Dependency gate
Before adding any dependency, all of the following must be true:
1. the standard library and current dependencies are materially insufficient
2. the dependency solves a current requirement, not a possible future one
3. the operational and maintenance cost is justified
4. the change is still the smallest viable solution

If any item fails, do not add the dependency.

## 5. Concrete architecture

### Repo structure
```text
repo/
  README.md
  AGENTS.md
  docs/
  spec/
  src/
    warroom/
      config/
      models/
      collectors/
      evidence/
      llm/
      agents/
      graph/
      services/
      storage/
  apps/
    api/
    web/
  tests/
  scripts/
```

### Current MVP modules

#### `src/warroom/config`
- `settings.py` — environment and runtime settings
- `roles.py` — one small, concrete role map if runtime code needs role metadata beyond prompt files

Do not build a registry service unless runtime behavior proves the simple role map is no longer enough.

#### `src/warroom/models`
- Pydantic models and enums only

#### `src/warroom/collectors`
- `us/fred.py`
- `kr/ecos.py`
- `kr/kosis.py`
- `global/gdelt.py`
- `providers/market_proxy.py`

`market_proxy.py` may contain direct branching over the configured source and CSV fallback.
Do not turn it into a plugin or adapter framework.

#### `src/warroom/evidence`
- `translate.py`
- `normalize.py`
- `dedupe.py`
- `scoring.py`
- `packet_builder.py`

#### `src/warroom/llm`
- `client.py` — concrete MVP model client setup
- `model_router.py` — choose low-cost vs synthesis model IDs from config
- `structured_output.py` — validation, repair, and single-step escalation logic

Do not add a provider factory unless multiple real model-provider clients exist in current code.

#### `src/warroom/agents`
- `macro_regime_analyst.py`
- `opening.py`
- `moderator.py`
- `attack.py`
- `rebuttal.py`
- `risk_manager.py`
- `arbiter.py`
- `portfolio_manager.py`

#### `src/warroom/graph`
- `state.py`
- `workflow.py`

Keep bootstrap logic inside `workflow.py` unless a separate bootstrap file becomes necessary now.

#### `src/warroom/services`
- `snapshot_builder.py`
- `checkpoints.py`
- `validators.py`
- `session_runner.py`
- `claim_survival.py`
- `debate_trace.py`
- `delta.py`

#### `src/warroom/storage`
- `sqlite_store.py`
- `artifact_store.py`

Use concrete local storage in MVP.
Do not add `interfaces.py`, Firestore, or GCS code until a second real storage backend is being implemented.

#### `apps/api`
- `main.py`
- `routes/sessions.py`
- `routes/artifacts.py`
- `routes/events.py`
- thin API schemas only if they reduce duplication now

#### `apps/web`
- typed fetch layer
- screens and components for the required war-room views

## 6. Boundaries

### Allowed direction
- `apps/api` -> `src/warroom/services`
- `src/warroom/services` -> `src/warroom/{models,evidence,llm,agents,graph,storage,config}`
- `src/warroom/graph` -> `src/warroom/{models,agents,services}`
- `apps/web` -> API contract only

### Forbidden direction
- `src/warroom/agents` -> `apps/api`
- `src/warroom/collectors` -> prompt-loading logic
- `src/warroom/storage` -> debate logic
- `apps/web` -> Python runtime imports
- `apps/api` -> raw collector orchestration inside route handlers

## 7. Runtime and state contract

### State contract
Graph state must be JSON-native.

#### Replace fields
- `session`
- `snapshot`
- `regime_brief`
- `risk_review`
- `house_view`
- `metadata`

#### Append fields
- `claims`
- `challenge_assignments`
- `attacks`
- `rebuttals`
- `verdicts`
- `delta`
- `checkpoints`
- `errors`

Boundary rule:
- validate with Pydantic first
- serialize with `model_dump()`
- then write to graph state

### Checkpoint moments
- after snapshot build
- after openings
- after attacks
- after rebuttals
- after arbitration

### Model/runtime policy
- model IDs are config-driven
- low-cost committee work defaults to Flash-Lite
- synthesis and arbitration may use Flash when needed
- workflow nodes must not hardcode model IDs

## 8. Persistence, streaming, and recovery

### Persistence
MVP local path:
- SQLite for metadata and session indexing
- local filesystem for JSON artifacts and raw blobs

This is enough for the current MVP.
Revisit storage abstraction only when a second backend is being built for real.

### Streaming
Use SSE in MVP.

Required behaviors:
- monotonic event sequence
- replay support with `Last-Event-Id`
- keep last 100 events in memory for replay
- keep-alive at least every 15 seconds
- polling fallback when replay misses or reconnect fails

Do not add WebSockets unless SSE demonstrably fails the runtime window and replay plus polling cannot solve it.

### Recovery
- if PM synthesis fails after upstream artifacts exist, preserve artifacts and mark `needs_manual_review`
- failed source family does not fail the session unless packet sufficiency fails
- failed translation item is excluded from packets
- failed node records typed error in state

## 9. API contract

### Identity rules
- `session_id` is stable per run
- `room_id` is stable per logical room
- delta compares against the most recent **completed** session with the same `room_id`
- if no previous completed session exists, delta must be present but empty

### Minimum endpoints

#### Session lifecycle
- `POST /api/sessions`
- `GET /api/sessions`
- `GET /api/sessions/{session_id}`
- `POST /api/sessions/{session_id}/run`

#### Evidence and artifacts
- `GET /api/sessions/{session_id}/evidence`
- `GET /api/evidence/{evidence_id}`
- `GET /api/sessions/{session_id}/regime-brief`
- `GET /api/sessions/{session_id}/claims`
- `GET /api/sessions/{session_id}/challenge-assignments`
- `GET /api/sessions/{session_id}/attacks`
- `GET /api/sessions/{session_id}/rebuttals`
- `GET /api/sessions/{session_id}/risk-review`
- `GET /api/sessions/{session_id}/verdicts`
- `GET /api/sessions/{session_id}/claim-survival`
- `GET /api/sessions/{session_id}/debate-trace`
- `GET /api/sessions/{session_id}/house-view`
- `GET /api/sessions/{session_id}/delta`

#### Streaming
- `GET /api/sessions/{session_id}/events`

### Session statuses
- `created`
- `running`
- `completed`
- `failed`
- `needs_manual_review`

### Required event types
- `session_started`
- `snapshot_built`
- `regime_brief_completed`
- `openings_completed`
- `challenge_assignments_completed`
- `attacks_completed`
- `rebuttals_completed`
- `risk_review_completed`
- `verdicts_completed`
- `house_view_completed`
- `checkpoint_saved`
- `session_needs_manual_review`
- `session_failed`
- `session_completed`

### SSE envelope
Every SSE event must include:
- `event_id`
- `sequence`
- `event_type`
- `session_id`
- `room_id`
- `status`
- `timestamp`
- optional `round_name`
- optional `artifact_refs`
- optional `message`
- optional `retry_ms`

### Error envelope
All API errors use one minimal shape:
- `error_code`
- `message`
- optional `details`
- optional `session_id`
- optional `retryable`

## 10. Phase plan

### Phase 0 — Bootstrap
Output:
- repo skeleton
- FastAPI health route
- Vite placeholder
- lint, typecheck, and test baseline

Stop condition:
- backend boots
- frontend boots
- baseline commands run locally

### Phase 1 — Spec files, models, and state
Output:
- versioned spec YAML files
- role prompt files
- enums and core Pydantic models
- reducer-safe committee state

Stop condition:
- core product ambiguity is closed
- JSON round-trip passes
- append and replace semantics are proven

### Phase 2 — Evidence plane
Output:
- collectors
- translation
- normalizer
- deduper
- scorer
- packet builder
- snapshot builder

Stop condition:
- snapshot builds deterministically from fixtures or mocks
- packet sufficiency works
- failed translation items are excluded

### Phase 3 — Runtime and debate engine
Output:
- model router and client setup
- structured-output helper
- prompt loader
- validators
- checkpoint service
- regime brief, openings, moderator, attacks, rebuttals, risk review, arbiter, PM synthesis
- claim survival and debate trace

Stop condition:
- full committee rounds run from snapshot to house view

### Phase 4 — Storage and API
Output:
- local SQLite metadata store
- local artifact store
- session runner
- session and artifact routes
- SSE route with replay and keep-alive

Stop condition:
- a session can be created, run, inspected, and resumed locally

### Phase 5 — Frontend and hardening
Output:
- minimal world map
- full recent-run conversation panel
- short latest-analysis summary
- final House View panel
- debate detail drill-down panel
- regression and recovery tests
- logging
- Docker baseline

Stop condition:
- the five required MVP panels work against the live local API
- debate-first UX and partial-run inspection work end to end

## 11. Acceptance criteria

- the implementation stays inside current MVP scope
- no speculative backend or provider abstractions are introduced
- all current acceptance criteria in `SPEC.md` are satisfied
- recovery and SSE behavior are directly testable
- frontend binds to typed backend contracts

## 12. Risks

- Korea series IDs may need live correction during implementation
- Flash-Lite structured output may need schema simplification or fallback
- SSE behavior may degrade on long manual runs if replay is not correct
- local persistence can drift if checkpoint and artifact writes are not kept explicit and simple

## 13. Verification

Planned repository commands:
- Python lint: `ruff check .`
- Python typecheck: `mypy src`
- Python tests: `pytest`
- Frontend lint: `pnpm -C apps/web lint`
- Frontend typecheck: `pnpm -C apps/web typecheck`
- Frontend tests: `pnpm -C apps/web test`

A slice is not done until the relevant checks for that slice pass and the code remains the smallest viable solution.
