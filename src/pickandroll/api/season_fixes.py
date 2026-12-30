"""The private league's safe lineup fixes (#565, docs/AUTOPILOT.md section 3): the obvious changes
the app makes alone, since they drop nobody and the user can undo them.

Three kinds, in this order, one page run each:

- ``il``: an active player who is out goes to an open IL slot;
- ``cleared``: a healthy player comes off IL to the bench when a roster spot is already open;
- ``idle`` and ``empty``: a bench player with a game starts for a starter who is out or has no
  game, or in an empty spot.

They are the obvious list's own items (``season_obvious``), so a healthy starter with a game is
never benched. Never here: a drop, an add, a trade, Start Active Players. Left alone: a day with a
sit on record, a player whose game began or starts at a time nobody knows, a player whose comeback
waits for the user's answer, and more injured players than open IL slots, where the choice is the
user's. A change made once is not made again that day, and once the user benches a player a fix started,
no spot is filled again that day.

The knob is ``private.lineup`` in ``data/autopilot/executor.json``, read at request time: ``off``
unless the file says ``watch`` (a dry run on the page: logged, nothing clicked or pushed) or ``on``.

The day file ``data/autopilot/fixes/<date>.json`` keeps each fix, what became of it and whether its
push went out. The run is the lineup executor's (#170) on its own fragment, with the fix's id as
the slate; every other route still answers that the private league is never touched."""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from ..season import lineup as lu
from ..sources.yahoo import public
from . import season_approvals as ap
from . import season_approve_run as ar
from . import season_autopilot as auto
from . import season_obvious as ob
from .season_knobs import autopilot_dir
from .season_queue import SETTINGS
from .season_tipcheck import is_out

TRIGGER = "routine_fix"
FRAGMENT = "pickandroll-lineup-fix"
DIR = "fixes"
OFF, WATCH, ON = "off", "watch", "on"
#: ``open``: to run, or to run again. ``set``: made. ``failed``: clicked, and not confirmed.
#: ``unread``: its page was handed out, no log came, and the item is gone. ``watched``: logged by a dry
#: run. ``gone``: no longer needed. ``left``: nothing clicked in :data:`ATTEMPTS` runs.
OPEN, SET, FAILED, UNREAD = "open", "set", "failed", "unread"
WATCHED, GONE, LEFT = "watched", "gone", "left"
#: The states of a change that is made, or may be: never made again that day.
MADE = frozenset({SET, FAILED, UNREAD})
ATTEMPTS = 3
#: A run that clicked nothing is tried again by a later pass, never by the same one.
RETRY = timedelta(minutes=10)
_ID = re.compile(r"^[0-9a-f]{8}$")
_lock = threading.Lock()


def mode(data_dir: Path) -> str:
    """``private.lineup``: ``off`` unless the file reads and says ``watch`` or ``on``."""
    try:
        body = json.loads((autopilot_dir(data_dir) / SETTINGS).read_text())
    except (OSError, ValueError):
        return OFF
    raw = body.get(ob.KNOB) if isinstance(body, dict) else None
    word = raw.get("lineup") if isinstance(raw, dict) else None
    return word if word in (WATCH, ON) else OFF


# --------------------------------------------------------------------------- the day file
def day_path(data_dir: Path, day: date) -> Path:
    return autopilot_dir(data_dir) / DIR / f"{day.isoformat()}.json"


def read_day(data_dir: Path, day: date) -> list[dict[str, Any]]:
    """The day's fixes, oldest first. A file that exists and does not read raises: a change made
    already must never look new."""
    try:
        raw = day_path(data_dir, day).read_text()
    except FileNotFoundError:
        return []
    try:
        found = json.loads(raw)["fixes"]
    except (ValueError, KeyError, TypeError):
        found = None
    if not isinstance(found, list):
        raise ap.Refusal("the day's lineup fixes do not read: nothing is changed", 500)
    return found


def _write(data_dir: Path, day: date, rows: Sequence[Mapping[str, Any]]) -> None:
    path = day_path(data_dir, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"date": day.isoformat(), "fixes": list(rows)}, indent=1) + "\n")
    os.replace(tmp, path)


