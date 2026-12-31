# Fearless Room — Methodology Write-Up

**Category 2 (League of Legends): Macro Scouting & Draft Management System**
Cloud9 × JetBrains: Sky's The Limit Hackathon 2026

## 1. The Pro Coaching Problem Under Fearless Draft

In Full (Hard) Fearless Draft, every champion picked by either team in Game *k* is permanently removed for the remainder of a Bo3 or Bo5 series. By Game 4 or Game 5, 30 to 40 champions are locked out before bans even begin. Traditional pick/ban sheets and per-game scouting spreadsheets break down because:

1. **Cross-game pool depletion is non-linear:** Losing two comfort champions in Game 1–2 can leave a single player with only 1–2 viable picks by Game 3, creating an exploitable role pinch if targeted in Phase 1 bans.
2. **Small samples mislead under pressure:** A 2-for-3 win rate looks like 67% in a raw table, encouraging coaches to overreact to noise instead of durable tendencies.
3. **Draft composition gaps appear late in the timer:** Under stage clock pressure, coaches need instant visibility into AP/AD damage skew, engage reliability, frontline durability, and early-tempo vs. late-scaling insurance.

Fearless Room combines **both Category 2 blueprints**—a **Modular Draft Organizer supporting Fearless Draft rules** and an **Automated Macro Scouting & "How to Win" Tool**—into one unified series-level prep room.

## 2. System Architecture & Dual-Mode Deployment

Fearless Room is designed with strict separation between the coaching engine and licensed data:

- **Local Pro Mode (FastAPI + Python 3.13 + SQLite cache):** Parses official GRID LoL event feeds (handling partial vs. full `seriesState`, `!` rollback events, and multi-session files) when `STL_DATA_DIR` is configured locally. Zero GRID data is ever committed, cached in git, or served publicly.
- **Public Zero-Install Live Demo (GitHub Pages):** A deterministic synthetic league generator (`fearless/demo_data.py`) exports a self-contained static bundle (`docs/demo-bundle.json`) driven by a zero-backend browser engine (`docs/engine.js`) with the same draft rules and scouting views, allowing judges to test Game 1–5 Fearless locks, pool heatmaps, live comp diagnostics, calibrated win estimates, and Markdown/JSON brief exports directly in the browser.

## 3. Core Analytical Methods

### 3.1 Fearless Rules Engine (`fearless/fearless_rules.py`, `fearless/series_state.py`)
- Enforces the standard 20-step competitive draft order (6 Phase-1 bans, 6 Phase-1 picks, 4 Phase-2 bans, 4 Phase-2 picks) with per-game side swaps.
- Supports **Hard Fearless** (both teams' prior picks locked), **Soft Fearless** (own team's prior picks locked), and **Off**, with full undo/reset and historical series replay.

### 3.2 Remaining Power-Pool Heatmap & Role Pinch Detection (`fearless/analysis/pools.py`, `fearless/analysis/comp.py`)
- Builds per-player comfort pools (filtering one-off picks) and subtracts active Fearless locks, current-game bans, and current-game picks in real time across both Python and the browser engine.
- Classifies every role on both teams as **SAFE** (≥3 comfort picks open), **THIN** (2), **CRITICAL** (1), or **CHOKED** (0), surfacing role-pinch ban targets immediately.

### 3.3 Live Composition Diagnostics (`fearless/analysis/comp.py`)
- Evaluates both Blue and Red partial/complete drafts across five tactical axes: **AP/AD damage split**, **primary engage**, **frontline durability**, **early tempo**, and **late-game scaling insurance**.
- Assigns a readable composition identity (e.g., *Hard Engage & Teamfight*, *Pick & Early Skirmish*, *Late-Game Scaling*) and flags concrete structural warnings (`FULL_AD`, `FULL_AP`, `LOW_ENGAGE`, `LOW_FRONTLINE`, `TIMER_COMP`) plus head-to-head matchup edges.

### 3.4 Honest Statistics & Calibrated Win Estimate (`fearless/stats.py`, `fearless/analysis/winprob.py`)
- Every tendency rate displays raw counts, sample size (*n*), and **95% Wilson score confidence intervals** with explicit low-sample flags.
- The live draft win-rate estimate uses L2-regularized logistic regression over champion presence, side, and pre-game Elo team strength (strictly chronological—no future leakage), evaluated on **held-out whole series** (grouped by `series_id`), Platt-scaled on a validation split, and paired with an **80% series-bootstrap uncertainty band** plus a calibration plot in the UI.

### 3.5 Data-Backed "How to Win" Cards & One-Click Scouting Briefs (`fearless/analysis/insights.py`, `fearless/analysis/brief.py`)
- Rule-generated coaching cards cite exact counts and intervals instead of hallucinated free-form text.
- Coaches export the complete pre-match brief in one click as **Markdown (`.md`)**, **JSON (`.json`)**, or a **Printable HTML Prep Sheet**.

### 3.6 Opponent Picks Still Open (`fearless/analysis/outlook.py`)
- Lists up to five champions the opponent picked most often at the same stage of past series (Game 1, Game 2, or Game 3+), falling back to all of their games when that stage has fewer than 5.
- Removes champions the opponent cannot pick now and roles they have already filled, and shows each row as a count out of the sample with its 95% interval.
- A champion also counts for a secondary role when it was played there in at least 2 games and 15% of its games. A flexible champion stays listed while any of its roles is open.

### 3.7 Late-Series Shift and Role Pivots (`fearless/analysis/shift.py`)
- Compares Game 1 with Games 3–5, or with Game 3, 4 or 5 alone, using only series that contain both. Rows show both counts and the change in percentage points, and champions seen fewer than 3 times across the two groups are left out.
- Role pivots list, for each role, the champions a team played in later games after its most played champion in that role had been picked earlier in the same series. A role needs at least 3 such games.
- Both views report the draft rules recorded for that history, or say the rules are unknown, and are presented as observed history.

## 4. Verification & Riot / GRID Compliance
- **Automated Test Suite:** 200 unit, API and Python/browser parity tests (`pytest`) + headless Playwright UI smoke tests across both the FastAPI server and the static GitHub Pages demo.
- **Data Governance:** 100% synthetic data in the public repo and live web demo; no GRID data, no Riot private APIs, no personal data.
