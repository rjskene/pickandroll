"""The private league's obvious list and its warnings (#565): what the list holds and in which
order, the two pushes a day at most, the words, the routes on the fixture league made private, and
the routine steps against a fake API. The case it was filed for: a player healthy again sits on the
IL, the pre-tip push lists adds and drops alone, and the game is lost. Statuses are made up; nothing
here opens a page or reaches ntfy."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta

import pytest

from pickandroll.api import season_obvious as ob
from pickandroll.api.season_knobs import autopilot_dir
from pickandroll.api.season_queue import SETTINGS
from pickandroll.api.seasons import nba_today
from pickandroll.routine.clock import CENTRAL
from pickandroll.routine.push import ntfy_pusher
from pickandroll.routine.routines import run
from tests.test_comeback import no_spot_left
from tests.test_lineup import lineup_league
from tests.test_lineup_status import everyone_plays, page_says, roster_said, settled, tips_known
from tests.test_pretip import Answer, pretip_answers, pretip_ctx
from tests.test_routine import Clock, FakeAPI, base_answers, make_ctx
from tests.test_season import LEAGUE, NOW, season_client
from tests.test_tipcheck import knobs as tip_knobs
from tests.test_tipcheck import make_private, pool_says

DAY = date(2026, 11, 9)
NOON = datetime(2026, 11, 9, 12, 0, tzinfo=CENTRAL)
SIX, NINE = "2026-11-09T18:00:00-06:00", "2026-11-09T21:00:00-06:00"
TIPS = {"LAL": SIX, "BOS": SIX, "GSW": NINE}
SLOTS = ["PG", "C", "UTIL"]


def lineup(spots, statuses=None, alerts=(), held=None, playing=None, **day) -> dict:
    """A Lineup view of six players: 1 and 4 guards, 2 and 5 centres, 3 and 6 guards of a team
    without a game today; ``spots`` is each one's slot."""
    teams = {1: "LAL", 2: "BOS", 3: "CHI", 4: "GSW", 5: "GSW", 6: "CHI", 7: "LAL", 8: "GSW"}
    centres = {2: ("C",), 5: ("C",)}
    players = {
        str(k): {
            "name": f"Player {k}",
            "nba_team": team,
            "positions": [*centres.get(k, ("PG",)), "UTIL"],
            "status": (statuses or {}).get(k),
        }
        for k, team in teams.items()
    }
    return {
        "rule": {"changes": "daily", "from": "today"},
        "slots": SLOTS,
        "held": held or {"open": {"IL": 0}, "eligible": []},
        "alerts": list(alerts),
        "days": [
            {
                "date": DAY.isoformat(),
                "yahoo": {
                    "read_at": "2026-11-09T11:05:00+00:00",
                    "slots": [{"slot": s, "player": k} for k, s in spots.items()],
                },
                "playing": [1, 2, 4, 5] if playing is None else playing,
                "start": [],
                "sits": None,
                **day,
            }
        ],
        "players": players,
    }


def cleared(player, status=None, drop=None) -> dict:
    return {"kind": "cleared", "player": player, "slot": "IL", "status": status, "drop": drop}


def found(view, now=NOON, teams=("LAL", "BOS", "GSW"), **kw) -> list[dict]:
    def next_game(team):
        if team in teams and team in TIPS and datetime.fromisoformat(TIPS[team]) > now:
            return DAY, datetime.fromisoformat(TIPS[team])
        return DAY + timedelta(days=2), None

    return ob.items(view, DAY, now, TIPS, teams, next_game, **kw)


def keys(items) -> list[tuple[str, bool]]:
    return [(x["key"], x["today"]) for x in items]


FULL = {1: "PG", 2: "C", 4: "UTIL", 5: "BN"}


# --------------------------------------------------------------------------- the list
def test_a_healthy_player_on_the_il_comes_first_and_a_questionable_one_costs_no_game_for_sure():
    view = lineup(FULL, {8: "Q"}, alerts=[cleared(8, "Q", 5), cleared(7, None, 5)])
    items = found(view)
    assert keys(items) == [("cleared:7", True), ("cleared:8", False)]
    assert items[0]["drop"] == 5 and items[0]["tip"] == SIX
    first, second = (ob.line(x, view["players"], DAY) for x in items)
    assert first == (
        "- Player 7 (LAL) is healthy and still on IL: activate them and drop Player 5 (GSW)"
        " (the model's choice). Next game today at 18:00. No add goes through until then."
    )
    assert "Player 8 (GSW) is Q, which no longer fits IL: activate them" in second


