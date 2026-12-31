"""Rule-generated coaching cards. Every card cites counts and sample sizes."""
from __future__ import annotations

from collections import Counter

from fearless.analysis.macro import macro_profile
from fearless.analysis.pools import pool_depth
from fearless.analysis.recommend import Analyzer
from fearless.analysis.shift import _rules_summary
from fearless.analysis.tendencies import tendencies
from fearless.series_state import SeriesState
from fearless.store import Store


def _pct(x: float | None) -> str:
    return "–" if x is None else f"{round(100 * x)}%"


def _historical_rules(store: Store, team_id: str) -> str:
    series = store.team_series.get(team_id, [])
    counts = Counter()
    for s in series:
        rules = s.get("rules") or {}
        mode = rules.get("fearless") if isinstance(rules, dict) else None
        counts[mode if mode in ("hard", "soft", "off") else "unknown"] += 1
    return _rules_summary(counts)


def how_to_win_cards(store: Store, an: Analyzer, ss: SeriesState, game_number: int) -> list[dict]:
    us, opp = ss.team_a, ss.team_b
    us_name, opp_name = store.team_name(us).strip(), store.team_name(opp).strip()
    cards: list[dict] = []

    # 1. opponent repeated first-phase bans / priority picks in game 1 vs later games
    t_opp = tendencies(store, opp)
    g1 = t_opp["1"]
    if g1["games"] >= 3 and g1["first_picks"]:
        fp = g1["first_picks"][0]
        if fp["count"] >= 2:
            cards.append({
                "kind": "tendency", "title": f"{opp_name} first-pick lean in Game 1",
                "text": f"In Game 1, {opp_name}'s first pick was {fp['champion']} in {fp['count']} of {fp['n']} series.",
                "evidence": f"Game 1 series: {fp['n']}. Range {_pct(fp['ci_low'])}–{_pct(fp['ci_high'])}.",
                "low_sample": fp["low_sample"],
            })
    later = t_opp["3+"]
    if later["games"] >= 2 and later["picks"]:
        lp = later["picks"][0]
        cards.append({
            "kind": "fearless", "title": f"{opp_name} in Games 3+",
            "text": f"In recorded Games 3+, {opp_name}'s most common pick was {lp['champion']} ({lp['count']} of {lp['n']} games, record {lp['win']['count']}–{lp['win']['n'] - lp['win']['count']}).",
            "evidence": f"Games 3+ played by {opp_name}: {lp['n']}. {_historical_rules(store, opp)}",
            "low_sample": lp["n"] < 5,
        })

    # 2. opponent comfort picks still available in this game
    locked_opp = set(ss.fearless_locked(game_number, opp if ss.mode == "soft" else None))
    banned = set(ss.bans(game_number))
    picked = set(ss.picks(game_number, us) + ss.picks(game_number, opp))
    opp_depth = pool_depth(an.pools(opp), locked_opp, banned, picked)
    thin = [d for d in opp_depth if d["level"] != "ok"]
    for d in thin:
        cards.append({
            "kind": "pool", "title": f"{opp_name} {d['role']} pool is {d['level']}",
            "text": f"{d['player'].strip()} has {d['available_count']} comfort pick(s) left for {d['role']}"
                    + (f": {', '.join(d['available'])}." if d["available"] else "."),
            "evidence": f"Comfort pool {d['comfort_total']}; lost to Fearless: {', '.join(d['lost_to_fearless']) or 'none'}; banned now: {', '.join(d['banned_now']) or 'none'}; picked now: {', '.join(d['picked_now']) or 'none'}.",
            "low_sample": False,
        })
    avail_threats = []
    for d in opp_depth:
        avail_threats.extend((d["role"], c) for c in d["available"])

    # 3. our own pool depth
    locked_us = set(ss.fearless_locked(game_number, us if ss.mode == "soft" else None))
    us_depth = pool_depth(an.pools(us), locked_us, banned, picked)
    for d in us_depth:
        if d["level"] != "ok":
            cards.append({
                "kind": "pool-self", "title": f"Our {d['role']} pool is {d['level']}",
                "text": f"{d['player'].strip()} has {d['available_count']} comfort pick(s) left for {d['role']}. Plan this role early.",
                "evidence": f"Lost to Fearless: {', '.join(d['lost_to_fearless']) or 'none'}; banned now: {', '.join(d['banned_now']) or 'none'}; picked now: {', '.join(d['picked_now']) or 'none'}.",
                "low_sample": False,
            })

    # 4. game 2 record grouped by a game 1 pick
    effect = _fearless_effect(store, opp)
    if effect:
        cards.append(effect)

    # 5. macro context
    mp = macro_profile(store, opp)
    for o in mp["objectives"]:
        if o["n"] >= 8 and o["rate"] is not None and (o["rate"] >= 0.6 or o["rate"] <= 0.4):
            word = "often" if o["rate"] >= 0.6 else "rarely"
            cards.append({
                "kind": "macro", "title": f"{opp_name} {word} takes {o['label'].lower()}",
                "text": f"{opp_name} got {o['label'].lower()} in {o['count']} of {o['n']} games ({_pct(o['rate'])}).",
                "evidence": f"Range {_pct(o['ci_low'])}–{_pct(o['ci_high'])}. Supporting context for early-game draft plans.",
                "low_sample": o["low_sample"],
            })
            break

    # 6. self-scout: our predictable patterns
    t_us = tendencies(store, us)
    if t_us["1"]["games"] >= 3 and t_us["1"]["first_picks"]:
        fp = t_us["1"]["first_picks"][0]
        if fp["n"] and fp["count"] / fp["n"] >= 0.3:
            cards.append({
                "kind": "self", "title": "Self-scout: our Game 1 first pick",
                "text": f"{us_name} opened Game 1 with {fp['champion']} in {fp['count']} of {fp['n']} series. {opp_name} can prepare for it.",
                "evidence": f"Game 1 series: {fp['n']}.",
                "low_sample": fp["low_sample"],
            })
    return cards


