"""The move model (#94, docs/ADD_DROP.md): which available player to add and whom to drop for
him, valued as expected categories won, or as the matchup's win odds in a league where a week is
one win (#397).

A roster's value over a horizon is the sum over the horizon's weeks of its expected categories
won (:func:`weekly.category_odds`), each week projected exactly as the season view projects it
(:func:`weekly.project_week`: the schedule, the out rule, a weekly export's games and the
starters chosen per day). A week is played against the teams of its :class:`WeekSpan`: the
named opponent, with the week so far, or the field, the other teams of the league, where the
odds against each team are taken on its own projected roster and then averaged.

In a categories league whose standings count one win per matchup (``one_win``, the user's
ruling on #397), a 5-4 week is worth a 9-0 week, so a week's value is the odds of winning the
matchup (:func:`weekly.matchup_won`) instead of its expected categories, averaged over the
week's opponents and summed over the horizon's weeks as before. Every search, plan and choice
that ranks on :meth:`Evaluator.value` then ranks on the odds. A league where each category
counts (or whose format is not known) is valued as before.

A :class:`Move` is an add with a drop, or with nobody when a spot is open or a player can move to
a held slot. An add plays from the day his move counts: the first day for a free agent, the
clear date for a waiver claim. His drop plays until that same day (Yahoo's conditional drop
waits for the claim), so a drop paired with a free agent stops on the first day. A move counts
against the weekly add limit of the week it takes effect in.

The recommended moves come from an exact search on that value: every single move is evaluated
(:func:`single_swaps`), and a set under the add limit is built greedily, one best move at a
time, then improved by replacing any add or drop with any alternative until nothing gains
(:func:`search`). That is a strong heuristic, not a proof of optimality. The price of each
recommended move is the same search re-run with that add left out or that drop kept.

The season guard (#164, docs/ADD_DROP.md "The season guard") is a line every set searched must
hold beside :func:`feasible`: its moves' rest-of-season values, each move valued on its own from
its day as the decision log values it, sum to zero or more (:func:`season_guard`). The search,
its re-solves and the streaming plan never offer a set below it; nothing inside the allowed sets
ranks on it.

Players in held slots (IL, IL+, NA) stay on the roster, count as the season view counts them and
are dropped only as a churn (#221, below). :data:`HELD_ACCEPTS` says which statuses each held slot takes (#124,
docs/ADD_DROP.md, "Held slots"). IL is Yahoo's own rule for basketball, from its help page
(https://help.yahoo.com/kb/SLN6863.html): Out (O) and Out For Season (OFS) go there; Probable,
Questionable and Doubtful do not. IL+ and NA are unverified: the help page names neither for
basketball, IL+ comes from Yahoo's 2021 announcement (INJ, OFS, O and GTD), NA from its
baseball and hockey rules, and no league read so far has either slot. A status the table does
not know (:data:`KNOWN_STATUSES`) goes nowhere, and a suspension goes nowhere.

A player in a held slot whose status no longer fits it (his status cleared, :func:`cleared`)
makes the roster illegal: Yahoo refuses every add until he is activated, and activating him
takes an active spot. The move model activates him on the first day, in every set and in none
(:func:`comebacks`), and drops the player ``activation`` names: chosen on the queue's own score
of the day, never one the keep rule keeps, the season guard's refusals skipped (#360,
:func:`choose_activation`). With no choice made, the least valuable active player then, him
included.

A held-slot move defers a drop; it does not avoid one (#97). The player moved comes back on
the first day of the first week the out rule lets him play (next Monday for an O), or on his
return date (``returns``, Basketball Monster's) when later, and plays from then; an INJ with a return date
comes back on it (#485); OFS, SUSP, NA and an INJ with none stay out of every horizon and cost
nothing. From the day he comes back the set drops its least
valuable active player by per-game value, him included, never one the keep rule keeps
(:func:`comebacks`). That is an approximation: the starters' own ranking, not each choice
re-valued. Several eligible players for fewer open slots: the latest to return goes first, roster
order breaking ties (:func:`held_moves`).

A player already in a held slot who comes back inside a horizon is charged the same way (#221,
the ruling's fifth condition): from his day back the set drops its least valuable active player,
him included, unless the set leaves an active spot open for him, in the base and in every set
(:func:`comebacks`). Without it the base counts his games and never the drop they force.

A **churn** (#221) is an add whose drop is a held player H: dropping H opens H's held slot,
an add still needs an active spot, so either one is open or an eligible injured active player
Y moves into the freed slot (:func:`held_moves`' ``freed``) and gives the add his spot. A churn
is offered only when its add is a free agent, or H is worth nothing net of his return
(:func:`churn_ok`): H goes first, on his own, and a lost claim must not leave him dropped for
something. A held player the keep rule keeps, or whose status cleared, is never H.

Ties go to the season (#221, the sixth condition): given ``season``, a set's rest of the
season, the searches take of two sets equal on their horizon the one worth more over the
season (:func:`search`), as a churn and the plain swap that drops Y instead tie when both are out
past the horizon.

The keep rule (#124, the user's of 2026-10-22, docs/AUTOPILOT.md section 4) is a forced keep, not
a value term: the three-week horizon, and the season the strategy engine reads from it, value a
player out three weeks at about nothing. A player of mine is **protected** when he is net positive
(his rest-of-season per-game value above the pool's average, ``average``), the best
available add's value does not beat his by the floor or more (``value + floor > best``, #164: a
higher floor protects more), and he returns this season (:func:`back_from`). A
player who passes the last two but not the first and is back within :data:`SHORT_ABSENCE_DAYS`
is kept on the bench for the solve. A player on Yahoo's can't-cut list (``cantcut``, #220: Yahoo
refuses his drop on the add page) is protected whatever the three tests say. Neither is ever a
drop on any horizon (``kept``, :func:`drop_options`); a protected player out still goes to a held
slot when one is open (Yahoo blocks drops, not IL moves). His value net of return
(:func:`net_of_return`) ranks the IL and is shown; the keep rule never protects on it.

The stash threshold (#373, docs/ADD_DROP.md "The stash threshold") weighs it, when the knob file
sets one: a returning player leaves only when the player who keeps his spot beats his value net
of return by the threshold's share, on the plain drop and a churn's held drop (:func:`stash_ok`,
in :func:`feasible`) and on the drop a comeback forces (:func:`guarded_pool`). With none, every
league's value, nothing changes.

My claims placed and not yet processed (#360) are made in the problem before it is solved
(:func:`with_pending`): each add is on the roster from his clear day, each drop off it, a no-drop
claim takes its active spot, and no move drops a claim's add (``kept``, the caller's) or his drop.
A solve then never places a second claim into one spot, and every set is judged on the roster
Yahoo's run will leave. A claim's drop plays until the clear day on Yahoo; here he is gone from
now, alike in the base and in every set.
"""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from typing import Protocol

from . import weekly as wk
from .lift import Hold, Lift
from .state import Player, Transaction

#: By how much the best add's rest-of-season per-game value must beat a player's to take him
#: off the protected list, by default: the keep rule's protection floor (#124, its side #164), a
#: knob the hill-climb may raise for more protection and bring back down, never below this
#: (docs/AUTOPILOT.md section 6, #150).
PROTECTION_FLOOR = 0.0

#: The statuses each held slot accepts (see the module docstring for the sources). The order is
#: the order a player is placed in: the most restrictive slot first.
HELD_ACCEPTS: Mapping[str, frozenset[str]] = {
    "NA": frozenset({"NA"}),
    "IL": frozenset({"O", "OFS"}),
    "IL+": frozenset({"INJ", "O", "OFS", "GTD"}),
}
#: Slots whose players are off the active roster.
HELD = frozenset(HELD_ACCEPTS)
#: The held slots whose rule Yahoo's help page states for basketball; the others are unverified.
HELD_CONFIRMED = frozenset({"IL"})
#: Every status the eligibility table knows: Yahoo's feed (P, Q, D, O, NA), the help page's
#: (OFS) and the 2021 announcement's (INJ, GTD), and a suspension. Another is eligible nowhere.
KNOWN_STATUSES = frozenset({"P", "Q", "D", "O", "OFS", "INJ", "GTD", "SUSP", "NA"})
#: Gains below this are equal: the search stops on them and a re-solve must beat it to count.
EPS = 1e-9
#: An absence shorter than this many days keeps a player better than the best add on the bench.
SHORT_ABSENCE_DAYS = 7
#: An NBA team's games per day over a season (82 in about 174 days): the rate for the days the
#: schedule has not been read, for a team with no read day.
GAMES_PER_DAY = 82 / 174

Member = tuple[int, Player]

#: What a league's move values are in (#397): a one-win league's matchup odds, a points league's
#: (its one category's odds), or expected categories won.
MATCHUP, POINTS, CATEGORIES = "matchup", "points", "categories"


@dataclass(frozen=True)
class WeekSpan:
    """One week of a horizon: the days a move can still affect, and whom it is played against."""

    days: tuple[date, ...]
    this_week: bool
    #: The opponents: the named one, or the field (every other team of the league).
    opponents: tuple[wk.TeamWeek, ...]
    #: The week so far, mine and each opponent's in the same order (empty for a later week).
    so_far: Mapping[str, float] = field(default_factory=dict)
    so_far_theirs: tuple[Mapping[str, float], ...] = ()
    #: A weekly export's games for the week, by player (``project_week``'s ``games``).
    games: Mapping[int, int] | None = None


@dataclass(frozen=True)
class AddLimit:
    """The adds a week allows for moves that take effect in it (None: no limit)."""

    start: date
    end: date
    adds: int | None


