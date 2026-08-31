#!/usr/bin/env bash
set -euo pipefail

required_vars=(
  FRED_API_KEY
  ECOS_API_KEY
  KOSIS_API_KEY
)

missing=()
for name in "${required_vars[@]}"; do
  if [[ -z "${!name:-}" ]]; then
    missing+=("$name")
  fi
done

if (( ${#missing[@]} > 0 )); then
  printf 'Missing required env vars for live+llm run:\n' >&2
  printf '  - %s\n' "${missing[@]}" >&2
  if [[ -z "${WARROOM_LLM_API_KEY:-}" && -z "${ZAI_API_KEY:-}" ]]; then
    printf '  - WARROOM_LLM_API_KEY or ZAI_API_KEY\n' >&2
  fi
  exit 1
fi

image_name="${IMAGE_NAME:-warroom-v2}"
container_name="${CONTAINER_NAME:-warroom-v2-container}"
data_dir="${DATA_DIR:-$PWD/.warroom-docker}"

mkdir -p "$data_dir"

docker stop "$container_name" >/dev/null 2>&1 || true
docker rm "$container_name" >/dev/null 2>&1 || true

docker build \
  --build-arg VITE_WARROOM_DATA_MODE=live \
  --build-arg VITE_WARROOM_DEBATE_MODE=llm \
  --build-arg VITE_WARROOM_LLM_ROLLOUT_STAGE=full \
  -t "$image_name" .

docker run --rm \
  --name "$container_name" \
  -p 8000:8000 \
  -v "$data_dir:/app/.warroom" \
  -e FRED_API_KEY \
  -e ECOS_API_KEY \
  -e KOSIS_API_KEY \
  -e WARROOM_LLM_API_KEY \
  -e ZAI_API_KEY \
  -e WARROOM_LLM_BASE_URL \
  -e WARROOM_LOW_COST_MODEL \
  -e WARROOM_SYNTHESIS_MODEL \
  -e NVDA_LLM_API_KEY \
  -e NVDA_LLM_BASE_URL \
  -e NVDA_LOW_COST_MODEL \
  -e NVDA_SYNTHESIS_MODEL \
  -e NVDA_RESPONSE_FORMAT_JSON \
  -e WARROOM_GDELT_SOURCE \
  -e WARROOM_GDELT_BIGQUERY_PROJECT_ID \
  -e NAVER_CLIENT_ID \
  -e NAVER_CLIENT_SECRET \
  -e WARROOM_RSS_FEEDS \
  -e TELEGRAM_BOT_TOKEN \
  -e TELEGRAM_CHAT_IDS \
  -e TELEGRAM_ALLOWED_UPDATES \
  -e TELEGRAM_OFFSET_FILE \
  -e GOOGLE_CLOUD_PROJECT \
  -e GOOGLE_APPLICATION_CREDENTIALS \
  "$image_name"
