"""Rivals that use held slots (#172, PR rivals): a market rival whose ``opponents`` block names
``held`` moves an active player heard out for a week or more to an open held slot and adds its
pick in his place, with no drop, on a day it draws a move. The executor makes the held move with
the add as it makes a seat's, a claim's only if won, and the morning he is back over the spots
the rule for a seat that names none sends away the least valuable. Off by default.

Made-up leagues, fixed seeds. A market rival weighs nothing, so a test of its decision names no
format; the seasons run in both head-to-head formats (the format PR's Rule 4), in points, without
waivers, by priority, by FAAB under either waiver rule (the assumed bid and the book), in a
same-day league and with a split seat (the standing list of a new league rule)."""

from __future__ import annotations

import contextlib
import io
import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from pickandroll.season import moves as mv
from pickandroll.sim import cli as ss
from pickandroll.sim import opponents as op
from pickandroll.sim import policy
from pickandroll.sim import run as rn
from pickandroll.sim.engine import EACH_CATEGORY, ONE_WIN, wk
from pickandroll.sim.shapes import BOOK, CONTINUOUS, TODAY
from pickandroll.sim.state import LOST, WON, Claim, Waiting, initial
from tests.sim.sim_league import (
    KNOBS,
    arm,
    make_data_dir,
    make_setup,
    of_format,
    recorded_lines,
)
from tests.sim.takein_matrix import _points
from tests.sim.test_sim_continuous import morning, spots_of
from tests.sim.test_sim_rivals import PRICES

FORMATS = (ONE_WIN, EACH_CATEGORY)
OUT = sorted(wk.OUT_ALL | wk.OUT_THIS_WEEK)
DAY = timedelta(1)
HOLDS = op.Market(1.0, held=True)
PLAIN = op.Market(1.0)


def decide(strategy, setup, state, team=2, status=None, returns=None, g=None, beliefs=None):
    return strategy.decide(
        setup,
        state,
        team,
        setup.projection if beliefs is None else beliefs,
        status or {},
        returns or {},
        g if g is not None else np.random.default_rng(0),
    )


def after(g) -> float:
    """The generator's next draw: two generators that drew alike so far give the same."""
    return float(g.random())


def full(slots=("IL",), **kw):
    """Four seats of six drafted players on six active slots, so a held player's place must be
    freed for an add with no drop, and ``slots`` held slots after the bench."""
    setup = make_setup(spots=6, held_slots=slots, **kw)
    return setup, initial(setup)


def best_free(setup, s, view=None, status=None):
    view = setup.market if view is None else view
    pool = [k for k in s.pool if (status or {}).get(k) not in op.OUT]
    return max(pool, key=lambda k: (view[k], -k))


# --------------------------------------------------------------------------- the key
def test_held_is_read_and_a_wrong_one_is_refused_by_name():
    named = {"kind": "market", "rate": 0.3, "view": "season", "among": 3, "held": True}
    op.check_spec(named)
    assert op.of(named, KNOBS, 0.1) == op.Market(0.3, op.SEASON, 3, held=True)
    assert op.of({"kind": "market", "held": False}, KNOBS, 0.1) == op.Market(0.1) == PLAIN.__class__(0.1)  # fmt: skip
    assert op.SPEC_KEYS == ("kind", "rate", "view", "among", "held")
    assert op.MARKET_KEYS == ("view", "among", "held")
    for spec, words in (
        ({"kind": "market", "held": "yes"}, "opponents held 'yes': true or false"),
        ({"kind": "market", "held": 1}, "opponents held 1: true or false"),
        ({"kind": "market", "held": None}, "opponents held None: true or false"),
        ({"kind": "static", "held": True}, "opponents key 'held' is a market rival's: kind static"),
        (
            {"kind": "mirror", "held": False},
            "opponents key 'held' is a market rival's: kind mirror",
        ),
    ):
        with pytest.raises(ValueError, match="^" + words):
            op.check_spec(spec)
        body = {"name": "A", "tier": "ranking", "knobs": KNOBS, "opponents": spec}
        with pytest.raises(ValueError, match="opponents"):
            rn.arm_of(body)
    a = rn.arm_of({"name": "A", "tier": "ranking", "knobs": KNOBS, "opponents": named})
    assert a.opponents == named


