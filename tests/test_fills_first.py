"""Fills first (#515) and the two-week matchup's pace (#516), the user's rulings of 2026-12-07.

A fill (a move with no drop) skips the plan floor and the day's cap and needs only a gain above
zero; a swap may not take the week's last two adds before the release and bids $0 unless its add
carries a breakout flag; one knob, on by the knob-file read and off in a problem built without it
(the season simulator's) and in the private league. A matchup longer than seven days releases its
reserve on its last Friday, and under the knob a swap takes at most half its adds in its first
week. Every league here is made up (``test_moves``'s, ``test_moves_queue``'s and
``test_season``'s fixtures)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from types import SimpleNamespace

import pytest

from pickandroll.api import season_queue
from pickandroll.season import autopilot as qa
from pickandroll.season import fills
from pickandroll.season import hillclimb as hc
from pickandroll.season import moves as mv
from pickandroll.season import picks as pk
from pickandroll.season import plans as pl
from pickandroll.season import progress as pg
from pickandroll.season import reserve as rs
from pickandroll.season import stream as st

from .test_lift import bump
from .test_moves import WEEKS, build, player, rates, schedule
from .test_moves_queue import DAY, PLAN, TYPICAL, WEEK, entry, league_day, move, placed, queued
from .test_moves_queue import reasons as why
from .test_private_checks import private
from .test_recent_blend import knob_file
from .test_reserve import OBJECTIVE
from .test_season import LEAGUE, NOW, client, strategy_league  # noqa: F401

#: Every test here runs with the ruled default (``conftest``: the tests before #515 run with it off).
pytestmark = pytest.mark.fills_first

MON, FRI = WEEKS[0][0], WEEKS[0][4]
FORTNIGHT = mv.AddLimit(WEEKS[0][0], WEEKS[1][6], 4)


def roomy(limit: int | None = 3, spots: int = 5, limits=None) -> mv.MoveProblem:
    """Three of mine and room for two more: swaps 10 for 3 and 11 for 2, fills of 12 and 13."""
    sched = schedule({"MIN": list(range(28))})
    roster = [player(1, "MIN"), player(2, "MIN"), player(3, "MIN")]
    cands = [player(10, "MIN"), player(11, "MIN"), player(12, "MIN"), player(13, "MIN")]
    rate = {1: rates(1.0), 2: rates(0.5), 3: rates(0.4), 10: rates(1.5), 11: rates(0.62)}
    rate |= {12: rates(0.8), 13: rates(0.7)}
    opp = [player(20, "MIN"), player(21, "MIN"), player(22, "MIN")]
    rate |= {20: rates(1.0), 21: rates(0.9), 22: rates(0.7)}
    if limits is None:
        limits = [] if limit is None else [mv.AddLimit(WEEKS[0][0], WEEKS[0][6], limit)]
    return build(roster, cands, rate, sched, opp, [opp], spots=spots, limits=limits)


BIG, SMALL = mv.Move(10, 3), mv.Move(11, 2)
FILL, FILL2 = mv.Move(12, None), mv.Move(13, None)


def first(p: mv.MoveProblem) -> mv.MoveProblem:
    return replace(p, fills_first=True)


def rule(p, today=MON, knobs=None, price=1.0, flags=None, most=None):
    return rs.rule_of(p, today, knobs, price, flags or {}, {}, most)


# --------------------------------------------------------------------------- the knob
def test_the_knob_is_on_from_the_knob_file_off_in_a_problem_built_without_it_and_never_stepped():
    assert fills.RULED is True and fills.DEFAULTS[fills.FILLS_FIRST] is True
    assert fills.on(None) and fills.on({}) and fills.on({"fills_first": None})
    assert not fills.on({"fills_first": False})
    # The simulator builds its own problem: the field's default is off.
    assert roomy().fills_first is False
    assert fills.FILLS_FIRST in pg.FILE_KNOBS and fills.FILLS_FIRST in pg.READ_UNSTEPPED
    assert fills.FILLS_FIRST not in pg.LIVE_KNOBS and fills.FILLS_FIRST not in pg.HOOKED
    assert fills.FILLS_FIRST not in pg.DEFAULTS
    assert pg.refused("fills_first", True) is None and pg.refused("fills_first", None) is None
    assert pg.refused("fills_first", 1) == "fills_first 1 is not true or false"
    _, problems = pg.knob_file({"leagues": {"900001": {"fills_first": "yes"}}})
    assert problems == ["league 900001: fills_first 'yes' is not true or false"]
    assert hc.refused_change({}, "fills_first", False, "2026-12-14", ["900001"]) == (
        "fills_first is read but never stepped, so the step never changes it"
    )


def test_a_fill_is_a_move_with_no_drop_and_a_churn_is_a_swap():
    assert fills.is_fill(None) and not fills.is_fill(0) and not fills.is_fill(7001)


# --------------------------------------------------------------------------- the solve's cap and trim
def test_a_plans_fills_take_no_place_under_the_days_cap_only_under_the_knob():
    p = replace(roomy(None), daily_cap=1)
    two_fills = [mv.Move(12, None, MON), mv.Move(13, None, MON)]
    assert not pl.valid(p, two_fills) and pl.valid(first(p), two_fills)
    # Swaps still count: two on one day pass a cap of one under neither.
    two_swaps = [mv.Move(10, 3, MON), mv.Move(11, 2, MON)]
    assert not pl.valid(p, two_swaps) and not pl.valid(first(p), two_swaps)
    mixed = [mv.Move(12, None, MON), mv.Move(10, 3, MON)]
    assert not pl.valid(p, mixed) and pl.valid(first(p), mixed)
    # The streaming plan's room a day.
    assert st._room(p, [mv.Move(12, None, MON)], [MON]) == {MON: 0}
    assert st._room(first(p), [mv.Move(12, None, MON)], [MON]) == {MON: 1}
    assert st._room(first(p), [mv.Move(10, 3, MON)], [MON]) == {MON: 0}


def test_the_trim_never_takes_a_fill_out_under_the_knob(monkeypatch):
    # Every step costs nothing on the gate, so the trim takes out all it may, the first first.
    monkeypatch.setattr(pl, "gate", lambda ev, moves, weight, playoff: 1.0)
    monkeypatch.setattr(pl, "valued", lambda ev, moves, source, out=None: tuple(moves))
    fill, swap = mv.Move(12, None, MON), mv.Move(10, 3, MON)
    plan = SimpleNamespace(moves=(fill, swap), source="search")
    p = roomy(None)
    assert pl.trimmed(mv.Evaluator(p), plan) == (swap,)
    assert pl.trimmed(mv.Evaluator(first(p)), plan) == (fill,)


# --------------------------------------------------------------------------- the reserve
def test_under_the_knob_a_swap_leaves_the_last_two_adds_whatever_it_adds_and_a_fill_takes_them():
    p = first(roomy(3))
    r = rule(p, price=0.0)
    assert r is not None and (r.reserved, r.fills_first) == (2, True)
    ev = mv.Evaluator(p)
    # Three adds: a fill and a swap leave one, so the swap took a held add, at any price.
    why_ = rs.refusal(ev, r, OBJECTIVE, [FILL, BIG])
    assert why_ is not None and (why_.rule, why_.move) == (rs.RESERVE, BIG)
    assert rs.refusal(ev, r, OBJECTIVE, [BIG]) is None
    assert rs.refusal(ev, r, OBJECTIVE, [FILL, FILL2]) is None
    # Four adds: two swaps leave two; a fill past them refuses the lower-scoring swap.
    p4 = first(roomy(4))
    r4 = rule(p4, price=0.0)
    ev4 = mv.Evaluator(p4)
    assert rs.refusal(ev4, r4, OBJECTIVE, [BIG, SMALL]) is None
    got = rs.refusal(ev4, r4, OBJECTIVE, [BIG, SMALL, FILL])
    assert got is not None and got.move == SMALL
    # A swap whose add carries an add or must-add flag may use them.
    assert rs.refusal(ev, rule(p, price=0.0, flags={10: "add"}), OBJECTIVE, [FILL, BIG]) is None
    # From the release day on, nothing is held.
    assert rule(p, today=FRI).week is None
    # Off: the price opens the held add as before, and one add is held.
    off = rule(roomy(3), price=0.0)
    assert (off.reserved, off.fills_first) == (1, False)
    assert rs.refusal(mv.Evaluator(roomy(3)), off, OBJECTIVE, [FILL, BIG]) is None


def test_a_two_week_matchup_releases_its_reserve_on_its_last_friday():
    week = mv.AddLimit(WEEKS[0][0], WEEKS[0][6], 4)
    assert rs.release_day(week, "friday") == FRI
    assert rs.release_day(FORTNIGHT, "friday") == WEEKS[1][4]
    assert rs.release_day(FORTNIGHT, "monday") == WEEKS[1][0]
    # A short week keeps its start's offset, as before.
    short = mv.AddLimit(WEEKS[0][2], WEEKS[0][6], 4)
    assert rs.release_day(short, "friday") == WEEKS[0][2] + timedelta(days=4)
    # The first Friday of the fortnight still holds; the second releases. Knob on or off.
    for p in (roomy(limits=[FORTNIGHT]), first(roomy(limits=[FORTNIGHT]))):
        assert rule(p, today=FRI).week == FORTNIGHT
        assert rule(p, today=WEEKS[1][3]).week == FORTNIGHT
        assert rule(p, today=WEEKS[1][4]).week is None


def test_a_swap_takes_at_most_half_a_long_matchups_adds_in_its_first_week():
    assert rs.first_week_held(FORTNIGHT, MON, 4) == 2
    assert rs.first_week_held(replace(FORTNIGHT, adds=3), MON, 4) == 2
    assert rs.first_week_held(replace(FORTNIGHT, adds=1), MON, 4) == 1
    six = mv.AddLimit(FORTNIGHT.start, FORTNIGHT.end, 6)
    assert rs.first_week_held(six, WEEKS[0][6], 6) == 3
    # The second week, a one-week matchup, or no count: nothing beyond the reserve.
    assert rs.first_week_held(six, WEEKS[1][0], 6) == 0
    assert rs.first_week_held(mv.AddLimit(MON, WEEKS[0][6], 6), MON, 6) == 0
    assert rs.first_week_held(six, MON, None) == 0
    # Under the knob the rule holds the larger.
    p = first(roomy(limits=[six]))
    assert rule(p, most=6).reserved == 3
    assert rule(p, today=WEEKS[1][0], most=6).reserved == 2
    assert rule(roomy(limits=[six]), most=6).reserved == 1


# --------------------------------------------------------------------------- the queue
def ff(*moves, **over):
    return {**entry(*moves), "fills_first": True, **over}


def test_the_queue_puts_fills_first_and_counts_only_swaps_toward_the_cap():
    moves = (move(101, 201, 0.9), move(102, 202, 0.8), move(103, None, 0.3), move(104, None, 0.2))
    out = qa.queue_of(league_day(ff(*moves), cap=1), DAY, PLAN, TYPICAL, None)
    assert why(out) == [(103, None, 1), (104, None, 2), (101, None, 3), (102, qa.OVER_CAP, None)]
    assert [(e["fills_first"], e["capped"]) for e in out] == [
        (True, False),
        (True, False),
        (True, True),
        (True, True),
    ]
    # An entry logged before the knob: the order and the cap as before.
    out = qa.queue_of(league_day(entry(*moves), cap=1), DAY, PLAN, TYPICAL, None)
    assert [r for _, r, _ in why(out)] == [None, qa.OVER_CAP, qa.OVER_CAP, qa.OVER_CAP]
    assert {(e["fills_first"], e["capped"]) for e in out} == {(False, True)}
    # The private league never takes it, whatever its entry says.
    out = qa.queue_of(league_day(ff(*moves), private=True), DAY, PLAN, TYPICAL, None)
    assert {(e["reason"], e["capped"]) for e in out} == {(qa.PRIVATE, True)}
    # The day's kept places count only the swaps (``takes_cap``).
    assert (
        qa.takes_cap({}) and qa.takes_cap({"capped": True}) and not qa.takes_cap({"capped": False})
    )


def test_a_fill_skips_the_floor_but_needs_a_gain_above_zero():
    scored = qa.noise_floor([2.0, -2.0] * 10, 0.1)
    moves = (
        move(101, None, 0.05),  # under the plan floor
        move(102, None, 0.3, value=1.0),  # under the scored floor
        move(103, None, 0.0),  # nothing
        move(104, 204, 0.05),  # a swap under the plan floor
    )
    out = qa.queue_of(league_day(ff(*moves), cap=4), DAY, scored, TYPICAL, None)
    by = {e["add"]: e for e in out}
    assert [by[a]["queued"] for a in (101, 102)] == [True, True]
    assert (by[103]["reason"], by[103]["floor"]["below"]) == (qa.BELOW_FLOOR, qa.ZERO)
    assert (by[104]["reason"], by[104]["floor"]["below"]) == (qa.BELOW_FLOOR, "plan")
    off = {
        e["add"]: e
        for e in qa.queue_of(league_day(entry(*moves), cap=4), DAY, scored, TYPICAL, None)
    }
    assert off[101]["reason"] == off[102]["reason"] == qa.BELOW_FLOOR
    # A placed fill re-judged when a held player clears: any gain above zero keeps it.
    assert qa.rejudge_verdict(1, [7], 0.01, 0.0, scored, False, {}, fill=True)[0] == qa.KEEP
    verdict, reason = qa.rejudge_verdict(1, [7], 0.0, 0.0, scored, False, {}, fill=True)
    assert verdict == qa.CANCEL and reason.endswith("(zero)")
    assert qa.rejudge_verdict(1, [7], 0.01, 0.0, scored, False, {})[0] == qa.CANCEL


def test_a_swap_bids_nothing_unless_its_add_is_flagged_and_a_fill_bids_as_before():
    moves = (move(101, 201, 0.9), move(102, 202, 0.9), move(103, None, 0.9), move(104, 204, 0.9))
    lifted = {**moves[3], "lift": {"level": "watch"}}
    e = ff(*moves[:3], lifted)
    flags = {102: "add", 104: "watch"}
    out = {
        x["add"]: x
        for x in qa.queue_of(league_day(e, cap=4, flags=flags), DAY, PLAN, TYPICAL, None)
    }
    assert out[101]["bid"]["amount"] == 0
    assert out[101]["bid"]["reason"] == "$0: a swap bids the minimum under fills first (was $9)"
    assert out[102]["bid"]["amount"] == 18  # 9 typicals x2 for the add flag
    assert out[103]["bid"]["amount"] == 9
    assert out[104]["bid"]["amount"] == 0  # lifted by a watch flag: no exemption
    before = qa.queue_of(league_day(entry(*moves), cap=4, flags=flags), DAY, PLAN, TYPICAL, None)
    assert {x["add"]: x["bid"]["amount"] for x in before}[101] == 9
    # A user's pick that swaps keeps its bid (#434: the user's call).
    pick = {**move(105, 205, 0.9), "score": 0.9}
    picked = ff(move(103, None, 0.9))
    picked["sets"].append({"key": pk.PICK, "moves": [pick]})
    got = {x["add"]: x for x in qa.queue_of(league_day(picked, cap=4), DAY, PLAN, TYPICAL, None)}
    assert got[105]["bid"]["amount"] == 9 and got[105]["capped"] is True
    # bid_of itself is unchanged; a bid already at $0 stays as it is.
    routine = qa.bid_of(0.1, TYPICAL, 100, None, None, "W")
    assert qa.swap_bid(routine, None) is routine


def reserve_record(**over):
    return {
        "knobs": {**rs.DEFAULTS},
        "week": {"start": WEEK[0].isoformat(), "end": WEEK[1].isoformat(), "adds": 3},
        "reserved": 2,
        "fills_first": True,
        "price": 0.3,
        "exempt": [],
        "recent": {},
        "out": [],
        **over,
    }


def test_the_queue_holds_a_swap_from_the_last_two_adds_whatever_it_gains_and_never_a_fill():
    moves = (move(101, 201, 0.9), move(103, None, 0.2))
    e = ff(*moves, reserve=reserve_record())
    out = qa.queue_of(league_day(e, adds_left={WEEK: 3}, cap=3), DAY, PLAN, TYPICAL, None)
    # The fill goes first and leaves two: the swap would take one of them.
    assert why(out) == [(103, None, 1), (101, qa.RESERVE_HELD, None)]
    # Its add flagged add: it may.
    flagged = ff(*moves, reserve=reserve_record(exempt=[101]))
    out = qa.queue_of(league_day(flagged, adds_left={WEEK: 3}, cap=3), DAY, PLAN, TYPICAL, None)
    assert why(out) == [(103, None, 1), (101, None, 2)]
    # A fill takes the week's last add.
    lone = ff(move(103, None, 0.2), reserve=reserve_record())
    out = qa.queue_of(league_day(lone, adds_left={WEEK: 1}, cap=3), DAY, PLAN, TYPICAL, None)
    assert why(out) == [(103, None, 1)]
    # The record of a solve without the knob, as before: the large gain clears the held add,
    # and the cheap fill after it is held.
    old = {**entry(*moves), "reserve": reserve_record(fills_first=False, reserved=1)}
    out = qa.queue_of(league_day(old, adds_left={WEEK: 2}, cap=3), DAY, PLAN, TYPICAL, None)
    assert why(out) == [(101, None, 1), (103, qa.RESERVE_HELD, None)]
    assert qa.reserve_reason(reserve_record(), 103, None, 0.0, WEEK, 1) is None


# --------------------------------------------------------------------------- the API
def test_the_solve_runs_the_knob_in_a_public_league_and_never_in_the_private_one(client):  # noqa: F811
    strategy_league(client)
    svc = client.app.state.seasons
    assert svc._built(LEAGUE, None).problem.fills_first is True
    knob_file(client, {"fills_first": False})
    assert svc._built(LEAGUE, None).problem.fills_first is False
    knob_file(client, {"fills_first": True})
    private(client)
    bump(client)
    assert svc._built(LEAGUE, None).problem.fills_first is False


def test_the_decision_log_and_the_due_route_carry_the_knob_and_count_only_swaps(client):  # noqa: F811
    q = queued(client)
    path = client.data_dir / "leagues" / LEAGUE / "season" / "decisions" / "2026-10-21.json"
    [logged] = json.loads(path.read_text())
    assert logged["fills_first"] is True
    on = [e for e in q["entries"] if e["queued"]]
    assert on and all(e["fills_first"] for e in on)
    assert all(e["capped"] == (e["drop"] is not None) for e in q["entries"])
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    url = f"/seasons/{LEAGUE}/autopilot/moves/due"
    placed(client, on[0]["id"], "claimed")

    def mark(capped):
        def change(day_q):
            for e in day_q["entries"]:
                if e["id"] == on[0]["id"]:
                    e["capped"] = capped
            return day_q

        season_queue.update(client.data_dir, DAY, change)

    mark(True)
    assert client.get(url).json()["done"] == 1
    mark(False)
    d = client.get(url).json()
    # The claim still takes its add and stays open; it holds no place under the cap.
    assert d["done"] == 0 and [c["id"] for c in d["pending"]] == [on[0]["id"]]
