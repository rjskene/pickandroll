"""PR gates 1 (#172): three gates of live's queue a daily seat did not play, taken in as an arm's
keys, each off by default: ``floor_gate`` (live's queue leaves out a move of the set below the
league's floor, #171), ``open_cap`` (live's private list is checked with the day's cap open, #494)
and ``fills_first`` (live's rule for the public leagues, #515).

By hand at the executor: a move of the set below the floor is left out before the cap and a
plan's step is never judged; under fills first the set's fills go ahead of its swaps and take no
place under the cap (a plan's fill and a fill's claim neither), a fill needs only a gain above
zero under the floor gate, and a swap's claim bids $0. ``policy.gated`` gives the floor of
``stream.floor_of`` and the leave-one-out gains a FAAB seat bids on; the problem takes fills
first, the seat's too. The keys are true or false, refused where nothing reads them, the seat's
own and never a mirror rival's, and two arms apart in one are never one seat; each knob read at a
new site alone proves the site. The open cap reaches the executor in a run, and the tally counts
each gate by hand. Whole seasons cross the three with the take-in matrix's leagues and arms
(held slots, points, both waiver kinds, continuous waivers, both formats, same-day adds, both
tiers, the queue's rule and an arm that executes its plan on plan floors of -1), with plan-ahead,
a daily surrogate and a split seat. A pair's record counts them; one without them records
nothing new."""

from __future__ import annotations

import contextlib
import io
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from pickandroll.sim import cli as ss
from pickandroll.sim import counts as ct
from pickandroll.sim import opponents as op
from pickandroll.sim import policy
from pickandroll.sim import run as rn
from pickandroll.sim.engine import mv, st
from pickandroll.sim.shapes import TODAY, TOMORROW
from pickandroll.sim.state import Waiting, initial
from tests.sim import takein_matrix as tm
from tests.sim.sim_league import KNOBS, arm, every_category, make_data_dir, make_setup, of_format
from tests.sim.test_sim_screen_run import BASE, SMALL, small  # noqa: F401 - the league made small

DAY = timedelta(1)
#: The seat the arms sit in.
ME = 1
#: The three keys.
GATES = ("floor_gate", "open_cap", "fills_first")


def setup_of(waivers: str = "none", rule: str = TOMORROW, **kw) -> object:
    """The made-up league of four, three adds a week, under ``waivers`` and the lineup ``rule``."""
    base = make_setup(teams=4, max_weekly_adds=kw.pop("adds", 3), **kw)
    if waivers != "none":
        base = replace(base, waivers=waivers, waiver_days=2)
    return replace(base, lineup_from=rule)


def wednesday_of(setup, used: int = 0):
    """The state of week two's Wednesday, ``used`` adds made, with three players of the pool and
    the seat's roster, worst last."""
    s = initial(setup)
    day = setup.calendar.weeks[1].start + 2 * DAY
    s = replace(s, day=day, adds_used={ME: used})
    a, b, c, d = sorted(s.pool)[:4]
    roster = [k for k, _ in setup.rosters[ME]]
    return s, (a, b, c, d), roster


def queued(setup, s, d, cap: int = 3, execute_plan: bool = False):
    """``d`` queued on ``s`` at the day's ``cap`` and the league's adds a week: the state and
    what was left out."""
    why: list[tuple[mv.Move, str]] = []
    limit = setup.max_weekly_adds
    out = policy.queue(s, ME, d, cap, limit, execute_plan, setup.spots(), setup, why=why)
    return out, why


# --------------------------------------------------------------------------- the floor gate
def test_a_move_of_the_set_below_the_floor_is_left_out_and_one_above_is_queued():
    """Live's queue judges each move of the set on its own gain on the three weeks against the
    floor (``autopilot.Floor.below``): below, it is left out by name; without the gate both go."""
    setup = setup_of()
    s, (a, b, *_), roster = wednesday_of(setup)
    moves = (mv.Move(a, roster[-1]), mv.Move(b, roster[-2]))
    gated = policy.Decision(moves, floor=0.1, gains=(0.2, 0.05))
    got, why = queued(setup, s, gated)
    assert got.pending[ME] == (moves[0],) and why == [(moves[1], policy.BELOW_FLOOR)]
    got, why = queued(setup, s, replace(gated, floor=None, gains=None))
    assert got.pending[ME] == moves and why == []
    # at the floor exactly a move clears it, as live's ``gain < plan`` refuses below it only
    got, why = queued(setup, s, replace(gated, gains=(0.1, 0.1)))
    assert got.pending[ME] == moves and why == []


