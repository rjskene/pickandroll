"""Whether ESPN's three inputs are fresh (#551): each stale one named with its age and its last
error, a day without games passing, and the refresh's own reads feeding the errors."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pickandroll.api import create_app, season_inputs
from pickandroll.api.season_flags import injuries_path
from pickandroll.api.seasons import RefreshJob, SeasonService, calendar_path
from pickandroll.season.calendar import Calendar, Week
from pickandroll.sources import schedule
from pickandroll.sources.injuries import ESPN_INJURIES_URL
from pickandroll.sources.yahoo.public import FetchError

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


def put_injuries(data: Path, read_at: datetime) -> None:
    put(injuries_path(data), {"read_at": read_at.isoformat(), "players": []})


def put_box(data: Path, day: str) -> None:
    put(data / "boxscores" / f"{day}.json", {"date": day, "games": []})


def put_schedule(data: Path, day: date, read_at: datetime, teams=("BOS", "NYK")) -> None:
    body = {"fetched_at": read_at.isoformat(), "teams": list(teams), "tips": {}}
    put(data / "schedule" / f"{day.isoformat()}.json", body)


@pytest.fixture
def service(tmp_path) -> SeasonService:
    """Every input fresh: the report and the schedule read an hour ago, the box scores to 12-01."""
    put(calendar_path(tmp_path), Calendar(WEEKS).to_dict())
    recent = NOW - timedelta(hours=1)
    put_injuries(tmp_path, recent)
    for day in ("2026-11-30", "2026-12-01"):
        put_box(tmp_path, day)
    for n in range(-3, 7):
        put_schedule(tmp_path, TODAY + timedelta(days=n), recent)
    return SeasonService(tmp_path, lambda: refused, clock=lambda: NOW)


def refused(url: str) -> str:
    raise FetchError(f"{url}: HTTP 403")


def texts(service: SeasonService) -> list[str]:
    out = service.inputs()
    assert out["stale"] == any(r["stale"] for r in out["inputs"])
    assert [r["input"] for r in out["inputs"]] == ["injury report", "box scores", "NBA schedule"]
    return [r["text"] for r in out["inputs"] if r["stale"]]


def test_fresh_inputs_pass(service):
    assert texts(service) == []


def test_an_injury_report_over_a_day_old_is_stale(service, tmp_path):
    put_injuries(tmp_path, NOW - timedelta(hours=24))
    assert texts(service) == []
    put_injuries(tmp_path, NOW - timedelta(hours=25))
    assert texts(service) == ["injury report 25 hours old (no error noted)"]
    injuries_path(tmp_path).unlink()
    assert texts(service) == ["injury report never read (no error noted)"]


def test_a_game_day_over_a_day_past_without_its_box_scores_is_stale(service, tmp_path):
    # 12-02 has no file either: it ended six hours ago.
    (tmp_path / "boxscores" / "2026-12-01.json").unlink()
    assert texts(service) == [
        "box scores missing for 1 game day, the first 2026-12-01 (no error noted)"
    ]
    # A day without games passes; one the schedule has no copy of counts as a game day.
    put_schedule(tmp_path, date(2026, 12, 1), NOW, teams=())
    assert texts(service) == []
    (tmp_path / "schedule" / "2026-12-01.json").unlink()
    assert len(texts(service)) == 1


def test_a_schedule_copy_over_a_day_old_in_the_next_seven_days_is_stale(service, tmp_path):
    old = NOW - timedelta(days=3)
    put_schedule(tmp_path, TODAY + timedelta(days=7), old)  # the eighth day is not checked
    assert texts(service) == []
    put_schedule(tmp_path, TODAY + timedelta(days=6), old, teams=())  # nor do its games matter
    assert texts(service) == ["NBA schedule 3 days old for 1 of the next 7 days (no error noted)"]
    for n in range(7):
        (tmp_path / "schedule" / f"{TODAY + timedelta(days=n)}.json").unlink()
    assert texts(service) == [
        "NBA schedule without a copy for 7 of the next 7 days (no error noted)"
    ]


def test_the_last_error_of_each_read_is_named_and_goes_once_the_read_works(service, tmp_path):
    old = NOW - timedelta(days=26)
    put_injuries(tmp_path, old)
    (tmp_path / "boxscores" / "2026-12-01.json").unlink()
    for n in range(7):
        put_schedule(tmp_path, TODAY + timedelta(days=n), old)
    calendar = Calendar(WEEKS)

    def read(fetch) -> None:
        job = RefreshJob("100001")
        service._save_with_schedule("100001", [], calendar, fetch, TODAY)
        service._box_scores(job, fetch, TODAY, calendar)
        service._flag_inputs(job, fetch, TODAY)

    read(refused)
    assert texts(service) == [
        "injury report 26 days old (HTTP 403)",
        "box scores missing for 1 game day, the first 2026-12-01 (HTTP 403)",
        "NBA schedule 26 days old for 7 of the next 7 days (HTTP 403)",
    ]

    def works(url: str) -> str:
        if url == ESPN_INJURIES_URL:
            return (
                Path(__file__).parent / "fixtures" / "season" / "espn_injuries.json"
            ).read_text()
        if url.startswith(schedule.SCOREBOARD.split("?")[0]):
            return json.dumps({"events": []})
        return refused(url)

    read(works)
    assert texts(service) == []
    assert not any(service.input_errors.values())


def test_the_route_answers_before_a_leagues_own(tmp_path):
    out = TestClient(create_app(data_dir=tmp_path)).get("/seasons/inputs")
    assert out.status_code == 200
    assert out.json()["inputs"][0]["text"] == "injury report never read (no error noted)"


def test_an_error_is_told_without_its_address():
    url = "https://example.test/a?dates=20261203"
    assert season_inputs.short(f"FetchError: {url}: HTTP 403") == "HTTP 403"
    assert season_inputs.short("ValueError: not a report") == "not a report"
