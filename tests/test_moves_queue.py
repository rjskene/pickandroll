"""The moves executor's queue (#171): each armed league's three weeks' set as entries, the reasons a
move is left out in the ruling's order, the noise floor, the bid, the veto window and the day's
rebuild; the store, the routes, the pass log under ``moves``, the live check and the digest's
line. Nothing here clicks anything: the execute pass is the extension's (PR 2).

The pure cases use made-up moves (Yahoo-like ids, dollar figures); the routes run on the season
tests' fixture league, Yahoo faked.
"""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest

from pickandroll.api import leagues, season_cantcut, season_queue, season_scorecard
from pickandroll.api import season_autopilot as ap
from pickandroll.season import autopilot as qa
from pickandroll.season import lift as lf
from pickandroll.season.state import Player, Transaction
from tests.test_season import LEAGUE, NOW, season_client, strategy_league, write_folder

PRIVATE = "100002"
#: A points league: the landing hides it, the Queue screen's one switch does not (#205).
POINTS = "100003"
DAY = date(2026, 10, 21)
WEEK = (date(2026, 10, 19), date(2026, 10, 25))
NEXT = (date(2026, 10, 26), date(2026, 11, 1))
TYPICAL = (0.1, "the plan floor until 10 moves")


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        yield c


# --------------------------------------------------------------------------- the bid
def test_the_bid_is_the_gain_over_the_typical_times_the_flag_and_the_sizing():
    # Rounded half up: 2.5 typicals bid $3, 1.5 bid $2.
    assert qa.bid_of(0.25, TYPICAL, 100, None, None, "W").amount == 3
    assert qa.bid_of(0.75, (0.5, "the median"), 100, None, None, "W").amount == 2
    bid = qa.bid_of(0.16, TYPICAL, 100, None, None, "W")
    assert (bid.amount, bid.base) == (2, 2)
    assert bid.reason == "$2: gain 2x the typical (the plan floor until 10 moves)"
    # Doubled for a breakout flag, tripled for a strong one; a player only watched is unflagged.
    assert qa.bid_of(0.3, TYPICAL, 100, "add", None, "W").amount == 6
    assert qa.bid_of(0.3, TYPICAL, 100, "must-add", None, "W").amount == 9
    assert qa.bid_of(0.3, TYPICAL, 100, "watch", None, "W").amount == 3
    bid = qa.bid_of(0.3, TYPICAL, 100, "must-add", 0.5, "W")
    assert (bid.amount, bid.base, bid.factor, bid.sizing) == (5, 3, 3, 0.5)
    assert bid.reason == (
        "$5: gain 3x the typical (the plan floor until 10 moves), x3 for a strong breakout flag,"
        " x0.5 FAAB sizing"
    )
    # A sizing above 1 scales a bid above a routine stream's.
    bid = qa.bid_of(0.2, TYPICAL, 100, None, 1.5, "W")
    assert (bid.amount, bid.base) == (3, 2) and bid.reason.endswith(", x1.5 FAAB sizing")
    # Clamped to the budget left and nothing else; a free agent is added for $0.
    bid = qa.bid_of(2.0, TYPICAL, 7.6, "add", None, "W")
    assert bid.amount == 7 and bid.reason.endswith(", clamped to the $7 left")
    bid = qa.bid_of(0.5, TYPICAL, 0, None, None, "W")
    assert bid.amount == 0 and bid.reason.endswith(", clamped to the $0 left")
    bid = qa.bid_of(2.0, TYPICAL, 100, "must-add", None, "FA")
    assert (bid.amount, bid.reason) == (0, "$0: a free agent is added at once")
    assert qa.bid_of(0.5, TYPICAL, None, None, None, "W").amount == 5


def test_a_lifted_move_bids_as_a_flagged_claim_with_no_flag_factor():
    """#435, the master's ruling of 2026-11-19: the lift counts the flag once, in the gain. A
    lifted move's base is at least one typical, with no x2 or x3; a flagged add whose move is not
    lifted keeps its factor."""
    lifted = qa.bid_of(0.25, TYPICAL, 100, "must-add", None, "W", lifted=True)
    assert (lifted.amount, lifted.base, lifted.factor) == (3, 3, 1)
    assert lifted.reason == (
        "$3: gain 3x the typical (the plan floor until 10 moves), on a line lifted by a breakout"
        " flag"
    )
    plain = qa.bid_of(0.25, TYPICAL, 100, "must-add", None, "W")
    assert (plain.amount, plain.factor) == (9, 3)
    # Never a routine $0: a lifted move is a flagged claim, even at the watch level.
    for flag in ("watch", "add", None):
        assert qa.bid_of(0.01, TYPICAL, 100, flag, None, "W", lifted=True).amount == 1
    assert qa.bid_of(0.25, TYPICAL, 2, "add", None, "W", lifted=True).amount == 2
    assert qa.bid_of(0.25, TYPICAL, 100, "add", None, "FA", lifted=True).amount == 0


def test_a_routine_stream_bids_nothing_and_a_flagged_claim_bids_as_before():
    """The user's ruling of 2026-11-15 (#391): a claim whose gain rounds to one typical or less,
    with no breakout flag, bids $0; a flagged one keeps its floor of one typical."""
    for gain in (0.14, 0.12, 0.1, 0.05, 0.01, 0.0, -0.2):
        bid = qa.bid_of(gain, TYPICAL, 100, None, None, "W")
        assert (bid.amount, bid.reason) == (0, "$0: a routine stream"), gain
        assert bid.base <= 1 and bid.factor == 1
    # A player only watched is no flag, and neither the sizing nor the budget lifts a routine bid.
    assert qa.bid_of(0.12, TYPICAL, 100, "watch", None, "W").amount == 0
    assert qa.bid_of(0.12, TYPICAL, 100, None, 3.0, "W").amount == 0
    assert qa.bid_of(0.12, TYPICAL, None, None, None, "W").amount == 0
    assert qa.bid_of(0.12, TYPICAL, 0, None, None, "W").reason == "$0: a routine stream"
    # No typical yet (0 or below) reads as one typical: routine.
    assert qa.bid_of(0.3, (0.0, "none"), 100, None, None, "W").amount == 0
    # A breakout flag bids its factor at the least, as before the ruling.
    for gain in (0.12, 0.01, -0.2):
        assert qa.bid_of(gain, TYPICAL, 100, "add", None, "W").amount == 2
        assert qa.bid_of(gain, TYPICAL, 100, "must-add", None, "W").amount == 3
    bid = qa.bid_of(0.01, TYPICAL, 100, "add", None, "W")
    assert bid.base == 1
    assert (
        bid.reason
        == "$2: gain 1x the typical (the plan floor until 10 moves), x2 for a breakout flag"
    )
    # A free agent is untouched (a standard-waivers league's claim never reaches bid_of).
    assert (
        qa.bid_of(0.12, TYPICAL, 100, None, None, "FA").reason
        == "$0: a free agent is added at once"
    )


def test_the_typical_gain_is_the_plan_floor_until_ten_moves_then_the_median():
    assert qa.typical_gain([0.5] * 9, 0.1) == TYPICAL
    assert qa.typical_gain([0.2] * 5 + [0.4] * 5, 0.1) == (0.3, "the fortnight's median")


# --------------------------------------------------------------------------- the floor
def test_the_floor_is_the_plan_floor_until_twenty_moves_are_scored_then_both_apply():
    few = qa.noise_floor([1.0, -1.0] * 9, 0.1)
    assert (few.scored, few.moves, few.to_dict()["applies"]) == (None, 18, "plan")
    assert few.below(0.09, 1000.0) == "plan" and few.below(0.1, -5.0) is None
    floor = qa.noise_floor([2.0, -2.0] * 10, 0.1)
    assert floor.scored == pytest.approx(2.052, abs=1e-3) and floor.moves == 20
    assert floor.to_dict()["applies"] == "plan and scored"
    # The scored floor is in the scorer's units, against the move's value; the plan floor still
    # holds whatever the spread.
    assert floor.below(0.2, 1.0) == "scored"
    assert floor.below(0.2, 3.0) is None
    assert floor.below(0.05, 300.0) == "plan"
    assert floor.below(None, 300.0) == "plan" and floor.below(0.2, None) == "scored"


def scored_row(projected: float, realized: float, complete: bool = True, own: bool = True):
    """A scorecard move row, scored on the three weeks after."""
    return {
        "judged": "three",
        "projected": {"set": "three", "value": {"horizons": {"three": {"value": projected}}}},
        "realized": {
            "valued": True,
            "scorer": {"own": own},
            "horizons": {"three": {"value": realized, "complete": complete}},
        },
    }


def placed_row(block, match=None):
    """A scorecard move row the queue placed: the old match's own figures (``match``, a scored
    row of other numbers by default) and the placed block on the decision that placed it."""
    return {**(match or scored_row(100.0, -100.0)), "placed": block}


def test_the_spread_pools_the_public_leagues_placed_moves_by_scoring():
    rows = [
        placed_row(scored_row(10.0, 4.0)),
        placed_row(scored_row(5.0, 9.0)),
        placed_row(scored_row(1.0, 0.0, complete=False)),
        placed_row(scored_row(1.0, 2.0, own=False)),
        # Made by hand, or before the queue: scored on the match, never pooled (#527).
        scored_row(7.0, 0.0),
        {**scored_row(7.0, 0.0), "placed": None},
    ]
    payloads = [
        {"league": "900001", "public": True, "weeks": [{"moves": rows}]},
        {"league": "900002", "public": True, "weeks": [{"moves": [placed_row(scored_row(2, 1))]}]},
        {"league": "900003", "public": False, "weeks": [{"moves": [placed_row(scored_row(9, 0))]}]},
    ]
    scoring = {"900001": "categories", "900002": "points", "900003": "categories"}
    # Only the placed blocks scored whose horizon is over, on their own decision's figures (not
    # the match's); the private league is never pooled.
    assert season_queue.scored_differences(payloads, scoring) == {
        "categories": [-6.0, 4.0],
        "points": [-1.0],
    }
    # The floor's record names what the spread is measured on.
    assert qa.noise_floor([], 0.1).to_dict()["from"] == qa.SCORED_FROM == "placed"


def test_a_week_plans_steps_are_one_scored_decision_for_the_floor_and_the_summary():
    plan = {"id": "20261021T120000000000-moves-bbm:week_plan", "day": "2026-10-21"}

    def stepped(projected, realized, n):
        row = scored_row(projected, realized)
        row["projected"] = {**row["projected"], "set": "week_plan", "plan": {**plan, "step": n}}
        return row

    rows = [stepped(3.0, 1.0, 1), scored_row(5.0, 9.0), stepped(2.0, 2.5, 2)]
    assert season_scorecard.compared_units(rows) == [("three", 5.0, 3.5), ("three", 5.0, 9.0)]
    # The floor pools the placed blocks: a placed plan's steps are one decision too.
    placed = [placed_row(r) for r in rows]
    payloads = [{"league": "900001", "public": True, "weeks": [{"moves": placed}]}]
    assert season_queue.scored_differences(payloads, {"900001": "categories"}) == {
        "categories": [-1.5, 4.0]
    }
    compared = season_scorecard.moves_summary(
        [{**r, "match": {"kind": "as_recommended"}} for r in rows]
    )["compared"]
    assert (compared["moves"], compared["projected"], compared["realized"]) == (2, 10.0, 12.5)
    # A move in both sets reads as the plan's step: the queue executed the plan.
    value = {"horizons": {"three": {"value": 1.0}}}
    sets = [
        {"key": "three", "moves": [{"add": 1, "drop": 2, "value": value}]},
        {"key": "week_plan", "moves": [{"add": 1, "drop": 2, "value": value, "plan": plan}]},
    ]
    match = {"kind": "as_recommended", "entry": "e", "move": {"add": 1, "drop": 2}}
    got = season_scorecard.logged_move([{"id": "e", "sets": sets}], match)
    assert (got["set"], got["plan"]) == ("week_plan", plan)


# --------------------------------------------------------------------------- the entries
def move(add, drop, gain, value=None, season=1.0, costly=False, frm="2026-10-22"):
    value = gain * 1000 if value is None else value
    return {
        "add": add,
        "drop": drop,
        "from": frm,
        "bid": None,
        "gain": {"week": gain / 2, "three": gain},
        "value": {"horizons": {"three": {"value": value}, "season": {"value": season}}},
        "season_costly": costly,
    }


def entry(*moves, week=()):
    return {
        "id": "20261021T120000000000-moves-bbm",
        "at": "2026-10-21T12:00:00+00:00",
        "source": "moves",
        "system": {"key": "bbm"},
        "knobs": {"daily_cap": 2, "plan_floor_cats": 0.1, "faab_sizing": None},
        "sets": [
            {"key": "week", "moves": list(week)},
            {"key": "three", "moves": list(moves), "held": [{"player": 7001, "slot": "IL"}]},
        ],
    }


