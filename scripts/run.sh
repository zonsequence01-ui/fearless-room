#!/usr/bin/env bash
# Start Fearless Room locally. Set STL_DATA_DIR to the GRID data repo to use real data.
set -euo pipefail
cd "$(dirname "$0")/.."
exec python3 -m uvicorn fearless.api.app:app --host 127.0.0.1 --port "${PORT:-8787}"
