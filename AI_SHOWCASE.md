# Building Fearless Room with JetBrains Junie

Fearless Room is a series-level Fearless Draft prep tool for League of Legends coaches. This page records how JetBrains Junie CLI 26.12.2 was used on 30–31 December 2026 to add two scouting features, fix rule and comfort-pool parity bugs, unify the exported scouting brief, and tighten the landing and draft layouts. The test suite went from 34 to 200 passing tests over eleven Junie runs.

## Who did what

The entrant signed Junie in to their JetBrains account and chose to have an AI assistant operate it. That assistant wrote every prompt quoted here, ran Junie in headless mode, reviewed each diff, decided what to keep or reject, and wrote this page. Junie wrote the application code and tests. The assistant's only edits to that code were missing trailing newlines at the end of files. The assistant also maintains the project guidelines in `.junie/AGENTS.md` and updated README.md and METHODOLOGY.md.

## How this maps to the judging

| What judges look for | Where it shows here |
|---|---|
| Clear, complete account of using JetBrains tools | The run log below, the quoted prompts, and `.junie/AGENTS.md` and `.idea/runConfigurations/` in the repository |
| A prompt that worked | The first feature prompt, the planning prompt, and the reproduce-before-fixing prompt |
| A bug an agent caught | The 390px overflow Junie found in its own check, and the side-override and Soft Fearless bugs from its planning pass |
| A change that was rejected, and why | The win-delta idea, two of Junie's five proposals, the strict replay rule, the dropped Soft-mode what-if picks, and the retention metric |
| Category 2: which pick/ban tendencies repeat | Opponent picks still open |
| Category 2: how the draft shifts in Game 3, 4 or 5 | Late-series shift and Role pivots |

## Run log

| Run | Purpose | Time | Tests after |
|---|---|---|---|
| 1 | Build Opponent picks still open | 6.5 min | 40 |
| 2 | Review fixes for run 1 | 4.5 min | 44 |
| 3 | Planning only | 2.5 min | 44 |
| 4 | Reproduce and fix five bugs | 8 min | 66 |
| 5 | Review fixes for run 4 | 9 min | 97 |
| 6 | Build Late-series shift | 11.5 min | 112 |
| 7 | Review fixes for run 6, layout and flex roles | 7.5 min | 119 |
| 8 | Unify comfort pools and subtract current-game picks | 5 min | 147 |
| 9 | Unify scouting brief exports across Python and browser | 12 min | 199 |
| 10 | Redesign landing screen and single-row desktop chrome | 5.5 min | 200 |
| 11 | Visual review fixes for badge and 320px matchup wrapping | 3 min | 200 |

Each run used `junie --trust-project --max-steps 80 --output-format json --task "<prompt>"`. Runs 2, 5, and 11 resumed the previous session with `--session-id`. All usage came from the account's included JetBrains AI quota.

## Round one: Opponent picks still open

### Choosing the task

The first idea was to show, on every draft suggestion, how much the win estimate would move. On the synthetic demo league the held-out model scored 0.457 accuracy and a log-loss of 0.701 against a 0.715 baseline, so a per-card delta would mostly have shown noise. That idea was dropped before Junie was started.

The replacement answers a plainer coaching question: which champions does this opponent usually pick at this stage of a series, and which of those can they still take?

### Setup

Project rules went into `.junie/AGENTS.md`: where the UI lives, that every new snapshot field must also exist in the browser engine, that rates carry their sample size, and that licensed GRID data stays out of the repository. Junie was run with `--trust-project` so it loaded that file.

### First prompt

The prompt asked for an `opponent_outlook` field in the FastAPI snapshot, the same logic in `docs/engine.js`, and a small table at the top of the Suggestions tab. The data rules were:

> Use the opponent's historical pick counts from the matching game-number bucket in fearless/analysis/tendencies.py ("1", "2" or "3+"). If that bucket has fewer than 5 games, use the "all" bucket and say so in a basis field.
> Keep only champions that team_b can still pick in this game (respect Soft Fearless, where locks depend on the team) and whose role team_b has not filled yet in this game.
> Do not invent a probability. The rate is the share of past games in which they picked that champion.

Junie split the work. It wrote the Python analysis itself and handed the browser engine and the UI to two subagents. It wrote the tests before the module existed and ran them once to see them fail.

A few things it did on its own during that run:

