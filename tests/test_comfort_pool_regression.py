import importlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from fearless.analysis.comp import fearless_pool_heatmap
from fearless.analysis.pools import comfort_pool, pool_depth
from fearless.analysis.recommend import Analyzer
from fearless.demo_data import generate_demo_dataset
from fearless.series_state import SERIES, SeriesState
from fearless.stats import rate
from fearless.store import Store


ROOT = Path(__file__).resolve().parent.parent
NAMES = ["Ahri", "Orianna", "Syndra", "Viktor", "Akali", "LeBlanc", "Azir", "Lux"]
GAMES = [10, 9, 8, 7, 6, 5, 4, 1]


def make_pool(team):
    champions = [
        {"champion": name, "games": games, "wins": games // 2, "share": games / sum(GAMES),
         "win": rate(games // 2, games)}
        for name, games in zip(NAMES, GAMES)
    ]
    return [{"player_id": team + "-top", "player": team + " top", "role": "top",
             "games": sum(GAMES), "champions": champions}]


@pytest.fixture(scope="module")
def demo_store():
    return Store(generate_demo_dataset(seed=7, n_series=30), "synthetic demo pool regression")


def test_comfort_depth_filters_before_applying_locks_and_bans():
    pool = make_pool("A")
    assert [c["champion"] for c in comfort_pool(pool[0])] == NAMES[:5]
    depth = pool_depth(pool, {"Ahri", "Orianna"}, {"Ahri", "Syndra", "LeBlanc"})[0]
    assert depth["comfort_total"] == 5
    assert depth["lost_to_fearless"] == ["Ahri", "Orianna"]
    assert depth["banned_now"] == ["Syndra"]
    assert depth["available"] == ["Viktor", "Akali"]
    assert depth["available_count"] == 2
    assert depth["level"] == "thin"


def test_picked_now_excludes_locks_bans_and_noncomfort():
    depth = pool_depth(make_pool("A"), {"Ahri"}, {"Orianna", "Ahri"},
                       {"Ahri", "Orianna", "Syndra", "Lux"})[0]
    assert depth["lost_to_fearless"] == ["Ahri"]
    assert depth["banned_now"] == ["Orianna"]
    assert depth["picked_now"] == ["Syndra"]
    assert depth["available"] == ["Viktor", "Akali"]


def test_heatmap_counts_only_comfort_champions(demo_store):
    a, b = [t["team_id"] for t in demo_store.team_list()[:2]]
    heatmap = fearless_pool_heatmap(
        demo_store, a, b, make_pool("A"), make_pool("B"),
        {"Ahri", "Orianna"}, {"Ahri"}, {"Ahri", "Syndra", "LeBlanc"},
    )
    top = next(row for row in heatmap["rows"] if row["role"] == "top")
    assert {key: top["team_a"][key] for key in (
        "total_comfort", "remaining_comfort", "locked_count", "banned_count",
        "remaining_champs", "power_remaining", "pinch_risk",
    )} == {
        "total_comfort": 5, "remaining_comfort": 2, "locked_count": 2, "banned_count": 1,
        "remaining_champs": ["Viktor", "Akali"], "power_remaining": ["Viktor", "Akali"],
        "pinch_risk": "thin",
    }
    assert top["team_b"]["remaining_champs"] == ["Orianna", "Viktor", "Akali"]
    assert top["team_b"]["pinch_risk"] == "safe"
    missing = next(row for row in heatmap["rows"] if row["role"] == "mid")
    assert missing["team_a"]["total_comfort"] == missing["team_b"]["total_comfort"] == 0
    assert missing["team_a"]["pinch_risk"] == missing["team_b"]["pinch_risk"] == "choked"


@pytest.fixture(params=["hard", "soft", "off"])
def game3(request, demo_store, monkeypatch):
    mode = request.param
    a, b = [t["team_id"] for t in demo_store.team_list()[:2]]
    pools = {a: make_pool("A"), b: make_pool("B")}
    analyzer = Analyzer(demo_store)
    analyzer._pools.update(pools)
    api = importlib.import_module("fearless.api.app")
    monkeypatch.setattr(api, "load_store", lambda: demo_store)
    monkeypatch.setattr(api, "get_analyzer", lambda store: analyzer)

    ss = SeriesState(a, b, mode=mode)
    fillers = [c["name"] for c in demo_store.champion_list() if c["name"] not in NAMES][:6]
    assert len(fillers) == 6
    for game, pick in ((1, "Ahri"), (2, "Orianna")):
        for champion in fillers:
            ss.apply(champion, game)
        ss.apply(pick, game)
    for champion in ["Syndra", *fillers[:5], "Viktor", "Akali"]:
        ss.apply(champion, 3)
    ss.current = 3
    monkeypatch.setitem(SERIES, ss.id, ss)
    return {"mode": mode, "a": a, "b": b, "pools": pools, "state": ss, "snapshot": api.snapshot(ss.id)}


@pytest.mark.parametrize("team", ["team_a", "team_b"])
def test_game3_depth_excludes_picks_from_both_teams(game3, team):
    mode = game3["mode"]
    expected_available = {
        "hard": {"team_a": [], "team_b": []},
        "soft": {"team_a": ["Orianna"], "team_b": ["Ahri"]},
        "off": {"team_a": ["Ahri", "Orianna"], "team_b": ["Ahri", "Orianna"]},
    }[mode][team]
    expected_locked = {
        "hard": ["Ahri", "Orianna"],
        "soft": ["Ahri"] if team == "team_a" else ["Orianna"],
        "off": [],
    }[mode]
    depth = game3["snapshot"][team]["depth"][0]
    assert depth["comfort_total"] == 5
    assert depth["lost_to_fearless"] == expected_locked
    assert depth["banned_now"] == ["Syndra"]
    assert depth["picked_now"] == ["Viktor", "Akali"]
    assert depth["available"] == expected_available
    assert depth["available_count"] == len(expected_available)
    assert depth["level"] == ("thin" if len(expected_available) == 2 else "critical")


@pytest.mark.parametrize("team", ["team_a", "team_b"])
def test_game3_heatmap_excludes_picks_from_both_teams(game3, team):
    mode = game3["mode"]
    expected_available = {
        "hard": {"team_a": [], "team_b": []},
        "soft": {"team_a": ["Orianna"], "team_b": ["Ahri"]},
        "off": {"team_a": ["Ahri", "Orianna"], "team_b": ["Ahri", "Orianna"]},
    }[mode][team]
    row = next(row for row in game3["snapshot"]["heatmap"]["rows"] if row["role"] == "top")[team]
    assert row["total_comfort"] == 5
    assert row["locked_count"] == {"hard": 2, "soft": 1, "off": 0}[mode]
    assert row["banned_count"] == 1
    assert row["remaining_comfort"] == len(expected_available)
    assert row["remaining_champs"] == expected_available
    assert row["power_remaining"] == expected_available
    assert row["pinch_risk"] == {0: "choked", 1: "critical", 2: "thin"}[len(expected_available)]


@pytest.fixture
def browser_game3(game3):
    if not shutil.which("node"):
        pytest.skip("Node is not installed")
    js = """
const fs = require('fs');
const fixture = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
Object.assign(bundle.pools, fixture.pools);
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const initial = await post('/api/series', {team_a: fixture.a, team_b: fixture.b, mode: fixture.mode});
  for (let i = 0; i < fixture.games.length; i++) initial.series.games[i].push(...fixture.games[i]);
  const snap = await post('/api/series/' + initial.series.id + '/game', {game_number: 3});
  console.log(JSON.stringify({team_a: snap.team_a.depth, team_b: snap.team_b.depth, heatmap: snap.heatmap}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    payload = {key: game3[key] for key in ("a", "b", "mode", "pools")}
    payload["games"] = game3["state"].games
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, input=json.dumps(payload),
                            capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


@pytest.mark.parametrize("team", ["team_a", "team_b"])
def test_game3_browser_depth_matches_python(game3, browser_game3, team):
    assert browser_game3[team] == game3["snapshot"][team]["depth"]


def test_game3_browser_heatmap_matches_python(game3, browser_game3):
    assert browser_game3["heatmap"] == game3["snapshot"]["heatmap"]


def test_game3_cards_explain_current_picks(game3):
    cards = game3["snapshot"]["cards"]
    pool_cards = [c for c in cards if c["kind"] in ("pool", "pool-self") and "top" in c["title"]]
    assert len(pool_cards) == 2
    assert all("picked now: Viktor, Akali" in c["evidence"] for c in pool_cards)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_team_panel_marks_picks_in_and_out_of_comfort_pool():
    js = """
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('fearless/web/app.js', 'utf8');
const context = {esc: s => String(s), trim: s => String(s).trim()};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('function depthChip('), source.indexOf('/* ---------- right panel')), context);
const team = {name: 'A', side: 'blue', depth: [{player_id: 'p', available_count: 1, comfort_total: 2,
  level: 'critical', lost_to_fearless: [], banned_now: [], picked_now: ['Ahri']}],
  pools: [{player_id: 'p', player: 'Player', role: 'mid', champions: [
    {champion: 'Ahri', wins: 3, games: 5}, {champion: 'Lux', wins: 0, games: 1}]}]};
console.log(context.teamPanelHtml(team, 'Our team', new Set(['Ahri', 'Lux'])));
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    assert result.stdout.count('class="chip locked" title="Picked this game') == 2
