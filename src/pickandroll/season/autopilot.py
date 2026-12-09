"""The moves executor's queue (#171, docs/AUTOPILOT.md sections 2, 3 and 5): the day's recommended
moves of each armed league as entries, each with its claim's bid and its place in the day's caps,
or the reason it is not queued; the noise floor a move must clear and the typical gain the bid
scales by. Pure: the API reads the decision log, the keep rule, the scorecard and the league's
pages, and keeps the queue.

The queue takes each league's three weeks' set (the ruling on #171, 2026-10-23: season first), as
the day's last moves solve logged it (#125), and judges each move on the three weeks after (#143)
with the rest of the season beside it (#144), unless a week plan leads (below). Nothing here
solves: an entry is the decision log's move, read.

A move is left out, in this order, when:

1. the league is the private one, or its moves executor is off;
2. its drop is protected (the keep rule, #124: read, never re-solved);
3. it costs the season (#144; the guard never recommends one, the queue checks anyway);
3. its drop is on a claim already placed and not yet processed (:data:`DROP_CLAIMED`): that claim
   takes him, so a second move on him cannot run; a claim lost or lapsed frees him again;
4. it costs the season (#144; the guard never recommends one, the queue checks anyway);
5. its add is a player the league dropped within the waiver days, or one the set drops;
6. it is below the noise floor (:class:`Floor`);
7. the week of its clear date has no add left, the claims placed counted;
8. the day's cap is reached.

The rest are queued by their gain on the judging horizon, highest first.

When the day's solve logged a week plan for the queue (#221 part 2, the set ``week_plan``, the
user's ruling of 2026-11-06, ``season.plans.for_queue``: a plan that keeps the rules and the season
guard and beats the three weeks' set by the plan floor on its score, week gain plus
``three_weight`` times three-week gain, or on the matchup odds in a playoff week), the queue takes
its steps instead, in the plan's order, judged on the week with the three weeks and the season
beside them. The plan is the unit for the floor and the guard, so no step is held below the floor
or as season-costly on its own (rules 4 and 6); a step not executable today (:data:`LATER_STEP`)
is shown, never queued, and is re-derived by the day's build that reaches it; a step after one
that is not queued is held too (:data:`EARLIER_HELD`). A step whose add is already on a placed
claim, a rebuild's find after step 1 went in, is not placed again (:data:`ALREADY_CLAIMED`) and
holds no later step. Each step's entry carries the plan (its id, day, step, steps and matchup
odds) and the ids of the steps before it (``after``): :func:`due` holds it until every one of them
has landed (:func:`waits`), so no step executes out of order, and the day's cap counts only what
executed. A step's bid scales on its score, so a step that costs the three weeks is not bid at $1;
in a playoff week the score is the odds, in other units than the typical gain, and it scales on
the week gain.

The user's picks (#434, ``season.picks``) come first: the day's solve logged them as the set
``pick``, each made with the drop the user named or the cheapest, and each is an entry like a
move's, judged on the week with its score beside it, under the rules above but the season-costly
flag, the re-add rule and the floor (the user's call); the cap counts them first, and the bid is
the user's (:func:`user_bid`) or the policy's on the pick's score.

Every claim's bid is
:func:`bid_of`'s. A second build of a day keeps the entries struck or executed by id, leaves
their moves out of the new build, and gives any entry new to the queue its full veto window
(:func:`merge`).
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from . import fills as fl
from . import moves as mv
from . import picks as pk
from . import reserve as rs

#: The set the queue takes, and the horizon it is judged on (#143): the three weeks after.
QUEUE_SET = "three"
JUDGED = "three"
#: The horizon a week plan's steps are judged on (the user's ruling of 2026-11-06).
PLAN_JUDGED = "week"
SEASON = "season"
#: The scored moves the scorecard's spread needs before it is a floor; the moves the fortnight's
#: typical gain needs, over how many days.
SCORED_MIN = 20
#: What the scored floor's spread is measured on (#527): the moves the queue placed, each on the
#: decision that placed it.
SCORED_FROM = "placed"
TYPICAL_MIN = 10
TYPICAL_DAYS = 14
#: The veto window: an entry executes no sooner than this after it is queued, and no sooner than
#: the day's execute time (07:00 Central, the Mac's clock, unless the user set another; #193).
WINDOW = timedelta(minutes=60)
EXECUTE_TIME = "07:00"
EXECUTE_TZ = ZoneInfo("America/Chicago")
#: The day a Sunday execute time of its own holds for (#209): Sunday's claims clear on Monday, and
#: the user may have them wait for the evening's solve.
SUNDAY = 6
#: The bid's factor for a breakout flag (``season.flags.LEVELS``): doubled for one, tripled for a
#: strong one; a player only watched is a routine stream.
FLAG_FACTOR: Mapping[str, int] = {"add": 2, "must-add": 3}
#: A claim whose gain rounds to one typical or less, with no breakout flag: it bids $0 (#391).
ROUTINE = "a routine stream"
FREE_AGENT = "FA"

PRIVATE = "the private league is never touched"
OFF = "the moves executor is off in this league"
#: A league the build left off, switched on since (#205).
SWITCHED_ON = "switched on after today's build: its moves queue at the next build"
PROTECTED = "the drop is protected"
SEASON_COSTLY = "season-costly"
READD = "the add is a player this queue drops today or dropped within the waiver days"
BELOW_FLOOR = "below the noise floor"
#: The floor a fill under fills first must clear (#515): a gain above zero.
ZERO = "zero"
NO_ADDS = "no adds left this week"
#: The week's adds when the transactions reads do not reach back to its start (#383): the count
#: is only a floor, so no add of the week is placed on it.
ADDS_UNREAD = "this week's adds are not fully read: the transactions reads do not reach its start"
OVER_CAP = "over the day's cap"
#: The add reserve and the re-cut rule (#436, ``season.reserve``), read from the solve's logged
#: record: a move that would use one of the week's held adds before the release day, or drop a
#: player added within the re-cut days who is not out, for no more than the price. A move whose
#: add carries an ``add`` or ``must-add`` flag may use a held add; a pick is never refused.
RESERVE_HELD = "held for the week's reserve"
RECUT_HELD = "added within the re-cut days"
#: A churn (#221) is queued as one entry and executed in three steps (part 3): its held drop H on
#: his own (the drop page, ``drop`` runs), then the IL move that frees an active spot when one is
#: needed (``held_move``, #214), then the add as an open-spot claim. Its add waits on the drop.
CHURN = "churn"
#: A churn's drop run outcome that lets its add go on (``drop_run`` on the entry).
DROPPED = "dropped"
#: A live drop run's outcomes that stick on the entry: H is never dropped twice, and a failed or
#: unconfirmed drop is never retried that day (its add waits all day).
DROP_STICKS = ("dropped", "failed", "unconfirmed")
#: The week plan's set (``season.plans.QUEUE_PLAN``), taken instead of the three weeks' set when
#: the day's solve logged one (#221 part 2).
WEEK_PLAN = "week_plan"
#: A week plan's step dated after today (a claim, after its clear day): shown, never queued, and
#: re-derived by the build of its day (the ruling's second condition).
LATER_STEP = "a later step of the week plan: queued at its day's build"
#: A week plan's step after one that is not queued: it waits on that step, which will not land.
EARLIER_HELD = "an earlier step of the week plan is not queued"
#: A move whose drop an open claim already takes: when that claim clears he is gone (#332).
DROP_CLAIMED = "its drop is on a claim already placed"
#: A week plan's step whose add is on an open claim: placed once, it needs no second claim.
ALREADY_CLAIMED = "a claim on the add is already placed"
#: A queued entry a rebuild's solve no longer recommends (#209): kept in the day's file, not
#: queued and holding no place, so the Queue screen shows what changed.
SUPERSEDED = "superseded by a later solve"

#: An execution's outcome, from the extension's page check; ``won`` and ``lost`` resolve a claim
#: the morning after, from the league's transactions, and ``lapsed`` one past its clear day that
#: no transaction settles and that is not on my roster (#324): neither a win nor a loss.
OUTCOMES = ("would_claim", "claimed", "added", "skipped", "failed", "gone")
EXECUTED = frozenset({"would_claim", "claimed", "added"})
PLACED = frozenset({"claimed", "added"})
#: A waiver claim placed and pending until Yahoo's run: the one placed outcome a re-judge reads
#: (#345). An ``added`` free agent landed at once and has nothing left to cancel.
CLAIMED = "claimed"
RESOLUTIONS = ("won", "lost", "lapsed")


def entry_id(day: date, league: str, add: int, drop: int | None) -> str:
    """An entry's id: its day, league, add and drop, so a rebuild that finds the same move again
    finds its entry."""
    return f"{day.isoformat()}:{league}:{add}:{drop or 0}"


def add_page(league: str, add: int) -> str:
    """The add page of ``add`` in ``league``: Yahoo's own add link, a GET that adds nothing (the
    DOM read on #171). The extension's execute pass reads it; only PR 3's live pass submits it."""
    return f"/nba/{league}/addplayer?apid={add}"


