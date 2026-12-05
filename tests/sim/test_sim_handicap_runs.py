"""The arm's seat's draft handicap in the command's records (#172, PR handicap): a replay's, a
screen's and a tune's, at a handicap of 0 (the record of a run that names none, key for key) and
above it; a screen's world names it only above 0, and a tune refuses a screen played at another
handicap. Played on the screen tests' small league (two seats of six slots over three weeks,
``test_sim_screen_run.small``), so a pair's path is a second or two; the draft itself and a path
of every kind of league under the handicap are ``test_sim_handicap.py``'s."""

from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path

import pytest

from pickandroll.sim import adp
from pickandroll.sim import cli as ss
from pickandroll.sim import readers as reader
from tests.sim.sim_league import KNOBS, make_data_dir
from tests.sim.test_sim_screen_run import BASE, small  # noqa: F401 - the league made small

#: A run under the table, the seat drafting as the market does (the default).
TABLE = ("--adp", "espn", "--adp-spread", "2,0.1")
#: What two runs of one pair, screen or tune differ in: their names and their times.
WHEN = ("name", "started_at", "finished_at", "timing")


@pytest.fixture(scope="module")
def data(tmp_path_factory) -> Path:
    """The made-up seasons with a wire of 120, a made-up frozen fit, the baseline arm and a
    static seat."""
    folder = make_data_dir(tmp_path_factory.mktemp("handicap"), wire=120)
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


def replay(data: Path, *extra: str) -> tuple[int, str]:
    pair = ("--arms", str(data / "B.json"), str(data / "S.json"))
    return command(data, "replay", "--seasons", "2024", "--seed", "5", *pair, "--paths", "1",
                   "--workers", "1", *TABLE, *extra)  # fmt: skip


def written(out: str) -> dict:
    (line,) = [x for x in out.splitlines() if x.startswith("written: ")]
    return json.loads(Path(line.removeprefix("written: ")).read_text())


def bare(p: dict) -> dict:
    return {k: v for k, v in p.items() if k not in WHEN}


def screen(data: Path, name: str, *extra: str) -> tuple[int, str]:
    argv = ("screen", "--arm", str(data / "B.json"), "--workers", "1", "--seed", "5")
    argv += ("--paths", "2", "--seasons", "2024", "--levers", "weeks_ahead", "--name", name)
    return command(data, *argv, *TABLE, *extra)


def tune(data: Path, *extra: str) -> tuple[int, str]:
    argv = ("tune", "--arm", str(data / "B.json"), "--workers", "1", "--seed", "5")
    argv += ("--paths", "2", "--seasons", "2024", "--confirm", "none")
    return command(data, *argv, *TABLE, *extra)


# --------------------------------------------------------------------------- a replay
def test_rule_1_a_replay_at_a_handicap_of_0_is_the_one_that_names_none(data: Path):
    """``--seat-handicap 0`` and nothing named give one record, key for key but the run's name
    and times: its ``adp`` block names no handicap and its lines say none. Against main's code
    the record is the one before but for the version and its reason (the PR's report)."""
    runs = []
    for extra in ((), ("--seat-handicap", "0")):
        code, out = replay(data, *extra)
        assert code == 0, out
        assert "forfeits its first" not in out
        runs.append(written(out))
    one, two = runs
    assert bare(one) == bare(two)
    assert one["replay_version"] == ss.REPLAY_VERSION == 24
    assert "seat_handicap" not in one["adp"] and "handicap" not in one["adp"]
    assert one["adp"]["pair"] == ss.ADP_SHARED[adp.MARKET_DRAFT]


def test_a_handicapped_replay_names_it_shares_its_draft_and_plays_clean(data: Path):
    """``--seat-handicap 2``: the line says it, the ``adp`` block names it and its rule in
    words, the pair shares its one draft on every path, and the audit voids no path. Its
    outcomes are not the run's without it (the handicap reaches the season)."""
    code, out = replay(data, "--seat-handicap", "2")
    assert code == 0, out
    assert "the arms' seat forfeits its first 2 round(s) and makes them up after the last" in out
    p = written(out)
    assert p["adp"]["seat_handicap"] == 2 and p["adp"]["handicap"] == ss.ADP_HANDICAP
    assert p["adp"]["seasons"]["2024"]["drafts_per_path"] == [1]
    assert p["adp"]["pair"] == ss.ADP_SHARED[adp.MARKET_DRAFT]
    assert p["audit"]["paths_voided"] == 0
    code, out = replay(data)
    assert code == 0, out
    plain = written(out)
    assert p["results"] != plain["results"]
    # The block is the one without a handicap but for its two keys and the season's counts of
    # the drafted players the forecaster does not project (the rivals drafted otherwise).
    same = ("seat_handicap", "handicap", "seasons")
    assert {k: v for k, v in p["adp"].items() if k not in same} == {
        k: v for k, v in plain["adp"].items() if k not in same
    }
    got, before = p["adp"]["seasons"]["2024"], plain["adp"]["seasons"]["2024"]
    assert {k: v for k, v in got.items() if k != "drafted_unprojected"} == {
        k: v for k, v in before.items() if k != "drafted_unprojected"
    }


def test_a_handicap_past_the_small_league_s_rounds_is_refused(data: Path):
    code, out = replay(data, "--seat-handicap", "7", "--dry-run")
    assert code == 2 and "--seat-handicap 7: the draft has 6 round(s) in the smallest" in out
    code, out = replay(data, "--seat-handicap", "6", "--dry-run")
    assert code == 0 and "forfeits its first 6 round(s)" in out, out


