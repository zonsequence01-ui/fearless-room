import json
import shutil
import subprocess
from pathlib import Path

import pytest

from fearless.analysis.outlook import opponent_outlook
from fearless.analysis.tendencies import tendencies
from fearless.demo_data import generate_demo_dataset
from fearless.series_state import SeriesState
from fearless.stats import rate
from fearless.store import Store


ROLES = {
    "Alpha": "top", "Bravo": "jungle", "Charlie": "mid",
    "Delta": "bottom", "Echo": "support", "Foxtrot": "top",
}


def make_store(games, roles=ROLES):
    series = []
    for i, (number, picks) in enumerate(games):
        teams = [
            {"team_id": "A", "name": "A", "side": "blue", "won": False, "players": []},
            {"team_id": "B", "name": "B", "side": "red", "won": True,
             "players": [{"player_id": c, "player": c, "champion": c, "role": roles.get(c)} for c in picks]},
        ]
        draft = [{"team_id": "B", "kind": "pick", "champion": c, "seq": j + 1} for j, c in enumerate(picks)]
        series.append({"series_id": str(i), "games": [{"game_number": number, "teams": teams, "draft": draft}]})
    return Store({"series": series}, "demo")


def action(team, kind, champion):
    return {"team_id": team, "kind": kind, "champion": champion}


def sample_store():
    names = list(ROLES)
    return make_store([(3, names[:6 - i]) for i in range(6)] + [(2, ["Foxtrot"])] * 2)


def flex_store():
    observations = (
        [("Flex", "top")] * 17 + [("Flex", "mid")] * 3
        + [("BelowShare", "top")] * 18 + [("BelowShare", "mid")] * 2
        + [("UnknownShare", "top")] * 8 + [("UnknownShare", "mid")] * 2 + [("UnknownShare", None)] * 4
        + [("TwoGames", "top")] * 8 + [("TwoGames", "mid")] * 2
        + [("OneOff", "top")] * 3 + [("OneOff", "mid")]
        + [("TopOnly", "top")] * 5 + [("MidOnly", "mid")] * 5
        + [("Rare", "jungle"), ("Unknown", None)]
    )
    data = make_store([(1, [champion]) for champion, _ in observations], {})
    for series, (_, role) in zip(data.series, observations):
        game = series["games"][0]
        game["teams"][1]["team_id"] = "F"
        game["teams"][1]["players"][0]["role"] = role
        game["draft"][0]["team_id"] = "F"
    return Store({"series": data.series}, "demo")


def test_flex_roles_and_conservative_outlook():
    store = flex_store()
    champions = {c["name"]: c for c in store.champion_list()}
    assert champions["Flex"] == {"name": "Flex", "role": "top", "roles": ["top", "mid"]}
    assert champions["BelowShare"]["roles"] == ["top"]
    assert champions["UnknownShare"]["roles"] == ["top"]
    assert champions["TwoGames"]["roles"] == ["top", "mid"]
    assert champions["OneOff"]["roles"] == ["top"]
    assert champions["Rare"]["roles"] == ["jungle"]
    assert champions["Unknown"]["roles"] == []

    ss = SeriesState("A", "F")
    ss.games[0] = [action("F", "pick", "Flex")]
    rows = opponent_outlook(store, ss, 1)["rows"]
    assert {row["champion"] for row in rows} >= {"TopOnly", "MidOnly"}

    ss.games[0] = [action("F", "pick", "TopOnly")]
    rows = {row["champion"]: row for row in opponent_outlook(store, ss, 1)["rows"]}
    assert rows["Flex"]["role"] == "mid"
    assert "BelowShare" not in rows and "OneOff" not in rows
    assert "Unknown" not in rows

    ss.games[0].append(action("F", "pick", "MidOnly"))
    assert "Flex" not in {row["champion"] for row in opponent_outlook(store, ss, 1)["rows"]}