def _change(data_dir: Path, day: date, rid: str, **over: Any) -> dict[str, Any]:
    with _lock:
        rows = read_day(data_dir, day)
        row = _find(rows, rid)
        row.update(over)
        _write(data_dir, day, rows)
    return row


def _find(rows: Sequence[dict[str, Any]], rid: str) -> dict[str, Any]:
    row = next((r for r in rows if r["id"] == rid), None)
    if row is None:
        raise ap.Refusal("no such lineup fix today", 404)
    return row


def fix_id(day: date, word: str, key: str) -> str:
    """The same change of the same day has the same id, so the browser's own record refuses a
    second one too."""
    return hashlib.sha256(f"{day.isoformat()}|{word}|{key}".encode()).hexdigest()[:8]


# --------------------------------------------------------------------------- what to fix
def closed(service: Any, t: ar.Table) -> str | None:
    """Why the day takes no fix at all, None when it does."""
    rule = t.lineup.get("rule") or {}
    if rule.get("changes") != "daily" or rule.get("from") == "tomorrow":
        return "a change does not count today in this league"
    if t.tips is None or t.teams is None:
        return "the day's games are not read"
    if not t.yahoo:
        return "Yahoo's lineup for the day is not read"
    if ((t.day or {}).get("sits") or {}).get("players") or service.sat_today(t.league):
        return "the day has a sit on record: its lineup is left alone"
    requests = [r for r in ap.read_day(service.data_dir, t.today) if r["league"] == t.league]
    if ap.approve_on(service.data_dir) and any(
        r["state"] == ap.APPROVED and not ap.ended(r, t.now) for r in requests
    ):
        return "an approved comeback is still running"
    return None


def found(service: Any, t: ar.Table) -> list[dict[str, Any]]:
    """The fixes the roster as read needs, in the order they are made: ``{key, kind, steps,
    starts, sits, why}``. ``steps`` are as ``lineup/steps`` serves them, ``starts`` and ``sits``
    the players it starts and benches."""
    if closed(service, t) is not None:
        return []
    asked = {
        r["player"]
        for r in ap.read_day(service.data_dir, t.today)
        if r["league"] == t.league and r["state"] in (ap.OPEN, ap.SKIPPED)
    }

    def free(k: int) -> bool:
        """Whether ``k`` may be moved now: on the page, and no game of theirs begun or at a time
        nobody knows."""
        tip = t.tip(k)
        team = (t.players.get(str(k)) or {}).get("nba_team")
        return k in t.yahoo and team not in t.untimed and (tip is None or tip > t.now)

    out = []
    parks = [
        x
        for x in t.items
        if x["kind"] == ob.IL
        and is_out(x["status"])
        and x["slot"] in auto.IL_SLOTS
        and t.yahoo.get(x["player"], "IL").upper() not in lu.HELD_SLOTS
    ]
    room = (t.lineup.get("held") or {}).get("open") or {}
    for x in parks:
        k, slot = x["player"], x["slot"]
        # More injured players than open slots: who goes is the user's choice.
        if sum(1 for y in parks if y["slot"] == slot) > room.get(slot, 0) or not free(k):
            continue
        step = {"player": k, "from_slot": t.yahoo[k], "to_slot": slot, "with": None}
        out.append(_fix(t, x["key"], ob.IL, [[step]], f"{_who(t, k)} is {x['status']}"))
    for x in t.items:
        k = x["player"] if x["kind"] == ob.CLEARED else None
        if k is None or x["status"] not in ob.HEALTHY or x["drop"] is not None:
            continue
        if x.get("made") or k in asked or not free(k) or t.yahoo[k].upper() not in auto.IL_SLOTS:
            continue
        step = {"player": k, "from_slot": t.yahoo[k], "to_slot": lu.BENCH, "with": None}
        why = f"{_who(t, k)} is healthy and a roster spot is open"
        out.append(_fix(t, x["key"], ob.CLEARED, [[step]], why))
    spots: dict[str, list[Mapping[str, Any]]] = {}
    for x in t.items:
        if x["kind"] in (ob.IDLE, ob.EMPTY):
            spots.setdefault(x["key"], []).append(x)
    for key, same in spots.items():
        moved = {k for x in same for s in x["steps"] for k in (s["player"], s["with"])} - {None}
        if not all(free(k) for k in moved):
            continue
        why = [
            f"{_who(t, k)} {'is out' if k in x['out'] else 'has no game today'}"
            for x in same
            for k in x["sit"]
        ]
        out.append(
            _fix(
                t,
                key,
                same[0]["kind"],
                [x["steps"] for x in same],
                ", ".join(why) or "A starting spot was empty",
                same,
            )
        )
    return out


