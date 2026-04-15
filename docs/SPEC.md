# SPEC — AI Analyst War Room MVP

This file is the authoritative product contract for MVP.

## 1. Product identity

AI Analyst War Room is a **single-user macro committee application**.
It ingests U.S. and South Korea macro / market evidence, runs a bounded structured debate across
specialized roles, and produces an auditable house macro view.

It is **not**:
- a one-shot summarizer
- a chat-first assistant
- a live trading engine
- an order management system
- a portfolio sizing engine
- a backtesting product
- an unconstrained multi-agent playground

## 2. Scope

### In scope
- evidence collection and normalization
- frozen snapshot build
- packet sufficiency checks
- regime brief
- opening claims
- deterministic challenge selection
- attacks and rebuttals
- risk review
- arbitration
- final house view
- dissent
- claim survival
- debate trace
- delta vs previous completed session
- session API
- SSE progress streaming
- debate-first frontend

### Non-goals
Explicitly out of scope for MVP:
- automated trading
- order execution
- backtesting as product value
- multi-user auth or RBAC
- open-ended mesh debate
- paid data vendors as an MVP dependency
- background scheduler as an MVP prerequisite
- WebSockets as the default transport
- plugin systems
- generic debate frameworks
- speculative interfaces for possible future backends
- provider layers for hypothetical variants
- config flags for hypothetical needs
- broad architecture cleanup unrelated to current acceptance criteria

## 3. Constraints

- The product is a **committee debate engine**, not a summarizer.
- The product covers **United States + South Korea**.
- Korea conclusions must explicitly include **U.S. -> Korea spillover**.
- The visible product is the process: claims, attacks, rebuttals, verdicts, dissent, survival, and synthesis.
- Every session starts from one **frozen evidence snapshot**.
- Debate is stored as typed artifacts, not free-form transcript blobs.
- `Macro Regime Analyst` is pre-read only.
- `Moderator` is deterministic and rule-based in MVP.
- `Arbiter` may not invent new evidence.
- `Portfolio Manager` may synthesize only from the debate record, regime brief, and delta context.
- Unlimited full-mesh debate is forbidden.
- Debate-time prompts and persisted debate artifacts must be in English.
- `EWY` is an allowed Korea proxy; `EWZ` is forbidden.
- Provider-specific series IDs and market symbols must live in versioned config.
- Failed translation items may be stored for audit but must not enter debate packets.
- MVP is single-user, auth-free, manual-trigger only.

## 4. Simplicity / design principles

### Decision order
**KISS > YAGNI > DRY**.

### KISS
- Prefer the simplest implementation that satisfies current acceptance criteria.
- Prefer concrete domain code over generic reusable helpers.
- Prefer local readability over indirection.
- Prefer a small number of clear modules over framework-like structure.

### YAGNI
- Do not build for imagined future requirements.
- Do not make cloud portability, multi-provider support, or reusable debate infrastructure an MVP driver.
- Do not create extension points unless current product behavior needs them now.

### DRY
DRY follows the **rule of three**.
- Two similar call sites may remain duplicated.
- Extract only when the third repetition appears now, or duplication is already causing real defects.
- Avoid base classes and generic helpers unless the shared behavior is current and testable.

### Default code-shape preference
- prefer in-place edits to existing modules
- prefer deletion, inlining, and straightforward control flow over wrappers and indirection
- prefer creating a new file over introducing a new layer
- no new dependency without current necessity

## 5. Primary user and user jobs

### Primary user
A macro-focused solo operator who wants a rigorous internal committee workflow rather than a chat assistant,
stock screener, or generic summarizer.

### Core user jobs
1. Run an on-demand committee session from fresh evidence.
2. See disagreement before synthesis.
3. Validate that Korea views include U.S. spillover.
4. Drill down from final view to verdict to rebuttal or attack to claim to evidence.
5. Compare the current completed session with the previous completed session.

## 6. Canonical artifacts