def test_the_floor_is_judged_before_the_cap_so_a_move_below_it_takes_no_place():
    """At a cap of one: with the gate the move below the floor is left out first and the next one
    takes the place, as live's queue reasons in that order; without it the first takes the place."""
    setup = setup_of()
    s, (a, b, *_), roster = wednesday_of(setup)
    moves = (mv.Move(a, roster[-1]), mv.Move(b, roster[-2]))
    gated = policy.Decision(moves, floor=0.1, gains=(0.05, 0.2))
    got, why = queued(setup, s, gated, cap=1)
    assert got.pending[ME] == (moves[1],) and why == [(moves[0], policy.BELOW_FLOOR)]
    got, why = queued(setup, s, replace(gated, floor=None, gains=None), cap=1)
    assert got.pending[ME] == (moves[0],) and why == [(moves[1], policy.DAILY_CAP)]


def test_a_plan_s_step_is_never_judged_by_the_floor():
    """A week plan that leads under the queue's rule, and a streaming plan's step the arm executes
    beside the set: the steps go whatever the gains, as live's plan is judged as a whole."""
    setup = setup_of()
    s, (a, b, *_), roster = wednesday_of(setup)
    step = mv.Move(b, roster[-2])
    leads = policy.Decision(
        (mv.Move(a, roster[-1]),), plan=(step,), plan_leads=True, floor=9.0, gains=(0.0,)
    )
    got, why = queued(setup, s, leads)
    assert got.pending[ME] == (step,) and why == []
    beside = replace(leads, plan_leads=False)
    got, why = queued(setup, s, beside, execute_plan=True)
    assert got.pending[ME] == (step,) and why == [(mv.Move(a, roster[-1]), policy.BELOW_FLOOR)]


# --------------------------------------------------------------------------- fills first
def test_under_fills_first_the_fills_go_first_and_take_no_place_under_the_cap():
    """A swap, a fill and a swap at a cap of one: under the rule the fill goes first and outside
    the cap, then the first swap; without it the first swap takes the place and both others wait.
    A fill still counts toward the week's adds."""
    setup = setup_of()
    s, (a, b, c, _), roster = wednesday_of(setup)
    s1, f1, s2 = mv.Move(a, roster[-1]), mv.Move(b, None), mv.Move(c, roster[-2])
    d = policy.Decision((s1, f1, s2), fills_first=True)
    got, why = queued(setup, s, d, cap=1)
    assert got.pending[ME] == (f1, s1) and why == [(s2, policy.DAILY_CAP)]
    got, why = queued(setup, s, replace(d, fills_first=False), cap=1)
    assert got.pending[ME] == (s1,) and why == [(f1, policy.DAILY_CAP), (s2, policy.DAILY_CAP)]
    spent = replace(s, adds_used={ME: 2})
    got, why = queued(setup, spent, d, cap=1)
    assert got.pending[ME] == (f1,) and why == [(s1, policy.WEEK_ADDS), (s2, policy.WEEK_ADDS)]


def test_under_fills_first_a_plan_s_fill_after_a_full_cap_still_goes():
    """A swap of the set takes a cap of one; a streaming plan's step the arm executes beside the
    set is a fill: under the rule it takes no place wherever it stands (live's queue counts no fill,
    ``counts = not fill``) and goes; without the rule the cap leaves it out."""
    setup = setup_of()
    s, (a, b, *_), roster = wednesday_of(setup)
    swap, step = mv.Move(a, roster[-1]), mv.Move(b, None)
    d = policy.Decision((swap,), plan=(step,), fills_first=True)
    got, why = queued(setup, s, d, cap=1, execute_plan=True)
    assert got.pending[ME] == (swap, step) and why == []
    got, why = queued(setup, s, replace(d, fills_first=False), cap=1, execute_plan=True)
    assert got.pending[ME] == (swap,) and why == [(step, policy.DAILY_CAP)]


def test_under_fills_first_a_fill_s_claim_takes_no_place_under_the_cap():
    """A priority league, a swap of a free agent and a fill of a player on waivers at a cap of
    one: under the rule the fill's claim is placed first and takes no place, so the swap goes too;
    without it the swap takes the place and the fill waits."""
    setup = setup_of("priority")
    s, (a, b, *_), roster = wednesday_of(setup)
    s = replace(s, waivers={b: Waiting(s.day + 3 * DAY, 2)})
    swap, fill = mv.Move(a, roster[-1]), mv.Move(b, None)
    d = policy.Decision((swap, fill), fills_first=True)
    got, why = queued(setup, s, d, cap=1)
    assert [c.move for c in got.claims[ME]] == [fill]
    assert got.pending[ME] == (swap,) and why == []
    got, why = queued(setup, s, replace(d, fills_first=False), cap=1)
    assert not got.claims.get(ME) and got.pending[ME] == (swap,)
    assert why == [(fill, policy.DAILY_CAP)]


