"""The private league's approvals over the API (#565): asked, shown, answered, clicked through and
settled, on the fixture league made private. The runs are the extension's, faked: nothing here opens
a page, clicks or reaches ntfy."""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest

from pickandroll.api import season_approvals as ap
from pickandroll.api import season_approve_run as run
from pickandroll.api import season_autopilot as auto
from pickandroll.api.season_knobs import autopilot_dir
from pickandroll.api.seasons import nba_today
from tests.test_lineup_status import TODAY, edit
from tests.test_obvious import on_the_il, warn
from tests.test_season import LEAGUE, NOW, season_client

BASE = "/autopilot/private/approvals"
TIP = NOW + timedelta(hours=6)


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        yield c


def switch(client, word="on") -> None:
    path = autopilot_dir(client.data_dir) / "executor.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"private": {"approve": word}}))


def clock(client, at) -> None:
    client.app.state.seasons.clock = lambda: at


def check(client) -> dict:
    r = client.post(f"{BASE}/check")
    assert r.status_code == 200, r.text
    return r.json()


def request(client) -> dict:
    [r] = ap.read_day(client.data_dir, nba_today(NOW))
    return r


@pytest.fixture
def asked(client):
    """A healthy player on the IL of a full roster, with a game tonight, and the request made."""
    well, _ = on_the_il(client, full=True)
    switch(client)
    out = check(client)
    return well, request(client), out


def reply(client, r, word="approve", code=None):
    code = code or (r["skip"] if word == "skip" else r["options"][0]["code"])
    return client.post(f"{BASE}/{r['id']}/answer", json={"answer": word, "code": code})


def steps(client, r, **params) -> dict:
    a = client.get(f"/seasons/{LEAGUE}/lineup/steps", params={"approval": r["id"], **params})
    assert a.status_code == 200, a.text
    return a.json()


def drop_run(client, r, outcome="dropped", **over):
    body = {
        "day": TODAY,
        "mode": "live",
        "trigger": run.TRIGGER,
        "outcome": outcome,
        "entry": auto.comeback_entry(r["player"]),
        "player": r["options"][0]["drop"],
        **over,
    }
    return client.post(f"/seasons/{LEAGUE}/autopilot/drop", json=body)


def lineup_run(client, r, step, outcome="set", **over):
    body = {
        "day": TODAY,
        "mode": "live",
        "trigger": run.TRIGGER,
        "slate": r["id"],
        "outcome": outcome,
        "steps": [{"outcome": outcome, **step}],
        **over,
    }
    return client.post(f"/seasons/{LEAGUE}/autopilot/lineup", json=body)


def back(r) -> dict:
    return {
        "player": r["player"],
        "from_slot": "IL",
        "to_slot": "BN",
        "kind": "return",
        "drop": r["options"][0]["drop"],
    }


def page(client, at, gone=None, slots=None) -> None:
    """Today's page of my team as the extension posts it again at ``at``."""

    def change(parts):
        part = parts[f"lineup/4/{TODAY}"]
        part["fetched_at"] = at.isoformat()
        part["data"]["spots"] = [
            {**s, "slot": (slots or {}).get(s["player"]["yahoo_id"], s["slot"])}
            for s in part["data"]["spots"]
            if s["player"]["yahoo_id"] != gone
        ]

    edit(client, change)


def settle(client, r) -> str:
    a = client.post(f"{BASE}/{r['id']}/settle")
    assert a.status_code == 200, a.text
    return a.json()["state"]


# --------------------------------------------------------------------------- asking
def test_off_by_default_nothing_is_asked_shown_or_served(client):
    on_the_il(client, full=True)
    out = check(client)
    assert out["on"] is False and out["push"] == [] and out["run"] == []
    assert client.get(BASE).json()["requests"] == []
    assert ap.read_day(client.data_dir, nba_today(NOW)) == []


