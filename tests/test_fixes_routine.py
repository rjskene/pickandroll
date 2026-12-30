"""The safe lineup fixes in the pre-tip pass (#565): off there is no step, on each fix the API names
opens my team page once, is settled and pushed, all before the warning and the solve, and nothing in
the report names anybody. Every page, push and API answer here is a fake."""

from __future__ import annotations

import json

import pytest

from pickandroll.routine.routines import FIX_RUNS, run
from tests.test_pretip import pretip_answers, pretip_ctx

CHECK = ("POST", "/autopilot/private/fixes/check")
OWED = ("POST", "/autopilot/private/fixes/owed")
ONE, TWO = "0a1b2c3d", "11112222"


def page(rid):
    return (
        "https://basketball.fantasysports.yahoo.com/nba/31822/3?date=2026-11-09"
        f"#pickandroll-lineup-fix@{rid}"
    )


def go(rid, push=()):
    return {"mode": "on", "reason": None, "run": {"id": rid, "page": page(rid)}, "push": push}


def done(*push, reason=None):
    return {"mode": "on", "reason": reason, "run": None, "push": list(push)}


PUSH = {"id": ONE, "title": "Lineup changed: Player 7 from IL to BN", "markdown": "- Player 7\n"}


def pretip(tmp_path, checks, word="on", push=(True, "pushed"), due=None, settle=200, owed=()):
    if word is not None:
        (tmp_path / "autopilot").mkdir(exist_ok=True)
        (tmp_path / "autopilot" / "executor.json").write_text(
            json.dumps({"private": {"lineup": word}})
        )
    answers, left = pretip_answers(due), list(checks)
    answers[CHECK] = lambda body: (200, left.pop(0) if len(left) > 1 else left[0])
    answers[OWED] = (200, done(*owed))
    for rid in (ONE, TWO):
        answers["POST", f"/autopilot/private/fixes/{rid}/settle"] = (settle, {"state": "set"})
        answers["POST", f"/autopilot/private/fixes/{rid}/pushed"] = (200, {})
    ctx, api, b = pretip_ctx(tmp_path, answers)
    sent = []

    def pusher(title, text, high=False, at=None, page=None):
        sent.append((title, high))
        return push if high else (True, "pushed")

    ctx.push = pusher
    return ctx, api, b, sent


def fixes(b):
    return [u for u, _ in b.opened if "lineup-fix" in u]


@pytest.mark.parametrize("word", [None, "off", "yes"])
def test_off_nothing_is_asked_or_opened_and_there_is_no_step(tmp_path, word):
    ctx, api, b, _ = pretip(tmp_path, [go(ONE)], word=word)
    report = run("pretip", ctx, "http://api")
    assert CHECK[1] not in api.paths("POST") and fixes(b) == []
    assert report.find("fixes") is None and report.find("push").status == "ok"


def test_each_fix_opens_its_page_once_and_is_pushed_before_the_solve(tmp_path):
    ctx, api, b, sent = pretip(tmp_path, [go(ONE), go(TWO, [PUSH]), done({**PUSH, "id": TWO})])
    report = run("pretip", ctx, "http://api")
    assert fixes(b) == [page(ONE), page(TWO)]
    # Today's page is read again after each, or the warning would name what was just fixed.
    opened = [u for u, _ in b.opened]
    for rid in (ONE, TWO):
        assert opened[opened.index(page(rid)) + 1] == page(rid).split("#")[0]
    posts = api.paths("POST")
    assert [p for p in posts if p.endswith(("settle", "pushed"))] == [
        f"/autopilot/private/fixes/{ONE}/settle",
        f"/autopilot/private/fixes/{ONE}/pushed",
        f"/autopilot/private/fixes/{TWO}/settle",
        f"/autopilot/private/fixes/{TWO}/pushed",
    ]
    assert [t for t, high in sent if high] == [PUSH["title"]] * 2
    step = report.find("fixes")
    assert (step.status, step.detail) == ("ok", "on: 2 set; 2 pushed")
    names = [x.name for x in report.steps]
    assert names.index("lineup_pages") < names.index("fixes") < names.index("warn")
    assert names.index("warn") < names.index("solve")
    assert "Player" not in json.dumps(
        [[x.name, x.detail, x.data] for x in report.steps], default=str
    )


def test_a_watched_fix_opens_its_page_alone_and_pushes_nothing(tmp_path):
    ctx, _, b, sent = pretip(tmp_path, [go(ONE), done()], word="watch")
    run("pretip", ctx, "http://api")
    opened = [u for u, _ in b.opened]
    assert fixes(b) == [page(ONE)] and page(ONE).split("#")[0] not in opened
    assert not any(high for _, high in sent)