def _fearless_effect(store: Store, opp: str) -> dict | None:
    """Game 2 record for the opponent when their most common Game 1 pick was taken in Game 1."""
    t = tendencies(store, opp)
    if not t["1"]["picks"]:
        return None
    target = t["1"]["picks"][0]["champion"]
    taken_w = taken_n = kept_w = kept_n = 0
    for s in store.team_series.get(opp, []):
        games = sorted(s["games"], key=lambda g: g.get("game_number") or 0)
        if len(games) < 2:
            continue
        g1, g2 = games[0], games[1]
        if opp not in {x["team_id"] for x in g1["teams"]} or opp not in {x["team_id"] for x in g2["teams"]}:
            continue
        g1_picks = {d["champion"] for d in g1.get("draft", []) if d["kind"] == "pick"}
        won2 = next(x for x in g2["teams"] if x["team_id"] == opp).get("won")
        if target in g1_picks:
            taken_n += 1
            taken_w += 1 if won2 else 0
        else:
            kept_n += 1
            kept_w += 1 if won2 else 0
    if taken_n < 3 or kept_n < 3:
        return None
    name = store.team_name(opp).strip()
    return {
        "kind": "fearless", "title": f"{name}'s Game 2 record by Game 1 pick",
        "text": (f"When {target} was picked in Game 1 (by either side), {name} went {taken_w}–{taken_n - taken_w} in Game 2. "
                 f"When it was not picked in Game 1, they went {kept_w}–{kept_n - kept_w}."),
        "evidence": f"Series with a Game 2: {taken_n + kept_n}. Observational comparison, not evidence of cause. {_historical_rules(store, opp)}",
        "low_sample": min(taken_n, kept_n) < 5,
    }


def planner(store: Store, an: Analyzer, ss: SeriesState, game_number: int, hypothetical: list[str], team_id: str | None = None) -> dict:
    """What-if: if these champions get picked in the current game, what is left for later games?"""
    team_id = ss.team_a if team_id is None else team_id
    if team_id not in (ss.team_a, ss.team_b):
        raise ValueError("team_id must be a team in the series")
    base_locked = set(ss.fearless_locked(game_number))
    recorded = {a["champion"] for a in ss.games[game_number - 1] if a["kind"] == "pick"}
    extra = set(hypothetical) - recorded if ss.mode != "off" else set()
    after = set(ss.fearless_locked(game_number + 1)) | extra
    out: dict = {"locked_now": sorted(base_locked), "locked_after": sorted(after), "teams": []}
    for tid in (ss.team_a, ss.team_b):
        pools = an.pools(tid)
        before_team = set(ss.fearless_locked(game_number, tid))
        after_team = set(ss.fearless_locked(game_number + 1, tid)) | (extra if ss.mode == "hard" or (ss.mode == "soft" and tid == team_id) else set())
        out["teams"].append({
            "team_id": tid, "name": store.team_name(tid).strip(),
            "before": pool_depth(pools, before_team),
            "after": pool_depth(pools, after_team),
        })
    return out
