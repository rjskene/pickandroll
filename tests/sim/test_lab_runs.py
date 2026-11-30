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
from urllib.parse import quote

import pytest

from pickandroll.sim import screen as sc
from pickandroll.sim import tune as tn
from pickandroll.sim.lab import model as md
from pickandroll.sim.lab import road
from pickandroll.sim.lab import server as sv
from tests.sim.test_lab import EACH, ENGINE, ONE_WIN, built, on_version, row, screen, tune
from tests.sim.test_lab_results import _second_lever, _tested, made_screen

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
#: The most characters a block of the tab's text holds, outside the reference words (``rv-long``:
#: the lead's reading, where the programme stands, how to read this, a tune's rule step by step).
BUDGET = 140
#: The shorthand never shown on the tab outside a hover (the lead's list, 2026-11-28).
BANNED = re.compile(r"\b(B less A|arms?|paths?|pairs?)\b", re.IGNORECASE)
#: A result's figure: its SE sign, or a signed number as the tab writes one.
FIGURE = re.compile(r"±|(?<![\w→])[+−]\d")
#: Elements whose text is a block of its own; any other is inline in its block.
BLOCK = {
    "p", "div", "li", "ul", "ol", "h2", "h3", "td", "th", "tr", "table", "section", "svg",
    "text", "button", "label",
}  # fmt: skip
VOID = {"br", "input", "img", "hr", "meta", "link"}
#: A chip is an item of its own, not a part of the sentence around it.
CHIPS = {"rv-sw", "rv-hchip", "rv-chip", "rv-count", "badge"}


class Blocks(HTMLParser):
    """The tab's text, block by block, as a reader sees it: no hover (a ``title`` attribute
    is no text, an SVG ``<title>`` is skipped, and the record's exact words, small under
    ``rv-exact``, are the code's), and, with ``folds``, none of the reference words
    (``rv-long``), which are open on the page but outside the budget."""

    def __init__(self, folds: bool) -> None:
        super().__init__(convert_charrefs=True)
        self.folds, self.stack, self.blocks = folds, [], []

    def _hidden(self) -> bool:
        for _, flag, _ in reversed(self.stack):
            if flag == "hover" or (self.folds and flag == "long"):
                return True
        return False

    def handle_starttag(self, tag, attrs):
        if tag in VOID:
            return
        cls = dict(attrs).get("class") or ""
        flag = None
        if tag == "title" or "rv-exact" in cls.split():
            flag = "hover"  # a hover, or the record's exact words, small, in the code's terms
        elif "rv-long" in cls.split():
            flag = "long"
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
    return m, drive(tmp_path, m, {"s-sit": view}, *more)


def drive(tmp_path: Path, m: dict, views: dict, *more: str) -> dict:
    """The Runs tab drawn by the node harness from the model ``m`` and the live views ``views``
    (by folder)."""
    (tmp_path / "model.json").write_text(json.dumps(m, default=str))
    (tmp_path / "views.json").write_text(json.dumps(views, default=str))
    got = subprocess.run(
        ["node", str(Path(__file__).with_name("lab_runs_harness.js")), str(STATIC / "runs.js"),
         str(tmp_path / "model.json"), str(tmp_path / "views.json"), *more],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    return json.loads(got.stdout)


def panel_of(page: str) -> str:
    """The panel of the test in view, out of a page the harness drew (its part, up to its
    section's end)."""
    at = page.index('<div id="rv-test">')
    return page[at : page.index("</section>", at)]


#: Nothing on the tab waits behind a click (the lead's third brief): no fold, no pop-out, no
#: panel to choose, no "more", no "i".
HIDDEN = re.compile(r'<details|rv-pop|rv-clamp|data-rv="(?:panel|more|about|pop|close)"')


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_tab_keeps_its_words_budget_and_shows_no_shorthand(tmp_path):
    m, out = harness(tmp_path)
    assert set(m["road"]["boards"]) == {"s-fresh", "s-sit", "t-made", "t-paused"}
    assert out["problems"] == []
    # Every run as it opens, and every test of both screens put in view by its address.
    assert set(out["pages"]) == set(m["road"]["boards"]) and len(out["tests"]) == 10 + 6
    # The pages drew what the budget is about: the knob line, the transport, a long reading.
    every = "".join(out["pages"].values())
    assert road.KNOB_LINE in every and 'id="rv-scrub"' in every and "it says more." in every
    # Where it stands: its first line on the road's head, every line in the footer.
    for run, html in out["pages"].items():
        html = unescape(html)
        (top,) = re.findall(r'<p class="rv-where rv-long">.*?</p>', html)
        assert "the lead's first line" in top and "a second" not in top, run
        foot = html[html.index('<section class="panel rv-foot">') :]
        assert "the lead's first line" in foot and "a second" in foot, run
    seen = 0
    for where, html in {**out["pages"], **out["tests"]}.items():
        assert not HIDDEN.search(html), where
        for b in blocks_of(html):
            seen += 1
            assert len(b) <= BUDGET, (where, len(b), b)
            # A result's figure stands in a tile, a mark or a row, never inside a sentence.
            if b.endswith("."):
                assert not FIGURE.search(b), (where, b)
        # No shorthand anywhere a reader sees without a hover, the reference words included.
        for b in blocks_of(html, folds=False):
            assert not BANNED.search(b), (where, b)
    assert seen > 1000
    # The tune's rule: the plain steps beside its test, the record's exact words under them.
    tune_ = unescape(out["pages"]["t-made"])
    assert all(x in tune_ for x in road.RULE_PLAIN) and 'class="rv-exact"' in tune_


def test_the_budget_s_reader_skips_hovers_and_the_reference_words():
    html = (
        '<div><p title="a hover is no text">seen <b>bold</b></p><svg><title>hover</title>'
        '<text>mark</text></svg><ul class="rv-long"><li>long</li></ul><p class="rv-long">'
        'longer</p><div class="rv-exact"><p>exact</p></div><br>tail</div>'
    )
    assert blocks_of(html) == ["seen bold", "mark", "tail"]
    assert blocks_of(html, folds=False) == ["seen bold", "mark", "long", "longer", "tail"]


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
    page = unescape(out["pages"]["s-sit"])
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
    # Read, on the strip: of the tests the measure can see, the bracket's apart; the largest
    # changes are on the measure, so the bracket test is not among them.
    (read,) = re.findall(r'<div class="rv-g rv-g4">.*?<p class="rv-rule1">', page, re.DOTALL)
    assert f"<b>1</b><small>{road.BRACKET_COUNT}</small>" in read
    (ext,) = re.findall(r'<div class="rv-tiles rv-exts">.*?</div></div></div>', read, re.DOTALL)
    assert "bracket" not in ext and "+0.00" not in ext and "test 3," in ext
    # The road's mark counts it apart on hover.
    assert "1 bracket tests read on title odds" in page
    # The test in view: its numbers on the title odds (the outcome it reads on), "cannot move"
    # on the four the standings decide, the line, no figure on the standings.
    panel = panel_of(unescape(out["tests"][f"s-sit/{key}"]))
    assert "Title odds ◆" in panel and "+4.0 ± 1.0 pts" in panel and road.BRACKET_LINE in panel
    assert panel.count('<td class="rv-cannot"') == 4 and not re.search(r"[+−]0\.0", panel)
    (odds,) = re.findall(r"<tr><td>Playoff odds.*?</tr>", panel, flags=re.DOTALL)
    assert road.CANNOT in odds and "±" not in odds
    # A screen with no bracket column draws none of it.
    fresh = unescape(out["pages"]["s-fresh"])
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
        (9, road.CENSUS["tests_played"]), (8, road.CENSUS["seasons"]), (2, road.CENSUS["plays"]),
    ]  # fmt: skip
    assert line["product"] == {"n": 9 * 8 * 2, "label": road.CENSUS["played"]}
    assert (C["not_played"], C["not_played_words"]) == (1, road.CENSUS["not_played"])
    # The Played panel's head names the two counts as the census does (the lead's note): ten
    # listed, nine played.
    assert "head" not in C and b["played"]["tests_head"] == {
        "listed": 10, "listed_words": road.TESTS_HEAD["listed"],
        "counted": 9, "counted_words": road.TESTS_HEAD[road.PLAYED],
    }  # fmt: skip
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
    # The cells hold in the seasons so far and in Built's count too (the lead's T5).
    assert two["census"]["so_far"]["seasons"]["n"] == 64 and two["built"]["seasons"] == 16