def test_nothing_to_fix_says_why_and_opens_nothing(tmp_path):
    ctx, _, b, _ = pretip(tmp_path, [done(reason="the day has a sit on record")])
    report = run("pretip", ctx, "http://api")
    assert fixes(b) == []
    assert report.find("fixes").detail == "on: the day has a sit on record; 0 pushed"


def test_one_pass_makes_a_few_fixes_at_most(tmp_path):
    ctx, api, b, _ = pretip(tmp_path, [go(ONE)])
    run("pretip", ctx, "http://api")
    assert len(fixes(b)) == FIX_RUNS
    # The last look hands out no page that would not be opened.
    asked = [p for p in api.paths("POST") if p in (CHECK[1], OWED[1])]
    assert asked == [CHECK[1]] * FIX_RUNS + [OWED[1]]


def test_a_page_of_another_league_is_not_opened(tmp_path):
    other = {**go(ONE), "run": {"id": ONE, "page": page(ONE).replace("31822", "15953")}}
    ctx, _, b, _ = pretip(tmp_path, [other])
    report = run("pretip", ctx, "http://api")
    assert fixes(b) == [] and report.find("fixes").status == "failed"
    assert report.find("push").status == "ok"  # the suggestions still go


@pytest.mark.parametrize("what", ["push", "settle"])
def test_a_failure_is_said_and_the_suggestions_still_go(tmp_path, what):
    ctx, api, _, _ = pretip(
        tmp_path,
        [go(ONE), done(PUSH)],
        push=(False, "ntfy answered 500") if what == "push" else (True, "pushed"),
        settle=500 if what == "settle" else 200,
        owed=[PUSH] if what == "push" else [],
    )
    report = run("pretip", ctx, "http://api")
    assert report.find("fixes").status == "failed"
    assert f"/autopilot/private/fixes/{ONE}/pushed" not in api.paths("POST")
    assert report.find("solve").status == "ok" and report.find("push").status == "ok"


def test_stop_and_a_slate_that_is_not_due_fix_nothing(tmp_path):
    ctx, api, b, _ = pretip(tmp_path, [go(ONE)], due={"due": False, "reason": "no"})
    assert run("pretip", ctx, "http://api").refused
    (tmp_path / "autopilot" / "STOP").write_text("")
    ctx2, api2, b2, _ = pretip(tmp_path, [go(ONE)])
    run("pretip", ctx2, "http://api")
    assert fixes(b) == fixes(b2) == []
    assert CHECK[1] not in api.paths("POST") + api2.paths("POST")


def owes(tmp_path, state="open", pushed=None, word="on"):
    folder = tmp_path / "autopilot" / "fixes"
    folder.mkdir(parents=True)
    row = {"id": ONE, "mode": word, "state": state, "pushed_at": pushed}
    (folder / "2026-11-09.json").write_text(json.dumps({"fixes": [row]}))


def test_a_settle_that_fails_is_pushed_in_the_same_pass_and_nothing_more_is_run(tmp_path):
    ctx, api, b, sent = pretip(tmp_path, [go(ONE), go(TWO)], settle=500, owed=[PUSH])
    report = run("pretip", ctx, "http://api")
    assert fixes(b) == [page(ONE)]
    assert [t for t, high in sent if high] == [PUSH["title"]]
    assert f"/autopilot/private/fixes/{ONE}/pushed" in api.paths("POST")
    step = report.find("fixes")
    assert step.status == "failed" and "1 pushed; the settle route answered 500" in step.detail


@pytest.mark.parametrize("held", ["due", "not due", "STOP", "off"])
def test_a_change_a_dead_pass_left_is_pushed_by_the_next_one(tmp_path, held):
    """Five minutes later at the latest: with a slate due or none, under STOP and switched off."""
    owes(tmp_path)
    if held == "STOP":
        (tmp_path / "autopilot" / "STOP").write_text("")
    ctx, api, b, sent = pretip(
        tmp_path,
        [done(PUSH)],
        word="off" if held == "off" else "on",
        due={"due": False, "reason": "no"} if held == "not due" else None,
        owed=[PUSH],
    )
    report = run("pretip", ctx, "http://api")
    assert [t for t, high in sent if high] == [PUSH["title"]] and fixes(b) == []
    assert (OWED[1] in api.paths("POST")) is (held != "due")
    assert report.find("fixes").status == "ok"


@pytest.mark.parametrize(
    "row", [{"state": "set", "pushed": "x"}, {"state": "gone"}, {"word": "watch"}]
)
def test_nothing_owed_asks_nothing_when_no_slate_is_due(tmp_path, row):
    owes(tmp_path, **row)
    ctx, api, _, _ = pretip(tmp_path, [go(ONE)], due={"due": False, "reason": "no"})
    report = run("pretip", ctx, "http://api")
    assert report.find("fixes") is None and OWED[1] not in api.paths("POST")
