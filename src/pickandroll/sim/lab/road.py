"""SEASON SIM (#172, PR runs view): the lab's Runs tab, the road and one board a run.

The road: the programme's stations in the order of work, one lane a ruleset (private above,
public below, in the model's order), each run a mark on its station with its state and one
headline from its record; the capability that took in live's update is the line the road
crosses, and a run of an engine live has left is dimmed. A board: one run in three panels,
**Built** (the knobs on the list with the one a test moves lit, the test in plain words, and what
both sides of every test hold the same), **Played** (the count of separate tests, then one
numbered row a test on one axis with its number; a situation screen's grid; a tune's ladders and
its test) and **Read** (the numbers that matter, the state as one chip, the lead's reading). The
tab speaks plain words; the code's terms are on hover only.

Pure: read from the model's own sections (``model.build`` calls :func:`of` last) and the records
it was built from. Every figure is a record's; the page draws them and types none.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from .. import policy
from .. import screen as sc
from .. import tune as tn
from . import model as md
from . import screen_view as sv

#: A mark's state on the road, in the page's words.
PLAYED, IN_PLAY, PAUSED, WORD, NEXT, LATER, NONE = (
    "played",
    "in play",
    "paused",
    "word",
    "next",
    "later",
    "none",
)
MARK_WORDS = {
    PLAYED: "played",
    IN_PLAY: "in play",
    PAUSED: "paused between pieces",
    WORD: "waits for your word",
    NEXT: "next",
    LATER: "later",
    NONE: "no run",
}
#: A run's state (``model.tune_state``, ``model.live_state``) as a mark's.
FROM_STATE = {md.FINISHED: PLAYED, md.IN_PLAY: IN_PLAY, md.PAUSED: PAUSED, md.NOT_STARTED: NEXT}
#: A notes queue item's state as an empty mark's (its optional ``station``).
FROM_QUEUE = {"word": WORD, "running": NEXT, "later": LATER, "planned": LATER, "done": NONE}
#: The tab's one line on what a knob is, always shown at its top (the lead's words, after the
#: user's "like what is the knob????" of 2026-11-28).
KNOB_LINE = (
    "A knob is one setting of the in-season engine, the thing that decides adds, drops and the "
    "lineup each day. A screen tests each alone."
)
#: What a screen's tests are, after their count at the head of its Played panel.
ALONE = {
    "screen": "each row moves ONE knob one step, everything else as today",
    "situation": "each cell moves ONE knob one step, in one situation only, everything else as today",
}
#: A tune's three steps, in the Built panel.
MOVES = {"tune": "Search, take, then one test on a season no search played."}
#: The two ways each test plays the same seasons, in the Built diagram (its letters drawn small).
ARMS = {"a": "today's settings", "b": "with the one change"}
#: What a chart's number is, and how to read its mark.
CHANGE = "change against today's settings"
HOW_TO_READ = "the dot is the change, the bar is one SE either way; a bar that crosses 0 is level"
#: A mark's look in words: the tiles, the counts and the hovers.
LOOKS = {"up": "clearly better", "down": "clearly worse", "level": "no clear difference"}
#: A bracket test (the lead's F7 of the runs view): the regular season is over before the
#: bracket starts, so the standings' measure, the matchup and category wins, the playoff odds
#: and the final rank cannot move, whatever the knob; the title odds can. Its cell is told by
#: its axis and situation (``policy.BRACKET``), never by a zero, reads on the title odds on a
#: scale of its own, and is counted apart from the tests the measure can see.
BRACKET_OUTCOME = "title"
BRACKET_LINE = (
    "The standings are final before the bracket starts, so a bracket test can only move the "
    "title odds."
)
BRACKET_COUNT = "bracket tests, read on title odds"
#: A bracket test whose record holds no title odds: its state.
NO_TITLE = "no title odds"
#: A line of bracket cells alone has no reference: the same step in every situation at once is
#: not a step in the bracket alone.
NO_REFERENCE = (
    "No reference: the same step in every situation at once is not a step in the bracket alone."
)
#: A row with no number, in plain words (its hover).
STATE_MEANS = {
    "not played": "no test was listed or run for this step",
    "did nothing": "the change altered no decision, so the seasons played out the same with and without it",
    "waiting": "not played yet",
    "in play": "being played now",
    NO_TITLE: "its record holds no title odds, the one thing a bracket test can move",
}
#: The engine's own row: its label and what it is, in plain words.
ENGINE_LABEL = "Live's update"
ENGINE_PLAIN = (
    "the engine's odds update taken whole: how it sees later weeks, recent form and missed games"
)
#: A tune's taking rule, short (the whole rule is ``tune.SEARCH_RULE``, behind its pop-out).
TAKES = "Keeps a new value only when it is clearly better (past one SE); else keeps today's."
#: The search's rule in plain words, step by step, for its pop-out; the record's exact words
#: (``tune.SEARCH_RULE``) wait under a fold of their own, in the code's terms.
RULE_PLAIN = (
    "One knob at a time, in an order set before anything is played.",
    (
        "Each knob tries its current value, each step on its list, and a second step the same "
        "way past each."
    ),
    (
        "Each value plays the same simulated seasons as the current settings (today's, with "
        "what earlier knobs took), in every season replayed and with every set of player "
        "projections the search names."
    ),
    (
        "A value's change is its mean over every season replayed and every set of projections, "
        "on the measure the league's standings count, with its SE over the simulated seasons; it "
        "counts only when it is above zero for every season replayed and every set of "
        "projections, each taken alone."
    ),
    (
        "Of the values that count and are past one SE, the knob takes the one with the "
        "largest change (a tie goes to the first in its order); with none, it keeps its "
        "current value."
    ),
    "A value with a larger change that is not past one SE is passed over, and the step says so.",
    (
        "Results with the projections of the season as it happened, and a season that fails "
        "ESPN's freeze check, are shown and not read."
    ),
)
#: The held chips' values in plain words, by the record's (a value not here shows as it is).
FORECASTER_WORDS = {
    "prior": "preseason",
    "espn": "ESPN's",
    "marcel": "the last seasons' stats",
    "oracle": "the season as it happened",
}
OPPONENT_WORDS = {
    "market": "adapt through the season",
    "static": "never move",
    "mirror": "play by the same engine",
    "seat": "play as the seat",
}
DRAFT_WORDS = {"espn": "ESPN's draft order", "none": "no draft order"}
#: What a board does not show, in the tab's words: the card's own first line (its seasons and
#: seed), then these by kind (``model.NOT_SHOWN`` and ``model.NO_LIVE`` in plain words).
NOT_SHOWN = {
    "screen": (
        "A screen finds what might help and decides nothing: a clearly better test is a "
        "candidate for a tune, not a finding."
    ),
    "tune": (
        "The search is not evidence: it chose its values on the season it searched. Its test, "
        "played once on a season no search has played, is."
    ),
}
NO_LIVE = "Nothing here changes a live setting: that is your decision."
#: A test's counts in its pop-out, in plain words, by the record's names (``model.COUNTS``).
COUNT_WORDS = {
    "adds_per_week": "adds a week",
    "landed": "adds that landed",
    "claims_placed": "waiver claims placed",
    "claims_won": "claims won",
    "claims_lost": "claims lost",
    "weeks_at_cap": "weeks at the add cap",
}
#: The board's three panels, in order.
PANELS = ("built", "played", "read")
#: The few largest marks of a screen's chart that carry their number on the page.
NUMBERED = 3
#: The fixed words of the tab, behind its one "i" pop-out.
ABOUT = (
    {
        "term": "A test",
        "words": (
            "the same simulated seasons played twice, once with today's settings and once with "
            "one change. The number is that change's effect."
        ),
    },
    {
        "term": "A screen",
        "words": (
            "many separate tests, one knob moved one step in each. It finds what might help and "
            "decides nothing."
        ),
    },
    {"term": "A tune", "words": md.READ_HOW[2]["words"]},
    {
        "term": "The dot and the bar",
        "words": f"{HOW_TO_READ}. A bar clear of 0 is clearly better or clearly worse.",
    },
)
#: A situation's name as the page says it.
SITUATION_WORDS = {
    policy.OPENING: "opening",
    policy.MIDDLE: "middle",
    policy.RUN_IN: "run-in",
    policy.BRACKET: "bracket",
    policy.SAFE: "safe",
    policy.LINE: "on the line",
    policy.BEHIND: "behind",
}


def split_of(lever: str | None, key: str | None) -> tuple[str, str, str] | None:
    """A split row's knob, axis and situation, from its lever (``knob@axis``) and its key
    (``stem@axis.situation-tag``); None for a row of one knob in every situation."""
    lever, key = str(lever or ""), str(key or "")
    if "@" not in lever:
        return None
    knob, _, axis = lever.partition("@")
    _, _, rest = key.partition(f"@{axis}.")
    where = rest.split("-", 1)[0]
    if axis not in policy.SITUATIONS or where not in policy.SITUATIONS[axis]:
        return None
    return knob, axis, where


def is_bracket(axis: str | None, where: str | None) -> bool:
    """A cell of the bracket's weeks alone (``phase`` at ``bracket``): the regular season is
    over before it starts, so only the title odds can move (:data:`BRACKET_LINE`)."""
    return (axis, where) == (policy.PHASE, policy.BRACKET)


def static_key(key: str, axis: str, where: str) -> str:
    """The static row a split row is set beside: its key without ``@axis.situation``."""
    return key.replace(f"@{axis}.{where}", "")


def station_of(src: Mapping[str, Any], card: Mapping[str, Any]) -> str:
    """The station a run stands on: a screen that splits a lever by situation, one played on
    the exact tier alone, one of an engine live has left (the first screens) or a fresh one; a
    tune with a dynamic stage, else a short tune."""
    if src["kind"] == "screen":
        rows = src.get("rows") or []
        if any(split_of(r.get("lever"), r.get("key")) for r in rows):
            return "situation"
        tiers = {r.get("tier") for r in rows if r.get("played")}
        if tiers == {"exact"}:
            return "exact"
        return "first" if card.get("folded") else "fresh"
    rec = src.get("record") or {}
    stages = {st.get("stage") for st in rec.get("steps") or []}
    names = [str(o.get("lever")) for o in rec.get("order") or []]
    if tn.DYNAMIC_STAGE in stages or any("@" in n for n in names):
        return "dynamic"
    return "tunes"


def _short_verdict(card: Mapping[str, Any]) -> str | None:
    """A tune's verdict chip: the record's own words up to their colon, less "the final set
    is" (``tune.VERDICT_WORDS``); else the test's status."""
    cf = card["tune"]["confirmation"]
    v = cf.get("verdict") or {}
    words = v.get("words") or v.get("state")
    if words:
        head = str(words).split(":", 1)[0].split(";", 1)[0]
        return head.replace("the final set is ", "").replace(" over the baseline", "")
    return cf.get("status")


