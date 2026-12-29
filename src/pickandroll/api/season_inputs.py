"""Whether three inputs a refresh takes for granted are fresh (#551, #556): the return dates, the
box scores and the NBA schedule. A refresh without one goes on with the copy it has, so a source
that stops answering is seen only here: the daily routine asks after its refreshes and fails its
``inputs`` step on a stale one (docs/AUTOPILOT.md §3).

Stale is:

* the return dates: the newest Basketball Monster weekly export (``season_injuries``) pulled more
  than :data:`MAX_AGE` ago, or none;
* the box scores: a day of the season with games that ended more than :data:`MAX_AGE` ago (US
  Eastern) with no box-score file. The schedule's copy says whether the day had games; a day it
  has no copy of counts as one, since the box scores keep a file for a day without games too;
* the NBA schedule: its last good check against Hashtag Basketball (``season_schedule``) made more
  than :data:`MAX_AGE` ago, or never. What a check of the last :data:`MAX_AGE` changed is told
  too, stale or not, and how many requests the last try made, with its error when it failed.

Reads files only; nothing here asks a site.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ..sources import schedule as nba_schedule
from . import season_injuries, season_schedule
from . import season_week as sw

MAX_AGE = timedelta(hours=24)
#: The schedule's days checked, today the first.
DAYS_AHEAD = 7
RETURNS, BOX_SCORES, SCHEDULE = "return dates", "box scores", "NBA schedule"
#: What the box scores' last read raised, by the day it was for.
Errors = Mapping[str, Mapping[str, str]]
#: An error's text is cut here: the alert has room for the three inputs.
ERROR_CHARS = 60


def short(error: str) -> str:
    """An error without its type and address: ``HTTP 403`` for ``FetchError: https://…: HTTP
    403``."""
    text = re.sub(r"^\w+: ", "", error.strip())
    text = re.sub(r"https?://\S+?:? ", "", text + " ").strip()
    return (text or error.strip())[:ERROR_CHARS]


def age(span: timedelta) -> str:
    hours = int(span.total_seconds() // 3600)
    return f"{hours} hours" if hours < 48 else f"{hours // 24} days"


def _last(errors: Errors, name: str, days: Sequence[str]) -> str | None:
    """The input's last error: a stale day's own first, else any of its reads'."""
    found = errors.get(name) or {}
    text = next((found[d] for d in days if d in found), next(iter(found.values()), None))
    return short(text) if text else None


def _row(name: str, words: str | None, error: str | None, **data: Any) -> dict[str, Any]:
    """An input's answer; ``words`` says what is stale about it, None when nothing is."""
    if words is not None:
        words = f"{name} {words} ({error or 'no error noted'})"
    return {"input": name, "stale": words is not None, "text": words, "error": error, **data}


def returns(data_dir: Path, now: datetime) -> dict[str, Any]:
    path = season_injuries.weekly_path(data_dir)
    if path is None:
        return _row(RETURNS, "missing", "no weekly export", read_at=None)
    read_at = season_injuries.read_at(path)
    old = now - read_at > MAX_AGE
    words = f"{age(now - read_at)} old" if old else None
    return _row(RETURNS, words, path.name if old else None, read_at=read_at.isoformat())


def box_scores(
    cache_dir: Path, schedule_dir: Path, days: Sequence[date], now: datetime, errors: Errors
) -> dict[str, Any]:
    """The box scores over ``days`` of the season."""
    missing = []
    for day in days:
        ended = datetime.combine(day + timedelta(days=1), time(), sw.NBA_TZ)
        if now - ended <= MAX_AGE or (cache_dir / f"{day.isoformat()}.json").exists():
            continue
        teams = nba_schedule.load_teams(day, schedule_dir)
        if teams is None or teams:
            missing.append(day.isoformat())
    words = None
    if missing:
        words = f"missing for {len(missing)} game day{'s' * (len(missing) != 1)}"
        words += f", the first {missing[0]}"
    error = _last(errors, BOX_SCORES, missing) if missing else None
    return _row(BOX_SCORES, words, error, days=missing)


def _tried(kept: Mapping[str, Any], now: datetime, error: str | None = None) -> str | None:
    """The last try inside :data:`MAX_AGE`: ``2 requests``, or ``2 requests, failed (request 2:
    HTTP 403)`` with the ``error`` a stale row does not tell already."""
    try:
        recent = now - datetime.fromisoformat(kept["at"]) <= MAX_AGE
        made = int(kept["requests"])
    except (KeyError, TypeError, ValueError):
        return None
    words = f"{made} request{'s' * (made != 1)}"
    return (words + (f", failed ({error})" if error else "")) if recent else None


def schedule(data_dir: Path, now: datetime) -> dict[str, Any]:
    """The schedule's last good check, and what it changed while it is fresh."""
    kept = season_schedule.record(data_dir)
    error = short(kept["error"]) if kept.get("error") else None
    try:
        checked = datetime.fromisoformat(kept["checked_at"])
    except (KeyError, TypeError, ValueError):
        return _row(
            SCHEDULE, "never checked", error, checked_at=None, changed=None, check=_tried(kept, now)
        )
    old = now - checked > MAX_AGE
    return _row(
        SCHEDULE,
        f"last checked {age(now - checked)} ago" if old else None,
        error if old else None,
        checked_at=checked.isoformat(),
        changed=None if old else season_schedule.changes_text(kept.get("changes") or []),
        check=_tried(kept, now, None if old else error),
    )


def payload(
    data_dir: Path,
    box_dir: Path,
    schedule_dir: Path,
    played: Sequence[date],
    now: datetime,
    errors: Errors,
) -> dict[str, Any]:
    """The three inputs, each with whether it is stale and, when it is, a line naming it, its
    age and its last error; ``stale`` when any is."""
    rows = [
        returns(data_dir, now),
        box_scores(box_dir, schedule_dir, played, now, errors),
        schedule(data_dir, now),
    ]
    return {
        "checked_at": now.isoformat(timespec="seconds"),
        "stale": any(r["stale"] for r in rows),
        "inputs": rows,
    }
