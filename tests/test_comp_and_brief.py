"""Tests for Grand Prize v2: live composition diagnostics, pool heatmap, and brief exports."""
from __future__ import annotations

from fastapi.testclient import TestClient

from fearless.analysis.comp import analyze_composition, comp_matchup, fearless_pool_heatmap
from fearless.api.app import app

client = TestClient(app)


def test_analyze_composition_empty():
    res = analyze_composition([])
    assert res["count"] == 0
    assert res["damage_label"] == "Pending"
    assert res["warnings"] == []


def test_analyze_composition_full_ad_and_low_engage():
    res = analyze_composition(["Jayce", "Viego", "Tristana", "Lucian", "Jinx"])
    codes = {w["code"] for w in res["warnings"]}
    assert res["damage_label"] == "AD-Heavy"
    assert "FULL_AD" in codes
    assert "LOW_ENGAGE" in codes
    assert "LOW_FRONTLINE" in codes


def test_analyze_composition_full_ap():
    res = analyze_composition(["Rumble", "Nidalee", "Viktor", "Syndra"])
    codes = {w["code"] for w in res["warnings"]}
    assert res["damage_label"] == "AP-Heavy"
    assert "FULL_AP" in codes


def test_analyze_composition_balanced_engage():
    res = analyze_composition(["Ornn", "Sejuani", "Orianna", "Kai'Sa", "Rell"])
    assert res["damage_label"] == "Balanced"
    assert res["engage"] >= 80
    assert res["frontline"] >= 80
    assert res["identity"] == "Hard Engage & Teamfight"
    assert not any(w["severity"] == "high" for w in res["warnings"])


def test_comp_matchup_edges():
    m = comp_matchup(
        ["Renekton", "Lee Sin", "LeBlanc", "Lucian", "Nautilus"],
        ["Ornn", "Sejuani", "Viktor", "Jinx", "Milio"],
    )
    assert m["blue"]["early"] > m["red"]["early"]
    assert m["red"]["late"] > m["blue"]["late"]
    assert any("early tempo" in e for e in m["edges"])
    assert any("scaling insurance" in e for e in m["edges"])


def test_api_v2_comp_heatmap_and_exports():
    teams = client.get("/api/teams").json()
    a, b = teams[0]["team_id"], teams[1]["team_id"]
    snap = client.post("/api/series", json={"team_a": a, "team_b": b, "best_of": 5, "mode": "hard"}).json()
    sid = snap["series"]["id"]

    assert "comp" in snap
    assert "heatmap" in snap
    assert len(snap["heatmap"]["rows"]) == 5

    # Run 6 bans + 4 picks so both sides have 2 picks
    champs = [c["name"] for c in client.get("/api/champions").json()[:10]]
    for c in champs:
        snap = client.post(f"/api/series/{sid}/action", json={"champion": c}).json()

    assert snap["comp"]["blue"]["count"] == 2
    assert snap["comp"]["red"]["count"] == 2

    # Markdown export
    md_resp = client.get(f"/api/series/{sid}/export?format=markdown")
    assert md_resp.status_code == 200
    assert "# Fearless Room Scouting Brief" in md_resp.text
    assert "## 2. Fearless Pool Depth & Role Pinch Alerts" in md_resp.text
    assert "## 3. Live Composition Diagnostics" in md_resp.text

    # JSON export
    js_resp = client.get(f"/api/series/{sid}/export?format=json")
    assert js_resp.status_code == 200
    payload = js_resp.json()
    assert payload["series"]["best_of"] == 5
    assert "pool_heatmap" in payload
    assert "composition" in payload


def test_fearless_pool_heatmap_risk_levels():
    from fearless.demo_data import generate_demo_dataset
    from fearless.store import Store
    from fearless.analysis.recommend import Analyzer

    store = Store(generate_demo_dataset(seed=7, n_series=30), source="synthetic demo data")
    an = Analyzer(store)
    teams = store.team_list()
    a, b = teams[0]["team_id"], teams[1]["team_id"]
    pa, pb = an.pools(a), an.pools(b)
    top_champs = [c["champion"] for c in pb[0]["champions"]]
    hm = fearless_pool_heatmap(store, a, b, pa, pb, set(), set(top_champs), set())
    top_row = next(r for r in hm["rows"] if r["role"] == "top")
    assert top_row["team_b"]["remaining_comfort"] == 0
    assert top_row["team_b"]["pinch_risk"] == "choked"
