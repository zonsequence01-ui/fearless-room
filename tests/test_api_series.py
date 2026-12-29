from fastapi.testclient import TestClient

from fearless.api.app import app
from fearless.store import load_store

client = TestClient(app)
store = load_store()


def two_teams():
    tl = store.team_list()
    return tl[0]["team_id"], tl[1]["team_id"]


def new_series(**kw):
    a, b = two_teams()
    body = {"team_a": a, "team_b": b, "best_of": 5, **kw}
    r = client.post("/api/series", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def test_read_endpoints_ok():
    for p in ["/", "/static/app.js", "/static/style.css", "/static/favicon.svg", "/api/status", "/api/teams",
              "/api/champions", "/api/model"]:
        assert client.get(p).status_code == 200, p
    a, _ = two_teams()
    assert client.get(f"/api/team/{a}/tendencies").status_code == 200
    assert client.get(f"/api/team/{a}/macro").status_code == 200
    assert client.get(f"/api/team/{a}/series").status_code == 200


def test_unknown_team_rejected():
    assert client.post("/api/series", json={"team_a": "nope", "team_b": "nada"}).status_code == 400
    a, _ = two_teams()
    assert client.post("/api/series", json={"team_a": a, "team_b": a}).status_code == 400


def test_full_game_then_fearless_game_two():
    d = new_series()
    assert d["opponent_outlook"]["n"] >= 0
    assert isinstance(d["opponent_outlook"]["rows"], list)
    sid = d["series"]["id"]
    champs = [c["name"] for c in client.get("/api/champions").json()]
    for i in range(20):
        r = client.post(f"/api/series/{sid}/action", json={"champion": champs[i]})
        assert r.status_code == 200, r.text
    d2 = client.post(f"/api/series/{sid}/game", json={"game_number": 2}).json()
    assert len(d2["fearless_locked"]) == 10
    locked = next(iter(d2["fearless_locked"]))
    r = client.post(f"/api/series/{sid}/action", json={"champion": locked, "game_number": 2})
    assert r.status_code == 400
    assert d2["team_a"]["depth"] and d2["team_b"]["depth"]
    assert isinstance(d2["cards"], list)
    assert 0 <= d2["win"]["team_a_win"] <= 1


def test_undo_reset_notes_whatif_and_sheet():
    d = new_series(best_of=3)
    sid = d["series"]["id"]
    client.post(f"/api/series/{sid}/action", json={"champion": "Ahri"})
    u = client.post(f"/api/series/{sid}/undo", json={"game_number": 1}).json()
    assert u["series"]["games"][0] == []
    client.post(f"/api/series/{sid}/action", json={"champion": "Ahri"})
    r = client.post(f"/api/series/{sid}/reset", json={"game_number": 1}).json()
    assert r["series"]["games"][0] == []
    assert client.post(f"/api/series/{sid}/notes", json={"key": "general", "text": "hello"}).json()["ok"]
    w = client.post(f"/api/series/{sid}/whatif", json={"game_number": 1, "champions": ["Vi"]}).json()
    assert len(w["teams"]) == 2
    sheet = client.get(f"/series/{sid}/prep-sheet")
    assert sheet.status_code == 200 and "Series prep" in sheet.text and "hello" in sheet.text
    assert client.get("/api/series/missing").status_code == 404


def test_replay_real_series_sets_locks():
    a, _ = two_teams()
    past = client.get(f"/api/team/{a}/series").json()
    multi = next(s for s in past if len(s["games"]) >= 2)
    opp_id = next(t["team_id"] for t in multi["games"][0]["teams"] if t["team_id"] != a)
    d = client.post("/api/series", json={"team_a": a, "team_b": opp_id}).json()
    sid = d["series"]["id"]
    r = client.post(f"/api/series/{sid}/replay", json={"series_id": multi["series_id"], "through_game": 2})
    assert r.status_code == 200
    assert len(r.json()["fearless_locked"]) >= 8
