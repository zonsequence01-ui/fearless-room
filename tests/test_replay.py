import copy
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from fearless.api.app import app
from fearless.series_state import SERIES
from fearless.store import load_store


def source(a, b):
    def game(number, a_side):
        b_side = "red" if a_side == "blue" else "blue"
        return {"game_number": number, "teams": [{"team_id": a, "side": a_side},
                                                  {"team_id": b, "side": b_side}],
                "draft": [{"seq": 1, "kind": "pick", "team_id": a, "champion": f"Pick{number}"},
                          {"seq": 2, "kind": "pick", "team_id": b, "champion": f"Opponent{number}"}]}
    return {"series_id": "fixture", "games": [game(2, "red"), game(1, "blue")]}


@pytest.mark.parametrize("missing_in_all_games", [True, False])
def test_replay_rejects_source_missing_team_a_without_mutation(monkeypatch, missing_in_all_games):
    store = load_store()
    a, b, c = [t["team_id"] for t in store.team_list()[:3]]
    fixture = source(b, c)
    if not missing_in_all_games:
        fixture["games"][0] = source(a, c)["games"][0]
    monkeypatch.setitem(store.series_by_id, "fixture", fixture)
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b}).json()["series"]["id"]
    ss = SERIES[sid]
    ss.apply("Ahri", 5)
    ss.apply("Vi", 4)
    ss.undo(4)
    ss.side_overrides[5] = "red"
    before = copy.deepcopy(ss.to_dict())
    redo_before = copy.deepcopy(ss.redo)
    response = client.post(f"/api/series/{sid}/replay", json={"series_id": "fixture", "through_game": 2})
    assert response.status_code == 400
    assert ss.to_dict() == before
    assert ss.redo == redo_before


def test_replay_clears_all_stale_games_sides_and_redo(monkeypatch):
    store = load_store()
    a, b = [t["team_id"] for t in store.team_list()[:2]]
    monkeypatch.setitem(store.series_by_id, "fixture", source(a, b))
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b}).json()["series"]["id"]
    ss = SERIES[sid]
    ss.apply("Ahri", 5)
    ss.apply("Vi", 4)
    ss.undo(4)
    ss.side_overrides[5] = "red"
    response = client.post(f"/api/series/{sid}/replay", json={"series_id": "fixture", "through_game": 2})
    assert response.status_code == 200
    assert [a["champion"] for a in ss.games[0]] == ["Pick1", "Opponent1"]
    assert ss.games[1:] == [[], [], [], []]
    assert ss.side_overrides == {1: "blue", 2: "red"}
    assert ss.redo == []


@pytest.mark.parametrize("include_current,expected", [(False, ["Pick1", "Opponent1"]), (True, ["Pick1", "Opponent1", "Pick2", "Opponent2"])])
def test_replay_include_current_and_bad_game_number(monkeypatch, include_current, expected):
    store = load_store()
    a, b = [t["team_id"] for t in store.team_list()[:2]]
    monkeypatch.setitem(store.series_by_id, "fixture", source(a, b))
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b}).json()["series"]["id"]
    path = f"/api/series/{sid}/replay"
    response = client.post(path, json={"series_id": "fixture", "through_game": 2, "include_current": include_current})
    assert response.status_code == 200
    ss = SERIES[sid]
    assert [action["champion"] for game in ss.games for action in game] == expected
    before = copy.deepcopy(ss.to_dict())
    for bad in (0, 6):
        assert client.post(path, json={"series_id": "fixture", "through_game": bad}).status_code == 400
        assert ss.to_dict() == before


