"""SEASON SIM (#172, PR runs view): the lab's Runs tab (``lab/road.py``), in plain words.

Made-up records only (the helpers of ``test_lab.py`` and ``test_lab_results.py``).
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from pathlib import Path

import pytest

from pickandroll.sim import screen as sc
from pickandroll.sim import tune as tn
from pickandroll.sim.lab import model as md
from pickandroll.sim.lab import road
from pickandroll.sim.lab import server as sv
from tests.sim.test_lab import EACH, ENGINE, ONE_WIN, built, on_version, row, screen, tune
from tests.sim.test_lab_results import _second_lever, made_screen

STATIC = Path(md.__file__).with_name("static")

#: The simulator's shorthand a knob's plain line never uses.
SHORTHAND = re.compile(r"\b(tier|arms?|problem|surrogate|B less A|pairs?)\b")


def test_every_knob_has_one_plain_line():
    # Every lever a screen may list has a row in the lab's table, and every row a plain line
    # that says what the knob does for the seat, short and in the seat's words.
    assert {lv.name for lv in sc.LEVERS} <= set(md.LEVERS)
    for name, lv in md.LEVERS.items():
        plain = lv.get("plain")
        assert plain and plain == plain.strip() and len(plain) <= 120, name
        assert not SHORTHAND.search(plain), (name, plain)
        assert lv["words"] != plain, name  # the code's words stay, for the hover
    assert md.lever_plain("daily_cap") == md.LEVERS["daily_cap"]["plain"]
    assert md.lever_plain("no-such-knob") is None
    # Each line says who acts: these two once had no subject (the lead's review of 409e2dd).
    for name in ("min_gain", "weeks_ahead"):
        assert "the seat" in md.LEVERS[name]["plain"], name


def test_a_screen_s_board_numbers_each_test_and_says_it_moved_one_knob_alone():
    m = built([made_screen()])
    b = m["road"]["boards"]["s-made"]
    P, B = b["played"], b["built"]
    # The count of separate tests, and that each moves one knob alone.
    assert P["tests"] == 10 and P["alone"] == road.ALONE["screen"]
    assert "ONE knob" in P["alone"] and P["change"] == road.CHANGE
    # Numbered 1 to N in the chart's order: the knobs' groups, then live's update last.
    order = [x for g in P["groups"] for x in g["marks"]] + [P["engine"]]
    assert [x["test"] for x in order] == list(range(1, 11))
    assert [x["key"] for x in order][:3] == ["base", "up-a", "up-b"]
    up = next(x for x in order if x["key"] == "up-a")
    assert up["alone"] == (
        "Test 2: only Candidate pool size moved, 10 → 20. Same 8 seasons played with and "
        "without it."
    )
    assert up["plain"] == md.LEVERS["pool"]["plain"] and up["code"] == md.LEVERS["pool"]["words"]
    eng = P["engine"]
    assert eng["label"] == road.ENGINE_LABEL and eng["plain"] == road.ENGINE_PLAIN
    assert eng["alone"] == (
        "Test 10: live's update taken whole, on against off (all its settings together). Same 8 "
        "seasons played with and without it."
    )
    # A row with no number says what its state means, in plain words.
    never = next(x for x in order if x["key"] == "never")
    assert (never["state"], never["means"]) == ("not played", road.STATE_MEANS["not played"])
    base = next(x for x in order if x["key"] == "base")
    assert (base["state"], base["means"]) == ("did nothing", road.STATE_MEANS["did nothing"])
    # Built opens on a test: the knob row with the largest change; the knobs as switches, once
    # each, live's update last.
    assert B["chosen"] == "down-4"
    assert [k["knob"] for k in B["knobs"]] == [
        "pool", "min_gain", "daily_cap", "rate_cv", "miss_rate", "rate_shrink",
        "stash_threshold", "guard", "engine",
    ]  # fmt: skip
    # A switch's today is its knob's first row's own today (that row's a).
    assert next(k for k in B["knobs"] if k["knob"] == "pool")["today"] == base_a(order)
    assert "moves" not in B  # no abstract line on a screen's Built
    # The chips in plain words, the code's term on hover, the seed small and last.
    texts = [h["text"] for h in B["held"]]
    assert "8 simulated seasons" in texts and "player projections: preseason" in texts
    assert B["held"][-1]["small"] and B["held"][-1]["text"].startswith("random seed ")
    assert next(h for h in B["held"] if h["text"] == "8 simulated seasons")["code"] == "paths 8"
    # The tiles and the road's headline: the count of separate tests first.
    assert [t["label"] for t in b["read"]["tiles"]][:3] == [
        "clearly better", "clearly worse", "no clear difference",
    ]  # fmt: skip
    (mark,) = [x for x in m["road"]["marks"] if x["run"] == "s-made"]
    assert (mark["headline"]["tests"], mark["headline"]["n"]) == (10, 2)
    assert m["road"]["knob_line"] == road.KNOB_LINE
    # A screen with no bracket test: no bracket axis, no tile of its own, the card's counts.
    card = next(c for c in m["results"]["cards"] if c["name"] == "s-made")["screen"]["counts"]
    assert P["bracket"] is None and mark["headline"]["bracket"] == 0
    assert P["counts"] == {"up": card["up"], "down": card["down"], "level": card["level"],
                           "bracket": 0}  # fmt: skip
    assert road.BRACKET_COUNT not in [t["label"] for t in b["read"]["tiles"]]
    assert not any(x["bracket"] for x in order) and all(x["outcome"] == "matchup_wins"
                                                        for x in order)  # fmt: skip


def seasons_of(bs: list[float], base: float = 5.0) -> dict:
    """A pair's ``by_path`` with one simulated season a change in ``bs`` (A at ``base``)."""
    paths = [{"a": {"matchup_wins": base}, "b": {"matchup_wins": b}} for b in bs]
    return {"by_season": {"2023": {"prior": paths}}}


def test_a_test_s_pop_out_reads_its_own_record():
    s = made_screen()
    s["pairs"]["up-a.json"]["by_path"] = seasons_of([6.0, 4.0, 5.0, 7.0])
    s["pairs"][f"{md.ENGINE_ROW}.json"]["by_path"] = seasons_of([6.0])
    P = built([s])["road"]["boards"]["s-made"]["played"]
    marks = {x["key"]: x for g in P["groups"] for x in g["marks"]} | {"eng": P["engine"]}
    up = marks["up-a"]
    # The change season by season, the way the chart reads it, and how many went each way.
    assert up["seasons"] == {"diffs": [1.0, -1.0, 0.0, 2.0], "better": 2, "worse": 1, "same": 1}
    # Live's update reads on against off, so its seasons are turned the same way.
    assert marks["eng"]["seasons"] == {"diffs": [-1.0], "better": 0, "worse": 1, "same": 0}
    # The playoff odds beside the measure, judged by the same rule; the counts in plain words,
    # today's side and the test's; the record's file.
    assert set(up["odds"]) == {"mean", "se", "look"} and up["odds"]["look"] in road.LOOKS
    assert up["counts"] == [{"what": "adds a week", "today": 1.5, "test": 2.5}]
    assert up["record"] == "up-a.json"
    # A record with no by_path says so (no bars); a row with no number carries no pop-out data.
    assert marks["up-b"]["seasons"] is None
    assert "odds" not in marks["never"] and "days" not in up  # a fresh screen has no situation


def test_a_situation_test_s_pop_out_gives_the_seat_s_days_in_its_situation():
    rows = []
    for where in ("opening", "safe"):
        axis = "phase" if where == "opening" else "standing"
        r = row(f"daily_cap@{axis}.{where}-plus", f"daily_cap@{axis}", 0.4, values=(2, 3))
        r["override"] = f"daily_cap@{axis}.{where}"
        rows.append(r)
    s = screen("s-sit", ONE_WIN, rows)
    days = {"opening": 30, "middle": 50, "run_in": 40, "bracket": 30}
    side = s["pairs"]["daily_cap@phase.opening-plus.json"]["counts"]["by_season"]["2023"]["prior"]
    side["b"] |= {f"days_{w}": {"mean": float(n)} for w, n in days.items()}
    P = built([s])["road"]["boards"]["s-sit"]["played"]
    cells = {c["key"]: c for ln in P["lines"] for c in ln["cells"].values()}
    # The share of the seat's days, on the side with the change, over its axis's days.
    assert cells["daily_cap@phase.opening-plus"]["days"] == 30 / 150
    # A record that counts no days gives none (never a share made up).
    assert cells["daily_cap@standing.safe-plus"]["days"] is None