# --------------------------------------------------------------------------- the decision
def test_a_player_out_a_week_or_more_goes_to_an_open_slot_and_the_pick_takes_his_place():
    setup, s = full()
    k = s.active(2)[0]
    for back in (s.day + 7 * DAY, s.day + 30 * DAY, None):
        returns = {} if back is None else {k: back}
        d = decide(HOLDS, setup, s, status={k: "O"}, returns=returns)
        assert d.moves == (mv.Move(best_free(setup, s), None),), back
        assert d.held == ((k, "IL"),) and d.source == "market" and d.basis is None
    # The held move draws nothing more than a swap's day: the rate's draw alone (among 1).
    g = np.random.default_rng(3)
    decide(HOLDS, setup, s, status={k: "O"}, returns={k: s.day + 9 * DAY}, g=g)
    ref = np.random.default_rng(3)
    ref.random()
    assert after(g) == after(ref)
    # No draw of the rate, no move, held or not.
    assert decide(op.Market(0.0, held=True), setup, s, status={k: "O"}) == policy.NONE


@pytest.mark.parametrize(
    "case", ["short", "gtd", "inj", "no slot", "slot taken", "nobody out", "promised"]
)
def test_otherwise_it_decides_as_without_the_key_draw_for_draw(case):
    """Each case where no player is to be held: told back in under a week, a status the slot does
    not take (``GTD``; ``INJ`` in an ``IL`` slot), a league with no held slot, the one slot
    taken, nobody heard out, the only one out the drop of a claim the team has open."""
    setup, s = full(slots=() if case == "no slot" else ("IL",))
    k, other = s.active(2)[:2]
    status = {k: {"gtd": "GTD", "inj": "INJ"}.get(case, "O")}
    returns = {k: s.day + (6 if case == "short" else 10) * DAY}
    if case == "nobody out":
        status = {}
    if case == "slot taken":
        rosters = dict(s.rosters)
        rosters[2] = tuple((p, "IL" if p == other else slot) for p, slot in s.rosters[2])
        s = replace(s, rosters=rosters)
    if case == "promised":
        add = min(s.pool)
        s = replace(s, claims={2: (Claim(mv.Move(add, k), s.day, s.day + DAY, 1),)})
    for seed in range(8):
        g1, g2 = np.random.default_rng(seed), np.random.default_rng(seed)
        held = decide(op.Market(0.7, among=3, held=True), setup, s, status=status, returns=returns, g=g1)  # fmt: skip
        plain = decide(op.Market(0.7, among=3), setup, s, status=status, returns=returns, g=g2)
        assert held == plain and not held.held, (case, seed)
        assert after(g1) == after(g2)


def test_a_slot_takes_the_statuses_the_engine_says_and_the_first_slot_that_takes_him_goes():
    setup, s = full(slots=("IL", "IL+"))
    k = s.active(2)[0]
    later = {k: s.day + 10 * DAY}
    assert decide(HOLDS, setup, s, status={k: "O"}, returns=later).held == ((k, "IL"),)
    assert decide(HOLDS, setup, s, status={k: "INJ"}, returns=later).held == ((k, "IL+"),)
    assert decide(HOLDS, setup, s, status={k: "OFS"}, returns=later).held == ((k, "IL"),)
    assert decide(HOLDS, setup, s, status={k: "GTD"}, returns=later).held == ((k, "IL+"),)
    assert not decide(HOLDS, setup, s, status={k: "SUSP"}, returns=later).held
    na_setup, na = full(slots=("NA",))
    assert decide(HOLDS, na_setup, na, status={k: "NA"}).held == ((k, "NA"),)