def test_replay_maps_historical_opponent_for_quick_start(monkeypatch):
    store = load_store()
    a, b, c = [t["team_id"] for t in store.team_list()[:3]]
    monkeypatch.setitem(store.series_by_id, "fixture", source(a, c))
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b, "mode": "soft"}).json()["series"]["id"]
    response = client.post(f"/api/series/{sid}/replay", json={"series_id": "fixture", "through_game": 2})
    assert response.status_code == 200
    ss = SERIES[sid]
    assert [(x["team_id"], x["side"]) for x in ss.games[0]] == [(a, "blue"), (b, "red")]
    assert set(ss.fearless_locked(2, b)) == {"Opponent1"}


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_quick_start_uses_first_team_a_series_with_three_games():
    js = """
const fs = require('fs');
const src = fs.readFileSync('fearless/web/app.js', 'utf8');
const elements = {};
function $(id) { return elements[id] ||= {value: id === 'teamA' ? 'A' : 'B', hidden: false}; }
const state = {}; const calls = [];
async function post(path, body) {
  calls.push({path, body});
  return {series: {id: 'current', team_a: 'A', team_b: 'B'}, team_a: {team_id: 'A'}};
}
const series = (id, other, n) => ({series_id: id, games: Array.from({length: n}, (_, i) => ({game_number: i + 1, teams: [{team_id: 'A'}, {team_id: other}]}))});
async function api() { return [series('short', 'C', 2), series('other', 'C', 3), series('same', 'B', 3)]; }
function render() {} function toast(e) { throw new Error(e); }
const document = {querySelector: () => null};
eval(src.slice(src.indexOf('async function openQuickstart('), src.indexOf('(window.FEARLESS_READY')));
(async () => { await $('qsPinchBtn').onclick(); console.log(JSON.stringify(calls)); })().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    calls = json.loads(result.stdout)
    assert calls[1] == {"path": "/api/series/current/replay", "body": {"series_id": "other", "through_game": 3}}


@pytest.mark.parametrize("chosen", [None, "a", "b", "invalid"])
def test_whatif_passes_valid_team_to_planner(monkeypatch, chosen):
    store = load_store()
    a, b, c = [t["team_id"] for t in store.team_list()[:3]]
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b}).json()["series"]["id"]
    monkeypatch.setattr("fearless.api.app.planner", lambda store, an, ss, gn, picks, team: {"team": team})
    body = {"game_number": 1, "champions": ["Ahri"]}
    if chosen is not None:
        body["team_id"] = {"a": a, "b": b, "invalid": c}[chosen]
    response = client.post(f"/api/series/{sid}/whatif", json=body)
    if chosen == "invalid":
        assert response.status_code == 400
    else:
        assert response.status_code == 200
        assert response.json()["team"] == (b if chosen == "b" else a)


@pytest.mark.parametrize("mode,expected", [("soft", [False, True]), ("hard", [True, True]), ("off", [False, False])])
def test_whatif_endpoint_applies_team_locks(monkeypatch, mode, expected):
    store = load_store()
    a, b = [t["team_id"] for t in store.team_list()[:2]]
    client = TestClient(app)
    sid = client.post("/api/series", json={"team_a": a, "team_b": b, "mode": mode}).json()["series"]["id"]
    pools = [{"player_id": "p", "player": "P", "role": "mid", "champions": [{"champion": "Example", "games": 5}]}]
    monkeypatch.setattr("fearless.api.app.get_analyzer", lambda store: SimpleNamespace(pools=lambda tid: pools))
    response = client.post(f"/api/series/{sid}/whatif", json={"game_number": 1, "champions": ["Example"], "team_id": b})
    assert response.status_code == 200
    assert [("Example" in team["after"][0]["lost_to_fearless"]) for team in response.json()["teams"]] == expected


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_replay_rejects_mismatch_and_clears_stale_state():
    js = """