def _who(t: ar.Table, k: int) -> str:
    return ob._who(t.players, k)


def _fix(
    t: ar.Table,
    key: str,
    kind: str,
    groups: Sequence[Sequence[Mapping[str, Any]]],
    why: str,
    spots: Sequence[Mapping[str, Any]] = (),
) -> dict[str, Any]:
    steps = []
    for n, group in enumerate(groups):
        tips = [t.tip(k) for s in group for k in (s["player"], s["with"]) if k is not None]
        first = min((x for x in tips if x is not None), default=None)
        tip = first.isoformat() if first is not None else None
        steps += [{**s, "tip": tip, "group": n} for s in group]
    return {
        "key": key,
        "kind": kind,
        "steps": steps,
        "starts": [k for x in spots for k in x["start"]],
        "sits": [k for x in spots for k in x["sit"]],
        "why": why,
    }


def _due(
    rows: Sequence[Mapping[str, Any]], fixes: Sequence[dict[str, Any]], word: str, t: ar.Table
) -> dict[str, Any] | None:
    """The first of ``fixes`` to run now: not one made today, nor one just tried. Once a player a
    fix started is back on the bench, and no fix put them there, the user took the lineup over: no
    more starts that day."""
    mine = [r for r in rows if r["mode"] == word]
    made = [r for r in mine if r["state"] in MADE]
    started = {k for r in made for k in r["starts"]} - {k for r in made for k in r["sits"]}
    undone = any(t.yahoo.get(k) == lu.BENCH for k in started)
    for x in fixes:
        if undone and x["starts"]:
            continue
        row = next((r for r in mine if r["key"] == x["key"]), None)
        if row is None:
            return x
        if row["state"] not in (OPEN, GONE) or row["tried"] >= ATTEMPTS:
            continue
        tried = auto._at(row["tried_at"])
        if tried is None or t.now - tried >= RETRY:
            return x
    return None


# --------------------------------------------------------------------------- the routine's look
def check(service: Any, run: bool = True) -> dict[str, Any]:
    """The next fix to run, as ``run`` (its id and page), and the pushes of the ones made.

    First every fix of today still open is read from its log, so one whose run was cut short after
    the click counts as made, is pushed, and is never made again. That, and a push still owed, hold
    under STOP and with the knob off too: they click nothing, and the user is told of every change.
    Off, under STOP or with ``run`` false, no fix is handed out."""
    league, word = service.private_league(), mode(service.data_dir)
    out: dict[str, Any] = {"mode": word, "league": league, "reason": None, "run": None, "push": []}
    today, now = service.nba_day(), service.clock()
    if league is None or (word == OFF and not read_day(service.data_dir, today)):
        return out
    t = ar.table(service, league)
    fixes, why = found(service, t), closed(service, t)
    keys = {x["key"] for x in t.items}
    logged = _runs(service, league, today)
    with _lock:
        rows = read_day(service.data_dir, today)
        for r in rows:
            if r["state"] != OPEN:
                continue
            runs = logged.get(r["id"], [])
            if len(runs) > r["logs"]:
                r.update(_became(r, runs, t.players))
            elif r["mode"] == ON and r["key"] not in keys and why is None:
                # Its page was handed out, no log came and the item is gone: it may have been made.
                r["state"] = UNREAD
        out["push"] = [
            {"id": r["id"], **dict(zip(("title", "markdown"), words(r), strict=True))}
            for r in rows
            if r["mode"] == ON and r["state"] in MADE and r["pushed_at"] is None
        ]
        team = service._base(league)[0].my_team_id
        if word == OFF:
            out["reason"] = "the lineup fixes are off"
        elif auto.stopped(service.data_dir):
            out["reason"] = "STOP is on"
        elif team is None:
            out["reason"] = "no team of mine in this league"
        else:
            out["reason"] = why
            x = _due(rows, fixes, word, t) if run else None
            if x is not None:
                rid = fix_id(today, word, x["key"])
                row = _row(rows, rid, word, x, now, len(logged.get(rid, [])))
                rows = [r for r in rows if r["id"] != rid] + [row]
                page = f"{public.team_url(league, team, today)}#{FRAGMENT}@{rid}"
                out["run"] = {"id": rid, "page": page}
        if rows:
            _write(service.data_dir, today, rows)
    return out