def test_champion_endpoint_exposes_flex_roles(monkeypatch):
    from fastapi.testclient import TestClient
    from fearless.api.app import app

    store = flex_store()
    monkeypatch.setattr("fearless.api.app.load_store", lambda: store)
    response = TestClient(app).get("/api/champions")
    assert response.status_code == 200
    assert response.json() == store.champion_list()


def test_unavailable_champions_and_filled_opponent_roles_are_excluded():
    ss = SeriesState("A", "B")
    ss.games[0] = [action("A", "pick", "Alpha")]
    ss.games[2] = [action("A", "ban", "Bravo"), action("A", "pick", "Delta"),
                   action("B", "pick", "Charlie")]
    outlook = opponent_outlook(sample_store(), ss, 3)
    assert outlook["basis"] == "3+"
    assert outlook["n"] == 6
    assert [r["champion"] for r in outlook["rows"]] == ["Echo", "Foxtrot"]
    assert outlook["rows"][0] == {"champion": "Echo", "role": "support", **rate(2, 6)}
    assert outlook["reason"] is None


def test_fallback_to_all_and_low_sample():
    store = make_store([(2, ["Alpha"]), (1, ["Bravo"])])
    outlook = opponent_outlook(store, SeriesState("A", "B"), 2)
    assert outlook["basis"] == "all"
    assert outlook["n"] == 2
    assert all(r["low_sample"] and r["n"] == 2 for r in outlook["rows"])


def test_soft_fearless_uses_opponent_locks_only():
    ss = SeriesState("A", "B", mode="soft")
    ss.games[0] = [action("A", "pick", "Alpha"), action("B", "pick", "Bravo")]
    outlook = opponent_outlook(sample_store(), ss, 3)
    names = [r["champion"] for r in outlook["rows"]]
    assert "Alpha" in names
    assert "Bravo" not in names


def test_empty_outlook_has_reason_for_no_games_or_eligible_picks():
    ss = SeriesState("A", "B")
    empty = opponent_outlook(make_store([]), ss, 1)
    assert empty["basis"] == "all" and empty["n"] == 0
    assert empty["rows"] == [] and empty["reason"] == "No historical picks are available for this opponent."
    ss.games[0] = [action("A", "ban", c) for c in ROLES]
    unavailable = opponent_outlook(sample_store(), ss, 1)
    assert unavailable["rows"] == [] and unavailable["reason"] == "None of their past picks are still open for an unfilled role."


def test_full_historical_counts_are_filtered_before_top_five():
    names = [f"Champion{i:02}" for i in range(15)]
    store = make_store([(1, names)] * 5, {c: "mid" for c in names})
    ss = SeriesState("A", "B")
    ss.games[0] = [action("A", "ban", c) for c in names[:12]]
    outlook = opponent_outlook(store, ss, 1)
    assert outlook["basis"] == "1" and outlook["n"] == 5
    assert [r["champion"] for r in outlook["rows"]] == names[12:]
    assert all(r["count"] == 5 and r["rate"] == 1 for r in outlook["rows"])


def test_unknown_role_is_not_treated_as_open():
    store = make_store([(1, ["Unknown"]) for _ in range(5)], {})
    outlook = opponent_outlook(store, SeriesState("A", "B"), 1)
    assert outlook["rows"] == [] and outlook["reason"]


