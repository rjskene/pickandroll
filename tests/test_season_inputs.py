"""Whether three of a refresh's inputs are fresh (#551, #556): each stale one named with its age and its last
error, a day without games passing, and the refresh's own reads feeding the errors."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pickandroll.api import create_app, season_inputs, season_schedule
from pickandroll.api.seasons import RefreshJob, SeasonService, calendar_path
from pickandroll.season.calendar import Calendar, Week
from pickandroll.sources import schedule
from pickandroll.sources.yahoo.public import FetchError
from tests.schedule_copies import write_copy
from tests.weekly_export import weekly_export

#: Six in the morning US Eastern on Thursday 12-03: 12-01 ended thirty hours ago, 12-02 six.
NOW = datetime(2026, 12, 3, 11, 0, tzinfo=UTC)
TODAY = date(2026, 12, 3)
WEEKS = (
    Week(1, date(2026, 11, 30), date(2026, 12, 6)),
    Week(2, date(2026, 12, 7), date(2026, 12, 13)),
)


def put(path: Path, body) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body))


def put_weekly(data: Path, at: datetime, name: str = "bbm_week_this_20261203-1000.xls") -> Path:
    return weekly_export(data, [], name, at)


def put_check(data: Path, at: datetime | None, error: str | None = None, changes=()) -> None:
    good = {"checked_at": at.isoformat(), "changes": list(changes)} if at is not None else {}
    put(season_schedule.path_of(data), {"day": TODAY.isoformat(), "error": error, **good})


def put_box(data: Path, day: str) -> None:
    put(data / "boxscores" / f"{day}.json", {"date": day, "games": []})


@pytest.fixture
def service(tmp_path) -> SeasonService:
    """Every input fresh: the export pulled and the schedule checked an hour ago, the box scores
    to 12-01."""
    put(calendar_path(tmp_path), Calendar(WEEKS).to_dict())
    recent = NOW - timedelta(hours=1)
    put_weekly(tmp_path, recent)
    put_check(tmp_path, recent)
    for day in ("2026-11-30", "2026-12-01"):
        put_box(tmp_path, day)
    for n in range(-3, 7):
        write_copy(tmp_path / "schedule", TODAY + timedelta(days=n), ("BOS", "NYK"))
    return SeasonService(tmp_path, lambda: refused, clock=lambda: NOW)


def refused(url: str, form=None) -> str:
    raise FetchError(f"{url}: HTTP 403")


def texts(service: SeasonService) -> list[str]:
    out = service.inputs()
    assert out["stale"] == any(r["stale"] for r in out["inputs"])
    assert [r["input"] for r in out["inputs"]] == ["return dates", "box scores", "NBA schedule"]
    return [r["text"] for r in out["inputs"] if r["stale"]]


def test_fresh_inputs_pass(service):
    assert texts(service) == []


def test_return_dates_from_a_weekly_export_over_a_day_old_are_stale(service, tmp_path):
    first = put_weekly(tmp_path, NOW - timedelta(hours=24))
    assert texts(service) == []
    put_weekly(tmp_path, NOW - timedelta(hours=25))
    assert texts(service) == [f"return dates 25 hours old ({first.name})"]
    # The newest of the two weekly files counts, whichever week it is for.
    nxt = put_weekly(tmp_path, NOW - timedelta(hours=2), "bbm_week_next_20261203-0900.xls")
    assert texts(service) == []
    nxt.unlink()
    first.unlink()
    assert texts(service) == ["return dates missing (no weekly export)"]


def test_a_game_day_over_a_day_past_without_its_box_scores_is_stale(service, tmp_path):
    # 12-02 has no file either: it ended six hours ago.
    (tmp_path / "boxscores" / "2026-12-01.json").unlink()
    assert texts(service) == [
        "box scores missing for 1 game day, the first 2026-12-01 (no error noted)"
    ]
    # A day without games passes; one the schedule has no copy of counts as a game day.
    write_copy(tmp_path / "schedule", date(2026, 12, 1), ())
    assert texts(service) == []
    (tmp_path / "schedule" / "2026-12-01.json").unlink()
    assert len(texts(service)) == 1


def test_a_schedule_not_checked_for_a_day_is_stale_with_its_last_error(service, tmp_path):
    put_check(tmp_path, NOW - timedelta(hours=24), "FetchError: https://x.test/grid: HTTP 403")
    assert texts(service) == []  # one refused try with a good check inside a day
    put_check(tmp_path, NOW - timedelta(days=3), "FetchError: https://x.test/grid: HTTP 403")
    assert texts(service) == ["NBA schedule last checked 3 days ago (HTTP 403)"]
    put_check(tmp_path, None, "GridError: no dates on the page")
    assert texts(service) == ["NBA schedule never checked (no dates on the page)"]
    season_schedule.path_of(tmp_path).unlink()
    assert texts(service) == ["NBA schedule never checked (no error noted)"]


def test_what_the_last_check_changed_is_told_for_a_day(service, tmp_path):
    change = {"day": "2026-12-05", "added": ["BOS"], "dropped": ["LAL", "MIA"], "copy": True}
    put_check(tmp_path, NOW - timedelta(hours=1), changes=[change])
    row = service.inputs()["inputs"][2]
    assert (row["stale"], row["changed"]) == (
        False,
        "2026-12-05 adds BOS (no tip-off) and drops LAL, MIA",
    )
    put_check(tmp_path, NOW - timedelta(hours=25), changes=[change])
    assert service.inputs()["inputs"][2]["changed"] is None


def test_the_checks_requests_are_told_with_the_one_that_failed(service, tmp_path):
    def row(error: str | None, checked: timedelta, requests: int = 2) -> dict:
        body = {"at": NOW.isoformat(), "requests": requests, "error": error, "changes": []}
        checked_at = (NOW - checked).isoformat()
        put(season_schedule.path_of(tmp_path), {**body, "checked_at": checked_at})
        return service.inputs()["inputs"][2]

    refused_ = "GridError: request 2: https://x.test/grid: HTTP 403"
    assert row(None, timedelta(0), 1)["check"] == "1 request"
    assert row(None, timedelta(0))["check"] == "2 requests"
    # Refused today with a good check inside the day: not stale, and said.
    r = row(refused_, timedelta(hours=23))
    assert (r["stale"], r["check"]) == (False, "2 requests, failed (request 2: HTTP 403)")
    # Stale: the row's own text names the error, once.
    r = row(refused_, timedelta(hours=47))
    assert r["text"] == "NBA schedule last checked 47 hours ago (request 2: HTTP 403)"
    assert r["check"] == "2 requests"


def test_the_last_error_of_the_box_scores_is_named_and_goes_once_the_read_works(service, tmp_path):
    (tmp_path / "boxscores" / "2026-12-01.json").unlink()
    calendar = Calendar(WEEKS)
    service._box_scores(RefreshJob("100001"), refused, TODAY, calendar)
    assert texts(service) == [
        "box scores missing for 1 game day, the first 2026-12-01 (HTTP 403)",
    ]

    def works(url: str) -> str:
        assert url.startswith(schedule.SCOREBOARD.split("?")[0])
        return json.dumps({"events": []})

    service._box_scores(RefreshJob("100001"), works, TODAY, calendar)
    assert texts(service) == []
    assert not any(service.input_errors.values())


def test_the_route_answers_before_a_leagues_own(tmp_path):
    out = TestClient(create_app(data_dir=tmp_path)).get("/seasons/inputs")
    assert out.status_code == 200
    assert out.json()["inputs"][0]["text"] == "return dates missing (no weekly export)"


def test_an_error_is_told_without_its_address():
    url = "https://example.test/a?dates=20261203"
    assert season_inputs.short(f"FetchError: {url}: HTTP 403") == "HTTP 403"
    assert season_inputs.short("ValueError: not a report") == "not a report"
