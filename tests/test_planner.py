import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from fearless.analysis.insights import planner
from fearless.series_state import SeriesState


CHAMPIONS = ["Alpha", "Bravo", "Charlie", "Delta", "Echo", "Foxtrot"]
POOL = [{"player_id": "p", "player": "Player", "role": "mid", "champions": [
    {"champion": c, "games": 2} for c in CHAMPIONS
]}]
GAMES = [
    [{"seq": 1, "side": "blue", "kind": "pick", "team_id": "A", "champion": "Alpha"},
     {"seq": 2, "side": "red", "kind": "pick", "team_id": "B", "champion": "Bravo"}],
    [{"seq": 1, "side": "red", "kind": "pick", "team_id": "A", "champion": "Charlie"},
     {"seq": 2, "side": "blue", "kind": "pick", "team_id": "B", "champion": "Delta"},
     {"seq": 3, "side": "red", "kind": "ban", "team_id": "A", "champion": "Foxtrot"}],
    [], [], [],
]
EXPECTED = {
    "hard": ({"Alpha", "Bravo"}, {"Alpha", "Bravo", "Charlie", "Delta", "Echo"},
             [{"Alpha", "Bravo"}] * 2, [{"Alpha", "Bravo", "Charlie", "Delta", "Echo"}] * 2),
    "soft": ({"Alpha", "Bravo"}, {"Alpha", "Bravo", "Charlie", "Delta", "Echo"},
             [{"Alpha"}, {"Bravo"}], [{"Alpha", "Charlie", "Echo"}, {"Bravo", "Delta"}]),
    "off": (set(), set(), [set(), set()], [set(), set()]),
}


def assert_planner(result, mode):
    now, after, before_teams, after_teams = EXPECTED[mode]
    for i, team in enumerate(result["teams"]):
        assert set(team["before"][0]["lost_to_fearless"]) == before_teams[i]
        assert set(team["after"][0]["lost_to_fearless"]) == after_teams[i]
    assert set(result["locked_now"]) == now
    assert set(result["locked_after"]) == after


@pytest.mark.parametrize("mode", ["hard", "soft", "off"])
def test_planner_respects_mode_and_pick_ownership(mode):
    ss = SeriesState("A", "B", mode=mode, games=GAMES)
    store = SimpleNamespace(team_name=lambda tid: tid)
    analyzer = SimpleNamespace(pools=lambda tid: POOL)
    assert_planner(planner(store, analyzer, ss, 2, ["Charlie", "Echo"]), mode)


@pytest.mark.parametrize("mode", ["hard", "soft", "off"])
def test_planner_selects_team_and_validates_team_id(mode):
    ss = SeriesState("A", "B", mode=mode, games=GAMES)
    store = SimpleNamespace(team_name=lambda tid: tid)
    analyzer = SimpleNamespace(pools=lambda tid: POOL)
    result = planner(store, analyzer, ss, 2, ["Echo"], team_id="B")
    after = [set(team["after"][0]["lost_to_fearless"]) for team in result["teams"]]
    if mode == "soft":
        assert after == [{"Alpha", "Charlie"}, {"Bravo", "Delta", "Echo"}]
    elif mode == "hard":
        assert after == [{"Alpha", "Bravo", "Charlie", "Delta", "Echo"}] * 2
    else:
        assert after == [set(), set()]
    with pytest.raises(ValueError):
        planner(store, analyzer, ss, 2, [], team_id="C")


def test_soft_planner_does_not_reassign_recorded_opponent_pick():
    ss = SeriesState("A", "B", mode="soft", games=GAMES)
    store = SimpleNamespace(team_name=lambda tid: tid)
    analyzer = SimpleNamespace(pools=lambda tid: POOL)
    result = planner(store, analyzer, ss, 2, ["Delta", "Echo"])
    assert set(result["teams"][0]["after"][0]["lost_to_fearless"]) == {"Alpha", "Charlie", "Echo"}
    assert set(result["teams"][1]["after"][0]["lost_to_fearless"]) == {"Bravo", "Delta"}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("mode", ["hard", "soft", "off"])
def test_browser_planner_respects_mode_and_pick_ownership(mode):
    js = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
