# Cloud9 x JetBrains: Sky's The Limit Hackathon 2026 — Brief

Source pages (fetched 2026-12-23, Taipei): https://cloud9.devpost.com/ , /rules , /details/submission-specifics , /resources , plus the official data repo https://github.com/cloud9esports/stl-hackathon-2026-grid-starter and the JetBrains announcement https://blog.jetbrains.com/blog/2026/11/17/sky-s-the-limit-the-cloud9-jetbrains-global-hackathon-is-back/ .

## 1. Key facts

| Item | Fact |
|---|---|
| Tagline | "Scout smarter. Draft sharper. Build with JetBrains." |
| Registration & submission | 2026-11-17 11:00 PT → **2027-01-12 11:00 PST = 2027-01-13 03:00 Taipei (UTC+8)** |
| Judging | 2027-01-27 15:00 PT → 2027-02-03 15:00 PT |
| Winners | On or around 2027-02-08 12:00 PT (2027-02-09 04:00 Taipei) |
| Eligibility | Individuals at/above the age of majority where they live (Taiwan: 18), teams, organizations. Open to all countries except the standard exclusions (Brazil, Quebec, Russia, Crimea, Cuba, Iran, North Korea, OFAC-sanctioned places). **Taiwan is not excluded.** |
| Cash pool | **US$25,000** (the dispatch said US$24,000; the official pages say $25,000) |
| Per category | Best: US$6,000 + US$100 C9 store card + 1-yr JetBrains All Products Pack + 1-yr GRID Premium Media Package + GDC ticket + GDC trip. Runner-up: US$2,000 + card + JetBrains pack |
| Bonus | Best AI-Powered Workflow Story: US$1,000 + card + JetBrains pack |
| Participants | ~5,159 registered (Devpost counter on 12/23) |
| Cost | Free. No purchase needed. Winners pay their own taxes/fees (non-US winners may need W-8BEN) |

## 2. Required tools

- **At least one JetBrains tool is mandatory**: a JetBrains IDE (IntelliJ IDEA, PyCharm, WebStorm, Rider, DataGrip…), JetBrains Air (standalone, IDE plugin, web or CLI), or Junie. Other editors may be used alongside.
- Every registrant gets 1 All Products Pack code + 1 AI Ultimate code (2 months), emailed within 5 business days of registering, while supplies last. AI Ultimate needs an IDE/APP license or trial to activate; student licenses don't count.
- Junie Lite (free tier) stays free until at least 2026-12-31 per JetBrains blog.
- **GRID data is optional** in every category. Ktor/Kotlin are not required; any stack is fine.

## 3. Categories (enter exactly one)

1. **VAL/GC — VALORANT Tactical Scouting, Utility Placement & Operator Profiler.** Heatmaps of placeable utility, Operator tendencies, filters, sample sizes. Next level: anti-strat suggestions, self-scouting.
2. **LoL — Macro Scouting & Draft Management System.** Blueprints: automated Macro Scouting Tool, or Modular Draft Organizer supporting **Fearless Draft**. Must show support for C9 draft prep via draft-tendency analysis, draft organization, or another clearly useful draft capability. Next level: data-backed "How to Win" insights; live draft win-rate impact.
3. **Event Mini Game.** Booth game, under ~3 min per session, simple controls, clean reset, complete loop. Rider recommended. Original assets if inspired by Riot titles. Next level: useful gamer skill, local offline leaderboard on a second screen.

Judges include Cloud9's LoL Head Coach (Christian Rivera) and Cloud9 CEO (Jack Etienne), plus JetBrains engineers.

## 4. Judging criteria (equal-looking list, no weights published)

- **Technological Implementation** — how thoroughly and skillfully JetBrains tools are used; genuine, working, non-trivial.
- **Design** — complete, coherent product, not just a proof of concept.
- **Potential Impact** — credible, specific case for a real problem for a real audience, solved as demonstrated.
- **Quality of the Idea** — creative, novel, different from existing concepts.
- **Presentation** — video shows the project working end-to-end; pitch says what problem, for whom, why it matters.

## 5. Deliverables

1. **Public code repo** on GitHub/GitLab/Bitbucket with all source, assets, run instructions, and an **open-source LICENSE** visible in the repo's About section. Committing `.idea`, `.junie` or `.air` is encouraged as evidence of JetBrains use.
2. **Working project**: live demo URL if it's a website, otherwise a judge-accessible build (repo + install steps, itch.io, download). Must be free and unrestricted for judges until judging ends.
3. **Demo video**: **up to 3 minutes** (judges need not watch past 3:00), **public on YouTube**, shows the project running; no third-party trademarks or copyrighted music without permission.
4. **Text description**: features + which JetBrains tools were used and what each did.
5. **Methodology write-up**: approach and how the tool solves the category's problem.
6. **Category** selection.
7. Optional **bonus**: URL to a case study, blog/social post, short video, or `AI_SHOWCASE.md` in the repo.
- All materials in **English** (or with English translations). Multiple submissions allowed if substantially different. Project must be new, or significantly updated after 2026-11-17. Riot developer policies apply to anything inspired by Riot titles.

## 6. GRID data: license constraints (important)

Official starter repo: LoL 745 series / 1,741 games (LCK, LEC, LTA N/S, LCS; 2025–2026), VAL 857 series, VAL ability supplements, `meta/*.csv`. Cloud9's LoL team appears as **Cloud9 Kia**.

