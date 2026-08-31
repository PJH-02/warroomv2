# AI Analyst War Room

> Korean version: [README_KR.md](./README_KR.md)

AI Analyst War Room is a local-first macro research application.
It collects macro/news evidence, freezes a snapshot, runs a multi-analyst debate workflow,
persists typed artifacts, and shows the result in a web UI including country relationships and a globe-style view.

## What it currently does

The current supported flow is:

1. Collect live or demo evidence
2. Freeze a snapshot
3. Run the committee workflow
   - macro regime brief
   - opening claims
   - attacks / rebuttals
   - risk review
   - arbitration
   - PM synthesis
4. Persist artifacts locally
5. Serve the latest snapshot and session results through the API + web UI

### Supported surfaces

The current codebase supports these surfaces:
- latest snapshot boot path in the frontend
- manual session create / prepare / run
- latest snapshot API routes
- artifact / event replay routes
- free-source live collection for FRED / ECOS / KOSIS / GDELT
- local scheduler one-shot collection
- degraded LLM regime-brief fallback-and-continue behavior

## Tech stack

- **Backend:** FastAPI
- **Frontend:** React + Vite + TypeScript
- **Python runtime:** Python 3.12+
- **Node runtime:** Node 22+
- **Package manager:** pnpm
- **Persistence:** SQLite + local JSON artifact files
- **Container runtime:** Docker Compose

## Repository layout

```text
apps/
  api/        FastAPI app
  web/        React/Vite frontend
src/warroom/
  agents/     debate workflow nodes
  collectors/ live data collectors
  graph/      workflow orchestration
  llm/        LLM client / routing / structured output
  services/   session + snapshot services
  storage/    SQLite and artifact persistence
spec/         registries and locked contracts
tests/        unit / integration / API tests
docs/         supporting documentation
```

## Quick start with Docker Compose

This is the recommended way to run the current app.

### 1. Create `.env`

Copy `.env.example` to `.env` and fill in real values.

Important:
- use plain `KEY=value`
- **do not** write spaces around `=`
- **do not** append inline comments to secret values

Good:

```env
WARROOM_LLM_API_KEY=your-real-key
# Optional NVIDIA fallback. Do not use the old EOL Llama 3.0 model IDs.
NVDA_LLM_API_KEY=your-nvidia-key
NVDA_LOW_COST_MODEL=z-ai/glm5
NVDA_SYNTHESIS_MODEL=moonshotai/kimi-k2.5
NVDA_RESPONSE_FORMAT_JSON=0
```

Bad:

```env
WARROOM_LLM_API_KEY = your-real-key
WARROOM_LLM_API_KEY=your-real-key # comment
```

Minimum live+llm keys:

```env
FRED_API_KEY=...
ECOS_API_KEY=...
KOSIS_API_KEY=...
WARROOM_LLM_API_KEY=...
# or ZAI_API_KEY=...
```

Frontend primary analyst-run defaults:

```env
VITE_WARROOM_DATA_MODE=live
VITE_WARROOM_DEBATE_MODE=llm
VITE_WARROOM_LLM_ROLLOUT_STAGE=full
```

GDELT/news defaults:

```env
WARROOM_GDELT_SOURCE=bigquery
WARROOM_GDELT_BIGQUERY_PROJECT_ID=your-google-cloud-project-id
WARROOM_ENABLE_NEWS_INTERVAL=1
WARROOM_NEWS_INTERVAL_SECONDS=900
```

### 2. Start with Docker Compose

```bash
docker compose up --build
```

If your Docker installation still uses the old command:

```bash
docker-compose up --build
```

### 3. Open the app

- App / API frontend: `http://127.0.0.1:8000/`
- Health check: `http://127.0.0.1:8000/health`

### 4. Stop the stack

```bash
docker compose down
```

## What Docker Compose starts

`docker-compose.yml` starts two services:

- **web**
  - builds the frontend
  - runs the FastAPI app
  - serves the frontend at `/`
  - serves API routes under `/api/*`

- **collector**
  - runs the scheduled collector process
  - shares the same `.warroom` volume
  - keeps snapshots up to date in the background

## Local development (without Docker)

### Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
pnpm -C apps/web install
```

### Start backend

```bash
source .venv/bin/activate
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

