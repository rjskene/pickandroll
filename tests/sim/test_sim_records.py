"""PR records (#172): the adds by week in the price book and in a pair's record, and each path's
finish measures in its ``by_path``. Records only: no figure a record held before moves.

The book's weeks are checked by hand on the rivals tests' made-up table and one league more that
marks none of its own claims. The record's weeks are checked by hand on the counts tests'
scripted run, and on whole pairs against the counts each record already keeps: over a season's
weeks the seat's adds sum to its ``landed`` and average to its ``adds_per_week``, and the two
arms' rivals average to the rivals' row. The pairs cross the rivals' held slots, on and off, with
both waiver kinds, on the screen tests' small league with four seats (two in the playoffs)."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path

import pytest

from pickandroll.sim import bids, shapes
from pickandroll.sim import cli as ss
from pickandroll.sim import counts as ct
from pickandroll.sim import league as lg
from pickandroll.sim import readers as reader
from pickandroll.sim import run as rn
from pickandroll.sim.lab import screen_view as sv
from tests.sim.sim_league import KNOBS, make_data_dir, make_setup
from tests.sim.test_sim_counts import scripted
from tests.sim.test_sim_rivals import table_rows
from tests.sim.test_sim_screen_run import BASE, SMALL, small  # noqa: F401 - the league made small

#: The small league with four seats, two of them in the playoffs (the finish tests' own).
FOUR = shapes.one("fixed", shapes.LeagueShape(4, SMALL.shapes[0].slots, 4, 2, 1))
#: The rivals of every arm here: market rivals on the season, among their best three.
RIVALS = {"kind": "market", "rate": 0.6, "view": "season", "among": 3}
#: Each league the pairs cross the held key with: both waiver kinds, one IL slot.
LEAGUES = {
    "priority": ("--waivers", "priority", "--waiver-days", "2"),
    "faab": ("--waivers", "faab", "--waiver-days", "2", "--budget", "100"),
}


# --------------------------------------------------------------------------- the book
def league_three() -> list[dict[str, str]]:
    """A third league for the made-up table: three teams from Monday 2026-11-02 to Sunday
    2026-11-08, one rival win, and no row of its own team's (it marks none of its claims)."""
    first = table_rows()[-1]
    return [
        {**first, "league": "3", "teams": "3", "at": "2026-11-02T09:00:00", "ours": "", "our_bid": ""},
        {**first, "league": "3", "teams": "3", "at": "2026-11-08T09:00:00", "amount": "1", "ours": "", "our_bid": ""},
    ]  # fmt: skip


def test_the_book_keeps_its_adds_week_by_week_by_hand():
    """League 1's two whole weeks: four rival wins over three rivals, then none, and its own
    team's win in the second; league 2's one (the second): two over two, its own team's win;
    league 3's one (the second): its two rows are both rivals' wins, two over two, and it marks
    no claim of its own, so ``ours`` leaves it out. ``adds`` is as before."""
    rows = [*table_rows(), *league_three()]
    book = bids.book_of(rows, "abc")
    assert sorted(bids.week_adds(rows)) == [0.0, 1.0, 1.0, 4 / 3]
    assert book["adds"]["weeks"] == 4 and book["adds"]["median"] == 1.0
    got = book["adds_by_week"]
    assert got["note"] == bids.BY_WEEK_NOTE and "lower bound" in got["note"]
    one, two = got["weeks"]
    assert (one["week"], one["monday"], one["leagues"]) == (1, "2026-10-26", 1)
    assert one["rivals"] == {"weeks": 1, "q1": 4 / 3, "median": 4 / 3, "q3": 4 / 3, "mean": 4 / 3}
    assert one["ours"] == {"weeks": 1, "q1": 0.0, "median": 0.0, "q3": 0.0, "mean": 0.0}
    assert (two["week"], two["monday"], two["leagues"]) == (2, "2026-11-02", 3)
    assert two["rivals"]["weeks"] == 3 and two["rivals"]["median"] == 1.0
    assert two["rivals"]["mean"] == pytest.approx(2 / 3)
    assert two["ours"] == {"weeks": 2, "q1": 1.0, "median": 1.0, "q3": 1.0, "mean": 1.0}
    # The book's other keys are the ones it held before, and no name reaches it.
    assert set(book) == {*bids.book_of(table_rows(), "abc")} and "adds_by_week" in book
    assert "Anyone" not in json.dumps(book) and "AAA" not in json.dumps(book)


