# Fearless Room

Series-level draft prep for League of Legends coaches, built for the Cloud9 x JetBrains: Sky's The Limit Hackathon 2026, Category 2 (LoL Macro Scouting & Draft Management).

Fearless Draft removes every champion picked earlier in a series. Fearless Room plans the whole Bo3 or Bo5: it tracks the locks across games, counts each player's remaining comfort pool, puts opponent tendencies and early-game habits next to the board with sample sizes, and estimates the draft's win chance with a range.

## Features

- Bo3 / Bo5 series board with the standard 20-step draft order, Hard or Soft Fearless, side swap per game
- Fearless vault showing which game and team locked each champion
- Pool depth per player for both teams, with thin and critical warnings
- Ban and pick suggestions with reasons, not ranked as a single answer
- How-to-win cards generated from the data, with counts, ranges and small-sample flags
- Scouting and self-scouting: tendencies by game number, phase 1 bans, side records, early objectives
- Draft win estimate with bootstrap range and a held-out model check with calibration plot
- What-if planner for pool depletion in later games
- Replay of real past series with recorded sides
- Coach notes and a printable series prep sheet
- Demo mode on a synthetic league when the licensed data is not present

## Run it

One command sets up the environment and starts the server:

```bash
python3 -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && ./scripts/run.sh
```

Then open http://127.0.0.1:8787. Without the GRID data the app starts in **demo mode** on a synthetic league with invented teams, so every feature can be tried with no data download. The badge at the top shows which mode is running. Set `PORT` to use another port.

### In PyCharm

Open the repository folder in PyCharm and set `.venv` as the project interpreter. Two shared run configurations are included:

- **Fearless Room server** starts uvicorn on 127.0.0.1:8787.
- **Fearless Room tests** runs pytest on `tests/`.

### With the official GRID data (judges)

The data is licensed for the hackathon and cannot be included in this repository.

```bash
./scripts/fetch_data.sh                     # clones the data repo next to this project's parent folder
python -m fearless.ingest.build_dataset     # writes data/lol_dataset.json (git-ignored)
./scripts/run.sh
```

Set `STL_DATA_DIR` if the data repo is somewhere else. See [docs/DATA.md](docs/DATA.md).

## Tests

```bash
python -m pytest -q
python scripts/ui_smoke.py http://127.0.0.1:8787   # headless browser check, needs Playwright and Chrome
```

## Layout

```
fearless/
  fearless_rules.py     Fearless rules
  series_state.py       series draft state machine
  stats.py              rates with sample size and Wilson intervals
  demo_data.py          synthetic demo league
  store.py              in-memory index
  ingest/               GRID readers, dataset builder, role inference
  analysis/             tendencies, pools, suggestions, cards, macro, win estimate
  api/app.py            FastAPI app and prep sheet
  web/                  browser UI
scripts/                run, data fetch, UI smoke test
tests/
.idea/                  PyCharm run configurations and inspection profile
```

## Data and trademarks

Match data is from the official Sky's The Limit 2026 GRID data repository and is used under its hackathon license. It is not included here. League of Legends is a trademark of Riot Games, Inc. This project is not endorsed by Riot Games.

## License

MIT. See [LICENSE](LICENSE).
