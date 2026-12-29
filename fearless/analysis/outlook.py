"""Historical opponent picks that remain open in the current draft."""
from __future__ import annotations

from fearless.analysis.tendencies import tendencies
from fearless.config import ROLES
from fearless.series_state import SeriesState
from fearless.store import Store


def opponent_outlook(store: Store, ss: SeriesState, game_number: int) -> dict:
    history = tendencies(store, ss.team_b, pick_limit=None)
    basis = "1" if game_number == 1 else "2" if game_number == 2 else "3+"
    if history[basis]["games"] < 5:
        basis = "all"
    bucket = history[basis]
    unavailable = ss.unavailable(game_number, ss.team_b)
    filled = {store.champ_role.get(c) for c in ss.picks(game_number, ss.team_b)}
    rows = []
    for pick in bucket["picks"]:
        if pick["champion"] in unavailable or pick["role"] not in ROLES or pick["role"] in filled:
            continue
        rows.append({k: pick[k] for k in ("champion", "role", "count", "n", "rate", "ci_low", "ci_high", "low_sample")})
        if len(rows) == 5:
            break
    reason = None
    if not rows:
        reason = ("No historical picks are available for this opponent." if not bucket["games"] else
                  "None of their past picks are still open for an unfilled role.")
    return {"basis": basis, "n": bucket["games"], "rows": rows, "reason": reason}
