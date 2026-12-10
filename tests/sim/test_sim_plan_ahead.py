"""PR plan-ahead (#172): live's private league plans from the next matchup when its adds are spent
(#526, ``api.season_moves.plan_ahead_of``), taken in as an arm's ``plan_ahead``.

By hand on the made-up league: on a day the seat's week has no add left and a next week is in its
spans, the seat's problem dates every candidate from the day the next week's adds count from
(``policy.reset_of``: its Monday in a same-day league, its Tuesday otherwise), this week's limit
stays at zero and the next week's counts in full; with one add left, in the last week, with one
week in the spans or with no limit, the problem is as before. The exact tier draws no streaming
plan and the queue's rule no week plan, so the decision is the three weeks' set; the executor
holds it whole to that day, a claim that would clear in the next week included, and counts the
claims it would have placed. A held claim that is still the pick on that day lands on its clear
morning, as on main. The arm's key reaches the seat's problem (the one site it is read at), never
a mirror rival's. Whole seasons cross it with held slots, points, both waiver kinds and both
rules, continuous waivers, same-day adds, both formats, both tiers, the queue's rule, an arm
that executes its plan on plan floors of -1 and a split seat. A pair's record counts it, and its
trace says it."""

from __future__ import annotations

import contextlib
import io
import json
from collections import Counter
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from pickandroll.sim import cli as ss
from pickandroll.sim import counts as ct
from pickandroll.sim import opponents as op
from pickandroll.sim import policy
from pickandroll.sim import readers as reader
from pickandroll.sim import run as rn
from pickandroll.sim.engine import mv
from pickandroll.sim.lab import trace_view
from pickandroll.sim.shapes import TODAY, TOMORROW
from pickandroll.sim.state import Claim, Waiting, initial
from tests.sim import takein_matrix as tm
from tests.sim.sim_league import KNOBS, arm, make_data_dir, make_setup, of_format
from tests.sim.test_sim_screen_run import BASE, SMALL, small  # noqa: F401 - the league made small

DAY = timedelta(1)
#: The seat the arms sit in.
ME = 1


def setup_of(rule: str = TOMORROW, waivers: str = "none", **kw) -> object:
    """The made-up league of four, two adds a week, under the lineup ``rule`` and ``waivers``."""
    base = make_setup(teams=4, max_weekly_adds=kw.pop("adds", 2), **kw)
    if waivers != "none":
        base = replace(base, waivers=waivers, waiver_days=2)
    return replace(base, lineup_from=rule)


def built_on(setup, day, used: int, plan_ahead: bool, state=None, weeks_ahead: int = 4):
    s = replace(state or initial(setup), day=day, adds_used={ME: used})
    knobs = {**KNOBS, "plan_floor_cats": -1.0, "plan_floor_points": -1.0}
    return policy.problem_of(
        setup, s, ME, knobs, setup.projection, {}, {}, weeks_ahead, None, plan_ahead
    )


# --------------------------------------------------------------------------- the problem
@pytest.mark.parametrize("rule", [TOMORROW, TODAY])
def test_a_seat_whose_adds_are_spent_plans_from_the_next_week_by_hand(rule):
    """A Wednesday of week two, both adds used: the next week's adds count from its Tuesday (a
    move made Monday lands Tuesday) or, in a same-day league, its Monday. With the flag every
    candidate is effective then or later (a player on waivers who clears after it keeps his clear
    date); the limits are as without it, this week's zero and the next week's two; without the
    flag the problem is the one of before, and both carry the day as ``reset``."""
    setup = setup_of(rule, "priority")
    week, nxt = setup.calendar.weeks[1], setup.calendar.weeks[2]
    wednesday = week.start + 2 * DAY
    reset = nxt.start + (DAY if rule == TOMORROW else 0 * DAY)
    s = initial(setup)
    late, early, *_ = sorted(s.pool)
    waits = {late: Waiting(reset + 3 * DAY, 2), early: Waiting(wednesday + 2 * DAY, 2)}
    s = replace(s, waivers=waits)
    on = built_on(setup, wednesday, 2, True, s)
    off = built_on(setup, wednesday, 2, False, s)
    assert policy.reset_of(setup.calendar.ahead(wednesday, 4), on.problem.limits) == reset
    assert (on.reset, on.ahead, off.reset, off.ahead) == (reset, True, reset, False)
    first = wednesday + setup.lands_after
    for k, d in off.problem.effective.items():
        want = d if k in waits else first
        assert d == want, k
        assert on.problem.effective[k] == max(want, reset), k
    assert on.problem.effective[late] == reset + 3 * DAY
    assert on.problem.effective[early] == reset  # he clears this week, so waits for the reset
    assert [lim.adds for lim in on.problem.limits] == [0, 2, 2, 2]
    assert on.problem.limits == off.problem.limits
    assert on.problem.limits[1].start == reset
    assert replace(on.problem, effective=off.problem.effective) == off.problem


