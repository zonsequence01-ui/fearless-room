"""HTTP API and static UI host."""
from __future__ import annotations

import html
import pathlib
import re
import uuid

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse
from pydantic import BaseModel

from fearless import __version__
from fearless.analysis.brief import build_brief_data, render_brief_markdown
from fearless.analysis.comp import comp_matchup, fearless_pool_heatmap
from fearless.analysis.insights import how_to_win_cards, planner
from fearless.analysis.macro import macro_profile
from fearless.analysis.outlook import opponent_outlook
from fearless.analysis.pools import pool_depth
from fearless.analysis.recommend import get_analyzer
from fearless.analysis.shift import late_series_shift
from fearless.analysis.tendencies import tendencies
from fearless.analysis.winprob import get_model
from fearless.fearless_rules import DRAFT_ORDER
from fearless.series_state import SERIES, SeriesState
from fearless.store import load_store

WEB = pathlib.Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="Fearless Room", version=__version__)


class NewSeries(BaseModel):
    team_a: str
    team_b: str
    best_of: int = 5
    mode: str = "hard"
    a_side_game1: str = "blue"


class Action(BaseModel):
    champion: str
    game_number: int | None = None


class GameSel(BaseModel):
    game_number: int


class SideSel(BaseModel):
    game_number: int
    a_side: str


class Note(BaseModel):
    key: str
    text: str


class WhatIf(BaseModel):
    game_number: int = 1
    champions: list[str] = []
    team_id: str | None = None


def _series(sid: str) -> SeriesState:
    ss = SERIES.get(sid)
    if ss is None:
        raise HTTPException(404, "Series not found")
    return ss


def _team_block(store, an, ss: SeriesState, tid: str, gn: int) -> dict:
    locked = set(ss.fearless_locked(gn, tid if ss.mode == "soft" else None))
    banned = set(ss.bans(gn))
    picked = set(ss.picks(gn, ss.team_a) + ss.picks(gn, ss.team_b))
    pools = an.pools(tid)
    return {
        "team_id": tid,
        "name": store.team_name(tid).strip(),
        "side": ss.side_of(tid, gn),
        "pools": pools,
        "depth": pool_depth(pools, locked, banned, picked),
        "fearless_locked": sorted(locked),
        "picks": ss.picks(gn, tid),
    }


def snapshot(sid: str, gn: int | None = None) -> dict:
    store = load_store()
    an = get_analyzer(store)
    ss = _series(sid)
    gn = gn or ss.current
    model = get_model(store)
    blue_team = ss.team_on_side("blue", gn)
    red_team = ss.team_on_side("red", gn)
    win = model.predict(ss.picks(gn, blue_team), ss.picks(gn, red_team), blue_team, red_team)
    # win curve after each pick so far
    curve = []
    bp, rp = [], []
    curve.append({"seq": 0, "blue_win": model.predict([], [], blue_team, red_team)["blue_win"]})
    for a in ss.games[gn - 1]:
        if a["kind"] == "pick":
            (bp if a["team_id"] == blue_team else rp).append(a["champion"])
        curve.append({"seq": a["seq"], "blue_win": model.predict(bp, rp, blue_team, red_team)["blue_win"]})
    a_is_blue = ss.side_of(ss.team_a, gn) == "blue"
    block_a = _team_block(store, an, ss, ss.team_a, gn)
    block_b = _team_block(store, an, ss, ss.team_b, gn)
    comp = comp_matchup(ss.picks(gn, blue_team), ss.picks(gn, red_team))
    heatmap = fearless_pool_heatmap(
        store, ss.team_a, ss.team_b,
        block_a["pools"], block_b["pools"],
        set(block_a["fearless_locked"]), set(block_b["fearless_locked"]),
        set(ss.bans(gn)), set(block_a["picks"] + block_b["picks"]),
    )
    step = ss.next_step(gn)
    return {
        "series": ss.to_dict(),
        "game_number": gn,
        "source": store.source,
        "team_a": block_a,
        "team_b": block_b,
        "comp": comp,
        "heatmap": heatmap,
        "next_step": step,
        "draft_order": [{"index": i + 1, "side": s.value, "kind": k} for i, (s, k) in enumerate(DRAFT_ORDER)],
        "fearless_locked": ss.fearless_locked(gn),
        "unavailable": ss.unavailable(gn, step["team_id"] if step else None),
        "opponent_outlook": opponent_outlook(store, ss, gn),
        "suggestions": an.suggest(ss, gn),
        "cards": how_to_win_cards(store, an, ss, gn),
        "win": {**win, "blue_team": blue_team, "red_team": red_team,
                "team_a_win": win["blue_win"] if a_is_blue else 1 - win["blue_win"],
                "team_a_is_blue": a_is_blue},
        "win_curve": curve,
        "games_summary": [
            {"game_number": i + 1, "actions": len(g), "complete": len(g) >= 20,
             "a_picks": [a["champion"] for a in g if a["kind"] == "pick" and a["team_id"] == ss.team_a],
             "b_picks": [a["champion"] for a in g if a["kind"] == "pick" and a["team_id"] == ss.team_b]}
            for i, g in enumerate(ss.games)
        ],
    }


