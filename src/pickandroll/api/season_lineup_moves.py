"""The Lineup view with moves made (#550, docs/ADD_DROP.md, "The lineup with the moves made"):
``GET /seasons/{league}/lineup/moves``, this week's lineup before and after a set of moves, my
started games with each, and how much of the set's week gain is games and how much is per game.

It reads the solve already made. The sets offered are that solve's: the three weeks', the
week's, the week plan the queue takes, and each of their moves on its own; or the one move the
page names. Both lineups are the Lineup view's own (``season_lineup.recommended``) on the roster
the moves are valued on, my pending claims made and my held players back on their day, so what
differs between them is the moves' alone. The gain and its parts are the move model's
(``season.split``), whose starters rank by value.

Kept apart from ``season_lineup.payload``, which the executor, the digest and the pre-tip run
read: nothing here is a lineup to set, and nothing here writes.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from datetime import date
from typing import Any

from ..season import Player, Season
from ..season import lineup as lu
from ..season import moves as mv
from ..season import split as sp
from ..season import weekly as wk
from . import season_lineup as sl
from . import season_moves as sm
from .season_moves import Built

#: The sets of a solve, the one acted on first: the private league's moves that pass the queue's
#: checks (#494), the week plan the queue takes in place of the three weeks' set, that set, and
#: the week's.
SUGGESTED, PLAN, THREE, WEEK = "suggested", "plan", "three", "week"
#: One move on its own.
MOVE = "move"

Moves = tuple[mv.Move, ...]


def _moves(rows: Iterable[Mapping[str, Any]], problem: mv.MoveProblem) -> Moves:
    """A payload's rows as moves, each dated only when its day is not its add's own: a set's
    moves are then the ones the solve valued."""
    out = []
    for r in rows:
        add, day = int(r["add"]), date.fromisoformat(r["from"])
        drop = None if r.get("drop") is None else int(r["drop"])
        out.append(mv.Move(add, drop, None if problem.effective.get(add) == day else day))
    return tuple(out)


def sets_of(built: Built, solved: Mapping[str, Any]) -> list[tuple[list[str], Moves]]:
    """The sets of the solve's answer ``solved`` to show, each with what it is: the same set
    found twice is listed once, under both names, and a move alone only when no set is that move
    alone."""
    p = built.problem
    wp = solved.get("week_plans") or {}
    queued = wp.get("queue")
    passing = [x for x in (solved.get("checks") or {}).get("moves") or [] if x["passes"]]
    mine = {k for k, _ in (*p.roster, *p.held)}
    named = [
        (SUGGESTED, passing),
        (PLAN, wp["plans"][queued]["steps"] if queued is not None else []),
        (THREE, solved["recommended"]["three"]["moves"]),
        (WEEK, solved["recommended"]["week"]["moves"]),
    ]
    found: dict[frozenset[mv.Move], tuple[list[str], Moves]] = {}
    for name, rows in named:
        moves = _moves(rows, p)
        held = mine | {m.add for m in moves}
        # Part of a set (the moves that pass) can miss a step it rests on: no lineup then.
        fits = mv.feasible(p, moves) and all(m.drop is None or m.drop in held for m in moves)
        if moves and (name != SUGGESTED or fits):
            found.setdefault(frozenset(moves), ([], moves))[0].append(name)
    for _, moves in list(found.values()):
        for m in moves:
            # A plan's step that drops an earlier step's add is no move on its own.
            if m.drop is None or m.drop in mine:
                found.setdefault(frozenset([m]), ([MOVE], (m,)))
    return list(found.values())


def payload(
    built: Built,
    season: Season,
    today: date,
    sets: Sequence[tuple[Sequence[str], Moves]],
    begun: Collection[str] = (),
) -> dict[str, Any] | None:
    """This week with each of ``sets`` made, or None without a week or a team of mine. ``begun``
    are the teams whose game today began (``season_lineup.begun_teams``)."""
    p = built.problem
    s = season.settings
    if s.my_team_id is None or season.calendar is None:
        return None
    number = built.horizons["week"]["weeks"][0]
    week = next((w for w in season.calendar.weeks if w.number == number), None)
    if week is None:
        return None
    span = p.horizons["week"][0]
    first = sl.first_change(p, s, today)
    ev = mv.Evaluator(p)
    past = _past(season, [d for d in week.days() if d < first], today, p)
    before = _Lineup(built, season, ev, (), today, span, first, begun)
    options = [
        _option(
            built,
            ev,
            kinds,
            moves,
            before,
            past,
            _Lineup(built, season, ev, moves, today, span, first, begun),
        )
        for kinds, moves in sets
    ]
    # Yahoo's roster too: a pending claim's drop is off the moves' already.
    read = built.as_read
    players = {**past.players, **dict(read.held), **dict(read.roster)}
    players |= {**dict(p.held), **dict(p.roster)}
    players |= {m.add: dict(p.candidates)[m.add] for _, moves in sets for m in moves}
    return {
        "week": number,
        "start": week.start.isoformat(),
        "end": week.end.isoformat(),
        "first": first.isoformat(),
        "system": built.system,
        "measure": mv.measure_of(p),
        "slots": list(p.slots),
        "unread": [d.isoformat() for d in past.unread],
        # Made on both sides: the claims waiting on Yahoo's run and the user's picks.
        "pending": [
            {"add": c.add, "drop": c.drop, "from": c.day.isoformat()} for c in built.pending
        ]
        + [sm._move(f.move, sm.picked(built).problem) for f in built.picks],
        "back": before.back,
        "options": options,
        "players": {str(k): sl._player(x) for k, x in sorted(players.items())},
    }


class _Past:
    """The week's days before a change counts: Yahoo's lineup as read, and the games it started,
    as the Lineup view counts them."""

    def __init__(self) -> None:
        self.days: dict[date, list[tuple[str, int]] | None] = {}
        self.playing: dict[date, set[int]] = {}
        self.started: dict[date, list[int]] = {}
        self.players: dict[int, Player] = {}

    @property
    def unread(self) -> list[date]:
        return [d for d, spots in self.days.items() if spots is None]


def _past(season: Season, days: Sequence[date], today: date, p: mv.MoveProblem) -> _Past:
    out = _Past()
    reads = sl.yahoo_reads(season, season.settings.my_team_id, today)
    for day in days:
        read = reads.get(day)
        if read is None:
            out.days[day], out.playing[day], out.started[day] = None, set(), []
            continue
        spots = [sp for sp in read[0] if sp.slot not in mv.HELD]
        out.players |= {sp.player.yahoo_id: sp.player for sp in spots}
        out.days[day] = [(sp.slot, sp.player.yahoo_id) for sp in spots]
        out.playing[day] = {
            sp.player.yahoo_id
            for sp in spots
            if wk.game_days(sp.player.nba_team, [day], p.schedule)
        }
        out.started[day] = [
            k
            for slot, k in out.days[day]
            if slot.upper() not in wk.NOT_STARTING and k in out.playing[day]
        ]
    return out


class _Lineup:
    """The rest of the week's lineup with ``moves`` made."""

    def __init__(
        self,
        built: Built,
        season: Season,
        ev: mv.Evaluator,
        moves: Moves,
        today: date,
        span: mv.WeekSpan,
        first: date,
        begun: Collection[str],
    ) -> None:
        p = ev.problem
        members, available, gone = ev.roster_with("week", moves)
        roster = sl.Roster(p, members, available, gone, mv.rates_with(p, moves))
        self.positions = {k: x.positions for k, x in members}
        self.days = [d for d in span.days if d >= first]
        playing = roster.playing(span)
        self.playing = {k: {d for d in on if d >= first} for k, on in playing.items()}
        rec = sl.recommended(built, season, today, span, first, begun, roster)
        self.slots, self.sits = rec.days, rec.sits
        self.one_win = season.settings.one_win
        self.back = sm.comebacks_rows(mv.comebacks(p, "week", moves))
        self.held = [{"player": k, "slot": slot} for k, slot in mv.held_used(p, moves)]

    def started(self, day: date) -> list[int]:
        return [k for k in self.slots.get(day, {}) if day in self.playing.get(k, ())]

    def bench(self, day: date) -> list[int]:
        """Whoever plays that day and does not start."""
        on = self.slots.get(day, {})
        return sorted(k for k, days in self.playing.items() if day in days and k not in on)