def test_of_several_the_one_told_back_latest_goes_then_the_lower_id():
    setup, s = full()
    a, b, c = sorted(s.active(2))[:3]
    status = dict.fromkeys((a, b, c), "O")
    soon, late = s.day + 9 * DAY, s.day + 20 * DAY
    assert decide(HOLDS, setup, s, status=status, returns={a: soon, b: late, c: soon}).held == ((b, "IL"),)  # fmt: skip
    assert decide(HOLDS, setup, s, status=status, returns={a: soon, b: late}).held == ((c, "IL"),)  # fmt: skip
    assert decide(HOLDS, setup, s, status=status, returns={}).held == ((a, "IL"),)
    assert decide(HOLDS, setup, s, status=status, returns={a: late, b: late, c: late}).held == ((a, "IL"),)  # fmt: skip


def test_a_slot_is_never_promised_twice():
    """A held move an open claim carries (made if won) or one queued for tomorrow takes its slot
    and its player: with one slot nothing more is held; with two the next player goes."""
    for slots in (("IL",), ("IL", "IL")):
        setup, s = full(slots=slots)
        a, b = sorted(s.active(2))[:2]
        status, returns = {a: "O", b: "O"}, {a: s.day + 9 * DAY, b: s.day + 20 * DAY}
        add = min(s.pool)
        carried = replace(s, claims={2: (Claim(mv.Move(add, None), s.day, s.day + DAY, 1, ((b, "IL"),)),)})  # fmt: skip
        queued = replace(s, pending_held={2: ((b, "IL"),)})
        for state in (carried, queued):
            got = decide(HOLDS, setup, state, status=status, returns=returns)
            assert got.held == (() if len(slots) == 1 else ((a, "IL"),)), (slots, state is queued)


def test_the_held_add_takes_no_test_against_its_weakest_and_draws_among_its_best_k():
    setup, s = full()
    k = s.active(2)[0]
    weakest = min(setup.market[p] for p in s.active(2))
    ranked = sorted(s.pool, key=lambda p: (-setup.market[p], p))
    low = replace(setup, market={**setup.market, **{p: weakest - 1.0 - i for i, p in enumerate(ranked)}})  # fmt: skip
    status, returns = {k: "O"}, {k: s.day + 10 * DAY}
    assert decide(PLAIN, low, s, status=status, returns=returns) == policy.NONE
    assert decide(op.Market(1.0, among=3), low, s, status=status, returns=returns) == policy.NONE
    got = decide(HOLDS, low, s, status=status, returns=returns)
    assert got.moves == (mv.Move(ranked[0], None),) and got.held == ((k, "IL"),)
    among = op.Market(1.0, among=3, held=True)
    picks = [
        decide(among, low, s, status=status, returns=returns, g=np.random.default_rng(i))
        .moves[0]
        .add
        for i in range(240)
    ]
    assert set(picks) == set(ranked[:3]) and min(picks.count(p) for p in ranked[:3]) > 50
    # Among K draws one number after the rate's, as a swap's pick does.
    g = np.random.default_rng(5)
    decide(op.Market(1.0, among=3, held=True), low, s, status=status, returns=returns, g=g)
    ref = np.random.default_rng(5)
    ref.random(), ref.random()
    assert after(g) == after(ref)


def test_with_held_its_pool_leaves_out_players_heard_out_under_either_view():
    base, s = full()
    darling = best_free(base, s)
    # He and the next best free agent are worth more than anyone rostered: a swap's pick.
    runner = best_free(base, s, status={darling: "O"})
    setup = replace(base, market={**base.market, darling: 99.0, runner: 98.0})
    for status in OUT:
        heard = {darling: status}
        # The draft view without the key picks him, status or not, as before.
        assert decide(PLAIN, setup, s, status=heard).moves[0].add == darling
        want = best_free(setup, s, status=heard)
        assert decide(HOLDS, setup, s, status=heard).moves[0].add == want
        # Under the season's view the pool left them out already: the key changes nothing.
        held = decide(op.Market(1.0, op.SEASON, held=True), setup, s, status=heard)
        assert held == decide(op.Market(1.0, op.SEASON), setup, s, status=heard)


