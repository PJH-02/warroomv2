# TASKS — Lean Development Breakdown

This is a deliberately lean task set.
It stays separate from `SPEC.md` and `BUILD.md` because execution order is operational, not conceptual.

## Task execution rules

- one task at a time
- target at most 3 source files per task
- every task must include a test or verification command
- prefer direct fixes over broad cleanup
- do not introduce abstraction unless the task explicitly needs it now
- if a task suggests a new interface, factory, registry, or provider layer, stop and re-check `BUILD.md` first

## Global non-goals for tasks

Do not spend task budget on:
- hypothetical future backends
- generic plugin systems
- abstract base classes
- config surface for imagined variants
- cloud adapter stubs
- refactors unrelated to the current acceptance criteria

---

## Phase 0 — Bootstrap

### T0-1
**Goal:** initialize clean monorepo skeleton
**Create:** `apps/api`, `apps/web`, `src/warroom`, `tests`, `docs`, `spec`
**Verify:** `find apps src tests docs spec -maxdepth 1 -type d | sort`
**Done when:** repo tree matches `BUILD.md`.

### T0-2
**Goal:** create FastAPI health app
**Create:** `apps/api/main.py`, `tests/api/test_health.py`
**Verify:** `pytest tests/api/test_health.py`
**Done when:** `GET /health` returns 200.

### T0-3
**Goal:** create Vite placeholder app
**Create:** minimal `apps/web` shell, `apps/web/src/App.tsx`
**Verify:** `pnpm -C apps/web typecheck`
**Done when:** placeholder renders without runtime crash.

### T0-4
**Goal:** wire lint, typecheck, and test baseline
**Modify:** `pyproject.toml`, `apps/web/package.json`, one local run script or Makefile
**Verify:** `ruff check . && mypy src && pytest`
**Done when:** planned repository commands exist and run locally.

---

## Phase 1 — Specs, models, and state

### T1-1
**Goal:** create the required versioned spec files
**Create:** `spec/series_catalog.yaml`, `spec/asset_scope_registry.yaml`, `spec/tag_registry.yaml`
**Verify:** `python - <<'PY'
import yaml
for p in ['spec/series_catalog.yaml','spec/asset_scope_registry.yaml','spec/tag_registry.yaml']:
    yaml.safe_load(open(p))
print('ok')
PY`
**Done when:** all three files load and include the MVP keys from `SPEC.md`.

### T1-2
**Goal:** create per-role prompt files only for the current roster
**Create:** `spec/agents/*.md`
**Verify:** `ls spec/agents/*.md | wc -l`
**Done when:** one role file exists for each current MVP role and nothing more.

### T1-3
**Goal:** create canonical enums
**Create:** `src/warroom/models/enums.py`, `tests/unit/test_enums.py`
**Verify:** `pytest tests/unit/test_enums.py`
**Done when:** enum values match `SPEC.md`.

### T1-4
**Goal:** create core artifact models
**Create:** `src/warroom/models/evidence.py`, `src/warroom/models/regime_brief.py`, `src/warroom/models/claim.py`
**Verify:** targeted model tests
**Done when:** model validation covers required fields and score bounds.

### T1-5
**Goal:** create remaining debate and session models
**Create:** `src/warroom/models/attack.py`, `src/warroom/models/rebuttal.py`, `src/warroom/models/session.py`
**Modify:** add the remaining model modules under `src/warroom/models/`
**Verify:** model validation tests
**Done when:** all MVP artifacts in `SPEC.md` have concrete models.

### T1-6
**Goal:** create reducer-safe `CommitteeState`
**Create:** `src/warroom/graph/state.py`, `tests/graph/test_state.py`
**Verify:** `pytest tests/graph/test_state.py`
**Done when:** append and replace semantics work and JSON round-trip passes.

---

## Phase 2 — Evidence plane

### T2-1
**Goal:** create the translation module
**Create:** `src/warroom/evidence/translate.py`, `tests/unit/test_translate.py`
**Verify:** `pytest tests/unit/test_translate.py`
**Done when:** primary, fallback, and failure behavior are covered.

### T2-2
**Goal:** create normalizer and deduper
**Create:** `src/warroom/evidence/normalize.py`, `src/warroom/evidence/dedupe.py`, tests
**Verify:** targeted evidence tests
**Done when:** normalized English fields are produced and dedupe is deterministic.

