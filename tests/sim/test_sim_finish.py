"""The finish measures on hand-built leagues (#172, PR measures): the seat's all-play result and
its margin to the playoff line, each worked out by hand below in a one-win league, a league that
counts every category and a points league. Pure: no season is played.

The league: four teams, two regular weeks (pairs 1-2 and 3-4, then 1-3 and 2-4), the playoffs in
week 3, two playoff teams, three counting categories (the higher wins). Each week's totals:

    week 1   pts reb ast        week 2   pts reb ast
    team 1   100  40  20        team 1   120  30  25
    team 2    90  50  20        team 2   100  35  30
    team 3    80  30  30        team 3   120  30  20
    team 4   110  45  10        team 4    90  20  40

Team 1 against each other team, categories won-lost-tied and the matchup:
    week 1: v 2 1-1-1 tie; v 3 2-1-0 win; v 4 1-2-0 loss
    week 2: v 2 1-2-0 loss; v 3 1-0-2 win; v 4 2-1-0 win
So its all-play is (0.5 + 1 + 0) / 3 = 1/2 in week 1 and (0 + 1 + 1) / 3 = 2/3 in week 2, 7/12
over the weeks; by categories (1.5 + 2 + 1) / 3 = 3/2 and (1 + 2 + 2) / 3 = 5/3, 19/12.

In the points league (pts 1, reb 1, ast 2) the weeks score 180, 180, 170, 175 and 200, 195, 190,
190: team 1 ties team 2 and beats 3 and 4 in week 1 and beats all three in week 2, so its
all-play is (2.5 / 3 + 1) / 2 = 11/12.

The schedule's matchups: week 1, 1-2 a tie (1-1-1), 3-4 won by 4 (2-1); week 2, 1-3 won by 1, 2-4
won by 2 (2-1). Matchup wins (a tie half): 1.5, 1.5, 0, 1; category wins (a tie half): 3.5,
3.5, 2, 3. On points: 1-2 a tie, 4 over 3, 1 over 3, 2 over 4: 1.5, 1.5, 0, 1 again. Teams 1 and
2 are level at the top in every format; team 4 is third and team 3 last.
"""

from __future__ import annotations

from dataclasses import replace
from fractions import Fraction

import pytest

from pickandroll.sim import league as lg
from pickandroll.sim.engine import EACH_CATEGORY, ONE_WIN

CATS = ("pts", "reb", "ast")
TOTALS = {
    1: {
        1: {"pts": 100, "reb": 40, "ast": 20},
        2: {"pts": 90, "reb": 50, "ast": 20},
        3: {"pts": 80, "reb": 30, "ast": 30},
        4: {"pts": 110, "reb": 45, "ast": 10},
    },
    2: {
        1: {"pts": 120, "reb": 30, "ast": 25},
        2: {"pts": 100, "reb": 35, "ast": 30},
        3: {"pts": 120, "reb": 30, "ast": 20},
        4: {"pts": 90, "reb": 20, "ast": 40},
    },
}
PAIRS = {1: ((1, 2), (3, 4)), 2: ((1, 3), (2, 4))}
ONE = lg.LeagueSpec(
    teams=(1, 2, 3, 4), pairings=PAIRS, playoff_weeks=(3,), cats=CATS, playoff_teams=2, byes=0
)
EACH = replace(ONE, h2h=EACH_CATEGORY, tiebreak=lg.TIEBREAK_EACH)
POINTS = replace(
    ONE,
    cats=(),
    scoring="points",
    points={"pts": 1.0, "reb": 1.0, "ast": 2.0},
    tiebreak=lg.TIEBREAK_POINTS,
)


def approx(x: Fraction):
    return pytest.approx(float(x), abs=1e-12)


@pytest.mark.parametrize(
    ("spec", "want"),
    [(ONE, Fraction(7, 12)), (EACH, Fraction(19, 12)), (POINTS, Fraction(11, 12))],
    ids=["one-win", "each-category", "points"],
)
def test_all_play_is_the_seat_s_week_against_every_team_by_the_format(spec, want):
    assert lg.all_play(spec, TOTALS, 1) == approx(want)


