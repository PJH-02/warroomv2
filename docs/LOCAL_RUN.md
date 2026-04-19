# Local run guide

This MVP is local-first, single-user, auth-free, and manual-trigger only. It does not require a live AI provider for the deterministic Phase 5 regression path.

## Backend API

```bash
python -m venv .venv
source .venv/bin/activate
pip install -e .
uvicorn apps.api.main:app --host 127.0.0.1 --port 8000
```

The API stores local metadata in `.warroom/metadata.sqlite3` and artifacts under `.warroom/artifacts` by default.

## Frontend

```bash
pnpm -C apps/web install
pnpm -C apps/web dev
```

For a production frontend build:

```bash
pnpm -C apps/web typecheck
pnpm -C apps/web build
```

## Docker baseline

Build the local container image:

```bash
docker build -t ai-analyst-war-room:local .
```

Run the API with a persistent local data volume mounted at the API default `.warroom` path:

```bash
docker run --rm -p 8000:8000 -v "$PWD/.warroom-docker:/app/.warroom" ai-analyst-war-room:local
```

Then check:

```bash
curl http://127.0.0.1:8000/health
```

And open:

```bash
http://127.0.0.1:8000/
```

The image builds the Vite frontend assets, serves the frontend at `/`, and runs the FastAPI API with Uvicorn under `/api/*`.

## Environment and runtime modes

For deterministic local/demo mode, no live provider keys are required.

For `live + llm` mode you must provide your own values for:
- `FRED_API_KEY`
- `ECOS_API_KEY`
- `KOSIS_API_KEY`
- `WARROOM_LLM_API_KEY` or `ZAI_API_KEY`

Keep secret values plain: do not append inline comments to the same line as an API key in `.env` or shell exports.

Optional frontend defaults:
- `VITE_WARROOM_DATA_MODE=demo|live`
- `VITE_WARROOM_DEBATE_MODE=deterministic|llm`
- For Docker, pass frontend mode flags at **build time** via `--build-arg`

Do not print real secrets in logs or command output. Deterministic regression paths should continue to run without live API calls.
