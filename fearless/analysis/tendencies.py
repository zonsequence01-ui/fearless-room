"""Draft tendency analysis for one team, split by series game number."""
from __future__ import annotations

from collections import Counter

from fearless.stats import rate
from fearless.store import Store


def _phase(seq: int) -> int:
    return 1 if seq <= 6 else 2


def _team_games(store: Store, team_id: str, patches: set[str] | None = None, opponent_id: str | None = None):
    out = []
    for g in store.team_games.get(team_id, []):
        if patches and g.get("patch") not in patches:
            continue
        if opponent_id and opponent_id not in g["by_id"]:
            continue
        out.append(g)
    return out


def tendencies(store: Store, team_id: str, patches: set[str] | None = None, opponent_id: str | None = None,
               pick_limit: int | None = 12) -> dict:
    games = _team_games(store, team_id, patches, opponent_id)
    buckets = {"all": games, "1": [], "2": [], "3+": []}
    for g in games:
        n = g.get("game_number") or 1
        buckets["1" if n == 1 else "2" if n == 2 else "3+"].append(g)

    result = {}
    for key, gs in buckets.items():
        result[key] = _bucket(store, team_id, gs, pick_limit)
    result["by_game_number"] = _by_game_number(team_id, games)
    result["sample"] = {"games": len(games), "series": len({g["series_id"] for g in games})}
    return result


def _bucket(store: Store, team_id: str, gs: list[dict], pick_limit: int | None = 12) -> dict:
    n = len(gs)
    wins = sum(1 for g in gs if g["by_id"][team_id].get("won"))
    bans1, bans2, picks, first_picks = Counter(), Counter(), Counter(), Counter()
    pick_wins = Counter()
    opp_picks = Counter()
    blue = [g for g in gs if g["by_id"][team_id].get("side") == "blue"]
    side_split = {
        "blue": rate(sum(1 for g in blue if g["by_id"][team_id].get("won")), len(blue)),
        "red": rate(sum(1 for g in gs if g["by_id"][team_id].get("side") == "red" and g["by_id"][team_id].get("won")), n - len(blue)),
    }
    for g in gs:
        opp_id = next(t for t in g["by_id"] if t != team_id)
        seen_first = False
        for d in g.get("draft", []):
            c = d.get("champion")
            if not c:
                continue
            if d["team_id"] == team_id:
                if d["kind"] == "ban":
                    (bans1 if _phase(d["seq"]) == 1 else bans2)[c] += 1
                else:
                    picks[c] += 1
                    if g["by_id"][team_id].get("won"):
                        pick_wins[c] += 1
                    if not seen_first:
                        first_picks[c] += 1
                        seen_first = True
            elif d["team_id"] == opp_id and d["kind"] == "pick":
                opp_picks[c] += 1

    def top(counter: Counter, k=8, wins_counter: Counter | None = None):
        rows = []
        for champ, v in counter.most_common(k):
            row = {"champion": champ, "role": store.champ_role.get(champ), **rate(v, n)}
            if wins_counter is not None:
                row["win"] = rate(wins_counter[champ], v)
            rows.append(row)
        return rows

    return {
        "games": n,
        "record": rate(wins, n),
        "sides": side_split,
        "bans_phase_1": top(bans1),
        "bans_phase_2": top(bans2),
        "picks": top(picks, pick_limit, pick_wins),
        "first_picks": top(first_picks, 6),
        "opponent_picks_against": top(opp_picks, 8),
    }


def _by_game_number(team_id: str, games: list[dict]) -> list[dict]:
    rows = []
    for n in (1, 2, 3, 4, 5):
        gs = [g for g in games if (g.get("game_number") or 1) == n]
        if not gs:
            continue
        wins = sum(1 for g in gs if g["by_id"][team_id].get("won"))
        picks = Counter()
        for g in gs:
            for d in g.get("draft", []):
                if d["team_id"] == team_id and d["kind"] == "pick" and d.get("champion"):
                    picks[d["champion"]] += 1
        rows.append({
            "game_number": n,
            "games": len(gs),
            "record": rate(wins, len(gs)),
            "top_picks": [{"champion": c, "count": v} for c, v in picks.most_common(5)],
        })
    return rows


def priority_table(store: Store, patches: set[str] | None = None) -> dict[str, dict]:
    """League-wide presence (picked or banned) per champion, used as a meta prior."""
    presence, picks, wins = Counter(), Counter(), Counter()
    n = 0
    for g in store.games:
        if patches and g.get("patch") not in patches:
            continue
        n += 1
        seen = set()
        for d in g.get("draft", []):
            c = d.get("champion")
            if c and c not in seen:
                presence[c] += 1
                seen.add(c)
            if c and d["kind"] == "pick":
                picks[c] += 1
        for t in g["teams"]:
            if t.get("won"):
                for p in t["players"]:
                    if p.get("champion"):
                        wins[p["champion"]] += 1
    return {
        c: {"presence": presence[c], "presence_rate": presence[c] / n if n else 0, "picks": picks[c],
            "win_rate": wins[c] / picks[c] if picks[c] else None, "games": n}
        for c in store.champions
    }
