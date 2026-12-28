"""Whether ESPN's three inputs are fresh (#551): the injury report, the box scores and the NBA
schedule. A refresh that cannot read one goes on with the copy it has, so a source that stops
answering is seen only here: the daily routine asks after its refreshes and fails its ``inputs``
step on a stale one (docs/AUTOPILOT.md §3).

Stale is:

* the injury report last read more than :data:`MAX_AGE` ago, or never;
* a day of the season with games that ended more than :data:`MAX_AGE` ago (US Eastern) with no
  box-score file. The schedule's copy says whether the day had games; a day it has no copy of
  counts as one, since the box scores keep a file for a day without games too;
* a day of the next :data:`DAYS_AHEAD` whose schedule copy is older than :data:`MAX_AGE`, or
  that has none.

Reads files only; nothing here asks ESPN.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from ..sources import schedule as nba_schedule
from . import season_flags
from . import season_week as sw

MAX_AGE = timedelta(hours=24)
#: The schedule's days checked, today the first.
DAYS_AHEAD = 7
INJURIES, BOX_SCORES, SCHEDULE = "injury report", "box scores", "NBA schedule"
#: What each input's last read raised, by the day it was for (the injury report's under "").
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


def injuries(data_dir: Path, now: datetime, errors: Errors) -> dict[str, Any]:
    read_at = season_flags.injuries_read_at(data_dir)
    words = None
    if read_at is None:
        words = "never read"
    elif now - read_at > MAX_AGE:
        words = f"{age(now - read_at)} old"
    return _row(
        INJURIES,
        words,
        _last(errors, INJURIES, [""]) if words else None,
        read_at=read_at.isoformat() if read_at else None,
    )


def box_scores(
    cache_dir: Path, schedule_dir: Path, days: Sequence[date], now: datetime, errors: Errors
) -> dict[str, Any]:
    """The box scores over ``days`` of the season."""
    missing = []
    for day in days:
        ended = datetime.combine(day + timedelta(days=1), time(), sw.NBA_TZ)
        if now - ended <= MAX_AGE or (cache_dir / f"{day.isoformat()}.json").exists():
            continue
        copy = nba_schedule.load_day(day, schedule_dir)
        if copy is None or copy[1]:
            missing.append(day.isoformat())
    words = None
    if missing:
        words = f"missing for {len(missing)} game day{'s' * (len(missing) != 1)}"
        words += f", the first {missing[0]}"
    error = _last(errors, BOX_SCORES, missing) if missing else None
    return _row(BOX_SCORES, words, error, days=missing)


def schedule(
    schedule_dir: Path, days: Sequence[date], now: datetime, errors: Errors
) -> dict[str, Any]:
    """The schedule's copies of ``days``, the next ones."""
    old: list[str] = []
    ages: list[timedelta] = []
    for day in days:
        copy = nba_schedule.load_day(day, schedule_dir)
        if copy is None:
            old.append(day.isoformat())
        elif now - copy[0] > MAX_AGE:
            old.append(day.isoformat())
            ages.append(now - copy[0])
    words = None
    if old:
        words = f"{age(max(ages))} old" if ages else "without a copy"
        words += f" for {len(old)} of the next {len(days)} days"
    return _row(SCHEDULE, words, _last(errors, SCHEDULE, old) if old else None, days=old)


def payload(
    data_dir: Path,
    box_dir: Path,
    schedule_dir: Path,
    played: Sequence[date],
    ahead: Sequence[date],
    now: datetime,
    errors: Errors,
) -> dict[str, Any]:
    """The three inputs, each with whether it is stale and, when it is, a line naming it, its
    age and its last error; ``stale`` when any is."""
    rows = [
        injuries(data_dir, now, errors),
        box_scores(box_dir, schedule_dir, played, now, errors),
        schedule(schedule_dir, ahead, now, errors),
    ]
    return {
        "checked_at": now.isoformat(timespec="seconds"),
        "stale": any(r["stale"] for r in rows),
        "inputs": rows,
    }