def test_a_comeback_that_costs_a_game_is_asked_with_its_drops(client, asked):
    well, r, out = asked
    alerts = client.get(f"/seasons/{LEAGUE}/lineup").json()["alerts"]
    drop = next(a["drop"] for a in alerts if a["player"] == well)
    assert r["player"] == well and r["options"][0]["drop"] == drop
    assert len(r["options"]) == 3 and datetime.fromisoformat(r["ends_at"]) == TIP
    [push] = out["push"]
    assert push["stage"] == "asked" and "Approve?" in push["title"]
    assert "open the app: Approvals" in push["markdown"] and "http" not in push["markdown"]
    assert out["run"] == []
    said = json.dumps(out)
    assert not any(c in said for c in [r["skip"], *(o["code"] for o in r["options"])])


def test_a_protected_player_is_never_offered(client, monkeypatch):
    on_the_il(client, full=True)
    switch(client)
    check(client)
    first = [o["drop"] for o in request(client)["options"]]
    ap.day_path(client.data_dir, nba_today(NOW)).unlink()
    service = client.app.state.seasons
    real = service._comeback_protected
    monkeypatch.setattr(service, "_comeback_protected", lambda *a: real(*a) | set(first[1:]))
    check(client)
    offered = {o["drop"] for o in request(client)["options"]}
    assert offered and not offered & set(first[1:])
    ap.day_path(client.data_dir, nba_today(NOW)).unlink()
    monkeypatch.setattr(service, "_comeback_protected", lambda *a: None)
    check(client)
    assert ap.read_day(client.data_dir, nba_today(NOW)) == []


def test_a_drop_the_season_guard_refuses_is_warned_of_and_not_asked(client, monkeypatch):
    well, _ = on_the_il(client, full=True)
    switch(client)
    # Only here: the engine itself falls back to a refused drop when it may choose no other.
    refuses = SimpleNamespace(
        activation_worth=lambda *a: lambda k, d: -1.0, three_value=run.season_moves.three_value
    )
    monkeypatch.setattr(run, "season_moves", refuses)
    out = check(client)
    assert out["push"] == [] and ap.read_day(client.data_dir, nba_today(NOW)) == []
    assert f"cleared:{well}" in {x["key"] for x in warn(client)["push"]["items"]}


def test_the_request_takes_the_place_of_the_players_warning(client):
    well, _ = on_the_il(client, full=True)
    assert f"cleared:{well}" in {x["key"] for x in warn(client)["push"]["items"]}
    switch(client)
    check(client)
    push = warn(client)["push"]
    assert push is None or f"cleared:{well}" not in {x["key"] for x in push["items"]}


def test_a_push_that_went_out_is_not_due_again(client, asked):
    _, r, _ = asked
    assert client.post(f"{BASE}/{r['id']}/pushed", json={"stage": "asked"}).status_code == 200
    assert check(client)["push"] == []
    clock(client, TIP - timedelta(minutes=33))
    assert [p["stage"] for p in check(client)["push"]] == ["reminder"]


# --------------------------------------------------------------------------- the page
def test_the_page_shows_each_choice_with_its_code_and_a_get_approves_nothing(client, asked):
    _, r, _ = asked
    for _ in range(2):
        a = client.get(BASE)
        assert a.headers["cache-control"] == "no-store"
        [shown] = a.json()["requests"]
        assert shown["state"] == "open" and len(shown["options"]) == 3
        assert shown["options"][0]["code"] == r["options"][0]["code"]
        assert "today" in shown["options"][0]["start"]
    assert request(client)["state"] == "open"
    url = f"{BASE}/{r['id']}/answer"
    assert client.get(url).status_code == 405
    code = r["options"][0]["code"]
    assert client.post(url, params={"answer": "approve", "code": code}).status_code == 422
    assert request(client)["state"] == "open"


def test_a_closed_request_shows_no_code(client, asked):
    _, r, _ = asked
    assert reply(client, r).status_code == 200
    [shown] = client.get(BASE).json()["requests"]
    assert shown["state"] == "approved" and shown["options"] == [] and shown["skip"] is None
    assert shown["drop"]


