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
  if [[ -z "${WARROOM_LLM_API_KEY:-}" && -z "${GEMINI_API_KEY:-}" ]]; then
    printf '  - WARROOM_LLM_API_KEY or GEMINI_API_KEY\n' >&2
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
  -t "$image_name" .

docker run --rm \
  --name "$container_name" \
  -p 8000:8000 \
  -v "$data_dir:/app/.warroom" \
  -e FRED_API_KEY \
  -e ECOS_API_KEY \
  -e KOSIS_API_KEY \
  -e WARROOM_LLM_API_KEY \
  -e GEMINI_API_KEY \
  "$image_name"