def _half_up(x: float) -> int:
    return math.floor(x + 0.5)


# --------------------------------------------------------------------------- the floor
@dataclass(frozen=True)
class Floor:
    """The noise floor (the ruling's point 2): the plan floor of the knob file against a move's
    gain on its judging horizon, always; once :data:`SCORED_MIN` moves are scored, also the
    scorecard's spread (the standard deviation of realized less projected value on each move's
    judging horizon, over the moves the queue placed, :data:`SCORED_FROM`) against the move's
    value there, in the scorer's units. The scored floor
    never opens the gate below the plan floor: a move clears both."""

    plan: float
    scored: float | None
    moves: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "plan": self.plan,
            "scored": self.scored,
            "moves": self.moves,
            "needs": SCORED_MIN,
            "applies": "plan and scored" if self.scored is not None else "plan",
            "from": SCORED_FROM,
        }

    def below(self, gain: float | None, value: float | None) -> str | None:
        """Which floor the move is below (``plan``, ``scored``), None when it clears them."""
        if gain is None or gain < self.plan:
            return "plan"
        if self.scored is not None and (value is None or value < self.scored):
            return "scored"
        return None


def noise_floor(differences: Sequence[float], plan: float) -> Floor:
    """The floor from the scored moves' realized less projected values."""
    if len(differences) < SCORED_MIN:
        return Floor(plan, None, len(differences))
    return Floor(plan, round(statistics.stdev(differences), 4), len(differences))


def typical_gain(gains: Sequence[float], plan: float) -> tuple[float, str]:
    """The fortnight's typical recommended gain the bid scales by: the median gain on the judging
    horizon of the armed leagues' recommended moves over :data:`TYPICAL_DAYS` days, per scoring;
    the plan floor until :data:`TYPICAL_MIN` such moves exist. With its source."""
    if len(gains) < TYPICAL_MIN:
        return plan, f"the plan floor until {TYPICAL_MIN} moves"
    return round(statistics.median(gains), 4), "the fortnight's median"


# --------------------------------------------------------------------------- the bid
@dataclass(frozen=True)
class Bid:
    amount: int
    reason: str
    #: The multiple of the typical gain, the breakout factor, the sizing knob.
    base: int
    factor: int
    sizing: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "amount": self.amount,
            "reason": self.reason,
            "base": self.base,
            "factor": self.factor,
            "sizing": self.sizing,
        }