@dataclass(frozen=True)
class Move:
    add: int
    #: The player dropped for him, or None when the add takes an open spot or a held-slot move.
    #: In a streaming plan (#136) the drop may be an earlier move's add.
    drop: int | None = None
    #: The day the move counts from, at or after the add's effective day (a streaming plan's
    #: step); None for the effective day itself, as every single move has it.
    day: date | None = None


@dataclass(frozen=True)
class MoveProblem:
    #: My active players: the drop candidates.
    roster: tuple[Member, ...]
    #: My players in held slots.
    held: tuple[Member, ...]
    #: Active roster spots: the league's slots less the held ones.
    spots: int
    #: Open held slots, by kind.
    held_open: Mapping[str, int]
    #: The available players with a projection.
    candidates: tuple[Member, ...]
    #: The day each candidate's move takes effect: the first day, or a claim's clear date.
    effective: Mapping[int, date]
    #: The first day a move can count (today, or tomorrow once today's games began).
    first_day: date
    rates: Mapping[int, wk.Rates]
    schedule: Mapping[date, frozenset[str]]
    slots: tuple[str, ...]
    #: Per-game values that order the starters.
    value: Mapping[int, float]
    #: The categories the odds are taken on (``fpts`` alone in a points league).
    cats: tuple[str, ...]
    points: Mapping[str, float] | None
    no_games: frozenset[int]
    #: The horizons by key (``week``, ``three``), each a sequence of weeks.
    horizons: Mapping[str, tuple[WeekSpan, ...]]
    #: The weekly add limits, this week's net of the adds already made.
    limits: tuple[AddLimit, ...] = ()
    held_accepts: Mapping[str, frozenset[str]] = field(default_factory=lambda: HELD_ACCEPTS)
    #: My players held out until a day: an O's or INJ's return date (#485), and a pending
    #: claim's add until his clear day (:func:`with_pending`).
    returns: Mapping[int, date] = field(default_factory=dict)
    #: The slot each of my held players sits in (``held``'s keys).
    held_slots: Mapping[int, str] = field(default_factory=dict)
    #: The keep rule's values (#124): each player's rest-of-season per-game value, mine and the
    #: candidates', Basketball Monster's line under the league's scorer whatever the system.
    season_value: Mapping[int, float] = field(default_factory=dict)
    #: The per-game value of an empty line under that scorer (a dead spot), and the pool's
    #: average (0 for a categories league's z-sums, the best players' mean in a points league).
    dead: float = 0.0
    average: float = 0.0
    #: The last day of the season's calendar.
    season_end: date | None = None
    #: Whether a return date after ``season_end`` is no return (#556, :func:`back_from`): the keep
    #: rule then does not protect that player for it, and the rest of the season counts nothing
    #: for them. The live build sets it (``api.season_moves.build``); off, the date stands however
    #: late it is, which is how the season simulator plays until it takes this in.
    late_return_is_none: bool = False
    #: By how much the best add's per-game value must beat a player's to unprotect him (a knob).
    floor: float = PROTECTION_FLOOR
    #: My players on Yahoo's can't-cut list, as the moves executor last read it on an add page
    #: (#220): the keep rule protects them.
    cantcut: frozenset[int] = frozenset()
    #: My players no move may drop: those the keep rule keeps (:func:`keep_rule`).
    kept: frozenset[int] = frozenset()
    #: The streaming plan's floor and its moves a day (knobs, #152); None for the stream's own
    #: defaults (``season.stream``).
    plan_floor: float | None = None
    daily_cap: int | None = None
    #: Fills first (#515, ``season.fills``): a plan's fills (moves with no drop) count against
    #: neither the day's cap nor the trim. Off unless the API's knob-file read sets it, so a
    #: problem built without the knob file (the season simulator's) plans as before.
    fills_first: bool = False
    #: The candidates on waivers: an add of one is a claim, which may be lost (#221).
    claims: frozenset[int] = frozenset()
    #: The adds of my claims placed and not yet processed (#360, :func:`with_pending`): on the
    #: roster from their clear day, and never a drop or a held-slot move before Yahoo's run.
    pending: frozenset[int] = frozenset()
    #: Whom each cleared held player's activation drops (#360, :func:`choose_activation`): the
    #: day's decision, by the queue's own score; one not named, or no longer active, falls back
    #: to the least valuable active player (:func:`comebacks`).
    activation: Mapping[int, int] = field(default_factory=dict)
    #: The held-slot moves my no-drop claims pending need beyond the open spots, made in the
    #: problem (#364, :func:`owe_held`): each player in it is held here, though Yahoo shows him
    #: active until the next moves pass moves him. In :func:`held_moves` order.
    il_owed: tuple[tuple[int, str], ...] = ()
    #: The stash threshold (#373, a knob, docs/AUTOPILOT.md section 6): the share of a returning
    #: player's value net of return by which the player who keeps the spot must beat it for him
    #: to leave (:func:`stash_ok`, :func:`guarded_pool`); None for no test, as before the reader.
    stash_threshold: float | None = None
    #: Whether the league's standings count one win per matchup (#397, ``SeasonSettings.one_win``):
    #: each week is then valued as the matchup's win odds, not its expected categories won.
    one_win: bool = False
    #: The flagged candidates' lifts (#435, ``season.lift``): on a lifted move (:func:`is_lifted`)
    #: the add plays on the lifted line. Empty: no lift, the moves as before.
    lifted: Mapping[int, Lift] = field(default_factory=dict)
    #: My marginal players (#435, :func:`marginal_of`): a lifted add's drop must be one of them,
    #: or nobody.
    marginal: frozenset[int] = frozenset()
    #: My players lifted toward their recent minutes (#547, ``season.lift.holds``): where a drop is
    #: weighed over the season each is valued on this line. ``season_value`` and ``drop_value``
    #: carry it already; :func:`season_line` and an activation's worth read it here. The week and
    #: the three weeks play ``rates`` as before. Empty: nobody lifted.
    holds: Mapping[int, Hold] = field(default_factory=dict)
    #: The lines the rest of the season is valued on (#486): the projection before the recent-form
    #: blend (``season.recent``), which ``rates`` carry. A 7- or 14-day window is no signal for a
    #: season, so the season guard and every rest-of-season figure read these
    #: (:func:`season_line`). None: ``rates``.
    season_rates: Mapping[int, wk.Rates] | None = None
    #: The per-game values a forced drop is chosen on (#486, the master's ruling of 2026-11-23):
    #: ``value``'s on the line before the blend, since a drop is permanent and a 7- or 14-day
    #: cold spell should not choose who goes (:func:`drop_value`). None: ``value``.
    drop_value: Mapping[int, float] | None = None
    #: The week's spread for the line's error and missed games (#487, ``season.spread``), the
    #: days ahead counted from ``first_day``; None: the week before #487. Only the team weeks take
    #: it; the decision log's figures (``decisions.move_projection``) count whole games.
    noise: wk.Noise | None = None


@dataclass(frozen=True)
class Pending:
    """A waiver claim of mine placed and not yet processed (#360): its add joins my roster on
    the claim's clear day, and its drop (None: an open spot) leaves it."""

    add: int
    player: Player
    drop: int | None
    day: date


def with_pending(problem: MoveProblem, pending: Sequence[Pending]) -> MoveProblem:
    """The problem as my roster stands once ``pending`` are made (#360): each claim's add on the
    roster, playing from its clear day, his drop off it, so every set, its spots, its drops and its
    comebacks are judged on the roster Yahoo's run will leave. A no-drop claim takes its active
    spot from now: anything else in it fails the claim. One beyond the open spots takes a held-slot
    move instead, made here (:func:`owe_held`, #364). A claim's drop plays until the clear day
    on Yahoo; here he is gone from now, alike in the base and in every set. The adds are out of
    the candidates and are :attr:`MoveProblem.pending`; whom the keep rule keeps is the caller's
    (it is read on this roster)."""
    if not pending:
        return problem
    drops = {c.drop for c in pending if c.drop is not None}
    adds = {c.add for c in pending}
    returns = dict(problem.returns)
    for c in pending:
        returns[c.add] = max(c.day, returns.get(c.add, c.day))
    folded = replace(
        problem,
        roster=(
            *(m for m in problem.roster if m[0] not in drops),
            *((c.add, c.player) for c in pending),
        ),
        held=tuple(m for m in problem.held if m[0] not in drops),
        held_slots={k: s for k, s in problem.held_slots.items() if k not in drops},
        candidates=tuple(m for m in problem.candidates if m[0] not in adds),
        effective={k: d for k, d in problem.effective.items() if k not in adds},
        claims=problem.claims - adds,
        returns=returns,
        pending=problem.pending | adds,
    )
    return owe_held(folded)


def owe_held(problem: MoveProblem) -> MoveProblem:
    """The problem with the held-slot moves its no-drop claims pending need made (#364): a
    roster over its active spots (:func:`overfull`) moves that many eligible players to an open
    held slot, in :func:`held_moves` order, as the next moves pass does on Yahoo. Each one then
    backs that claim alone: a later add finds the slot taken. When fewer can move than the roster
    is over, the rest stays over: a claim no move makes room for, which the re-judge cancels."""
    n = overfull(problem)
    owed = held_moves(problem)[:n] if n else []
    if not owed:
        return problem
    moved = dict(owed)
    players = dict(problem.roster)
    held_open = dict(problem.held_open)
    for _, slot in owed:
        held_open[slot] -= 1
    return replace(
        problem,
        roster=tuple(m for m in problem.roster if m[0] not in moved),
        held=(*problem.held, *((k, players[k]) for k, _ in owed)),
        held_slots={**problem.held_slots, **moved},
        held_open=held_open,
        il_owed=(*problem.il_owed, *owed),
    )


def overfull(problem: MoveProblem) -> int:
    """How many players the roster holds beyond its active spots (#360): a no-drop claim placed
    with no spot left for it once :func:`with_pending` counts the claims."""
    return max(0, len(problem.roster) - problem.spots)