def _row(
    rows: Sequence[Mapping[str, Any]],
    rid: str,
    word: str,
    x: Mapping[str, Any],
    now: datetime,
    logs: int,
) -> dict[str, Any]:
    """A fix as its page is handed out: ``tried`` counts this page, ``logs`` the logs before it, so
    an older run's log is never read as this one's."""
    before = next((r for r in rows if r["id"] == rid), None)
    return {
        "id": rid,
        "mode": word,
        "key": x["key"],
        "kind": x["kind"],
        "starts": x["starts"],
        "sits": x["sits"],
        "why": x["why"],
        "moves": [],
        "state": OPEN,
        "reason": None,
        "tried": (before["tried"] if before is not None else 0) + 1,
        "logs": logs,
        "tried_at": now.isoformat(),
        "pushed_at": None,
    }


def words(r: Mapping[str, Any]) -> tuple[str, str]:
    """The push of a fix: what moved, and why."""
    lines = [f"- {r['why']}."] if r["why"] else []
    lines += [f"- {m}" for m in r["moves"]]
    if r["state"] == SET:
        title = f"Lineup changed: {r['moves'][0]}" if r["moves"] else "Lineup changed"
        lines.append("- To undo it, change it back in Yahoo: the app leaves it alone today.")
        return title, "\n".join(lines) + "\n"
    said = r["reason"] or "Yahoo's answer was not read"
    lines.append(f"- Not confirmed: {said}")
    lines.append("- Look at your lineup in Yahoo. The app does not try this again today.")
    return "Check your lineup: a change was not confirmed", "\n".join(lines) + "\n"


def pushed(service: Any, rid: str) -> dict[str, Any]:
    now = service.clock().isoformat()
    row = _change(service.data_dir, service.nba_day(), rid, pushed_at=now)
    return {"id": rid, "state": row["state"]}


# --------------------------------------------------------------------------- the page
def steps(service: Any, league: str, rid: str, day: date | None = None) -> dict[str, Any]:
    """The steps of fix ``rid``, in the form ``lineup/steps`` serves (#170), built again from the
    page the run has just posted. One no longer needed has no step, which the run logs."""
    today = service.nba_day()
    out = {**ar.no_steps(service, league, today), "fix": rid}
    word = mode(service.data_dir)
    try:
        if league != service.private_league() or not _ID.match(rid):
            raise ap.Refusal("no such lineup fix today", 404)
        if word == OFF:
            raise ap.Refusal("the lineup fixes are off (executor.json private.lineup)")
        if out["stop"]:
            raise ap.Refusal("STOP is on (data/autopilot/STOP)")
        if day is not None and day != today:
            raise ap.Refusal("a lineup fix is for today's page only")
        row = _find(read_day(service.data_dir, today), rid)
        if row["mode"] != word or row["state"] != OPEN:
            raise ap.Refusal("this lineup fix is not to run now")
        t = ar.table(service, league)
        fixes = found(service, t)
    except ap.Refusal as no:
        return {**out, "reason": no.reason}
    out |= {"mode": "live" if word == ON else "dry_run", "tips": t.tips is not None}
    out |= {"live": {"ok": True, "reason": None} if word == ON else None}
    read = (t.day or {}).get("yahoo")
    if read is None:
        return {**out, "reason": "Yahoo's lineup for the day is not read"}
    held = (t.lineup.get("held") or {}).get("slots") or []
    out |= {
        "open": True,
        "read": {"at": read["read_at"], "page": read["page"]},
        # The IL's own slots too: the page's check counts whether one is open.
        "slots": [*t.lineup["slots"], *(x["slot"] for x in held)],
        "yahoo": {str(k): slot for k, slot in t.yahoo.items()},
    }
    x = next((x for x in fixes if x["key"] == row["key"]), None)
    if x is None:
        return {**out, "reason": closed(service, t) or "no longer needed"}
    if x["kind"] == ob.CLEARED and word == ON:
        # A held player's return is the executor's own kind of step: it needs an open bench row.
        s = x["steps"][0]
        status = (t.players.get(str(s["player"])) or {}).get("status")
        back = {"player": s["player"], "slot": s["from_slot"], "status": status, "tip": s["tip"]}
        return {**out, "returns": [back]}
    return {**out, "steps": x["steps"], "target": ar.target_of(t, x["steps"])}


