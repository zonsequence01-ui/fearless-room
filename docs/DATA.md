# Data handling

- Source: official Sky's The Limit 2026 GRID starter repository (proprietary hackathon license).
- Local clone: `../cloud9-grid-data-research/stl-hackathon-2026-grid-starter`, next to this project (created by `scripts/fetch_data.sh`). Override with `STL_DATA_DIR`.
- Build the per-game dataset: `python -m fearless.ingest.build_dataset` writes `data/lol_dataset.json` (ignored by git).
- Without that file the app runs on the synthetic demo league in `fearless/demo_data.py`.
- Never commit `.zst`, `.jsonl`, the dataset, model output, or screenshots that show more than small excerpts.
- Check before each commit: `git status --short` and `git diff --cached --name-only`.
