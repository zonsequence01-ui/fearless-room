#!/usr/bin/env bash
# Clone the official GRID data repo OUTSIDE this project (never inside it).
# Default location matches fearless/config.py: ../cloud9-grid-data-research/
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p cloud9-grid-data-research
cd cloud9-grid-data-research
if [ -d stl-hackathon-2026-grid-starter ]; then echo "data repo already present"; exit 0; fi
git clone --filter=blob:none --sparse https://github.com/cloud9esports/stl-hackathon-2026-grid-starter.git
cd stl-hackathon-2026-grid-starter && git sparse-checkout set lol meta