- The existing tendencies output keeps only the top 12 picks. Junie added an unlimited option so filtering happens before the top five are chosen, and tested that case.
- Its UI subagent checked `snap.source === "demo"`. The browser demo reports `"synthetic demo (live web)"`, so Junie widened that check before finishing.
- The prompt said not to touch `data/`. Running the tests would normally rewrite a cache file there, so Junie pointed `FEARLESS_CACHE_DIR` at a temporary folder and deleted it afterwards.
- Its headless Chrome check failed at 390px. The new table fit, but the page was 492px wide because the existing row of series action buttons did not wrap. Junie added `flex-wrap: wrap` to `.seriesactions` and rechecked.

That run took about six and a half minutes and left 40 passing tests, up from 34.

### Review and second prompt

The review found problems worth sending back:

- The table still appeared after the draft was complete.
- With no history, the UI printed "From 0 matches..." above the empty-state message.
- The copy said "matches" where the rest of the app says "games". This came from the example wording in the first prompt.
- `docs/demo-bundle.json` had grown from 1.50 MB to 1.86 MB because every field of every historical pick was exported.
- `low_sample` was computed but never shown, and the Picked counts were left-aligned.

The same prompt also asked Junie to fix an older wording bug: suggestion reasons said "pro games" even on the synthetic demo league. Junie wrote a failing test for that first, then changed the label to follow the data source.

For the bundle, Junie now exports only champion and count and recomputes the Wilson interval in the browser. The bundle came down to 1.54 MB. It also added a test that runs `docs/engine.js` under Node and compares the result with Python across 100 draft states. That test skips when Node is not installed.

The second run took about four and a half minutes.

Two limitations were left open after this round: flex picks were filtered by their primary role, and the 95% interval was only visible on hover. Both were taken up in round two.

## Round two: planning with Junie

The second round started with a planning-only run:

> Planning only. Do not modify, create or delete any file in this repository.
> Propose 5 candidate improvements that would genuinely help a coach prepare for a Bo5 series. Judges for this category ask two questions:
> 1. What pick/ban tendencies repeat most often for this opponent?
> 2. How does the opponent's draft strategy shift in a Fearless Draft Game 3, 4, or 5 scenario?
> Prefer observed counts with sample sizes over new model scores. Also list any concrete bugs or Python/browser mismatches you notice while reading.

Junie proposed an opponent tendency matrix, a late-series comparison, lock-dependent pivots, evidence-backed counter options, and a Bo5 scenario brief. The assistant chose the late-series comparison and a small version of the pivots, because together they answer the second judge question with observed counts. Counter options were rejected because matchup win rates are confounded by team strength and patch, and the demo win model is weak. The scenario brief was rejected because the What-if tab already covers that ground. The tendency matrix was left for later since the Scouting tab already lists the main tendencies.

Junie also reported seven concrete problems with file and line references.

## Reproducing bugs before fixing them

Five of those were sent back with a strict order of work:

> Write a failing test that reproduces it first. Run it and confirm it fails. If you cannot reproduce it, do NOT change code for it. Record it as rejected with the reason.

Junie reproduced all five, and its session log shows the failing test runs before each fix:

1. After a side swap, Python reported both teams on the same side. `side_of` returned the override for either team. It now treats the override as team A's side and gives team B the opposite one.
2. In Soft Fearless, Python blocked bans on champions the other team had picked earlier, even though that team could still pick them. Bans now use the acting team's locks, matching the browser engine.
3. The What-if planner applied locks to both teams in Soft mode and even when Fearless was off.
4. Loading a past series could leave stale drafts from the previous state in later games.
5. The browser demo showed earlier picks as locked when Fearless was off.

## Review: two fixes sent back

The tests passed, but the diff review found two regressions.

Junie had made replay reject any series that was not the same matchup. The "Jump to Game 3 Fearless Pinch" button loads team A's first past series with three or more games, so that button would fail whenever the series was against someone else. The review prompt asked Junie to accept any series team A played and map the historical opponent onto the current opponent.

In Soft mode, Junie had silently dropped the coach's hypothetical what-if picks because they had no owner. The fix now adds a "Hypothetical picks by" team selector in Soft mode, and those picks lock only for that team.

The same run also dealt with cards that credited Fearless for patterns in history whose draft rules were not recorded. The synthetic league now records its rules (hard Fearless and best-of), and the cards state which rules the history used or that they are unknown.

## Late-series shift

Run 6 built the chosen feature in `fearless/analysis/shift.py`. It compares Game 1 with Games 3 to 5, or with Game 3, 4 or 5 alone, using only series that reached those games, so both sides of the comparison come from the same series. Role pivots show what a team played in a role after its most played champion there had been picked earlier in the same series.