def league_day(e, **over):
    base = {
        "league": "900001",
        "scoring": "categories",
        "entry": e,
        "mode": "dry_run",
        "private": False,
        "protected": {},
        "availability": {},
        "flags": {},
        "dropped": frozenset(),
        "budget": 100.0,
        "cap": 2,
        "adds_left": {WEEK: 4, NEXT: 4},
    }
    return qa.LeagueDay(**{**base, **over})


PLAN = qa.noise_floor([], 0.1)


def reasons(entries):
    return [(e["add"], e["reason"], e["rank"]) for e in entries]


def test_the_queue_takes_the_three_weeks_set_and_leaves_moves_out_in_the_rulings_order():
    e = entry(
        move(101, 201, 0.9),
        move(102, 202, 0.8, costly=True),  # the drop protected too: protected comes first
        move(103, 203, 0.7, costly=True),
        move(104, None, 0.6),  # dropped within the waiver days
        move(105, 205, 0.05),  # below the plan floor
        move(106, 206, 0.5),
        move(107, 207, 0.4),  # the cap of two is reached
        week=[move(901, 902, 5.0)],
    )
    day = league_day(e, protected={202: "kept"}, dropped=frozenset({104}), flags={101: "add"})
    out = qa.queue_of(day, DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [
        (101, None, 1),
        (102, qa.PROTECTED, None),
        (103, qa.SEASON_COSTLY, None),
        (104, qa.READD, None),
        (106, None, 2),
        (107, qa.OVER_CAP, None),
        (105, qa.BELOW_FLOOR, None),
    ]
    first = out[0]
    # The week set's move is not the queue's; each entry records its set, its decision and the
    # knobs in force, its bid, its floor, the IL moves its set implies.
    assert first["id"] == "2026-10-21:900001:101:201" and first["set"] == "three"
    assert first["decision"] == e["id"] and first["knobs"] == e["knobs"]
    assert first["bid"]["amount"] == 18 and first["flag"] == "add"
    assert first["floor"] == {**PLAN.to_dict(), "below": None}
    assert first["held"] == [{"player": 7001, "slot": "IL"}]
    assert (first["gain"], first["value"], first["season"]) == (0.9, 900.0, 1.0)
    assert out[-1]["floor"]["below"] == "plan"
    assert out[3]["id"] == "2026-10-21:900001:104:0"


def test_a_week_with_no_adds_left_queues_nothing_that_clears_in_it():
    e = entry(move(101, 201, 0.9), move(102, 202, 0.8), move(103, 203, 0.7, frm="2026-10-26"))
    out = qa.queue_of(league_day(e, adds_left={WEEK: 1, NEXT: 4}, cap=3), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [(101, None, 1), (102, qa.NO_ADDS, None), (103, None, 2)]
    # No limit read: None.
    out = qa.queue_of(league_day(e, adds_left={WEEK: None}, cap=3), DAY, PLAN, TYPICAL, None)
    assert [x["queued"] for x in out] == [True, True, True]


def test_the_private_league_and_an_off_league_queue_nothing():
    e = entry(move(101, 201, 0.9))
    assert reasons(qa.queue_of(league_day(e, private=True), DAY, PLAN, TYPICAL, None)) == [
        (101, qa.PRIVATE, None)
    ]
    assert reasons(qa.queue_of(league_day(e, mode="off"), DAY, PLAN, TYPICAL, None)) == [
        (101, qa.OFF, None)
    ]


def test_a_rebuild_keeps_struck_and_executed_entries_and_a_new_entry_gets_its_full_hour():
    e = entry(move(101, 201, 0.9), move(102, 202, 0.8), move(103, 203, 0.7))
    early = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)  # 05:00 Central
    first = qa.merge([], qa.queue_of(league_day(e), DAY, PLAN, TYPICAL, None), DAY, "09:00", early)
    nine = "2026-10-21T14:00:00+00:00"  # 09:00 Central (#193)
    assert [(x["add"], x["queued"], x["executes_at"]) for x in first] == [
        (101, True, nine),
        (102, True, nine),
        (103, False, None),
    ]
    # The user strikes the first; a rebuild at 08:30 Central keeps it struck, leaves its move
    # out of the build and queues the next with a full window from now.
    first[0]["struck"] = True
    kept = [x for x in first if qa.kept(x)]
    later = datetime(2026, 10, 21, 13, 30, tzinfo=UTC)
    day = league_day(
        e,
        kept=frozenset(x["id"] for x in kept),
        done=sum(1 for x in kept if qa.holds_place(x)),
    )
    again = qa.merge(first, qa.queue_of(day, DAY, PLAN, TYPICAL, None), DAY, "09:00", later)
    by = {x["add"]: x for x in again}
    assert by[101]["struck"] and by[101]["executes_at"] == nine
    assert (by[102]["queued_at"], by[102]["executes_at"]) == (early.isoformat(), nine)
    assert by[103]["queued"] and by[103]["queued_at"] == later.isoformat()
    assert by[103]["executes_at"] == "2026-10-21T14:30:00+00:00"
    # Another execute time later: each not executed is timed again, never sooner than its hour.
    retimed = {x["add"]: x["executes_at"] for x in qa.retime(again, DAY, "08:00")}
    assert retimed[102] == "2026-10-21T13:00:00+00:00"
    assert retimed[103] == "2026-10-21T14:30:00+00:00"


def test_the_default_execute_time_is_07_00_on_the_central_clock_either_side_of_the_dst_change(
    tmp_path,
):
    # #193: 07:00 Central until the user sets another, 12:00 UTC in October (CDT) and 13:00 UTC
    # in December (CST).
    assert (qa.EXECUTE_TIME, qa.EXECUTE_TZ.key) == ("07:00", "America/Chicago")
    assert season_queue.settings(tmp_path) == {
        "execute_time": "07:00",
        "at": None,
        "by": None,
        "set": False,
        "sunday_execute_time": None,
        "sunday_at": None,
        "sunday_by": None,
    }
    early = datetime(2026, 10, 21, 5, 0, tzinfo=UTC)
    assert qa.executes_at(early, DAY) == datetime(2026, 10, 21, 12, 0, tzinfo=UTC)
    winter = date(2026, 12, 1)
    assert qa.executes_at(datetime(2026, 12, 1, 5, 0, tzinfo=UTC), winter) == datetime(
        2026, 12, 1, 13, 0, tzinfo=UTC
    )


def test_a_sunday_execute_time_holds_on_sundays_only():
    # #209: null until the user sets one, and then Sunday's alone.
    sunday, monday = date(2026, 10, 25), date(2026, 10, 26)
    assert qa.day_time(sunday, "09:00", None) == "09:00"
    assert qa.day_time(sunday, "09:00", "22:30") == "22:30"
    assert qa.day_time(monday, "09:00", "22:30") == "09:00"
    # A Sunday entry queued in the morning executes at 22:30 Central (03:30 UTC Monday).
    morning = datetime(2026, 10, 25, 10, 0, tzinfo=UTC)
    at = qa.executes_at(morning, sunday, qa.day_time(sunday, "09:00", "22:30"))
    assert at == datetime(2026, 10, 26, 3, 30, tzinfo=UTC)


def test_a_rebuild_keeps_an_entry_its_solve_no_longer_has_as_superseded():
    # #209: the morning queues 101 and 102; the evening's solve has 102 and 104 instead.
    morning = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
    first = qa.merge(
        [],
        qa.queue_of(
            league_day(entry(move(101, 201, 0.9), move(102, 202, 0.8))), DAY, PLAN, TYPICAL, None
        ),
        DAY,
        "09:00",
        morning,
    )
    first.append(
        {**first[0], "id": "x:900001:105:0", "add": 105, "queued": False, "reason": qa.BELOW_FLOOR}
    )
    evening = datetime(2026, 10, 22, 2, 30, tzinfo=UTC)
    new = qa.queue_of(
        league_day(entry(move(102, 202, 0.8), move(104, 204, 0.7))), DAY, PLAN, TYPICAL, None
    )
    again = qa.merge(first, new, DAY, "09:00", evening)
    by = {x["add"]: x for x in again}
    gone = by[101]
    assert (gone["queued"], gone["reason"], gone["rank"], gone["executes_at"]) == (
        False,
        qa.SUPERSEDED,
        None,
        None,
    )
    assert gone["superseded_at"] == evening.isoformat() and gone["queued_at"] == morning.isoformat()
    # It holds no place and is never due; the one kept keeps its time, the new one its hour.
    assert not qa.holds_place(gone)
    assert {x["add"] for x in qa.due(again, evening + timedelta(days=1))} == {102, 104}
    assert by[102]["queued_at"] == morning.isoformat()
    assert by[104]["queued_at"] == evening.isoformat()
    # An entry the morning never queued and the evening does not have is left out, as before.
    assert 105 not in by
    # Superseded again, it keeps its first time; queued again, a new window from that solve.
    later = evening + timedelta(minutes=30)
    third = qa.merge(again, new, DAY, "09:00", later)
    assert {x["add"]: x for x in third}[101]["superseded_at"] == evening.isoformat()
    back = qa.queue_of(league_day(entry(move(101, 201, 0.9))), DAY, PLAN, TYPICAL, None)
    fourth = {x["add"]: x for x in qa.merge(third, back, DAY, "09:00", later)}
    assert fourth[101]["queued"] and fourth[101]["queued_at"] == later.isoformat()
    assert fourth[101]["executes_at"] == (later + qa.WINDOW).isoformat()


def test_the_entries_due_are_the_queued_ones_past_their_window_with_the_bid_to_place():
    e = entry(move(101, 201, 0.3), move(102, 202, 0.2))
    now = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)  # 05:00 Central
    out = qa.merge([], qa.queue_of(league_day(e), DAY, PLAN, TYPICAL, None), DAY, "09:00", now)
    assert qa.due(out, now + timedelta(hours=3)) == []
    out[1]["bid_struck"] = True
    due = qa.due(out, datetime(2026, 10, 21, 14, 0, tzinfo=UTC))
    assert [x["add"] for x in due] == [101, 102]
    assert [qa.effective_bid(x) for x in due] == [3, 0]
    out[0]["struck"], out[1]["outcome"] = True, "would_claim"
    assert qa.due(out, datetime(2026, 10, 21, 17, 0, tzinfo=UTC)) == []


# --------------------------------------------------------------------------- the week plan
def step(add, drop, gain, frm, after, n, basis="drop", costly=False):
    plan = {"id": "20261021T120000000000-moves-bbm:week_plan", "day": "2026-10-21"}
    return {
        **move(add, drop, gain, frm=frm, costly=costly),
        "basis": basis,
        "after": list(range(after)),
        "plan": {**plan, "step": after + 1, "steps": n},
    }


def planned(*steps):
    e = entry(move(101, 201, 0.9))
    e["sets"].append({"key": qa.WEEK_PLAN, "moves": list(steps), "held": []})
    return e


