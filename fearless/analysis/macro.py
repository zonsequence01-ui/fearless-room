"""Early-game macro context per team, used as supporting context for drafts."""
from __future__ import annotations

from collections import defaultdict

from fearless.stats import rate
from fearless.store import Store

KEYS = [("first_blood", "First blood"), ("first_grub", "First void grubs"), ("first_dragon", "First dragon"),
        ("first_herald", "First herald"), ("first_tower", "First tower")]


def macro_profile(store: Store, team_id: str, patches: set[str] | None = None) -> dict:
    games = [g for g in store.team_games.get(team_id, []) if not patches or g.get("patch") in patches]
    out: dict = {"games": len(games), "objectives": []}
    for key, label in KEYS:
        got, n, times, got_and_won = 0, 0, [], 0
        for g in games:
            m = g.get("macro", {}).get(key)
            if not m or not m.get("team_id"):
                continue
            n += 1
            if m["team_id"] == team_id:
                got += 1
                if g["by_id"][team_id].get("won"):
                    got_and_won += 1
                if m.get("t") is not None:
                    times.append(m["t"])
        times.sort()
        out["objectives"].append({
            "key": key, "label": label, **rate(got, n),
            "median_time": times[len(times) // 2] if times else None,
            "win_when_taken": rate(got_and_won, got),
        })
    # composition link: first dragon rate by whether the team picked a jungler with high early presence
    by_jg = defaultdict(lambda: [0, 0])
    for g in games:
        m = g.get("macro", {}).get("first_dragon")
        if not m:
            continue
        jg = next((p["champion"] for p in g["by_id"][team_id]["players"] if p.get("role") == "jungle"), None)
        if not jg:
            continue
        by_jg[jg][1] += 1
        by_jg[jg][0] += 1 if m["team_id"] == team_id else 0
    out["first_dragon_by_jungler"] = [
        {"champion": c, **rate(v[0], v[1])} for c, v in sorted(by_jg.items(), key=lambda kv: -kv[1][1])[:6]
    ]
    durs = [g.get("duration") for g in games if isinstance(g.get("duration"), (int, float))]
    out["avg_duration"] = sum(durs) / len(durs) if durs else None
    return out
