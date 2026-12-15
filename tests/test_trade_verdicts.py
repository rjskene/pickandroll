"""The verdict on a trade offered to me and the counter search (#536): the rule at its edges, the
two margins just inside and just outside, the order of the search's groups, the other side's open
spot, and a search cut by its budget. Every league here is made up."""

from __future__ import annotations

from dataclasses import replace

import pytest

from pickandroll.season import offers as of
from pickandroll.season import progress as pg
from pickandroll.season import trades as tr
from tests.test_trades import LEVELS, MON, WEEKS, league, player, trade


def table(levels=LEVELS, season=None, pool=(), extra=None, **knobs) -> of.Table:
    lg = league(levels, extra_rates=extra)
    seed = tr.Evaluator(lg)
    seed.project_all()
    lines = {k: r["pts"] * 10 for k, r in lg.rates.items()}
    return of.Table(lg, seed, 1, MON, {**lines, **(season or {})}, 0.25, pool=pool, **knobs)


def weighed(three=0.0, season=1.0, theirs=0.0, error=0.5, their_error=0.5) -> of.Weighed:
    return of.Weighed(
        trade=trade([11], [21]),
        week=0.0,
        three=three,
        season=season,
        their_three=theirs,
        drops={1: (), 2: ()},
        error=error,
        their_error=their_error,
    )


# --------------------------------------------------------------------------- the rule
@pytest.mark.parametrize(
    ("three", "season", "ok"),
    [
        (0.0, 1.0, True),  # the three weeks exactly even, the season up
        (-0.001, 1.0, False),
        (2.0, 0.0, False),  # the season exactly even is not up
        (2.0, -1.0, False),
        (0.5, 0.01, True),
    ],
)
def test_an_offer_is_accepted_only_with_the_season_up_and_the_three_weeks_no_worse(
    three, season, ok
):
    assert of.acceptable(weighed(three=three, season=season)) is ok


@pytest.mark.parametrize(
    ("kw", "ok"),
    [
        ({"three": 0.51, "theirs": -0.5}, True),  # they may lose up to their whole error
        ({"three": 0.50, "theirs": 0.0}, False),  # my gain is above the margin, not at it
        ({"three": 0.51, "theirs": -0.51}, False),
        ({"three": 0.51, "theirs": 0.0, "season": 0.0}, False),
    ],
)
def test_a_counter_clears_both_margins(kw, ok):
    assert of.passes(table(), weighed(**kw)) is ok


def test_the_margins_are_the_knobs():
    w = weighed(three=0.6, theirs=-0.3)
    assert of.passes(table(), w)
    assert not of.passes(table(margin=1.5), w)
    assert not of.passes(table(their_loss=0.5), w)


# --------------------------------------------------------------------------- the verdicts
def test_a_better_player_for_mine_is_accepted_without_a_search():
    v = of.judge(table(), trade([13], [21]))
    assert v.kind == of.ACCEPT and v.counter is None and v.tried == 0
    assert v.offer.season > 0 and v.offer.three > 0 and v.offer.error > 0


def test_a_worse_player_is_rejected_when_no_counter_passes():
    levels = {**LEVELS, 2: {21: 0.5, 22: 0.5, 23: 0.5}}
    v = of.judge(table(levels), trade([11], [21]))
    assert v.kind == of.REJECT and v.counter is None and v.tried > 0
    assert "my season does not go up" in v.reason and "my three weeks get worse" in v.reason
    assert f"({v.tried} tried)" in v.reason


def test_the_season_down_is_never_accepted_whatever_the_weeks_say():
    t = table(season={21: 1.0, 22: 1.0, 23: 1.0})
    v = of.judge(t, trade([13], [21]))
    assert v.offer.three > 0 and v.kind == of.REJECT
    assert v.reason.startswith("my season does not go up;")


def test_the_counter_gives_the_player_they_asked_for_first():
    levels = {
        1: {11: 1.0, 12: 0.8, 13: 0.6},
        2: {21: 1.4, 22: 1.0, 23: 0.5},
        **{k: LEVELS[k] for k in (3, 4)},
    }
    t = table(levels, their_loss=5.0, margin=0.0)
    v = of.judge(t, trade([12], [23]))
    assert v.kind == of.COUNTER and 12 in v.counter.trade.give
    best, _ = of.search(t, trade([12], [23]))
    assert v.counter == best and of.passes(t, best)


def test_my_other_players_are_tried_only_when_no_deal_with_the_asked_one_passes():
    # Nothing they have is worth 11 over my season, so every deal with 11 is out.
    levels = {
        1: {11: 1.0, 12: 0.8, 13: 0.6},
        2: {21: 0.9, 22: 0.9, 23: 0.5},
        **{k: LEVELS[k] for k in (3, 4)},
    }
    t = table(levels, season={11: 1000.0}, their_loss=5.0, margin=0.0)
    v = of.judge(t, trade([11], [23]))
    assert v.kind == of.COUNTER and 11 not in v.counter.trade.give


