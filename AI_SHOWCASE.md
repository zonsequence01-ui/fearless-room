# How Junie added "Opponent picks still open" to Fearless Room

Fearless Room is a series-level Fearless Draft prep tool for League of Legends coaches. This note covers one feature built with JetBrains Junie CLI 26.12.2 on 30 December 2026.

Who did what: the entrant signed Junie in to their JetBrains account and chose to have an AI assistant operate it. That assistant wrote the prompts below, ran Junie in headless mode, reviewed each diff, and wrote this note. Junie wrote the feature code. The assistant's only edits to that code were two missing trailing newlines.

## Choosing the task

The first idea was to show, on every draft suggestion, how much the win estimate would move. On the synthetic demo league the held-out model scored 0.457 accuracy and a log-loss of 0.701 against a 0.715 baseline, so a per-card delta would mostly have shown noise. That idea was dropped before Junie was started.

The replacement answers a plainer coaching question: which champions does this opponent usually pick at this stage of a series, and which of those can they still take?

## Setup

Project rules went into `.junie/AGENTS.md`: where the UI lives, that every new snapshot field must also exist in the browser engine, that rates carry their sample size, and that licensed GRID data stays out of the repository. Junie was run with `--trust-project` so it loaded that file.

## First prompt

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

## Review and second prompt

The review found problems worth sending back:

- The table still appeared after the draft was complete.
- With no history, the UI printed "From 0 matches..." above the empty-state message.
- The copy said "matches" where the rest of the app says "games". This came from the example wording in the first prompt.
- `docs/demo-bundle.json` had grown from 1.50 MB to 1.86 MB because every field of every historical pick was exported.
- `low_sample` was computed but never shown, and the Picked counts were left-aligned.

The same prompt also asked Junie to fix an older wording bug: suggestion reasons said "pro games" even on the synthetic demo league. Junie wrote a failing test for that first, then changed the label to follow the data source.

For the bundle, Junie now exports only champion and count and recomputes the Wilson interval in the browser. The bundle is 1.54 MB. It also added a test that runs `docs/engine.js` under Node and compares the result with Python across 100 draft states. That test skips when Node is not installed.

The second run took about four and a half minutes.

## What was left alone

Junie noted that roles come from the existing primary-role inference, so flex picks can be filtered by the wrong role. That limitation is unchanged. The 95% interval sits in a hover title on the count, which touch users will not see.

## Earlier PyCharm work

Before this feature, the project was checked with PyCharm 2025.3's command-line inspector, `bin/inspect.sh`. The repository's earlier write-up records 33 Python findings from that pass, including unused imports and shadowed names. Three shared run configurations remain in `.idea/runConfigurations/`. The earlier versions of the app were built with an AI-assisted workflow that did not use Junie.

## Result

- 44 of 44 pytest tests pass.
- Headless Playwright smoke tests pass on both the FastAPI server and the static browser demo, with no console errors or failed requests.
- The new section was checked at 1440px and 390px with no horizontal overflow.
- The public repository and demo contain only synthetic data.
