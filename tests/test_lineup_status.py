"""The lineup on the statuses of my team's own page (#560): a lineup run opens today's dated page,
kept as the day's lineup and never as the roster, so until then it judged tonight's lineup on the
statuses of the last roster read. The page's statuses are laid over the roster for the lineup
alone; the moves and a comeback that needs a drop stay on the roster as read.

The season tests' fixture league on its first Wednesday, Yahoo faked; statuses are made up."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta

import pytest

from pickandroll.api import season_lineup as sl
from pickandroll.api.seasons import nba_today
from pickandroll.season import moves as mv
from tests.schedule_copies import write_copy
from tests.test_comeback import no_spot_left
from tests.test_lineup import lineup_league
from tests.test_moves_queue import live_league
from tests.test_season import LEAGUE, NOW, fixture_names, projection_csv, season_client

TODAY = "2026-10-21"
TOMORROW = "2026-10-22"
#: Two of the fixture's players: a starter who plays today, and one on the bench.
STARTER, BENCHED = 5471, 6450
STARTER_NAME = "Myles Turner"
LATER = NOW + timedelta(hours=3)


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        lineup_league(c)
        # The starter is the best of the roster: whenever they play, they start.
        projection_csv(
            c.data_dir / "bbm_projections_2026-10-21.csv", fixture_names(), star=STARTER_NAME
        )
        yield c


def tips_known(client) -> None:
    """Today's tip-offs, all this evening: a comeback's drop waits for them."""
    spots = client.get(f"/seasons/{LEAGUE}").json()["roster"]
    teams = {s["player"]["nba_team"] for s in spots}
    tip = (NOW + timedelta(hours=6)).isoformat()
    write_copy(client.data_dir / "schedule", nba_today(NOW), teams, dict.fromkeys(teams, tip))


def edit(client, change) -> None:
    path = client.data_dir / "leagues" / LEAGUE / "season" / "state.json"
    body = json.loads(path.read_text())
    change(body["parts"])
    path.write_text(json.dumps(body))


def everyone_plays(client) -> None:
    """Every team of my players has a game today: more players than starting slots."""

    def change(parts):
        teams = {s["player"]["nba_team"] for s in parts["roster/4"]["data"]["spots"]}
        parts["schedule"]["data"]["days"][TODAY] = sorted(teams)

    edit(client, change)


def roster_said(client, statuses: dict[int, str | None], slots: dict[int, str] | None = None):
    """The roster as last read, on its own page and the day's, with these statuses and slots."""

    def change(parts):
        for key in ("roster/4", f"lineup/4/{TODAY}"):
            lay(parts[key], statuses, slots)

    edit(client, change)


def page_says(
    client,
    statuses: dict[int, str | None],
    day=TODAY,
    at=LATER,
    slots: dict[int, str] | None = None,
) -> None:
    """``day``'s page of my team read at ``at`` with these statuses and slots, as the extension
    posts it."""

    def change(parts):
        lay(parts[f"lineup/4/{day}"], statuses, slots)
        parts[f"lineup/4/{day}"]["fetched_at"] = at.isoformat()

    edit(client, change)


def lay(part, statuses, slots) -> None:
    for spot in part["data"]["spots"]:
        k = spot["player"]["yahoo_id"]
        if k in statuses:
            spot["player"]["status"] = statuses[k]
        spot["slot"] = (slots or {}).get(k, spot["slot"])


def steps(client) -> dict:
    r = client.get(f"/seasons/{LEAGUE}/lineup/steps")
    assert r.status_code == 200, r.text
    return r.json()


def starters(client) -> set[int]:
    days = client.get(f"/seasons/{LEAGUE}/lineup").json()["days"]
    day = next(d for d in days if d["date"] == TODAY)
    return {x["player"] for x in day["recommended"] if x["player"] is not None}


def settled(client) -> None:
    """Yahoo's lineup set to the recommended one: nothing left to do before the news."""
    target = {int(k): slot for k, slot in steps(client)["target"].items()}
    roster_said(client, {}, target)
    assert steps(client)["steps"] == []


# --------------------------------------------------------------------------- the active roster
def test_a_starter_newly_out_gives_the_slot_to_a_bench_player_who_plays(client):
    everyone_plays(client)
    settled(client)
    before = starters(client)
    assert STARTER in before and len(before) == 10
    page_says(client, {STARTER: "O"})
    after = starters(client)
    assert STARTER not in after and len(after) == 10
    target = steps(client)["target"]
    assert target[str(STARTER)] == "BN"
    [new] = after - before
    assert target[str(new)] not in ("BN", "IL")


def test_the_weekly_exports_count_does_not_keep_a_player_newly_out_in(client):
    """The morning's export still counts games for a player out since: their status decides."""
    path = client.data_dir / "bbm_week_this_2026-10-21.csv"
    projection_csv(path, fixture_names(), games=3, star=STARTER_NAME)
    path.with_suffix(".json").write_text(json.dumps({"start": TODAY, "end": "2026-10-25"}))
    everyone_plays(client)
    settled(client)
    built = client.app.state.seasons._built(LEAGUE, None)
    assert built.problem.horizons["week"][0].games[STARTER] > 0
    assert STARTER in starters(client)
    page_says(client, {STARTER: "O"})
    assert STARTER not in starters(client)


