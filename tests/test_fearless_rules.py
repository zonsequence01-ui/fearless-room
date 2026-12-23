from fearless.fearless_rules import FearlessMode, GameDraft, Series, Side, DRAFT_ORDER


def game(n, blue_picks, red_picks, bans=()):
    g = GameDraft(n, "A", "B")
    for c in bans:
        g.actions.append((Side.BLUE, "ban", c))
    for c in blue_picks:
        g.actions.append((Side.BLUE, "pick", c))
    for c in red_picks:
        g.actions.append((Side.RED, "pick", c))
    return g


def test_draft_order_has_20_actions_and_10_picks():
    assert len(DRAFT_ORDER) == 20
    assert sum(1 for _, k in DRAFT_ORDER if k == "pick") == 10
    assert sum(1 for _, k in DRAFT_ORDER if k == "ban") == 10


def test_hard_fearless_locks_both_teams_picks():
    s = Series("A", "B")
    s.games.append(game(1, ["Ahri", "Vi"], ["Orianna", "Sejuani"]))
    assert s.locked_for("A", 2) == {"Ahri", "Vi", "Orianna", "Sejuani"}
    assert s.locked_for("B", 2) == {"Ahri", "Vi", "Orianna", "Sejuani"}


def test_soft_fearless_locks_only_own_picks():
    s = Series("A", "B", mode=FearlessMode.SOFT)
    s.games.append(game(1, ["Ahri"], ["Orianna"]))
    assert s.locked_for("A", 2) == {"Ahri"}
    assert s.locked_for("B", 2) == {"Orianna"}


def test_bans_do_not_carry_over():
    s = Series("A", "B")
    s.games.append(game(1, ["Ahri"], ["Orianna"], bans=["Azir"]))
    assert "Azir" not in s.locked_for("A", 2)


def test_validate_flags_locked_pick():
    s = Series("A", "B")
    s.games.append(game(1, ["Ahri"], ["Orianna"]))
    bad = game(2, ["Ahri"], ["Syndra"])
    s.games.append(bad)
    assert any("Fearless-locked Ahri" in p for p in s.validate_game(bad))