@pytest.mark.parametrize("rule", [TOMORROW, TODAY])
def test_with_one_add_left_or_no_next_week_the_problem_is_as_before(rule):
    """One add left; the season's last week with none; one week in the spans; a league with no
    limit: no reset, and the flag builds the problem without it."""
    setup = setup_of(rule, "priority")
    week = setup.calendar.weeks[1]
    last = setup.calendar.weeks[-1]
    unlimited = replace(setup, max_weekly_adds=None)
    cases = [
        (setup, week.start + 2 * DAY, 1, 4),
        (setup, last.start + 2 * DAY, 2, 4),
        (setup, week.start + 2 * DAY, 2, 1),
        (unlimited, week.start + 2 * DAY, 9, 4),
    ]
    for league, day, used, ahead in cases:
        on = built_on(league, day, used, True, weeks_ahead=ahead)
        off = built_on(league, day, used, False, weeks_ahead=ahead)
        assert on.reset is None and not on.ahead and on == off, (day, used, ahead)


def test_on_a_sunday_the_reset_is_the_next_week_s_and_the_last_day_still_has_its_games():
    """Live's #209 (a Sunday read once its games began) has no twin here: a day is simulated
    whole, so a Sunday still has its day. With its adds spent the seat plans from the next
    week, as on any other day of the week."""
    for rule in (TOMORROW, TODAY):
        setup = setup_of(rule)
        week, nxt = setup.calendar.weeks[1], setup.calendar.weeks[2]
        on = built_on(setup, week.end, 2, True)
        assert on.problem.horizons["week"][0].days == (week.end,)
        assert on.reset == nxt.start + setup.lands_after and on.ahead


# --------------------------------------------------------------------------- the tiers
def test_the_exact_tier_draws_no_streaming_plan_and_the_queue_s_rule_takes_the_set():
    """Planning ahead, the exact tier searches its set alone (one solve, no plan) and the queue's
    rule draws no week plan: its decision is the three weeks' set, as live's route draws neither
    (#526). A day with adds left draws them as before."""
    setup = setup_of(TOMORROW, adds=3)
    wednesday = setup.calendar.weeks[1].start + 2 * DAY
    on = built_on(setup, wednesday, 3, True)
    off = built_on(setup, wednesday, 3, False)
    assert policy.exact(off, policy.QUEUE_SET, True).solves == 2
    got = policy.exact(on, policy.QUEUE_SET, True)
    assert got.solves == 1 and got.plan == ()
    assert got == policy.exact(on, policy.QUEUE_SET, False)
    led = policy.queue_rule(on)
    assert led == policy.exact(on, policy.QUEUE_SET, False) and not led.plan_leads
    assert all(on.problem.effective[m.add] >= on.reset for m in got.moves)
    room = built_on(setup, wednesday, 1, True)
    assert not room.ahead and policy.queue_rule(room).solves >= 3


def test_a_decision_says_its_reset_and_a_held_one_gathers_nothing():
    """``decide`` carries the problem's reset on either side and ``ahead`` on the flag's; a held
    decision gathers nothing for the executor or for the names. The ranking tier, which stops on
    this week's zero, decides nothing either way."""
    setup = setup_of(TOMORROW, adds=3)
    wednesday = setup.calendar.weeks[1].start + 2 * DAY
    on = built_on(setup, wednesday, 3, True)
    off = built_on(setup, wednesday, 3, False)
    for tier in ("exact", "surrogate"):
        a = policy.decide(on, tier, fields=policy.Fields(surrogate_days=tuple(range(7))))
        b = policy.decide(off, tier, fields=policy.Fields(surrogate_days=tuple(range(7))))
        assert (a.reset, a.ahead, b.reset, b.ahead) == (on.reset, True, off.reset, False)
        assert a.moves, tier
        assert policy.gathered(a, True, lambda _: wednesday) == ([], [])
    for built in (on, off):
        r = policy.decide(built, "ranking")
        assert r.moves == () and r.reset == built.reset