def _option(
    built: Built,
    ev: mv.Evaluator,
    kinds: Sequence[str],
    moves: Moves,
    before: _Lineup,
    past: _Past,
    after: _Lineup,
) -> dict[str, Any]:
    p = ev.problem
    adds = {m.add for m in moves}
    days: list[dict[str, Any]] = []
    for day, spots in past.days.items():
        n = None if spots is None else len(past.started[day])
        days.append(
            {
                "date": day.isoformat(),
                "past": True,
                "cells": None if spots is None else _read_cells(spots, p.slots),
                "out": [],
                "bench": sorted(past.playing[day] - set(past.started[day])),
                "sits": None,
                "games": {"before": n, "after": n},
            }
        )
    for day in after.days:
        was, now = before.slots.get(day, {}), after.slots.get(day, {})
        gone = [k for k in before.started(day) if k not in now]
        days.append(
            {
                "date": day.isoformat(),
                "past": False,
                "cells": cells(was, now, p.slots, {**before.positions, **after.positions}, adds),
                # Who started that day before the moves and does not after: gone, or benched.
                "out": gone,
                "bench": after.bench(day),
                "sits": sl._sits(after.sits.get(day), after.one_win),
                "games": {"before": len(before.started(day)), "after": len(after.started(day))},
            }
        )
    played = sum(len(x) for x in past.started.values())
    rest = {
        "before": sum(len(before.started(d)) for d in before.days),
        "after": sum(len(after.started(d)) for d in after.days),
    }
    parts = sp.split(ev, moves)
    gain, games = sm._r(parts.gain), sm._r(parts.games)
    return {
        "sets": list(kinds),
        "moves": [{**sm._move(m, p), **_basis(p, moves, m)} for m in moves],
        "held": after.held,
        "back": after.back,
        "days": days,
        "games": {
            "played": played,
            "rest": rest,
            "week": {k: played + n for k, n in rest.items()},
            # Every game my active players have, started or not.
            "scheduled": {
                k: sum(len(on) for on in (*past.playing.values(), *x.playing.values()))
                for k, x in (("before", before), ("after", after))
            },
        },
        "players": _players(before, after, past),
        # The parts sum to the gain as shown.
        "split": {"gain": gain, "games": games, "per_game": round(gain - games, 3)},
    }