def test_with_the_floor_a_fill_needs_only_a_gain_above_zero():
    """Both rules: the fills go first, one with a gain under the floor is let through and one
    with none is left out; a swap under the floor is left out and one above it queued."""
    setup = setup_of()
    s, (a, b, c, d_), roster = wednesday_of(setup)
    s1, f1, s2, f2 = (
        mv.Move(a, roster[-1]),
        mv.Move(b, None),
        mv.Move(c, roster[-2]),
        mv.Move(d_, None),
    )
    d = policy.Decision((s1, f1, s2, f2), floor=0.1, gains=(0.05, 0.05, 0.2, 0.0), fills_first=True)
    got, why = queued(setup, s, d)
    assert got.pending[ME] == (f1, s2)
    assert why == [(f2, policy.ZERO), (s1, policy.BELOW_FLOOR)]
    # without fills first the fill under the floor is a move like any other
    got, why = queued(setup, s, replace(d, fills_first=False))
    assert got.pending[ME] == (s2,)
    assert [r for _, r in why] == [policy.BELOW_FLOOR] * 3


@pytest.mark.parametrize("rule", [TOMORROW, TODAY])
def test_under_fills_first_a_swap_s_claim_bids_nothing_and_a_fill_s_bids_as_before(rule):
    """A FAAB league, a swap and a fill each on a player on waivers: under the rule the swap's
    claim bids $0 (``fills.SWAP_BID``: live's ``autopilot.swap_bid`` with no breakout flag, which
    the simulator does not model) and the fill's bids as without it; without the rule both bid."""
    setup = setup_of("faab", rule)
    s, (a, b, *_), roster = wednesday_of(setup)
    clears = s.day + 3 * DAY
    s = replace(s, waivers={a: Waiting(clears, 2), b: Waiting(clears, 2)})
    swap, fill = mv.Move(a, roster[-1]), mv.Move(b, None)
    basis = policy.Basis(policy.LIVE, (2.0, 1.0), floor=0.1)
    d = policy.Decision((swap, fill), basis=basis, fills_first=True)
    got, _ = queued(setup, s, d)
    bids = {c.move.add: c.bid for c in got.claims[ME]}
    plain, _ = queued(setup, s, replace(d, fills_first=False))
    before = {c.move.add: c.bid for c in plain.claims[ME]}
    assert before[a] > 0 and before[b] > 0
    assert bids == {a: 0, b: before[b]}
    # the order: the fill's claim is placed first
    assert [c.move.add for c in got.claims[ME]] == [b, a]


def test_with_every_gate_off_the_executor_is_as_before():
    """Rule 1 at the executor: a decision that names no gate is queued as one built before them,
    over the same moves, cap and adds (the whole seasons' digests are the take-in matrix's)."""
    setup = setup_of()
    s, (a, b, c, _), roster = wednesday_of(setup)
    d = policy.Decision((mv.Move(a, roster[-1]), mv.Move(b, None), mv.Move(c, roster[-2])))
    assert (d.floor, d.gains, d.fills_first) == (None, None, False)
    for cap in (0, 1, 2, 3):
        got, why = queued(setup, s, d, cap=cap)
        assert got.pending[ME] == d.moves[:cap]
        assert why == [(m, policy.DAILY_CAP) for m in d.moves[cap:]]


# --------------------------------------------------------------------------- the decision
def built_of(setup, day, knobs=None, fills_first: bool = False):
    s = replace(initial(setup), day=day)
    return s, policy.problem_of(
        setup, s, ME, knobs or KNOBS, setup.projection, {}, {}, 4, None, False, fills_first
    )


@pytest.mark.parametrize("h2h", ["one_win", "each_category"])
def test_gated_takes_the_league_s_floor_and_the_moves_own_gains(h2h):
    """The floor is ``stream.floor_of``'s: in a one-win league the engine's own in the odds,
    whatever the knob, else the knob; the gains are each move's leave-one-out gain on the three
    weeks on the seat's plain evaluator, the ones a FAAB seat bids on. Neither key, the decision
    as it was; fills first alone, no floor and no gains."""
    setup = of_format(setup_of("faab"), h2h)
    monday = setup.calendar.weeks[1].start
    knobs = {**KNOBS, "plan_floor_cats": 0.25}
    _, built = built_of(setup, monday, knobs)
    d = policy.decide(built, "surrogate")
    assert d.moves, "the made-up league's Monday has a move to judge"
    got = policy.gated(built, d, True, False)
    assert got.floor == (st.PLAN_FLOOR_ODDS if h2h == "one_win" else 0.25)
    assert got.gains == policy.gains_of(mv.Evaluator(built.problem), policy.QUEUE_SET, d.moves)
    assert got.gains == d.basis.gains and not got.fills_first
    assert policy.gated(built, d, False, False) is d
    alone = policy.gated(built, d, False, True)
    assert alone.fills_first and alone.floor is None and alone.gains is None


def test_the_problem_takes_fills_first_from_the_arm():
    setup = setup_of()
    monday = setup.calendar.weeks[1].start
    _, on = built_of(setup, monday, fills_first=True)
    _, off = built_of(setup, monday)
    assert on.problem.fills_first and not off.problem.fills_first
    assert replace(on.problem, fills_first=False) == off.problem


