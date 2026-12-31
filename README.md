# Fearless Room

Series-level draft prep for League of Legends coaches, built for the Cloud9 x JetBrains: Sky's The Limit Hackathon 2026, Category 2 (LoL Macro Scouting & Draft Management).

Fearless Draft removes every champion picked earlier in a series. Fearless Room plans the whole Bo3 or Bo5: it tracks the locks across games, counts each player's remaining comfort pool, puts opponent tendencies and early-game habits next to the board with sample sizes, and estimates the draft's win chance with a range.

## Live Web Demo (Zero Install)

Try the full interactive Fearless Draft + Macro Scouting experience directly in your browser (runs 100% client-side on synthetic demo data, no GRID data, no install required):

👉 **https://zonsequence01-ui.github.io/fearless-room/**

Click **"Open Game 3 Fearless Pinch (20 locks)"** or **"Scout Game 3–5 Shifts"** on the landing screen to immediately inspect active Fearless locks, role pinch warnings, the 5-role pool heatmap, and live composition diagnostics.

## Features

- Bo3 / Bo5 series board with the standard 20-step draft order, Hard or Soft Fearless, side swap per game
- Fearless vault showing which game and team locked each champion
- Pool depth per player for both teams, with thin and critical warnings
- Ban and pick suggestions with reasons, not ranked as a single answer
- Opponent picks still open: the opponent's most frequent past picks at this stage of a series that they can still take
- How-to-win cards generated from the data, with counts, ranges and small-sample flags
- Scouting and self-scouting: tendencies by game number, phase 1 bans, side records, early objectives
- Late-series shift: how a team's picks and phase 1 bans change from Game 1 to Games 3–5 of the same series, plus the champions it played in each role after its usual pick was taken earlier in the series
- Draft win estimate with bootstrap range and a held-out model check with calibration plot
- What-if planner for pool depletion in later games, following the selected Fearless mode
- Replay of past series with recorded sides
- **Live Composition Diagnostics:** Real-time Blue vs Red AP/AD damage split, engage, frontline, early tempo, and late-game scaling insurance with actionable gap warnings (`FULL_AD`, `FULL_AP`, `LOW_ENGAGE`, `LOW_FRONTLINE`, `TIMER_COMP`)
- **Cross-Game Fearless Power-Pool Heatmap:** 5-role × 2-team depletion matrix highlighting `SAFE / THIN / CRITICAL / CHOKED` role pinch targets
- **One-Click Scouting Brief Export:** Download structured Markdown (`.md`), JSON (`.json`), or Printable HTML Prep Sheets
- Coach notes and one-click Game 3 Fearless Pinch scenario loader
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

200 tests cover the rules, analysis, API and parity between the Python backend and the browser demo. The parity tests need Node and are skipped without it.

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
  analysis/             tendencies, outlook, late-series shift, pools, suggestions, cards, macro, win estimate
  api/app.py            FastAPI app and prep sheet
  web/                  browser UI
scripts/                run, data fetch, UI smoke test
tests/
.idea/                  PyCharm run configurations and inspection profile
.junie/                 Junie project guidelines
```

## Data and trademarks

Match data is from the official Sky's The Limit 2026 GRID data repository and is used under its hackathon license. It is not included here. League of Legends is a trademark of Riot Games, Inc. This project is not endorsed by Riot Games.

## License

MIT. See [LICENSE](LICENSE).

## Documentation & Hackathon Write-Ups

- [METHODOLOGY.md](./METHODOLOGY.md) — Analytical methodology, Fearless rules engine, Wilson intervals, Platt-calibrated held-out win model, and GRID data governance.
- [AI_SHOWCASE.md](./AI_SHOWCASE.md) — How JetBrains Junie CLI was used to plan, build, review and test the latest features and fixes, for the Bonus Prize.