def test_the_census_of_a_screen_in_play_says_how_far_it_has_come(tmp_path):
    m, _ = made_lab(tmp_path)
    C = m["road"]["boards"]["s-sit"]["census"]
    (line,) = C["lines"]
    # Six tests listed, all to play; three written so far, their seasons played so far. Not
    # finished: the tests to play and the seasons in all (the lead's note), one count a thing.
    assert [f["n"] for f in line["factors"]] == [6, 8, 2] and line["product"]["n"] == 96
    assert line["factors"][0]["label"] == road.CENSUS["tests_to_play"]
    assert line["product"]["label"] == road.CENSUS["in_all"] != road.CENSUS["so_far"]
    assert m["road"]["boards"]["s-sit"]["played"]["tests_head"] is None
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
    # A value its search lists and did not play (the lead's T2): no seasons of it are counted.
    paused["record"]["steps"][0]["values"].append(
        {"key": "pool-far", "nudge": "pool: 10 to 40", "values": {"a": 10, "b": 40},
         "status": sc.NOT_PLAYED, "why": "made-up reason", "result": None}
    )  # fmt: skip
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
    (pc,) = [c for c in m["results"]["cards"] if c["name"] == "t-paused"]
    listed = sum(1 for lv in pc["tune"]["levers"] for v in lv["values"])
    assert listed == played + 1  # the value not played is listed, and not counted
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
        # The address holds the outcome and the test in view (the first played, by default).
        want = f"#runs/s-sit/{o}/{quote(opening)}"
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
    # The switch and the hash: a jump keeps the outcome, the test in view goes back to the run's
    # first; the switch keeps the test in view; an unknown outcome changes nothing.
    st = {s["name"]: s for s in O["steps"]}
    assert (st["opened"]["hash"], st["opened"]["outcome"]) == (
        "#runs/s-fresh/matchup_wins/up-a", "matchup_wins")  # fmt: skip
    assert st["title chosen"]["hash"] == "#runs/s-fresh/title/up-a"
    assert st["rank chosen"]["hash"] == "#runs/s-fresh/rank/up-a"
    assert (st["a jump to another screen"]["run"], st["a jump to another screen"]["hash"]) == (
        "s-sit", f"#runs/s-sit/rank/{quote(opening)}")  # fmt: skip
    assert (st["the measure chosen"]["hash"], st["the measure chosen"]["outcome"]) == (
        f"#runs/s-sit/matchup_wins/{quote(opening)}", "matchup_wins")  # fmt: skip
    assert st["an unknown outcome"]["did"] is False
    assert st["an unknown outcome"]["hash"] == st["the measure chosen"]["hash"]
    u = st["an unknown outcome in the hash"]
    assert (u["run"], u["outcome"], u["pick"]) == ("s-fresh", "matchup_wins", "up-a")
    # A test other than the default in view: an outcome chosen keeps it, in the state and the
    # address (the lead's review of the layout, T5).
    last = st["the last test put in view"]
    assert last["did"] is True and last["pick"] not in (None, "up-a")
    kept = st["rank chosen with it in view"]
    assert (kept["did"], kept["outcome"], kept["pick"]) == (True, "rank", last["pick"])
    assert kept["hash"] == f"#runs/s-fresh/rank/{quote(last['pick'])}"
    # The census on the board's head: the multiplication, one season, so far while in play.
    sit, fresh = unescape(O["pages"]["s-sit/title"]), unescape(O["pages"]["s-fresh/title"])
    (census,) = re.findall(r'<div class="rv-census">.*?</div></div>', sit, flags=re.DOTALL)
    assert "<b>96</b> <small>seasons in all</small>" in census
    assert "<b>6</b> <small>tests to play</small>" in census
    assert "seasons played</small>" not in census  # only "so far" while it plays
    assert "<b>3</b> <small>of 6 tests written</small>" in census
    assert "<b>48</b> <small>seasons played so far</small>" in census
    assert "<b>144</b> <small>seasons played</small>" in fresh
    assert "<b>9</b> <small>tests played</small>" in fresh
    # A finished screen's census draws no "so far" line; one in play does (the lead's T6).
    so_far = f'<span class="k">{road.CENSUS_HEADS["so_far"]}</span>'
    (census_f,) = re.findall(r'<div class="rv-census">.*?</div></div>', fresh, flags=re.DOTALL)
    assert so_far in census and so_far not in census_f
    assert "<b>1</b> <small>more listed, not played</small>" in fresh
    # The Played head says the same two counts by the same names, and so does the road's hover.
    (head,) = re.findall(r'<p class="rv-tests">(.*?)</p>', fresh)
    assert head.startswith("<b>10</b> tests listed, <b>9</b> played · ")
    (head,) = re.findall(r'<p class="rv-tests">(.*?)</p>', sit)
    assert head.startswith("<b>6</b> separate tests · ")
    assert "s-fresh · played · 10 tests listed, 9 played, " in fresh
    assert "<b>10</b> <small>teams</small>" in fresh
    # The test in view's panel, no click needed: a row an outcome (both plays, the change and
    # its SE), the seasons' split, what the seat did (today's side and the test's).
    up = panel_of(unescape(O["cards"]["s-fresh/up-a"]))
    assert "Test 2's numbers · 8 seasons both ways" in up
    assert "Matchup wins ◆" in up and "5.00 → 6.20" in up and "+1.20 ± 0.50" in up
    assert "<b>2</b> better" in up and "<b>1</b> the same" in up and "<b>1</b> worse" in up
    assert "<tr><td>adds a week</td><td>1.5</td><td>2.5</td></tr>" in up
    assert road.NO_SEASONS not in up and "Its record: <code>up-a.json</code>" in up
    # A record with no season-by-season results says so by name.
    assert road.NO_SEASONS in panel_of(unescape(O["cards"]["s-fresh/up-b"]))
    # A bracket test: "cannot move" on the four outcomes the standings decide, never a 0.
    card = panel_of(unescape(O["cards"][f"s-sit/{brk}"]))
    card = card[card.index('<div class="rv-box t-nums">') :]
    card = card[: card.index("</table>")]
    assert card.count('<td class="rv-cannot"') == 4 and "Title odds ◆" in card
    assert "+4.0 ± 1.0 pts" in card and not re.search(r"[+−]0\.0", card)
    # A situation test: its step in the situation, and the share of the seat's days it was in
    # force, with what the seat did.
    sit_ = panel_of(unescape(O["cards"][f"s-sit/{opening}"]))
    assert "Today <b>2</b>. In this test <b>3</b>, in the <b>opening</b> only." in sit_
    assert "The seat spent <b>25%</b> of its days in the opening" in sit_
    assert '<span class="rv-seg lit">opening</span>' in sit_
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
    page = unescape(out["pages"]["s-fresh"])
    # On the strip, no click: the counts on the measure, the rule as its own line, the largest
    # gain and loss by test; today's settings on every outcome as a small table.
    (read,) = re.findall(r'<div class="rv-g rv-g4">.*?</p></div>', page, re.DOTALL)
    assert "Read <small>the counts, on matchup wins</small>" in read
    assert f'<p class="rv-rule1"><b>1 SE</b> {road.CLEARLY["label"]}</p>' in read
    assert "+2.00</b><small>± 0.50 · largest gain: test 3, Minimum gain for a move 0 → 1" in read
    assert "−3.00</b><small>± 0.50 · largest loss: test 8, Stash threshold 0 → 1" in read
    (today,) = re.findall(r'<div class="rv-g rv-g5">.*?</table></div>', page, re.DOTALL)
    assert "<tr><td>Final rank<small>lower is better</small></td><td><b>5.00</b></td>" in today
    assert "<td>± 0.30</td>" in today and today.count("<tr>") == len(md.OUTCOMES)
    # A share's row: its value a percentage, its SE in points (the lead's review, T8).
    for spec in (x for x in md.OUTCOMES.values() if x["share"]):
        row_ = rf"<tr><td>{re.escape(spec['label'])}</td><td><b>\d+\.\d%</b></td><td>± \d+\.\d pts</td></tr>"
        assert re.search(row_, today), (spec["label"], today)
    # The census holds the tests written and their seasons (Read's old line, said once).
    assert "<b>9</b> <small>tests played</small>" in page
    assert "<b>144</b> <small>seasons played</small>" in page