### T2-3
**Goal:** create deterministic scorer
**Create:** `src/warroom/evidence/scoring.py`, `tests/unit/test_scoring.py`
**Verify:** `pytest tests/unit/test_scoring.py`
**Done when:** source quality and importance formulas match `SPEC.md`.

### T2-4
**Goal:** create FRED collector
**Create:** `src/warroom/collectors/us/fred.py`, `tests/unit/test_fred.py`
**Verify:** `pytest tests/unit/test_fred.py`
**Done when:** mocked FRED series fetch succeeds for the required U.S. keys.

### T2-5
**Goal:** create ECOS collector
**Create:** `src/warroom/collectors/kr/ecos.py`, `tests/unit/test_ecos.py`
**Verify:** `pytest tests/unit/test_ecos.py`
**Done when:** mocked ECOS fetch succeeds for the required Korea keys.

### T2-6
**Goal:** create KOSIS collector
**Create:** `src/warroom/collectors/kr/kosis.py`, `tests/unit/test_kosis.py`
**Verify:** `pytest tests/unit/test_kosis.py`
**Done when:** mocked KOSIS fetch succeeds for the required Korea keys.

### T2-7
**Goal:** create the minimal market-proxy module
**Create:** `src/warroom/collectors/providers/market_proxy.py`, `tests/unit/test_market_proxy.py`
**Verify:** `pytest tests/unit/test_market_proxy.py`
**Done when:** configured source works, CSV fallback works, and `EWZ` is rejected.

### T2-8
**Goal:** create GDELT collector
**Create:** `src/warroom/collectors/global/gdelt.py`, `tests/unit/test_gdelt.py`
**Verify:** `pytest tests/unit/test_gdelt.py`
**Done when:** query template behavior, retry policy, and article cap are covered.

### T2-9
**Goal:** create packet builder
**Create:** `src/warroom/evidence/packet_builder.py`, `tests/unit/test_packet_builder.py`
**Verify:** `pytest tests/unit/test_packet_builder.py`
**Done when:** packet sufficiency fails fast on missing minimum coverage.

### T2-10
**Goal:** create snapshot builder
**Create:** `src/warroom/services/snapshot_builder.py`, `tests/integration/test_snapshot_builder.py`
**Verify:** `pytest tests/integration/test_snapshot_builder.py`
**Done when:** end-to-end mocked snapshot build works.

---

## Phase 3 — Runtime and debate engine

### T3-1
**Goal:** create one small role metadata module only if runtime code needs it
**Create:** `src/warroom/config/roles.py`
**Verify:** import check or direct unit test
**Done when:** current role metadata loads without a registry service.

### T3-2
**Goal:** create model router and concrete LLM client setup
**Create:** `src/warroom/llm/model_router.py`, `src/warroom/llm/client.py`, tests
**Verify:** targeted LLM config tests
**Done when:** low-cost and synthesis model routing are config-driven.

### T3-3
**Goal:** create structured-output helper
**Create:** `src/warroom/llm/structured_output.py`, `tests/unit/test_structured_output.py`
**Verify:** `pytest tests/unit/test_structured_output.py`
**Done when:** validation, repair, and single-step escalation are covered.

### T3-4
**Goal:** create prompt loader
**Create:** `src/warroom/prompts/loader.py`, `tests/unit/test_prompt_loader.py`
**Verify:** `pytest tests/unit/test_prompt_loader.py`
**Done when:** constitution, identity, session, and task layers compose correctly.

### T3-5
**Goal:** create role-integrity validators
**Create:** `src/warroom/services/validators.py`, `tests/unit/test_validators.py`
**Verify:** `pytest tests/unit/test_validators.py`
**Done when:** invalid role behavior is rejected.

### T3-6
**Goal:** create checkpoint service
**Create:** `src/warroom/services/checkpoints.py`, `tests/unit/test_checkpoints.py`
**Verify:** `pytest tests/unit/test_checkpoints.py`
**Done when:** save and restore preserve state identity.

### T3-7
**Goal:** create regime brief and opening nodes
**Create:** `src/warroom/agents/macro_regime_analyst.py`, `src/warroom/agents/opening.py`, tests
**Verify:** targeted node tests
**Done when:** a valid `RegimeBrief` and cited opening claims are produced.

### T3-8
**Goal:** create deterministic moderator logic
**Create:** `src/warroom/agents/moderator.py`, `tests/unit/test_moderator.py`
**Verify:** `pytest tests/unit/test_moderator.py`
**Done when:** scoring formulas and budget rules are deterministic.