def test_planned_ahead_the_names_are_made_with_nothing_queued(monkeypatch):
    """The site of ``decide``'s names (``policy.named`` on a decision planned ahead): a held
    player told back today, six active spots full, the week's adds spent. The tier's decision
    (fixed here) drops the player the names made with nothing queued would send, and is named
    as a tier names it, with its move made. Planned ahead, the executor queues nothing, so
    ``decide`` makes the names again with nothing made; without the flag the tier's stand."""
    from tests.sim.test_sim_queue import held_back

    setup = make_setup(weeks=4, max_weekly_adds=2, held_slots=("IL",))
    wednesday = setup.calendar.weeks[1].start + 2 * DAY
    state, status, returns, back, _ = held_back(setup, (wednesday - setup.start).days)
    state = replace(state, adds_used={ME: 2})
    knobs = dict(KNOBS)

    def built(plan_ahead: bool):
        return policy.problem_of(
            setup, state, ME, knobs, setup.projection, status, returns, 4, None, plan_ahead
        )

    on, off = built(True), built(False)
    assert on.ahead and back in [k for k, *_ in on.problem.held]
    ((_, plain),) = policy.sends_of(on.problem, ())
    move = mv.Move(min(state.pool), plain)
    made = policy.sends_of(on.problem, [move])
    assert made != ((back, plain),)
    monkeypatch.setattr(
        policy, "_decide", lambda b, *_: policy.named(b.problem, policy.Decision((move,)))
    )
    assert policy.decide(on, "exact").sends == ((back, plain),)
    assert policy.decide(off, "exact").sends == made


# --------------------------------------------------------------------------- the executor
def held_day(waivers: str, rule: str = TOMORROW):
    """A Wednesday of week two, team 1 at its limit, deciding a free agent's swap and a claim on
    a player who clears the next week's Thursday: the setup, the state, the decision."""
    setup = setup_of(rule, waivers)
    week, nxt = setup.calendar.weeks[1], setup.calendar.weeks[2]
    wednesday = week.start + 2 * DAY
    s = initial(setup)
    free, x = sorted(s.pool)[:2]
    roster = [k for k, _ in setup.rosters[ME]]
    s = replace(s, day=wednesday, adds_used={ME: 2}, waivers={x: Waiting(nxt.start + 3 * DAY, 2)})
    moves = (mv.Move(free, roster[-1]), mv.Move(x, roster[-2]))
    basis = policy.Basis(policy.LIVE, (2.0, 1.0)) if waivers == "faab" else None
    return setup, s, policy.Decision(moves, basis=basis, reset=nxt.start + DAY, ahead=True)


@pytest.mark.parametrize("waivers", ["priority", "faab"])
def test_the_executor_holds_a_decision_planned_ahead_and_counts_the_claims_it_held(waivers):
    """Unheld, the queue refuses the free agent (this week's adds) and places the claim, charged
    to the next week. Held, it queues nothing, says why for each move, keeps the fortnight's
    gains as the unheld queue does, and counts the one claim it would have placed."""
    setup, s, d = held_day(waivers)
    spots = setup.spots()
    why: list = []
    plain = policy.queue(s, ME, replace(d, ahead=False), 1, 2, False, spots, setup, why)
    assert why == [(d.moves[0], policy.WEEK_ADDS)]
    (claim,) = plain.claims[ME]
    assert claim.move == d.moves[1] and claim.week == 3
    why = []
    held = policy.queue(s, ME, d, 1, 2, False, spots, setup, why)
    assert why == [(m, policy.FOR_RESET) for m in d.moves]
    assert held.claims.get(ME, ()) == () and held.pending[ME] == () and held.pending_held[ME] == ()
    assert held.claim_counts[ME] == {policy.HELD_AHEAD: 1}
    assert (held.recent, held.recent_by) == (plain.recent, plain.recent_by)
    if waivers == "faab":
        assert held.recent[ME] == ((s.day, 2.0), (s.day, 1.0))


@pytest.mark.parametrize("waivers", ["none", "priority", "faab"])
@pytest.mark.parametrize("rule", [TOMORROW, TODAY])
def test_on_a_spent_day_the_unheld_queue_keeps_no_free_agent_and_no_held_slot_move(waivers, rule):
    """Why the held day's empty queue of free agents and of held-slot moves is the one the
    unheld queue writes on such a day (the review's breaks of ``held_ahead``'s two lines, which
    cannot change a state while this holds). The problem says the week's adds are spent when
    the adds made reach the limit (``problem_of``'s limits); the queue checks a free agent
    against the same adds made, with the claims in flight and the free agents kept today added,
    so it keeps none, and it queues a held-slot move only beside a kept add that needs a spot.
    The same decision with an add left queues both: the add into an open spot and the held-slot
    move the engine paired with it. The morning lands and clears every team's queue
    (``policy.land``), so a held day writes the team's entries as the unheld queue does."""
    setup = setup_of(rule, waivers, held_slots=("IL",))
    s = initial(setup)
    free = min(s.pool)
    roster = [k for k, _ in setup.rosters[ME]]
    wednesday = setup.calendar.weeks[1].start + 2 * DAY
    d = policy.Decision((mv.Move(free, None),), held=((roster[0], "IL"),))
    spots = len(s.active(ME))  # every active spot taken, so the add needs the held-slot move
    room = policy.queue(
        replace(s, day=wednesday, adds_used={ME: 1}), ME, d, 2, 2, False, spots, setup
    )
    assert room.pending[ME] == (mv.Move(free, None),) and room.pending_held[ME] == d.held
    spent = replace(s, day=wednesday, adds_used={ME: 2})
    tried = policy.queue(spent, ME, d, 2, 2, False, spots, setup)
    assert tried.pending[ME] == () and tried.pending_held[ME] == ()
    nxt = setup.calendar.weeks[2]
    held = policy.queue(
        spent, ME, replace(d, reset=nxt.start, ahead=True), 2, 2, False, spots, setup
    )
    assert (held.pending, held.pending_held) == (tried.pending, tried.pending_held)