# --------------------------------------------------------------------------- every kind and state
def sit_rows(name: str, played: int, **kw) -> dict:
    """A situation screen of three cells of one line (the opening, the bracket, on the line),
    the first ``played`` of them played; ``kw`` goes to :func:`screen`."""
    rows = []
    for k, (axis, where) in enumerate((("phase", "opening"), ("phase", "bracket"),
                                       ("standing", "line"))):  # fmt: skip
        key = f"daily_cap@{axis}.{where}-plus"
        mean = (0.3, 0.0, 0.9)[k] if k < played else None
        r = row(key, f"daily_cap@{axis}", mean, values=(2, 3),
                status="played" if mean is not None else "to play")  # fmt: skip
        r["override"] = f"daily_cap@{axis}.{where}"
        if where == "bracket" and mean is not None:
            bracketed(r, (0.04, 0.01))
        rows.append(r)
    left = [r["key"] for r in rows if r["result"] is None]
    return screen(name, ONE_WIN, rows, left=left, **kw)


def kinds() -> dict:
    """A board of every kind in every state: a fresh screen played and one in play; a situation
    screen played (with the fresh screen's own test in its first column), paused between
    pieces, in play with nothing played yet, and not started; a tune played and one stopped
    between pieces."""
    fresh = screen("k-fresh", ONE_WIN, [
        row("base", "pool", 0.0, did_nothing=True),
        row("daily_cap-plus", "daily_cap", 0.5, values=(2, 3)),
        row(md.ENGINE_ROW, "later_weeks", -0.8, 0.3),
    ])  # fmt: skip
    live = screen("k-live", ONE_WIN, [
        row("up", "pool", 1.2, 0.5, values=(10, 20)),
        row("down", "min_gain", None, status="to play"),
    ], started="2026-01-01T10:00:00+00:00", finished=None, left=["down"])  # fmt: skip
    t = "2026-01-03T{}:00:00+00:00"
    done = sit_rows("k-sit-done", 3, started=t.format(10), finished=t.format(11))
    paused = sit_rows("k-sit-paused", 1, started=t.format(12), finished=t.format(13))
    none_ = sit_rows("k-sit-none", 0, started=t.format(14), finished=None)
    new = sit_rows("k-sit-new", 0)
    new["record"]["timing"]["pieces"] = []
    stopped = _second_lever(tune("k-tune-stopped", ONE_WIN))
    stopped["record"]["left"] = {"next": "p1-min_gain-up", "stopped": "the piece's minutes ran out"}
    return built([fresh, live, done, paused, none_, new], [tune("k-tune", ONE_WIN), stopped])


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_every_board_kind_and_state_shows_its_strip_and_the_test_in_view_with_no_click(tmp_path):
    """The lead's third brief: on every kind of board, played, in play, paused, stopped between
    pieces or with nothing played, nothing waits behind a click. A screen's strip holds its
    five groups (Built, the settings held, the knobs, Read, today's settings) and a test is in
    view beside Played; a tune's strip its own Built and Read, its ladders beside its test and
    its rule."""
    m = json.loads(json.dumps(kinds(), default=str))
    B = m["road"]["boards"]
    states = {k: (b["kind"], b["state"]) for k, b in B.items()}
    assert states == {
        "k-fresh": ("screen", "played"), "k-live": ("screen", "in play"),
        "k-sit-done": ("situation", "played"), "k-sit-paused": ("situation", "paused"),
        "k-sit-none": ("situation", "in play"), "k-sit-new": ("situation", "next"),
        "k-tune": ("tune", "played"), "k-tune-stopped": ("tune", "paused"),
    }  # fmt: skip
    out = drive(tmp_path, m, {})
    assert out["problems"] == []
    for run, b in B.items():
        page = unescape(out["pages"][run])
        assert not HIDDEN.search(page), run
        assert "undefined" not in page and "NaN" not in page, run
        groups = re.findall(r'<div class="rv-g (rv-g\d)', page)
        want = ["rv-g1", "rv-g2", "rv-g3", "rv-g4"] + ([] if b["kind"] == "tune" else ["rv-g5"])
        assert groups == want, run
        assert '<section class="panel rv-played">' in page and 'id="rv-test"' in page, run
        assert '<section class="panel rv-foot">' in page and road.KNOB_LINE in page, run
        if b["kind"] == "tune":
            # Its ladders on the left; its test and the rule's plain steps on the right.
            assert "rv-ladder" in page and out["state"][run]["pick"] is None
            panel = panel_of(page)
            assert "The test on " in panel and all(x in panel for x in road.RULE_PLAIN), run
            continue
        # A test in view on load: the first played, else the first; its panel says which.
        pick = out["state"][run]["pick"]
        P = b["played"]
        every = [x for g in P.get("groups") or [] for x in g["marks"]] + [P.get("engine")]
        every += [c for ln in P.get("lines") or [] for c in ln["cells"].values()]
        (n,) = [x["test"] for x in every if x and x["key"] == pick]
        assert f"Test {n} of {P['tests']}: " in panel_of(page), run
        assert f'data-v="{pick}"' in page and 'data-rv="test"' in panel_of(page), run
        # Its head names Played, never a side: stacked, the chart is above the panel (N2).
        (thead,) = re.findall(r'<div class="rv-thead"><span class="k">([^<]*)</span>', page)
        assert "Played" in thead and not re.search(r"\b(left|right|above|below)\b", thead), run
    # The default passes over a test with no number: "did nothing" stays, the first played
    # wins; with nothing played, the first test, its state in words and no number.
    assert out["state"]["k-fresh"]["pick"] == "daily_cap-plus"
    for run in ("k-sit-none", "k-sit-new"):
        assert out["state"][run]["pick"] == "daily_cap@phase.opening-plus", run
        panel = panel_of(unescape(out["pages"][run]))
        assert "±" not in panel and road.STATE_MEANS["waiting"] in panel, run
    # A situation screen's first test has nothing numbered before it (its line's first column
    # is passed over).
    assert "◀ first" in panel_of(unescape(out["pages"]["k-sit-done"]))
    # A jump to a run that holds a test of the same key starts on that run's own first test,
    # and so does the way back by its address.
    line = "daily_cap@standing.line-plus"
    j = drive(tmp_path, m, {}, "jump", "k-sit-done", line, "k-sit-paused")["jump"]
    assert j == {"opened": line, "did": True, "after": "daily_cap@phase.opening-plus",
                 "back": "daily_cap@phase.opening-plus"}  # fmt: skip
    # The fresh screen's own test, in the situation screen's first column: in view by a click,
    # never by default nor by up and down.
    static = B["k-sit-done"]["played"]["lines"][0]["static"]
    assert static["key"] == "daily_cap-plus" and not static.get("test")
    assert out["state"]["k-sit-done"]["pick"] == "daily_cap@phase.opening-plus"
    panel = panel_of(unescape(out["tests"]["k-sit-done/daily_cap-plus"]))
    # It stands before the line's first test: nothing before it, test 1 after it.
    assert "All situations at once: Daily add cap" in panel and "Test 1 ▶" in panel
    assert "In this test <b>3</b>. Nothing else changed." in panel and "◀ first" in panel


