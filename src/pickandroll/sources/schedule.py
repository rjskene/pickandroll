"""The NBA schedule by date, as saved under ``<cache>/<YYYY-MM-DD>.json``: the teams playing and
each one's tip-off (``tips``, UTC), in Yahoo's abbreviations, the ones the league pages and the
player pool use.

The copies were read from ESPN's public scoreboard, to the season's end. Nothing reads them from
there any more (#556): once a day ``api.season_schedule`` checks the next days' teams against
Hashtag Basketball's grid and corrects a copy that differs. That grid has no tip-off times, so a
team a correction adds to a day has none (:func:`without_tip`), and a copy written before the
tip-offs were kept has none at all (:func:`load_tips`).

ESPN's scoreboard address and names stay here for the box scores (``sources.boxscores``).
"""

from __future__ import annotations

import json
from collections.abc import Collection, Iterable
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

SCOREBOARD = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={day}"
#: ESPN's abbreviations that differ from Yahoo's.
ESPN_TO_YAHOO = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "SA": "SAS", "UTAH": "UTA", "WSH": "WAS"}
#: Games that will not be played on their date.
NOT_PLAYED = {"STATUS_POSTPONED", "STATUS_CANCELED", "STATUS_SUSPENDED"}
#: How old a private league's schedule part may be before a snapshot takes the copies again.
MAX_AGE = timedelta(hours=12)


def scoreboard_url(day: date) -> str:
    return SCOREBOARD.format(day=day.strftime("%Y%m%d"))


def _path(day: date, cache_dir: Path) -> Path:
    return cache_dir / f"{day.isoformat()}.json"


def load_tips(day: date, cache_dir: Path) -> dict[str, str] | None:
    """Each team's tip-off in ``day``'s copy, None when it has no copy or a copy written before
    the tip-offs were kept."""
    cached = _read(_path(day, cache_dir))
    tips = cached.get("tips") if cached is not None else None
    return dict(tips) if isinstance(tips, dict) else None


def load_teams(day: date, cache_dir: Path) -> list[str] | None:
    """The teams ``day``'s copy says play; None without a readable copy."""
    cached = _read(_path(day, cache_dir))
    teams = cached.get("teams") if cached is not None else None
    return list(teams) if isinstance(teams, list) else None


def without_tip(day: date, cache_dir: Path) -> frozenset[str]:
    """The teams playing on ``day`` whose tip-off its copy does not know: those a correction
    added (#556). Empty when the copy keeps no tip-offs at all, which :func:`load_tips` says."""
    tips = load_tips(day, cache_dir)
    if tips is None:
        return frozenset()
    return frozenset(load_teams(day, cache_dir) or ()) - set(tips)


def saved_days(days: Iterable[date], cache_dir: Path) -> dict[str, list[str]]:
    """``{"YYYY-MM-DD": [teams playing]}`` for the ``days`` with a copy; a date without one is
    left out (the season's games count then says the schedule does not cover it)."""
    found = ((d, load_teams(d, cache_dir)) for d in days)
    return {d.isoformat(): teams for d, teams in found if teams is not None}


def correct(day: date, teams: Collection[str], cache_dir: Path, now: datetime) -> None:
    """Write ``teams`` as those playing on ``day``. A team that still plays keeps its tip-off, one
    that no longer does loses it, and one added has none."""
    path = _path(day, cache_dir)
    body = _read(path) or {"fetched_at": now.isoformat()}
    body |= {"teams": sorted(teams), "corrected_at": now.isoformat()}
    if isinstance(body.get("tips"), dict):
        body["tips"] = {k: v for k, v in body["tips"].items() if k in teams}
    cache_dir.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body))
    tmp.replace(path)


def _read(path: Path) -> dict[str, Any] | None:
    try:
        body = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return body if isinstance(body, dict) else None