def day_of(problem: MoveProblem, move: Move) -> date:
    """The day ``move`` counts from: its own day, else its add's effective day."""
    return move.day if move.day is not None else problem.effective[move.add]


def timeline(
    problem: MoveProblem, moves: Iterable[Move]
) -> tuple[dict[int, date], dict[int, date]]:
    """A set of dated moves as a roster timeline: the day each add is available from and the
    day each dropped player is gone from (a streaming plan's earlier add among them)."""
    available, gone = {}, {}
    for m in moves:
        day = day_of(problem, m)
        available[m.add] = day
        if m.drop is not None:
            # A churn's held drop goes first, on its own (#221).
            gone[m.drop] = problem.first_day if is_churn(problem, m) else day
    return available, gone


# --------------------------------------------------------------------------- eligibility
def eligible(
    status: str | None, slot: str, accepts: Mapping[str, frozenset[str]] = HELD_ACCEPTS
) -> bool:
    """Whether a player of ``status`` may sit in held slot ``slot``."""
    return status is not None and status in accepts.get(slot, frozenset())


def held_slots_for(
    status: str | None, accepts: Mapping[str, frozenset[str]] = HELD_ACCEPTS
) -> tuple[str, ...]:
    """The held slots a player of ``status`` may sit in, most restrictive first."""
    return tuple(slot for slot in accepts if eligible(status, slot, accepts))


def is_cleared(
    status: str | None, slot: str, accepts: Mapping[str, frozenset[str]] = HELD_ACCEPTS
) -> bool:
    """Whether a player of ``status`` sitting in held slot ``slot`` no longer fits it: he blocks
    every add until he is activated. The one test the move model, the moves payload and the
    lineup route all use."""
    return slot in HELD and not eligible(status, slot, accepts)


def cleared(problem: MoveProblem) -> list[tuple[int, str]]:
    """My held players whose status no longer fits their slot, each with the slot: each blocks
    every add until he is activated."""
    players = dict(problem.held)
    return [
        (key, slot)
        for key, slot in problem.held_slots.items()
        if key in players and is_cleared(players[key].status, slot, problem.held_accepts)
    ]


# --------------------------------------------------------------------------- spots and limits
def open_spots(problem: MoveProblem) -> int:
    """Active spots free now, without a drop or a held-slot move."""
    return max(0, problem.spots - len(problem.roster))


def held_moves(
    problem: MoveProblem, dropped: Iterable[int] = (), freed: Mapping[str, int] | None = None
) -> list[tuple[int, str]]:
    """The active players (not in ``dropped``) that could move to an open held slot, each with
    the slot, placed most restrictive slot first: the latest to return first, roster order
    breaking ties (:func:`stash_order`). ``freed`` are the held slots a set's churns open."""
    out_ = set(dropped)
    open_ = dict(problem.held_open)
    for slot, n in (freed or {}).items():
        open_[slot] = open_.get(slot, 0) + n
    out: list[tuple[int, str]] = []
    for key, player in stash_order(problem):
        if key in out_:
            continue
        for slot in problem.held_accepts:
            if open_.get(slot, 0) > 0 and eligible(player.status, slot, problem.held_accepts):
                open_[slot] -= 1
                out.append((key, slot))
                break
    return out


def stash_order(problem: MoveProblem) -> tuple[Member, ...]:
    """My active players in the order a held slot takes them: the latest to return first (one
    out for the season before any), roster order breaking ties. Kept on the problem once made:
    every feasibility check of the searches asks for it."""
    cached = problem.__dict__.get("_stash_order")
    if cached is not None:
        return cached

    def later(item: tuple[int, Member]) -> tuple[int, int, int]:
        i, (key, player) = item
        back = back_from(problem, key, player)
        return (0, 0, i) if back is None else (1, -back.toordinal(), i)

    # A claim's add is not mine before Yahoo's run: he cannot go to a held slot (#360).
    mine = [(i, m) for i, m in enumerate(problem.roster) if m[0] not in problem.pending]
    order = tuple(m for _, m in sorted(mine, key=later))
    object.__setattr__(problem, "_stash_order", order)
    return order


def held_kinds(problem: MoveProblem) -> tuple[str, ...]:
    """The league's held slot kinds, each of its slots open or taken, in placement order."""
    kinds = set(problem.held_open) | set(problem.held_slots.values())
    order = list(problem.held_accepts)
    return tuple(sorted(kinds, key=lambda s: (order.index(s) if s in order else len(order), s)))


@dataclass(frozen=True)
class Room:
    """The room an add without a drop has (#187)."""

    #: Active spots free now (:func:`open_spots`).
    open_spots: int
    #: Every held kind of the league with its open slots, a full one at zero.
    held_open: Mapping[str, int]
    #: My active players whose status fits one of those kinds, open or full, in the order a
    #: held slot takes them (:func:`stash_order`).
    eligible: tuple[int, ...]


def room(problem: MoveProblem) -> Room:
    """The room an add without a drop has today: the open active spots, the open slots of each
    held kind and who could go to one. It states the problem; the search decides the moves."""
    kinds = held_kinds(problem)
    accepts = problem.held_accepts
    return Room(
        open_spots(problem),
        {k: problem.held_open.get(k, 0) for k in kinds},
        tuple(
            key
            for key, player in stash_order(problem)
            if any(eligible(player.status, k, accepts) for k in kinds)
        ),
    )


def limit_of(problem: MoveProblem, day: date) -> AddLimit | None:
    return next((lim for lim in problem.limits if lim.start <= day <= lim.end), None)


def is_churn(problem: MoveProblem, move: Move) -> bool:
    """Whether ``move`` drops a held player (#221)."""
    return move.drop is not None and move.drop in problem.held_slots


def needs_spot(problem: MoveProblem, move: Move) -> bool:
    """Whether ``move``'s add needs an active spot of its own: no drop, or a held player's (a
    churn frees a held slot, not an active one)."""
    return move.drop is None or is_churn(problem, move)


def freed_by(problem: MoveProblem, moves: Iterable[Move]) -> dict[str, int]:
    """The held slots a set's churns open, by kind."""
    out: dict[str, int] = {}
    for m in moves:
        slot = problem.held_slots.get(m.drop) if m.drop is not None else None
        if slot is not None:
            out[slot] = out.get(slot, 0) + 1
    return out


def churn_ok(problem: MoveProblem, move: Move) -> bool:
    """Whether a churn may be offered (#221, the ruling's first answer): its add lands at once
    (a free agent), or the held player is worth nothing net of his return, so a lost claim
    costs nothing."""
    if move.add not in problem.claims or move.drop is None:
        return True
    player = dict(problem.held).get(move.drop)
    net = None if player is None else net_of_return(problem, move.drop, player)
    return net is not None and net <= EPS


def feasible(problem: MoveProblem, moves: Sequence[Move]) -> bool:
    """Whether the moves fit: distinct adds and drops, each add with a drop of an active player,
    or an active spot (an open one, or one a held-slot move of a player not dropped frees,
    churns' freed slots included), each churn allowed (:func:`churn_ok`), each drop of a returning
    player allowed by the stash threshold (:func:`stash_ok`, #373), and each week's adds within its
    limit."""
    adds = [m.add for m in moves]
    drops = [m.drop for m in moves if m.drop is not None]
    if len(set(adds)) < len(adds) or len(set(drops)) < len(drops):
        return False
    if any(is_churn(problem, m) and not churn_ok(problem, m) for m in moves):
        return False
    if problem.stash_threshold is not None and not all(stash_ok(problem, m) for m in moves):
        return False
    need = sum(1 for m in moves if needs_spot(problem, m))
    if need > open_spots(problem) + len(held_moves(problem, drops, freed_by(problem, moves))):
        return False
    counts: dict[AddLimit, int] = {}
    for m in moves:
        lim = limit_of(problem, day_of(problem, m))
        if lim is not None and lim.adds is not None:
            counts[lim] = counts.get(lim, 0) + 1
            if counts[lim] > lim.adds:
                return False
    return True


#: A test every set searched must pass beside :func:`feasible` (the season guard's,
#: :func:`season_guard`).
Allowed = Callable[[Sequence[Move]], bool]
#: A set's rest of the season, the searches' tie-break (#221): :func:`season_total`'s.
Season = Callable[[Sequence[Move]], float]


def measure_of(problem: MoveProblem) -> str:
    """What ``problem``'s values are in: :data:`MATCHUP` in a one-win league (#397), else
    :data:`POINTS` or :data:`CATEGORIES` by its scoring."""
    if problem.one_win:
        return MATCHUP
    return POINTS if problem.points else CATEGORIES


def admitted(problem: MoveProblem, moves: Sequence[Move], allowed: Allowed | None) -> bool:
    """:func:`feasible`, and allowed by ``allowed`` when a guard is given."""
    return feasible(problem, moves) and (allowed is None or allowed(moves))


def season_total(ros: Callable[[Move], float | None], moves: Iterable[Move]) -> tuple[float, bool]:
    """A set's rest of the season by ``ros`` (each move's own value, None for none) and whether
    the total is partial: a move without a value counts as zero."""
    values = [ros(m) for m in moves]
    return sum(v for v in values if v is not None), any(v is None for v in values)


def season_guard(ros: Callable[[Move], float | None]) -> Allowed:
    """The season guard (#164): a set is allowed when its rest of the season
    (:func:`season_total`) is zero or more. A move without a value neither blocks the set nor
    pays for the rest of it."""

    def allowed(moves: Sequence[Move]) -> bool:
        return season_total(ros, moves)[0] >= -EPS

    return allowed


