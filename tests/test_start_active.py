"""Yahoo's Start Active Players for the rest of the week (#215): the due route's need rule
(``no_run``, ``week_start``, ``roster_changed``, ``il_moved``, ``lineup_set``), the league's log under
``start_active`` with the roster each run ran on, its checks, the pass record's counts, the
Queue's lines and the digest's words. Nothing here opens a page: the runs are the extension's,
faked.
"""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from pickandroll.api import leagues
from pickandroll.api import season_autopilot as ap
from pickandroll.season import autopilot as qa
from pickandroll.sources.yahoo import public
from tests.schedule_copies import write_copy
from tests.test_moves_queue import DAY, PRIVATE, live_league, queued, settings_file
from tests.test_season import LEAGUE, NOW, season_client, strategy_league

DUE = "/autopilot/start-active/due"
URL = f"/seasons/{LEAGUE}/autopilot/start-active"


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        yield c


def sa_body(**over) -> dict:
    body = {
        "day": "2026-10-21",
        "mode": "dry_run",
        "trigger": "routine_daily",
        "outcome": "would_start",
        "reasons": ["no_run"],
        "page": f"/nba/{LEAGUE}/4?date=2026-10-21",
        "controls": {"button": True, "interval": True, "locked": False},
        "extension": "0.9.0",
    }
    return {**body, **over}


def row(client, league: str = LEAGUE) -> dict | None:
    return next((r for r in client.get(DUE).json()["leagues"] if r["league"] == league), None)


def test_the_due_route_says_which_armed_leagues_want_a_run_and_why(client):
    strategy_league(client)
    r = row(client)
    # Never run: it is due, on today's team page, with my roster as last read.
    assert (r["need"], r["reasons"], r["last"]) == (True, ["no_run"], None)
    assert r["page"] == public.team_url(LEAGUE, 4, DAY) and r["team"] == 4
    assert r["week"] == {"start": "2026-10-19", "end": "2026-10-25"}
    roster = r["roster"]
    assert roster["players"] and roster["held"] == []
    # The private league never shows.
    assert row(client, PRIVATE) is None
    # A dry run that would start records the roster it ran on: nothing is due after it.
    assert client.post(URL, json=sa_body()).status_code == 200
    r = row(client)
    assert (r["need"], r["reasons"]) == (False, [])
    assert r["last"]["outcome"] == "would_start" and r["last"]["trigger"] == "routine_daily"
    # A roster the page showed before a claim landed: the claim's player is the change.
    k = roster["players"][0]
    before = {"players": roster["players"][1:], "held": []}
    assert client.post(URL, json=sa_body(roster=before)).status_code == 200
    r = row(client)
    assert (r["need"], r["reasons"]) == (True, ["roster_changed"])
    assert r["changes"] == {"added": [k], "dropped": [], "held": [], "returned": []}
    # Who is held counts too: a player now on the IL was active at the run.
    held = {"players": roster["players"], "held": [k]}
    assert client.post(URL, json=sa_body(roster=held)).status_code == 200
    assert row(client)["changes"] == {"added": [], "dropped": [], "held": [], "returned": [k]}
    # A run last week leaves the new week due, whatever the roster.
    assert client.post(URL, json=sa_body(day="2026-10-12")).status_code == 200
    assert row(client)["reasons"] == ["week_start"]
    assert client.post(URL, json=sa_body()).status_code == 200
    assert row(client)["need"] is False
    # A skip or a failure is not a run: the league stays as its last run left it.
    assert client.post(URL, json=sa_body(outcome="skipped", reason="no button")).status_code == 200
    assert row(client)["need"] is False
    # A live IL move landed since the run (#214) says so.
    later = (NOW + timedelta(minutes=5)).isoformat()
    ap.append_run(
        client.data_dir, LEAGUE, {"at": later, "mode": "live", "outcome": "moved"}, DAY, ap.IL
    )
    assert row(client)["reasons"] == ["il_moved"]


