"""The daily check of the saved NBA schedule (#556): the teams playing on each of the next seven
days, compared with Hashtag Basketball's grid (``sources.hashtag``).

The first refresh of an NBA day (US Eastern) makes the check, whatever comes of it: at most one a
day, so a site that refuses is asked again only tomorrow. What it found is kept in
``data/leagues/_shared/season/schedule_check.json``: the day and time of the last try, its
``error`` (None when it worked; it names the request that failed), how many ``requests`` it made,
when the last good check was made (``checked_at``) and what that
one changed (``changes``).

* The same teams: the copy and its tip-offs stand.
* Other teams: the copy takes the grid's (``sources.schedule.correct``), and the daily's ``inputs``
  step names the day and the teams (``season_inputs``).
* A page that does not parse, lacks a day, or changes more than :data:`MAX_TEAMS` teams at once
  changes nothing: a failed check.
"""

from __future__ import annotations

import json
from collections.abc import Collection, Mapping, Sequence
from datetime import date, datetime
from pathlib import Path
from typing import Any

from ..sources import hashtag
from ..sources import schedule as nba_schedule
from . import leagues

CHECK_FILE = "schedule_check.json"
#: The most teams one check may change, over all its days: three games. A postponed or a moved game
#: is two teams; more than this at once is more likely the page than the NBA.
MAX_TEAMS = 6


def path_of(data_dir: Path) -> Path:
    return data_dir / leagues.LEAGUES_DIR / leagues.SHARED / "season" / CHECK_FILE


def record(data_dir: Path) -> dict[str, Any]:
    """The last check as kept; empty when none was made."""
    try:
        body = json.loads(path_of(data_dir).read_text())
    except (OSError, ValueError):
        return {}
    return body if isinstance(body, dict) else {}


def due(data_dir: Path, today: date) -> bool:
    """Whether no check was tried yet on ``today``."""
    return record(data_dir).get("day") != today.isoformat()


def differences(
    seen: Mapping[date, Collection[str] | None], schedule_dir: Path
) -> list[dict[str, Any]]:
    """The days whose copy names other teams than ``seen``, each ``{day, added, dropped, copy}``
    (``copy`` false for a day that had none: all its teams are added). Raises
    ``hashtag.GridError`` for a day the grid leaves out that our copy has games on, and when more
    than :data:`MAX_TEAMS` teams change."""
    out = []
    for day, teams in sorted(seen.items()):
        kept = nba_schedule.load_teams(day, schedule_dir)
        if teams is None:
            if kept:
                raise hashtag.GridError(f"the page has no column for {day}")
            teams = ()
        if kept is not None and set(kept) == set(teams):
            continue
        out.append(
            {
                "day": day.isoformat(),
                "added": sorted(set(teams) - set(kept or ())),
                "dropped": sorted(set(kept or ()) - set(teams)),
                "copy": kept is not None,
            }
        )
    changed = {t for c in out if c["copy"] for t in (*c["added"], *c["dropped"])}
    if len(changed) > MAX_TEAMS:
        raise hashtag.GridError(f"{len(changed)} teams changed at once: nothing taken")
    return out


def check(
    data_dir: Path,
    schedule_dir: Path,
    days: Sequence[date],
    fetch: hashtag.Fetch,
    now: datetime,
    today: date,
) -> dict[str, Any]:
    """Check ``days`` now, correct the copies that differ and keep what came of it. A failure of
    any kind changes no copy and never stops the refresh that asked."""
    body = {**record(data_dir), "day": today.isoformat(), "at": now.isoformat(), "error": None}
    body["requests"] = 0

    def counted(url: str, *form: Mapping[str, str]) -> str:
        body["requests"] += 1
        return fetch(url, *form)

    try:
        seen = hashtag.read_days(days, counted)
        changes = differences(seen, schedule_dir)
        for c in changes:
            day = date.fromisoformat(c["day"])
            nba_schedule.correct(day, seen[day] or (), schedule_dir, now)
        body |= {"checked_at": now.isoformat(), "changes": changes}
    except Exception as exc:  # noqa: BLE001 - the copies stand; the daily's inputs step says so
        body["error"] = f"{type(exc).__name__}: {exc}"
    path = path_of(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body))
    tmp.replace(path)
    return body


def changes_text(changes: Sequence[Mapping[str, Any]]) -> str | None:
    """What a check changed, for the daily's report: ``2027-01-05 adds BOS, NYK (no tip-off) and
    drops LAL, MIA``; None for nothing."""
    out = []
    for c in changes:
        parts = [f"adds {', '.join(c['added'])} (no tip-off)"] if c["added"] else []
        parts += [f"drops {', '.join(c['dropped'])}"] if c["dropped"] else []
        out.append(f"{c['day']} {' and '.join(parts) or 'had no copy: no games'}")
    return "; ".join(out) or None