def _headline(card: Mapping[str, Any], run: Mapping[str, Any], board: Mapping[str, Any]) -> dict:
    live = run.get("live") or {}
    if card["kind"] == "screen":
        c = board["played"]["counts"]
        return {
            "tests": board["played"]["tests"],
            "n": c["up"],
            "bracket": c["bracket"],
            "words": "better",
            "done": live.get("played"),
            "listed": (live.get("played") or 0) + (live.get("left") or 0),
        }
    left = card["tune"].get("left") or {}
    return {
        "chip": _short_verdict(card),
        "done": left.get("searched"),
        "listed": left.get("levers"),
    }


def _plain(words: Mapping[str, str], value: Any) -> str:
    return ", ".join(words.get(v, v) for v in str(value).split(", "))


def _opponents(src: Mapping[str, Any]) -> str | None:
    arm = ((src.get("record") or {}).get("spec") or {}).get("arm") or {}
    kind = (arm.get("opponents") or {}).get("kind")
    return None if kind is None else sc.shown(kind)


def _held(src: Mapping[str, Any], card: Mapping[str, Any], run: Mapping[str, Any]) -> list[dict]:
    """What both sides of every test hold the same, as the Built panel's chips in plain words
    (``text``), the code's term on hover (``code``): the league, the season, the simulated
    seasons, the projections, the opponents, the draft, the simulator's version and, small and
    last, the random seed."""
    world = ((src.get("record") or {}).get("spec") or {}).get("world") or {}
    cap = card.get("capability") or {}
    seasons = ", ".join(md.season_words(int(t)) for t in run.get("seasons") or [])
    rivals, draft, fc = _opponents(src), world.get("adp"), run.get("forecasters")
    paths, seed = run.get("paths"), run.get("seed")
    version = None if not cap else cap.get("replay_version")
    out = [
        {"text": f"league: {card['ruleset_name']}", "code": "ruleset"},
        {"text": f"season {seasons}" if seasons else None, "code": "season"},
        {"text": None if paths is None else f"{paths} simulated seasons", "code": f"paths {paths}"},
        {
            "text": None if fc is None else f"player projections: {_plain(FORECASTER_WORDS, fc)}",
            "code": f"forecaster {fc}",
        },
        {
            "text": None if rivals is None else f"opponents: {_plain(OPPONENT_WORDS, rivals)}",
            "code": f"rivals {rivals}",
        },
        {
            "text": None if draft is None else f"draft: {_plain(DRAFT_WORDS, sc.shown(draft))}",
            "code": f"draft table {draft}",
        },
        {
            "text": None if version is None else f"simulator version {version}",
            "code": f"capability version {version}",
        },
        {
            "text": None if seed is None else f"random seed {seed}",
            "code": f"seed {seed}",
            "small": True,
        },
    ]
    return [x for x in out if x["text"] is not None]


