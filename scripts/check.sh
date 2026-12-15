#!/usr/bin/env bash
# Every check CI runs. Usage: scripts/check.sh
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== backend"
uv run ruff check .
uv run ruff format --check .
uv run pytest -q

echo "== frontend"
cd frontend
if [ ! -f node_modules/.package-lock.json ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
  npm ci
fi
npm run typecheck
npm test
npm run build
