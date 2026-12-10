"""The arm's seat's draft handicap (#172, PR handicap; the lead's working default of 2026-12-05,
after the user agreed to a harder test league): under a table, with the seat drafting as the
market does, the arms' seat forfeits its picks in the first R rounds and makes them up after the
last round. Its turn in those rounds is skipped and nobody picks in its place; every rival keeps
its own turn, board and draw; both arms of a pair draft under it. The draft itself, on one board
and on a made-up season; the command's refusals and a path of every kind of league under it.
The command's records (a replay's, a screen's and a tune's) are
``test_sim_handicap_runs.py``'s, on the screen tests' small league."""

from __future__ import annotations

import contextlib
import io
from dataclasses import replace
from types import SimpleNamespace

import pytest

from pickandroll.sim import adp, shapes
from pickandroll.sim import cli as ss
from pickandroll.sim import run as rn
from pickandroll.sim import state as sst
from tests.sim import test_sim_seat_draft as sd
from tests.sim.test_sim_seat_draft import (
    ARMS,
    IDS,
    KINDS,
    POINTS,
    SAME,
    SEED,
    SPLITS,
    SPREAD,
    SYSTEMS,
    dry,
    seat_of,
)

#: The seat draft's fixtures, made again for this module: the made-up seasons with their fit and
#: the arms' spec files, the season read, and the commands' clock.
data, season, pinned_clock = sd.data, sd.season, sd.pinned_clock

#: Held slots after the bench, as ``--held IL=1,IL+=1`` names them.
HELD = shapes.LeagueRules(held=shapes.parse_held("IL=1,IL+=1"))
#: A pair under the table, as the dry runs of ``test_sim_seat_draft.py`` play it.
TABLE = ("--adp", "espn", "--adp-spread", "2,0.1")


def by_pick(rosters) -> dict[int, list[int]]:
    return {t: [k for k, _ in r] for t, r in rosters.items()}


# --------------------------------------------------------------------------- the draft
def test_a_forfeited_round_skips_the_seat_s_turn_and_its_picks_come_after_the_last_round():
    """Four seats of five rounds on one board, so the draft's k-th pick takes player k: seat 3
    forfeits two rounds. In rounds one and two its turn is skipped and the next seat picks at
    once (pick 3 is seat 4's, pick 5 seat 2's); from round three it picks in its turn; after
    round five it takes picks 19 and 20 alone. Every rival keeps its own turn in every round."""
    board = list(range(1, 41))
    got = by_pick(sst.board_draft(dict.fromkeys((1, 2, 3, 4), board), (1, 2, 3, 4), 5, {3: 2}))
    assert got == {
        1: [1, 6, 7, 14, 15],
        2: [2, 5, 8, 13, 16],
        3: [9, 12, 17, 19, 20],
        4: [3, 4, 10, 11, 18],
    }
    alone = sst.board_draft({3: board}, (3,), 2, {3: 1})
    assert alone == {3: ((1, "BN"), (2, "BN"))}
    # Forfeiting every round: the seat takes the five players the whole draft left.
    every = by_pick(sst.board_draft(dict.fromkeys((1, 2, 3, 4), board), (1, 2, 3, 4), 5, {3: 5}))
    assert (
        every[3] == [16, 17, 18, 19, 20]
        and sorted(k for r in every.values() for k in r) == board[:20]
    )
    # No forfeit, nobody's or a seat's 0, is the draft before the PR.
    plain = sst.board_draft(dict.fromkeys((1, 2, 3, 4), board), (1, 2, 3, 4), 5)
    for none in (None, {}, {3: 0}):
        assert sst.board_draft(dict.fromkeys((1, 2, 3, 4), board), (1, 2, 3, 4), 5, none) == plain


@pytest.mark.parametrize("forfeit", [{3: 6}, {3: -1}, {9: 1}])
def test_a_forfeit_past_the_rounds_below_zero_or_of_no_seat_is_refused(forfeit):
    with pytest.raises(ValueError, match="a seat forfeits from 1 to the draft's 5 rounds"):
        sst.board_draft({1: [1, 2]}, (1, 2, 3, 4), 5, forfeit)