# --------------------------------------------------------------------------- the keys
def test_the_keys_are_true_or_false_and_refused_where_nothing_reads_them():
    spec = {"name": "P", "tier": "surrogate", "knobs": KNOBS}
    off = rn.arm_of(spec)
    assert all(getattr(off, g) is False for g in GATES)
    for g in GATES:
        assert rn.arm_of({**spec, g: False}) == off
        on = rn.arm_of({**spec, g: True})
        assert getattr(on, g) and getattr(on.seat(), g) and not getattr(off.seat(), g)
        assert rn.arm_of({**spec, "tier": "exact", g: True}).seat() != off.seat()
        assert on.season_payload() == {g: True}
        assert repr(on.seat()) != repr(off.seat())
        assert rn.counted_of([off, on]) == (g,) and rn._counted([off, on], {1: off}) == {1: (g,)}
        for bad, words in (
            ({g: "yes"}, f"{g} 'yes': true or false"),
            ({g: 1}, f"{g} 1: true or false"),
            ({"tier": "ranking", g: True}, "the ranking tier: "),
            ({"tier": "static", g: True}, "a static seat"),
        ):
            with pytest.raises(ValueError, match=words):
                rn.arm_of({**spec, **bad})
    both = rn.arm_of({**spec, **dict.fromkeys(GATES, True), "plan_ahead": True})
    assert rn.counted_of([both]) == ("plan_ahead", *GATES)
    assert both.season_payload() == {"plan_ahead": True, **dict.fromkeys(GATES, True)}
    assert rn.counted_of([off, off]) == ()


def test_the_keys_reach_the_seat_s_decision_and_never_a_mirror_rival_s():
    """The seat's decision carries the floor, the gains and fills first, and its problem fills
    first; its mirror rival's carries none."""
    setup = setup_of("faab")
    monday = setup.calendar.weeks[1].start
    s = replace(initial(setup), day=monday)
    a = replace(arm("P", "surrogate", "mirror"), floor_gate=True, fills_first=True, open_cap=True)
    got = a.seat().decide(setup, s, ME, setup.projection, {}, {}, None)
    assert got.moves and got.floor == st.PLAN_FLOOR_ODDS and got.fills_first
    assert len(got.gains) == len(got.moves)
    mirror = op.of(a.opponents, a.knobs, setup.market_rate, a.fields, a.bid)
    rival = mirror.decide(setup, s, 2, setup.projection, {}, {}, None)
    assert (rival.floor, rival.gains, rival.fills_first) == (None, None, False)
    assert rn._opened(a.seat()) and not rn._opened(mirror)


def test_the_seat_s_problem_takes_fills_first_from_its_arm(monkeypatch):
    """The problem the seat decides on (``opponents.Seat.decide``) takes the arm's fills first, as
    the engine reads it in its plans and its room by day."""
    setup = setup_of()
    s = replace(initial(setup), day=setup.calendar.weeks[1].start)
    seen: list[bool] = []
    real = policy.decide

    def spy(built, *args, **kw):
        seen.append(built.problem.fills_first)
        return real(built, *args, **kw)

    monkeypatch.setattr(policy, "decide", spy)
    for on in (True, False):
        seen.clear()
        a = replace(arm("P", "surrogate", "market"), fills_first=on)
        a.seat().decide(setup, s, ME, setup.projection, {}, {}, None)
        assert seen and all(x is on for x in seen), on


def test_two_arms_apart_in_a_gate_are_never_one_seat():
    """Two arms apart in a knob neither reads (``plan_floor_cats`` on a surrogate in a one-win
    league) are one seat; apart in a gate too, they are two, whichever gate."""
    shape = policy.Shape()
    low = arm("A", "surrogate", "market", plan_floor_cats=-1.0)
    high = arm("A", "surrogate", "market", plan_floor_cats=50.0)
    assert rn.same_seat(low, high, [shape]) is not None
    for g in GATES:
        assert rn.same_seat(replace(low, **{g: True}), high, [shape]) is None, g


def test_the_floor_gate_reads_its_own_scoring_s_plan_floor_alone():
    """Under the floor gate a categories league that counts every category reads
    ``plan_floor_cats`` and never ``plan_floor_points``, and a points league the other way round:
    the floor of ``stream.floor_of`` is the league's own."""
    cats, points = policy.Shape(h2h="each_category"), policy.Shape(scoring="points")
    for name, read, unread in (
        ("plan_floor_cats", cats, points),
        ("plan_floor_points", points, cats),
    ):
        low = replace(arm("A", "surrogate", "market", **{name: -1.0}), floor_gate=True)
        high = replace(arm("A", "surrogate", "market", **{name: 50.0}), floor_gate=True)
        assert rn.same_seat(low, high, [read]) is None, name
        assert rn.same_seat(low, high, [unread]) is not None, name


