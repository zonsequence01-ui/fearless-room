import pytest
from fastapi.testclient import TestClient

from fearless.analysis.shift import late_series_shift
from fearless.api.app import app
from fearless.store import Store


def game(number, pick, ban, opponent_pick="Other", role="mid"):
    return {
        "game_number": number,
        "teams": [
            {"team_id": "A", "name": "A", "players": [
                {"player_id": "a", "player": "a", "role": role, "champion": pick}]},
            {"team_id": "B", "name": "B", "players": [
                {"player_id": "b", "player": "b", "role": "top", "champion": opponent_pick}]},
        ],
        "draft": [
            {"seq": 1, "kind": "ban", "team_id": "A", "champion": ban},
            {"seq": 7, "kind": "pick", "team_id": "A", "champion": pick},
            {"seq": 8, "kind": "pick", "team_id": "B", "champion": opponent_pick},
            {"seq": 13, "kind": "ban", "team_id": "A", "champion": "SecondPhase"},
        ],
    }


def fixture_store():
    series = []
    for i in range(4):
        # The opponent takes the team's usual mid champion before Game 3 in one series.
        first = game(1, "Usual" if i < 3 else "Else", "Old", "Usual" if i == 3 else "Other")
        games = [first, game(2, "Interim", "Middle"), game(3, "Pivot", "New")]
        if i == 0:
            games.append(game(4, "Pivot", "New"))
        series.append({"series_id": str(i), "rules": {"fearless": "hard" if i < 2 else "off"}, "games": games})
    series.append({"series_id": "unmatched", "rules": {"fearless": "soft"}, "games": [game(1, "Unmatched", "Unmatched")]})
    series.append({"series_id": "missing-first", "games": [game(3, "Orphan", "Orphan")]})
    return Store({"series": series}, "demo")


def test_pick_changes_are_split_and_capped_independently_and_bans_are_capped():
    series = []
    for i in range(6):
        first = game(1, "Base", "Old")
        later = game(3, "Pivot", "New")
        for g, prefix in ((first, "Down"), (later, "Up")):
            g["draft"] = [
                {"seq": 7, "kind": "pick", "team_id": "A", "champion": f"{prefix}{name}"}
                for name, count in zip("ABCDE", (6, 5, 4, 3, 3)) if i < count
            ] + [
                {"seq": 1, "kind": "ban", "team_id": "A", "champion": f"{prefix}Ban{name}"}
                for name, count in zip("ABCDE", (6, 5, 4, 3, 3)) if i < count
            ] + [{"seq": 8, "kind": "pick", "team_id": "A", "champion": "Unchanged"}]
        series.append({"series_id": str(i), "games": [first, later]})
    result = late_series_shift(Store({"series": series}, "demo"), "A")
    assert "retention" not in result and "picks" not in result
    assert [r["champion"] for r in result["picks_positive"]] == ["UpA", "UpB", "UpC", "UpD"]
    assert [r["champion"] for r in result["picks_negative"]] == ["DownA", "DownB", "DownC"]
    assert [r["delta_pp"] for r in result["picks_positive"]] == pytest.approx([100, 500 / 6, 400 / 6, 50])
    assert [r["delta_pp"] for r in result["picks_negative"]] == pytest.approx([-100, -500 / 6, -400 / 6])
    assert [r["champion"] for r in result["bans_phase_1"]] == ["DownBanA", "UpBanA", "DownBanB", "UpBanB"]


def test_pivots_cover_all_series_and_games_and_limit_replacements():
    series = [{"series_id": "matched", "rules": {"fearless": "soft"}, "games": [
        game(1, "Old", "Old", "Usual"),
        game(2, "Alpha", "Old"),
        game(3, "Usual", "Old"),
        game(4, "Beta", "Old"),
    ]}]
    series.extend({"series_id": f"history{i}", "rules": {"fearless": "off"},
                   "games": [game(1, "Usual", "Old")]} for i in range(4))
    series.append({"series_id": "unmatched", "rules": {"fearless": "hard"}, "games": [
        game(1, "Old", "Old", "Usual"), game(2, "Gamma", "Old"),
    ]})
    store = Store({"series": series}, "demo")
    result = late_series_shift(store, "A", "5")
    assert result["sample"]["series"] == 0 and result["reason"]
    assert result["pivot_sample"] == {"series": 2, "games": 4, "low_sample": True,
                                      "rules": {"hard": 1, "soft": 1, "off": 0, "unknown": 0},
                                      "rules_summary": "Draft rules: hard Fearless 1, soft Fearless 1."}
    assert result["role_pivots"] == [{
        "role": "mid", "from": "Usual", "n": 4, "low_sample": True,
        "replacements": [{"champion": champ, "count": 1, "rate": 0.25}
                         for champ in ("Alpha", "Beta", "Gamma")],
    }]
    assert late_series_shift(store, "A", "3")["role_pivots"] == result["role_pivots"]