For the static demo the prompt asked for precomputed results instead of a second JavaScript implementation. A parity test checks every demo team and game group against Python. The same run also removed duplicate series data from the demo bundle, which had grown to 2.09 MB during run 5. The bundle is now about 1.07 MB.

While checking the 320px layout, Junie also wrapped the game tabs and role filter, which had been pushing the page wider than the screen.

## Review: cutting the assistant's own metric

The first version of the shift section worked, but screenshots showed several problems, and one of them came from the prompt itself. The assistant had asked how many of the team's usual Game 1 picks were still picked late. Under hard Fearless a champion picked in Game 1 cannot be picked again in that series, so the number said nothing useful. Run 7 removed it.

The other changes in that run:

- Pick changes were split into "Picked more often late" and "Picked less often late", since the combined list was mostly drops.
- Game 1, late and change got their own right-aligned columns, and role pivots were cut to the top three replacements in a table.
- A CSS rule that squeezed every Scouting table and split the word "Change" at 320px was scoped to the new tables.
- The rules wording became plain sentences such as "Hard Fearless in all 23 series."

## Closing the earlier gaps

Run 7 also handled the leftovers from round one:

- The 95% interval now appears under each count in Opponent picks still open.
- A champion gets a secondary role when it was played there in at least 2 games and 15% of its games. The outlook keeps a flex champion while any of its roles is open, and the champion picker matches secondary roles. No champion in the synthetic league meets that threshold, so this path is covered by tests on hand-built data.
- Below 820px the header no longer sticks to the top of the screen, and the setup controls sit in a two-column grid.
- The pool heatmap scrolls inside its own container on narrow screens.

## Round three: closing the remaining gaps and tightening the first screen

After round two, two concrete issues from Junie's earlier planning list were still open, and inspecting the live screenshots at 1440px exposed a bigger design problem:

1. **Comfort-pool mismatch broke the Game 3 Pinch demo.** Because `fearless_pool_heatmap` in `fearless/analysis/comp.py` and both `poolDepth` and `poolHeatmap` in `docs/engine.js` counted every champion a player had ever played (10 to 14 champions) instead of `comfort_pool()`, clicking "Jump to Game 3 Fearless Pinch (20 locks)" showed all 10 roles as `SAFE`. Run 8 unified every pool display on `comfort_pool()`, subtracted current-game picks as well as Fearless locks and bans, and added Node parity tests. On the default Game 3 scenario, Golden Lynx now shows 1 `CRITICAL` role (jungle, 1/4) and 1 `THIN` role (top, 2/5), and Amber Wolves shows 1 `THIN` role (bottom, 2/5).
2. **Scouting brief export parity.** Run 9 added *Opponent picks still open* and *Late-series shift & Role pivots* to `fearless/analysis/brief.py`, the printable HTML prep sheet, and `docs/engine.js`, and restored Coach Notes, Opponent Ban Priorities, and Side Splits to the browser Markdown export with parity tests.
3. **First-30-seconds screen and desktop chrome.** At 1440px the old landing screen was a text wall with two competing blue primary buttons, and the topbar and seriesbar wrapped onto four rows (~220px). Run 10 demoted the topbar "Start series" button to a secondary style, kept both bars on single rows (62px and 59px at 1440px), added a "Scout Game 3–5 Shifts" shortcut next to the Game 3 Pinch button, and structured the landing page around three concise capability panels and a live data provenance line.
4. **Visual review (Run 11).** Inspecting the Run 10 screenshots caught two truncations: the demo badge clipped to `Demo mode · synthetic le...` and team names clipped to `Golden ...` at 320px. Run 11 shortened the badge to `Synthetic demo` and allowed mobile matchup headers to wrap.

## What is still open

The late-series numbers describe what happened in past series and are labeled that way in the app. The synthetic demo has no champion that meets the 15% secondary-role threshold, so flex-role filtering is verified on unit-test fixtures rather than visible on the demo data.

## Earlier PyCharm work

Before this feature, the project was checked with PyCharm 2025.3's command-line inspector, `bin/inspect.sh`. The repository's earlier write-up records 33 Python findings from that pass, including unused imports and shadowed names. Three shared run configurations remain in `.idea/runConfigurations/`. The earlier versions of the app were built with an AI-assisted workflow that did not use Junie.

## Result

- 200 of 200 pytest tests pass. The browser parity tests run `docs/engine.js` under Node and skip when Node is not installed.
- Headless Playwright smoke tests pass on both the FastAPI server and the static browser demo, with no console errors or failed requests.
- Every tab was checked at 1440px, 390px and 320px with no horizontal page overflow. The lowest measured text contrast in those tabs was 6.04:1.
- The public repository and demo contain only synthetic data.