def test_a_cleared_player_costs_no_game_today_without_one_or_once_it_began():
    view = lineup(FULL, alerts=[cleared(6)])
    [x] = found(view)
    assert not x["today"] and x["next"] == "2026-11-11"
    assert "Next game Wed Nov 11." in ob.line(x, view["players"], DAY)
    late = datetime.fromisoformat(SIX) + timedelta(minutes=5)
    assert keys(found(lineup(FULL, alerts=[cleared(7)]), now=late)) == [("cleared:7", False)]


def test_a_player_the_model_would_drop_themselves_costs_no_game():
    view = lineup(FULL, alerts=[cleared(7, None, 7)])
    [x] = found(view)
    assert not x["today"] and "or drop them" in ob.line(x, view["players"], DAY)


def test_a_player_activated_by_hand_since_the_roster_was_read_is_not_asked_for_again():
    view = lineup(FULL, alerts=[cleared(7)])
    assert found(view, on_page={7: False}) == []
    assert keys(found(view, on_page={7: True})) == [("cleared:7", True)]


def test_a_starter_out_is_replaced_from_the_bench():
    view = lineup(FULL, {2: "O"})
    [x] = found(view, now=NOON)
    assert (x["key"], x["start"], x["sit"], x["out"]) == ("idle:2", [5], [2], [2])
    # The first of the two tip-offs: from then on the starter's slot is locked.
    assert x["tip"] == SIX
    assert ob.line(x, view["players"], DAY) == (
        "- Player 2 is out: start Player 5 (GSW) in C for Player 2 (BOS). Before 18:00."
    )
    assert ob.title([x], view["players"]) == "Player 2 is out: start Player 5"


def test_a_starter_without_a_game_is_replaced_and_an_empty_spot_filled():
    view = lineup({3: "PG", 2: "C", 4: "BN", 5: "BN"})
    items = found(view)
    assert sorted(x["kind"] for x in items) == ["empty", "idle"]
    assert {k for x in items for k in x["start"]} == {4, 5}
    words = " ".join(ob.line(x, view["players"], DAY) for x in items)
    assert "Player 3 has no game today: start Player 4 (GSW) in PG" in words
    assert "A starting spot is empty: start Player 5 (GSW) in UTIL" in words


def test_a_starter_moves_over_when_the_bench_player_fits_only_their_slot():
    """The centre slot holds a starter with a game: they move to the empty spot, the bench centre
    takes theirs, and nobody with a game is benched."""
    view = lineup({1: "PG", 2: "C", 5: "BN"})
    view["players"]["5"]["positions"] = ["C"]
    view["slots"] = ["PG", "C", "G"]
    view["players"]["2"]["positions"] = ["C", "G", "PG", "SG"]
    [x] = found(view)
    assert x["kind"] == "empty" and x["sit"] == []
    text = ob.line(x, view["players"], DAY)
    assert text.index("move Player 2 (BOS) in G") < text.index("start Player 5 (GSW) in C")


@pytest.mark.parametrize(
    "view",
    [
        # A full lineup of players with games: the bench player waits, whoever is better.
        lineup(FULL, start=[5]),
        # Nobody on the bench plays, or the one who does is out.
        lineup({1: "PG", 2: "C", 3: "BN"}),
        lineup({1: "PG", 2: "C", 4: "BN"}, {4: "O"}),
        # The bench player's sit is the lineup's own choice.
        lineup({1: "PG", 2: "C", 4: "BN"}, sits={"players": [4]}),
        # The starter's week has no game left by the export's count and their team plays.
        lineup(FULL, playing=[1, 2, 5]),
        # Nothing read of today.
        lineup({1: "PG", 4: "BN"}, yahoo=None),
    ],
)
def test_no_spot_is_listed_when_the_bench_cannot_help_or_a_healthy_starter_would_sit(view):
    assert found(view) == []


def test_a_sit_on_the_days_record_holds_once_no_lineup_is_recommended():
    view = lineup({1: "PG", 2: "C", 4: "BN"})
    assert found(view, sat={4}) == [] and len(found(view)) == 1


def test_a_player_whose_game_began_is_neither_moved_nor_replaced():
    late = datetime.fromisoformat(SIX) + timedelta(minutes=5)
    # The centre out is locked in the slot; the open UTIL spot still takes the bench centre.
    view = lineup({1: "PG", 2: "C", 5: "BN"}, {2: "O"})
    [x] = found(view, now=late)
    assert (x["key"], x["start"]) == ("empty:UTIL", [5])