def test_a_draft_s_handicap_is_one_market_seat_s_whole_rounds():
    one = {1: {}}
    assert adp.Draft({}, SPREAD, 1, 0, one, rule=adp.MARKET_DRAFT).handicap == 0
    assert adp.Draft({}, SPREAD, 1, 0, one, rule=adp.MARKET_DRAFT).forfeit() == {}
    assert adp.Draft({}, SPREAD, 1, 0, one, rule=adp.MARKET_DRAFT, handicap=2).forfeit() == {1: 2}
    with pytest.raises(ValueError, match="0 or more rounds, not -1"):
        adp.Draft({}, SPREAD, 1, 0, one, rule=adp.MARKET_DRAFT, handicap=-1)
    for wrong in (True, 1.5, "2"):
        with pytest.raises(TypeError, match="a whole number of rounds"):
            adp.Draft({}, SPREAD, 1, 0, one, rule=adp.MARKET_DRAFT, handicap=wrong)
    two = {1: {}, 2: {}}
    for seats, rule in ((two, adp.MARKET_DRAFT), ({}, adp.MARKET_DRAFT), (one, adp.OWN_DRAFT)):
        with pytest.raises(ValueError, match="is one arm's seat's, drafting as the market does"):
            adp.Draft({}, SPREAD, 1, 0, seats, rule=rule, handicap=1)


# --------------------------------------------------------------------------- on a made-up season
def leagues(season, rounds, path=4, arms=SAME, rules=shapes.PLAIN, forecasts=None, split=None):
    """The pair's leagues on one path under the market's rule with the seat forfeiting ``rounds``
    (0: the market as before the PR, three items), by arm, and every ``run.draft_boards`` call
    made for them: its arguments and the boards it gave."""
    lines, members, scheduled, projection, table, mirrored = season
    calls: list[tuple[tuple, dict]] = []
    real = rn.draft_boards

    def spy(*t, **kw):
        out = real(*t, **kw)
        calls.append((t, out))
        return out

    market = (table.picks, SPREAD, adp.MARKET_DRAFT) + ((rounds,) if rounds else ())
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(rn, "draft_boards", spy)
        setups = ss.pair_setups(
            2024,
            lines,
            members,
            scheduled,
            projection,
            market,
            arms,
            ss.PAIR,
            "prior",
            forecasts or {"other": mirrored},
            SEED,
            path,
            shapes.FIXED,
            None,
            rules,
            split,
        )
    return setups, calls


def turns_of(spots: int, me: int, rounds: int) -> list[int]:
    """The draft's turns, written out apart from ``state.board_draft``: the snake over the fixed
    shape's seats with the seat's turns in its first ``rounds`` rounds struck out, then the
    seat's ``rounds`` picks."""
    out = []
    for rnd in range(spots):
        out += [t for t in (IDS if rnd % 2 == 0 else IDS[::-1]) if not (t == me and rnd < rounds)]
    return out + [me] * rounds


def drafted_by_turns(boards, turns) -> dict[int, list[int]]:
    taken: set[int] = set()
    out: dict[int, list[int]] = {t: [] for t in IDS}
    for t in turns:
        k = next((k for k in boards[t] if k not in taken), None)
        if k is not None:
            taken.add(k)
            out[t].append(k)
    return out


@pytest.mark.parametrize("rounds", [1, 2, 3])
def test_the_seat_forfeits_its_first_rounds_and_every_rival_keeps_its_turn_board_and_draw(
    season, rounds
):
    """On a path of the made-up season: the boards are the ones without the handicap, every
    seat's (the draft's draws are keyed by seat and path, and no board reads the handicap); the
    draft follows the turns written out apart (the seat's struck from its first rounds and
    added after the last), so nobody picks in its place or out of turn; every seat ends with a
    full roster; both arms share the one draft. The handicap does something: the seat's roster
    is not the one it drafts without, and stands lower on the market's view (a harder league)."""
    plain, plain_calls = leagues(season, 0)
    got, calls = leagues(season, rounds)
    me = seat_of(4)
    assert got["a"] is got["b"] and len(calls) == len(plain_calls) == 1
    ((args, boards),) = calls
    assert args[0].handicap == rounds and args[0].forfeit() == {me: rounds}
    assert plain_calls[0][0][0].handicap == 0
    assert boards == plain_calls[0][1]
    spots = sum(1 for s in got["a"].roster_slots if s not in sst.HELD)
    rosters = by_pick(got["a"].rosters)
    assert rosters == drafted_by_turns(boards, turns_of(spots, me, rounds))
    assert all(len(r) == spots for r in rosters.values())
    before = by_pick(plain["a"].rosters)
    assert before == drafted_by_turns(boards, turns_of(spots, me, 0))
    view = got["a"].market
    assert rosters[me] != before[me]
    assert sum(view[k] for k in rosters[me]) < sum(view[k] for k in before[me])


