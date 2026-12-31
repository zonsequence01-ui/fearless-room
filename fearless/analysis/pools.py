"""Per-player champion pools and remaining pool depth under Fearless."""
from __future__ import annotations

from collections import Counter, defaultdict

from fearless.config import ROLES
from fearless.stats import rate
from fearless.store import Store


def player_pools(store: Store, team_id: str, patches: set[str] | None = None) -> list[dict]:
    """Current roster = players from the team's most recent game; pools from all games in filter."""
    games = [g for g in store.team_games.get(team_id, []) if not patches or g.get("patch") in patches]
    if not games:
        return []
    games_sorted = sorted(games, key=lambda g: (g.get("date", ""), g["series_id"], g.get("game_number") or 0))
    latest = games_sorted[-1]["by_id"][team_id]["players"]
    stats: dict[str, dict] = {}
    for g in games:
        won = g["by_id"][team_id].get("won")
        for p in g["by_id"][team_id]["players"]:
            s = stats.setdefault(p["player_id"], {"player": p["player"], "roles": Counter(), "champs": defaultdict(lambda: [0, 0])})
            if p.get("role"):
                s["roles"][p["role"]] += 1
            if p.get("champion"):
                s["champs"][p["champion"]][0] += 1
                s["champs"][p["champion"]][1] += 1 if won else 0
    out = []
    for i, p in enumerate(latest):
        s = stats.get(p["player_id"])
        if not s:
            continue
        role = p.get("role") or (s["roles"].most_common(1)[0][0] if s["roles"] else ROLES[min(i, 4)])
        total = sum(v[0] for v in s["champs"].values())
        champs = []
        for c, (n, w) in sorted(s["champs"].items(), key=lambda kv: -kv[1][0]):
            champs.append({"champion": c, "games": n, "wins": w, "share": n / total if total else 0,
                           "win": rate(w, n)})
        out.append({"player_id": p["player_id"], "player": s["player"], "role": role, "games": total, "champions": champs})
    order = {r: i for i, r in enumerate(ROLES)}
    out.sort(key=lambda x: order.get(x["role"], 9))
    return out


def comfort_pool(p: dict, max_size: int = 6, coverage: float = 0.7) -> list[dict]:
    """A player's comfort picks: most-played champions, taken in order until they
    cover `coverage` of the player's games, capped at `max_size`. Champions played
    once are never counted as comfort."""
    total = sum(c["games"] for c in p["champions"]) or 1
    out, acc = [], 0
    for c in p["champions"]:
        if c["games"] < 2 or len(out) >= max_size:
            break
        out.append(c)
        acc += c["games"]
        if acc / total >= coverage and len(out) >= 3:
            break
    return out


def pool_depth(pools: list[dict], locked: set[str], banned: set[str] | None = None, picked: set[str] | None = None) -> list[dict]:
    """For each player: comfort picks still available after locks, bans and picks."""
    banned = banned or set()
    picked = picked or set()
    rows = []
    for p in pools:
        comfort = comfort_pool(p)
        avail = [c for c in comfort if c["champion"] not in locked and c["champion"] not in banned and c["champion"] not in picked]
        lost = [c["champion"] for c in comfort if c["champion"] in locked]
        banned_now = [c["champion"] for c in comfort if c["champion"] in banned and c["champion"] not in locked]
        picked_now = [c["champion"] for c in comfort if c["champion"] in picked and c["champion"] not in locked and c["champion"] not in banned]
        level = "ok" if len(avail) >= 3 else "thin" if len(avail) == 2 else "critical"
        rows.append({
            "player_id": p["player_id"], "player": p["player"], "role": p["role"],
            "comfort_total": len(comfort), "available": [c["champion"] for c in avail],
            "available_count": len(avail), "lost_to_fearless": lost, "banned_now": banned_now, "picked_now": picked_now, "level": level,
        })
    return rows


def champion_flex(store: Store, champion: str) -> dict[str, float]:
    cnt = store.role_counts.get(champion)
    if not cnt:
        return {}
    total = sum(cnt.values())
    return {r: v / total for r, v in cnt.items()}
