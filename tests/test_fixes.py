"""The private league's safe lineup fixes over the API (#565): what is fixed, what is refused, the
steps served to the page run and what its log leaves behind, on the fixture league made private. The
page is faked: a set step moves the player on the stored lineup, as a fresh post would."""

from __future__ import annotations

import json
from datetime import timedelta

import pytest

from pickandroll.api import season_approvals as ap
from pickandroll.api import season_fixes as fx
from pickandroll.api import season_lineup
from pickandroll.api.season_knobs import autopilot_dir
from pickandroll.api.seasons import nba_today
from tests.schedule_copies import write_copy
from tests.test_approve_run import clock, page
from tests.test_lineup import lineup_league
from tests.test_lineup_status import (
    TODAY,
    edit,
    everyone_plays,
    page_says,
    roster_said,
    settled,
    tips_known,
)
from tests.test_season import LEAGUE, NOW, season_client
from tests.test_tipcheck import make_private

BASE = "/autopilot/private/fixes"
PUBLIC = "100002"


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        lineup_league(c)
        everyone_plays(c)
        well(c)
        settled(c)
        tips_known(c)
        make_private(c)
        switch(c)
        yield c


def well(client) -> None:
    """Nobody on the roster has a status: each test sets its own."""
    ids = [s["player"]["yahoo_id"] for s in client.get(f"/seasons/{LEAGUE}").json()["roster"]]
    page_says(client, dict.fromkeys(ids))


def switch(client, word="on", **private) -> None:
    path = autopilot_dir(client.data_dir) / "executor.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"private": {"lineup": word, **private}}))


def check(client) -> dict:
    r = client.post(f"{BASE}/check")
    assert r.status_code == 200, r.text
    return r.json()


def steps(client, rid, league=LEAGUE, **params) -> dict:
    r = client.get(f"/seasons/{league}/lineup/steps", params={"fix": rid, **params})
    assert r.status_code == 200, r.text
    return r.json()


def moves(s) -> list[dict]:
    back = [
        {"player": r["player"], "from_slot": r["slot"], "to_slot": "BN", "kind": "return"}
        for r in s["returns"]
    ]
    return back + s["steps"]


def log(client, rid, done, outcome="set", league=LEAGUE, **over):
    body = {
        "day": TODAY,
        "mode": "live",
        "trigger": fx.TRIGGER,
        "slate": rid,
        "outcome": outcome,
        "steps": [{**s, "outcome": outcome} for s in done if outcome != "nothing_to_do"],
        **over,
    }
    return client.post(f"/seasons/{league}/autopilot/lineup", json=body)


def settle(client, rid) -> str:
    r = client.post(f"{BASE}/{rid}/settle")
    assert r.status_code == 200, r.text
    return r.json()["state"]


def make(client, minutes) -> tuple[str, list[dict]]:
    """The next fix run as the page would: its steps set, the page posted again, the log settled."""
    clock(client, NOW + timedelta(minutes=minutes))
    rid = check(client)["run"]["id"]
    done = moves(steps(client, rid))
    assert done
    slots = {s["player"]: s["to_slot"] for s in done}
    slots |= {s["with"]: s["from_slot"] for s in done if s.get("with") is not None}
    page(client, NOW + timedelta(minutes=minutes + 1), slots=slots)
    clock(client, NOW + timedelta(minutes=minutes + 1))
    assert log(client, rid, done).status_code == 200
    assert settle(client, rid) == "set"
    return rid, done


def slots(client) -> dict[int, str]:
    days = client.get(f"/seasons/{LEAGUE}/lineup").json()["days"]
    day = next(d for d in days if d["date"] == TODAY)
    return {x["player"]: x["slot"] for x in day["yahoo"]["slots"]}


def one(client, *where) -> int:
    return next(k for k, s in slots(client).items() if s in where)


def starter(client) -> int:
    """The shooting guard: a bench player with a game can take the spot."""
    return one(client, "SG")


def held_open(client) -> int:
    held = client.get(f"/seasons/{LEAGUE}/lineup").json()["held"]
    return held["open"]["IL"]


