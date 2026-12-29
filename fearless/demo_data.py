"""Synthetic demo league.

Used when the licensed GRID data is not available (for example on a public
hosted demo). Team and player names are invented; champion names are the only
shared vocabulary. Nothing here is derived from GRID data.
"""
from __future__ import annotations

import random

from fearless.config import ROLES

POOLS = {
    "top": ["Rumble", "Ambessa", "Jayce", "K'Sante", "Sion", "Gwen", "Gnar", "Renekton", "Ornn", "Aatrox", "Jax", "Gragas"],
    "jungle": ["Xin Zhao", "Vi", "Sejuani", "Wukong", "Pantheon", "Skarner", "Maokai", "Naafiri", "Viego", "Lee Sin", "Nocturne", "Nidalee"],
    "mid": ["Azir", "Taliyah", "Ahri", "Viktor", "Yone", "Ryze", "Aurora", "Sylas", "Orianna", "LeBlanc", "Akali", "Galio"],
    "bottom": ["Ezreal", "Varus", "Kai'Sa", "Miss Fortune", "Jhin", "Ashe", "Xayah", "Corki", "Lucian", "Zeri", "Jinx", "Aphelios"],
    "support": ["Rell", "Rakan", "Alistar", "Nautilus", "Leona", "Braum", "Neeko", "Poppy", "Thresh", "Lulu", "Milio", "Karma"],
}

TEAMS = [
    ("Northwind", ["Gale", "Drift", "Cirrus", "Squall", "Frost"]),
    ("Iron Harbour", ["Anchor", "Keel", "Rig", "Buoy", "Lantern"]),
    ("Amber Wolves", ["Fang", "Howl", "Russet", "Prowl", "Den"]),
    ("Silver Kites", ["Soar", "Tail", "String", "Glide", "Gust"]),
    ("Crimson Lanterns", ["Wick", "Glow", "Ember", "Shade", "Flare"]),
    ("Cobalt Tide", ["Surf", "Swell", "Foam", "Crest", "Reef"]),
    ("Verdant Owls", ["Hoot", "Talon", "Fern", "Moss", "Dusk"]),
    ("Golden Lynx", ["Paw", "Tuft", "Sable", "Claw", "Whisker"]),
]


def generate_demo_dataset(seed: int = 7, n_series: int = 120) -> dict:
    rng = random.Random(seed)
    comfort = {}
    for ti in range(len(TEAMS)):
        for ri, role in enumerate(ROLES):
            pool = POOLS[role][:]
            rng.shuffle(pool)
            comfort[(ti, role)] = pool[: 5 + rng.randint(0, 2)]

    series = []
    for si in range(n_series):
        a, b = rng.sample(range(len(TEAMS)), 2)
        best_of = rng.choice([3, 3, 5])
        need = best_of // 2 + 1
        wins = {a: 0, b: 0}
        used: set[str] = set()
        games = []
        gn = 0
        while max(wins.values()) < need:
            gn += 1
            blue, red = (a, b) if gn % 2 == 1 else (b, a)
            draft, picks = _draft(rng, blue, red, used, comfort)
            used |= set(picks.values())
            winner = blue if rng.random() < 0.53 else red
            wins[winner] += 1
            teams = []
            for side, ti in (("blue", blue), ("red", red)):
                teams.append({
                    "team_id": f"demo-{ti}",
                    "name": TEAMS[ti][0],
                    "side": side,
                    "won": winner == ti,
                    "players": [
                        {"player_id": f"demo-{ti}-{ri}", "player": TEAMS[ti][1][ri], "champion": picks[(ti, role)], "role": role}
                        for ri, role in enumerate(ROLES)
                    ],
                })
            macro = {}
            for key, lo, hi in (("first_blood", 120, 300), ("first_grub", 360, 420), ("first_dragon", 300, 600),
                                ("first_herald", 840, 960), ("first_tower", 720, 1100)):
                macro[key] = {"team_id": f"demo-{blue if rng.random() < 0.5 else red}", "t": float(rng.randint(lo, hi))}
            games.append({
                "game_id": f"demo-{si}-{gn}",
                "game_number": gn,
                "patch": rng.choice(["16.1", "16.2", "16.3"]),
                "teams": teams,
                "draft": draft,
                "macro": macro,
            })
        series.append({"series_id": f"demo-{si}", "event": "Demo League - Split 1", "stage": "Regular Season",
                       "date": f"2026-{1 + si % 9:02d}-{1 + si % 27:02d}",
                       "rules": {"fearless": "hard", "best_of": best_of}, "games": games})
    return {"source": "synthetic demo data", "series": series}


def _draft(rng, blue, red, used, comfort):
    seq = [("blue", "ban"), ("red", "ban"), ("blue", "ban"), ("red", "ban"), ("blue", "ban"), ("red", "ban"),
           ("blue", "pick"), ("red", "pick"), ("red", "pick"), ("blue", "pick"), ("blue", "pick"), ("red", "pick"),
           ("red", "ban"), ("blue", "ban"), ("red", "ban"), ("blue", "ban"),
           ("red", "pick"), ("blue", "pick"), ("blue", "pick"), ("red", "pick")]
    taken = set(used)
    team_roles = {blue: list(ROLES), red: list(ROLES)}
    picks: dict = {}
    draft = []
    all_champs = [c for r in ROLES for c in POOLS[r]]
    for i, (side, kind) in enumerate(seq, start=1):
        ti = blue if side == "blue" else red
        other = red if side == "blue" else blue
        if kind == "pick":
            role = rng.choice(team_roles[ti])
            team_roles[ti].remove(role)
            options = ([c for c in comfort[(ti, role)] if c not in taken] or [c for c in POOLS[role] if c not in taken]
                       or [c for c in all_champs if c not in taken])
            champ = rng.choice(options)
            picks[(ti, role)] = champ
        else:
            threats = [c for role in team_roles[other] for c in comfort[(other, role)] if c not in taken]
            pool = threats if threats and rng.random() < 0.7 else [c for c in all_champs if c not in taken]
            pool = pool or [c for c in all_champs if c not in taken]
            champ = rng.choice(pool)
        taken.add(champ)
        draft.append({"seq": i, "kind": kind, "team_id": f"demo-{ti}", "champion": champ})
    return draft, picks