def held_used(problem: MoveProblem, moves: Sequence[Move]) -> list[tuple[int, str]]:
    """The held-slot moves a set of moves needs: its adds that need an active spot
    (:func:`needs_spot`) beyond the open spots."""
    need = sum(1 for m in moves if needs_spot(problem, m)) - open_spots(problem)
    if need <= 0:
        return []
    drops = [m.drop for m in moves if m.drop is not None]
    return held_moves(problem, drops, freed_by(problem, moves))[:need]


@dataclass(frozen=True)
class Comeback:
    """A player moved to a held slot who comes back inside a horizon, and whom he sends."""

    player: int
    slot: str
    day: date
    #: Today's activation: the problem's ``activation`` (#360, chosen on the queue's score);
    #: otherwise the least valuable active player on that day, by per-game value (maybe himself).
    drop: int
    #: A player already in a held slot whose return is charged (#221), not a set's held move.
    returning: bool = False


def dated(problem: MoveProblem, key: int) -> bool:
    """Whether ``key``'s ``returns`` entry is his return date (#485), not a pending
    claim's clear day (:func:`with_pending`): a later week then plays a dated O or INJ from it."""
    return key in problem.returns and key not in problem.pending


def comes_back(
    problem: MoveProblem, key: int, player: Player, spans: Sequence[WeekSpan]
) -> date | None:
    """The day ``player`` comes back inside ``spans``: the first day of the first week the out
    rule (or a weekly export's games) lets him play, or his return date when later; None when
    he stays out through them."""
    back = problem.returns.get(key)
    for span in spans:
        if span.games is not None and key in span.games:
            out = span.games[key] <= 0
        else:
            out = wk.is_out(player, span.this_week, key in problem.no_games, dated(problem, key))
        days = [d for d in span.days if back is None or d >= back]
        if not out and days:
            return days[0]
    return None


def returning(
    problem: MoveProblem, key: str, dropped: Iterable[int] = ()
) -> list[tuple[date, int, str]]:
    """My held players (not cleared, not in ``dropped``) who come back inside horizon ``key``,
    each with his day back and his slot (#221)."""
    out_ = set(dropped) | {k for k, _ in cleared(problem)}
    out = []
    for k, player in problem.held:
        slot = problem.held_slots.get(k)
        if k in out_ or slot is None:
            continue
        day = comes_back(problem, k, player, problem.horizons[key])
        if day is not None:
            out.append((day, k, slot))
    return out


def comebacks(problem: MoveProblem, key: str, moves: Iterable[Move]) -> list[Comeback]:
    """The deferred drops of ``moves`` over horizon ``key``: each held-slot move whose player
    comes back inside it sends the least valuable active player then, him included; each held
    player whose status cleared (:func:`cleared`) does so on the first day, moves or none, unless
    the set leaves an active spot open for them (#403: a comeback needs a drop only with no room,
    #318) or ``problem.activation`` names their drop (#360) and that player is still active; and
    each held player not dropped who comes back inside it (:func:`returning`) does so on his
    day back, unless the set leaves an active spot open for him (#221). A returning player the
    stash threshold keeps is not sent while another can go (:func:`guarded_pool`, #373)."""
    moves = list(moves)
    held = held_used(problem, moves)
    back_now = cleared(problem)
    dropped = {m.drop for m in moves if m.drop is not None}
    back_later = returning(problem, key, dropped)
    if not held and not back_now and not back_later:
        return []
    players = dict(problem.roster)
    # A streaming plan's add that a later step drops is not there to send.
    active = [k for k, _ in problem.roster if k not in dropped]
    active += [m.add for m in moves if m.add not in dropped]
    # The active spots the set leaves open: a returning player takes one before he sends anyone.
    spare = problem.spots - (len(active) - len(held))
    active += [k for k, _ in back_now]
    backs = [(problem.first_day, k, slot, False) for k, slot in back_now]
    for k, slot in held:
        day = comes_back(problem, k, players[k], problem.horizons[key])
        if day is not None:
            backs.append((day, k, slot, False))
    backs += [(day, k, slot, True) for day, k, slot in back_later]
    now = {k for k, _ in back_now}
    out: list[Comeback] = []
    for day, k, slot, back in sorted(backs):
        if back:
            active.append(k)
        # A cleared or returning player takes an open active spot before anyone is sent (#221,
        # #403): only a held-slot move's return always sends one.
        if (back or k in now) and spare > 0:
            spare -= 1
            continue
        # Today's activation is the day's decision (#360), while its drop is still there to send.
        chosen = problem.activation.get(k) if k in now and not back else None
        if chosen is not None and chosen in active and chosen not in problem.pending:
            active.remove(chosen)
            out.append(Comeback(k, slot, day, chosen, back))
            continue
        # Never a player the keep rule keeps, while another can go, and never a pending claim's
        # add, who is not mine before Yahoo's run (#360).
        pool = (
            [x for x in active if x not in problem.kept and x not in problem.pending]
            or [x for x in active if x not in problem.pending]
            or active
        )
        # A returning player the stash threshold keeps goes only when no one else can (#373).
        pool = guarded_pool(problem, pool, day)
        weakest = min(pool, key=lambda x: (drop_value(problem, x), str(x)))
        active.remove(weakest)
        out.append(Comeback(k, slot, day, weakest, back))
    return out


#: A set's or plan's worth with today's activations made: what :func:`choose_activation` ranks
#: on. A value, not a gain: the base changes with the drop.
Objective = Callable[["Evaluator", Sequence[Move]], float]
#: A cleared player ``k`` kept for a drop ``d``, over the rest of the season: ``k``'s worth less
#: ``d``'s (None when either has no line). The season guard reads it as the move "k for d".
Worth = Callable[[int, int], float | None]


def choose_activation(
    problem: MoveProblem,
    objective: Objective,
    worth: Worth | None = None,
    moves: Sequence[Move] = (),
) -> dict[int, int]:
    """Whom each cleared held player's activation drops today (#360): of the active players
    no move of ``moves`` drops, the keep rule does not keep and no pending claim adds (he is not
    mine before Yahoo's run), and himself, the one whose drop
    leaves ``moves`` worth the most by ``objective`` (the queue's own score that day, the user's
    ruling on #360), with the activations chosen before it made; a step of ``moves`` that drops
    the player is left out of his value, since it can no longer run. A drop the season guard
    would refuse (``worth``: the returning player worth less than him over the season) is never
    chosen while another is allowed; if none is, the drop worth least over the season goes.
    Ties on the objective go to the season. A returning player the stash threshold keeps is left
    out while another can go (:func:`guarded_pool`, #373). With every active player kept nothing is chosen, and
    :func:`comebacks` falls back to the least valuable one. Several cleared players are taken in
    roster order."""
    back_now = cleared(problem)
    if not back_now:
        return {}
    taken = {m.drop for m in moves if m.drop is not None}
    active = [k for k, _ in problem.roster if k not in taken]
    like = Evaluator(problem)
    chosen: dict[int, int] = {}
    for k, _ in back_now:
        pool = [
            x
            for x in active
            if x not in problem.kept and x not in problem.pending and x not in chosen.values()
        ]
        if k not in problem.kept:
            pool.append(k)
        # A returning player the stash threshold keeps, while another can go (#373).
        pool = guarded_pool(problem, pool, problem.first_day)
        if not pool:
            continue
        scored: list[tuple[int, float, float | None]] = []
        for d in pool:
            p = replace(problem, activation={**chosen, k: d})
            steps = [m for m in moves if m.drop != d]
            season = 0.0 if d == k else (worth(k, d) if worth is not None else None)
            scored.append((d, objective(Evaluator(p, like), steps), season))
        allowed = [x for x in scored if x[2] is None or x[2] >= -EPS]
        if allowed:
            top = max(v for _, v, _ in allowed)
            near = [x for x in allowed if x[1] >= top - EPS]
            best = max(near, key=lambda x: (x[2] if x[2] is not None else 0.0, -x[0]))
        else:
            best = max(scored, key=lambda x: (x[2] or 0.0, x[1], -x[0]))
        chosen[k] = best[0]
    return chosen


# --------------------------------------------------------------------------- the keep rule
def back_from(problem: MoveProblem, key: int, player: Player) -> date | None:
    """The day ``player`` is back, as the keep rule reads it, never before his own first day (a
    candidate's move's): the day the move model brings him back inside the horizons
    (:func:`comes_back`: an O next Monday, a weekly export's games, a later return date); else
    his return date; else None when he does not return this season (OFS, INJ, SUSP or NA with
    no return date, or a date past the season's last day under ``late_return_is_none``), and the day after the horizons for
    one out through them all."""
    if player.status == "OFS":
        return None
    start = problem.effective.get(key, problem.first_day)
    spans = (*problem.horizons.get("week", ()), *problem.horizons.get("three", ()))
    day = comes_back(problem, key, player, spans)
    if day is not None:
        return max(start, day)
    ret = problem.returns.get(key)
    if ret is not None:
        end = problem.season_end
        if problem.late_return_is_none and end is not None and ret > end:
            return None
        return max(start, ret)
    if player.status in wk.OUT_ALL:
        return None
    last = max((d for span in spans for d in span.days), default=start)
    return max(start, last + timedelta(days=1))


def games_ahead(problem: MoveProblem, nba_team: str | None, start: date) -> tuple[int, float]:
    """The games ``nba_team`` plays from ``start`` to the season's last day, apart: the
    schedule's on the days it was read, and the team's rate over its read days on the others
    (:data:`GAMES_PER_DAY` when no day was read), extrapolated."""
    end = problem.season_end
    if end is None or not nba_team or start > end:
        return 0, 0.0
    read = list(problem.schedule)
    rate = sum(nba_team in problem.schedule[d] for d in read) / len(read) if read else 0.0
    rate = rate if read else GAMES_PER_DAY
    inside = [d for d in read if start <= d <= end]
    unread = (end - start).days + 1 - len(inside)
    return sum(nba_team in problem.schedule[d] for d in inside), unread * rate