def test_nothing_of_the_league_moves_but_who_holds_whom_and_the_season_s_draws_are_unmoved(season):
    """The league drafted under a handicap is the league without one in everything but its
    rosters and its wire: the calendar, the pairings, the players, the projection, the market's
    view, the schedule and the rules. The season's draws are keyed by seed, path, team and day,
    so the rivals' market draws are the same on every day."""
    lines = season[0]
    plain, _ = leagues(season, 0)
    got, _ = leagues(season, 2)
    a, b = plain["a"], got["a"]
    assert a.rosters != b.rosters
    assert replace(b, rosters=a.rosters, pool=a.pool) == a
    held_a = {k for r in a.rosters.values() for k, _ in r}
    held_b = {k for r in b.rosters.values() for k, _ in r}
    assert set(a.pool) | held_a == set(b.pool) | held_b and not set(b.pool) & held_b
    wa, wb = rn.replay_world(a, lines, 1, SEED, 4), rn.replay_world(b, lines, 1, SEED, 4)
    for t in IDS:
        for day in (0, 30, 90):
            assert (
                wa.market_rng(t, day).random(4).tolist() == wb.market_rng(t, day).random(4).tolist()
            )


@pytest.mark.parametrize(
    "rules", [shapes.PLAIN, POINTS, HELD], ids=["categories", "points", "held"]
)
def test_every_seat_fills_its_spots_in_a_points_league_and_with_held_slots(season, rules):
    """A held slot starts the season empty and the draft takes the active spots only, so under
    the handicap every seat holds the active spots, the seat's last picks among them; a points
    league values the draft on its table and the handicap the same way."""
    got, calls = leagues(season, 2, rules=rules)
    spots = sum(1 for s in got["a"].roster_slots if s not in sst.HELD)
    assert spots == 13 and len(got["a"].roster_slots) == 13 + len(rules.held)
    rosters = by_pick(got["a"].rosters)
    assert all(len(r) == spots for r in rosters.values())
    assert rosters == drafted_by_turns(calls[0][1], turns_of(spots, seat_of(4), 2))
    assert (got["a"].scoring == "points") == (rules.scoring == "points")


def test_a_pair_on_two_beliefs_drafts_under_the_handicap_and_shares_where_the_drafts_agree(season):
    """Two arms on two forecasters that pass on the same players: two drafts, each under the
    handicap, one league. A ``yahoo`` seat passes by its rostered side as a ``bbm`` seat does:
    one draft, one league. A forecaster with no line for the seat's first pick parts the pair,
    both drafts under the handicap among the same rivals' boards."""
    projection, mirrored = season[3], season[5]
    me = seat_of(4)
    both, calls = leagues(season, 2, arms=ARMS)
    assert both["a"] is both["b"] and len(calls) == 2
    assert [c[0][0].handicap for c in calls] == [2, 2]
    first = both["a"].rosters[me][0][0]
    fewer = {k: v for k, v in mirrored.items() if k != first}
    apart, calls = leagues(season, 2, arms=ARMS, forecasts={"other": fewer})
    assert apart["a"] is not apart["b"] and [c[0][0].handicap for c in calls] == [2, 2]
    assert all(calls[0][1][t] == calls[1][1][t] for t in IDS if t != me)
    assert all(k != first for k, _ in apart["b"].rosters[me])
    whole = {"first": projection, "yahoo(second else first)": projection}
    split, calls = leagues(season, 2, arms=SYSTEMS, forecasts=whole, split=SPLITS)
    assert split["a"] is split["b"] and len(calls) == 1 and calls[0][0][0].handicap == 2


def test_a_room_s_draft_under_a_handicap_is_refused_in_the_core(season):
    """A room's draft names an arm in every seat; a handicap is one seat's, so ``adp.Draft``
    refuses it whatever the command lets through (the command refuses ``--seats`` first)."""
    projection, table = season[3], season[4]
    arms = {"R": SimpleNamespace(forecaster=None), "S": SimpleNamespace(forecaster=None)}
    args = (arms, ("R", "S"), "prior", projection, {}, SEED, 6)
    assert ss.room_draft((table.picks, SPREAD, adp.MARKET_DRAFT, 0), *args).handicap == 0
    with pytest.raises(ValueError, match="this draft names 12 seat"):
        ss.room_draft((table.picks, SPREAD, adp.MARKET_DRAFT, 1), *args)
    assert ss.handicap_of(None) == 0
    assert ss.handicap_of((table.picks, SPREAD, adp.MARKET_DRAFT)) == 0
    assert ss.handicap_of((table.picks, SPREAD, adp.MARKET_DRAFT, 3)) == 3


