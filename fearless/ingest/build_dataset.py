"""Build a compact per-game dataset from the local GRID LoL feeds.

Output goes to data/lol_dataset.json, which is git-ignored: it is derived from
licensed hackathon data and must never be committed or published.

For each game we keep: series/game ids, game number, patch, teams and sides, winner,
the 20 draft actions in order, the five players per team with their champion
(roster slot order = top, jungle, mid, bottom, support), and early-game macro
markers (first blood, first dragon, first void grub, first herald, first tower)
with game-clock seconds.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import sys
from collections import defaultdict

from fearless.config import DATA_DIR, DATASET_PATH, ROLES
from fearless.ingest.roles import infer_roles
from fearless.ingest.grid_lol import read_csv, split_sessions

DRAKE_SUFFIX = "Drake"


def _parse(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _current_game_id(ev: dict, fallback: str | None) -> str | None:
    actor = ev.get("actor") or {}
    if actor.get("type") == "game" and actor.get("id"):
        return str(actor["id"])
    tgt = ev.get("target") or {}
    if tgt.get("type") == "game" and tgt.get("id"):
        return str(tgt["id"])
    for key in ("seriesStateDelta", "seriesState"):
        games = (ev.get(key) or {}).get("games") or []
        if len(games) == 1 and games[0].get("id"):
            return str(games[0]["id"])
    return fallback


def parse_series(path: pathlib.Path) -> list[dict]:
    games: dict[str, dict] = {}
    order: list[str] = []
    rolled_back: set[str] = set()
    for session in split_sessions(path):
        current: str | None = None
        clock_start: dict[str, dt.datetime] = {}
        session_games: list[str] = []
        last_full: dict | None = None
        for env, ev in session:
            t = ev.get("type", "")
            at = _parse(env["occurredAt"])
            if ev.get("includesFullState") and ev.get("seriesState"):
                last_full = ev["seriesState"]
            if t == "series-started-game":
                gid = str((ev.get("target") or {}).get("id") or "")
                if not gid:
                    gs = (ev.get("seriesState") or {}).get("games") or []
                    gid = str(gs[-1]["id"]) if gs else ""
                current = gid or current
                if current and current not in games:
                    games[current] = {"game_id": current, "macro": {}, "started_at": env["occurredAt"]}
                    order.append(current)
                    session_games.append(current)
                continue
            if t == "series-!started-game":
                gid = str((ev.get("target") or {}).get("id") or current or "")
                rolled_back.add(gid)
                continue
            if t == "game-started-gameClock":
                gid = _current_game_id(ev, current)
                if gid:
                    clock_start.setdefault(gid, at)
                    current = gid
                continue
            gid = current
            if gid is None or gid not in games:
                continue
            g = games[gid]
            if t == "player-killed-player" and "first_blood" not in g["macro"]:
                team = ((ev.get("actor") or {}).get("state") or {}).get("teamId")
                g["macro"]["first_blood"] = {"team_id": team, "t": _secs(clock_start.get(gid), at)}
            elif t.startswith("player-completed-slay"):
                obj = t.split("slay", 1)[1]
                key = None
                if obj.endswith(DRAKE_SUFFIX) and obj != "ElderDragon":
                    key = "first_dragon"
                elif obj == "VoidGrub":
                    key = "first_grub"
                elif obj == "RiftHerald":
                    key = "first_herald"
                if key and key not in g["macro"]:
                    team = ((ev.get("actor") or {}).get("state") or {}).get("teamId")
                    g["macro"][key] = {"team_id": team, "t": _secs(clock_start.get(gid), at), "kind": obj}
            elif t in ("team-destroyed-tower", "player-destroyed-tower", "team-completed-destroyTower") and "first_tower" not in g["macro"]:
                actor = ev.get("actor") or {}
                team = actor.get("id") if actor.get("type") == "team" else (actor.get("state") or {}).get("teamId")
                g["macro"]["first_tower"] = {"team_id": team, "t": _secs(clock_start.get(gid), at)}
        if last_full:
            _fill_from_final(games, last_full)
    return [games[g] for g in order if g not in rolled_back]


def _secs(start: dt.datetime | None, at: dt.datetime) -> float | None:
    if start is None:
        return None
    return round((at - start).total_seconds(), 1)


def _fill_from_final(games: dict[str, dict], state: dict) -> None:
    for g in state.get("games") or []:
        gid = str(g.get("id"))
        if gid not in games:
            continue
        rec = games[gid]
        rec["game_number"] = g.get("sequenceNumber")
        tv = g.get("titleVersion")
        rec["patch"] = str(tv.get("name") or "") if isinstance(tv, dict) else str(tv or "")
        rec["duration"] = g.get("duration") or (g.get("clock") or {}).get("currentSeconds")
        teams = []
        for tm in g.get("teams") or []:
            players = []
            for i, pl in enumerate(tm.get("players") or []):
                players.append({
                    "player_id": str(pl.get("id")),
                    "player": pl.get("name"),
                    "champion": (pl.get("character") or {}).get("name"),
                    "role": ROLES[i] if i < len(ROLES) else None,
                })
            teams.append({
                "team_id": str(tm.get("id")),
                "name": tm.get("name"),
                "side": tm.get("side"),
                "won": bool(tm.get("won")),
                "players": players,
            })
        rec["teams"] = teams
        draft = []
        for d in sorted(g.get("draftActions") or [], key=lambda da: da.get("sequenceNumber") or 0):
            draft.append({
                "seq": d.get("sequenceNumber"),
                "kind": d.get("type"),
                "team_id": str((d.get("drafter") or {}).get("id")),
                "champion": (d.get("draftable") or {}).get("name"),
            })
        rec["draft"] = draft


def build(data_dir: pathlib.Path = DATA_DIR, out: pathlib.Path = DATASET_PATH) -> dict:
    index = {r["series_id"]: r for r in read_csv(data_dir / "lol" / "series.csv")}
    meta_games = defaultdict(list)
    for r in read_csv(data_dir / "meta" / "games.csv", "lol"):
        meta_games[r["series_id"]].append(r)
    series_out = []
    files = sorted((data_dir / "lol").glob("events_*_grid.jsonl.zst"))
    for i, f in enumerate(files):
        sid = f.name.split("_")[1]
        try:
            games = parse_series(f)
        except Exception as exc:  # keep going, record the failure
            print(f"skip {sid}: {exc}", file=sys.stderr)
            continue
        valid_ids = {m["game_id"] for m in meta_games.get(sid, []) if m.get("session_valid") == "True"}
        patch_by_id = {m["game_id"]: m.get("patch") for m in meta_games.get(sid, [])}
        kept = []
        for g in games:
            if valid_ids and g["game_id"] not in valid_ids:
                continue
            if len(g.get("teams") or []) != 2 or not g.get("draft"):
                continue
            if not g.get("patch"):
                g["patch"] = patch_by_id.get(g["game_id"], "")
            kept.append(g)
        if not kept:
            continue
        idx = index.get(sid, {})
        series_out.append({
            "series_id": sid,
            "event": idx.get("event", ""),
            "stage": idx.get("stage", ""),
            "date": (idx.get("scheduled_start") or "")[:10],
            "games": kept,
        })
        if (i + 1) % 100 == 0:
            print(f"{i + 1}/{len(files)} series", file=sys.stderr)
    dataset = {"source": "GRID / Cloud9 Sky's The Limit 2026 starter data (licensed, local only)", "series": series_out}
    infer_roles(series_out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(dataset), encoding="utf-8")
    return dataset


if __name__ == "__main__":
    ds = build()
    n = sum(len(s["games"]) for s in ds["series"])
    print(f"series={len(ds['series'])} games={n} -> {DATASET_PATH}")