def games_left(problem: MoveProblem, nba_team: str | None, start: date) -> float:
    """The games ``nba_team`` plays from ``start`` to the season's last day (:func:`games_ahead`,
    read and extrapolated together)."""
    read, extrapolated = games_ahead(problem, nba_team, start)
    return read + extrapolated


def net_of_return(problem: MoveProblem, key: int, player: Player) -> float | None:
    """His value net of return: his per-game value above a dead spot times his games from his
    return to the season's last day; 0 when he does not return, None without a season value.
    It ranks the IL, is shown, and is what the stash threshold weighs (#373, :func:`stash_ok`);
    the keep rule never protects on it."""
    value = problem.season_value.get(key)
    if value is None:
        return None
    back = back_from(problem, key, player)
    if back is None:
        return 0.0
    return (value - problem.dead) * games_left(problem, player.nba_team, back)


# --------------------------------------------------------------------------- the stash threshold
def _players(problem: MoveProblem) -> dict[int, Player]:
    """Every player of the problem by key: mine, active and held, and the candidates."""
    cached = problem.__dict__.get("_players")
    if cached is None:
        cached = {**dict(problem.candidates), **dict(problem.held), **dict(problem.roster)}
        object.__setattr__(problem, "_players", cached)
    return cached


def worth_from(problem: MoveProblem, key: int, day: date) -> float | None:
    """What ``key`` is worth from ``day`` to the season's last day, in :func:`net_of_return`'s
    units: his per-game value above a dead spot times his games from then; None without a
    season value (#373)."""
    value = problem.season_value.get(key)
    player = _players(problem).get(key)
    if value is None or player is None:
        return None
    return (value - problem.dead) * games_left(problem, player.nba_team, day)


def returning_net(problem: MoveProblem, key: int) -> float | None:
    """A returning player's value net of return (#373), the figure the stash threshold weighs:
    a player of mine (active or held) out now (back after the first day, his status not cleared,
    not a pending claim's add) who is back this season and worth something then; None for anyone
    else."""
    cached = problem.__dict__.get("_returning")
    if cached is None:
        cached = {}
        object.__setattr__(problem, "_returning", cached)
    if key in cached:
        return cached[key]
    mine = {**dict(problem.held), **dict(problem.roster)}
    player = mine.get(key)
    net: float | None = None
    # A pending claim's add is arriving, not out (#360).
    gone = {k for k, _ in cleared(problem)} | problem.pending
    if player is not None and key not in gone:
        back = back_from(problem, key, player)
        if back is not None and back > problem.first_day:
            r = net_of_return(problem, key, player)
            net = r if r is not None and r > EPS else None
    cached[key] = net
    return net


def stash_clears(problem: MoveProblem, worth: float | None, net: float) -> bool:
    """Whether ``worth``, what the player keeping the spot is worth, beats a returning player's
    value net of return ``net`` by the stash threshold's share: ``worth > (1 + t) * net``. An
    alternative with no season value never does (#373)."""
    t = problem.stash_threshold
    if t is None:
        return True
    return worth is not None and worth > (1.0 + t) * net + EPS


def stash_ok(problem: MoveProblem, move: Move) -> bool:
    """Whether ``move`` may drop its player under the stash threshold (#373): always with no
    threshold or when the drop is not a returning player (:func:`returning_net`); else only when
    the add, from the day the move counts, beats his value net of return by the threshold's share
    (:func:`stash_clears`). The plain drop of an active player out and a churn's held drop alike."""
    if problem.stash_threshold is None or move.drop is None:
        return True
    net = returning_net(problem, move.drop)
    if net is None:
        return True
    return stash_clears(problem, worth_from(problem, move.add, day_of(problem, move)), net)


def guarded_pool(problem: MoveProblem, pool: Sequence[int], day: date) -> list[int]:
    """A forced drop's candidates on ``day`` under the stash threshold (#373): each returning
    player (:func:`returning_net`) is left out unless the weakest of the others by per-game value,
    the one who would go instead, beats his value net of return by the threshold's share
    (:func:`stash_clears`) from that day. With no threshold, or no one else in the pool, the pool
    as it is: the drop is still made."""
    pool = list(pool)
    if problem.stash_threshold is None:
        return pool
    others = [x for x in pool if returning_net(problem, x) is None]
    if not others or len(others) == len(pool):
        return pool
    instead = min(others, key=lambda x: (drop_value(problem, x), str(x)))
    worth = worth_from(problem, instead, day)
    return [
        x
        for x in pool
        if (net := returning_net(problem, x)) is None or stash_clears(problem, worth, net)
    ]


@dataclass(frozen=True)
class Kept:
    """The keep rule on one of my players."""

    player: int
    #: His rest-of-season per-game value (None: no line) and the day he is back.
    value: float | None
    back: date | None
    #: Above the pool's average; not beaten by the best add's by the floor; back this season.
    net_positive: bool
    beats_best: bool
    returns: bool
    #: All three, or on Yahoo's can't-cut list; or the last two and back within
    #: :data:`SHORT_ABSENCE_DAYS` (on the bench).
    protected: bool
    bench: bool
    #: On Yahoo's can't-cut list (#220).
    cantcut: bool = False


@dataclass(frozen=True)
class KeepRule:
    #: The best available add by rest-of-season per-game value, and that value.
    best: int | None
    best_value: float | None
    floor: float
    #: The rule on each of my active players.
    players: Mapping[int, Kept]
    #: The rule on each of my held players (#221): one it keeps is never a churn's drop.
    held: Mapping[int, Kept] = field(default_factory=dict)

    @property
    def kept(self) -> frozenset[int]:
        """The players no move may drop, active and held."""
        rows = [*self.players.items(), *self.held.items()]
        return frozenset(k for k, x in rows if x.protected or x.bench)


def kept_of(
    problem: MoveProblem, key: int, player: Player, best_value: float | None, floor: float
) -> Kept:
    """The keep rule's three tests on ``player`` against the best add's value; a player on
    Yahoo's can't-cut list is protected whatever they say."""
    value = problem.season_value.get(key)
    back = back_from(problem, key, player)
    net = value is not None and value > problem.average
    beats = value is not None and (best_value is None or value + floor > best_value)
    returns = back is not None
    cut = key in problem.cantcut
    protected = (net and beats and returns) or cut
    away = back is not None and 0 < (back - problem.first_day).days < SHORT_ABSENCE_DAYS
    bench = not protected and beats and away
    return Kept(key, value, back, net, beats, returns, protected, bench, cut)


def keep_rule(problem: MoveProblem) -> KeepRule:
    """The keep rule on my active players, and apart on my held ones (#221), against the best
    available add (by rest-of-season per-game value, among the candidates with a line)."""
    priced = [
        (c, problem.season_value[c]) for c, _ in problem.candidates if c in problem.season_value
    ]
    best = max(priced, key=lambda x: (x[1], -x[0]), default=None)
    best_value = best[1] if best else None
    return KeepRule(
        best[0] if best else None,
        best_value,
        problem.floor,
        {k: kept_of(problem, k, pl, best_value, problem.floor) for k, pl in problem.roster},
        {k: kept_of(problem, k, pl, best_value, problem.floor) for k, pl in problem.held},
    )


def marginal_of(problem: MoveProblem, n: int) -> frozenset[int]:
    """My ``n`` marginal players (#435): the active players no rule keeps, lowest by the keep
    rule's rest-of-season per-game value (one with no line lowest of all)."""
    if n <= 0:
        return frozenset()
    free = [k for k, _ in problem.roster if k not in problem.kept]
    values = problem.season_value
    free.sort(key=lambda k: (values[k] if k in values else float("-inf"), k))
    return frozenset(free[:n])


def is_lifted(problem: MoveProblem, add: int, drop: int | None) -> bool:
    """Whether a move adding ``add`` for ``drop`` plays the add on the lifted line (#435): the add
    is lifted, and the move drops one of my marginal players or nobody (an open spot or a held-slot
    move). A churn's held drop, a plan step's earlier add or any other player is not marginal."""
    return add in problem.lifted and (drop is None or drop in problem.marginal)


def line_of(problem: MoveProblem, add: int, drop: int | None) -> wk.Rates | None:
    """The line a move adding ``add`` for ``drop`` plays the add on: the lifted one on a lifted
    move, else the add's own."""
    if is_lifted(problem, add, drop):
        return problem.lifted[add].rates
    return problem.rates.get(add)


def drop_value(problem: MoveProblem, key: int) -> float:
    """Player ``key``'s per-game value as a forced drop weighs it (#486): on the line before the
    recent-form blend, a lifted player of mine's on the lifted one (#547, ``drop_value``), else
    the starters' ``value``; 0 with neither."""
    values = problem.drop_value if problem.drop_value is not None else problem.value
    return values.get(key, 0.0)


def season_line(problem: MoveProblem, add: int, drop: int | None, key: int) -> wk.Rates | None:
    """The line player ``key`` of a move adding ``add`` for ``drop`` is valued on over the rest
    of the season (#486): a lifted add's lifted line (the lift is made on the line before the
    blend), a drop of mine's lifted one (#547, ``holds``), else the line before the recent-form
    blend (``season_rates``)."""
    if key == add and is_lifted(problem, add, drop):
        return problem.lifted[add].rates
    if key in problem.holds:
        return problem.holds[key].rates
    lines = problem.season_rates if problem.season_rates is not None else problem.rates
    return lines.get(key)


def rates_with(problem: MoveProblem, moves: Iterable[Move]) -> Mapping[int, wk.Rates]:
    """The lines ``moves`` are played on: the problem's, each lifted move's add on the lifted
    line (#435). The problem's own mapping when no move is lifted."""
    if not problem.lifted:
        return problem.rates
    up = {m.add: problem.lifted[m.add].rates for m in moves if is_lifted(problem, m.add, m.drop)}
    return {**problem.rates, **up} if up else problem.rates