def test_the_plan_floor_is_read_at_the_floor_gate_alone():
    """A surrogate in a categories league that counts every category, with no bid (no waivers):
    nothing but the floor gate reads ``plan_floor_cats``. Without the gate two arms apart in it
    are one seat; with it they are two, and a floor no move clears leaves every move of the set
    out where one that every move clears leaves the season as it was."""
    shape = policy.Shape(h2h="each_category")
    low = arm("A", "surrogate", "market", plan_floor_cats=-1.0)
    high = arm("A", "surrogate", "market", plan_floor_cats=50.0)
    (why,) = rn.same_seat(low, high, [shape])
    assert why.startswith("plan_floor_cats (only the exact tier draws a week plan; read by ")
    assert policy.WHEN_READ_GATES["plan_floor_cats"] in why
    gated = [replace(x, floor_gate=True) for x in (low, high)]
    assert rn.same_seat(*gated, [shape]) is None
    # in a one-win league the engine's floor is its own: the gate reads no knob there
    assert rn.same_seat(*gated, [policy.Shape()]) is not None
    setup = replace(every_category(tm._base()), max_weekly_adds=3)
    w = tm.replay_of(setup, 2, 0)
    seasons = []
    for x in (low, *gated):
        got: list[rn.DayRecord] = []
        variant = {**rn.opponents_of(setup, x, ME), ME: x.seat()}
        counted = [rn._counted([x], {ME: x})]
        (res,) = rn.simulate(setup, w, [variant], on_day=got.append, counted=counted)
        assert res.breaches == ()
        seasons.append((tm.digest(got), res.counts[ME]))
    (plain, _), (low_gate, low_counts), (high_gate, high_counts) = seasons
    assert low_gate == plain and low_counts["floor_refused"] == 0
    assert high_gate != plain and high_counts["floor_refused"] > 0
    assert all(not r.queued.get(ME) for r in got if r.decisions.get(ME) is not None)


def test_the_day_s_cap_is_read_by_the_executor_alone_until_it_is_opened():
    """A surrogate on market rivals: ``daily_cap`` is read by its executor; opened, by nothing,
    so two arms apart in it are one seat; a mirror rival, or an exact arm that executes its
    plan, still reads it."""
    shape = policy.Shape()
    one, three = (
        arm("A", "surrogate", "market", daily_cap=1),
        arm("A", "surrogate", "market", daily_cap=3),
    )
    assert rn.same_seat(one, three, [shape]) is None
    opened = [replace(x, open_cap=True) for x in (one, three)]
    got = rn.same_seat(*opened, [shape])
    assert got is not None and got[0].startswith(f"daily_cap ({policy.OPEN_CAP_UNREAD};")
    assert got[0].endswith(f"), and {policy.WHEN_READ_GATES['daily_cap']}")
    # the cap's gate words are said only of an arm that opens it
    one_ranking = replace(one, tier="ranking")
    (why,) = rn.same_seat(one_ranking, replace(one_ranking, knobs=three.knobs), [shape])
    assert "open_cap" not in why
    mirrored = [replace(x, opponents={"kind": "mirror"}) for x in opened]
    assert rn.same_seat(*mirrored, [shape]) is None
    planned = [replace(x, tier="exact", execute_plan=True) for x in opened]
    assert rn.same_seat(*planned, [shape]) is None


# --------------------------------------------------------------------------- whole seasons
#: The arms the seasons cross: the take-in matrix's (both tiers, the queue's rule, an arm that
#: executes its plan on plan floors of -1), each with the three gates, on mirror rivals.
ARMS = {k: replace(a, **dict.fromkeys(GATES, True)) for k, a in tm.arms().items()}
LEAGUES = {
    **tm.LEAGUES,
    "same_day_priority": lambda: replace(tm._base(), waivers="priority", waiver_days=2, lineup_from=TODAY),
}  # fmt: skip


def season_of(setup, a: rn.Arm, b: rn.Arm | None = None):
    """``a``'s season in seat :data:`ME` (with ``b`` a second variant of it), counted as a run of
    both: the results and each variant's records."""
    w = tm.replay_of(setup, 2, 0)
    arms_ = [a] if b is None else [a, b]
    variants = [{**rn.opponents_of(setup, x, ME), ME: x.seat()} for x in arms_]
    counted = [rn._counted(arms_, {ME: x}) for x in arms_]
    got: list[rn.DayRecord] = []
    res = rn.simulate(
        setup, w, variants, [x.execute_plan for x in arms_], on_day=got.append, counted=counted
    )
    return res, got