def test_a_starter_newly_out_with_nobody_to_play_changes_nothing(client):
    settled(client)
    before = starters(client)
    page_says(client, {STARTER: "O"})
    s = steps(client)
    assert (s["steps"], s["target"]) == ([], {})
    assert starters(client) == before - {STARTER}


def test_a_player_cleared_since_the_roster_read_starts(client):
    everyone_plays(client)
    roster_said(client, {STARTER: "O"})
    settled(client)
    assert STARTER not in starters(client)
    page_says(client, {STARTER: None})
    assert STARTER in starters(client)
    assert steps(client)["target"][str(STARTER)] not in ("BN", "IL")


def test_only_a_page_read_after_the_roster_counts(client):
    everyone_plays(client)
    settled(client)
    before = starters(client)
    page_says(client, {STARTER: "O"}, at=NOW - timedelta(hours=1))
    assert starters(client) == before
    # Read at the same moment is not after.
    page_says(client, {STARTER: "O"}, at=NOW)
    assert starters(client) == before


def test_a_later_days_page_shows_the_status_too_and_the_newest_page_wins(client):
    everyone_plays(client)
    settled(client)
    before = starters(client)
    page_says(client, {STARTER: "O"}, day=TOMORROW)
    assert STARTER not in starters(client)
    page_says(client, {STARTER: None}, at=LATER + timedelta(minutes=5))
    assert starters(client) == before
    # A day gone by says nothing of today.
    page_says(client, {STARTER: "O"}, day="2026-10-20", at=LATER + timedelta(hours=1))
    assert starters(client) == before


# --------------------------------------------------------------------------- the IL
def test_a_player_cleared_on_the_il_with_a_spot_open_is_activated(client):
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    assert steps(client)["returns"] == []
    page_says(client, {STARTER: None})
    s = steps(client)
    assert [(r["player"], r["slot"]) for r in s["returns"]] == [(STARTER, "IL")]
    assert s["comebacks"] == []


def test_a_player_cleared_on_the_il_with_the_roster_full_waits_for_the_roster_read(client):
    """No drop chain starts from the page's status, and the lineup does not count on them."""
    no_spot_left(client)
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    live_league(client)
    tips_known(client)
    lineup, moves = starters(client), solved(client)
    page_says(client, {STARTER: None})
    s = steps(client)
    assert (s["returns"], s["comebacks"]) == ([], [])
    assert not [g for g in s["skipped"] if g.get("comeback")]
    assert starters(client) == lineup and STARTER not in lineup
    alerts = client.get(f"/seasons/{LEAGUE}/lineup").json()["alerts"]
    assert not [a for a in alerts if a["kind"] == "cleared"]
    # Nor after it: the solve names no comeback of theirs either, until the roster is read.
    assert solved(client) == moves
    assert moves["cleared"] == []
    roster_said(client, {STARTER: None})
    [comeback] = steps(client)["comebacks"]
    assert comeback["player"] == STARTER and comeback["drop"] is not None


def test_a_comeback_that_needs_a_drop_is_the_roster_reads_whatever_the_page_says(client):
    """The other way round: cleared as read, out on the page. Left as it was."""
    no_spot_left(client)
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202
    roster_said(client, {STARTER: None}, {STARTER: "IL"})
    live_league(client)
    tips_known(client)
    before = steps(client)["comebacks"]
    assert len(before) == 1
    page_says(client, {STARTER: "O"})
    assert steps(client)["comebacks"] == before


def test_one_open_spot_activates_one_of_two_players_cleared_on_the_page(client):
    roster_said(client, {STARTER: "O", 5640: "O"}, {STARTER: "IL", 5640: "IL"})
    built = client.app.state.seasons._built(LEAGUE, None)
    p = built.problem
    tight = replace(built, problem=replace(p, spots=len(p.roster) + 1))
    fresh = sl.on_page(tight, {STARTER: None, 5640: None}).as_read
    better = max((STARTER, 5640), key=lambda k: p.value[k])
    assert [k for k, _ in mv.cleared(fresh)] == [better]
    assert mv.comebacks(fresh, "week", ()) == []


def test_a_player_due_back_this_week_and_cleared_today_starts_no_drop_either(client):
    """Due back this week, their return already names a drop; cleared today it would be the same
    player, only now. Still the roster read's to say."""
    no_spot_left(client)
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    built = client.app.state.seasons._built(LEAGUE, None)
    p = built.problem
    week = replace(p.horizons["week"][0], games={STARTER: 1})
    due = replace(p, horizons={**p.horizons, "week": (week,)})
    [later] = mv.comebacks(due, "week", ())
    assert later.returning
    fresh = sl.on_page(replace(built, problem=due, real=None), {STARTER: None}).as_read
    assert mv.cleared(fresh) == []
    assert mv.comebacks(fresh, "week", ()) == [later]