# --------------------------------------------------------------------------- the IL advice
#: The advice for one of my players with an absence (#124, "can and should").
STASH, IL_FULL, BENCH, DROPPABLE = "stash", "il_full", "bench", "droppable"


@dataclass(frozen=True)
class Leave:
    """Who should leave a full held slot for an eligible active player."""

    player: int
    slot: str
    #: ``activate`` (a cleared occupant: the weakest active player is dropped) or ``drop``.
    how: str
    #: The player the move drops: the weakest active one, or the occupant himself.
    drop: int
    #: The occupant's value net of return, and whether the keep rule would protect him.
    net: float | None
    protected: bool


@dataclass(frozen=True)
class Advice:
    player: int
    status: str | None
    back: date | None
    #: The league's held slots his status allows, and the one the held move gives him (None:
    #: none open).
    slots: tuple[str, ...]
    slot: str | None
    protected: bool
    bench: bool
    #: His value net of return (:func:`net_of_return`).
    net: float | None
    #: :data:`STASH`, :data:`IL_FULL`, :data:`BENCH` or :data:`DROPPABLE`.
    advice: str
    leave: Leave | None = None


def leave_for(problem: MoveProblem, kinds: Iterable[str], rule: KeepRule) -> Leave | None:
    """Who should leave a full held slot of ``kinds``: a cleared occupant first, activated with
    the weakest active player dropped as his comeback drops him, else the occupant with the
    least value net of return, dropped; protected or not, marked."""
    kinds = set(kinds)
    held = dict(problem.held)
    sitting = [(k, s) for k, s in problem.held_slots.items() if s in kinds and k in held]
    if not sitting:
        return None
    back_now = [(k, s) for k, s in cleared(problem) if s in kinds]
    if back_now:
        k, s = back_now[0]
        sends = {c.player: c.drop for c in comebacks(problem, "week", ())}
        return Leave(k, s, "activate", sends.get(k, k), None, False)

    def net(item: tuple[int, str]) -> tuple[float, int]:
        k, _ = item
        v = net_of_return(problem, k, held[k])
        return (v if v is not None else 0.0, k)

    k, s = min(sitting, key=net)
    who = kept_of(problem, k, held[k], rule.best_value, rule.floor)
    return Leave(k, s, "drop", k, net((k, s))[0], who.protected)


def stash_advice(problem: MoveProblem, rule: KeepRule) -> list[Advice]:
    """For each of my active players with an absence (back after the first day, or not this
    season; a doubt who may play today is none): whether a held slot takes him, whether one is
    open, and what to do. A protected player goes to the open slot (:data:`STASH`), names who should leave a
    full one (:data:`IL_FULL`), or waits on the bench (:data:`BENCH`) when no slot takes him; a
    player the short-absence rule keeps waits on the bench; any other may be dropped
    (:data:`DROPPABLE`): the search decides."""
    assigned = dict(held_moves(problem))
    kinds = held_kinds(problem)
    out: list[Advice] = []
    for key, player in problem.roster:
        k = rule.players[key]
        if k.back is not None and k.back <= problem.first_day:
            continue
        slots = tuple(s for s in held_slots_for(player.status, problem.held_accepts) if s in kinds)
        slot = assigned.get(key)
        leave = None
        if k.protected and slot is not None:
            advice = STASH
        elif k.protected and slots:
            advice, leave = IL_FULL, leave_for(problem, slots, rule)
        elif k.protected or k.bench:
            advice = BENCH
        else:
            advice = DROPPABLE
        net = net_of_return(problem, key, player)
        out.append(
            Advice(
                key, player.status, k.back, slots, slot, k.protected, k.bench, net, advice, leave
            )
        )
    return out


# --------------------------------------------------------------------------- the value
class Valued(Protocol):
    """What the searches value sets with: the :class:`Evaluator`, or a weighted horizon over it
    (the strategy engine's, #110)."""

    problem: MoveProblem
    #: The value of no moves on each horizon the searches may be asked about.
    base: Mapping[str, float]

    def value(self, key: str, moves: Iterable[Move]) -> float: ...

    def gain(self, key: str, moves: Iterable[Move]) -> float: ...


class Evaluator:
    """Values of move sets over the problem's horizons, remembered: the searches and their
    re-solves visit the same sets many times."""

    def __init__(self, problem: MoveProblem, like: Evaluator | None = None) -> None:
        """``like``: an evaluator of the same horizons, whose opponents' finals are taken as
        they are (a choice of activation changes my roster only, #360)."""
        self.problem = problem
        self._by_id = dict(problem.candidates)
        self._memo: dict[tuple[str, frozenset[Move]], float] = {}
        # The opponents' finals never change with my moves: once per week.
        self._theirs = (
            like._theirs
            if like is not None
            else {
                id(span): [
                    wk.finals(opp, so_far, problem.cats)
                    for opp, so_far in zip(
                        span.opponents,
                        span.so_far_theirs or tuple({} for _ in span.opponents),
                        strict=True,
                    )
                ]
                for spans in problem.horizons.values()
                for span in spans
            }
        )
        self.base = {key: self.value(key, ()) for key in problem.horizons}

    def value(self, key: str, moves: Iterable[Move]) -> float:
        """Expected categories won over horizon ``key`` with ``moves`` made, summed over its weeks;
        in a one-win league (``one_win``) the matchup's win odds, summed over its weeks."""
        moves = frozenset(moves)
        memo = (key, moves)
        if memo not in self._memo:
            members, available, gone = self._after(key, moves)
            rates = rates_with(self.problem, moves)
            self._memo[memo] = sum(
                self._week(span, members, available, gone, rates)
                for span in self.problem.horizons[key]
            )
        return self._memo[memo]

    def gain(self, key: str, moves: Iterable[Move]) -> float:
        return self.value(key, moves) - self.base[key]

    def _after(
        self, key: str, moves: frozenset[Move]
    ) -> tuple[list[Member], dict[int, date], dict[int, date]]:
        """The members with ``moves`` made, the day each add is available from and the day each
        dropped player is gone from (the comebacks' drops among them)."""
        p = self.problem
        available, gone = timeline(p, moves)
        for c in comebacks(p, key, moves):
            gone[c.drop] = c.day
        adds = [(m.add, self._by_id[m.add]) for m in moves]
        return [*p.held, *p.roster, *adds], available, gone

    def roster_with(
        self, key: str, moves: Iterable[Move]
    ) -> tuple[list[Member], dict[int, date], dict[int, date]]:
        """My roster as horizon ``key`` is valued with ``moves`` made, held players included: the
        members, the day each add is available from and the day each player is gone from (#550)."""
        return self._after(key, frozenset(moves))

    def odds(self, key: str, moves: Iterable[Move]) -> list[list[list[wk.CategoryOdds]]]:
        """Each week's category odds over horizon ``key`` with ``moves`` made, one list per
        opponent."""
        moves = frozenset(moves)
        members, available, gone = self._after(key, moves)
        rates = rates_with(self.problem, moves)
        return [
            self._odds(span, members, available, gone, rates) for span in self.problem.horizons[key]
        ]

    def mine(self, key: str, moves: Iterable[Move]) -> list[wk.TeamWeek]:
        """My projected week for each week of horizon ``key`` with ``moves`` made."""
        moves = frozenset(moves)
        members, available, gone = self._after(key, moves)
        rates = rates_with(self.problem, moves)
        return [
            project_mine(self.problem, span, members, gone, available, rates=rates)
            for span in self.problem.horizons[key]
        ]

    def _week(
        self,
        span: WeekSpan,
        members: Sequence[Member],
        available: Mapping[int, date],
        gone: Mapping[int, date],
        rates: Mapping[int, wk.Rates] | None = None,
    ) -> float:
        odds = self._odds(span, members, available, gone, rates)
        if not odds:
            return 0.0
        won = wk.matchup_won if self.problem.one_win else wk.expected_won
        return sum(won(o) for o in odds) / len(odds)

    def _odds(
        self,
        span: WeekSpan,
        members: Sequence[Member],
        available: Mapping[int, date],
        gone: Mapping[int, date],
        rates: Mapping[int, wk.Rates] | None = None,
    ) -> list[list[wk.CategoryOdds]]:
        if not span.opponents:
            return []
        mine = project_mine(self.problem, span, members, gone, available, rates=rates)
        finals = wk.finals(mine, span.so_far, self.problem.cats)
        return [wk.odds_of(finals, theirs, self.problem.cats) for theirs in self._theirs[id(span)]]


def project_mine(
    problem: MoveProblem,
    span: WeekSpan,
    members: Sequence[Member] | None = None,
    gone: Mapping[int, date] | None = None,
    available: Mapping[int, date] | None = None,
    chosen: Mapping[date, Collection[int]] | None = None,
    rates: Mapping[int, wk.Rates] | None = None,
    spots: int | None = None,
) -> wk.TeamWeek:
    """My week over ``span`` with ``members`` (my roster, held slots included, when None), each
    player in ``gone`` stopped from his day on (a drop): his starts go to the bench. An add
    plays from his day in ``available`` (a dated move's, #136), else from his effective day.
    ``chosen`` ranks a day's named starters first (the recommended lineup's crowded days, #314:
    the Matchup and Season views; the moves keep ``value``'s starters). ``rates`` are the lines
    played on (:func:`rates_with`, #435), the problem's when None; the starters' order stays
    ``value``'s. ``spots`` makes a later week's roster legal (``weekly.legal``, #485: the season
    outlook's later weeks); the moves leave it None, their comebacks keeping the roster legal."""
    p = problem
    return wk.project_week(
        [*p.held, *p.roster] if members is None else members,
        p.rates if rates is None else rates,
        span.days,
        p.schedule,
        p.slots,
        p.value,
        span.this_week,
        games=span.games,
        points=p.points,
        no_games=p.no_games,
        available_from={**p.effective, **p.returns, **(available or {})},
        gone_from=gone or {},
        chosen=chosen,
        returns={k: d for k, d in p.returns.items() if dated(p, k)},
        spots=spots,
        noise=p.noise,
        today=p.first_day,
    )