Required artifact families:
- `Session`
- `Checkpoint`
- `Evidence`
- `RegimeBrief`
- `Claim`
- `ChallengeAssignment`
- `Attack`
- `Rebuttal`
- `RiskReview`
- `Verdict`
- `ClaimSurvival`
- `DebateTrace`
- `HouseView`
- `DeltaItem`

## 7. Canonical roles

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

## 8. Required outputs and UX rules

### Final output must include
- U.S. House View
- Korea House View
- U.S. -> Korea Spillover Interpretation
- Dissent
- Debate Trace
- Claim Survival
- Delta vs previous completed session

### Required MVP panels
- minimal world map
- full recent-run conversation panel
- short latest-analysis summary
- final House View panel
- debate detail drill-down panel

### Post-MVP defer list
The richer dedicated workstation surfaces are post-MVP:
- Committee Grid
- Debate Matrix
- Claim Board
- Debate Trace dedicated surface
- full Evidence Drill-Down workspace

### UX rules
- debate appears before summary
- pre-read is visually distinct from debate
- unresolved disputes remain visible
- dissent remains visible
- Korea and U.S. spillover is explicit
- claim survival is inspectable
- users can inspect partial results while the session runs

## 9. Data and evidence policy

### Source families
MVP uses only free official sources and free public market proxies.

Required source families:
- FRED
- BOK ECOS
- KOSIS
- GDELT DOC 2.0
- free market-proxy provider

Do not add paid vendors in MVP.

### Canonical evidence categories
- `macro_series`
- `official_release`
- `news`
- `x_post`
- `market_proxy`

Do not invent synonyms.

### Required U.S. semantic series keys
- `us.cpi_headline`
- `us.cpi_core`
- `us.pce_headline`
- `us.pce_core`
- `us.unemployment_rate`
- `us.nonfarm_payrolls`
- `us.initial_jobless_claims`
- `us.real_gdp`
- `us.real_consumption`
- `us.industrial_production`
- `us.policy_rate_effective`
- `us.ust_2y_yield`
- `us.ust_10y_yield`
- `us.ust_10y_2y_spread`
- `us.real_10y_yield`
- `us.broad_dollar_index`
- `us.sp500_index`
- `us.vix`

### Required Korea semantic series keys
- `kr.cpi_headline`
- `kr.cpi_core` if an official source is available; otherwise omission must be documented
- `kr.policy_rate`
- `kr.exports_total`
- `kr.exports_semiconductors`
- `kr.imports_total`
- `kr.trade_balance`
- `kr.industrial_production`
- `kr.manufacturing_production`
- `kr.unemployment_rate`
- `kr.consumer_sentiment`
- `kr.usdkrw_spot`
- `kr.govt_3y_yield`
- `kr.govt_10y_yield`
- `kr.kospi_index`
- `kr.kosdaq_index`

### Source hierarchy
Priority order:
1. official macro series
2. official releases
3. market proxies
4. news
5. curated social commentary

### Market proxy policy
Use one small market-proxy module because the current MVP needs:
- one default free source
- one CSV fixture fallback for deterministic tests

Rules:
- daily data is enough for MVP
- symbols live in versioned config
- `EWY` allowed
- `EWZ` forbidden
- use one consistent proxy choice per asset class inside a session
- do not turn this into a generic provider framework

### Translation policy
All debate-time artifacts must be in English.

Rules:
- translation happens once during snapshot build
- use one dedicated translation module because the current MVP needs a primary path and one fallback path
- preserve numerals, dates, units, ticker symbols, FX pairs, and institution names
- failed translations are excluded from debate packets
- translated output records provider and source language
- do not add a general translation plugin system

Default provider order:
1. Google Cloud Translation v3 when configured
2. Flash-Lite translation fallback
3. on double failure: mark `translation_status = "failed"`

### Evidence scoring policy
Scoring is deterministic and auditable in MVP.

`source_quality_score` base defaults:
- `macro_series`: `0.95`
- `official_release`: `0.90`
- `market_proxy`: `0.75`
- `news`: `0.55`
- `x_post`: `0.30`

