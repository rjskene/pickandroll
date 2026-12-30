"""The private league plans from the next matchup when this one's adds are spent (#526, the user's
ruling of 2026-12-09): each move takes effect on the next matchup's first day or later, counted on
its adds, and the moves page, the landing row and the pre-tip push say for when. A public league's
payload is unchanged. Every league here is made up."""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from types import SimpleNamespace

import pytest

from pickandroll.api import season_moves
from pickandroll.api import season_pretip as pt
from pickandroll.season import autopilot as qa
from pickandroll.season import moves as mv
from tests.test_private_checks import private, surfaces
from tests.test_season import LEAGUE, season_client, strategy_league

NEXT = "2026-10-26"


def span(start: date, end: date, days: list[date]):
    return SimpleNamespace(week=SimpleNamespace(start=start, end=end), days=days)


THIS = span(date(2026, 10, 19), date(2026, 10, 25), [date(2026, 10, 21)])
LATER = span(date(2026, 10, 26), date(2026, 11, 1), [date(2026, 10, 26)])


def limits(this: int | None, later: int | None = 4):
    return (
        mv.AddLimit(THIS.week.start, THIS.week.end, this),
        mv.AddLimit(LATER.week.start, LATER.week.end, later),
    )


def test_the_plan_moves_ahead_only_when_this_matchups_adds_are_spent():
    assert season_moves.plan_ahead_of([THIS, LATER], limits(0)) == date(2026, 10, 26)
    # Adds left, no limit, no next matchup or no days left (the #209 case): today's plan.
    assert season_moves.plan_ahead_of([THIS, LATER], limits(1)) is None
    assert season_moves.plan_ahead_of([THIS, LATER], limits(None)) is None
    assert season_moves.plan_ahead_of([THIS], limits(0)[:1]) is None
    assert season_moves.plan_ahead_of([replace_days(THIS), LATER], limits(0)) is None


def replace_days(s):
    return SimpleNamespace(week=s.week, days=[])


# --------------------------------------------------------------------------- the surfaces
@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        yield c


def adds_left(monkeypatch, left: int) -> None:
    """This matchup with ``left`` adds left: the read limits with the first week's adds at it."""
    real = season_moves.add_limits

    def add_limits(*a, **k):
        used, lims = real(*a, **k)
        first = lims[0]
        spent = (first.adds or 0) - left
        return mv.AddsUsed(used.count + spent, used.complete), (
            replace(first, adds=left),
            *lims[1:],
        )

    monkeypatch.setattr(season_moves, "add_limits", add_limits)


@pytest.fixture
def spent(monkeypatch):
    """This matchup's adds spent."""
    adds_left(monkeypatch, 0)


def test_the_private_league_plans_from_the_next_matchup_on_its_adds(client, spent):
    strategy_league(client)
    private(client)
    m, b, t = surfaces(client)
    assert m["plan_ahead"] == {"from": NEXT, "reason": season_moves.ADDS_SPENT}
    assert m["adds"]["left"] == 0 and m["adds"]["weeks"][1]["adds"] > 0
    # Every candidate takes effect from the next matchup's first day or later.
    froms = [row["from"] for row in m["candidates"].values()]
    assert froms and min(froms) >= NEXT
    three = m["recommended"]["three"]["moves"]
    assert three and all(x["from"] >= NEXT for x in three)
    # No move can land in this matchup: no streaming plan, no week plan, and the week says so.
    assert m["plan"] is None and m["week_plans"] is None
    assert m["horizons"]["week"]["label"] == "week 1: no adds left"
    # The checks judge the list on the next matchup's adds, not today's zero.
    c = m["checks"]
    assert c["status"] == "checked" and c["set"] == qa.QUEUE_SET
    assert not {x["reason"] for x in c["moves"]} & {qa.NO_ADDS, qa.ADDS_UNREAD}
    passing = [(x["add"], x["drop"]) for x in c["moves"] if x["passes"]]
    assert passing
    assert all(x["from"] >= NEXT for x in c["moves"])
    # The landing row and the push carry the date.
    assert b["plan_ahead"] == m["plan_ahead"]
    assert [(x["add"], x["drop"]) for x in b["set"]] == passing
    assert [(x["add"], x["drop"]) for x in t["moves"]] == passing
    # The push opens with the obvious list (#565: an O player fits the open IL slot), then its own.
    lines = t["markdown"].splitlines()
    assert [x["kind"] for x in t["obvious"]] == ["il"] and lines[0] == "Do first:"
    head = lines.index("League 100001, pre-tip suggestions for Wed Oct 21:")
    assert lines[head + 1].startswith(
        "- for Mon Oct 26, when the adds reset: this week's adds are spent"
    )


def test_a_public_league_never_plans_ahead(client, spent):
    strategy_league(client)
    m = client.get(f"/seasons/{LEAGUE}/moves").json()
    b = client.get(f"/seasons/{LEAGUE}/best").json()
    assert "plan_ahead" not in m and "plan_ahead" not in b
    assert m["adds"]["left"] == 0
    # The candidates keep their own days: today's, or their waiver clear.
    assert min(row["from"] for row in m["candidates"].values()) < NEXT


def test_the_private_league_with_one_add_left_plans_as_today(client, monkeypatch):
    adds_left(monkeypatch, 1)
    strategy_league(client)
    private(client)
    m, b, t = surfaces(client)
    assert m["adds"]["left"] == 1
    assert "plan_ahead" not in m and "plan_ahead" not in b
    assert "when the adds reset" not in t["markdown"]
    assert m["horizons"]["week"]["label"].startswith("rest of week 1")
    # No date shift: the candidates keep their own days, today's among them.
    assert min(row["from"] for row in m["candidates"].values()) < NEXT


def test_the_push_names_the_day_the_adds_reset():
    text = pt.markdown(
        "31822",
        date(2026, 12, 9),
        [{"add": 1, "drop": 2, "from": "2026-12-14"}],
        {1: "Ayo Dosunmu", 2: "Jalen Smith"},
        {1: "CHI", 2: "CHI"},
        {"ros": None, "week_this": None, "week_next": None},
        "solved",
        None,
        {"from": "2026-12-14", "reason": season_moves.ADDS_SPENT},
    )
    assert text.splitlines()[1:3] == [
        (
            "- for Mon Dec 14, when the adds reset: this week's adds are spent; free agents as "
            "read today, rivals may take some first"
        ),
        "- add Ayo Dosunmu (CHI), drop Jalen Smith (CHI), from Mon",
    ]