def _look(judged: Mapping[str, Any]) -> str:
    return {"better": "up", "worse": "down"}.get(judged["side"], "level")


def _num(x: Any) -> bool:
    return isinstance(x, int | float) and not isinstance(x, bool) and math.isfinite(x)


def _seasons(pair: Mapping[str, Any] | None, measure: str, flip: bool) -> dict[str, Any] | None:
    """A test's change season by season (each simulated season, the record's ``by_path``), on
    the measure and the way the chart reads it, with how many went each way; None when the
    record keeps no ``by_path``."""
    got = sv.paths_of(pair, measure) if pair else None
    if got is None:
        return None
    sign = -1.0 if flip else 1.0
    diffs = [None if d is None else sign * d for d in got]
    better = md.OUTCOMES[measure]["better"]
    way = [(d * better > 0) - (d * better < 0) for d in diffs if d is not None]
    return {
        "diffs": diffs,
        "better": way.count(1),
        "worse": way.count(-1),
        "same": way.count(0),
    }


def _days(pair: Mapping[str, Any] | None, cell: Any, axis: str, where: str) -> float | None:
    """The share of the seat's days spent in the test's situation, on the side with the change
    (the record's ``days_*`` counts, PR dynamic knobs), over the axis's days; None when the
    record counts none."""
    if not pair or not cell:
        return None
    t, _, label = str(cell).partition(" ")
    side = (
        (((pair.get("counts") or {}).get("by_season") or {}).get(t) or {}).get(label) or {}
    ).get("b") or {}
    days = {w: (side.get(f"days_{w}") or {}).get("mean") for w in policy.SITUATIONS[axis]}
    if not all(_num(v) for v in days.values()) or not sum(days.values()):
        return None
    return days[where] / sum(days.values())


