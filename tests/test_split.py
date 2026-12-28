"""The split of a week's gain into games and per game (#550, ``season.split``): the parts sum to
the gain, a swap on one schedule is all per game, one of equal lines is all games, and an add
that takes nobody's spot is all games. Every league here is made up."""

from __future__ import annotations

from dataclasses import replace

import pytest

from pickandroll.season import moves as mv
from pickandroll.season import split as sp
from tests.test_moves import build, player, rates, schedule

ONE, TWO, WEAK = 1, 2, 3
SAME, BUSY, EQUAL = 10, 11, 12


def league(roster=(ONE, TWO, WEAK), **kw):
    """Three of mine on one schedule with three games; free agents: a better player on the same
    schedule, a better one with a game more, and one of the weak player's line with a game more."""
    sched = schedule({"MIN": [0, 2, 4], "BSY": [0, 2, 4, 6]})
    rate = {ONE: rates(1.2), TWO: rates(1.0), WEAK: rates(0.5)}
    rate |= {SAME: rates(0.9), BUSY: rates(0.9), EQUAL: rates(0.5)}
    rate |= {20: rates(1.0), 21: rates(0.9), 22: rates(0.8)}
    cands = [player(SAME, "MIN"), player(BUSY, "BSY"), player(EQUAL, "BSY")]
    theirs = [player(k, "MIN") for k in (20, 21, 22)]
    # The better line starts first where players compete for a slot.
    value = {k: x["pts"] for k, x in rate.items()}
    return build([player(k, "MIN") for k in roster], cands, rate, sched, theirs, value=value, **kw)


def of(p, *moves):
    ev = mv.Evaluator(p)
    out = sp.split(ev, moves)
    assert out.gain == pytest.approx(ev.gain("week", moves))
    assert out.games + out.per_game == pytest.approx(out.gain)
    return out


def test_a_swap_with_equal_games_is_all_per_game():
    out = of(league(), mv.Move(SAME, WEAK))
    assert out.gain > 0.01
    assert out.games == pytest.approx(0, abs=1e-9)


def test_a_swap_that_adds_a_game_at_the_same_line_is_all_games():
    out = of(league(), mv.Move(EQUAL, WEAK))
    assert out.gain > 0.01
    assert out.per_game == pytest.approx(0, abs=1e-9)


def test_a_swap_that_adds_a_game_and_a_better_line_has_both_parts():
    out = of(league(), mv.Move(BUSY, WEAK))
    assert out.games > 0.01 and out.per_game > 0.01


def test_an_add_into_an_open_spot_is_all_games():
    p = league((ONE, TWO), spots=3)
    out = of(p, mv.Move(BUSY))
    assert out.gain > 0.01 and out.per_game == 0


def test_a_set_pairs_each_add_with_its_own_drop():
    both = of(league(), mv.Move(SAME, WEAK), mv.Move(EQUAL, TWO))
    assert both.games > 0
    alone = of(league(), mv.Move(SAME, WEAK))
    assert both.per_game < alone.per_game
    # An open spot's add beside a swap: its games, the swap's line.
    room = of(league(spots=4), mv.Move(EQUAL), mv.Move(SAME, WEAK))
    assert room.games > 0 and room.per_game > 0


def test_a_later_step_takes_the_spot_of_the_player_its_chain_began_with():
    p = league()
    first = mv.Move(SAME, WEAK)
    second = mv.Move(BUSY, SAME, p.first_day.replace(day=p.first_day.day + 3))
    assert sp.spots_taken(p, [first, second]) == {SAME: WEAK, BUSY: WEAK}
    of(p, first, second)


@pytest.mark.parametrize("measure", ["one_win", "points"])
def test_the_parts_sum_in_every_format(measure):
    p = league()
    if measure == "one_win":
        p = replace(p, one_win=True)
    else:
        p = replace(p, cats=("fpts",), points={"pts": 1.0, "reb": 1.2, "ast": 1.5})
    assert of(p, mv.Move(BUSY, WEAK)).gain > 0


def test_the_split_leaves_the_problem_and_its_evaluator_alone():
    p = league()
    ev = mv.Evaluator(p)
    before = ev.gain("week", [mv.Move(BUSY, WEAK)])
    sp.split(ev, [mv.Move(BUSY, WEAK)])
    assert ev.gain("week", [mv.Move(BUSY, WEAK)]) == before
    assert mv.Evaluator(p).gain("week", [mv.Move(BUSY, WEAK)]) == before
