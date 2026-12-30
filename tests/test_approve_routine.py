"""The approvals' routine (#565): off it does nothing, a push links to the page and never carries a
code, an approved request opens my team page once on its own fragment and is settled, and nothing in
the report names anybody. Every page, push and API answer here is a fake."""

from __future__ import annotations

import json

import pytest

from pickandroll.routine.push import app_link, ntfy_pusher
from pickandroll.routine.routines import run
from tests.test_obvious import Answer
from tests.test_routine import Clock, FakeAPI, FakeBrowser, base_answers, make_ctx

RID = "0a1b2c3d"
PAGE = f"https://basketball.fantasysports.yahoo.com/nba/31822/3/team?date=2026-10-29#pickandroll-lineup-approved@{RID}"
CHECK = ("POST", "/autopilot/private/approvals/check")
SETTLE = ("POST", f"/autopilot/private/approvals/{RID}/settle")
PUSHED = ("POST", f"/autopilot/private/approvals/{RID}/pushed")
ASK = {"id": RID, "stage": "asked", "title": "Approve? Player 7", "markdown": "- Player 7\n"}
RESULT = {**ASK, "stage": "result", "title": "Done: Player 7"}


def switch(tmp_path, word="on"):
    (tmp_path / "autopilot").mkdir(exist_ok=True)
    (tmp_path / "autopilot" / "executor.json").write_text(
        json.dumps({"private": {"approve": word}})
    )


def routine(
    tmp_path, checks, at="12:00", browser=None, name="approve", push=(True, "pushed"), **over
):
    """The routine's context: ``checks`` answers the check route in turn, the last one again."""
    clock = Clock(f"2026-10-29 {at}")
    answers, logged = base_answers(), []
    left = list(checks)

    def check(body):
        return left.pop(0) if len(left) > 1 else left[0]

    answers[CHECK] = check
    answers[SETTLE] = (200, {"id": RID, "state": "done"})
    answers[PUSHED] = lambda body: (logged.append(body), (200, {}))[1]
    api = FakeAPI(answers)
    b = browser or FakeBrowser(clock=clock)
    # The daily's exports are not this file's: its steps run without a browser.
    b = b if name == "approve" else None
    ctx = make_ctx(api, clock, tmp_path, routine=name, browser=b, **over)
    sent = []

    def pusher(title, text, high=False, at=None, page=None):
        sent.append({"title": title, "high": high, "at": at, "page": page})
        return push

    ctx.push = pusher
    return ctx, api, b, sent, logged


def answer(push=(), go=()):
    return 200, {"on": True, "push": list(push), "run": list(go)}


GO = {"id": RID, "page": PAGE}


def test_off_nothing_is_asked_by_any_routine(tmp_path):
    ctx, api, b, sent, _ = routine(tmp_path, [answer([ASK], [GO])])
    report = run("approve", ctx, "http://api")
    assert report.refused == "the approvals are off"
    assert (api.calls, b.opened, sent) == ([], [], [])
    ctx, api, b, _, _ = routine(tmp_path, [answer([ASK])], at="05:01", name="daily")
    report = run("daily", ctx, "http://api")
    assert CHECK not in api.calls and report.find("approvals") is None


def test_nothing_approved_is_refused_with_no_browser(tmp_path):
    switch(tmp_path)
    ctx, _, b, _, _ = routine(tmp_path, [answer()])
    assert run("approve", ctx, "http://api").refused == "no approved request waits"
    assert b.opened == []


def test_an_approved_request_opens_its_page_once_is_settled_and_its_result_pushed(tmp_path):
    switch(tmp_path)
    ctx, api, b, sent, logged = routine(tmp_path, [answer([], [GO]), answer([RESULT])])
    report = run("approve", ctx, "http://api")
    assert [u for u, _ in b.opened] == [PAGE]
    assert SETTLE in api.calls
    assert [(x["title"], x["high"], x["page"]) for x in sent] == [
        ("Done: Player 7", True, "approve")
    ]
    assert logged == [{"stage": "result"}]
    said = json.dumps([[x.name, x.detail, x.data] for x in report.steps], default=str)
    assert "Player" not in said and all(x.status == "ok" for x in report.steps)


def test_stop_opens_nothing_and_writes_no_report(tmp_path):
    switch(tmp_path)
    (tmp_path / "autopilot" / "STOP").write_text("")
    ctx, api, b, _, _ = routine(tmp_path, [answer([], [GO])])
    assert "STOP" in run("approve", ctx, "http://api").refused
    assert b.opened == [] and api.calls == []


