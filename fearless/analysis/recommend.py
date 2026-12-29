"""Pick and ban suggestions for the side on turn.

Suggestions are not ranked into a single answer; each card carries its reasons
and the evidence (counts, sample sizes) behind them, so a coach can weigh them.
Score = meta value + comfort for the team's players + opponent denial
+ counter edge against revealed opponent picks - fearless opportunity cost.
"""
from __future__ import annotations

from collections import Counter, defaultdict

from fearless.analysis.pools import player_pools
from fearless.analysis.tendencies import priority_table
from fearless.config import ROLES
from fearless.series_state import SeriesState
from fearless.store import Store


def _shrunk_wr(wins: int, n: int, prior: float = 0.5, k: float = 8.0) -> float:
    return (wins + prior * k) / (n + k)


def _comfort_index(pools: list[dict]) -> dict[str, list[dict]]:
    """Map each champion to the players who have it in their comfort pool."""
    index: dict[str, list[dict]] = defaultdict(list)
    for p in pools:
        for c in p["champions"]:
            index[c["champion"]].append({"player": p["player"].strip(), "role": p["role"], **c})
    return index


class Analyzer:
    def __init__(self, store: Store):
        self.store = store
        self.priority = priority_table(store)
        self.matchups = self._matchups()
        self._pools: dict[str, list[dict]] = {}

    def pools(self, team_id: str) -> list[dict]:
        if team_id not in self._pools:
            self._pools[team_id] = player_pools(self.store, team_id)
        return self._pools[team_id]

    def _matchups(self):
        """(role, champ, enemy champ) -> [games, champ wins] for same-role lane opponents."""
        m: dict[tuple, list[int]] = defaultdict(lambda: [0, 0])
        for g in self.store.games:
            if len(g["teams"]) != 2:
                continue
            a, b = g["teams"]
            ra = {p.get("role"): p.get("champion") for p in a["players"]}
            rb = {p.get("role"): p.get("champion") for p in b["players"]}
            for r in ROLES:
                ca, cb = ra.get(r), rb.get(r)
                if not ca or not cb:
                    continue
                m[(r, ca, cb)][0] += 1
                m[(r, ca, cb)][1] += 1 if a.get("won") else 0
                m[(r, cb, ca)][0] += 1
                m[(r, cb, ca)][1] += 1 if b.get("won") else 0
        return m

    def counter_edge(self, champ: str, enemies: list[str]) -> list[dict]:
        role = self.store.champ_role.get(champ)
        out = []
        for e in enemies:
            if self.store.champ_role.get(e) != role:
                continue
            n, w = self.matchups.get((role, champ, e), [0, 0])
            if n >= 4:
                out.append({"enemy": e, "games": n, "wins": w, "win_rate": w / n,
                            "shrunk": _shrunk_wr(w, n)})
        return out

    def open_roles(self, ss: SeriesState, team: str, game_number: int) -> list[str]:
        filled = Counter()
        for c in ss.picks(game_number, team):
            r = self.store.champ_role.get(c)
            if r:
                filled[r] += 1
        # greedy: a role is open if fewer picks assigned than slots (flex ignored for openness)
        return [r for r in ROLES if filled[r] == 0]

    @staticmethod
    def future_need(ss: SeriesState, game_number: int, pools: list[dict]) -> dict[str, float]:
        """How much a champion matters to this team in later games (opportunity cost)."""
        remaining_games = max(0, ss.best_of - game_number)
        if remaining_games == 0:
            return {}
        need = {}
        for p in pools:
            for c in p["champions"]:
                need[c["champion"]] = max(need.get(c["champion"], 0), c["share"])
        return {c: v * min(1.0, remaining_games / 2) for c, v in need.items()}

    def suggest(self, ss: SeriesState, game_number: int, limit: int = 6) -> dict:
        step = ss.next_step(game_number)
        if step is None:
            return {"step": None, "cards": []}
        team = step["team_id"]
        opp = ss.team_b if team == ss.team_a else ss.team_a
        blocked = ss.unavailable(game_number, team if step["kind"] == "pick" else None)
        my_pools = self.pools(team)
        opp_pools = self.pools(opp)
        my_need = self.future_need(ss, game_number, my_pools)
        opp_need = self.future_need(ss, game_number, opp_pools)
        opp_revealed = ss.picks(game_number, opp)
        open_roles = self.open_roles(ss, team, game_number)

        comfort_by_champ = _comfort_index(my_pools)
        opp_comfort = _comfort_index(opp_pools)
        games_label = "pro games" if self.store.source == "grid" else "demo games"

        cards = []
        for champ in self.store.champions:
            if champ in blocked:
                continue
            pr = self.priority.get(champ, {})
            presence = pr.get("presence_rate", 0) or 0
            role = self.store.champ_role.get(champ)
            reasons = []
            if step["kind"] == "pick":
                score = 1.2 * presence
                mine = comfort_by_champ.get(champ, [])
                if mine:
                    best = max(mine, key=lambda x: x["games"])
                    score += 2.0 * best["share"] + 0.05 * min(best["games"], 10)
                    reasons.append(f"{best['player']} played it {best['games']} times ({best['wins']} wins)")
                if role in open_roles:
                    score += 0.25
                edges = self.counter_edge(champ, opp_revealed)
                for e in edges:
                    score += 1.5 * (e["shrunk"] - 0.5)
                    reasons.append(f"vs {e['enemy']} ({role}): {e['wins']}–{e['games'] - e['wins']} in {e['games']} {games_label}")
                if opp_need.get(champ, 0) > 0.15:
                    score += 0.8 * opp_need[champ]
                    reasons.append("Denies a comfort pick the opponent still has for later games")
                if my_need.get(champ, 0) > 0.25 and ss.best_of - game_number > 0:
                    score -= 0.6 * my_need[champ]
                    reasons.append("One of our comfort picks for later games in this series")
                if presence >= 0.35:
                    reasons.append(f"Contested in {pr.get('presence', 0)} of {pr.get('games', 0)} {games_label}")
                tag = "comfort" if mine and max(x["share"] for x in mine) >= 0.15 else "meta" if presence >= 0.3 else "flex"
            else:
                score = 1.0 * presence
                theirs = opp_comfort.get(champ, [])
                if theirs:
                    best = max(theirs, key=lambda x: x["games"])
                    score += 2.2 * best["share"] + 0.04 * min(best["games"], 10)
                    reasons.append(f"{best['player']} ({best['role']}) played it {best['games']} times, {best['wins']} wins")
                if opp_need.get(champ, 0) > 0.15:
                    score += 0.5 * opp_need[champ]
                    reasons.append("Likely target for the opponent later in the series")
                if my_need.get(champ, 0) > 0.3:
                    score -= 0.5 * my_need[champ]
                    reasons.append("Also a comfort pick for us")
                if presence >= 0.35:
                    reasons.append(f"Contested in {pr.get('presence', 0)} of {pr.get('games', 0)} {games_label}")
                tag = "deny comfort" if theirs else "meta"
            if not reasons:
                reasons.append("Available and not yet contested much in this series")
            cards.append({"champion": champ, "role": role, "score": round(score, 3), "tag": tag,
                          "reasons": reasons[:3], "presence_rate": round(presence, 3)})
        cards.sort(key=lambda card: -card["score"])
        # keep variety across roles for picks
        chosen = []
        per_role = Counter()
        for c in cards:
            if step["kind"] == "pick" and per_role[c["role"]] >= 2:
                continue
            chosen.append(c)
            per_role[c["role"]] += 1
            if len(chosen) >= limit:
                break
        return {"step": step, "cards": chosen, "open_roles": open_roles}


_analyzer: Analyzer | None = None
_src: str | None = None


def get_analyzer(store: Store) -> Analyzer:
    global _analyzer, _src
    if _analyzer is None or _src != store.source:
        _analyzer = Analyzer(store)
        _src = store.source
    return _analyzer