def test_in_a_faab_league_the_held_add_bids_on_its_value_less_its_weakest_at_least_0():
    """A working default: the held add's gain is the swap it stands for, its value less the
    weakest of the rest of its roster, at least 0; a claim draws its noise after the pick."""
    base, _ = full()
    setup = replace(base, waivers="faab", waiver_days=2, waiver_rule=CONTINUOUS, budget=100)
    s = initial(setup)
    view = setup.market
    # The player held is the roster's weakest: the gain reads the weakest of the rest.
    k = min(s.active(2), key=lambda p: (view[p], p))
    status, returns = {k: "O"}, {k: s.day + 10 * DAY}
    got = decide(HOLDS, setup, s, status=status, returns=returns)
    (m,) = got.moves
    rest = min(view[p] for p in s.active(2) if p != k)
    assert rest > view[k]
    assert got.basis.rule == policy.MARKET and len(got.basis.noise) == 1
    assert got.basis.gains == (pytest.approx(max(0.0, view[m.add] - rest)),)
    ranked = sorted(s.pool, key=lambda p: (-view[p], p))
    low = replace(setup, market={**view, **{p: rest - 1.0 - i for i, p in enumerate(ranked)}})
    assert decide(HOLDS, low, s, status=status, returns=returns).basis.gains == (0.0,)
    book = replace(setup, rival_bids=BOOK, rival_prices=PRICES)
    g = np.random.default_rng(2)
    got = decide(HOLDS, book, s, status=status, returns=returns, g=g)
    ref = np.random.default_rng(2)
    ref.random()
    assert got.basis.noise == (ref.random(),)


def test_under_the_dropped_rule_only_a_pick_on_waivers_draws_its_noise():
    """In a FAAB league under the dropped rule a rival's pick is a claim only when he is on
    waivers (another team dropped him): then its bid draws its noise, and a free agent's draws
    none; the held add and the swap alike."""
    base, _ = full()
    s = initial(base)
    star = best_free(base, s)
    setup = replace(
        base, waivers="faab", waiver_days=2, budget=100, market={**base.market, star: 99.0}
    )
    k = min(s.active(2), key=lambda p: (setup.market[p], p))
    held = ({k: "O"}, {k: s.day + 10 * DAY})
    waiting = replace(s, waivers={star: Waiting(s.day + 2 * DAY, 3)})
    for strategy, (status, returns) in ((HOLDS, held), (PLAIN, ({}, {}))):
        free = decide(strategy, setup, s, status=status, returns=returns)
        claim = decide(strategy, setup, waiting, status=status, returns=returns)
        assert free.moves[0].add == claim.moves[0].add == star
        assert bool(free.held) == bool(claim.held) == (strategy is HOLDS)
        assert free.basis.noise == () and len(claim.basis.noise) == 1