def test_a_request_past_its_end_shows_as_expired(client, asked):
    clock(client, TIP)
    [shown] = client.get(BASE).json()["requests"]
    assert shown["state"] == "expired" and shown["options"] == [] and shown["skip"] is None


# --------------------------------------------------------------------------- answering
def test_the_answers_refusals_over_the_api(client, asked):
    _, r, _ = asked
    assert reply(client, r, code="nope").status_code == 403
    assert reply(client, {**r, "id": "00000000"}).status_code == 404
    assert reply(client, {**r, "id": "../../x"}).status_code in (404, 422)
    stop = auto.stop_path(client.data_dir)
    stop.touch()
    a = reply(client, r)
    assert a.status_code == 409 and "STOP" in a.json()["detail"]
    stop.unlink()
    assert reply(client, r).status_code == 200
    a = reply(client, r)
    assert a.status_code == 409 and "closed: approved" in a.json()["detail"]


def test_a_roster_changed_by_hand_refuses_the_approve(client, asked):
    _, r, _ = asked
    page(client, NOW + timedelta(minutes=1), slots={r["player"]: "BN"})
    a = reply(client, r)
    assert a.status_code == 409 and "no longer on IL" in a.json()["detail"]
    assert request(client)["state"] == "changed"


def test_a_drop_gone_from_the_page_refuses_the_approve(client, asked):
    _, r, _ = asked
    page(client, NOW + timedelta(minutes=1), gone=r["options"][0]["drop"])
    a = reply(client, r)
    assert a.status_code == 409 and "player to drop" in a.json()["detail"]


# --------------------------------------------------------------------------- the steps
def test_only_an_approved_requests_id_gets_steps(client, asked):
    _, r, _ = asked
    # The private league stays closed to every other caller.
    plain = client.get(f"/seasons/{LEAGUE}/lineup/steps").json()
    assert plain["reason"] == "the private league is never touched" and not plain["comebacks"]
    s = steps(client, r)
    assert (s["mode"], s["comebacks"]) == ("off", []) and "not approved: open" in s["reason"]
    reply(client, r)
    plain = client.get(f"/seasons/{LEAGUE}/lineup/steps").json()
    assert plain["reason"] == "the private league is never touched" and not plain["comebacks"]
    for bad in ("00000000", "x", ""):
        s = steps(client, {**r, "id": bad})
        assert (s["mode"], s["comebacks"], s["steps"]) == ("off", [], [])
    a = client.get("/seasons/100002/lineup/steps", params={"approval": r["id"]}).json()
    assert (a["mode"], a["comebacks"]) == ("off", [])
    s = steps(client, r, date=(nba_today(NOW) + timedelta(days=1)).isoformat())
    assert (s["mode"], s["comebacks"]) == ("off", [])


def test_the_id_opens_nothing_for_a_public_league_a_pass_or_the_panel(client, asked):
    _, r, _ = asked
    reply(client, r)
    # Another league, a public one, asked with the id: refused, not its own steps.
    public = client.get("/seasons/100002/lineup/steps", params={"approval": r["id"]}).json()
    assert (public["mode"], public["comebacks"], public["steps"]) == ("off", [], [])
    # A public pass or the panel logging a run in the private league, the id as its slate.
    for trigger in ("routine", "routine_late", "routine_moves", "routine_tip", "panel"):
        assert lineup_run(client, r, back(r), trigger=trigger).status_code == 409, trigger
    for trigger in ("routine", "routine_late", "routine_evening", "routine_moves", "panel"):
        assert drop_run(client, r, trigger=trigger).status_code == 409, trigger
    # And the approved trigger in another league.
    body = {
        "day": TODAY,
        "mode": "live",
        "trigger": run.TRIGGER,
        "outcome": "set",
        "slate": r["id"],
    }
    assert client.post("/seasons/100002/autopilot/lineup", json=body).status_code == 409
    due = client.get(f"/seasons/{LEAGUE}/autopilot/moves/due").json()
    assert due["mode"] == "off" and not due.get("drop_first")