def css_rule(css: str, selector: str) -> str:
    """The declarations of the first rule whose selector is ``selector`` in ``css`` (the base
    rule, before any media block that sets it again)."""
    return re.findall(r"(?:^|[}\n])\s*" + re.escape(selector) + r"\s*\{([^}]*)\}", css)[0]


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_census_holds_one_row_and_the_test_in_view_stays_in_sight(tmp_path):
    """The user's look of 2551a8e. Built's multiplication is one row of numbers and signs that
    never wraps (a label may break into lines under its own number); its head sits above it.
    Beside a long chart a screen's test in view sticks under the page's header, and scrolls in
    its own box when it is taller than the window; when the panels stack it does not stick. A
    tune's panels stay as they are."""
    m = json.loads(json.dumps(kinds(), default=str))
    out = drive(tmp_path, m, {})
    assert out["problems"] == []
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "app.css").read_text(), flags=re.DOTALL)
    # The census: the row's rule, and every multiplication line holds only its numbers and signs.
    assert "flex-wrap: nowrap" in css_rule(css, ".rv-cline.rv-x")
    assert "flex: none" in css_rule(css, ".rv-x .rv-fac.rv-prod, .rv-x .rv-op")
    assert "max-width" not in css_rule(css, ".rv-x .rv-fac")
    lines = 0
    for run, html in out["pages"].items():
        for ln in re.findall(r'<div class="rv-cline rv-x">(.*?)</div>', html):
            lines += 1
            kids = re.findall(r'<(?:span|i) class="([^"]+)"', ln)
            assert set(kids) <= {"rv-fac", "rv-fac rv-prod", "rv-op"}, (run, kids)
            assert kids[-1] == "rv-fac rv-prod" and kids.count("rv-op") >= 2, run
    assert lines >= len(out["pages"])  # one a screen, two a played tune
    # The test in view: sticky on a screen's board, not on a tune's.
    for run, b in m["road"]["boards"].items():
        stick = '<div class="rv-main rv-stick">' in out["pages"][run]
        assert stick == (b["kind"] != "tune"), run
    rule = css_rule(css, ".rv-main.rv-stick > .rv-tpanel")
    assert "position: sticky" in rule and "overflow-y: auto" in rule and "max-height:" in rule
    assert "var(--rv-top" in rule  # under the page's header, which runs.js measures
    (narrow,) = re.findall(r"@media \(max-width: 1100px\) \{(.*?)\n\}", css, flags=re.DOTALL)
    assert "position: static" in css_rule(narrow, ".rv-main.rv-stick > .rv-tpanel")


def reading_order(b: dict) -> list[dict]:
    """A screen's tests in reading order, as runs.js reads them: a situation screen's lines, each
    its "all situations" cell then its situations; a fresh screen's groups then live's update."""
    P = b["played"]
    if b["kind"] == "situation":
        cells = [[ln.get("static")] + [ln["cells"].get(f"{c['axis']}.{c['situation']}")
                                        for c in P["columns"]] for ln in P["lines"]]  # fmt: skip
        return [m for line in cells for m in line if m]
    return [x for g in P.get("groups") or [] for x in g["marks"]] + (
        [P["engine"]] if P.get("engine") else []
    )


#: A row or a cell of Played that puts its test in view: its tag, its classes and its key.
PICKABLE = re.compile(r'<(td|g) class="((?:rv-gc|rv-row)[^"]*)" data-rv="row" data-v="([^"]+)"')
#: The panel's buttons: before or after, switched off or not, and their words.
BUTTON = re.compile(
    r'data-rv="test" data-v="(-1|1)"( disabled)? aria-label="[^"]+">([^<]+)</button>'
)


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_test_in_view_is_the_one_mark_and_its_buttons_stop_at_either_end(tmp_path):
    """The lead's review of the layout, T1 to T3. With any test put in view by its address, on
    a situation screen's grid and on a fresh screen's chart, exactly one row or cell carries the
    mark, the test in view's (so a pick moves it). The panel's before-button is off at the first
    numbered test and says so, the after-button at the last; between, each names its test."""
    m = json.loads(json.dumps(kinds(), default=str))
    out = drive(tmp_path, m, {})
    assert out["problems"] == []
    seen = {"situation": 0, "screen": 0}
    for run, b in m["road"]["boards"].items():
        if b["kind"] == "tune":
            continue
        order = reading_order(b)
        for i, t in enumerate(order):
            page = unescape(out["tests"][f"{run}/{t['key']}"])
            marked = [(tag, k) for tag, cls, k in PICKABLE.findall(page) if "on" in cls.split()]
            assert marked == [("td" if b["kind"] == "situation" else "g", t["key"])], (
                run,
                t["key"],
            )
            seen[b["kind"]] += 1
            prev = next((x for x in reversed(order[:i]) if x.get("test")), None)
            after = next((x for x in order[i + 1 :] if x.get("test")), None)
            buttons = {
                v: (bool(off), words.strip()) for v, off, words in BUTTON.findall(panel_of(page))
            }
            assert buttons["-1"] == (
                (False, f"◀ Test {prev['test']}") if prev else (True, "◀ first")
            )
            assert buttons["1"] == (
                (False, f"Test {after['test']} ▶") if after else (True, "last ▶")
            )
    assert seen["situation"] >= 6 and seen["screen"] >= 4


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_key_or_a_button_brings_the_test_in_view_into_the_window_a_click_only_when_stacked(
    tmp_path,
):
    """The lead's review of the layout, N1 and T4, as far as a stub's rectangles reach (the
    window 900 high, the page's header 60). Side by side: a click scrolls nothing; a key or the
    panel's button that moves the test in view to a mark below the window, under the header or
    above it scrolls the window by the nearest edge, and a mark in sight stays put. Stacked: a
    click brings the panel into view once; a key or a button leaves the page where it is (the
    reader is on the panel)."""
    _, out = harness(tmp_path, "show")
    assert out["problems"] == []
    S = out["show"]
    want = {
        "side: a click": (True, 0, []),
        "side: down, the mark below the window": (True, 0, [970 - 900 + 8]),
        "side: the button before, the mark under the header": (True, 0, [30 - 60 - 8]),
        "side: down, the mark in sight": (True, 0, []),
        "side: down, the mark above the window": (True, 0, [-200 - 60 - 8]),
        "side: up at the first test": (False, 0, []),
        "stacked: a click": (True, 1, []),
        "stacked: down, the mark below the window": (True, 0, []),
        "stacked: the button after": (True, 0, []),
    }
    assert {k: (v["did"], v["into"], v["by"]) for k, v in S.items()} == want