@pytest.mark.parametrize("waivers", ["priority", "faab"])
def test_a_claim_standing_from_an_earlier_day_stays_and_only_today_s_are_counted_held(waivers):
    """A claim placed on an earlier day, still waiting for its clear date, stands on the held
    day as on main's (the executor holds only what the seat decided today); the count of claims
    held is today's alone."""
    setup, s, d = held_day(waivers)
    nxt = setup.calendar.weeks[2]
    y = sorted(s.pool)[2]
    roster = [k for k, _ in setup.rosters[ME]]
    standing = Claim(mv.Move(y, roster[-3]), s.day - DAY, nxt.start + 2 * DAY, nxt.number)
    waits = {**s.waivers, y: Waiting(nxt.start + 2 * DAY, 2)}
    s = replace(s, waivers=waits, claims={ME: (standing,)})
    spots = setup.spots()
    plain = policy.queue(s, ME, replace(d, ahead=False), 1, 2, False, spots, setup)
    assert plain.claims[ME][0] == standing and len(plain.claims[ME]) == 2
    held = policy.queue(s, ME, d, 1, 2, False, spots, setup)
    assert held.claims[ME] == (standing,)
    assert held.claim_counts[ME] == {policy.HELD_AHEAD: 1}


def test_a_held_day_keeps_the_names_its_decision_made_as_the_unheld_queue_does():
    """Who leaves when a held player comes back (``Decision.sends``, made with nothing queued on
    a held day) is kept for the morning, as the unheld queue keeps it; a day whose decision
    names nobody leaves no name of the team's from before, and another team's stands."""
    setup, s, d = held_day("priority")
    roster = [k for k, _ in setup.rosters[ME]]
    names = ((roster[0], roster[1]),)
    spots = setup.spots()
    held = policy.queue(s, ME, replace(d, sends=names), 1, 2, False, spots, setup)
    plain = policy.queue(s, ME, replace(d, ahead=False, sends=names), 1, 2, False, spots, setup)
    assert held.sends[ME] == names and held.sends == plain.sends
    other = ((roster[2], roster[3]),)
    stale = replace(s, sends={ME: names, 2: other})
    none = policy.queue(stale, ME, d, 1, 2, False, spots, setup)
    assert ME not in none.sends and none.sends[2] == other


@pytest.mark.parametrize("waivers", ["priority", "faab"])
def test_a_churn_claim_held_to_the_reset_day_sends_no_held_player_away(waivers):
    """A churn (#221: a claim whose drop is a held player, who leaves on his own the morning
    after it is placed) on a player who clears in the next week: main places it on the spent
    day, charged to the next week, and its held player leaves the next morning. Held, nothing
    is placed and nobody leaves; the claim is counted held."""
    setup = setup_of(TOMORROW, waivers, held_slots=("IL",))
    week, nxt = setup.calendar.weeks[1], setup.calendar.weeks[2]
    s = initial(setup)
    x = min(s.pool)
    *rest, (hurt, _) = s.rosters[ME]
    s = replace(
        s,
        day=week.start + 2 * DAY,
        adds_used={ME: 2},
        rosters={**s.rosters, ME: (*rest, (hurt, "IL"))},
        waivers={x: Waiting(nxt.start + 3 * DAY, 2)},
    )
    d = policy.Decision((mv.Move(x, hurt),), reset=nxt.start + DAY, ahead=True)
    spots = setup.spots()
    plain = policy.queue(s, ME, replace(d, ahead=False), 1, 2, False, spots, setup)
    (claim,) = plain.claims[ME]
    assert claim.churn and claim.week == nxt.number and plain.pending_drops[ME] == (hurt,)
    held = policy.queue(s, ME, d, 1, 2, False, spots, setup)
    assert held.pending_drops[ME] == () and held.claims.get(ME, ()) == ()
    assert held.claim_counts[ME] == {policy.HELD_AHEAD: 1}


