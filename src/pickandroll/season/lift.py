"""The breakout flag's lift (#435): a flagged player's line lifted toward the minutes played now.

The user ruled on 2026-11-19 that the moves take chances on players who may outplay their
projections. A flagged available player (``season.flags``) is valued, on a move that drops one of
my marginal players or nobody, on a line lifted by the flag:

- The player's minutes move toward the recent minutes by the level's weight:
  ``M' = projected + w[level] x (recent - projected)``, where ``recent`` is the 7-day window's
  minutes a game when it has at least :data:`RECENT_GAMES` games, else the 14-day window's (the
  master's review: the smaller of the two lags exactly the role changes the lift is for). The
  factor is ``M' / projected``, never below 1: a flag never lowers a line.
- When the surge signal spoke, the factor is at least ``1 + floor[level]``, so the market alone
  lifts even with no minutes gain.
- The lifted line is the line times the factor, stat by stat (a per-minute line at ``M'``):
  makes and attempts scale alike, so the percentages are unchanged.

Which moves the lift applies to is the move model's (``season.moves``, ``MoveProblem.lifted`` and
``MoveProblem.marginal``). The knobs (:data:`KNOBS`) are the code's first guesses
(:data:`DEFAULTS`), which the knob file may set per league; all of them 0 lift nothing.

A player of mine gets the same lift where a drop is weighed over the season (#547, the user's
ruling of 2026-12-21, :func:`holds`): the add's formula and windows under one knob of its own,
:data:`HOLD`, with no level and no floor, since a rostered player has no adds surge to read. It is
kept apart from :data:`KNOBS`, so the add's lift and its record are as before. Pure: no I/O."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from . import flags as fl

#: Each flag level's knob suffix.
LEVEL_KEYS: Mapping[str, str] = {"watch": "watch", "add": "add", "must-add": "must_add"}
#: The lift's knobs: each level's weight on the minutes gain, each level's floor on a surge, and
#: how many of my players are marginal (the lowest by the keep rule's value, the kept excluded).
WEIGHTS = tuple(f"lift_weight_{k}" for k in LEVEL_KEYS.values())
FLOORS = tuple(f"lift_floor_{k}" for k in LEVEL_KEYS.values())
MARGINAL = "lift_marginal"
KNOBS = (*WEIGHTS, *FLOORS, MARGINAL)
#: The first guesses, ruled live as the code's defaults (2026-11-19, the master's review on
#: #435): stronger than a plain move would take, since the lift applies only against a marginal
#: drop. The simulator tunes them (#172).
DEFAULTS: Mapping[str, Any] = {
    "lift_weight_watch": 0.5,
    "lift_weight_add": 0.75,
    "lift_weight_must_add": 1.0,
    "lift_floor_watch": 0.10,
    "lift_floor_add": 0.15,
    "lift_floor_must_add": 0.25,
    MARGINAL: 3,
}
#: The recent minutes are the first of these windows (days) with this many games.
RECENT_WINDOWS = (7, 14)
RECENT_GAMES = 2
#: Every knob at 0: no lift anywhere, the moves as before #435.
OFF: Mapping[str, Any] = {k: 0 for k in KNOBS}
#: The knobs' bounds, as the knob file checks them: a weight a share of the gap, a floor a share
#: of the line, the marginal players a count.
MINIMUMS: Mapping[str, float] = {k: 0.0 for k in KNOBS}
MAXIMUMS: Mapping[str, float] = {
    **{k: 1.0 for k in WEIGHTS},
    **{k: 0.5 for k in FLOORS},
    MARGINAL: 10,
}
WHOLE = frozenset({MARGINAL})
#: The weight on a player of mine's minutes gain (#547), the add's own by default so that both
#: sides of a move are treated alike; 0 lifts nobody.
HOLD = "hold_lift_weight"
HOLD_KNOBS = (HOLD,)
HOLD_DEFAULT = 0.75
EPS = 1e-9


@dataclass(frozen=True)
class Lift:
    """A flagged player's lift: the factor on the player's line, the flag's level and each signal's score,
    and the lifted line itself."""

    factor: float
    level: str
    signals: Mapping[str, float]
    rates: Mapping[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "factor": round(self.factor, 3),
            "level": self.level,
            "signals": {k: round(v, 3) for k, v in self.signals.items() if v > 0},
        }


@dataclass(frozen=True)
class Hold:
    """A player of mine's lift (#547): the factor on the player's line and the lifted line itself."""

    factor: float
    rates: Mapping[str, float] = field(default_factory=dict)


def hold_weight(knobs: Mapping[str, Any] | None) -> float:
    """The weight on my own players' minutes gain in force: ``knobs``' or :data:`HOLD_DEFAULT`."""
    value = (knobs or {}).get(HOLD)
    return HOLD_DEFAULT if value is None else float(value)


def holds(
    minutes: Mapping[int, Mapping[str, Any]],
    rates: Mapping[int, Mapping[str, float]],
    knobs: Mapping[str, Any] | None,
) -> dict[int, Hold]:
    """The lift of each player of mine (#547): ``minutes`` are each one's minutes facts, as the
    flag's minutes signal keeps them, and ``rates`` the lines before the recent-form blend. Only
    players with a line and recent minutes above the projected ones are in it; none at weight 0."""
    weight = hold_weight(knobs)
    if weight <= 0:
        return {}
    out = {}
    for key, facts in minutes.items():
        line, factor = rates.get(key), minutes_factor(facts, weight)
        if line is not None and factor > 1.0 + EPS:
            out[key] = Hold(factor, {stat: v * factor for stat, v in line.items()})
    return out


def minutes_factor(facts: Mapping[str, Any], weight: float) -> float:
    """The factor ``weight`` gives a line whose minutes facts are ``facts``: the projected
    minutes moved toward the recent by ``weight``, over the projected; 1 when that is lower, or
    when either is not known."""
    projected = facts.get("projected_mpg")
    recent = recent_mpg(facts.get("windows") or {})
    if weight <= 0 or not projected or projected <= 0 or recent is None:
        return 1.0
    return max(1.0, (projected + weight * (recent - projected)) / projected)


def knobs_of(knobs: Mapping[str, Any] | None) -> dict[str, Any]:
    """The lift's knobs in force: :data:`DEFAULTS`, then those ``knobs`` set."""
    return {k: (knobs or {}).get(k, DEFAULTS[k]) for k in KNOBS}


def is_off(knobs: Mapping[str, Any]) -> bool:
    """Whether ``knobs`` lift nothing: every weight and floor 0 (the marginal count alone lifts
    nothing), or no marginal player."""
    k = knobs_of(knobs)
    return int(k[MARGINAL]) <= 0 or all(float(k[x]) <= 0 for x in (*WEIGHTS, *FLOORS))


def factor_of(flag: fl.Flag, knobs: Mapping[str, Any]) -> float:
    """The factor ``flag`` lifts a line by under ``knobs`` (1 for none): the minutes moved toward
    the recent by the level's weight, at least the level's floor when the surge spoke."""
    if flag.level is None or flag.level not in LEVEL_KEYS:
        return 1.0
    k = knobs_of(knobs)
    suffix = LEVEL_KEYS[flag.level]
    weight = float(k[f"lift_weight_{suffix}"])
    floor = float(k[f"lift_floor_{suffix}"])
    minutes = flag.signals.get("minutes")
    factor = minutes_factor(minutes.facts if minutes is not None else {}, weight)
    surge = flag.signals.get("surge")
    if floor > 0 and surge is not None and surge.score > 0:
        factor = max(factor, 1.0 + floor)
    return factor


def recent_mpg(windows: Mapping[Any, Mapping[str, Any]]) -> float | None:
    """The recent minutes a game: the first of :data:`RECENT_WINDOWS` the minutes signal kept
    with at least :data:`RECENT_GAMES` games (its windows keyed by days, as an int or, read back
    from JSON, a string); None with neither."""
    for days in RECENT_WINDOWS:
        w = windows.get(days, windows.get(str(days)))
        if (
            w is not None
            and float(w.get("games") or 0) >= RECENT_GAMES
            and w.get("mpg") is not None
        ):
            return float(w["mpg"])
    return None


def lift_of(
    flag: fl.Flag, rates: Mapping[str, float] | None, knobs: Mapping[str, Any]
) -> Lift | None:
    """The lift of a player with ``flag`` and line ``rates`` under ``knobs``; None when it lifts
    nothing (no level, a factor of 1, or no line)."""
    if rates is None:
        return None
    factor = factor_of(flag, knobs)
    if factor <= 1.0 + EPS or flag.level is None:
        return None
    return Lift(
        factor,
        flag.level,
        {name: s.score for name, s in flag.signals.items()},
        {stat: v * factor for stat, v in rates.items()},
    )


def lifts(
    flags: Mapping[int, fl.Flag],
    rates: Mapping[int, Mapping[str, float]],
    candidates: Iterable[int],
    knobs: Mapping[str, Any],
) -> dict[int, Lift]:
    """Each candidate's lift (``candidates``, their keys) with a flag under ``knobs``; none when the
    knobs are off (:func:`is_off`)."""
    if is_off(knobs):
        return {}
    out = {}
    for key in candidates:
        f = flags.get(key)
        if f is None:
            continue
        lift = lift_of(f, rates.get(key), knobs)
        if lift is not None:
            out[key] = lift
    return out


def refused(knob: str, value: Any) -> str | None:
    """Why lift knob ``knob`` may not take ``value`` in the knob file: not a number (a whole one
    for the marginal count), under its minimum or over its maximum; None when it may."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        return f"{knob} {value!r} is not a number"
    if knob in WHOLE and not isinstance(value, int):
        return f"{knob} {value!r} is not a whole number"
    low, high = (0.0, 1.0) if knob in HOLD_KNOBS else (MINIMUMS[knob], MAXIMUMS[knob])
    if value < low:
        return f"{knob} {value} is below its minimum {low:g}"
    if value > high:
        return f"{knob} {value} is above its maximum {high:g}"
    return None
