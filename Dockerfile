# syntax=docker/dockerfile:1

FROM node:22-bookworm-slim AS web-build
ARG VITE_API_BASE_URL=
ARG VITE_WARROOM_DATA_MODE=live
ARG VITE_WARROOM_DEBATE_MODE=llm
ARG VITE_WARROOM_LLM_ROLLOUT_STAGE=full
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL \
    VITE_WARROOM_DATA_MODE=$VITE_WARROOM_DATA_MODE \
    VITE_WARROOM_DEBATE_MODE=$VITE_WARROOM_DEBATE_MODE \
    VITE_WARROOM_LLM_ROLLOUT_STAGE=$VITE_WARROOM_LLM_ROLLOUT_STAGE
WORKDIR /app/apps/web
COPY apps/web/package.json apps/web/pnpm-lock.yaml ./
RUN corepack enable && pnpm install --no-frozen-lockfile
COPY apps/web/index.html apps/web/tsconfig.json ./
COPY apps/web/public ./public
COPY apps/web/src ./src
RUN pnpm typecheck && pnpm build

FROM python:3.12-slim AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    WARROOM_LOG_LEVEL=INFO
WORKDIR /app
COPY pyproject.toml ./
COPY spec ./spec
COPY src ./src
COPY apps/__init__.py ./apps/__init__.py
COPY apps/api ./apps/api
COPY --from=web-build /app/apps/web/dist ./apps/web/dist
RUN pip install --no-cache-dir .
VOLUME ["/app/.warroom"]
EXPOSE 8000
CMD ["uvicorn", "apps.api.main:app", "--host", "0.0.0.0", "--port", "8000"]