# --------------------------------------------------------------------------- the executor
def test_the_executor_makes_the_held_move_with_the_add_and_a_lost_claim_leaves_him_active():
    """Two rivals out of a player each claim the same free agent under continuous waivers: the
    winner's player goes to its held slot as its add lands; the loser keeps its player active,
    and its claim is lost."""
    base, _ = full()
    setup = replace(base, waivers="faab", waiver_days=2, waiver_rule=CONTINUOUS, budget=100)
    s = initial(setup)
    spots, _ = spots_of(setup)
    a, b = s.active(2)[0], s.active(3)[0]
    status, returns = {a: "O", b: "O"}, {a: s.day + 10 * DAY, b: s.day + 10 * DAY}
    for team in (2, 3):
        d = decide(HOLDS, setup, s, team=team, status=status, returns=returns)
        s = policy.queue(s, team, d, 1, setup.max_weekly_adds, spots=spots, setup=setup)
    (c2,), (c3,) = s.claims[2], s.claims[3]
    assert c2.move == c3.move and c2.held == ((a, "IL"),) and c3.held == ((b, "IL"),)
    after_ = morning(setup, s, s.day + DAY, status, setup.market)
    outcome = {r.team: r.outcome for r in after_.resolved}
    assert sorted(outcome.values()) == [LOST, WON]
    winner, loser = (2, 3) if outcome[2] == WON else (3, 2)
    out = {2: a, 3: b}
    assert (out[winner], "IL") in after_.held(winner) and c2.move.add in after_.active(winner)
    assert out[loser] in after_.active(loser) and not after_.held(loser)


def test_the_morning_he_is_back_over_the_spots_its_least_valuable_leaves():
    """A rival's held player cleared (his status no longer fits the slot) comes back, and with no
    spot open the least valuable active player by the day's values, him included, leaves: a
    forced drop, counted."""
    setup, s = full()
    k = s.active(2)[0]
    rosters = dict(s.rosters)
    rosters[2] = tuple((p, "IL") if p == k else (p, slot) for p, slot in s.rosters[2])
    fill = min(s.pool)
    rosters[2] = (*rosters[2], (fill, "BN"))
    s = replace(s, rosters=rosters, pool=s.pool - {fill})
    assert len(s.active(2)) == spots_of(setup)[0] and s.held(2) == ((k, "IL"),)
    value = dict(setup.market)
    order = rn._rotation(setup.teams, 1)
    back = policy.arrive(s, order, spots_of(setup)[0], {}, value)
    weakest = min((*s.active(2), k), key=lambda p: (value[p], p))
    assert not back.held(2) and weakest not in back.active(2)
    assert back.forced_by.get(2) == 1 and len(back.active(2)) == spots_of(setup)[0]


# --------------------------------------------------------------------------- whole seasons
def _same_day(setup):
    return replace(setup, lineup_from=TODAY)


#: Each league kind a season is played in: its setup with an IL slot and full rosters.
LEAGUES = {
    "no waivers": lambda: full()[0],
    "priority, dropped": lambda: replace(full()[0], waivers="priority", waiver_days=2),
    "faab, dropped": lambda: replace(full()[0], waivers="faab", waiver_days=2, budget=100),
    "faab, continuous, book": lambda: replace(
        full()[0],
        waivers="faab",
        waiver_days=2,
        waiver_rule=CONTINUOUS,
        budget=100,
        rival_bids=BOOK,
        rival_prices=PRICES,
    ),
    "priority, continuous": lambda: replace(
        full()[0], waivers="priority", waiver_days=2, waiver_rule=CONTINUOUS
    ),
    "same day": lambda: _same_day(full()[0]),
}
#: The path the seasons below play: seed 1, path 0.
PATH = (1, 0)


def season(setup, rivals: op.Market, seat=None):
    """One made-up season: the surrogate in seat 1 among ``rivals`` (or ``seat``'s arm in it,
    with its own opponents block), every day's state kept."""
    a = seat or arm("U", "surrogate", opponents="market")
    w = rn.replay_world(setup, recorded_lines(setup, 11), 1, *PATH)
    seen: list = []
    variant = {**{t: rivals for t in setup.teams}, 1: a.seat()}
    (result,) = rn.simulate(setup, w, [variant], on_day=lambda r: seen.append(r))
    return result, seen


def stints_ended(seen, team: int) -> set[int]:
    """The players ``team`` held who were active again on a later day."""
    held = [{k for k, slot in r.state.rosters[team] if slot in mv.HELD} for r in seen]
    active = [set(r.state.active(team)) for r in seen]
    return {k for i, h in enumerate(held) for k in h if any(k in a for a in active[i + 1 :])}


