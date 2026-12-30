"""The routines runner (#225): the sequences, their pacing, windows and reports, against a fake
API, a fixed clock and a recorded sleep. Nothing here touches a network or the data folder."""

from __future__ import annotations

import importlib.util
import json
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from pickandroll.routine import CENTRAL, Context, Report, Unreachable, run
from pickandroll.routine.browser import NOT_LOADED, SIGNED_IN, SIGNED_OUT, SignCheck
from pickandroll.routine.report import MARKER_STEPS, marker
from pickandroll.routine.routines import WINDOWS, trade_verdicts
from pickandroll.routine.steps import (
    LINEUP_WAIT_S,
    Opening,
    behind_the_read,
    moves_plan,
    refresh_all,
)

YAHOO = "https://basketball.fantasysports.yahoo.com"
PUBLIC = ["252098", "230585"]
SEASONS = [
    {"league": "252098", "public": True},
    {"league": "230585", "public": True},
    {"league": "31822", "public": False},
    {"league": "227293", "public": True},
]


class FakeAPI:
    """Answers by (method, path): a tuple (code, body[, headers]) or a callable of the body."""

    def __init__(self, answers=None):
        self.answers = dict(answers or {})
        self.calls: list[tuple[str, str]] = []

    def __call__(self, method, path, body=None, timeout=60.0):
        self.calls.append((method, path))
        key = (method, path)
        if key not in self.answers:
            key = (method, path.split("?")[0])
        answer = self.answers.get(key)
        if answer is None:
            return 404, {"detail": f"no fake for {method} {path}"}, {}
        if callable(answer):
            answer = answer(body)
        code, payload, *rest = answer
        return code, payload, (rest[0] if rest else {})

    def paths(self, method=None):
        return [p for m, p in self.calls if method is None or m == method]


class Clock:
    def __init__(self, start: str):
        self.t = datetime.fromisoformat(start).replace(tzinfo=CENTRAL)

    def __call__(self):
        return self.t

    def advance(self, seconds: float):
        self.t += timedelta(seconds=seconds)


class Sleeps:
    def __init__(self, clock: Clock):
        self.clock = clock
        self.calls: list[float] = []

    def __call__(self, s: float):
        self.calls.append(s)
        self.clock.advance(s)


def make_ctx(api, clock, tmp_path, **kw):
    sleeps = Sleeps(clock)
    report = Report(kw.pop("routine", "daily"), clock(), clock=clock)
    scripts: list[list[str]] = []

    def run_script(args):
        scripts.append(list(args))
        return kw.pop("script_answer", (0, "", "")) if "script_answer" in kw else (0, "", "")

    posts: list[tuple[int, str]] = []

    def post(issue, path):
        posts.append((issue, Path(path).read_text()))
        return 0, f"https://github.com/rjskene/pickandroll/issues/{issue}#issuecomment-1\n"

    ctx = Context(
        call=api,
        now=clock,
        sleep=sleeps,
        report=report,
        data_dir=tmp_path,
        run_script=run_script,
        post=post,
        **kw,
    )
    ctx.notes["_sleeps"] = sleeps
    ctx.notes["_scripts"] = scripts
    ctx.notes["_posts"] = posts
    return ctx


def base_answers(over=None):
    answers = {
        ("GET", "/seasons"): (200, SEASONS),
        ("POST", "/autopilot/queue/build"): (
            200,
            {
                "leagues": [{"league": k, "status": "queued"} for k in PUBLIC]
                + [{"league": "31822", "status": "private"}],
                "entries": [{"id": "a", "queued": True}, {"id": "b", "queued": False}],
            },
        ),
        ("GET", "/flags/digest"): (
            200,
            {
                "leagues": [{"league": "252098", "players": [1, 2]}],
                "skipped": [],
                "notes": [],
                "markdown": "## Breakout flags\n\nnothing of note\n",
            },
        ),
        ("GET", "/autopilot/start-active/due"): (200, {"stop": False, "leagues": []}),
        ("GET", "/seasons/inputs"): (200, {"stale": False, "inputs": []}),
        ("GET", "/autopilot/private/warn"): (200, {"on": True, "items": [], "push": None}),
    }
    for k in PUBLIC + ["31822"]:
        # Points leagues to the trades step unless a test says otherwise (#535): nothing opens.
        answers[("GET", f"/seasons/{k}/trades")] = (200, {"page": None, "offers": []})
        answers[("POST", f"/seasons/{k}/refresh")] = (202, {"refresh": {"status": "done"}})
        answers[("GET", f"/seasons/{k}/moves")] = (200, {"sets": []})
        answers[("GET", f"/seasons/{k}/lineup/steps")] = (
            200,
            {
                "mode": "dry_run",
                "open": True,
                "date": "2026-10-29",
                "page": f"{YAHOO}/nba/{k}/2?date=2026-10-29",
            },
        )
    answers.update(over or {})
    return answers


# --------------------------------------------------------------------------- the daily
def test_daily_refreshes_public_leagues_paced_and_solves_every_league(tmp_path):
    api = FakeAPI(base_answers())
    clock = Clock("2026-10-29 05:01")
    ctx = make_ctx(api, clock, tmp_path)
    report = run("daily", ctx, "http://api")

    refreshed = [p for p in api.paths("POST") if "/refresh" in p]
    assert refreshed == [
        f"/seasons/{k}/refresh?wait=true" for k in PUBLIC
    ]  # 31822 and 227293 never
    assert ctx.notes["_sleeps"].calls.count(60.0) == 1  # one pause between two leagues
    solved = [p for p in api.paths("GET") if p.endswith("/moves")]
    assert solved == [
        f"/seasons/{k}/moves" for k in PUBLIC + ["31822"]
    ]  # the private league solves
    assert api.paths("POST")[-1] == "/autopilot/queue/build"
    by_name = {s.name: s for s in report.steps}
    assert by_name["refresh"].status == "ok" and by_name["solve"].status == "ok"
    assert by_name["queue_build"].detail.startswith("1 entries queued")
    assert by_name["post"].status == "ok" and ctx.notes["_posts"][0][0] == 99
    assert ctx.notes["_posts"][0][1] == "## Breakout flags\n\nnothing of note\n"  # verbatim
    for name in ("exports", "private_pages", "lineup_pages", "lineup"):
        assert by_name[name].status == "skipped" and "no browser" in by_name[name].detail
    assert "4 pages would open" in by_name["lineup"].detail  # today and tomorrow, two leagues
    assert by_name["start_active"].detail == "nothing to open"  # no league needs it today
    assert not report.refused and report.finished is not None


RETURNS = "return dates 26 hours old (bbm_week_this_20261028-1101.xls)"
BOX = "box scores missing for 25 game days, the first 2026-12-02 (HTTP 403)"
SCHEDULE = "NBA schedule last checked 26 days ago (request 2: HTTP 403)"


@pytest.mark.parametrize("stale", [[RETURNS], [BOX], [SCHEDULE], [RETURNS, BOX, SCHEDULE]])
def test_a_stale_input_fails_the_dailys_step_once_and_the_later_steps_run(tmp_path, stale):
    """#551: one failed step for every league, named with its age and last error."""
    rows = [
        {"input": t.split(" old")[0], "stale": t in stale, "text": t if t in stale else None}
        for t in (RETURNS, BOX, SCHEDULE)
    ]
    body = {"stale": True, "inputs": rows}
    api = FakeAPI(base_answers({("GET", "/seasons/inputs"): (200, body)}))
    ctx = make_ctx(api, Clock("2026-10-29 05:01"), tmp_path)
    report = run("daily", ctx, "http://api")
    failed = [s for s in report.steps if s.status == "failed"]
    assert [(s.name, s.detail) for s in failed] == [("inputs", "stale: " + "; ".join(stale))]
    # The alert cuts a step's detail at 200 characters (ops/vm/alert.sh): the three fit.
    assert len(failed[0].detail) <= 200 and not report.alerts
    assert api.paths().count("/seasons/inputs") == 1
    names = [s.name for s in report.steps]
    assert names.index("refresh") < names.index("inputs") < names.index("solve")
    for name in ("solve", "queue_build", "digest", "post"):
        assert report.find(name).status == "ok"
    # The watchdog reads the marker and would alert again: the step is not in it.
    assert "failed" not in {s["status"] for s in marker(report)["steps"].values()}