@pytest.mark.skipif(shutil.which("node") is None, reason="Node is not installed")
def test_browser_outlook_matches_python_for_draft_states():
    root = Path(__file__).resolve().parent.parent
    store = Store(generate_demo_dataset(seed=7, n_series=120), "demo")
    teams = [t["team_id"] for t in store.team_list()]
    champs = sorted(store.champions)
    cases = []

    def add_case(ss, game_number, data=store):
        cases.append({"team_a": ss.team_a, "team_b": ss.team_b, "mode": ss.mode,
                      "gn": game_number, "games": ss.games,
                      "expected": opponent_outlook(data, ss, game_number)})

    for i, opponent in enumerate(teams):
        own = teams[(i + 1) % len(teams)]
        for mode in ("hard", "soft", "off"):
            for gn in (1, 2, 3, 5):
                ss = SeriesState(own, opponent, mode=mode)
                if gn > 1:
                    ss.games[0] = [action(own, "pick", champs[0]), action(opponent, "pick", champs[1])]
                ss.games[gn - 1] = [action(own, "ban", champs[2]), action(opponent, "pick", champs[3])]
                add_case(ss, gn)

    own, opponent = teams[:2]
    historical = tendencies(store, opponent, pick_limit=None)["1"]["picks"]
    ss = SeriesState(own, opponent)
    ss.games[0] = [action(own, "ban", row["champion"]) for row in historical[:12]]
    assert opponent_outlook(store, ss, 1)["rows"]
    add_case(ss, 1)
    ss = SeriesState(own, opponent)
    ss.games[0] = [action(own, "ban", row["champion"]) for row in historical]
    assert not opponent_outlook(store, ss, 1)["rows"]
    add_case(ss, 1)
    add_case(SeriesState(own, "unknown"), 2)

    sparse = make_store([(2, ["Alpha"]), (1, ["Bravo"])])
    ss = SeriesState("A", "B", mode="soft")
    ss.games[0] = [action("A", "pick", "Alpha")]
    assert opponent_outlook(sparse, ss, 2)["basis"] == "all"
    assert opponent_outlook(sparse, ss, 2)["rows"][0]["low_sample"]
    add_case(ss, 2, sparse)

    flex = flex_store()
    for selected in (["Flex"], ["TopOnly"], ["TopOnly", "MidOnly"], ["Unknown"], []):
        ss = SeriesState("A", "F")
        ss.games[0] = [action("F", "pick", c) for c in selected]
        add_case(ss, 1, flex)

    fixtures = {}
    for data, team in ((sparse, "B"), (flex, "F")):
        history = tendencies(data, team, pick_limit=None)
        fixtures[team] = {"tendencies": history,
                          "picks": {key: [{"champion": p["champion"], "count": p["count"]}
                                          for p in history[key]["picks"]] for key in ("all", "1", "2", "3+")}}
    champions = store.champion_list() + sparse.champion_list() + flex.champion_list()

    js = """
const fs = require('fs');
const payload = JSON.parse(fs.readFileSync(0, 'utf8'));
const bundle = JSON.parse(fs.readFileSync('docs/demo-bundle.json', 'utf8'));
bundle.champions = payload.champions;
delete bundle.champions.find((c) => c.name === 'Rare').roles;
delete bundle.champions.find((c) => c.name === 'Unknown').roles;
for (const [team, fixture] of Object.entries(payload.fixtures)) {
  bundle.tendencies[team] = fixture.tendencies;
  bundle.outlook_picks[team] = fixture.picks;
}
global.window = {};
global.fetch = async () => ({ok: true, json: async () => bundle});
require('./docs/engine.js');
(async () => {
  await window.FEARLESS_READY;
  const results = [];
  for (const c of payload.cases) {
    const snap = await window.FEARLESS_ENGINE.handle('/api/series', {method: 'POST', body: JSON.stringify(c)});
    for (let i = 0; i < c.games.length; i++) snap.series.games[i] = c.games[i];
    results.push((await window.FEARLESS_ENGINE.handle('/api/series/' + snap.series.id + '?game=' + c.gn)).opponent_outlook);
  }
  console.log(JSON.stringify({results, champions: await window.FEARLESS_ENGINE.handle('/api/champions')}));
})().catch((e) => { console.error(e); process.exit(1); });
"""
    result = subprocess.run([shutil.which("node"), "-e", js], cwd=root,
                            input=json.dumps({"cases": cases, "fixtures": fixtures, "champions": champions}),
                            capture_output=True, text=True, check=True)
    response = json.loads(result.stdout)
    assert response["champions"] == champions
    browser = response["results"]
    assert len(browser) == len(cases)
    for case, actual in zip(cases, browser):
        assert actual == case["expected"], case
