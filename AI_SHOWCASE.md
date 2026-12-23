# JetBrains tooling in Fearless Room

This note covers the optional Best AI-Powered Workflow Story prize.

We did not use an AI coding agent on this project. Devpost's welcome email says the free JetBrains codes are sent within five business days of registering, and they had not arrived when we finished the build. Junie and JetBrains AI Assistant were therefore not part of our workflow, and this file does not describe them.

What we did use is PyCharm 2025.3 (build 253.28294.336), through its headless inspector `bin/inspect.sh`. We ran it three times on the project:

1. Without an interpreter configured. This run also produced 35 "invalid type hint" warnings and 17 "no interpreter" warnings, which went away once the virtual environment was set as the interpreter.
2. With the interpreter configured. It reported 33 findings in the Python code under `fearless/`, plus front-end findings in `app.js`, `index.html` and `style.css`.
3. After the fixes. No Python warnings remain in `fearless/`, `tests/` or `scripts/`.

The fixes were ordinary clean-up: unused imports and variables, shadowed names, broad exception handlers, two type-checker warnings, a dropped promise in the front end, and a missing label on the search field. The duplicated comfort-pool loops in `recommend.py` became one helper, `_comfort_index`. The pytest suite (27 tests) passed after every round.

The remaining reports are false positives that we checked by hand: CSS classes added by JavaScript at runtime, `/static/` URLs served by FastAPI, and JSON keys inside template strings. They are listed in the Devpost write-up.
