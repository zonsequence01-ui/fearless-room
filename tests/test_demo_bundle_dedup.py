import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from fearless.demo_data import generate_demo_dataset
from fearless.store import Store
from scripts import export_static_demo


ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="module")
def series_data():
    raw = generate_demo_dataset(seed=7, n_series=120)
    first = raw["series"][0]
    first["games"].reverse()
    first["games"][0]["teams"][0]["name"] = "  Earlier opponent name  "
    first["date"] = None
    first["rules"] = None
    store = Store(raw, "synthetic demo")
    team_ids = [t["team_id"] for t in store.team_list()]
    legacy_team_series, legacy_series = {}, {}
    for tid in team_ids:
        items = []
        for series in store.team_series[tid]:
            games = [{
                "game_number": g.get("game_number"),
                "teams": [{"team_id": t["team_id"], "name": t["name"].strip(), "side": t["side"], "won": t["won"]} for t in g["teams"]],
                "draft": g.get("draft", []),
            } for g in sorted(series["games"], key=lambda g: g.get("game_number") or 0)]
            opponent = next((t["name"].strip() for g in series["games"] for t in g["teams"] if t["team_id"] != tid), "")
            items.append({"series_id": series["series_id"], "event": series.get("event"), "date": series.get("date"),
                          "opponent": opponent, "rules": series.get("rules"), "games": games})
            legacy_series[series["series_id"]] = {"series_id": series["series_id"], "rules": series.get("rules"), "games": games}
        legacy_team_series[tid] = sorted(items, key=lambda x: x["date"] or "", reverse=True)
    return store, team_ids, legacy_team_series, legacy_series


def test_export_serializes_each_series_once(series_data):
    store, team_ids, legacy_team_series, legacy_series = series_data
    team_series, series_by_id = export_static_demo.serialize_series(store, team_ids)
    assert set(series_by_id) == set(legacy_series)
    assert all(team_series[tid] == [s["series_id"] for s in legacy_team_series[tid]] for tid in team_ids)
    assert all(isinstance(sid, str) and sid in series_by_id for ids in team_series.values() for sid in ids)
    assert sum(len(s["games"]) for s in series_by_id.values()) == sum(len(s["games"]) for s in legacy_series.values())
    compact = json.dumps({"team_series": team_series, "series_by_id": series_by_id}, separators=(",", ":"))
    legacy = json.dumps({"team_series": legacy_team_series, "series_by_id": legacy_series}, separators=(",", ":"))
    assert len(compact) < len(legacy) * 0.4


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_decodes_series_and_preserves_replay_and_cards(series_data):
    store, team_ids, legacy_team_series, legacy_series = series_data
    compact_teams, compact_series = export_static_demo.serialize_series(store, team_ids)
    js = """
const fs = require('fs');
const data = JSON.parse(fs.readFileSync(0, 'utf8'));
const base = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
async function run(team_series, series_by_id) {
  const bundle = {...base, team_series, series_by_id};
  global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
  delete require.cache[require.resolve('./docs/engine.js')];
  require('./docs/engine.js'); await window.FEARLESS_READY;
  const handle = window.FEARLESS_ENGINE.handle;
  const lists = {};
  for (const tid of data.team_ids) lists[tid] = await handle('/api/team/' + tid + '/series');
  lists.unknown = await handle('/api/team/missing/series');
  const a = data.team_ids[0], b = data.team_ids[1];
  const post = (path, body) => handle(path, {method: 'POST', body: JSON.stringify(body)});
  const snap = await post('/api/series', {team_a: a, team_b: b});
  const source = data.legacy_team_series[a][0].series_id;
  const replay = await post('/api/series/' + snap.series.id + '/replay', {series_id: source, through_game: 2, include_current: true});
  return {lists, cards: snap.cards, replay: replay.series};
}
(async () => {
  const old = await run(data.legacy_team_series, data.legacy_series);
  const compact = await run(data.compact_teams, data.compact_series);
  console.log(JSON.stringify({old, compact}));
})().catch(e => { console.error(e); process.exit(1); });
"""
    data = {"team_ids": team_ids, "legacy_team_series": legacy_team_series, "legacy_series": legacy_series,
            "compact_teams": compact_teams, "compact_series": compact_series}
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT, input=json.dumps(data),
                            capture_output=True, text=True, check=True)
    outputs = json.loads(result.stdout)
    assert outputs["old"]["lists"] == {**legacy_team_series, "unknown": []}
    assert outputs["compact"] == outputs["old"]
    assert any("Game 2 record by Game 1 pick" in c["title"] for c in outputs["compact"]["cards"])


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_decodes_missing_opponent_and_metadata():
    series = {"series_id": "solo", "games": [
        {"game_number": 2, "teams": [{"team_id": "solo", "name": " Solo ", "side": "red", "won": False}]},
        {"teams": [{"team_id": "solo", "name": " Solo ", "side": "blue", "won": True}]},
    ]}
    team_series, series_by_id = export_static_demo.serialize_series(SimpleNamespace(team_series={"solo": [series]}), ["solo"])
    js = """
const bundle = JSON.parse(require('fs').readFileSync(0, 'utf8'));
global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  console.log(JSON.stringify(await window.FEARLESS_ENGINE.handle('/api/team/solo/series')));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=ROOT,
                            input=json.dumps({"team_series": team_series, "series_by_id": series_by_id, "model": {"champs": []}}),
                            capture_output=True, text=True, check=True)
    assert json.loads(result.stdout) == [{"series_id": "solo", "event": None, "date": None, "opponent": "", "rules": None,
        "games": [{"game_number": None, "teams": [{"team_id": "solo", "name": "Solo", "side": "blue", "won": True}], "draft": []},
                  {"game_number": 2, "teams": [{"team_id": "solo", "name": "Solo", "side": "red", "won": False}], "draft": []}]}]