Adjustments:
- `+0.03` if primary official domain
- `+0.02` if corroborated by another evidence item
- `-0.05` if aggregator or repost
- `-0.10` if low-trust or unverifiable

`importance_score` components:
- surprise
- spillover relevance
- asset relevance
- recency
- cross-source confirmation

Recommended formula:
```text
0.35 * surprise
+ 0.25 * spillover
+ 0.20 * asset_relevance
+ 0.10 * recency
+ 0.10 * confirmation
```

### Packet model
Required packets:
- `US_PACKET`
- `KR_PACKET`
- `GLOBAL_SPILLOVER_PACKET`

Routing rules:
- U.S. managers receive `US_PACKET`, `GLOBAL_SPILLOVER_PACKET`, and `RegimeBrief`
- Korea managers receive `KR_PACKET`, `US_PACKET`, `GLOBAL_SPILLOVER_PACKET`, and `RegimeBrief`
- Risk, Arbiter, and PM consume narrowed typed artifacts, not raw full packets by default

### Packet sufficiency
A session may not enter debate if any minimum is missing.

Minimum sufficiency:
- `US_PACKET`: at least 8 official macro or release items and 4 market proxies
- `KR_PACKET`: at least 8 official macro or release items and 4 market proxies
- `GLOBAL_SPILLOVER_PACKET`: at least 5 items spanning at least 2 spillover channels
- Korea routing must include at least one U.S. rates item and one USD item

### GDELT policy
Use GDELT for discovery, not as final truth.

Safe defaults:
- max 6 query families
- max 75 articles per query
- 2-second spacing between queries
- 30-second timeout
- 3 retries with exponential backoff
- 6-hour cache keyed by query hash + date
- GDELT failure alone does not fail the session

### Versioned spec expectation
Implementation must encode source IDs and symbols in versioned spec files such as:
- `spec/series_catalog.yaml`
- `spec/asset_scope_registry.yaml`
- `spec/tag_registry.yaml`

Do not scatter provider IDs in collectors or prompts.

## 10. Debate protocol

This workflow is fixed for MVP.

### Round overview
0. Session Build
0.5. Macro Pre-Read
1. Opening Claims
2. Moderator Challenge Selection
3. Attack Drafts
4. Rebuttals
5. Risk Review
6. Arbitration
7. PM Synthesis

### Round 0 — Session Build
Order:
1. collect evidence
2. normalize metadata
3. translate into English if needed
4. dedupe
5. score evidence
6. derive packets
7. freeze snapshot
8. persist snapshot
9. emit `snapshot_built`

Managers do not re-fetch the world after snapshot freeze.

### Round 0.5 — Macro Pre-Read
Run `Macro Regime Analyst` once.

Output:
- `RegimeBrief`

Rules:
- read-only downstream context
- not a debate claim
- cannot receive attacks or verdicts
- downstream nodes must cite evidence IDs, not the `RegimeBrief` itself

### Round 1 — Opening Claims
All market-facing managers run in parallel.

Each manager outputs `2-4` claims.

Each claim must include:
- `claim_id`
- `session_id`
- `manager_id`
- `country_scope`
- `asset_scope`
- `thesis`
- `stance`
- `confidence`
- `support_evidence_ids`
- `expected_counterarguments`

Hard rules:
- max 4 claims per manager
- min 2 supporting evidence IDs
- uncited claims are invalid
- Korea-facing claims must include U.S. spillover reasoning
- each payload must self-report whether required packets were present

### Round 2 — Moderator Challenge Selection
Moderator is deterministic and rule-based.

Score inputs:
- `impact_score`
- `consensus_score`
- `fragility_prior`
- `challenge_priority`

Formula intent:
- `impact_score`: asset scope importance + support evidence importance
- `consensus_score`: how much same-stance agreement exists in the same consensus group
- `fragility_prior`: low breadth, weak quality, weak corroboration
- `challenge_priority`: confidence + impact + consensus + fragility

Hard constraints:
- total attack budget = 10
- max 2 outgoing attacks per manager
- max 2 incoming attacks per claim
- max 1 attack from one attacker to one target claim
- at least 2 selected targets must be Korea-facing claims unless insufficient Korea claims exist
- strongest and highest-impact claims should be challenged first

