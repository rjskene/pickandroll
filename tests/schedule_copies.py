"""Saved copies of the NBA schedule for the tests (#556): the season's two fixture days, in
turn or alone, written where a refresh reads them."""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from datetime import date, timedelta
from pathlib import Path

from pickandroll.sources import schedule

FIXTURES = Path(__file__).parent / "fixtures" / "season"
FIRST, LAST = date(2026, 10, 19), date(2027, 4, 11)
READ_AT = "2026-10-19T12:00:00+00:00"


def fixture_teams(day: date) -> list[str]:
    """The teams of a fixture scoreboard, in Yahoo's abbreviations."""
    events = json.loads((FIXTURES / f"espn_{day:%Y%m%d}.json").read_text())["events"]
    codes = {c["team"]["abbreviation"] for e in events for c in e["competitions"][0]["competitors"]}
    return sorted(schedule.ESPN_TO_YAHOO.get(c, c) for c in codes)


def write_copy(
    folder: Path, day: date, teams: Iterable[str], tips: Mapping[str, str] | None = None
) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{day.isoformat()}.json"
    path.write_text(
        json.dumps({"fetched_at": READ_AT, "teams": sorted(teams), "tips": dict(tips or {})})
    )
    return path


def write_season(folder: Path, every_day: bool = False) -> None:
    """A copy of every day of the season: the two fixture days as they are; the others without
    games, or with ``every_day`` the fixture days' teams in turn."""
    real = {d: fixture_teams(d) for d in (date(2026, 10, 21), date(2026, 10, 22))}
    for n in range((LAST - FIRST).days + 1):
        day = FIRST + timedelta(n)
        turn = real[date(2026, 10, 21 + int(f"{day:%Y%m%d}") % 2)] if every_day else []
        write_copy(folder, day, real.get(day, turn))