def test_the_dailys_inputs_step_names_the_days_the_schedule_check_changed(tmp_path):
    """#556: the change is in the report whether or not an input is stale."""
    changed = "2026-10-31 adds BOS, NYK (no tip-off)"
    row = {"input": "NBA schedule", "stale": False, "text": None, "changed": changed}
    row["check"] = "2 requests"
    told = f"NBA schedule changed: {changed}; NBA schedule check: 2 requests"
    ok = {"stale": False, "inputs": [row]}
    api = FakeAPI(base_answers({("GET", "/seasons/inputs"): (200, ok)}))
    step = run(
        "daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path / "a"), "http://api"
    ).find("inputs")
    assert (step.status, step.detail) == (
        "ok",
        f"return dates, box scores and NBA schedule fresh; {told}",
    )
    box = {"input": "box scores", "stale": True, "text": BOX}
    api = FakeAPI(
        base_answers({("GET", "/seasons/inputs"): (200, {"stale": True, "inputs": [box, row]})})
    )
    step = run(
        "daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path / "b"), "http://api"
    ).find("inputs")
    assert (step.status, step.detail) == (
        "failed",
        f"stale: {BOX}; {told}",
    )


def test_the_dailys_inputs_step_passes_fresh_inputs_and_fails_without_an_answer(tmp_path):
    ctx = make_ctx(FakeAPI(base_answers()), Clock("2026-10-29 05:01"), tmp_path)
    assert run("daily", ctx, "http://api").find("inputs").status == "ok"
    api = FakeAPI(base_answers({("GET", "/seasons/inputs"): (500, None)}))
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    assert (report.find("inputs").status, report.find("inputs").detail) == (
        "failed",
        "answered 500",
    )
    assert report.find("solve").status == "ok"


def test_steps_are_timed_from_the_previous_step_and_the_summary_says_how_long(tmp_path):
    api = FakeAPI(base_answers())
    clock = Clock("2026-10-29 05:01")
    ctx = make_ctx(api, clock, tmp_path)
    report = run("daily", ctx, "http://api")
    refresh = report.find("refresh")
    assert (
        refresh.started == report.find("lineup_pages").finished
    )  # a step starts where the last ended
    assert refresh.finished == "2026-10-29T05:02:00-05:00"  # the one 60 s pause between two leagues
    assert "- refresh: ok, 2 leagues refreshed (60 s)" in report.summary()
    assert (
        "- api: ok, 200 on first check, not restarted\n" in report.summary()
    )  # untimed-looking: under 2 s
    logged = report.to_dict()["steps"][0]
    assert logged["started"] == "2026-10-29T05:01:00-05:00" and "finished" in logged


def test_skip_solve_leaves_a_league_out_and_says_so(tmp_path):
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-29 05:01"), tmp_path, skip_solve=frozenset({"31822"}))
    report = run("daily", ctx, "http://api")
    solved = [p for p in api.paths("GET") if p.endswith("/moves")]
    assert solved == [f"/seasons/{k}/moves" for k in PUBLIC]  # the private league never asked
    solve = report.find("solve")
    assert solve.status == "ok"
    assert solve.detail == "2 leagues solved, all 200; left out by --skip-solve: 31822"
    assert solve.data["left_out"] == ["31822"]
    assert marker(report)["steps"]["solve"]["status"] == "ok"


def test_daily_marker_has_the_eight_step_keys_and_no_exports(tmp_path):
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-29 05:01"), tmp_path)
    report = run("daily", ctx, "http://api")
    m = marker(report)
    assert tuple(m["steps"]) == MARKER_STEPS
    assert m["steps"]["refresh"] == {"status": "ok", "detail": "2 leagues refreshed"}
    assert m["steps"]["exports"]["status"] == "skipped"
    assert m["exports"] == {}
    assert m["started_at"].endswith("-05:00") and m["finished_at"] >= m["started_at"]


def test_daily_posts_nothing_with_posting_off_and_a_dry_run_writes_nothing(tmp_path):
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-29 05:01"), tmp_path, posting=False)
    report = run("daily", ctx, "http://api")
    assert report.find("post").status == "skipped" and not ctx.notes["_posts"]

    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-29 05:01"), tmp_path, dry_run=True)
    report = run("daily", ctx, "http://api")
    assert not api.paths("POST")  # no refresh, no build
    assert all(p == "/seasons" or "/moves" not in p for p in api.paths("GET"))
    assert {
        s.status for s in report.steps if s.name in ("refresh", "solve", "queue_build", "post")
    } == {"skipped"}
    assert report.find("digest").status == "ok"  # reads still run


def test_refresh_retries_a_503_after_the_cool_off_and_a_502_at_once(tmp_path):
    seen = {"252098": 0, "230585": 0}

    def limited(_body, league="252098"):
        seen[league] += 1
        if seen[league] == 1:
            return 503, {"detail": "999"}, {"retry-after": "900"}
        return 202, {"refresh": {}}

    def flaky(_body):
        seen["230585"] += 1
        return (502, {"detail": "yahoo"}) if seen["230585"] == 1 else (202, {})

    api = FakeAPI(
        base_answers(
            {
                ("POST", "/seasons/252098/refresh"): limited,
                ("POST", "/seasons/230585/refresh"): flaky,
            }
        )
    )
    clock = Clock("2026-10-29 05:05")
    ctx = make_ctx(api, clock, tmp_path)
    refresh_all(ctx, PUBLIC, "05:45")
    sleeps = ctx.notes["_sleeps"].calls
    assert sleeps == [60.0, 900.0]  # the pace, then the cool-off (max of Retry-After and 600 s)
    assert seen == {"252098": 2, "230585": 2}
    assert ctx.report.find("refresh").status == "ok"


def test_refresh_skips_the_retry_pass_past_the_cutoff_and_reports_the_league_failed(tmp_path):
    api = FakeAPI(
        base_answers(
            {
                ("POST", "/seasons/252098/refresh"): (
                    503,
                    {"detail": "999"},
                    {"retry-after": "300"},
                ),
            }
        )
    )
    ctx = make_ctx(api, Clock("2026-10-29 05:40"), tmp_path)
    refresh_all(ctx, PUBLIC, "05:45")
    step = ctx.report.find("refresh")
    assert step.status == "failed"
    assert "252098 (503)" in step.detail and "no retry pass" in step.detail
    assert ctx.notes["_sleeps"].calls == [60.0]


# --------------------------------------------------------------------------- windows, STOP, API
@pytest.mark.parametrize(
    "name,when",
    [
        ("daily", "2026-10-29 06:30"),
        ("morning", "2026-10-29 07:30"),
        ("evening-pass", "2026-10-29 22:58"),
        ("monday", "2026-10-26 13:00"),
    ],
)
def test_a_routine_outside_its_window_is_refused_and_calls_nothing(tmp_path, name, when):
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock(when), tmp_path, routine=name)
    report = run(name, ctx, "http://api")
    assert report.refused and name in report.refused or "Monday" in report.refused
    assert api.calls == [] and report.finished is not None


def test_monday_on_a_tuesday_is_refused_unless_forced(tmp_path):
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-27 06:05"), tmp_path, routine="monday")
    assert run("monday", ctx, "http://api").refused == "not a Monday (Tuesday)"
    ctx = make_ctx(FakeAPI(base_answers()), Clock("2026-10-27 06:05"), tmp_path, routine="monday")
    report = run("monday", ctx, "http://api", force=True)
    assert report.refused is None and report.find("window").detail.startswith("forced")


def test_stop_file_ends_a_pass_before_any_league_is_read(tmp_path):
    (tmp_path / "autopilot").mkdir()
    (tmp_path / "autopilot" / "STOP").write_text("")
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-29 07:50"), tmp_path, routine="morning")
    report = run("morning", ctx, "http://api")
    assert report.stopped and api.paths() == ["/seasons"]  # the API check only


def test_a_pass_never_starts_a_down_api_but_the_daily_tries_once(tmp_path):
    api = FakeAPI({("GET", "/seasons"): (503, {})})
    ctx = make_ctx(api, Clock("2026-10-29 07:50"), tmp_path, routine="morning")
    report = run("morning", ctx, "http://api")
    assert report.find("api").status == "failed" and ctx.notes["_scripts"] == []
    assert report.alerts and "down" in report.alerts[0]

    ctx = make_ctx(api, Clock("2026-10-29 05:02"), tmp_path)
    report = run("daily", ctx, "http://api")
    assert ctx.notes["_scripts"] == [["draft_day.py", "servers", "--start"]]
    assert ctx.notes["_sleeps"].calls == [10]
    assert report.any_failed and report.find("refresh") is None


def test_an_unreachable_api_is_reported_as_such(tmp_path):
    def down(method, path, body=None, timeout=60.0):
        raise Unreachable("http://api: refused")

    ctx = make_ctx(down, Clock("2026-10-29 21:05"), tmp_path, routine="evening-build")
    report = run("evening-build", ctx, "http://api")
    assert report.find("api").status == "failed" and "unreachable" in report.find("api").detail


