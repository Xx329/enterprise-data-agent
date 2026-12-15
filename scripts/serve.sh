#!/bin/bash
set -eu
cd "$(dirname "$0")/.."
source .venv/bin/activate
test -f web/dist/index.html || { echo '先运行 npm --prefix web run build'; exit 1; }
test -f data/zh/sales.db || python -m ops_agents.zh_data
python -m uvicorn ops_agents.api:catalog --host 127.0.0.1 --port 8766 --no-access-log &
catalog=$!
trap 'kill "$catalog" 2>/dev/null || true' EXIT
POLICY_HTTP=1 python -m uvicorn ops_agents.api:app --host 127.0.0.1 --port 8765 --no-access-log