def test_pivot_sample_counts_each_game_and_series_once_across_roles():
    series = []
    for i in range(3):
        first = game(1, "UsualMid", "Old")
        second = game(2, "ZNewMid", "New")
        for g, champ in ((first, "UsualTop"), (second, "ZNewTop")):
            g["teams"][0]["players"].append({"player_id": "top", "player": "top", "role": "top", "champion": champ})
            g["draft"].append({"seq": 9, "kind": "pick", "team_id": "A", "champion": champ})
        series.append({"series_id": str(i), "rules": {"fearless": "hard"}, "games": [first, second]})
    result = late_series_shift(Store({"series": series}, "demo"), "A")
    assert result["pivot_sample"] == {"series": 3, "games": 3, "low_sample": True,
                                      "rules": {"hard": 3, "soft": 0, "off": 0, "unknown": 0},
                                      "rules_summary": "Hard Fearless in all 3 series."}
    assert [(row["role"], row["from"], row["n"]) for row in result["role_pivots"]] == [
        ("top", "UsualTop", 3), ("mid", "UsualMid", 3)]


def test_role_pivots_include_all_qualifying_roles_by_sample_then_role_order():
    roles = ("top", "jungle", "mid", "bottom", "support")
    series = []
    for i in range(4):
        first, later = game(1, "Base", "Old"), game(2, "New", "Old")
        for g, prefix in ((first, "Usual"), (later, "New")):
            g["teams"][0]["players"] = [
                {"player_id": role, "player": role, "role": role, "champion": prefix + role}
                for role in roles if not (g is later and role == "top" and i == 3)
            ]
            g["draft"] = [{"seq": 7, "kind": "pick", "team_id": "A", "champion": p["champion"]}
                          for p in g["teams"][0]["players"]]
        series.append({"series_id": str(i), "games": [first, later]})
    history = game(1, "Base", "Old")
    history["teams"][0]["players"] = [
        {"player_id": role, "player": role, "role": role, "champion": "Usual" + role}
        for role in roles
    ]
    series.append({"series_id": "history", "games": [history]})
    result = late_series_shift(Store({"series": series}, "demo"), "A")
    assert [(r["role"], r["n"]) for r in result["role_pivots"]] == [
        ("jungle", 4), ("mid", 4), ("bottom", 4), ("support", 4), ("top", 3)]
    assert result["pivot_sample"]["games"] == 4
    assert result["pivot_sample"]["rules_summary"] == "Draft rules unknown for all 4 series."


def test_matched_comparison_threshold_rates():
    result = late_series_shift(fixture_store(), "A")
    assert result["sample"] == {"series": 4, "game1_games": 4, "later_games": 5, "low_sample": True,
                                "rules": {"hard": 2, "soft": 0, "off": 2, "unknown": 0},
                                "rules_summary": "Draft rules: hard Fearless 2, off 2."}
    picks = {r["champion"]: r for group in (result["picks_positive"], result["picks_negative"]) for r in group}
    assert picks["Usual"] == {"champion": "Usual", "game1_count": 3, "game1_rate": 0.75,
                              "later_count": 0, "later_rate": 0, "delta_pp": -75.0}
    assert picks["Pivot"]["later_count"] == 5 and picks["Pivot"]["delta_pp"] == 100
    assert "Else" not in picks and "Unmatched" not in picks and "Orphan" not in picks
    assert {r["champion"] for r in result["bans_phase_1"]} == {"Old", "New"}
    assert result["role_pivots"] == []
    assert result["pivot_sample"] == {"series": 1, "games": 1, "low_sample": True,
                                      "rules": {"hard": 1, "soft": 0, "off": 0, "unknown": 0},
                                      "rules_summary": "Hard Fearless in all 1 series."}