# --------------------------------------------------------------------------- the switch
@pytest.mark.parametrize(
    "raw", [None, "{", "[]", "{}", '{"private": {"approve": "on"}}', '{"private": {"lineup": 1}}']
)
def test_off_unless_the_file_says_so(client, raw):
    roster_said(client, {starter(client): "O"})
    path = autopilot_dir(client.data_dir) / "executor.json"
    path.unlink() if raw is None else path.write_text(raw)
    out = check(client)
    assert (out["mode"], out["run"], out["push"]) == ("off", None, [])
    assert not fx.day_path(client.data_dir, nba_today(NOW)).exists()


def test_a_lineup_with_nothing_wrong_is_left_alone(client):
    out = check(client)
    assert out["run"] is None and out["reason"] is None


# --------------------------------------------------------------------------- the three kinds
def test_a_starter_ruled_out_goes_to_the_open_il_slot_then_the_bench_fills_the_spot(client):
    k = starter(client)
    was = slots(client)[k]
    roster_said(client, {k: "O"})
    assert held_open(client) > 0
    _, done = make(client, 0)
    assert [(s["player"], s["from_slot"], s["to_slot"], s["with"]) for s in done] == [
        (k, was, "IL", None)
    ]
    _, done = make(client, 2)
    assert all(s["player"] != k for s in done) and done[0]["to_slot"] != "BN"
    after = slots(client)
    assert after[k] == "IL"
    assert sum(s not in ("BN", "IL", "IL+") for s in after.values()) == 10
    clock(client, NOW + timedelta(minutes=5))
    out = check(client)
    assert out["run"] is None and [p["title"][:16] for p in out["push"]] == ["Lineup changed: "] * 2
    assert " to IL" in out["push"][0]["markdown"] and "is O" in out["push"][0]["markdown"]


def test_the_steps_count_the_il_slots_so_the_page_check_can_find_one_open(client):
    k = starter(client)
    roster_said(client, {k: "O"})
    s = steps(client, check(client)["run"]["id"])
    assert s["slots"].count("IL") > sum(x == "IL" for x in s["yahoo"].values())
    assert s["mode"] == "live" and s["target"] == {str(k): "IL"}


