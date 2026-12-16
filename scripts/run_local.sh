#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PYTHON="${PYTHON:-$ROOT/.venv/bin/python}"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="${PYTHON_FALLBACK:-python3}"
fi

export PYTHONPATH="$ROOT/src${PYTHONPATH:+:$PYTHONPATH}"
PORT="${PORT:-8080}"

echo "AEGON -> http://127.0.0.1:${PORT}/app"
exec "$PYTHON" -m uvicorn aegon.main:app --host 127.0.0.1 --port "$PORT" --reload
