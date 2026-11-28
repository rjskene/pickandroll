"""SEASON SIM (#172, PR runs view): the lab's Runs tab, the road and one board a run.

The road: the programme's stations in the order of work, one lane a ruleset (private above,
public below, in the model's order), each run a mark on its station with its state and one
headline from its record; the capability that took in live's update is the line the road
crosses, and a run of an engine live has left is dimmed. A board: one run in three panels,
**Built** (what is held the same in both arms and the one thing that moves), **Played** (one
mark a row on one axis; a situation screen's grid; a tune's ladders and its test) and **Read**
(the numbers that matter, the state as one chip, the lead's reading).

Pure: read from the model's own sections (``model.build`` calls :func:`of` last) and the records
it was built from. Every figure is a record's; the page draws them and types none.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .. import policy
from .. import screen as sc
from .. import tune as tn
from . import model as md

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
#: What moves between the two arms, by the kind of run.
MOVES = {
    "screen": "One knob, one step: a row a pair.",
    "situation": "One knob, one step, in one situation only.",
    "tune": "Search, take, then one test on a season no search played.",
}
#: The two arms.
ARMS = {"a": "today's settings", "b": "A with one change"}
#: A tune's taking rule, short (the whole rule is ``tune.SEARCH_RULE``, behind its pop-out).
TAKES = "Takes the value past one SE with the largest gain; else stays."
#: The board's three panels, in order.
PANELS = ("built", "played", "read")
#: The few largest marks of a screen's chart that carry their number on the page.
NUMBERED = 3
#: The fixed words of the tab, behind its one "i" pop-out.
ABOUT = (
    {"term": "A pair", "words": md.READ_HOW[0]["words"]},
    {"term": "A screen", "words": md.READ_HOW[1]["words"]},
    {"term": "A tune", "words": md.READ_HOW[2]["words"]},
    {
        "term": "A whisker",
        "words": (
            "a mark is a pair's difference, B less A; its whisker is one SE either way. Clear "
            "of zero is better or worse; across zero is level."
        ),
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


def _headline(src: Mapping[str, Any], card: Mapping[str, Any], run: Mapping[str, Any]) -> dict:
    live = run.get("live") or {}
    if card["kind"] == "screen":
        c = card["screen"]["counts"]
        return {
            "n": c["up"],
            "words": "cleared up",
            "done": live.get("played"),
            "listed": (live.get("played") or 0) + (live.get("left") or 0),
        }
    left = card["tune"].get("left") or {}
    return {
        "chip": _short_verdict(card),
        "done": left.get("searched"),
        "listed": left.get("levers"),
    }


def _held(src: Mapping[str, Any], card: Mapping[str, Any], run: Mapping[str, Any]) -> list[dict]:
    """What both arms hold the same, as the Built panel's chips: the ruleset, the seasons, the
    seed, the rivals, the draft table and the capability."""
    spec = (src.get("record") or {}).get("spec") or {}
    world = spec.get("world") or {}
    arm = spec.get("arm") or {}
    cap = card.get("capability") or {}
    seasons = [md.season_words(int(t)) for t in run.get("seasons") or []]
    rivals = (arm.get("opponents") or {}).get("kind")
    draft = world.get("adp")
    out = [
        {"k": "ruleset", "v": card["ruleset_name"]},
        {"k": "season", "v": ", ".join(seasons) or None},
        {"k": "seed", "v": run.get("seed")},
        {"k": "paths", "v": run.get("paths")},
        {"k": "forecaster", "v": run.get("forecasters")},
        {"k": "rivals", "v": None if rivals is None else sc.shown(rivals)},
        {"k": "draft table", "v": None if draft is None else f"{sc.shown(draft)} table"},
        {"k": "capability", "v": None if not cap else f"version {cap.get('replay_version')}"},
    ]
    return [x for x in out if x["v"] is not None]


def _look(judged: Mapping[str, Any]) -> str:
    return {"better": "up", "worse": "down"}.get(judged["side"], "level")


def _row_marks(src: Mapping[str, Any], measure: str) -> list[dict[str, Any]]:
    """A screen's rows as marks, in the record's order: one a row (its first cell), with its
    difference on the measure, its SE and its look (up, down or level by the record's own rule,
    ``model._cells_of``), or its state when it has none."""
    rec = src.get("record") or {}
    left = set(rec.get("left") or [])
    by_key: dict[str, list[Mapping[str, Any]]] = {}
    for r in src.get("rows") or []:
        by_key.setdefault(str(r["key"]), []).append(r)
    out = []
    for key, cells in by_key.items():
        first = cells[0]
        split = split_of(first.get("lever"), key)
        knob = split[0] if split else str(first.get("lever"))
        mark: dict[str, Any] = {
            "key": key,
            "knob": knob,
            "label": md.lever_label(knob),
            "nudge": first.get("nudge"),
            "values": first.get("values"),
            "axis": split[1] if split else None,
            "situation": split[2] if split else None,
            "engine": key == md.ENGINE_ROW,
            "mean": None,
            "se": None,
            "look": None,
        }
        if not first.get("played"):
            mark["state"] = "waiting" if key in left else "not played"
            mark["why"] = first.get("why") or first.get("status")
        elif first.get("did_nothing"):
            mark["state"] = "did nothing"
        else:
            got = md._cells_of(cells[:1], measure, flip=key == md.ENGINE_ROW)[0]["measure"]
            mark |= {
                "state": "played",
                "mean": got["mean"],
                "se": got["se"],
                "look": _look(got),
                "words": got["words"],
                "paths": first.get("paths"),
                "cell": first.get("cell"),
            }
        out.append(mark)
    return out


def _domain(marks: Sequence[Mapping[str, Any]]) -> float | None:
    """The one axis of a chart: the largest reach of a mark and its whisker either side."""
    reach = [abs(m["mean"]) + (m["se"] or 0.0) for m in marks if m.get("mean") is not None]
    return max(reach) if reach else None


def _screen_played(src: Mapping[str, Any], card: Mapping[str, Any]) -> dict[str, Any]:
    measure = card["measure"]
    marks = _row_marks(src, measure)
    engine = next((m for m in marks if m["engine"]), None)
    rest = [m for m in marks if not m["engine"]]
    ranked = sorted(
        (m for m in rest if m.get("mean") is not None),
        key=lambda m: abs(m["mean"]),
        reverse=True,
    )
    for m in ranked[:NUMBERED]:
        m["numbered"] = True
    groups: dict[str, dict[str, Any]] = {}
    for m in rest:
        g = groups.setdefault(m["knob"], {"knob": m["knob"], "label": m["label"], "marks": []})
        g["marks"].append(m)
    return {
        "measure": measure,
        "measure_label": md.OUTCOMES[measure]["label"],
        "groups": list(groups.values()),
        "engine": engine,
        "domain": _domain(marks),
    }


def _situation_played(
    src: Mapping[str, Any], card: Mapping[str, Any], fresh: Mapping[str, Any] | None
) -> dict[str, Any]:
    """A situation screen as a grid: a knob's nudge a line, the situations across (the phases,
    then the standing's bands), each cell a mark; beside each line the same knob's static row
    from the ruleset's fresh screen, when that record holds it."""
    measure = card["measure"]
    marks = _row_marks(src, measure)
    statics = {}
    if fresh is not None:
        statics = {m["key"]: m for m in _row_marks(fresh, measure)}
    columns = [
        {"axis": axis, "situation": w, "label": SITUATION_WORDS[w]}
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
                "tag": tag,
                "static": statics.get(ref),
                "cells": {},
            },
        )
        line["cells"][f"{m['axis']}.{m['situation']}"] = m
    every = marks + [x["static"] for x in lines.values() if x["static"]]
    return {
        "measure": measure,
        "measure_label": md.OUTCOMES[measure]["label"],
        "columns": columns,
        "lines": list(lines.values()),
        "static_from": None if fresh is None else fresh["name"],
        "domain": _domain(every),
    }


