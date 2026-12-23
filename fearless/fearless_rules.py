"""Fearless Draft rules engine.

Full (Hard) Fearless: a champion picked by either team in an earlier game of the
series cannot be picked again for the rest of the series.
Soft Fearless: a team cannot pick a champion it picked itself earlier, but may
pick one the opponent picked.

Bans are per game and do not carry over. Fearless locks only come from picks.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class FearlessMode(str, Enum):
    HARD = "hard"
    SOFT = "soft"
    OFF = "off"


class Side(str, Enum):
    BLUE = "blue"
    RED = "red"


# Standard tournament draft order (20 actions): (side, "ban" | "pick").
DRAFT_ORDER: list[tuple[Side, str]] = [
    (Side.BLUE, "ban"), (Side.RED, "ban"), (Side.BLUE, "ban"), (Side.RED, "ban"),
    (Side.BLUE, "ban"), (Side.RED, "ban"),
    (Side.BLUE, "pick"), (Side.RED, "pick"), (Side.RED, "pick"), (Side.BLUE, "pick"),
    (Side.BLUE, "pick"), (Side.RED, "pick"),
    (Side.RED, "ban"), (Side.BLUE, "ban"), (Side.RED, "ban"), (Side.BLUE, "ban"),
    (Side.RED, "pick"), (Side.BLUE, "pick"), (Side.BLUE, "pick"), (Side.RED, "pick"),
]


@dataclass
class GameDraft:
    game_number: int
    blue_team: str
    red_team: str
    actions: list[tuple[Side, str, str]] = field(default_factory=list)  # (side, kind, champion)

    def picks_by_team(self) -> dict[str, set[str]]:
        out: dict[str, set[str]] = {self.blue_team: set(), self.red_team: set()}
        for side, kind, champ in self.actions:
            if kind == "pick":
                out[self.blue_team if side == Side.BLUE else self.red_team].add(champ)
        return out

    def bans(self) -> set[str]:
        return {c for _, kind, c in self.actions if kind == "ban"}


@dataclass
class Series:
    team_a: str
    team_b: str
    best_of: int = 5
    mode: FearlessMode = FearlessMode.HARD
    games: list[GameDraft] = field(default_factory=list)

    def locked_for(self, team: str, before_game: int) -> set[str]:
        """Champions this team may not pick in game `before_game` because of Fearless."""
        if self.mode == FearlessMode.OFF:
            return set()
        locked: set[str] = set()
        for g in self.games:
            if g.game_number >= before_game:
                continue
            picks = g.picks_by_team()
            if self.mode == FearlessMode.HARD:
                for s in picks.values():
                    locked |= s
            else:
                locked |= picks.get(team, set())
        return locked

    def unavailable(self, team: str, game_number: int, current: GameDraft | None = None) -> set[str]:
        """Fearless locks plus bans and picks already made in the current game."""
        out = set(self.locked_for(team, game_number))
        if current is not None:
            out |= current.bans()
            for s in current.picks_by_team().values():
                out |= s
        return out

    def validate_game(self, game: GameDraft) -> list[str]:
        """Return rule violations found in a recorded game draft."""
        problems: list[str] = []
        seen: set[str] = set()
        for side, kind, champ in game.actions:
            team = game.blue_team if side == Side.BLUE else game.red_team
            if champ in seen:
                problems.append(f"G{game.game_number}: {champ} used twice in the same draft")
            if kind == "pick" and champ in self.locked_for(team, game.game_number):
                problems.append(f"G{game.game_number}: {team} picked Fearless-locked {champ}")
            seen.add(champ)
        return problems
