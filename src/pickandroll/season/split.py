"""Where a set of moves' week value comes from (#550, docs/ADD_DROP.md, "The lineup with the
moves made"): the change in games played, and the better line per game.

The parts are read off the evaluator that gives the week's gain (:class:`moves.Evaluator`), on
two more teams beside mine without and with the moves. Each add is paired with the player whose
spot it takes. In one team the add keeps its own schedule and positions and plays as that player
(the per-game line, and the order by value that fills the slots); in the other it is the
reverse. Each part is its mean over the two orders, so the parts sum to the gain, and a swap of
two players on the same schedule in the same positions is all per game. An add that takes an open spot, or one a
held-slot move or a churn frees, replaces nobody's line: it is all games.

Display only: nothing that scores, recommends or queues a move reads it. No I/O.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

from . import moves as mv

WEEK = "week"


@dataclass(frozen=True)
class Split:
    """The week's gain of a set of moves and its two parts, which sum to it."""

    gain: float
    games: float
    per_game: float


def spots_taken(problem: mv.MoveProblem, moves: Sequence[mv.Move]) -> dict[int, int | None]:
    """Whose spot each add of ``moves`` takes: its drop's, or through a chain (a plan's step that
    drops an earlier step's add) the player of mine the chain began with; None for an add that
    takes an open spot, a held-slot move's or a churn's (``moves.needs_spot``)."""
    by_add = {m.add: m for m in moves}

    def first(add: int, seen: frozenset[int] = frozenset()) -> int | None:
        m = by_add[add]
        if mv.needs_spot(problem, m) or add in seen:
            return None
        return first(m.drop, seen | {add}) if m.drop in by_add else m.drop

    return {m.add: first(m.add) for m in moves}


def _follow(table: Mapping[int, Any] | None, pairs: Mapping[int, int]) -> Any:
    """``table`` with each add's entry its pair's, none where the pair has none."""
    if table is None:
        return None
    out = dict(table)
    for add, of in pairs.items():
        out.pop(add, None)
        if of in table:
            out[add] = table[of]
    return out


def _members(keys: frozenset[int], pairs: Mapping[int, int]) -> frozenset[int]:
    """The set ``keys`` with each add in it when its pair is."""
    return frozenset(keys - set(pairs)) | {a for a, of in pairs.items() if of in keys}


def _value(
    ev: mv.Evaluator,
    moves: Sequence[mv.Move],
    spots: Mapping[int, int | None],
    own_schedule: bool,
    own_line: bool,
) -> tuple[float, int]:
    """The week's value and my started games with ``moves`` made, each add on its own schedule
    and positions or those of the player whose spot it takes, and on its own line or that
    player's. An add that takes
    nobody's spot is there only with the schedules: it is a change in games alone."""
    p = ev.problem
    pairs = {a: of for a, of in spots.items() if of is not None}
    made = [m for m in moves if own_schedule or m.add in pairs]
    if own_schedule and own_line:
        return ev.value(WEEK, made), started(ev, made)
    changes: dict[str, Any] = {}
    fresh = False
    if not own_schedule:
        players = {**dict(p.candidates), **dict(p.roster), **dict(p.held)}
        changes["candidates"] = tuple(
            (k, replace(players[pairs[k]], yahoo_id=k) if k in pairs else x)
            for k, x in p.candidates
        )
        changes["returns"] = _follow(p.returns, pairs)
        changes["no_games"] = _members(p.no_games, pairs)
        # A player out until a day plays from it, not from the day the add would.
        made = [
            replace(m, day=max(mv.day_of(p, m), p.returns[pairs[m.add]]))
            if pairs[m.add] in p.returns
            else m
            for m in made
        ]
        touched = {*pairs, *pairs.values()}
        if any(s.games is not None and touched & set(s.games) for s in p.horizons[WEEK]):
            fresh = True
            changes["horizons"] = {
                **p.horizons,
                WEEK: tuple(replace(s, games=_follow(s.games, pairs)) for s in p.horizons[WEEK]),
            }
    if not own_line:
        changes["rates"] = _follow(p.rates, pairs)
        changes["value"] = _follow(p.value, pairs)
        changes["drop_value"] = _follow(p.drop_value, pairs)
        changes["season_value"] = _follow(p.season_value, pairs)
        changes["lifted"] = {k: x for k, x in p.lifted.items() if k not in pairs}
        changes["kept"] = _members(p.kept, pairs)
        # Whoever a return sends without the moves, it sends here too.
        by_player = {of: a for a, of in pairs.items()}
        changes["activation"] = {k: by_player.get(d, d) for k, d in p.activation.items()}
    other = mv.Evaluator(replace(p, **changes), None if fresh else ev)
    return other.value(WEEK, made), started(other, made)


def started(ev: mv.Evaluator, moves: Sequence[mv.Move]) -> int:
    """My started games over the week with ``moves`` made, as the week is valued."""
    return sum(x.started for w in ev.mine(WEEK, moves) for x in w.players.values())


def split(ev: mv.Evaluator, moves: Sequence[mv.Move]) -> Split:
    """The week's gain of ``moves`` (``ev.gain``) and how much of it is games and how much is per
    game. The swap itself, neither the schedule nor the line changed, can move the value too: it
    is games when it changes how many games I start (a player back from a held slot whom it lets
    stay), else per game (the spread over two players in place of one)."""
    moves = list(moves)
    base, after = ev.base[WEEK], ev.value(WEEK, moves)
    gain = after - base
    spots = spots_taken(ev.problem, moves)
    if all(of is None for of in spots.values()):
        return Split(gain, gain, 0.0)
    neither, count = _value(ev, moves, spots, False, False)
    schedules, _ = _value(ev, moves, spots, True, False)
    lines, _ = _value(ev, moves, spots, False, True)
    games = ((schedules - neither) + (after - lines)) / 2
    if count != started(ev, []):
        games += neither - base
    return Split(gain, games, gain - games)
