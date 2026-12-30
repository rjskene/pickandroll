"""The private league's approvals (#565, docs/AUTOPILOT.md section 3): a request names one
transaction, the user approves or skips it, and only an approved one is ever clicked.

A request is a cleared player's comeback: the player, the held slot and the status they were read
with, and up to :data:`OPTIONS` drops, the model's first. Each drop is a transaction of its own
with its own one-time code, so an Approve can never be read as another drop's. A request ends at
the player's tip-off.

``open`` → ``approved`` or ``skipped`` by the user's answer, ``expired`` at its end, ``changed``
when the roster no longer matches it; ``approved`` → ``done``, ``failed``, ``changed`` or
``expired``. Every state but the first two is final: a request answered once is never answered
again, and the same comeback is asked for again that day only when the roster changed.

This module holds the store and the refusals. It reads no page and clicks nothing. The day file
``data/autopilot/approvals/<date>.json`` holds the codes: it is never logged, reported or pushed.

The knob is ``private.approve`` in ``data/autopilot/executor.json``, read at request time: off
unless the file says ``on``."""

from __future__ import annotations

import hmac
import json
import os
import secrets
import threading
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from .season_knobs import autopilot_dir
from .season_queue import SETTINGS

KNOB = "private"
DIR = "approvals"
RUN = "run"
OPEN, APPROVED, SKIPPED, EXPIRED = "open", "approved", "skipped", "expired"
CHANGED, DONE, FAILED = "changed", "done", "failed"
LIVE = frozenset({OPEN, APPROVED})
APPROVE, SKIP = "approve", "skip"
#: The model's drop and the next two.
OPTIONS = 3
#: The one reminder goes out this long before the end, or at the first check after that. The
#: checks run every five minutes, so it is never later than half an hour before.
REMIND_LEAD = timedelta(minutes=35)
#: How many runs an approved request gets before it fails: a page that does not load, or a move
#: Yahoo refuses after the drop landed, is tried again on the next minute.
ATTEMPTS = 5
ASKED, REMINDER, PARTIAL, RESULT = "asked", "reminder", "partial", "result"
_lock = threading.Lock()


class Answer(BaseModel):
    """What the approval page posts. The code is in the body, never in a URL a log would keep."""

    model_config = ConfigDict(extra="forbid")
    answer: Literal["approve", "skip"]
    code: str = Field(min_length=1, max_length=64)