def _tune_played(card: Mapping[str, Any]) -> dict[str, Any]:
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
        },
    }


def _tiles(card: Mapping[str, Any], played: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The Read panel's tiles: the two or three numbers that matter, each with its label (and
    its SE where it has one)."""
    if card["kind"] == "screen":
        c = card["screen"]["counts"]
        b = (card["screen"]["baseline"] or [None])[0]
        out = [
            {"label": "cleared up", "n": c["up"], "look": "up"},
            {"label": "cleared down", "n": c["down"], "look": "down"},
            {"label": "inside one SE", "n": c["level"], "look": "level"},
        ]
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
            "label": "playoff odds, B less A",
            "mean": run["made_playoffs"]["mean"],
            "se": run["made_playoffs"]["se"],
            "outcome": "made_playoffs",
            "look": _look(run["made_playoffs"]),
        },
        {
            "label": "final rank, B less A",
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
        "moves": MOVES[kind],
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
        built["test"] = (
            md.season_words(int(confirm))
            if isinstance(confirm, int) and not isinstance(confirm, bool)
            else None
        )
        built["rivals"] = list(tn.RIVALS_WORDS.values())
    if kind == "screen":
        played = _screen_played(src, card)
    elif kind == "situation":
        played = _situation_played(src, card, fresh)
    else:
        played = _tune_played(card)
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
            "not_shown": card["not_shown"],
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
                "headline": _headline(src, card, run),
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
        "situation_words": dict(SITUATION_WORDS),
        "stands": m["results"].get("stands"),
        "none": md.NO_RUNS,
    }


__all__ = [
    "ABOUT",
    "ARMS",
    "FROM_QUEUE",
    "FROM_STATE",
    "MARK_WORDS",
    "MOVES",
    "PANELS",
    "SITUATION_WORDS",
    "TAKES",
    "board_of",
    "of",
    "split_of",
    "static_key",
    "station_of",
]