def league_four() -> list[dict[str, str]]:
    """A fourth league for the made-up table: three teams from Monday 2026-11-02 to Sunday
    2026-11-08, two rival wins, and its own team's one claim lost (its ``lost`` row repeating the
    first rival win): its rows mark its claims, and none is won."""
    first = table_rows()[-1]
    return [
        {**first, "league": "4", "teams": "3", "at": "2026-11-02T09:00:00", "amount": "1", "ours": "", "our_bid": ""},
        {**first, "league": "4", "teams": "3", "at": "2026-11-02T09:00:00", "amount": "1", "ours": "lost", "our_bid": "0"},
        {**first, "league": "4", "teams": "3", "at": "2026-11-08T09:00:00", "amount": "1", "ours": "", "our_bid": ""},
    ]  # fmt: skip


def test_a_league_whose_rows_mark_only_lost_claims_reads_ours_zero_by_hand():
    """League 4 marks its own team's claims, but only a lost one: its whole week reads ``ours``
    0 and counts among ``ours``' leagues (a ``lost`` row tells the team apart as a ``won`` row
    does), where league 3, marking none, is left out. Its ``lost`` row repeats a rival's win, so
    its rivals' share is two wins over two rivals, not three."""
    (alone,) = bids.book_of(league_four(), "abc")["adds_by_week"]["weeks"]
    assert (alone["monday"], alone["leagues"]) == ("2026-11-02", 1)
    assert alone["rivals"] == {"weeks": 1, "q1": 1.0, "median": 1.0, "q3": 1.0, "mean": 1.0}
    assert alone["ours"] == {"weeks": 1, "q1": 0.0, "median": 0.0, "q3": 0.0, "mean": 0.0}
    rows = [*table_rows(), *league_three(), *league_four()]
    two = bids.book_of(rows, "abc")["adds_by_week"]["weeks"][1]
    assert (two["monday"], two["leagues"]) == ("2026-11-02", 4)
    # the rivals: league 1's none, two over two in leagues 2, 3 and 4
    assert two["rivals"]["weeks"] == 4 and two["rivals"]["mean"] == pytest.approx(3 / 4)
    # ours: league 1's win, league 2's win and league 4's none (0, 1, 1); league 3 is left out
    assert two["ours"] == {
        "weeks": 3, "q1": 0.5, "median": 1.0, "q3": 1.0, "mean": pytest.approx(2 / 3)
    }  # fmt: skip


def test_a_table_whose_rows_mark_no_claim_of_its_own_has_no_ours_by_week():
    rows = [r for r in [*table_rows(), *league_three()] if r["ours"] != "won"]
    rows = [r for r in rows if r["ours"] != "lost"]
    for w in bids.book_of(rows, "abc")["adds_by_week"]["weeks"]:
        assert w["ours"] == {"weeks": 0, "q1": None, "median": None, "q3": None, "mean": None}


def test_the_book_s_words_name_its_weeks_and_a_book_written_before_reads_as_before():
    book = bids.book_of(table_rows(), "abc")
    words = ss.describe_book(book)
    assert "adds by week:" in words
    assert "week 1 (Monday 2026-10-26, 1 leagues): rivals the median 1.33" in words
    older = {k: v for k, v in book.items() if k != "adds_by_week"}
    assert "adds by week" not in ss.describe_book(older)
    kept = [x for x in words.splitlines() if not x.startswith(("adds by week:", "  week "))]
    assert kept == ss.describe_book(older).splitlines()


# --------------------------------------------------------------------------- the counts by hand
def test_the_adds_by_week_by_hand_on_the_scripted_run():
    """The counts tests' scripted run: team 1 lands two adds in week one and none in week two,
    team 2 one in week two; both weeks are played whole. Their sum is ``landed`` and their mean
    ``adds_per_week``."""
    setup, lines, plans, _, _ = scripted()
    w = rn.replay_world(setup, lines, 1, 1, 0)
    (r,) = rn.simulate(setup, w, [plans])
    assert r.weekly.weeks == (1, 2) and r.weekly.days == (7, 7)
    assert dict(r.weekly.adds) == {1: (2, 0), 2: (0, 1)}
    for t, adds in r.weekly.adds.items():
        assert sum(adds) == r.counts[t]["landed"]
        assert sum(adds) / len(adds) == pytest.approx(r.counts[t]["adds_per_week"])
    assert r.weekly.mean_of([1, 2]) == [1.0, 0.5] and r.weekly.mean_of([3]) is None
    got = rn.adds_by_week(r, 1, [2])
    assert got == {"weeks": [1, 2], "days": [7, 7], "seat": [2.0, 0.0], "rivals": [0.0, 1.0]}