# --------------------------------------------------------------------------- one move
def drop_options(
    problem: MoveProblem, taken: Sequence[Move] = (), keep: Iterable[int] = ()
) -> list[int | None]:
    """Whom one more add can replace given the moves ``taken``: nobody (an open spot or a
    held-slot move), every active player not dropped, kept (``keep``) or kept by the keep rule
    (``problem.kept``), and after them every such held player whose status has not cleared, a
    churn's drop (#221; :func:`feasible` says whether the churn is allowed)."""
    dropped = {m.drop for m in taken} | set(keep) | problem.kept
    back_now = {k for k, _ in cleared(problem)}
    held = [k for k, _ in problem.held if k not in dropped and k not in back_now]
    return [None, *(key for key, _ in problem.roster if key not in dropped), *held]


@dataclass(frozen=True)
class SwapGain:
    #: The player dropped, or None when the add takes an open spot or a held-slot move.
    drop: int | None
    gain: float


def single_swaps(
    ev: Valued, key: str, candidates: Iterable[int] | None = None
) -> dict[int, list[SwapGain]]:
    """Each candidate's gain over horizon ``key`` with every drop he can come with, best first:
    the best of a single move with that add forced, and every other drop's price. A candidate
    whose move does not fit (the weekly limit) gets an empty list."""
    p = ev.problem
    pool = [c for c, _ in p.candidates] if candidates is None else list(candidates)
    out: dict[int, list[SwapGain]] = {}
    for cand in pool:
        gains = [
            SwapGain(drop, ev.gain(key, (Move(cand, drop),)))
            for drop in drop_options(p)
            if feasible(p, (Move(cand, drop),))
        ]
        gains.sort(key=lambda g: -g.gain)
        out[cand] = gains
    return out


# --------------------------------------------------------------------------- the budget (#306)
#: A solve's wall clock by default, in seconds (#306): six times the private league's solve on
#: the droplet (15 s on 2026-11-03) and under the routine's shortest wait for an answer (the late
#: re-solve's 120 s).
MOVES_BUDGET_S = 90.0