def test_a_healthy_player_comes_off_il_to_the_bench_when_a_spot_is_open(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    s = steps(client, check(client)["run"]["id"])
    assert [(r["player"], r["slot"]) for r in s["returns"]] == [(k, "IL")] and s["steps"] == []
    make(client, 15)
    assert slots(client)[k] == "BN"


def test_an_empty_spot_and_a_starter_with_no_game_are_filled_from_the_bench(client):
    k = starter(client)
    team = client.get(f"/seasons/{LEAGUE}/lineup").json()["players"][str(k)]["nba_team"]

    def off(parts):
        days = parts["schedule"]["data"]["days"]
        days[TODAY] = [t for t in days[TODAY] if t != team]

    edit(client, off)
    tip = (NOW + timedelta(hours=6)).isoformat()
    teams = {
        p["nba_team"]
        for p in client.get(f"/seasons/{LEAGUE}/lineup").json()["players"].values()
        if p["nba_team"] != team
    }
    write_copy(client.data_dir / "schedule", nba_today(NOW), teams, dict.fromkeys(teams, tip))
    _, done = make(client, 0)
    assert k in {s["with"] for s in done} | {s["player"] for s in done}
    assert slots(client)[k] == "BN"
    [row] = fx.read_day(client.data_dir, nba_today(NOW))
    assert row["kind"] == "idle" and "has no game today" in row["why"]


# --------------------------------------------------------------------------- the refusals
def refused(client) -> str | None:
    out = check(client)
    assert out["run"] is None and out["push"] == []
    return out["reason"]


@pytest.mark.parametrize("status", ["Q", "GTD", "D", "P"])
def test_a_starter_who_may_play_is_never_moved(client, status):
    roster_said(client, {starter(client): status})
    assert refused(client) is None


@pytest.mark.parametrize(("status", "runs"), [("GTD", False), ("INJ", True)])
def test_a_player_who_may_play_is_never_put_on_il_plus(client, monkeypatch, status, runs):
    """IL+ takes a game-time decision: only one who is out goes there."""
    k = one(client, "BN")
    real = type(client.app.state.seasons)._obvious

    def fits(self, league, lineup=None):
        items, view = real(self, league, lineup)
        held = {**view["held"], "open": {"IL+": 1}}
        item = {"key": f"il:{k}", "kind": "il", "player": k, "slot": "IL+", "status": status}
        return [*items, {**item, "today": False, "tip": None}], {**view, "held": held}

    monkeypatch.setattr(type(client.app.state.seasons), "_obvious", fits)
    assert (check(client)["run"] is not None) is runs


def test_a_questionable_player_stays_on_il(client):
    k = one(client, "BN")
    roster_said(client, {k: "Q"}, {k: "IL"})
    assert refused(client) is None


def test_a_healthy_player_whose_return_needs_a_drop_is_not_moved(client, monkeypatch):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    real = type(client.app.state.seasons)._obvious

    def needs(self, league, lineup=None):
        items, view = real(self, league, lineup)
        return [{**x, "drop": 1} if x["kind"] == "cleared" else x for x in items], view

    monkeypatch.setattr(type(client.app.state.seasons), "_obvious", needs)
    assert refused(client) is None


def test_more_injured_players_than_open_slots_is_the_users_choice(client):
    out = [k for k, s in slots(client).items() if s in ("BN", "PG")]
    assert len(out) == held_open(client) + 1
    roster_said(client, dict.fromkeys(out, "O"))
    assert refused(client) is None


def test_a_day_with_a_sit_on_record_is_left_alone(client, monkeypatch):
    roster_said(client, {starter(client): "O"})
    monkeypatch.setattr(season_lineup, "sits_read", lambda _: {nba_today(NOW): frozenset({1})})
    assert "sit on record" in refused(client)


def test_a_player_whose_game_began_or_starts_at_an_unknown_time_is_left_alone(client):
    k = starter(client)
    roster_said(client, {k: "O"})
    teams = {p["nba_team"] for p in _players(client).values()}
    folder, tip = client.data_dir / "schedule", (NOW + timedelta(hours=6)).isoformat()
    write_copy(folder, nba_today(NOW), teams, {})
    assert refused(client) is None
    write_copy(folder, nba_today(NOW), teams, dict.fromkeys(teams, tip))
    clock(client, NOW + timedelta(hours=6, minutes=1))
    assert refused(client) is None


def _players(client) -> dict:
    return client.get(f"/seasons/{LEAGUE}/lineup").json()["players"]


def test_no_schedule_no_fix(client):
    roster_said(client, {starter(client): "O"})
    for f in (client.data_dir / "schedule").glob("*"):
        f.unlink()
    assert "games are not read" in refused(client)


def _request(client, player, state) -> None:
    path = ap.day_path(client.data_dir, nba_today(NOW))
    path.parent.mkdir(parents=True, exist_ok=True)
    row = {
        "id": "0a1b2c3d",
        "league": LEAGUE,
        "player": player,
        "state": state,
        "drop": None,
        "names": {},
        "answered_at": None,
        "ends_at": (NOW + timedelta(hours=6)).isoformat(),
    }
    path.write_text(json.dumps({"requests": [row]}))


@pytest.mark.parametrize("state", ["open", "skipped", "approved"])
def test_a_comeback_the_user_was_asked_about_is_left_to_them(client, state):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    switch(client, approve="on")
    assert check(client)["run"] is not None
    fx.day_path(client.data_dir, nba_today(NOW)).unlink()
    _request(client, k, state)
    why = refused(client)
    assert (why is not None and "approved comeback" in why) == (state == "approved")


def test_stop_and_a_file_that_does_not_read_run_nothing(client):
    roster_said(client, {starter(client): "O"})
    rid = check(client)["run"]["id"]
    stop = autopilot_dir(client.data_dir) / "STOP"
    stop.write_text("")
    assert refused(client) == "STOP is on"
    s = steps(client, rid)
    assert (s["mode"], s["stop"], s["steps"]) == ("off", True, [])
    stop.unlink()
    fx.day_path(client.data_dir, nba_today(NOW)).write_text("{")
    assert client.post(f"{BASE}/check").status_code == 500
    assert steps(client, rid)["mode"] == "off"


def test_the_id_opens_nothing_else_and_every_other_route_still_refuses(client):
    roster_said(client, {starter(client): "O"})
    rid = check(client)["run"]["id"]
    done = moves(steps(client, rid))
    plain = client.get(f"/seasons/{LEAGUE}/lineup/steps").json()
    assert plain["reason"] == "the private league is never touched" and plain["steps"] == []
    for bad in ("00000000", "x", ""):
        assert (steps(client, bad)["mode"], steps(client, bad)["steps"]) == ("off", [])
    s = steps(client, rid, league=PUBLIC)
    assert (s["mode"], s["steps"], s["returns"]) == ("off", [], [])
    tomorrow = (nba_today(NOW) + timedelta(days=1)).isoformat()
    assert steps(client, rid, date=tomorrow)["mode"] == "off"
    # As an approval's id, and under any other trigger or in another league's log.
    a = client.get(f"/seasons/{LEAGUE}/lineup/steps", params={"approval": rid}).json()
    assert (a["mode"], a["steps"]) == ("off", [])
    for trigger in ("routine", "routine_late", "routine_moves", "routine_tip", "panel"):
        assert log(client, rid, done, trigger=trigger).status_code == 409, trigger
    assert log(client, rid, done, trigger="routine_approved").status_code == 409
    assert log(client, "00000000", done).status_code == 409
    assert log(client, rid, done, league=PUBLIC).status_code == 409
    # The switch turned off, or to watch, before the page asks.
    for word in ("off", "watch"):
        switch(client, word)
        assert (steps(client, rid)["mode"], steps(client, rid)["steps"]) == ("off", [])


def test_a_roster_changed_before_the_click_serves_no_step(client):
    k = starter(client)
    roster_said(client, {k: "O"})
    rid = check(client)["run"]["id"]
    roster_said(client, {k: None})
    s = steps(client, rid)
    assert (s["open"], s["steps"], s["returns"], s["reason"]) == (True, [], [], "no longer needed")
    log(client, rid, [], "nothing_to_do")
    assert settle(client, rid) == "gone"
    assert check(client)["push"] == []


def test_a_stale_out_never_benches_a_starter_the_page_shows_healthy(client):
    """The pool still says out: the page the run has just posted decides."""
    k = starter(client)

    def stale(parts):
        for key, part in parts.items():
            if key.startswith("lineup/4/") or key == "roster/4":
                for s in part["data"]["spots"]:
                    if s["player"]["yahoo_id"] == k:
                        s["player"]["status"] = "O"

    edit(client, stale)
    rid = check(client)["run"]["id"]
    page_says(client, {k: None}, at=NOW + timedelta(minutes=1))
    clock(client, NOW + timedelta(minutes=2))
    s = steps(client, rid)
    assert (s["steps"], s["returns"], s["reason"]) == ([], [], "no longer needed")


# --------------------------------------------------------------------------- once a day
def test_a_change_the_user_undid_is_not_made_again(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    make(client, 0)
    page(client, NOW + timedelta(minutes=30), slots={k: "IL"})
    clock(client, NOW + timedelta(minutes=31))
    assert check(client)["run"] is None


def test_a_player_a_fix_started_and_the_user_benched_is_not_started_again(client, monkeypatch):
    k = starter(client)
    roster_said(client, {k: "O"})
    monkeypatch.setattr(fx.auto, "IL_SLOTS", ())  # no IL move: the out starter is replaced
    _, done = make(client, 0)
    [row] = fx.read_day(client.data_dir, nba_today(NOW))
    [new] = row["starts"]
    # Benched by hand, the spot left empty: not theirs again, nor another bench player's.
    page(client, NOW + timedelta(minutes=30), slots={new: "BN"})
    clock(client, NOW + timedelta(minutes=31))
    out = check(client)
    rows = fx.read_day(client.data_dir, nba_today(NOW))
    assert slots(client)[new] == "BN" and any(s["to_slot"] == "SG" for s in done)
    assert out["run"] is None and len(rows) == 1


def test_a_player_a_fix_started_who_is_ruled_out_later_is_replaced_too(client, monkeypatch):
    k = starter(client)
    roster_said(client, {k: "O"})
    monkeypatch.setattr(fx.auto, "IL_SLOTS", ())
    make(client, 0)
    [new] = fx.read_day(client.data_dir, nba_today(NOW))[0]["starts"]
    roster_said(client, {new: "O"})
    make(client, 20)
    assert slots(client)[new] == "BN"
    [other] = fx.read_day(client.data_dir, nba_today(NOW))[1]["starts"]
    assert other != new
    # The app benched them itself: a third one ruled out is still replaced, if anybody can.
    roster_said(client, {other: "O", k: None})
    make(client, 40)


@pytest.mark.parametrize("outcome", ["failed", "skipped"])
def test_a_click_not_confirmed_is_final_and_one_never_made_is_tried_three_times(client, outcome):
    roster_said(client, {starter(client): "O"})
    seen = []
    for n in range(4):
        clock(client, NOW + timedelta(minutes=11 * n))
        out = check(client)
        if out["run"] is None:
            break
        rid = out["run"]["id"]
        # Not again in the same pass.
        done = moves(steps(client, rid))
        log(client, rid, done, outcome, reason="Yahoo said no")
        seen.append(settle(client, rid))
        assert (check(client)["run"] or {}).get("id") != rid
    first = fx.read_day(client.data_dir, nba_today(NOW))[0]
    if outcome == "failed":
        assert first["state"] == "failed"
        [push] = [p for p in check(client)["push"] if p["id"] == first["id"]]
        assert "not confirmed" in push["title"] and "Yahoo said no" in push["markdown"]
    else:
        assert first["state"] == "left" or seen.count("open") >= 2
        assert check(client)["push"] == []


def test_a_run_whose_log_was_lost_counts_as_made_once_the_item_is_gone(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid = check(client)["run"]["id"]
    assert settle(client, rid) == "open"
    page(client, NOW + timedelta(minutes=1), slots={k: "BN"})
    clock(client, NOW + timedelta(minutes=2))
    [push] = check(client)["push"]
    assert push["id"] == rid and "was not read" in push["markdown"]


def cut_short(client, *, logged) -> tuple[str, int]:
    """A fix made on the page whose run never got to settle: a healthy player off IL."""
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid = check(client)["run"]["id"]
    done = moves(steps(client, rid))
    page(client, NOW + timedelta(minutes=1), slots={k: "BN"})
    clock(client, NOW + timedelta(minutes=2))
    if logged:
        assert log(client, rid, done).status_code == 200
    return rid, k


@pytest.mark.parametrize("held", [None, "STOP", "off"])
@pytest.mark.parametrize("logged", [True, False])
def test_a_change_made_and_never_settled_is_pushed_once_and_not_made_again(client, logged, held):
    """The run died after the click, or the settle did not answer. STOP and the switch off hold
    the clicks, never the word that a change was made."""
    rid, k = cut_short(client, logged=logged)
    if held == "STOP":
        (autopilot_dir(client.data_dir) / "STOP").write_text("")
    elif held == "off":
        switch(client, "off")
    out = check(client)
    [push] = out["push"]
    [row] = fx.read_day(client.data_dir, nba_today(NOW))
    assert (out["run"], push["id"], row["state"]) == (None, rid, "set" if logged else "unread")
    assert ("Lineup changed" if logged else "not confirmed") in push["title"]
    assert client.post(f"{BASE}/{rid}/pushed").status_code == 200
    # Lifted, and undone by the user: the app leaves it alone, and does not push again.
    (autopilot_dir(client.data_dir) / "STOP").unlink(missing_ok=True)
    switch(client)
    for minutes in (20, 60):
        page(client, NOW + timedelta(minutes=minutes), slots={k: "IL"})
        clock(client, NOW + timedelta(minutes=minutes + 1))
        out = check(client)
        assert (out["run"], out["push"]) == (None, [])


def test_a_logged_run_never_settled_is_not_made_again_when_undone_before_the_next_look(client):
    rid, k = cut_short(client, logged=True)
    page(client, NOW + timedelta(minutes=20), slots={k: "IL"})
    clock(client, NOW + timedelta(minutes=21))
    out = check(client)
    assert out["run"] is None and [p["id"] for p in out["push"]] == [rid]


def test_an_older_runs_log_does_not_hide_a_later_lost_one(client):
    """The first run clicked nothing and said so; the second made the change and its log was lost."""
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid = check(client)["run"]["id"]
    log(client, rid, moves(steps(client, rid)), "skipped")
    clock(client, NOW + timedelta(minutes=11))
    assert check(client)["run"]["id"] == rid
    page(client, NOW + timedelta(minutes=12), slots={k: "BN"})
    clock(client, NOW + timedelta(minutes=13))
    [push] = check(client)["push"]
    assert push["id"] == rid and "not confirmed" in push["title"]


def test_an_older_runs_log_is_not_read_as_the_new_ones(client):
    """Nothing to do at first, then the item came back: the second run's log is still to come."""
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid = check(client)["run"]["id"]
    log(client, rid, [], "nothing_to_do")
    assert settle(client, rid) == "gone"
    clock(client, NOW + timedelta(minutes=11))
    assert check(client)["run"]["id"] == rid
    assert settle(client, rid) == "open"


def test_an_item_not_seen_because_the_day_is_closed_is_not_taken_for_a_lost_run(
    client, monkeypatch
):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    assert check(client)["run"] is not None
    # The day's games are not read, so the list may lack the item: nothing says it was made.
    monkeypatch.setattr(fx, "closed", lambda service, t: "the day's games are not read")
    monkeypatch.setattr(type(client.app.state.seasons), "_obvious", no_items(client))
    assert check(client)["push"] == []
    [row] = fx.read_day(client.data_dir, nba_today(NOW))
    assert row["state"] == "open"


def no_items(client):
    real = type(client.app.state.seasons)._obvious
    return lambda self, league, lineup=None: ([], real(self, league, lineup)[1])


def test_switched_off_with_a_push_owed_makes_no_other_fix(client):
    rid, _ = cut_short(client, logged=True)
    roster_said(client, {starter(client): "O"})
    switch(client, "off")
    out = check(client)
    assert out["run"] is None and [p["id"] for p in out["push"]] == [rid]
    assert len(fx.read_day(client.data_dir, nba_today(NOW))) == 1


def test_a_page_that_never_logs_is_handed_out_three_times_at_most(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    runs = []
    for n in range(5):
        clock(client, NOW + timedelta(minutes=11 * n))
        runs.append(check(client)["run"] is not None)
    assert runs == [True, True, True, False, False]


def test_the_owed_route_hands_out_no_fix(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    r = client.post(f"{BASE}/owed")
    assert r.status_code == 200 and (r.json()["run"], r.json()["push"]) == (None, [])
    assert fx.read_day(client.data_dir, nba_today(NOW)) == []


def test_a_push_goes_out_once(client):
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid, _ = make(client, 0)
    assert [p["id"] for p in check(client)["push"]] == [rid]
    assert client.post(f"{BASE}/{rid}/pushed").status_code == 200
    assert check(client)["push"] == []
    assert client.post(f"{BASE}/00000000/pushed").status_code == 404


# --------------------------------------------------------------------------- watch
def test_watch_serves_a_dry_run_logs_it_once_and_pushes_nothing(client):
    switch(client, "watch")
    k = one(client, "BN")
    roster_said(client, {k: None}, {k: "IL"})
    rid = check(client)["run"]["id"]
    s = steps(client, rid)
    # A return is served as a step here: a dry run logs steps alone.
    assert (s["mode"], s["live"], s["returns"]) == ("dry_run", None, [])
    assert [(x["player"], x["to_slot"]) for x in s["steps"]] == [(k, "BN")]
    log(client, rid, s["steps"], "would_set", mode="dry_run")
    assert settle(client, rid) == "watched"
    clock(client, NOW + timedelta(minutes=30))
    out = check(client)
    assert (out["run"], out["push"]) == (None, [])
    # Turned on later the same day, the change is still to make, under its own id.
    switch(client)
    assert check(client)["run"]["id"] != rid


def test_the_warning_does_not_name_what_a_fix_has_just_made(client):
    roster_said(client, {starter(client): "O"})
    make(client, 0)
    make(client, 2)
    r = client.get("/autopilot/private/warn")
    assert r.status_code == 200 and r.json()["items"] == [] and r.json()["push"] is None