def base_a(order: list[dict]) -> str:
    return next(x for x in order if x["knob"] == "pool")["values"]["a"]


def test_the_tab_s_fixed_words_carry_no_shorthand():
    words = [road.KNOB_LINE, road.CHANGE, road.HOW_TO_READ, road.TAKES, road.ENGINE_PLAIN]
    words += list(road.ALONE.values()) + list(road.LOOKS.values()) + list(road.ARMS.values())
    words += list(road.STATE_MEANS.values()) + [a["words"] for a in road.ABOUT]
    words += [*road.NOT_SHOWN.values(), road.NO_LIVE, *road.RULE_PLAIN]
    words += [road.BRACKET_LINE, road.BRACKET_COUNT, road.NO_REFERENCE]
    for w in words:
        assert not re.search(r"\b(B less A|paths?|a pair|whisker)\b", w), w


# --------------------------------------------------------------------------- the words' budget
#: Outside pop-outs and the "more" folds, the most characters a block of the tab's text holds.
BUDGET = 140
#: The shorthand never shown on the tab outside a hover (the lead's list, 2026-11-28).
BANNED = re.compile(r"\b(B less A|arms?|paths?|pairs?)\b", re.IGNORECASE)
#: A result's figure: its SE sign, or a signed number as the tab writes one.
FIGURE = re.compile(r"±|(?<![\w→])[+−]\d")
#: Elements whose text is a block of its own; any other is inline in its block.
BLOCK = {
    "p", "div", "li", "ul", "h2", "h3", "td", "th", "tr", "table", "section", "details",
    "summary", "svg", "text", "button", "label",
}  # fmt: skip
VOID = {"br", "input", "img", "hr", "meta", "link"}
#: A chip is an item of its own, not a part of the sentence around it.
CHIPS = {"rv-sw", "rv-hchip", "rv-chip", "rv-count", "badge"}