def test_in_a_league_without_waivers_the_held_day_queues_nothing_and_counts_no_claim():
    setup, s, d = held_day("none")
    held = policy.queue(s, ME, d, 1, 2, False, setup.spots(), setup)
    assert held.pending[ME] == () and held.claim_counts == {}


@pytest.mark.parametrize("waivers", ["priority", "faab"])
@pytest.mark.parametrize("rule", [TOMORROW, TODAY])
def test_a_held_claim_still_the_pick_on_the_reset_day_clears_on_the_same_morning(waivers, rule):
    """Days lost: none. Main places the claim on the Wednesday, charged to the next week, and it
    is decided on his clear morning, that week's Thursday. Held, the seat decides again on the
    reset day (the next week's Monday, its adds new); the same move placed then is a claim
    decided on the same Thursday."""
    setup, s, d = held_day(waivers, rule)
    spots = setup.spots()
    main = policy.queue(s, ME, replace(d, ahead=False), 2, 2, False, spots, setup)
    (early,) = main.claims[ME]
    monday = setup.calendar.weeks[2].start
    fresh = replace(s, day=monday, adds_used={})
    later = policy.queue(fresh, ME, replace(d, ahead=False), 2, 2, False, spots, setup)
    (claim,) = later.claims[ME]
    assert claim.move == early.move and claim.clears == early.clears == monday + 3 * DAY
    assert claim.placed == monday and early.placed == s.day


@pytest.mark.parametrize("waivers", ["priority", "faab"])
def test_a_claim_that_would_clear_on_the_reset_morning_is_a_free_agent_s_add_that_day(waivers):
    """In a same-day league a claim that clears on the next week's Monday is that week's, so main
    places it on the spent Sunday and it is decided that Monday morning. Held, he clears that
    morning with no claim of the seat's and is on the wire: the seat's add of him that day is a
    free agent's, landing that day, as the claim would have, unless a rival's claim took him
    that morning (the README's limits)."""
    setup = setup_of(TODAY, waivers)
    week, nxt = setup.calendar.weeks[1], setup.calendar.weeks[2]
    s = initial(setup)
    x = min(s.pool)
    drop = setup.rosters[ME][-1][0]
    s = replace(s, day=week.end, adds_used={ME: 2}, waivers={x: Waiting(nxt.start, 2)})
    d = policy.Decision((mv.Move(x, drop),), reset=nxt.start, ahead=True)
    spots = setup.spots()
    main = policy.queue(s, ME, replace(d, ahead=False), 1, 2, False, spots, setup)
    assert [(c.clears, c.week) for c in main.claims[ME]] == [(nxt.start, nxt.number)]
    held = policy.queue(s, ME, d, 1, 2, False, spots, setup)
    assert held.claims.get(ME, ()) == () and held.claim_counts[ME] == {policy.HELD_AHEAD: 1}
    monday = replace(held, day=nxt.start, adds_used={}, waivers={})
    added = policy.queue(monday, ME, replace(d, ahead=False), 1, 2, False, spots, setup)
    assert added.pending[ME] == (mv.Move(x, drop),) and added.claims.get(ME, ()) == ()
    assert setup.lands_after == 0 * DAY


# --------------------------------------------------------------------------- the arm's key
def test_the_arm_key_is_true_or_false_and_read_by_the_tiers_that_plan():
    spec = {"name": "P", "tier": "exact", "knobs": KNOBS}
    assert rn.arm_of(spec).plan_ahead is False
    assert rn.arm_of({**spec, "plan_ahead": False}) == rn.arm_of(spec)
    on = rn.arm_of({**spec, "plan_ahead": True})
    assert on.plan_ahead and on.seat().plan_ahead and not rn.arm_of(spec).seat().plan_ahead
    assert rn.arm_of({**spec, "tier": "surrogate", "plan_ahead": True}).plan_ahead
    for bad, words in (
        ({"plan_ahead": "yes"}, "plan_ahead 'yes': true or false"),
        ({"plan_ahead": 1}, "plan_ahead 1: true or false"),
        ({"tier": "ranking", "plan_ahead": True}, "the ranking tier decides nothing"),
        ({"tier": "static", "plan_ahead": True}, "a static seat makes nothing"),
    ):
        with pytest.raises(ValueError, match=words):
            rn.arm_of({**spec, **bad})
    # an arm that names it false is the arm that names nothing: same payload, same seat
    assert rn.arm_of({**spec, "tier": "ranking", "plan_ahead": False}).plan_ahead is False
    assert on.season_payload() == {"plan_ahead": True}
    assert rn.arm_of({**spec, "plan_ahead": False}).season_payload() == {}
    # two arms apart in it are not one seat, and a run of one counts it on both arms' seats
    off = rn.arm_of(spec)
    # a knob the arm does not read makes two arms one seat; the key keeps them two
    unread = rn.arm_of({**spec, "knobs": {**KNOBS, "three_weight": 0.5}})
    assert rn.same_seat(off, unread, [policy.Shape()]) == [
        "three_weight (the arm does not execute queue; read by the exact tier executing queue)"
    ]
    assert rn.same_seat(off, replace(unread, plan_ahead=True), [policy.Shape()]) is None
    assert rn.counted_of([off, on]) == ("plan_ahead",) and rn.counted_of([off, off]) == ()
    assert rn._counted([off, on], {1: off}) == {1: ("plan_ahead",)}
    assert repr(off.seat()) != repr(on.seat())