@pytest.mark.parametrize("h2h", FORMATS)
@pytest.mark.parametrize("kind", list(LEAGUES))
def test_a_season_of_rivals_that_hold_plays_clean_in_every_kind_of_league(kind, h2h):
    """Market rivals at 0.6 a day that follow the season, pick among their best three and use
    held slots: the audit finds nothing, the rivals hold players and their stints end, and every
    held move a rival decides is of a player heard out that morning whom the slot takes, told
    back a week or more later or not told back, with an add and no drop."""
    setup = of_format(LEAGUES[kind](), h2h)
    result, seen = season(setup, op.Market(0.6, op.SEASON, 3, held=True))
    assert result.breaches == ()
    rivals = [t for t in setup.teams if t != 1]
    assert sum(result.counts[t]["held_stints"] for t in rivals) >= 1, kind
    assert any(stints_ended(seen, t) for t in rivals), kind
    decided = 0
    for r in seen:
        for t in rivals:
            d = r.decisions.get(t)
            if d is None or not d.held:
                continue
            ((k, slot),) = d.held
            (m,) = d.moves
            assert m.drop is None and (k in r.state.active(t) or k in dict(r.state.held(t)))
            assert mv.eligible(r.status.get(k), slot)
            back = r.returns.get(k)
            assert back is None or (back - r.day).days >= mv.SHORT_ABSENCE_DAYS
            decided += 1
    assert decided >= 1, kind


def test_a_points_season_of_rivals_that_hold_plays_clean():
    setup = _points(replace(full()[0], waivers="faab", waiver_days=2, budget=100))
    result, _ = season(setup, op.Market(0.6, op.SEASON, 3, held=True))
    assert result.breaches == ()
    assert sum(result.counts[t]["held_stints"] for t in setup.teams if t != 1) >= 1


def test_without_held_a_season_s_rivals_hold_nobody_and_with_it_they_play_more_games():
    """The same season with the key off and on: off, no rival holds a player (as on main); on,
    the rivals hold, and their starters play more games in all."""
    setup = LEAGUES["faab, continuous, book"]()
    off, _ = season(setup, op.Market(0.6, op.SEASON, 3))
    on, _ = season(setup, op.Market(0.6, op.SEASON, 3, held=True))
    rivals = [t for t in setup.teams if t != 1]
    assert all(off.counts[t]["held_stints"] == 0 for t in rivals)
    assert sum(on.counts[t]["held_stints"] for t in rivals) >= 1

    def games(r):
        return sum(r.counts[t]["starter_games"] for t in rivals)

    assert games(on) > games(off)


def test_a_split_seat_among_rivals_that_hold_plays_clean():
    """A split seat (PR D1: a blend of two sources, the split test's) in seat 1 of the full
    league above, among market rivals that use held slots: the audit finds nothing and the
    rivals hold players. (The split test's own season has no absence of a week or more.)"""
    from tests.sim.test_sim_split import SOURCES, second_of, world_of

    setup = full()[0]
    lines = recorded_lines(setup, 11)
    first = {k: {s: v * 1.1 for s, v in r.items()} for k, r in setup.projection.items()}
    second = second_of(first)
    a = arm("Y", "surrogate", "market")
    a = replace(
        a,
        knobs={**a.knobs, "system": "blend", "blend": 0.25},
        opponents={"kind": "market", "rate": 0.6, "view": "season", "among": 3, "held": True},
    )
    arms_ = ss.believing({"Y": a}, SOURCES)
    w = world_of(setup, lines, first, second, arms_)
    variant = {**rn.opponents_of(setup, arms_["Y"], 1), 1: arms_["Y"].seat()}
    assert all(v.held for t, v in variant.items() if t != 1)
    (result,) = rn.simulate(setup, w, [variant])
    assert result.breaches == ()
    assert sum(result.counts[t]["held_stints"] for t in variant if t != 1) >= 1