class Blocks(HTMLParser):
    """The tab's text, block by block, as a reader sees it: no hover (a ``title`` attribute
    is no text, an SVG ``<title>`` is skipped, and the record's exact words, folded under
    ``rv-exact``, are the code's), and, with ``folds``, no pop-out (``rv-pop``),
    no "more" fold (a ``<details>`` beyond its summary) and no clamped preview of one
    (``rv-clamp``)."""

    def __init__(self, folds: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.folds, self.stack, self.blocks = folds, [], []

    def _hidden(self) -> bool:
        for tag, flag, _ in reversed(self.stack):
            if flag == "open":
                return False
            if flag == "hover" or (self.folds and flag == "fold"):
                return True
        return False

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        cls = dict(attrs).get("class") or ""
        flag = None
        if tag == "title" or "rv-exact" in cls.split():
            flag = "hover"  # a hover, or the record's exact words under their own fold
        elif tag == "details" or {"rv-pop", "rv-clamp"} & set(cls.split()):
            flag = "fold"
        elif tag == "summary":
            flag = "open"
        chip = bool(CHIPS & set(cls.split()))
        self.stack.append(("chip" if chip else tag, flag, []))

    def handle_startendtag(self, tag, attrs):
        pass

    def handle_endtag(self, tag):
        while self.stack:
            t, _, buf = self.stack.pop()
            if (t in BLOCK or t == "chip") and buf:
                text = " ".join("".join(buf).split())
                if text:
                    self.blocks.append(text)
            if t == tag or (t == "chip" and tag == "span"):
                return

    def handle_data(self, data):
        if not self.stack or self._hidden():
            return
        for t, _, buf in reversed(self.stack):
            if t in BLOCK or t == "chip":
                buf.append(data)
                return


def blocks_of(html: str, folds: bool = True) -> list[str]:
    p = Blocks(folds)
    p.feed(html)
    p.close()
    return p.blocks


def put(root: Path, kind: str, s: dict) -> None:
    d = root / "sim" / kind / s["folder"]
    d.mkdir(parents=True, exist_ok=True)
    (d / ("screen.json" if kind == "screens" else "tune.json")).write_text(json.dumps(s["record"]))
    for f, p in s["pairs"].items():
        (d / f).write_text(json.dumps(p))


def made_root(root: Path) -> Path:
    """A data root of made-up records (a fresh screen with every kind of row; a situation
    screen in play, its piece open and tests left; a tune; a tune stopped between pieces) and
    made-up notes: the road's stations, the stands, a long reading of the lead's and a short
    one. Returns the notes' path."""
    fresh = made_screen("s-fresh")
    fresh["pairs"]["up-a.json"]["by_path"] = seasons_of([6.0, 4.0, 5.0, 7.0])
    put(root, "screens", fresh)
    rows, k = [], 0
    for tag, vals in (("plus", (2, 3)), ("minus", (2, 1))):
        for axis, where in (("phase", "opening"), ("phase", "bracket"), ("standing", "line")):
            k += 1
            key = f"daily_cap@{axis}.{where}-{tag}"
            mean = [0.3, 0.0, 0.9][k - 1] if k <= 3 else None
            status = "played" if mean is not None else "to play"
            r = row(key, f"daily_cap@{axis}", mean, values=vals, status=status)
            r["override"] = f"daily_cap@{axis}.{where}"
            if where == "bracket" and mean is not None:
                bracketed(r, (0.04, 0.01))
            rows.append(r)
    left = [r["key"] for r in rows if r["result"] is None]
    sit = screen(
        "s-sit", ONE_WIN, rows, started="2026-01-03T10:00:00+00:00", finished=None, left=left
    )
    sit["record"]["timing"]["pieces"][0]["played"] = [r["key"] for r in rows if r["result"]]
    side = sit["pairs"]["daily_cap@phase.opening-plus.json"]["counts"]["by_season"]["2023"]
    side["prior"]["b"] |= {f"days_{w}": {"mean": 30.0} for w in ("opening", "middle")}
    side["prior"]["b"] |= {f"days_{w}": {"mean": 30.0} for w in ("run_in", "bracket")}
    put(root, "screens", sit)
    put(root, "tunes", tune("t-made", ONE_WIN))
    paused = _second_lever(tune("t-paused", ONE_WIN))
    paused["record"]["left"] = {"next": "p1-min_gain-up", "stopped": "the piece's minutes ran out"}
    put(root, "tunes", paused)
    notes = root / "notes.json"
    long = "A reading of the lead's, long enough to need its fold: " + "it says more. " * 12
    notes.write_text(
        json.dumps(
            {
                "queue": [
                    {"title": "Situation screens", "what": "made up", "state": "running",
                     "station": "situation"},
                    {"title": "Dynamic stage", "what": "made up", "state": "word",
                     "station": "dynamic"},
                ],
                "stands": {"date": "2026-01-03", "lines": ["the lead's first line", "a second"]},
                "assessments": [
                    {"date": "2026-01-03", "level": "ok", "text": long, "run": "s-fresh"},
                    {"date": "2026-01-03", "level": "watch", "text": "A short reading.",
                     "run": "s-sit"},
                ],
            }
        )
    )  # fmt: skip
    return notes


def made_lab(tmp_path: Path) -> tuple[dict, dict]:
    """The made-up root's model and the situation screen's live view (in play)."""
    notes = made_root(tmp_path / "data")
    lab = sv.Lab(tmp_path / "data", notes=notes, now=lambda: datetime(2026, 1, 3, 11, tzinfo=UTC))
    m = lab.model()
    code, view = lab.screen("s-sit")
    assert code == 200 and view["state"]["state"] == "in play"
    return m, view


def harness(tmp_path: Path, *more: str) -> tuple[dict, dict]:
    """The made-up root's model and the situation screen's live view, through the node harness
    (``more``: its mode and the mode's arguments)."""
    m, view = made_lab(tmp_path)
    (tmp_path / "model.json").write_text(json.dumps(m, default=str))
    (tmp_path / "views.json").write_text(json.dumps({"s-sit": view}, default=str))
    got = subprocess.run(
        ["node", str(Path(__file__).with_name("lab_runs_harness.js")), str(STATIC / "runs.js"),
         str(tmp_path / "model.json"), str(tmp_path / "views.json"), *more],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    return m, json.loads(got.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_tab_keeps_its_words_budget_and_shows_no_shorthand(tmp_path):
    m, out = harness(tmp_path)
    assert set(m["road"]["boards"]) == {"s-fresh", "s-sit", "t-made", "t-paused"}
    assert out["problems"] == []
    assert len(out["pages"]) == 12 and set(out["pops"]) >= {
        "s-fresh/test",
        "s-sit/test",
        "t-made/rule",
    }
    # The pages drew what the budget is about: the knob line, the transport, a fold, a reading.
    every = "".join(out["pages"].values())
    assert road.KNOB_LINE in every and 'id="rv-scrub"' in every and "rv-clamp" in every
    seen = 0
    for where, html in out["pages"].items():
        for b in blocks_of(html):
            seen += 1
            assert len(b) <= BUDGET, (where, len(b), b)
            # A result's figure stands in a tile, a mark or a row, never inside a sentence.
            if b.endswith("."):
                assert not FIGURE.search(b), (where, b)
    assert seen > 200
    # No shorthand anywhere a reader sees without a hover, the pop-outs and folds included.
    for where, html in {**out["pages"], **out["pops"]}.items():
        for b in blocks_of(html, folds=False):
            assert not BANNED.search(b), (where, b)
    # The pop-outs did open (their words are the fold's, outside the budget).
    assert "rv-tpop" in out["pops"]["s-sit/test"] and "rv-tpop" in out["pops"]["s-fresh/test"]
    # The rule's pop-out: the plain steps, and the record's exact words under a tap fold.
    rule = out["pops"]["t-made/rule"]
    assert all(x in unescape(rule) for x in road.RULE_PLAIN) and 'class="rv-exact"' in rule


def test_the_budget_s_reader_skips_hovers_and_folds():
    html = (
        '<div><p title="a hover is no text">seen <b>bold</b></p><svg><title>hover</title>'
        "<text>mark</text></svg><details><summary>more</summary><p>folded</p></details>"
        '<p class="rv-clamp">clamped</p><div class="rv-pop"><p>popped</p></div><br>tail</div>'
    )
    assert blocks_of(html) == ["seen bold", "mark", "more", "tail"]
    assert blocks_of(html, folds=False) == [
        "seen bold", "mark", "more", "folded", "clamped", "popped", "tail",
    ]  # fmt: skip


# --------------------------------------------------------------------------- the road
def screened(name: str, rules: dict, started: str, **kw) -> dict:
    """A finished fresh screen of two rows, started at ``started`` (an hour's piece)."""
    measure = "matchup_wins" if rules is ONE_WIN else "category_wins"
    rows = [
        row("up", "pool", 1.2, 0.5, values=(10, 20), measure=measure),
        row("down", "min_gain", -0.9, 0.4, measure=measure),
    ]
    end = started.replace("T10:", "T11:")
    return screen(name, rules, rows, started=started, finished=end, measure=measure, **kw)


def marks_at(m: dict, station: str, ruleset: str) -> list[dict]:
    return [x for x in m["road"]["marks"] if (x["station"], x["ruleset"]) == (station, ruleset)]


def test_the_road_s_stations_lanes_marks_walk_and_first():
    one = screened("s-one-a", ONE_WIN, "2026-01-02T10:00:00+00:00")
    two = screened("s-one-b", ONE_WIN, "2026-01-04T10:00:00+00:00")
    each = screened("s-each", EACH, "2026-01-01T10:00:00+00:00")
    m = built([two, each, one], [tune("t-one", ONE_WIN)])
    R = m["road"]
    # The stations in the programme's order; "first" left out with no run on it.
    assert [s["key"] for s in R["stations"]] == [k for k, _ in md.ROAD_STATIONS if k != "first"]
    assert [s["label"] for s in R["stations"]] == [v for k, v in md.ROAD_STATIONS if k != "first"]
    # A lane a listed ruleset, in the model's order (here by first run: the EACH one first).
    lanes = [{"ruleset": r["key"], "name": r["name"], "tone": r["tone"]} for r in m["rulesets"]]
    assert R["lanes"] == lanes and len(lanes) == 2
    one_rs, each_rs = (
        m["road"]["boards"]["s-one-a"]["ruleset"],
        m["road"]["boards"]["s-each"]["ruleset"],
    )
    assert [x["ruleset"] for x in lanes] == [each_rs, one_rs]
    # Each run a mark on its station with its state, and its board.
    (t,) = marks_at(m, "tunes", one_rs)
    assert (t["run"], t["state"], t["state_words"], t["kind"]) == (
        "t-one",
        "played",
        "played",
        "tune",
    )
    assert [x["run"] for x in marks_at(m, "fresh", one_rs)] == ["s-one-a", "s-one-b"]
    # An empty mark where a ruleset has no run, later with no queue item naming its station.
    for station in ("tunes", "situation", "dynamic", "exact", "many"):
        (e,) = marks_at(m, station, each_rs)
        assert (e["run"], e["kind"], e["headline"], e["folded"]) == (None, None, None, False)
        assert (e["state"], e["state_words"]) == (road.LATER, road.MARK_WORDS[road.LATER])
    assert not [x for x in R["marks"] if x["station"] == "engine"]  # the line, not a mark
    # The walk: by station, then lane, then start; the tab opens on the newest played.
    assert R["walk"] == ["s-each", "s-one-a", "s-one-b", "t-one"]
    assert R["first"] == "s-one-b"
    # The line the road crosses: the capability log's mark that took in live's update.
    # The notes may order the lanes: the walk follows them within a station.
    order = {one_rs: {"name": "One", "order": 1, "flags": []},
             each_rs: {"name": "Each", "order": 2, "flags": []}}  # fmt: skip
    n = built([two, each, one], [tune("t-one", ONE_WIN)], notes=md.notes_of({"rulesets": order}))
    assert [x["ruleset"] for x in n["road"]["lanes"]] == [one_rs, each_rs]
    assert n["road"]["walk"] == ["s-one-a", "s-one-b", "s-each", "t-one"]
    (mark,) = [c for c in md.cap.LOG if c.id == md.ENGINE_MARK]
    assert R["line"] == {
        "id": md.ENGINE_MARK, "title": mark.title, "date": mark.date,
        "takes_in": list(mark.takes_in),
    }  # fmt: skip


def test_the_road_opens_on_the_run_in_play_else_the_paused_else_the_newest():
    played = screened("s-played", ONE_WIN, "2026-01-09T10:00:00+00:00")
    paused = screened("s-paused", ONE_WIN, "2026-01-02T10:00:00+00:00", left=["down"])
    live = screened("s-live", ONE_WIN, "2026-01-01T10:00:00+00:00", left=["down"])
    live["record"]["timing"]["pieces"][0]["finished_at"] = None
    assert built([played, paused, live])["road"]["first"] == "s-live"
    assert built([played, paused])["road"]["first"] == "s-paused"
    assert built([played])["road"]["first"] == "s-played"
    states = {x["run"]: x["state"] for x in built([played, paused, live])["road"]["marks"]}
    assert (states["s-live"], states["s-paused"]) == (road.IN_PLAY, road.PAUSED)


def test_a_dimmed_mark_keeps_its_pill_solid():
    # The lane's line runs behind the marks: a dimmed mark fades its shape and words, never
    # the pill itself (the lead's review of 409e2dd).
    css = (STATIC / "app.css").read_text()
    rules = re.findall(r"([^{}]*\.rv-mark\.folded[^{}]*)\{([^}]*)\}", css)
    assert rules and all("opacity" not in body or ">" in sel for sel, body in rules), rules


def test_the_road_draws_first_screens_only_when_a_run_stands_there():
    old = on_version(screened("s-old", ONE_WIN, "2026-01-02T10:00:00+00:00"), 21)
    m = built([old], notes=md.notes_of({"engine": ENGINE[3:]}))
    assert m["road"]["stations"][0] == {"key": "first", "label": "First screens"}
    (x,) = [x for x in m["road"]["marks"] if x["run"] == "s-old"]
    assert (x["station"], x["folded"]) == ("first", True)


@pytest.mark.parametrize("state", list(road.FROM_QUEUE))
def test_a_queue_item_s_station_gives_an_empty_mark_its_state(state):
    item = {"title": "t", "what": "w", "state": state, "station": "tunes"}
    other = {"title": "t2", "what": "w", "state": "word"}  # names no station: no mark's
    m = built([screened("s-one", ONE_WIN, "2026-01-02T10:00:00+00:00")],
              notes=md.notes_of({"queue": [item, other]}))  # fmt: skip
    rs = m["road"]["boards"]["s-one"]["ruleset"]
    (e,) = marks_at(m, "tunes", rs)
    assert (e["run"], e["state"]) == (None, road.FROM_QUEUE[state])
    assert e["state_words"] == road.MARK_WORDS[road.FROM_QUEUE[state]]
    (d,) = marks_at(m, "dynamic", rs)
    assert d["state"] == road.LATER
    assert road.FROM_QUEUE == {
        "word": road.WORD, "running": road.NEXT, "later": road.LATER, "planned": road.LATER,
        "done": road.NONE,
    }  # fmt: skip


def test_the_road_has_no_line_when_the_log_has_no_engine_mark(monkeypatch):
    monkeypatch.setattr(md.cap, "LOG", tuple(c for c in md.cap.LOG if c.id != md.ENGINE_MARK))
    m = built([screened("s-one", ONE_WIN, "2026-01-02T10:00:00+00:00")])
    assert m["road"]["line"] is None


def split(key: str, mean: float | None, **kw) -> dict:
    axis, where = key.split("@", 1)[1].split("-", 1)[0].split(".")
    r = row(key, f"daily_cap@{axis}", mean, values=(2, 3), **kw)
    r["override"] = f"daily_cap@{axis}.{where}"
    return r


def test_station_of_each_kind_of_run():
    sc_ = {"kind": "screen"}
    surrogate = [{"lever": "pool", "key": "up", "tier": "surrogate", "played": True}]
    exact = [{"lever": "pool", "key": "up", "tier": "exact", "played": True}]
    both = exact + [{"lever": "min_gain", "key": "dn", "tier": "surrogate", "played": True}]
    unplayed = exact + [{"lever": "min_gain", "key": "dn", "tier": "surrogate", "played": False}]
    sit = [{"lever": "daily_cap@phase", "key": "daily_cap@phase.opening-plus", "tier": "exact",
            "played": True}]  # fmt: skip
    assert road.station_of(sc_ | {"rows": surrogate}, {"folded": False}) == "fresh"
    assert road.station_of(sc_ | {"rows": surrogate}, {"folded": True}) == "first"
    assert road.station_of(sc_ | {"rows": exact}, {"folded": False}) == "exact"
    assert road.station_of(sc_ | {"rows": exact}, {"folded": True}) == "exact"
    assert road.station_of(sc_ | {"rows": both}, {"folded": False}) == "fresh"
    assert road.station_of(sc_ | {"rows": unplayed}, {"folded": False}) == "exact"
    # A split row puts a screen on the situation station, before any other rule.
    assert road.station_of(sc_ | {"rows": sit}, {"folded": True}) == "situation"
    # A lever that is not a split (no situation after its axis) is not one.
    odd = [{"lever": "daily_cap@nowhere", "key": "daily_cap@nowhere.x-plus", "played": True}]
    assert road.station_of(sc_ | {"rows": odd}, {"folded": False}) == "fresh"
    tune_ = {"kind": "tune"}
    static = {"steps": [{"stage": "static"}], "order": [{"lever": "pool"}]}
    assert road.station_of(tune_ | {"record": static}, {}) == "tunes"
    dyn = {"steps": [{"stage": tn.DYNAMIC_STAGE}], "order": [{"lever": "pool"}]}
    assert road.station_of(tune_ | {"record": dyn}, {}) == "dynamic"
    named = {"steps": [], "order": [{"lever": "daily_cap@phase"}]}
    assert road.station_of(tune_ | {"record": named}, {}) == "dynamic"
    assert road.station_of(tune_ | {"record": None}, {}) == "tunes"


def test_a_situation_line_sits_beside_its_ruleset_s_newest_fresh_screen():
    older = screen(
        "s-fresh-old",
        ONE_WIN,
        [row("daily_cap-plus", "daily_cap", 0.2, values=(2, 3))],
        started="2026-01-01T10:00:00+00:00",
        finished="2026-01-01T11:00:00+00:00",
    )
    newer = screen(
        "s-fresh-new",
        ONE_WIN,
        [row("daily_cap-plus", "daily_cap", 4.0, values=(2, 3))],
        started="2026-01-02T10:00:00+00:00",
        finished="2026-01-02T11:00:00+00:00",
    )
    sit = screen(
        "s-sit",
        ONE_WIN,
        [split("daily_cap@phase.opening-plus", 0.4), split("daily_cap@standing.line-plus", -0.3)],
        started="2026-01-03T10:00:00+00:00",
        finished="2026-01-03T11:00:00+00:00",
    )
    alone = screen("s-sit-each", EACH, [split("daily_cap@phase.opening-plus", 0.4,
                                              measure="category_wins")],
                   started="2026-01-03T12:00:00+00:00", finished="2026-01-03T13:00:00+00:00",
                   measure="category_wins")  # fmt: skip
    m = built([newer, sit, older, alone])
    B = m["road"]["boards"]
    P = B["s-sit"]["played"]
    assert B["s-sit"]["station"] == "situation" and B["s-sit"]["kind"] == "situation"
    (line,) = P["lines"]
    # The static reference is the same step's row in the newest fresh screen of the ruleset.
    assert P["static_from"] == "s-fresh-new"
    assert line["static"]["key"] == "daily_cap-plus" and line["static"]["mean"] == 4.0
    # The one axis takes the reference in: its reach (4.0 and its SE) is the widest.
    assert P["domain"] == 4.0 + 0.5
    # The columns: the situations the screen split, the phases first.
    assert [(c["axis"], c["situation"]) for c in P["columns"]] == [
        ("phase", "opening"), ("standing", "line"),
    ]  # fmt: skip
    assert set(line["cells"]) == {"phase.opening", "standing.line"}
    # No bracket column: no axis of its own, no column set apart, every reference kept.
    assert P["bracket"] is None and not any(c["bracket"] for c in P["columns"])
    assert line["no_static"] is None and P["counts"]["bracket"] == 0
    # A ruleset with no fresh screen of its own has no reference (never another ruleset's).
    Q = B["s-sit-each"]["played"]
    assert Q["static_from"] is None and all(ln["static"] is None for ln in Q["lines"])
    assert Q["domain"] == 0.4 + 0.5


# --------------------------------------------------------------------------- a bracket test
def bracketed(r: dict, title: tuple[float, float] | None = (0.0, 0.0)) -> dict:
    """A bracket cell's record as a real one reads: the regular season is over before the
    bracket starts, so every standings' outcome is 0 with SE 0 (no figure clears); the title
    odds ``title``, its mean and SE."""
    for by in r["result"]["cells"].values():
        for c in by.values():
            c["difference"] = {o: {"mean": 0.0, "se": 0.0, "n": 8} for o in md.OUTCOMES}
            c["difference"]["title"] = {"mean": title[0], "se": title[1], "n": 8}
            c["clears"] = False
    r["result"]["survives"] = False
    return r


def no_title(s: dict, key: str) -> None:
    """A screen's row whose record holds no title odds (a record written without them)."""
    (r,) = [r for r in s["record"]["rows"] if r["key"] == key]
    for by in r["result"]["cells"].values():
        for c in by.values():
            del c["difference"]["title"]


def test_a_bracket_test_reads_on_the_title_odds_apart_and_is_counted_apart():
    fresh = screen(
        "s-fresh",
        ONE_WIN,
        [row("daily_cap-plus", "daily_cap", 0.03, 0.02, values=(2, 3)),
         row("daily_cap-minus", "daily_cap", -0.01, 0.02, values=(2, 1))],
        started="2026-01-01T10:00:00+00:00",
        finished="2026-01-01T11:00:00+00:00",
    )  # fmt: skip
    sit = screen(
        "s-sit",
        ONE_WIN,
        [
            split("daily_cap@phase.opening-plus", 0.05, se=0.02),
            split("daily_cap@phase.middle-plus", 0.0, se=0.03),
            bracketed(split("daily_cap@phase.bracket-plus", 0.0, se=0.0), (0.08, 0.02)),
            bracketed(split("daily_cap@phase.bracket-minus", 0.0, se=0.0)),
        ],
        started="2026-01-03T10:00:00+00:00",
        finished="2026-01-03T11:00:00+00:00",
    )
    one = {"a": {"title": 0.125, "matchup_wins": 5.0}, "b": {"title": 0.25, "matchup_wins": 5.0}}
    same = {"a": {"title": 0.125, "matchup_wins": 5.0}, "b": {"title": 0.125, "matchup_wins": 5.0}}
    sit["pairs"]["daily_cap@phase.bracket-plus.json"]["by_path"] = {
        "by_season": {"2023": {"prior": [one, same]}}
    }
    no_title(sit, "daily_cap@phase.bracket-minus")
    m = built([fresh, sit])
    b = m["road"]["boards"]["s-sit"]
    P = b["played"]
    cells = {c["key"]: c for ln in P["lines"] for c in ln["cells"].values()}
    up = cells["daily_cap@phase.opening-plus"]
    brk = cells["daily_cap@phase.bracket-plus"]
    none = cells["daily_cap@phase.bracket-minus"]
    # Told by its axis and situation, not by a zero: the opening's cell is not one, nor the
    # middle's, whose change on the measure is 0 (a level test the measure sees).
    assert (up["bracket"], up["outcome"]) == (False, "matchup_wins")
    zero = cells["daily_cap@phase.middle-plus"]
    assert (zero["bracket"], zero["outcome"], zero["mean"], zero["look"]) == (
        False, "matchup_wins", 0.0, "level")  # fmt: skip
    assert (brk["bracket"], brk["outcome"]) == (True, "title")
    # Its number is the record's title difference and SE, its look by its size above the SE,
    # its seasons on the title odds; no playoff odds (they cannot move either).
    assert (brk["state"], brk["mean"], brk["se"], brk["look"]) == ("played", 0.08, 0.02, "up")
    assert brk["words"] == md.SIDE_WORDS["better"] and brk["odds"] is None
    assert brk["seasons"] == {"diffs": [0.125, 0.0], "better": 1, "worse": 0, "same": 1}
    # A bracket test whose record holds no title odds says so, by name.
    assert (none["state"], none["mean"], none["se"], none["look"]) == (road.NO_TITLE, None, None,
                                                                      None)  # fmt: skip
    assert none["means"] == road.STATE_MEANS[road.NO_TITLE] and "title odds" in none["means"]
    # The bracket's own axis, label and line; the shared axis is the other cells' and the
    # reference's (0.05 and its SE the widest of those, under the bracket's 0.08).
    assert P["bracket"] == {
        "outcome": "title", "label": md.OUTCOMES["title"]["label"], "domain": 0.08 + 0.02,
        "line": road.BRACKET_LINE,
    }  # fmt: skip
    assert P["domain"] == 0.05 + 0.02
    assert [(c["situation"], c["bracket"]) for c in P["columns"]] == [
        ("opening", False), ("middle", False), ("bracket", True),
    ]  # fmt: skip
    # A line of bracket cells alone has no reference: a static step is not a bracket step.
    lines = {ln["tag"]: ln for ln in P["lines"]}
    assert lines["plus"]["static"]["key"] == "daily_cap-plus"
    assert lines["plus"]["no_static"] is None
    assert (lines["minus"]["static"], lines["minus"]["no_static"]) == (None, road.NO_REFERENCE)
    # Counted apart: better, worse and level are of the tests the measure can see.
    assert P["counts"] == {"up": 1, "down": 0, "level": 1, "bracket": 2}
    tiles = {t["label"]: t for t in b["read"]["tiles"]}
    assert [tiles[road.LOOKS[k]]["n"] for k in ("up", "down", "level")] == [1, 0, 1]
    assert (tiles[road.BRACKET_COUNT]["n"], tiles[road.BRACKET_COUNT]["look"]) == (2, None)
    (mark,) = [x for x in m["road"]["marks"] if x["run"] == "s-sit"]
    assert (mark["headline"]["tests"], mark["headline"]["n"], mark["headline"]["bracket"]) == (
        4, 1, 2)  # fmt: skip
    # The board opens on the largest change on the measure, never a bracket test's (another
    # scale).
    assert b["built"]["chosen"] == "daily_cap@phase.opening-plus"


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_tab_draws_a_bracket_test_on_the_title_odds(tmp_path):
    _, out = harness(tmp_path)
    assert out["problems"] == []
    key = "daily_cap@phase.bracket-plus"
    page = unescape(out["pages"]["s-sit/played"])
    # The grid: the bracket's column labelled with its own measure, its cell's number the title
    # odds' (never the standings' 0), its hover on the title odds and why; the line once.
    (head,) = re.findall(r'<th class="rv-brk"[^>]*>.*?</th>', page, flags=re.DOTALL)
    assert "bracket" in head and "title odds" in head
    cell = rf'<td class="rv-gc rv-brk[^"]*" data-rv="row" data-v="{re.escape(key)}".*?</td>'
    (td,) = re.findall(cell, page, flags=re.DOTALL)
    (num,) = re.findall(r'<text class="rv-num"[^>]*>([^<]*)</text>', td)
    assert num == "+4.0 pts" and "0.00" not in td and "matchup" not in td.lower()
    assert "Change in title odds: +4.0 pts ± 1.0 pts" in td and road.BRACKET_LINE in td
    assert page.count(f'<p class="sub rv-brkline">{road.BRACKET_LINE}') == 1
    # The counts: of the tests the measure can see, the bracket's apart, on Read and in the
    # summary; the summary's largest changes are on the measure, so the bracket test is not
    # among them.
    read = unescape(out["pages"]["s-sit/read"])
    assert f"<b>1</b><small>{road.BRACKET_COUNT}</small>" in read
    assert f"<b>1</b> {road.BRACKET_COUNT}" in read  # the Played panel's summary, out of focus
    (summary,) = re.findall(r'<ul class="rv-sum">.*?</ul>', read, flags=re.DOTALL)
    assert "bracket" not in summary and "+0.00" not in summary
    # The road's mark counts it apart on hover.
    assert "1 bracket tests read on title odds" in page
    # Its pop-out: the title odds' tile, the line, no playoff odds.
    pop = unescape(out["pops"]["s-sit/bracket"])
    pop = pop[pop.index('<div class="rv-pop rv-tpop"') :]
    assert "+4.0 pts" in pop and "title odds, clearly better" in pop and road.BRACKET_LINE in pop
    assert "playoff odds" not in pop
    # A screen with no bracket column draws none of it.
    fresh = unescape(out["pages"]["s-fresh/played"]) + unescape(out["pages"]["s-fresh/read"])
    assert "rv-brk" not in fresh and road.BRACKET_COUNT not in fresh
    assert road.BRACKET_LINE not in fresh


def test_a_tune_stopped_between_pieces_on_the_road_and_its_board():
    t = _second_lever(tune("t-paused", ONE_WIN))
    t["record"]["left"] = {"next": "p1-min_gain-up", "stopped": "the piece's minutes ran out"}
    m = built([screened("s-one", ONE_WIN, "2026-01-09T10:00:00+00:00")], [t])
    R = m["road"]
    (x,) = [x for x in R["marks"] if x["run"] == "t-paused"]
    assert (x["station"], x["state"], x["state_words"]) == ("tunes", road.PAUSED,
                                                            "paused between pieces")  # fmt: skip
    assert x["headline"]["done"] == 1 and x["headline"]["listed"] == 2
    # Paused comes before a newer run that is played.
    assert R["first"] == "t-paused"
    b = R["boards"]["t-paused"]
    assert (b["kind"], b["state"], b["state_words"]) == (
        "tune",
        road.PAUSED,
        "paused between pieces",
    )
    assert b["next"].startswith("Searching: 1 of 2 levers searched")
    B = b["built"]
    assert B["levers"] == ["Candidate pool size", "Minimum gain for a move"]
    assert B["rule_plain"] == list(road.RULE_PLAIN) and B["rule"] == tn.SEARCH_RULE
    assert B["takes"] == road.TAKES and B["test"] is not None
    done, now = b["played"]["ladders"]
    assert done["searched"] and not now["searched"] and now["rungs"] == []
    assert any(r["taken"] for r in done["rungs"])
    # The test is not played: no tile, its status instead.
    assert not b["played"]["test"]["played"] and b["read"]["tiles"] == []
    assert b["played"]["test"]["status"] and b["played"]["test"]["verdict"] is None


# --------------------------------------------------------------------------- the statistics
def test_the_census_multiplies_out_a_screen_s_tests_seasons_and_plays():
    m = built([made_screen()])
    b = m["road"]["boards"]["s-made"]
    C = b["census"]
    (line,) = C["lines"]
    # Ten tests listed and one not played: nine play (live's update among them), each on the
    # record's 8 simulated seasons, each season played twice.
    assert [(f["n"], f["label"]) for f in line["factors"]] == [
        (9, road.CENSUS["tests"]), (8, road.CENSUS["seasons"]), (2, road.CENSUS["plays"]),
    ]  # fmt: skip
    assert line["product"] == {"n": 9 * 8 * 2, "label": road.CENSUS["played"]}
    assert (C["not_played"], C["not_played_words"]) == (1, road.CENSUS["not_played"])
    # One season, from the pairs' league: its teams, how many make the playoffs, the weeks.
    assert [(f["n"], f["label"]) for f in C["season"]] == [
        (10, road.CENSUS["teams"]), (4, road.CENSUS["playoff_teams"]),
        (3, road.CENSUS["playoff_weeks"]),
    ]  # fmt: skip
    # Played whole: every test that plays is written, its seasons played (not "so far").
    assert C["so_far"] == {
        "written": {"n": 9, "label": road.CENSUS["written"]}, "of": 9,
        "seasons": {"n": 144, "label": road.CENSUS["played"]},
    }  # fmt: skip
    assert (C["live"], C["per_test"]) == (False, 8)
    # Built's picture draws the same seasons twice; the road's headline carries the product.
    assert (b["built"]["seasons"], b["built"]["plays"]) == (8, 2)
    (mark,) = [x for x in m["road"]["marks"] if x["run"] == "s-made"]
    assert mark["headline"]["seasons"] == 144
    # A test of two cells (two seasons): the cells are a factor of their own.
    rows = [row("a", "pool", 0.4), row("b", "min_gain", -0.2)]
    for r in rows:
        r["result"]["cells"]["2024"] = r["result"]["cells"]["2023"]
    two = built([screen("s-two", ONE_WIN, rows, seasons=(2023, 2024))])["road"]["boards"]["s-two"]
    (line,) = two["census"]["lines"]
    assert [f["n"] for f in line["factors"]] == [2, 8, 2, 2]
    assert line["factors"][2]["label"] == road.CENSUS["cells"]
    assert (line["product"]["n"], two["census"]["per_test"]) == (64, 16)


def test_the_census_of_a_screen_in_play_says_how_far_it_has_come(tmp_path):
    m, _ = made_lab(tmp_path)
    C = m["road"]["boards"]["s-sit"]["census"]
    (line,) = C["lines"]
    # Six tests listed, all to play; three written so far, their seasons played so far.
    assert [f["n"] for f in line["factors"]] == [6, 8, 2] and line["product"]["n"] == 96
    assert C["live"] is True and C["not_played"] == 0
    assert C["so_far"] == {
        "written": {"n": 3, "label": road.CENSUS["written"]}, "of": 6,
        "seasons": {"n": 3 * 8 * 2, "label": road.CENSUS["so_far"]},
    }  # fmt: skip


def test_the_census_of_a_tune_multiplies_out_its_search_then_its_test():
    t = tune("t-made", ONE_WIN)
    for by in t["record"]["confirmation"]["cells"].values():
        for c in by.values():
            c["paths"] = 8
    bare = tune("t-bare", ONE_WIN)  # its test's cells keep no count of seasons
    paused = _second_lever(tune("t-paused", ONE_WIN))
    paused["record"]["left"] = {"next": "p1-min_gain-up", "stopped": "the piece's minutes ran out"}
    m = built([], [t, bare, paused])
    R = m["road"]["boards"]
    search, test = R["t-made"]["census"]["lines"]
    # The search: the values it tried, each on 8 seasons, each season played twice.
    assert search["head"] == road.CENSUS_HEADS["search"]
    assert [(f["n"], f["label"]) for f in search["factors"]] == [
        (2, road.CENSUS["values"]), (8, road.CENSUS["value_seasons"]),
        (2, road.CENSUS["value_plays"]),
    ]  # fmt: skip
    assert search["product"]["n"] == 32
    # Its test: a test a kind of rivals (the record's two), on 8 seasons, played twice.
    assert test["head"] == road.CENSUS_HEADS["test"] and test["pending"] is None
    assert [(f["n"], f["label"]) for f in test["factors"]] == [
        (2, road.CENSUS["checks"]), (8, road.CENSUS["seasons"]), (2, road.CENSUS["check_plays"]),
    ]  # fmt: skip
    assert test["product"]["n"] == 32
    # A record that keeps no count of its test's seasons: no product made up.
    _, none = R["t-bare"]["census"]["lines"]
    assert (none["factors"][1]["n"], none["product"]["n"]) == (None, None)
    # Stopped between pieces: the search so far, and the test's status in place of a product.
    now, waiting = R["t-paused"]["census"]["lines"]
    played = sum(v["status"] == "played" for st in paused["record"]["steps"] for v in st["values"])
    assert now["head"] == road.CENSUS_HEADS["search_now"] and now["factors"][0]["n"] == played
    (card,) = [c for c in m["results"]["cards"] if c["name"] == "t-paused"]
    assert (waiting["factors"], waiting["product"]) == ([], None)
    assert waiting["pending"] == card["tune"]["confirmation"]["status"] and waiting["pending"]


def with_rank(s: dict, key: str, mean: float, se: float) -> None:
    """A screen's row whose final rank moved by ``mean`` (SE ``se``); its pair's side with the
    change moved with it."""
    (r,) = [r for r in s["record"]["rows"] if r["key"] == key]
    r["result"]["cells"]["2023"]["prior"]["difference"]["rank"] = {"mean": mean, "se": se, "n": 8}
    s["pairs"][r["file"]]["results"]["2023"]["prior"]["b"]["rank"]["mean"] = 5.0 + mean


def test_a_test_s_statistics_hold_both_plays_on_every_outcome():
    s = made_screen()
    with_rank(s, "up-a", 1.0, 0.2)  # one place further down the table: worse
    with_rank(s, "down-1", -1.0, 0.2)  # one place up: better
    no_title(s, "up-b")
    P = built([s])["road"]["boards"]["s-made"]["played"]
    marks = {x["key"]: x for g in P["groups"] for x in g["marks"]}
    up = marks["up-a"]
    # A row an outcome, in their order: today's side, the test's, the change and its SE; the
    # outcome the screen reads on marked.
    assert [r["outcome"] for r in up["stats"]] == list(md.OUTCOMES)
    st = {r["outcome"]: r for r in up["stats"]}
    assert st["matchup_wins"] == {
        "outcome": "matchup_wins", "label": "Matchup wins", "lower": None, "reads": True,
        "today": 5.0, "test": 6.2, "change": {"mean": 1.2, "se": 0.5, "look": "up"},
        "state": None,
    }  # fmt: skip
    # Final rank: lower is better, so a rank one place higher reads worse, one lower better.
    assert (st["rank"]["lower"], st["rank"]["reads"]) == (road.LOWER, False)
    assert (st["rank"]["today"], st["rank"]["test"]) == (5.0, 6.0)
    assert st["rank"]["change"] == {"mean": 1.0, "se": 0.2, "look": "down"}
    assert marks["down-1"]["by"]["rank"] == {"mean": -1.0, "se": 0.2, "look": "up"}
    assert st["category_wins"]["change"]["look"] == "level"  # inside its SE
    # The columns, what the screen reads on, what the seat did (today's side and the test's).
    assert (up["columns"], up["reads_on"]) == (road.COLUMNS, road.READS_ON["screen"])
    assert up["did"] == [{"what": "adds a week", "today": 1.5, "test": 2.5}]
    assert up["split_head"] == "season by season, on matchup wins"
    # Live's update reads on against off, and its columns say so.
    assert P["engine"]["columns"] == road.ENGINE_COLUMNS
    # An outcome the record does not hold is said by name, never a 0.
    title = {r["outcome"]: r for r in marks["up-b"]["stats"]}["title"]
    assert (title["change"], title["state"]) == (None, road.NOT_RECORDED)
    assert marks["up-b"]["by"]["title"] == {"mean": None, "se": None, "look": None}
    # The chart's one axis on each outcome, over the tests that read on it.
    assert P["domains"]["matchup_wins"] == 3.0 + 0.5
    assert P["domains"]["rank"] == pytest.approx(1.0 + 0.2)


def test_a_bracket_test_s_statistics_say_it_cannot_move_the_standings(tmp_path):
    m, _ = made_lab(tmp_path)
    b = m["road"]["boards"]["s-sit"]
    P = b["played"]
    cells = {c["key"]: c for ln in P["lines"] for c in ln["cells"].values()}
    brk = cells["daily_cap@phase.bracket-plus"]
    # On the title odds, its change; on every outcome the standings decide, nothing (never 0).
    assert brk["by"]["title"] == {"mean": 0.04, "se": 0.01, "look": "up"}
    others = [o for o in md.OUTCOMES if o != "title"]
    assert all(brk["by"][o] is None for o in others)
    st = {r["outcome"]: r for r in brk["stats"]}
    assert all((st[o]["change"], st[o]["state"]) == (None, road.CANNOT) for o in others)
    assert st["title"]["reads"] and st["title"]["change"]["mean"] == 0.04
    assert brk["reads_on"] == road.READS_ON["bracket"]
    assert "bracket" in road.STATE_MEANS[road.CANNOT]
    # The title odds' axis holds the bracket test; the measure's does not.
    assert P["domains"]["title"] == pytest.approx(0.04 + 0.01)
    assert P["domains"]["matchup_wins"] == pytest.approx(0.9 + 0.5)
    # The largest gain is a knob's test the measure sees, never the bracket's.
    X = b["read"]["extremes"]
    assert (X["gain"]["key"], X["gain"]["situation"]) == (
        "daily_cap@standing.line-plus", road.SITUATION_WORDS["line"])  # fmt: skip
    assert X["loss"] == {"label": road.EXTREMES["loss"], "none": road.NO_EXTREME["loss"]}


def test_read_gives_today_on_every_outcome_the_largest_gain_and_loss_and_the_rule():
    T = built([made_screen()])["road"]["boards"]["s-made"]["read"]
    # Today's settings on every outcome: the baseline play's mean and SE.
    assert [(t["outcome"], t["mean"], t["se"]) for t in T["today"]] == [
        (o, 5.0, 0.3) for o in md.OUTCOMES
    ]
    assert [t["lower"] for t in T["today"]] == [
        road.LOWER if md.OUTCOMES[o]["better"] < 0 else None for o in md.OUTCOMES
    ]
    assert (T["today_head"], T["no_today"]) == (road.TODAY_HEAD, None)
    # The largest gain and loss on the measure: the test's number, name, step and figure.
    g, x = T["extremes"]["gain"], T["extremes"]["loss"]
    assert (g["key"], g["test"], g["name"], g["step"]) == (
        "up-b", 3, "Minimum gain for a move", "0 → 1")  # fmt: skip
    assert (g["mean"], g["se"], g["look"], g["outcome"]) == (2.0, 0.5, "up", "matchup_wins")
    assert (x["key"], x["test"], x["mean"], x["look"]) == ("down-4", 8, -3.0, "down")
    # The rule behind "clearly", and which outcome the counts are on.
    assert T["clearly"] == road.CLEARLY and T["tally_on"] == "the counts, on matchup wins"
    # Live's update is not a knob's test: never the largest gain, even when it is the largest.
    eng = [row("a", "pool", 0.2), row(md.ENGINE_ROW, "later_weeks", -3.0, 0.3)]
    X = built([screen("s-eng", ONE_WIN, eng)])["road"]["boards"]["s-eng"]["read"]["extremes"]
    assert X["gain"]["key"] == "a"
    # None moved it the better way: the tile says so.
    down = [row("d", "pool", -0.4), row("e", "min_gain", -0.1)]
    X = built([screen("s-down", ONE_WIN, down)])["road"]["boards"]["s-down"]["read"]["extremes"]
    assert X["gain"] == {"label": road.EXTREMES["gain"], "none": road.NO_EXTREME["gain"]}
    assert X["loss"]["key"] == "d"
    # A baseline that does not hold an outcome leaves it blank (never a 0).
    s = made_screen()
    for p in s["pairs"].values():
        for by in p["results"].values():
            for c in by.values():
                del c["a"]["title"]
    T = built([s])["road"]["boards"]["s-made"]["read"]
    assert {t["outcome"]: t["mean"] for t in T["today"]}["title"] is None


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_outcome_switch_its_hash_and_a_test_s_statistics_card(tmp_path):
    brk, opening = "daily_cap@phase.bracket-plus", "daily_cap@phase.opening-plus"
    picks = ("s-fresh/up-a", "s-fresh/up-b", f"s-sit/{brk}", f"s-sit/{opening}")
    _, out = harness(tmp_path, "outcomes", *picks)
    assert out["problems"] == []
    O = out["outcomes"]

    def td(page: str, key: str) -> str:
        (got,) = re.findall(
            rf'<td class="rv-gc[^"]*" data-rv="row" data-v="{re.escape(key)}".*?</td>', page,
            flags=re.DOTALL,
        )  # fmt: skip
        return got

    for o, spec in md.OUTCOMES.items():
        page = unescape(O["pages"][f"s-sit/{o}"])
        # The switch: a button an outcome, the chosen one on; lower is better said for rank.
        (sw,) = re.findall(r'<div class="rv-switch".*?</div>', page, flags=re.DOTALL)
        assert re.findall(r'data-v="([^"]+)" class="on', sw) == [o]
        assert (road.LOWER in sw) == (spec["better"] < 0)
        # The hash keeps the outcome; the screen's own measure needs none.
        want = "#runs/s-sit/played" + ("" if o == "matchup_wins" else f"/{o}")
        assert O["hashes"][f"s-sit/{o}"] == {"hash": want, "outcome": o}
        # The bracket test: on the measure, on its title odds apart; on the title odds, on the
        # shared axis; on an outcome the standings decide, "cannot move", never a 0.
        (head,) = re.findall(r'<th class="rv-brk"[^>]*>.*?</th>', page, flags=re.DOTALL)
        cell, other = td(page, brk), td(page, opening)
        if o in ("matchup_wins", "title"):
            assert "+4.0 pts" in cell
            assert ("<small>title odds</small>" in head) == (o == "matchup_wins")
        else:
            assert f"<small>{road.CANNOT}</small>" in head and road.CANNOT in cell
            assert not re.search(r"\d\.\d", cell), (o, cell)
        # Another test reads on the outcome chosen: its own figure there.
        want = "+0.30" if o == "matchup_wins" else "+1.0 pts" if spec["share"] else "+0.01"
        assert want in other, (o, other)
    # A fresh screen's chart says the outcome it is on, and each test's figure is on it.
    for o, spec in md.OUTCOMES.items():
        page = unescape(O["pages"][f"s-fresh/{o}"])
        assert f"each test's change on {spec['label']}" in page
        (g,) = re.findall(r'<g class="rv-row[^"]*" data-rv="row" data-v="up-a">.*?</g>', page,
                          flags=re.DOTALL)  # fmt: skip
        (fig,) = re.findall(r'<text class="rv-fig[^"]*"[^>]*>([^<]*)</text>', g)
        want = (
            "+1.20 ± 0.50"
            if o == "matchup_wins"
            else "+1.0 pts ± 2.0 pts"
            if spec["share"]
            else "+0.01 ± 0.02"
        )
        assert fig == want, (o, fig)
    # The switch and the hash: a jump and a panel keep the outcome; the measure drops it; an
    # unknown outcome changes nothing.
    st = {s["name"]: s for s in O["steps"]}
    assert (st["opened"]["hash"], st["opened"]["outcome"]) == ("#runs/s-fresh/played",
                                                               "matchup_wins")  # fmt: skip
    assert st["title chosen"]["hash"] == "#runs/s-fresh/played/title"
    assert st["rank chosen"]["hash"] == "#runs/s-fresh/played/rank"
    assert (st["a jump to another screen"]["run"], st["a jump to another screen"]["hash"]) == (
        "s-sit", "#runs/s-sit/played/rank")  # fmt: skip
    assert st["a panel"]["hash"] == "#runs/s-sit/read/rank"
    assert (st["the measure chosen"]["hash"], st["the measure chosen"]["outcome"]) == (
        "#runs/s-sit/read", "matchup_wins")  # fmt: skip
    assert (st["an unknown outcome"]["hash"], st["an unknown outcome"]["outcome"]) == (
        "#runs/s-sit/read", "matchup_wins")  # fmt: skip
    u = st["an unknown outcome in the hash"]
    assert (u["run"], u["outcome"]) == ("s-fresh", "matchup_wins")
    # The census on the board's head: the multiplication, one season, so far while in play.
    sit, fresh = unescape(O["pages"]["s-sit/title"]), unescape(O["pages"]["s-fresh/title"])
    (census,) = re.findall(r'<div class="rv-census">.*?</div></div>', sit, flags=re.DOTALL)
    assert "<b>96</b> <small>seasons played</small>" in census
    assert "<b>3</b> <small>of 6 tests written</small>" in census
    assert "<b>48</b> <small>seasons played so far</small>" in census
    assert "<b>144</b> <small>seasons played</small>" in fresh
    assert "<b>1</b> <small>more listed, not played</small>" in fresh
    assert "<b>10</b> <small>teams</small>" in fresh
    # The statistics card, no click needed: a row an outcome (both plays, the change and its
    # SE), the seasons' split, what the seat did.
    up = unescape(O["cards"]["s-fresh/up-a"])
    assert "Test 2's numbers · 8 seasons both ways" in up
    assert "Matchup wins ◆" in up and "5.00 → 6.20" in up and "+1.20 ± 0.50" in up
    assert "<b>2</b> better" in up and "<b>1</b> the same" in up and "<b>1</b> worse" in up
    assert "adds a week <b>1.5 → 2.5</b>" in up and road.NO_SEASONS not in up
    # A record with no season-by-season results says so by name.
    assert road.NO_SEASONS in unescape(O["cards"]["s-fresh/up-b"])
    # A bracket test: "cannot move" on the four outcomes the standings decide, never a 0.
    card = unescape(O["cards"][f"s-sit/{brk}"])
    card = card[card.index('<div class="rv-stats">') :]
    card = card[: card.index("</table>")]
    assert card.count('<td class="rv-cannot"') == 4 and "Title odds ◆" in card
    assert "+4.0 ± 1.0 pts" in card and not re.search(r"[+−]0\.0", card)
    # A situation test: the share of the seat's days it was in force, with what the seat did.
    days = "in force on <b>25%</b> of the seat's days (the opening)"
    assert days in unescape(O["cards"][f"s-sit/{opening}"])
    # The words' budget and the shorthand rule hold on every outcome and card.
    for where, html in {**O["pages"], **O["cards"]}.items():
        for b in blocks_of(html):
            assert len(b) <= BUDGET, (where, len(b), b)
            if b.endswith("."):
                assert not FIGURE.search(b), (where, b)
        for b in blocks_of(html, folds=False):
            assert not BANNED.search(b), (where, b)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_read_draws_today_the_largest_changes_and_the_rule(tmp_path):
    _, out = harness(tmp_path)
    read = unescape(out["pages"]["s-fresh/read"])
    # In focus: the counts on the measure, the rule as its own tile, the largest gain and loss
    # by test, today's settings on every outcome, the tests written and their seasons.
    assert "the counts, on matchup wins" in read
    assert f'<div class="rv-tile rv-rule"><b>1 SE</b><small>{road.CLEARLY["label"]}</small>' in read
    assert "+2.00</b><small>± 0.50 · largest gain: test 3, Minimum gain for a move 0 → 1" in read
    assert "−3.00</b><small>± 0.50 · largest loss: test 8, Stash threshold 0 → 1" in read
    assert "<b>5.00</b><small>± 0.30 · Final rank, lower is better</small>" in read
    assert "<b>9</b> of 9 tests written" in read and "<b>144</b> seasons played" in read
    # Out of focus: the same numbers, as counts.
    built_ = unescape(out["pages"]["s-fresh/built"])
    assert "<b>1 SE</b> the line for clearly" in built_
    assert "largest gain: test 3, Minimum gain for a move" in built_


# --------------------------------------------------------------------------- the jumping
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_keys_the_hash_a_poll_and_a_model_with_no_road(tmp_path):
    m, out = harness(tmp_path, "jumps")
    assert out["problems"] == []
    R = m["road"]
    W = R["walk"]
    assert W == ["s-fresh", "t-made", "t-paused", "s-sit"] and R["first"] == "s-sit"
    st = {s["name"]: s for s in out["jumps"]}
    # With no run named the tab opens on the run in play; a hash opens on its run and panel.
    assert (st["no run named"]["run"], st["no run named"]["panel"]) == ("s-sit", "played")
    assert (st["a hash"]["run"], st["a hash"]["panel"]) == ("s-fresh", "built")
    # Left and right along the walk, stopping at its ends (where the key is the browser's).
    assert (st["left at the start"]["did"], st["left at the start"]["run"]) == (False, "s-fresh")
    assert [st[f"right {i}"]["run"] for i in range(1, len(W))] == W[1:]
    assert all(st[f"right {i}"]["did"] for i in range(1, len(W)))
    assert st[f"right {len(W) - 1}"]["hash"] == f"#runs/{W[-1]}/built"
    assert (st["right at the end"]["did"], st["right at the end"]["run"]) == (False, W[-1])
    assert (st["left"]["did"], st["left"]["run"]) == (True, W[-2])
    # Nothing with a modifier held, nor from a field.
    for k in ("altKey", "ctrlKey", "metaKey", "shiftKey"):
        assert (st[f"left with {k}"]["did"], st[f"left with {k}"]["run"]) == (False, W[-2]), k
    assert (st["left from a field"]["did"], st["left from a field"]["run"]) == (False, W[-2])
    # Up and down, and 1, 2, 3: the panels.
    panels = [(st[n]["did"], st[n]["panel"]) for n in ("down", "down again", "down at the last",
                                                       "up", "1", "3", "2")]  # fmt: skip
    assert panels == [(True, "played"), (True, "read"), (False, "read"), (True, "played"),
                      (True, "built"), (True, "read"), (True, "played")]  # fmt: skip
    # Escape closes a pop-out, and answers only when it closed one.
    assert st["escape, nothing open"]["did"] is False
    assert (st["escape, the i open"]["did"], st["escape, the i open"]["about"]) == (True, False)
    assert st["a test picked"]["pop"] == "test"
    assert (st["escape, a test open"]["did"], st["escape, a test open"]["pop"]) == (True, None)
    # A hash to a run and a panel; an unknown run falls back to the first; no run named keeps
    # the one in view.
    assert (st["a hash to a run and panel"]["run"], st["a hash to a run and panel"]["panel"]) == (
        W[1], "read")  # fmt: skip
    assert (st["an unknown run"]["run"], st["an unknown run"]["panel"]) == ("s-sit", "played")
    assert st["an unknown run"]["hash"] == "#runs/s-sit/played"
    assert st["no run named again"]["run"] == W[-1]
    # A poll while following live redraws only what the view feeds: the folds the reader
    # opened stay open, the road and the Read panel are not drawn again.
    f = out["folds"]
    assert f["live"] == "s-sit"
    assert f["poll"] == {"polls": 1, "root_drawn": 0, "track_drawn": True, "reading": True,
                         "not": True, "stands": True}  # fmt: skip
    # A redraw, a model built again: still open. Shut by the reader: drawn shut. A jump to
    # another run: its folds start shut, the road's stays open.
    assert f["redraw"] == {"root_drawn": True, "reading": True, "not": True, "stands": True}
    assert f["renew"] == {"reading": True, "not": True, "stands": True, "run": "s-sit",
                          "panel": "played"}  # fmt: skip
    assert f["shut"] == {"not": False, "drawn": True}
    assert (f["jump"]["not"], f["jump"]["stands"], f["jump"]["reading"]) == (False, True, False)
    # A model with no road says so; a road with no run draws the road and says so; no key acts.
    nr = out["no_road"]
    assert "error" not in nr["no road"] and "No road in this model." in nr["no road"]["html"]
    assert (nr["no road"]["key"], nr["no road"]["escape"]) == (False, False)
    assert "error" not in nr["no run"] and road.KNOB_LINE in unescape(nr["no run"]["html"])
    assert unescape(R["none"]) in unescape(nr["no run"]["html"])
    assert (nr["no run"]["key"], nr["no run"]["escape"]) == (False, False)
