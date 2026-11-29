"""SEASON SIM (#172, PR lab): the lab's model, pure.

The records the simulator already writes and the lead's notes in, one dict out (:func:`build`).
Nothing here reads a file, plays a season or writes anything: the server (``lab/server.py``)
reads the records and hands them over, and the page draws what this returns. Every number the
page shows is here.

The sections, as the page has them:

- **rulesets**: the runs grouped by their league's rules less the rivals' (:func:`ruleset_key`),
  each with its baseline (from a screen row that sets nothing but its tier in both arms), what its
  screens tried, its strongest row, the four stages of "is the seat getting better?", and its
  checks;
- **knobs**: every row of every screen, with each outcome's paired difference, its SE and its
  ratio; and the rows two rulesets share;
- **checks**: the luck figures and the flags (:data:`LUCK`), by ruleset and in all;
- **runs** and **tunes**: each run's pieces, pairs, audit and code; a tune's search and its
  confirmation;
- **seasons**: the seasons' ledger, from the records and the notes' roles;
- **capabilities** (PR capabilities): the simulator's log of marks (``sim/capabilities.py``),
  the live engine's changes from the notes, what each run was played on and was behind live
  in, and where a ruleset's figures cross a mark;
- **results** (PR results tab): one card a screen or tune, newest first, each run's outcome in
  plain words (:func:`results_of`), which the Runs tab's road reads;
- **notes**: the lead's notes as given (:func:`notes_of` checks them);
- **generated**: when, on what code, what was read and what was refused.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from itertools import pairwise
from statistics import NormalDist
from typing import Any

from .. import capabilities as cap
from .. import policy
from .. import screen as sc
from .. import tune as tn

#: The model's own version (its shape, for the page): no record's version moves with it. 2 since
#: PR live screen: a screen's run names its folder and its state as played (:func:`live_state`),
#: and the notes' ``state`` may name the planned pieces. 3 since PR results tab: the model's
#: ``results`` (one card a screen or tune, :func:`results_of`), the Knobs page's line, and a
#: tune's state as played (:func:`tune_state`) on its run. 4 since PR runs view: the model's
#: ``road`` (the Runs tab, ``road.of``: the road's stations, lanes and marks, and one board a
#: run), a lever's plain line (``plain`` in :data:`LEVERS`), a screen row's ``override``, a
#: notes queue item's optional ``station``, a bracket row told apart (a screen row's ``bracket``,
#: no difference on an outcome the standings decide, ``knobs.cannot``, the tried counts'
#: ``bracket``), and no ``screen_view`` (the Screen tab became the Runs tab).
LAB_VERSION = 4

#: The outcomes a pair records, in the page's order, with their words and which way is better.
OUTCOMES: Mapping[str, Mapping[str, Any]] = {
    "matchup_wins": {"label": "Matchup wins", "better": 1, "share": False},
    "category_wins": {"label": "Category wins", "better": 1, "share": False},
    "made_playoffs": {"label": "Playoff odds", "better": 1, "share": True},
    "rank": {"label": "Final rank", "better": -1, "share": False},
    "title": {"label": "Title odds", "better": 1, "share": True},
}
#: The counts a row's tip shows, by the record's names.
COUNTS = ("adds_per_week", "landed", "claims_placed", "claims_won", "claims_lost", "weeks_at_cap")
#: The rules' keys that are the rivals' and not the league's: left out of a ruleset's key.
RIVAL_KEYS = ("rival_bids", "rival_scale")

OK, WATCH, PROBLEM = "ok", "watch", "problem"
LEVELS = (OK, WATCH, PROBLEM)

#: The share of tries with no real effect whose difference clears one SE, two SE: both sides of
#: the normal, about 0.317 and 0.0455.
ONE_SE = 2.0 * (1.0 - NormalDist().cdf(1.0))
TWO_SE = 2.0 * (1.0 - NormalDist().cdf(2.0))
#: The corrected bar's two-sided share for the whole family of tries: the bar for n tries is
#: the normal quantile of ``FAMILY / 2 / n`` (0.025 over n), and luck alone clears it
#: ``FAMILY`` times in all, whatever n.
FAMILY = 0.05
LUCK = (
    "a try is a played pair's cell that did something (a row that did nothing is no try, nor is a "
    "bracket test: the standings are final before the bracket starts, so the measure cannot see "
    "it); with no real effect a difference over its SE is about normal, so about 0.317 of tries "
    "clear one SE (0.159 each way), about 0.0455 clear two SE, and the corrected bar, the normal "
    "quantile of 0.025 over the number of tries, is cleared by luck alone 0.05 times in all"
)

#: The levers by name: a label, what the lever does for the seat in plain words (``plain``, the
#: Runs tab's line, PR runs view) and what it is in the README's own words (``words``, the hover).
#: A lever not here shows its name.
LEVERS: Mapping[str, Mapping[str, str]] = {
    "protection_floor": {
        "label": "Protection floor",
        "plain": "how much better the best pickup must be than a protected player of the seat's before he may be dropped",
        "words": "the engine's protection floor; its step is a game by scoring",
    },
    "daily_cap": {
        "label": "Daily add cap",
        "plain": "the most adds the seat may make in a day",
        "words": "the moves a seat may queue in a day, a whole number from 1 to 3",
    },
    "plan_floor_cats": {
        "label": "Plan floor (categories)",
        "plain": "how much a week's streaming plan must gain before the seat follows it, in a categories league",
        "words": "the gain a week plan must clear in a categories league, the gate a plan clears",
    },
    "plan_floor_points": {
        "label": "Plan floor (points)",
        "plain": "how much a week's streaming plan must gain before the seat follows it, in a points league",
        "words": "the gain a week plan must clear in a points league",
    },
    "horizon_weight": {
        "label": "Horizon weight",
        "plain": "how the seat's strategy weighs this week against the weeks after it and the season",
        "words": "the weighted search's mix of horizons: even, natural or season",
    },
    "three_weight": {
        "label": "Three weeks' weight",
        "plain": "how much the next three weeks count beside this week when the seat picks a week's plan",
        "words": "under the queue's rule, the weight of the three weeks in the queue's score",
    },
    "stash_threshold": {
        "label": "Stash threshold",
        "plain": "how much better a player must be before the seat drops an injured player of its own who is coming back",
        "words": (
            "by how much the player who keeps a spot must beat a returning player's value net "
            "of his return before the returning player may leave"
        ),
    },
    "faab_sizing": {
        "label": "FAAB bid sizing",
        "plain": "how big the seat's waiver bids are, as a multiple of its usual bid",
        "words": "the live bid rule's multiplier, read in a FAAB run by a seat that bids",
    },
    "season_weight": {
        "label": "Rest-of-season weight",
        "plain": "how much the rest of the season counts beside the next few weeks when the seat weighs a move",
        "words": (
            "the season term's weight: a set's score gains season_weight times its worth over "
            "the rest of the season; the baseline's is 0 and the nudges add a weight"
        ),
    },
    "playoff_weight": {
        "label": "Playoff weeks' weight",
        "plain": "how much a game in the playoff weeks counts against a regular-season game, when the rest of the season counts",
        "words": "how many times a game in the bracket's weeks counts in the season term",
    },
    "pool": {
        "label": "Candidate pool size",
        "plain": "how many free agents the seat looks at before it chooses its moves",
        "words": "the candidates the exact tier's set and week plan search, and the surrogate's",
    },
    "min_gain": {
        "label": "Minimum gain for a move",
        "plain": "how much better a pickup must be before the seat makes the move",
        "words": "the least gain a candidate or a set must make, in the league's measure",
    },
    "weeks_ahead": {
        "label": "Weeks looked ahead",
        "plain": "how far forward the seat plans, in weeks",
        "words": "the weeks a problem looks ahead, this one included",
    },
    "surrogate_days": {
        "label": "Decision days (fast tier)",
        "plain": "the days of the week the quick version of the seat decides its moves",
        "words": "the days the surrogate solves",
    },
    "executes": {
        "label": "What the seat executes",
        "plain": "which of the engine's answers the seat acts on: its recommended moves, its strategy's, or its queue",
        "words": "three (the recommended set), weighted (the strategy route) or queue",
    },
    "execute_plan": {
        "label": "Execute the week plan",
        "plain": "whether the seat also makes the streaming plan's moves that fall due",
        "words": "whether the streaming plan's due steps are queued beside the set",
    },
    "system": {
        "label": "Projection source",
        "plain": "whose player projections the seat reads: one source, the other, or a mix",
        "words": "which of the two stand-ins the seat's own forecast reads, or a mix",
    },
    "blend": {
        "label": "Projection mix",
        "plain": "how much of each projection source the seat mixes, when it mixes",
        "words": "the mix of the two stand-ins when the system is blend",
    },
    "guard": {
        "label": "Season guard",
        "plain": "whether the seat may make a move that helps now but hurts its rest of the season",
        "words": "block (the default, as live) or off: whether a set that loses on the rest of the season may be queued",
    },
    "stake": {
        "label": "Week's stake",
        "plain": "how far a week that decides the playoffs makes the seat play for that week over the rest",
        "words": "how much the week's stake for the seat scales down the season term after this week",
    },
    "bid.week": {
        "label": "Bid: this week's weight",
        "plain": "how much a pickup's help this week counts in its bid",
        "words": "the weight of the move's gain on the week",
    },
    "bid.season": {
        "label": "Bid: season's weight",
        "plain": "how much a pickup's help over the rest of the season counts in its bid",
        "words": "the weight of the move's gain over the rest of the season",
    },
    "bid.pace.k": {
        "label": "Bid pacing strength",
        "plain": "how hard the seat bids up when it has money to spare, and down when it is short",
        "words": "bid up when ahead of a spending path, down when behind: how hard",
    },
    "bid.pace.reserve": {
        "label": "Bid pacing reserve",
        "plain": "how much of the budget the seat keeps back for later",
        "words": "the share of the budget the spending path keeps back",
    },
    "bid.routine": {
        "label": "Bid routine",
        "plain": "what the seat bids on an ordinary pickup: 0 or 1 dollar",
        "words": "what a claim worth no more than a typical one bids: 0 or 1 dollars",
    },
    "bid.rival_cap": {
        "label": "Bid cap at opponents' level",
        "plain": "never bid more than the richest other team could, plus one",
        "words": "never more than the richest other team's dollars left, plus one",
    },
    "bid.shade": {
        "label": "Bid shading",
        "plain": "never bid more than the other teams' usual winning bids, plus one",
        "words": "never more than a quantile of the other teams' winning bids, plus one",
    },
    "guard_pool": {
        "label": "Guard's list size",
        "plain": "how many more free agents the seat checks against the rest of its season, beside its best ones",
        "words": "the size of the guard's list the exact tier's pools take beside their best pool",
    },
    # The take-in's (PR take-in; labels since PR live screen): the odds calibration's knobs.
    "later_weeks": {
        "label": "Later weeks' roster",
        "plain": "how the engine sees each team's later weeks: its whole roster with return dates, or its healthy players only",
        "words": (
            "the roster a team's later week is projected on: legal (live's: held slots, told "
            "return dates, each day's active spots) or uncapped (the simulator's rule before)"
        ),
    },
    "rate_shrink": {
        "label": "Recent-form weight",
        "plain": "how much a player's recent games move his projection",
        "words": "the most weight a player's recent form takes in his per-game line; 0 blends none",
    },
    "rate_shrink_games": {
        "label": "Recent-form games",
        "plain": "how many recent games it takes before recent form counts at half its weight",
        "words": "the games in the recent window at which recent form takes half its weight",
    },
    "rate_cv": {
        "label": "Line's error (spread)",
        "plain": "how unsure the engine is of a player's per-game line, which widens a week's range",
        "words": "the per-game line's own error as a share of it, which widens the week's spread",
    },
    "miss_rate": {
        "label": "Missed games (spread)",
        "plain": "how often the engine expects a healthy player to miss a game",
        "words": "the chance a healthy player misses a started game, which discounts the games",
    },
}
#: A tier in the page's words.
TIERS = {
    "surrogate": "fast tier",
    "exact": "exact tier",
    "ranking": "ranking tier",
    "static": "static",
}
#: A season's roles, as the notes and the ledger name them.
ROLES = ("search", "confirm", "holdout", "current", "replay")
#: What the season's view is (PR viewer): it plays a trace the ``trace`` command wrote.
VIEWER = (
    "One path of one pair, both arms at once, played day by day from a trace: what differs "
    "between the arms, the knobs in force, each arm's move of the day, the week's matchup and "
    "the season's race. A trace is made by the trace command; the lab plays nothing."
)


#: The line the Season tab never drops (PR viewer).
VIEWER_NOTE = (
    "One path proves nothing: a pair is judged on its record's figures over every path, on the "
    "Knobs page."
)


class NotesError(ValueError):
    """A notes file that is not the schema (:func:`notes_of`), by name."""


# --------------------------------------------------------------------------- the notes
#: The Runs tab's road (PR runs view): the programme's stations in the order of work, each a
#: key and its label (``road.station_of`` puts each run on one). A notes queue item may name
#: its station (``station``, optional): a ruleset with no run there takes the item's state.
ROAD_STATIONS: tuple[tuple[str, str], ...] = (
    ("first", "First screens"),
    ("engine", "Engine update"),
    ("fresh", "Fresh screens"),
    ("tunes", "Short tunes"),
    ("situation", "Situation screens"),
    ("dynamic", "Dynamic stage"),
    ("exact", "Exact rows"),
    ("many", "Many rulesets"),
)
#: The notes' sections: each a list of items with these fields (required, then optional), or
#: for ``state`` one item, for ``rulesets`` a mapping by ruleset key.
NOTE_ITEMS: Mapping[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "queue": (("title", "what", "state"), ("size", "say", "station")),
    "assessments": (("date", "level", "text"), ("run", "ruleset")),
    "looks": (("name", "date", "what", "result"), ("issue",)),
    "openings": (("title", "why", "state"), ("cost",)),
    "proposals": (("date", "title", "text"), ("state",)),
    "seasons": (("id", "role"), ("note",)),
    # The live engine's changes (PR capabilities): the lead writes one for each word the master
    # posts on #172; ``taken_in`` is the replay version that took it in, or null.
    "engine": (("date", "issue", "title", "words"), ("taken_in",)),
}
NOTE_CHOICES: Mapping[str, Mapping[str, tuple[str, ...]]] = {
    "queue": {
        "state": ("word", "running", "later", "done", "planned"),
        "station": tuple(k for k, _ in ROAD_STATIONS),
    },
    "assessments": {"level": LEVELS},
    "openings": {"state": ("asked", "planned", "idea", "later", "done")},
    "proposals": {"state": ("asked", "taken", "declined")},
    "seasons": {"role": ROLES},
}
NOTE_KEYS = ("state", *NOTE_ITEMS, "rulesets", "stands")
_SEASON_ID = re.compile(r"^(\d{4})-(\d{2})$")


def season_words(season: int) -> str:
    """An ESPN season id as the page says it: 2023 is 2022-23."""
    return f"{season - 1}-{str(season)[2:]}"


def season_of(text: str) -> int | None:
    """A season said as "2022-23", by its ESPN id (2023); None when it is not one."""
    m = _SEASON_ID.match(text)
    if m is None:
        return None
    start, end = int(m.group(1)), int(m.group(2))
    return start + 1 if (start + 1) % 100 == end else None


def _text(x: Any, where: str) -> str:
    if not isinstance(x, str) or not x.strip():
        raise NotesError(f"notes: {where}: a non-empty text")
    return x


def _item(x: Any, section: str, i: int) -> dict[str, Any]:
    where = f"{section}[{i}]"
    if not isinstance(x, Mapping):
        raise NotesError(f"notes: {where}: an object")
    need, may = NOTE_ITEMS[section]
    unknown = sorted(set(x) - set(need) - set(may))
    if unknown:
        raise NotesError(f"notes: {where}: {unknown[0]!r} is not a field of {section}")
    out: dict[str, Any] = {}
    for key in (*need, *may):
        if key not in x:
            if key in need:
                raise NotesError(f"notes: {where}: {key!r} is missing")
            continue
        if section == "engine" and key == "taken_in":
            v = x[key]
            if v is not None and (isinstance(v, bool) or not isinstance(v, int) or v < 1):
                raise NotesError(
                    f"notes: {where}.taken_in: a replay version (a whole number from 1) or null"
                )
            out[key] = v
            continue
        out[key] = _text(x[key], f"{where}.{key}")
    if section == "engine" and not cap.ISSUE.fullmatch(out["issue"]):
        raise NotesError(f"notes: {where}.issue: {out['issue']!r} is not an issue like #485")
    if "date" in out:
        try:
            date.fromisoformat(out["date"])
        except ValueError:
            raise NotesError(
                f"notes: {where}.date: {out['date']!r} is not a date (YYYY-MM-DD)"
            ) from None
    for key, choices in NOTE_CHOICES.get(section, {}).items():
        if key in out and out[key] not in choices:
            raise NotesError(
                f"notes: {where}.{key}: {out[key]!r} is not one of {', '.join(choices)}"
            )
    if section == "seasons":
        season = season_of(out["id"])
        if season is None:
            raise NotesError(f"notes: {where}.id: {out['id']!r} is not a season like 2022-23")
        out["season"] = season
    return out


def notes_of(x: Any) -> dict[str, Any]:
    """The lead's notes, checked: an object of :data:`NOTE_KEYS`, each optional. ``state`` is
    ``{"running": text or null, "text": text}`` and may add ``"pieces"``, the planned pieces of
    the screen in play in words (PR live screen); each list section's items have the fields of
    :data:`NOTE_ITEMS` (required, then optional), texts all but an ``engine`` item's
    ``taken_in`` (a replay version or null), a ``date`` as YYYY-MM-DD and the choices of
    :data:`NOTE_CHOICES`; a season's ``id`` is said as 2022-23, an ``engine`` item's ``issue``
    as #485. ``rulesets`` maps a
    ruleset's key to ``{"name", "order", "flags"}``, each optional, a flag ``{"level", "title",
    "text"}``. ``stands`` (PR results tab), optional, is the lead's own summary across runs, the
    Results tab's "Where it stands": ``{"date": YYYY-MM-DD, "lines": [text, ...]}``, one line or
    more. Anything else is refused by name (:class:`NotesError`)."""
    if not isinstance(x, Mapping):
        raise NotesError("notes: the file holds no object")
    unknown = sorted(set(x) - set(NOTE_KEYS))
    if unknown:
        raise NotesError(f"notes: {unknown[0]!r} is not a section (one of {', '.join(NOTE_KEYS)})")
    out: dict[str, Any] = {k: [] for k in NOTE_ITEMS}
    out["state"] = None
    out["rulesets"] = {}
    if "state" in x:
        s = x["state"]
        if not isinstance(s, Mapping) or set(s) - {"running", "text", "pieces"}:
            raise NotesError("notes: state: an object of running, text and pieces")
        running = s.get("running")
        if running is not None:
            running = _text(running, "state.running")
        out["state"] = {"running": running, "text": _text(s.get("text"), "state.text")}
        # The planned pieces of the screen in play, in words (PR live screen): the record knows
        # when its pieces ran, never when the next will.
        if "pieces" in s:
            out["state"]["pieces"] = _text(s["pieces"], "state.pieces")
    for section in NOTE_ITEMS:
        if section not in x:
            continue
        items = x[section]
        if not isinstance(items, list):
            raise NotesError(f"notes: {section}: a list")
        out[section] = [_item(item, section, i) for i, item in enumerate(items)]
    out["stands"] = None
    if "stands" in x:
        st = x["stands"]
        if not isinstance(st, Mapping) or set(st) != {"date", "lines"}:
            raise NotesError("notes: stands: an object of date and lines")
        day = _text(st["date"], "stands.date")
        try:
            date.fromisoformat(day)
        except ValueError:
            raise NotesError(f"notes: stands.date: {day!r} is not a date (YYYY-MM-DD)") from None
        lines = st["lines"]
        if not isinstance(lines, list) or not lines:
            raise NotesError("notes: stands.lines: a list of one line or more")
        out["stands"] = {
            "date": day,
            "lines": [_text(v, f"stands.lines[{i}]") for i, v in enumerate(lines)],
        }
    rs = x.get("rulesets", {})
    if not isinstance(rs, Mapping):
        raise NotesError("notes: rulesets: an object by ruleset key")
    for key, v in rs.items():
        where = f"rulesets.{key}"
        if not isinstance(v, Mapping) or set(v) - {"name", "order", "flags"}:
            raise NotesError(f"notes: {where}: an object of name, order and flags")
        got: dict[str, Any] = {"flags": []}
        if "name" in v:
            got["name"] = _text(v["name"], f"{where}.name")
        if "order" in v:
            if isinstance(v["order"], bool) or not isinstance(v["order"], int):
                raise NotesError(f"notes: {where}.order: a whole number")
            got["order"] = v["order"]
        flags = v.get("flags", [])
        if not isinstance(flags, list):
            raise NotesError(f"notes: {where}.flags: a list")
        for i, f in enumerate(flags):
            fw = f"{where}.flags[{i}]"
            if not isinstance(f, Mapping) or set(f) != {"level", "title", "text"}:
                raise NotesError(f"notes: {fw}: an object of level, title and text")
            if f["level"] not in LEVELS:
                raise NotesError(
                    f"notes: {fw}.level: {f['level']!r} is not one of {', '.join(LEVELS)}"
                )
            got["flags"].append(
                {
                    "level": f["level"],
                    "title": _text(f["title"], f"{fw}.title"),
                    "text": _text(f["text"], f"{fw}.text"),
                    "from": "notes",
                }
            )
        out["rulesets"][str(key)] = got
    return out


# --------------------------------------------------------------------------- figures
def _num(x: Any) -> float | None:
    if isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x):
        return None
    return float(x)


def stat(block: Mapping[str, Any] | None, key: str) -> dict[str, Any]:
    """One outcome's ``{mean, se, n}`` from a record's block of them."""
    v = (block or {}).get(key) or {}
    n = v.get("n")
    return {
        "mean": _num(v.get("mean")),
        "se": _num(v.get("se")),
        "n": n if isinstance(n, int) else None,
    }


def diff_of(block: Mapping[str, Any] | None, outcome: str) -> dict[str, Any]:
    """A paired difference on ``outcome`` (B less A), with its ratio to its SE, the ratio signed
    so that above zero is better for the seat (``z``), whether it clears one SE (as the screen
    reads its measure: the mean's size above the SE; never without an SE) and which side it is
    on. An SE of zero gives no ratio."""
    d = stat(block, outcome)
    mean, se, better = d["mean"], d["se"], OUTCOMES[outcome]["better"]
    ratio = mean / se if mean is not None and se else None
    d["ratio"] = ratio
    d["z"] = None if ratio is None else ratio * better
    d["clears"] = mean is not None and se is not None and abs(mean) > se
    d["side"] = "none" if not mean else ("better" if mean * better > 0 else "worse")
    return d


def outcomes_of(block: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {o: stat(block, o) for o in OUTCOMES}


def diffs_of(block: Mapping[str, Any] | None) -> dict[str, dict[str, Any]]:
    return {o: diff_of(block, o) for o in OUTCOMES}


#: The one outcome a bracket test can move (:func:`is_bracket`): the regular season is over
#: before the bracket starts, so its standings are final and only the title odds are left.
BRACKET_OUTCOME = "title"
#: A bracket test's difference on an outcome the standings decide: no number, never a 0.
CANNOT_MOVE = "cannot move: the standings are final before the bracket starts"
#: Bracket tests counted apart from the tests the league's measure can see.
BRACKET_COUNT = "bracket tests, read on title odds"
#: Checks: the bracket tests left out of the tries, beside their count (PR runs view, R1).
CHECKS_APART = "bracket tests left out: the measure cannot see them"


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
    over before it starts, so only the title odds can move (:data:`BRACKET_OUTCOME`)."""
    return (axis, where) == (policy.PHASE, policy.BRACKET)


def bracket_row(row: Mapping[str, Any]) -> bool:
    """A screen row that changes its knob in the bracket's weeks alone, told by its axis and
    situation (never by a zero)."""
    split = split_of(row.get("lever"), row.get("key"))
    return bool(split) and is_bracket(split[1], split[2])


def bracket_diffs(diff: Mapping[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """A bracket row's differences: the title odds' as the record has them; on every outcome
    the standings decide, no number and ``cannot`` (the record's 0 with SE 0 is not a level
    reading: nothing there could move)."""
    return {
        o: dict(d) if o == BRACKET_OUTCOME else diff_of(None, o) | {"cannot": True}
        for o, d in diff.items()
    }


def domain(rows: Sequence[Mapping[str, Any]], outcome: str) -> dict[str, float]:
    """The forest's half-width for ``outcome`` over the rows that did something: in the
    outcome's units, the largest mean plus two SE rounded up at its first digit; in SEs, the
    largest ratio plus two, whole, at least four."""
    raw, z = 0.0, 0.0
    for r in rows:
        d = (r.get("diff") or {}).get(outcome) or {}
        if d.get("mean") is None or r.get("did_nothing"):
            continue
        raw = max(raw, abs(d["mean"]) + 2 * (d["se"] or 0.0))
        if d.get("ratio") is not None:
            z = max(z, abs(d["ratio"]) + 2)
    if raw > 0:
        p = 10 ** math.floor(math.log10(raw))
        raw = math.ceil(raw / p - 1e-9) * p
    else:
        raw = 1.0
    return {"raw": raw, "se": float(max(4, math.ceil(z)))}


def luck(zs: Sequence[float | None]) -> dict[str, Any]:
    """Seen against luck alone over the tries ``zs`` (each try's difference over its SE): at one
    SE, at two, and at the bar corrected for their number (:data:`LUCK`)."""
    n = len(zs)
    sizes = [abs(z) for z in zs if z is not None]
    bar = -NormalDist().inv_cdf(FAMILY / 2 / n) if n else None
    bars = [
        {
            "name": "Clears 1 SE",
            "bar": 1.0,
            "note": None,
            "seen": sum(1 for z in sizes if z > 1),
            "luck": n * ONE_SE,
        },
        {
            "name": "Clears 2 SE",
            "bar": 2.0,
            "note": None,
            "seen": sum(1 for z in sizes if z > 2),
            "luck": n * TWO_SE,
        },
    ]
    if bar is not None:
        bars.append(
            {
                "name": f"Clears {bar:.1f} SE",
                "bar": bar,
                "note": f"the bar corrected for {n} tries",
                "seen": sum(1 for z in sizes if z > bar),
                "luck": FAMILY,
            }
        )
    return {"tries": n, "bar": bar, "bars": bars, "rule": LUCK}


# --------------------------------------------------------------------------- rulesets
def ruleset_key(rules: Mapping[str, Any]) -> str:
    """A stable key from a run's league rules less the rivals' (:data:`RIVAL_KEYS`): a short
    hash of their canonical JSON."""
    kept = {k: v for k, v in rules.items() if k not in RIVAL_KEYS}
    blob = json.dumps(kept, sort_keys=True, separators=(",", ":"), default=str)
    return "rs-" + hashlib.sha256(blob.encode()).hexdigest()[:8]


def ruleset_name(rules: Mapping[str, Any]) -> str:
    """A ruleset's name when the notes give none: its format and its waivers."""
    if rules.get("scoring") == "points":
        fmt = "Points"
    elif rules.get("h2h") == "each_category":
        fmt = "Every category"
    else:
        fmt = "One win a matchup"
    waivers = {"faab": "FAAB", "priority": "waivers by priority"}.get(
        str(rules.get("waivers")), "no waivers"
    )
    return f"{fmt}, {waivers}"


def rules_label(label: str | None) -> str:
    """A record's league label less the rivals' clause (its last, in a FAAB league)."""
    text = str(label or "")
    cut = text.find(", the rivals' bids")
    return text if cut < 0 else text[:cut]


def _league_of(world: Mapping[str, Any]) -> dict[str, str]:
    """The ``--league`` flag's parts (``teams=12,slots=13,...``), as typed; empty without one."""
    out = {}
    for part in str(world.get("league") or "").split(","):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = v.strip()
    return out


def chips(
    rules: Mapping[str, Any], world: Mapping[str, Any], shapes: Sequence[Mapping[str, Any]] | None
) -> list[str]:
    """A ruleset's chips, in words: its league's shape (from a pair's record, else the flag),
    its held slots, its format, its waivers and its lineup rule."""
    out: list[str] = []
    shape = shapes[0] if shapes and len(shapes) == 1 else None
    flag = _league_of(world)
    if shapes and len(shapes) > 1:
        out.append(f"a grid of {len(shapes)} league shapes")
    # A shape's ``slots`` is its list of positions: the chip counts them.
    teams = _count((shape or {}).get("teams", flag.get("teams")))
    slots = _count((shape or {}).get("slots", flag.get("slots")))
    adds = _count((shape or {}).get("weekly_adds", flag.get("adds")))
    if teams is not None:
        out.append(f"{teams} teams")
    if slots is not None:
        out.append(f"{slots} roster spots")
    held = list(rules.get("held") or [])
    for kind in dict.fromkeys(held):
        n = held.count(kind)
        out.append(f"{n} {kind} slot{'s' if n > 1 else ''}")
    if adds is not None:
        out.append(f"{adds} adds a week")
    if rules.get("scoring") == "points":
        out.append("points")
    else:
        out.append(
            "every category counts"
            if rules.get("h2h") == "each_category"
            else "one win per matchup"
        )
    waivers = rules.get("waivers")
    if waivers == "faab":
        out.append(f"FAAB, ${_words(rules.get('budget'))}")
    elif waivers == "priority":
        out.append("waivers by priority")
    else:
        out.append("no waivers")
    if waivers in ("faab", "priority"):
        out.append(
            "every add is a claim"
            if rules.get("waiver_rule") == "continuous"
            else f"a dropped player waits {_words(rules.get('waiver_days'))} days"
        )
    if rules.get("lineup_from") == "today":
        out.append("an add plays the same day")
    po_teams = (shape or {}).get("playoff_teams")
    po_weeks = (shape or {}).get("playoff_weeks")
    if po_teams is None and "playoffs" in flag and "/" in flag["playoffs"]:
        po_teams, po_weeks = flag["playoffs"].split("/", 1)
    if po_teams is not None:
        out.append(f"{_words(po_teams)} playoff teams, {_words(po_weeks)} weeks")
    return out


def teams_of(world: Mapping[str, Any], shapes: Sequence[Mapping[str, Any]] | None) -> int | None:
    """The league's teams, when its runs played one shape (a rank is out of them); else None."""
    if shapes:
        got = {sh.get("teams") for sh in shapes}
        return got.pop() if len(got) == 1 and isinstance(next(iter(got)), int) else None
    t = _league_of(world).get("teams")
    return int(t) if t and t.isdigit() else None


# --------------------------------------------------------------------------- a screen
def _cells(result: Mapping[str, Any]) -> list[tuple[str, str, Mapping[str, Any]]]:
    return [
        (t, label, cell)
        for t, by_label in (result.get("cells") or {}).items()
        for label, cell in by_label.items()
    ]


def _counts(payload: Mapping[str, Any] | None, t: str, label: str) -> dict[str, dict[str, Any]]:
    by = (((payload or {}).get("counts") or {}).get("by_season") or {}).get(t, {}).get(label, {})
    return {
        side: {c: _num(((by.get(side) or {}).get(c) or {}).get("mean")) for c in COUNTS}
        for side in ("a", "b", "rivals")
    }


def _audit(payload: Mapping[str, Any] | None) -> tuple[int, int]:
    a = (payload or {}).get("audit") or {}
    return len(a.get("breaches") or []), int(a.get("paths_voided") or 0)


def _shown(x: Any) -> str:
    return sc.shown(x)


def lever_label(name: str) -> str:
    return (LEVERS.get(name) or {}).get("label", name)


def lever_plain(name: str) -> str | None:
    """What a lever does for the seat, in plain words (PR runs view); None for a lever not here."""
    return (LEVERS.get(name) or {}).get("plain")


def screen_rows(
    run: str,
    rk: str,
    record: Mapping[str, Any],
    pairs: Mapping[str, Mapping[str, Any]],
    lacks: list[str],
) -> list[dict[str, Any]]:
    """A screen's rows for the Knobs page: one for each row not played, one for each cell of a
    played row, with both arms' outcomes from the pair's record, the difference on every
    outcome, the record's own "survives" (on the league's measure, in that cell) and "did
    nothing", the counts the tip shows and the pair's audit. A bracket row (``bracket``,
    :func:`bracket_row`) holds no difference on an outcome the standings decide
    (:func:`bracket_diffs`)."""
    measure = record.get("measure") or "matchup_wins"
    out = []
    for row in record.get("rows") or []:
        values = row.get("values")
        base = {
            "run": run,
            "ruleset": rk,
            "lever": row.get("lever"),
            "label": lever_label(str(row.get("lever"))),
            "key": row.get("key"),
            "override": row.get("override"),
            "nudge": row.get("nudge"),
            "values": None
            if not values
            else {"a": _shown(values.get("a")), "b": _shown(values.get("b"))},
            "tier": row.get("tier"),
            "both": {k: _shown(v) for k, v in (row.get("both") or {}).items() if k != "tier"},
            "status": row.get("status"),
            "why": row.get("why"),
            "note": row.get("note"),
            "measure": measure,
            "bracket": bracket_row(row),
        }
        result = row.get("result")
        if not result:
            out.append(base | {"played": False, "cell": None})
            continue
        payload = pairs.get(str(row.get("file") or f"{row.get('key')}.json"))
        if payload is None:
            lacks.append(f"screen {run}: the pair {row.get('key')}'s record is not in the folder")
        breaches, voided = _audit(payload)
        for t, label, cell in _cells(result):
            res = (((payload or {}).get("results") or {}).get(t) or {}).get(label) or {}
            diff = diffs_of(cell.get("difference"))
            out.append(
                base
                | {
                    "played": True,
                    "cell": f"{t} {label}",
                    "season": int(t),
                    "forecaster": label,
                    "paths": cell.get("paths"),
                    "did_nothing": bool(result.get("did_nothing")),
                    "survives": bool(result.get("survives")) and bool(cell.get("clears")),
                    "a": outcomes_of(res.get("a")) if res else None,
                    "b": outcomes_of(res.get("b")) if res else None,
                    "diff": bracket_diffs(diff) if base["bracket"] else diff,
                    "counts": _counts(payload, t, label),
                    "breaches": breaches,
                    "voided": int(result.get("voided") or voided),
                }
            )
    return out


def baseline_of(
    run: str, record: Mapping[str, Any], pairs: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any] | None:
    """The baseline's outcomes in a screen: arm A of a played row whose ``both`` is empty but for
    its ``tier`` (every row's ``both`` records the tier it plays on; a row that sets anything
    else in both arms plays another baseline), the first such row in the list's order; None
    when the screen has none, or its record is not in the folder."""
    for row in record.get("rows") or []:
        if not row.get("result") or set(row.get("both") or {}) - {"tier"}:
            continue
        payload = pairs.get(str(row.get("file") or f"{row.get('key')}.json"))
        if payload is None:
            continue
        cells = []
        for t, by_label in (payload.get("results") or {}).items():
            for label, res in by_label.items():
                cells.append(
                    {
                        "cell": f"{t} {label}",
                        "season": int(t),
                        "season_words": season_words(int(t)),
                        "forecaster": label,
                        "paths": res.get("paths"),
                        "outcomes": outcomes_of(res.get("a")),
                        "counts": _counts(payload, t, label)["a"],
                    }
                )
        return {"run": run, "row": row.get("key"), "tier": row.get("tier"), "cells": cells}
    return None


# --------------------------------------------------------------------------- a tune
def tune_summary(
    run: str, rk: str, record: Mapping[str, Any], pairs: Mapping[str, Mapping[str, Any]]
) -> dict[str, Any]:
    """A tune as the Runs page's table has it: its order, each step's values and choice, the
    final set, the confirmation's cells and verdict, and the gains: the search's (the sum of the
    taken steps' means; the steps share paths, so their SEs do not add and the sum has none),
    the confirmation's in each kind of rivals, and the share of the search's kept."""
    measure = record.get("measure") or "matchup_wins"
    steps = []
    gain = 0.0
    taken_any = False
    for step in record.get("steps") or []:
        standings = (step.get("choice") or {}).get("standings") or {}
        taken = (step.get("choice") or {}).get("key")
        values = []
        for v in step.get("values") or []:
            res = v.get("result") or {}
            vals = v.get("values")
            values.append(
                {
                    "key": v.get("key"),
                    "nudge": v.get("nudge"),
                    "values": None
                    if not vals
                    else {"a": _shown(vals.get("a")), "b": _shown(vals.get("b"))},
                    "status": v.get("status"),
                    "why": v.get("why"),
                    "mean": _num(res.get("mean")),
                    "se": _num(res.get("se")),
                    "signs": res.get("signs"),
                    "voided": int(res.get("voided") or 0),
                    "standing": standings.get(v.get("key")),
                    "taken": v.get("key") == taken and taken is not None,
                }
            )
            if v.get("key") == taken and taken is not None and _num(res.get("mean")) is not None:
                gain += float(res["mean"])
                taken_any = True
        steps.append(
            {
                "pass": step.get("pass"),
                "lever": step.get("lever"),
                "label": lever_label(str(step.get("lever"))),
                "from": _shown(step.get("from")),
                "why": step.get("why"),
                "values": values,
                "taken": taken,
            }
        )
    final = record.get("final")
    conf = record.get("confirmation") or {}
    cells = []
    confirm_gain: dict[str, Any] = {}
    for kind, by_label in (conf.get("cells") or {}).items():
        for label, c in by_label.items():
            d = c.get("difference") or {}
            entry = {
                "kind": kind,
                "forecaster": label,
                "read": bool(c.get("read")),
                "measure": diff_of(d, measure),
                "made_playoffs": diff_of(d, "made_playoffs"),
                "rank": diff_of(d, "rank"),
                "finish": c.get("finish"),
            }
            cells.append(entry)
            if entry["read"] and kind not in confirm_gain:
                confirm_gain[kind] = {"forecaster": label, **entry["measure"]}
    search = {"mean": gain if taken_any else 0.0, "se": None, "moved": taken_any}
    kept = {}
    for kind, g in confirm_gain.items():
        kept[kind] = (
            g["mean"] / search["mean"]
            if taken_any and search["mean"] > 0 and g["mean"] is not None
            else None
        )
    left = record.get("left")
    state = tune_state(record)["state"]
    verdict = conf.get("verdict") or {}
    breaches = voided = 0
    for p in pairs.values():
        b, v = _audit(p)
        breaches, voided = breaches + b, voided + v
    world = (record.get("spec") or {}).get("world") or {}
    return {
        "name": run,
        "ruleset": rk,
        "measure": measure,
        # A tune's record leaves ``left`` empty while a piece plays: its last piece is open.
        "status": "in play"
        if state == IN_PLAY
        else ("left for the next piece" if left else "finished"),
        "left": None if not left else {"next": left.get("next"), "stopped": left.get("stopped")},
        "order": [
            {
                "lever": o.get("lever"),
                "label": lever_label(str(o.get("lever"))),
                "from": _shown(o.get("from")),
                "strength": _num(o.get("strength")),
                "place": o.get("place"),
            }
            for o in record.get("order") or []
        ],
        "searched": [season_words(int(t)) for t in world.get("seasons") or []],
        "steps": steps,
        "final": None
        if not final
        else {
            "set": {k: _shown(v) for k, v in (final.get("set") or {}).items()},
            "levers": list(final.get("levers") or []),
            "tier": final.get("tier"),
            "unread": dict(final.get("unread") or {}),
        },
        "confirmation": {
            "status": conf.get("status"),
            "season": conf.get("season"),
            "season_words": None if not conf.get("season") else season_words(int(conf["season"])),
            "cells": cells,
            "verdict": None
            if not verdict
            else {
                "state": verdict.get("state"),
                "words": verdict.get("words"),
                "flags": list(verdict.get("flags") or []),
            },
        },
        "gains": {"search": search, "confirm": confirm_gain, "kept": kept},
        "audit": {"breaches": breaches, "voided": voided},
    }


# --------------------------------------------------------------------------- runs
def _when(x: Any) -> datetime | None:
    """A record's time; one written without an offset is read as UTC (the records write theirs
    with one), so times with and without an offset sort and subtract together."""
    if x is None:
        return None
    try:
        t = datetime.fromisoformat(str(x))
    except (TypeError, ValueError):
        return None
    return t if t.tzinfo is not None else t.replace(tzinfo=UTC)


def _iso(x: Any) -> str | None:
    """A record's time as the page reads it: with its offset, or None when it is no time."""
    t = _when(x)
    return None if t is None else t.isoformat()


def _t(x: Any) -> float:
    """A record's time for ordering: its timestamp, or after every time when it has none."""
    t = _when(x)
    return math.inf if t is None else t.timestamp()


def _words(x: Any) -> str:
    """A record's list, mapping (its keys) or value as words, never a repr."""
    if x is None:
        return ""
    if isinstance(x, Mapping):
        return ", ".join(str(k) for k in x)
    if isinstance(x, list | tuple | set):
        return ", ".join(str(v) for v in x)
    return str(x)


def _count(x: Any) -> int | None:
    """How many: a list's length, or a whole number as given; None otherwise."""
    if isinstance(x, list | tuple):
        return len(x)
    if isinstance(x, bool):
        return None
    if isinstance(x, int):
        return x
    if isinstance(x, str) and x.strip().isdigit():
        return int(x)
    return None


def _hours(pieces: Sequence[Mapping[str, Any]]) -> float | None:
    total, any_ = 0.0, False
    for p in pieces:
        a, b = _when(p.get("started_at")), _when(p.get("finished_at"))
        if a is not None and b is not None:
            total += (b - a).total_seconds() / 3600.0
            any_ = True
    return total if any_ else None


def _pieces(timing: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    return [
        {
            "started_at": _iso(p.get("started_at")),
            "finished_at": _iso(p.get("finished_at")),
            "played": len(p.get("played") or []),
            "stopped": p.get("stopped"),
            "code_sha": (p.get("code_sha") or "")[:7] or None,
        }
        for p in (timing or {}).get("pieces") or []
    ]


#: A screen's state as played (:func:`live_state`, PR live screen).
IN_PLAY, PAUSED, FINISHED, NOT_STARTED = (
    "in play",
    "paused between pieces",
    "finished",
    "not started",
)


def live_state(record: Mapping[str, Any]) -> dict[str, Any]:
    """A screen's state as its record says it (PR live screen): ``in play`` while its last piece
    is open (no ``finished_at``), with the pair in play the first of ``left``; ``paused between
    pieces`` when no piece is open and pairs are left; ``finished`` when none is left; ``not
    started`` with no piece. A piece stopped from outside before it wrote its end reads as open
    while it is the last: the record cannot tell the two apart."""
    pieces = (record.get("timing") or {}).get("pieces") or []
    left = [str(k) for k in record.get("left") or []]
    played = sum(1 for r in record.get("rows") or [] if r.get("result"))
    if not pieces:
        state = NOT_STARTED
    elif pieces[-1].get("finished_at") is None:
        state = IN_PLAY
    elif left:
        state = PAUSED
    else:
        state = FINISHED
    return {
        "state": state,
        "in_play": left[0] if state == IN_PLAY and left else None,
        "played": played,
        "left": len(left),
        "pieces": len(pieces),
    }


def tune_state(record: Mapping[str, Any]) -> dict[str, Any]:
    """A tune's state as its record says it (PR results tab), as :func:`live_state` reads a
    screen's: ``in play`` while its last piece is open (a tune writes ``left`` only when a piece
    ends with work left), ``paused between pieces`` when a piece ended with ``left``,
    ``finished`` otherwise, ``not started`` with no piece; with the steps played and the levers
    of its order."""
    pieces = (record.get("timing") or {}).get("pieces") or []
    if not pieces:
        state = NOT_STARTED
    elif pieces[-1].get("finished_at") is None:
        state = IN_PLAY
    elif record.get("left"):
        state = PAUSED
    else:
        state = FINISHED
    return {
        "state": state,
        "steps": len(record.get("steps") or []),
        "levers": len(record.get("order") or []),
        "pieces": len(pieces),
    }


def _seasons(xs: Any) -> list[int]:
    """A record's seasons, from a list of them or one alone."""
    if isinstance(xs, int | str):
        xs = [xs]
    return [
        int(t)
        for t in xs or []
        if isinstance(t, int | str) and not isinstance(t, bool) and str(t).isdigit()
    ]


# --------------------------------------------------------------------------- the build
# --------------------------------------------------------------------------- capabilities
def capability_of(replay_version: Any) -> dict[str, Any] | None:
    """The capability a run of ``replay_version`` was played on (``capabilities.at``), as the
    page shows it; None for a run that records no version."""
    m = cap.at(replay_version)
    if m is None:
        return None
    return {
        "id": m.id,
        "replay_version": m.replay_version,
        "title": m.title,
        "date": m.date,
        "kind": m.kind,
    }


def cap_words(c: Mapping[str, Any] | None) -> str:
    """A capability in words: its version and title."""
    return "no recorded version" if not c else f"version {c['replay_version']} ({c['title']})"


def engine_changes(notes: Mapping[str, Any] | None) -> list[dict[str, Any]]:
    """The live engine's changes (the notes' ``engine``), oldest first, each with the replay
    version that took it in: the log's mark that names its issue (``capabilities.taken_in``,
    ``closed_by`` that mark), else the notes' own ``taken_in``; None while the simulator has not
    taken it in."""
    out = []
    for e in (notes or {}).get("engine") or []:
        mark = cap.taken_in(e["issue"])
        if mark is not None and mark.replay_version is not None:
            v, by = mark.replay_version, mark.id
        else:
            v = e.get("taken_in")
            by = None if v is None else "notes"
        out.append(
            {
                "date": e["date"],
                "issue": e["issue"],
                "title": e["title"],
                "words": e["words"],
                "taken_in": v,
                "closed_by": by,
            }
        )
    return sorted(out, key=lambda e: (e["date"], e["issue"]))


def _live_of(
    started: Any, replay_version: Any, engine: Sequence[Mapping[str, Any]], before: bool
) -> list[dict[str, Any]] | None:
    when = _when(started)
    if when is None or isinstance(replay_version, bool) or not isinstance(replay_version, int):
        return None
    day = cap.central_day(when)
    return [
        {"issue": e["issue"], "title": e["title"], "date": e["date"]}
        for e in engine
        if (e["date"] < day) == before and (e["taken_in"] is None or e["taken_in"] > replay_version)
    ]


def behind_live(
    started: Any, replay_version: Any, engine: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]] | None:
    """The live engine's changes a run was behind when it started: dated before the (Central)
    day it started, and not taken in by its version. None when the run records no start or no
    version."""
    return _live_of(started, replay_version, engine, True)


def live_since(
    started: Any, replay_version: Any, engine: Sequence[Mapping[str, Any]]
) -> list[dict[str, Any]] | None:
    """The live engine's changes since a run: dated on or after the (Central) day it started,
    and not taken in by its version, so its figures are of the engine live has left. None when
    the run records no start or no version."""
    return _live_of(started, replay_version, engine, False)


def _place_on(day: str, span: Mapping[str, str] | None) -> float | None:
    """A dated mark's place on the runs' time line, at the start of its (Central) day; None
    when there is no line or the day is off it."""
    if not span:
        return None
    t0, t1 = _when(span["start"]), _when(span["end"])
    t = cap.central_midnight(day)
    if t0 is None or t1 is None or t is None:
        return None
    width = (t1 - t0).total_seconds() or 1.0
    x = (t - t0).total_seconds() / width
    return x if 0.0 <= x <= 1.0 else None


def _arm_of(arm: Any) -> Any:
    return None if not isinstance(arm, Mapping) else {k: v for k, v in arm.items() if k != "name"}


def _shift(before: Mapping[str, Any], after: Mapping[str, Any]) -> float | None:
    a, b = before.get("mean"), after.get("mean")
    return None if a is None or b is None else b - a


def shifts_of(
    mine: Sequence[Mapping[str, Any]],
    rows: Sequence[Mapping[str, Any]],
    info: Mapping[str, Mapping[str, Any]],
    measure: str,
) -> list[dict[str, Any]]:
    """Where two screens of one ruleset, one after the other, were played on different
    capabilities: what moved between them that no knob did, the capability's effect. The
    baseline, when both screens' baseline arms are the same arm (its name aside), cell by cell
    (season and forecaster); and each row both played with the same values, its difference B
    less A in each (a row that did nothing in both is left out). ``same_world`` says whether the seed and the paths are the same too: when
    not, part of a shift is the draw."""
    screens = [x for x in mine if x["kind"] == "screen" and x.get("capability")]
    out = []
    for s1, s2 in pairwise(screens):
        c1, c2 = s1["capability"], s2["capability"]
        if c1["id"] == c2["id"]:
            continue
        i1, i2 = info.get(s1["name"]) or {}, info.get(s2["name"]) or {}
        base = []
        b1, b2 = i1.get("baseline"), i2.get("baseline")
        if b1 and b2 and _arm_of(i1.get("arm")) == _arm_of(i2.get("arm")):
            before = {c["cell"]: c for c in b1["cells"]}
            for c in b2["cells"]:
                b = before.get(c["cell"])
                if b is None:
                    continue
                x, y = b["outcomes"][measure], c["outcomes"][measure]
                base.append(
                    {
                        "cell": c["cell"],
                        "season_words": c["season_words"],
                        "forecaster": c["forecaster"],
                        "before": {"mean": x["mean"], "se": x["se"]},
                        "after": {"mean": y["mean"], "se": y["se"]},
                        "shift": _shift(x, y),
                    }
                )
        earlier = {(r["key"], r["cell"]): r for r in rows if r["run"] == s1["name"] and r["played"]}
        same = []
        for r in rows:
            if r["run"] != s2["name"] or not r["played"] or r.get("bracket"):
                continue
            q = earlier.get((r["key"], r["cell"]))
            if q is None or q["values"] != r["values"] or (q["did_nothing"] and r["did_nothing"]):
                continue
            x, y = q["diff"][measure], r["diff"][measure]
            same.append(
                {
                    "key": r["key"],
                    "label": r["label"],
                    "nudge": r["nudge"],
                    "values": r["values"],
                    "cell": r["cell"],
                    "before": {"mean": x["mean"], "se": x["se"]},
                    "after": {"mean": y["mean"], "se": y["se"]},
                    "shift": _shift(x, y),
                }
            )
        if base or same:
            out.append(
                {
                    "from": {"run": s1["name"], "capability": c1},
                    "to": {"run": s2["name"], "capability": c2},
                    "same_world": s1["seed"] == s2["seed"] and s1["paths"] == s2["paths"],
                    "baseline": base,
                    "rows": same,
                    "words": "the simulator's change between these screens, not a knob's",
                }
            )
    return out


def _names(xs: Sequence[str]) -> str:
    return ", ".join(xs)


def _changes(items: Sequence[Mapping[str, Any]]) -> str:
    return "; ".join(f"{e['issue']} {e['title']} ({e['date']})" for e in items)


def _behind_flag(
    mine: Sequence[Mapping[str, Any]],
    run: Mapping[str, Any] | None,
    engine: Sequence[Mapping[str, Any]],
    noted: bool,
) -> dict[str, Any]:
    """The "Behind live" flag: a problem when a tune started behind live (it tuned an engine
    live had left); a watch when the latest screen was played before the simulator took a live
    change in, or live has changed since it was played, or it records no version; ok
    otherwise."""
    said = []
    for t in mine:
        if t["kind"] == "tune" and t.get("behind_live"):
            said.append(
                f"{t['name']} ({cap_words(t['capability'])}) tuned an engine live had left: "
                f"{_changes(t['behind_live'])}."
            )
    level = PROBLEM if said else OK
    if run is None:
        said.append("No screen yet.")
    elif run.get("behind_live") is None:
        level = level if level == PROBLEM else WATCH
        said.append(
            f"Its latest screen, {run['name']}, records no version or start, so whether live had "
            "moved is not known."
        )
    elif run["behind_live"] or run.get("live_since"):
        level = level if level == PROBLEM else WATCH
        head = f"Its latest screen, {run['name']} ({cap_words(run['capability'])}),"
        if run["behind_live"]:
            said.append(f"{head} was played before the simulator took in: "
                        f"{_changes(run['behind_live'])}.")  # fmt: skip
        if run.get("live_since"):
            said.append(
                (
                    "Live has changed since it was played: "
                    if run["behind_live"]
                    else f"{head[:-1]}: live has changed since it was played: "
                )
                + f"{_changes(run['live_since'])}; its figures are of the earlier engine."
            )
    else:
        said.append(
            f"Its latest screen, {run['name']}, was played with nothing from live outstanding"
            + (
                "."
                if engine
                else (
                    " (the notes list no live-engine change)."
                    if noted
                    else " (no notes file: live's changes are not listed)."
                )
            )
        )
    return {"level": level, "title": "Behind live", "text": " ".join(said)}


def capability_flags(
    mine: Sequence[Mapping[str, Any]],
    latest: str | None,
    engine: Sequence[Mapping[str, Any]],
    noted: bool,
    by_name: Mapping[str, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """A ruleset's three capability flags: whether its figures span more than one capability
    (a watch, saying which run sits where); whether its latest screen was played on an engine
    behind live or live has changed since (a watch, naming the changes), or a tune started
    behind live (a problem); and whether a tune reads a screen of another capability (a
    problem)."""
    out = []
    groups: dict[str, tuple[Mapping[str, Any], list[str]]] = {}
    unknown = []
    for x in mine:
        c = x.get("capability")
        if c is None:
            unknown.append(x["name"])
        else:
            groups.setdefault(c["id"], (c, []))[1].append(x["name"])
    tail = f" {len(unknown)} run(s) record no version: {_names(unknown)}." if unknown else ""
    if len(groups) > 1:
        out.append(
            {
                "level": WATCH,
                "title": "Capabilities",
                "text": "Its figures were played on more than one capability: "
                + "; ".join(f"{cap_words(c)}: {_names(ns)}" for c, ns in groups.values())
                + ". A difference across them is the simulator's change, not a knob's."
                + tail,
            }
        )
    elif groups:
        c, _ = next(iter(groups.values()))
        out.append(
            {
                "level": OK,
                "title": "Capabilities",
                "text": f"Every run with a version was played on {cap_words(c)}." + tail,
            }
        )
    else:
        out.append(
            {
                "level": WATCH,
                "title": "Capabilities",
                "text": "No run of it records the replay's version, so what it was played on "
                "is not known.",
            }
        )
    out.append(_behind_flag(mine, by_name.get(latest) if latest else None, engine, noted))
    tunes = [x for x in mine if x["kind"] == "tune"]
    if tunes:
        bad = []
        for t in tunes:
            sc_ = t.get("screen") or {}
            if not sc_.get("name"):
                continue
            theirs = capability_of(sc_.get("replay_version"))
            mine_c = t.get("capability")
            if theirs and mine_c and theirs["id"] != mine_c["id"]:
                bad.append(
                    f"{t['name']} ({cap_words(mine_c)}) reads the screen {sc_['name']}, played "
                    f"on {cap_words(theirs)}"
                )
        out.append(
            {
                "level": PROBLEM if bad else OK,
                "title": "Tune's screen",
                "text": "; ".join(bad) + ": its order and values come from another simulator."
                if bad
                else "Each tune reads a screen of its own capability.",
            }
        )
    return out


# --------------------------------------------------------------------------- results
#: How to read a card (PR results tab); the Runs tab's "i" reads the tune's words.
READ_HOW: tuple[Mapping[str, str], ...] = (
    {
        "term": "A pair",
        "words": (
            "the same seasons played twice, once with today's settings and once with one "
            "change. The difference is that change's effect."
        ),
    },
    {
        "term": "A screen",
        "words": (
            "many pairs, one knob moved one step in each. A screen of N rows tested N single "
            "changes. It finds candidates and judges none."
        ),
    },
    {
        "term": "A tune",
        "words": (
            "takes the few changes that looked good, tries more of their values on the same "
            "season, then plays the chosen set once on a season no search has played. Only "
            "that last step is evidence."
        ),
    },
)
#: The Knobs page's line at its top (PR results tab).
KNOBS_LINE = (
    "One row is one pair of a screen: one knob moved one step against today's settings, B (the "
    "change) against A (today's settings)."
)
#: The screen's row that turns every change the simulator took in from live off at once
#: (``screen.ALL_OFF``: its lever's key ``all`` and its one step ``off``). Its card shows it apart
#: from the knobs, as the engine's own update, the other way round: the update on less off.
ENGINE_ROW = "all-off"
#: The capability mark that took in the changes the engine row turns off (PR take-in).
ENGINE_MARK = "replay-22"
#: The engine row in two sentences: what the update is, and the difference's head.
ENGINE_WORDS = (
    "Live's update{when} ({issues}), switched off as a whole in this one pair: the engine's "
    "change, not a knob's."
)
ENGINE_ON = "With the update on, against it off:"
#: What a card of a run played on an engine live has left says, folded shut by default.
EARLIER_WORDS = (
    "Played on an engine live has left ({changes}): its figures are of the earlier engine. A "
    "figure from before a capability mark is not carried across the mark."
)
#: A run no assessment in the notes names.
NO_READING = "not written yet"
#: A difference's side as a card says it: better and worse only beyond one SE, always with it.
SIDE_WORDS = {
    "better": "better, by more than one SE",
    "worse": "worse, by more than one SE",
    "level": "level: inside one SE",
    "none": "no SE",
}
#: A run's state in a card's head.
#: What "Where it stands" says of itself: the one place on the tab the lead types figures.
STANDS_LABEL = (
    "The lead's own summary across runs, typed into the notes: its figures are the lead's, not "
    "read from a record."
)
STATE_WORDS = {
    FINISHED: "played",
    IN_PLAY: "in play",
    PAUSED: "paused between pieces",
    NOT_STARTED: "not started",
}
#: The rows a screen's card lists that pointed down: the largest, by the size of the difference.
DOWN_SHOWN = 3
#: What no card shows, by kind (the first line is the run's own count of seasons).
NOT_SHOWN = {
    "screen": (
        "A screen sizes changes and judges none: a row that cleared one SE is a candidate for a "
        "tune, not a finding."
    ),
    "tune": (
        "A tune's search is not evidence: it chose its values on the season it searched. Its "
        "confirmation, played once on a season no search has played, is."
    ),
}
NO_LIVE = "Nothing here changes a live setting: that is your ruling."
#: A tune's lever in play, under its pairs already written (PR results tab, the lead's notes).
UNDECIDED = "Nothing is decided yet: the search picks among its values when all of them are played."
#: The pairs of a lever in play held back from its card: the audit voided a path of each.
HELD_WORDS = "{n} more played and not shown: the audit voided a path of {it}."
#: A tune's test, the line above its cells (the lead's notes on the first finished tune): the
#: record's verdict reads each cell's finish, and the league's measure decides nothing there
#: (``tune.VERDICT_RULE``).
TEST_READS = (
    "The verdict reads the finish (playoff odds and final rank) against the run's rivals; the "
    "league's measure ({measure}) is shown beside it and decides nothing."
)
#: A test cell's label over its measure, drawn after the finish and without a side's colour.
MEASURE_ASIDE = "{measure}, shown beside: decides nothing"
#: A test cell's finish (``tune.finish_of``, the record's words) by side, for its colour: any
#: other finish (level, ahead on one and behind on the other) is level.
FINISH_SIDES = {tn.AHEAD: "better", tn.BEHIND: "worse", tn.UNSURE: "none"}
NO_RUNS = "No screen or tune is recorded yet."


def row_label(name: str) -> str:
    """A lever's or an override's name as the page says it: the lab's label for the knob, and an
    override's situation after it (``rate_cv@standing.behind`` is "Line's error (spread) ·
    standing behind")."""
    knob, _, where = str(name).partition("@")
    label = lever_label(knob)
    return f"{label} · {where.replace('.', ' ')}" if where else label


def judged(d: Mapping[str, Any], cleared: bool | None = None, flip: bool = False) -> dict[str, Any]:
    """A difference as a card shows it: its mean and SE, and its side, better or worse only when
    it clears one SE (``cleared``, the record's own rule when given; else its size above its SE),
    level inside it, "none" without an SE. ``flip`` reads it the other way round (A less B)."""
    mean, se = d.get("mean"), d.get("se")
    if flip and mean is not None:
        mean = -mean
    clears = (
        (mean is not None and se is not None and abs(mean) > se) if cleared is None else cleared
    )
    if mean is None or se is None:
        side = "none"
    elif not clears or not mean:
        side = "level"
    else:
        side = "better" if mean * d.get("better", 1) > 0 else "worse"
    return {"mean": mean, "se": se, "side": side, "words": SIDE_WORDS[side]}


def _judged(diff: Mapping[str, Any], outcome: str, **kw: Any) -> dict[str, Any]:
    d = diff.get(outcome) or {}
    return judged(d | {"better": OUTCOMES[outcome]["better"]}, **kw)


def days_words(pieces: Sequence[Mapping[str, Any]]) -> str | None:
    """The (Central) days a run was played, from its pieces' times: "Nov 24, 2026", "Nov 24 to
    Nov 26, 2026"; None with no time."""
    times = [
        t
        for p in pieces
        for t in (_when(p.get("started_at")), _when(p.get("finished_at")))
        if t is not None
    ]
    if not times:
        return None
    return _span_words(*(date.fromisoformat(cap.central_day(t)) for t in (min(times), max(times))))


def _span_words(a: date, b: date) -> str:
    """Two days as a card says them: "Nov 24, 2026", "Nov 24 to Nov 26, 2026"."""

    def day(d: date) -> str:
        return f"{d:%b} {d.day}"

    if a == b:
        return f"{day(a)}, {a.year}"
    if a.year == b.year:
        return f"{day(a)} to {day(b)}, {b.year}"
    return f"{day(a)}, {a.year} to {day(b)}, {b.year}"


def reading_of(notes: Mapping[str, Any] | None, run: str) -> dict[str, Any] | None:
    """The newest assessment in the notes that names ``run`` (by date; on one date, the first in
    the file, which lists the newest first); None when none does."""
    got = [
        (i, a) for i, a in enumerate((notes or {}).get("assessments") or []) if a.get("run") == run
    ]
    if not got:
        return None
    _, a = max(got, key=lambda p: (p[1]["date"], -p[0]))
    return {"date": a["date"], "level": a["level"], "text": a["text"]}


def not_shown_of(kind: str, seasons: Sequence[int]) -> list[str]:
    """What a card does not show, by its kind: the run's seasons and seed, what its kind cannot
    say, and that nothing changes a live setting."""
    n = len(seasons)
    many = "One season" if n == 1 else f"{n} seasons" if n else "No season recorded"
    first = (
        f"{many} and one seed: another season or another seed can move any row."
        if kind == "screen"
        else f"{many} searched and one seed; the test is one more season, played once."
    )
    return [first, NOT_SHOWN[kind], NO_LIVE]


def _cells_of(rows: Sequence[Mapping[str, Any]], measure: str, flip: bool = False) -> list[dict]:
    return [
        {
            "cell": r["cell"],
            "season_words": season_words(r["season"]),
            "forecaster": r["forecaster"],
            "paths": r["paths"],
            "measure": _judged(r["diff"], measure, cleared=r["survives"], flip=flip),
            "made_playoffs": _judged(r["diff"], "made_playoffs", flip=flip),
        }
        for r in rows
    ]


def engine_update(notes: Mapping[str, Any] | None) -> dict[str, Any]:
    """What the engine row turns off, as its card says it: the live changes the mark
    :data:`ENGINE_MARK` took in, by issue, and the days live made them (the notes' ``engine``;
    without them, no day), in one sentence; with the knobs it moves, for a tip."""
    mark = next((m for m in cap.LOG if m.id == ENGINE_MARK), None)
    issues = list(mark.takes_in) if mark is not None else []
    days = sorted(
        {
            date.fromisoformat(e["date"])
            for e in (notes or {}).get("engine") or []
            if e["issue"] in issues
        }
    )
    when = "" if not days else " of " + _span_words(days[0], days[-1])
    return {
        "words": ENGINE_WORDS.format(when=when, issues=", ".join(issues) or "its changes"),
        "on": ENGINE_ON,
        "knobs": [lever_label(k) for k in sc.ALL_OFF],
    }


def screen_result(
    record: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any] | None,
    measure: str,
    update: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """What came out of a screen, from its record (its rows as :func:`screen_rows` reads them):
    the baseline's line on the measure and the playoff odds; how many of its single changes
    cleared the screen's rule upward, downward, both (in different cells), how many stayed
    inside one SE, did nothing, were not played or are left; every row that cleared upward (or
    both ways), best first, and the :data:`DOWN_SHOWN` largest that cleared downward; and the
    row that turns live's update off (:data:`ENGINE_ROW`), apart and read the other way round."""
    by_key: dict[str, list[Mapping[str, Any]]] = {}
    for r in rows:
        by_key.setdefault(str(r["key"]), []).append(r)
    left = {str(k) for k in record.get("left") or []}
    counts = dict.fromkeys(
        ("listed", "played", "up", "down", "mixed", "level", "did_nothing", "not_played", "left"), 0
    )
    entries: list[dict[str, Any]] = []
    engine = None
    for key, cells in by_key.items():
        first = cells[0]
        if key == ENGINE_ROW:
            engine = {
                "key": key,
                "played": bool(first["played"]),
                "status": first.get("status"),
                "listed": key not in left,
                **(update or engine_update(None)),
                "did_nothing": bool(first.get("did_nothing")),
                "cells": _cells_of(cells, measure, flip=True) if first["played"] else [],
            }
            continue
        counts["listed"] += 1
        if not first["played"]:
            counts["left" if key in left else "not_played"] += 1
            continue
        counts["played"] += 1
        if first["did_nothing"]:
            counts["did_nothing"] += 1
            continue
        got = _cells_of(cells, measure)
        sides = {c["measure"]["side"] for c in got}
        kind = (
            "mixed"
            if {"better", "worse"} <= sides
            else "up"
            if "better" in sides
            else "down"
            if "worse" in sides
            else "level"
        )
        counts[kind] += 1
        if kind != "level":
            entries.append(
                {
                    "key": key,
                    "lever": first["lever"],
                    "label": row_label(str(first["lever"])),
                    "nudge": first["nudge"],
                    "values": first["values"],
                    "tier": first["tier"],
                    "kind": kind,
                    "cells": got,
                }
            )

    def size(e: Mapping[str, Any]) -> float:
        return max(abs(c["measure"]["mean"] or 0.0) for c in e["cells"])

    def best(e: Mapping[str, Any]) -> float:
        better = OUTCOMES[measure]["better"]
        return max((c["measure"]["mean"] or 0.0) * better for c in e["cells"])

    up = sorted((e for e in entries if e["kind"] in ("up", "mixed")), key=best, reverse=True)
    down = sorted((e for e in entries if e["kind"] == "down"), key=size, reverse=True)
    cells = (baseline or {}).get("cells") or []
    return {
        "baseline": [
            {
                "cell": c["cell"],
                "season_words": c["season_words"],
                "forecaster": c["forecaster"],
                "paths": c["paths"],
                "measure": c["outcomes"][measure],
                "made_playoffs": c["outcomes"]["made_playoffs"],
            }
            for c in cells
        ],
        "baseline_tier": None if not baseline else TIERS.get(baseline["tier"], baseline["tier"]),
        "no_baseline": None
        if cells
        else "The baseline is not recorded: no played row of this screen sets nothing but its "
        "tier in both arms.",
        "counts": counts,
        "cells": len({r["cell"] for r in rows if r["played"]}),
        "up": up,
        "down": down[:DOWN_SHOWN],
        "down_more": max(0, len(down) - DOWN_SHOWN),
        "engine": engine,
        "rule": "cleared one SE on the league's measure, the screen's own rule",
    }


def _screen_did(run: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    """What a screen did, in the counts its card shows under it: the single changes played (so
    far, while some are left), those listed and not played, those left, and the engine row."""
    c = result["counts"]
    n = c["played"]
    seasons = ", ".join(run["season_words"]) or "no recorded season"
    out = (
        f"Played {n} single change{'s' if n != 1 else ''}{' so far' if c['left'] else ''}, one "
        f"knob moved one step in each, each as a pair against today's settings on "
        f"{run['paths']} paths of {seasons} ({run['forecasters'] or 'no recorded'} forecaster)."
    )
    if c["not_played"]:
        k = c["not_played"]
        out += f" {k} more {'was' if k == 1 else 'were'} listed and not played."
    if c["left"]:
        out += f" {c['left']} {'is' if c['left'] == 1 else 'are'} left to play."
    e = result["engine"]
    if e is not None:
        out += (
            " It also played live's update switched off, as one more pair."
            if e["played"]
            else " Live's update switched off, one more pair, "
            + ("is left to play." if not e["listed"] else "was listed and not played.")
        )
    return out


def written_of(
    name: str,
    record: Mapping[str, Any],
    pairs: Mapping[str, Mapping[str, Any]],
    lever: str,
    measure: str,
) -> tuple[list[dict[str, Any]], int]:
    """The pairs of ``lever``'s search already written in a tune's folder while its step is
    not (a record holds a lever's step only once its search is decided): each pair whose own
    ``tune`` block names this tune, the first stage, its first pass, this lever and a played
    value, and that no step's value names as its file; in the order played, each as a searched
    lever's value is listed (no standing, nothing taken). A pair whose audit voided a path is
    held back and counted, never shown. A pair that cannot say all of that is left out: the
    card says what the folder can tell it and guesses nothing."""
    named = {
        str(v.get("file"))
        for st in record.get("steps") or []
        for v in st.get("values") or []
        if v.get("file")
    }
    got: list[tuple[str, str, dict[str, Any]]] = []
    held = 0
    for file, payload in pairs.items():
        t = payload.get("tune")
        if not isinstance(t, Mapping) or file in named:
            continue
        own = (t.get("name"), t.get("stage"), t.get("pass"), t.get("lever"), t.get("status"))
        if own != (name, tn.STATIC_STAGE, 1, lever, sc.PLAYED):
            continue
        res = t.get("result") or {}
        if int(res.get("voided") or 0):
            held += 1
            continue
        vals = t.get("values")
        d = judged(
            {
                "mean": _num(res.get("mean")),
                "se": _num(res.get("se")),
                "better": OUTCOMES[measure]["better"],
            }
        )
        value = {
            "key": t.get("key"),
            "nudge": t.get("nudge"),
            "values": None
            if not isinstance(vals, Mapping)
            else {"a": _shown(vals.get("a")), "b": _shown(vals.get("b"))},
            "status": t.get("status"),
            "why": t.get("why"),
            "standing": None,
            "taken": False,
            **d,
        }
        got.append((str(payload.get("finished_at") or ""), file, value))
    got.sort(key=lambda g: (g[0], g[1]))
    return [g[2] for g in got], held


def tune_result(
    record: Mapping[str, Any],
    summary: Mapping[str, Any],
    pairs: Mapping[str, Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """What came out of a tune, from its record (and :func:`tune_summary`): each lever searched,
    in the order played, with the values tried and their differences, and "moved to" or
    "stayed"; the levers of its order not searched yet (the first in play while a piece plays);
    the final set; the confirmation on the season no search has played, against the run's rivals
    and against static rivals, each cell with the record's finish and the two outcomes it is
    read on (playoff odds, final rank), the league's measure beside it (:data:`TEST_READS`:
    it decides nothing), and the record's own verdict in its words. The lever in play (or paused in its search) lists its pairs already written in the
    folder (``pairs``, :func:`written_of`): nothing is decided until all its values are
    played."""
    measure = summary["measure"]
    state = tune_state(record)["state"]
    raw = record.get("steps") or []
    levers = []
    for st, step in zip(summary["steps"], raw, strict=False):
        values = []
        taken_to = None
        for v in st["values"]:
            d = judged({"mean": v["mean"], "se": v["se"], "better": OUTCOMES[measure]["better"]})
            values.append(
                {
                    "key": v["key"],
                    "nudge": v["nudge"],
                    "values": v["values"],
                    "status": v["status"],
                    "why": v["why"],
                    "standing": v["standing"],
                    "taken": v["taken"],
                    **d,
                }
            )
            if v["taken"] and v["values"]:
                taken_to = v["values"]["b"]
        moved = st["taken"] is not None
        levers.append(
            {
                "lever": st["lever"],
                "label": row_label(str(st["lever"])),
                "pass": st["pass"],
                "stage": step.get("stage"),
                "from": st["from"],
                "searched": True,
                "moved": moved,
                "words": f"moved to {taken_to}" if moved else f"stayed at {st['from']}",
                "values": values,
                "written_words": None,
                "held_words": None,
            }
        )
    done = {(x["lever"], x["pass"]) for x in levers}
    waiting = [o for o in summary["order"] if (o["lever"], 1) not in done]
    for i, o in enumerate(waiting):
        # Only the first lever waiting is in play, or paused in its search between pieces.
        now = i == 0 and state in (IN_PLAY, PAUSED)
        written, held = (
            written_of(str(summary["name"]), record, pairs or {}, str(o["lever"]), measure)
            if now
            else ([], 0)
        )
        n = len(written) + held
        if i == 0 and state == IN_PLAY:
            words = "in play now"
        elif now and n:
            words = STATE_WORDS[PAUSED]
        else:
            words = "not searched yet"
        levers.append(
            {
                "lever": o["lever"],
                "label": o["label"],
                "pass": 1,
                "stage": None,
                # An order's ``from`` is the screen's row that placed it, not a value: none here.
                "from": None,
                "searched": False,
                "moved": False,
                "words": words,
                "values": written,
                "written_words": None
                if words == "not searched yet"
                else f"{n} value{'s' if n != 1 else ''} played so far. {UNDECIDED}"
                if n
                else "No value of it is played yet.",
                "held_words": None
                if not held
                else HELD_WORDS.format(n=held, it="it" if held == 1 else "each"),
            }
        )
    final = summary["final"]
    conf = summary["confirmation"]
    # Each cell's finish, the record's own words, with the two outcomes it is read on (playoff
    # odds, final rank: lower is better); the measure is shown beside and decides nothing.
    cells = [
        {
            "kind": c["kind"],
            "rivals": tn.RIVALS_WORDS.get(c["kind"], c["kind"]),
            "forecaster": c["forecaster"],
            "read": c["read"],
            "finish": c["finish"],
            "finish_side": "none"
            if c["finish"] is None
            else FINISH_SIDES.get(c["finish"], "level"),
            "made_playoffs": judged(
                c["made_playoffs"] | {"better": OUTCOMES["made_playoffs"]["better"]}
            ),
            "rank": judged(c["rank"] | {"better": OUTCOMES["rank"]["better"]}),
            "measure": judged(c["measure"] | {"better": OUTCOMES[measure]["better"]}),
        }
        for c in conf["cells"]
    ]
    words_of = sc.MEASURE_WORDS.get(measure, measure)
    status = conf["status"]
    if status is None:
        status = (
            "no confirmation recorded"
            if state == FINISHED
            else "not played yet; the search comes first"
            if final is None
            else "not played yet; the test is next"
        )
    searched = sum(1 for x in levers if x["searched"])
    if state == FINISHED:
        step = None
    elif final is None:
        step = (
            f"Searching: {searched} of {len(summary['order'])} levers searched; the test comes "
            "after the search."
        )
    elif conf["status"] != tn.CONFIRMED:
        step = "Search done; the test is next."
    else:
        step = None
    stages = {x["stage"] for x in levers if x["stage"]}
    return {
        "levers": levers,
        "stages": len(stages),
        "final": None
        if final is None
        else {
            "set": [
                {"lever": k, "label": row_label(k), "value": v} for k, v in final["set"].items()
            ],
            "words": None if final["set"] else "no lever moved: the final set is today's settings",
        },
        "final_words": None if final is not None else "not chosen yet: the search is not done",
        "confirmation": {
            "season_words": conf["season_words"],
            "status": status,
            "played": conf["status"] == tn.CONFIRMED,
            "reads": TEST_READS.format(measure=words_of) if cells else None,
            "aside": MEASURE_ASIDE.format(measure=words_of),
            "cells": cells,
            "verdict": conf["verdict"],
        },
        "next": step,
        "left": None
        if state == FINISHED
        else {
            "searched": searched,
            "levers": len(summary["order"]),
            "confirmation": conf["status"] != tn.CONFIRMED,
        },
    }


def _tune_did(record: Mapping[str, Any], run: Mapping[str, Any], result: Mapping[str, Any]) -> str:
    spec = record.get("spec") or {}
    names = [
        str(x) for x in spec.get("levers") or [o.get("lever") for o in record.get("order") or []]
    ]
    labels = ", ".join(row_label(n).lower() for n in names) or "no lever"
    seasons = ", ".join(run["season_words"]) or "no recorded season"
    confirm = spec.get("confirm")
    test = (
        f"its test is {season_words(int(confirm))}, a season no search has played, played once "
        "with the set it chose"
        if isinstance(confirm, int) and not isinstance(confirm, bool)
        else "no season was named for its test"
    )
    k = len(names)
    return (
        f"Searches {k} lever{'s' if k != 1 else ''} ({labels}), one at a time, each over a few "
        f"values on {run['paths']} paths of {seasons}; {test}."
    )


def results_of(
    sources: Sequence[Mapping[str, Any]],
    by_name: Mapping[str, Mapping[str, Any]],
    names: Mapping[str, str],
    notes: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """The results (PR results tab), which the Runs tab's road reads: one card a screen or tune,
    newest first, each with its
    head (ruleset, kind, days, state, capability; folded shut when it was played on an engine
    live has left), what it did, what came out (:func:`screen_result`, :func:`tune_result`), the
    lead's newest reading of it (:func:`reading_of`) and what it does not show
    (:func:`not_shown_of`); with :data:`READ_HOW` and the notes' ``stands``, the lead's own
    summary across runs, labelled as typed (:data:`STANDS_LABEL`), or None. ``sources``: each
    ``{"kind", "name", "record", ...}``, with ``rows`` and ``baseline`` for a screen and
    ``summary`` for a tune; ``by_name``: the model's runs by name; ``names``: each ruleset's
    name by key."""
    cards = []
    update = engine_update(notes)
    for src in sources:
        run = by_name[src["name"]]
        kind = src["kind"]
        record = src["record"]
        state = run["live"]["state"]
        earlier = list(run.get("behind_live") or []) + list(run.get("live_since") or [])
        measure = record.get("measure") or "matchup_wins"
        card: dict[str, Any] = {
            "name": run["name"],
            "kind": kind,
            "folder": run.get("folder"),
            "ruleset": run["ruleset"],
            "ruleset_name": names.get(run["ruleset"], run["ruleset"]),
            # Plain words: two runs of one ruleset and kind are told apart by their days.
            "title": f"{names.get(run['ruleset'], run['ruleset'])}: {kind}",
            "measure": measure,
            "measure_words": sc.MEASURE_WORDS.get(measure, measure),
            "days": days_words(run["pieces"]),
            "state": state,
            "state_words": STATE_WORDS.get(state, state),
            "capability": run.get("capability"),
            "capability_words": cap_words(run.get("capability")),
            "earlier": None if not earlier else EARLIER_WORDS.format(changes=_changes(earlier)),
            "folded": bool(earlier),
            "started_at": run.get("started_at"),
            "reading": reading_of(notes, run["name"]),
            "no_reading": NO_READING,
            "not_shown": not_shown_of(kind, run["seasons"]),
            "screen": None,
            "tune": None,
        }
        if kind == "screen":
            card["screen"] = screen_result(record, src["rows"], src["baseline"], measure, update)
            card["did"] = _screen_did(run, card["screen"])
        else:
            card["tune"] = tune_result(record, src["summary"], src.get("pairs"))
            card["did"] = _tune_did(record, run, card["tune"])
        cards.append(card)
    cards.sort(key=lambda c: (_t(c["started_at"]), c["name"]), reverse=True)
    stands = (notes or {}).get("stands")
    return {
        "how": [dict(x) for x in READ_HOW],
        "stands": None if not stands else {**stands, "label": STANDS_LABEL},
        "cards": cards,
        "none": NO_RUNS,
    }


def build(
    screens: Sequence[Mapping[str, Any]],
    tunes: Sequence[Mapping[str, Any]],
    replays: Sequence[Mapping[str, Any]],
    looks: Sequence[Mapping[str, Any]],
    notes: Mapping[str, Any] | None,
    *,
    hold_out: int,
    confirmation: int,
    generated: Mapping[str, Any],
    traces: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The lab's model. ``screens`` and ``tunes``: each ``{"folder", "record", "pairs"}``, the
    folder's record and its pairs' records by file name; ``replays``: each ``{"file",
    "record"}``, a written replay's record; ``looks``: the confirmation ledger's lines;
    ``notes``: :func:`notes_of`'s, or None; ``hold_out`` and ``confirmation``: the code's two
    seasons; ``generated``: what the reader says of the build (when, the code's commit, what it
    read and refused), kept as given; ``traces``: each trace's line as ``trace_view.summary``
    makes it (PR viewer), listed, counted in the seasons' ledger and read by its two flags."""
    lacks: list[str] = []
    notes_rs = (notes or {}).get("rulesets") or {}
    runs: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    tune_list: list[dict[str, Any]] = []
    by_rs: dict[str, dict[str, Any]] = {}
    info: dict[str, dict[str, Any]] = {}  # a screen's baseline arm and baseline, by name
    sources: list[dict[str, Any]] = []  # each screen's and tune's, for the Results tab

    def ruleset(
        rules: Mapping[str, Any], label: Any, world: Mapping[str, Any], shapes: Any, started: Any
    ) -> str:
        rk = ruleset_key(rules)
        rs = by_rs.setdefault(
            rk,
            {
                "key": rk,
                "rules": {k: v for k, v in rules.items() if k not in RIVAL_KEYS},
                "label": rules_label(label),
                "measure": sc.measure_of(
                    str(rules.get("scoring", "categories")), str(rules.get("h2h", "one_win"))
                ),
                "screens": [],
                "tunes": [],
                "replays": [],
                "first": started,
                "world": dict(world),
                "shapes": shapes,
            },
        )
        if started and _t(started) < _t(rs["first"]):
            rs["first"] = started
        if shapes and not rs["shapes"]:
            rs["shapes"] = shapes
        return rk

    def first_shapes(pairs: Mapping[str, Mapping[str, Any]]) -> Any:
        for p in pairs.values():
            got = (p.get("league") or {}).get("shapes")
            if got:
                return got
        return None

    # Screens.
    for s in screens:
        rec, pairs = s["record"], s.get("pairs") or {}
        spec = rec.get("spec") or {}
        world = spec.get("world") or {}
        pieces = _pieces(rec.get("timing"))
        started = pieces[0]["started_at"] if pieces else None
        rules = (rec.get("league") or {}).get("rules") or {}
        rk = ruleset(
            rules, (rec.get("league") or {}).get("label"), world, first_shapes(pairs), started
        )
        name = str(rec.get("name") or s["folder"])
        mine = screen_rows(name, rk, rec, pairs, lacks)
        rows += mine
        played = [r for r in mine if r["played"]]
        breaches = sum(r["breaches"] for r in played)
        voided = sum(r["voided"] for r in played)
        not_played = [
            r
            for r in (rec.get("rows") or [])
            if r.get("status") in (sc.NOT_PLAYED, sc.NOT_READ, sc.REFUSED)
        ]
        tiers = sorted({str(r.get("tier")) for r in rec.get("rows") or [] if r.get("result")})
        runs.append(
            {
                "name": name,
                "kind": "screen",
                "folder": s["folder"],
                "live": live_state(rec),
                "ruleset": rk,
                "seasons": _seasons(world.get("seasons")),
                "forecasters": _words(world.get("forecasters")),
                "paths": world.get("paths"),
                "seed": world.get("seed"),
                "tiers": tiers,
                "code_sha": (rec.get("code_sha") or "")[:7] or None,
                "versions": {
                    "screen": rec.get("screen_version"),
                    "replay": spec.get("replay_version"),
                },
                "pairs_done": len({r["key"] for r in played}),
                "pairs_left": len(rec.get("left") or []),
                "not_played": len(not_played),
                "cleared": len(
                    {r["key"] for r in played if r["survives"] and not r["did_nothing"]}
                ),
                "pieces": pieces,
                "hours": _hours(pieces),
                "audit": {
                    "breaches": breaches,
                    "voided": voided,
                    "level": PROBLEM if breaches or voided else OK,
                },
                "status": "left for the next piece" if rec.get("left") else "finished",
                "started_at": started,
                "hold_out": rec.get("hold_out"),
            }
        )
        by_rs[rk]["screens"].append(name)
        bl = baseline_of(name, rec, pairs)
        by_rs[rk].setdefault("baselines", []).append((started, bl))
        info[name] = {"arm": spec.get("arm"), "baseline": bl}
        sources.append(
            {
                "kind": "screen",
                "name": name,
                "record": rec,
                "rows": mine,
                "baseline": bl,
                "pairs": pairs,
            }
        )

    # Tunes.
    for t in tunes:
        rec, pairs = t["record"], t.get("pairs") or {}
        spec = rec.get("spec") or {}
        world = spec.get("world") or {}
        pieces = _pieces(rec.get("timing"))
        started = pieces[0]["started_at"] if pieces else None
        rules = (rec.get("league") or {}).get("rules") or {}
        rk = ruleset(
            rules, (rec.get("league") or {}).get("label"), world, first_shapes(pairs), started
        )
        name = str(rec.get("name") or t["folder"])
        summary = tune_summary(name, rk, rec, pairs)
        tune_list.append(summary)
        played = sum(1 for st in summary["steps"] for v in st["values"] if v["status"] == sc.PLAYED)
        played += sum(1 for k in pairs if k.startswith("confirm-"))
        # The screen its order came from, and that screen's replay version: the tune's record
        # names what the screen was played under that the tune is not (``cli.screen_differs``).
        read = (spec.get("screen") or {}).get("name")
        apart = (rec.get("screen") or {}).get("replay_version")
        read_rv = apart.get("screen") if isinstance(apart, Mapping) else spec.get("replay_version")
        sources.append(
            {"kind": "tune", "name": name, "record": rec, "summary": summary, "pairs": pairs}
        )
        runs.append(
            {
                "name": name,
                "kind": "tune",
                "folder": t["folder"],
                "live": tune_state(rec),
                "ruleset": rk,
                "seasons": _seasons(world.get("seasons")),
                "confirm": spec.get("confirm"),
                "forecasters": _words(world.get("forecasters")),
                "paths": world.get("paths"),
                "seed": world.get("seed"),
                "tiers": sorted(
                    {str(st.get("tier")) for st in [summary["final"] or {}] if st.get("tier")}
                ),
                "code_sha": (rec.get("code_sha") or "")[:7] or None,
                "versions": {"tune": rec.get("tune_version"), "replay": spec.get("replay_version")},
                "screen": None if not read else {"name": read, "replay_version": read_rv},
                "pairs_done": played,
                "pairs_left": 1 if rec.get("left") else 0,
                "not_played": 0,
                "cleared": sum(1 for st in summary["steps"] if st["taken"]),
                "pieces": pieces,
                "hours": _hours(pieces),
                "audit": summary["audit"]
                | {
                    "level": PROBLEM
                    if summary["audit"]["breaches"] or summary["audit"]["voided"]
                    else OK
                },
                "status": summary["status"],
                "started_at": started,
                "hold_out": rec.get("hold_out"),
            }
        )
        by_rs[rk]["tunes"].append(name)

    # Written replays.
    for r in replays:
        rec = r["record"]
        rules = (rec.get("league") or {}).get("rules") or {}
        started = _iso(rec.get("started_at"))
        rk = ruleset(
            rules,
            (rec.get("league") or {}).get("label"),
            {},
            (rec.get("league") or {}).get("shapes"),
            started,
        )
        name = str(rec.get("name") or r["file"])
        breaches, voided = _audit(rec)
        specs = rec.get("specs") or {}
        runs.append(
            {
                "name": name,
                "kind": "replay",
                "design": rec.get("design"),
                "ruleset": rk,
                # A replay writes ``seasons`` and ``cells``; one written before them, ``season``
                # and ``forecasters``. Both are read.
                "seasons": _seasons(rec.get("seasons") if "seasons" in rec else rec.get("season")),
                "forecasters": _words(rec.get("forecasters"))
                if rec.get("forecasters")
                else ", ".join(
                    sorted({lab for by in (rec.get("cells") or {}).values() for lab in by})
                ),
                "paths": rec.get("paths"),
                "seed": rec.get("seed"),
                "tiers": sorted(
                    {
                        str(s.get("tier"))
                        for s in specs.values()
                        if isinstance(s, Mapping) and s.get("tier")
                    }
                ),
                "code_sha": (rec.get("code_sha") or "")[:7] or None,
                "versions": {"replay": rec.get("replay_version")},
                "pairs_done": 1,
                "pairs_left": 0,
                "not_played": 0,
                "cleared": None,
                "pieces": [
                    {
                        "started_at": started,
                        "finished_at": _iso(rec.get("finished_at")),
                        "played": 1,
                        "stopped": None,
                        "code_sha": (rec.get("code_sha") or "")[:7] or None,
                    }
                ],
                "hours": _hours([{"started_at": started, "finished_at": rec.get("finished_at")}]),
                "audit": {
                    "breaches": breaches,
                    "voided": voided,
                    "level": PROBLEM if breaches or voided else OK,
                },
                "status": "written",
                "started_at": started,
                "hold_out": rec.get("hold_out"),
                "look": (rec.get("confirmation") or {}).get("look"),
            }
        )
        by_rs[rk]["replays"].append(name)

    runs.sort(key=lambda x: (_t(x.get("started_at")), str(x["name"])))
    engine = engine_changes(notes)
    for run in runs:
        run["season_words"] = [season_words(t) for t in run["seasons"]]
        rv = (run.get("versions") or {}).get("replay")
        run["capability"] = capability_of(rv)
        run["behind_live"] = behind_live(run.get("started_at"), rv, engine)
        run["live_since"] = live_since(run.get("started_at"), rv, engine)
    by_name = {run["name"]: run for run in runs}
    timeline = _span(runs)

    # Rulesets, in the notes' order, else by their first run.
    keys = sorted(
        by_rs,
        key=lambda k: (
            notes_rs.get(k, {}).get("order", 10**6),
            _t(by_rs[k]["first"]),
            k,
        ),
    )
    # A ruleset with no screen and no tune is not listed on Overview or Checks: its runs stay
    # on Runs under its name. The listed come first, and take the first colours.
    listed = [k for k in keys if by_rs[k]["screens"] or by_rs[k]["tunes"]]
    keys = listed + [k for k in keys if k not in listed]
    rulesets = []
    shared_runs: dict[str, str] = {}
    for tone, rk in enumerate(keys):
        rs = by_rs[rk]
        mine = [x for x in runs if x["ruleset"] == rk]
        screens_here = [x for x in mine if x["kind"] == "screen"]
        latest = screens_here[-1]["name"] if screens_here else None
        if latest:
            shared_runs[rk] = latest
        baselines = [b for _, b in sorted(rs.get("baselines", []), key=lambda p: _t(p[0]))]
        baseline = next((b for b in reversed(baselines) if b is not None), None)
        if screens_here and baseline is None:
            lacks.append(
                f"ruleset {rk}: no played screen row sets nothing but its tier in both arms, "
                "so no baseline"
            )
        here = [r for r in rows if r["ruleset"] == rk and r["run"] == latest]
        card = _ruleset_card(rs, rk, tone, mine, here, baseline, notes_rs.get(rk, {}), tune_list)
        card["listed"] = rk in listed
        groups: dict[str, dict[str, Any]] = {}
        for x in mine:
            c = x.get("capability")
            key = c["id"] if c else ""
            groups.setdefault(key, {"capability": c, "runs": []})["runs"].append(x["name"])
        card["capabilities"] = list(groups.values())
        card["shifts"] = shifts_of(mine, rows, info, rs["measure"])
        for st in card["stages"]:
            src = by_name.get(st.get("run") or "")
            st["capability"] = None if src is None else src.get("capability")
        held = {}
        for st in card["stages"]:
            if st["capability"]:
                held.setdefault(st["capability"]["id"], (st["capability"], []))[1].append(
                    st["title"]
                )
        card["crosses"] = (
            None
            if len(held) < 2
            else "These figures were played on more than one capability: "
            + "; ".join(f"{_names(ts)} on {cap_words(c)}" for c, ts in held.values())
            + ". A gain across them is partly the simulator's change."
        )
        rulesets.append(card)

    # Knobs: every screen row, the domains, the rows two rulesets' latest screens share.
    domains = {
        run["name"]: {
            o: domain([r for r in rows if r["run"] == run["name"] and r["played"]], o)
            for o in OUTCOMES
        }
        for run in runs
        if run["kind"] == "screen"
    }
    shared = _shared(rows, shared_runs, {rs["key"]: rs["measure"] for rs in rulesets})

    # Checks in all, the seasons' ledger.
    tries = [r for r in rows if r["played"] and not r["did_nothing"] and not r.get("bracket")]
    all_luck = luck([r["diff"][r["measure"]]["ratio"] for r in tries])
    trace_list = sorted(
        (dict(t) for t in traces), key=lambda t: (-_t(t.get("made")), str(t.get("name")))
    )
    seasons = _ledger(runs, tune_list, looks, notes, hold_out, confirmation, trace_list)
    for t in trace_list:
        # A trace records the replay version it was played under from PR capabilities on; an
        # earlier one takes its source's, when its check found the code at that version.
        rv, how = t.get("replay_version"), "the trace"
        src = by_name.get(str(t.get("from") or ""))
        if rv is None and t.get("from_source") and src is not None:
            rv, how = (src.get("versions") or {}).get("replay"), "its source's record"
        t["capability"] = capability_of(rv)
        t["capability_from"] = how if t["capability"] else None
    for rs in rulesets:
        rs["checks"]["flags"] += _season_flags(
            rs["key"], runs, seasons, hold_out, looks, tune_list, trace_list
        )
        rs["checks"]["flags"] += capability_flags(
            [x for x in runs if x["ruleset"] == rs["key"]],
            rs["screen"],
            engine,
            notes is not None,
            by_name,
        )
        rs["checks"]["level"] = _worst(f["level"] for f in rs["checks"]["flags"])
    if not (notes or {}).get("seasons"):
        lacks.append(
            "a withheld season (kept for a tune's confirmation) is in no record: the seasons' "
            "roles come from the notes, and there are none"
        )
    out = {
        "lab_version": LAB_VERSION,
        "outcomes": {k: dict(v) for k, v in OUTCOMES.items()},
        "levers": {k: dict(v) for k, v in LEVERS.items()},
        "tiers": dict(TIERS),
        "rulesets": rulesets,
        "knobs": {
            "rows": rows,
            "domains": domains,
            "shared": shared,
            "line": KNOBS_LINE,
            "cannot": CANNOT_MOVE,
        },
        "results": results_of(sources, by_name, {rs["key"]: rs["name"] for rs in rulesets}, notes),
        "checks": {
            "all": all_luck,
            "comparisons": {
                "by_ruleset": {
                    rs["key"]: {
                        "screen_tries": rs["checks"]["luck"]["tries"],
                        "tune_values": sum(
                            1
                            for t in tune_list
                            if t["ruleset"] == rs["key"]
                            for st in t["steps"]
                            for v in st["values"]
                            if v["mean"] is not None
                        ),
                    }
                    for rs in rulesets
                },
                "screen_tries": all_luck["tries"],
            },
            "rule": LUCK,
        },
        "runs": runs,
        "timeline": timeline,
        "tunes": tune_list,
        "seasons": seasons,
        "traces": trace_list,
        "capabilities": _capabilities(engine, timeline, notes is not None, runs),
        "notes": None if notes is None else dict(notes),
        "viewer": {"title": "Season", "words": VIEWER, "note": VIEWER_NOTE},
        "generated": dict(generated) | {"lacks": sorted(dict.fromkeys(lacks))},
    }
    # The Runs tab (PR runs view): read from the sections above and the records. Imported here,
    # for ``road`` reads this module.
    from . import road

    out["road"] = road.of(out, sources)
    return out


def _capabilities(
    engine: Sequence[Mapping[str, Any]],
    span: Mapping[str, str] | None,
    noted: bool,
    runs: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    """The simulator's capabilities as the page shows them: the log (each mark placed on the
    runs' time line), the live engine's changes (placed too), the capability now, the last
    update of any kind, what the simulator is behind live in, and ``earlier``: the runs whose
    figures are of an engine live has left (behind it when they started, or live changed
    since), with ``of`` the runs that record a version."""
    now = cap.current()
    latest = cap.latest()
    behind = [
        dict(e)
        for e in engine
        if e["taken_in"] is None or (now is not None and e["taken_in"] > (now.replay_version or 0))
    ]
    return {
        "log": [m.payload() | {"at": _place_on(m.date, span)} for m in cap.LOG],
        "engine": [dict(e) | {"at": _place_on(e["date"], span)} for e in engine],
        "current": None if now is None else now.payload(),
        "latest": None if latest is None else latest.payload(),
        "behind": behind,
        "earlier": [
            r["name"] for r in runs if (r.get("behind_live") or []) + (r.get("live_since") or [])
        ],
        "of": sum(1 for r in runs if r.get("behind_live") is not None),
        "kinds": dict(cap.KINDS),
        "noted": noted,
    }


def _span(runs: list[dict[str, Any]]) -> dict[str, str] | None:
    """Each piece's place on the runs' common time line, from 0 to 1; the line's two ends."""
    times = [
        t
        for run in runs
        for p in run["pieces"]
        for t in (_when(p["started_at"]), _when(p["finished_at"]))
        if t is not None
    ]
    if not times:
        return None
    t0, t1 = min(times), max(times)
    width = (t1 - t0).total_seconds() or 1.0
    for run in runs:
        for p in run["pieces"]:
            a, b = _when(p["started_at"]), _when(p["finished_at"])
            p["at"] = (
                None
                if a is None or b is None
                else [
                    (a - t0).total_seconds() / width,
                    (b - t0).total_seconds() / width,
                ]
            )
    return {"start": t0.isoformat(), "end": t1.isoformat()}


def _worst(levels: Any) -> str:
    got = set(levels)
    return PROBLEM if PROBLEM in got else WATCH if WATCH in got else OK


def _ruleset_card(
    rs: Mapping[str, Any],
    rk: str,
    tone: int,
    mine: Sequence[Mapping[str, Any]],
    here: Sequence[Mapping[str, Any]],
    baseline: Mapping[str, Any] | None,
    noted: Mapping[str, Any],
    tunes: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    m = rs["measure"]
    # A bracket row is no try on the measure (it cannot move it): counted apart, never level.
    done = [r for r in here if r["played"] and not r["did_nothing"] and not r.get("bracket")]
    apart = [r for r in here if r["played"] and not r["did_nothing"] and r.get("bracket")]
    cleared = [r for r in done if r["survives"]]
    better = [r for r in cleared if r["diff"][m]["side"] == "better"]
    worse = [r for r in cleared if r["diff"][m]["side"] == "worse"]

    def z(r: Mapping[str, Any]) -> float:
        v = r["diff"][m]["z"]
        return -math.inf if v is None else v

    spark = [
        {
            "key": r["key"],
            "label": r["label"],
            "nudge": r["nudge"],
            "z": r["diff"][m]["z"],
            "cleared": r["survives"],
            "side": r["diff"][m]["side"],
        }
        for r in sorted(done, key=z, reverse=True)
    ]
    sized = [r for r in done if r["diff"][m]["ratio"] is not None]
    strongest = max(sized, key=lambda r: abs(r["diff"][m]["ratio"]), default=None)
    best_up = max(better, key=z, default=None)
    screens = [x for x in mine if x["kind"] == "screen"]
    latest = screens[-1] if screens else None
    # A baseline whose pair file holds no cells has none (a model that fails here fails whole).
    base_cell = ((baseline or {}).get("cells") or [None])[0] if baseline else None
    stages = _stages(rs, rk, m, base_cell, best_up, tunes)
    tuned = [t["name"] for t in tunes if t["ruleset"] == rk]
    for st, run in zip(
        stages,
        (
            (baseline or {}).get("run"),
            (best_up or {}).get("run"),
            tuned[-1] if tuned else None,
            tuned[-1] if tuned else None,
        ),
        strict=True,
    ):
        st["run"] = None if st.get("ghost") else run
    luck_here = luck([r["diff"][m]["ratio"] for r in done])
    flags = _flags(rs, m, mine, here, done, cleared, better, worse, luck_here)
    flags[4:4] = [dict(f) for f in noted.get("flags", [])]
    world_line = None
    if latest is not None:
        tiers = latest["tiers"] or []
        world_line = {
            "seasons": [season_words(t) for t in latest["seasons"]],
            "paths": latest["paths"],
            "seed": latest["seed"],
            "tiers": [TIERS.get(t, t) for t in tiers],
            "forecasters": latest["forecasters"],
        }
    return {
        "key": rk,
        "name": noted.get("name") or ruleset_name(rs["rules"]),
        "named": "notes" if noted.get("name") else "rules",
        "tone": tone,
        "label": rs["label"],
        "rules": rs["rules"],
        "chips": chips(rs["rules"], rs["world"], rs["shapes"]),
        "teams": teams_of(rs["world"], rs["shapes"]),
        "measure": m,
        "runs": [x["name"] for x in mine],
        "screens": [x["name"] for x in screens],
        "screen": None if latest is None else latest["name"],
        "world": world_line,
        "baseline": baseline,
        "tried": {
            "done": len(done),
            "did_nothing": sum(1 for r in here if r["played"] and r["did_nothing"]),
            "not_played": sum(1 for r in here if not r["played"]),
            "cleared": len(cleared),
            "better": len(better),
            "worse": len(worse),
            "luck": len(done) * ONE_SE,
            "bracket": len(apart),
            "bracket_words": BRACKET_COUNT,
        },
        "spark": spark,
        "strongest": None
        if strongest is None
        else {
            "key": strongest["key"],
            "lever": strongest["lever"],
            "label": strongest["label"],
            "nudge": strongest["nudge"],
            "values": strongest["values"],
            "diff": strongest["diff"][m],
            "words": "a screen's row, not a recommendation",
        },
        "stages": stages,
        "checks": {
            "luck": luck_here,
            "flags": flags,
            "level": OK,
            # The tries leave the bracket tests out (LUCK); the panel says them apart.
            "apart": {"n": len(apart), "words": CHECKS_APART} if apart else None,
        },
        "tunes": [t["name"] for t in tunes if t["ruleset"] == rk],
    }


def _stages(
    rs: Mapping[str, Any],
    rk: str,
    m: str,
    base: Mapping[str, Any] | None,
    best_up: Mapping[str, Any] | None,
    tunes: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """The four stages of "is the seat getting better?": the baseline, the strongest gain a
    screen saw upward, the tuned set on the searched season and on the season it confirmed on."""
    out = [
        {
            "tag": "played" if base else "not recorded",
            "id": "baseline",
            "title": "Current settings",
            "value": None if not base else base["outcomes"][m],
            "words": "the baseline"
            if base
            else "no played screen row sets nothing but its tier in both arms",
            "ghost": base is None,
        },
        {
            "tag": "unconfirmed" if best_up else "none",
            "id": "screen",
            "title": "Strongest single gain, screen",
            "value": None if not best_up or not best_up.get("b") else best_up["b"][m],
            "diff": None if not best_up else best_up["diff"][m],
            "label": None if not best_up else best_up["label"],
            "nudge": None if not best_up else best_up["nudge"],
            "words": "a screen's row, not a recommendation"
            if best_up
            else "no change cleared one SE upward",
            "ghost": best_up is None,
        },
    ]
    mine = [t for t in tunes if t["ruleset"] == rk]
    tune = mine[-1] if mine else None
    if tune is None or tune["final"] is None:
        out.append(
            {
                "tag": "not run" if tune is None else "in progress",
                "id": "searched",
                "title": "Tuned set, searched season",
                "value": None,
                "words": "what a tune finds on the seasons it searches",
                "ghost": True,
            }
        )
        out.append(
            {
                "tag": "not run" if tune is None else "in progress",
                "id": "unseen",
                "title": "Tuned set, unseen season",
                "value": None,
                "words": "a season no search has seen, played once: the figure that counts",
                "ghost": True,
            }
        )
        return out
    g = tune["gains"]
    out.append(
        {
            "tag": "searched",
            "id": "searched",
            "title": "Tuned set, searched season",
            "value": g["search"],
            "set": tune["final"]["set"],
            "tune": tune["name"],
            "words": (
                "the sum of the taken steps' gains on "
                + ", ".join(tune["searched"])
                + "; the steps share paths, so their SEs do not add"
                if g["search"]["moved"]
                else "no lever moved: the final set is the baseline"
            ),
            "ghost": False,
        }
    )
    conf = tune["confirmation"]
    run_gain = g["confirm"].get("run")
    out.append(
        {
            "tag": "played" if conf["status"] == "played" else "not played",
            "id": "unseen",
            "title": "Tuned set, unseen season",
            "value": None if run_gain is None else {"mean": run_gain["mean"], "se": run_gain["se"]},
            "static": g["confirm"].get("static"),
            "kept": g["kept"],
            "season": conf["season_words"],
            "verdict": conf["verdict"],
            "words": conf["status"] or "no confirmation",
            "ghost": run_gain is None,
        }
    )
    return out


def _flags(
    rs: Mapping[str, Any],
    m: str,
    mine: Sequence[Mapping[str, Any]],
    here: Sequence[Mapping[str, Any]],
    done: Sequence[Mapping[str, Any]],
    cleared: Sequence[Mapping[str, Any]],
    better: Sequence[Mapping[str, Any]],
    worse: Sequence[Mapping[str, Any]],
    lk: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """A ruleset's flags from its records (the seasons' two, the confirmation season and the
    hold-out, are added once the ledger is built)."""
    searched = [x for x in mine if x["kind"] in ("screen", "tune")]
    seasons = sorted({t for x in searched for t in x["seasons"]})
    seeds = sorted({x["seed"] for x in searched if x["seed"] is not None})
    tiers = sorted({r["tier"] for r in here if r["played"]})
    out = []
    if len(seasons) <= 1:
        out.append(
            {
                "level": WATCH,
                "title": "One season",
                "text": (
                    f"Every figure is from {season_words(seasons[0])}. A second season would show what carries over."
                    if seasons
                    else "No screen or search has played a season yet."
                ),
            }
        )
    else:
        out.append(
            {
                "level": OK,
                "title": "Seasons",
                "text": f"{len(seasons)} seasons searched: "
                + ", ".join(season_words(t) for t in seasons)
                + ".",
            }
        )
    paths = sorted({x["paths"] for x in searched if x["paths"] is not None})
    if len(seeds) <= 1:
        out.append(
            {
                "level": WATCH,
                "title": "One seed",
                "text": (
                    f"Seed {seeds[0]} draws one set of injuries and schedules across "
                    + " and ".join(str(p) for p in paths)
                    + " paths."
                    if seeds
                    else "No screen or search names a seed."
                ),
            }
        )
    else:
        out.append(
            {
                "level": OK,
                "title": "Seeds",
                "text": f"{len(seeds)} seeds: " + ", ".join(str(s) for s in seeds) + ".",
            }
        )
    if tiers and all(t != "exact" for t in tiers):
        out.append(
            {
                "level": WATCH,
                "title": "Fast tier only",
                "text": "The slow, exact tier has not played these rows.",
            }
        )
    elif tiers:
        n = len({r["key"] for r in here if r["played"] and r["tier"] == "exact"})
        out.append({"level": OK, "title": "Tiers", "text": f"{n} row(s) played on the exact tier."})
    if len({r["key"] for r in here if r["played"]}) > 1:
        out.append(
            {
                "level": WATCH,
                "title": "Shared baseline",
                "text": "Every pair is measured against the same baseline paths, so the rows are not independent tries.",
            }
        )
    mid = sum(
        1 for r in cleared if r["diff"][m]["ratio"] is not None and abs(r["diff"][m]["ratio"]) <= 2
    )
    out.append(
        {
            "level": WATCH if cleared and mid * 2 > len(cleared) else OK,
            "title": "Size of what cleared",
            "text": f"{mid} of the {len(cleared)} that cleared one SE are within two SE."
            if cleared
            else "Nothing cleared one SE.",
        }
    )
    strict = lk["bars"][2] if len(lk["bars"]) > 2 else None
    if strict is None:
        out.append({"level": OK, "title": "Strict bar", "text": "No try yet."})
    else:
        out.append(
            {
                "level": OK if strict["seen"] else WATCH,
                "title": "Strict bar",
                "text": (
                    f"{strict['seen']} clear the bar corrected for {lk['tries']} tries ({lk['bar']:.1f} SE): more than luck's {FAMILY:g}."
                    if strict["seen"]
                    else f"None clears the bar corrected for {lk['tries']} tries ({lk['bar']:.1f} SE)."
                ),
            }
        )
    few = min(len(better), len(worse))
    out.append(
        {
            "level": WATCH if len(cleared) >= 2 and few * 3 >= len(cleared) else OK,
            "title": "Direction",
            "text": (
                f"{len(better)} better, {len(worse)} worse among those that cleared. Luck alone would split them about evenly."
            ),
        }
    )
    played = [r for r in here if r["played"]]
    bad = sum(r["breaches"] + r["voided"] for r in {r["key"]: r for r in played}.values())
    out.append(
        {
            "level": PROBLEM if bad else OK,
            "title": "Audit",
            "text": f"{bad} breaches or voided paths across {len({r['key'] for r in played})} pairs.",
        }
    )
    return out


def _shared(
    rows: Sequence[Mapping[str, Any]], latest: Mapping[str, str], measures: Mapping[str, str]
) -> list[dict[str, Any]]:
    """The rows two or more rulesets' latest screens share, by key: each ruleset's values, side
    on its own measure and whether it cleared; ``signs``, whether the rows that did something
    point one way (agree), both ways (differ), or there is one or none; ``cleared``, the same
    among those that cleared one SE (agree, split, or None with fewer than two)."""
    by_key: dict[str, dict[str, Any]] = {}
    for r in rows:
        if latest.get(r["ruleset"]) != r["run"]:
            continue
        k = by_key.setdefault(
            r["key"], {"key": r["key"], "lever": r["lever"], "label": r["label"], "by_ruleset": {}}
        )
        m = measures[r["ruleset"]]
        k["by_ruleset"].setdefault(
            r["ruleset"],
            {
                "run": r["run"],
                "values": r["values"],
                "nudge": r["nudge"],
                "played": r["played"],
                "did_nothing": r.get("did_nothing", False),
                "side": r["diff"][m]["side"]
                if r["played"] and not r.get("did_nothing")
                else "none",
                "cleared": bool(r.get("survives")) and not r.get("did_nothing"),
            },
        )
    out = []
    for k in by_key.values():
        if len(k["by_ruleset"]) < 2:
            continue
        sides = {v["side"] for v in k["by_ruleset"].values() if v["side"] != "none"}
        k["signs"] = (
            "differ"
            if len(sides) > 1
            else "agree"
            if len(sides) == 1
            and sum(1 for v in k["by_ruleset"].values() if v["side"] != "none") > 1
            else "one or none"
        )
        live = [v["side"] for v in k["by_ruleset"].values() if v["cleared"]]
        k["cleared"] = None if len(live) < 2 else ("agree" if len(set(live)) == 1 else "split")
        out.append(k)
    return out


def _ledger(
    runs: Sequence[Mapping[str, Any]],
    tunes: Sequence[Mapping[str, Any]],
    looks: Sequence[Mapping[str, Any]],
    notes: Mapping[str, Any] | None,
    hold_out: int,
    confirmation: int,
    traces: Sequence[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The seasons' ledger: for each season a record or the notes name, its role (the notes',
    else the hold-out's, a confirmation season's, a searched one's, else a replay's) and how
    many screens, searches, confirmations, written replays and traces (PR viewer) played it,
    and the ledger's looks at it."""
    noted = {s["season"]: s for s in (notes or {}).get("seasons") or []}
    seasons: set[int] = set(noted) | {hold_out, confirmation}
    count: dict[int, dict[str, int]] = {}

    def add(t: int, what: str) -> None:
        seasons.add(t)
        count.setdefault(
            t,
            {
                "screens": 0,
                "searches": 0,
                "confirmations": 0,
                "replays": 0,
                "looks": 0,
                "traces": 0,
            },
        )[what] += 1

    for run in runs:
        what = {"screen": "screens", "tune": "searches", "replay": "replays"}[run["kind"]]
        for t in run["seasons"]:
            add(t, what)
    confirms = set()
    for t in tunes:
        if t["confirmation"]["season"] is not None:
            confirms.add(int(t["confirmation"]["season"]))
            if t["confirmation"]["status"] == "played":
                add(int(t["confirmation"]["season"]), "confirmations")
    for line in looks:
        for t in _seasons(line.get("seasons")):
            add(t, "looks")
    for tr_ in traces:
        if isinstance(tr_.get("season"), int):
            add(int(tr_["season"]), "traces")
    out = []
    for t in sorted(seasons):
        c = count.get(
            t,
            {
                "screens": 0,
                "searches": 0,
                "confirmations": 0,
                "replays": 0,
                "looks": 0,
                "traces": 0,
            },
        )
        if t in noted:
            role, note, source = noted[t]["role"], noted[t].get("note"), "notes"
        elif t == hold_out:
            role, note, source = (
                "holdout",
                "the code's hold-out: never replayed, fitted or tuned on",
                "code",
            )
        elif t in confirms:
            role, note, source = "confirm", "a season a tune confirms on", "records"
        elif t == confirmation:
            role = "confirm"
            note = "the code's confirmation season: a written run that names it is a look on the ledger"
            source = "code"
        elif c["screens"] or c["searches"]:
            role, note, source = "search", None, "records"
        else:
            role, note, source = "replay", None, "records"
        out.append(
            {"season": t, "words": season_words(t), "role": role, "note": note, "from": source, **c}
        )
    return out


def _season_flags(
    rk: str,
    runs: Sequence[Mapping[str, Any]],
    seasons: Sequence[Mapping[str, Any]],
    hold_out: int,
    looks: Sequence[Mapping[str, Any]] = (),
    tunes: Sequence[Mapping[str, Any]] = (),
    traces: Sequence[Mapping[str, Any]] = (),
) -> list[dict[str, Any]]:
    """The two flags the seasons' ledger gives every ruleset (any ruleset's runs: a season seen
    is seen). The confirmation season's: a problem when a screen or a search played a season
    kept to confirm on; else a watch, naming them, when a written replay played one or a look on
    the confirmation ledger names one (a tune's own confirmation, the ledger's lines of design
    ``tune``, is what the season is kept for and is not one), or when this ruleset's tunes
    confirmed on it more than once (it was unseen only the first time; another ruleset's
    confirmation is not counted here) (the lead's decisions), or when a trace played one (PR
    viewer, the lead's decision); else ok. The hold-out's: a problem when it is in any record's
    seasons (a trace's included), a watch when a record names another hold-out."""
    confirm = [s for s in seasons if s["role"] == "confirm"]
    seen = [s for s in confirm if s["screens"] or s["searches"]]
    watched = []
    for s in confirm:
        reps = [r["name"] for r in runs if r["kind"] == "replay" and s["season"] in r["seasons"]]
        lks = [
            str(line.get("name") or f"look {line.get('look')}")
            for line in looks
            if line.get("design") != "tune"
            and s["season"] in _seasons(line.get("seasons", line.get("season")))
        ]
        again = [
            t["name"]
            for t in tunes
            if t["ruleset"] == rk
            and t["confirmation"]["status"] == "played"
            and t["confirmation"]["season"] is not None
            and int(t["confirmation"]["season"]) == s["season"]
        ]
        again = again if len(again) > 1 else []
        trs = [str(t.get("name")) for t in traces if t.get("season") == s["season"]]
        if not reps and not lks and not again and not trs:
            continue
        said = [f"{len(reps)} written replay(s) played it ({', '.join(reps)})"] if reps else []
        if trs:
            said.append(f"{len(trs)} trace(s) played it ({', '.join(trs)})")
        if lks:
            said.append(f"{len(lks)} look(s) on the confirmation ledger name it ({', '.join(lks)})")
        if again:
            said.append(
                f"this ruleset's tunes confirmed on it {len(again)} times ({', '.join(again)}): "
                "it was unseen only the first time"
            )
        watched.append(
            f"{s['words']} is kept to confirm on: " + "; ".join(said) + ". No screen or search "
            "has played it."
        )
    out = []
    if seen:
        out.append(
            {
                "level": PROBLEM,
                "title": "Confirmation season",
                "text": " and ".join(s["words"] for s in seen)
                + (" is" if len(seen) == 1 else " are")
                + " kept to confirm on, and a screen or a search has played it.",
            }
        )
    elif watched:
        out.append({"level": WATCH, "title": "Confirmation season", "text": " ".join(watched)})
    elif confirm:
        out.append(
            {
                "level": OK,
                "title": "Confirmation season",
                "text": " and ".join(s["words"] for s in confirm)
                + (" has" if len(confirm) == 1 else " have")
                + " not been played by any screen or search.",
            }
        )
    else:
        out.append(
            {
                "level": WATCH,
                "title": "Confirmation season",
                "text": "No season is named to confirm on.",
            }
        )
    played = [r["name"] for r in runs if hold_out in r["seasons"]]
    played += [str(t.get("name")) for t in traces if t.get("season") == hold_out]
    other = [r["name"] for r in runs if r.get("hold_out") not in (None, hold_out)]
    held = [
        s
        for s in seasons
        if s["role"] == "holdout"
        and s["season"] != hold_out
        and (s["screens"] or s["searches"] or s["replays"])
    ]
    if played or held:
        out.append(
            {
                "level": PROBLEM,
                "title": "Hold-out",
                "text": "A run played a held-out season: "
                + ", ".join(played + [s["words"] for s in held])
                + ".",
            }
        )
    elif other:
        out.append(
            {
                "level": WATCH,
                "title": "Hold-out",
                "text": "A record names another hold-out than the code's: "
                + ", ".join(other)
                + ".",
            }
        )
    else:
        out.append(
            {
                "level": OK,
                "title": "Hold-out",
                "text": f"{season_words(hold_out)} is in no run's seasons: never replayed, fitted or tuned on.",
            }
        )
    return out


__all__ = [
    "COUNTS",
    "FAMILY",
    "FINISHED",
    "IN_PLAY",
    "LAB_VERSION",
    "LEVERS",
    "LUCK",
    "NOTE_ITEMS",
    "NOTE_KEYS",
    "NOT_STARTED",
    "ONE_SE",
    "OUTCOMES",
    "PAUSED",
    "RIVAL_KEYS",
    "TWO_SE",
    "NotesError",
    "baseline_of",
    "build",
    "capability_of",
    "chips",
    "diff_of",
    "domain",
    "lever_label",
    "live_state",
    "luck",
    "notes_of",
    "rules_label",
    "ruleset_key",
    "ruleset_name",
    "screen_rows",
    "season_of",
    "season_words",
    "stat",
    "teams_of",
    "tune_summary",
]