- Proprietary, hackathon-only license. **Never commit the data or any extract/cache/database derived from it** (even to a private repo). Clone the data repo *next to* the project, point `STL_DATA_DIR` at it.
- No redistribution, no commercial use, no use after the hackathon period. Don't upload derived datasets anywhere. A public live demo must not serve GRID data or derived datasets; small excerpts are fine to show judges.
- AI tools may process the data, but training/retention opt-out must be enabled where offered.
- Practical consequence: the public demo runs on **synthetic demo data**; judges run the real GRID data locally. The YouTube video may show small excerpts of results.

## 7. Data check we ran (meta CSVs only)

Across LoL multi-game series in every listed event, champions are almost never repeated across games of a series (0 repeats in nearly every event; 1–2 exceptions in three events). That matches **Full Fearless**: any champion picked by either team is gone for the rest of the series. Cloud9 Kia has 53 series in the set (6 went to game 5, 4 to game 4).

---

## 8. Recommended concept (Best Overall): **Fearless Room** — Category 2 (LoL)

**One line:** A series-level draft room for Cloud9 Kia coaches that plans the whole Bo3/Bo5 under Fearless rules, not one game at a time, and backs every suggestion with sample sizes.

### Why Category 2
- Our LoL domain work (ARAM Mayhem assistant: LCU/Live Client reading, champion/augment data handling, calibration, honest confidence display) transfers directly to draft data handling and calibrated probabilities.
- The category explicitly asks for Fearless Draft support and "How to Win" insights, and a LoL head coach is on the jury.
- All three categories pay the same, so fit decides.

### The coach problem
Fearless makes games 3–5 a different game: up to 40 champions are gone by game 5 (10 per game). Coaches keep pick/ban sheets per game in spreadsheets and have to remember what each player can still play once their comfort picks are used up. The brief's own example: "Opponent X picks Sejuani 70% of the time in Game 1. If we ban Sejuani, their Fearless win rate in Game 2 drops by 15%."

### Core features (MVP)
1. **Series board.** Bo3/Bo5 selector, game tabs 1–5, standard 20-action draft order (bans 1, picks, bans 2, picks), side swap between games, Fearless lock list that carries forward automatically. Hard Fearless by default, Soft Fearless as a toggle.
2. **Pool depth per player.** For each player on both teams, the champions they have actually played (from `meta/rosters.csv`), minus what's locked or banned. Flags when a player's remaining pool for a role drops below a threshold.
3. **Draft tendencies by game number.** Pick/ban rates, first-pick priority, side splits, patch filter, and how the opponent's behavior changes in games 3/4/5. Every number shows its sample size (games, series) and a Wilson interval, so a 2-of-3 never looks like a trend.
4. **"How to Win" cards.** Rule-generated, readable sentences with evidence, e.g. "In Game 1, Opponent X first-picks or bans away Jungle champion A in 7 of 9 series. Denying A in Game 1 pushes X to B/C in Game 2, where X is 2–5." No chatbot box; cards sit next to the board.
5. **Live draft win-rate impact.** As picks and bans land, a calibrated estimate of the draft's win chance and the change from each action, with an interval. Model: regularized logistic regression on champion presence, side, patch bucket and team strength, trained only for this project, evaluated with held-out series and a calibration curve shown in the UI. Labelled as an estimate.

### Next-level features
6. **Macro context for drafts.** From GRID LoL events: early objective order (first dragon/grub/herald timing), first tower time, kill locations in the first 14 minutes, grouped by drafted composition. Used as supporting context for draft insights, as the blueprint asks.
7. **Series planner / what-if.** "If we spend A and B in Game 1, what does our Game 3 look like?" Simulates pool depletion for both teams.
8. **Self-scouting.** Same analysis on Cloud9 Kia to reveal predictable Fearless patterns.
9. **Prep sheet export.** One printable page per opponent: tendencies, pool depth, recommended priorities, evidence.

### Why it scores well on the rubric
- *Technological Implementation*: real event-feed parsing (partial vs full `seriesState`, `!` rollback events, two-session files, `session_valid`), a tested Fearless rules engine, a calibrated model, tests. Built in **PyCharm** (backend, data, tests) and **WebStorm** (UI), with **Junie/Air** used for tests and refactors and `.idea`/`.junie` committed as evidence.
- *Design*: one screen a coach can read in seconds: board in the middle, pools on the sides, insight cards and evidence on the right. Instant **demo mode** with synthetic data.
- *Potential Impact*: named audience (Cloud9 Kia coaching staff), named workflow (pre-series draft prep and between-game adjustments), measured on real Cloud9 Kia series.
- *Quality of the Idea*: most entries will do per-game tendency tables. Planning across the shrinking Fearless pool, per-player pool depth, and what-if depletion is the angle that differs.
- *Presentation*: a 3-minute story: prep for a Cloud9 Kia Bo5 → Game 1 draft → locks carry to Game 2/3 → pool-depth warning → How-to-Win card → win-rate impact → prep sheet.

### Zero-cost stack
Python 3.13 (FastAPI + uvicorn, pydantic, zstandard, numpy/scikit-learn), SQLite cache written to the ignored `data/` folder, vanilla TypeScript + Vite front end (or plain HTML/JS if simpler), pytest. Deploy nothing that contains GRID data; the demo video is recorded locally. PyCharm/WebStorm Community or the free participant trial codes.

### Risks
- Win-rate model on ~1,700 games is noisy. Show intervals, calibration, and never present it as certain.
- Draft order / side rules in Fearless Bo5 must be checked against the actual `draftActions` in the feeds.
- Public demo and repo must stay free of GRID data.
