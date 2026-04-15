# AI Analyst War Room MVP — Adopted Decisions for Codex

**Status:** binding MVP decisions for implementation
**Audience:** Codex / AI coding agents
**Canonical language:** English

## 0. How to use this file

This file freezes the MVP decisions that were settled after PRD / test-spec review.

Use it with:
- `docs/prd-ai-analyst-war-room.md`
- `docs/test-spec-ai-analyst-war-room.md`
- `docs/SPEC.md`
- `docs/BUILD.md`
- workspace `AGENTS.md`

If this file conflicts with older notes or scaffold-era assumptions, this file wins for the current MVP slice.

## 1. Product identity

The product is a **committee-driven macro war room**, not a summarizer.

The MVP must:
- cover **United States + South Korea**
- make **U.S. -> Korea spillover** explicit in Korea-facing conclusions
- start every run from one **frozen evidence snapshot**
- store debate as **typed, ref-linked artifacts**
- show **debate structure before summary**
- preserve **House View, Dissent, Debate Trace, Claim Survival, and Delta**

The MVP is:
- single-user
- auth-free
- manual-trigger
- local-first

## 2. Locked implementation decisions

### 2.1 Gate A — code structure
Use **A1 (domain-first)**.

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
- fallback: CSV fixtures for deterministic tests and degraded operation

Rules:
- daily data is sufficient for MVP
- `EWY` is allowed
- `EWZ` is forbidden

### 2.3 Gate C — AI data consumption
Adopt:
- **C1** = snapshot + role-targeted packets with refs
- **P1** = typed debate messages with `evidence_refs[]` and `short_data_used_note`

Persistence rule:
- canonical storage is **ref-based**
- evidence is stored once in the snapshot universe
- packets and debate artifacts point to evidence by ref
- prompt assembly may materialize ephemeral bundles at runtime, but embedded evidence copies are **not** the persisted contract

## 3. Preprocessing contract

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

Rules:
- translation happens **once during snapshot build**
- failed translation items may be stored for audit but **must not** enter debate packets
- news scoring must be deterministic and auditable in code
- the snapshot freezes **before** debate begins
- no debate stage may re-fetch, re-translate, or create a second evidence universe after freeze

## 4. Debate and runtime contract

### 4.1 Canonical runtime roles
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

### 4.2 Hard runtime rules
- `Macro Regime Analyst` is pre-read only
- `Moderator` is deterministic and rule-based in MVP
- `Arbiter` may not invent new evidence
- unlimited full-mesh debate is forbidden
- bounded rounds only
- debate-time prompts and persisted debate artifacts must be in English
- all debate artifacts remain typed and ref-linked to snapshot evidence

### 4.3 Critic-pass requirement
Two explicit critic passes are required:
1. `Risk Manager`
2. `Portfolio Manager` challenger pass before final synthesis

The PM challenger pass must remain distinct from final PM House View synthesis.

## 5. Output and UI contract

Required MVP panels:
- minimal world map
- full recent-run conversation panel
- short latest-analysis summary
- final House View panel
- debate detail drill-down panel

UI rules:
- debate appears before summary
- pre-read is visually distinct from debate
- unresolved disputes remain visible
- dissent remains visible
- Korea outputs explicitly show U.S. -> Korea spillover

Post-MVP only:
- Committee Grid
- Debate Matrix
- Claim Board
- dedicated Debate Trace surface
- full Evidence Drill-Down workspace

## 6. Canonical object meanings

Implement to these meanings:
- `Evidence`: the smallest canonical fact-bearing object usable in debate, with provenance, normalized English fields, category/country scope, translation status, deterministic scoring, and source linkability
- `Snapshot`: the immutable evidence universe for one session
- `Packet`: a role-targeted ref-based view over the frozen snapshot
- `DebateMessage`: the typed conversation unit shown in the conversation panel, including `evidence_refs[]` and `short_data_used_note`

Required packet buckets:
- `US_PACKET`
- `KR_PACKET`
- `GLOBAL_SPILLOVER_PACKET`

Routing rules:
- U.S. managers use U.S. + spillover context
- Korea managers use Korea + U.S. + spillover context
- Korea routing must include at least one U.S. rates item and one USD item
- debate may not start if packet sufficiency fails

## 7. Hard implementation rules

Do not reinterpret the MVP into:
- a generic macro dashboard
- a generic chat assistant
- a generic RAG system
- a live trading engine
- a plugin-based agent playground

Keep the implementation:
- local-first
- debate-first
- manual-trigger only
- concrete and KISS/YAGNI aligned
- faithful to the ref-based storage contract

## 8. Final concise directive

Build the smallest concrete implementation that proves the committee workflow end to end:
source collection -> frozen snapshot -> role-targeted packets -> bounded ref-linked debate -> House View + dissent + drill-down + delta, with local persistence and SSE progress visibility.