def test_the_key_reaches_the_seat_s_problem_and_never_a_mirror_rival_s():
    """The one site it is read at: a seat of the flag plans ahead on the spent Wednesday and one
    without it does not; the mirror rival of an arm with it never does."""
    setup = setup_of(TOMORROW, adds=3)
    wednesday = setup.calendar.weeks[1].start + 2 * DAY
    s = replace(initial(setup), day=wednesday, adds_used={ME: 3, 2: 3})
    a = replace(arm("P", "exact", "mirror"), plan_ahead=True)
    g = None
    got = a.seat().decide(setup, s, ME, setup.projection, {}, {}, g)
    assert got.ahead and got.reset == setup.calendar.weeks[2].start + DAY
    plain = replace(a, plan_ahead=False).seat().decide(setup, s, ME, setup.projection, {}, {}, g)
    assert not plain.ahead and plain.reset == got.reset
    mirror = op.of(a.opponents, a.knobs, setup.market_rate, a.fields, a.bid)
    rival = mirror.decide(setup, s, 2, setup.projection, {}, {}, g)
    assert not rival.ahead and rival.reset == got.reset


# --------------------------------------------------------------------------- whole seasons
#: The arms the seasons cross: both tiers, the queue's rule and an arm that executes its plan
#: on plan floors of -1 (the take-in matrix's), each planning ahead, on mirror rivals.
ARMS = {k: replace(a, plan_ahead=True) for k, a in tm.arms().items()}
#: Each league a season is played in, at one add a week so the adds are spent mid-week: the
#: take-in matrix's (a one-win league, held slots, points, waivers by priority and by FAAB,
#: continuous waivers, every category, same-day adds), and a same-day league with waivers.
LEAGUES = {
    **tm.LEAGUES,
    "same_day_priority": lambda: replace(tm._base(), waivers="priority", waiver_days=2, lineup_from=TODAY),
}  # fmt: skip


def season_of(setup, a: rn.Arm) -> tuple[rn.VariantResult, list[rn.DayRecord]]:
    setup = replace(setup, max_weekly_adds=1)
    w = tm.replay_of(setup, 2, 0)
    variant = {**rn.opponents_of(setup, a, ME), ME: a.seat()}
    counted = [rn._counted([a], {ME: a})]
    got: list[rn.DayRecord] = []
    (res,) = rn.simulate(setup, w, [variant], [a.execute_plan], on_day=got.append, counted=counted)
    return res, got


@pytest.mark.parametrize("name", list(ARMS))
@pytest.mark.parametrize("league", list(LEAGUES))
def test_a_season_that_plans_ahead_plays_clean_in_every_kind_of_league(league, name):
    """The audit finds nothing; the seat planned ahead on some day; on each such day it queued
    nothing and placed no claim, its decision drew no plan, every move it decided is dated from
    the reset, its names were made with nothing queued, and the counts say so; no rival planned
    ahead."""
    a = ARMS[name]
    setup = replace(LEAGUES[league](), max_weekly_adds=1)
    res, days = season_of(setup, a)
    assert res.breaches == (), (league, name)
    ahead = [r for r in days if r.decisions.get(ME) is not None and r.decisions[ME].ahead]
    assert ahead, (league, name)
    for r in days:
        assert not any(d.ahead for t, d in r.decisions.items() if t != ME)
    for r in ahead:
        d = r.decisions[ME]
        assert r.queued.get(ME, ()) == () and r.claims.get(ME, ()) == ()
        assert d.plan == () and not d.plan_leads
        built = policy.problem_of(
            setup, replace(r.state, day=r.day), ME, a.knobs, r.beliefs, r.status, r.returns,
            a.fields.weeks_ahead, None, True,
        )  # fmt: skip
        assert built.ahead and built.reset == d.reset
        assert min(built.problem.effective.values()) >= d.reset
        if not setup.same_day:  # the state of the record is the one the seat decided on
            assert all(built.problem.effective[m.add] >= d.reset for m in d.moves)
            assert d.sends == (policy.sends_of(built.problem, ()) if built.problem.held else ())
    row = res.counts[ME]
    assert row["ahead_days"] == row["ahead_spent_days"] == len(ahead)
    assert row["ahead_claims_placed"] == 0