def test_a_live_lineup_set_since_the_press_wants_one_more(client):
    """A swap sets one day: the press after it carries it to the rest of the week (#289)."""
    strategy_league(client)
    live_league(client)
    started = sa_body(mode="live", outcome="started", message="6 lineups updated")
    assert client.post(URL, json=started).status_code == 200
    assert row(client)["need"] is False

    tomorrow = (DAY + timedelta(days=1)).isoformat()

    def lineup(minutes: int, outcomes: list[str], mode: str = "live", day: str = tomorrow) -> None:
        at = (NOW + timedelta(minutes=minutes)).isoformat()
        steps = [{"outcome": o} for o in outcomes]
        run = {"at": at, "day": day, "mode": mode, "steps": steps}
        ap.append_run(client.data_dir, LEAGUE, run, DAY)

    # Nothing set (a skip, a failure, a dry run's would-set), set before the press, or a set of
    # today, which Today Only could undo with no pass left to fix it: no need.
    lineup(-5, ["set"])
    lineup(5, ["skipped", "failed"])
    lineup(5, ["would_set"], mode="dry_run")
    lineup(5, ["set"], day=DAY.isoformat())
    assert row(client)["need"] is False
    lineup(6, ["set", "skipped"])
    r = row(client)
    assert (r["need"], r["reasons"]) == (True, ["lineup_set"])
    # The press that follows it, its trigger the lineup's, is the run: nothing is due after it.
    client.app.state.seasons.clock = lambda: NOW + timedelta(minutes=7)
    later = sa_body(
        mode="live", outcome="started", trigger="after_lineup", message="6 lineups updated"
    )
    assert client.post(URL, json=later).status_code == 200
    assert row(client)["need"] is False
    assert row(client)["last"]["trigger"] == "after_lineup"


def test_a_league_switched_live_runs_again_and_stop_or_off_wants_none(client):
    strategy_league(client)
    assert client.post(URL, json=sa_body()).status_code == 200
    assert row(client)["need"] is False
    # The dry run's would-start pressed nothing: a live league has not run.
    live_league(client)
    r = row(client)
    assert (r["mode"], r["need"], r["reasons"]) == ("live", True, ["no_run"])
    started = sa_body(mode="live", outcome="started", message="6 lineups updated")
    assert client.post(URL, json=started).status_code == 200
    assert row(client)["need"] is False
    # Yahoo's "Already optimized" is a run as well.
    already = sa_body(mode="live", outcome="already", day="2026-10-12", message="Already optimized")
    assert client.post(URL, json=already).status_code == 200
    assert row(client)["reasons"] == ["week_start"]
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    d = client.get(DUE).json()
    assert d["stop"] is True and d["reason"] == "STOP is on (data/autopilot/STOP)"
    assert all(r["need"] is False for r in d["leagues"])
    stop.unlink()
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert row(client) is None


def test_the_log_refuses_a_crumb_a_dry_press_a_live_would_and_the_private_league(client):
    strategy_league(client)

    def refused(body, code=409, url=URL):
        r = client.post(url, json=body)
        assert r.status_code == code, r.text
        return r.json()["detail"]

    assert "crumb" in refused(sa_body(controls={"crumb": "x"}), 422)
    refused(sa_body(outcome="optimized"), 422)
    refused(sa_body(trigger="monday"), 422)
    assert refused(sa_body(outcome="started")) == "a dry run presses nothing"
    assert refused(sa_body(outcome="already")) == "a dry run presses nothing"
    assert (
        refused(sa_body(mode="live", outcome="started"))
        == "a live run in a league that is not live"
    )
    live_league(client)
    assert "never says would" in refused(sa_body(mode="live"))
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    assert refused(sa_body(mode="live", outcome="started")).startswith("STOP is on")
    assert client.post(URL, json=sa_body(mode="live", outcome="stopped")).status_code == 200
    stop.unlink()
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert refused(sa_body()) == qa.OFF
    priv = f"/seasons/{PRIVATE}/autopilot/start-active"
    assert refused(sa_body(), url=priv) == qa.PRIVATE


# --------------------------------------------------------------------------- either switch (#327)
def lineups_live(client, guard_days: int = 0) -> None:
    """The fixture league's lineups live and its moves on dry_run; ``guard_days`` then raises
    the lineup guard, so it refuses."""
    settings_file(client, {"lineup_live_after": {"dry_run_days": 0, "checked_days": 0}})
    r = client.put(f"/leagues/{LEAGUE}/lineups", json={"mode": "live"})
    assert r.status_code == 200, r.text
    if guard_days:
        needs = {"dry_run_days": guard_days, "checked_days": 0}
        settings_file(client, {"lineup_live_after": needs})


