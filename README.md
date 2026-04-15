# AI Analyst War Room

AI Analyst War Room is a local-first macro-analysis MVP. It builds a frozen evidence
snapshot for U.S., Korea, and global spillover signals, runs a role-based investment
committee debate, persists typed artifacts, and shows the debate before the final
summary in a small web UI.

The project is intentionally narrow: one local FastAPI backend, one React/Vite
frontend, SQLite metadata, filesystem JSON artifacts, and Server-Sent Events (SSE)
for progress. It is single-user, auth-free, manual-trigger only, and designed for
inspectable local runs rather than cloud deployment.

## What the program does

A run follows this shape:

1. **Collect and normalize evidence** from configured U.S., Korea, global, and
   market-proxy sources.
2. **Freeze a snapshot** so every downstream claim can be traced to the same input set.
3. **Build role-targeted packets** for the current MVP committee roster.
4. **Run the debate workflow**: macro pre-read, opening claims, moderator challenge
   selection, attacks, rebuttals, risk review, arbitration, PM challenger pass, and
   final PM synthesis.
5. **Persist typed artifacts** locally: snapshot, committee state, House View,
   claim survival, debate trace, and delta against the previous completed run.
6. **Expose the result through API + UI** with a debate-first frontend, final House
   View, drill-down details, and live progress milestones.

## Active implementation note

The approved next slice is the **house-view-first globe integration** tracked in `.omx/plans/prd-warroomv2-house-view-first.md`. For the current code-to-plan gap analysis and rollout order, see `docs/house-view-first-integration-audit.md`.

The current frontend includes the required MVP panels:

- minimal world map / geographic evidence status
- live progress shell
- recent-run conversation panel
- short latest-analysis summary
- final House View panel
- debate detail drill-down panel

## Current MVP boundaries

Included now:

- local FastAPI API
- React/Vite web app
- typed frontend API contracts and fetch/SSE client
- deterministic committee workflow and typed Pydantic artifacts
- local SQLite metadata store
- local filesystem artifact store
- SSE replay and keep-alive route
- regression and recovery tests
- Docker baseline

Not included in the MVP:

- multi-user auth
- background scheduler
- WebSockets
- cloud storage adapters
- cloud deployment glue
- plugin systems
- vector database / RAG infrastructure
- provider abstraction layers for hypothetical future vendors

## Repository structure

```text
.
├── apps/
│   ├── api/                 # FastAPI app and route modules
│   │   ├── main.py
│   │   └── routes/
│   └── web/                 # React/Vite frontend
│       ├── src/
│       │   ├── api/         # typed API and SSE client
│       │   ├── components/  # MVP panels
│       │   ├── contracts/   # TypeScript API/artifact contracts
│       │   ├── fixtures/    # frontend test/demo fixtures
│       │   └── viewModels/  # UI view models and demo snapshot builder
│       └── test/            # dependency-free Node test files
├── src/warroom/
│   ├── agents/              # role nodes for debate phases
│   ├── collectors/          # FRED, ECOS, KOSIS, GDELT, market proxy collectors
│   ├── config/              # role metadata and runtime config helpers
│   ├── evidence/            # translation, normalization, dedupe, scoring, packet build
│   ├── graph/               # committee state and workflow orchestration
│   ├── llm/                 # model routing, client setup, structured-output helper
│   ├── models/              # Pydantic domain and artifact models
│   ├── prompts/             # prompt composition/loading
│   ├── services/            # snapshot/session/checkpoint/derived-artifact services
│   ├── storage/             # SQLite and filesystem artifact stores
│   └── logging.py           # small local logging helper
├── spec/                    # registries and role prompt specs
├── tests/                   # unit, integration, API, graph, regression, spec tests
├── docs/                    # product, build, task, and local-run documentation
├── Dockerfile
├── Makefile
└── pyproject.toml
```

## Runtime architecture

### Backend

`apps/api/main.py` builds the FastAPI app. By default it stores data under:

- `.warroom/metadata.sqlite3` for session/artifact metadata
- `.warroom/artifacts/` for JSON artifacts

Main API surfaces:

- `GET /health`
- `POST /api/sessions` — create a manual session
- `GET /api/sessions` — list sessions
- `GET /api/sessions/{session_id}` — fetch session metadata
- `POST /api/sessions/{session_id}/run` — run from a caller-provided frozen snapshot
- `GET /api/sessions/{session_id}/events` — SSE replay/keep-alive stream
- `GET /api/sessions/{session_id}/artifacts` — compact artifact bundle for drill-down UI
- artifact detail endpoints for evidence, claims, debate trace, House View, delta, etc.