def test_a_setup_whose_first_day_is_not_a_monday_counts_a_short_first_week():
    """A replay's first day is a Monday (``state.weeks_from``), but the tally counts the days it
    is given: the scripted run started on the Wednesday has five simulated days in its first
    week, and the adds still sum to ``landed`` and average to ``adds_per_week``."""
    setup, lines, plans, _, _ = scripted()
    setup = replace(setup, start=setup.start + timedelta(2))
    assert setup.start.weekday() == 2
    w = rn.replay_world(setup, lines, 1, 1, 0)
    (r,) = rn.simulate(setup, w, [plans])
    assert r.weekly.weeks == (1, 2) and r.weekly.days == (5, 7)
    for t, adds in r.weekly.adds.items():
        assert sum(adds) == r.counts[t]["landed"]
        assert sum(adds) / len(adds) == pytest.approx(r.counts[t]["adds_per_week"])


def test_a_cell_s_adds_by_week_are_the_mean_over_its_paths_by_hand():
    """Two paths' task results: the weeks are any path's, each the mean over the paths that
    played it; a side with no rival is None; a result without the key (played before) is left
    out, and a cell of such results has none."""

    def side(weeks, days, seat, rivals):
        return {"weeks": weeks, "days": days, "seat": seat, "rivals": rivals}

    one = {"start": "2023-10-24", "a": side([1, 2], [6, 7], [1.0, 3.0], [0.5, 0.5]),
           "b": side([1, 2], [6, 7], [0.0, 1.0], None)}  # fmt: skip
    two = {"start": "2023-10-24", "a": side([1, 2, 3], [6, 7, 7], [3.0, 1.0, 2.0], [1.5, 0.0, 1.0]),
           "b": side([1, 2, 3], [6, 7, 7], [2.0, 2.0, 2.0], None)}  # fmt: skip
    got = ss.adds_by_week_of([{"adds_by_week": one}, {"adds_by_week": two}, {}])
    assert got == {
        "start": "2023-10-24",
        "weeks": [1, 2, 3],
        "days": [6, 7, 7],
        "a": {"seat": [2.0, 2.0, 2.0], "rivals": [1.0, 0.25, 1.0]},
        "b": {"seat": [1.0, 1.5, 2.0], "rivals": [None, None, None]},
    }
    assert ss.adds_by_week_of([{}, {"a": 1}]) is None
    assert ss.adds_by_week_block({"2024": {"prior": [{}]}}) == {}


def test_a_tally_with_no_day_has_no_week():
    tally = ct.Tally(make_setup(teams=2, spots=6, pool=6, weeks=2, playoff_weeks=1))
    assert tally.by_week() == ct.Weekly((), (), {1: (), 2: ()})


# --------------------------------------------------------------------------- whole pairs
@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120 and a made-up frozen fit; the surrogate seat and a
    static one, each with market rivals that use held slots (``on``) and that do not (``off``)."""
    folder = make_data_dir(tmp_path_factory.mktemp("records"), wire=120)
    fit = folder / "sim" / "fit" / "2026-01-01"
    fit.mkdir(parents=True)
    made_up = {"hold_out": 2025, "parameters": {"refresh_defaults": {"lag": 1}}}
    (fit / "fit.json").write_text(json.dumps(made_up))
    (folder / "B.json").write_text(json.dumps(BASE))
    for key, held in (("on", True), ("off", False)):
        rivals = {**RIVALS, "held": held}
        seat = {**BASE, "name": f"M{key}", "opponents": rivals}
        static = {"name": f"S{key}", "tier": "static", "knobs": KNOBS, "opponents": rivals}
        (folder / f"M{key}.json").write_text(json.dumps(seat))
        (folder / f"S{key}.json").write_text(json.dumps(static))
    return folder


def command(data: Path, *argv: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(["--data", str(data), "--rooms", "0", *argv])
    return code, buf.getvalue()


def replay(data: Path, a: str, b: str, *extra: str) -> dict:
    pair = ("--arms", str(data / f"{a}.json"), str(data / f"{b}.json"))
    code, out = command(data, "replay", "--seasons", "2024", "--seed", "5", *pair, "--paths",
                        "4", "--workers", "1", "--held", "IL=1", *extra)  # fmt: skip
    assert code == 0, out
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    return json.loads(Path(line.removeprefix("written: ")).read_text())


@pytest.fixture(scope="module")
def records(data) -> dict[tuple[str, str], dict]:
    """The surrogate seat against the static one, four seats, in each waiver kind with the
    rivals' held key on and off."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(ss.GRIDS, "fixed", FOUR)
        return {
            (kind, key): replay(data, f"M{key}", f"S{key}", *flags)
            for kind, flags in LEAGUES.items()
            for key in ("on", "off")
        }


def cell(p: dict) -> dict:
    return p["results"]["2024"]["prior"]