@pytest.mark.parametrize("h2h", ["one_win", "each_category"])
def test_a_points_or_held_season_planned_ahead_in_either_format_plays_clean(h2h):
    for league in ("held", "points"):
        setup = of_format(LEAGUES[league](), h2h) if league == "held" else LEAGUES[league]()
        res, _ = season_of(setup, ARMS["queue"])
        assert res.breaches == () and res.counts[ME]["ahead_days"] >= 1, (league, h2h)


def test_a_split_seat_plans_ahead_on_its_own_table():
    """The split test's season (``takein_matrix.split_season``'s), the seat on a ``yahoo`` table
    of its own, planning ahead at one add a week: it plays clean and plans ahead."""
    from tests.sim.test_no_peek import recorded
    from tests.sim.test_sim_split import SOURCES, second_of, world_of

    setup, lines = recorded()
    setup = replace(setup, max_weekly_adds=1)
    first = {k: {s: v * 1.1 for s, v in r.items()} for k, r in setup.projection.items()}
    a = replace(arm("Y", "exact", "mirror"), plan_ahead=True)
    a = replace(a, knobs={**a.knobs, "system": "yahoo", "blend": None})
    arms_ = ss.believing({"Y": a}, SOURCES)
    w = world_of(setup, lines, first, second_of(first), arms_)
    variant = {**rn.opponents_of(setup, arms_["Y"], ME), ME: arms_["Y"].seat()}
    got: list[rn.DayRecord] = []
    counted = [rn._counted([arms_["Y"]], {ME: arms_["Y"]})]
    (res,) = rn.simulate(setup, w, [variant], on_day=got.append, counted=counted)
    assert res.breaches == ()
    assert arms_["Y"].seat().plan_ahead and res.counts[ME]["ahead_days"] >= 1


def test_the_arm_without_the_flag_counts_its_spent_days_and_the_claims_it_placed_on_them():
    """Two variants of one season, by priority: the flag off and on. Off, the seat's spent days
    are counted with the claims it placed on them and none planned ahead or held; on, its days
    planned ahead are its spent days and it placed no claim on them."""
    setup = replace(LEAGUES["priority"](), max_weekly_adds=1)
    on = ARMS["exact"]
    off = replace(on, plan_ahead=False)
    w = tm.replay_of(setup, 2, 0)
    variants = [{**rn.opponents_of(setup, x, ME), ME: x.seat()} for x in (off, on)]
    counted = [rn._counted([off, on], {ME: x}) for x in (off, on)]
    ra, rb = rn.simulate(setup, w, variants, counted=counted)
    a, b = ra.counts[ME], rb.counts[ME]
    assert a["ahead_spent_days"] >= 1 and a["ahead_days"] == a["ahead_claims_held"] == 0
    assert b["ahead_days"] == b["ahead_spent_days"] >= 1 and b["ahead_claims_placed"] == 0
    assert set(ct.SEASON["plan_ahead"]) <= set(a) and "ahead_days" in ct.APART_BY_CONSTRUCTION
    assert "ahead_days" not in ra.counts[2]  # never a rival's


def test_the_tally_counts_the_claims_placed_on_a_spent_day_and_those_held():
    """The made-up seasons place no claim on a spent day (a claim then is on a player who clears
    in the next week), so the tally is held by hand: a spent day not planned ahead counts the
    claims placed that day and not the ones placed before; a day planned ahead counts as one;
    a day with adds left counts nothing; the claims held are the executor's count; a seat not
    counted has none."""
    setup = setup_of(TOMORROW, "priority")
    s = initial(setup)
    day = setup.calendar.weeks[1].start + 2 * DAY
    a, b, c = sorted(s.pool)[:3]
    drop = setup.rosters[ME][-1][0]
    claims = tuple(
        Claim(mv.Move(k, drop), placed, day + 6 * DAY, 3)
        for k, placed in ((a, day), (b, day), (c, day - DAY))
    )
    s = replace(s, day=day, claims={ME: claims, 2: claims})
    tally = ct.Tally(setup, counted={ME: ("plan_ahead",)})
    reset = setup.calendar.weeks[2].start + DAY
    for team in (ME, 2):
        tally.planned(team, policy.Decision((), reset=reset), s)
        tally.planned(team, policy.Decision((), reset=reset, ahead=True), s)
        tally.planned(team, policy.Decision(()), s)
    rows = tally.rows(replace(s, claim_counts={ME: {policy.HELD_AHEAD: 3}}))
    got = {k: rows[ME][k] for k in ct.SEASON["plan_ahead"]}
    assert got == {
        "ahead_spent_days": 2.0,
        "ahead_days": 1.0,
        "ahead_claims_placed": 2.0,
        "ahead_claims_held": 3.0,
    }
    assert not set(ct.SEASON["plan_ahead"]) & set(rows[2])