# --------------------------------------------------------------------------- the passes' plans
def due_answers():
    return base_answers(
        {
            ("GET", "/seasons/252098/autopilot/moves/due"): (
                200,
                {
                    "mode": "live",
                    "stop": False,
                    "entries": [
                        {"id": "e1", "page": "/nba/252098/addplayer?apid=111"},
                        {"id": "e2", "page": "/nba/252098/addplayer?apid=222"},
                        {"id": "bad", "page": "/nba/999999/addplayer?apid=333"},
                    ],
                    "il_first": [
                        {
                            "entry": "e2",
                            "player": 5,
                            "slot": "IL",
                            "date": "2026-10-29",
                            "page": f"{YAHOO}/nba/252098/2?date=2026-10-29",
                        }
                    ],
                },
            ),
            ("GET", "/seasons/230585/autopilot/moves/due"): (
                200,
                {"mode": "off", "entries": [], "reason": "mode off"},
            ),
        }
    )


def test_moves_plan_puts_il_moves_first_and_checks_every_page(tmp_path):
    ctx = make_ctx(FakeAPI(due_answers()), Clock("2026-10-29 07:50"), tmp_path, routine="morning")
    plan = moves_plan(ctx, PUBLIC, "pickandroll-moves", "pickandroll-il")
    assert [o.kind for o in plan.openings] == ["il", "moves"]
    assert plan.openings[0].url == f"{YAHOO}/nba/252098/2?date=2026-10-29#pickandroll-il"
    assert plan.openings[0].wait_s == 30.0 and plan.openings[0].entry == "e2"
    assert plan.openings[1].url == f"{YAHOO}/nba/252098/addplayer?apid=111#pickandroll-moves"
    assert plan.entries == ["e2", "e1"] and plan.leagues == ["252098"]
    assert plan.reasons["230585"] == "mode off"
    assert "not the league's" in plan.reasons["252098:bad"]


def test_morning_without_a_browser_reports_the_plan_and_opens_no_pass_record(tmp_path):
    api = FakeAPI(due_answers())
    ctx = make_ctx(api, Clock("2026-10-29 07:50"), tmp_path, routine="morning")
    report = run("morning", ctx, "http://api")
    assert report.find("due").detail.startswith("2 entries due in 1 leagues")
    moves = report.find("moves")
    assert moves.status == "skipped" and "2 pages would open" in moves.detail
    assert len(moves.data["plan"]) == 2
    assert "/autopilot/passes" not in " ".join(api.paths("POST"))
    assert report.find("check") is None  # nothing opened, nothing to check


class FakeBrowser:
    reason = ""

    def __init__(self, signed=True, clock=None, land=None):
        self.signed, self.opened, self.closed, self.clock, self.land = (
            signed,
            [],
            False,
            clock,
            land,
        )

    def available(self):
        return True

    def signed_in(self, site):
        return self.sign_check(site).state == SIGNED_IN

    def sign_check(self, site):
        if isinstance(self.signed, SignCheck):
            return self.signed
        return SignCheck(SIGNED_IN if self.signed else SIGNED_OUT)

    def export(self, kind):
        return None

    def open(self, url, wait_s):
        self.opened.append((url, wait_s))
        if self.clock:
            self.clock.advance(wait_s)
        return self.land(url) if self.land else url

    def count(self, selector):
        return 1

    def close(self):
        self.closed = True


def test_morning_with_a_browser_opens_the_pages_and_keeps_the_pass_record(tmp_path):
    passes = []

    def open_pass(body):
        passes.append(("open", body))
        return 200, {"id": "2026-10-29:moves:1"}

    api = FakeAPI(
        due_answers()
        | {
            ("POST", "/autopilot/passes"): open_pass,
            ("POST", "/autopilot/passes/2026-10-29:moves:1/opening"): lambda b: (
                passes.append(("opening", b)),
                (200, {}),
            )[1],
            ("POST", "/autopilot/passes/2026-10-29:moves:1/done"): lambda b: (
                passes.append(("done", b)),
                (200, {}),
            )[1],
            ("GET", "/seasons/252098/autopilot/moves"): (
                200,
                {
                    "today": [{"trigger": "routine", "outcome": "would_claim", "reason": None}],
                    "il_today": [{"outcome": "would_move"}],
                    "start_active_today": [],
                },
            ),
        }
    )
    clock = Clock("2026-10-29 07:50")
    # The IL chain happened: after the IL wait the tab is on the entry's add page.
    chained = f"{YAHOO}/nba/252098/addplayer?apid=222#pickandroll-moves"
    browser = FakeBrowser(clock=clock, land=lambda u: chained if "#pickandroll-il" in u else u)
    ctx = make_ctx(api, clock, tmp_path, routine="morning", browser=browser)
    report = run("morning", ctx, "http://api")
    assert [u.split("#")[1] for u, _ in browser.opened] == ["pickandroll-il", "pickandroll-moves"]
    assert "il_stayed" not in ctx.notes
    assert passes[0] == (
        "open",
        {"kind": "moves", "trigger": "routine", "leagues": ["252098"], "entries": ["e2", "e1"]},
    )
    assert [p[1] for p in passes if p[0] == "opening"] == [
        {"league": "252098", "entry": "e2"},
        {"league": "252098", "entry": "e1"},
    ]
    assert passes[-1] == ("done", {"summary": "2 pages opened in 1 leagues: 1 would claim"})
    assert report.find("moves").status == "ok"
    assert (
        report.find("check").status == "ok"
        and "would_claim" in report.find("check").data["lines"][0]
    )
    assert browser.closed


def test_an_il_opening_that_stays_on_the_team_page_gets_its_add_page_opened_by_the_pass(tmp_path):
    passes = []
    api = FakeAPI(
        due_answers()
        | {
            ("POST", "/autopilot/passes"): lambda b: (200, {"id": "2026-10-29:moves:1"}),
            ("POST", "/autopilot/passes/2026-10-29:moves:1/opening"): lambda b: (
                passes.append(b),
                (200, {}),
            )[1],
            ("POST", "/autopilot/passes/2026-10-29:moves:1/done"): lambda b: (
                passes.append(b),
                (200, {}),
            )[1],
            ("GET", "/seasons/252098/autopilot/moves"): (
                200,
                {"today": [{"trigger": "routine", "outcome": "would_claim", "reason": None}]},
            ),
        }
    )
    clock = Clock("2026-10-29 07:50")
    browser = FakeBrowser(clock=clock)  # lands where it is sent: the IL tab stays on the team page
    ctx = make_ctx(api, clock, tmp_path, routine="morning", browser=browser)
    report = run("morning", ctx, "http://api")
    # The IL page, then the entry's own add page opened by the pass (the moves fragment, twelve
    # seconds), then the other due entry.
    assert browser.opened == [
        (f"{YAHOO}/nba/252098/2?date=2026-10-29#pickandroll-il", 30.0),
        (f"{YAHOO}/nba/252098/addplayer?apid=222#pickandroll-moves", 12.0),
        (f"{YAHOO}/nba/252098/addplayer?apid=111#pickandroll-moves", 12.0),
    ]
    assert passes[:3] == [
        {"league": "252098", "entry": "e2"},
        {"league": "252098", "entry": "e2"},
        {"league": "252098", "entry": "e1"},
    ]
    assert passes[-1] == {
        "summary": "3 pages opened in 1 leagues: 1 would claim,"
        " add pages opened by the pass after an IL stay: e2"
    }
    assert ctx.notes["il_stayed"] == ["e2"]
    step = report.find("moves")
    assert step.status == "ok" and step.data["stayed"] == ["e2"]
    assert step.data["plan"][0].endswith(
        "(30 s), then " + browser.opened[1][0] + " (12 s) if the tab stays"
    )


def test_a_signed_out_browser_opens_nothing_and_alerts(tmp_path):
    api = FakeAPI(due_answers())
    ctx = make_ctx(
        api,
        Clock("2026-10-29 07:50"),
        tmp_path,
        routine="morning",
        browser=FakeBrowser(signed=False),
    )
    report = run("morning", ctx, "http://api")
    assert (
        report.find("moves").status == "failed" and "not signed in" in report.find("moves").detail
    )
    assert report.alerts == ["the browser profile is signed out of yahoo"]
    assert "/autopilot/passes" not in " ".join(api.paths("POST"))


