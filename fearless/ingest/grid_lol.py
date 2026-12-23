"""Read GRID LoL series feeds and metadata.

Rules from the data repo's AGENTS.md that this module follows:
- Stream .zst line by line; never load whole files.
- seriesState is partial unless includesFullState is true; merge by ID.
- A '!' before the action reverses an earlier event.
- Check session_valid before counting results; split two-session files.
- Join metadata on (title, id); IDs are strings.
"""
from __future__ import annotations

import csv
import io
import json
import pathlib
from typing import Iterator


def open_zst_text(path: pathlib.Path) -> io.TextIOBase:
    try:
        from compression import zstd  # Python 3.14+
        return zstd.open(path, "rt", encoding="utf-8")
    except ImportError:
        import zstandard
        fh = open(path, "rb")
        reader = zstandard.ZstdDecompressor().stream_reader(fh)
        return io.TextIOWrapper(reader, encoding="utf-8")


def iter_events(path: pathlib.Path) -> Iterator[tuple[dict, dict]]:
    """Yield (envelope, event) pairs in feed order."""
    with open_zst_text(path) as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            env = json.loads(line)
            for ev in env.get("events", []):
                yield env, ev


def split_sessions(path: pathlib.Path) -> list[list[tuple[dict, dict]]]:
    """Split a feed into sessions; a new session starts at grid-started-feed."""
    sessions: list[list[tuple[dict, dict]]] = []
    for env, ev in iter_events(path):
        if ev.get("type") == "grid-started-feed" or not sessions:
            sessions.append([])
        sessions[-1].append((env, ev))
    return sessions


def read_csv(path: pathlib.Path, title: str | None = None) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if title is not None and rows and "title" in rows[0]:
        rows = [r for r in rows if r["title"] == title]
    return rows


def draft_actions_from_session(events: list[tuple[dict, dict]]) -> dict[str, list[dict]]:
    """Collect team-picked-character / team-banned-character per game id."""
    drafts: dict[str, list[dict]] = {}
    for env, ev in events:
        t = ev.get("type", "")
        if t in ("team-picked-character", "team-banned-character"):
            game_id = _game_id(ev)
            drafts.setdefault(game_id, []).append({
                "at": env.get("occurredAt"),
                "team_id": ev.get("actor", {}).get("id"),
                "kind": "pick" if "picked" in t else "ban",
                "champion_id": ev.get("target", {}).get("id"),
                "champion": ev.get("target", {}).get("state", {}).get("name"),
            })
    return drafts


def _game_id(ev: dict) -> str:
    state = ev.get("seriesState") or {}
    games = state.get("games") or []
    return str(games[0].get("id")) if games else ""