# --------------------------------------------------------------------------- a pair's record
@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120 and a made-up frozen fit; the screen tests' base
    arm, and the same arm planning ahead."""
    folder = make_data_dir(tmp_path_factory.mktemp("ahead"), wire=120)
    fit = folder / "sim" / "fit" / "2026-01-01"
    fit.mkdir(parents=True)
    made_up = {"hold_out": 2025, "parameters": {"refresh_defaults": {"lag": 1}}}
    (fit / "fit.json").write_text(json.dumps(made_up))
    (folder / "A.json").write_text(json.dumps({**BASE, "name": "A"}))
    (folder / "B.json").write_text(json.dumps({**BASE, "name": "B", "plan_ahead": True}))
    return folder


def command(data: Path, *argv: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(["--data", str(data), "--rooms", "0", *argv])
    return code, buf.getvalue()


#: The world both commands play: the small league, one add a week, by priority, same-day adds.
WORLD = ("--seasons", "2024", "--seed", "5", "--held", "IL=1", "--waivers", "priority",
         "--waiver-days", "2", "--lineup-from", "today", "--league", "adds=1")  # fmt: skip


def test_a_pair_planning_ahead_on_one_side_records_and_traces_it(data):
    """A replay pair, arm B planning ahead: the run says so before any path, the record names it
    in B's fields alone, its counts carry the four on both arms (B's days planned ahead, A's
    none, A's claims placed on its spent days, B's none), and a trace of a path says on which
    days B planned ahead, which the lab's view says in words."""
    arms = ("--arms", str(data / "A.json"), str(data / "B.json"))
    code, out = command(data, "replay", *arms, *WORLD, "--paths", "4", "--workers", "1")
    assert code == 0, out
    assert "plan ahead, arm B (B): when its week's adds are spent" in out
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    p = json.loads(Path(line.removeprefix("written: ")).read_text())
    assert p["replay_version"] == ss.REPLAY_VERSION == 26
    assert p["fields"]["b"]["plan_ahead"] is True and "plan_ahead" not in p["fields"]["a"]
    assert p["specs"]["b"]["plan_ahead"] is True
    counts = p["counts"]["by_season"]["2024"]["prior"]
    for k in ct.SEASON["plan_ahead"]:
        assert k in p["counts"]["note"] and k in counts["a"] and k in counts["b"], k
        assert k not in counts["rivals"], k
    assert counts["b"]["ahead_days"]["mean"] > 0 and counts["a"]["ahead_days"]["mean"] == 0
    assert counts["a"]["ahead_spent_days"]["mean"] > 0
    assert (
        counts["b"]["ahead_claims_placed"]["mean"] == counts["a"]["ahead_claims_held"]["mean"] == 0
    )
    code, out = command(data, "trace", *arms, *WORLD, "--path", "0")
    assert code == 0, out
    (name,) = [t.stem for t in (data / reader.TRACES_DIR).glob("*.json")]
    got = reader.read_trace(data, name)
    days = got["arms"]["b"]["days"]
    ahead = [x for x in days if x["decision"].get("ahead")]
    assert ahead and not any(x["decision"].get("ahead") for x in got["arms"]["a"]["days"])
    for x in ahead:
        assert x["decision"]["queued"] == [] and x["decision"]["claims"] == []
        reasons = Counter(why for *_, why in x["decision"]["unqueued"])
        assert set(reasons) <= {policy.FOR_RESET}
    v = trace_view.view(name, got)
    words = [w for d in v["days"] for w in json.dumps(d).split('"') if "held to that day" in w]
    assert words


def test_a_pair_without_the_flag_records_nothing_new(data):
    """Rule 1 for the record: a pair of arms that name no plan_ahead carries none of its keys,
    counts or lines, and the version alone moved."""
    arms = ("--arms", str(data / "A.json"), str(data / "A.json"))
    code, out = command(data, "replay", *arms, *WORLD, "--paths", "2", "--workers", "1")
    assert code == 0, out
    assert "plan ahead" not in out
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    p = json.loads(Path(line.removeprefix("written: ")).read_text())
    assert p["replay_version"] == 26 and p["replay_version_why"].startswith("26: the plan ahead")
    text = json.dumps({k: v for k, v in p.items() if k != "replay_version_why"})
    assert "plan_ahead" not in text and "ahead_" not in text