def test_the_queue_takes_the_week_plan_in_its_order_and_only_todays_steps():
    # A step below the floor and one flagged on its own are queued: the plan is the unit
    # (the ruling's first condition); a step dated later is shown, never queued (the second).
    e = planned(
        step(111, 211, 0.05, "2026-10-21", 0, 4, costly=True),
        step(112, 212, 0.3, "2026-10-21", 1, 4),
        step(113, 111, 0.2, "2026-10-23", 2, 4),
        step(114, 214, 0.4, "2026-10-21", 3, 4),
    )
    out = qa.queue_of(league_day(e, cap=3), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [
        (111, None, 1),
        (112, None, 2),
        (113, qa.LATER_STEP, None),
        (114, qa.EARLIER_HELD, None),
    ]
    first = out[0]
    assert first["set"] == qa.WEEK_PLAN and first["floor"]["below"] is None
    assert first["plan"]["step"] == 1 and first["after"] == []
    assert out[1]["after"] == ["2026-10-21:900001:111:211"]
    assert out[3]["after"] == [x["id"] for x in out[:3]]
    # A claim is today's when it is dated at the day it clears placed today.
    claims = {111: ("W", date(2026, 10, 23)), 112: ("W", date(2026, 10, 23))}
    e = planned(step(111, 211, 0.5, "2026-10-23", 0, 2), step(112, 212, 0.5, "2026-10-24", 1, 2))
    out = qa.queue_of(league_day(e, availability=claims), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [(111, None, 1), (112, qa.LATER_STEP, None)]
    # A churn step is queued as any step (#221 part 3); the cap and the protected drop hold.
    e = planned(
        step(111, 211, 0.5, "2026-10-21", 0, 3, basis="churn"),
        step(112, 212, 0.5, "2026-10-21", 1, 3),
    )
    out = qa.queue_of(league_day(e), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [(111, None, 1), (112, None, 2)]
    e = planned(step(111, 211, 0.5, "2026-10-21", 0, 2), step(112, 212, 0.5, "2026-10-21", 1, 2))
    out = qa.queue_of(league_day(e, cap=1), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [(111, None, 1), (112, qa.OVER_CAP, None)]
    # No plan logged: the three weeks' set, as before.
    assert reasons(
        qa.queue_of(league_day(entry(move(101, 201, 0.9))), DAY, PLAN, TYPICAL, None)
    ) == [(101, None, 1)]


def scored(add, drop, week, three, score, frm="2026-10-21", after=0, n=1):
    s = step(add, drop, 0.0, frm, after, n)
    s["gain"] = {"week": week, "three": three}
    s["score"] = score
    s["value"] = {"horizons": {"week": {"value": week * 2}, "season": {"value": 1.0}}}
    return s


def test_a_plan_step_is_judged_on_the_week_with_the_three_weeks_beside_it():
    out = qa.queue_of(
        league_day(planned(scored(111, 211, 0.4, -0.1, 0.367))), DAY, PLAN, TYPICAL, 1
    )
    [e] = out
    assert (e["judged"], e["gain"], e["three"], e["score"]) == ("week", 0.4, -0.1, 0.367)
    assert e["value"] == 0.8 and e["season"] == 1.0
    # A move of the three weeks' set stays where it was.
    [m] = qa.queue_of(league_day(entry(move(101, 201, 0.9))), DAY, PLAN, TYPICAL, None)
    assert (m["judged"], m["gain"], m["three"], m["score"]) == ("three", 0.9, None, None)


def test_a_step_with_a_negative_three_week_gain_bids_on_its_score():
    # #332: on the three-week gain this step would bid the floor's $1.
    [e] = qa.queue_of(
        league_day(planned(scored(111, 211, 0.6, -0.3, 0.5))), DAY, PLAN, TYPICAL, None
    )
    assert e["bid"]["amount"] == qa.bid_of(0.5, TYPICAL, 100, None, None, "W").amount == 5
    # A step logged before the score bids on its week gain.
    s = scored(111, 211, 0.6, -0.3, None)
    [e] = qa.queue_of(league_day(planned(s)), DAY, PLAN, TYPICAL, None)
    assert e["bid"]["amount"] == 6


def test_a_move_whose_drop_is_on_an_open_claim_is_not_queued_on_either_path():
    open_ = [{"id": "x", "add": 501, "drop": 201}]
    three = league_day(entry(move(101, 201, 0.9), move(102, 202, 0.8)), open_claims=open_)
    assert reasons(qa.queue_of(three, DAY, PLAN, TYPICAL, None)) == [
        (101, qa.DROP_CLAIMED, None),
        (102, None, 1),
    ]
    e = planned(step(111, 201, 0.5, "2026-10-21", 0, 2), step(112, 212, 0.5, "2026-10-21", 1, 2))
    assert reasons(qa.queue_of(league_day(e, open_claims=open_), DAY, PLAN, TYPICAL, None)) == [
        (111, qa.DROP_CLAIMED, None),
        (112, qa.EARLIER_HELD, None),
    ]
    # A claim with no drop speaks for nobody's spot.
    free = league_day(
        entry(move(101, 201, 0.9)), open_claims=[{"id": "x", "add": 501, "drop": None}]
    )
    assert reasons(qa.queue_of(free, DAY, PLAN, TYPICAL, None)) == [(101, None, 1)]


def test_a_step_whose_add_is_on_an_open_claim_is_not_placed_again_and_holds_nothing():
    open_ = [{"id": "x", "add": 111, "drop": 211}]
    e = planned(step(111, 211, 0.5, "2026-10-21", 0, 2), step(112, 212, 0.5, "2026-10-21", 1, 2))
    out = qa.queue_of(league_day(e, open_claims=open_), DAY, PLAN, TYPICAL, None)
    assert reasons(out) == [(111, qa.ALREADY_CLAIMED, None), (112, None, 1)]
    assert out[1]["after"] == []
    now = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
    merged = qa.merge([], out, DAY, "07:00", now)
    assert [x["add"] for x in qa.due(merged, now + timedelta(hours=2))] == [112]
    # The add half is the plan's alone: the three weeks' set leaves a repeat to the extension.
    three = league_day(entry(move(111, 201, 0.9)), open_claims=open_)
    assert reasons(qa.queue_of(three, DAY, PLAN, TYPICAL, None)) == [(111, None, 1)]


def test_a_step_waits_for_the_steps_before_it_to_land_and_never_runs_out_of_order():
    e = planned(step(111, 211, 0.5, "2026-10-21", 0, 2), step(112, 212, 0.5, "2026-10-21", 1, 2))
    now = datetime(2026, 10, 21, 10, 0, tzinfo=UTC)
    out = qa.merge([], qa.queue_of(league_day(e), DAY, PLAN, TYPICAL, None), DAY, "07:00", now)
    later = now + timedelta(hours=2)
    assert [x["add"] for x in qa.due(out, later)] == [111]
    [h] = qa.held(out, later)
    assert h["id"] == out[1]["id"] and h["waits"]["text"] == "waits for step 1 to land"
    assert (h["waits"]["step"], h["waits"]["add"]) == (1, 111)
    # A claim placed is not landed until it is won; a dry run's free-agent claim stands in.
    for outcome, resolved, availability, runs in (
        ("claimed", None, "W", False),
        ("claimed", "won", "W", True),
        ("claimed", "lost", "W", False),
        ("failed", None, "FA", False),
        ("skipped", None, "FA", False),
        ("would_claim", None, "W", False),
        ("would_claim", None, "FA", True),
        ("added", None, "FA", True),
    ):
        first = {**out[0], "outcome": outcome, "resolved": resolved, "availability": availability}
        due = qa.due([first, out[1]], later)
        assert [x["add"] for x in due] == ([112] if runs else []), outcome
        assert (qa.held([first, out[1]], later) == []) is runs
    # Struck, the first step never lands: the second is held all day.
    assert qa.due([{**out[0], "struck": True}, out[1]], later) == []


# --------------------------------------------------------------------------- what a build reads
def transaction(kind, player, team, when, group=0):
    return Transaction(
        kind, Player(player, f"Player {player}", "X", ("PG",)), team, None, None, when, group
    )


def league(transactions, waiver_days=2, me=4, roster=(), read=None):
    settings = SimpleNamespace(my_team_id=me, waiver_days=waiver_days)
    fetched = {} if read is None else {"transactions": (read, "t"), f"roster/{me}": (read, "t")}
    spots = [SimpleNamespace(player=SimpleNamespace(yahoo_id=p)) for p in roster]
    return SimpleNamespace(
        settings=settings,
        transactions=transactions,
        teams=(),
        my_roster=tuple(spots),
        fetched=fetched,
    )


def test_a_drop_within_the_waiver_days_is_never_added_back():
    s = league(
        [
            transaction("drop", 301, 4, "Oct 20, 3:57 am"),
            transaction("drop", 302, 4, "Oct 18, 3:57 am"),
            transaction("drop", 303, 9, "Oct 21, 1:00 am"),
        ]
    )
    assert season_queue.dropped_recently(s, DAY) == {301}
    assert season_queue.dropped_recently(league(s.transactions, waiver_days=3), DAY) == {301, 302}


def test_a_claim_counts_against_its_week_when_placed_and_resolves_from_the_transactions():
    adds = {"weeks": [{"start": "2026-10-19", "end": "2026-10-25", "adds": 2}]}
    taken = [{"id": "2026-10-20:900001:101:0", "from": "2026-10-21"}, {"id": "x", "from": None}]
    assert season_queue.adds_left(adds, taken) == {WEEK: 1}
    placed = [
        {
            "id": "2026-10-20:900001:101:0",
            "league": "900001",
            "add": 101,
            "outcome": "claimed",
            "resolved": None,
        },
        {
            "id": "2026-10-20:900001:102:0",
            "league": "900001",
            "add": 102,
            "outcome": "claimed",
            "resolved": None,
        },
        {
            "id": "2026-10-20:900001:103:0",
            "league": "900001",
            "add": 103,
            "outcome": "claimed",
            "resolved": None,
        },
        {
            "id": "2026-10-20:900001:104:0",
            "league": "900001",
            "add": 104,
            "outcome": "would_claim",
            "resolved": None,
        },
    ]
    s = league(
        [
            transaction("add", 101, 4, "Oct 21, 4:15 am"),
            transaction("add", 102, 9, "Oct 21, 4:15 am"),
            transaction("add", 103, 4, "Oct 12, 4:15 am"),  # before the claim: another add
            transaction("add", 104, 4, "Oct 21, 4:15 am"),
        ]
    )
    queues = [{"entries": placed}]
    assert [x["add"] for x in season_queue.pending(queues, "900001")] == [101, 102, 103]
    pending = season_queue.pending(queues, "900001")
    assert season_queue.resolutions(s, pending, DAY) == {
        "2026-10-20:900001:101:0": "won",
        "2026-10-20:900001:102:0": "lost",
    }


def claim(add=101, clear="2026-10-20", day="2026-10-18", outcome="claimed") -> dict:
    return {
        "id": f"{day}:900001:{add}:0",
        "league": "900001",
        "add": add,
        "from": clear,
        "outcome": outcome,
        "resolved": None,
    }


#: The morning read of the day after the clear day, and the build on it.
READ = datetime(2026, 10, 21, 10, 10, tzinfo=UTC)


def test_a_claim_past_its_clear_day_that_nothing_settles_lapses():
    e = claim()
    assert season_queue.resolutions(league([], read=READ), [e], DAY) == {e["id"]: "lapsed"}


def test_a_claim_with_no_clear_date_lapses_after_its_queue_day():
    e = claim(clear=None, day="2026-10-20")
    assert season_queue.resolutions(league([], read=READ), [e], DAY) == {e["id"]: "lapsed"}
    same = claim(clear=None, day="2026-10-21")
    assert season_queue.resolutions(league([], read=READ), [same], DAY) == {}


def test_a_claim_on_its_clear_day_stays_pending():
    e = claim(clear="2026-10-21")
    assert season_queue.resolutions(league([], read=READ), [e], DAY) == {}


def test_the_player_on_my_roster_is_won_whatever_the_transactions_show():
    e = claim()
    s = league([], roster=[101], read=READ)
    assert season_queue.resolutions(s, [e], DAY) == {e["id"]: "won"}
    s = league([transaction("add", 101, 9, "Oct 20, 4:15 am")], roster=[101], read=READ)
    assert season_queue.resolutions(s, [e], DAY) == {e["id"]: "won"}
    # Before the day after, the transactions alone say: the roster settles nothing.
    held = claim(clear="2026-10-21")
    assert season_queue.resolutions(league([], roster=[101], read=READ), [held], DAY) == {}


def test_a_settled_claim_keeps_its_transaction_past_the_clear_day():
    won, lost = claim(), claim(102)
    s = league(
        [
            transaction("add", 101, 4, "Oct 20, 4:15 am"),
            transaction("add", 102, 9, "Oct 20, 4:15 am"),
        ],
        read=READ,
    )
    assert season_queue.resolutions(s, [won, lost], DAY) == {won["id"]: "won", lost["id"]: "lost"}


@pytest.mark.parametrize("read", [None, datetime(2026, 10, 20, 10, 10, tzinfo=UTC)])
def test_a_read_from_on_or_before_the_clear_day_lapses_nothing(read):
    assert season_queue.resolutions(league([], read=read), [claim()], DAY) == {}


def test_a_stale_roster_read_alone_lapses_nothing():
    s = league([], read=READ)
    s.fetched["roster/4"] = (datetime(2026, 10, 19, 10, 10, tzinfo=UTC), "t")
    assert season_queue.resolutions(s, [claim()], DAY) == {}


def test_a_lapsed_claim_is_not_open_and_takes_no_add():
    e = claim(clear="2026-10-20")
    adds = {"weeks": [{"start": "2026-10-19", "end": "2026-10-25", "adds": 2}]}
    assert season_queue.pending([{"entries": [{**e, "resolved": "lapsed"}]}], "900001") == []
    open_ = season_queue.pending([{"entries": [e]}], "900001")
    week = (date(2026, 10, 19), date(2026, 10, 25))
    assert season_queue.adds_left(adds, open_)[week] == 1
    settled = season_queue.resolutions(league([], read=READ), open_, DAY)
    left = [c for c in open_ if c["id"] not in settled]
    assert left == [] and season_queue.adds_left(adds, left)[week] == 2


def test_lapsed_is_a_resolution_and_not_a_landing():
    assert "lapsed" in qa.RESOLUTIONS
    assert not qa.landed({"outcome": "claimed", "resolved": "lapsed"})


# --------------------------------------------------------------------------- dollars and adds left
def funded(transactions=(), limit=4, uses_faab=True, faab=88.0, priority=3, me=4):
    """A league's standing as ``season_queue.funds`` reads it, in the week of ``DAY``."""
    settings = SimpleNamespace(
        my_team_id=me, max_weekly_adds=limit, uses_faab=uses_faab, num_teams=12
    )
    team = SimpleNamespace(team_id=4, faab=faab, waiver_priority=priority)
    week = SimpleNamespace(start=WEEK[0], end=WEEK[1])
    return SimpleNamespace(
        settings=settings,
        teams=(team,),
        transactions=list(transactions),
        current=lambda today: week,
    )


def open_claim(add, bid, clear="2026-10-22", **over):
    return {
        "id": f"2026-10-21:900001:{add}:0",
        "from": clear,
        "bid": {"amount": bid},
        **over,
    }


def test_the_funds_take_a_placed_claim_from_the_adds_and_show_its_bid():
    s = funded([transaction("add", 201, 4, "Oct 20, 4:15 am")])
    out = season_queue.funds(s, [open_claim(101, 7), open_claim(102, 5)], DAY)
    assert (out["dollars"], out["bids"], out["priority"]) == (88.0, 12, None)
    # One transaction read is the league's whole list, so the count is complete (#383).
    assert out["adds"] == {"limit": 4, "used": 1, "complete": True, "pending": 2, "left": 1}


def test_the_funds_count_a_claim_in_the_week_it_clears_and_a_struck_bid_as_nothing():
    claims = [open_claim(101, 7, clear="2026-10-26"), open_claim(102, 5, bid_struck=True)]
    out = season_queue.funds(funded(), claims, DAY)
    assert out["bids"] == 7
    assert out["adds"]["pending"] == 1 and out["adds"]["left"] == 3


def test_the_adds_left_never_go_under_nothing():
    claims = [open_claim(a, 1) for a in (101, 102, 103)]
    out = season_queue.funds(funded(limit=2), claims, DAY)
    assert out["adds"]["left"] == 0 and out["adds"]["pending"] == 2


def test_a_standard_waivers_league_shows_its_priority_and_no_dollars():
    out = season_queue.funds(funded(uses_faab=False, faab=100.0), [], DAY)
    assert (out["dollars"], out["bids"], out["priority"], out["teams"]) == (None, 0, 3, 12)


def test_a_league_with_no_budget_read_or_no_limit_says_so():
    assert season_queue.funds(funded(faab=None), [], DAY)["dollars"] is None
    out = season_queue.funds(funded(limit=None), [open_claim(101, 1)], DAY)
    assert out["adds"]["left"] is None and out["adds"]["pending"] == 0


def test_the_funds_have_no_adds_without_my_team():
    assert season_queue.funds(funded(me=None), [], DAY)["adds"] is None


# --------------------------------------------------------------------------- the routes
def queued(client) -> dict:
    """The fixture league solved and the day's queue built."""
    strategy_league(client)
    assert client.get(f"/seasons/{LEAGUE}/moves").status_code == 200
    r = client.post("/autopilot/queue/build")
    assert r.status_code == 200, r.text
    return r.json()


def three_set(client) -> dict:
    path = client.data_dir / "leagues" / LEAGUE / "season" / "decisions" / "2026-10-21.json"
    [logged] = json.loads(path.read_text())
    return logged, next(s for s in logged["sets"] if s["key"] == "three")


def row_of(q: dict, league: str = LEAGUE) -> dict:
    return next(r for r in q["leagues"] if r["league"] == league)


def test_the_build_reads_the_days_solve_and_never_solves(client):
    strategy_league(client)
    q = client.post("/autopilot/queue/build").json()
    assert row_of(q)["status"] == "not_solved" and row_of(q)["reason"].startswith("not solved")
    assert q["entries"] == []
    # Nothing was solved: the decision log has no entry.
    assert not (client.data_dir / "leagues" / LEAGUE / "season" / "decisions").exists()
    client.get(f"/seasons/{LEAGUE}/moves")
    q = client.post("/autopilot/queue/build").json()
    logged, three = three_set(client)
    row = row_of(q)
    assert row["status"] == "queued" and row["decision"] == logged["id"]
    assert (row["system"], row["cap"], row["cap_from"]) == ("bbm", 2, "the knob")
    assert row["budget"] == 100.0 and row["adds"] == logged["adds"]
    assert row["floor"]["applies"] == "plan" and row["floor"]["plan"] == 0.1
    assert row["typical"] == {"value": 0.1, "from": "the plan floor until 10 moves"}
    # Every move of the three weeks' set is an entry, queued or with its reason, none other.
    assert {(e["add"], e["drop"]) for e in q["entries"]} == {
        (m["add"], m["drop"]) for m in three["moves"]
    }
    assert all(e["set"] == "three" and e["knobs"] == logged["knobs"] for e in q["entries"])
    on = [e for e in q["entries"] if e["queued"]]
    assert [e["rank"] for e in on] == [1, 2] and row["queued"] == 2
    assert all(e["availability"] == "W" for e in on)
    # The flagged claim's move is lifted by its flag (#435): its gain took the flag, so it bids
    # with no flag factor (the master's ruling, 2026-11-19); the routine stream bids $0 (#391).
    assert on[0]["lift"]["level"] == "add" and "lift" not in on[1]
    assert [(e["bid"]["amount"], e["bid"]["reason"]) for e in on] == [
        (
            2,
            (
                "$2: gain 2x the typical (the plan floor until 10 moves), on a line lifted by a"
                " breakout flag"
            ),
        ),
        (0, "$0: a routine stream"),
    ]
    # Queued at 13:00 Central, after the day's execute time: a full hour from now.
    assert {e["executes_at"] for e in on} == {(NOW + timedelta(hours=1)).isoformat()}
    assert q["built"] == [NOW.isoformat(), NOW.isoformat()]
    # The private league is never queued.
    assert {k: v for k, v in row_of(q, PRIVATE).items() if k != "funds"} == {
        "league": PRIVATE,
        "scoring": "categories",
        "mode": "off",
        "status": "private",
        "reason": qa.PRIVATE,
    }
    # The store holds what the route answered, less each entry's pass, IL run and held drop read
    # from the logs (#200, #214, #221 part 3) and what a week plan's step waits for (part 2).
    stored = json.loads((client.data_dir / "autopilot" / "queue" / "2026-10-21.json").read_text())
    read = ("pass", "il_pass", "drop_pass", "waits")
    answered = [{k: v for k, v in e.items() if k not in read} for e in q["entries"]]
    assert stored["entries"] == answered and client.get("/autopilot/queue").json() == q


def test_an_off_league_queues_nothing_and_the_users_cap_replaces_the_knobs(client):
    put = client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert put.status_code == 200 and put.json()["mode"]["mode"] == "off"
    q = queued(client)
    assert row_of(q)["status"] == "off" and q["entries"] == []
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "dry_run", "cap": 1})
    q = client.post("/autopilot/queue/build").json()
    assert (row_of(q)["cap"], row_of(q)["cap_from"]) == (1, "the user")
    assert sum(e["queued"] for e in q["entries"]) == 1
    # The lineup executor's mode beside it is untouched; the private league is refused.
    assert leagues.lineup_mode(client.data_dir, LEAGUE)["mode"] == "dry_run"
    assert client.put(f"/leagues/{PRIVATE}/moves", json={"mode": "dry_run"}).status_code == 409
    assert client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "on"}).status_code == 422


