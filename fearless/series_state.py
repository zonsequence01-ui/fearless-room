"""Series draft state machine for Bo3 / Bo5 Fearless drafts."""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field

from fearless.fearless_rules import DRAFT_ORDER


@dataclass
class SeriesState:
    team_a: str  # our team id
    team_b: str  # opponent team id
    best_of: int = 5
    mode: str = "hard"
    # side of team_a in game 1; sides alternate each game
    a_side_game1: str = "blue"
    games: list[list[dict]] = field(default_factory=list)  # per game: actions
    current: int = 1
    redo: list[dict] = field(default_factory=list)
    notes: dict[str, str] = field(default_factory=dict)
    # Optional per-game side for team_a (pro teams can choose sides from game 2 on).
    side_overrides: dict[int, str] = field(default_factory=dict)
    id: str = field(default_factory=lambda: uuid.uuid4().hex[:10])

    def __post_init__(self):
        if not self.games:
            self.games = [[] for _ in range(self.best_of)]

    def side_of(self, team: str, game_number: int) -> str:
        if game_number in self.side_overrides:
            return self.side_overrides[game_number]
        a_blue = (self.a_side_game1 == "blue") == (game_number % 2 == 1)
        if team == self.team_a:
            return "blue" if a_blue else "red"
        return "red" if a_blue else "blue"

    def team_on_side(self, side: str, game_number: int) -> str:
        return self.team_a if self.side_of(self.team_a, game_number) == side else self.team_b

    def fearless_locked(self, game_number: int, team: str | None = None) -> dict[str, dict]:
        """champion -> {game, team_id} for champions locked by earlier games."""
        locked: dict[str, dict] = {}
        if self.mode == "off":
            return locked
        for gi in range(min(game_number - 1, len(self.games))):
            gn = gi + 1
            for a in self.games[gi]:
                if a["kind"] != "pick":
                    continue
                if self.mode == "soft" and team is not None and a["team_id"] != team:
                    continue
                locked.setdefault(a["champion"], {"game": gn, "team_id": a["team_id"]})
        return locked

    def game_used(self, game_number: int) -> set[str]:
        return {a["champion"] for a in self.games[game_number - 1]}

    def next_step(self, game_number: int) -> dict | None:
        acts = self.games[game_number - 1]
        i = len(acts)
        if i >= len(DRAFT_ORDER):
            return None
        side, kind = DRAFT_ORDER[i]
        return {"index": i + 1, "side": side, "kind": kind, "team_id": self.team_on_side(side, game_number)}

    def unavailable(self, game_number: int, team: str | None = None) -> dict[str, str]:
        out = {c: f"Fearless lock (Game {v['game']})" for c, v in self.fearless_locked(game_number, team).items()}
        for a in self.games[game_number - 1]:
            out[a["champion"]] = "Banned this game" if a["kind"] == "ban" else "Picked this game"
        return out

    def apply(self, champion: str, game_number: int | None = None) -> dict:
        gn = game_number or self.current
        step = self.next_step(gn)
        if step is None:
            raise ValueError(f"Game {gn} draft is already complete")
        if not champion:
            raise ValueError("No champion given")
        team = step["team_id"]
        blocked = self.unavailable(gn, team if step["kind"] == "pick" else None)
        # bans cannot target Fearless-locked champions either (they are already out)
        if champion in blocked:
            raise ValueError(f"{champion} is not available: {blocked[champion]}")
        action = {"seq": step["index"], "kind": step["kind"], "side": step["side"], "team_id": team, "champion": champion}
        self.games[gn - 1].append(action)
        self.redo.clear()
        return action

    def undo(self, game_number: int | None = None) -> dict | None:
        gn = game_number or self.current
        if not self.games[gn - 1]:
            return None
        a = self.games[gn - 1].pop()
        self.redo.append(a)
        return a

    def reset_game(self, game_number: int) -> None:
        self.games[game_number - 1] = []

    def picks(self, game_number: int, team: str) -> list[str]:
        return [a["champion"] for a in self.games[game_number - 1] if a["kind"] == "pick" and a["team_id"] == team]

    def bans(self, game_number: int) -> list[str]:
        return [a["champion"] for a in self.games[game_number - 1] if a["kind"] == "ban"]

    def to_dict(self) -> dict:
        return {
            "id": self.id, "team_a": self.team_a, "team_b": self.team_b, "best_of": self.best_of,
            "mode": self.mode, "a_side_game1": self.a_side_game1, "current": self.current,
            "games": self.games, "notes": self.notes,
                "side_overrides": {str(k): v for k, v in self.side_overrides.items()},
        }


SERIES: dict[str, SeriesState] = {}