@app.get("/api/status")
def status() -> dict:
    store = load_store()
    return {"version": __version__, "grid_data_available": store.source == "grid", "mode": store.source,
            **store.summary()}


@app.get("/api/teams")
def teams() -> list[dict]:
    return load_store().team_list()


@app.get("/api/champions")
def champions() -> list[dict]:
    return load_store().champion_list()


@app.get("/api/model")
def model_metrics() -> dict:
    return get_model(load_store()).metrics


@app.get("/api/team/{team_id}/tendencies")
def team_tendencies(team_id: str, opponent: str | None = None) -> dict:
    store = load_store()
    if team_id not in store.teams:
        raise HTTPException(404, "Unknown team")
    return tendencies(store, team_id, None, opponent)


@app.get("/api/team/{team_id}/macro")
def team_macro(team_id: str) -> dict:
    store = load_store()
    if team_id not in store.teams:
        raise HTTPException(404, "Unknown team")
    return macro_profile(store, team_id)


@app.get("/api/team/{team_id}/shift")
def team_shift(team_id: str, game: str = "3+") -> dict:
    store = load_store()
    if team_id not in store.teams:
        raise HTTPException(404, "Unknown team")
    if game not in ("3", "4", "5", "3+"):
        raise HTTPException(422, "game must be 3, 4, 5, or 3+")
    return late_series_shift(store, team_id, game)


@app.get("/api/team/{team_id}/series")
def team_series(team_id: str) -> list[dict]:
    """Past series for replay, with each game's recorded draft."""
    store = load_store()
    out = []
    for s in store.team_series.get(team_id, []):
        games = []
        for g in sorted(s["games"], key=lambda gm: gm.get("game_number") or 0):
            games.append({
                "game_number": g.get("game_number"),
                "teams": [{"team_id": t["team_id"], "name": t["name"].strip(), "side": t["side"], "won": t["won"]} for t in g["teams"]],
                "draft": g.get("draft", []),
            })
        opp = next((t["name"].strip() for g in s["games"] for t in g["teams"] if t["team_id"] != team_id), "")
        out.append({"series_id": s["series_id"], "event": s.get("event"), "date": s.get("date"), "opponent": opp,
                    "games": games})
    out.sort(key=lambda x: x["date"] or "", reverse=True)
    return out


@app.post("/api/series")
def new_series(body: NewSeries) -> dict:
    store = load_store()
    if body.team_a not in store.teams or body.team_b not in store.teams:
        raise HTTPException(400, "Unknown team")
    if body.team_a == body.team_b:
        raise HTTPException(400, "Pick two different teams")
    if body.best_of not in (3, 5):
        raise HTTPException(400, "best_of must be 3 or 5")
    ss = SeriesState(body.team_a, body.team_b, body.best_of, body.mode if body.mode in ("hard", "soft", "off") else "hard",
                     body.a_side_game1 if body.a_side_game1 in ("blue", "red") else "blue")
    SERIES[ss.id] = ss
    return snapshot(ss.id)


@app.get("/api/series/{sid}")
def get_series(sid: str, game: int | None = None) -> dict:
    return snapshot(sid, game)


@app.post("/api/series/{sid}/action")
def act(sid: str, body: Action) -> dict:
    ss = _series(sid)
    try:
        ss.apply(body.champion.strip(), body.game_number)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return snapshot(sid, body.game_number)


@app.post("/api/series/{sid}/undo")
def undo(sid: str, body: GameSel | None = None) -> dict:
    ss = _series(sid)
    gn = body.game_number if body else None
    ss.undo(gn)
    return snapshot(sid, gn)


@app.post("/api/series/{sid}/reset")
def reset(sid: str, body: GameSel) -> dict:
    ss = _series(sid)
    ss.reset_game(body.game_number)
    return snapshot(sid, body.game_number)