def strike(client, entry_id: str, **body):
    return client.post(f"/autopilot/queue/{entry_id}/strike", json=body)


def test_the_queue_names_every_player_its_entries_mention_from_the_snapshot(client):
    # An empty day names nobody.
    assert client.get("/autopilot/queue").json()["names"] == {}
    q = queued(client)
    ids = {e["add"] for e in q["entries"]} | {
        e["drop"] for e in q["entries"] if e["drop"] is not None
    }
    ids |= {e["held_move"]["player"] for e in q["entries"] if e.get("held_move")}
    v = client.get(f"/seasons/{LEAGUE}").json()
    names = {a["player"]["yahoo_id"]: a["player"]["name"] for a in v["available"]}
    names |= {s["player"]["yahoo_id"]: s["player"]["name"] for s in v["roster"]}
    # Read at request time (#194): every id the entries mention, each by the snapshot's name.
    assert q["names"] == {str(k): names[k] for k in ids}
    assert client.get("/autopilot/queue").json()["names"] == q["names"]
    # The strike's answer is the same payload, names and all.
    assert strike(client, q["entries"][0]["id"]).json()["names"] == q["names"]


def test_the_user_strikes_an_entry_or_its_bid_and_a_rebuild_keeps_it(client, monkeypatch):
    # The lift off (#435): this league's third move must be over the day's cap, and with the
    # flagged add lifted the set changes and that move falls below the noise floor instead.
    monkeypatch.setattr(lf, "DEFAULTS", dict(lf.OFF))
    q = queued(client)
    first, second, third = q["entries"][:3]
    assert (first["queued"], second["queued"], third["reason"]) == (True, True, qa.OVER_CAP)
    r = strike(client, first["id"])
    assert r.status_code == 200
    struck = next(e for e in r.json()["entries"] if e["id"] == first["id"])
    assert struck["struck"] and struck["struck_by"] == "dashboard"
    assert strike(client, second["id"], bid_only=True).status_code == 200
    # A rebuild an hour later keeps both and queues the next move in the struck one's place,
    # with its own full hour.
    later = NOW + timedelta(hours=1)
    client.app.state.seasons.clock = lambda: later
    q = client.post("/autopilot/queue/build").json()
    by = {e["id"]: e for e in q["entries"]}
    assert by[first["id"]]["struck"] and by[second["id"]]["bid_struck"]
    assert by[third["id"]]["queued"] and by[third["id"]]["queued_at"] == later.isoformat()
    assert by[third["id"]]["executes_at"] == (later + timedelta(hours=1)).isoformat()
    # The cap is full again: the strike cannot be undone until another is struck.
    r = strike(client, first["id"], undo=True)
    assert r.status_code == 409 and "cap is full" in r.json()["detail"]
    assert strike(client, third["id"]).status_code == 200
    assert strike(client, first["id"], undo=True).status_code == 200
    # Nothing to strike in an entry not queued, nor in one unknown.
    out = next(e for e in q["entries"] if not e["queued"])
    assert strike(client, out["id"]).status_code == 409
    assert strike(client, "2026-10-21:100001:1:0").status_code == 404
    assert strike(client, "nonsense").status_code == 404


def test_the_due_entries_wait_for_the_window_and_the_mode(client):
    q = queued(client)
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    d = client.get(url).json()
    assert d["entries"] == [] and d["reason"] == "nothing due now"
    assert d["next"] == (NOW + timedelta(hours=1)).isoformat()
    assert (d["cap"], d["budget"]) == (2, 100.0) and d["adds_left"] == row_of(q)["adds_left"]
    on = [e for e in q["entries"] if e["queued"]]
    strike(client, on[1]["id"], bid_only=True)
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    d = client.get(url).json()
    assert [e["id"] for e in d["entries"]] == [e["id"] for e in on]
    assert [e["bid_placed"] for e in d["entries"]] == [on[0]["bid"]["amount"], 0]
    # The extension's input: my team, each entry's add page, the claims open and the day so far.
    assert d["team"] == 4
    assert [e["page"] for e in d["entries"]] == [
        f"/nba/{LEAGUE}/addplayer?apid={e['add']}" for e in on
    ]
    assert (d["pending"], d["done"]) == ([], 0)
    # Another day, STOP, an off league and the private league have none.
    assert client.get(url, params={"date": "2026-10-22"}).json()["entries"] == []
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    assert client.get(url).json()["reason"].startswith("STOP is on")
    stop.unlink()
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert client.get(url).json()["reason"] == qa.OFF
    assert client.get(f"/seasons/{PRIVATE}/autopilot/moves/due").json()["reason"] == qa.PRIVATE


def test_a_routine_streams_zero_bid_is_due_as_a_struck_bid_is(client):
    """#391: a $0 from :func:`bid_of` reaches the extension as a struck bid does, ``bid_placed``
    0, the one field the extension types into Yahoo's bid; striking it changes nothing."""
    q = queued(client)
    flagged, routine = [e for e in q["entries"] if e["queued"]]
    assert (routine["bid"]["amount"], routine["bid"]["reason"]) == (0, "$0: a routine stream")
    assert not routine["bid_struck"] and qa.effective_bid(routine) == 0
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    d = client.get(url).json()
    assert [(e["id"], e["bid_placed"]) for e in d["entries"]] == [
        (flagged["id"], 2),
        (routine["id"], 0),
    ]
    # The flagged claim's bid struck: the same $0 the routine stream carries unstruck.
    assert strike(client, flagged["id"], bid_only=True).status_code == 200
    d = client.get(url).json()
    assert [e["bid_placed"] for e in d["entries"]] == [0, 0]
    # Striking the routine stream's bid leaves its claim at $0.
    assert strike(client, routine["id"], bid_only=True).status_code == 200
    assert [e["bid_placed"] for e in client.get(url).json()["entries"]] == [0, 0]