def test_the_stages_give_the_asked_for_set_first_and_an_even_swap_before_an_uneven_one():
    theirs = [21, 22, 23]
    even, uneven, other, other_uneven = map(list, of.stages([11], [11, 12, 13], theirs))
    assert even == [((11,), (y,)) for y in theirs]
    assert ((11,), (21, 22)) in uneven and ((11, 13), (22,)) in uneven
    assert all(11 in g and len(g) != len(get) for g, get in uneven)
    assert other == [((x,), (y,)) for x in (12, 13) for y in theirs]
    assert ((12, 13), (21,)) in other_uneven and ((12,), (21, 22)) in other_uneven
    # Two asked for: the whole set goes in every deal of the first two stages.
    both, back, *_ = map(list, of.stages([11, 12], [11, 12, 13], theirs))
    assert {g for g, _ in [*both, *back]} == {(11, 12)}
    assert {len(x) for _, x in both} == {2} and {len(x) for _, x in back} == {1}


def test_an_even_swap_that_passes_stops_the_search_before_the_uneven_deals():
    levels = {**LEVELS, 1: {11: 1.0, 12: 0.8, 13: 0.6}, 2: {21: 1.1, 22: 1.0, 23: 0.5}}
    t = table(levels, their_loss=5.0, margin=0.0)
    best, tried = of.search(t, trade([12], [23]))
    assert len(best.trade.give) == len(best.trade.get) == 1 and tried == 2


def test_an_unfinished_search_judges_nothing():
    calls = iter(range(100))
    with pytest.raises(of.Unfinished) as exc:
        of.judge(
            table({**LEVELS, 2: {21: 0.5, 22: 0.5, 23: 0.5}}),
            trade([11], [21]),
            stop=lambda: next(calls) >= 4,
        )
    assert exc.value.tried == 4


def test_a_player_without_a_projection_leaves_the_offer_unjudged():
    t = table()
    season = {k: v for k, v in t.season.items() if k != 21}
    with pytest.raises(of.NotJudged, match="player 21 has no projection"):
        of.judge(replace(t, season=season), trade([11], [21]))


def test_no_later_week_leaves_the_offer_unjudged():
    t = table()
    lg = replace(t.league, horizons={**t.league.horizons, "three": ()})
    with pytest.raises(of.NotJudged, match="no later week"):
        of.judge(replace(t, league=lg), trade([11], [21]))


# --------------------------------------------------------------------------- the model's parts
def test_the_spot_a_one_for_two_opens_for_them_is_priced_with_its_best_add():
    extra = {91: 1.3, 92: 0.2}
    pool = [(player(91), MON), (player(92), MON)]
    with_add = of.weigh(table(extra=extra, pool=pool), trade([11], [22, 23]), with_errors=False)
    without = of.weigh(table(extra=extra), trade([11], [22, 23]), with_errors=False)
    assert with_add.their_fill == 91 and without.their_fill is None
    assert with_add.their_three > without.their_three
    assert with_add.three == without.three  # my gain is the trade's alone


def test_the_error_grows_with_the_lines_error_and_is_none_without_it():
    t = table()
    w = of.weigh(t, trade([11], [21]))
    wide = of.weigh(replace(t, cv=0.5, _scaled={}), trade([11], [21]))
    none = of.weigh(replace(t, cv=0.0, _scaled={}), trade([11], [21]))
    assert 0 < w.error < wide.error and none.error == 0.0 == none.their_error


def test_a_later_week_plays_the_spots_and_the_return_dates_when_the_league_carries_them():
    levels = {**LEVELS, 1: {11: 1.0, 12: 0.8, 13: 0.6, 14: 0.5}}
    base = replace(league(levels), spots=3)
    legal = replace(base, legal=True)
    week, _ = tr.Evaluator(legal).week("three", 0, 1)
    assert week.players[14].games == 0 < tr.Evaluator(base).week("three", 0, 1)[0].players[14].games
    out = replace(league(LEVELS, statuses={11: "INJ"}), legal=True, returns={11: WEEKS[2][0]})
    ev = tr.Evaluator(out)
    assert [ev.week("three", i, 1)[0].players[11].games > 0 for i in range(3)] == [
        False,
        True,
        True,
    ]


def test_the_margins_are_file_knobs_the_monday_step_never_steps():
    assert set(of.KNOBS) <= set(pg.FILE_KNOBS) & pg.READ_UNSTEPPED
    assert not set(of.KNOBS) & {*pg.LIVE_KNOBS, *pg.DEFAULTS}
    read, problems = pg.knob_file({"in_force": {"trade_margin": 1.5, "trade_their_loss": -1}})
    assert read["in_force"] == {"trade_margin": 1.5} and len(problems) == 1
    assert of.knobs_of(pg.in_force_for(read, "1")) == {"trade_margin": 1.5, "trade_their_loss": 1.0}
    assert of.refused("trade_margin", True) and of.refused("trade_margin", 9)