Output:
- `ChallengeAssignment`

### Round 3 — Attack Drafts
Generate attacks in parallel after challenge assignments are fixed.

Each attack must include:
- `attack_id`
- `attacker_manager_id`
- `target_claim_id`
- `attack_type`
- `attack_text`
- `evidence_ids`
- `severity`

Rules:
- respect `required_attack_angle` when assigned
- cite at least one evidence item
- do not invent new source families
- use only snapshot evidence

### Round 4 — Rebuttals
Generate rebuttals after attacks are known.

Allowed actions:
- `keep`
- `reduce_confidence`
- `partial_retract`
- `split_claim`
- `add_evidence`
- `narrow_scope`
- `withdraw`

Each rebuttal must include:
- `rebuttal_id`
- `target_claim_id`
- `rebuttal_text`
- `evidence_ids`
- `revised_confidence`
- `resulting_action`

Rules:
- `withdraw` keeps history but makes the claim non-surviving
- `split_claim` must create explicit child claims
- rebuttals are routed to the original claim author deterministically

### Round 5 — Risk Review
Risk Manager reviews:
- all claims with `challenge_priority >= 0.60`
- additional unresolved claims selected by arbiter pre-filter
- hard cap: 10 claims

Output must cover:
- top portfolio risks
- top breakpoints
- top correlation shocks
- top liquidity or funding risks
- top policy surprise risks
- guardrail notes

### Round 6 — Arbitration
Arbiter assigns one verdict per debated claim.

Hard invalidation before LLM arbitration:
- fewer than 2 support evidence items
- missing required input packets
- Korea claim lacks explicit U.S. spillover reasoning
- attack or rebuttal cannot be repaired after schema failure
- claim was withdrawn

Allowed verdicts:
- `accepted`
- `weakened`
- `unresolved`
- `rejected`

Rules:
- use only typed claim data, attacks, rebuttals, risk notes, evidence refs, and validation flags
- no browsing
- no new evidence
- no material thesis rewrite

### Round 7 — PM Synthesis
PM receives:
- surviving claims
- unresolved disputes
- risk review
- previous-session delta
- regime brief

PM must output:
- U.S. base case
- U.S. upside case
- U.S. downside case
- Korea base case
- Korea upside case
- Korea downside case
- U.S. -> Korea spillover
- top risks
- top watch items
- dissent summary
- changed since last session

Rules:
- PM may synthesize only from the debate record
- PM may not invent uncited evidence
- PM must preserve dissent

### Parallelism rules
Parallelize:
- source-family ingestion
- opening claims
- attacks
- rebuttals

Keep sequential:
- snapshot build
- regime brief
- moderator selection
- risk review
- arbitration
- PM synthesis

## 11. Acceptance criteria

### Functional
- both U.S. and Korea packets build
- Korea-facing managers actually use U.S. evidence
- the full committee workflow runs from snapshot to house view
- structured debate artifacts are persisted and inspectable
- the final house view includes dissent, delta, claim survival, and debate trace

### Quality
- every claim is cited
- debate-time artifacts are English-normalized
- Moderator scoring is auditable
- Arbiter does not invent evidence
- Korea outputs visibly include U.S. spillover
- `EWZ` never appears in config, packets, or output

### UX
- debate appears before summary
- users can drill from synthesis to evidence
- users can inspect what changed versus the previous completed session
- partial progress is visible while a session runs

## 12. Risks

- Korea official-series IDs can still fail live verification.
- Translation environment availability can force more fallback usage.
- Flash-Lite structured output quality can be weaker than expected on some node schemas.
- SSE can be fragile over long session durations if replay and keep-alive are not implemented correctly.

## 13. Verification

The MVP is not done until all of the following are true:
- product acceptance criteria are satisfied
- relevant backend and frontend checks pass
- no speculative future-proofing remains in the implementation path
- any remaining abstraction is justified by current behavior and direct tests