@pytest.mark.parametrize("rule", [{"from": "tomorrow"}, {"changes": "weekly"}])
def test_nothing_costs_a_game_today_where_a_change_counts_later(rule):
    view = lineup({1: "PG", 2: "C", 5: "BN"}, alerts=[cleared(7)])
    view["rule"] |= rule
    assert keys(found(view)) == [("cleared:7", False)]


def test_an_active_player_who_fits_an_open_il_slot_is_listed_last():
    held = {"open": {"IL": 1}, "eligible": [{"player": 6, "slots": ["IL"]}]}
    view = lineup({**FULL, 6: "BN"}, {6: "O"}, held=held, alerts=[cleared(7)])
    items = found(view)
    assert keys(items) == [("cleared:7", True), ("il:6", False)]
    assert "Player 6 (CHI) is O and fits your open IL slot" in ob.line(
        items[1], view["players"], DAY
    )
    assert keys(found(view, on_page={6: True})) == [("cleared:7", True)]
    held["open"]["IL"] = 0
    assert keys(found(view)) == [("cleared:7", True)]


def test_the_moves_say_whose_comeback_and_drop_they_count_as_made():
    players = lineup(FULL)["players"]
    rows = [
        {"player": 7, "slot": "IL", "from": "2026-11-09", "drop": 5},
        {"player": 8, "slot": "IL", "from": "2026-11-13", "drop": 8},
    ]
    assert ob.assumed(rows, players, DAY) == [
        "- The moves below count Player 7 (LAL) back from IL and Player 5 (GSW) dropped",
        "- The moves below count Player 8 (GSW) dropped once back from IL on Fri",
    ]


# --------------------------------------------------------------------------- the pushes
def at(hhmm: str) -> datetime:
    return datetime.fromisoformat(f"2026-11-09T{hhmm}:00-06:00")


def test_an_item_is_pushed_when_first_seen_and_once_more_before_the_tip():
    item = {"key": "cleared:7", "today": True, "tip": SIX}

    def stages(sent, hhmm):
        return [s for _, s in ob.due([item], sent, at(hhmm))]

    assert stages({}, "05:20") == ["seen"]
    sent = {"cleared:7": {"seen": at("05:20").isoformat()}}
    assert stages(sent, "12:00") == [] and stages(sent, "17:00") == ["tip"]
    assert (
        stages({"cleared:7": {**sent["cleared:7"], "tip": at("17:00").isoformat()}}, "17:40") == []
    )
    # First seen inside the last hour: the one push.
    assert stages({}, "17:10") == ["tip"]
    # First seen just before it: the second one waits half an hour.
    just = {"cleared:7": {"seen": at("16:55").isoformat()}}
    assert stages(just, "17:00") == [] and stages(just, "17:25") == ["tip"]
    assert ob.due([{**item, "today": False}], {}, at("17:10")) == []
    # A tip-off nobody knows: pushed once.
    assert [s for _, s in ob.due([{**item, "tip": None}], {}, at("17:10"))] == ["seen"]
    assert ob.due([{**item, "tip": None}], sent, at("20:00")) == []


def test_only_a_push_that_went_out_counts_as_sent(tmp_path):
    row = {"key": "cleared:7", "stage": "seen"}
    ob.record(tmp_path, DAY, ob.WarnRun(at=NOON, outcome="failed", reason="500", items=[row]))
    assert ob.read_day(tmp_path, DAY)["sent"] == {}
    ob.record(tmp_path, DAY, ob.WarnRun(at=NOON, outcome="pushed", items=[row]))
    body = ob.read_day(tmp_path, DAY)
    assert body["sent"] == {"cleared:7": {"seen": NOON.isoformat()}} and len(body["attempts"]) == 2


def test_the_warnings_are_on_unless_the_file_says_off(tmp_path):
    path = autopilot_dir(tmp_path) / SETTINGS
    assert ob.warn_on(tmp_path)
    path.parent.mkdir(parents=True)
    for raw, on in (
        ("{", True),
        ('{"private": {}}', True),
        ('{"private": {"warn": "off"}}', False),
    ):
        path.write_text(raw)
        assert ob.warn_on(tmp_path) is on


# --------------------------------------------------------------------------- the routes
@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        lineup_league(c)
        yield c