### Start frontend dev server

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000 pnpm -C apps/web dev
```

## Main API routes

### Snapshot routes
- `GET /health`
- `GET /api/snapshots/latest`
- `GET /api/snapshots/latest/summary`
- `GET /api/snapshots/latest/export`

### Session routes
- `POST /api/sessions`
- `GET /api/sessions`
- `GET /api/sessions/{session_id}`
- `POST /api/sessions/{session_id}/prepare`
- `POST /api/sessions/{session_id}/run`
- `GET /api/sessions/{session_id}/events`
- `GET /api/sessions/{session_id}/artifacts`

## Current behavior notes

### LLM behavior
- Direct HTTP integration is used for the current LLM path.
- Z.AI-compatible credentials (`WARROOM_LLM_API_KEY` or `ZAI_API_KEY`) are attempted first.
- NVIDIA (`NVDA_LLM_API_KEY`) is fallback if the primary provider fails.
- default Z.AI cost-controlled models remain:
  - `glm-4.5-flash`
  - `glm-4.7-flash`
- default NVIDIA fallback models are current configurable NIM IDs:
  - low-cost: `z-ai/glm5`
  - synthesis: `moonshotai/kimi-k2.5`
- if the regime-brief LLM stage fails, the workflow now uses:
  - **deterministic fallback-and-continue**
  - explicit degraded metadata/event reporting

### Data-source behavior
The app now records source-health metadata instead of silently pretending every source is healthy.
That means a run can still complete while showing some sources as degraded/provisional/disabled.

### High-frequency GDELT news path
The current default GDELT strategy is:
- **BigQuery first**
- automatic **DOC API fallback** if BigQuery auth/project/query execution is unavailable
- default news interval: **15 minutes**

For actual BigQuery execution, provide application default credentials plus a project id (`WARROOM_GDELT_BIGQUERY_PROJECT_ID` or `GOOGLE_CLOUD_PROJECT`).

This means the app still gets GDELT data into the analyst snapshot flow even when BigQuery is not usable in the current environment.

## Verification commands

### Full Python test suite

```bash
python3 -m pytest -q
```

### Web tests

```bash
pnpm -C apps/web test
```

### Web build

```bash
pnpm -C apps/web build
```

### Ruff

```bash
ruff check .
```

### Mypy

```bash
mypy src apps/api tests
```

## Troubleshooting

### `Authentication Failed`
Check:
- your LLM key is valid
- there are no spaces around `=` in `.env`
- there is no inline comment on the key line
- you are using either `WARROOM_LLM_API_KEY` or `ZAI_API_KEY`

### Manual session fails with timeout
The regime-brief LLM step may time out. The current app should degrade to deterministic fallback and continue, while marking the run as degraded.


### GDELT BigQuery authentication

`WARROOM_GDELT_BIGQUERY_PROJECT_ID` is only the billing/project id. BigQuery still needs Google Application Default Credentials (ADC); API keys are not used for BigQuery client auth.

Local host/WSL setup:

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project "$WARROOM_GDELT_BIGQUERY_PROJECT_ID"
gcloud auth application-default print-access-token >/dev/null
```

Docker setup: mount the ADC directory into the container. Compose already mounts `${APPDATA}/gcloud:/root/.config/gcloud:ro` for Docker Desktop on Windows. For WSL/Linux, use the equivalent host path, for example:

```yaml
volumes:
  - ~/.config/gcloud:/root/.config/gcloud:ro
```

Service-account alternative:

```bash
export GOOGLE_APPLICATION_CREDENTIALS=/absolute/path/service-account.json
```

Then mount that JSON file read-only into Docker and pass `GOOGLE_APPLICATION_CREDENTIALS` pointing at the in-container path.

### Live data looks partial
That usually means one or more free sources are degraded or provisional. Check the latest snapshot summary/source-health output instead of assuming total failure.

## Persistence locations

The app writes local data under:

```text
.warroom/
  metadata.sqlite3
  artifacts/
  snapshots/
  logs/
```

## Notes

- This project is local-first and inspection-friendly.
- It is not positioned as a cloud deployment template.
- Docker Compose is the simplest and most accurate run path for the current repo state.