### Frontend

`apps/web/src/App.tsx` implements the manual-trigger UI. It uses:

- `apps/web/src/contracts/index.ts` for typed backend contracts
- `apps/web/src/api/client.ts` for fetch helpers and SSE replay parsing
- `apps/web/src/components/WarRoomPanels.tsx` for the visible MVP panels
- `apps/web/src/viewModels/` for UI shaping and deterministic demo snapshot creation

The frontend starts a session only after the user clicks **Start manual session**.

### Core runtime

The core Python package lives under `src/warroom/`:

- collectors fetch or normalize source data,
- evidence services translate, normalize, score, dedupe, and packetize,
- workflow nodes produce claims, attacks, rebuttals, verdicts, risk review, and House View,
- storage and session services persist all inspectable artifacts.

## Requirements

Recommended local tools:

- Python 3.12+
- Node 22+
- pnpm
- Docker Desktop with WSL integration enabled, if using the Docker path

Python dependencies are declared in `pyproject.toml`. Frontend dependencies are declared in
`apps/web/package.json` and locked in `apps/web/pnpm-lock.yaml`.

## Setup

Use the command set for the shell you are actually using. The project works on
Windows through either **PowerShell** or **WSL**. If you are already in a path like
`/mnt/c/...`, you are using WSL and should follow the WSL/Linux commands.

### Windows PowerShell

From the repository root:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e .
pnpm -C apps/web install
```

If PowerShell blocks activation, allow it for the current session only and retry:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
```

If `py -3.12` is not available, install Python 3.12+ from python.org or use:

```powershell
python -m venv .venv
```

### WSL / Linux / macOS shell

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
pnpm -C apps/web install
```

Optional provider/data keys are documented in `.env.example`. Do not print or commit real keys.
The deterministic MVP test/demo path does not require a live AI API call.

Runtime mode defaults:
- `VITE_WARROOM_DATA_MODE=demo|live`
- `VITE_WARROOM_DEBATE_MODE=deterministic|llm`

For a true live run, the backend requires:
- `FRED_API_KEY`
- `ECOS_API_KEY`
- `KOSIS_API_KEY`
- `WARROOM_LLM_API_KEY` or `GEMINI_API_KEY`

## Run locally

### 1. Start the API

PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

WSL / Linux / macOS shell:

```bash
source .venv/bin/activate
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

Health check from PowerShell:

```powershell
curl.exe http://127.0.0.1:8000/health
```

Health check from WSL / Linux / macOS shell:

```bash
curl http://127.0.0.1:8000/health
```

### 2. Start the frontend

In another terminal, from the repository root:

```powershell
pnpm -C apps/web dev
```

Open the Vite URL shown in the terminal. If the API is not on the default same-origin setup,
set the frontend API base URL before starting Vite.

PowerShell:

```powershell
$env:VITE_API_BASE_URL = "http://127.0.0.1:8000"
pnpm -C apps/web dev
```

Windows `cmd.exe`:

```bat
set VITE_API_BASE_URL=http://127.0.0.1:8000
pnpm -C apps/web dev
```

WSL / Linux / macOS shell:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 pnpm -C apps/web dev
```

Then click **Start manual session** in the UI.

### Run locally in `live + llm` mode

Backend example:

```bash
export FRED_API_KEY=...
export ECOS_API_KEY=...
export KOSIS_API_KEY=...
export WARROOM_LLM_API_KEY=...
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

Frontend example:

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 \
VITE_WARROOM_DATA_MODE=live \
VITE_WARROOM_DEBATE_MODE=llm \
pnpm -C apps/web dev
```

## Run with Docker

Build the local image:

```powershell
docker build -t ai-analyst-war-room:local .
```

To bake `live + llm` frontend defaults into the image, pass build args:

```bash
docker build \
  --build-arg VITE_WARROOM_DATA_MODE=live \
  --build-arg VITE_WARROOM_DEBATE_MODE=llm \
  -t ai-analyst-war-room:local .
```

Run it with a local persistence directory.

PowerShell:

```powershell
docker run --rm -p 8000:8000 `
  -v "${PWD}\.warroom-docker:/app/.warroom" `
  ai-analyst-war-room:local
```

WSL / Linux / macOS shell:

```bash
docker run --rm -p 8000:8000 \
  -v "$PWD/.warroom-docker:/app/.warroom" \
  ai-analyst-war-room:local