### T3-9
**Goal:** create attack and rebuttal nodes
**Create:** `src/warroom/agents/attack.py`, `src/warroom/agents/rebuttal.py`, tests
**Verify:** targeted node tests
**Done when:** attacks cite evidence and rebuttals respect allowed resulting actions.

### T3-10
**Goal:** create risk, arbiter, and PM synthesis nodes
**Create:** `src/warroom/agents/risk_manager.py`, `src/warroom/agents/arbiter.py`, `src/warroom/agents/portfolio_manager.py`
**Verify:** targeted node tests
**Done when:** risk output, evidence-bounded arbitration, and dissent-preserving PM output work.

### T3-11
**Goal:** create claim survival and debate trace derivation
**Create:** `src/warroom/services/claim_survival.py`, `src/warroom/services/debate_trace.py`, tests
**Verify:** targeted service tests
**Done when:** derived artifacts are complete and ordered.

### T3-12
**Goal:** wire the full workflow
**Create:** `src/warroom/graph/workflow.py`, `tests/integration/test_workflow.py`
**Modify:** `src/warroom/services/session_runner.py`
**Verify:** `pytest tests/integration/test_workflow.py`
**Done when:** a mocked run completes from snapshot to house view.

---

## Phase 4 — Storage and API

### T4-1
**Goal:** implement local SQLite metadata store
**Create:** `src/warroom/storage/sqlite_store.py`, `tests/integration/test_sqlite_store.py`
**Verify:** `pytest tests/integration/test_sqlite_store.py`
**Done when:** session and artifact metadata CRUD works.

### T4-2
**Goal:** implement local artifact store
**Create:** `src/warroom/storage/artifact_store.py`, `tests/integration/test_artifact_store.py`
**Verify:** `pytest tests/integration/test_artifact_store.py`
**Done when:** JSON artifact save and load works for checkpoints and debate artifacts.

### T4-3
**Goal:** create session runner
**Create:** `src/warroom/services/session_runner.py`, `tests/integration/test_session_runner.py`
**Verify:** `pytest tests/integration/test_session_runner.py`
**Done when:** create, run, fetch, and delta-baseline behavior are covered.

### T4-4
**Goal:** create FastAPI session routes
**Create:** `apps/api/routes/sessions.py`, `tests/api/test_sessions.py`
**Verify:** `pytest tests/api/test_sessions.py`
**Done when:** create, list, fetch, and run endpoints work.

### T4-5
**Goal:** create artifact fetch routes
**Create:** `apps/api/routes/artifacts.py`, `tests/api/test_artifacts.py`
**Verify:** `pytest tests/api/test_artifacts.py`
**Done when:** evidence, claims, debate trace, and house view endpoints work.

### T4-6
**Goal:** create SSE events route
**Create:** `apps/api/routes/events.py`, `tests/api/test_events.py`
**Verify:** `pytest tests/api/test_events.py`
**Done when:** monotonic sequence, replay, and keep-alive are covered.

---

## Phase 5 — Frontend and hardening

### T5-1
**Goal:** create typed frontend fetch layer
**Create:** `apps/web/src/contracts/*`, tests
**Verify:** frontend typecheck
**Done when:** frontend uses typed session and artifact responses.

### T5-2
**Goal:** create session start flow, minimal world map, and live progress shell
**Create:** screen and component files, tests
**Verify:** frontend tests for explicit create-session and run-session flow
**Done when:** users can manually start a session, see live progress, and view minimal geographic status.

### T5-3
**Goal:** create recent-run conversation panel and latest-analysis summary
**Create:** screen and component files, tests
**Verify:** frontend tests for turn order, role labels, pre-read distinction, and summary rendering
**Done when:** debate structure appears before summary and the latest analysis is visible in MVP form.

### T5-4
**Goal:** create final House View panel and debate detail drill-down
**Create:** screen and component files, tests
**Verify:** frontend tests for house-view rendering, spillover visibility, and drill-down behavior
**Done when:** users can inspect final outputs and drill into debate detail without a separate post-MVP workspace.

### T5-5
**Goal:** add regression, recovery, and logging coverage
**Create:** regression and integration tests, one logging module if needed now
**Verify:** `pytest tests/regression tests/integration`
**Done when:** spillover enforcement, no evidence invention, dissent preservation, partial-run inspection, and checkpoint recovery are covered.

### T5-6
**Goal:** add Docker baseline only
**Create:** `Dockerfile` and minimal local run docs
**Verify:** local image build
**Done when:** the local MVP can be containerized without introducing cloud-specific code.
