"""The seats no arm holds (#172, PR 2b): what each opponent does on a day.

The ladder from the design note. **Static** makes no move. **Market** is the heuristic: each day
with probability ``rate`` (adds per team-day: the arm's ``opponents.rate``, else the setup's,
which a replay leaves at zero) it adds
the pool's best by the market's view and drops its weakest by the same view, within the caps (in
a waiver league the best it may add and the weakest it may drop, :class:`Market`; in a FAAB
league it bids by an assumed form, ``policy.rival_bid``, or on the price book, ``bids.book_bid``,
PR Fd). Its view is the draft day's all season, or the season's that morning (``view``), and it
may pick among its best few (``among``), PR Fd. With ``held`` (PR rivals) it uses the league's
held slots: a player of its heard out for a week or more goes to an open one, and its pick takes
his place.
**Mirror** runs the surrogate on the shared beliefs with the arm's knobs and its fields
(but for the stash threshold, which a rival keeps at None, PR G), never its guard or its stake
(the guard PR: a rival stays on the block; at the defaults nothing
changes; in a FAAB league it bids by the live rule on them, or by the arm's ``bid`` policy when it
names one, PR F2). **Seat** is the equal room's: a named arm in another
seat, the same tiers the arm under test runs, with its fields. Each strategy is pure given the world's
draws (``run.World`` passes the day's generator), so two arms of a comparison see the same
opponents while their states agree.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from typing import Any, Protocol

import numpy as np

from . import bid_policy as bp
from . import policy
from .engine import mv, wk
from .shapes import BOOK
from .state import Setup, SimState

KINDS = ("static", "market", "mirror", "seat")
#: A market rival's view (#172, PR Fd): ``draft``, the setup's ``market`` ranking all season (the
#: default, today's); ``season``, each player's per-game value on the run's forecaster's beliefs
#: that morning (``weekly.per_game_values``, what the runner lands forced drops on).
DRAFT, SEASON = "draft", "season"
VIEWS = (DRAFT, SEASON)
#: The statuses a seat that has heard them never starts (``policy.starters_of``): a rival that
#: follows the season picks no player heard so.
OUT = wk.OUT_ALL | wk.OUT_THIS_WEEK


class Strategy(Protocol):
    """What a seat does on a day: a decision from the problem's inputs. A strategy whose
    decision reads the value of this week says so (``reads_week``, PR F2: a :class:`Seat`
    that ``policy.reads_week``, and a :class:`Mirror` whose ``bid`` weighs the week); the runner
    then keys its decisions on the team's week view too. One that does not say is keyed on the
    state alone, as every other rival here is.

    A :class:`Seat` and a :class:`Mirror` take one more input (#172, PR take-in): ``blended``,
    their beliefs blended toward recent form under their knobs (``run.World.blended_on``), which
    the runner hands them when their ``rate_shrink`` is above 0 (``policy.blend_of``). No other
    strategy is handed it: a market or a static rival holds no knob."""

    kind: str

    def decide(
        self,
        setup: Setup,
        state: SimState,
        team: int,
        beliefs: Mapping[int, Mapping[str, float]],
        status: Mapping[int, str | None],
        returns: Mapping[int, date],
        g: np.random.Generator,
    ) -> policy.Decision: ...


@dataclass(frozen=True)
class Static:
    kind: str = "static"

    def decide(self, *args: Any, **kwargs: Any) -> policy.Decision:
        return policy.NONE


@dataclass(frozen=True)
class Market:
    """The market heuristic. ``rate`` is the chance of a move on a day; the view, under ``view``
    ``draft`` (the default), is the setup's ``market`` ranking (the shared projection's per-game
    value, percent rostered breaking ties) all season.

    Under ``view`` ``season`` (#172, PR Fd) the view on a day is each player's per-game value on
    the run's forecaster's beliefs that morning (the beliefs a market rival is handed: it
    believes the run's forecaster whatever the arm believes), and it picks no player whose
    status that morning is one a seat never starts (:data:`OUT`); its drop is its weakest by the
    same view. A table of draft positions plays no part after the draft. With ``among`` K above 1
    it takes one of the best K players it may add that are worth more than its weakest it may
    drop, each as likely, by one number drawn from its day's generator after the rate's draw and
    before the bid's noise (drawn whenever one is left, even one alone); none left, no move.
    With ``among`` 1 (the default) it takes the best and draws nothing more.

    In a waiver league (#172, PR Fa) its pick is the best player it may add, not one it already
    claims and not its own drop still waiting, and its drop the weakest it may drop, not one an
    open claim of its takes: the executor would refuse either (``ALREADY_CLAIMED``, ``READD``,
    ``DROP_CLAIMED``), and the rival would idle while its claim waits. Without waivers it has no
    claim and nobody waits, so its pick is the pool's best and its weakest, as before.

    In a FAAB league (PR Fb) its decision carries what its bid is made on
    (``policy.rival_bid``, an assumed form, not a fit): its move's gain on its view, and, when the
    pick is a claim, a noise drawn after the pick from the path's draw for its team and day (a
    fresh draw of its own, so nothing else it draws moves). Under continuous waivers (PR Fc) every
    pick is a claim, so it draws its noise on every pick; with the rule not named it draws only
    on a pick on waivers, as before. A bid on the book (PR Fd, ``setup.rival_bids`` ``book``)
    takes the draw itself, on [0, 1), where the assumed form takes ``policy.market_noise`` of it:
    one draw a claim either way.

    With ``held`` (#172, PR rivals; off by default) it uses the league's held slots. On a day it
    draws a move, before any swap, it looks for an active player of its heard out whom an open
    held slot takes and who is told back a week or more later, or not told back
    (:func:`hold_of`). If there is one, its decision is that held-slot move with an add and no
    drop: its pick by its view (the best, or one of its best ``among`` by the same draw), with no
    test against its weakest, since the spot is empty. The executor makes the held move with the
    add, as it does a seat's: a claim's only if it is won. The morning he is back over the spots,
    the rule for a seat that names none sends away its least valuable active player (``policy.
    arrive``). A rival that uses held slots reads statuses under either view, so its pool leaves
    out players heard out. In a FAAB league the held add bids on its gain as the swap it stands
    for: its value less its weakest's, at least 0 (a working default), so it ranks low among the
    rivals' moves. With no such player it decides as without the key, draw for draw (under the
    draft-day view its pool still leaves out players heard out)."""

    rate: float
    view: str = DRAFT
    among: int = 1
    kind: str = "market"
    held: bool = False

    def decide(
        self,
        setup: Setup,
        state: SimState,
        team: int,
        beliefs: Mapping[int, Mapping[str, float]],
        status: Mapping[int, str | None],
        returns: Mapping[int, date],
        g: np.random.Generator,
    ) -> policy.Decision:
        if g.random() >= self.rate:
            return policy.NONE
        limit = setup.max_weekly_adds
        if limit is not None and state.adds_used.get(team, 0) >= limit:
            return policy.NONE
        season = self.view == SEASON
        view = self._view(setup, beliefs) if season else setup.market
        mine = state.claims.get(team, ())
        claimed = {c.move.add for c in mine}
        promised = {c.move.drop for c in mine if c.move.drop is not None}
        own = {k for k, w in state.waivers.items() if w.by == team}
        reads = season or self.held
        pool = [
            k
            for k in state.pool
            if k in view
            and k not in claimed
            and k not in own
            and not (reads and status.get(k) in OUT)
        ]
        roster = [k for k in state.active(team) if k in view and k not in promised]
        if not pool or not roster:
            return policy.NONE
        if self.held:
            hold = hold_of(setup, state, team, status, returns)
            if hold is not None:
                return self._hold(setup, state, view, pool, roster, hold, g)
        drop = min(roster, key=lambda k: (view[k], k))
        if self.among == 1:
            add = max(pool, key=lambda k: (view[k], -k))
            if view[add] <= view[drop]:
                return policy.NONE
        else:
            best = sorted(pool, key=lambda k: (-view[k], k))[: self.among]
            above = [k for k in best if view[k] > view[drop]]
            if not above:
                return policy.NONE
            add = above[min(len(above) - 1, int(g.random() * len(above)))]
        basis = _basis(setup, state, add, float(view[add] - view[drop]), g)
        return policy.Decision((mv.Move(add, drop),), (), (), 0, "market", basis)

    def _hold(
        self,
        setup: Setup,
        state: SimState,
        view: Mapping[int, float],
        pool: list[int],
        roster: list[int],
        hold: tuple[int, str],
        g: np.random.Generator,
    ) -> policy.Decision:
        """The held-slot move ``hold`` and the add that takes his place, with no drop: its pick
        by its view, the best or one of its best ``among`` (the number drawn as a swap's is),
        with no test against its weakest. In a FAAB league its bid's gain is the swap it stands
        for: its value less its weakest's (the weakest of the rest of its roster), at least 0 (a
        working default)."""
        if self.among == 1:
            add = max(pool, key=lambda k: (view[k], -k))
        else:
            best = sorted(pool, key=lambda k: (-view[k], k))[: self.among]
            add = best[min(len(best) - 1, int(g.random() * len(best)))]
        rest = [k for k in roster if k != hold[0]]
        weakest = min((view[k] for k in rest), default=0.0)
        basis = _basis(setup, state, add, max(0.0, float(view[add] - weakest)), g)
        return policy.Decision((mv.Move(add, None),), (hold,), (), 0, "market", basis)

    @staticmethod
    def _view(setup: Setup, beliefs: Mapping[int, Mapping[str, float]]) -> dict[int, float]:
        """The season's view: each believed player's per-game value that morning, on the league's
        categories or its points table (as the runner values the day)."""
        points = dict(setup.points) if setup.scoring == "points" and setup.points else None
        return _SEASON_VIEW.of(beliefs, setup.cats, points)


class _LastView:
    """The season's view of the last beliefs asked for, kept. The runner hands every market rival
    one mapping a morning (``World.beliefs_on``: built afresh each day, never changed after), so
    the view is computed once a morning, not once a rival's move: the same figures, a fraction
    of the time. The mapping itself is held, so its identity cannot be reused while it is the
    key. A caller that changes a mapping in place between two asks would be handed the old view;
    none does."""

    def __init__(self) -> None:
        self._key: tuple[Any, ...] | None = None
        self._view: dict[int, float] = {}

    def of(
        self,
        beliefs: Mapping[int, Mapping[str, float]],
        cats: tuple[str, ...] | list[str],
        points: Mapping[str, float] | None,
    ) -> dict[int, float]:
        table = None if points is None else tuple(sorted(points.items()))
        key = self._key
        if key is None or key[0] is not beliefs or key[1:] != (tuple(cats), table):
            self._view = wk.per_game_values(beliefs, cats, points)
            self._key = (beliefs, tuple(cats), table)
        return self._view


_SEASON_VIEW = _LastView()


def _basis(
    setup: Setup, state: SimState, add: int, gain: float, g: np.random.Generator
) -> policy.Basis | None:
    """What a market rival's bid is made on in a FAAB league (PR Fb): its move's gain on its
    view and, when the pick is a claim, its noise, drawn after the pick (one draw: the book's
    draw itself, or ``policy.market_noise`` of it). None outside a FAAB league."""
    if not setup.bidding:
        return None
    claim = setup.continuous or add in state.waivers
    noise: tuple[float, ...] = ()
    if claim:
        book = setup.rival_bids == BOOK
        noise = (float(g.random()),) if book else (policy.market_noise(g),)
    return policy.Basis(policy.MARKET, (gain,), noise=noise)


def hold_of(
    setup: Setup,
    state: SimState,
    team: int,
    status: Mapping[int, str | None],
    returns: Mapping[int, date],
) -> tuple[int, str] | None:
    """The player a market rival that uses held slots moves to one this morning, and the slot
    (#172, PR rivals); None when there is none.

    He is an active player of ``team`` whom an open held slot of the league takes on his status
    that morning (``mv.eligible``; of the slots that take him, the first in ``mv.HELD_ACCEPTS``'s
    order), not the drop of a claim the team has open, and told back ``mv.SHORT_ABSENCE_DAYS``
    days or more after the day, or not told back: the engine's line for an absence worth more
    than the best add on the bench. Of several, the one told back latest (not told back before
    every told date), then the lower id. A slot is open when the league has more of it than the
    team's held players in it, the held moves queued for tomorrow and those its open claims carry
    (made if won): a slot is never promised twice."""
    count = Counter(setup.roster_slots)
    if not any(count.get(s, 0) for s in mv.HELD_ACCEPTS):
        return None
    mine = state.claims.get(team, ())
    booked = [*state.pending_held.get(team, ()), *(h for c in mine for h in c.held)]
    taken = Counter(slot for _, slot in (*state.held(team), *booked))
    slots = [s for s in mv.HELD_ACCEPTS if count.get(s, 0) > taken.get(s, 0)]
    if not slots:
        return None
    skip = {k for k, _ in booked} | {c.move.drop for c in mine if c.move.drop is not None}
    found: list[tuple[int, str, date | None]] = []
    for k in state.active(team):
        if k in skip:
            continue
        slot = next((s for s in slots if mv.eligible(status.get(k), s)), None)
        if slot is None:
            continue
        back = returns.get(k)
        if back is not None and (back - state.day).days < mv.SHORT_ABSENCE_DAYS:
            continue
        found.append((k, slot, back))
    if not found:
        return None
    k, slot, _ = max(found, key=lambda x: (x[2] is None, x[2] or date.min, -x[0]))
    return k, slot


def in_force(
    knobs: Mapping[str, Any], setup: Setup, state: SimState, team: int
) -> Mapping[str, Any]:
    """The knobs ``team``'s seat or mirror rival decides on this morning (#172, PR dynamic
    knobs): ``policy.knobs_on`` in the week of ``state.day``, the team's own situation. Knobs
    that name no override are handed on as they are."""
    week = setup.week_of(state.day)
    return policy.knobs_on(knobs, setup, state, team, None if week is None else week.number)


@dataclass(frozen=True)
class Mirror:
    """The surrogate on the shared beliefs, with the knobs and fields given (the arm's), but for
    the stash threshold, which a rival keeps at None (``policy.rival_knobs``, PR G): the knob
    is the arm's own seat's. Each morning it decides on those knobs in force in its own
    situation (:func:`in_force`, PR dynamic knobs), never the seat's. It is dropped when the rival is made, so two arms that differ only
    in it face one rival and share its decisions. The arm's ``bid`` block the rival does take:
    in a FAAB league it bids by it when the arm names one (PR F2)."""

    knobs: Mapping[str, Any]
    fields: policy.Fields = policy.DEFAULT_FIELDS
    kind: str = "mirror"
    bid: bp.BidPolicy | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "knobs", policy.rival_knobs(self.knobs))

    @property
    def reads_week(self) -> bool:
        """Whether this rival's decision reads the week's opponent and totals so far: only
        when it bids by a ``bid`` that weighs the week (``policy.reads_week``, PR F2). A mirror
        that names no such block searches no week and says no, as before."""
        return policy.reads_week("surrogate", bid=self.bid)

    def decide(
        self,
        setup: Setup,
        state: SimState,
        team: int,
        beliefs: Mapping[int, Mapping[str, float]],
        status: Mapping[int, str | None],
        returns: Mapping[int, date],
        g: np.random.Generator,
        blended: Mapping[int, Mapping[str, float]] | None = None,
    ) -> policy.Decision:
        built = policy.problem_of(
            setup,
            state,
            team,
            in_force(self.knobs, setup, state, team),
            beliefs,
            status,
            returns,
            self.fields.weeks_ahead,
            blended,
        )
        if built is None:
            return policy.NONE
        decision = policy.decide(built, "surrogate", fields=self.fields)
        return policy.with_bid(built, decision, self.bid)


@dataclass(frozen=True)
class Seat:
    """An arm in a seat: its tier, knobs, what it executes and its fields, and the forecaster it
    believes by (#172, PR D1): a label the world holds, None for the run's. Static, market and
    mirror seats hold the run's. The label is part of the seat, so of the runner's decision
    cache's key: two seats on different forecasters share no decision. ``bid`` is the arm's bid
    policy when it names one (PR F2, ``bid_policy.BidPolicy``; None bids by the live rule
    itself), part of the seat too.

    Its guard and its stake (the guard PR, ``policy.SEASON_FIELDS``) are the values in force,
    the block and no stake unless the arm says otherwise: an arm that names the defaults is the
    seat of one that names nothing. Only an arm's own seat carries them: a mirror rival runs
    the surrogate on the arm's knobs under the block, with no stake. The bid policy reads the
    season figure with no stake (``policy.with_bid``).

    ``plan_ahead`` (PR plan-ahead) is the arm's too, the seat's own as live's private league's
    (#526): its problem plans from the next matchup when this week's adds are spent
    (``policy.problem_of``); a mirror rival never does. Part of the seat, so of the cache's key.

    The gates of live's queue (PR gates 1) are the arm's too, each off by default and the seat's
    own (a mirror rival takes none): ``floor_gate``, a move of the set below the league's floor
    is not queued; ``open_cap``, the day's cap is open, as live's private list is
    (``autopilot.suggestions_of``; the runner's ``_cap``); ``fills_first``, live's rule for the
    public leagues (#515), on the seat's problem and at the executor (``policy.gated``)."""

    name: str
    tier: str
    knobs: Mapping[str, Any]
    executes: str = policy.QUEUE_SET
    with_plan: bool = True
    fields: policy.Fields = policy.DEFAULT_FIELDS
    forecaster: str | None = None
    guard: str = policy.BLOCK
    stake: float = 0.0
    kind: str = "seat"
    bid: bp.BidPolicy | None = None
    plan_ahead: bool = False
    floor_gate: bool = False
    open_cap: bool = False
    fills_first: bool = False

    @property
    def reads_week(self) -> bool:
        """Whether this seat's decision reads the week's opponent and totals so far
        (``policy.reads_week``): the runner's decision cache then keys on them (PR F2)."""
        return policy.reads_week(self.tier, self.executes, self.with_plan, self.bid)

    def decide(
        self,
        setup: Setup,
        state: SimState,
        team: int,
        beliefs: Mapping[int, Mapping[str, float]],
        status: Mapping[int, str | None],
        returns: Mapping[int, date],
        g: np.random.Generator,
        blended: Mapping[int, Mapping[str, float]] | None = None,
    ) -> policy.Decision:
        if self.tier == "static":
            return policy.NONE
        built = policy.problem_of(
            setup,
            state,
            team,
            in_force(self.knobs, setup, state, team),
            beliefs,
            status,
            returns,
            self.fields.weeks_ahead,
            blended,
            self.plan_ahead,
            self.fills_first,
        )
        if built is None:
            return policy.NONE
        built = policy.guarded(built, setup, state, self.guard, self.stake)
        decision = policy.decide(built, self.tier, self.executes, self.with_plan, self.fields)
        decision = policy.gated(built, decision, self.floor_gate, self.fills_first)
        return policy.with_bid(built, decision, self.bid)


#: The keys of an arm's ``opponents`` block the simulator reads (:func:`of`); any other is
#: refused by name (:func:`check_spec`). ``view`` and ``among`` are a market rival's (PR Fd), and
#: ``held`` (PR rivals).
SPEC_KEYS = ("kind", "rate", "view", "among", "held")
MARKET_KEYS = ("view", "among", "held")


def check_spec(spec: Mapping[str, Any]) -> None:
    """Refuse an ``opponents`` block's key the simulator does not read, a market rival's key on
    another kind, a ``view`` out of :data:`VIEWS`, an ``among`` that is not a whole number of 1
    or more and a ``held`` that is not true or false, each by name."""
    unknown = [k for k in spec if k not in SPEC_KEYS]
    if unknown:
        raise ValueError(
            f"opponents key {unknown[0]!r} is not one the simulator reads: one of {SPEC_KEYS}"
        )
    kind = str(spec.get("kind", "static"))
    named = [k for k in MARKET_KEYS if k in spec]
    if named and kind != "market":
        raise ValueError(f"opponents key {named[0]!r} is a market rival's: kind {kind} reads none")
    view = spec.get("view", DRAFT)
    if view not in VIEWS:
        raise ValueError(f"opponents view {view!r}: one of {', '.join(VIEWS)}")
    among = spec.get("among", 1)
    if not isinstance(among, int) or isinstance(among, bool) or among < 1:
        raise ValueError(f"opponents among {among!r}: a whole number, 1 or more")
    held = spec.get("held", False)
    if held is not True and held is not False:
        raise ValueError(f"opponents held {held!r}: true or false")


def of(
    spec: Mapping[str, Any],
    knobs: Mapping[str, Any],
    market_rate: float,
    fields: policy.Fields = policy.DEFAULT_FIELDS,
    bid: bp.BidPolicy | None = None,
) -> Strategy:
    """An opponent from an arm's ``opponents`` block: ``{"kind": "static"}``,
    ``{"kind": "market", "rate": 0.1}`` (the setup's ``market_rate`` when none is given; with
    ``view`` and ``among`` when named, PR Fd, and ``held``, PR rivals) or ``{"kind": "mirror"}``
    (the arm's own knobs and fields, and its ``bid`` policy when it names one, PR F2)."""
    kind = str(spec.get("kind", "static"))
    if kind == "static":
        return Static()
    if kind == "market":
        rate = spec.get("rate")
        view = spec.get("view")
        among = spec.get("among")
        return Market(
            float(market_rate if rate is None else rate),
            DRAFT if view is None else str(view),
            1 if among is None else int(among),
            held=bool(spec.get("held", False)),
        )
    if kind == "mirror":
        return Mirror(dict(knobs), fields, bid=bid)
    raise ValueError(f"unknown opponent kind {kind!r}: one of {KINDS[:3]}")