# --------------------------------------------------------------------------- the record
@pytest.fixture(scope="module")
def wire(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120 and a fit, and a ranking and a static arm whose
    rivals follow the season at 0.6 a day among their best three: with the held key on (``RH``,
    ``SH``), off (``RF``, ``SF``) and not named (``R0``, ``S0``)."""
    data = make_data_dir(tmp_path_factory.mktemp("rivals-held"), wire=120)
    with contextlib.redirect_stdout(io.StringIO()):
        assert ss.main(["--data", str(data), "--rooms", "0", "fit", "--seasons", "2023-2024"]) == 0
    rivals = {"kind": "market", "rate": 0.6, "view": "season", "among": 3}
    for suffix, extra in (("H", {"held": True}), ("F", {"held": False}), ("0", {})):
        for name, tier in (("R", "ranking"), ("S", "static")):
            body = {"name": name + suffix, "tier": tier, "knobs": KNOBS}
            body["opponents"] = {**rivals, **extra}
            (data / f"{name}{suffix}.json").write_text(json.dumps(body))
    return data


def replay(data: Path, side: str, *names: str, dry: bool = False) -> str:
    """A run of ``names`` (``--seats`` for a room, ``--arms`` for a pair), one path asked, the
    league with one IL slot: what it printed. A pair's paths are rounded up to the league's
    seats, so a pair here is a dry run: its one task's counts printed, nothing written."""
    argv = ["--data", str(data), "--rooms", "0", "replay", "--seasons", "2024", "--seed", "5"]
    argv += [side, *(str(data / f"{n}.json") for n in names), "--paths", "1"]
    argv += ["--workers", "1", "--held", "IL=1", *(["--dry-run"] if dry else [])]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(argv)
    out = buf.getvalue()
    assert code == 0, out
    return out


def counts(out: str) -> dict[str, dict[str, float]]:
    """A dry run's printed counts of its one task, by side (``a``, ``b``, ``rivals``)."""
    got = {}
    for line in out.splitlines():
        if line.startswith("counts, ") and ", the first task: " in line:
            side, shown = line.removeprefix("counts, ").split(", the first task: ")
            got[side] = {m: float(x) for m, x in (f.rsplit(" ", 1) for f in shown.split(", "))}
    return got


def test_a_run_whose_rivals_hold_records_the_key_and_their_held_days(wire: Path):
    """A room's record (its seats are all arms) names version 25 and keeps each arm's
    opponents block with the key as given; a pair's one task, its rivals holding, counts their
    held days and plays clean."""
    out = replay(wire, "--seats", "RH", "SH")
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    p = json.loads(Path(line.removeprefix("written: ")).read_text())
    assert p["replay_version"] == ss.REPLAY_VERSION == 25
    assert p["replay_version_why"].startswith("25: rivals that use held slots: ")
    want = {"kind": "market", "rate": 0.6, "view": "season", "among": 3, "held": True}
    assert [v["opponents"] for v in p["specs"].values()] == [want, want]
    assert p["audit"]["paths_voided"] == 0 and p["audit"]["breaches"] == []
    got = counts(replay(wire, "--arms", "RH", "SH", dry=True))
    assert set(got) == {"a", "b", "rivals"}
    assert got["rivals"]["held_days"] > 0 and got["rivals"]["held_stints"] > 0


def test_a_run_naming_held_false_plays_as_one_that_names_no_key(wire: Path):
    """The pair's one task with the key off and with no key: the same counts, side by side; the
    rivals hold nobody (the made-up seats have no player in a held slot at the start)."""
    off = counts(replay(wire, "--arms", "RF", "SF", dry=True))
    bare = counts(replay(wire, "--arms", "R0", "S0", dry=True))
    assert off == bare and set(off) == {"a", "b", "rivals"}
    assert not off["rivals"].get("held_days")