def _counts(first: Mapping[str, Any]) -> list[dict[str, Any]]:
    """A test's counts in plain words: today's side and the test's (the row's own counts)."""
    c = first.get("counts") or {}
    a, b = c.get("a") or {}, c.get("b") or {}
    return [
        {"what": COUNT_WORDS[k], "today": a.get(k), "test": b.get(k)}
        for k in md.COUNTS
        if k in COUNT_WORDS and _num(a.get(k)) and _num(b.get(k))
    ]


def _row_marks(src: Mapping[str, Any], measure: str) -> list[dict[str, Any]]:
    """A screen's rows as marks, in the record's order: one a row (its first cell), with its
    difference on the measure, its SE and its look (up, down or level by the record's own rule,
    ``model._cells_of``), or its state when it has none; a played one with what its pop-out
    shows (the playoff odds, the change season by season, the counts, a situation's share of
    days, the record's name). A bracket cell (:func:`is_bracket`) reads on the title odds
    instead (``outcome``; its look by its size above its SE), with no playoff odds (they cannot
    move either), or, when its record holds no title odds, says so (:data:`NO_TITLE`)."""
    rec = src.get("record") or {}
    left = set(rec.get("left") or [])
    pairs = src.get("pairs") or {}
    files = {
        str(r.get("key")): str(r.get("file") or f"{r.get('key')}.json")
        for r in rec.get("rows") or []
    }
    by_key: dict[str, list[Mapping[str, Any]]] = {}
    for r in src.get("rows") or []:
        by_key.setdefault(str(r["key"]), []).append(r)
    out = []
    for key, cells in by_key.items():
        first = cells[0]
        split = split_of(first.get("lever"), key)
        knob = split[0] if split else str(first.get("lever"))
        bracket = bool(split) and is_bracket(split[1], split[2])
        mark: dict[str, Any] = {
            "key": key,
            "knob": knob,
            "label": md.lever_label(knob),
            "nudge": first.get("nudge"),
            "values": first.get("values"),
            "axis": split[1] if split else None,
            "situation": split[2] if split else None,
            "engine": key == md.ENGINE_ROW,
            "plain": ENGINE_PLAIN if key == md.ENGINE_ROW else md.lever_plain(knob),
            "code": (md.LEVERS.get(knob) or {}).get("words"),
            "mean": None,
            "se": None,
            "look": None,
            "bracket": bracket,
            "outcome": BRACKET_OUTCOME if bracket else measure,
        }
        if key == md.ENGINE_ROW:
            mark["label"] = ENGINE_LABEL
        if not first.get("played"):
            mark["state"] = "waiting" if key in left else "not played"
            mark["why"] = first.get("why") or first.get("status")
            mark["means"] = STATE_MEANS[mark["state"]]
        elif first.get("did_nothing"):
            mark["state"] = "did nothing"
            mark["means"] = STATE_MEANS["did nothing"]
        else:
            flip = key == md.ENGINE_ROW
            both = md._cells_of(cells[:1], measure, flip=flip)[0]
            got, odds = both["measure"], both["made_playoffs"]
            if bracket:
                d = (first.get("diff") or {}).get(BRACKET_OUTCOME) or {}
                got = md.judged(d | {"better": md.OUTCOMES[BRACKET_OUTCOME]["better"]})
            pair = pairs.get(files.get(key, f"{key}.json"))
            mark |= {
                "state": "played",
                "mean": got["mean"],
                "se": got["se"],
                "look": _look(got),
                "words": got["words"],
                "paths": first.get("paths"),
                "cell": first.get("cell"),
                "odds": None
                if bracket
                else {"mean": odds["mean"], "se": odds["se"], "look": _look(odds)},
                "seasons": _seasons(pair, mark["outcome"], flip),
                "counts": _counts(first),
                "record": files.get(key),
            }
            if bracket and (got["mean"] is None or got["se"] is None):
                mark |= {
                    "state": NO_TITLE,
                    "mean": None,
                    "se": None,
                    "look": None,
                    "means": STATE_MEANS[NO_TITLE],
                }
            if split:
                mark["days"] = _days(pair, first.get("cell"), split[1], split[2])
        out.append(mark)
    return out


