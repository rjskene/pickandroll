"""Hashtag Basketball's advanced NBA schedule grid: which teams play on each day, the daily check
of the saved schedule (#556, ``api.season_schedule``).

A page shows one week, a column a day: the week's own days and, on most pages, the next Monday
and Tuesday (``Mon: W12``). Each team's row names its opponent on a day it plays. The page has no
tip-off times. The All-Star page covers two weeks and leaves out the days without games, so a
column's date is read from the page's dates and the column's weekday, never by counting columns.

The page opened by its address is the current week's. Another week is served to the page's own
week selector, a form post of the page's hidden fields: :func:`read_days` makes one when the
days asked run past the first page, and never more than :data:`MAX_PAGES` requests.
"""

from __future__ import annotations

import re
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol

from .yahoo.html import Node, parse

GRID_URL = "https://hashtagbasketball.com/advanced-nba-schedule-grid"
#: The current week and the next: seven days never need a third.
MAX_PAGES = 2
#: The page's abbreviations that differ from Yahoo's.
TO_YAHOO = {"GS": "GSW", "NO": "NOP", "NY": "NYK", "PHO": "PHX", "SA": "SAS"}
#: The thirty teams, in Yahoo's abbreviations: a page without exactly these is not read.
TEAMS = frozenset(
    [
        "ATL",
        "BKN",
        "BOS",
        "CHA",
        "CHI",
        "CLE",
        "DAL",
        "DEN",
        "DET",
        "GSW",
        "HOU",
        "IND",
        "LAC",
        "LAL",
        "MEM",
        "MIA",
        "MIL",
        "MIN",
        "NOP",
        "NYK",
        "OKC",
        "ORL",
        "PHI",
        "PHX",
        "POR",
        "SAC",
        "SAS",
        "TOR",
        "UTA",
        "WAS",
    ]
)
_RANGE = re.compile(r"(\d{1,2} [A-Z][a-z]+ \d{4}) - [A-Z][a-z]+ (\d{1,2} [A-Z][a-z]+ \d{4})")
#: The date some columns carry beside their weekday: ``Thu (Feb 25)``.
_HINT = re.compile(r"\(([A-Z][a-z]{2}) (\d{1,2})\)")
_DAY = timedelta(days=1)


class GridError(ValueError):
    """The page is not the grid as we know it, or lacks a day asked."""


class Fetch(Protocol):
    def __call__(self, url: str, form: Mapping[str, str] | None = None) -> str: ...


@dataclass(frozen=True)
class Page:
    #: The teams playing on each day the page covers, in Yahoo's abbreviations; None for a day of
    #: its dates that it has no column for.
    days: Mapping[date, frozenset[str] | None]
    #: The week selector's form for the week after it; None on the last.
    next_week: Mapping[str, str] | None


def _code(text: str) -> str:
    return TO_YAHOO.get(text, text)


def _dates(labels: list[str], start: date, end: date) -> list[date]:
    """Each column's date: the next day after the last column's with its weekday, inside the
    page's dates; past them for the next week's columns (``Mon: W12``)."""
    out: list[date] = []
    last = start - _DAY
    for label in labels:
        ahead = ": W" in label
        day = max(last, end) + _DAY if ahead else last + _DAY
        while f"{day:%a}" != label[:3]:
            day += _DAY
            if day > end + 7 * _DAY:
                raise GridError(f"no date for the column {label!r}")
        if not ahead and day > end:
            raise GridError(f"the column {label!r} falls outside the page's dates")
        hint = _HINT.search(label)
        if hint is not None and (f"{day:%b}", str(day.day)) != hint.groups():
            raise GridError(f"the column {label!r} reads as {day}")
        out.append(day)
        last = day
    return out