def test_the_runs_tab_takes_the_whole_width_and_stacks_its_panels_on_a_narrow_page():
    """The lead's review of the layout, T6 and T7: the Runs tab's page is not capped (app.js
    gives it ``wide``), and at 1100 px and below Played and the test in view stack in one column."""
    css = re.sub(r"/\*.*?\*/", "", (STATIC / "app.css").read_text(), flags=re.DOTALL)
    assert "max-width: none" in css_rule(css, "main.wide")
    (narrow,) = re.findall(r"@media \(max-width: 1100px\) \{(.*?)\n\}", css, flags=re.DOTALL)
    assert "grid-template-columns: minmax(0, 1fr)" in css_rule(narrow, ".rv-main, .rv-tstep")
    assert "grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr)" in css_rule(css, ".rv-main")


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_panel_says_a_pending_test_and_the_test_in_play_in_words(tmp_path):
    """A test not yet played, and the one in play, show their step and their state in words,
    no number; the one in play its seasons so far when the run's progress file says them."""
    m, view = made_lab(tmp_path)
    v = timed(view)
    ip = v["in_play"]["key"]
    out = drive(tmp_path, m, {"s-sit": v})
    assert out["problems"] == []
    left = [k for k in out["tests"] if k.startswith("s-sit/") and "minus" in k]
    assert f"s-sit/{ip}" in left and len(left) == 3
    for where in left:
        panel = panel_of(unescape(out["tests"][where]))
        assert "±" not in panel and "Its record" not in panel, where
        assert "Today <b>2</b>. In this test <b>1</b>, in the " in panel, where
        if where == f"s-sit/{ip}":
            assert f'<p class="rv-this-state">in play: {road.STATE_MEANS["in play"]}</p>' in panel
            assert "<b>2</b> of 4 seasons played so far" in panel
        else:
            assert road.STATE_MEANS["waiting"] in panel and "so far" not in panel, where
            assert '<p class="rv-this-state">waiting: ' in panel, where


# --------------------------------------------------------------------------- the jumping
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_keys_the_hash_a_poll_and_a_model_with_no_road(tmp_path):
    m, out = harness(tmp_path, "jumps")
    assert out["problems"] == []
    R = m["road"]
    W = R["walk"]
    assert W == ["s-fresh", "t-made", "t-paused", "s-sit"] and R["first"] == "s-sit"
    st = {s["name"]: s for s in out["jumps"]}
    opening = "daily_cap@phase.opening-plus"
    # With no run named the tab opens on the run in play; a hash opens on its run. A screen
    # opens with a test in view: its first played test in reading order (a tune has none).
    assert (st["no run named"]["run"], st["no run named"]["pick"]) == ("s-sit", opening)
    assert (st["a hash"]["run"], st["a hash"]["pick"]) == ("s-fresh", "up-a")
    assert st["a hash"]["hash"] == "#runs/s-fresh/matchup_wins/up-a"
    # Left and right along the walk, stopping at its ends (where the key is the browser's).
    assert (st["left at the start"]["did"], st["left at the start"]["run"]) == (False, "s-fresh")
    assert [st[f"right {i}"]["run"] for i in range(1, len(W))] == W[1:]
    assert all(st[f"right {i}"]["did"] for i in range(1, len(W)))
    assert (st["right 1"]["pick"], st["right 1"]["hash"]) == (None, "#runs/t-made")
    assert st[f"right {len(W) - 1}"]["hash"] == f"#runs/{W[-1]}/matchup_wins/{quote(opening)}"
    assert (st["right at the end"]["did"], st["right at the end"]["run"]) == (False, W[-1])
    assert (st["left"]["did"], st["left"]["run"]) == (True, W[-2])
    # Nothing with a modifier held, nor from a field; 1, 2, 3 and Escape have no job now.
    for k in ("altKey", "ctrlKey", "metaKey", "shiftKey"):
        assert (st[f"left with {k}"]["did"], st[f"left with {k}"]["run"]) == (False, W[-2]), k
    assert (st["left from a field"]["did"], st["left from a field"]["run"]) == (False, W[-2])
    for k in ("1", "2", "3", "Escape"):
        assert (st[f"key {k}"]["did"], st[f"key {k}"]["run"]) == (False, W[-2]), k
    # Up and down: the test before and after, in reading order, stopping at the ends; a click
    # on a test and the panel's buttons move it too; a key no test has does nothing.
    moves = [(st[n]["did"], st[n]["pick"]) for n in (
        "up at the first test", "down", "down again", "up", "the last test clicked",
        "down at the last test", "the button before", "a key no test has",
    )]  # fmt: skip
    assert moves == [(True, "base"), (True, "up-a"), (True, "up-b"), (True, "up-a"),
                     (True, md.ENGINE_ROW), (False, md.ENGINE_ROW), (True, "never"),
                     (False, "never")]  # fmt: skip
    assert st["down"]["hash"] == "#runs/s-fresh/matchup_wins/up-a"
    assert "Test 2 of 10: " in unescape(st["down"]["test"])  # the panel drawn alone
    assert (st["down on a tune"]["did"], st["down on a tune"]["pick"]) == (False, None)
    # An address with a test lands on it, outcome and all; an old panel address lands on its
    # run (its outcome kept); an unknown test falls back to the first; an unknown run to the
    # first run; no run named keeps the one in view.
    third = "daily_cap@standing.line-plus"
    a = st["an address with a test"]
    assert (a["run"], a["outcome"], a["pick"]) == ("s-sit", "title", third)
    a = st["an old panel address"]
    assert (a["run"], a["pick"], a["hash"]) == (
        "s-fresh",
        "up-a",
        "#runs/s-fresh/matchup_wins/up-a",
    )
    a = st["an old panel address with an outcome"]
    assert (a["run"], a["outcome"], a["hash"]) == ("s-fresh", "rank", "#runs/s-fresh/rank/up-a")
    assert (st["an unknown test"]["pick"], st["an unknown test"]["outcome"]) == ("up-a", "rank")
    assert (st["an unknown run"]["run"], st["an unknown run"]["pick"]) == ("s-sit", opening)
    assert st["no run named again"]["run"] == W[-1]
    # The test in view holds through a pick (drawn in its parts, the root not drawn again), a
    # poll, a step of the playback (shown as of then) and a model built again; a jump resets it.
    h = out["held"]
    assert (h["live"], h["first"]) == ("s-sit", opening)
    p = h["after_pick"]
    assert (p["pick"], p["root_drawn"]) == (h["picked"], 0)
    assert p["hash"] == f"#runs/s-sit/matchup_wins/{quote(h['picked'])}"
    assert f'data-v="{h["picked"]}"' in p["body"] and "rv-kn lit" in p["strip"]
    assert h["poll"] == {"polls": 1, "root_drawn": 0, "track_drawn": True, "pick": h["picked"],
                         "test": p["test"]}  # fmt: skip
    assert (h["scrub"]["pick"], h["scrub"]["t"]) == (h["picked"], 0)
    assert h["picked"] == "daily_cap@standing.line-plus"  # played: a number now, none at 0
    assert "waiting" in h["scrub"]["test"] and "±" not in h["scrub"]["test"] and "±" in p["test"]
    assert (h["renew"]["run"], h["renew"]["pick"]) == ("s-sit", h["picked"])
    assert (h["jump"]["run"], h["jump"]["pick"]) == ("s-fresh", "up-a")
    assert h["back"] == {"run": "s-sit", "pick": opening}
    # A model with no road says so; a road with no run draws the road and says so; no key acts.
    nr = out["no_road"]
    assert "error" not in nr["no road"] and "No road in this model." in nr["no road"]["html"]
    assert (nr["no road"]["key"], nr["no road"]["down"]) == (False, False)
    assert "error" not in nr["no run"] and "The road" in unescape(nr["no run"]["html"])
    assert unescape(R["none"]) in unescape(nr["no run"]["html"])
    assert (nr["no run"]["key"], nr["no run"]["down"]) == (False, False)