```

For a true `live + llm` Docker run, also pass backend credentials:

```bash
docker run --rm -p 8000:8000 \
  -v "$PWD/.warroom-docker:/app/.warroom" \
  -e FRED_API_KEY=... \
  -e ECOS_API_KEY=... \
  -e KOSIS_API_KEY=... \
  -e WARROOM_LLM_API_KEY=... \
  ai-analyst-war-room:local
```

You may use `GEMINI_API_KEY` instead of `WARROOM_LLM_API_KEY` if that is the key your environment provides.

Helper command:

```bash
export FRED_API_KEY=...
export ECOS_API_KEY=...
export KOSIS_API_KEY=...
export WARROOM_LLM_API_KEY=... # or export GEMINI_API_KEY=...
make docker-live-llm
```

If `make` is unavailable in your shell, run the helper script directly:

```bash
bash scripts/run-live-llm-docker.sh
```

Check the API:

```powershell
curl.exe http://127.0.0.1:8000/health
```

Check the frontend:

```powershell
curl.exe http://127.0.0.1:8000/
```

Open `http://127.0.0.1:8000/` in a browser to use the built frontend from the same container.
Click **Start manual session** to generate the report panels.
If the UI shows an error, rebuild the image and restart the container so the running image matches the current code:

```powershell
docker build -t ai-analyst-war-room:local .
docker run --rm -p 8000:8000 `
  -v "${PWD}\.warroom-docker:/app/.warroom" `
  ai-analyst-war-room:local
```

If `docker` is not found in WSL, enable Docker Desktop WSL integration and retry.
If `docker` is not found in PowerShell, start Docker Desktop or install Docker Desktop first.

## Deploy the Docker image to Google Cloud Run

This container now serves:

- the API at `/api/*`
- the health check at `/health`
- the built frontend at `/`

Example deployment flow:

```bash
gcloud auth login
gcloud config set project YOUR_GCP_PROJECT_ID
gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com
gcloud builds submit --tag gcr.io/YOUR_GCP_PROJECT_ID/ai-analyst-war-room
gcloud run deploy ai-analyst-war-room \
  --image gcr.io/YOUR_GCP_PROJECT_ID/ai-analyst-war-room \
  --platform managed \
  --region us-central1 \
  --allow-unauthenticated \
  --port 8000
```

After deploy, Cloud Run prints a service URL like:

```text
https://ai-analyst-war-room-xxxxx-uc.a.run.app
```

Use it like this:

- frontend: `https://...run.app/`
- health: `https://...run.app/health`
- API: `https://...run.app/api/sessions`

## Verification commands

PowerShell and WSL can both run the same tool commands from the repository root:

```powershell
ruff check .
mypy src apps/api tests
pytest
pnpm -C apps/web typecheck
pnpm -C apps/web test
pnpm -C apps/web build
```

Makefile shortcuts work in WSL/Linux/macOS. On Windows PowerShell, use them only if
`make` is installed; otherwise run the explicit commands above.

```bash
make lint
make typecheck
make web-typecheck
make test
make verify
```

Notes:

- `pytest` includes API tests that use FastAPI `TestClient`.
- In some sandboxed WSL environments, `TestClient` can hang. When diagnosing that
  environment issue, use targeted non-`TestClient` checks plus direct route/service smoke tests,
  then rerun the full suite in a normal local shell.

## Local data and cleanup

Default runtime data is local and ignored by git:

- `.warroom/metadata.sqlite3`
- `.warroom/artifacts/`
- `.warroom-docker/` if you use the Docker command above

To reset local app data, stop the API and remove the relevant local data directory.
Do not delete `.omx/` unless you intentionally want to remove orchestration state.

## Documentation map

Read these when changing behavior:

1. `AGENTS.md` — workspace agent/development rules
2. `docs/ai-analyst-war-room-mvp-adopted-decisions-for-codex.md` — binding MVP decisions
3. `docs/prd-ai-analyst-war-room.md` — product requirements
4. `docs/test-spec-ai-analyst-war-room.md` — verification requirements
5. `docs/SPEC.md` — domain and artifact specification
6. `docs/BUILD.md` — lean architecture and delivery plan
7. `docs/TASKS.md` — phase/task breakdown
8. `docs/LOCAL_RUN.md` — compact local run guide

## Development principles

This repository intentionally follows a small-MVP approach:

- KISS > YAGNI > DRY
- concrete modules before abstractions
- no speculative cloud/provider/plugin layers
- no scheduler or auth in MVP
- tests or direct verification for every behavior change
- preserve the manual-trigger and evidence-bounded debate contract