def test_the_drop_of_a_comeback_stays_the_roster_reads(client):
    """The stash threshold keeps a player due back soon, so the comeback drops the next one. The
    page says the first is cleared: the drop stays the one chosen on the roster as read."""
    no_spot_left(client)
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202
    roster_said(client, {STARTER: None}, {STARTER: "IL"})
    built = client.app.state.seasons._built(LEAGUE, None)
    # No activation chosen yet (the solve's own choice would name the drop already, #360).
    p = replace(built.problem, activation={})

    def drop(problem):
        [c] = mv.comebacks(problem, "week", ())
        return c.drop

    weakest = drop(replace(p, stash_threshold=None))
    kept = replace(
        p,
        roster=tuple((k, replace(x, status="O") if k == weakest else x) for k, x in p.roster),
        returns={**p.returns, weakest: p.first_day + timedelta(days=2)},
        season_value={**p.season_value, weakest: 100.0},
        stash_threshold=0.0,
    )
    instead = drop(kept)
    assert instead != weakest
    fresh = sl.on_page(replace(built, problem=kept, real=None), {weakest: None}).as_read
    assert dict(fresh.roster)[weakest].status is None
    assert drop(fresh) == instead


# --------------------------------------------------------------------------- the page's slots (#563)
def hurt_in_a_slot(client) -> str:
    """The starter in a starting slot with status O as the roster was read; the slot."""
    everyone_plays(client)
    settled(client)
    slot = steps(client)["yahoo"][str(STARTER)]
    assert slot not in ("BN", "IL")
    roster_said(client, {STARTER: "O"})
    return slot


@pytest.mark.parametrize("status", [None, "O", "Q"])
def test_a_player_moved_to_the_il_since_the_roster_read_never_starts(client, status):
    """The day #563 was found: O in a slot on the roster read, on the IL and cleared by the page
    the run opens. The lineup is set without them, on everyone else's fresh status."""
    hurt_in_a_slot(client)
    page_says(client, {STARTER: "O"}, slots={STARTER: "IL"})
    before = starters(client)
    other = next(k for k in sorted(before) if k != STARTER)
    page_says(client, {STARTER: status, other: "O"}, slots={STARTER: "IL"})
    after = starters(client)
    assert STARTER not in after and other not in after
    s = steps(client)
    assert s["open"] is True and s["reason"] is None
    # The other player's status, news on the same page, still changes the lineup.
    assert s["target"][str(other)] == "BN"
    assert str(STARTER) not in s["target"]
    # No activation comes of it: that is the roster read's.
    assert (s["returns"], s["comebacks"]) == ([], [])
    view = client.get(f"/seasons/{LEAGUE}/lineup").json()
    assert not [a for a in view["alerts"] if a["kind"] == "cleared"]
    # On no day ahead, whatever the page of that day.
    for d in view["days"]:
        assert STARTER not in {x["player"] for x in d["recommended"] or []}
        assert STARTER not in (d["bench"] or [])


def test_the_lineup_alone_reads_the_pages_slots(client):
    hurt_in_a_slot(client)
    before = solved(client)
    page_says(client, {STARTER: None}, slots={STARTER: "IL"})
    assert STARTER not in starters(client)
    assert solved(client) == before


def test_once_the_roster_is_read_again_its_own_slot_counts(client):
    slot = hurt_in_a_slot(client)
    page_says(client, {STARTER: None}, slots={STARTER: "IL"})
    assert STARTER not in starters(client)
    # An older page's IL says nothing against the roster read after it.
    page_says(client, {}, at=NOW - timedelta(hours=1))
    roster_said(client, {STARTER: None}, {STARTER: slot})
    assert STARTER in starters(client)


def test_a_player_activated_since_the_roster_read_is_not_activated_again(client):
    """The other way round: on the IL as the roster was read, on the bench on the page."""
    everyone_plays(client)
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    settled(client)
    before = starters(client)
    page_says(client, {STARTER: None}, slots={STARTER: "BN"})
    s = steps(client)
    assert (s["open"], s["steps"], s["returns"], s["comebacks"]) == (True, [], [], [])
    # They join the lineup once the roster is read; everyone else's is set as before.
    assert starters(client) == before and STARTER not in before
    other = next(iter(sorted(before)))
    page_says(client, {STARTER: None, other: "O"}, slots={STARTER: "BN"})
    s = steps(client)
    assert other not in starters(client) and s["reason"] is None
    assert str(STARTER) not in s["target"]


# --------------------------------------------------------------------------- the moves
def solved(client) -> dict:
    """The league's add/drop answer without its timing."""
    r = client.get(f"/seasons/{LEAGUE}/moves")
    assert r.status_code == 200, r.text
    out = r.json()
    for key in ("search", "budget", "exports"):
        out.pop(key, None)
    return out


def test_the_moves_are_the_same_with_and_without_the_newer_page(client):
    everyone_plays(client)
    settled(client)
    before = solved(client)
    page_says(client, {STARTER: "O", BENCHED: "Q"})
    assert STARTER not in starters(client)
    assert solved(client) == before