@pytest.mark.parametrize("name", list(ARMS))
@pytest.mark.parametrize("league", list(LEAGUES))
def test_a_season_with_the_gates_plays_clean_in_every_kind_of_league(league, name):
    """The audit finds nothing; the seat's counts carry the three groups; every day its decision
    carries its league's floor and its set's gains, a move of the set it queued clears the floor
    (a fill a gain above zero), and no rival's decision carries a gate."""
    a = ARMS[name]
    setup = LEAGUES[league]()
    (res,), days = season_of(setup, a)
    assert res.breaches == (), (league, name)
    row = res.counts[ME]
    for g in GATES:
        assert set(ct.SEASON[g]) <= set(row), (league, name, g)
    for r in days:
        for t, d in r.decisions.items():
            if t != ME:
                assert (d.floor, d.gains, d.fills_first) == (None, None, False)
                continue
            assert d.fills_first and d.floor is not None and len(d.gains) == len(d.moves)
            if d.plan_leads or d.ahead:
                continue
            steps = {p.add for p in d.plan}  # a plan's step of the same add is not judged
            for m, g in zip(d.moves, d.gains, strict=True):
                if m in r.queued.get(ME, ()) and m.add not in steps:
                    assert (g > mv.EPS) if m.drop is None else (g >= d.floor), (league, name, r.day)
    assert row["cap_moves"] >= row["cap_days"] >= 0


@pytest.mark.parametrize("h2h", ["one_win", "each_category"])
def test_a_points_or_held_season_with_the_gates_in_either_format_plays_clean(h2h):
    for league in ("held", "points"):
        setup = of_format(LEAGUES[league](), h2h) if league == "held" else LEAGUES[league]()
        (res,), _ = season_of(setup, ARMS["queue"])
        assert res.breaches == (), (league, h2h)


@pytest.mark.parametrize("league", ["priority", "faab", "same_day_priority"])
def test_the_gates_cross_planning_ahead_and_a_daily_surrogate(league):
    """A daily surrogate (``surrogate_days`` every day) planning ahead at one add a week, the
    gates on against off: both play clean and plan ahead; on a day the gated arm planned ahead
    the hold comes first, so nothing is left out but for the reset day; the arm without the
    gates counts none of their own by construction."""
    setup = replace(LEAGUES[league](), max_weekly_adds=1)
    daily = replace(tm.arms()["surrogate"], plan_ahead=True)
    daily = replace(daily, fields=replace(daily.fields, surrogate_days=tuple(range(7))))
    gated = replace(daily, **dict.fromkeys(GATES, True))
    (off, on), days = season_of(setup, daily, gated)
    assert off.breaches == on.breaches == ()
    a, b = off.counts[ME], on.counts[ME]
    assert a["ahead_days"] >= 1 and b["ahead_days"] >= 1
    assert a["floor_refused"] == a["fills_past_cap"] == a["fills_past_floor"] == 0
    assert b["fills_past_cap"] == 0  # its cap is open
    held = [r for r in days if r.variant == 1 and r.decisions.get(ME) and r.decisions[ME].ahead]
    assert held
    for r in held:
        assert {why for _, why in r.unqueued.get(ME, ())} <= {policy.FOR_RESET}


def test_on_the_reset_day_an_open_cap_queues_what_the_knob_s_cap_cut():
    """The reset day of a seat that planned ahead: its week's adds are back and it decides three
    moves. Under the knob's cap of one the executor queues the first and cuts two; under the open
    cap it queues all three, and the tally counts the day on both."""
    setup = setup_of(adds=3)
    nxt = setup.calendar.weeks[2]
    s = replace(initial(setup), day=nxt.start + DAY, adds_used={ME: 0})
    a, b, c = sorted(s.pool)[:3]
    roster = [k for k, _ in setup.rosters[ME]]
    d = policy.Decision((mv.Move(a, roster[-1]), mv.Move(b, roster[-2]), mv.Move(c, roster[-3])))
    capped, why = queued(setup, s, d, cap=1)
    opened, why_open = queued(setup, s, d, cap=policy.OPEN_CAP)
    assert capped.pending[ME] == d.moves[:1] and [r for _, r in why] == [policy.DAILY_CAP] * 2
    assert opened.pending[ME] == d.moves and why_open == []
    tally = ct.Tally(setup, counted={ME: ("open_cap",)})
    tally.gated(ME, d, why, capped, 1, False)
    tally.gated(ME, d, why_open, opened, 1, True)
    assert tally.gates[ME] == {"cap_days": 2, "cap_moves": 4}