@app.post("/api/series/{sid}/game")
def select_game(sid: str, body: GameSel) -> dict:
    ss = _series(sid)
    if not 1 <= body.game_number <= ss.best_of:
        raise HTTPException(400, "Bad game number")
    ss.current = body.game_number
    return snapshot(sid, body.game_number)


class LoadGame(BaseModel):
    series_id: str
    through_game: int  # load recorded drafts of games before this one, and this one optionally
    include_current: bool = False


@app.post("/api/series/{sid}/replay")
def replay(sid: str, body: LoadGame) -> dict:
    """Prefill Fearless locks from a real past series."""
    store = load_store()
    ss = _series(sid)
    src = store.series_by_id.get(body.series_id)
    if src is None:
        raise HTTPException(404, "Unknown source series")
    if not 1 <= body.through_game <= ss.best_of:
        raise HTTPException(400, "Bad game number")
    games = sorted(src["games"], key=lambda gm: gm.get("game_number") or 0)
    if not games or any(not any(t["team_id"] == ss.team_a for t in g["teams"]) for g in games):
        raise HTTPException(400, "Team A did not play every game in the source series")
    limit = body.through_game if body.include_current else body.through_game - 1
    ss.games = [[] for _ in range(ss.best_of)]
    ss.side_overrides.clear()
    ss.redo.clear()
    for i, g in enumerate(games[:ss.best_of]):
        gn = i + 1
        a_side = next((t["side"] for t in g["teams"] if t["team_id"] == ss.team_a), None)
        if a_side in ("blue", "red"):
            ss.side_overrides[gn] = a_side
        if gn > limit:
            continue
        for d in g.get("draft", []):
            if d.get("champion"):
                side = next((t["side"] for t in g["teams"] if t["team_id"] == d["team_id"]), "blue")
                ss.games[gn - 1].append({"seq": d["seq"], "kind": d["kind"], "side": side,
                                         "team_id": ss.team_a if d["team_id"] == ss.team_a else ss.team_b,
                                         "champion": d["champion"]})
    ss.current = min(body.through_game, ss.best_of)
    return snapshot(ss.id, ss.current)


@app.post("/api/series/{sid}/side")
def set_side(sid: str, body: SideSel) -> dict:
    ss = _series(sid)
    if body.a_side not in ("blue", "red") or not 1 <= body.game_number <= ss.best_of:
        raise HTTPException(400, "Bad side or game")
    if ss.games[body.game_number - 1]:
        raise HTTPException(400, "Reset this game before changing sides")
    ss.side_overrides[body.game_number] = body.a_side
    return snapshot(sid, body.game_number)


@app.post("/api/series/{sid}/notes")
def notes(sid: str, body: Note) -> dict:
    ss = _series(sid)
    ss.notes[body.key[:40]] = body.text[:4000]
    return {"ok": True, "notes": ss.notes}


@app.post("/api/series/{sid}/whatif")
def whatif(sid: str, body: WhatIf) -> dict:
    store = load_store()
    ss = _series(sid)
    team_id = ss.team_a if body.team_id is None else body.team_id
    if team_id not in (ss.team_a, ss.team_b):
        raise HTTPException(400, "Team does not belong to this series")
    return planner(store, get_analyzer(store), ss, body.game_number, body.champions, team_id)


@app.get("/api/series/{sid}/export")
def export_brief(sid: str, format: str = "markdown"):
    store = load_store()
    snap = snapshot(sid)
    brief = build_brief_data(store, snap)
    if format == "json":
        return brief
    md = render_brief_markdown(brief)
    return PlainTextResponse(
        md,
        media_type="text/markdown; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="fearless-brief-{sid}.md"'},
    )


def _brief_html(brief: dict) -> str:
    notes = brief.get("notes")
    replacements = {}
    if isinstance(notes, dict):
        protected_notes = {}
        prefix = uuid.uuid4().hex
        for key, value in notes.items():
            key_token = f"NOTE{prefix}KEY{len(replacements)}END"
            replacements[key_token] = html.escape(str(key))
            if str(value).strip():
                value_token = f"NOTE{prefix}VALUE{len(replacements)}END"
                replacements[value_token] = html.escape(str(value).strip())
                protected_notes[key_token] = value_token
            else:
                protected_notes[key_token] = value
        brief = {**brief, "notes": protected_notes}

    def escaped(text: str) -> str:
        result = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", html.escape(text))
        for token, value in replacements.items():
            result = result.replace(token, value)
        return result

    parts = []
    in_list = False
    for line in render_brief_markdown(brief).splitlines():
        line = line.strip()
        heading = re.match(r"^(#{1,6})\s+(.+)$", line)
        bullet = line.startswith("- ")
        if in_list and not bullet:
            parts.append("</ul>")
            in_list = False
        if heading:
            level = max(2, len(heading.group(1)))
            parts.append(f"<h{level}>{escaped(heading.group(2))}</h{level}>")
        elif bullet:
            if not in_list:
                parts.append("<ul>")
                in_list = True
            parts.append(f"<li>{escaped(line[2:])}</li>")
        elif line:
            parts.append(f"<p>{escaped(line)}</p>")
    if in_list:
        parts.append("</ul>")
    return "".join(parts)