def test_individual_game_rules_and_no_matches():
    store = fixture_store()
    result = late_series_shift(store, "A", "4")
    assert result["sample"]["series"] == 1
    assert result["sample"]["rules"] == {"hard": 1, "soft": 0, "off": 0, "unknown": 0}
    assert result["picks_positive"] == [] and result["picks_negative"] == [] and result["role_pivots"] == []
    assert result["sample"]["low_sample"]
    empty = late_series_shift(store, "A", "5")
    assert empty["sample"]["series"] == 0
    assert "retention" not in empty and empty["reason"]
    assert empty["sample"]["rules_summary"] == "Draft rules unknown."
    with pytest.raises(ValueError):
        late_series_shift(store, "A", "1")
    with pytest.raises(ValueError):
        late_series_shift(store, "A", "2")


def test_unknown_rules_and_missing_roles_do_not_create_pivots():
    store = fixture_store()
    store.series_by_id["0"].pop("rules")
    for g in store.team_games["A"]:
        if g["game_number"] == 3:
            g["by_id"]["A"]["players"][0]["role"] = None
    result = late_series_shift(store, "A", "3")
    assert result["sample"]["rules"]["unknown"] == 1
    assert result["role_pivots"] == []


def test_pivots_require_recorded_prior_picks_not_bans_or_current_picks():
    series = []
    for i in range(5):
        first = game(1, "Usual", "Old")
        if i >= 3:
            first["draft"] = [{"seq": 1, "kind": "ban", "team_id": "B", "champion": "Usual"}]
        elif i == 2:
            first["draft"] = [{"seq": 7, "kind": "pick", "team_id": "B", "champion": "Usual"}]
        second = game(2, "Pivot", "New", "Usual" if i >= 3 else "Other")
        series.append({"series_id": str(i), "games": [first, second]})
    series.append({"series_id": "history", "games": [game(1, "Usual", "Old")]})
    result = late_series_shift(Store({"series": series}, "demo"), "A", "3")
    assert result["pivot_sample"]["rules"]["unknown"] == 3
    assert result["pivot_sample"]["games"] == 3
    assert result["role_pivots"] == [{
        "role": "mid", "from": "Usual", "n": 3, "low_sample": True,
        "replacements": [{"champion": "Pivot", "count": 3, "rate": 1.0}],
    }]


def test_unchanged_picks_are_not_reported_as_changes():
    series = []
    for i in range(3):
        first = game(1, "Base", "Old")
        later = game(3, "Pivot", "New")
        first["draft"] = [{"seq": 7 + j, "kind": "pick", "team_id": "A", "champion": c}
                          for j, c in enumerate("GFEDCBA")]
        later["draft"] = [{"seq": 7 + j, "kind": "pick", "team_id": "A", "champion": c}
                          for j, c in enumerate("HGFEDCB")]
        series.append({"series_id": str(i), "games": [first, later]})
    result = late_series_shift(Store({"series": series}, "demo"), "A")
    assert [r["champion"] for r in result["picks_positive"]] == ["H"]
    assert [r["champion"] for r in result["picks_negative"]] == ["A"]


def test_ambiguous_roles_are_not_counted_as_multiple_games():
    store = fixture_store()
    for g in store.team_games["A"]:
        if g["game_number"] == 3:
            g["by_id"]["A"]["players"].append({"player_id": "sub", "player": "sub", "role": "mid", "champion": "Pivot"})
    result = late_series_shift(store, "A", "3")
    assert result["role_pivots"] == []


def test_api_validation_and_contract(monkeypatch):
    monkeypatch.setattr("fearless.api.app.load_store", fixture_store)
    client = TestClient(app)
    assert client.get("/api/team/missing/shift").status_code == 404
    assert client.get("/api/team/A/shift?game=1").status_code == 422
    assert client.get("/api/team/A/shift?game=2").status_code == 422
    result = client.get("/api/team/A/shift?game=3")
    assert result.status_code == 200 and result.json() == late_series_shift(fixture_store(), "A", "3")
    assert result.json()["sample"]["later_games"] == 4