STARTED = {"mode": "live", "outcome": "started", "message": "6 lineups updated"}


def test_moves_live_stays_under_its_own_guard(client):
    strategy_league(client)
    live_league(client)
    r = row(client)
    assert (r["mode"], r["guard"], r["live"]["ok"]) == ("live", "moves", True)
    assert client.post(URL, json=sa_body(**STARTED)).status_code == 200


def test_moves_on_dry_run_with_lineups_live_presses_under_the_lineup_guard(client):
    strategy_league(client)
    assert client.post(URL, json=sa_body()).status_code == 200  # Its would_start of the dry run.
    lineups_live(client)
    r = row(client)
    assert (r["mode"], r["guard"], r["live"]["ok"]) == ("live", "lineups", True)
    # A would_start is no run in the other mode: the need rule, unchanged, asks for the press.
    assert (r["need"], r["reasons"]) == (True, ["no_run"])
    assert client.post(URL, json=sa_body(**STARTED)).status_code == 200
    r = row(client)
    assert r["need"] is False and r["last"]["outcome"] == "started"
    # The moves switch still says dry_run: the claims' side has not moved.
    assert leagues.executor_mode(client.data_dir, LEAGUE, leagues.MOVES)["mode"] == "dry_run"


def test_neither_switch_live_stays_a_dry_run(client):
    strategy_league(client)
    assert (row(client)["mode"], row(client)["guard"]) == ("dry_run", "moves")
    assert client.post(URL, json=sa_body()).status_code == 200
    r = client.post(URL, json=sa_body(**STARTED))
    assert (r.status_code, r.json()["detail"]) == (409, "a live run in a league that is not live")


def test_a_lineup_guard_that_refuses_refuses_the_press(client):
    strategy_league(client)
    lineups_live(client, guard_days=30)
    r = row(client)
    assert (r["mode"], r["guard"], r["live"]["ok"]) == ("live", "lineups", False)
    refused = client.post(URL, json=sa_body(**STARTED))
    assert refused.status_code == 409 and refused.json()["detail"].startswith("live refused")
    # As a moves league under a refusing guard, the page runs dry and says why.
    assert client.post(URL, json=sa_body(reason="live refused")).status_code == 200


def test_moves_off_and_the_private_league_ignore_the_lineups_switch(client):
    strategy_league(client)
    lineups_live(client)
    client.put(f"/leagues/{LEAGUE}/moves", json={"mode": "off"})
    assert row(client) is None
    assert client.post(URL, json=sa_body(**STARTED)).json()["detail"] == qa.OFF
    assert PRIVATE not in [r["league"] for r in client.get(DUE).json()["leagues"]]
    priv = f"/seasons/{PRIVATE}/autopilot/start-active"
    assert client.post(priv, json=sa_body(**STARTED)).json()["detail"] == qa.PRIVATE
    moves = leagues.executor_mode(client.data_dir, PRIVATE, leagues.MOVES)
    assert ap.start_active_mode(client.data_dir, PRIVATE, moves)["mode"] == "off"


def test_the_private_league_stays_off_even_with_a_lineups_key_in_its_file(client):
    # The switch refuses it; a hand-edited file is read as off all the same.
    armed = client.data_dir / "leagues" / PRIVATE / "armed.json"
    armed.write_text(json.dumps({"lineups": "live", "moves": "dry_run"}))
    moves = leagues.executor_mode(client.data_dir, PRIVATE, leagues.MOVES)
    mode = ap.start_active_mode(client.data_dir, PRIVATE, moves)
    assert (mode["mode"], mode["guard"], mode["private"]) == ("off", "moves", True)


def test_stop_holds_a_league_the_lineup_guard_answers_for(client):
    strategy_league(client)
    lineups_live(client)
    stop = ap.stop_path(client.data_dir)
    stop.parent.mkdir(parents=True, exist_ok=True)
    stop.write_text("")
    d = client.get(DUE).json()
    assert d["stop"] is True and all(r["need"] is False for r in d["leagues"])
    r = client.post(URL, json=sa_body(**STARTED))
    assert r.status_code == 409 and r.json()["detail"].startswith("STOP is on")
    stopped = {"mode": "live", "outcome": "stopped"}
    assert client.post(URL, json=sa_body(**stopped)).status_code == 200