def test_a_check_page_that_did_not_load_opens_nothing_and_never_asks_for_a_sign_in(tmp_path):
    api = FakeAPI(due_answers())
    check = SignCheck(NOT_LOADED, "HTTP 502 at the check page", 3)
    ctx = make_ctx(
        api, Clock("2026-10-29 07:50"), tmp_path, routine="morning", browser=FakeBrowser(check)
    )
    report = run("morning", ctx, "http://api")
    step = report.find("moves")
    assert step.status == "failed" and "did not load after 3 tries" in step.detail
    assert "not signed in" not in step.detail and step.data["signin"]["tries"] == 3
    [alert] = report.alerts
    assert "did not load" in alert and "signed out" not in alert
    assert "/autopilot/passes" not in " ".join(api.paths("POST"))


def test_evening_pass_stops_opening_at_22_58_and_names_the_unopened(tmp_path):
    many = [{"id": f"e{i}", "page": f"/nba/252098/addplayer?apid={i}"} for i in range(1, 6)]
    api = FakeAPI(
        due_answers()
        | {
            ("GET", "/seasons/252098/autopilot/moves/due"): (
                200,
                {"mode": "live", "stop": False, "entries": many, "il_first": []},
            ),
            ("POST", "/autopilot/passes"): (200, {"id": "p"}),
            ("POST", "/autopilot/passes/p/opening"): (200, {}),
            ("POST", "/autopilot/passes/p/done"): (200, {}),
            ("GET", "/seasons/252098/autopilot/moves"): (
                200,
                {"today": [{"trigger": "routine_evening", "outcome": "claimed"}]},
            ),
        }
    )
    clock = Clock("2026-10-29 22:57:40")  # 12 s a page: the second opening crosses 22:58
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(api, clock, tmp_path, routine="evening-pass", browser=browser)
    report = run("evening-pass", ctx, "http://api")
    assert len(browser.opened) == 2
    moves = report.find("moves")
    assert (
        moves.status == "ok"
        and "stopped at 22:58 with 3 entries unopened: e3, e4, e5" in moves.detail
    )
    assert moves.data["unopened"] == ["e3", "e4", "e5"]


def test_late_pass_resolves_only_the_leagues_it_opened_and_checks_the_light(tmp_path):
    status = {
        "leagues": [
            {
                "league": "252098",
                "yahoo": {"rows": [{"read_at": "2026-10-29T15:05:00-05:00"}]},
                "recommendations": {
                    "rows": [{"kind": "moves", "built_at": "2026-10-29T15:06:00-05:00"}]
                },
            },
            {
                "league": "230585",
                "yahoo": {"rows": [{"read_at": "2026-10-29T15:05:00-05:00"}]},
                "recommendations": {
                    "rows": [{"kind": "moves", "built_at": "2026-10-29T05:30:00-05:00"}]
                },
            },
        ]
    }
    assert behind_the_read(status, PUBLIC) == ["230585"]
    assert behind_the_read(status, ["999"]) == ["999 (no status row)"]

    api = FakeAPI(
        due_answers()
        | {
            ("GET", "/seasons/status"): (200, status),
            ("POST", "/autopilot/passes"): (200, {"id": "p"}),
            ("POST", "/autopilot/passes/p/opening"): (200, {}),
            ("POST", "/autopilot/passes/p/done"): (200, {}),
            ("GET", "/seasons/252098/autopilot"): (
                200,
                {"today": [{"trigger": "routine_late", "outcome": "would_set"}]},
            ),
            ("GET", "/seasons/230585/autopilot"): (
                200,
                {"today": [{"trigger": "routine_late", "outcome": "would_set"}]},
            ),
            ("GET", "/seasons/252098/autopilot/moves"): (200, {"today": []}),
            ("GET", "/seasons/230585/autopilot/moves"): (200, {"today": []}),
        }
    )
    clock = Clock("2026-10-29 15:02")
    ctx = make_ctx(api, clock, tmp_path, routine="late", browser=FakeBrowser(clock=clock))
    report = run("late", ctx, "http://api")
    assert report.find("lineup").status == "ok"  # both leagues' team pages (lineup steps open)
    resolved = [p for p in api.paths("GET") if p.endswith("/moves") and "autopilot" not in p]
    assert resolved == ["/seasons/252098/moves", "/seasons/230585/moves"]
    assert report.find("resolve").status == "ok"
    assert report.find("status").status == "failed" and "230585" in report.find("status").detail


def test_a_lineup_page_gets_thirty_seconds_so_a_live_set_is_never_cut_off(tmp_path):
    # 2026-11-02 (#301): eight seconds left the extension four or five after its post, and five
    # of nine live late runs were cut off mid-set when the tab went on to the next league.
    assert LINEUP_WAIT_S == 30.0
    api = FakeAPI(
        base_answers()
        | {
            ("POST", "/autopilot/passes"): (200, {"id": "p"}),
            ("POST", "/autopilot/passes/p/opening"): (200, {}),
            ("POST", "/autopilot/passes/p/done"): (200, {}),
        }
    )
    clock = Clock("2026-10-29 15:02")
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(api, clock, tmp_path, routine="late", browser=browser)
    run("late", ctx, "http://api")
    lineup = [(u, w) for u, w in browser.opened if "#pickandroll-lineup-late" in u]
    assert len(lineup) == len(PUBLIC) and {w for _, w in lineup} == {30.0}


# --------------------------------------------------------------------------- the Monday
def test_monday_runs_the_scripts_in_order_and_posts_only_real_output(tmp_path):
    answers = {
        ("season.py", "record"): (
            0,
            "252098 week 2: recorded (pages: taken 7)\n230585 week 2: failed (502): yahoo\n",
            "",
        ),
        ("season.py", "scorecard"): (0, "## Scorecard, week 2\n\n| league |\n", ""),
        ("season.py", "monday"): (
            0,
            "## Monday 2026-10-26\n\nno change\n",
            "2026-10-26: K1 kept\n",
        ),
    }

    def run_script(args):
        scripts.append(list(args))
        if args[:2] == ["season.py", "record"] and len(args) > 2 and args[2] != "--all":
            return 0, f"{args[2]} week 2: recorded\n", ""
        return answers.get(tuple(args[:2]), (0, "", ""))

    scripts: list[list[str]] = []
    api = FakeAPI(base_answers())
    ctx = make_ctx(api, Clock("2026-10-26 06:03"), tmp_path, routine="monday")
    ctx.run_script = run_script
    report = run("monday", ctx, "http://api")
    names = [a[1] for a in scripts if a[0] == "season.py"]
    assert names == ["record", "record", "scorecard", "monday"]  # the 5xx league once more
    assert ctx.notes["_sleeps"].calls == [60]
    posts = ctx.notes["_posts"]
    assert [p[0] for p in posts] == [127, 127]
    assert posts[0][1].startswith("## Scorecard, week 2") and posts[1][1].startswith("## Monday")
    assert report.find("record").status == "failed"  # a failed league is said as such
    assert report.find("monday").detail.startswith("2026-10-26: K1 kept | posted")
    assert api.paths("POST")[-1] == "/autopilot/queue/build"


def test_monday_scorecard_without_a_week_and_a_refused_step_post_nothing(tmp_path):
    def run_script(args):
        if args[1] == "scorecard":
            return 0, "## Scorecard\n\nNo week is recorded yet.\n", ""
        if args[1] == "monday":
            return 1, "", "2026-10-26: refused: no week recorded\n"
        return 0, "252098 week 1: unchanged\n", ""

    ctx = make_ctx(FakeAPI(base_answers()), Clock("2026-10-26 06:03"), tmp_path, routine="monday")
    ctx.run_script = run_script
    report = run("monday", ctx, "http://api")
    assert report.find("scorecard").detail == "no week recorded, nothing posted"
    assert report.find("monday").status == "skipped" and "refused" in report.find("monday").detail
    assert ctx.notes["_posts"] == []


# --------------------------------------------------------------------------- the script
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "routine.py"