def _basis(p: mv.MoveProblem, moves: Moves, m: mv.Move) -> dict[str, Any]:
    held = sm.held_by_add(p, moves).get(m.add) if mv.needs_spot(p, m) else None
    return {"held": held, "held_drop": sm.held_drop(p, m)}


def _read_cells(spots: Sequence[tuple[str, int]], slots: Sequence[str]) -> list[dict[str, Any]]:
    """Yahoo's starters as read in the league's slots, those of a kind in turn."""
    left = list(spots)
    out = []
    for slot in slots:
        i = next((i for i, (x, _) in enumerate(left) if x.upper() == slot.upper()), None)
        out.append({"slot": slot, "player": None if i is None else left.pop(i)[1], "change": None})
    return out


def cells(
    was: Mapping[int, str],
    now: Mapping[int, str],
    slots: Sequence[str],
    positions: Mapping[int, Sequence[str]],
    adds: Collection[int] = (),
) -> list[dict[str, Any]]:
    """A day's starters after the moves (``now``, each one's slot) in the league's slots, with
    what changed from the starters before (``was``): ``add`` for an added player, ``start`` for
    one who did not start, ``slot`` for one who moved. The starters are ``now``'s; as many as can
    keep the slot they had, so that a cell is marked for the moves and not for a slot order."""
    row = lu.by_slot(was, slots)
    # Placed anew with the fewest slot changes (``lineup.target_lineup``).
    spots = [(slot, k, positions.get(k, ())) for k, slot in was.items()]
    spots += [(lu.BENCH, k, positions.get(k, ())) for k in now if k not in was]
    placed = lu.target_lineup(
        spots, [k for k in now if k not in was], [k for k in was if k not in now], slots
    )
    at = {k: placed[k] for k in now} if placed is not None else dict(now)
    out: list[int | None] = [k if k is not None and at.get(k) == slot else None for slot, k in row]
    left = [k for k in at if k not in out]
    for i, slot in enumerate(slots):
        if out[i] is None:
            k = next((k for k in left if at[k] == slot), None)
            if k is not None:
                left.remove(k)
                out[i] = k

    def change(k: int | None) -> str | None:
        if k is None:
            return None
        if k in adds:
            return "add"
        if k not in was:
            return "start"
        return None if was[k] == at[k] else "slot"

    return [
        {"slot": slot, "player": k, "change": change(k), "was": row[i][1]}
        for i, (slot, k) in enumerate(zip(slots, out, strict=True))
    ]


def _players(before: _Lineup, after: _Lineup, past: _Past) -> list[dict[str, Any]]:
    """Whoever's games change over the week: started and scheduled, before and after, the days
    already played counted on both sides."""

    def count(x: _Lineup, k: int) -> dict[str, int]:
        started = sum(k in x.started(d) for d in x.days) + sum(
            k in on for on in past.started.values()
        )
        games = len(x.playing.get(k, ())) + sum(k in on for on in past.playing.values())
        return {"started": started, "games": games}

    rows = []
    for k in sorted({*before.playing, *after.playing}):
        a, b = count(before, k), count(after, k)
        if a != b:
            rows.append({"player": k, "before": a, "after": b})
    # The most gained first, the most lost last.
    return sorted(rows, key=lambda r: r["before"]["started"] - r["after"]["started"])
