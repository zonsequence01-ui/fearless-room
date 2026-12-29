import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest

from fearless.analysis import insights
from fearless.series_state import SeriesState


@pytest.mark.parametrize("rules,expected", [
    ([{"fearless": "hard"}] * 6, "Hard Fearless in all 6 series."),
    ([None] * 6, "Draft rules unknown for all 6 series."),
    ([{"fearless": "hard"}, {"fearless": "soft"}, None, {}, {"fearless": "off"}, None], "Draft rules: hard Fearless 1, soft Fearless 1, off 1, unknown 3."),
])
def test_historical_cards_report_rules_and_are_observations(monkeypatch, rules, expected):
    pick = {"champion": "Alpha", "count": 3, "n": 6,
            "win": {"count": 2, "n": 3}}
    tendency = {"1": {"games": 6, "picks": [pick], "first_picks": []},
                "3+": {"games": 6, "picks": [pick]}}
    monkeypatch.setattr(insights, "tendencies", lambda *args: tendency)
    monkeypatch.setattr(insights, "macro_profile", lambda *args: {"objectives": []})
    series = []
    for i, rule in enumerate(rules):
        series.append({"rules": rule, "games": [
            {"game_number": 1, "teams": [{"team_id": "B"}], "draft":
             ([{"kind": "pick", "champion": "Alpha"}] if i < 3 else [])},
            {"game_number": 2, "teams": [{"team_id": "B", "won": i % 2 == 0}]},
        ]})
    store = SimpleNamespace(team_series={"B": series}, team_name=lambda tid: tid)
    cards = insights.how_to_win_cards(store, SimpleNamespace(pools=lambda tid: []), SeriesState("A", "B"), 2)
    historical = [card for card in cards if card["kind"] == "fearless"]
    assert len(historical) == 2
    for card in historical:
        content = " ".join((card["title"], card["text"], card["evidence"]))
        assert expected in content
        assert "Fearless effect" not in content
        assert "Once Fearless has removed" not in content
    assert "not evidence of cause" in historical[1]["evidence"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_game_two_observation_reports_unknown_rules():
    js = """
const fs = require('fs');
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
const [a, b] = bundle.teams.slice(0, 2).map(t => t.team_id);
bundle.historical_rules = {[b]: Array(6).fill(null)};
bundle.tendencies[b]['1'].picks = [{champion: 'Example'}];
bundle.series_by_id = Object.fromEntries(Array.from({length: 6}, (_, i) => [String(i), {games: [
  {game_number: 1, teams: [{team_id: b}], draft: i < 3 ? [{kind: 'pick', champion: 'Example'}] : []},
  {game_number: 2, teams: [{team_id: b, won: i % 2 === 0}], draft: []}
]}]));
global.window = {}; global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const snap = await window.FEARLESS_ENGINE.handle('/api/series', {method: 'POST', body: JSON.stringify({team_a: a, team_b: b})});
  console.log(JSON.stringify(snap.cards));
})().catch(e => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=Path(__file__).resolve().parent.parent,
                            capture_output=True, text=True, check=True)
    card = next(c for c in json.loads(result.stdout) if "Game 2 record by Game 1 pick" in c["title"])
    assert "2–1" in card["text"] and "1–2" in card["text"]
    assert "Draft rules unknown for all 6 series." in card["evidence"]
    assert "not evidence of cause" in card["evidence"]