def test_an_open_cap_reaches_the_executor_in_a_run():
    """A daily surrogate at a cap of one, the cap open against closed, in one run: the closed
    arm's cap cuts moves; the open arm queues more than one move on some day, its queue never
    cuts a move at the cap, and its moves past the knob's cap are counted."""
    setup = replace(LEAGUES["priority"](), max_weekly_adds=4)
    daily = arm("S", "surrogate", "mirror", daily_cap=1)
    daily = replace(daily, fields=replace(daily.fields, surrogate_days=tuple(range(7))))
    opened = replace(daily, open_cap=True)
    (closed, open_), days = season_of(setup, daily, opened)
    assert closed.breaches == open_.breaches == ()
    mine = {v: [r for r in days if r.variant == v] for v in (0, 1)}
    cut = [why for r in mine[0] for _, why in r.unqueued.get(ME, ())]
    assert policy.DAILY_CAP in cut and closed.counts[ME]["cap_moves"] > 0
    assert any(len(r.queued.get(ME, ())) > 1 for r in mine[1])
    assert policy.DAILY_CAP not in [why for r in mine[1] for _, why in r.unqueued.get(ME, ())]
    assert open_.counts[ME]["cap_moves"] > 0


def test_under_fills_first_a_closed_cap_never_queues_more_swaps_than_the_cap():
    """A daily surrogate under fills first at a closed cap of one, a season: no day queues more
    than one swap, a claim included, so the moves past the cap are never more than the fills
    queued (why ``fills_past_cap``'s bound by the fills queued never binds), and some day a fill
    goes past the cap."""
    setup = replace(LEAGUES["priority"](), max_weekly_adds=4)
    daily = arm("S", "surrogate", "mirror", daily_cap=1)
    daily = replace(daily, fields=replace(daily.fields, surrogate_days=tuple(range(7))))
    first = replace(daily, fills_first=True)
    (res,), days = season_of(setup, first)
    assert res.breaches == ()
    for r in days:
        moves = [*r.queued.get(ME, ()), *(c.move for c in r.claims.get(ME, ()))]
        assert sum(1 for m in moves if m.drop is not None) <= 1, r.day
    assert res.counts[ME]["fills_past_cap"] > 0


def test_a_split_seat_plays_the_gates_on_its_own_table():
    """The split test's season, the seat on a ``yahoo`` table of its own with the three gates."""
    from tests.sim.test_no_peek import recorded
    from tests.sim.test_sim_split import SOURCES, second_of, world_of

    setup, lines = recorded()
    first = {k: {s: v * 1.1 for s, v in r.items()} for k, r in setup.projection.items()}
    a = replace(arm("Y", "exact", "mirror"), **dict.fromkeys(GATES, True))
    a = replace(a, knobs={**a.knobs, "system": "yahoo", "blend": None})
    arms_ = ss.believing({"Y": a}, SOURCES)
    w = world_of(setup, lines, first, second_of(first), arms_)
    variant = {**rn.opponents_of(setup, arms_["Y"], ME), ME: arms_["Y"].seat()}
    counted = [rn._counted([arms_["Y"]], {ME: arms_["Y"]})]
    (res,) = rn.simulate(setup, w, [variant], counted=counted)
    assert res.breaches == () and arms_["Y"].seat().floor_gate
    assert set(ct.SEASON["floor_gate"]) <= set(res.counts[ME])


def test_the_tally_counts_each_gate_from_what_the_queue_left_out():
    """By hand: the floor's and the zero's rules; a capped seat's days and moves cut; an open
    seat's moves past its knob's cap; the fills queued, and under fills first those past the
    floor and past the cap."""
    setup = setup_of(adds=9)
    s, (a, b, c, d_), roster = wednesday_of(setup)
    tally = ct.Tally(setup, counted={ME: GATES})
    assert tally.counts_gates(ME) and not tally.counts_gates(2)
    s1, f1, s2, f2 = (
        mv.Move(a, roster[-1]),
        mv.Move(b, None),
        mv.Move(c, roster[-2]),
        mv.Move(d_, None),
    )
    d = policy.Decision((s1, f1, s2, f2), floor=0.1, gains=(0.05, 0.05, 0.2, 0.0), fills_first=True)
    after, why = queued(setup, s, d, cap=1)
    tally.gated(ME, d, why, after, 1, False)
    after2, why2 = queued(setup, s, replace(d, floor=None, gains=None, fills_first=False), cap=1)
    tally.gated(ME, replace(d, floor=None, gains=None, fills_first=False), why2, after2, 1, False)
    opened, why3 = queued(setup, s, replace(d, floor=None, gains=None, fills_first=False), cap=9)
    tally.gated(ME, replace(d, floor=None, gains=None, fills_first=False), why3, opened, 1, True)
    row = tally.gates[ME]
    # day 1: f1 queued past the floor, f2 left out at zero, s1 under the floor, s2 the cap's one
    assert after.pending[ME] == (f1, s2)
    # day 2: s1 the cap's one, the other three cut; day 3: four queued, three past a cap of one
    assert row == {
        "floor_refused": 1,
        "floor_zero": 1,
        "cap_days": 2,
        "cap_moves": 3 + 3,
        "fills_queued": 1 + 0 + 2,
        "fills_past_floor": 1,
        "fills_past_cap": 1,
    }


