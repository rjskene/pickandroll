"""Who is out and until when, from Basketball Monster's weekly export (#556): the injury text as
data, the players matched to Yahoo's by name and team, and what the season's reads take from it.
Player names are real; every text, date and number is made up."""

from __future__ import annotations

import logging
from datetime import UTC, date, datetime

import pytest

from pickandroll.api import season_flags, season_injuries, season_moves
from pickandroll.season import Player
from pickandroll.sources.bbm.injuries import InjuryText, parse_injury

from .weekly_export import reads_text, weekly_export

AT = datetime(2026, 11, 2, 11, 0, tzinfo=UTC)
#: A day past the season, given to a player out for it.
OVER = date(2027, 7, 1)


@pytest.fixture(autouse=True)
def sheets(monkeypatch):
    reads_text(monkeypatch)


# --------------------------------------------------------------------------- the text
@pytest.mark.parametrize(
    ("status", "out"),
    [
        ("Injured", True),
        ("Out", True),
        ("Out for season", True),
        ("Questionable", False),
        ("Probable", False),
        ("Doubtful", False),
        ("G-League", False),
        ("Has Returned", False),
        ("Something New", False),
    ],
)
def test_each_status_with_and_without_a_date(status, out):
    full = parse_injury(f"{status} - Left Knee (12g) - 1/9/2027")
    assert (full.status, full.injury, full.games, full.out) == (status, "Left Knee", 12, out)
    # Out for the season has no day back, whatever date the text has.
    assert full.returns == (None if status == "Out for season" else date(2027, 1, 9))
    assert full.season_out == (status == "Out for season")
    bare = parse_injury(f"{status} - Left Knee")
    assert (bare.out, bare.returns, bare.games) == (out, None, None)
    assert parse_injury(status) == InjuryText(status)


@pytest.mark.parametrize("empty", [None, "", "   ", float("nan"), 7])
def test_no_text_is_no_injury(empty):
    assert parse_injury(empty) is None


@pytest.mark.parametrize(
    "text",
    [
        "Injured - Knee - soon",
        "Injured - Knee (12g) - 13/45/2026",
        "Injured - Knee - 2027-01-09",
        "Injured - Knee - 1/9/27",
        " - ",
        "- - -",
    ],
)
def test_a_text_that_does_not_parse_gives_no_date(text):
    assert parse_injury(text).returns is None


def test_an_injury_with_a_dash_of_its_own_keeps_its_date():
    text = parse_injury("Out - Knee - surgery (30g) - 2/1/2027")
    assert (text.injury, text.games, text.returns) == ("Knee - surgery", 30, date(2027, 2, 1))


# --------------------------------------------------------------------------- the return dates
def member(key: int, name: str, team: str, status: str | None) -> tuple[int, Player]:
    return key, Player(key, name, team, ("PG",), status)


ROWS = [
    ("Cade Cunningham", "DET", "G", "Injured - Knee (11g) - 11/12/2026"),
    ("Jalen Duren", "DET", "C", "Out for season - Knee - 11/20/2026"),
    ("Herbert Jones", "NOR", "F", "Injured - Hand - 11/15/2026"),
    ("Jalen Green", "PHO", "G", "Injured - Hamstring - 11/16/2026"),
    ("Devin Vassell", "SAS", "G", "Out - Foot"),
    ("Aaron Nesmith", "IND", "F", "?? unreadable ??"),
    ("Kevin Durant", "HOU", "F", ""),
]


def test_the_listed_players_get_the_exports_date_by_name_and_team(tmp_path):
    weekly_export(tmp_path, ROWS, at=AT)
    members = [
        member(1, "Cade Cunningham", "DET", "INJ"),
        member(2, "Jalen Duren", "DET", "O"),
        # The export's NOR and PHO are Yahoo's NOP and PHX.
        member(3, "Herbert Jones", "NOP", "O"),
        member(4, "Jalen Green", "PHX", "O"),
        member(5, "Devin Vassell", "SAS", "O"),  # out, no date
        member(6, "Aaron Nesmith", "IND", "O"),  # a text that does not read
        member(7, "Kevin Durant", "HOU", "O"),  # listed by Yahoo, no text
        member(8, "Cade Cunningham", "DET", None),  # not out on Yahoo: in or out is Yahoo's
    ]
    assert season_moves.return_dates(tmp_path, members) == {
        1: date(2026, 11, 12),
        2: OVER,
        3: date(2026, 11, 15),
        4: date(2026, 11, 16),
    }


def test_two_players_of_a_name_are_told_apart_by_their_teams(tmp_path):
    rows = [
        ("Jalen Williams", "OKC", "F", "Injured - Wrist - 11/12/2026"),
        ("Jalen Williams", "NOR", "C", "Injured - Ankle - 12/1/2026"),
    ]
    weekly_export(tmp_path, rows, at=AT)
    out = season_moves.return_dates(
        tmp_path,
        [member(1, "Jalen Williams", "NOP", "O"), member(2, "Jalen Williams", "OKC", "O")],
    )
    assert out == {1: date(2026, 12, 1), 2: date(2026, 11, 12)}


def test_the_newest_weekly_file_is_read_whichever_week_it_is_for(tmp_path):
    cade = [member(1, "Cade Cunningham", "DET", "O")]
    assert season_moves.return_dates(tmp_path, cade) == {}
    weekly_export(tmp_path, ROWS[:1], at=AT)
    later = [("Cade Cunningham", "DET", "G", "Injured - Knee - 11/30/2026")]
    path = weekly_export(tmp_path, later, "bbm_week_next_20261102-1200.xls", AT.replace(hour=12))
    assert season_injuries.weekly_path(tmp_path) == path
    assert season_moves.return_dates(tmp_path, cade) == {1: date(2026, 11, 30)}


def test_a_file_that_does_not_read_costs_the_dates_and_never_the_solve(tmp_path, caplog):
    (tmp_path / "bbm_week_this_20261102-1101.xls").write_text("nothing,here\n1,2\n")
    with caplog.at_level(logging.ERROR):
        assert season_moves.return_dates(tmp_path, [member(1, "Cade", "DET", "O")]) == {}
    assert "does not read" in caplog.text


# --------------------------------------------------------------------------- the opportunity
def test_the_opportunity_signals_players_come_from_the_export(tmp_path):
    weekly_export(tmp_path, ROWS, at=AT)
    found, info = season_flags._injuries(tmp_path, None, None)
    by_name = {i.name: i for i in found}
    assert set(by_name) == {n for n, _, _, text in ROWS if text}
    jones = by_name["Herbert Jones"]
    assert (jones.nba_team, jones.groups, jones.out) == ("NOP", {"F"}, True)
    assert jones.returns == date(2026, 11, 15) and jones.mpg is None
    assert by_name["Jalen Duren"].season_out and not by_name["Aaron Nesmith"].out
    assert info["players"] == len(found) and info["read_at"] == AT.isoformat()
    assert season_flags._injuries(tmp_path / "none", None, None) == (
        [],
        {"read_at": None, "players": 0},
    )
