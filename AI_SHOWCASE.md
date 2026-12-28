# JetBrains Tooling & AI-Assisted Engineering Workflow — Fearless Room

This case study accompanies our Category 2 (LoL) submission **Fearless Room** for the **Best AI-Powered Workflow Story** bonus prize.

## 1. Challenge

Building a tournament-grade League of Legends Fearless Draft coaching platform involves four tightly coupled engineering challenges where subtle bugs break trust immediately:
1. **Stateful 20-step cross-game draft rules** (Hard/Soft Fearless locks, side swaps, undo/reset, historical replay across Bo3/Bo5).
2. **Leakage-free statistical modeling** (series-grouped train/validation/test splits, Platt calibration, bootstrap intervals).
3. **Real-time tactical diagnostics** (AP/AD damage balance, engage/frontline/tempo/scaling scoring, 5-role pool pinch heatmaps).
4. **Dual-mode parity** between a local FastAPI + Python backend (for licensed GRID data) and a zero-install static browser Web Demo on GitHub Pages (for judges).

## 2. How JetBrains Tools Powered the Build

We used **JetBrains PyCharm 2025.3** (`bin/inspect.sh` headless inspection engine + `.idea/` project model, inspection profiles, and shared run configurations) as the structural quality gate across every iteration:

- **Shared Run Configurations (`.idea/runConfigurations/`):**
  - `Fearless_Room_server.xml` — one-click FastAPI + uvicorn launch on `127.0.0.1:8787`.
  - `Fearless_Room_tests.xml` — one-click full `pytest` suite execution.
  - `Export_Static_Demo.xml` — one-click regeneration of the static GitHub Pages Web Demo bundle (`docs/demo-bundle.json` + synced frontend assets).
- **Inspection-Driven Hardening (`PyCharm 2025.3 bin/inspect.sh`):**
  - Running PyCharm's full Python + JS/CSS/HTML inspection profile against `fearless/`, `tests/`, and `scripts/` caught 33 real issues during v1 (unused imports, shadowed names, broad exception handlers, type-hint mismatches, a dropped frontend Promise, and a missing accessibility label on the champion search input) and guided extracting the duplicated comfort-pool lookup in `recommend.py` into a single `_comfort_index` helper.
  - Every subsequent refactor was gated on **0 Python inspection warnings** and **100% green pytest**.

## 3. AI-Assisted Iterative Engineering Workflow (v2 Upgrade)

During the v2 Grand Prize upgrade, we paired PyCharm's project structure and inspection standards with an AI-assisted coding workflow to accelerate four concrete milestones in hours rather than days:

1. **Live Composition Diagnostics & Pool Heatmap (`fearless/analysis/comp.py`):** Rapidly structured 70+ pro-meta champion tactical profiles (damage type, engage, frontline, early/late curves, archetype tags) and unit-tested edge cases (`FULL_AD`, `FULL_AP`, `LOW_ENGAGE`, `LOW_FRONTLINE`, `TIMER_COMP`) against real pro-style drafts.
2. **Zero-Warning Model Calibration Fix (`fearless/analysis/winprob.py`):** Diagnosed and resolved 46 `scikit-learn` 1.10 `LogisticRegression` deprecation warnings cleanly with forward/backward parameter compatibility while preserving identical held-out Brier score and log-loss calibration.
3. **One-Click Pre-Match Scouting Briefs (`fearless/analysis/brief.py`):** Built synchronized Markdown, JSON, and printable HTML exporters directly from the live series snapshot so coaches can paste briefs straight into Notion or Discord.
4. **Zero-Install Browser Engine Parity (`docs/engine.js` + `scripts/export_static_demo.py`):** Mirrored the Python FastAPI contract in a standalone zero-dependency browser engine, verified end-to-end with headless Playwright automation (0 console errors, 0 failed requests, visual layout audit across desktop viewports).

## 4. Verification Summary

| Check | Result |
|---|---|
| `pytest` unit & API suite | 33 / 33 passed (0 warnings from project code) |
| Headless Playwright UI smoke (FastAPI + Static Web Demo) | 0 console errors, 0 page errors, 0 HTTP ≥400 |
| PyCharm inspection baseline & `.idea/` project model | Clean Python code, 3 shared Run Configurations |
| GRID data & PII audit | 0 GRID files committed, 0 secrets, 0 personal data |
