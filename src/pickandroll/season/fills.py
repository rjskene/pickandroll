"""Fills first (#515, the user's ruling of 2026-12-07).

Two kinds of claim share the week's adds:

- a **fill** adds a player with no drop: into an open spot, or into a spot a held-slot move frees
  (``decisions.basis_of``'s ``open`` and ``held``);
- a **swap** adds one player and drops another, a churn's drop of a held player among them.

In the public leagues the fills realized most of what the moves added and the swaps about none,
while the swaps spent the adds early in the week and the floor, the day's cap and low bids
stopped about as many fills as were made (the Monday review of 2026-12-07). Under the knob:

1. a fill skips the plan floor and the day's cap; it still needs a gain above zero;
2. a swap may not take the week's last :data:`SWAP_RESERVE` adds before the reserve's release
   (``season.reserve``, Friday's solves, so the claims land on Saturday); a fill may;
3. a swap bids the minimum ($0) unless its add carries a breakout flag (``reserve.EXEMPT_LEVELS``);
   a fill's bid is ``autopilot.bid_of``'s as before.

One knob, :data:`FILLS_FIRST`, read from the knob file per league. The default on comes from the
knob-file read alone (:func:`on`); a problem built without it (the season simulator's) keeps
``MoveProblem.fills_first`` False and the rules as before. The private league never takes it:
the API sets it off there. The Monday step never steps it (``progress.READ_UNSTEPPED``).

Pure: no I/O."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

FILLS_FIRST = "fills_first"
KNOBS = (FILLS_FIRST,)
#: The ruling: on in every public league.
RULED = True
DEFAULTS: dict[str, Any] = {FILLS_FIRST: RULED}
#: The adds a swap leaves to the week's release (the ruling's "last two adds").
SWAP_RESERVE = 2
#: A swap's bid under the rule: the least Yahoo takes (every public league's range starts at $0).
SWAP_BID = 0


def on(knobs: Mapping[str, Any] | None) -> bool:
    """Whether the rule is on under the knob file's ``knobs`` for a league: its value, else
    :data:`DEFAULTS`'s."""
    value = (knobs or {}).get(FILLS_FIRST)
    return bool(DEFAULTS[FILLS_FIRST] if value is None else value)


def refused(knob: str, value: Any) -> str | None:
    """Why ``knob`` may not take ``value`` in the knob file: not true or false; None when it
    may (an unset value among them)."""
    if value is None or isinstance(value, bool):
        return None
    return f"{knob} {value!r} is not true or false"


def is_fill(drop: Any) -> bool:
    """Whether a move (or a queue entry) whose drop is ``drop`` is a fill: it drops nobody. A
    churn drops a held player, so it is a swap."""
    return drop is None