def bid_of(
    gain: float,
    typical: tuple[float, str],
    budget: float | None,
    flag: str | None,
    sizing: float | None,
    availability: str | None,
    *,
    lifted: bool = False,
) -> Bid:
    """A claim's bid (section 5, the ruling's point 3): ``round(gain / typical)`` typicals (the
    base), doubled for a breakout flag and tripled for a strong one, times the FAAB sizing knob
    (1.0 while unhooked), clamped to the budget left and nothing else. A routine stream, a base of
    1 or less with no breakout flag, bids $0 (user, 2026-11-15, #391); a flagged claim's base is
    at least 1, as before. A free agent is added for $0. A ``lifted`` move (#435: its gain was
    valued on the add's line lifted by the flag) bids as a flagged claim, its base at least 1,
    with no flag factor: the flag counts once, in the gain (the master's ruling, 2026-11-19)."""
    size = 1.0 if sizing is None else float(sizing)
    if availability == FREE_AGENT:
        return Bid(0, "$0: a free agent is added at once", 0, 1, size)
    value, source = typical
    base = _half_up(gain / value) if value > 0 else 1
    factor = 1 if lifted else FLAG_FACTOR.get(flag or "", 1)
    if base <= 1 and factor == 1 and not lifted:
        return Bid(0, f"$0: {ROUTINE}", base, factor, size)
    # A flagged claim bids as before the ruling: at least one typical, so never below its factor.
    base = max(1, base)
    amount = _half_up(base * factor * size)
    left = None if budget is None else max(0, math.floor(budget))
    clamped = left is not None and amount > left
    if left is not None:
        amount = min(amount, left)
    why = f"gain {base}x the typical ({source})"
    if lifted:
        why += ", on a line lifted by a breakout flag"
    if factor > 1:
        why += f", x{factor} for a {'strong ' if factor == 3 else ''}breakout flag"
    if size != 1.0:
        why += f", x{size:g} FAAB sizing"
    if clamped:
        why += f", clamped to the ${left} left"
    return Bid(amount, f"${amount}: {why}", base, factor, size)


def swap_bid(bid: Bid, flag: str | None) -> Bid:
    """A swap's bid under fills first (#515, ``season.fills``): :data:`fills.SWAP_BID` unless its
    add carries a breakout flag that may use the reserve (``reserve.EXEMPT_LEVELS``), which keeps
    ``bid``; ``bid`` itself when it is no more than that already."""
    if bid.amount <= fl.SWAP_BID or flag in rs.EXEMPT_LEVELS:
        return bid
    why = f"${fl.SWAP_BID}: a swap bids the minimum under fills first (was ${bid.amount})"
    return Bid(fl.SWAP_BID, why, bid.base, bid.factor, bid.sizing)


def user_bid(amount: int, budget: float | None, availability: str | None) -> Bid:
    """A pick's bid when the user set one (#434): theirs, clamped to the budget left; a free agent
    is added for $0."""
    if availability == FREE_AGENT:
        return Bid(0, "$0: a free agent is added at once", 0, 1, 1.0)
    left = None if budget is None else max(0, math.floor(budget))
    clamped = left is not None and amount > left
    amount = max(0, amount if left is None else min(amount, left))
    why = f"${amount}: your pick's bid" + (f", clamped to the ${left} left" if clamped else "")
    return Bid(amount, why, 0, 1, 1.0)


# --------------------------------------------------------------------------- the entries
@dataclass(frozen=True)
class LeagueDay:
    """What the queue reads of one armed league for the day, all of it read, none of it solved."""

    league: str
    scoring: str
    #: The day's last moves entry of the decision log (#125).
    entry: Mapping[str, Any]
    mode: str
    private: bool
    #: My players the keep rule protects, with why (#124).
    protected: Mapping[int, str]
    #: The available players' ``FA`` or ``W`` and the day a claim clears.
    availability: Mapping[int, tuple[str, date | None]]
    #: The breakout flag's level by player.
    flags: Mapping[int, str]
    #: The players this league's team dropped within the waiver days.
    dropped: frozenset[int]
    budget: float | None
    cap: int
    #: The adds each week allows still, from the league's own page and transactions, the claims
    #: placed and not yet processed already taken out; None for no limit.
    adds_left: Mapping[tuple[date, date], int | None]
    #: Whether the league bids for its claims (FAAB): false for standard waivers, where a claim
    #: carries no bid and is decided by waiver priority (#261); None when not read (a bid).
    uses_faab: bool | None = None
    #: The day's entries a rebuild keeps (:func:`kept`), by id: their moves are left out of the
    #: build, and those that hold a place (:func:`holds_place`) count toward the cap (``done``).
    kept: frozenset[str] = frozenset()
    done: int = 0
    #: The claims placed and not yet processed, earlier days' and today's: their adds and drops
    #: are spoken for.
    open_claims: Sequence[Mapping[str, Any]] = ()
    #: The weeks whose adds the solve could not count in full (#383): their adds are held.
    unread: frozenset[tuple[date, date]] = frozenset()


def fills_first(lg: LeagueDay) -> bool:
    """Whether fills first (#515) holds on the league's day: its solve ran with it (the entry's
    ``fills_first``, none in an entry logged before) and the league is not the private one."""
    return bool(lg.entry.get("fills_first")) and not lg.private


def takes_cap(e: Mapping[str, Any]) -> bool:
    """Whether an entry counts toward the day's cap when it holds a place: every entry but a fill
    queued under fills first (``capped`` false, #515)."""
    return e.get("capped") is not False