def test_the_script_refuses_outside_the_window_and_writes_nothing(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("routine_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    code = module.main(
        [
            "morning",
            "--skip-solve",
            "31822",
            "--api",
            "http://127.0.0.1:9",
            "--data",
            str(tmp_path),
            "--now",
            "2026-10-29 03:00",
        ]
    )
    assert code == module.REFUSED
    assert "outside the morning window 07:45-14:30" in capsys.readouterr().out
    assert not (tmp_path / "routine").exists()


def test_the_script_reports_an_unreachable_api(tmp_path, capsys):
    spec = importlib.util.spec_from_file_location("routine_script", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    code = module.main(
        [
            "evening-build",
            "--api",
            "http://127.0.0.1:9",
            "--data",
            str(tmp_path),
            "--now",
            "2026-10-29 21:05",
            "--no-post",
        ]
    )
    assert code == module.UNREACHABLE
    out = capsys.readouterr().out
    assert "api: failed" in out and "unreachable" in out
    log = (
        json.loads((tmp_path / "routine" / "runs" / "2026-10-29-evening-build.json").read_text())
        if (tmp_path / "routine" / "runs").exists()
        else None
    )
    assert log is None  # an unreachable API writes no run log


def test_windows_cover_every_routine():
    assert set(WINDOWS) == {
        "daily",
        "morning",
        "late",
        "evening-build",
        "evening-pass",
        "monday",
        "signin",
        "pretip",
        "tipcheck",
        "approve",
    }
    o = Opening("252098", "moves", "u", 12.0)
    assert o.entry is None


# --------------------------------------------------------------------------- comebacks before the queue (#360)
def _drop_run(at, outcome="dropped", mode="live", entry="comeback:6707"):
    return {"at": at, "mode": mode, "outcome": outcome, "entry": entry, "player": 10333}


def _moves_route(*drops):
    return (200, {"today": [], "drop_today": list(drops)})


def test_comeback_touched_counts_a_live_comeback_drop_since_the_passes_and_nothing_else(tmp_path):
    from pickandroll.routine.steps import comeback_touched

    since = datetime.fromisoformat("2026-11-10 05:30").replace(tzinfo=CENTRAL)
    api = FakeAPI(
        {
            # A live comeback drop after the passes began: solved again.
            ("GET", "/seasons/224319/autopilot/moves"): _moves_route(
                _drop_run("2026-11-10T05:35:00-06:00")
            ),
            # Unconfirmed may have dropped him: counted.
            ("GET", "/seasons/251146/autopilot/moves"): _moves_route(
                _drop_run("2026-11-10T05:38:00-06:00", "unconfirmed")
            ),
            # A dry run, a skip, a churn's held drop and an earlier run change nothing now.
            ("GET", "/seasons/252098/autopilot/moves"): _moves_route(
                _drop_run("2026-11-10T05:36:00-06:00", "would_drop", "dry_run"),
                _drop_run("2026-11-10T05:36:00-06:00", "skipped"),
                _drop_run("2026-11-10T05:37:00-06:00", entry="2026-11-10:252098:1:2"),
                _drop_run("2026-11-10T05:10:00-06:00"),
            ),
            # A route that does not answer leaves the earlier solve standing.
            ("GET", "/seasons/223259/autopilot/moves"): (500, {}),
        }
    )
    ctx = make_ctx(api, Clock("2026-11-10 05:45"), tmp_path)
    leagues = ["224319", "251146", "252098", "223259"]
    assert comeback_touched(ctx, leagues, since) == ["224319", "251146"]


def test_the_daily_solves_again_only_the_leagues_a_comeback_touched_before_its_queue(
    tmp_path, monkeypatch
):
    from pickandroll.routine import routines

    # The browser opened both public leagues; only 252098's comeback dropped a player.
    def opened(ctx, name, plan, *a, **kw):
        ctx.report.ok(name, "opened")
        return list(PUBLIC)

    monkeypatch.setattr(routines, "browser_pass", opened)
    monkeypatch.setattr(routines, "pass_check", lambda *a, **kw: None)
    api = FakeAPI(
        base_answers(
            {
                ("GET", "/seasons/252098/autopilot/moves"): _moves_route(
                    _drop_run("2026-10-29T05:40:00-05:00")
                ),
                ("GET", "/seasons/230585/autopilot/moves"): _moves_route(),
            }
        )
    )
    clock = Clock("2026-10-29 05:01")
    report = run("daily", make_ctx(api, clock, tmp_path), "http://api")
    calls = api.paths()
    build = calls.index("/autopilot/queue/build")
    solves = [i for i, p in enumerate(calls) if p == "/seasons/252098/moves"]
    assert len(solves) == 2 and solves[1] < build  # solved again, before the queue
    assert calls.count("/seasons/230585/moves") == 1  # untouched: solved once
    step = report.find("resolve_comebacks")
    assert step.status == "ok" and step.detail.startswith("1 leagues solved")


def test_the_daily_without_a_comeback_drop_solves_nothing_again(tmp_path):
    api = FakeAPI(base_answers())
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    # No browser: nothing opened, so nothing is asked and nothing solved twice.
    assert not any(p.endswith("/autopilot/moves") for p in api.paths())
    assert api.paths().count("/seasons/252098/moves") == 1
    step = report.find("resolve_comebacks")
    assert step.status == "skipped" and "no comeback dropped a player" in step.detail


# --------------------------------------------------------------------------- IL crossings before the queue (#415)
def _lineup_run(at, *steps, mode="live", outcome="set"):
    return {"at": at, "mode": mode, "trigger": "routine", "outcome": outcome, "steps": list(steps)}


def _il_step(from_slot="IL", to_slot="BN", outcome="set", kind="return", drop=None, player=6581):
    return {
        "player": player,
        "from_slot": from_slot,
        "to_slot": to_slot,
        "kind": kind,
        "drop": drop,
        "outcome": outcome,
    }


def _lineup_route(*runs):
    return (200, {"today": list(runs)})


def test_lineup_touched_counts_a_live_set_step_across_the_il_line_since_the_passes(tmp_path):
    from pickandroll.routine.steps import lineup_touched

    since = datetime.fromisoformat("2026-11-17 05:30").replace(tzinfo=CENTRAL)
    api = FakeAPI(
        {
            # 2026-11-17: two returns from IL to the bench with no drop.
            ("GET", "/seasons/224319/autopilot"): _lineup_route(
                _lineup_run(
                    "2026-11-17T05:32:00-06:00",
                    _il_step(),
                    _il_step(player=6408),
                )
            ),
            # A return from IL+ to an active slot, and a move into IL: both said.
            ("GET", "/seasons/251146/autopilot"): _lineup_route(
                _lineup_run(
                    "2026-11-17T05:36:00-06:00",
                    _il_step("IL+", "UTIL", player=5767),
                    _il_step("BN", "IL", kind="swap", player=10333),
                )
            ),
            # Crosses nothing: a swap between active slots, a step between IL and IL+, a step
            # not set, a dry run, a run before the passes began.
            ("GET", "/seasons/252098/autopilot"): _lineup_route(
                _lineup_run("2026-11-17T05:33:00-06:00", _il_step("PG", "BN", kind="swap")),
                _lineup_run("2026-11-17T05:33:00-06:00", _il_step("IL", "IL+", kind="swap")),
                _lineup_run(
                    "2026-11-17T05:34:00-06:00",
                    _il_step(outcome="failed"),
                    _il_step(outcome="skipped"),
                    outcome="failed",
                ),
                _lineup_run(
                    "2026-11-17T05:35:00-06:00",
                    _il_step(outcome="would_set"),
                    mode="dry_run",
                    outcome="would_set",
                ),
                _lineup_run("2026-11-17T05:10:00-06:00", _il_step()),
            ),
            # A route that does not answer leaves the earlier solve standing.
            ("GET", "/seasons/223259/autopilot"): (500, {}),
        }
    )
    ctx = make_ctx(api, Clock("2026-11-17 05:45"), tmp_path)
    leagues = ["224319", "251146", "252098", "223259"]
    assert lineup_touched(ctx, leagues, since) == {
        "224319": ["IL returns"],
        "251146": ["IL returns", "IL moves"],
    }


def test_resolved_because_groups_the_leagues_by_their_reasons():
    from pickandroll.routine.steps import resolved_because

    assert resolved_because({"224319": ["IL returns"], "251146": ["IL returns"]}) == (
        "re-solved 224319, 251146 (IL returns)"
    )
    assert resolved_because(
        {"252098": ["comeback drop"], "224319": ["IL returns"], "230585": ["comeback drop"]}
    ) == ("re-solved 252098, 230585 (comeback drop); re-solved 224319 (IL returns)")


def _daily_opening_public(monkeypatch):
    from pickandroll.routine import routines

    def opened(ctx, name, plan, *a, **kw):
        ctx.report.ok(name, "opened")
        return list(PUBLIC)

    monkeypatch.setattr(routines, "browser_pass", opened)
    monkeypatch.setattr(routines, "pass_check", lambda *a, **kw: None)


def test_the_daily_solves_again_a_league_whose_lineup_returned_a_player_from_il(
    tmp_path, monkeypatch
):
    # 2026-11-17: the lineup pass returned a player from IL to the bench with no drop after the
    # solve; that league is solved again before the queue, the other is not.
    _daily_opening_public(monkeypatch)
    api = FakeAPI(
        base_answers(
            {
                ("GET", "/seasons/252098/autopilot"): _lineup_route(
                    _lineup_run("2026-10-29T05:40:00-05:00", _il_step())
                ),
                ("GET", "/seasons/230585/autopilot"): _lineup_route(
                    _lineup_run("2026-10-29T05:40:00-05:00", _il_step("PG", "BN", kind="swap"))
                ),
            }
        )
    )
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    calls = api.paths()
    build = calls.index("/autopilot/queue/build")
    solves = [i for i, p in enumerate(calls) if p == "/seasons/252098/moves"]
    assert len(solves) == 2 and solves[1] < build
    assert calls.count("/seasons/230585/moves") == 1
    step = report.find("resolve_comebacks")
    assert step.status == "ok"
    assert step.detail.startswith("1 leagues solved")
    assert "re-solved 252098 (IL returns)" in step.detail


def test_the_daily_solves_again_a_league_whose_lineup_moved_a_player_to_il(tmp_path, monkeypatch):
    _daily_opening_public(monkeypatch)
    api = FakeAPI(
        base_answers(
            {
                ("GET", "/seasons/230585/autopilot"): _lineup_route(
                    _lineup_run("2026-10-29T05:40:00-05:00", _il_step("BN", "IL+", kind="swap"))
                ),
            }
        )
    )
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    calls = api.paths()
    solves = [i for i, p in enumerate(calls) if p == "/seasons/230585/moves"]
    assert len(solves) == 2 and solves[1] < calls.index("/autopilot/queue/build")
    assert calls.count("/seasons/252098/moves") == 1
    assert "re-solved 230585 (IL moves)" in report.find("resolve_comebacks").detail


@pytest.mark.parametrize(
    "lineup",
    [
        _lineup_run(
            "2026-10-29T05:40:00-05:00",
            _il_step(outcome="would_set"),
            mode="dry_run",
            outcome="would_set",
        ),
        _lineup_run("2026-10-29T05:40:00-05:00", _il_step(outcome="failed"), outcome="failed"),
        _lineup_run("2026-10-29T04:40:00-05:00", _il_step()),
    ],
    ids=["dry-run", "not-set", "before-the-passes"],
)
def test_the_daily_does_not_solve_again_on_a_lineup_run_that_changed_nothing(
    tmp_path, monkeypatch, lineup
):
    _daily_opening_public(monkeypatch)
    api = FakeAPI(base_answers({("GET", "/seasons/252098/autopilot"): _lineup_route(lineup)}))
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    assert api.paths().count("/seasons/252098/moves") == 1
    step = report.find("resolve_comebacks")
    assert step.status == "skipped" and "no lineup step crossed the IL line" in step.detail


def test_the_daily_names_both_reasons_when_a_comeback_dropped_and_returned(tmp_path, monkeypatch):
    # A comeback (#360): its drop, then its return from IL; one re-solve, both reasons named.
    _daily_opening_public(monkeypatch)
    api = FakeAPI(
        base_answers(
            {
                ("GET", "/seasons/252098/autopilot/moves"): _moves_route(
                    _drop_run("2026-10-29T05:40:00-05:00")
                ),
                ("GET", "/seasons/252098/autopilot"): _lineup_route(
                    _lineup_run("2026-10-29T05:41:00-05:00", _il_step(drop=10333))
                ),
            }
        )
    )
    report = run("daily", make_ctx(api, Clock("2026-10-29 05:01"), tmp_path), "http://api")
    assert api.paths().count("/seasons/252098/moves") == 2
    detail = report.find("resolve_comebacks").detail
    assert "re-solved 252098 (comeback drop, IL returns)" in detail


# --------------------------------------------------------------------------- #403: read fresh, count
def fresh_answers(clock, read_at=None, today=None):
    """A morning with one live league: its due names my team (2) and two entries; asked again
    after the fresh read of my team page, it names one (the read judged the other)."""
    asked: list[int] = []

    def due(_body):
        asked.append(1)
        entries = [{"id": "e1", "page": "/nba/252098/addplayer?apid=111"}]
        if len(asked) == 1:
            entries.append({"id": "e2", "page": "/nba/252098/addplayer?apid=222"})
        return 200, {"mode": "live", "stop": False, "team": 2, "entries": entries}

    answers = base_answers(
        {
            ("GET", "/seasons/252098/autopilot/moves/due"): due,
            ("GET", "/seasons/230585/autopilot/moves/due"): (
                200,
                {"mode": "off", "entries": [], "reason": "mode off"},
            ),
            ("GET", "/seasons/252098"): lambda _b: (
                200,
                {"fetched": {"roster/2": {"at": read_at or clock().isoformat(), "source": "x"}}},
            ),
            ("POST", "/autopilot/passes"): lambda _b: (200, {"id": "p"}),
            ("POST", "/autopilot/passes/p/opening"): lambda _b: (200, {}),
            ("POST", "/autopilot/passes/p/done"): lambda _b: (200, {}),
            ("GET", "/seasons/252098/autopilot/moves"): (200, {"today": today or []}),
        }
    )
    return answers, asked


def test_a_pass_reads_my_team_page_first_and_plans_again_on_that_read(tmp_path):
    """#403: before its claims the pass opens my team page with no fragment (the extension posts
    it), checks that the read landed, and asks the due route again: the claims go on that read."""
    clock = Clock("2026-11-16 09:15")
    answers, asked = fresh_answers(clock)
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
    report = run("morning", ctx, "http://api")
    assert [u for u, _ in browser.opened] == [
        f"{YAHOO}/nba/252098/2",
        f"{YAHOO}/nba/252098/addplayer?apid=111#pickandroll-moves",
    ]
    assert browser.opened[0][1] == 8.0
    assert len(asked) == 2
    step = report.find("fresh_reads")
    assert step.status == "ok" and step.detail == "1 of 1 team pages read"
    assert report.find("due").data["entries"] == ["e1"]


def test_a_fresh_read_that_did_not_land_fails_its_step_and_the_pass_goes_on(tmp_path):
    clock = Clock("2026-11-16 09:15")
    # The stored read is the daily's, 05:18 CT: the page opened, its post never came.
    answers, asked = fresh_answers(clock, read_at="2026-11-16T11:18:00+00:00")
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
    report = run("morning", ctx, "http://api")
    step = report.find("fresh_reads")
    assert step.status == "failed"
    assert step.detail == "0 of 1 team pages read; opened, no read landed: 252098"
    assert len(asked) == 1  # no read to plan again on: the first plan stands
    assert report.find("moves") is not None and len(browser.opened) == 3


def test_a_pass_without_a_team_named_reads_nothing_fresh(tmp_path):
    clock = Clock("2026-10-29 07:50")
    ctx = make_ctx(FakeAPI(due_answers()), clock, tmp_path, routine="morning")
    plan = moves_plan(ctx, PUBLIC, "pickandroll-moves", "pickandroll-il")
    assert plan.teams == {}
    from pickandroll.routine.routines import fresh_reads

    assert fresh_reads(ctx, plan) is False
    assert ctx.report.find("fresh_reads").status == "skipped"


def test_the_moves_step_counts_its_claims_and_fails_on_a_failed_one(tmp_path):
    """#403: the step names the pass's claims by outcome (its trigger, from the pass's start), so
    a pass with a failed claim never reads plain "ok"; the steps after it still run."""
    clock = Clock("2026-11-16 09:15")
    later = "2026-11-16T15:20:00+00:00"
    today = [
        {"trigger": "routine", "outcome": "claimed", "at": later},
        {"trigger": "routine", "outcome": "failed", "at": later, "reason": "blocked roster"},
        {"trigger": "routine", "outcome": "skipped", "at": later},
        {"trigger": "routine_late", "outcome": "failed", "at": later},
        {"trigger": "routine", "outcome": "failed", "at": "2026-11-16T13:00:00+00:00"},
    ]
    answers, _ = fresh_answers(clock, today=today)
    ctx = make_ctx(
        FakeAPI(answers), clock, tmp_path, routine="morning", browser=FakeBrowser(clock=clock)
    )
    report = run("morning", ctx, "http://api")
    moves = report.find("moves")
    assert moves.status == "failed"
    assert moves.detail == "1 pages opened in 1 leagues: 1 claimed, 1 failed, 1 skipped"
    assert moves.data["outcomes"] == {"claimed": 1, "failed": 1, "skipped": 1}
    assert report.find("check") is not None


def test_skipped_claims_alone_leave_the_moves_step_ok(tmp_path):
    clock = Clock("2026-11-16 09:15")
    later = "2026-11-16T15:20:00+00:00"
    today = [{"trigger": "routine", "outcome": "skipped", "at": later}] * 2
    answers, _ = fresh_answers(clock, today=today)
    ctx = make_ctx(
        FakeAPI(answers), clock, tmp_path, routine="morning", browser=FakeBrowser(clock=clock)
    )
    moves = run("morning", ctx, "http://api").find("moves")
    assert moves.status == "ok" and moves.detail.endswith(": 2 skipped")


def test_a_claim_waiting_on_a_blocked_roster_is_counted_apart_and_leaves_the_step_ok(tmp_path):
    """#533: Yahoo's Error 845 after the fresh read; the extension logs the claim skipped with
    its wait, so the step names it apart and does not fail."""
    clock = Clock("2026-12-14 09:15")
    later = "2026-12-14T15:20:00+00:00"
    why = "blocked roster: Keegan Murray sits on IL and no longer qualifies for it (Error 845); x"
    waiting = {"outcome": "skipped", "reason": f"{why}; waits for the comeback"}
    today = [
        {"trigger": "routine", "outcome": "claimed", "at": later},
        {"trigger": "routine", "outcome": "claimed", "at": later},
        {"trigger": "routine", "outcome": "skipped", "at": later, "entries": [waiting]},
        {
            "trigger": "routine",
            "outcome": "skipped",
            "at": later,
            "entries": [{"outcome": "skipped", "reason": "the drop is protected"}],
        },
    ]
    answers, _ = fresh_answers(clock, today=today)
    ctx = make_ctx(
        FakeAPI(answers), clock, tmp_path, routine="morning", browser=FakeBrowser(clock=clock)
    )
    moves = run("morning", ctx, "http://api").find("moves")
    assert moves.status == "ok"
    assert moves.detail.endswith(": 2 claimed, 1 skipped, 1 waits on a blocked roster")
    assert moves.data["outcomes"] == {"claimed": 2, "skipped": 1, "waits": 1}


# --------------------------------------------------------------------------- #403: the comebacks
STEPS_LIVE = {
    "mode": "live",
    "open": True,
    "date": "2026-11-16",
    "page": f"{YAHOO}/nba/252098/2?date=2026-11-16",
    "comebacks": [{"player": 5, "drop": 9}],
}


def cleared_answers(clock, steps=None):
    """:func:`fresh_answers` with a cleared player on IL in 252098: Yahoo refuses its claims
    until the comeback; the due route names them until a comeback page opened."""
    answers, asked = fresh_answers(clock)
    due = answers[("GET", "/seasons/252098/autopilot/moves/due")]
    back: list[int] = []

    def cleared_due(body):
        code, out = due(body)
        return code, {**out, "held_cleared": [] if back else [{"player": 5, "slot": "IL"}]}

    answers[("GET", "/seasons/252098/autopilot/moves/due")] = cleared_due
    answers[("GET", "/seasons/252098/lineup/steps")] = (200, steps or STEPS_LIVE)
    return answers, asked, back


def test_a_morning_pass_sets_a_cleared_players_comeback_alone_before_its_claims(tmp_path):
    """#403: a cleared player on IL blocks every claim in the league (Error 845): after the fresh
    read the pass opens the team page on the comeback-only fragment, the chain's wait, then asks
    the due route again and places its claims on that answer."""
    clock = Clock("2026-11-16 09:15")
    answers, asked, back = cleared_answers(clock)

    def land(url):
        if url.endswith("#pickandroll-lineup-moves"):
            back.append(1)
        return url

    browser = FakeBrowser(clock=clock, land=land)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
    report = run("morning", ctx, "http://api")
    assert browser.opened[:3] == [
        (f"{YAHOO}/nba/252098/2", 8.0),
        (f"{YAHOO}/nba/252098/2?date=2026-11-16#pickandroll-lineup-moves", 120.0),
        (f"{YAHOO}/nba/252098/addplayer?apid=111#pickandroll-moves", 12.0),
    ]
    assert len(asked) == 3  # first, on the fresh read, after the comeback
    assert report.find("comebacks").status == "ok"
    names = [s.name for s in report.steps]
    assert names.index("fresh_reads") < names.index("comebacks") < names.index("moves")


def test_a_return_needing_no_drop_gets_a_lineup_wait_and_a_league_not_live_none(tmp_path):
    clock = Clock("2026-11-16 09:15")
    returns = {**STEPS_LIVE, "comebacks": [], "returns": [{"player": 5}]}
    answers, _, _ = cleared_answers(clock, returns)
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
    run("morning", ctx, "http://api")
    assert (f"{returns['page']}#pickandroll-lineup-moves", LINEUP_WAIT_S) in browser.opened

    for steps, why in [
        ({**STEPS_LIVE, "mode": "dry_run"}, "252098: lineups dry_run, not live"),
        ({**STEPS_LIVE, "open": False}, "252098: the day is locked"),
        ({**STEPS_LIVE, "comebacks": []}, "252098: no comeback or return in today's steps"),
        ({**STEPS_LIVE, "page": f"{YAHOO}/nba/999/2"}, "252098: page not the league's own"),
    ]:
        answers, asked, _ = cleared_answers(clock, steps)
        browser = FakeBrowser(clock=clock)
        ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
        report = run("morning", ctx, "http://api")
        step = report.find("comebacks")
        assert step.status == "skipped" and step.detail.startswith(why), step.detail
        assert not any("#pickandroll-lineup-moves" in u for u, _ in browser.opened)
        assert len(asked) == 2  # nothing opened: the plan on the fresh read stands


WAITING = {
    "reason": "the tip-off of NYK's game today is not known: a comeback that needs a drop waits",
    "players": [5],
    "steps": [],
    "comeback": True,
    "waits": True,
}


def test_a_comeback_waiting_for_a_tip_off_is_named_in_every_passs_report(tmp_path):
    """#556: it would wait all day in silence: the moves pass says so and why, and so does the
    line of the league in the lineup run's check."""
    said = f"comeback of 5 waits: {WAITING['reason']}"
    clock = Clock("2026-11-16 09:15")
    answers, _, _ = cleared_answers(clock, {**STEPS_LIVE, "comebacks": [], "skipped": [WAITING]})
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="morning", browser=browser)
    step = run("morning", ctx, "http://api").find("comebacks")
    assert (step.status, step.detail) == ("skipped", f"252098: {said}")


def test_no_cleared_player_asks_for_no_lineup_steps(tmp_path):
    clock = Clock("2026-11-16 09:15")
    answers, _ = fresh_answers(clock)
    api = FakeAPI(answers)
    report = run(
        "morning",
        make_ctx(api, clock, tmp_path, routine="morning", browser=FakeBrowser(clock=clock)),
        "http://api",
    )
    assert not any(p.endswith("/lineup/steps") for p in api.paths())
    step = report.find("comebacks")
    assert step.status == "skipped" and step.detail == "no cleared player blocks a claim"


def test_the_late_pass_sets_the_comeback_and_the_evening_pass_never_does(tmp_path):
    """#403 Option A: by the evening the drop's or the player's game has begun (Yahoo's lock), so
    only the morning and late passes open the comeback."""
    clock = Clock("2026-11-16 15:02")
    answers, _, _ = cleared_answers(clock)
    answers[("GET", "/seasons/252098/autopilot")] = (200, {"today": []})
    answers[("GET", "/seasons/230585/autopilot")] = (200, {"today": []})
    answers[("GET", "/seasons/status")] = (200, {"leagues": []})
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="late", browser=browser)
    report = run("late", ctx, "http://api")
    assert report.find("comebacks").status == "ok"
    assert any(u.endswith("#pickandroll-lineup-moves") for u, _ in browser.opened)

    clock = Clock("2026-11-16 22:31")
    answers, _, _ = cleared_answers(clock)
    browser = FakeBrowser(clock=clock)
    ctx = make_ctx(FakeAPI(answers), clock, tmp_path, routine="evening-pass", browser=browser)
    report = run("evening-pass", ctx, "http://api")
    assert report.find("comebacks") is None
    assert not any("#pickandroll-lineup-moves" in u for u, _ in browser.opened)