def test_all_play_reads_every_team_s_week_not_the_schedule_s_pairs():
    """Another schedule of the same weeks moves the matchup wins, never the all-play."""
    other = replace(ONE, pairings={1: ((1, 4), (2, 3)), 2: ((1, 2), (3, 4))})
    for spec in (ONE, EACH, POINTS):
        moved = replace(spec, pairings=other.pairings)
        assert lg.all_play(moved, TOTALS, 1) == lg.all_play(spec, TOTALS, 1)
    # under the other schedule team 1 loses to 4 and to 2 in the matchups it is drawn
    before = lg.season(ONE, TOTALS).outcomes[1].matchup_wins
    after = lg.season(other, TOTALS).outcomes[1].matchup_wins
    assert (before, after) == (1.5, 0.0)


def test_all_play_of_every_team_sums_to_half_the_matchups_in_a_one_win_league():
    """Each pair of teams splits one result a week: the four teams' all-play shares sum to two
    (four teams, half of each one's three matchups a week, on average)."""
    for spec in (ONE, POINTS):
        assert sum(lg.all_play(spec, TOTALS, t) for t in ONE.teams) == pytest.approx(2.0)


def test_all_play_has_none_without_another_team_or_a_regular_week():
    alone = replace(ONE, teams=(1,), pairings={1: (), 2: ()})
    assert lg.all_play(alone, TOTALS, 1) is None
    assert lg.all_play(replace(ONE, pairings={}), TOTALS, 1) is None


@pytest.mark.parametrize(
    ("spec", "margins"),
    [
        # team 4 (third, 1 win) is the first team out, team 2 (1.5) the last in
        (ONE, {1: 0.5, 2: 0.5, 4: -0.5, 3: -1.5}),
        # category wins: 3.5, 3.5, 2, 3
        (EACH, {1: 0.5, 2: 0.5, 4: -0.5, 3: -1.5}),
        (POINTS, {1: 0.5, 2: 0.5, 4: -0.5, 3: -1.5}),
    ],
    ids=["one-win", "each-category", "points"],
)
def test_the_margin_is_the_seat_s_measure_less_the_line_s(spec, margins):
    result = lg.season(spec, TOTALS)
    ranks = {s.team: s.rank for s in result.standings}
    assert sorted(ranks, key=ranks.get)[2:] == [4, 3]
    for team, want in margins.items():
        assert lg.playoff_margin(result, spec, team) == pytest.approx(want)
        # in, the margin is not below 0; out, not above
        made = result.outcomes[team].made_playoffs
        assert (want >= 0) if made else (want <= 0)


def test_a_seat_level_with_the_line_has_a_margin_of_0_in_or_out():
    """One playoff team: teams 1 and 2 are level on matchup wins, so whichever the tiebreak
    puts in, both stand 0 from the line."""
    one = replace(ONE, playoff_teams=1)
    result = lg.season(one, TOTALS)
    assert lg.playoff_margin(result, one, 1) == 0.0
    assert lg.playoff_margin(result, one, 2) == 0.0
    assert {result.outcomes[t].made_playoffs for t in (1, 2)} == {True, False}


def test_a_league_with_no_line_has_no_margin():
    every = replace(ONE, playoff_teams=4, playoff_weeks=(3, 4))
    assert lg.playoff_margin(lg.season(every, TOTALS), every, 1) is None
    none = replace(ONE, playoff_teams=0, playoff_weeks=())
    assert lg.playoff_margin(lg.season(none, TOTALS), none, 1) is None


def test_finish_holds_both_measures_and_reads_the_format():
    result = lg.season(EACH, TOTALS)
    assert lg.finish(EACH, TOTALS, result, 1) == {
        "all_play": approx(Fraction(19, 12)),
        "playoff_margin": pytest.approx(0.5),
    }
    assert tuple(lg.finish(ONE, TOTALS, lg.season(ONE, TOTALS), 3)) == lg.FINISH
    assert lg.standing_measure(result.standings[0], EACH) == 3.5
    assert lg.standing_measure(result.standings[0], ONE) == 1.5
    assert ONE.h2h == ONE_WIN