# --------------------------------------------------------------------------- the bracket check
@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_knobs_overview_and_checks_read_a_bracket_test_apart(tmp_path):
    """The lead's check of part 2: a bracket test's record holds 0 with SE 0 on every standings
    outcome, which Knobs drew as a level difference "inside the noise", Overview counted among
    the changes tried and Checks counted as a try against luck. In the pure core now: its Knobs
    row is marked ``bracket`` and holds no difference on those outcomes (``cannot``), only the
    title odds' as the record has them; Overview counts it apart and Checks leave it out."""
    notes = made_root(tmp_path / "data")
    lab = sv.Lab(tmp_path / "data", notes=notes, now=lambda: datetime(2026, 1, 3, 11, tzinfo=UTC))
    m = lab.model()
    rows = [r for r in m["knobs"]["rows"] if r["run"] == "s-sit" and r["played"]]
    brk = [r for r in rows if r["bracket"]]
    assert {r["key"] for r in brk} == {"daily_cap@phase.bracket-plus"}
    for r in brk:
        for o in md.OUTCOMES:
            d = r["diff"][o]
            if o == md.BRACKET_OUTCOME:
                assert (d["mean"], d["se"], "cannot" in d) == (0.04, 0.01, False)
            else:
                assert (d["mean"], d["se"], d["cannot"]) == (None, None, True), o
                assert (d["side"], d["clears"], d["ratio"]) == ("none", False, None), o
    # Told by its axis and situation, played or not: the other bracket test is still to play.
    assert {r["key"] for r in m["knobs"]["rows"] if r["bracket"]} == {
        "daily_cap@phase.bracket-plus", "daily_cap@phase.bracket-minus",
    }  # fmt: skip
    assert m["knobs"]["cannot"] == md.CANNOT_MOVE
    # Overview: counted apart, never among the changes tried on the measure, nor in the spark.
    (card,) = [rs for rs in m["rulesets"] if rs["screen"] == "s-sit"]
    done = [r for r in rows if not r["did_nothing"] and not r["bracket"]]
    assert (card["tried"]["done"], card["tried"]["bracket"]) == (len(done), len(brk)) == (2, 1)
    assert card["tried"]["luck"] == pytest.approx(len(done) * md.ONE_SE)
    assert card["tried"]["bracket_words"] == md.BRACKET_COUNT
    assert {x["key"] for x in card["spark"]} == {r["key"] for r in done}
    # Checks: a bracket test is no try against luck, in its ruleset or in all; the rule says so
    # and the panel says the bracket tests apart, with their count (the lead's R1).
    assert card["checks"]["luck"]["tries"] == len(done)
    tries = [r for r in m["knobs"]["rows"] if r["played"] and not r["did_nothing"]]
    assert m["checks"]["all"]["tries"] == len(tries) - len(brk)
    assert "nor is a bracket test" in md.LUCK and m["checks"]["rule"] == md.LUCK
    assert card["checks"]["apart"] == {"n": len(brk), "words": md.CHECKS_APART}
    assert built([made_screen()])["rulesets"][0]["checks"]["apart"] is None
    # The page: every Knobs state drawn (no NaN, no undefined); on a standings outcome the row
    # says it cannot move, with no figure; on the title odds it has its own.
    f = tmp_path / "m.json"
    f.write_text(json.dumps(m, default=str))
    probe = tmp_path / "probe.js"
    probe.write_text(
        Path(__file__).with_name("lab_page_harness.js").read_text().replace(
            "      look(`${p} ${JSON.stringify(st)}`);",
            "      look(`${p} ${JSON.stringify(st)}`);\n"
            "      if (p === \"knobs\" && st.unit === \"raw\" && st.sort === \"lever\") "
            "(out.knobs = out.knobs || {})[`${st.rs}/${st.out}`] = get(\"page\").html;",
        )
    )  # fmt: skip
    got = subprocess.run(
        ["node", str(probe), str(STATIC / "app.js"), str(f), str(f), str(STATIC / "season.js")],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    out = json.loads(got.stdout)
    assert out["problems"] == []
    # Knobs draws a screen's rows in the record's order (by lever): the bracket test's place.
    at = [r["key"] for r in m["knobs"]["rows"] if r["run"] == "s-sit"].index(brk[0]["key"])

    def frow(o: str) -> str:
        page = unescape(out["knobs"][f"{card['key']}/{o}"])
        return page.split('<div class="frow')[1:][at].split('<div class="legend">')[0]

    for o in ("measure", "matchup_wins", "category_wins", "made_playoffs", "rank"):
        x = frow(o)
        assert md.CANNOT_MOVE in x and "cannot move</small>" in x, o
        assert "±" not in x.split("</small>", 1)[-1] and "inside the noise" not in x, o
    assert "+4.0 pts ± 1.0 pts" in frow("title") and md.CANNOT_MOVE not in frow("title")
    over = unescape(out["pages"]["overview"])
    assert f"· 1 {md.BRACKET_COUNT}, apart" in over
    checks = unescape(out["pages"]["checks"])
    assert (
        f"{len(done)} changes that did something in <code>s-sit</code> · 1 {md.CHECKS_APART} · "
        in checks
    )


def test_a_shift_across_capabilities_leaves_a_bracket_test_out():
    """Two screens of one ruleset on two capabilities, both with the same bracket test: it
    cannot move the measure, so it is no row of the shift between them (a 0 against a 0 would
    read as no shift); the knob test both played is."""

    def bracket_test() -> dict:
        r = row("daily_cap@phase.bracket-plus", "daily_cap@phase", 0.0, values=(2, 3))
        r["override"] = "daily_cap@phase.bracket"
        return bracketed(r, (0.04, 0.01))

    old = on_version(
        screen("s-old", ONE_WIN, [row("up", "pool", 1.2, 0.5, values=(10, 20)), bracket_test()],
               started="2026-01-01T10:00:00+00:00", finished="2026-01-01T12:00:00+00:00"),
        20,
    )  # fmt: skip
    new = on_version(
        screen("s-new", ONE_WIN, [row("up", "pool", 1.5, 0.5, values=(10, 20)), bracket_test()]),
        21,
    )
    (h,) = built([old, new])["rulesets"][0]["shifts"]
    assert [(r["key"], r["before"]["mean"], r["after"]["mean"]) for r in h["rows"]] == [
        ("up", 1.2, 1.5)
    ]


# --------------------------------------------------------------------------- the lead's review of #507
def test_a_bracket_test_is_never_the_largest_gain_or_loss():
    """T1: a situation screen whose bracket tests moved the title odds more than any knob test
    moved the measure, up and down. Read's largest gain and loss are on the measure, of the
    tests it can see, so neither is a bracket test."""
    rows = []
    for key, mean, title in (
        ("daily_cap@phase.opening-plus", 0.3, None),
        ("daily_cap@phase.opening-minus", -0.2, None),
        ("daily_cap@phase.bracket-plus", 0.0, (0.8, 0.1)),
        ("daily_cap@phase.bracket-minus", 0.0, (-0.9, 0.1)),
    ):
        r = row(key, "daily_cap@phase", mean, values=(2, 3) if key.endswith("plus") else (2, 1))
        r["override"] = key.split("-")[0]
        rows.append(bracketed(r, title) if title else r)
    b = built([screen("s-brk", ONE_WIN, rows)])["road"]["boards"]["s-brk"]
    marks = {c["key"]: c for ln in b["played"]["lines"] for c in ln["cells"].values() if c}
    assert marks["daily_cap@phase.bracket-plus"]["mean"] == 0.8  # read on the title odds
    X = b["read"]["extremes"]
    assert (X["gain"]["key"], X["loss"]["key"]) == (
        "daily_cap@phase.opening-plus", "daily_cap@phase.opening-minus",
    )  # fmt: skip


def test_a_grid_of_league_shapes_draws_no_one_season_line():
    """T3: a screen whose pairs played more than one league shape (a grid) has no one season
    to say: the census draws no "one season" line, and one of a single shape does."""
    one = built([made_screen("s-one")])["road"]["boards"]["s-one"]["census"]["season"]
    assert [f["n"] for f in one] == [10, 4, 3]
    grid = made_screen("s-grid")
    for p in grid["pairs"].values():
        if (p.get("league") or {}).get("shapes"):
            p["league"]["shapes"] = [
                p["league"]["shapes"][0],
                {**p["league"]["shapes"][0], "teams": 12},
            ]
    assert built([grid])["road"]["boards"]["s-grid"]["census"]["season"] == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_live_s_update_reads_on_against_off_on_every_outcome(tmp_path):
    """T4: the row that turns live's update off is read the other way round (on against off)
    on every outcome, not on the measure alone: its sign turned and its look with it, in the
    statistics card and under the outcome switch."""
    s = made_screen("s-eng")
    (r,) = [r for r in s["record"]["rows"] if r["key"] == md.ENGINE_ROW]
    r["result"]["cells"]["2023"]["prior"]["difference"]["made_playoffs"] = {"mean": -0.05, "se": 0.02, "n": 8}  # fmt: skip
    m = json.loads(json.dumps(built([s, made_screen("s-other")]), default=str))
    e = m["road"]["boards"]["s-eng"]["played"]["engine"]
    assert (e["by"]["matchup_wins"]["mean"], e["by"]["matchup_wins"]["look"]) == (0.8, "up")
    assert (e["by"]["made_playoffs"]["mean"], e["by"]["made_playoffs"]["look"]) == (0.05, "up")
    stats = {x["outcome"]: x for x in e["stats"]}
    assert stats["made_playoffs"]["change"] == e["by"]["made_playoffs"]
    out = drive(tmp_path, m, {}, "outcomes", f"s-eng/{md.ENGINE_ROW}")
    assert out["problems"] == []
    O = out["outcomes"]
    for o, want in (("matchup_wins", "+0.80 ± 0.30"), ("made_playoffs", "+5.0 pts ± 2.0 pts")):
        page = unescape(O["pages"][f"s-eng/{o}"])
        (g,) = re.findall(rf'<g class="rv-row[^"]*" data-rv="row" data-v="{md.ENGINE_ROW}">.*?</g>',
                          page, flags=re.DOTALL)  # fmt: skip
        assert re.findall(r'<text class="rv-fig[^"]*"[^>]*>([^<]*)</text>', g) == [want], o
    card = panel_of(unescape(O["cards"][f"s-eng/{md.ENGINE_ROW}"]))
    (odds,) = re.findall(r"<tr[^>]*><td[^>]*>Playoff odds.*?</tr>", card, flags=re.DOTALL)
    assert "+5.0 ± 2.0 pts" in odds and "rv-up" in odds and "rv-down" not in odds


# --------------------------------------------------------------------------- moved from the old tabs
#: The numbers runs.js may hold: its layout (the charts' and the tiles' sizes, the dots' cap and
#: rows), the poll's fifteen seconds and a second's milliseconds, the story's seconds at 1x, the
#: pauses' rush and the speeds, percent scaling, a frame's step and the digits shown. None is a
#: run's figure (moved from the Screen tab's own guard, PR runs view).
RUNS_NUMBERS = {
    "0", "0.1", "0.4", "0.5", "1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13",
    "14", "15", "16", "18", "19", "20", "22", "24", "27", "28", "29", "32", "33", "34", "40",
    "64", "80", "96", "100", "120", "150", "172", "236", "262", "300", "380", "570", "590", "606",
    "720", "1000",
}  # fmt: skip


def test_runs_js_holds_no_figure_and_asks_only_for_a_screen():
    js = (STATIC / "runs.js").read_text()
    assert not re.search(r"https?://", js)
    assert re.findall(r'fetch\("([^"]+)"', js) == ["/api/screen/"]
    assert '<script src="/static/runs.js"></script>' in (STATIC / "index.html").read_text()
    js = re.sub(r"^\s*//[^\n]*", "", js, flags=re.MULTILINE)
    js = re.sub(r"\d+px\b", "", js)
    js = re.sub(r"[A-Za-z_$][\w$]*", "x", js)
    found = set(re.findall(r"(?<![\w.])\d+(?:\.\d+)?", js))
    assert found <= RUNS_NUMBERS, sorted(found - RUNS_NUMBERS)


MARK = "<x-mark>"
#: The values runs.js reads as names or times, never shows as text: a board's kind, folder and
#: state, a mark's look, the old panels' names (an old address), a story's start, and a grid
#: cell's axis and situation (the keys of its line's cells: marked, the grid would draw no cell
#: and put no situation test in view) (found by marking each in turn; any other string of the
#: road and the live view is marked).
UNMARKED = {"kind", "folder", "state", "look", "panels", "start", "axis", "situation"}


def marked(x, key=""):
    if isinstance(x, dict):
        return {k: marked(v, k) for k, v in x.items()}
    if isinstance(x, list):
        return [marked(v, key) for v in x]
    if isinstance(x, str) and key not in UNMARKED:
        return MARK + x
    return x


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_runs_tab_escapes_every_value_of_the_road_and_the_live_view(tmp_path):
    """The Screen tab's and the Results tab's escaping, on the Runs tab: every string of the
    road, of the outcomes and of the live view marked, every run drawn and every test put in
    view, the live view's strip among them; no mark unescaped, nothing undefined."""
    m, view = made_lab(tmp_path)
    m = json.loads(json.dumps(m, default=str))
    m["road"], m["outcomes"] = marked(m["road"]), marked(m["outcomes"])
    out = drive(tmp_path, m, {"s-sit": marked(json.loads(json.dumps(view, default=str)))})
    assert out["problems"] == []
    drawn = {**out["pages"], **out["tests"]}
    assert len(out["pages"]) == 4 and len(out["tests"]) == 16
    assert 'id="rv-track"' in out["pages"]["s-sit"]
    for name, page in drawn.items():
        assert MARK not in page, name
        assert "undefined" not in page and "NaN" not in page, name
    assert sum(p.count("&lt;x-mark&gt;") for p in drawn.values()) > 1000
    for run in ("s-fresh", "s-sit", "t-made", "t-paused"):
        assert "&lt;x-mark&gt;" in panel_of(out["pages"][run]), run


def timed(view: dict) -> dict:
    """The live view with its tests written at a quarter, a half and three quarters of its story
    (a made-up record keeps no times of its own), the test in play open since the last, and
    its progress file read: two of its four seasons played."""
    v = json.loads(json.dumps(view, default=str))
    length = v["story"]["length"]
    played = [r for r in v["rows"] if r["mark"] == "played"]
    for i, r in enumerate(played, 1):
        r["landed"] = length * i / 4
    v["story"]["landings"] = [{"key": r["key"], "t": r["landed"]} for r in played]
    key = v["in_play"]["key"]
    v["story"]["spans"] = [{"key": key, "from": 3 * length / 4, "to": None, "landed": False,
                            "piece": 0, "estimate": None, "marks": None, "total": 4, "timed": True}]  # fmt: skip
    v["in_play"]["so_far"] = {"done": 2, "total": 4, "share": 0.5, "n": 2, "mean": 0.0}
    return v


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_live_view_polls_plays_its_story_and_keeps_its_last_read(tmp_path):
    """The Screen tab's live cases, on the Runs tab: the screen in play polled every fifteen
    seconds; its story at its start (nothing written by then) and its end, played back from
    the start to now; at now, the test in play's seasons from the run's progress file; a poll
    that brings a test written moves the count; one that fails, and one that finds no screen,
    keep the last read."""
    m, view = made_lab(tmp_path)
    v = timed(view)
    out = drive(tmp_path, m, {"s-sit": v}, "live")
    assert out["problems"] == []
    L = out["live"]
    lines = m["road"]["boards"]["s-sit"]["played"]["lines"]
    test = next(x["test"] for ln in lines for x in ln["cells"].values()
                if x and x["key"] == v["in_play"]["key"])  # fmt: skip
    now = f"3 of 4 tests written · test {test}: 2 of 4 seasons played"
    assert L["run"] == "s-sit" and L["every"] == [15000]
    assert L["state"]["polling"] is True and L["mounted"]["written"] == now
    clock = L["mounted"]["clock"]
    assert clock.startswith("piece 1 is open") and clock.endswith(" · now")
    assert (L["start"]["t"], L["start"]["written"]) == (0, "0 of 4 tests written by then")
    assert L["start"]["now"] == "btn ghost"  # off "now"
    assert L["end"]["written"] == "3 of 4 tests written by then"
    assert (L["playing"]["playing"], L["playing"]["t"], L["playing"]["play"]) == (True, 0, "Pause")
    assert L["played"]["frames"] > 1 and L["played"]["playing"] is False
    assert (L["played"]["t"], L["played"]["written"], L["played"]["play"]) == (None, now, "Play")
    assert L["now"]["t"] is None and L["now"]["written"] == now
    # The test in play put in view: its seasons so far, and a poll that brings one more season
    # draws its panel again (the poll draws the test in view too).
    assert L["picked_in_play"] is True
    assert "<b>2</b> of 4 seasons played so far" in L["before_poll"]
    assert "<b>3</b> of 4 seasons played so far" in L["polled"]["test"]
    # A poll brings the test in play written; a failed poll and one that finds none keep it.
    assert L["polled"]["written"].startswith("4 of 4 tests written")
    assert L["failed"]["written"] == L["missing"]["written"] == L["polled"]["written"]
    assert L["failed"]["track"] == L["missing"]["track"] == L["polled"]["track"] != ""
    assert L["failed"]["body"] == L["missing"]["body"] == L["polled"]["body"] != ""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_a_tune_s_test_draws_its_finish_with_the_odds_and_the_measure_aside(tmp_path):
    """The Results tab's test cell, on the Runs tab: a tune whose measure clears and whose finish
    does not, and one whose finish clears. The test draws the playoff odds and the final rank,
    then the verdict with the record's finish, then the league's measure aside, in no side's
    colour; the verdict says "not recommended" when the finish is level."""
    tunes = [_tested("t-m", (0.01, 0.02), (0.1, 0.3)), _tested("t-f", (0.01, 0.02), (-0.8, 0.3))]
    m = json.loads(json.dumps(built([], tunes), default=str))
    out = drive(tmp_path, m, {})
    assert out["problems"] == []
    for name, finish, rank in (("t-m", tn.LEVEL, "+0.10"), ("t-f", tn.AHEAD, "\u22120.80")):
        page = unescape(out["pages"][name])
        (test,) = re.findall(r'<div class="rv-test">.*?</p></div>', page, re.DOTALL)
        at = [
            test.index("playoff odds, "),
            test.index(f"{rank}</b><small>± 0.30 · final rank, "),
            test.index('<span class="rv-chip big">'),
            test.index(f"<small>finish: {finish}</small>"),
            test.index('<p class="rv-aside">'),
        ]
        assert at == sorted(at), name
        aside = test[at[-1] :]
        assert "matchup wins, shown beside: decides nothing · +0.30 ± 0.10" in aside
        assert "rv-up" not in aside and "rv-down" not in aside
        verdict = re.search(r'<span class="rv-chip big">(.*?)</span>', test).group(1)
        assert ("not recommended" in verdict) == (finish == tn.LEVEL), name