def test_the_digest_says_a_press_ran_in_a_league_on_moves_dry_run(client):
    queued(client)
    lineups_live(client)
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    assert client.post(URL, json=sa_body(**STARTED)).status_code == 200
    lines = client.get("/flags/digest").json()["moves_executor"]
    assert lines[0].endswith("0 would be claimed, 0 skipped, 0 failed, Start Active ran in 1.")


def test_the_runs_go_to_the_open_moves_pass_the_queue_and_the_card(client):
    q = queued(client)
    on = [e["id"] for e in q["entries"] if e["queued"]]
    r = client.post(
        "/autopilot/passes",
        json={"kind": "moves", "trigger": "routine", "leagues": [LEAGUE], "entries": on},
    )
    assert r.status_code == 200 and r.json()["start_active"] is None
    assert client.post(URL, json=sa_body(trigger="routine")).status_code == 200
    p = client.get("/autopilot/queue").json()["active"]
    assert p["start_active"] == {
        "would_start": 1,
        "started": 0,
        "already": 0,
        "skipped": 0,
        "failed": 0,
    }
    # The league is not done by it: its add pages come after.
    assert p["leagues"]["done"] == 0 and sum(p["results"].values()) == 0
    # The day's queue and the league's card read the runs from the log.
    q = client.get("/autopilot/queue").json()
    assert q["start_active"][LEAGUE]["outcome"] == "would_start"
    assert q["start_active"][LEAGUE]["roster"]["players"]
    card = client.get(f"/seasons/{LEAGUE}/autopilot/moves").json()
    assert [r["outcome"] for r in card["start_active_today"]] == ["would_start"]
    # The 05:00 daily opens no pass: its run is logged and goes to none.
    assert client.post(URL, json=sa_body(outcome="skipped", reason="no button")).status_code == 200
    assert client.get("/autopilot/queue").json()["active"]["start_active"]["skipped"] == 0


def test_the_digest_counts_the_leagues_it_ran_in_and_names_a_failure(client):
    queued(client)
    client.app.state.seasons.clock = lambda: NOW + timedelta(hours=1)
    assert client.post(URL, json=sa_body()).status_code == 200
    failed = sa_body(outcome="failed", message="An error occurred, please try again")
    assert client.post(URL, json=failed).status_code == 200
    lines = client.get("/flags/digest").json()["moves_executor"]
    assert lines[0].endswith(
        "0 would be claimed, 0 skipped, 0 failed, Start Active would run in 1."
    )
    assert lines[1] == (
        f"- League {LEAGUE}: moves Wed Start Active failed (An error occurred, please try again)"
    )


# --------------------------------------------------------------------------- a sit held (#482)
SLOTS = ["PG", "SG", "Util"]


def sit_run(player: int, tip, after: dict, minutes: int = 1, **step) -> dict:
    """A live lineup run of today that set ``player`` to the bench with nobody in his place."""
    x = {
        "player": player,
        "from_slot": "Util",
        "to_slot": "BN",
        "with": None,
        "tip": tip.isoformat() if tip is not None else None,
        "outcome": "set",
        "control": {"kind": "select", "slot": "Util", "options": ["PG", "Util", "BN"]},
        **step,
    }
    at = (NOW + timedelta(minutes=minutes)).isoformat()
    return {"at": at, "day": DAY.isoformat(), "mode": "live", "steps": [x], "after": after}