def test_the_due_route_holds_a_later_step_and_the_pass_record_says_what_it_waits_for(client):
    # The day's solve logged a week plan for the queue: two of its steps, the second after the
    # first (#221 part 2).
    strategy_league(client)
    assert client.get(f"/seasons/{LEAGUE}/moves").status_code == 200
    path = client.data_dir / "leagues" / LEAGUE / "season" / "decisions" / "2026-10-21.json"
    [logged] = json.loads(path.read_text())
    three = next(s for s in logged["sets"] if s["key"] == "three")
    steps = [
        {
            **m,
            "from": "2026-10-21",
            "after": list(range(i)),
            "plan": {"id": f"{logged['id']}:week_plan", "day": "2026-10-21", "step": i + 1},
        }
        for i, m in enumerate(three["moves"][:2])
    ]
    logged["sets"].append({"key": "week_plan", "moves": steps, "held": []})
    path.write_text(json.dumps([logged]))
    q = client.post("/autopilot/queue/build").json()
    on = [e for e in q["entries"] if e["queued"]]
    assert [e["set"] for e in on] == ["week_plan", "week_plan"] and on[1]["after"] == [on[0]["id"]]
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    d = client.get(url).json()
    assert [e["id"] for e in d["entries"]] == [on[0]["id"]]
    [h] = d["held"]
    # Both steps are claims: the second clears later than its plan's day (#364).
    assert (h["id"], h["waits"]["text"], h["waits"]["add"], h["waits"]["slips"]) == (
        on[1]["id"],
        "waits for step 1 to land: placed after its 4 am run, it clears later than 2026-10-21",
        on[0]["add"],
        True,
    )
    # The Queue screen reads the same line on the entry.
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert (
        by[on[1]["id"]]["waits"]["text"]
        == "waits for step 1 to land: placed after its 4 am run, it clears later than 2026-10-21"
    )
    assert by[on[0]["id"]]["waits"] is None
    card = {e["id"]: e for e in client.get(f"/seasons/{LEAGUE}/autopilot/moves").json()["entries"]}
    assert card[on[1]["id"]]["waits"] == by[on[1]["id"]]["waits"]
    # The pass that leaves it held records it at its end.
    p = client.post(
        "/autopilot/passes", json={"kind": "moves", "trigger": "routine", "leagues": [LEAGUE]}
    )
    assert p.status_code == 200, p.text
    done = client.post(f"/autopilot/passes/{p.json()['id']}/done", json={"summary": "ok"}).json()
    assert done["held"] == {on[1]["id"]: {"add": on[1]["add"], **h["waits"]}}
    # Once the first step lands, the second is due.
    placed(client, on[0]["id"], "added")
    d = client.get(url).json()
    assert [e["id"] for e in d["entries"]] == [on[1]["id"]] and d["held"] == []


# --------------------------------------------------------------------------- a plan over two days
SECOND = date(2026, 10, 22)


def log_plan(client, logged, day: date, *steps, stamp="T19") -> None:
    """Append a moves solve to ``day``'s log that takes a week plan of ``steps`` (add, drop)."""
    folder = client.data_dir / "leagues" / LEAGUE / "season" / "decisions"
    path = folder / f"{day.isoformat()}.json"
    old = json.loads(path.read_text()) if path.exists() else []
    at = f"{day.isoformat()}{stamp}:00:00+00:00"
    plan = {"id": f"{day}{stamp}:week_plan", "day": day.isoformat(), "steps": len(steps)}
    moves = [
        {
            "add": add,
            "drop": drop,
            "from": day.isoformat(),
            "gain": {"week": 0.4, "three": -0.1},
            "score": 0.367,
            "after": list(range(i)),
            "plan": {**plan, "step": i + 1},
        }
        for i, (add, drop) in enumerate(steps)
    ]
    entry = {
        **logged,
        "id": f"{day}{stamp}",
        "at": at,
        "sets": [*logged["sets"], {"key": "week_plan", "moves": moves, "held": []}],
    }
    path.write_text(json.dumps([*old, entry]))


def by_add(q) -> dict:
    return {e["add"]: e for e in q["entries"]}


@pytest.fixture
def two_steps(client):
    """Day one's plan: step 1 queued and placed, step 2 waiting for its day."""
    strategy_league(client)
    assert client.get(f"/seasons/{LEAGUE}/moves").status_code == 200
    logged, three = three_set(client)
    a, b = [m["add"] for m in three["moves"][:2]]
    guarded = season_queue.protected_of(client.app.state.seasons._built(LEAGUE, None).rule)
    v = client.get(f"/seasons/{LEAGUE}").json()
    x, y = [k for r in v["roster"] if (k := r["player"]["yahoo_id"]) not in guarded][:2]
    folder = client.data_dir / "leagues" / LEAGUE / "season" / "decisions"
    log_plan(client, logged, DAY, (a, x), (b, y))
    # Step 2 is dated later: the build shows it and queues nothing for it.
    path = folder / "2026-10-21.json"
    body = json.loads(path.read_text())
    body[-1]["sets"][-1]["moves"][1]["from"] = WEEK[1].isoformat()
    path.write_text(json.dumps(body))
    q = client.post("/autopilot/queue/build").json()
    first, second = by_add(q)[a], by_add(q)[b]
    assert (first["queued"], second["reason"]) == (True, qa.LATER_STEP)
    placed(client, first["id"], "claimed")
    spare = [
        x["player"]["yahoo_id"] for x in v["available"] if x["player"]["yahoo_id"] not in (a, b)
    ]
    return SimpleNamespace(a=a, x=x, b=b, y=y, first=first, logged=logged, spare=spare)


def test_the_digest_says_a_week_plan_leads_and_how_many_steps_are_queued(client, two_steps):
    q = client.get("/autopilot/queue").json()
    modes = {LEAGUE: {"mode": "dry_run"}}
    lines = ap.moves_digest_lines(client.data_dir, modes, q, NOW)
    assert f"- League {LEAGUE}: a week plan leads, 1 of 2 steps queued today" in lines


def on_day_two(client) -> None:
    client.app.state.seasons.clock = lambda: NOW + timedelta(days=1)


def test_day_two_finds_the_same_plan_and_takes_step_two_with_step_one_still_on_its_claim(
    client, two_steps
):
    t = two_steps
    on_day_two(client)
    log_plan(client, t.logged, SECOND, (t.a, t.x), (t.b, t.y))
    q = client.post("/autopilot/queue/build").json()
    one, two = by_add(q)[t.a], by_add(q)[t.b]
    assert (one["queued"], one["reason"]) == (False, qa.ALREADY_CLAIMED)
    assert (two["queued"], two["reason"], two["after"]) == (True, None, [])
    assert row_of(q)["pending"][0]["add"] == t.a
    client.app.state.seasons.clock = lambda: NOW + timedelta(days=1, hours=2)
    d = client.get(f"/seasons/{LEAGUE}/autopilot/moves/due").json()
    assert [e["add"] for e in d["entries"]] == [t.b] and d["held"] == []


def test_day_two_finds_another_plan_and_leaves_step_ones_drop_alone(client, two_steps):
    t = two_steps
    c, d = t.spare[:2]
    on_day_two(client)
    log_plan(client, t.logged, SECOND, (c, t.x), (d, t.y))
    q = client.post("/autopilot/queue/build").json()
    other, after = by_add(q)[c], by_add(q)[d]
    assert (other["queued"], other["reason"]) == (False, qa.DROP_CLAIMED)
    assert (after["queued"], after["reason"]) == (False, qa.EARLIER_HELD)
    # Yesterday's claim is still open, and nothing of today's plan runs.
    assert [c_["id"] for c_ in row_of(q)["pending"]] == [t.first["id"]]
    client.app.state.seasons.clock = lambda: NOW + timedelta(days=1, hours=2)
    assert client.get(f"/seasons/{LEAGUE}/autopilot/moves/due").json()["entries"] == []


@pytest.mark.parametrize("outcome", ["lost", "lapsed"])
def test_a_claim_lost_or_lapsed_frees_its_drop_again(client, two_steps, monkeypatch, outcome):
    t = two_steps
    c = t.spare[0]
    on_day_two(client)
    monkeypatch.setattr(
        season_queue, "resolutions", lambda season, entries, today: {t.first["id"]: outcome}
    )
    log_plan(client, t.logged, SECOND, (c, t.x))
    q = client.post("/autopilot/queue/build").json()
    assert by_add(q)[c]["queued"] and row_of(q)["pending"] == []


def test_a_rebuild_the_same_day_keeps_the_placed_step_and_leaves_its_drop_alone(client, two_steps):
    t = two_steps
    c = t.spare[0]
    log_plan(client, t.logged, DAY, (c, t.x), stamp="T20")
    q = client.post("/autopilot/queue/build").json()
    assert by_add(q)[t.a]["outcome"] == "claimed"
    assert (by_add(q)[c]["queued"], by_add(q)[c]["reason"]) == (False, qa.DROP_CLAIMED)
    assert t.b not in by_add(q)