@app.get("/series/{sid}/prep-sheet", response_class=HTMLResponse)
def prep_sheet(sid: str) -> HTMLResponse:
    store = load_store()
    an = get_analyzer(store)
    ss = _series(sid)
    e = lambda x: html.escape(str(x))
    a_name, b_name = store.team_name(ss.team_a).strip(), store.team_name(ss.team_b).strip()
    parts = [f"<h1>Series prep: {e(a_name)} vs {e(b_name)}</h1>",
             f"<p>Best of {ss.best_of} · Fearless: {e(ss.mode)} · Data: {'GRID pro matches 2025–2026' if store.source == 'grid' else 'synthetic demo league'}</p>"]
    snap = snapshot(sid)
    brief = build_brief_data(store, snap)
    parts.append(_brief_html(brief))
    for gn in range(1, ss.best_of + 1):
        g = ss.games[gn - 1]
        if not g:
            continue
        rows = "".join(f"<tr><td>{x['seq']}</td><td>{e(x['kind'])}</td><td>{e(store.team_name(x['team_id']).strip())}</td><td>{e(x['champion'])}</td></tr>" for x in g)
        parts.append(f"<h2>Game {gn}</h2><table><tr><th>#</th><th>Action</th><th>Team</th><th>Champion</th></tr>{rows}</table>")
    for tid in (ss.team_a, ss.team_b):
        t = tendencies(store, tid)
        parts.append(f"<h2>{e(store.team_name(tid).strip())}: draft tendencies ({t['sample']['games']} games, {t['sample']['series']} series)</h2>")
        parts.append("<table><tr><th>Game</th><th>Record</th><th>Most picked</th></tr>" + "".join(
            f"<tr><td>{r['game_number']}</td><td>{r['record']['count']}–{r['record']['n'] - r['record']['count']}</td><td>{e(', '.join(p['champion'] + ' (' + str(p['count']) + ')' for p in r['top_picks']))}</td></tr>"
            for r in t["by_game_number"]) + "</table>")
        parts.append("<p>Phase 1 bans: " + e(", ".join(f"{b['champion']} {b['count']}/{b['n']}" for b in t["all"]["bans_phase_1"][:6])) + "</p>")
        pools = an.pools(tid)
        parts.append("<table><tr><th>Player</th><th>Role</th><th>Champion pool (games)</th></tr>" + "".join(
            f"<tr><td>{e(p['player'].strip())}</td><td>{e(p['role'])}</td><td>{e(', '.join(c['champion'] + ' (' + str(c['games']) + ')' for c in p['champions'][:8]))}</td></tr>"
            for p in pools) + "</table>")
    cards = how_to_win_cards(store, an, ss, ss.current)
    parts.append("<h2>Coaching notes from the data</h2><ul>" + "".join(
        f"<li><b>{e(c['title'])}.</b> {e(c['text'])} <i>{e(c['evidence'])}</i></li>" for c in cards) + "</ul>")
    if ss.notes:
        parts.append("<h2>Coach notes</h2>" + "".join(f"<h3>{e(k)}</h3><p>{e(v)}</p>" for k, v in ss.notes.items() if v.strip()))
    parts.append("<p class='foot'>Generated by Fearless Room. Rates show sample sizes; small samples are noisy. Role labels are inferred.</p>")
    css = "body{font:14px/1.5 system-ui,sans-serif;max-width:900px;margin:30px auto;padding:0 20px;color:#111}table{border-collapse:collapse;margin:8px 0 16px;width:100%}td,th{border:1px solid #ccc;padding:4px 8px;text-align:left}h1{margin-bottom:0}.foot{color:#666;font-size:12px}@media print{button{display:none}}"
    return HTMLResponse(f"<!doctype html><html><head><meta charset='utf-8'><title>Prep sheet</title><style>{css}</style></head><body><button onclick='print()'>Print / save PDF</button>{''.join(parts)}</body></html>")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(WEB / "index.html")


from fastapi.staticfiles import StaticFiles  # noqa: E402

app.mount("/static", StaticFiles(directory=WEB), name="static")
