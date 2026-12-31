import json
import shutil
import subprocess
from pathlib import Path

import pytest


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("mode", ["hard", "soft", "off"])
def test_browser_snapshot_locks_respect_fearless_mode(mode):
    js = """
const fs = require('fs');
const mode = process.argv[1];
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const [a, b] = bundle.teams.slice(0, 2).map(t => t.team_id);
  const initial = await post('/api/series', {team_a: a, team_b: b, mode});
  initial.series.games[0].push({seq: 1, kind: 'pick', side: 'blue', team_id: a, champion: 'Ahri'});
  const path = '/api/series/' + initial.series.id;
  const snap = await post(path + '/game', {game_number: 2});
  console.log(JSON.stringify({locks: snap.fearless_locked, a: snap.team_a.fearless_locked,
    b: snap.team_b.fearless_locked, unavailable: snap.unavailable,
    markdown: window.FEARLESS_ENGINE.exportMarkdown(initial.series.id)}));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js, mode],
                            cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    result = json.loads(result.stdout)
    if mode == "off":
        assert result["locks"] == {}
        assert result["a"] == result["b"] == []
        assert "Ahri" not in result["unavailable"]
        assert "## 5. Fearless Vault & Coach Notes" in result["markdown"]
        assert "**Locked champions (0):** None yet" in result["markdown"]
    else:
        assert result["locks"]["Ahri"]["game"] == 1
        assert result["a"] == ["Ahri"]
        assert result["b"] == (["Ahri"] if mode == "hard" else [])


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
@pytest.mark.parametrize("a_side", ["blue", "red"])
def test_browser_soft_bans_use_acting_teams_locks(a_side):
    js = """
const fs = require('fs');
const aSide = process.argv[1];
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const post = (path, body) => window.FEARLESS_ENGINE.handle(path, {method: 'POST', body: JSON.stringify(body)});
  const [a, b] = bundle.teams.slice(0, 2).map(t => t.team_id);
  const snap = await post('/api/series', {team_a: a, team_b: b, mode: 'soft'});
  const path = '/api/series/' + snap.series.id;
  const actor = aSide === 'blue' ? a : b, opponent = actor === a ? b : a;
  snap.series.games[0].push({seq: 1, kind: 'pick', side: 'blue', team_id: actor, champion: 'Ahri'},
    {seq: 2, kind: 'pick', side: 'red', team_id: opponent, champion: 'Vi'});
  const current = await post(path + '/side', {game_number: 2, a_side: aSide});
  let rejected = false;
  try { await post(path + '/action', {game_number: 2, champion: 'Ahri'}); } catch (e) { rejected = true; }
  const after = await post(path + '/action', {game_number: 2, champion: 'Vi'});
  console.log(JSON.stringify({unavailable: current.unavailable, rejected, action: after.series.games[1][0]}));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js, a_side],
                            cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    result = json.loads(result.stdout)
    assert "Ahri" in result["unavailable"] and "Vi" not in result["unavailable"]
    assert result["rejected"]
    assert result["action"]["champion"] == "Vi" and result["action"]["kind"] == "ban"
