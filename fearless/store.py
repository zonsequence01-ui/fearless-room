"""In-memory index over the per-game dataset.

Loads the licensed GRID-derived dataset from data/ (git-ignored) when present,
otherwise falls back to the synthetic demo league so the app always runs.
"""
from __future__ import annotations

import json
import threading
from collections import Counter, defaultdict

from fearless.config import DATASET_PATH, ROLES

C9_NAME = "Cloud9 Kia"


class Store:
    def __init__(self, dataset: dict, source: str):
        self.source = source
        self.series = dataset["series"]
        self.games: list[dict] = []
        self.teams: dict[str, dict] = {}
        self.champions: set[str] = set()
        self.team_games: dict[str, list[dict]] = defaultdict(list)
        self.team_series: dict[str, list[dict]] = defaultdict(list)
        self.series_by_id: dict[str, dict] = {}
        self.player_names: dict[str, str] = {}
        self.role_counts: dict[str, Counter] = defaultdict(Counter)
        self.champion_games: Counter = Counter()

        for s in self.series:
            self.series_by_id[s["series_id"]] = s
            ids_in_series = set()
            for g in s["games"]:
                g = dict(g)
                g["series_id"] = s["series_id"]
                g["event"] = s.get("event", "")
                g["date"] = s.get("date", "")
                g["series_len"] = len(s["games"])
                by_id = {t["team_id"]: t for t in g["teams"]}
                g["by_id"] = by_id
                played = set()
                for t in g["teams"]:
                    ids_in_series.add(t["team_id"])
                    info = self.teams.setdefault(t["team_id"], {"team_id": t["team_id"], "names": Counter(), "games": 0, "wins": 0, "events": set()})
                    info["names"][t["name"]] += 1
                    info["games"] += 1
                    info["wins"] += 1 if t.get("won") else 0
                    info["events"].add(s.get("event", ""))
                    self.team_games[t["team_id"]].append(g)
                    for p in t["players"]:
                        if p.get("champion"):
                            self.champions.add(p["champion"])
                            played.add(p["champion"])
                            self.player_names[p["player_id"]] = p["player"]
                            if p.get("role"):
                                self.role_counts[p["champion"]][p["role"]] += 1
                for d in g.get("draft", []):
                    if d.get("champion"):
                        self.champions.add(d["champion"])
                        if d.get("kind") == "pick":
                            played.add(d["champion"])
                self.champion_games.update(played)
                self.games.append(g)
            for tid in ids_in_series:
                self.team_series[tid].append(s)

        for tid, info in self.teams.items():
            info["name"] = info["names"].most_common(1)[0][0]
        self.champ_role = {
            c: (cnt.most_common(1)[0][0] if cnt else None) for c, cnt in self.role_counts.items()
        }
        self.patches = sorted({g.get("patch", "") for g in self.games}, key=_patch_key)

    # ---- lookups -----------------------------------------------------
    def team_name(self, team_id: str) -> str:
        t = self.teams.get(team_id)
        return t["name"] if t else team_id

    def find_team(self, name: str) -> str | None:
        for tid, t in self.teams.items():
            if name in t["names"]:
                return tid
        return None

    def team_list(self) -> list[dict]:
        out = []
        for tid, t in self.teams.items():
            out.append({
                "team_id": tid,
                "name": t["name"],
                "games": t["games"],
                "wins": t["wins"],
                "series": len(self.team_series[tid]),
                "events": sorted(e for e in t["events"] if e),
            })
        out.sort(key=lambda x: (-x["games"], x["name"]))
        return out

    def champion_roles(self, champion: str) -> list[str]:
        counts = self.role_counts.get(champion)
        if not counts:
            return []
        primary = self.champ_role.get(champion)
        total = self.champion_games[champion]
        return ([primary] if primary in ROLES else []) + [
            role for role in ROLES
            if role != primary and counts[role] >= 2 and counts[role] * 100 >= total * 15
        ]

    def champion_list(self) -> list[dict]:
        return [{"name": c, "role": self.champ_role.get(c), "roles": self.champion_roles(c)}
                for c in sorted(self.champions)]

    def summary(self) -> dict:
        return {
            "source": self.source,
            "series": len(self.series),
            "games": len(self.games),
            "teams": len(self.teams),
            "champions": len(self.champions),
            "patches": [p for p in self.patches if p],
        }


def _patch_key(p: str):
    try:
        a, b = p.split(".")[:2]
        return int(a), int(b)
    except (AttributeError, TypeError, ValueError):
        return 0, 0


_lock = threading.Lock()
_store: Store | None = None


def load_store(force: bool = False) -> Store:
    global _store
    with _lock:
        if _store is not None and not force:
            return _store
        if DATASET_PATH.exists():
            ds = json.loads(DATASET_PATH.read_text(encoding="utf-8"))
            _store = Store(ds, "grid")
        else:
            from fearless.demo_data import generate_demo_dataset
            _store = Store(generate_demo_dataset(), "demo")
        return _store