def test_the_marker_never_outlives_an_approved_request(client, asked):
    _, r, _ = asked
    for state in (ap.DONE, ap.FAILED, ap.CHANGED, ap.EXPIRED):
        path = ap.day_path(client.data_dir, nba_today(NOW))
        body = json.loads(path.read_text())
        body["requests"][0].update(
            state="approved", drop=r["options"][0]["drop"], answered_at=NOW.isoformat()
        )
        path.write_text(json.dumps(body))
        ap.run_path(client.data_dir).touch()
        ap.finish(client.data_dir, nba_today(NOW), NOW, r["id"], state)
        assert not ap.run_path(client.data_dir).exists(), state


def test_an_approved_request_runs_drop_move_start_and_is_done(client, asked):
    _, r, _ = asked
    drop = r["options"][0]["drop"]
    assert not ap.run_path(client.data_dir).exists()
    reply(client, r)
    assert ap.run_path(client.data_dir).exists()
    [go] = check(client)["run"]
    assert go["id"] == r["id"] and go["page"].endswith(f"#pickandroll-lineup-approved@{r['id']}")

    s = steps(client, r)
    [c] = s["comebacks"]
    assert (c["stage"], c["player"], c["drop"]) == ("drop", r["player"], drop)
    assert s["mode"] == "live" and s["live"]["ok"] and s["steps"] == [] and s["returns"] == []

    clock(client, NOW + timedelta(minutes=2))
    assert drop_run(client, r).status_code == 200
    s = steps(client, r)
    assert s["comebacks"] == [] and "no read since" in s["reason"]
    page(client, NOW + timedelta(minutes=3), gone=drop)
    clock(client, NOW + timedelta(minutes=3))
    s = steps(client, r)
    assert [c["stage"] for c in s["comebacks"]] == ["move"] and s["steps"] == []

    clock(client, NOW + timedelta(minutes=4))
    assert lineup_run(client, r, back(r)).status_code == 200
    page(client, NOW + timedelta(minutes=5), slots={r["player"]: "BN"})
    clock(client, NOW + timedelta(minutes=5))
    s = steps(client, r)
    assert s["comebacks"] == []
    if s["steps"]:
        mine = next(x for x in s["steps"] if x["player"] == r["player"])
        assert s["target"][str(r["player"])] == mine["to_slot"] != "BN"
        assert lineup_run(client, r, mine).status_code == 200
    assert settle(client, r) == "done"
    assert not ap.run_path(client.data_dir).exists()
    out = check(client)
    assert [p["stage"] for p in out["push"]] == ["result"] and "Done" in out["push"][0]["title"]
    s = steps(client, r)
    assert (s["mode"], s["comebacks"], s["steps"]) == ("off", [], [])


def test_the_steps_stop_with_stop_the_switch_and_the_tip_off(client, asked):
    _, r, _ = asked
    reply(client, r)
    assert steps(client, r)["comebacks"]
    auto.stop_path(client.data_dir).touch()
    s = steps(client, r)
    assert s["stop"] and s["mode"] == "off" and not s["comebacks"]
    assert check(client)["run"] == []
    auto.stop_path(client.data_dir).unlink()
    switch(client, "off")
    assert not steps(client, r)["comebacks"]
    switch(client)
    clock(client, TIP)
    s = steps(client, r)
    assert not s["comebacks"] and "ended" in s["reason"]


def test_a_roster_changed_after_the_approve_clicks_nothing_and_says_why(client, asked):
    _, r, _ = asked
    reply(client, r)
    page(client, NOW + timedelta(minutes=1), slots={r["player"]: "BN"})
    s = steps(client, r)
    assert s["comebacks"] == [] and s["steps"] == [] and "no longer on IL" in s["reason"]
    assert settle(client, r) == "changed"
    [push] = check(client)["push"]
    assert push["stage"] == "result" and "no longer on IL" in push["markdown"]


