#!/usr/bin/env bash
# Disposable project. Never use a user's .env, credentials, or existing volumes.
set -euo pipefail
cd "$(dirname "$0")/.."
export ZH_PROVIDER=qwen ZH_DATASET=demo ZH_SEARCH=char DEEPSEEK_API_KEY=''
export MYSQL_ROOT_PASSWORD="$(openssl rand -hex 24)"
export MYSQL_IMPORT_PASSWORD="$(openssl rand -hex 24)"
export MYSQL_READER_PASSWORD="$(openssl rand -hex 24)"
project="eda-smoke-$(openssl rand -hex 12)"
if [[ -n "${COMPOSE_CLI:-}" ]]; then
  cli=("$COMPOSE_CLI")
else
  cli=(docker compose)
fi
compose() {
  "${cli[@]}" --env-file /dev/null -p "$project" -f compose.yaml "$@"
}
compose config --quiet
storage() {
  compose -f compose.storage.yaml "$@"
}
storage config --quiet
echo 'Both configurations passed'
if [[ "${1:-}" == --config-only ]]; then exit 0; fi
if [[ $# -ne 0 ]]; then echo 'Usage: bash scripts/check_compose.sh [--config-only]' >&2; exit 2; fi
check_http() {
  for i in {1..90}; do
    if curl -fs --max-time 2 http://127.0.0.1:8765/openapi.json >/dev/null; then
      python scripts/check_services.py
      return
    fi
    sleep 1
  done
  echo 'Web service unavailable' >&2
  return 1
}
trap 'storage down --volumes' EXIT
storage up -d --build
check_http
storage down
storage up -d
check_http
storage run --rm --no-deps -e ZH_DATASET=scale importer
storage exec -T -e ZH_DATASET=scale web python evals/check_scale.py > /dev/null