def on_the_il(client, full: bool = False) -> tuple[int, int]:
    """The league private, two bench players on the IL: one with no status, one Questionable, and
    every team playing tonight; ``full``: no active spot is open for them."""
    if full:
        no_spot_left(client)
        r = client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})
        assert r.status_code == 202, r.text
    everyone_plays(client)
    settled(client)
    bench = [
        s["player"]["yahoo_id"]
        for s in client.get(f"/seasons/{LEAGUE}").json()["roster"]
        if s["slot"] == "BN"
    ]
    well, unsure = bench[:2]
    roster_said(client, {well: None, unsure: "Q"}, {well: "IL", unsure: "IL"})
    tips_known(client)
    make_private(client)
    return well, unsure


def warn(client) -> dict:
    r = client.get("/autopilot/private/warn")
    assert r.status_code == 200, r.text
    return r.json()


def test_the_warning_names_the_healthy_player_and_not_the_questionable_one(client):
    well, unsure = on_the_il(client)
    out = warn(client)
    assert out["on"] and out["league"] == LEAGUE
    today = {x["key"]: x["today"] for x in out["items"] if x["kind"] == "cleared"}
    assert today == {f"cleared:{well}": True, f"cleared:{unsure}": False}
    push = out["push"]
    assert {"key": f"cleared:{well}", "stage": "seen"} in push["items"]
    assert all(str(unsure) not in x["key"] for x in push["items"])
    assert "is still on IL: game today" in push["title"] and LEAGUE not in push["title"]
    assert "Nothing was clicked" in push["markdown"]
    # Sent once: nothing more until the last hour, then once more, then no more.
    for ahead, stage in ((timedelta(hours=5, minutes=20), "tip"), (timedelta(hours=5.8), None)):
        body = {"at": NOW.isoformat(), "outcome": "pushed", "items": push["items"]}
        r = client.post("/autopilot/private/warn/runs", json=body)
        assert r.status_code == 200, r.text
        if stage == "tip":
            assert warn(client)["push"] is None
        client.app.state.seasons.clock = lambda ahead=ahead: NOW + ahead
        push = warn(client)["push"]
        assert (push and {x["stage"] for x in push["items"]}) == ({stage} if stage else None)


def test_an_activation_the_page_already_shows_is_not_warned_about(client):
    well, _ = on_the_il(client)
    page_says(client, {}, slots={well: "BN"})
    assert f"cleared:{well}" not in {x["key"] for x in warn(client)["items"]}


def test_the_warnings_off_say_nothing_anywhere(client):
    on_the_il(client)
    path = autopilot_dir(client.data_dir) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"private": {"warn": "off"}}))
    out = warn(client)
    assert (out["on"], out["items"], out["push"]) == (False, [], None)
    text = client.get(f"/seasons/{LEAGUE}/pretip").json()["markdown"]
    assert "Do first:" not in text


def test_the_pretip_push_opens_with_the_list_and_says_what_its_moves_count_on(client, monkeypatch):
    well, _ = on_the_il(client, full=True)
    service = client.app.state.seasons
    alerts = client.get(f"/seasons/{LEAGUE}/lineup").json()["alerts"]
    drops = {a["player"]: a["drop"] for a in alerts if a["kind"] == "cleared"}
    assert drops[well] is not None
    problem = service._built(LEAGUE, None).problem
    gone = {k for k in drops.values()}
    drop = next(k for k, _ in problem.roster if k not in gone)
    add = problem.candidates[0][0]
    best = {"status": "solved", "set": [{"add": add, "drop": drop, "from": problem.first_day}]}
    monkeypatch.setattr(service, "best", lambda league, system, solve=False: best)
    out = client.get(f"/seasons/{LEAGUE}/pretip").json()
    text = out["markdown"]
    assert text.startswith("Do first:\n- ") and out["obvious"]
    names = {k: x.name for k, x in (*problem.roster, *problem.held)}
    assert f"{names[well]} (" in text and "is healthy and still on IL: activate them" in text
    assert f"The moves below count {names[well]} (" in text
    assert text.index("The moves below count") < text.index("pre-tip suggestions")
    assert f"back from IL and {names[drops[well]]} (" in text


def test_a_list_that_fails_still_sends_the_moves_and_says_so(client, monkeypatch):
    make_private(client)
    service = client.app.state.seasons
    monkeypatch.setattr(service, "_obvious", lambda league: 1 / 0)
    out = client.get(f"/seasons/{LEAGUE}/pretip").json()
    assert out["markdown"].startswith("Do first:\n- The roster check failed")
    assert "pre-tip suggestions" in out["markdown"]