# --------------------------------------------------------------------------- what became of it
def test_a_drop_that_landed_alone_is_said_and_only_the_move_is_tried_again(client, asked):
    _, r, _ = asked
    drop = r["options"][0]["drop"]
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r)
    page(client, NOW + timedelta(minutes=3), gone=drop)
    clock(client, NOW + timedelta(minutes=3))
    refused = {**back(r), "message": "Yahoo said no"}
    assert lineup_run(client, r, refused, outcome="failed").status_code == 200
    assert settle(client, r) == "approved"
    out = check(client)
    assert [p["stage"] for p in out["push"]] == ["partial"]
    assert "Yahoo said no" in out["push"][0]["markdown"]
    assert [x["id"] for x in out["run"]] == [r["id"]]
    # The next runs offer the move and never another drop, until the last.
    for _ in range(ap.ATTEMPTS - 1):
        assert [c["stage"] for c in steps(client, r)["comebacks"]] == ["move"]
        state = settle(client, r)
    assert state == "failed" and not ap.run_path(client.data_dir).exists()
    client.post(f"{BASE}/{r['id']}/pushed", json={"stage": "partial"})
    [push] = check(client)["push"]
    assert push["stage"] == "result" and "move" in push["title"]


def test_a_drop_yahoo_refused_ends_the_request_with_its_words(client, asked):
    _, r, _ = asked
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r, "failed", message="You cannot drop this player")
    assert settle(client, r) == "failed"
    [push] = check(client)["push"]
    assert "You cannot drop this player" in push["markdown"]


def test_a_move_whose_log_was_lost_is_read_from_the_page(client, asked):
    _, r, _ = asked
    drop = r["options"][0]["drop"]
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r)
    page(client, NOW + timedelta(minutes=3), gone=drop, slots={r["player"]: "BN"})
    clock(client, NOW + timedelta(minutes=3))
    s = steps(client, r)
    assert s["comebacks"] == [] and r["player"] in {x["player"] for x in s["steps"]}
    assert settle(client, r) == "done"


def test_an_unread_drop_counts_only_once_the_page_no_longer_shows_the_player(client, asked):
    _, r, _ = asked
    drop = r["options"][0]["drop"]
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r, "unconfirmed", reason="submitted; Yahoo's answer was not read")
    assert steps(client, r)["comebacks"] == []
    assert settle(client, r) == "approved" and request(client)["partial"] is None
    page(client, NOW + timedelta(minutes=3), gone=drop)
    clock(client, NOW + timedelta(minutes=3))
    assert [c["stage"] for c in steps(client, r)["comebacks"]] == ["move"]
    assert settle(client, r) == "approved" and request(client)["partial"]


def test_the_run_marker_comes_back_with_the_switch(client, asked):
    _, r, _ = asked
    reply(client, r)
    switch(client, "off")
    check(client)
    assert not ap.run_path(client.data_dir).exists()
    switch(client)
    assert [x["id"] for x in check(client)["run"]] == [r["id"]]
    assert ap.run_path(client.data_dir).exists()


def test_a_run_that_left_no_trace_is_tried_again_and_then_given_up(client, asked):
    _, r, _ = asked
    reply(client, r)
    states = [settle(client, r) for _ in range(ap.ATTEMPTS)]
    assert states == ["approved"] * (ap.ATTEMPTS - 1) + ["failed"]
    [push] = check(client)["push"]
    assert push["stage"] == "result" and push["title"].startswith("Not done")


def test_an_approved_request_no_run_finished_says_so_at_the_tip_off(client, asked):
    _, r, _ = asked
    reply(client, r)
    clock(client, TIP)
    out = check(client)
    assert out["run"] == [] and [p["stage"] for p in out["push"]] == ["result"]
    assert request(client)["state"] == "expired"
    assert not ap.run_path(client.data_dir).exists()


def test_an_unanswered_request_ends_without_a_word(client, asked):
    _, r, _ = asked
    client.post(f"{BASE}/{r['id']}/pushed", json={"stage": "asked"})
    clock(client, TIP)
    assert check(client)["push"] == [] and request(client)["state"] == "expired"


