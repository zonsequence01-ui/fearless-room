# Fearless Room guidelines

Fearless Room is a series-level Fearless Draft prep tool for League of Legends coaches. The Python package in `fearless/` serves a FastAPI app. The public demo in `docs/` runs the same UI in the browser through `docs/engine.js`.

## Commands

| Task | Command |
|---|---|
| Run tests | `.venv/bin/python -m pytest -q` |
| Rebuild the browser demo | `.venv/bin/python scripts/export_static_demo.py` |
| Start the local server | `./scripts/run.sh` |

## Rules

- Edit the UI in `fearless/web/`. `docs/app.js`, `docs/style.css` and `docs/index.html` are generated copies.
- Any field added to the snapshot in `fearless/api/app.py` also needs the same field in `docs/engine.js`.
- Show rates with their count and sample size, using `fearless/stats.py`. Do not present an estimate as a measured fact.
- Reuse the existing CSS variables and classes in `fearless/web/style.css`.
- Keep licensed GRID data out of the repository. `data/` and `demo-data/` are local caches, and `docs/demo-bundle.json` must only contain the synthetic demo league.
- Do not commit, push, or install packages.
