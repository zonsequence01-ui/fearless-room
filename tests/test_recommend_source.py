import pytest

from fearless.analysis.recommend import Analyzer
from fearless.series_state import SeriesState
from fearless.store import Store


@pytest.mark.parametrize("source,label", [("demo", "demo"), ("synthetic demo (live web)", "demo"), ("grid", "pro")])
def test_suggestion_reasons_name_the_data_source(source, label):
    teams = [
        {"team_id": "A", "name": "A", "side": "blue", "won": True,
         "players": [{"player_id": "a", "player": "A", "role": "mid", "champion": "Alpha"}]},
        {"team_id": "B", "name": "B", "side": "red", "won": False,
         "players": [{"player_id": "b", "player": "B", "role": "mid", "champion": "Bravo"}]},
    ]
    draft = [{"team_id": team, "kind": "pick", "champion": champion, "seq": i + 7}
             for i, (team, champion) in enumerate((("A", "Alpha"), ("B", "Bravo")))]
    store = Store({"series": [{"series_id": str(i), "games": [{"game_number": 1, "teams": teams, "draft": draft}]}
                              for i in range(5)]}, source)
    analyzer = Analyzer(store)
    ss = SeriesState("A", "B")
    ban_reasons = [r for card in analyzer.suggest(ss, 1)["cards"] for r in card["reasons"]]
    assert f"Contested in 5 of 5 {label} games" in ban_reasons

    ss.games[0] = [{"team_id": "A", "kind": "ban", "champion": f"Ban{i}"} for i in range(6)]
    ss.games[0].append({"team_id": "A", "kind": "pick", "champion": "Bravo"})
    pick_reasons = [r for card in analyzer.suggest(ss, 1)["cards"] for r in card["reasons"]]
    assert f"vs Bravo (mid): 5–0 in 5 {label} games" in pick_reasons
    assert f"Contested in 5 of 5 {label} games" in pick_reasons