@pytest.mark.parametrize("silent", [True, False])
def test_a_failure_every_minute_is_alerted_once_and_again_after_half_an_hour(tmp_path, silent):
    switch(tmp_path)
    seen = []
    for at in ("12:00", "12:01", "12:29", "12:31"):
        ctx, api, b, _, _ = routine(tmp_path, [(500, {"detail": "x"})], at=at)
        if silent:
            api.answers[("GET", "/seasons")] = (503, {})
        report = run("approve", ctx, "http://api")
        seen.append(report.refused is None and report.any_failed)
        assert b.opened == []
    assert seen == [True, False, False, True]


def test_a_page_that_is_not_my_league_is_not_opened(tmp_path):
    switch(tmp_path)
    for page in ("https://example.com/nba/31822/3/team", PAGE.replace("31822", "99999")):
        ctx, api, b, _, _ = routine(tmp_path, [answer([], [{"id": RID, "page": page}])])
        report = run("approve", ctx, "http://api")
        assert b.opened == [] and SETTLE not in api.calls
        assert report.find("approved").status == "failed"


def test_a_busy_browser_leaves_the_request_for_the_next_minute(tmp_path):
    switch(tmp_path)
    b = FakeBrowser()
    b.available, b.busy = lambda: False, "in use"
    ctx, api, b, _, _ = routine(tmp_path, [answer([], [GO])], browser=b)
    report = run("approve", ctx, "http://api")
    assert report.find("approved").status == "skipped" and SETTLE not in api.calls


def test_a_signed_out_browser_still_settles_so_the_request_ends(tmp_path):
    switch(tmp_path)
    ctx, api, b, _, _ = routine(tmp_path, [answer([], [GO])], browser=FakeBrowser(signed=False))
    run("approve", ctx, "http://api")
    assert b.opened == [] and SETTLE in api.calls


def test_the_dailys_question_is_held_until_the_morning_and_logged(tmp_path):
    switch(tmp_path)
    ctx, _, _, sent, logged = routine(tmp_path, [answer([ASK])], at="05:01", name="daily")
    report = run("daily", ctx, "http://api")
    assert f"{sent[0]['at']:%H:%M}" == "07:00" and logged == [{"stage": "asked"}]
    names = [s.name for s in report.steps]
    assert names.index("approvals") < names.index("warn")
    assert "Player" not in report.find("approvals").detail


def test_a_push_that_failed_is_not_logged_as_sent(tmp_path):
    switch(tmp_path)
    ctx, _, _, _, logged = routine(
        tmp_path, [answer([ASK])], at="05:01", name="daily", push=(False, "the push answered 500")
    )
    assert run("daily", ctx, "http://api").find("approvals").status == "failed"
    assert logged == []


@pytest.mark.parametrize("over", [{"dry_run": True}, {"posting": False}])
def test_a_dry_run_or_posting_off_asks_nothing(tmp_path, over):
    switch(tmp_path)
    ctx, api, _, sent, _ = routine(tmp_path, [answer([ASK])], at="05:01", name="daily", **over)
    run("daily", ctx, "http://api")
    assert CHECK not in api.calls and sent == []


# --------------------------------------------------------------------------- the link
def test_the_link_comes_from_the_users_file_and_only_a_plain_address(tmp_path):
    assert app_link(tmp_path, "approve") is None
    for bad in (
        "",
        "host/app",
        "javascript:x",
        "https://a b/app",
        "https://u:p@host/app",
        "https://h/app?x=1",
    ):
        (tmp_path / "app_url").write_text(bad)
        assert app_link(tmp_path, "approve") is None, bad
    (tmp_path / "app_url").write_text("https://host.example/app/\n")
    assert app_link(tmp_path, "approve") == "https://host.example/app/approve"


def test_a_push_goes_without_the_link_when_no_address_is_on_file(tmp_path):
    (tmp_path / "ntfy_topic").write_text("t")
    sent = []
    push = ntfy_pusher(tmp_path, opener=lambda r, timeout: sent.append(r) or Answer(200))
    assert push("t", "x", page="approve")[0]
    (tmp_path / "app_url").write_text("https://host.example/app")
    ok, detail = push("t", "x", page="approve")
    push("t", "x")
    assert [r.get_header("Click") for r in sent] == [None, "https://host.example/app/approve", None]
    assert ok and "host.example" not in detail
