"""Matched-series historical draft shifts, not causal Fearless estimates."""
from __future__ import annotations

from collections import Counter, defaultdict

from fearless.config import ROLES
from fearless.stats import rate
from fearless.store import Store


def _counts(games: list[dict], team_id: str, kind: str) -> Counter:
    counts = Counter()
    for game in games:
        counts.update({d["champion"] for d in game.get("draft", [])
                       if d.get("team_id") == team_id and d.get("kind") == kind and d.get("champion")
                       and (kind != "ban" or (d.get("seq") is not None and d["seq"] <= 6))})
    return counts


def _top(counts: Counter) -> list[str]:
    return [c for c, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:5]]


def _changes(first: Counter, later: Counter, first_n: int, later_n: int) -> list[dict]:
    rows = []
    for champion in first.keys() | later.keys():
        if first[champion] + later[champion] < 3:
            continue
        a = rate(first[champion], first_n)["rate"]
        b = rate(later[champion], later_n)["rate"]
        rows.append({"champion": champion, "game1_count": first[champion], "game1_rate": a,
                     "later_count": later[champion], "later_rate": b,
                     "delta_pp": (b - a) * 100})
    rows.sort(key=lambda row: (-abs(row["delta_pp"]), row["champion"]))
    return rows


def _rules(store: Store, series_ids) -> dict:
    rules = {key: 0 for key in ("hard", "soft", "off", "unknown")}
    for sid in series_ids:
        recorded = store.series_by_id[sid].get("rules")
        mode = recorded.get("fearless") if isinstance(recorded, dict) else None
        rules[mode if mode in ("hard", "soft", "off") else "unknown"] += 1
    return rules


def _rules_summary(rules: dict) -> str:
    total = sum(rules.values())
    if not total:
        return "Draft rules unknown."
    labels = {"hard": "hard Fearless", "soft": "soft Fearless", "off": "off", "unknown": "unknown"}
    active = [mode for mode in labels if rules.get(mode, 0)]
    if len(active) == 1:
        mode = active[0]
        if mode == "unknown":
            return f"Draft rules unknown for all {total} series."
        if mode == "off":
            return f"Fearless off in all {total} series."
        label = labels[mode]
        return f"{label[0].upper() + label[1:]} in all {total} series."
    return "Draft rules: " + ", ".join(f"{labels[mode]} {rules[mode]}" for mode in active) + "."


def late_series_shift(store: Store, team_id: str, game: str = "3+") -> dict:
    """Compare Game 1 to selected later games only within series containing both."""
    if game not in ("3", "4", "5", "3+"):
        raise ValueError("game must be 3, 4, 5, or 3+")
    selected = {3, 4, 5} if game == "3+" else {int(game)}
    by_series = defaultdict(list)
    for g in store.team_games.get(team_id, []):
        by_series[g["series_id"]].append(g)
    matched = []
    for sid, games in by_series.items():
        first = next((g for g in games if g.get("game_number") == 1), None)
        later = [g for g in games if g.get("game_number") in selected]
        if first and later:
            matched.append((sid, games, first, later))
    first_games = [first for _, _, first, _ in matched]
    later_games = [g for _, _, _, later in matched for g in later]
    n1, n2 = len(first_games), len(later_games)
    rules = _rules(store, (sid for sid, _, _, _ in matched))
    picks1, picks2 = _counts(first_games, team_id, "pick"), _counts(later_games, team_id, "pick")
    pick_changes = _changes(picks1, picks2, n1, n2)

    usual = defaultdict(Counter)
    for g in store.team_games.get(team_id, []):
        for role, champion in _role_picks(g, team_id).items():
            usual[role][champion] += 1
    usual = {role: _top(counts)[0] for role, counts in usual.items()}
    pivots = defaultdict(Counter)
    pivot_series = set()
    pivot_games = 0
    for sid, games in by_series.items():
        for g in games:
            number = g.get("game_number") or 0
            if number not in (2, 3, 4, 5):
                continue
            prior = {d["champion"] for old in store.series_by_id[sid]["games"]
                     if 0 < (old.get("game_number") or 0) < number for d in old.get("draft", [])
                     if d.get("kind") == "pick" and d.get("champion")}
            eligible = False
            for role, champion in _role_picks(g, team_id).items():
                if usual.get(role) in prior:
                    pivots[role][champion] += 1
                    eligible = True
            if eligible:
                pivot_series.add(sid)
                pivot_games += 1
    role_pivots = []
    for role in ROLES:
        counts = pivots[role]
        n = sum(counts.values())
        if n < 3:
            continue
        replacements = []
        for champion, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:3]:
            r = rate(count, n)
            replacements.append({"champion": champion, "count": count, "rate": r["rate"]})
        role_pivots.append({"role": role, "from": usual[role], "n": n,
                            "low_sample": rate(n, n)["low_sample"], "replacements": replacements})
    role_pivots.sort(key=lambda row: -row["n"])
    pivot_rules = _rules(store, pivot_series)
    return {
        "game": game,
        "sample": {"series": len(matched), "game1_games": n1, "later_games": n2,
                   "low_sample": min(n1, n2) < 5, "rules": rules, "rules_summary": _rules_summary(rules)},
        "bans_phase_1": _changes(_counts(first_games, team_id, "ban"), _counts(later_games, team_id, "ban"), n1, n2)[:4],
        "picks_positive": [row for row in pick_changes if row["delta_pp"] > 0][:4],
        "picks_negative": [row for row in pick_changes if row["delta_pp"] < 0][:3],
        "pivot_sample": {"series": len(pivot_series), "games": pivot_games,
                         "low_sample": rate(pivot_games, pivot_games)["low_sample"],
                         "rules": pivot_rules, "rules_summary": _rules_summary(pivot_rules)},
        "role_pivots": role_pivots,
        "reason": None if matched else "No series contain both Game 1 and the selected later game(s).",
    }


def _role_picks(game: dict, team_id: str) -> dict[str, str]:
    roles = defaultdict(list)
    for player in game["by_id"][team_id].get("players", []):
        if player.get("role") in ROLES:
            roles[player["role"]].append(player.get("champion"))
    return {role: champs[0] for role, champs in roles.items() if len(champs) == 1 and champs[0]}
