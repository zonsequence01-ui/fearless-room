import json
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fearless.api.app import app
from fearless.demo_data import generate_demo_dataset
from fearless.store import Store


ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_shift_browser_matches_python_for_every_demo_team_and_group(monkeypatch):
    store = Store(generate_demo_dataset(seed=7, n_series=120), "synthetic demo (live web)")
    monkeypatch.setattr("fearless.api.app.load_store", lambda: store)
    client = TestClient(app)
    games = ("3+", "3", "4", "5")
    expected = {team["team_id"]: {
        game: client.get(f"/api/team/{team['team_id']}/shift", params={"game": game}).json()
        for game in games
    } for team in store.team_list()}
    js = """
const fs = require('fs');
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const result = {};
  for (const team of bundle.teams) {
    result[team.team_id] = {};
    for (const game of ['3+', '3', '4', '5'])
      result[team.team_id][game] = await window.FEARLESS_ENGINE.handle('/api/team/' + team.team_id + '/shift?game=' + encodeURIComponent(game));
  }
  console.log(JSON.stringify(result));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == expected


def test_precomputed_shifts_are_compact():
    bundle = json.loads((ROOT / "docs/demo-bundle.json").read_text())
    assert len(json.dumps(bundle["shifts"], separators=(",", ":")).encode()) < 150_000