bundle.pools.A = payload.pools; bundle.pools.B = payload.pools;
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const snap = await window.FEARLESS_ENGINE.handle('/api/series', {method: 'POST', body: JSON.stringify({team_a: 'A', team_b: 'B', mode: payload.mode})});
  for (let i = 0; i < payload.games.length; i++) snap.series.games[i] = payload.games[i];
  const result = await window.FEARLESS_ENGINE.handle('/api/series/' + snap.series.id + '/whatif', {method: 'POST', body: JSON.stringify({game_number: 2, champions: ['Charlie', 'Echo']})});
  console.log(JSON.stringify(result));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            input=json.dumps({"mode": mode, "games": GAMES, "pools": POOL}),
                            capture_output=True, text=True, check=True)
    browser = json.loads(result.stdout)
    assert_planner(browser, mode)
    python = planner(SimpleNamespace(team_name=lambda tid: tid), SimpleNamespace(pools=lambda tid: POOL),
                     SeriesState("A", "B", mode=mode, games=GAMES), 2, ["Charlie", "Echo"])
    assert browser == python


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_whatif_ui_team_selection_and_off_message():
    js = """
const fs = require('fs');
const src = fs.readFileSync('fearless/web/app.js', 'utf8');
const elements = {};
function $(id) { return elements[id] ||= {dataset: {}, value: id === 'whatifTeam' ? 'A' : '', innerHTML: '', hidden: false}; }
const state = {sid: 'series', champs: [{name: 'Echo'}]};
const esc = s => String(s); const trim = s => String(s).trim();
const calls = [];
async function post(path, body) { calls.push(body); return {locked_after: ['Echo'], teams: []}; }
function toast(e) { throw new Error(e); }
eval(src.slice(src.indexOf('async function renderPlan('), src.indexOf('function renderNotes(')));
const snap = {game_number: 2, series: {id: 'series', mode: 'soft', games: [[], []]}, team_a: {team_id: 'A', name: 'A'}, team_b: {team_id: 'B', name: 'B'}};
(async () => {
  await renderPlan(snap); await new Promise(setImmediate);
  const softVisible = !$('whatifTeamLabel').hidden;
  $('whatifInput').value = 'echo'; $('whatifTeam').value = 'B';
  await $('whatifTeam').onchange();
  const selected = calls.at(-1);
  snap.series.mode = 'off'; await renderPlan(snap); await new Promise(setImmediate);
  console.log(JSON.stringify({softVisible, selected, offHidden: $('whatifTeamLabel').hidden, output: $('whatifOut').innerHTML}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    result = json.loads(result.stdout)
    assert result["softVisible"] and result["offHidden"]
    assert result["selected"] == {"game_number": 2, "champions": ["Echo"], "team_id": "B"}
    assert "no picks carry over" in result["output"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_replay_ui_prioritizes_matchup_and_loads_other_opponent_into_current_series():
    js = """
const fs = require('fs');
const src = fs.readFileSync('fearless/web/app.js', 'utf8');
const elements = {};
function $(id) { return elements[id] ||= {innerHTML: '', value: '', showModal() {}, close() {}, querySelectorAll() { return this.buttons || []; }}; }
const state = {sid: 'old', teams: [{team_id: 'A'}, {team_id: 'B'}, {team_id: 'C'}]};
state.snap = {series: {team_a: 'A', team_b: 'B', best_of: 3, mode: 'soft', a_side_game1: 'blue'}};
function series(id, opponent) { return {series_id: id, date: '', opponent, games: [1, 2, 4].map(n => ({game_number: n, teams: [{team_id: 'A'}, {team_id: opponent}]}))}; }
async function api() { return [series('other', 'C'), series('same', 'B')]; }
const calls = [];
async function post(path, body) { calls.push({path, body}); return path === '/api/series' ? {series: {id: 'new'}} : {series: {id: 'new'}}; }
const esc = s => String(s); function render() {} function toast(e) { throw new Error(e); }
$('replayList').querySelectorAll = function() { return this.buttons = [{dataset: {s: 'other', g: '2'}}]; };
eval(src.slice(src.indexOf('$("replayBtn").onclick'), src.indexOf('/* ---------- model ---------- */')));
(async () => {
  await $('replayBtn').onclick();
  const html = $('replayList').innerHTML;
  await $('replayList').buttons[0].onclick();
  console.log(JSON.stringify({html, calls, sid: state.sid, opponent: $('teamB').value}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    result = json.loads(result.stdout)
    assert result["html"].index('data-s="same"') < result["html"].index('data-s="other"')
    assert 'data-g="4"' not in result["html"]
    assert result["calls"] == [{"path": "/api/series/old/replay", "body": {"series_id": "other", "through_game": 2}}]
    assert result["sid"] == "old"