def _next_week(root: Node) -> dict[str, str] | None:
    """The form the page posts when its week selector is set to the week after the one shown."""
    for select in root.find_all("select", attr="name"):
        options = list(select.find_all("option"))
        shown = next((i for i, o in enumerate(options) if "selected" in o.attrs), None)
        if shown is None or not any(re.match(r"W\d+:", o.text()) for o in options):
            continue
        if shown + 1 >= len(options):
            return None
        name = select.attrs["name"]
        hidden = root.find_all("input", attr="name", pred=lambda n: n.get("type") == "hidden")
        form = {n.attrs["name"]: n.get("value") or "" for n in hidden}
        value = options[shown + 1].get("value") or ""
        return {**form, "__EVENTTARGET": name, "__EVENTARGUMENT": "", name: value}
    return None


def parse_grid(html: str) -> Page:
    """The grid's days, or :class:`GridError` for a page that does not add up: no dates, a row of
    another length, not the thirty teams, or a game only one of its two teams lists."""
    root = parse(html)
    shown = _RANGE.search(root.text())
    if shown is None:
        raise GridError("no dates on the page")
    try:
        start, end = (
            datetime.strptime(x, "%d %B %Y").replace(tzinfo=UTC).date() for x in shown.groups()
        )
    except ValueError as exc:
        raise GridError(f"the page's dates do not read: {exc}") from exc
    if not start <= end <= start + 20 * _DAY:
        raise GridError(f"the page's dates do not read: {start} to {end}")
    table = root.find("table", pred=lambda n: "GridView" in (n.get("id") or ""))
    if table is None:
        raise GridError("no schedule table on the page")
    rows = [
        [c for c in tr.children if isinstance(c, Node) and c.tag in ("td", "th")]
        for tr in table.find_all("tr")
    ]
    labels = [c.text() for c in rows[0]] if rows else []
    if labels[:2] != ["Team", "Games"] or len(labels) < 3:
        raise GridError(f"the table's columns are {labels[:3]}")
    dates = _dates(labels[2:], start, end)
    games: dict[tuple[date, str], str] = {}
    teams: set[str] = set()
    for cells in rows[1:]:
        spans = [s.text() for s in cells[0].find_all("span")] if cells else []
        code = _code(spans[-1] if spans else cells[0].text() if cells else "")
        # The games-a-day line and the header repeated down the table.
        if code in ("GP", "Team"):
            continue
        if len(cells) != len(labels):
            raise GridError(f"the row of {code!r} has {len(cells)} cells of {len(labels)}")
        teams.add(code)
        for day, cell in zip(dates, cells[2:], strict=True):
            opponent = cell.text().lstrip("@").strip()
            if opponent:
                games[day, code] = _code(opponent)
    if teams != TEAMS:
        odd = sorted(teams ^ TEAMS)
        raise GridError(f"the table's teams are not the thirty: {', '.join(odd[:5])}")
    for (day, team), opponent in games.items():
        if games.get((day, opponent)) != team:
            raise GridError(f"{team}'s game on {day} is not on {opponent}'s row")
    days: dict[date, frozenset[str] | None] = {
        start + n * _DAY: None for n in range((end - start).days + 1)
    }
    days |= {d: frozenset(t for day, t in games if day == d) for d in dates}
    return Page(days, _next_week(root))


def _read(n: int, fetch: Fetch, *form: Mapping[str, str]) -> Page:
    """The ``n``-th request's page; whatever fails in it names the request."""
    try:
        return parse_grid(fetch(GRID_URL, *form))
    except Exception as exc:
        raise GridError(f"request {n}: {exc}") from exc


def read_days(days: Collection[date], fetch: Fetch) -> dict[date, frozenset[str] | None]:
    """The teams playing on each of ``days`` (None: the page covers the day with no column), from
    the current week's page (request 1) and, when they run past it, the next week's (request 2).
    Raises :class:`GridError` when a request is refused or its page does not parse, naming which,
    and when a day is on neither."""
    page = _read(1, fetch)
    got = dict(page.days)
    for n in range(2, MAX_PAGES + 1):
        if all(d in got for d in days) or page.next_week is None:
            break
        page = _read(n, fetch, page.next_week)
        got |= page.days
    lacks = sorted(d for d in days if d not in got)
    if lacks:
        raise GridError(f"the page lacks {lacks[0]}")
    return {d: got[d] for d in days}
