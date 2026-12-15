"""The verdict on a trade offered to me, and the search for a counter (#536, step 2 of the trades
tracker #443; the user's rule of 2026-12-15).

- **Accept** only when my rest of season goes up and my three weeks do not get worse.
- **Counter** when they ask for one of my players and the search finds a deal that gains me more
  than the model's margin of error.
- **Reject** otherwise.

The season comes first: this week alone decides nothing, and is shown beside the verdict.

A counter takes my season up and my three weeks up by more than :data:`MARGIN` times the standard
error of the deal itself (``trades.errors``: every traded player's line off by the week's spread,
#487). The other side may lose up to :data:`THEIR_LOSS` times their own error, so in the model
they lose nothing that can be told from noise. The search gives the whole set of players they
asked for first, and my other players only when none of those deals passes; in each, an even swap
before an uneven one (:func:`stages`). Within a stage the deal that gains me most over the three
weeks is the counter: a margin of one error filters noise, and the best of many deals is still
partly the luckiest.

A deal that leaves the other side an open spot is priced with the best free agent in it, or their
loss is overstated. My own open spot is never counted, so my gain stands without it.

A search that its budget ends raises :class:`Unfinished`: an offer is judged on the whole search
or not at all. Nothing here proposes or answers a trade in Yahoo. Pure: no I/O.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations
from typing import Any

from . import trades as tr

#: The two margins as knobs of the knob file, in standard errors. Only the user changes them; the
#: Monday step never does (``progress.READ_UNSTEPPED``).
MARGIN = "trade_margin"
THEIR_LOSS = "trade_their_loss"
KNOBS = (MARGIN, THEIR_LOSS)
DEFAULTS: Mapping[str, float] = {MARGIN: 1.0, THEIR_LOSS: 1.0}
MAXIMUM = 5.0

ACCEPT, COUNTER, REJECT = "accept", "counter", "reject"
#: The horizon an offer is judged on beside the season: the total over the three weeks.
THREE, WEEK = "three", "week"
#: The free agents priced for the other side's open spot: this many, the most valuable first.
FILL_POOL = 12
#: A change this near zero is none (the odds' sums carry rounding).
EPS = 1e-9


def knobs_of(knobs: Mapping[str, Any] | None) -> dict[str, float]:
    """The two margins from a league's knobs (the knob file's), each else its default."""
    knobs = knobs or {}
    return {k: float(knobs[k]) if knobs.get(k) is not None else DEFAULTS[k] for k in KNOBS}


def refused(knob: str, value: Any) -> str | None:
    """Why margin ``knob`` may not take ``value`` in the knob file; None when it may."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        return f"{knob} {value!r} is not a number"
    if value < 0:
        return f"{knob} {value} is below its minimum 0"
    if value > MAXIMUM:
        return f"{knob} {value} is above its maximum {MAXIMUM:g}"
    return None


class Unfinished(Exception):
    """The counter search's budget ended before every deal was tried."""

    def __init__(self, tried: int) -> None:
        super().__init__(f"the counter search did not finish ({tried} deals tried)")
        self.tried = tried


class NotJudged(Exception):
    """The offer cannot be judged on what is read, and why."""


@dataclass(frozen=True)
class Table:
    """What every offer of a league is judged on."""

    league: tr.League
    #: The league's unchanged weeks, projected once (``Evaluator.project_all``).
    seed: tr.Evaluator
    me: int
    #: The day a trade agreed today takes effect.
    effective: date
    #: Each player's value over the rest of the season from that day; one with no line has none.
    season: Mapping[int, float]
    #: The share a player's line is off by (#487's ``rate_cv``).
    cv: float
    margin: float = DEFAULTS[MARGIN]
    their_loss: float = DEFAULTS[THEIR_LOSS]
    #: The free agents, each with the day his add can count.
    pool: Sequence[tuple[tr.Member, date]] = ()
    _scaled: dict[tuple[int, float], tr.Evaluator] = field(default_factory=dict, compare=False)

    def scaled(self, player: int, factor: float) -> tr.Evaluator:
        key = (player, factor)
        if key not in self._scaled:
            self._scaled[key] = self.seed.scaled(player, factor)
        return self._scaled[key]

    def players(self, team: int) -> list[int]:
        """Team ``team``'s players who can be valued, held ones among them, best first."""
        r = self.league.teams[team]
        on = [k for k, _ in r.active] + [k for k, _, _ in r.held]
        ok = [k for k in on if k in self.league.rates and k in self.season]
        return sorted(ok, key=lambda k: (-self.season[k], k))


@dataclass(frozen=True)
class Weighed:
    """A deal's changes: mine over this week, the three weeks and the season, and the other
    side's over the three weeks, the best add for a spot it opens there counted."""

    trade: tr.Trade
    week: float
    three: float
    season: float
    their_three: float
    #: Who each side drops to fit.
    drops: Mapping[int, tuple[int, ...]]
    #: The free agent counted in the other side's open spot.
    their_fill: int | None = None
    #: The standard error of each side's three-week change.
    error: float = 0.0
    their_error: float = 0.0


