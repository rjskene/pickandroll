"""The daily check of the saved schedule (#556): the same teams, a moved game, a tip-off nobody
knows, a page that gives nothing, too many changes, and one try a day."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from pickandroll.api import season_schedule as ss
from pickandroll.api import seasons
from pickandroll.season.calendar import Calendar, Week
from pickandroll.sources import hashtag, schedule
from pickandroll.sources.yahoo.public import FetchError

from .schedule_copies import write_copy
from .test_hashtag import MON, SELECT, WEEK, grid
from .test_season import LEAGUE, client  # noqa: F401

NOW = datetime(2026, 12, 28, 11, 0, tzinfo=UTC)
DAYS = [MON + timedelta(n) for n in range(7)]
TIP = "2026-12-29T00:30Z"


@pytest.fixture
def copies(tmp_path):
    """The seven days saved as the page of :data:`WEEK` has them, each team with its tip-off."""
    folder = tmp_path / "schedule"
    for d in DAYS:
        teams = [t for pair in WEEK.get(d, []) for t in pair]
        write_copy(folder, d, teams, dict.fromkeys(teams, TIP))
    return folder


def page(games=WEEK):
    return lambda url, form=None: grid(MON, MON + timedelta(6), games)


def check(tmp_path, folder, fetch, now=NOW, today=MON):
    return ss.check(tmp_path, folder, DAYS, fetch, now, today)


def saved(folder) -> dict[str, str]:
    return {p.name: p.read_text() for p in sorted(folder.iterdir())}


def test_the_same_teams_keep_the_copies_and_record_the_check(tmp_path, copies):
    before = saved(copies)
    body = check(tmp_path, copies, page())
    assert (body["error"], body["changes"], body["checked_at"]) == (None, [], NOW.isoformat())
    assert ss.record(tmp_path) == body and saved(copies) == before
    assert ss.changes_text(body["changes"]) is None


def test_a_moved_game_changes_its_two_days_and_drops_the_old_tip_offs(tmp_path, copies):
    to = MON + timedelta(1)
    moved = {**WEEK, MON: [("GSW", "PHX")], to: [("BOS", "NYK")]}
    body = check(tmp_path, copies, page(moved))
    assert schedule.load_teams(MON, copies) == ["GSW", "PHX"]
    # The teams that still play keep their tip-off; the moved ones have none on the new day.
    assert schedule.load_tips(MON, copies) == {"GSW": TIP, "PHX": TIP}
    assert schedule.load_teams(to, copies) == ["BOS", "NYK"]
    assert schedule.without_tip(to, copies) == {"BOS", "NYK"}
    assert ss.changes_text(body["changes"]) == (
        "2026-12-28 drops BOS, NYK; 2026-12-29 adds BOS, NYK (no tip-off)"
    )
    # The next day's check finds the same teams, and its record says nothing changed.
    later = NOW + timedelta(days=1)
    assert check(tmp_path, copies, page(moved), later, to)["changes"] == []
    assert schedule.without_tip(to, copies) == {"BOS", "NYK"}


@pytest.mark.parametrize(
    "fetch",
    [
        lambda url, form=None: "<html><body>Just a moment</body></html>",
        lambda url, form=None: (_ for _ in ()).throw(FetchError(f"{url}: HTTP 403")),
        # Another week's page: it lacks the days asked.
        lambda url, form=None: grid(MON - timedelta(28), MON - timedelta(22), {}, last=True),
        # Every game gone from the page: more teams than one check may change.
        lambda url, form=None: grid(
            MON, MON + timedelta(6), {MON: [("ATL", "CHA"), ("CHI", "CLE")]}
        ),
    ],
)
def test_a_page_that_gives_nothing_or_too_much_changes_nothing(tmp_path, copies, fetch):
    check(tmp_path, copies, page())
    before = saved(copies)
    later = NOW + timedelta(days=1)
    body = check(tmp_path, copies, fetch, later, MON)
    assert body["error"] and saved(copies) == before
    # The last good check stands beside the error, so its age is still told.
    assert body["checked_at"] == NOW.isoformat() and body["at"] == later.isoformat()


def test_the_record_counts_the_requests_and_names_the_one_that_failed(tmp_path, copies):
    """The droplet's first runs are read from it: the form post was never tried from there."""
    body = check(tmp_path, copies, page())
    assert (body["requests"], body["error"]) == (1, None)

    def refuses_the_form(url: str, form=None) -> str:
        if form is not None:
            raise FetchError(f"{url}: HTTP 403")
        return grid(MON, MON + timedelta(6), WEEK)

    late = [d + timedelta(days=3) for d in DAYS]
    body = ss.check(tmp_path, copies, late, refuses_the_form, NOW, MON)
    assert body["requests"] == 2
    assert body["error"] == f"GridError: request 2: {hashtag.GRID_URL}: HTTP 403"