# --------------------------------------------------------------------------- the log
def log_lineup(service: Any, league: str, run: auto.LineupRun) -> dict[str, Any]:
    """The page run of a fix, by the id in its ``slate``. One of today's fixes is always taken,
    STOP or not: the record is what stops a second one."""
    if league != service.private_league():
        raise HTTPException(409, "a lineup fix is the private league's only")
    try:
        _find(read_day(service.data_dir, service.nba_day()), run.slate or "")
    except ap.Refusal as no:
        raise HTTPException(409, no.reason) from no
    return ar._append(service, league, run, auto.LINEUP)


def _runs(service: Any, league: str, today: date) -> dict[str, list[dict[str, Any]]]:
    out: dict[str, list[dict[str, Any]]] = {}
    for d, x in auto.lineup_runs(service.data_dir, league):
        if d == today and x.get("trigger") == TRIGGER:
            out.setdefault(str(x.get("slate")), []).append(x)
    return out


def settle(service: Any, rid: str) -> dict[str, Any]:
    """What the run of ``rid`` did, from its logs. A run that clicked nothing leaves the fix open
    for a later pass, :data:`ATTEMPTS` runs in all."""
    today, league = service.nba_day(), service.private_league()
    row = _find(read_day(service.data_dir, today), rid)
    if row["state"] != OPEN or league is None:
        return {"id": rid, "state": row["state"]}
    runs = _runs(service, league, today).get(rid, [])
    over = _became(row, runs, service.lineup(league, None, None)["players"])
    _change(service.data_dir, today, rid, **over)
    return {"id": rid, "state": over["state"]}


def _became(
    row: Mapping[str, Any],
    runs: Sequence[Mapping[str, Any]],
    names: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    """What became of an open fix by its logs since its page was last handed out."""
    runs = runs[row["logs"] :]
    last = runs[-1] if runs else None
    done = next((r for r in runs if r["outcome"] == "set"), None)
    bad = next((r for r in runs if r["outcome"] == "failed"), None)
    ran = done or bad
    if ran is not None:
        state = SET if done is not None else FAILED
    elif last is not None and last["outcome"] == "would_set":
        state = WATCHED
    elif last is not None and last["outcome"] == "nothing_to_do":
        state = GONE
    else:
        state = LEFT if row["tried"] >= ATTEMPTS and last is not None else OPEN
    moves = [_moved(s, names) for s in (ran or {}).get("steps") or () if s["outcome"] == "set"]
    return {"state": state, "moves": moves, "reason": ar._why(ran or last or {})}


def _moved(s: Mapping[str, Any], names: Mapping[str, Mapping[str, Any]]) -> str:
    for_ = f" for {ob._who(names, s['with'], False)}" if s.get("with") is not None else ""
    return f"{ob._who(names, s['player'], False)} from {s['from_slot']} to {s['to_slot']}{for_}"