@dataclass(frozen=True)
class Verdict:
    kind: str
    reason: str
    offer: Weighed
    counter: Weighed | None = None
    #: The deals the search tried; 0 when it did not run.
    tried: int = 0


# --------------------------------------------------------------------------- one deal
def season_change(table: Table, give: Sequence[int], get: Sequence[int]) -> float:
    """My rest of season's change from the players who move, before any drop."""
    s = table.season
    return sum(s[k] for k in get) - sum(s[k] for k in give)


def weigh(table: Table, trade: tr.Trade) -> Weighed:
    """The deal's changes with each side's standard error."""
    ev = tr.Evaluator(table.league, table.seed)
    rep = tr.evaluate(table.league, trade, (), (), ev, with_margin=False)
    drops = tr.drops_of(rep)
    gain, fill = _their_fill(table, ev, trade, rep.theirs.roster, drops)
    return Weighed(
        trade=trade,
        week=rep.mine.change(WEEK),
        three=rep.mine.change(THREE),
        season=season_change(table, trade.give, trade.get)
        - sum(table.season.get(k, 0.0) for k in drops[trade.mine]),
        their_three=rep.theirs.change(THREE) + gain,
        drops=drops,
        their_fill=fill,
        error=_error(table, trade.mine, trade, drops),
        their_error=_error(table, trade.theirs, trade, drops),
    )


def _their_fill(
    table: Table,
    ev: tr.Evaluator,
    trade: tr.Trade,
    after: tr.RosterAfter,
    drops: Mapping[int, tuple[int, ...]],
) -> tuple[float, int | None]:
    """The best free agent's gain in an active spot the trade opens for the other side (not one
    they had open), and who he is."""
    was_open = table.league.spots - len(table.league.teams[trade.theirs].active)
    if after.open <= max(0, was_open):
        return 0.0, None
    best = sorted(table.pool, key=lambda m: -table.league.value.get(m[0][0], 0.0))[:FILL_POOL]
    changes = tr.changes_of(trade, drops)
    fill = tr.best_fill(ev, trade, changes, best, (), THREE, team=trade.theirs)
    return (0.0, None) if fill is None else (fill.gain[THREE], fill.add)


def _error(
    table: Table,
    team: int,
    trade: tr.Trade,
    drops: Mapping[int, tuple[int, ...]],
    enough: float = math.inf,
) -> float:
    return tr.error_of(team, trade, drops, THREE, table.cv, table.scaled, enough)


def _season_can_rise(table: Table, trade: tr.Trade) -> bool:
    """Whether my season can still go up once I drop whom I must: the drops chosen are worth at
    least the least valuable of my players who stay."""
    moved = season_change(table, trade.give, trade.get)
    after = tr.fit(
        table.league, table.me, trade.give, [(k, table.seed.players[k]) for k in trade.get]
    )
    over = after.active - after.spots
    if over <= 0:
        return moved > EPS
    gone = {*trade.give, *(k for k, _ in after.held_moves)}
    stay = [k for k, _ in table.league.teams[table.me].active if k not in gone]
    return moved - sum(sorted(table.season.get(k, 0.0) for k in stay)[:over]) > EPS


def three_if_passes(table: Table, trade: tr.Trade, above: float = 0.0) -> float | None:
    """My change over the three weeks when the deal passes (:func:`passes`) and gains me more
    than ``above``; None when not. The answer is :func:`weigh`'s, its checks in the order of
    what they cost, each made only when those before it pass: my season, my three weeks, my
    error (left as soon as it is too large), their error, and the add for their open spot."""
    if not _season_can_rise(table, trade):
        return None
    ev = tr.Evaluator(table.league, table.seed)
    mine = tr.settled(ev, trade, trade.mine, THREE)
    dropped = sum(table.season.get(k, 0.0) for k in mine.drops)
    if season_change(table, trade.give, trade.get) - dropped <= EPS:
        return None
    theirs = tr.settled(ev, trade, trade.theirs, THREE)
    drops = {trade.mine: mine.drops, trade.theirs: theirs.drops}
    changes = tr.changes_of(trade, drops)
    three = ev.total(THREE, trade.mine, changes) - table.seed.base(THREE, trade.mine)
    if three <= max(EPS, above):
        return None
    most = (three - EPS) / table.margin if table.margin > 0 else math.inf
    if three <= table.margin * _error(table, trade.mine, trade, drops, most) + EPS:
        return None
    their_three = ev.total(THREE, trade.theirs, changes) - table.seed.base(THREE, trade.theirs)
    if their_three >= -EPS:
        return three
    least = -table.their_loss * _error(table, trade.theirs, trade, drops) - EPS
    if their_three < least:
        their_three += _their_fill(table, ev, trade, theirs, drops)[0]
    return three if their_three >= least else None


