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
from pickandroll.sim.lab import model as md
from pickandroll.sim.lab import road
from pickandroll.sim.lab import server as sv
from tests.sim.test_lab import ONE_WIN, built, row, screen, tune
from tests.sim.test_lab_results import made_screen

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
    assert eng["alone"].startswith("Test 10: live's update taken whole, on against off")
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
    screen in play, its piece open and tests left; a tune) and made-up notes: the road's
    stations, the stands and a long reading of the lead's. Returns the notes' path."""
    fresh = made_screen("s-fresh")
    fresh["pairs"]["up-a.json"]["by_path"] = seasons_of([6.0, 4.0, 5.0, 7.0])
    put(root, "screens", fresh)
    rows, k = [], 0
    for tag, vals in (("plus", (2, 3)), ("minus", (2, 1))):
        for axis, where in (("phase", "opening"), ("phase", "bracket"), ("standing", "line")):
            k += 1
            key = f"daily_cap@{axis}.{where}-{tag}"
            mean = [0.3, -0.7, 0.9][k - 1] if k <= 3 else None
            status = "played" if mean is not None else "to play"
            r = row(key, f"daily_cap@{axis}", mean, values=vals, status=status)
            r["override"] = f"daily_cap@{axis}.{where}"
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
                    {"date": "2026-01-03", "level": "ok", "text": long, "run": "s-fresh"}
                ],
            }
        )
    )  # fmt: skip
    return notes


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_tab_keeps_its_words_budget_and_shows_no_shorthand(tmp_path):
    notes = made_root(tmp_path / "data")
    lab = sv.Lab(tmp_path / "data", notes=notes, now=lambda: datetime(2026, 1, 3, 11, tzinfo=UTC))
    m = lab.model()
    assert set(m["road"]["boards"]) == {"s-fresh", "s-sit", "t-made"}
    code, view = lab.screen("s-sit")
    assert code == 200 and view["state"]["state"] == "in play"
    (tmp_path / "model.json").write_text(json.dumps(m, default=str))
    (tmp_path / "views.json").write_text(json.dumps({"s-sit": view}, default=str))
    got = subprocess.run(
        ["node", str(Path(__file__).with_name("lab_runs_harness.js")), str(STATIC / "runs.js"),
         str(tmp_path / "model.json"), str(tmp_path / "views.json")],
        capture_output=True, text=True, timeout=120, check=True,
    )  # fmt: skip
    out = json.loads(got.stdout)
    assert out["problems"] == []
    assert len(out["pages"]) == 9 and set(out["pops"]) >= {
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