def _step(m: Mapping[str, Any]) -> str:
    """A mark's step, today's value to the test's (``a → b``), else the record's nudge."""
    v = m.get("values") or {}
    if v:
        return f"{v.get('a')} → {v.get('b')}"
    return str(m.get("nudge") or "")


def _alone(m: dict[str, Any], k: int, paths: Any) -> None:
    """Number a mark as its test and give it the one line that says it moved alone."""
    m["test"] = k
    n = m.get("paths") or paths
    tail = f" Same {n} seasons played with and without it." if n else ""
    if m["engine"]:
        head = f"Test {k}: live's update taken whole, on against off (all its settings together)."
    else:
        where = f", in the {SITUATION_WORDS[m['situation']]} only" if m.get("situation") else ""
        head = f"Test {k}: only {m['label']} moved, {_step(m)}{where}."
    m["alone"] = head + tail


def _knobs(marks: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """The knobs of a screen's list, once each in the record's order, at today's value: the
    Built panel's switches."""
    out: dict[str, dict[str, Any]] = {}
    for m in marks:
        k = "engine" if m["engine"] else m["knob"]
        today = "on" if m["engine"] else (m.get("values") or {}).get("a")
        if k not in out:
            out[k] = {"knob": k, "label": m["label"], "plain": m["plain"], "today": today}
        elif out[k]["today"] is None:
            out[k]["today"] = today
    return list(out.values())


def _chosen(marks: Sequence[Mapping[str, Any]]) -> str | None:
    """The row a board opens on when no pair is in play: the knob row with the largest change
    on the measure (a bracket test reads on another), else the first listed."""
    played = [
        m for m in marks if m.get("mean") is not None and not m["engine"] and not m["bracket"]
    ]
    if played:
        return max(played, key=lambda m: abs(m["mean"]))["key"]
    return next((m["key"] for m in marks if not m["engine"]), marks[0]["key"] if marks else None)


def _domain(marks: Sequence[Mapping[str, Any]]) -> float | None:
    """The one axis of a chart: the largest reach of a mark and its whisker either side."""
    reach = [abs(m["mean"]) + (m["se"] or 0.0) for m in marks if m.get("mean") is not None]
    return max(reach) if reach else None


def _tally(src: Mapping[str, Any], measure: str, marks: Sequence[Mapping[str, Any]]) -> dict:
    """A screen's tests by their look on the measure, as the Results tab counts them
    (``model.screen_result``: the record's own rule, over every cell of a row), of the tests
    the measure can see; a bracket test counted apart (``bracket``: those played that did
    something, read on the title odds)."""
    apart = {m["key"] for m in marks if m["bracket"]}
    rows = [r for r in src.get("rows") or [] if str(r.get("key")) not in apart]
    c = md.screen_result(src.get("record") or {}, rows, None, measure)["counts"]
    played = [m for m in marks if m["bracket"] and m["state"] in ("played", NO_TITLE)]
    return {"up": c["up"], "down": c["down"], "level": c["level"], "bracket": len(played)}


def _bracket(marks: Sequence[Mapping[str, Any]]) -> dict[str, Any] | None:
    """The bracket's cells apart from the chart's shared axis: their measure (the title odds),
    its label, their own axis and the one line that says why; None with no bracket cell."""
    cells = [m for m in marks if m["bracket"]]
    if not cells:
        return None
    return {
        "outcome": BRACKET_OUTCOME,
        "label": md.OUTCOMES[BRACKET_OUTCOME]["label"],
        "domain": _domain(cells),
        "line": BRACKET_LINE,
    }


def _screen_played(src: Mapping[str, Any], card: Mapping[str, Any], paths: Any) -> dict[str, Any]:
    measure = card["measure"]
    marks = _row_marks(src, measure)
    engine = next((m for m in marks if m["engine"]), None)
    rest = [m for m in marks if not m["engine"]]
    ranked = sorted(
        (m for m in rest if m.get("mean") is not None and not m["bracket"]),
        key=lambda m: abs(m["mean"]),
        reverse=True,
    )
    for m in ranked[:NUMBERED]:
        m["numbered"] = True
    groups: dict[str, dict[str, Any]] = {}
    for m in rest:
        g = groups.setdefault(
            m["knob"], {"knob": m["knob"], "label": m["label"], "plain": m["plain"], "marks": []}
        )
        g["marks"].append(m)
    order = [m for g in groups.values() for m in g["marks"]] + ([engine] if engine else [])
    for k, m in enumerate(order, 1):
        _alone(m, k, paths)
    return {
        "measure": measure,
        "measure_label": md.OUTCOMES[measure]["label"],
        "groups": list(groups.values()),
        "engine": engine,
        "domain": _domain([m for m in marks if not m["bracket"]]),
        "bracket": _bracket(marks),
        "counts": _tally(src, measure, marks),
        "tests": len(order),
        "alone": ALONE["screen"],
        "how": HOW_TO_READ,
        "change": CHANGE,
        "knobs": _knobs(order),
        "chosen": _chosen(order),
    }


def _situation_played(
    src: Mapping[str, Any], card: Mapping[str, Any], fresh: Mapping[str, Any] | None, paths: Any
) -> dict[str, Any]:
    """A situation screen as a grid: a knob's nudge a line, the situations across (the phases,
    then the standing's bands), each cell a mark; beside each line the same knob's static row
    from the ruleset's fresh screen, when that record holds it and the line has a cell that is
    not the bracket's (a line of bracket cells alone has none, :data:`NO_REFERENCE`). The
    bracket's column reads on the title odds, on an axis of its own (``bracket``); the shared
    axis is the other cells' and the references'."""
    measure = card["measure"]
    marks = _row_marks(src, measure)
    statics = {}
    if fresh is not None:
        statics = {m["key"]: m for m in _row_marks(fresh, measure)}
    columns = [
        {"axis": axis, "situation": w, "label": SITUATION_WORDS[w], "bracket": is_bracket(axis, w)}
        for axis in policy.AXES
        for w in policy.SITUATIONS[axis]
        if any(m["axis"] == axis and m["situation"] == w for m in marks)
    ]
    lines: dict[str, dict[str, Any]] = {}
    for m in marks:
        if m["situation"] is None:
            continue
        ref = static_key(m["key"], m["axis"], m["situation"])
        tag = ref.rsplit("-", 1)[-1] if "-" in ref else ref
        line = lines.setdefault(
            f"{m['knob']}|{tag}",
            {
                "knob": m["knob"],
                "label": m["label"],
                "plain": m["plain"],
                "tag": tag,
                "static": statics.get(ref),
                "no_static": None,
                "cells": {},
            },
        )
        line["cells"][f"{m['axis']}.{m['situation']}"] = m
    for line in lines.values():
        if all(c["bracket"] for c in line["cells"].values()):
            line["static"], line["no_static"] = None, NO_REFERENCE
    every = [m for m in marks if not m["bracket"]]
    every += [x["static"] for x in lines.values() if x["static"]]
    cols = [f"{c['axis']}.{c['situation']}" for c in columns]
    order = [ln["cells"][c] for ln in lines.values() for c in cols if c in ln["cells"]]
    for k, m in enumerate(order, 1):
        _alone(m, k, paths)
    return {
        "measure": measure,
        "measure_label": md.OUTCOMES[measure]["label"],
        "columns": columns,
        "lines": list(lines.values()),
        "static_from": None if fresh is None else fresh["name"],
        "domain": _domain(every),
        "bracket": _bracket(marks),
        "counts": _tally(src, measure, marks),
        "tests": len(order),
        "alone": ALONE["situation"],
        "how": HOW_TO_READ,
        "change": CHANGE,
        "knobs": _knobs(order),
        "chosen": _chosen(order),
    }


def _against(cell: Mapping[str, Any] | None, rivals: str | None) -> str | None:
    """A tune's test cell's opponents in plain words: the run's own kind, or the static ones."""
    if cell is None:
        return None
    kind = "static" if cell["kind"] == tn.STATIC else rivals
    if kind is None:
        return "against the run's own opponents"
    return f"against opponents who {_plain(OPPONENT_WORDS, kind)}"


def _tune_played(card: Mapping[str, Any], rivals: str | None = None) -> dict[str, Any]:
    t = card["tune"]
    ladders = []
    for lv in t["levers"]:
        rungs = [
            {
                "value": None if not v.get("values") else v["values"]["b"],
                "nudge": v.get("nudge"),
                "mean": v.get("mean"),
                "se": v.get("se"),
                "look": None if v.get("mean") is None else _look(v),
                "taken": bool(v.get("taken")),
                "standing": v.get("standing"),
            }
            for v in lv["values"]
        ]
        ladders.append(
            {
                "label": lv["label"],
                "from": lv["from"],
                "words": lv["words"],
                "searched": lv["searched"],
                "rungs": rungs,
            }
        )
    every = [r for lad in ladders for r in lad["rungs"]]
    cf = t["confirmation"]
    run = next((c for c in cf["cells"] if c["kind"] == tn.RUN), None)
    return {
        "measure": card["measure"],
        "measure_label": md.OUTCOMES[card["measure"]]["label"],
        "ladders": ladders,
        "domain": _domain(every),
        "test": {
            "season": cf["season_words"],
            "status": cf["status"],
            "played": cf["played"],
            "reads": cf.get("reads"),
            "aside": cf.get("aside"),
            "verdict": _short_verdict(card) if cf["played"] else None,
            "run": run,
            "static": next((c for c in cf["cells"] if c["kind"] == tn.STATIC), None),
            "against": _against(run, rivals),
        },
        "change": CHANGE,
    }


def _tiles(card: Mapping[str, Any], played: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The Read panel's tiles: the two or three numbers that matter, each with its label (and
    its SE where it has one). A screen's counts are of the tests the measure can see, its
    bracket tests counted apart in a tile of their own."""
    if card["kind"] == "screen":
        c = played["counts"]
        b = (card["screen"]["baseline"] or [None])[0]
        out = [
            {"label": LOOKS["up"], "n": c["up"], "look": "up"},
            {"label": LOOKS["down"], "n": c["down"], "look": "down"},
            {"label": LOOKS["level"], "n": c["level"], "look": "level"},
        ]
        if c["bracket"]:
            out.append({"label": BRACKET_COUNT, "n": c["bracket"], "look": None})
        if b is not None:
            out.append(
                {
                    "label": f"today's settings, {card['measure_words']}",
                    "mean": b["measure"]["mean"],
                    "se": b["measure"]["se"],
                    "outcome": card["measure"],
                }
            )
        return out
    test = played["test"]
    run = test["run"]
    if not test["played"] or run is None:
        return []
    return [
        {
            "label": f"playoff odds, {CHANGE}",
            "mean": run["made_playoffs"]["mean"],
            "se": run["made_playoffs"]["se"],
            "outcome": "made_playoffs",
            "look": _look(run["made_playoffs"]),
        },
        {
            "label": f"final rank, {CHANGE}",
            "mean": run["rank"]["mean"],
            "se": run["rank"]["se"],
            "outcome": "rank",
            "look": _look(run["rank"]),
        },
    ]


def _reading(card: Mapping[str, Any]) -> dict[str, Any] | None:
    r = card.get("reading")
    if not r:
        return None
    return {"level": r.get("level"), "date": r.get("date"), "text": r.get("text")}


def board_of(
    src: Mapping[str, Any],
    card: Mapping[str, Any],
    run: Mapping[str, Any],
    station: str,
    fresh: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """One run's board: its three panels."""
    kind = "situation" if station == "situation" else card["kind"]
    built: dict[str, Any] = {
        "kind": kind,
        "held": _held(src, card, run),
        "arms": ARMS,
        "paths": run.get("paths"),
    }
    if kind == "situation":
        built["phases"] = [SITUATION_WORDS[w] for w in policy.SITUATIONS[policy.PHASE]]
        built["bands"] = [SITUATION_WORDS[w] for w in policy.SITUATIONS[policy.STANDING]]
    if kind == "tune":
        rec = src.get("record") or {}
        spec = rec.get("spec") or {}
        confirm = spec.get("confirm")
        built["search"] = ", ".join(md.season_words(int(t)) for t in run.get("seasons") or [])
        built["levers"] = [lv["label"] for lv in card["tune"]["levers"]]
        built["takes"] = TAKES
        built["rule"] = tn.SEARCH_RULE
        built["rule_plain"] = list(RULE_PLAIN)
        built["test"] = (
            md.season_words(int(confirm))
            if isinstance(confirm, int) and not isinstance(confirm, bool)
            else None
        )
        built["moves"] = MOVES["tune"]
        rivals = _opponents(src)
        built["rivals"] = [
            "against the run's own opponents"
            if rivals is None
            else f"against opponents who {_plain(OPPONENT_WORDS, rivals)}",
            f"against opponents who {OPPONENT_WORDS['static']}",
        ]
    if kind == "screen":
        played = _screen_played(src, card, run.get("paths"))
    elif kind == "situation":
        played = _situation_played(src, card, fresh, run.get("paths"))
    else:
        played = _tune_played(card, _opponents(src))
    if kind != "tune":
        built["knobs"] = played["knobs"]
        built["chosen"] = played["chosen"]
    return {
        "run": card["name"],
        "folder": card["folder"],
        "kind": kind,
        "title": card["title"],
        "ruleset": card["ruleset"],
        "station": station,
        "state": FROM_STATE.get(card["state"], NEXT),
        "state_words": card["state_words"],
        "folded": card["folded"],
        "days": card["days"],
        "capability": card["capability"],
        "next": (card.get("tune") or {}).get("next"),
        "built": built,
        "played": played,
        "read": {
            "tiles": _tiles(card, played),
            "chip": _short_verdict(card) if card["kind"] == "tune" else card["state_words"],
            "reading": _reading(card),
            "no_reading": card["no_reading"],
            "not_shown": [card["not_shown"][0], NOT_SHOWN[card["kind"]], NO_LIVE],
        },
    }


def of(m: Mapping[str, Any], sources: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The Runs tab's model: the road (its stations, a lane a listed ruleset, every run's mark
    and an empty mark where a ruleset has none, the line the road crosses), each run's board,
    and the run the tab opens on (the one in play, else the newest played)."""
    cards = {c["name"]: c for c in m["results"]["cards"]}
    runs = {r["name"]: r for r in m["runs"]}
    lanes = [
        {"ruleset": r["key"], "name": r["name"], "tone": r["tone"]}
        for r in m["rulesets"]
        if r["listed"]
    ]
    keys = {x["ruleset"] for x in lanes}
    stations_of = {}
    for src in sources:
        card = cards.get(src["name"])
        if card is not None:
            stations_of[src["name"]] = station_of(src, card)
    # A situation screen's static references: the newest fresh screen of its ruleset.
    fresh_by_rs: dict[str, Mapping[str, Any]] = {}
    for src in sorted(
        (s for s in sources if stations_of.get(s["name"]) == "fresh"),
        key=lambda s: str(cards[s["name"]].get("started_at") or ""),
    ):
        fresh_by_rs[cards[src["name"]]["ruleset"]] = src
    boards = {}
    marks = []
    for src in sources:
        card = cards.get(src["name"])
        if card is None or card["ruleset"] not in keys:
            continue
        run = runs.get(src["name"]) or {}
        station = stations_of[src["name"]]
        fresh = fresh_by_rs.get(card["ruleset"]) if station == "situation" else None
        board = board_of(src, card, run, station, fresh)
        boards[card["name"]] = board
        marks.append(
            {
                "station": station,
                "ruleset": card["ruleset"],
                "run": card["name"],
                "state": board["state"],
                "state_words": MARK_WORDS[board["state"]],
                "folded": card["folded"],
                "kind": board["kind"],
                "headline": _headline(card, run, board),
                "started_at": card.get("started_at"),
            }
        )
    marks.sort(key=lambda x: str(x["started_at"] or ""))
    queue = {
        q["station"]: q for q in ((m.get("notes") or {}).get("queue") or []) if q.get("station")
    }
    used = {(x["station"], x["ruleset"]) for x in marks}
    stations = []
    for key, label in md.ROAD_STATIONS:
        if key == "first" and not any(x["station"] == "first" for x in marks):
            continue
        stations.append({"key": key, "label": label})
        if key == "engine":
            continue
        for lane in lanes:
            if (key, lane["ruleset"]) in used:
                continue
            q = queue.get(key)
            state = FROM_QUEUE.get(q["state"], LATER) if q else LATER
            marks.append(
                {
                    "station": key,
                    "ruleset": lane["ruleset"],
                    "run": None,
                    "state": state,
                    "state_words": MARK_WORDS[state],
                    "folded": False,
                    "kind": None,
                    "headline": None,
                    "started_at": None,
                }
            )
    caps = (m.get("capabilities") or {}).get("log") or []
    mark = next((c for c in caps if c.get("id") == md.ENGINE_MARK), None)
    line = (
        None
        if mark is None
        else {
            "id": mark["id"],
            "title": mark.get("title"),
            "date": mark.get("date"),
            "takes_in": list(mark.get("takes_in") or []),
        }
    )
    order = {k: i for i, (k, _) in enumerate(md.ROAD_STATIONS)}
    lane_order = {x["ruleset"]: i for i, x in enumerate(lanes)}
    walk = [
        x["run"]
        for x in sorted(
            (x for x in marks if x["run"]),
            key=lambda x: (order[x["station"]], lane_order[x["ruleset"]], str(x["started_at"])),
        )
    ]
    ordered = m["results"]["cards"]  # newest first
    first = (
        next(
            (
                c["name"]
                for c in ordered
                if c["name"] in boards and boards[c["name"]]["state"] == IN_PLAY
            ),
            None,
        )
        or next(
            (
                c["name"]
                for c in ordered
                if c["name"] in boards and boards[c["name"]]["state"] == PAUSED
            ),
            None,
        )
        or next((c["name"] for c in ordered if c["name"] in boards), None)
    )
    return {
        "stations": stations,
        "lanes": lanes,
        "marks": marks,
        "line": line,
        "walk": walk,
        "first": first,
        "boards": boards,
        "panels": list(PANELS),
        "about": list(ABOUT),
        "knob_line": KNOB_LINE,
        "looks": dict(LOOKS),
        "state_means": dict(STATE_MEANS),
        "situation_words": dict(SITUATION_WORDS),
        "stands": m["results"].get("stands"),
        "none": md.NO_RUNS,
    }


__all__ = [
    "ABOUT",
    "ALONE",
    "ARMS",
    "BRACKET_COUNT",
    "BRACKET_LINE",
    "BRACKET_OUTCOME",
    "CHANGE",
    "COUNT_WORDS",
    "ENGINE_LABEL",
    "ENGINE_PLAIN",
    "FROM_QUEUE",
    "FROM_STATE",
    "HOW_TO_READ",
    "KNOB_LINE",
    "LOOKS",
    "MARK_WORDS",
    "MOVES",
    "NOT_SHOWN",
    "NO_LIVE",
    "NO_REFERENCE",
    "NO_TITLE",
    "PANELS",
    "RULE_PLAIN",
    "SITUATION_WORDS",
    "STATE_MEANS",
    "TAKES",
    "board_of",
    "is_bracket",
    "of",
    "split_of",
    "static_key",
    "station_of",
]