# --------------------------------------------------------------------------- #535: the trade offers
PRIVATE = "31822"


class TradesAPI:
    """One league's trades route: ``reads`` the time of the last read, moved by the browser."""

    def __init__(
        self, clock, league="252098", read_at=None, offers=(), lands=True, direction="from_me"
    ):
        self.clock, self.league, self.read_at = clock, league, read_at
        #: ``lands``: the opening of my team page whose post lands (the first; 0 for none).
        self.offers, self.lands, self.asked = list(offers), int(lands), 0
        self.direction = direction
        self.page = f"{YAHOO}/nba/{league}/2"

    def __call__(self, _body):
        return 200, {
            "page": self.page,
            "read_at": self.read_at,
            "offers": [{"trid": t, "direction": self.direction} for t in self.offers],
            "pages": [f"{self.page}/viewtrade?trid={t}" for t in self.offers],
        }

    def land(self, url):
        if url == f"{self.page}#pickandroll-trades":
            self.asked += 1
            if self.asked == self.lands:
                self.read_at = self.clock().isoformat()
        return url


def trades_run(tmp_path, routine, start, **kw):
    clock = Clock(start)
    route = TradesAPI(clock, **kw)
    api = FakeAPI(base_answers({("GET", f"/seasons/{route.league}/trades"): route}))
    browser = FakeBrowser(clock=clock, land=route.land)
    browser.export = lambda kind: tmp_path / "no export"  # the daily's exports fail, and go on
    ctx = make_ctx(api, clock, tmp_path, routine=routine, browser=browser)
    report = run(routine, ctx, "http://api")
    return report, [u for u, _ in browser.opened if "trade" in u or f"/nba/{PRIVATE}" in u]


