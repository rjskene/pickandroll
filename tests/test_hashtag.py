"""Hashtag Basketball's schedule grid (#556): the page as teams by day, and the second page for
the days past the first. The page here is made up in the real one's shape: thirty teams, a
column a day, the opponent in the cell of a team that plays."""

from __future__ import annotations

import urllib.error
from collections.abc import Mapping
from datetime import date, timedelta

import pytest

from pickandroll.sources import hashtag
from pickandroll.sources.yahoo import public

PAGE_CODE = {v: k for k, v in hashtag.TO_YAHOO.items()}
MON = date(2026, 12, 28)
SELECT = "ctl00$ContentPlaceHolder1$DDLWEEK"
Games = Mapping[date, list[tuple[str, str]]]


def grid(
    start: date,
    end: date,
    games: Games,
    labels: Mapping[date, str] | None = None,
    ahead: tuple[date, ...] | None = None,
    last: bool = False,
    leave_out: str | None = None,
) -> str:
    """A page of ``start`` to ``end``: a column for each day of ``labels`` (default: every day by
    its weekday), then for the days ``ahead`` in the next week (default: its Monday and Tuesday)."""
    days = [start + timedelta(n) for n in range((end - start).days + 1)]
    labels = labels or {d: f"{d:%a}" for d in days}
    ahead = ahead if ahead is not None else (end + timedelta(1), end + timedelta(2))
    columns = [*labels, *ahead]
    heads = [*labels.values(), *(f"{d:%a}: W12" for d in ahead)]
    head = "".join(f"<th>{h}</th>" for h in ["Team", "Games", *heads])
    plays: dict[tuple[date, str], str] = {}
    for d, pairs in games.items():
        for home, away in pairs:
            plays[d, home], plays[d, away] = away, f"@ {PAGE_CODE.get(home, home)}"
            plays[d, home] = PAGE_CODE.get(away, away)
    rows = []
    for n, team in enumerate(sorted(hashtag.TEAMS - {leave_out})):
        code = PAGE_CODE.get(team, team)
        cells = "".join(f"<td>{plays.get((d, team), '')}</td>" for d in columns)
        rows.append(
            f"<tr><td><span>The {team} Team</span><span>{code}</span></td><td>3</td>{cells}</tr>"
        )
        if n == 14:
            rows.append(f"<tr>{head}</tr>")
    count = "".join(f"<td>{2 * len(games.get(d, []))}</td>" for d in columns)
    options = [("10y", "W10: Dec 28"), ("11y", "W11: Jan 4")]
    shown = 1 if last else 0
    picks = "".join(
        f'<option value="{v}"{" selected" if n == shown else ""}>{text}</option>'
        for n, (v, text) in enumerate(options)
    )
    return f"""<html><body><form>
<input type="hidden" name="__VIEWSTATE" value="abc="/>
<input type="hidden" name="__EVENTTARGET" value=""/>
<input type="text" name="email" value="nobody"/>
<select name="{SELECT}">{picks}</select>
<h4>{start:%A} {start.day} {start:%B %Y} - {end:%A} {end.day} {end:%B %Y}</h4>
<table id="ContentPlaceHolder1_GridView1"><tr>{head}</tr>{"".join(rows)}
<tr><td># Games Played</td><td></td>{count}</tr></table></form></body></html>""".replace(
        "# Games Played", "GP"
    )


WEEK: Games = {
    MON: [("BOS", "NYK"), ("GSW", "PHX")],
    MON + timedelta(2): [("SAS", "NOP")],
    MON + timedelta(7): [("LAL", "MIA")],
}
NEXT: Games = {
    MON + timedelta(7): [("LAL", "MIA")],
    MON + timedelta(9): [("ATL", "CHA")],
}


def test_the_grid_reads_as_yahoos_teams_by_day():
    page = hashtag.parse_grid(grid(MON, MON + timedelta(6), WEEK))
    assert page.days[MON] == {"BOS", "NYK", "GSW", "PHX"}
    assert page.days[MON + timedelta(1)] == frozenset()
    assert page.days[MON + timedelta(2)] == {"SAS", "NOP"}
    # The next week's Monday and Tuesday, in columns of their own.
    assert page.days[MON + timedelta(7)] == {"LAL", "MIA"} and len(page.days) == 9