def acceptable(w: Weighed) -> bool:
    """My rest of season goes up and my three weeks do not get worse."""
    return w.season > EPS and w.three >= -EPS


def passes(table: Table, w: Weighed) -> bool:
    """A deal I may propose: my season up, my three weeks up by more than the margin, and the
    other side's down by no more than theirs."""
    return (
        w.season > EPS
        and w.three > table.margin * w.error + EPS
        and w.their_three >= -table.their_loss * w.their_error - EPS
    )


# --------------------------------------------------------------------------- the search
Deal = tuple[tuple[int, ...], tuple[int, ...]]


def stages(
    asked: Sequence[int], mine: Sequence[int], theirs: Sequence[int]
) -> Iterator[Iterator[Deal]]:
    """The deals to try, in the order they are tried: a later stage runs only when no deal of an
    earlier one passes. First those that give the whole set they asked for, then those that give
    none of it; and in each, as many players back as go before any other count, since a side that
    sends two for one gives up more than an open spot's best add shows.

    1. The asked-for players for as many of theirs (up to three).
    2. The asked-for players for one or two of theirs; a single one with each other player of
       mine, for one of theirs.
    3. Another player of mine for one of theirs.
    4. Two others for one, and one other for two."""
    give = tuple(asked)
    even = min(len(give), 3)
    others = [k for k in mine if k not in set(give)]
    yield ((give, get) for get in combinations(theirs, even))

    def uneven() -> Iterator[Deal]:
        for n in (1, 2):
            if n != even:
                for get in combinations(theirs, n):
                    yield give, get
        if len(give) == 1:
            for x in others:
                for y in theirs:
                    yield (*give, x), (y,)

    yield uneven()
    yield (((x,), (y,)) for x in others for y in theirs)

    def others_uneven() -> Iterator[Deal]:
        for pair in combinations(others, 2):
            for y in theirs:
                yield pair, (y,)
        for x in others:
            for get in combinations(theirs, 2):
                yield (x,), get

    yield others_uneven()


def search(
    table: Table, offer: tr.Trade, stop: Callable[[], bool] | None = None
) -> tuple[Weighed | None, int]:
    """The counter to ``offer`` (:func:`passes`): of the first of the :func:`stages` with a deal
    that passes, the one that gains me most over the three weeks. None when no deal passes. With
    how many deals were tried. Raises :class:`Unfinished` when ``stop`` says so before the end."""
    mine, theirs = table.players(table.me), table.players(offer.theirs)
    as_offered = (frozenset(offer.give), frozenset(offer.get))
    tried = 0
    for stage in stages(offer.give, mine, theirs):
        best: tr.Trade | None = None
        most = 0.0
        for give, get in stage:
            if (frozenset(give), frozenset(get)) == as_offered:
                continue
            if stop is not None and stop():
                raise Unfinished(tried)
            tried += 1
            trade = tr.Trade(table.me, offer.theirs, give, get, table.effective)
            three = three_if_passes(table, trade, most)
            if three is not None:
                best, most = trade, three
        if best is not None:
            return weigh(table, best), tried
    return None, tried


# --------------------------------------------------------------------------- the verdict
def _signed(x: float) -> str:
    return f"{round(x, 2) + 0.0:+.2f}"


def why_not(w: Weighed) -> str:
    """Why the offer is not one to accept."""
    parts = []
    if w.season <= EPS:
        parts.append("the season does not go up")
    if w.three < -EPS:
        parts.append(f"the three weeks get worse ({_signed(w.three)} categories)")
    return " and ".join(parts)


def judge(table: Table, offer: tr.Trade, stop: Callable[[], bool] | None = None) -> Verdict:
    """The verdict on ``offer`` by the rule at the top. Raises :class:`NotJudged` when a player
    in it has no line or no later week is read, and :class:`Unfinished` when ``stop`` ends the
    search."""
    if not any(s.days for s in table.league.horizons.get(THREE) or ()):
        raise NotJudged("no later week is read")
    for k in (*offer.give, *offer.get):
        if k not in table.league.rates or k not in table.season:
            raise NotJudged("a player in it has no projection")
    w = weigh(table, offer)
    if acceptable(w):
        three = f"the three weeks change by {_signed(w.three)} categories"
        return Verdict(ACCEPT, f"the season goes up and {three}", w)
    if not offer.give:
        return Verdict(REJECT, f"{why_not(w)}; they ask for none of my players", w)
    counter, tried = search(table, offer, stop)
    if counter is None:
        return Verdict(REJECT, f"{why_not(w)}; no counter passes ({tried} tried)", w, None, tried)
    gain = f"the counter gains {_signed(counter.three)} categories over three weeks"
    return Verdict(COUNTER, f"{why_not(w)}; {gain}", w, counter, tried)