@pytest.mark.parametrize(
    ("routine", "start"),
    [
        ("daily", "2026-12-16 05:18"),
        ("late", "2026-12-15 15:00"),
        ("evening-pass", "2026-12-15 22:40"),
    ],
)
def test_the_daily_late_and_evening_passes_read_the_trade_offers(tmp_path, routine, start):
    report, opened = trades_run(
        tmp_path, routine, start, read_at="2026-12-15T11:00:00+00:00", offers=[3]
    )
    step = report.find("trades")
    assert step.status == "ok", step.detail
    assert step.detail == "1 leagues, 1 open offers, 1 offer pages opened"
    # My team page for its offers alone, then the offer's own page.
    assert opened == [
        f"{YAHOO}/nba/252098/2#pickandroll-trades",
        f"{YAHOO}/nba/252098/2/viewtrade?trid=3",
    ]


def test_a_league_whose_offers_the_pass_already_read_is_not_opened_again(tmp_path):
    report, opened = trades_run(
        tmp_path, "late", "2026-12-15 15:00", read_at="2026-12-15T21:01:00+00:00"
    )
    assert report.find("trades").status == "ok" and opened == []


def test_a_trades_read_that_does_not_land_fails_its_step_by_league_and_nothing_else(tmp_path):
    report, opened = trades_run(tmp_path, "late", "2026-12-15 15:00", offers=[3], lands=False)
    step = report.find("trades")
    assert step.status == "failed"
    assert step.detail.endswith("not read: 252098 (opened twice, no read landed)")
    # Once more, then given up; the offer's page is not opened on a read that did not land.
    assert opened == [f"{YAHOO}/nba/252098/2#pickandroll-trades"] * 2
    assert report.steps[-1].name == "trades"


