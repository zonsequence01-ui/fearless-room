import pytest

from fearless.series_state import SeriesState

CHAMPS = ["Aatrox", "Ahri", "Akali", "Alistar", "Ambessa", "Amumu", "Anivia", "Annie", "Aphelios", "Ashe",
          "Azir", "Bard", "Belveth", "Blitzcrank", "Brand", "Braum", "Caitlyn", "Camille", "Cassiopeia", "ChoGath"]


def play_full_game(ss, gn, offset=0):
    ss.current = gn
    for i in range(20):
        ss.apply(CHAMPS[(i + offset) % len(CHAMPS)] if (i + offset) < len(CHAMPS) else f"X{i}", gn)


def test_sides_alternate_between_games():
    ss = SeriesState("A", "B", 5, "hard", "blue")
    assert ss.side_of("A", 1) == "blue"
    assert ss.side_of("A", 2) == "red"
    assert ss.side_of("B", 2) == "blue"


def test_actions_follow_standard_order_and_teams():
    ss = SeriesState("A", "B")
    a = ss.apply("Ahri")
    assert a["kind"] == "ban" and a["team_id"] == "A"
    b = ss.apply("Vi")
    assert b["team_id"] == "B"


def test_duplicate_in_game_rejected():
    ss = SeriesState("A", "B")
    ss.apply("Ahri")
    with pytest.raises(ValueError):
        ss.apply("Ahri")


def test_fearless_locks_carry_to_next_game_for_both_teams():
    ss = SeriesState("A", "B")
    for c in CHAMPS:
        ss.apply(c)
    locks = ss.fearless_locked(2)
    picks = {x["champion"] for x in ss.games[0] if x["kind"] == "pick"}
    assert set(locks) == picks and len(picks) == 10
    ss.current = 2
    first_locked = sorted(picks)[0]
    with pytest.raises(ValueError):
        ss.apply(first_locked, 2)


def test_bans_do_not_lock_next_game():
    ss = SeriesState("A", "B")
    for c in CHAMPS:
        ss.apply(c)
    bans = {x["champion"] for x in ss.games[0] if x["kind"] == "ban"}
    assert not (bans & set(ss.fearless_locked(2)))


def test_soft_fearless_only_locks_own_picks():
    ss = SeriesState("A", "B", mode="soft")
    for c in CHAMPS:
        ss.apply(c)
    a_picks = {x["champion"] for x in ss.games[0] if x["kind"] == "pick" and x["team_id"] == "A"}
    assert set(ss.fearless_locked(2, "A")) == a_picks


def test_undo_restores_availability():
    ss = SeriesState("A", "B")
    ss.apply("Ahri")
    ss.undo()
    assert "Ahri" not in ss.unavailable(1)
    assert ss.next_step(1)["index"] == 1


def test_game_cannot_exceed_20_actions():
    ss = SeriesState("A", "B")
    for c in CHAMPS:
        ss.apply(c)
    with pytest.raises(ValueError):
        ss.apply("Zed")
