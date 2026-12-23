# Fearless Room

Series-level draft prep for League of Legends coaches. Category 2: Macro Scouting & Draft Management.

## Inspiration

Fearless Draft changed how a series is planned. Once a champion is picked, neither team can pick it again later in the series, so by Game 4 or 5 a big part of the champion pool is already gone. Most draft tools still look at one game at a time. Coaches end up keeping the series picture in their heads or across spreadsheets: what is locked, which comfort picks each player still has, and how the opponent behaves once the obvious picks are used up.

We wanted one screen that treats the Bo3 or Bo5 as a single problem.

## What it does

- **Series board.** Runs the standard 20-step ban/pick order for each game of a Bo3 or Bo5. Hard Fearless is the default, with Soft Fearless and Off as options. Sides alternate by default, and a Swap sides button handles games where a team chose its side.
- **Fearless vault.** Every champion picked in earlier games is listed with the game and team that took it, and it is blocked for the rest of the series.
- **Pool depth per player.** For both teams, each player's comfort pool is shown with the picks still available after locks and bans. A player down to two comfort picks is marked thin, and zero or one is marked critical.
- **Suggestions with reasons.** For whoever is on turn, the tool lists options to ban or pick. Each card gives its reasons: a player's history on the champion, lane results against revealed opponent picks, denial of the opponent's later comfort picks, and the cost of spending our own comfort pick early. The cards are not ranked as "the answer".
- **How to win cards.** Short notes generated from the data, for example the opponent's Game 1 first-pick lean, their most common pick in Games 3 to 5, and their Game 2 record depending on whether a priority champion was taken in Game 1. Each card shows counts and sample size, and small samples are flagged.
- **Scouting and self-scouting.** Tendencies by game number, phase 1 bans, most-picked champions, side records, and early-game macro (first blood, grubs, dragon, herald, tower, with median times). The same view can be switched to our own team.
- **Draft win estimate.** A regularised logistic model updates after every pick, with a bootstrap range and a curve across the draft. The Model check dialog shows held-out results and a calibration plot.
- **What-if planner.** Enter champions that might be picked this game and see how each player's remaining comfort pool changes for the next game.
- **Replay past series.** Load a real series so the vault and sides match what happened, then continue the draft from any game.
- **Prep sheet.** A printable page with the series drafts, both teams' tendencies and pools, the data notes and the coach's own notes.

## How we built it

The backend is Python with FastAPI. It reads the official GRID series feeds from a local clone of the hackathon data repository, streams the compressed files, takes the final draft actions and rosters of each game, and records early objective events with game-clock times. The result is a compact per-game dataset kept outside version control. GRID roster order is not role order, so roles are inferred from champion and player co-occurrence; across players with 20 or more games, 99.9% of games fall on the player's main inferred role.

The win estimate is a logistic regression on champion presence per side, side and a team-strength rating computed only from earlier games. Whole series are held out for testing. On 340 held-out games from 148 series it reached 59% accuracy, against a 53% blue-side baseline, with log loss 0.685 against 0.706 for the baseline. That is a modest edge, and the interface says so.

The front end is plain HTML, CSS and JavaScript with no framework, served by FastAPI. Everything runs locally.

**JetBrains tools.** We used PyCharm 2025.3 (build 253.28294.336) for code inspection and project setup. Its command-line inspector, `bin/inspect.sh`, ran the default inspection profile over the project with the project's Python 3.13 virtual environment as the interpreter.

The first run with the interpreter configured reported 33 findings in the Python code under `fearless/`. Six were unused imports, and eight were unused local variables or parameters, including two dead totals in the role inference and an unused `patch_from` query parameter on the tendencies endpoint. There were also seven names that shadowed a variable from an outer scope, four redundant parentheses, two broad `except Exception` clauses, two type-checker warnings where a dict literal was inferred too narrowly to hold the values added later, and three PEP 8 naming warnings on the feature matrix and the regularisation grid. On the front end it flagged an async call whose result was dropped without `await` or `void`, three ignored promises, three unused JavaScript variables, a search field with no accessible label, and seven fractional pixel font sizes.

We fixed all of these. The unused imports and variables were removed, the shadowed names were renamed, the broad handlers now catch only the parse errors they expect, and the two duplicated comfort-pool loops in the suggestion code were pulled into one helper. After the fixes, the same inspection reports no Python warnings in `fearless/`, `tests/` or `scripts/`. What remains is in the web files, and we checked each one by hand. Thirteen CSS classes are reported as unused, but they are added at runtime by JavaScript string templates (for example `"depth " + d.level`). The six unresolved `/static/...` links are served by FastAPI's static mount, which the inspector cannot see. The unresolved-variable and duplicated-selector reports in `app.js` point at JSON property names inside template strings and at repeated `$("...")` lookups.

The repository includes the `.idea` project files: run configurations for **Fearless Room server** (uvicorn on port 8787) and **Fearless Room tests** (pytest on `tests/`), the module file with pytest as the test runner, and the inspection profile. A judge who opens the project in PyCharm and picks the project's virtual environment as the interpreter can start the server or the tests from the Run menu. The hackathon's JetBrains licence codes had not arrived by the time we finished, so we did not use Junie or JetBrains AI Assistant, and we do not claim to have.

## Challenges we ran into

- **Licensed data.** The GRID data cannot be committed or hosted. The app reads it from a folder outside the project, derived files go to an ignored directory, and without the data the app falls back to a synthetic demo league with invented teams.
- **Roles.** Assigning roles from roster order gave nonsense, so we built the inference described above and checked it against known rosters.
- **Side choice.** Sides do not simply alternate between games in this data, so replay uses the recorded sides and the board lets the coach swap sides.
- **Small samples.** Team-level draft samples are small, especially in Games 4 and 5. Every rate shows its counts, and the interface flags small samples instead of hiding them.

## Accomplishments that we're proud of

- A Fearless rules engine that matches the recorded pro drafts: replaying all 34,702 recorded draft actions, only one was rejected, a ban on a champion that had been picked earlier in that series.
- Pool depth warnings that make the late-series squeeze visible for each player.
- An honest win estimate with held-out evaluation shown in the product itself.

## What we learned

Series planning under Fearless is mostly about what remains, not what is strong in a single game. Showing the evidence next to every number matters more for coaches than a single recommendation.

## What's next

- Role-aware flex pick modelling in suggestions.
- Patch-window filters in the scouting view.
- Import of a team's own scrim drafts, kept locally.
- Side-selection planning across a series.

## Built with

Python, FastAPI, scikit-learn, NumPy, JavaScript, HTML, CSS, GRID esports data (hackathon license), PyCharm 2025.3 (code inspection, run configurations).