class PushRun(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stage: Literal["asked", "reminder", "partial", "result"]


class Refusal(Exception):
    """Why an answer or a run was refused, in words the user reads. ``code`` is the HTTP answer."""

    def __init__(self, reason: str, code: int = 409) -> None:
        super().__init__(reason)
        self.reason, self.code = reason, code


@dataclass(frozen=True)
class Now:
    """What the roster shows now about a request's player: ``slot`` (None: not on the roster) and
    ``status`` as last read, and the ``active`` players who can still be dropped."""

    slot: str | None
    status: str | None
    active: Collection[int]


def approve_on(data_dir: Path) -> bool:
    """Whether approvals are on: only when ``private.approve`` says ``on``. A file that does not
    read is off."""
    try:
        body = json.loads((autopilot_dir(data_dir) / SETTINGS).read_text())
    except (OSError, ValueError):
        return False
    raw = body.get(KNOB) if isinstance(body, dict) else None
    return isinstance(raw, dict) and raw.get("approve") == "on"


# --------------------------------------------------------------------------- the day file
def day_path(data_dir: Path, day: date) -> Path:
    return autopilot_dir(data_dir) / DIR / f"{day.isoformat()}.json"


def read_day(data_dir: Path, day: date) -> list[dict[str, Any]]:
    """The day's requests, oldest first. A file that exists and does not read raises: a request
    already answered must never look new."""
    path = day_path(data_dir, day)
    try:
        raw = path.read_text()
    except FileNotFoundError:
        return []
    try:
        found = json.loads(raw)["requests"]
    except (ValueError, KeyError, TypeError) as exc:
        raise Refusal("the day's approvals do not read: nothing is asked or clicked", 500) from exc
    if not isinstance(found, list):
        raise Refusal("the day's approvals do not read: nothing is asked or clicked", 500)
    return found


def _write(data_dir: Path, day: date, requests: Sequence[Mapping[str, Any]]) -> None:
    path = day_path(data_dir, day)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        f.write(json.dumps({"date": day.isoformat(), "requests": list(requests)}, indent=1) + "\n")
    os.replace(tmp, path)
    _mark(data_dir, any(r["state"] == APPROVED for r in requests))


def run_path(data_dir: Path) -> Path:
    """The file that exists while an approved request waits for its run: the timer's unit starts
    only when it does (``ops/vm/pickandroll-routine@approve.service``). It says nothing else."""
    return autopilot_dir(data_dir) / DIR / RUN


def _mark(data_dir: Path, waiting: bool) -> None:
    path = run_path(data_dir)
    if waiting:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    else:
        path.unlink(missing_ok=True)


def _find(requests: Sequence[dict[str, Any]], rid: str) -> dict[str, Any]:
    for r in requests:
        if r["id"] == rid:
            return r
    raise Refusal("no such request today", 404)


def _close(r: dict[str, Any], state: str, now: datetime, reason: str | None = None) -> None:
    r.update(state=state, closed_at=now.isoformat(), reason=reason)


def find(data_dir: Path, day: date, rid: str) -> dict[str, Any]:
    return _find(read_day(data_dir, day), rid)


def idle(data_dir: Path) -> None:
    """No run waits: approvals are off, or there is no private league."""
    _mark(data_dir, False)


# --------------------------------------------------------------------------- asking
def ask(
    data_dir: Path,
    day: date,
    now: datetime,
    *,
    league: str,
    player: int,
    slot: str,
    status: str | None,
    drops: Sequence[int],
    ends: datetime,
    made: bool = False,
    names: Mapping[int, Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """The request for ``player``'s comeback, made when there is none that says the same: None
    when it was made before (open, answered or ended) or when its time is up. The same means the
    slot, the status and the model's drop among the choices, so near ties that change places ask
    nothing new. An open one that says something else is closed as changed first, so one request
    at most is open for a player, and one closed as changed may be asked again (a status that
    came and went). An approved one is never replaced under the run that follows it.

    One drop a day at most is asked for a comeback: with ``made`` (a drop of an earlier request is
    on the log as made, or its answer was never read) nothing is asked again, whatever became of
    that request, since a roster read before the drop would name somebody else. ``names`` are the
    players as the pushes and the page call them, kept because a dropped one leaves the roster."""
    drops = list(dict.fromkeys(drops))[:OPTIONS]
    if not drops or player in drops or now >= ends:
        return None
    with _lock:
        requests = read_day(data_dir, day)
        mine = [r for r in requests if r["league"] == league and r["player"] == player]
        if made or any(r["partial"] for r in mine):
            return None
        for r in mine:
            if r["state"] == APPROVED:
                return None
            same = r["slot"] == slot and r["status"] == status and drops[0] in _drops(r)
            if same and r["state"] != CHANGED:
                return None
        for r in mine:
            if r["state"] == OPEN:
                _close(r, CHANGED, now, "a newer request replaced it")
        made = {
            "id": secrets.token_hex(4),
            "league": league,
            "player": player,
            "slot": slot,
            "status": status,
            "options": [{"drop": d, "code": secrets.token_urlsafe(16)} for d in drops],
            "skip": secrets.token_urlsafe(16),
            "asked_at": now.isoformat(),
            "ends_at": ends.isoformat(),
            "state": OPEN,
            "drop": None,
            "answered_at": None,
            "closed_at": None,
            "reason": None,
            "attempts": 0,
            "partial": None,
            "names": {str(k): dict(v) for k, v in (names or {}).items()},
            "pushed": {},
        }
        _write(data_dir, day, [*requests, made])
    return made


def _drops(r: Mapping[str, Any]) -> list[int]:
    return [o["drop"] for o in r["options"]]


def ended(r: Mapping[str, Any], now: datetime) -> bool:
    return now >= datetime.fromisoformat(r["ends_at"])


def problem(r: Mapping[str, Any], drop: int | None, seen: Now) -> str | None:
    """What changed since ``r`` was asked, None when it still holds for ``drop`` (None: for any of
    its drops): the player still in the slot and with the status it names, the drop still there."""
    if seen.slot is None:
        return "the player is no longer on your roster"
    if seen.slot != r["slot"]:
        return f"the player is no longer on {r['slot']}"
    if seen.status != r["status"]:
        return f"the player's status is now {seen.status or 'healthy'}"
    if drop is not None and drop not in seen.active:
        return "the player to drop has moved, is protected or has a game that began"
    return None


# --------------------------------------------------------------------------- answering
def answer(
    data_dir: Path,
    day: date,
    now: datetime,
    rid: str,
    word: str,
    code: str,
    seen: Now,
    stop: bool,
) -> dict[str, Any]:
    """The user's Approve or Skip on request ``rid``, taken once. Refused, with nothing approved:
    approvals off, STOP (an Approve), an unknown request, one answered or ended before, a code
    that is not its own, and one whose roster changed, which closes it."""
    if not approve_on(data_dir):
        raise Refusal("approvals are off")
    if word not in (APPROVE, SKIP):
        raise Refusal("an answer is approve or skip", 422)
    with _lock:
        requests = read_day(data_dir, day)
        r = _find(requests, rid)
        # The code first: without it a caller learns nothing about the request.
        drop = None
        if word == SKIP:
            known = _same(code, r["skip"])
        else:
            drop = next((o["drop"] for o in r["options"] if _same(code, o["code"])), None)
            known = drop is not None
        if not known:
            raise Refusal("the code does not fit this request", 403)
        if r["state"] != OPEN:
            raise Refusal(f"this request is closed: {r['state']}")
        if ended(r, now):
            _close(r, EXPIRED, now)
            _write(data_dir, day, requests)
            raise Refusal("this request has ended: the game has begun")
        if word == APPROVE:
            if stop:
                raise Refusal("STOP is on (data/autopilot/STOP): nothing is clicked")
            why = problem(r, drop, seen)
            if why is not None:
                _close(r, CHANGED, now, why)
                _write(data_dir, day, requests)
                raise Refusal(f"nothing was approved: {why}")
            r.update(state=APPROVED, drop=drop, answered_at=now.isoformat())
        else:
            r["answered_at"] = now.isoformat()
            _close(r, SKIPPED, now)
        _write(data_dir, day, requests)
    return r


def _same(given: str, own: str) -> bool:
    return hmac.compare_digest(given.encode(), own.encode())


# --------------------------------------------------------------------------- the run's side
def approved(
    data_dir: Path, day: date, now: datetime, rid: str, league: str, stop: bool
) -> dict[str, Any]:
    """Request ``rid`` when it may be clicked now, else a :class:`Refusal`: the switch on, no
    STOP, this league's, approved, and not past its end. Read again before every click."""
    if not approve_on(data_dir):
        raise Refusal("approvals are off")
    if stop:
        raise Refusal("STOP is on (data/autopilot/STOP)")
    r = _find(read_day(data_dir, day), rid)
    if r["league"] != league:
        raise Refusal("no such request today", 404)
    if r["state"] != APPROVED:
        raise Refusal(f"this request is not approved: {r['state']}")
    if ended(r, now):
        raise Refusal("this request has ended: the game has begun")
    return r


def finish(
    data_dir: Path, day: date, now: datetime, rid: str, state: str, reason: str | None = None
) -> dict[str, Any]:
    """An approved request's end: ``done``, ``failed``, ``changed`` or ``expired``."""
    if state not in (DONE, FAILED, CHANGED, EXPIRED):
        raise ValueError(f"{state} does not end a request")
    with _lock:
        requests = read_day(data_dir, day)
        r = _find(requests, rid)
        if r["state"] != APPROVED:
            raise Refusal(f"this request is not approved: {r['state']}")
        _close(r, state, now, reason)
        _write(data_dir, day, requests)
    return r


def attempt(
    data_dir: Path, day: date, now: datetime, rid: str, reason: str, landed: bool
) -> dict[str, Any]:
    """A run of an approved request that did not finish it: it stays approved for the next one,
    and fails at the last (:data:`ATTEMPTS`). ``landed``: the drop is made and the player is not
    back yet, which the user is told at once (``partial``)."""
    with _lock:
        requests = read_day(data_dir, day)
        r = _find(requests, rid)
        if r["state"] != APPROVED:
            raise Refusal(f"this request is not approved: {r['state']}")
        r["attempts"] += 1
        r["reason"] = reason
        if landed:
            r["partial"] = reason
        if r["attempts"] >= ATTEMPTS:
            _close(r, FAILED, now, reason)
        _write(data_dir, day, requests)
    return r


def expire(data_dir: Path, day: date, now: datetime) -> list[dict[str, Any]]:
    """The open and approved requests whose time is up, closed. An unanswered one ends silently;
    an approved one that never finished gets its result pushed (:func:`to_push`). The day's run
    marker is put right even when nothing ended: a day that began anew has none waiting, and one
    approved before the switch went off and on again still waits."""
    with _lock:
        requests = read_day(data_dir, day)
        over = [r for r in requests if r["state"] in LIVE and ended(r, now)]
        for r in over:
            _close(r, EXPIRED, now)
        if over:
            _write(data_dir, day, requests)
        else:
            _mark(data_dir, any(r["state"] == APPROVED for r in requests))
    return over


# --------------------------------------------------------------------------- the pushes
def to_push(requests: Sequence[Mapping[str, Any]], now: datetime) -> list[tuple[str, str]]:
    """The pushes due now, as (request id, stage): an open request once when made (``asked``) and
    once more near its end (``reminder``; one made inside that stretch gets the one push); an
    approved one whose drop landed without the player back (``partial``); and what became of every
    approved request (``result``). An unanswered or skipped one ends without a word."""
    out = []
    for r in requests:
        had, state = r["pushed"], r["state"]
        if state == OPEN and not ended(r, now):
            if ASKED not in had:
                out.append((r["id"], ASKED))
            elif _late(r, now) and REMINDER not in had and not had.get("late"):
                out.append((r["id"], REMINDER))
        elif state == APPROVED and r["partial"] and PARTIAL not in had:
            out.append((r["id"], PARTIAL))
        elif state not in LIVE and r["drop"] is not None and RESULT not in had:
            out.append((r["id"], RESULT))
    return out


def _late(r: Mapping[str, Any], now: datetime) -> bool:
    return now >= datetime.fromisoformat(r["ends_at"]) - REMIND_LEAD


def pushed(data_dir: Path, day: date, now: datetime, rid: str, stage: str) -> dict[str, Any]:
    """A push that went out. ``late`` marks a first push already inside the reminder's stretch."""
    with _lock:
        requests = read_day(data_dir, day)
        r = _find(requests, rid)
        r["pushed"][stage] = now.isoformat()
        if stage == ASKED and _late(r, now):
            r["pushed"]["late"] = True
        _write(data_dir, day, requests)
    return r