const fs = require('fs');
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const [a, b, c] = bundle.teams.slice(0, 3).map(t => t.team_id);
function src(team, opponent) {
  return {games: [2, 1].map(n => ({game_number: n, teams: [{team_id: team, side: n === 1 ? 'blue' : 'red'}, {team_id: opponent, side: n === 1 ? 'red' : 'blue'}], draft: [{seq: 1, kind: 'pick', team_id: team, champion: 'Pick' + n}, {seq: 2, kind: 'pick', team_id: opponent, champion: 'Opponent' + n}]}))};
}
bundle.series_by_id.fixture = src(a, c); bundle.series_by_id.wrong = src(b, c);
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const snap = await post('/api/series', {team_a: a, team_b: b});
  const path = '/api/series/' + snap.series.id;
  await post(path + '/side', {game_number: 5, a_side: 'red'});
  await post(path + '/action', {game_number: 5, champion: 'Ahri'});
  const before = JSON.stringify((await window.FEARLESS_ENGINE.handle(path + '?game=5')).series);
  let rejected = false;
  try { await post(path + '/replay', {series_id: 'wrong', through_game: 2}); } catch (e) { rejected = true; }
  const unchanged = before === JSON.stringify((await window.FEARLESS_ENGINE.handle(path + '?game=5')).series);
  const result = await post(path + '/replay', {series_id: 'fixture', through_game: 2});
  const sides = [];
  for (const n of [1, 2, 5]) sides.push((await window.FEARLESS_ENGINE.handle(path + '?game=' + n)).team_a.side);
  const included = await post(path + '/replay', {series_id: 'fixture', through_game: 2, include_current: true});
  let badRejected = 0;
  for (const n of [0, 6]) { try { await post(path + '/replay', {series_id: 'fixture', through_game: n}); } catch (e) { badRejected++; } }
  console.log(JSON.stringify({rejected, unchanged, games: result.series.games, sides, included: included.series.games, badRejected, a, b}));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    result = json.loads(result.stdout)
    assert result["rejected"] and result["unchanged"]
    assert [a["champion"] for a in result["games"][0]] == ["Pick1", "Opponent1"]
    assert [(a["team_id"], a["side"]) for a in result["games"][0]] == [(result["a"], "blue"), (result["b"], "red")]
    assert result["games"][1:] == [[], [], [], []]
    assert result["sides"] == ["blue", "red", "blue"]
    assert [a["champion"] for game in result["included"] for a in game] == ["Pick1", "Opponent1", "Pick2", "Opponent2"]
    assert result["badRejected"] == 2


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("mode,team,expected", [
    ("soft", None, [True, False]), ("soft", "b", [False, True]),
    ("hard", "b", [True, True]), ("off", "b", [False, False]),
])
def test_browser_whatif_team_ownership(mode, team, expected):
    js = """
const fs = require('fs');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const [a, b, c] = bundle.teams.slice(0, 3).map(t => t.team_id);
for (const t of [a, b]) bundle.pools[t] = [{player_id: 'p', player: 'P', role: 'mid', champions: [{champion: 'Example', games: 5, wins: 3}]}];
global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const snap = await post('/api/series', {team_a: a, team_b: b, mode: input.mode});
  const path = '/api/series/' + snap.series.id + '/whatif';
  const body = {game_number: 1, champions: ['Example']};
  if (input.team) body.team_id = b;
  const result = await post(path, body);
  snap.series.games[0].push({seq: 1, side: 'red', kind: 'pick', team_id: b, champion: 'Example'});
  const recorded = await post(path, {game_number: 1, champions: ['Example'], team_id: a});
  let rejected = false; try { await post(path, {...body, team_id: c}); } catch (e) { rejected = true; }
  console.log(JSON.stringify({result, recorded, rejected}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                          input=json.dumps({"mode": mode, "team": team}), capture_output=True, text=True, check=True)
    result = json.loads(proc.stdout)
    assert result["rejected"]
    assert [("Example" in t["after"][0]["lost_to_fearless"]) for t in result["result"]["teams"]] == expected
    assert ("Example" in result["result"]["locked_after"]) == any(expected)
    recorded_expected = [mode == "hard", mode != "off"]
    assert [("Example" in t["after"][0]["lost_to_fearless"]) for t in result["recorded"]["teams"]] == recorded_expected


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("rules,expected", [
    ([{"fearless": "hard", "best_of": 5}], "hard fearless in all 1 series."),
    ([{"fearless": "soft"}], "soft fearless in all 1 series."),
    ([{"fearless": "off"}], "fearless off in all 1 series."),
    ([None], "draft rules unknown for all 1 series."),
    ([{"fearless": "hard"}, None], "draft rules: hard fearless 1, unknown 1."),
    ([{"fearless": "hard"}, {"fearless": "off"}], "draft rules: hard fearless 1, off 1."),
    ([], "draft rules unknown."),
])
def test_browser_historical_card_rules(rules, expected):
    js = """
const fs = require('fs');
const rules = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const [a, b] = bundle.teams.slice(0, 2).map(t => t.team_id);
bundle.historical_rules = {[b]: rules};
bundle.tendencies[b]['3+'] = {games: 4, picks: [{champion: 'Example', count: 2, n: 4, win: {count: 1, n: 2}}]};
global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const snap = await window.FEARLESS_ENGINE.handle('/api/series', {method: 'POST', body: JSON.stringify({team_a: a, team_b: b})});
  console.log(JSON.stringify(snap.cards));
})().catch(e => { console.error(e); process.exit(1); });
"""
    proc = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                          input=json.dumps(rules), capture_output=True, text=True, check=True)
    card = next(c for c in json.loads(proc.stdout) if "Games 3+" in c["title"])
    text = (card["text"] + " " + card["evidence"]).lower()
    assert expected in text
    assert "once fearless has removed" not in text
    assert "2 of 4" in text
