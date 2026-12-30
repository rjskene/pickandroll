"""The private league's approval requests (#565): made once, answered once, and every refusal."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from pickandroll.api import season_approvals as ap

DAY = date(2026, 12, 30)
NOW = datetime(2026, 12, 30, 18, 0, tzinfo=UTC)
ENDS = NOW + timedelta(hours=4)
LEAGUE = "100002"
HELD = ap.Now(slot="IL", status=None, active={11, 12, 13, 14})


@pytest.fixture
def data(tmp_path):
    switch(tmp_path, "on")
    return tmp_path


def switch(data_dir, word):
    path = data_dir / "autopilot" / "executor.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"private": {"approve": word}}))


def make(data, now=NOW, **over):
    said = {"slot": "IL", "status": None, "drops": [11, 12, 13], "ends": ENDS, **over}
    return ap.ask(data, DAY, now, league=LEAGUE, player=7, **said)


def reply(data, r, word="approve", code=None, now=NOW, seen=HELD, stop=False):
    if code is None:
        code = r["skip"] if word == "skip" else r["options"][0]["code"]
    return ap.answer(data, DAY, now, r["id"], word, code, seen, stop)


def state(data, r):
    return next(x for x in ap.read_day(data, DAY) if x["id"] == r["id"])["state"]


def test_the_switch_ships_off(tmp_path):
    assert not ap.approve_on(tmp_path)
    for word, on in (("off", False), ("watch", False), (True, False), ("on", True)):
        switch(tmp_path, word)
        assert ap.approve_on(tmp_path) is on
    (tmp_path / "autopilot" / "executor.json").write_text("{")
    assert not ap.approve_on(tmp_path)


def test_a_request_names_three_drops_with_a_code_each(data):
    r = make(data, drops=[11, 12, 13, 14])
    assert [o["drop"] for o in r["options"]] == [11, 12, 13]
    codes = {r["skip"], *(o["code"] for o in r["options"])}
    assert len(codes) == 4 and r["id"] not in codes
    assert ap.day_path(data, DAY).stat().st_mode & 0o077 == 0


def test_the_same_comeback_is_asked_once(data):
    r = make(data)
    assert make(data) is None
    reply(data, r, "skip")
    assert make(data) is None


def test_near_ties_changing_places_ask_nothing_new(data):
    r = make(data)
    assert make(data, drops=[12, 11, 14]) is None
    assert state(data, r) == "open"


def test_a_status_that_came_and_went_is_asked_again(data):
    r = make(data)
    with pytest.raises(ap.Refusal):
        reply(data, r, seen=ap.Now("IL", "O", {11}))
    again = make(data)
    assert again is not None and again["id"] != r["id"] and state(data, r) == "changed"


def test_a_drop_not_among_the_choices_replaces_the_open_request(data):
    old = make(data)
    new = make(data, drops=[14, 11, 13])
    assert new is not None and state(data, old) == "changed" and state(data, new) == "open"
    with pytest.raises(ap.Refusal, match="closed: changed"):
        reply(data, old)


def test_an_approved_request_is_never_replaced(data):
    r = make(data)
    reply(data, r)
    assert make(data, drops=[14, 11]) is None
    assert state(data, r) == "approved"


def test_nothing_is_asked_without_a_drop_or_after_the_tip(data):
    assert make(data, drops=[]) is None
    assert make(data, drops=[7]) is None
    assert make(data, now=ENDS) is None
    assert ap.read_day(data, DAY) == []


def test_each_code_approves_its_own_drop(data):
    r = make(data)
    got = reply(data, r, code=r["options"][1]["code"])
    assert got["state"] == "approved" and got["drop"] == 12


def test_an_answer_is_taken_once(data):
    r = make(data)
    reply(data, r)
    for word in ("approve", "skip"):
        with pytest.raises(ap.Refusal, match="closed: approved"):
            reply(data, r, word)
    assert state(data, r) == "approved"


@pytest.mark.parametrize("code", ["", "nope", "é"])
def test_a_wrong_code_is_refused_and_changes_nothing(data, code):
    r = make(data)
    with pytest.raises(ap.Refusal) as no:
        reply(data, r, code=code)
    assert no.value.code == 403 and state(data, r) == "open"


def test_the_skip_code_never_approves_and_an_approve_code_never_skips(data):
    r = make(data)
    with pytest.raises(ap.Refusal):
        reply(data, r, "approve", code=r["skip"])
    with pytest.raises(ap.Refusal):
        reply(data, r, "skip", code=r["options"][0]["code"])
    assert state(data, r) == "open"


def test_an_unknown_request_and_word_are_refused(data):
    r = make(data)
    with pytest.raises(ap.Refusal) as no:
        reply(data, {**r, "id": "00000000"})
    assert no.value.code == 404
    with pytest.raises(ap.Refusal) as no:
        reply(data, r, "yes")
    assert no.value.code == 422


def test_an_answer_at_the_tip_off_is_refused(data):
    r = make(data)
    with pytest.raises(ap.Refusal, match="has ended"):
        reply(data, r, now=ENDS)
    assert state(data, r) == "expired"


@pytest.mark.parametrize(
    ("seen", "why"),
    [
        (ap.Now(None, None, {11}), "no longer on your roster"),
        (ap.Now("BN", None, {11}), "no longer on IL"),
        (ap.Now("IL", "O", {11}), "status is now O"),
        (ap.Now("IL", None, {12, 13}), "player to drop is no longer"),
    ],
)
def test_a_changed_roster_closes_the_request(data, seen, why):
    r = make(data)
    with pytest.raises(ap.Refusal, match=why):
        reply(data, r, seen=seen)
    assert state(data, r) == "changed"


def test_stop_refuses_an_approve_and_lets_a_skip_through(data):
    r = make(data)
    with pytest.raises(ap.Refusal, match="STOP"):
        reply(data, r, stop=True)
    assert state(data, r) == "open"
    assert reply(data, r, "skip", stop=True)["state"] == "skipped"


def test_nothing_is_answered_or_run_with_the_switch_off(data):
    r = make(data)
    reply(data, r)
    switch(data, "off")
    with pytest.raises(ap.Refusal, match="off"):
        reply(data, r, "skip")
    with pytest.raises(ap.Refusal, match="off"):
        ap.approved(data, DAY, NOW, r["id"], LEAGUE, False)


def test_only_an_approved_request_runs(data):
    r = make(data)
    with pytest.raises(ap.Refusal, match="not approved: open"):
        ap.approved(data, DAY, NOW, r["id"], LEAGUE, False)
    reply(data, r)
    assert ap.approved(data, DAY, NOW, r["id"], LEAGUE, False)["drop"] == 11
    for over, why in (
        ({"now": ENDS}, "has ended"),
        ({"stop": True}, "STOP"),
        ({"league": "100001"}, "no such request"),
        ({"rid": "00000000"}, "no such request"),
    ):
        said = {"now": NOW, "rid": r["id"], "league": LEAGUE, "stop": False, **over}
        with pytest.raises(ap.Refusal, match=why):
            ap.approved(data, DAY, **said)


def test_a_finished_request_never_runs_again(data):
    r = make(data)
    with pytest.raises(ap.Refusal):
        ap.finish(data, DAY, NOW, r["id"], "done")
    reply(data, r)
    ap.finish(data, DAY, NOW, r["id"], "failed", "Yahoo's words")
    with pytest.raises(ap.Refusal, match="not approved: failed"):
        ap.approved(data, DAY, NOW, r["id"], LEAGUE, False)
    with pytest.raises(ValueError, match="does not end"):
        ap.finish(data, DAY, NOW, r["id"], "open")


def test_requests_expire_at_their_end(data):
    r = make(data)
    assert ap.expire(data, DAY, ENDS - timedelta(seconds=1)) == []
    assert [x["id"] for x in ap.expire(data, DAY, ENDS)] == [r["id"]]
    assert state(data, r) == "expired" and ap.expire(data, DAY, ENDS) == []


def test_one_push_and_one_reminder(data):
    r = make(data)

    def due(now):
        return ap.to_push(ap.read_day(data, DAY), now)

    assert due(NOW) == [(r["id"], "asked")]
    ap.pushed(data, DAY, NOW, r["id"], "asked")
    assert due(ENDS - timedelta(minutes=36)) == []
    late = ENDS - timedelta(minutes=35)
    assert due(late) == [(r["id"], "reminder")]
    ap.pushed(data, DAY, late, r["id"], "reminder")
    assert due(late) == [] and due(ENDS) == []


def test_a_request_made_late_gets_the_one_push(data):
    late = ENDS - timedelta(minutes=20)
    r = make(data, now=late)
    ap.pushed(data, DAY, late, r["id"], "asked")
    assert ap.to_push(ap.read_day(data, DAY), late + timedelta(minutes=5)) == []


def test_an_answered_request_is_not_pushed(data):
    r = make(data)
    reply(data, r, "skip")
    assert ap.to_push(ap.read_day(data, DAY), NOW) == []


def test_a_day_file_that_does_not_read_asks_and_runs_nothing(data):
    r = make(data)
    ap.day_path(data, DAY).write_text("{")
    for call in (lambda: make(data), lambda: reply(data, r), lambda: ap.expire(data, DAY, NOW)):
        with pytest.raises(ap.Refusal, match="do not read"):
            call()