def test_the_due_route_counts_the_days_executed_entries_and_their_adds(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    before = client.get(url).json()
    # A dry run's would-claim moves nothing: the entry is still due.
    body = pass_body([check(on[0])])
    assert client.post(f"/seasons/{LEAGUE}/autopilot/moves", json=body).status_code == 200
    assert client.get(url).json()["entries"] == before["entries"]
    # A live claim takes its place under the cap and its week's adds, and is open until resolved.
    placed(client, on[0]["id"], "claimed")
    d = client.get(url).json()
    assert [e["id"] for e in d["entries"]] == [e["id"] for e in on[1:]]
    assert d["done"] == 1 and [c["id"] for c in d["pending"]] == [on[0]["id"]]
    assert d["pending"][0]["add"] == on[0]["add"]
    clear = on[0]["from"]
    week = next(w for w in d["adds_left"] if w["start"] <= clear <= w["end"])
    was = next(w for w in before["adds_left"] if w["start"] == week["start"])
    assert was["adds"] is not None and week["adds"] == max(0, was["adds"] - 1)


def test_the_league_list_and_the_queue_show_one_count_of_the_adds_left(client):
    # #333: the summary counted the transactions page alone, the Queue the placed claims too.
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    service = client.app.state.seasons
    before = service.summary(LEAGUE)["funds"]
    assert before == row_of(q)["funds"]
    placed(client, on[0]["id"], "claimed")

    summary = service.summary(LEAGUE)
    row = row_of(client.get("/autopilot/queue").json())
    assert summary["funds"] == row["funds"] and summary["adds"] == row["funds"]["adds"]
    assert row["funds"]["adds"]["pending"] == 1
    assert row["funds"]["adds"]["left"] == before["adds"]["left"] - 1
    assert row["funds"]["bids"] == qa.effective_bid(on[0])
    assert row["funds"]["dollars"] == 100.0


def test_a_claim_the_transactions_settled_is_counted_once(client):
    q = queued(client)
    on = next(e for e in q["entries"] if e["queued"])
    placed(client, on["id"], "claimed")
    service = client.app.state.seasons
    season = service.season(LEAGUE)
    settled = season_queue.resolutions(season, [on], DAY)
    assert settled == {}
    won = transaction("add", on["add"], season.settings.my_team_id, "Oct 21, 4:15 am", group=99)
    won_season = SimpleNamespace(
        settings=season.settings,
        teams=season.teams,
        transactions=[won, *season.transactions],
        current=season.current,
        my_roster=season.my_roster,
        fetched=season.fetched,
    )
    out = service._funds(LEAGUE, won_season, DAY)
    assert out["adds"]["pending"] == 0 and out["bids"] == 0


def test_the_private_row_shows_its_adds_and_its_priority_read_at_request_time(client):
    strategy_league(client)
    season = client.app.state.seasons.season(PRIVATE)
    row = row_of(client.post("/autopilot/queue/build").json(), PRIVATE)
    assert row["status"] == season_queue.PRIVATE
    assert row["funds"] == season_queue.funds(season, [], DAY)


def test_an_unreadable_queue_leaves_the_summary_its_own_count(client):
    q = queued(client)
    assert q["entries"]
    (client.data_dir / "autopilot" / "queue" / "2026-10-21.json").write_text("{not json")
    out = client.app.state.seasons.summary(LEAGUE)
    assert out["funds"] is None and out["adds"]["limit"] is not None


def test_a_sunday_evening_build_queues_monday_claims_on_the_new_weeks_adds(client):
    # #209: Sunday, 9:30 pm Central, the week's last games begun. The solve answers, and the
    # build queues claims that clear Monday, each counted in the new week.
    sunday = datetime(2026, 10, 26, 2, 30, tzinfo=UTC)
    client.app.state.seasons.clock = lambda: sunday
    q = queued(client)
    assert q["date"] == "2026-10-25" and row_of(q)["status"] == "queued"
    on = [e for e in q["entries"] if e["queued"]]
    assert on and all(e["from"] >= "2026-10-26" for e in on)
    assert row_of(q)["adds_left"][0]["start"] == "2026-10-26"
    # Due after the full window, before the Eastern midnight; each placed claim takes a new
    # week's add.
    client.app.state.seasons.clock = lambda: sunday + timedelta(hours=1)
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    d = client.get(url).json()
    assert [e["id"] for e in d["entries"]] == [e["id"] for e in on]
    placed(client, on[0]["id"], "claimed", date(2026, 10, 25))
    after = client.get(url).json()
    new = next(w for w in after["adds_left"] if w["start"] == "2026-10-26")
    was = next(w for w in d["adds_left"] if w["start"] == "2026-10-26")
    assert new["adds"] == was["adds"] - 1


def placed(client, entry_id: str, outcome: str, day: date = DAY) -> None:
    """Set ``outcome`` on a day's queue entry as a live pass would (PR 3)."""

    def change(q):
        for e in q["entries"]:
            if e["id"] == entry_id:
                e["outcome"] = outcome
        return q

    season_queue.update(client.data_dir, day, change)


def pass_body(entries, **over) -> dict:
    body = {
        "day": "2026-10-21",
        "mode": "dry_run",
        "trigger": "routine",
        "outcome": "would_claim",
        "entries": entries,
        "extension": "0.7.0",
    }
    return {**body, **over}


def check(e: dict, **over) -> dict:
    out = {
        "id": e["id"],
        "add": e["add"],
        "drop": e["drop"],
        "bid": e["bid"]["amount"],
        "outcome": "would_claim",
        "page": f"/nba/{LEAGUE}/addplayer",
        "controls": {"form": "addplayer", "method": "post", "fields": ["date"]},
    }
    return {**out, **over}


def test_an_entrys_pass_carries_the_bid_its_landed_page_read_beside_the_queues():
    # #239: the landed page's bid (None: not read) and the bid the claim was placed for.
    landed = {"path": "/nba/1/2", "heading": None, "bid": 1, "bid_link": None}
    lines = [
        {
            "at": "t1",
            "trigger": "routine",
            "extension": "0.10.1",
            "entries": [
                {
                    "id": "a",
                    "outcome": "claimed",
                    "reason": None,
                    "bid": 3,
                    "controls": {"landed": landed},
                },
                {
                    "id": "b",
                    "outcome": "claimed",
                    "reason": None,
                    "bid": 2,
                    "controls": {"landed": {"path": "/nba/1/2", "heading": None, "bid": None}},
                },
                {"id": "c", "outcome": "would_claim", "reason": None, "bid": 4, "controls": {}},
            ],
        },
    ]
    got = ap.latest_passes(lines)
    assert [(got[k]["bid"], got[k]["bid_queued"]) for k in "abc"] == [(1, 3), (None, 2), (None, 4)]


def test_a_pass_is_logged_under_moves_and_sets_the_entries_outcomes(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    # The lineup's runs beside it in the same file stay as they are.
    ap.append_run(client.data_dir, LEAGUE, {"day": "2026-10-21", "mode": "dry_run"}, DAY)
    gone = check(on[1], outcome="gone", reason="another team has him")
    r = client.post(url, json=pass_body([check(on[0]), gone]))
    assert r.status_code == 200, r.text
    log = json.loads(
        (client.data_dir / "leagues" / LEAGUE / "autopilot" / "2026-10-21.json").read_text()
    )
    assert len(log["lineup"]) == 1 and [x["outcome"] for x in log["moves"][0]["entries"]] == [
        "would_claim",
        "gone",
    ]
    # A dry run moves no outcome on the queue: the late pass reads the same entries again.
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert [by[e["id"]]["outcome"] for e in on[:2]] == [None, None]
    view = client.get(url).json()
    assert view["last"]["outcome"] == "would_claim" and len(view["entries"]) == len(q["entries"])
    assert view["live"]["dry_run_days"] == 1 and view["live"]["checked_days"] == 1
    late = pass_body([check(on[0])], trigger="routine_late")
    assert client.post(url, json=late).status_code == 200
    # An entry a live pass executed is never executed again, a rebuild keeps it, and a strike
    # comes too late.
    placed(client, on[0]["id"], "claimed")
    r = client.post(url, json=pass_body([check(on[0])]))
    assert r.status_code == 409 and "executed already" in r.json()["detail"]
    again = {e["id"]: e for e in client.post("/autopilot/queue/build").json()["entries"]}
    assert again[on[0]["id"]]["outcome"] == "claimed"
    assert strike(client, on[0]["id"]).status_code == 409


def cantcut_controls(ids, at, drops=10) -> dict:
    """A pass row's controls with the add page's can't-cut ids and when the page was read."""
    return {"form": "addplayer", "fields": ["date"], "cantcut": ids, "drops": drops, "read_at": at}


def test_the_newest_cant_cut_read_is_kept_and_an_empty_one_replaces_it(tmp_path):
    """#220: the league's file keeps the newest row's ids; a row without the list, or from a page
    with no drop table (an open spot), leaves it alone."""
    assert season_cantcut.load(tmp_path, LEAGUE) == frozenset()
    rows = [
        {"controls": cantcut_controls([6512, 4612], "2026-10-21T14:00:00.000Z")},
        {"controls": cantcut_controls([4612, 6016], "2026-10-21T14:05:00.000Z")},
        {"controls": {"landed": {"path": "/nba"}}},
        {"controls": None},
    ]
    assert season_cantcut.record(tmp_path, LEAGUE, rows) == {
        "ids": [4612, 6016],
        "read_at": "2026-10-21T14:05:00.000Z",
    }
    assert season_cantcut.load(tmp_path, LEAGUE) == {4612, 6016}
    # An older read, a page with no drop table, a row without the list: nothing written.
    older = [{"controls": cantcut_controls([1], "2026-10-21T13:00:00.000Z")}]
    assert season_cantcut.record(tmp_path, LEAGUE, older) is None
    open_spot = [{"controls": cantcut_controls([], "2026-10-21T15:00:00.000Z", drops=0)}]
    assert season_cantcut.record(tmp_path, LEAGUE, open_spot) is None
    assert season_cantcut.record(tmp_path, LEAGUE, [{"controls": {"fields": []}}]) is None
    assert season_cantcut.load(tmp_path, LEAGUE) == {4612, 6016}
    # A newer page with its drop table and none of mine on the list: the list is empty now.
    empty = [{"controls": cantcut_controls([], "2026-10-21T16:00:00.000Z")}]
    assert season_cantcut.record(tmp_path, LEAGUE, empty)["ids"] == []
    assert season_cantcut.load(tmp_path, LEAGUE) == frozenset()
    # A file that does not read is none.
    season_cantcut.path_of(tmp_path, LEAGUE).write_text("{")
    assert season_cantcut.load(tmp_path, LEAGUE) == frozenset()


def test_a_logged_cant_cut_player_is_protected_at_the_next_solve_and_in_the_queue(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    drop = next(e["drop"] for e in on if e["drop"] is not None)
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    row = check(on[0], controls=cantcut_controls([drop], "2026-10-21T17:00:00.000Z"))
    assert client.post(url, json=pass_body([row])).status_code == 200
    path = client.data_dir / "leagues" / LEAGUE / "cantcut.json"
    assert json.loads(path.read_text()) == {"ids": [drop], "read_at": "2026-10-21T17:00:00.000Z"}
    # The next solve reads the file: the player is kept, the keep panel says why, and no set
    # drops him.
    moves = client.get(f"/seasons/{LEAGUE}/moves").json()
    kept = next(k for k in moves["keep_rule"]["players"] if k["player"] == drop)
    assert kept["protected"] and kept["cantcut"]
    assert all(m.get("drop") != drop for r in moves["recommended"].values() for m in r["moves"])
    # The rebuilt queue names him with his reason, and the due route carries it.
    q = client.post("/autopilot/queue/build").json()
    assert row_of(q)["protected"][str(drop)] == qa.CANTCUT_REASON
    assert all(e["drop"] != drop for e in q["entries"] if e["queued"])
    due = client.get(f"{url}/due").json()
    assert due["protected"][str(drop)] == qa.CANTCUT_REASON


def test_the_queue_reads_each_entrys_latest_pass_and_the_days_tally_from_the_logs(client):
    q = queued(client)
    assert q["passes"] is None and all(e["pass"] is None for e in q["entries"])
    on = [e for e in q["entries"] if e["queued"]]
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    cut = check(on[1], outcome="skipped", reason="the drop 9 cannot be picked (cantcut)")
    first = pass_body([check(on[0]), cut], outcome="skipped")
    assert client.post(url, json=first).status_code == 200
    # A pass that found nothing due names no entry and counts no page.
    assert client.post(url, json=pass_body([], outcome="nothing_due")).status_code == 200
    again = check(on[0], outcome="skipped", reason="page not read")
    late = pass_body([again], trigger="routine_late", outcome="skipped", extension="0.7.1")
    assert client.post(url, json=late).status_code == 200
    # Only the queue day's lines: a line of another day in the file names no entry's pass.
    out = next(e for e in q["entries"] if not e["queued"])
    other = {"at": NOW.isoformat(), "day": "2026-10-20", "trigger": "routine", "entries": []}
    other["entries"] = [{"id": out["id"], "outcome": "would_claim", "reason": None}]
    ap.append_run(client.data_dir, LEAGUE, other, DAY, ap.MOVES)
    log = ap.read_log(client.data_dir, LEAGUE, DAY)["moves"]
    got = client.get("/autopilot/queue").json()
    by = {e["id"]: e for e in got["entries"]}
    # Each entry its latest line: the entry's own outcome and reason, the pass's time and trigger.
    assert by[on[0]["id"]]["pass"] == {
        "at": log[2]["at"],
        "trigger": "routine_late",
        "outcome": "skipped",
        "reason": "page not read",
        "extension": "0.7.1",
        "bid": None,
        "bid_queued": on[0]["bid"]["amount"],
    }
    assert by[on[1]["id"]]["pass"]["reason"] == "the drop 9 cannot be picked (cantcut)"
    assert by[out["id"]]["pass"] is None
    # Each entry counted once by its latest line; every entry line a page; the last line's time.
    assert got["passes"] == {
        "last": log[2]["at"],
        "would_claim": 0,
        "claimed": 0,
        "skipped": 2,
        "gone": 0,
        "failed": 0,
        "pages": 3,
    }
    # A dry run still moves no outcome; the queue file keeps no pass.
    assert by[on[0]["id"]]["outcome"] is None
    assert all("pass" not in e for e in season_queue.read(client.data_dir, DAY)["entries"])
    # The Queue card's entries say the same, and so does the strike's answer.
    card = {e["id"]: e for e in client.get(url).json()["entries"]}
    assert card[on[0]["id"]]["pass"] == by[on[0]["id"]]["pass"]
    struck = strike(client, on[1]["id"]).json()
    assert struck["passes"] == got["passes"]
    assert {e["id"]: e["pass"] for e in struck["entries"]}[on[0]["id"]]["outcome"] == "skipped"


def open_spot(client, entry_id: str) -> None:
    """Make a day's queue entry an add with no drop, as the solve gives one with an open spot."""

    def change(q):
        for e in q["entries"]:
            if e["id"] == entry_id:
                e.update(drop=None, basis="open", held_move=None)
        return q

    season_queue.update(client.data_dir, DAY, change)


OPEN_SPOT_HELD = (
    "open spot, read only: an open-spot claim is not submitted until Yahoo's open-spot page has"
    " been seen"
)


def test_an_open_spot_claim_is_logged_with_no_drop_and_a_live_one_is_read_only(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    open_spot(client, on[0]["id"])
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    due_url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    entry = {**on[0], "drop": None}
    fill = {"apid": on[0]["add"], "dpid": None, "faab": on[0]["bid"]["amount"]}
    controls = {"form": "addplayer", "fields": ["apid", "faab"], "drops": 0, "would_fill": fill}
    # The page showed no drop section (#199): a dry run says it would claim into the open spot.
    claim = check(entry, reason="open spot", controls=controls)
    r = client.post(url, json=pass_body([claim], extension="0.8.1"))
    assert r.status_code == 200, r.text
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert by[on[0]["id"]]["drop"] is None and by[on[0]["id"]]["outcome"] is None
    assert by[on[0]["id"]]["pass"]["outcome"] == "would_claim"
    assert by[on[0]["id"]]["pass"]["reason"] == "open spot"
    # The entry is the queue's own: a pass naming a drop for it names another move.
    r = client.post(url, json=pass_body([check(entry, drop=on[1]["drop"])]))
    assert r.status_code == 409 and "another move" in r.json()["detail"]
    # Live, the open spot is read and never submitted: a skip, and it stays due for the late pass.
    live_league(client)
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    held = check(entry, outcome="skipped", reason=OPEN_SPOT_HELD, controls=controls)
    body = pass_body([held], mode="live", outcome="skipped", extension="0.8.1")
    assert client.post(url, json=body).status_code == 200
    d = client.get(due_url).json()
    assert on[0]["id"] in [e["id"] for e in d["entries"]]
    assert next(e for e in d["entries"] if e["id"] == on[0]["id"])["drop"] is None
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert by[on[0]["id"]]["outcome"] is None
    assert by[on[0]["id"]]["pass"]["reason"] == OPEN_SPOT_HELD


def test_the_log_refuses_a_crumb_a_dry_claim_a_struck_entry_and_another_move(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    out = next(e for e in q["entries"] if not e["queued"])
    url = f"/seasons/{LEAGUE}/autopilot/moves"

    def refused(body, code=409):
        r = client.post(url, json=body)
        assert r.status_code == code, r.text
        return r.json()["detail"]

    assert "crumb" in refused(pass_body([check(on[0], controls={"crumb": "x"})]), 422)
    assert "crumb" in refused(pass_body([check(on[0], controls={"crumb": "present"})]), 422)
    # The page's note that its anti-forgery field is there is a flag under another name.
    noted = pass_body([check(on[0], controls={"token": True})])
    assert client.post(url, json=noted).status_code == 200
    assert refused(pass_body([check(on[0], outcome="claimed")])) == "a dry run claims nothing"
    assert refused(pass_body([], mode="live", outcome="claimed")).startswith("a live pass")
    assert "never executed" in refused(pass_body([check(out)]))
    assert "another move" in refused(pass_body([check(on[0], add=1)]))
    assert "not in the day's queue" in refused(pass_body([check(on[0], id="2026-10-21:1:1:0")]))
    strike(client, on[1]["id"])
    assert "never executed" in refused(pass_body([check(on[1])]))
    # A struck entry may be reported skipped; nothing due is a pass too.
    skipped = check(on[1], outcome="skipped", reason="struck")
    assert client.post(url, json=pass_body([skipped], outcome="skipped")).status_code == 200
    assert client.post(url, json=pass_body([], outcome="nothing_due")).status_code == 200
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    assert refused(pass_body([check(on[0])])).startswith("STOP is on")
    assert client.post(url, json=pass_body([], outcome="stopped")).status_code == 200
    stop.unlink()
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert refused(pass_body([])) == qa.OFF
    r = client.post(f"/seasons/{PRIVATE}/autopilot/moves", json=pass_body([]))
    assert r.status_code == 409 and r.json()["detail"] == qa.PRIVATE


def test_live_waits_for_seven_dry_run_days_two_of_them_reading_the_add_page(client):
    def put(mode: str):
        return client.put(f"/leagues/{LEAGUE}/moves", json={"mode": mode})

    assert put("live").json()["detail"] == "a dry run on 7 days first: 0 so far"
    for n in range(7):
        day = date(2026, 10, 1) + timedelta(days=n)
        run = {"day": day.isoformat(), "mode": "dry_run", "outcome": "nothing_due", "entries": []}
        if n < 1:
            run["entries"] = [{"id": "x", "outcome": "would_claim", "controls": {"form": "x"}}]
        ap.append_run(client.data_dir, LEAGUE, run, day, ap.MOVES)
    # Seven days, but a pass that found nothing due is never a checked day.
    assert put("live").json()["detail"] == ("2 dry-run days that read the add page first: 1 so far")
    day = date(2026, 10, 2)
    run = {"day": day.isoformat(), "mode": "dry_run", "outcome": "skipped"}
    run["entries"] = [{"id": "y", "outcome": "skipped", "controls": {"form": "x"}}]
    ap.append_run(client.data_dir, LEAGUE, run, day, ap.MOVES)
    # The lineup executor's dry run does not count for the moves.
    assert (
        ap.live_check(client.data_dir, LEAGUE, leagues.lineup_mode(client.data_dir, LEAGUE))[
            "dry_run_days"
        ]
        == 0
    )
    r = put("live")
    assert r.status_code == 200 and r.json()["mode"]["mode"] == "live"


def settings_file(client, body) -> None:
    path = client.data_dir / "autopilot" / "executor.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body if isinstance(body, str) else json.dumps(body))


def test_the_live_guard_reads_its_counts_from_the_settings_file_at_request_time(client):
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    seven = {"dry_run_days": 7, "checked_days": 2}
    assert client.get(url).json()["live"] == {
        "ok": False,
        "reason": "a dry run on 7 days first: 0 so far",
        "dry_run_days": 0,
        "checked_days": 0,
        "needs": seven,
    }
    # Each count read on its own: one that is not a whole number of at least 0 keeps its default.
    settings_file(client, {"live_after": {"dry_run_days": 1, "checked_days": -1}})
    assert client.get(url).json()["live"]["needs"] == {"dry_run_days": 1, "checked_days": 2}
    for bad in ({"dry_run_days": True}, {"dry_run_days": "2"}, {"dry_run_days": 1.5}, [3, 1]):
        settings_file(client, {"live_after": bad})
        assert client.get(url).json()["live"]["needs"] == seven
    settings_file(client, "not json")
    assert client.get(url).json()["live"]["needs"] == seven
    # The reason names the counts in force; the lineup executor's guard keeps its own. Who set
    # the knob and when sit beside the counts.
    who = {"set_at": "2026-10-26T16:01:27+00:00", "by": "master on the user's word"}
    settings_file(client, {"live_after": {"dry_run_days": 1, "checked_days": 1, **who}})
    run = {"day": "2026-10-01", "mode": "dry_run", "outcome": "nothing_due", "entries": []}
    ap.append_run(client.data_dir, LEAGUE, run, date(2026, 10, 1), ap.MOVES)
    live = client.get(url).json()["live"]
    assert live["reason"] == "1 dry-run day that read the add page first: 0 so far"
    lineup = ap.live_check(client.data_dir, LEAGUE, leagues.lineup_mode(client.data_dir, LEAGUE))
    assert lineup["needs"] == seven
    # The dashboard's Set keeps the knob; the private league is never live.
    assert (
        client.put("/autopilot/queue/settings", json={"execute_time": "09:00"}).status_code == 200
    )
    assert client.get(url).json()["live"]["needs"] == {"dry_run_days": 1, "checked_days": 1}
    private = client.get(f"/seasons/{PRIVATE}/autopilot/moves/due").json()["live"]
    assert private["ok"] is False and private["reason"] == "the private league is never touched"


def live_league(client) -> None:
    """The fixture league switched live, its guard waived by the knob (the master's on the
    user's word)."""
    settings_file(client, {"live_after": {"dry_run_days": 0, "checked_days": 0}})
    r = client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "live"})
    assert r.status_code == 200, r.text


def test_a_live_pass_places_its_claims_and_a_skip_stays_due_for_the_late_pass(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    live_league(client)
    due_url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    # The execute time holds in live: nothing is due inside the window.
    d = client.get(due_url).json()
    assert d["mode"] == "live" and d["live"]["ok"] and d["entries"] == []
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    assert [e["id"] for e in client.get(due_url).json()["entries"]] == [e["id"] for e in on]

    def live(entries, **over):
        return pass_body(entries, mode="live", extension="0.8.0", **over)

    # A live pass places a claim or says why not, never that it would.
    r = client.post(url, json=live([check(on[0])]))
    assert r.status_code == 409 and "never says would" in r.json()["detail"]
    # The claim goes on its entry; the skip stays due, so the late pass reads its page again.
    claim = check(on[0], outcome="claimed", message="claim submitted")
    skip = check(on[1], outcome="skipped", reason="page not read")
    r = client.post(url, json=live([claim, skip], outcome="claimed"))
    assert r.status_code == 200, r.text
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert by[on[0]["id"]]["outcome"] == "claimed"
    assert by[on[0]["id"]]["bid_placed"] == on[0]["bid"]["amount"]
    assert by[on[1]["id"]]["outcome"] is None
    d = client.get(due_url).json()
    assert [e["id"] for e in d["entries"]] == [on[1]["id"]]
    assert d["done"] == 1 and [c["id"] for c in d["pending"]] == [on[0]["id"]]
    # A failure goes on its entry and is never retried that day.
    failed = check(on[1], outcome="failed", reason="Yahoo refused the claim", message="refused")
    late = live([failed], trigger="routine_late", outcome="failed")
    assert client.post(url, json=late).status_code == 200
    assert client.get(due_url).json()["entries"] == []
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert (by[on[1]["id"]]["outcome"], by[on[1]["id"]]["outcome_reason"]) == (
        "failed",
        "Yahoo refused the claim",
    )
    r = client.post(url, json=live([check(on[1], outcome="claimed")], outcome="claimed"))
    assert r.status_code == 409 and "never retried that day" in r.json()["detail"]
    # A guard that refuses now refuses the live pass too; so does STOP.
    settings_file(client, {"live_after": {"dry_run_days": 9}})
    r = client.post(url, json=live([], outcome="nothing_due"))
    assert r.status_code == 409
    assert r.json()["detail"] == "live refused: a dry run on 9 days first: 0 so far"
    assert client.get(due_url).json()["live"]["ok"] is False
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    assert client.get(due_url).json()["live"]["reason"] == "STOP is on (data/autopilot/STOP)"
    stop.unlink()


def test_a_claim_whose_answer_was_not_read_keeps_its_reason_on_the_screen_and_the_digest(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    live_league(client)
    strike(client, on[1]["id"])
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    # The strike holds in live: the struck entry is not due.
    due = client.get(f"/seasons/{LEAGUE}/autopilot/moves/due").json()
    assert [e["id"] for e in due["entries"]] == [on[0]["id"]]
    why = "submitted 10:00 AM CT; Yahoo's answer was not read: check the pending claims"
    body = pass_body(
        [check(on[0], outcome="claimed", reason=why)],
        mode="live",
        outcome="claimed",
        extension="0.8.0",
    )
    assert client.post(f"/seasons/{LEAGUE}/autopilot/moves", json=body).status_code == 200
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert (by[on[0]["id"]]["outcome"], by[on[0]["id"]]["outcome_reason"]) == ("claimed", why)
    assert client.get("/flags/digest").json()["moves_executor"] == [
        "- Moves executor (live in 1): Wed's queue 1 queued, 1 struck; 1 claimed, 0 skipped, 0 failed.",
        f"- League {LEAGUE}: moves Wed claimed ({why})",
    ]


def test_a_claim_refused_for_a_blocked_roster_waits_due_and_the_digest_names_it(client):
    """#533: Yahoo's Error 845 refused the claim (Keegan Murray flipped O to Q after the fresh
    read); the extension logs it skipped, so the entry stays due for the late pass's comeback."""
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    live_league(client)
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    due_url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    assert on[0]["id"] in [e["id"] for e in client.get(due_url).json()["entries"]]
    why = (
        "blocked roster: Keegan Murray sits on IL and no longer qualifies for it (Error 845); "
        "Yahoo answered the drop's tick: \"Player Keegan Murray is in a IL position on your "
        'roster, but no longer qualifies for that position."; waits for the comeback'
    )
    assert why.endswith(ap.BLOCKED_WAITS)
    body = pass_body(
        [check(on[0], outcome="skipped", reason=why)],
        mode="live",
        outcome="skipped",
        extension="0.11.19",
    )
    assert client.post(f"/seasons/{LEAGUE}/autopilot/moves", json=body).status_code == 200
    # A live skip never sticks: the entry is still due, so the late pass retries it.
    assert on[0]["id"] in [e["id"] for e in client.get(due_url).json()["entries"]]
    by = {e["id"]: e for e in client.get("/autopilot/queue").json()["entries"]}
    assert by[on[0]["id"]]["outcome"] is None
    lines = client.get("/flags/digest").json()["moves_executor"]
    assert lines[0].endswith("0 claimed, 1 skipped (1 waits on a blocked roster), 0 failed.")
    assert lines[1] == f"- League {LEAGUE}: moves Wed skipped ({why})"


def armed_of(client, league: str) -> dict:
    return json.loads((client.data_dir / "leagues" / league / "armed.json").read_text())


def test_one_switch_sets_every_public_league_the_points_ones_too_and_never_the_private_one(client):
    write_folder(client.data_dir, POINTS, scoring="points", points={"pts": 1.0})
    url = "/autopilot/moves/mode"
    # The private league's file and the lineup executor's keys are never written; the user's
    # own cap stays.
    private = client.data_dir / "leagues" / PRIVATE / "armed.json"
    private.write_text(json.dumps({"lineups": "off", "moves": "off"}) + "\n")
    held = private.read_bytes()
    assert client.put(f"/leagues/{LEAGUE}/lineups", json={"mode": "off"}).status_code == 200
    r = client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "dry_run", "cap": 2})
    assert r.status_code == 200, r.text
    lineups = {k: v for k, v in armed_of(client, LEAGUE).items() if k.startswith("lineups")}
    assert lineups["lineups"] == "off"
    r = client.put(url, json={"mode": "off"})
    assert r.status_code == 200, r.text
    assert r.json() == {
        "mode": "off",
        "leagues": [
            {"league": LEAGUE, "mode": "off", "ok": True, "reason": None},
            {"league": POINTS, "mode": "off", "ok": True, "reason": None},
        ],
    }
    mine = armed_of(client, LEAGUE)
    assert (mine["moves"], mine["moves_cap"], mine["moves_by"]) == (
        "off",
        2,
        "dashboard: every league",
    )
    assert datetime.fromisoformat(mine["moves_at"]).tzinfo is not None
    assert {k: v for k, v in mine.items() if k.startswith("lineups")} == lineups
    points = armed_of(client, POINTS)
    assert points["moves"] == "off" and not any(k.startswith("lineups") for k in points)
    # A league already in the mode is left as it is: its file is not written again.
    files = {lg: armed_of(client, lg) for lg in (LEAGUE, POINTS)}
    assert all(x["ok"] for x in client.put(url, json={"mode": "off"}).json()["leagues"])
    assert {lg: armed_of(client, lg) for lg in (LEAGUE, POINTS)} == files
    # The queue's rows are read with the modes now: a row the build left off says it was
    # switched on since, with the user's own cap and the live guard now.
    r = client.post("/autopilot/queue/build")
    assert r.status_code == 200, r.text
    assert {x["league"]: x["status"] for x in r.json()["leagues"]} == {
        LEAGUE: "off",
        PRIVATE: "private",
        POINTS: "off",
    }
    assert client.put(url, json={"mode": "dry_run"}).status_code == 200
    rows = {x["league"]: x for x in client.get("/autopilot/queue").json()["leagues"]}
    assert (rows[LEAGUE]["mode"], rows[LEAGUE]["user_cap"], rows[POINTS]["user_cap"]) == (
        "dry_run",
        2,
        None,
    )
    assert rows[LEAGUE]["status"] == "off" and rows[LEAGUE]["reason"] == qa.SWITCHED_ON
    assert rows[POINTS]["live"]["reason"] == "a dry run on 7 days first: 0 so far"
    assert "live" not in rows[PRIVATE] and rows[PRIVATE]["mode"] == "off"
    card = client.get(f"/seasons/{LEAGUE}/autopilot/moves").json()["row"]
    assert (card["mode"], card["reason"]) == ("dry_run", qa.SWITCHED_ON)
    # The stored queue keeps the build's rows.
    stored = {x["league"]: x for x in season_queue.read(client.data_dir, DAY)["leagues"]}
    assert stored[LEAGUE]["mode"] == "off" and "live" not in stored[LEAGUE]
    # Live is checked per league: STOP refuses it everywhere and every league keeps its mode.
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    out = client.put(url, json={"mode": "live"}).json()["leagues"]
    assert {(x["mode"], x["ok"], x["reason"]) for x in out} == {
        ("dry_run", False, "STOP is on (data/autopilot/STOP)")
    }
    stop.unlink()
    # A league whose guard holds goes live; one it refuses keeps its mode, with the reason.
    settings_file(client, {"live_after": {"dry_run_days": 1, "checked_days": 0}})
    run = {"day": "2026-10-20", "mode": "dry_run", "outcome": "nothing_due", "entries": []}
    ap.append_run(client.data_dir, LEAGUE, run, date(2026, 10, 20), ap.MOVES)
    out = {x["league"]: x for x in client.put(url, json={"mode": "live"}).json()["leagues"]}
    assert out[LEAGUE] == {"league": LEAGUE, "mode": "live", "ok": True, "reason": None}
    assert out[POINTS] == {
        "league": POINTS,
        "mode": "dry_run",
        "ok": False,
        "reason": "a dry run on 1 day first: 0 so far",
    }
    assert (armed_of(client, LEAGUE)["moves"], armed_of(client, POINTS)["moves"]) == (
        "live",
        "dry_run",
    )
    assert armed_of(client, LEAGUE)["moves_cap"] == 2
    rows = {x["league"]: x for x in client.get("/autopilot/queue").json()["leagues"]}
    assert (rows[LEAGUE]["mode"], rows[POINTS]["mode"]) == ("live", "dry_run")
    # Nothing here wrote the private league's file.
    assert private.read_bytes() == held
    assert PRIVATE not in {
        x["league"] for x in client.put(url, json={"mode": "off"}).json()["leagues"]
    }
    assert private.read_bytes() == held
    assert client.put(url, json={"mode": "on"}).status_code == 422


def test_the_execute_time_is_the_users_and_times_the_days_entries_again(client):
    q = queued(client)
    r = client.put("/autopilot/queue/settings", json={"execute_time": "15:30"})
    assert r.status_code == 200
    assert r.json()["settings"]["execute_time"] == "15:30" and r.json()["execute_time"] == "15:30"
    on = [e for e in r.json()["entries"] if e["queued"]]
    assert {e["executes_at"] for e in on} == {"2026-10-21T20:30:00+00:00"}  # 15:30 Central
    assert len(r.json()["entries"]) == len(q["entries"])
    assert client.put("/autopilot/queue/settings", json={"execute_time": "9am"}).status_code == 422
    # Earlier than the hour after queueing: the hour holds.
    r = client.put("/autopilot/queue/settings", json={"execute_time": "06:00"})
    assert {e["executes_at"] for e in r.json()["entries"] if e["queued"]} == {
        (NOW + timedelta(hours=1)).isoformat()
    }


def test_sundays_execute_time_is_set_alone_holds_on_sunday_and_clears(client):
    # #209: a weekday keeps the day's time; Sunday's entries wait for Sunday's.
    queued(client)
    url = "/autopilot/queue/settings"
    r = client.put(url, json={"sunday_execute_time": "22:30"})
    assert r.status_code == 200, r.text
    s = r.json()["settings"]
    assert (s["execute_time"], s["set"], s["sunday_execute_time"], s["sunday_by"]) == (
        "07:00",
        False,
        "22:30",
        "dashboard",
    )
    # Wednesday's entries are not timed again by it.
    assert s["in_force"] == "07:00"
    assert {e["executes_at"] for e in r.json()["entries"] if e["queued"]} == {
        (NOW + timedelta(hours=1)).isoformat()
    }
    # On a Sunday the build times every entry by it; the morning's pass finds none due.
    sunday = datetime(2026, 10, 25, 14, 0, tzinfo=UTC)  # 09:00 Central
    client.app.state.seasons.clock = lambda: sunday
    q = queued(client)
    assert q["date"] == "2026-10-25" and q["settings"]["in_force"] == "22:30"
    on = [e for e in q["entries"] if e["queued"]]
    assert on and {e["executes_at"] for e in on} == {"2026-10-26T03:30:00+00:00"}
    due = f"/seasons/{LEAGUE}/autopilot/moves/due"
    assert client.get(due).json()["entries"] == []
    client.app.state.seasons.clock = lambda: datetime(2026, 10, 26, 3, 31, tzinfo=UTC)
    assert [e["id"] for e in client.get(due).json()["entries"]] == [e["id"] for e in on]
    # Cleared, Sunday keeps the day's time and today's entries are timed by it again.
    client.app.state.seasons.clock = lambda: sunday
    r = client.put(url, json={"sunday_execute_time": None})
    assert r.json()["settings"]["sunday_execute_time"] is None
    assert r.json()["settings"]["in_force"] == "07:00"
    assert {e["executes_at"] for e in r.json()["entries"] if e["queued"]} == {
        (sunday + timedelta(hours=1)).isoformat()
    }
    # Both at once; neither is refused; a bad time is.
    r = client.put(url, json={"execute_time": "09:00", "sunday_execute_time": "21:45"})
    assert (r.json()["settings"]["execute_time"], r.json()["settings"]["in_force"]) == (
        "09:00",
        "21:45",
    )
    assert client.put(url, json={}).status_code == 422
    assert client.put(url, json={"sunday_execute_time": "10pm"}).status_code == 422
    # The Queue card says the same.
    assert client.get(f"/seasons/{LEAGUE}/autopilot/moves").json()["settings"]["in_force"] == (
        "21:45"
    )


def test_an_evening_rebuild_keeps_what_its_solve_dropped_as_superseded(client):
    # #209: the evening's solve no longer recommends a queued move; it stays, not queued.
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    assert len(on) >= 2
    path = client.data_dir / "leagues" / LEAGUE / "season" / "decisions" / "2026-10-21.json"
    logged = json.loads(path.read_text())
    three = next(s for s in logged[-1]["sets"] if s["key"] == "three")
    three["moves"] = [m for m in three["moves"] if m["add"] != on[0]["add"]]
    path.write_text(json.dumps(logged))
    client.app.state.seasons.clock = lambda: NOW + timedelta(minutes=30)
    r = client.post("/autopilot/queue/build")
    assert r.status_code == 200, r.text
    by = {e["id"]: e for e in r.json()["entries"]}
    gone = by[on[0]["id"]]
    assert (gone["queued"], gone["reason"], gone["executes_at"]) == (False, qa.SUPERSEDED, None)
    # It is struck by nobody, never due, and holds no place: the rest are due as they were.
    assert gone["struck"] is False
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=2)
    due = client.get(f"/seasons/{LEAGUE}/autopilot/moves/due").json()
    assert on[0]["id"] not in {e["id"] for e in due["entries"]}
    assert on[1]["id"] in {e["id"] for e in due["entries"]}
    # Nothing to strike in it.
    assert strike(client, on[0]["id"]).status_code == 409


def test_a_queue_file_that_does_not_read_is_refused_never_overwritten(client):
    folder = client.data_dir / "autopilot" / "queue"
    folder.mkdir(parents=True)
    (folder / "2026-10-21.json").write_text("not json")
    r = client.post("/autopilot/queue/build")
    assert r.status_code == 409 and "does not read" in r.json()["detail"]
    assert client.get("/autopilot/queue").status_code == 409
    assert strike(client, "2026-10-21:100001:1:0").status_code == 409
    assert (folder / "2026-10-21.json").read_text() == "not json"


def test_the_digest_counts_the_queue_and_the_passes_in_one_line(client):
    q = queued(client)
    on = [e for e in q["entries"] if e["queued"]]
    strike(client, on[1]["id"])
    url = f"/seasons/{LEAGUE}/autopilot/moves"
    client.post(url, json=pass_body([check(on[0])]))
    skipped = check(on[1], outcome="skipped", reason="the drop is protected")
    client.post(url, json=pass_body([skipped], outcome="skipped"))
    d = client.get("/flags/digest").json()
    assert d["moves_executor"] == [
        (
            "- Moves executor (dry run in 1): Wed's queue 1 queued, 1 struck; 1 would be claimed,"
            " 1 skipped, 0 failed."
        ),
        f"- League {LEAGUE}: moves Wed skipped (the drop is protected)",
    ]
    section = d["markdown"][d["markdown"].index("### Moves") :]
    assert all(line in section for line in d["moves_executor"])
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    assert client.get("/flags/digest").json()["moves_executor"] == [
        "- Moves executor: STOP is on (data/autopilot/STOP); nothing runs."
    ]


def test_the_digest_says_when_there_is_no_queue_and_nothing_when_nothing_is_armed(client):
    modes = {LEAGUE: leagues.executor_mode(client.data_dir, LEAGUE, leagues.MOVES)}
    assert ap.moves_digest_lines(client.data_dir, modes, None, NOW) == [
        "- Moves executor (dry run in 1): no queue; 0 would be claimed, 0 skipped, 0 failed."
    ]
    private = {PRIVATE: leagues.executor_mode(client.data_dir, PRIVATE, leagues.MOVES)}
    assert ap.moves_digest_lines(client.data_dir, private, None, NOW) == []


def test_a_build_resolves_the_earlier_days_placed_claims_and_counts_the_open_ones(
    client, monkeypatch
):
    folder = client.data_dir / "autopilot" / "queue"
    folder.mkdir(parents=True)
    claim = {"league": LEAGUE, "outcome": "claimed", "resolved": None, "from": "2026-10-22"}
    won = {**claim, "id": f"2026-10-20:{LEAGUE}:9001:0", "add": 9001}
    open_ = {**claim, "id": f"2026-10-20:{LEAGUE}:9002:0", "add": 9002}
    (folder / "2026-10-20.json").write_text(json.dumps({"entries": [won, open_]}))
    monkeypatch.setattr(season_queue, "resolutions", lambda s, e, d: {won["id"]: "won"})
    q = queued(client)
    earlier = json.loads((folder / "2026-10-20.json").read_text())["entries"]
    assert [(e["id"], e["resolved"]) for e in earlier] == [(won["id"], "won"), (open_["id"], None)]
    # The claim still open counts against its week.
    row = row_of(q)
    assert [c["id"] for c in row["pending"]] == [open_["id"]]
    assert row["pending"][0]["add"] == 9002 and row["pending"][0]["from"] == "2026-10-22"
    week = next(w for w in row["adds_left"] if w["start"] <= "2026-10-22" <= w["end"])
    solved = next(w for w in row["adds"]["weeks"] if w["start"] == week["start"])
    assert week["adds"] == solved["adds"] - 1


def test_a_build_lapses_a_dead_claim_frees_its_add_and_lets_its_player_go(client):
    folder = client.data_dir / "autopilot" / "queue"
    folder.mkdir(parents=True)
    dead = {
        "id": f"2026-10-18:{LEAGUE}:9001:0",
        "league": LEAGUE,
        "add": 9001,
        "from": "2026-10-20",
        "outcome": "claimed",
        "resolved": None,
    }
    (folder / "2026-10-18.json").write_text(json.dumps({"entries": [dead]}))
    row = row_of(queued(client))
    written = json.loads((folder / "2026-10-18.json").read_text())["entries"][0]
    assert written["resolved"] == "lapsed" and written["resolved_at"] == NOW.isoformat()
    assert row["pending"] == []
    week = next(w for w in row["adds_left"] if w["start"] <= "2026-10-20" <= w["end"])
    assert week["adds"] == next(
        w["adds"] for w in row["adds"]["weeks"] if w["start"] == week["start"]
    )
    # A lapse stands: a later build reads it as settled, and leaves it alone.
    (folder / "2026-10-18.json").write_text(json.dumps({"entries": [written]}))
    assert client.post("/autopilot/queue/build").status_code == 200
    assert json.loads((folder / "2026-10-18.json").read_text())["entries"][0] == written