def test_three_games_may_change_and_a_fourth_may_not(tmp_path):
    folder = tmp_path / "schedule"
    pairs = [("ATL", "CHA"), ("CHI", "CLE"), ("DAL", "DEN"), ("DET", "HOU")]
    for n, games in ((3, pairs[:3]), (4, pairs)):
        write_copy(folder, MON, [])
        teams = frozenset(t for p in games for t in p)
        if n == 3:
            assert len(ss.differences({MON: teams}, folder)) == 1
        else:
            with pytest.raises(hashtag.GridError):
                ss.differences({MON: teams}, folder)


def test_a_day_the_page_has_no_column_for_is_a_day_without_games_or_a_failure(tmp_path):
    folder = tmp_path / "schedule"
    write_copy(folder, MON, [])
    assert ss.differences({MON: None}, folder) == []
    write_copy(folder, MON, ["BOS", "NYK"])
    with pytest.raises(hashtag.GridError, match="no column"):
        ss.differences({MON: None}, folder)


def test_a_day_without_a_copy_takes_the_pages(tmp_path, copies):
    path = copies / f"{MON}.json"
    path.unlink()
    body = check(tmp_path, copies, page())
    assert schedule.load_teams(MON, copies) == ["BOS", "GSW", "NYK", "PHX"]
    assert body["changes"][0]["copy"] is False


@pytest.mark.parametrize("refused", [False, True])
def test_a_public_refresh_makes_both_requests_when_the_week_runs_past_the_page(
    client,  # noqa: F811
    refused,
):
    """The whole refresh, its page hold and deadline in the way: on a Thursday the seven days end
    on the next Wednesday, past the first page, and the second request's form reaches the reader."""
    monday, thursday = date(2026, 10, 19), date(2026, 10, 22)
    client.app.state.seasons.clock = lambda: datetime(2026, 10, 22, 18, 0, tzinfo=UTC)
    folder = client.data_dir / "schedule"
    games = {}
    for n in range(14):
        teams = schedule.load_teams(monday + timedelta(n), folder)
        games[monday + timedelta(n)] = list(zip(teams[::2], teams[1::2], strict=True))
    # The day only the second page shows has a game our copy lacks.
    wednesday = thursday + timedelta(6)
    games[wednesday] = [("BOS", "NYK")]
    forms: list[dict | None] = []

    def fetch(url: str, form=None) -> str:
        if url != hashtag.GRID_URL:
            assert form is None
            return client.fake(url)
        forms.append(form)
        if form is None:
            return grid(monday, monday + timedelta(6), games)
        if refused:
            raise FetchError(f"{url}: HTTP 403")
        return grid(monday + timedelta(7), monday + timedelta(13), games, last=True)

    client.app.state.seasons.fetch_factory = lambda: fetch
    r = client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})
    assert r.json()["refresh"]["status"] == "done"
    assert len(forms) == 2 and forms[0] is None and forms[1][SELECT] == "11y"
    body = ss.record(client.data_dir)
    assert body["requests"] == 2
    if refused:
        assert "checked_at" not in body and "request 2: " in body["error"]
        assert schedule.load_teams(wednesday, folder) == []
    else:
        assert body["error"] is None and body["checked_at"].startswith("2026-10-22T18:00")
        assert [c["day"] for c in body["changes"]] == [wednesday.isoformat()]
        assert schedule.load_teams(wednesday, folder) == ["BOS", "NYK"]


def test_the_check_runs_once_an_nba_day_whatever_comes_of_it(tmp_path, copies):
    calls: list[str] = []

    def refused(url: str, form=None) -> str:
        calls.append(url)
        raise FetchError(f"{url}: HTTP 403")

    clock = {"now": NOW}
    service = seasons.SeasonService(tmp_path, lambda: refused, clock=lambda: clock["now"])
    calendar = Calendar((Week(11, MON, MON + timedelta(6)),))
    for _ in range(3):
        service._save_with_schedule("100001", [], calendar, MON)
    assert calls == [hashtag.GRID_URL]
    season = json.loads(seasons.season_dir(tmp_path, "100001").joinpath("state.json").read_text())
    assert "2026-12-30" in json.dumps(season)  # the copies stand
    clock["now"] = NOW + timedelta(days=1)
    service._save_with_schedule("100001", [], calendar, MON + timedelta(1))
    assert len(calls) == 2
    assert not ss.due(tmp_path, date(2026, 12, 29)) and ss.due(tmp_path, date(2026, 12, 30))