def test_the_tally_of_an_open_cap_under_fills_first_counts_the_swaps_alone():
    """By hand, an open seat under fills first: the moves past its knob's cap are the swaps past
    it, a fill taking no place, and no fill is past a cap that is open. Then the floor refuses two
    swaps and zeroes one fill, each counted under its own rule."""
    setup = setup_of(adds=9)
    s, (a, b, c, d_), roster = wednesday_of(setup)
    s1, f1, s2, f2 = (
        mv.Move(a, roster[-1]),
        mv.Move(b, None),
        mv.Move(c, roster[-2]),
        mv.Move(d_, None),
    )
    tally = ct.Tally(setup, counted={ME: GATES})
    d = policy.Decision((s1, f1, s2, f2), fills_first=True)
    opened, why = queued(setup, s, d, cap=policy.OPEN_CAP)
    assert opened.pending[ME] == (f1, f2, s1, s2) and why == []
    tally.gated(ME, d, why, opened, 1, True)
    assert tally.gates[ME] == {
        "floor_refused": 0,
        "floor_zero": 0,
        "cap_days": 1,
        "cap_moves": 1,
        "fills_queued": 2,
        "fills_past_floor": 0,
        "fills_past_cap": 0,
    }
    gated = replace(d, floor=0.1, gains=(0.05, 0.0, 0.05, 0.2))
    after, why = queued(setup, s, gated, cap=policy.OPEN_CAP)
    assert after.pending[ME] == (f2,)
    assert why == [(f1, policy.ZERO), (s1, policy.BELOW_FLOOR), (s2, policy.BELOW_FLOOR)]
    tally.gated(ME, gated, why, after, 1, True)
    row = tally.gates[ME]
    assert (row["floor_refused"], row["floor_zero"]) == (2, 1)
    assert (row["cap_days"], row["cap_moves"], row["fills_past_cap"]) == (1, 1, 0)


# --------------------------------------------------------------------------- a pair's record
@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120 and a made-up frozen fit; the screen tests' base
    arm, and the same arm with the three gates."""
    folder = make_data_dir(tmp_path_factory.mktemp("gates"), wire=120)
    fit = folder / "sim" / "fit" / "2026-01-01"
    fit.mkdir(parents=True)
    made_up = {"hold_out": 2025, "parameters": {"refresh_defaults": {"lag": 1}}}
    (fit / "fit.json").write_text(json.dumps(made_up))
    (folder / "A.json").write_text(json.dumps({**BASE, "name": "A"}))
    gated = {**BASE, "name": "B", **dict.fromkeys(GATES, True)}
    (folder / "B.json").write_text(json.dumps(gated))
    return folder


def command(data: Path, *argv: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(["--data", str(data), "--rooms", "0", *argv])
    return code, buf.getvalue()


#: The world both commands play: the small league, by FAAB, two adds a week.
WORLD = ("--seasons", "2024", "--seed", "5", "--held", "IL=1", "--waivers", "faab",
         "--waiver-days", "2", "--league", "adds=2")  # fmt: skip


def test_a_pair_with_the_gates_on_one_side_records_them(data):
    """A replay pair, arm B with the three gates: the run says so before any path, the record
    names them in B's fields alone, and its counts carry the three groups on both arms, never the
    rivals'."""
    arms = ("--arms", str(data / "A.json"), str(data / "B.json"))
    code, out = command(data, "replay", *arms, *WORLD, "--paths", "4", "--workers", "1")
    assert code == 0, out
    for g in GATES:
        assert f"{g}, arm B (B): " in out and f"{g}, arm A" not in out
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    p = json.loads(Path(line.removeprefix("written: ")).read_text())
    assert p["replay_version"] == ss.REPLAY_VERSION == 27
    assert p["replay_version_why"].startswith("27: the gates of live's queue")
    for g in GATES:
        assert p["fields"]["b"][g] is True and g not in p["fields"]["a"] and p["specs"]["b"][g]
    counts = p["counts"]["by_season"]["2024"]["prior"]
    for g in GATES:
        for k in ct.SEASON[g]:
            assert k in p["counts"]["note"] and k in counts["a"] and k in counts["b"], k
            assert k not in counts["rivals"], k
    assert counts["a"]["floor_refused"]["mean"] == 0


def test_a_pair_without_the_gates_records_nothing_new(data):
    """Rule 1 for the record: a pair of arms that name no gate carries none of their keys,
    counts or lines, and the version alone moved."""
    arms = ("--arms", str(data / "A.json"), str(data / "A.json"))
    code, out = command(data, "replay", *arms, *WORLD, "--paths", "2", "--workers", "1")
    assert code == 0, out
    assert not any(f"{g}, arm" in out for g in GATES)
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    p = json.loads(Path(line.removeprefix("written: ")).read_text())
    assert p["replay_version"] == 27
    text = json.dumps({k: v for k, v in p.items() if k != "replay_version_why"})
    for word in (*GATES, *(k for g in GATES for k in ct.SEASON[g])):
        assert word not in text, word