def test_each_arm_s_adds_by_week_sum_and_average_to_the_counts_it_keeps(records):
    """By arm, the seat's adds by week sum to its ``landed`` and average to its ``adds_per_week``
    (each a mean over the paths); the two arms' rivals' average to the rivals' row; the weeks
    are the season's three, with their simulated days, and the first day is the season's."""
    moved = 0
    for name, p in records.items():
        block = p["counts"]["adds_by_week"]
        assert block["note"] == ss.ADDS_BY_WEEK_NOTE
        got = block["by_season"]["2024"]["prior"]
        counts = p["counts"]["by_season"]["2024"]["prior"]
        assert got["weeks"] == [1, 2, 3] and len(got["days"]) == 3, name
        # a replay plays from the Monday on or before its opener (``state.weeks_from``): every
        # week has seven simulated days, the first holding the opener and the days before it
        assert date.fromisoformat(got["start"]).weekday() == 0, name
        assert got["days"] == [7, 7, 7], name
        for side in ("a", "b"):
            seat = got[side]["seat"]
            assert len(seat) == 3 and len(got[side]["rivals"]) == 3
            assert sum(seat) == pytest.approx(counts[side]["landed"]["mean"]), (name, side)
            assert sum(seat) / 3 == pytest.approx(counts[side]["adds_per_week"]["mean"])
        both = [(x + y) / 2 for x, y in zip(got["a"]["rivals"], got["b"]["rivals"], strict=True)]
        assert sum(both) / 3 == pytest.approx(counts["rivals"]["adds_per_week"]["mean"]), name
        moved += sum(both) > 0
    assert moved == len(records)  # the market rivals added in every league


def test_each_path_keeps_each_arm_s_finish_measures_beside_its_five(records):
    """``by_path``: each path's five outcomes as before, and each arm's finish measures under the
    path's ``finish``; their mean over the paths is the cell's."""
    for name, p in records.items():
        rows = p["by_path"]["by_season"]["2024"]["prior"]
        c = cell(p)
        assert len(rows) == c["paths"] == 4
        assert p["by_path"]["note"] == ss.BY_PATH_NOTE
        for side in ("a", "b"):
            assert all(set(r[side]) == set(rn.METRICS) for r in rows)
            assert all(set(r["finish"][side]) == set(lg.FINISH) for r in rows)
            for k in lg.FINISH:
                vals = [r["finish"][side][k] for r in rows if r["finish"][side][k] is not None]
                want = c["finish"][side][k]
                assert want["n"] == len(vals), (name, side, k)
                if vals:
                    assert want["mean"] == pytest.approx(sum(vals) / len(vals))


def test_nothing_a_record_held_before_moves(records):
    """A cell keeps the keys it kept, the counts their sides, and ``by_path`` its outcomes."""
    for p in records.values():
        c = cell(p)
        assert set(c) == {"a", "b", "difference", "finish", "paths", "distinct"}
        assert set(p["counts"]) == {"note", "rivals", "by_season", "adds_by_week"}
        assert set(p["counts"]["by_season"]["2024"]["prior"]) == {"a", "b", "rivals"}
        for r in p["by_path"]["by_season"]["2024"]["prior"]:
            assert set(r) == {"path", "a", "b", "finish"}
        assert p["replay_version"] == ss.REPLAY_VERSION


def test_a_record_without_the_new_keys_still_reads(data):
    """A screen's pair records stripped of the adds by week and of each path's finish (as one
    written before PR records) are traced as before, their path's outcomes checked, and the lab
    reads them with nothing refused; the lab's paths of a measure read them as before."""
    argv = ("screen", "--arm", str(data / "B.json"), "--workers", "1", "--seed", "5")
    argv += ("--paths", "2", "--seasons", "2024", "--levers", "weeks_ahead", "--name", "fresh")
    code, out = command(data, *argv)
    assert code == 0, out
    src, dst = reader.screen_dir(data, "fresh"), reader.screen_dir(data, "old")
    shutil.copytree(src, dst)
    stripped = 0
    for path in sorted(dst.glob("*.json")):
        p = json.loads(path.read_text())
        if "results" not in p:
            continue
        before = sv.paths_of(p, "rank")
        assert "adds_by_week" in p["counts"]
        p["counts"].pop("adds_by_week")
        for cells in p["by_path"]["by_season"].values():
            for rows in cells.values():
                for r in rows:
                    r.pop("finish")
        assert sv.paths_of(p, "rank") == before
        path.write_text(json.dumps(p))
        stripped += 1
    assert stripped
    rows = [r for r in json.loads((dst / "screen.json").read_text())["rows"] if r.get("result")]
    code, out = command(data, "trace", "--screen", "old", "--row", rows[0]["key"], "--path", "0")
    assert code == 0, out
    assert "the check: checked" in out
    code, out = command(data, "lab", "--check")
    assert code == 0, out
    assert "refused: 0" in out