# --------------------------------------------------------------------------- the logs
def test_the_log_takes_only_the_approved_drop(client, asked):
    _, r, _ = asked
    assert drop_run(client, r).status_code == 409  # not answered yet
    reply(client, r)
    other = r["options"][1]["drop"]
    assert drop_run(client, r, player=other).status_code == 409
    assert drop_run(client, r, trigger="routine").status_code == 409
    assert drop_run(client, r, "would_drop", mode="dry_run").status_code == 409
    assert lineup_run(client, {**r, "id": "00000000"}, back(r)).status_code == 409
    assert lineup_run(client, r, back(r), trigger="routine").status_code == 409
    # What landed is on record even when STOP came on or the time ran out meanwhile.
    auto.stop_path(client.data_dir).touch()
    clock(client, TIP + timedelta(minutes=1))
    assert drop_run(client, r).status_code == 200


def test_the_public_digest_never_names_an_approved_comeback(client, asked):
    _, r, _ = asked
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r)
    lineup_run(client, r, back(r))
    a = client.get("/flags/digest")
    assert a.status_code == 200, a.text
    text = a.json()["markdown"]
    assert "omeback" not in "\n".join(x for x in text.splitlines() if LEAGUE in x)


# --------------------------------------------------------------------------- one drop a day
@pytest.mark.parametrize("outcome, end", [("dropped", "failed"), ("unconfirmed", "expired")])
def test_no_second_drop_is_asked_after_one_made_or_unread(client, asked, monkeypatch, outcome, end):
    _, r, _ = asked
    first = r["options"][0]["drop"]
    # Somebody the request did not offer, whom a new one could.
    service = client.app.state.seasons
    offered = {o["drop"] for o in r["options"]}
    t = run.table(service, LEAGUE)
    other = next(
        k
        for k in sorted(t.active - offered - {r["player"]})
        if k in run.drops_for(service, t, r["player"], k)
    )
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    assert drop_run(client, r, outcome).status_code == 200
    if end == "failed":
        page(client, NOW + timedelta(minutes=3), gone=first)
        clock(client, NOW + timedelta(minutes=3))
        for _ in range(ap.ATTEMPTS):
            settle(client, r)
        # The roster is read as it was before the drop: the player dropped is back on it.
        page(client, NOW + timedelta(minutes=4))
    else:
        ap.finish(client.data_dir, nba_today(NOW), NOW, r["id"], ap.EXPIRED)
    assert request(client)["state"] == end

    # The model now names somebody else for the same comeback.
    real = service.lineup

    def lineup(*a, **kw):
        view = real(*a, **kw)
        alerts = [{**x, "drop": other} if x["player"] == r["player"] else x for x in view["alerts"]]
        return {**view, "alerts": alerts}

    monkeypatch.setattr(service, "lineup", lineup)
    out = check(client)
    assert len(ap.read_day(client.data_dir, nba_today(NOW))) == 1
    assert [p["stage"] for p in out["push"]] == ["result"] and out["run"] == []
    # The warning says the player is still held and that a drop may be made; it names no other.
    text = warn(client)["push"]["markdown"]
    names = client.get(f"/seasons/{LEAGUE}/lineup").json()["players"]
    [said] = [
        x for x in text.splitlines() if names[str(r["player"])]["name"] in x and "still on IL" in x
    ]
    assert "may already be made" in said and r["names"][str(first)]["name"] in said
    assert names[str(other)]["name"] not in said


def test_a_dropped_player_keeps_their_name_once_off_the_roster(client, asked, monkeypatch):
    _, r, _ = asked
    drop = r["options"][0]["drop"]
    name = r["names"][str(drop)]["name"]
    reply(client, r)
    clock(client, NOW + timedelta(minutes=2))
    drop_run(client, r)

    settle(client, r)
    service = client.app.state.seasons
    real = service.lineup

    def lineup(*a, **kw):
        view = real(*a, **kw)
        return {**view, "players": {k: v for k, v in view["players"].items() if k != str(drop)}}

    monkeypatch.setattr(service, "lineup", lineup)
    [push] = check(client)["push"]
    assert name in push["title"] and name in push["markdown"]
    assert name in client.get(BASE).json()["requests"][0]["drop"]