# --------------------------------------------------------------------------- a screen and a tune
@pytest.fixture(scope="module")
def screens(data: Path) -> dict[str, dict]:
    """A screen under the table that names no handicap, and one at a handicap of 1."""
    for name, extra in (("h0", ()), ("h1", ("--seat-handicap", "1"))):
        code, out = screen(data, name, *extra)
        assert code == 0, out
    return {name: reader.read_screen(data, name) for name in ("h0", "h1")}


def test_a_screen_s_world_names_the_handicap_only_above_0_and_holds_it(data: Path, screens):
    """A screen that names no handicap records the world it did before; one at 0 is the same
    world (taken up with nothing to play); one at 1 records it, and its pairs' records name it.
    A piece under another handicap than the screen's is refused by name."""
    h0, h1 = screens["h0"], screens["h1"]
    assert set(h0["spec"]["world"]) == set(ss.SCREEN_WORLD) - set(ss.WORLD_IF_NAMED)
    assert h1["spec"]["world"]["seat_handicap"] == 1
    assert {k: v for k, v in h1["spec"]["world"].items() if k != "seat_handicap"} == h0["spec"][
        "world"
    ]
    code, out = screen(data, "h0", "--seat-handicap", "0")
    assert code == 0 and "0 pair(s) to play" in out and "refused" not in out, out
    assert reader.read_screen(data, "h0") == h0
    code, out = screen(data, "h0", "--seat-handicap", "1")
    assert code == 2 and "started with another spec (seat_handicap: started with None, now 1" in out
    code, out = screen(data, "h1")
    assert code == 2 and "started with another spec (seat_handicap: started with 1, now None" in out
    row = next(r for r in h1["rows"] if r.get("file"))
    pair = reader.read_screen_pair(data, "h1", row["key"])
    assert pair is not None and pair["adp"]["seat_handicap"] == 1
    row = next(r for r in h0["rows"] if r.get("file"))
    pair = reader.read_screen_pair(data, "h0", row["key"])
    assert pair is not None and "seat_handicap" not in pair["adp"]


def test_a_tune_refuses_a_screen_played_at_another_handicap(data: Path, screens):
    """A tune takes its order from a screen played at its own handicap only: a screen at 1 for
    a tune at 0 (or naming none), a screen that names none for a tune at 2, each refused by name
    before any pair; at its own it is taken (and the tune goes on to its next question: a
    screen of one lever on two paths may leave no survivor)."""
    for name, extra, played, mine in (
        ("h1", (), 1, 0),
        ("h1", ("--seat-handicap", "0"), 1, 0),
        ("h0", ("--seat-handicap", "2"), 0, 2),
    ):
        code, out = tune(data, "--screen", name, "--dry-run", *extra)
        assert code == 2, out
        assert (
            f"refused: --screen {name}: its arm's seat forfeited {played} draft round(s) "
            f"(--seat-handicap) and this tune's forfeits {mine}" in out
        ), out
    for name, extra in (("h1", ("--seat-handicap", "1")), ("h0", ())):
        code, out = tune(data, "--screen", name, "--dry-run", *extra)
        assert "belief weights fitted in" in out and "forfeited" not in out, out
        assert code == 0 or "refused: the screen" in out and "has no survivor" in out, out


def test_rule_1_a_tune_at_a_handicap_of_0_is_the_one_that_names_none(data: Path):
    """``--seat-handicap 0`` and nothing named give one tune record but its name and times: its
    spec's world names no handicap. At 1 the spec's world names it and its pairs' records do."""
    recs = []
    for name, extra in (("t-none", ()), ("t-0", ("--seat-handicap", "0"))):
        code, out = tune(data, "--levers", "weeks_ahead", "--name", name, *extra)
        assert code == 0, out
        recs.append(reader.read_tune(data, name))
    one, two = recs
    assert {k: v for k, v in bare(one).items() if k != "spec"} == {
        k: v for k, v in bare(two).items() if k != "spec"
    }
    assert one["spec"] == two["spec"]
    assert set(one["spec"]["world"]) == set(ss.SCREEN_WORLD) - set(ss.WORLD_IF_NAMED)
    code, out = tune(data, "--levers", "weeks_ahead", "--name", "t-1", "--seat-handicap", "1")
    assert code == 0, out
    rec = reader.read_tune(data, "t-1")
    assert rec["spec"]["world"]["seat_handicap"] == 1
    step = rec["steps"][0]["values"][0]
    pair = reader.read_tune_pair(data, "t-1", step["file"].removesuffix(".json"))
    assert pair is not None and pair["adp"]["seat_handicap"] == 1


def test_screen_unfit_reads_a_world_that_names_none_as_0():
    """The rule itself: a screen's world without ``seat_handicap`` forfeited none."""
    world = {"grid": "fixed", "league": None, "seasons": [2023]}
    spec = {"arm": BASE, "world": world}
    screen_ = {"name": "s", "left": [], "spec": spec, "league": {"rules": {}}}
    kind = {"shapes": ss.shapes_in_force(world), "rules": {}}
    assert ss.screen_unfit(screen_, BASE, kind, None) is None
    assert ss.screen_unfit(screen_, BASE, kind, None, 0) is None
    assert "forfeited 0 draft round(s)" in str(ss.screen_unfit(screen_, BASE, kind, None, 3))
    named = {**screen_, "spec": {**spec, "world": {**world, "seat_handicap": 3}}}
    assert ss.screen_unfit(named, BASE, kind, None, 3) is None
    assert "forfeited 3 draft round(s)" in str(ss.screen_unfit(named, BASE, kind, None))
    assert ss.world_defaults().seat_handicap is None
