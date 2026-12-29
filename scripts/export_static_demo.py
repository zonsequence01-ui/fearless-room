"""Build zero-backend static Web Demo bundle into docs/ for GitHub Pages.

Uses ONLY the synthetic demo league (never GRID data). Keeps docs/ synced with
fearless/web/ so judges can test the full Fearless Room workflow in any browser
with zero installation.
"""
from __future__ import annotations

import json
import pathlib
import shutil
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))

from fearless import __version__
from fearless.analysis.comp import CHAMPION_PROFILES
from fearless.analysis.macro import macro_profile
from fearless.analysis.recommend import Analyzer
from fearless.analysis.shift import late_series_shift
from fearless.analysis.tendencies import priority_table, tendencies
from fearless.analysis.winprob import WinModel
from fearless.demo_data import generate_demo_dataset
from fearless.store import Store

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "fearless" / "web"
DOCS = ROOT / "docs"


def serialize_series(store: Store, team_ids: list[str]) -> tuple[dict, dict]:
    team_series = {}
    series_by_id = {}
    for tid in team_ids:
        series = sorted(store.team_series.get(tid, []), key=lambda s: s.get("date") or "", reverse=True)
        team_series[tid] = [s["series_id"] for s in series]
        for s in series:
            sid = s["series_id"]
            if sid in series_by_id:
                continue
            games = []
            # Keep source order so the browser can reproduce the original opponent name.
            for g in s["games"]:
                games.append({
                    "game_number": g.get("game_number"),
                    "teams": [{"team_id": t["team_id"], "name": t["name"].strip(), "side": t["side"], "won": t["won"]} for t in g["teams"]],
                    "draft": g.get("draft", []),
                })
            series_by_id[sid] = {"series_id": sid, "event": s.get("event"), "date": s.get("date"), "rules": s.get("rules"), "games": games}
    return team_series, series_by_id


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    raw = generate_demo_dataset(seed=7, n_series=120)
    store = Store(raw, source="synthetic demo (live web)")
    an = Analyzer(store)
    model = WinModel(store)

    team_ids = [t["team_id"] for t in store.team_list()]
    pools_by_team = {tid: an.pools(tid) for tid in team_ids}
    tend_by_team = {tid: tendencies(store, tid, pick_limit=None) for tid in team_ids}
    outlook_picks_by_team = {}
    for tid, team_tendencies in tend_by_team.items():
        outlook_picks_by_team[tid] = {}
        for key in ("all", "1", "2", "3+"):
            picks = team_tendencies[key]["picks"]
            outlook_picks_by_team[tid][key] = [{"champion": p["champion"], "count": p["count"]} for p in picks]
            team_tendencies[key]["picks"] = picks[:12]
    macro_by_team = {tid: macro_profile(store, tid) for tid in team_ids}

    team_series, series_by_id = serialize_series(store, team_ids)
    shifts = {}
    for tid in team_ids:
        comparisons = {game: late_series_shift(store, tid, game) for game in ("3+", "3", "4", "5")}
        pivots = {key: comparisons["3+"].pop(key) for key in ("pivot_sample", "role_pivots")}
        for game in ("3", "4", "5"):
            for key in pivots:
                comparisons[game].pop(key)
        shifts[tid] = {"comparisons": comparisons, **pivots}

    bundle = {
        "status": {
            "version": __version__,
            "grid_data_available": False,
            "mode": "synthetic demo (live web)",
            **store.summary(),
        },
        "teams": store.team_list(),
        "champions": store.champion_list(),
        "profiles": CHAMPION_PROFILES,
        "priority": priority_table(store),
        "pools": pools_by_team,
        "tendencies": tend_by_team,
        "outlook_picks": outlook_picks_by_team,
        "macro": macro_by_team,
        "shifts": shifts,
        "historical_rules": {tid: [s.get("rules") for s in store.team_series.get(tid, [])] for tid in team_ids},
        "team_series": team_series,
        "series_by_id": series_by_id,
        "model": {
            "metrics": model.metrics,
            "champs": model.champs,
            "coef": [round(float(x), 5) for x in model.coef],
            "intercept": round(float(model.intercept), 5),
            "platt_a": round(float(model.platt_a), 5),
            "platt_b": round(float(model.platt_b), 5),
            "boot": [
                {"coef": [round(float(x), 5) for x in c], "intercept": round(float(i), 5)}
                for c, i in model.boot[:16]
            ],
            "ratings": {k: round(float(v), 2) for k, v in getattr(store, "_final_rating", {}).items()},
        },
    }

    (DOCS / "demo-bundle.json").write_text(json.dumps(bundle, separators=(",", ":")), encoding="utf-8")

    # Copy static assets with relative paths for GitHub Pages subpath compatibility
    shutil.copyfile(WEB / "style.css", DOCS / "style.css")
    shutil.copyfile(WEB / "app.js", DOCS / "app.js")
    shutil.copyfile(WEB / "favicon.svg", DOCS / "favicon.svg")

    html = (WEB / "index.html").read_text(encoding="utf-8")
    html = (
        html.replace('href="/static/favicon.svg"', 'href="./favicon.svg"')
            .replace('href="/static/style.css"', 'href="./style.css"')
            .replace('<script src="/static/app.js"></script>',
                     '<script src="./engine.js"></script>\n  <script src="./app.js"></script>')
    )
    (DOCS / "index.html").write_text(html, encoding="utf-8")
    size_kb = (DOCS / "demo-bundle.json").stat().st_size / 1024
    print(f"Exported static Web Demo to {DOCS} (demo-bundle.json: {size_kb:.1f} KB)")


if __name__ == "__main__":
    main()