# --------------------------------------------------------------------------- the command
def replay(data, *extra: str):
    """A pair's run under the table, ranking seat against static, one path: its exit code and
    what it printed."""
    argv = ["--data", str(data), "--rooms", "0", "replay", "--seasons", "2024", "--seed", "5"]
    argv += ["--arms", str(data / "R.json"), str(data / "S.json"), "--paths", "1"]
    argv += ["--workers", "1", *extra]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(argv)
    return code, buf.getvalue()


@pytest.mark.parametrize(
    ("flags", "why"),
    [
        (("--seat-handicap", "1"), "--seat-handicap 1 forfeits the arm's seat's picks of a table's draft; --adp none"),
        ((*TABLE, "--seat-draft", "own", "--seat-handicap", "2"), "--seat-handicap 2 is played with the arm's seat drafting as the market does"),
        ((*TABLE, "--seat-handicap", "14"), "--seat-handicap 14: the draft has 13 round(s) in the smallest league"),
        ((*TABLE, "--seat-handicap", "-1"), "--seat-handicap '-1': a whole number of rounds, 0 or more"),
        ((*TABLE, "--seat-handicap", "two"), "--seat-handicap 'two': a whole number of rounds"),
        ((*TABLE, "--seat-handicap", "1.5"), "--seat-handicap '1.5': a whole number of rounds"),
    ],
    ids=["no-table", "own", "past-the-rounds", "negative", "word", "fraction"],
)  # fmt: skip
def test_a_handicap_out_of_its_rule_is_refused_by_name_before_any_path(data, flags, why):
    code, out = replay(data, *flags, "--dry-run")
    assert code == 2 and f"refused: {why}" in out, out
    assert "tasks (" not in out and "belief weights" not in out


def test_a_room_with_a_handicap_is_refused_by_name_before_any_path(data):
    argv = ["--data", str(data), "--rooms", "0", "replay", "--seasons", "2024", "--seed", "5"]
    argv += ["--seats", str(data / "R.json"), str(data / "S.json"), *TABLE]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main([*argv, "--seat-handicap", "1", "--paths", "1", "--dry-run"])
    out = buf.getvalue()
    assert code == 2 and "refused: --seat-handicap 1 handicaps a pair's one seat; a room" in out
    assert "tasks (" not in out


@pytest.mark.parametrize("kind", list(KINDS))
def test_a_path_of_every_kind_of_league_plays_clean_under_the_handicap(data, kind):
    """One path of each kind of league (held slots, a points league, both waivers, both waiver
    rules, both head-to-head formats) with the seat forfeiting two rounds: the line says it,
    the pair shares one draft, the ranking seat lands adds, and the audit finds no breach (a
    breach exits 3)."""
    code, out, counts = dry(data, "R", *KINDS[kind], "--seat-handicap", "2")
    assert code == 0 and "AUDIT" not in out, out
    assert "the arms' seat forfeits its first 2 round(s)" in out
    assert "draft market, the first task: 1 draft(s)" in out
    assert counts["landed"] >= 1, out
    if "continuous" in kind:
        assert counts["claims_won"] == counts["landed"]


def test_a_surrogate_seat_moves_and_plays_clean_under_the_handicap(data):
    """A seat that weighs its categories, in the public leagues' kind (FAAB, continuous waivers,
    a win a category), forfeiting three rounds."""
    code, out, counts = dry(data, "U", *KINDS["faab-continuous-each"], "--seat-handicap", "3")
    assert code == 0 and "AUDIT" not in out, out
    assert "the arms' seat forfeits its first 3 round(s)" in out
    assert "draft market, the first task: 1 draft(s)" in out
    assert counts["landed"] >= 1 and counts["claims_won"] == counts["landed"], out


def test_the_version_says_the_handicap():
    why = ss.REPLAY_VERSION_WHY
    assert (
        why.startswith(f"{ss.REPLAY_VERSION}: ") and "24: the arm's seat's draft handicap: " in why
    )
    mine = why.split("24: ")[1].split("23: dynamic knobs")[0]
    for said in ("--seat-handicap R", "seat_handicap", "refuses a screen", "version 23's"):
        assert said in mine, said
    assert "seat_handicap" in ss.SCREEN_WORLD and "seat_handicap" in ss.WORLD_IF_NAMED
    assert "seat_handicap" not in ss.KIND_FLAGS
