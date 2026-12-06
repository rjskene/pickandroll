"""The finish measures in a pair's record (#172, PR measures): beside the five outcomes, by arm and
as the difference, named in words by the league's format; nothing a record held before moves;
an arm against itself differs by nothing; a record without them still reads (a trace, the lab).
Played on the screen tests' small league (two seats of six slots over three weeks, the playoffs
the third, ``test_sim_screen_run.small``) and on the same league with four seats.

With two seats, the seat's all-play is its own matchup every week: so its mean is its matchup
wins over the two regular weeks (its category wins in a league that counts every category), and
with both seats in the playoffs it has no line. With four seats and two playoff teams each path's
margin is checked against its own standings."""

from __future__ import annotations

import contextlib
import io
import json
import shutil
from pathlib import Path

import pytest

from pickandroll.sim import cli as ss
from pickandroll.sim import league as lg
from pickandroll.sim import readers as reader
from pickandroll.sim import run as rn
from pickandroll.sim import shapes
from pickandroll.sim.engine import EACH_CATEGORY, ONE_WIN
from tests.sim.sim_league import KNOBS, make_data_dir
from tests.sim.test_sim_screen_run import BASE, SMALL, small  # noqa: F401 - the league made small

#: The small league's regular weeks: three weeks, the last the playoffs'.
REGULAR = 2
#: The small league with four seats, two of them in the playoffs.
FOUR = shapes.one("fixed", shapes.LeagueShape(4, SMALL.shapes[0].slots, 4, 2, 1))
SIDES = ("a", "b", "difference")


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120, a made-up frozen fit, the baseline arm and a
    static seat."""
    folder = make_data_dir(tmp_path_factory.mktemp("finish"), wire=120)
    fit = folder / "sim" / "fit" / "2026-01-01"
    fit.mkdir(parents=True)
    made_up = {"hold_out": 2025, "parameters": {"refresh_defaults": {"lag": 1}}}
    (fit / "fit.json").write_text(json.dumps(made_up))
    (folder / "B.json").write_text(json.dumps(BASE))
    static = {"name": "S", "tier": "static", "knobs": KNOBS, "opponents": {"kind": "static"}}
    (folder / "S.json").write_text(json.dumps(static))
    return folder


def command(data: Path, *argv: str) -> tuple[int, str]:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = ss.main(["--data", str(data), "--rooms", "0", *argv])
    return code, buf.getvalue()


def replay(data: Path, a: str, b: str, *extra: str) -> dict:
    pair = ("--arms", str(data / f"{a}.json"), str(data / f"{b}.json"))
    code, out = command(data, "replay", "--seasons", "2024", "--seed", "5", *pair, "--paths",
                        "2", "--workers", "1", *extra)  # fmt: skip
    assert code == 0, out
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    return json.loads(Path(line.removeprefix("written: ")).read_text())


def cell(p: dict) -> dict:
    return p["results"]["2024"]["prior"]


@pytest.fixture(scope="module")
def records(data) -> dict[str, dict]:
    """A pair of the baseline against a static seat in each format, and the baseline twice."""
    return {
        "one-win": replay(data, "B", "S"),
        "each-category": replay(data, "B", "S", "--h2h", "each_category"),
        "points": replay(data, "B", "S", "--scoring", "points"),
        "same": replay(data, "B", "B"),
    }


def test_the_finish_measures_sit_beside_the_five_which_do_not_move(records):
    """Each cell keeps the five outcomes as before (by arm and the difference, each the paths'
    mean beside ``by_path``), and the finish measures under its own key, each with its mean, SE
    and count over the paths that stand; the record names them in words."""
    for kind, p in records.items():
        c = cell(p)
        assert set(c) == {"a", "b", "difference", "finish", "paths", "distinct"}
        for side in SIDES:
            assert set(c[side]) == set(rn.METRICS)
            assert set(c["finish"][side]) == set(lg.FINISH)
            for agg in c["finish"][side].values():
                assert set(agg) == {"mean", "se", "n"}
        rows = p["by_path"]["by_season"]["2024"]["prior"]
        for side in ("a", "b"):
            assert set(rows[0][side]) == set(rn.METRICS)  # the paths' outcomes, as before
            for k in rn.METRICS:
                vals = [float(x[side][k]) for x in rows]
                assert c[side][k]["mean"] == pytest.approx(sum(vals) / len(vals)), (kind, k)
        assert p["finish"]["note"] == ss.FINISH_NOTE
        scoring = "points" if kind == "points" else "categories"
        h2h = EACH_CATEGORY if kind == "each-category" else ONE_WIN
        assert p["finish"]["measures"] == ss.finish_words(scoring, h2h)


@pytest.mark.parametrize(
    ("kind", "unit", "words"),
    [
        ("one-win", "matchup_wins", "the share of those matchups it wins (a tie half)"),
        ("each-category", "category_wins", "the categories it wins in one matchup"),
        ("points", "matchup_wins", "matchups it wins on fantasy points"),
    ],
)
def test_with_two_seats_all_play_is_the_seat_s_own_matchups_and_no_line(records, kind, unit, words):
    """Two seats: every week the seat plays the one other team, so its all-play mean is its
    matchup wins (category wins) over the regular weeks, by arm; both seats make the playoffs, so
    no path has a margin."""
    p = records[kind]
    c = cell(p)
    for side in ("a", "b"):
        got = c["finish"][side]["all_play"]
        assert got["n"] == c["paths"]
        assert got["mean"] == pytest.approx(c[side][unit]["mean"] / REGULAR)
        assert c["finish"][side]["playoff_margin"] == {"mean": None, "se": None, "n": 0}
    d = c["finish"]["difference"]["all_play"]["mean"]
    a, b = (c["finish"][s]["all_play"]["mean"] for s in ("a", "b"))
    assert d == pytest.approx(b - a)
    assert words in p["finish"]["measures"]["all_play"]
    standing = "category wins" if kind == "each-category" else "matchup wins"
    assert f"the seat's {standing} (a tie half) less" in p["finish"]["measures"]["playoff_margin"]


def test_an_arm_against_itself_differs_by_nothing(records):
    c = cell(records["same"])
    assert c["finish"]["a"] == c["finish"]["b"]
    got = c["finish"]["difference"]["all_play"]
    assert got == {"mean": 0.0, "se": 0.0, "n": c["paths"]}
    assert all(not v["mean"] for v in c["difference"].values() if v["mean"] is not None)


def test_with_four_seats_each_path_s_margin_is_its_own_line_s(data, monkeypatch):
    """Four seats, two in the playoffs: each path's margin, by arm, is the seat's matchup wins
    less the first team out's when it is in and the last team in's when it is out, read here
    from that path's own standings; the record's mean is the paths' mean."""
    monkeypatch.setitem(ss.GRIDS, "fixed", FOUR)
    seen: list[tuple[lg.SeasonResult, int, dict]] = []
    real = rn.finish_of

    def spy(setup, r, me):
        got = real(setup, r, me)
        seen.append((r.result, me, got))
        return got

    monkeypatch.setattr(rn, "finish_of", spy)
    p = replay(data, "B", "S")
    c = cell(p)
    assert c["paths"] == 4 and len(seen) == 8  # two arms a path
    margins = []
    for result, me, got in seen:
        table = sorted(result.standings, key=lambda s: s.rank)
        mine = next(s for s in table if s.team == me)
        line = table[2] if mine.rank <= 2 else table[1]
        want = (mine.wins + 0.5 * mine.ties) - (line.wins + 0.5 * line.ties)
        assert got["playoff_margin"] == pytest.approx(want)
        assert (want >= 0) if result.outcomes[me].made_playoffs else (want <= 0)
        margins.append(got["playoff_margin"])
    for i, side in enumerate(("a", "b")):
        mine = margins[i::2]
        assert c["finish"][side]["playoff_margin"]["mean"] == pytest.approx(sum(mine) / 4)


def test_a_record_without_the_finish_measures_still_reads(data):
    """A screen's pair record written before the finish measures (stripped of them here) is
    traced as before, its path's outcomes checked, and the lab reads it with nothing refused."""
    argv = ("screen", "--arm", str(data / "B.json"), "--workers", "1", "--seed", "5")
    argv += ("--paths", "2", "--seasons", "2024", "--levers", "weeks_ahead", "--name", "fresh")
    code, out = command(data, *argv)
    assert code == 0, out
    src, dst = reader.screen_dir(data, "fresh"), reader.screen_dir(data, "old")
    shutil.copytree(src, dst)
    pairs = sorted(dst.glob("*.json"))
    stripped = 0
    for path in pairs:
        p = json.loads(path.read_text())
        if "results" not in p:
            continue
        assert "finish" in p
        p.pop("finish")
        for by_label in p["results"].values():
            for c in by_label.values():
                c.pop("finish")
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
