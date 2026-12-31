import json
import shutil
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_welcome_quickstart_and_provenance():
    js = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('fearless/web/app.js', 'utf8');
const elements = {};
for (const id of ['dataBadge', 'welcomeMeta', 'teamA', 'teamB', 'bestOf', 'mode', 'side', 'welcome', 'seriesbar', 'layout', 'qsBo5Btn', 'qsPinchBtn', 'qsShiftBtn', 'startBtn', 'exportMdBtn', 'exportJsonBtn']) {
  elements[id] = {value: '', classList: {add() {}}, click() { if (this.onclick) return this.onclick(); }};
}
elements.teamA.value = 'a'; elements.teamB.value = 'b';
const state = {teams: [], champs: [], snap: null, tab: 'suggest', scoutGame: '4'};
const calls = [], scrolled = [];
elements.lateSeriesShift = {scrollIntoView: () => scrolled.push('lateSeriesShift')};
const initial = {series: {id: 'new', team_a: 'a'}, team_a: {team_id: 'a'}};
const replay = {series: {id: 'new', team_a: 'a'}, team_a: {team_id: 'a'}, game_number: 3};
const games = n => Array.from({length: n}, () => ({teams: [{team_id: 'a'}]}));
let status = {mode: 'synthetic demo (live web)', series: 120, games: 368, teams: 8};
const context = {state, $: id => elements[id], esc: String, trim: s => s.trim(),
  api: async path => path === '/api/status' ? status : path === '/api/teams' ? [] : path === '/api/champions' ? [] : [{series_id: 'short', games: games(2)}, {series_id: 'long', games: games(4)}],
  post: async (path, body) => { calls.push({path, body}); return path === '/api/series' ? initial : replay; },
  render: snap => { state.snap = snap; }, toast: msg => {throw Error(msg);},
  document: {querySelector: selector => selector.includes('scout') ? {onclick() {state.tab = 'scout';}} : null},
  window: {}, console, setTimeout};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('async function boot()'), source.indexOf('$("startBtn").onclick')), context);
vm.runInContext(source.slice(source.indexOf('/* ---------- export & quickstarts'), source.indexOf('(window.FEARLESS_READY')), context);
(async () => {
  await context.boot();
  const demo = elements.welcomeMeta.textContent;
  const demoBadge = elements.dataBadge.textContent;
  status = {mode: 'grid', series: 42, games: 99, teams: 6};
  await context.boot();
  const grid = elements.welcomeMeta.textContent;
  elements.teamA.value = 'a'; elements.teamB.value = 'b';
  await elements.qsShiftBtn.onclick();
  console.log(JSON.stringify({demo, demoBadge, grid, calls, state, scrolled, hidden: elements.welcome.hidden}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    output = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    result = json.loads(output.stdout)
    assert result["demo"] == "Loaded: synthetic demo league · 120 series · 368 games · 8 teams"
    assert result["demoBadge"] == "Synthetic demo"
    assert result["grid"] == "Loaded: GRID pro data · 42 series · 99 games · 6 teams"
    assert result["calls"] == [
        {"path": "/api/series", "body": {"team_a": "a", "team_b": "b", "best_of": 5, "mode": "hard", "a_side_game1": "blue"}},
        {"path": "/api/series/new/replay", "body": {"series_id": "long", "through_game": 3}},
    ]
    assert result["state"]["snap"]["game_number"] == 3
    assert result["state"]["tab"] == "scout"
    assert result["state"]["scoutGame"] == "3+"
    assert result["scrolled"] == ["lateSeriesShift"]
    assert result["hidden"] is True