def test_the_tip_off_push_opens_with_the_il_and_not_with_its_own_news(client):
    on_the_il(client)
    tip_knobs(client.data_dir, mode="on")
    days = client.get(f"/seasons/{LEAGUE}/lineup").json()["days"]
    day = next(d for d in days if d["date"] == nba_today(NOW).isoformat())
    starter = next(
        x["player"]
        for x in day["yahoo"]["slots"]
        if x["slot"] not in ("BN", "IL") and x["player"] in day["playing"]
    )
    pool_says(client, {starter: "O"})
    r = client.post("/autopilot/tipcheck/read")
    assert r.status_code == 200 and r.json()["errors"] == {}
    text = r.json()["private"]["markdown"]
    first, rest = text.split("\n\n", 1)
    assert first.startswith("Do first:") and "still on IL" in first
    assert " is out " in rest and " is out" not in first


# --------------------------------------------------------------------------- the routine
PUSH = {
    "title": "Player 7 is still on IL: game today at 18:00",
    "markdown": "- Player 7\n",
    "items": [{"key": "cleared:7", "stage": "seen"}],
}


def warned(answers, runs, push=PUSH, code=200):
    answers[("GET", "/autopilot/private/warn")] = (code, {"on": True, "items": [1], "push": push})
    answers[("POST", "/autopilot/private/warn/runs")] = lambda body: (runs.append(body), (200, {}))[
        1
    ]
    return answers


def recorder(ctx, answer=(True, "pushed (200)")):
    sent = []

    def push(title, text, high=False, at=None):
        sent.append((title, high, at))
        return answer

    ctx.push = push
    return sent


def test_the_daily_pushes_after_its_solve_and_ntfy_holds_it_until_the_morning(tmp_path):
    runs: list[dict] = []
    ctx = make_ctx(FakeAPI(warned(base_answers(), runs)), Clock("2026-10-29 05:01"), tmp_path)
    sent = recorder(ctx)
    report = run("daily", ctx, "http://api")
    [(title, high, held)] = sent
    assert title == PUSH["title"] and high and f"{held:%H:%M}" == "07:00"
    names = [s.name for s in report.steps]
    assert names.index("solve") < names.index("warn") < names.index("queue_build")
    step = report.find("warn")
    assert step.status == "ok" and "Player" not in step.detail
    assert runs[0]["outcome"] == "pushed" and runs[0]["items"] == PUSH["items"]


def test_a_check_with_no_slate_due_still_pushes_and_opens_nothing(tmp_path):
    runs: list[dict] = []
    answers = warned(pretip_answers({"due": False, "reason": "no slate"}), runs)
    ctx, _, b = pretip_ctx(tmp_path, answers, at="12:00")
    sent = recorder(ctx)
    report = run("pretip", ctx, "http://api")
    assert report.refused == "not due: no slate" and b.opened == [] and b.exported == []
    assert [(high, held) for _, high, held in sent] == [(True, None)] and len(runs) == 1


def test_a_due_slate_warns_once_on_the_pages_just_read(tmp_path):
    runs: list[dict] = []
    ctx, api, b = pretip_ctx(tmp_path, warned(pretip_answers(), runs))
    opened = []
    api.answers[("POST", "/autopilot/private/warn/runs")] = lambda body: (
        opened.append(len(b.opened)),
        (200, {}),
    )[1]
    recorder(ctx)
    run("pretip", ctx, "http://api")
    assert len(opened) == 1 and opened[0] > 0
    gets = api.paths("GET")
    assert gets.index("/autopilot/private/warn") < gets.index("/seasons/31822/moves")


def test_a_slate_whose_browser_is_busy_still_warns(tmp_path):
    ctx, _, _ = pretip_ctx(tmp_path, warned(pretip_answers(), []), busy="in use")
    sent = recorder(ctx)
    run("pretip", ctx, "http://api")
    assert len(sent) == 1


def test_stop_holds_no_warning(tmp_path):
    ctx, api, b = pretip_ctx(tmp_path, warned(pretip_answers(), []))
    (tmp_path / "autopilot").mkdir()
    (tmp_path / "autopilot" / "STOP").write_text("")
    sent = recorder(ctx)
    report = run("pretip", ctx, "http://api")
    assert report.stopped and len(sent) == 1 and b.opened == []
    assert "/autopilot/pretip/due" not in api.paths("GET")