@dataclass
class Budget:
    """A solve's budget (#306): :meth:`out` once ``clock`` passes ``deadline`` or ``stop`` holds
    (the client went), and from then on (``spent``; ``stopped`` when ``stop`` did it). The
    searches count themselves on it: ``searches`` begun, ``cut`` the ones it ended before they
    finished, ``skipped`` the re-solves never begun because it had run out, ``cycles`` the ones
    whose improve loop came back to a set it had stood on (#364) and stopped there."""

    seconds: float | None = None
    deadline: float | None = None
    stop: Callable[[], bool] | None = None
    clock: Callable[[], float] = time.monotonic
    searches: int = 0
    cut: int = 0
    skipped: int = 0
    cycles: int = 0
    spent: bool = False
    stopped: bool = False

    @classmethod
    def start(
        cls,
        seconds: float | None,
        stop: Callable[[], bool] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> Budget:
        """A budget of ``seconds`` from now (None: no deadline, only ``stop``)."""
        deadline = None if seconds is None else clock() + seconds
        return cls(seconds, deadline, stop, clock)

    def out(self) -> bool:
        if self.spent:
            return True
        if self.stop is not None and self.stop():
            self.stopped = self.spent = True
        elif self.deadline is not None and self.clock() >= self.deadline:
            self.spent = True
        return self.spent


_BUDGET: ContextVar[Budget | None] = ContextVar("moves_budget", default=None)


def budget_out() -> bool:
    """Whether the budget in force on this thread (:func:`budgeted`) has run out."""
    budget = _BUDGET.get()
    return budget is not None and budget.out()


@contextmanager
def budgeted(budget: Budget | None) -> Iterator[Budget | None]:
    """Every :func:`search` and :func:`recommend` inside the block, on this thread, keeps to
    ``budget`` (None: none)."""
    token = _BUDGET.set(budget)
    try:
        yield budget
    finally:
        _BUDGET.reset(token)


def _out(budget: Budget | None) -> bool:
    return budget is not None and budget.out()


# --------------------------------------------------------------------------- the search
def search(
    ev: Valued,
    key: str,
    pool: Sequence[int],
    exclude: Iterable[int] = (),
    keep: Iterable[int] = (),
    min_gain: float = 0.0,
    allowed: Allowed | None = None,
    season: Season | None = None,
) -> tuple[Move, ...]:
    """The recommended moves over horizon ``key`` among the candidates of ``pool``: greedy, one
    best move at a time while it gains more than ``min_gain``, then each add and each drop
    replaced by its best alternative, or the move undone, until no change gains. ``exclude``
    are adds and ``keep`` drops the search may not use (a re-solve's forced choice); every set
    tried must pass ``allowed`` (the season guard) beside :func:`feasible`. Of two sets equal on
    ``key`` the one ``season`` values more is taken (#221: ties go to the season). Under a
    budget (:func:`budgeted`, #306) the search ends when it runs out, between two trials, with
    the best set it holds, and counts itself cut. Each round keeps its best swap and its best
    undo apart and then moves once (the user's ruling of 2026-11-12, #364): to the best undo when
    it loses less than ``min_gain`` to the better of the round's start and its best swap (fewer
    moves win within ``min_gain``), else to the best swap when it beats the start; so no undo
    lowers the bar of a swap or of another undo. Before that
    ruling a round could undo a move, take a swap that beat the undone set but not the start, and
    the next round swap back (258901, 2026-11-11). An improve round that would come back to a set
    the loop has stood on is still a cycle, as a backstop: the search stops on the best set of
    that cycle (:func:`cycle_best`) and counts the cycle on the budget."""
    p = ev.problem
    budget = _BUDGET.get()
    if budget is not None:
        budget.searches += 1
    banned, kept = set(exclude), set(keep)
    adds_ok = [c for c in pool if c not in banned]
    moves: list[Move] = []
    current = ev.value(key, ())
    cut = False

    def tied_better(v: float, trial: Sequence[Move], than: float, other: Sequence[Move]) -> bool:
        return season is not None and abs(v - than) <= EPS and season(trial) > season(other) + EPS

    def better(v: float, trial: Sequence[Move], than: float, other: Sequence[Move]) -> bool:
        if season is None:
            return v > than
        return v > than + EPS or tied_better(v, trial, than, other)

    while not cut:
        used = {m.add for m in moves}
        best: tuple[float, Move] | None = None
        for cand in adds_ok:
            if cand in used:
                continue
            for drop in drop_options(p, moves, kept):
                if _out(budget):
                    cut = True
                    break
                trial = [*moves, Move(cand, drop)]
                if not admitted(p, trial, allowed):
                    continue
                v = ev.value(key, trial)
                if best is None or better(v, trial, best[0], [*moves, best[1]]):
                    best = (v, Move(cand, drop))
            if cut:
                break
        # A round the budget cut keeps the best move it found when that one gains.
        if best is None or best[0] - current <= max(min_gain, EPS):
            break
        current = best[0]
        moves.append(best[1])
    # The sets the improve loop stood on, as sets (the order of the moves never counts), with
    # where each one stands in ``stood``.
    stood: list[tuple[tuple[Move, ...], float]] = [(tuple(moves), current)]
    where = {frozenset(moves): 0}
    cycled = False
    while moves and not cut:
        # The round's best swap and best undo, kept apart (the user's ruling of 2026-11-12, #364):
        # each by its value, ties to the season, so no trial's order lowers another's bar.
        swap: tuple[float, list[Move]] | None = None
        undo: tuple[float, list[Move]] | None = None
        for i, move in enumerate(moves):
            if cut:
                break
            rest = moves[:i] + moves[i + 1 :]
            used = {m.add for m in rest}
            trials = [rest]
            trials += [
                [*rest, Move(c, move.drop)] for c in adds_ok if c not in used and c != move.add
            ]
            trials += [
                [*rest, Move(move.add, d)] for d in drop_options(p, rest, kept) if d != move.drop
            ]
            for trial in trials:
                if _out(budget):
                    cut = True
                    break
                if not admitted(p, trial, allowed):
                    continue
                v = ev.value(key, trial)
                held = undo if trial is rest else swap
                if held is None or better(v, trial, held[0], held[1]):
                    if trial is rest:
                        undo = (v, trial)
                    else:
                        swap = (v, trial)
        # Fewer moves win within min_gain: the best undo when it loses less than min_gain to
        # the better of the round's start and its best swap; else the best swap when it beats
        # the start (or ties it on the season); else the loop ends.
        top = current if swap is None else max(current, swap[0])
        best_v, best_set = current, None
        if undo is not None and undo[0] > top - min_gain + EPS:
            best_v, best_set = undo
        elif swap is not None and (
            swap[0] > current + EPS or tied_better(swap[0], swap[1], current, moves)
        ):
            best_v, best_set = swap
        if best_set is None:
            break
        back = where.get(frozenset(best_set))
        if back is not None:
            best = cycle_best(stood[back:], better)
            moves, current, cycled = list(best[0]), best[1], True
            break
        where[frozenset(best_set)] = len(stood)
        stood.append((tuple(best_set), best_v))
        moves, current = best_set, best_v
    if budget is not None:
        budget.cut += int(cut)
        budget.cycles += int(cycled)
    return tuple(moves)


def cycle_best(
    cycle: Sequence[tuple[Sequence[Move], float]],
    better: Callable[[float, Sequence[Move], float, Sequence[Move]], bool],
) -> tuple[Sequence[Move], float]:
    """The best of the sets an improve loop went round (#364), each with its value: the first
    that no later one is ``better`` than (the search's own test: the horizon, then the season)."""
    best = cycle[0]
    for moves, value in cycle[1:]:
        if better(value, moves, best[1], best[0]):
            best = (moves, value)
    return best


@dataclass(frozen=True)
class PricedMove:
    move: Move
    #: What the move adds to the set on each horizon: the set's value less the set without it.
    marginal: Mapping[str, float]
    #: The set re-solved without this add, and with this drop kept: the recommended set's value
    #: less the re-solve's on the set's horizon (None for no drop to keep).
    price_without: float
    price_keep: float | None
    instead_without: tuple[Move, ...]
    instead_keep: tuple[Move, ...] | None


@dataclass(frozen=True)
class Recommendation:
    key: str
    moves: tuple[PricedMove, ...]
    #: The whole set's gain on each horizon.
    gain: Mapping[str, float]
    #: The held-slot moves the set needs (player, slot).
    held: tuple[tuple[int, str], ...]
    #: On each horizon, the drops the held players' returns force (:func:`comebacks`).
    comebacks: Mapping[str, tuple[Comeback, ...]] = field(default_factory=dict)


def recommend(
    ev: Valued,
    key: str,
    pool: Sequence[int],
    min_gain: float = 0.0,
    rounds: int = 3,
    start: Sequence[Move] | None = None,
    keep: Iterable[int] = (),
    allowed: Allowed | None = None,
    season: Season | None = None,
) -> Recommendation:
    """The recommended set over horizon ``key`` with every move priced by a re-solve. A re-solve
    that beats the set replaces it (the search is a heuristic), at most ``rounds`` times. The set
    is the search's, or ``start`` (another solver's, which the caller has allowed); ``keep`` are
    drops nothing may use; the search and every re-solve keep to ``allowed`` and break ties on
    ``season``. Once a budget (:func:`budgeted`, #306) runs out no round follows."""
    kept = frozenset(keep)
    moves = (
        tuple(start)
        if start is not None
        else search(ev, key, pool, keep=kept, min_gain=min_gain, allowed=allowed, season=season)
    )
    for attempt in range(rounds + 1):
        priced, better = _priced(ev, key, pool, moves, min_gain, kept, allowed, season)
        if better is None or attempt == rounds or _out(_BUDGET.get()):
            gain = {h: ev.gain(h, moves) for h in ev.base}
            back = {h: tuple(comebacks(ev.problem, h, moves)) for h in ev.problem.horizons}
            return Recommendation(key, priced, gain, tuple(held_used(ev.problem, moves)), back)
        moves = better
    raise AssertionError("unreachable")


def _priced(
    ev: Valued,
    key: str,
    pool: Sequence[int],
    moves: tuple[Move, ...],
    min_gain: float,
    kept: frozenset[int] = frozenset(),
    allowed: Allowed | None = None,
    season: Season | None = None,
) -> tuple[tuple[PricedMove, ...], tuple[Move, ...] | None]:
    """Each move of ``moves`` priced by its two re-solves (each kept to ``allowed``, ties broken
    on ``season``), and the best re-solve that beats the set, if one does. Under a budget that
    ran out (#306) a re-solve not run, or one it cut, gives way to the set without the move when
    that is worth more: the move's price is then at most its own worth to the set."""
    value = ev.value(key, moves)
    priced: list[PricedMove] = []
    better: tuple[Move, ...] | None = None
    budget = _BUDGET.get()
    for move in moves:
        rest = tuple(m for m in moves if m != move)
        if _out(budget):
            without: tuple[Move, ...] = rest
            keep = None if move.drop is None else rest
            budget.skipped += 1 if move.drop is None else 2
        else:
            without = search(
                ev, key, pool, {move.add}, kept, min_gain=min_gain, allowed=allowed, season=season
            )
            keep = None
            if move.drop is not None:
                keep = search(
                    ev,
                    key,
                    pool,
                    keep=kept | {move.drop},
                    min_gain=min_gain,
                    allowed=allowed,
                    season=season,
                )
            if _out(budget):
                without = _worth_more(ev, key, without, rest, allowed)
                keep = None if keep is None else _worth_more(ev, key, keep, rest, allowed)
        for alt in (without, keep):
            if alt is None or ev.value(key, alt) <= value + EPS:
                continue
            if better is None or ev.value(key, alt) > ev.value(key, better):
                better = alt
        priced.append(
            PricedMove(
                move=move,
                marginal={h: ev.value(h, moves) - ev.value(h, rest) for h in ev.base},
                price_without=value - ev.value(key, without),
                price_keep=None if keep is None else value - ev.value(key, keep),
                instead_without=without,
                instead_keep=keep,
            )
        )
    return tuple(priced), better


def _worth_more(
    ev: Valued, key: str, found: tuple[Move, ...], rest: tuple[Move, ...], allowed: Allowed | None
) -> tuple[Move, ...]:
    """``found``, a re-solve's set, or ``rest`` when that one is admitted and worth more on
    ``key`` (a re-solve the budget cut, #306)."""
    if admitted(ev.problem, rest, allowed) and ev.value(key, rest) > ev.value(key, found) + EPS:
        return rest
    return found


# --------------------------------------------------------------------------- the weekly limit
_WHEN = re.compile(r"^([A-Z][a-z]{2})\w*\s+(\d{1,2})")
_MONTHS = {
    m: i
    for i, m in enumerate(
        ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"), 1
    )
}


def when_date(when: str | None, today: date) -> date | None:
    """The date of a transaction as the page prints it (``Oct 20, 3:57 am``): the latest such
    date that is not after ``today``."""
    m = _WHEN.match((when or "").strip())
    if not m or m.group(1) not in _MONTHS:
        return None
    month, day = _MONTHS[m.group(1)], int(m.group(2))
    for year in (today.year, today.year - 1):
        try:
            d = date(year, month, day)
        except ValueError:
            continue
        if d <= today:
            return d
    return None


#: The transactions Yahoo's transactions page lists, newest first (an add and its drop one): a
#: read with fewer is the league's whole list (#383; 314 of 380 stored reads list 25, none more).
PAGE_TRANSACTIONS = 25


@dataclass(frozen=True)
class AddsUsed:
    count: int
    #: Whether the transactions read reach back past the week's start, so the count is all of
    #: them; otherwise it is a floor.
    complete: bool


def adds_used(
    transactions: Sequence[Transaction],
    team_id: int,
    start: date,
    end: date,
    today: date,
    older: Sequence[Sequence[Transaction]] = (),
) -> AddsUsed:
    """My adds in the week ``start``..``end``, from the league's transactions page (newest
    first, as far back as the page reaches) and the ``older`` reads of it, newest first (#383).

    A page lists a fixed number of rows, so once the newest read no longer reaches the week's
    start the older reads fill the gap: their rows join by transaction (a group, an add and its
    drop, once however many reads list it), and a read joins only when it shares a transaction
    with those already joined, so the joined rows run without a gap from the newest back. The
    count is complete when they reach back past the week's start, or when a joined read lists
    fewer than :data:`PAGE_TRANSACTIONS` (the league's whole list); otherwise it is a floor."""
    if not transactions:
        return AddsUsed(0, True)
    joined: dict[tuple[object, ...], tuple[Transaction, ...]] = {}
    earliest: date | None = None
    whole = False
    for i, read in enumerate((transactions, *older)):
        groups = _groups(read)
        if i and not joined.keys() & groups.keys():
            continue
        joined |= groups
        whole = len({t.group for t in read}) < PAGE_TRANSACTIONS
        dates = [d for t in read if (d := when_date(t.when, today)) is not None]
        if dates:
            earliest = min(dates) if earliest is None else min(earliest, *dates)
        if whole or (earliest is not None and earliest < start):
            break
    adds = {
        key
        for key, rows in joined.items()
        for t in rows
        if t.kind == "add"
        and t.team_id == team_id
        and (d := when_date(t.when, today)) is not None
        and start <= d <= end
    }
    return AddsUsed(len(adds), whole or (earliest is not None and earliest < start))


def _groups(read: Sequence[Transaction]) -> dict[tuple[object, ...], tuple[Transaction, ...]]:
    """A read's transactions by what they are, not by their place on the page: the team, the
    time as printed and the rows' kinds and players."""
    by_group: dict[int, list[Transaction]] = {}
    for t in read:
        by_group.setdefault(t.group, []).append(t)
    return {
        (
            rows[0].team_id,
            rows[0].when,
            tuple(sorted((t.kind, t.player.yahoo_id, t.team_id or 0) for t in rows)),
        ): tuple(rows)
        for rows in by_group.values()
    }


# --------------------------------------------------------------------------- standard waivers
#: The assumed chance a team ahead of me in waiver priority claims the player I claim (#261):
#: the default of the autopilot settings file's ``rival_claim_rate``.
RIVAL_CLAIM_RATE = 0.3


def priority_claim(priority: int | None, teams: int, rate: float) -> dict[str, object] | None:
    """A claim in a standard-waivers league (#261): no bid, the team with the best priority among
    those claiming gets the player, and the winner goes to the back of the list. My odds are that
    none of the ``priority - 1`` teams ahead of me claims the player, each at ``rate`` (an
    assumption, not a read of the league); None when my priority is not read."""
    if priority is None or priority < 1:
        return None
    ahead = min(priority, teams) - 1
    rate = min(1.0, max(0.0, float(rate)))
    return {
        "kind": "priority",
        "priority": priority,
        "ahead": ahead,
        "teams": teams,
        "rate": rate,
        "assumed": True,
        "odds": round((1.0 - rate) ** ahead, 4),
        "after": teams,
    }