def test_a_sit_set_today_holds_the_press_until_his_tip_off(client):
    strategy_league(client)
    live_league(client)
    roster = row(client)["roster"]
    # A claim landed since the last press: a press is due.
    before = {"players": roster["players"][1:], "held": []}
    started = sa_body(mode="live", outcome="started", message="6 lineups updated", roster=before)
    assert client.post(URL, json=started).status_code == 200
    assert (row(client)["need"], row(client)["reasons"]) == (True, ["roster_changed"])
    sat = roster["players"][1]
    tip = NOW + timedelta(hours=2)
    ap.append_run(client.data_dir, LEAGUE, sit_run(sat, tip, {str(sat): "BN"}), DAY)
    r = row(client)
    assert (r["need"], r["reasons"], r["held"]) == (False, ["sit_held"], ["roster_changed"])
    assert r["sits"] == [{"player": sat, "tip": tip.isoformat()}]
    # His game began: the press runs.
    client.app.state.seasons.clock = lambda: tip + timedelta(minutes=1)
    r = row(client)
    assert (r["need"], r["reasons"]) == (True, ["roster_changed"])
    assert "sits" not in r


def test_a_sit_whose_tip_off_nobody_knows_holds_the_press_all_day(client):
    """#556: the route reads who has no tip-off from today's copy."""
    strategy_league(client)
    live_league(client)
    roster = row(client)["roster"]
    before = {"players": roster["players"][1:], "held": []}
    started = sa_body(mode="live", outcome="started", message="6 lineups updated", roster=before)
    assert client.post(URL, json=started).status_code == 200
    sat = roster["players"][1]
    mine = client.get(f"/seasons/{LEAGUE}").json()["roster"]
    team = next(s["player"]["nba_team"] for s in mine if s["player"]["yahoo_id"] == sat)
    folder = client.data_dir / "schedule"
    ap.append_run(client.data_dir, LEAGUE, sit_run(sat, None, {str(sat): "BN"}), DAY)
    write_copy(folder, DAY, [team])
    r = row(client)
    assert (r["need"], r["reasons"]) == (False, ["sit_held"])
    assert r["sits"] == [{"player": sat, "tip": None}]
    # Not on today's schedule: no game to hold it for.
    write_copy(folder, DAY, [])
    r = row(client)
    assert (r["need"], r["reasons"]) == (True, ["roster_changed"])


def test_only_a_sit_start_active_would_undo_holds_the_press(tmp_path):
    league, now = "1", NOW
    tip = now + timedelta(hours=1)

    def held(*rs, slots=SLOTS) -> list:
        for r in rs:
            ap.append_run(tmp_path, league, r, DAY)
        out = ap.sat_today(tmp_path, league, DAY, now, slots)
        for p in (tmp_path / "leagues").glob("*/autopilot/*.json"):
            p.unlink()
        return out

    full = {"1": "PG", "2": "SG", "3": "Util", "9": "BN"}
    # The slot he left is open and he may take it: held.
    assert held(sit_run(9, tip, {"1": "PG", "2": "SG", "9": "BN"})) == [
        {"player": 9, "tip": tip.isoformat()}
    ]
    # Every slot he may take is filled: Start Active leaves him be.
    assert held(sit_run(9, tip, full)) == []
    # An open slot he may not take: the same.
    assert held(sit_run(9, tip, {"1": "PG", "3": "Util", "9": "BN"})) == []
    # No game today (no tip-off), or a game already begun.
    assert held(sit_run(9, None, {"9": "BN"})) == []
    assert held(sit_run(9, now - timedelta(minutes=1), {"9": "BN"})) == []
    # A game today whose tip-off nobody knows (#556) may not have begun: held, with no time.
    ap.append_run(tmp_path, league, sit_run(9, None, {"9": "BN"}), DAY)
    assert ap.sat_today(tmp_path, league, DAY, now, SLOTS, {9}) == [{"player": 9, "tip": None}]
    for p in (tmp_path / "leagues").glob("*/autopilot/*.json"):
        p.unlink()
    # A swap with a player in his place, a step not set, or a dry run.
    assert held(sit_run(9, tip, {"9": "BN"}, **{"with": 4})) == []
    assert held(sit_run(9, tip, {"9": "BN"}, outcome="skipped")) == []
    assert held({**sit_run(9, tip, {"9": "BN"}), "mode": "dry_run"}) == []
    # A later live run of the day started him again.
    again = {**sit_run(9, tip, {"9": "Util"}, minutes=5), "steps": []}
    assert held(sit_run(9, tip, {"9": "BN"}), again) == []
    # Another day's run.
    other = {**sit_run(9, tip, {"9": "BN"}), "day": (DAY + timedelta(days=1)).isoformat()}
    assert held(other) == []
