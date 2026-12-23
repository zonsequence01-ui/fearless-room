"""Infer player roles.

GRID roster order is not role order, so roles are inferred in three passes:
1. champion -> role, seeded from well-known role anchors and spread through
   player co-occurrence;
2. player -> main role, from the champions they played;
3. each game's five players per team are assigned to the five roles by the
   permutation that best matches both signals.
Role labels are our own inference.
"""
from __future__ import annotations

import itertools
from collections import Counter, defaultdict

from fearless.config import ROLES

ANCHORS = {
    "top": ["K'Sante", "Gnar", "Renekton", "Jax", "Ornn", "Sion", "Aatrox", "Gwen", "Camille", "Fiora"],
    "jungle": ["Lee Sin", "Vi", "Viego", "Xin Zhao", "Sejuani", "Maokai", "Wukong", "Jarvan IV", "Skarner"],
    "mid": ["Azir", "Orianna", "Ahri", "Syndra", "Viktor", "LeBlanc", "Sylas", "Hwei", "Akali"],
    "bottom": ["Jinx", "Kai'Sa", "Aphelios", "Zeri", "Xayah", "Sivir", "Jhin", "Caitlyn", "Kalista", "Miss Fortune"],
    "support": ["Thresh", "Nautilus", "Lulu", "Milio", "Braum", "Rakan", "Leona", "Alistar", "Rell", "Karma"],
}


def infer_roles(series: list[dict]) -> None:
    champ_players: dict[str, Counter] = defaultdict(Counter)
    player_champs: dict[str, Counter] = defaultdict(Counter)
    for s in series:
        for g in s["games"]:
            for t in g["teams"]:
                for p in t["players"]:
                    if p.get("champion"):
                        champ_players[p["champion"]][p["player_id"]] += 1
                        player_champs[p["player_id"]][p["champion"]] += 1

    champ_role: dict[str, str] = {}
    for role, champs in ANCHORS.items():
        for c in champs:
            if c in champ_players:
                champ_role[c] = role

    # spread labels: player role from labeled champions, champion role from players
    for _ in range(12):
        player_scores: dict[str, Counter] = defaultdict(Counter)
        for p, cc in player_champs.items():
            for c, v in cc.items():
                if c in champ_role:
                    player_scores[p][champ_role[c]] += v
        player_role = {p: sc.most_common(1)[0][0] for p, sc in player_scores.items() if sc}
        new_champ_role = dict(champ_role)
        for c, pc in champ_players.items():
            if any(c in ANCHORS[r] for r in ROLES):
                continue
            rc = Counter()
            for p, v in pc.items():
                if p in player_role:
                    rc[player_role[p]] += v
            if rc:
                new_champ_role[c] = rc.most_common(1)[0][0]
        champ_role = new_champ_role

    player_scores = defaultdict(Counter)
    for p, cc in player_champs.items():
        for c, v in cc.items():
            player_scores[p][champ_role.get(c, "mid")] += v
    player_role = {p: sc.most_common(1)[0][0] for p, sc in player_scores.items()}
    player_conf = {p: sc.most_common(1)[0][1] / max(1, sum(sc.values())) for p, sc in player_scores.items()}

    perms = list(itertools.permutations(ROLES))
    for s in series:
        for g in s["games"]:
            for t in g["teams"]:
                players = t["players"]
                if len(players) != 5:
                    for p in players:
                        p["role"] = player_role.get(p["player_id"])
                    continue
                best, best_score = perms[0], float("-inf")
                for perm in perms:
                    score = 0.0
                    for p, r in zip(players, perm):
                        if player_role.get(p["player_id"]) == r:
                            score += 3.0 * player_conf.get(p["player_id"], 0.5)
                        if champ_role.get(p.get("champion")) == r:
                            score += 1.0
                    if score > best_score:
                        best, best_score = perm, score
                for p, r in zip(players, best):
                    p["role"] = r