def test_a_trades_read_that_lands_on_its_second_opening_is_ok(tmp_path):
    report, opened = trades_run(tmp_path, "late", "2026-12-15 15:00", lands=2)
    assert report.find("trades").status == "ok"
    assert opened == [f"{YAHOO}/nba/252098/2#pickandroll-trades"] * 2


def test_the_private_leagues_offers_are_read_and_nothing_else_opens_there(tmp_path):
    report, opened = trades_run(tmp_path, "late", "2026-12-15 15:00", league=PRIVATE, offers=[3])
    assert report.find("trades").status == "ok"
    # The two reads alone: the late pass opens no other page of the private league.
    assert opened == [
        f"{YAHOO}/nba/31822/2#pickandroll-trades",
        f"{YAHOO}/nba/31822/2/viewtrade?trid=3",
    ]


def test_the_evening_pass_opens_no_trade_page_past_its_hard_stop(tmp_path):
    clock = Clock("2026-12-15 22:57")
    route = TradesAPI(clock, offers=[3])
    api = FakeAPI(base_answers({("GET", "/seasons/252098/trades"): route}))
    clock.advance(120)
    browser = FakeBrowser(clock=clock, land=route.land)
    ctx = make_ctx(api, clock, tmp_path, routine="evening-pass", browser=browser)
    from pickandroll.routine.routines import EVENING_HARD_STOP, trades

    trades(ctx, ["252098"], EVENING_HARD_STOP)
    step = ctx.report.find("trades")
    assert browser.opened == [] and step.detail.endswith("not opened, past 22:58: 252098")


# --------------------------------------------------------------------------- #536: the verdicts
ALERT = {
    "trid": 3,
    "title": "Trade offer in league 252098: reject",
    "text": "They offer A for your B. Reject: x.",
    "judged": True,
}


def verdict_run(tmp_path, start="2026-12-15 15:00", routine="late", judged=None, push=None, **kw):
    """A pass with an offer to me in 252098: the report, the calls it made and the pushes."""
    clock = Clock(start)
    route = TradesAPI(clock, offers=[3], direction="to_me")
    body = {
        "offers": [{"trid": 3, "verdict": {"verdict": "reject", "seconds": 2.7}}],
        "alerts": [ALERT],
    }
    calls: list[str] = []
    base = FakeAPI(
        base_answers(
            {
                ("GET", "/seasons/252098/trades"): route,
                ("POST", "/seasons/252098/trades/3/alerted?judged=true"): (200, {}),
                ("POST", "/seasons/252098/trades/3/alerted?judged=false"): (200, {}),
            }
        )
    )

    def api(method, path, sent, timeout):
        if path.startswith("/seasons/252098/trades/") and method == "POST":
            calls.append(path)
        if "/trades/judge" in path:
            code, out = judged or (200, body)
            return code, out, {}
        return base(method, path, sent, timeout)

    pushes: list[tuple[str, str]] = []

    def pushed(title, text):
        pushes.append((title, text))
        return push or (True, "pushed (200)")

    browser = FakeBrowser(clock=clock, land=route.land)
    ctx = make_ctx(api, clock, tmp_path, routine=routine, browser=browser, push=pushed, **kw)
    return run(routine, ctx, "http://api"), calls, pushes


def test_an_offer_to_me_is_judged_and_alerted_once(tmp_path):
    report, calls, pushes = verdict_run(tmp_path)
    step = report.find("trade_verdicts")
    assert step.status == "ok", step.detail
    assert step.detail == "252098 offer 3 reject in 3 s; 1 alerts sent"
    assert calls == [
        "/seasons/252098/trades/judge?budget_s=360",
        "/seasons/252098/trades/3/alerted?judged=true",
    ]
    assert pushes == [(ALERT["title"], ALERT["text"])]
    # One that says "not judged" is marked as such, so the first verdict still goes out.
    late = {"offers": [], "alerts": [{**ALERT, "judged": False}]}
    _, calls, _ = verdict_run(tmp_path, judged=(200, late))
    assert calls[-1] == "/seasons/252098/trades/3/alerted?judged=false"


def test_an_alert_that_does_not_go_out_fails_the_step_and_is_not_marked(tmp_path):
    report, calls, _ = verdict_run(tmp_path, push=(False, "the push answered 500"))
    step = report.find("trade_verdicts")
    assert step.status == "failed" and "alert: the push answered 500" in step.detail
    assert calls == ["/seasons/252098/trades/judge?budget_s=360"]


def test_an_offer_not_judged_says_why_and_a_failed_route_fails_the_step(tmp_path):
    body = {"offers": [{"trid": 3, "verdict": {"verdict": None, "reason": "no time"}}]}
    report, _, pushes = verdict_run(tmp_path, judged=(200, body))
    step = report.find("trade_verdicts")
    assert step.status == "ok" and "252098 offer 3 not judged: no time" in step.detail
    assert pushes == []
    report, _, _ = verdict_run(tmp_path, judged=(500, None))
    assert report.find("trade_verdicts").status == "failed"


def test_the_evening_pass_judges_inside_its_hard_stop(tmp_path):
    _, calls, _ = verdict_run(tmp_path, start="2026-12-15 22:56", routine="evening-pass")
    [judge, *_] = [c for c in calls if "judge" in c]
    assert 0 < int(judge.split("=")[1]) <= 120


def test_no_offer_to_me_is_no_verdict_step(tmp_path):
    report, _ = trades_run(tmp_path, "late", "2026-12-15 15:00", offers=[3])
    assert report.find("trades").status == "ok" and report.find("trade_verdicts") is None


def test_the_leagues_share_one_budget(tmp_path):
    clock = Clock("2026-12-15 15:00")
    asked: list[float] = []

    def api(method, path, sent, timeout):
        asked.append(float(path.split("=")[1]))
        clock.advance(200)
        return 200, {"offers": [], "alerts": []}, {}

    ctx = make_ctx(api, clock, tmp_path, routine="late")
    trade_verdicts(ctx, ["1", "2", "3"], None)
    step = ctx.report.find("trade_verdicts")
    assert asked == [360, 160] and step.status == "ok"
    assert "3 not judged: no time left in this pass" in step.detail