def test_a_failed_warning_is_logged_failed_and_names_nobody(tmp_path):
    runs: list[dict] = []
    ctx = make_ctx(FakeAPI(warned(base_answers(), runs)), Clock("2026-10-29 05:01"), tmp_path)
    recorder(ctx, (False, "the push answered 500"))
    step = run("daily", ctx, "http://api").find("warn")
    assert step.status == "failed" and "Player" not in step.detail
    assert runs[0]["outcome"] == "failed" and runs[0]["reason"] == "the push answered 500"


@pytest.mark.parametrize("over", [{"dry_run": True}, {"posting": False}])
def test_a_dry_run_or_posting_off_pushes_and_logs_nothing(tmp_path, over):
    runs: list[dict] = []
    ctx = make_ctx(
        FakeAPI(warned(base_answers(), runs)), Clock("2026-10-29 05:01"), tmp_path, **over
    )
    sent = recorder(ctx)
    run("daily", ctx, "http://api")
    assert sent == [] and runs == []


def test_the_late_slate_pushes_the_same_moves_while_an_obvious_item_is_open(tmp_path):
    due = {"slate": "late", "tip": NINE, "first_moves": [{"add": 1, "drop": 2}]}
    body = {"moves": [{"add": 1, "drop": 2}], "markdown": "x\n"}
    for obvious, pushes in (([{"key": "cleared:7"}], 1), ([], 0)):
        runs: list[dict] = []
        answers = pretip_answers(due, {**body, "obvious": obvious}, runs=runs)
        ctx, _, _ = pretip_ctx(tmp_path, answers, at="20:05")
        run("pretip", ctx, "http://api")
        assert len(ctx.notes["_pushes"]) == pushes
        assert bool(runs[0].get("unchanged")) is not bool(pushes)


def test_a_warning_goes_out_at_high_priority_and_held_until_its_time(tmp_path):
    (tmp_path / "ntfy_topic").write_text("t")
    sent = []
    push = ntfy_pusher(tmp_path, opener=lambda r, timeout: sent.append(r) or Answer(200))
    push("t", "x", high=True, at=at("07:00"))
    push("t", "x")
    assert sent[0].get_header("Priority") == "high"
    assert sent[0].get_header("At") == str(int(at("07:00").timestamp()))
    assert sent[1].get_header("Priority") is None and sent[1].get_header("At") is None


# --------------------------------------------------------------------------- the start of one player
def start(view, player, now=NOON, drop=None):
    return ob.start_of(view, DAY, now, TIPS, ("LAL", "BOS", "GSW"), player, drop)


def test_a_returned_player_takes_an_empty_spot_or_an_idle_starters_and_never_a_healthy_ones():
    playing = [1, 2, 4, 5, 7]
    # Every spot has a healthy starter with a game.
    assert start(lineup({**FULL, 7: "BN"}, playing=playing), 7) is None
    # A starter who is out, and one without a game today, make room.
    for spots, statuses in (
        ({**FULL, 7: "BN"}, {4: "O"}),
        ({1: "PG", 2: "C", 3: "UTIL", 7: "BN"}, {}),
    ):
        item = start(lineup(spots, statuses, playing=playing), 7)
        assert item["start"] == [7] and item["sit"] == [k for k, s in spots.items() if s == "UTIL"]
    item = start(lineup({1: "PG", 2: "C", 7: "BN"}, playing=playing), 7)
    assert item["sit"] == [] and item["steps"][-1]["to_slot"] == "UTIL"


def test_the_start_is_the_asked_players_alone():
    # Another bench player could take the spot: only the one asked about is placed.
    view = lineup({1: "PG", 2: "C", 5: "BN", 7: "BN"}, playing=[1, 2, 5, 7])
    assert [start(view, k)["start"] for k in (5, 7)] == [[5], [7]]
    assert start(view, 6) is None


def test_the_start_named_before_the_drop_counts_the_spot_it_frees():
    view = lineup({**FULL, 7: "IL"}, playing=[1, 2, 4, 5])
    item = start(view, 7, drop=4)
    assert item["steps"][-1]["to_slot"] == "UTIL" and item["sit"] == []
    # A drop from the bench frees no spot.
    assert start(view, 7, drop=5) is None


def test_no_start_once_the_players_game_began():
    late = datetime.fromisoformat(SIX) + timedelta(minutes=1)
    assert start(lineup({1: "PG", 2: "C", 7: "BN"}, playing=[1, 2, 7]), 7, now=late) is None
