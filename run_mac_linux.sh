#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

if ! command -v node >/dev/null || ! command -v npm >/dev/null; then
  echo "Node.js LTS and npm are required. Install them from https://nodejs.org/en/download and rerun this script."
  exit 1
fi

PYTHON=""
for candidate in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null && "$candidate" -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    PYTHON="$candidate"
    break
  fi
done
if [[ -z "$PYTHON" ]]; then echo "Python 3.10 or newer is required."; exit 1; fi

if [[ ! -x .venv/bin/python ]]; then "$PYTHON" -m venv .venv; fi
.venv/bin/python -m pip install -r requirements.txt
(cd frontend && npm install)
.venv/bin/python -m uvicorn bitcoin_onchain_api.main:app --app-dir backend --host 127.0.0.1 --port 8000 &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM
sleep 2
if command -v open >/dev/null; then open http://127.0.0.1:5173 || true; elif command -v xdg-open >/dev/null; then xdg-open http://127.0.0.1:5173 >/dev/null 2>&1 || true; fi
cd frontend
npm run dev