def test_the_all_star_page_leaves_out_the_break_and_it_reads_as_no_games():
    """February: two weeks on one page, the days without games without a column."""
    start, end = date(2027, 2, 15), date(2027, 2, 28)
    days = [start + timedelta(n) for n in range(14)]
    shown = [d for d in days if not date(2027, 2, 19) <= d <= date(2027, 2, 24)]
    labels = {d: f"{d:%a}" for d in shown}
    labels[shown[0]], labels[date(2027, 2, 25)] = "Mon (Feb 15)", "Thu (Feb 25)"
    games = {date(2027, 2, 18): [("BOS", "NYK")], date(2027, 2, 25): [("LAL", "MIA")]}
    page = hashtag.parse_grid(grid(start, end, games, labels, ahead=()))
    assert page.days[date(2027, 2, 18)] == {"BOS", "NYK"}
    assert page.days[date(2027, 2, 25)] == {"LAL", "MIA"}
    assert page.days[date(2027, 2, 26)] == frozenset()
    assert [d.day for d, teams in page.days.items() if teams is None] == list(range(19, 25))
    # A column whose own date is not the one its place gives: the page is not as we know it.
    labels[date(2027, 2, 25)] = "Thu (Feb 24)"
    with pytest.raises(hashtag.GridError):
        hashtag.parse_grid(grid(start, end, games, labels, ahead=()))


def test_a_page_that_does_not_add_up_is_refused():
    good = grid(MON, MON + timedelta(6), WEEK)
    hashtag.parse_grid(good)
    for bad in (
        "",
        "<html><body><h1>Access denied</h1></body></html>",
        good.replace("December 2026", "Smarch 2026"),
        good.replace("GridView1", "Other"),
        good.replace("<th>Games</th>", "<th>Rank</th>"),
        good.replace("<td>3</td>", "", 1),
        good.replace("<td>NY</td>", "<td></td>"),  # a game on one side only
        grid(MON, MON + timedelta(6), {}, leave_out="UTA"),
    ):
        with pytest.raises(hashtag.GridError):
            hashtag.parse_grid(bad)


def reader(*pages: str | Exception):
    """A fetch that gives ``pages`` in turn, its calls kept."""
    calls: list[tuple[str, dict | None]] = []

    def fetch(url: str, form: Mapping[str, str] | None = None) -> str:
        calls.append((url, dict(form) if form is not None else None))
        page = pages[len(calls) - 1]
        if isinstance(page, Exception):
            raise page
        return page

    return fetch, calls


def test_days_on_the_first_page_take_one_request_and_past_it_the_pages_own_form():
    first = grid(MON, MON + timedelta(6), WEEK)
    second = grid(MON + timedelta(7), MON + timedelta(13), NEXT, last=True)
    days = [MON + timedelta(n) for n in range(7)]
    fetch, calls = reader(first)
    assert hashtag.read_days(days, fetch)[MON] == {"BOS", "NYK", "GSW", "PHX"}
    assert calls == [(hashtag.GRID_URL, None)]
    fetch, calls = reader(first, second)
    late = [MON + timedelta(n) for n in range(3, 10)]
    seen = hashtag.read_days(late, fetch)
    assert seen[MON + timedelta(9)] == {"ATL", "CHA"} and set(seen) == set(late)
    # The page's hidden fields and its week selector, nothing else.
    form = {"__VIEWSTATE": "abc=", "__EVENTTARGET": SELECT, "__EVENTARGUMENT": "", SELECT: "11y"}
    assert calls == [(hashtag.GRID_URL, None), (hashtag.GRID_URL, form)]


def test_either_request_refused_or_unread_fails_the_whole_read():
    first = grid(MON, MON + timedelta(6), WEEK)
    late = [MON + timedelta(n) for n in range(3, 10)]
    refused = public.FetchError("HTTP 403")
    for pages, says in (
        ((refused,), "^request 1: HTTP 403"),
        ((first, refused), "^request 2: HTTP 403"),
        ((first, "<html></html>"), "^request 2: no dates"),
        ((first, first), "^the page lacks"),  # the same week again: a day is on neither
    ):
        fetch, calls = reader(*pages)
        with pytest.raises(hashtag.GridError, match=says):
            hashtag.read_days(late, fetch)
        assert len(calls) == len(pages)


class Refusing:
    """An opener that keeps each request and refuses it: nothing reaches the network."""

    def __init__(self) -> None:
        self.sent: list = []

    def open(self, req, timeout=None):
        self.sent.append(req)
        raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", None, None)


def test_the_form_is_posted_once_with_the_headers_of_a_plain_read():
    opener = Refusing()
    fetch = public.unpaced(public.HttpFetch(interval=0.0, opener=opener))
    for form in (None, {"a$b": "c d"}):
        with pytest.raises(public.FetchError, match="HTTP 403"):
            fetch(hashtag.GRID_URL, form)
    # A refusal is not asked again.
    plain, posted = opener.sent
    assert (plain.get_method(), plain.data) == ("GET", None)
    assert (posted.get_method(), posted.data) == ("POST", b"a%24b=c+d")
    assert plain.headers == posted.headers