def three_set(entry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    return next((s for s in entry.get("sets") or () if s.get("key") == QUEUE_SET), None)


def pick_set(entry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The user's picks the day's solve made (#434), None for none."""
    return next((s for s in entry.get("sets") or () if s.get("key") == pk.PICK), None)


def week_plan(entry: Mapping[str, Any]) -> Mapping[str, Any] | None:
    """The week plan the day's solve logged for the queue (#221 part 2), None for none."""
    return next((s for s in entry.get("sets") or () if s.get("key") == WEEK_PLAN), None)


def _week_of(adds: Mapping[tuple[date, date], int | None], day: date) -> tuple[date, date] | None:
    return next((w for w in adds if w[0] <= day <= w[1]), None)


def _horizon(move: Mapping[str, Any], key: str) -> float | None:
    h = ((move.get("value") or {}).get("horizons") or {}).get(key) or {}
    return h.get("value")


def queue_of(
    lg: LeagueDay, day: date, floor: Floor, typical: tuple[float, str], sizing: float | None
) -> list[dict[str, Any]]:
    """The league's entries of the day: every move of its three weeks' set, queued or with the
    reason it is not, the queued ones ranked by gain on the judging horizon; the steps of the
    day's week plan instead when its solve logged one (#221 part 2), in the plan's order, each
    judged on the week with the three weeks beside it, its bid on its score."""
    plan = week_plan(lg.entry)
    s = plan if plan is not None else three_set(lg.entry)
    picks = pick_set(lg.entry)
    if s is None and picks is None:
        return []
    moves = list((s or {}).get("moves") or [])
    first = fills_first(lg)
    if plan is None:
        # Fills first (#515): the set's fills ahead of its swaps, each by gain.
        moves.sort(
            key=lambda m: (
                not (first and fl.is_fill(m.get("drop"))),
                -((m.get("gain") or {}).get(JUDGED) or 0.0),
                m["add"],
            )
        )
    drops = {m["drop"] for m in moves if m.get("drop") is not None}
    ids = [entry_id(day, lg.league, int(m["add"]), m.get("drop")) for m in moves]
    left = dict(lg.adds_left)
    queued = 0
    #: Of them, those that count toward the day's cap: a fill under fills first does not (#515).
    capped = 0
    out = []
    #: A plan's steps queued (or executed and kept) so far, by index: a later step waits on them.
    ready: set[int] = set()
    #: A plan's steps already on an open claim, by index: nothing to wait on today.
    placed: set[int] = set()
    judged = JUDGED if plan is None else PLAN_JUDGED
    claimed_adds = {int(c["add"]) for c in lg.open_claims if c.get("add") is not None}
    claimed_drops = {int(c["drop"]) for c in lg.open_claims if c.get("drop") is not None}
    # The add reserve and the re-cut rule the solve ran with (#436): None in an entry without.
    rule = lg.entry.get("reserve")
    rule_days = ((rule or {}).get("knobs") or {}).get("recut_days")
    # What each move adds on the queue's score as the solve computed it (the set's logged record).
    solved = {
        (int(r["add"]), None if r.get("drop") is None else int(r["drop"])): r.get("adds")
        for r in ((s or {}).get("reserve") or {}).get("adds") or ()
    }
    # The user's picks first (#434): queued like the set's moves, with neither the floor, the
    # season guard nor the re-add rule (the user's call), and ahead of them for the cap.
    for m in (picks or {}).get("moves") or []:
        add, drop = int(m["add"]), m.get("drop")
        pid = entry_id(day, lg.league, add, drop)
        if pid in lg.kept:
            continue
        kind, clears = lg.availability.get(add, (None, None))
        clear = date.fromisoformat(m["from"]) if m.get("from") else clears
        week = _week_of(left, clear) if clear is not None else None
        # A fill under fills first (#515) takes no place under the day's cap.
        counts = not (first and fl.is_fill(drop))
        reason = None
        if lg.private:
            reason = PRIVATE
        elif lg.mode == "off":
            reason = OFF
        elif drop is not None and drop in lg.protected:
            reason = PROTECTED
        elif add in claimed_adds:
            reason = ALREADY_CLAIMED
        elif drop is not None and int(drop) in claimed_drops:
            reason = DROP_CLAIMED
        elif week is not None and week in lg.unread:
            reason = ADDS_UNREAD
        elif week is not None and left[week] is not None and left[week] <= 0:
            reason = NO_ADDS
        elif counts and lg.done + capped >= lg.cap:
            reason = OVER_CAP
        if reason is None:
            queued += 1
            capped += counts
            if week is not None and left[week] is not None:
                left[week] -= 1
        gain = (m.get("gain") or {}).get(PLAN_JUDGED)
        score = m.get("score")
        if lg.uses_faab is False:
            bid = None
        elif m.get("bid") is not None:
            bid = user_bid(int(m["bid"]), lg.budget, kind)
        else:
            worth = score if score is not None else gain
            bid = bid_of(
                worth or 0.0,
                typical,
                lg.budget,
                lg.flags.get(add),
                sizing,
                kind,
                lifted=m.get("lift") is not None,
            )
            # A pick is the user's call (#434): its bid is never cut to a swap's (#515).
        out.append(
            {
                "id": pid,
                "date": day.isoformat(),
                "league": lg.league,
                "scoring": lg.scoring,
                "set": pk.PICK,
                "decision": lg.entry.get("id"),
                "knobs": lg.entry.get("knobs"),
                "add": add,
                "drop": drop,
                "from": clear.isoformat() if clear else None,
                "availability": kind,
                "judged": PLAN_JUDGED,
                "gain": gain,
                "three": (m.get("gain") or {}).get(JUDGED),
                "score": score,
                "value": _horizon(m, PLAN_JUDGED),
                "season": _horizon(m, SEASON),
                "season_costly": m.get("season_costly"),
                "held": list((picks or {}).get("held") or []),
                "basis": m.get("basis"),
                "held_move": m.get("held"),
                "held_drop": m.get("held_drop"),
                "plan": None,
                "after": [],
                "flag": lg.flags.get(add),
                # Fills first (#515): whether the day ran it, and whether the entry counts toward
                # the day's cap (a fill under it does not).
                "fills_first": first,
                "capped": counts,
                "floor": {**floor.to_dict(), "below": None},
                "bid": None
                if bid is None
                else {**bid.to_dict(), "typical": typical[0], "typical_from": typical[1]},
                "claim": "priority" if lg.uses_faab is False and kind == "W" else None,
                "queued": reason is None,
                "reason": reason,
                "rank": queued if reason is None else None,
                "queued_at": None,
                "executes_at": None,
                "struck": False,
                "bid_struck": False,
                "outcome": None,
                "outcome_reason": None,
                "outcome_at": None,
                "resolved": None,
                "decided_by": pk.PICK,
            }
        )
    for i, m in enumerate(moves):
        add, drop = int(m["add"]), m.get("drop")
        if ids[i] in lg.kept:
            ready.add(i)
            continue
        gain = (m.get("gain") or {}).get(judged)
        value = _horizon(m, judged)
        kind, clears = lg.availability.get(add, (None, None))
        clear = date.fromisoformat(m["from"]) if m.get("from") else clears
        week = _week_of(left, clear) if clear is not None else None
        after = [int(j) for j in m.get("after") or []]
        fill = first and fl.is_fill(drop)
        # A fill under fills first (#515) takes no place under the day's cap.
        counts = not fill
        # The plan is the unit for the floor and the guard (the ruling's first condition). A
        # fill under fills first skips the floor and needs only a gain above zero (#515).
        if plan is not None:
            below = None
        elif fill:
            below = None if gain is not None and gain > mv.EPS else ZERO
        else:
            below = floor.below(gain, value)
        # A step's bid scales on its score (the ruling): its week gain alone when none was logged.
        worth = m.get("score") if plan is not None and m.get("score") is not None else gain
        logged = solved.get((add, None if drop is None else int(drop)))
        held = reserve_reason(
            rule, add, drop, worth, week, None if week is None else left.get(week), logged
        )
        # What the rules compared to the price: the solve's own number, else the bid's.
        compared = worth if logged is None else logged
        reason = None
        if lg.private:
            reason = PRIVATE
        elif lg.mode == "off":
            reason = OFF
        elif drop is not None and drop in lg.protected:
            reason = PROTECTED
        elif plan is not None and add in claimed_adds:
            reason = ALREADY_CLAIMED
            ready.add(i)
            placed.add(i)
        elif drop is not None and int(drop) in claimed_drops:
            reason = DROP_CLAIMED
        elif plan is None and m.get("season_costly"):
            reason = SEASON_COSTLY
        elif add in lg.dropped or (add in drops if plan is None else _dropped_before(moves, i)):
            reason = READD
        elif below is not None:
            reason = BELOW_FLOOR
        elif held is not None:
            reason = held
        elif plan is not None and not _today(day, clear, kind, clears):
            reason = LATER_STEP
        elif any(j not in ready for j in after):
            reason = EARLIER_HELD
        elif week is not None and week in lg.unread:
            reason = ADDS_UNREAD
        elif week is not None and left[week] is not None and left[week] <= 0:
            reason = NO_ADDS
        elif counts and lg.done + capped >= lg.cap:
            reason = OVER_CAP
        if reason is None:
            queued += 1
            capped += counts
            ready.add(i)
            if week is not None and left[week] is not None:
                left[week] -= 1
        # A standard-waivers league places no bid: its claims go by waiver priority (#261).
        standard = lg.uses_faab is False
        # A lifted move (#435) bids with no flag factor: its gain already took the flag.
        bid = (
            None
            if standard
            else bid_of(
                worth or 0.0,
                typical,
                lg.budget,
                lg.flags.get(add),
                sizing,
                kind,
                lifted=m.get("lift") is not None,
            )
        )
        if bid is not None and first and not fl.is_fill(drop):
            bid = swap_bid(bid, lg.flags.get(add))
        out.append(
            {
                "id": ids[i],
                "date": day.isoformat(),
                "league": lg.league,
                "scoring": lg.scoring,
                "set": WEEK_PLAN if plan is not None else QUEUE_SET,
                "decision": lg.entry.get("id"),
                "knobs": lg.entry.get("knobs"),
                "add": add,
                "drop": drop,
                "from": clear.isoformat() if clear else None,
                "availability": kind,
                "judged": judged,
                "gain": gain,
                # A plan's step: what it adds on the three weeks and to the plan's score.
                "three": None if plan is None else (m.get("gain") or {}).get(JUDGED),
                "score": None if plan is None else m.get("score"),
                "value": value,
                "season": _horizon(m, SEASON),
                "season_costly": m.get("season_costly"),
                "held": list(s.get("held") or []),
                # The move's basis and its held-slot move (#187): None in an entry logged before.
                "basis": m.get("basis"),
                "held_move": m.get("held"),
                # A churn's held drop and his slot (#221): None for any other move.
                "held_drop": m.get("held_drop"),
                # The week plan's step (#221 part 2): its plan and the entries it waits on.
                "plan": m.get("plan"),
                "after": [ids[j] for j in after if j not in placed],
                "flag": lg.flags.get(add),
                # Fills first (#515): whether the day ran it, and whether the entry counts toward
                # the day's cap (a fill under it does not).
                "fills_first": first,
                "capped": counts,
                # A lifted move's lift (#435): only on one.
                **({"lift": m["lift"]} if m.get("lift") is not None else {}),
                "floor": {**floor.to_dict(), "below": below},
                # What the add reserve or the re-cut rule held back (#436): only on such a move.
                **(
                    {"reserve": {"worth": compared, "price": rule["price"], "days": rule_days}}
                    if reason in (RESERVE_HELD, RECUT_HELD) and rule is not None
                    else {}
                ),
                "bid": None
                if bid is None
                else {**bid.to_dict(), "typical": typical[0], "typical_from": typical[1]},
                "claim": "priority" if standard and kind == "W" else None,
                "queued": reason is None,
                "reason": reason,
                "rank": queued if reason is None else None,
                "queued_at": None,
                "executes_at": None,
                "struck": False,
                "bid_struck": False,
                "outcome": None,
                "outcome_reason": None,
                "outcome_at": None,
                "resolved": None,
            }
        )
    return out


#: The private league's suggestions (#494) run :func:`queue_of` with the day's cap out of reach.
UNCAPPED = 1_000_000
#: The mode :func:`suggestions_of` hands :func:`queue_of`: anything but ``off``; nothing is queued.
SUGGESTIONS = "suggestions"


def suggestions_of(lg: LeagueDay, day: date, floor: Floor) -> list[dict[str, Any]]:
    """The private league's suggestions of the day (#494, the user's ruling of 2026-11-23): the
    entries :func:`queue_of` itself makes for the league, with the execution-only gates opened:
    the private stop, the moves mode, the day's cap, the claims already open and the entries a
    rebuild keeps (STOP is never read there). Every other check stays: the floor on each move's
    judging horizon, the season guard, the re-add rule, the drop the keep rule protects, the add
    reserve, a week plan's later and waiting steps, and the adds each week has left. ``floor``
    carries no scored floor: the private league is never pooled. The user's picks (#434) are left
    out, the suggestions being the solve's. A move passes when its ``reason`` is None; nothing
    here is ever queued or clicked."""
    opened = replace(
        lg,
        private=False,
        mode=SUGGESTIONS,
        cap=UNCAPPED,
        kept=frozenset(),
        done=0,
        open_claims=(),
    )
    typical = (floor.plan, "the plan floor")
    return [e for e in queue_of(opened, day, floor, typical, None) if e["set"] != pk.PICK]


def reserve_reason(
    rule: Mapping[str, Any] | None,
    add: int,
    drop: int | None,
    worth: float | None,
    week: tuple[date, date] | None,
    left: int | None,
    adds: float | None = None,
) -> str | None:
    """Why the add reserve or the re-cut rule (#436) holds a move back, None when neither does:
    ``rule``, the solve's logged record (``season_moves.reserve_payload``); ``adds``, what the
    move adds on the queue's score as the solve computed it (its set's logged ``reserve``), else
    ``worth``, what its bid scales by (an entry logged without it); ``week`` and ``left``, the
    week its add counts in and the adds that week has left before it. Under fills first (the
    record's ``fills_first``, #515) a fill is never held, and a swap is held from the week's
    held adds whatever it adds unless its add is exempt; the re-cut rule is as before."""
    if rule is None:
        return None
    first = bool(rule.get("fills_first"))
    if first and fl.is_fill(drop):
        return None
    price = float(rule.get("price") or 0.0)
    value = worth if adds is None else adds
    cheap = (value or 0.0) <= price + mv.EPS
    if not cheap and not first:
        return None
    recent = rule.get("recent") or {}
    recut = drop is not None and str(drop) in recent and int(drop) not in set(rule.get("out") or ())
    if cheap and recut:
        return RECUT_HELD
    held = rule.get("week")
    if held is None or week is None or left is None or add in set(rule.get("exempt") or ()):
        return None
    span = (date.fromisoformat(held["start"]), date.fromisoformat(held["end"]))
    if span == week and left <= int(rule.get("reserved") or 0):
        return RESERVE_HELD
    return None


def _dropped_before(moves: Sequence[Mapping[str, Any]], i: int) -> bool:
    """Whether a week plan's step ``i`` adds a player an earlier step drops."""
    return any(m.get("drop") == moves[i]["add"] for m in moves[:i])


def _today(day: date, clear: date | None, kind: str | None, clears: date | None) -> bool:
    """Whether a week plan's step executes today: a free agent's dated today or before, a claim's
    dated at or before the day it would clear when placed today."""
    if clear is None:
        return True
    return clear <= (clears if kind == "W" and clears is not None else day)


def kept(e: Mapping[str, Any]) -> bool:
    """An entry a rebuild keeps as it is: struck, its bid struck, executed, or a churn whose held
    drop is on record (#221 part 3: H is never dropped twice)."""
    return bool(e.get("struck") or e.get("bid_struck") or e.get("outcome") or e.get("drop_run"))


def holds_place(e: Mapping[str, Any]) -> bool:
    """An entry that takes a place under the day's cap: queued, not struck, and neither skipped,
    failed nor gone (those free their place for a rebuild)."""
    return (
        bool(e.get("queued"))
        and not e.get("struck")
        and e.get("outcome") not in ("skipped", "failed", "gone")
    )


def day_time(day: date, execute_time: str, sunday: str | None) -> str:
    """The execute time in force on ``day``: Sunday's own when the user set one (#209), else the
    day's."""
    return sunday if sunday is not None and day.weekday() == SUNDAY else execute_time


def executes_at(queued_at: datetime, day: date, execute_time: str = EXECUTE_TIME) -> datetime:
    """When an entry executes, in UTC: the later of its queueing plus the veto window and the
    day's execute time on the Central clock (the ruling's addition: a window that closes while
    the user sleeps is no veto)."""
    hh, mm = (int(x) for x in execute_time.split(":"))
    at = datetime.combine(day, time(hh, mm), EXECUTE_TZ)
    return max(queued_at + WINDOW, at).astimezone(UTC)


def merge(
    old: Sequence[Mapping[str, Any]],
    new: Iterable[Mapping[str, Any]],
    day: date,
    execute_time: str,
    now: datetime,
) -> list[dict[str, Any]]:
    """A rebuild of the day: the old entries struck or executed kept by id as they are; the new
    build's others, each queued one with when it was first queued (an entry the old build queued
    keeps its time; one new to the queue is queued now, with a full window) and when it
    executes (:func:`executes_at`). An old entry queued and not executed that the new build no
    longer has, or one an earlier rebuild superseded, is kept :data:`SUPERSEDED` (#209): not
    queued, holding no place, queued again with a new window if a later solve has it again."""
    new = list(new)
    keep = {e["id"]: dict(e) for e in old if kept(e)}
    before = {e["id"]: e for e in old}
    out = list(keep.values())
    for e in new:
        if e["id"] in keep:
            continue
        queued_at = at = None
        if e["queued"]:
            prior = before.get(e["id"]) or {}
            queued_at = (prior.get("queued_at") if prior.get("queued") else None) or now.isoformat()
            at = executes_at(datetime.fromisoformat(queued_at), day, execute_time).isoformat()
        out.append({**e, "queued_at": queued_at, "executes_at": at})
    ids = {e["id"] for e in new}
    for e in old:
        if e["id"] in keep or e["id"] in ids:
            continue
        if e.get("queued") or e.get("reason") == SUPERSEDED:
            out.append(
                {
                    **e,
                    "queued": False,
                    "reason": SUPERSEDED,
                    "rank": None,
                    "executes_at": None,
                    "superseded_at": e.get("superseded_at") or now.isoformat(),
                }
            )
    return out


def retime(
    entries: Iterable[Mapping[str, Any]], day: date, execute_time: str
) -> list[dict[str, Any]]:
    """The day's entries after the user set another execute time: each queued one not executed
    executes at the new time, never sooner than a full window after it was queued."""
    out = []
    for e in entries:
        e = dict(e)
        if e.get("queued") and not e.get("outcome") and e.get("queued_at"):
            queued_at = datetime.fromisoformat(e["queued_at"])
            e["executes_at"] = executes_at(queued_at, day, execute_time).isoformat()
        out.append(e)
    return out


def landed(e: Mapping[str, Any]) -> bool:
    """Whether an entry's add is on my roster: added, a claim won, or (a dry run's stand-in for an
    add) a free agent it would claim."""
    if e.get("outcome") == "added" or e.get("resolved") == "won":
        return True
    return e.get("outcome") == "would_claim" and e.get("availability") == FREE_AGENT


def churn_drop(e: Mapping[str, Any]) -> int | None:
    """A churn's held drop H (#221), None for any other entry."""
    if e.get("basis") != CHURN:
        return None
    return (e.get("held_drop") or {}).get("player") or e.get("drop")


def drop_outcome(e: Mapping[str, Any]) -> str | None:
    """The outcome of a churn's live drop run on record (``drop_run``), None before one."""
    return (e.get("drop_run") or {}).get("outcome")


def claim_drop(e: Mapping[str, Any]) -> int | None:
    """The drop a placed claim carries at Yahoo (#411): none for a churn whose held drop landed,
    since its claim then goes in on the add page with no drop (#221 part 3, the due list's); else
    the entry's own drop. A churn before its drop run keeps H: its claim is not placed yet."""
    if churn_drop(e) is not None and drop_outcome(e) == DROPPED:
        return None
    drop = e.get("drop")
    return None if drop is None else int(drop)


def waits(e: Mapping[str, Any], by_id: Mapping[str, Mapping[str, Any]]) -> dict[str, Any] | None:
    """What a week plan's step waits for (#221 part 2, the ruling's third condition): the first
    of its earlier steps (``after``) not landed, with its step and add, and the line the Queue
    screen and the pass record read (``slips`` when both are claims: the later one clears later
    than its plan's day, #364); None when it waits for nothing. A step waits only on the steps
    it does not stand without (``plans.waits_on``, #364 item 4; every earlier step in an entry
    logged before). A step whose earlier step
    failed, was lost or was struck waits on it all day: never executed out of order. A churn's
    add waits on its held drop (part 3), ``add`` then naming H; a drop that failed or was not
    confirmed holds it all day."""
    h = churn_drop(e)
    if h is not None and drop_outcome(e) != DROPPED:
        o = drop_outcome(e)
        text = "waits for its held drop" if o is None else f"its held drop {o}: not claimed today"
        return {"entry": e["id"], "step": None, "add": h, "text": text}
    for k in e.get("after") or ():
        o = by_id.get(k)
        if o is not None and landed(o):
            continue
        step = ((o or {}).get("plan") or {}).get("step")
        text = f"waits for step {step if step is not None else '?'} to land"
        # A claim behind a claim (#364, item 4): it is placed after the earlier one's waiver run
        # at the soonest, so it clears later than the day its plan gave it.
        slips = e.get("availability") == "W" and (o or {}).get("availability") == "W"
        if slips:
            text += (
                f": placed after its 4 am run, it clears later than {e.get('from') or 'planned'}"
            )
        return {"entry": k, "step": step, "add": (o or {}).get("add"), "text": text, "slips": slips}
    return None


def due(entries: Iterable[Mapping[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """The entries to execute now: queued, not struck, not executed, their window over, and (a
    week plan's step) every earlier step landed (:func:`waits`)."""
    entries = list(entries)
    by_id = {e["id"]: e for e in entries}
    return [
        dict(e)
        for e in entries
        if e.get("queued")
        and not e.get("struck")
        and not e.get("outcome")
        and e.get("executes_at")
        and datetime.fromisoformat(e["executes_at"]) <= now
        and waits(e, by_id) is None
    ]


def held(entries: Iterable[Mapping[str, Any]], now: datetime) -> list[dict[str, Any]]:
    """The entries :func:`due` holds on an earlier step (or a churn on its held drop) now: their
    window over and nothing else stopping them, each with what it waits for."""
    entries = list(entries)
    by_id = {e["id"]: e for e in entries}
    out = []
    for e in entries:
        if not (e.get("queued") and not e.get("struck") and not e.get("outcome")):
            continue
        if not e.get("executes_at") or datetime.fromisoformat(e["executes_at"]) > now:
            continue
        w = waits(e, by_id)
        if w is not None:
            out.append({"id": e["id"], "add": e["add"], "waits": w})
    return out


def effective_bid(e: Mapping[str, Any]) -> int:
    """The bid a claim is placed with: $0 when the user struck the bid alone."""
    return 0 if e.get("bid_struck") else int((e.get("bid") or {}).get("amount") or 0)


def resolve(
    e: Mapping[str, Any],
    added: frozenset[int],
    elsewhere: frozenset[int],
    roster: frozenset[int] = frozenset(),
    overdue: bool = False,
) -> str | None:
    """A placed claim's outcome the morning after, from the league's transactions: ``won`` when
    my team added the player, ``lost`` when another team has him; None while neither shows. Once
    ``overdue``, past its clear day (#324), a player on my ``roster`` is ``won`` whatever the
    transactions show (a win may have scrolled off them), and a claim neither settles ``lapsed``."""
    if e.get("outcome") not in PLACED or e.get("resolved"):
        return e.get("resolved")
    if overdue and e["add"] in roster:
        return "won"
    if e["add"] in added:
        return "won"
    if e["add"] in elsewhere:
        return "lost"
    return "lapsed" if overdue else None


#: Why a player on Yahoo's can't-cut list is protected (#220).
CANTCUT_REASON = "on Yahoo's can't-cut list"


def keep_reason(
    net_positive: bool, beats_best: bool, returns: bool, bench: bool, cantcut: bool = False
) -> str:
    """Why the keep rule protects a player, in words (#124): Yahoo's can't-cut list first (#220)."""
    if cantcut:
        return CANTCUT_REASON
    if bench and not (net_positive and beats_best and returns):
        return (
            "better than the best add over the season and back within a week: he stays on the bench"
        )
    return "net positive, not beaten by the best add by the floor, and back this season"


# --------------------------------------------------------------------------- a cleared player (#341)
#: The held slots a cleared player blocks every transaction from (Yahoo's Error 845, #318).
CLEARED_SLOTS = ("IL", "IL+")
#: The parts a team page posts, where a player's status is drawn: a team's roster and its lineup
#: of a day.
TEAM_PARTS = ("roster/", "lineup/")


def newest_statuses(
    states: Iterable[tuple[str, Mapping[str, Any]]], players: Iterable[int]
) -> dict[int, dict[str, Any]]:
    """Each of ``players``' status in the newest team-page read of him in any league: ``{status,
    read_at, league}``. ``states`` are the leagues' ids with their stored parts by key. A
    player's status is the NBA's, the same in every league, so a read in another league a minute
    ago says more than this league's read this morning (#341)."""
    want = set(players)
    out: dict[int, dict[str, Any]] = {}
    for league, parts in states:
        for key, part in (parts or {}).items():
            if not str(key).startswith(TEAM_PARTS) or not isinstance(part, Mapping):
                continue
            try:
                at = datetime.fromisoformat(str(part.get("fetched_at")))
            except ValueError:
                continue
            at = at if at.tzinfo else at.replace(tzinfo=UTC)
            data = part.get("data")
            spots = data.get("spots") if isinstance(data, Mapping) else None
            for spot in spots or ():
                p = spot.get("player") if isinstance(spot, Mapping) else None
                pid = p.get("yahoo_id") if isinstance(p, Mapping) else None
                if pid not in want or (pid in out and out[pid]["at"] >= at):
                    continue
                out[pid] = {"status": p.get("status"), "at": at, "league": str(league)}
    return {
        k: {"status": v["status"], "read_at": v["at"].isoformat(), "league": v["league"]}
        for k, v in out.items()
    }


def held_cleared(
    held: Iterable[tuple[int, str, str | None]], newest: Mapping[int, Mapping[str, Any]]
) -> list[dict[str, Any]]:
    """My players on IL or IL+ (``held``: id, slot and this league's read of his status) whose
    newest status (``newest``, :func:`newest_statuses`; this league's read when none) no longer
    fits the slot: while one sits there Yahoo refuses every claim (Error 845), so the claim waits
    for his comeback (#341). Each is ``{player, slot, status, read_at, league}``: the newest read's
    time and league, this league's when its own read is the newest (``newest`` scans every
    league, this one included); null only when no team-page read of him is stored at all."""
    out = []
    for pid, slot, status in held:
        if slot not in CLEARED_SLOTS:
            continue
        read = newest.get(pid)
        now = read["status"] if read else status
        if mv.is_cleared(now, slot):
            out.append(
                {
                    "player": pid,
                    "slot": slot,
                    "status": now,
                    "read_at": read["read_at"] if read else None,
                    "league": read["league"] if read else None,
                }
            )
    return out


def returned_since(runs: Iterable[Mapping[str, Any]], read_at: datetime | None) -> set[int]:
    """The players a live lineup run of ``runs`` (the day's log) moved off IL or IL+ after the
    roster read at ``read_at``: a ``return`` step whose outcome is ``set`` and whose player the
    run's ``diff`` does not show off target. The comeback page posts its read before it
    saves, so the stored roster still holds the player there until the next read; the claims of
    the same pass must not wait on them (#508). A read newer than the run wins; none, or a run with no
    time, says nothing."""
    if read_at is None:
        return set()
    read_at = read_at if read_at.tzinfo else read_at.replace(tzinfo=UTC)
    out: set[int] = set()
    for run in runs:
        if run.get("mode") != "live":
            continue
        try:
            at = datetime.fromisoformat(str(run.get("at")))
        except ValueError:
            continue
        if (at if at.tzinfo else at.replace(tzinfo=UTC)) <= read_at:
            continue
        diff = run.get("diff") if isinstance(run.get("diff"), Mapping) else {}
        for s in run.get("steps") or ():
            if (
                isinstance(s, Mapping)
                and s.get("kind") == "return"
                and s.get("outcome") == "set"
                and s.get("from_slot") in CLEARED_SLOTS
                and str(s.get("player")) not in diff
            ):
                out.add(int(s["player"]))
    return out


# --------------------------------------------------------------------------- a claim re-judged (#345)
#: A placed claim's verdict once a held player cleared: it still pays, or it is cancelled.
KEEP = "keep"
CANCEL = "cancel"
#: A re-judged claim whose league no longer has a cleared held player: the verdict lapses.
NO_CLEARED = "no held player cleared any more: the claim stands as placed"
#: A claim the build cannot judge: its add is out of the pool or the move no longer fits.
NOT_JUDGED = "not judged: the add is out of the pool or the move no longer fits the roster"


def _back(held: Sequence[int]) -> str:
    return f"with {' and '.join(str(k) for k in held)} back"


def rejudge_verdict(
    add: int,
    held: Sequence[int],
    gain: float | None,
    value: float | None,
    floor: Floor,
    season_costly: bool | None,
    comeback_drops: Mapping[int, int],
    no_room: Sequence[int] | None = None,
    fill: bool = False,
) -> tuple[str, str]:
    """A placed claim's verdict once ``held`` (my cleared held players) come back (#345), judged
    as the build judges a new entry: on its judging horizon with their comebacks' drops charged
    (``gain``), the season guard (``season_costly``) and the noise floor (``floor``, on ``gain``
    and ``value``); and cancelled whenever a comeback would drop the claim's own add
    (``comeback_drops``: each cleared player and whom his comeback sends). ``(verdict, reason)``,
    the reason in words without a figure. A no-drop claim the room no longer fits (``no_room``,
    the claims that take it, #360) is cancelled first: Yahoo's run would fail it. A ``fill``
    placed under fills first (#515) clears the floor with any gain above zero."""
    if no_room is not None:
        takers = " and ".join(str(k) for k in no_room)
        if not takers:
            return CANCEL, "no open spot left for it"
        verb = "takes" if len(no_room) == 1 else "take"
        return CANCEL, f"no open spot left for it: {takers} {verb} the room"
    back = _back(held)
    sends = sorted(k for k, d in comeback_drops.items() if d == add)
    if sends:
        return CANCEL, f"{_back(sends)} his comeback would drop {add}, the claim's own add"
    if season_costly:
        return CANCEL, f"{back} it costs the season (season-costly)"
    if fill:
        below = None if gain is not None and gain > mv.EPS else ZERO
    else:
        below = floor.below(gain, value)
    if below is not None:
        return CANCEL, f"{back} it is below the noise floor ({below})"
    return KEEP, f"{back} it still clears the noise floor"
