"""The status check before each tip-off (#560): its knobs and windows, the due rule and the day
file, what a change of status asks of a public league and of the private one, the pickup, and the
routine against a fake API. Yahoo is faked and the statuses are made up; nothing here opens a page
or reaches ntfy."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta

import pytest

from pickandroll.api import season_tipcheck as tc
from pickandroll.api import season_tipcheck_run as tr
from pickandroll.api.season_knobs import autopilot_dir
from pickandroll.api.season_queue import SETTINGS
from pickandroll.api.seasons import nba_today
from pickandroll.routine import routines
from pickandroll.routine.clock import CENTRAL
from pickandroll.routine.report import Report
from pickandroll.routine.routines import (
    TIPCHECK_LIMIT_S,
    TIPCHECK_LOCK_WAIT_S,
    _tip_stop,
    lock_wait_s,
    run,
)
from pickandroll.sources.yahoo import public
from tests.schedule_copies import write_copy
from tests.test_lineup import lineup_league
from tests.test_lineup_executor import run_body
from tests.test_lineup_status import (
    STARTER,
    STARTER_NAME,
    edit,
    everyone_plays,
    page_says,
    roster_said,
    settled,
    starters,
)
from tests.test_routine import Clock, FakeAPI, FakeBrowser, make_ctx
from tests.test_season import (
    LEAGUE,
    NOW,
    fixture,
    fixture_names,
    projection_csv,
    season_client,
)

DAY = date(2026, 11, 9)
#: 18:00, 18:10 (its window overlaps the first's) and 21:00 Central.
TIPS = {
    "LAL": "2026-11-10T00:00:00Z",
    "BOS": "2026-11-10T00:10:00Z",
    "GSW": "2026-11-10T03:00:00Z",
}
SIX, SIX_TEN, NINE = (f"2026-11-09T{x}:00-06:00" for x in ("18:00", "18:10", "21:00"))


def at(hhmm: str, day: str = "2026-11-09") -> datetime:
    return datetime.fromisoformat(f"{day}T{hhmm}:00").replace(tzinfo=CENTRAL)


def knobs(tmp_path, **over) -> None:
    path = autopilot_dir(tmp_path) / SETTINGS
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.loads(path.read_text()) if path.exists() else {}
    path.write_text(json.dumps({**body, "tipcheck": over}))


def check(*tips: str, started="17:35", outcome="done", **over) -> tc.TipcheckRun:
    return tc.TipcheckRun(tips=list(tips), started_at=at(started), outcome=outcome, **over)


# --------------------------------------------------------------------------- knobs and windows
def test_the_check_is_off_by_default_and_takes_only_well_formed_knobs(tmp_path):
    assert tc.settings(tmp_path) == {"mode": "off", "lead_min": 25, "until_min": 5}
    knobs(tmp_path, mode="watch", lead_min=40, until_min=True)
    assert tc.settings(tmp_path) == {"mode": "watch", "lead_min": 40, "until_min": 5}
    knobs(tmp_path, mode="live", lead_min=5, until_min=10)
    assert tc.settings(tmp_path) == tc.DEFAULTS


def test_nothing_is_due_off_under_stop_or_without_a_tip_off(tmp_path):
    def reason(tips=TIPS, stopped=False, **kw):
        out = tc.due(tmp_path, at("17:40"), DAY, tips, stopped, **kw)
        assert out["due"] is False and out["missed"] == []
        return out["reason"]

    assert "off" in reason()
    knobs(tmp_path, mode="on")
    assert "STOP" in reason(stopped=True)
    assert reason(tips=None) == "no schedule copy for today"
    assert reason(tips={}) == "no game today"
    assert reason(tips={}, games=True) == "no tip-off is known for today's games"


def test_each_tip_off_has_a_window_and_two_close_together_share_a_check(tmp_path):
    knobs(tmp_path, mode="on")

    def due(hhmm):
        return tc.due(tmp_path, at(hhmm), DAY, TIPS, False)

    assert due("17:30")["reason"] == "the check for the 18:00 tip starts at 17:35"
    d = due("17:35")
    assert (d["due"], d["tips"], d["until"]) == (True, [SIX], at("17:55").isoformat())
    # Not done yet when the second one's window opens: one check for both.
    d = due("17:45")
    assert (d["tips"], d["until"]) == ([SIX, SIX_TEN], at("17:55").isoformat())
    tc.record(tmp_path, DAY, check(SIX, SIX_TEN, started="17:45"))
    assert due("17:50")["reason"] == "the check for the 21:00 tip starts at 20:35"
    assert due("20:40")["tips"] == [NINE]


def test_a_game_with_no_time_yet_is_no_tip_off_and_no_miss(tmp_path):
    knobs(tmp_path, mode="on")
    tc.record(tmp_path, DAY - timedelta(days=1), check(SIX))
    d = tc.due(tmp_path, at("09:00"), DAY, {"TBD": "2026-11-09T05:00Z", **TIPS}, False)
    assert d["missed"] == [] and [w["tip"] for w in d["windows"]] == [SIX]
    assert d["reason"] == "the check for the 18:00 tip starts at 17:35"


def test_a_check_done_for_the_first_tip_leaves_the_next_one_its_own(tmp_path):
    knobs(tmp_path, mode="on")
    tc.record(tmp_path, DAY, check(SIX))
    assert tc.due(tmp_path, at("17:45"), DAY, TIPS, False)["tips"] == [SIX_TEN]


def test_only_a_completed_check_ends_a_tip_off_and_a_miss_is_said_once(tmp_path):
    knobs(tmp_path, mode="on")
    tips = {"LAL": TIPS["LAL"], "GSW": TIPS["GSW"]}

    def due(hhmm):
        return tc.due(tmp_path, at(hhmm), DAY, tips, False)

    for outcome in ("skipped", "failed", "told"):
        tc.record(tmp_path, DAY, check(SIX, outcome=outcome))
        assert due("17:40")["due"] is True
    d = due("17:55")
    assert d["due"] is False and d["missed"] == [{"tip": SIX, "attempts": 2}]
    tc.record(tmp_path, DAY, check(SIX, started="17:55", outcome="missed"))
    assert due("18:00")["missed"] == []


def test_turning_the_check_on_in_the_afternoon_reports_no_miss(tmp_path):
    knobs(tmp_path, mode="on")
    assert tc.due(tmp_path, at("20:00"), DAY, TIPS, False)["missed"] == []
    # On the day before, the same silence is two misses.
    tc.record(tmp_path, DAY - timedelta(days=1), check(SIX))
    assert [m["tip"] for m in tc.due(tmp_path, at("20:00"), DAY, TIPS, False)["missed"]] == [
        SIX,
        SIX_TEN,
    ]


def test_a_second_look_that_never_came_is_no_miss(tmp_path):
    knobs(tmp_path, mode="on")
    tc.record(tmp_path, DAY, check(SIX, outcome="again", retry=["100001"]))
    d = tc.due(tmp_path, at("17:40"), DAY, {"LAL": TIPS["LAL"]}, False)
    assert d["due"] is True and tc.read_day(tmp_path, DAY)["retry"] == ["100001"]
    assert tc.due(tmp_path, at("17:56"), DAY, {"LAL": TIPS["LAL"]}, False)["missed"] == []


# --------------------------------------------------------------------------- the news
def mine(player=1, status=None, slot="C", team="LAL") -> tc.Mine:
    return tc.Mine(player, f"Player {player}", team, slot, status)


def test_news_is_a_change_of_playing_in_a_game_that_has_not_begun():
    waiting = {"LAL"}
    [out] = tc.news([mine()], {1: "O"}, waiting)
    assert (out["player"], out["from"], out["to"], out["out"]) == (1, None, "O", True)
    [back] = tc.news([mine(status="INJ")], {1: "Q"}, waiting)
    assert back["out"] is False
    # Still playing, still out, a game begun, a player the pool does not have.
    assert tc.news([mine()], {1: "GTD"}, waiting) == []
    assert tc.news([mine(status="O")], {1: "INJ"}, waiting) == []
    assert tc.news([mine(team="BOS")], {1: "O"}, waiting) == []
    assert tc.news([mine()], {}, waiting) == []


def test_news_told_is_not_told_again_and_its_reverse_is():
    told = {"1": {"out": True, "at": at("17:35").isoformat()}}
    morning = at("05:00")
    known = tc.told_since([mine()], told, morning)
    assert tc.news(known, {1: "O"}, {"LAL"}) == []
    [back] = tc.news(known, {1: None}, {"LAL"})
    assert back["out"] is False
    # A read of the page after the message is the newer word.
    assert tc.told_since([mine()], told, at("18:00")) == [mine()]


def test_the_names_of_new_fields_are_logged_once_and_never_a_value(tmp_path):
    rows = [{"id": 1, "inj": "O", "not_starting": "secret"}]
    assert tc.new_fields(tmp_path, rows) == ["not_starting"]
    assert tc.new_fields(tmp_path, rows) == []
    kept = tmp_path.joinpath(*tc.DAY_DIR, tc.FIELDS_FILE).read_text()
    assert "not_starting" in kept and "secret" not in kept


def test_the_gain_in_words_has_no_figure():
    said = [tc.gain_words(*x) for x in ((1, -1), (-1, 1), (5, 1), (1, 5), (1, 1))]
    assert len(set(said)) == 5
    assert not any(c.isdigit() for text in said for c in text)


# --------------------------------------------------------------------------- the API's read
@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        lineup_league(c)
        projection_csv(
            c.data_dir / "bbm_projections_2026-10-21.csv", fixture_names(), star=STARTER_NAME
        )
        everyone_plays(c)
        games_tonight(c)
        knobs(tmp_path, mode="on", lead_min=25)
        yield c


def games_tonight(client, begun: set[str] = frozenset()) -> None:
    """Every team of the league's players tips off in six hours; ``begun`` an hour ago."""
    v = client.get(f"/seasons/{LEAGUE}").json()
    players = [s["player"] for s in v["roster"]] + [a["player"] for a in v["available"]]
    teams = {p["nba_team"] for p in players if p["nba_team"]}
    late, early = NOW + timedelta(hours=6), NOW - timedelta(hours=1)
    tips = {t: (early if t in begun else late).isoformat() for t in teams}
    write_copy(client.data_dir / "schedule", nba_today(NOW), teams, tips)


def pool_says(client, statuses: dict[int, str | None]) -> list[str]:
    """The pool with my players as the roster has them but for ``statuses``; the URLs read."""
    body = json.loads(fixture("players.json"))
    rows = body["service"]["player_list"]
    known = {int(r["id"]): r for r in rows}
    for s in client.get(f"/seasons/{LEAGUE}").json()["roster"]:
        p = s["player"]
        k = p["yahoo_id"]
        if k not in known:
            row = {"id": k, "fname": p["name"], "lname": "", "display_pos": "C", "inj": ""}
            rows.append(row)
            known[k] = row
        known[k]["inj"] = p["status"] or ""
        known[k]["team_abbr"] = p["nba_team"]
    for k, status in statuses.items():
        known[k]["inj"] = status or ""
    urls: list[str] = []

    def fetch(url):
        urls.append(url)
        return json.dumps(body)

    client.app.state.seasons.fetch_factory = lambda: fetch
    return urls


def lineups_live(client) -> None:
    """The league's lineup switch live, its guard waived by the knob."""
    path = autopilot_dir(client.data_dir) / SETTINGS
    counts = {"dry_run_days": 0, "checked_days": 0}
    path.write_text(json.dumps({**json.loads(path.read_text()), "lineup_live_after": counts}))
    r = client.put(f"/leagues/{LEAGUE}/lineups", json={"mode": "live"})
    assert r.status_code == 200, r.text


def read(client) -> dict:
    r = client.post("/autopilot/tipcheck/read")
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["errors"] == {}, out["errors"]
    return out


def make_private(client) -> None:
    """The fixture league private, the other one the public league the pool is read from."""
    for league, is_public in ((LEAGUE, False), ("100002", True)):
        path = client.data_dir / "leagues" / league / "settings.json"
        path.write_text(json.dumps({**json.loads(path.read_text()), "public": is_public}))


def test_the_read_is_refused_while_the_check_is_off_or_stopped(client):
    urls = pool_says(client, {})
    knobs(client.data_dir, mode="off")
    assert client.post("/autopilot/tipcheck/read").status_code == 409
    knobs(client.data_dir, mode="on")
    (autopilot_dir(client.data_dir) / "STOP").write_text("")
    assert client.post("/autopilot/tipcheck/read").status_code == 409
    assert urls == []


def test_with_no_change_no_league_is_judged_or_opened(client, monkeypatch):
    settled(client)
    lineups_live(client)
    urls = pool_says(client, {})
    service = client.app.state.seasons
    monkeypatch.setattr(service, "lineup_steps", lambda *a: pytest.fail("judged"))
    out = read(client)
    assert out["leagues"] == [] and out["private"] is None
    assert urls == [public.players_url(LEAGUE)]


def test_a_late_scratch_with_a_bench_fit_opens_the_leagues_page(client):
    settled(client)
    lineups_live(client)
    pool_says(client, {STARTER: "O"})
    before = client.get(f"/seasons/{LEAGUE}/lineup").json()
    [row] = read(client)["leagues"]
    assert (row["league"], row["open"], row["reason"]) == (LEAGUE, True, None)
    assert [(c["player"], c["out"]) for c in row["changes"]] == [(STARTER, True)]
    assert row["page"].startswith(f"https://basketball.fantasysports.yahoo.com/nba/{LEAGUE}/")
    # A bench player takes a starting slot, and the one they start for is the player out.
    assert STARTER in {x["with"] for x in row["steps"] if x["to_slot"] != "BN"}
    # In memory only: the Lineup view and the league's state are as they were.
    assert client.get(f"/seasons/{LEAGUE}/lineup").json() == before
    [change] = tc.read_day(client.data_dir, nba_today(NOW))["changes"]
    assert (change["league"], change["player"], change["out"]) == (LEAGUE, STARTER, True)
    # The same news again is not written twice.
    read(client)
    assert len(tc.read_day(client.data_dir, nba_today(NOW))["changes"]) == 1


def test_the_page_read_after_the_check_is_the_end_of_it(client):
    settled(client)
    lineups_live(client)
    pool_says(client, {STARTER: "O"})
    assert read(client)["leagues"]
    page_says(client, {STARTER: "O"})
    assert read(client)["leagues"] == []


def test_a_league_whose_switch_is_not_live_is_left_alone(client):
    settled(client)
    pool_says(client, {STARTER: "O"})
    assert read(client)["leagues"] == []


def test_a_scratch_nobody_on_the_bench_can_cover_opens_nothing(client):
    settled(client)
    lineups_live(client)
    bench = benched(client)
    roster_said(client, dict.fromkeys(bench, "O"))
    pool_says(client, {STARTER: "O"})
    [row] = read(client)["leagues"]
    assert row["open"] is False and row["steps"] == [] and row["reason"]


def benched(client) -> list[int]:
    spots = client.get(f"/seasons/{LEAGUE}").json()["roster"]
    on = starters(client)
    return [k for s in spots if (k := s["player"]["yahoo_id"]) not in on]


def test_a_starter_cleared_late_is_started(client):
    roster_said(client, {STARTER: "O"})
    settled(client)
    lineups_live(client)
    pool_says(client, {STARTER: None})
    [row] = read(client)["leagues"]
    assert row["open"] is True
    [start] = [x for x in row["steps"] if x["player"] == STARTER]
    assert start["from_slot"] == "BN" and start["to_slot"] != "BN"


def test_news_of_a_player_whose_game_began_asks_for_nothing(client):
    settled(client)
    lineups_live(client)
    spots = client.get(f"/seasons/{LEAGUE}").json()["roster"]
    team = next(s["player"]["nba_team"] for s in spots if s["player"]["yahoo_id"] == STARTER)
    games_tonight(client, begun={team})
    pool_says(client, {STARTER: "O"})
    assert read(client)["leagues"] == []


def test_a_player_cleared_on_the_il_is_activated_into_an_open_spot_alone(client):
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    settled(client)
    lineups_live(client)
    pool_says(client, {STARTER: None})
    [row] = read(client)["leagues"]
    assert row["open"] is True and row["returns"] == [STARTER]


def test_a_player_cleared_on_the_il_with_the_roster_full_does_nothing(client):
    from tests.test_comeback import no_spot_left

    no_spot_left(client)
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202
    games_tonight(client)
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    settled(client)
    lineups_live(client)
    pool_says(client, {STARTER: None})
    [row] = read(client)["leagues"]
    assert (row["open"], row["returns"], row["steps"]) == (False, [], [])


def test_a_player_moved_to_the_il_since_the_roster_read_is_not_started_by_the_pool(client):
    """#563 through the check: the pool has no slots, the newest page's still hold."""
    roster_said(client, {STARTER: "O"})
    settled(client)
    lineups_live(client)
    page_says(client, {STARTER: "O"}, slots={STARTER: "IL"})
    pool_says(client, {STARTER: None})
    # Cleared on the IL: nothing to set, and no lineup refused for it.
    [row] = read(client)["leagues"]
    assert (row["open"], row["steps"], row["returns"]) == (False, [], [])
    assert row["reason"] == "Yahoo's lineup already starts the recommended players"
    # Another player's news still opens the page, without them.
    other = next(k for k in sorted(starters(client)) if k != STARTER)
    pool_says(client, {STARTER: None, other: "O"})
    [row] = read(client)["leagues"]
    moved = {k for x in row["steps"] for k in (x["player"], x["with"])}
    assert row["open"] is True and other in moved and STARTER not in moved


def test_a_player_activated_since_the_roster_read_opens_no_page(client):
    roster_said(client, {STARTER: "O"}, {STARTER: "IL"})
    settled(client)
    lineups_live(client)
    page_says(client, {STARTER: "O"}, slots={STARTER: "BN"})
    pool_says(client, {STARTER: None})
    [row] = read(client)["leagues"]
    assert (row["open"], row["steps"], row["returns"]) == (False, [], [])


def test_the_pickup_counts_no_game_of_a_player_on_the_pages_il(client):
    service = client.app.state.seasons
    roster_said(client, {STARTER: "O"})
    built = service._built(LEAGUE, None)

    def status(pool, held):
        return dict(tr.on_pool(built, {STARTER: pool}, held).as_read.roster)[STARTER].status

    assert status(None, {STARTER: False}) is None
    assert status(None, {STARTER: True}) == "O"
    assert status("INJ", {STARTER: True}) == "INJ"


def test_a_league_left_by_the_last_check_is_looked_at_again(client):
    settled(client)
    lineups_live(client)
    pool_says(client, {})
    body = {"tips": [NOW.isoformat()], "started_at": NOW.isoformat()}
    run = {**body, "outcome": "again", "retry": [LEAGUE]}
    assert client.post("/autopilot/tipcheck/runs", json=run).status_code == 200
    [row] = read(client)["leagues"]
    assert row["again"] is True and row["changes"] == [] and row["open"] is False


def test_the_checks_run_and_pass_are_logged_under_their_own_trigger(client):
    opened = {"kind": "lineup", "trigger": "routine_tip", "leagues": [LEAGUE]}
    assert client.post("/autopilot/passes", json=opened).status_code == 200
    refused = client.post("/autopilot/passes", json={**opened, "kind": "moves", "entries": []})
    assert refused.status_code == 409
    body = run_body(trigger="routine_tip", slate="1735")
    r = client.post(f"/seasons/{LEAGUE}/autopilot/lineup", json=body)
    assert r.status_code == 200, r.text
    assert (r.json()["trigger"], r.json()["slate"]) == ("routine_tip", "1735")


# --------------------------------------------------------------------------- the private league
def test_the_private_leagues_scratch_is_pushed_with_who_to_start_and_never_twice(client):
    settled(client)
    make_private(client)
    pool_says(client, {STARTER: "O"})
    out = read(client)
    assert out["leagues"] == []
    p = out["private"]
    assert p["news"] == [{"player": STARTER, "out": True}] and p["pickup"] is False
    assert p["title"].startswith(f"{STARTER_NAME} out: start ") and LEAGUE not in p["title"]
    assert f"{STARTER_NAME} (" in p["markdown"]
    assert "- Start " in p["markdown"] and "Nothing was clicked." in p["markdown"]
    told = {
        "tips": [NOW.isoformat()],
        "started_at": NOW.isoformat(),
        "outcome": "told",
        "told": p["news"],
    }
    later = (NOW + timedelta(minutes=1)).isoformat()
    r = client.post("/autopilot/tipcheck/runs", json={**told, "started_at": later})
    assert r.status_code == 200, r.text
    assert read(client)["private"] is None
    # Cleared after all: that is news.
    pool_says(client, {})
    back = read(client)["private"]
    assert back["news"] == [{"player": STARTER, "out": False}]
    assert f"- Keep {STARTER_NAME} in " in back["markdown"]


def test_the_private_leagues_bench_player_out_is_no_push(client):
    settled(client)
    make_private(client)
    [k, *_] = benched(client)
    pool_says(client, {k: "O"})
    assert read(client)["private"] is None


def free_agents(client) -> None:
    """Every available player a free agent with a line of their own."""
    names = [a["player"]["name"] for a in client.get(f"/seasons/{LEAGUE}").json()["available"]]
    path = client.data_dir / "bbm_projections_2026-10-21.csv"
    better = dict.fromkeys(names, 1.6)
    projection_csv(path, [*fixture_names(), *names], star=STARTER_NAME, scale=better)

    def change(parts):
        for a in parts["available"]["data"]["rows"]:
            a |= {"availability": "FA", "clears": None}

    edit(client, change)


def test_the_pickup_is_a_free_agent_who_plays_tonight_and_is_not_out(client):
    free_agents(client)
    settled(client)
    bench = benched(client)
    roster_said(client, dict.fromkeys(bench, "O"))
    make_private(client)
    out = {STARTER: "O"} | dict.fromkeys(bench, "O")
    pool_says(client, out)
    assert read(client)["private"]["pickup"] is True
    first = client.get(f"/seasons/{LEAGUE}/tipcheck/pickup").json()
    assert first["move"] is not None, first["reason"]
    text = first["markdown"]
    assert first["title"].startswith("Same-day pickup: add ")
    assert "Started games this week:" in text and "The gain is " in text
    assert "Nothing was clicked." in text
    # Ruled out themselves, the next one is named.
    pool_says(client, out | {first["move"]["add"]: "O"})
    read(client)
    second = client.get(f"/seasons/{LEAGUE}/tipcheck/pickup").json()
    assert second["move"] is None or second["move"]["add"] != first["move"]["add"]
    # And one whose game began is no pickup tonight.
    service = client.app.state.seasons
    teams = {k: p.nba_team for k, p in service._built(LEAGUE, None).problem.candidates}
    games_tonight(client, begun=set(teams.values()))
    pool_says(client, out)
    service.tip_pool = (NOW, dict(service.tip_pool[1]))
    third = client.get(f"/seasons/{LEAGUE}/tipcheck/pickup").json()
    assert third["move"] is None


def test_with_nobody_on_the_bench_the_push_says_so_and_a_pickup_follows(client):
    settled(client)
    bench = benched(client)
    roster_said(client, dict.fromkeys(bench, "O"))
    make_private(client)
    pool_says(client, {STARTER: "O"} | dict.fromkeys(bench, "O"))
    p = read(client)["private"]
    assert p["pickup"] is True and "Nobody on the bench" in p["markdown"]
    r = client.get(f"/seasons/{LEAGUE}/tipcheck/pickup")
    assert r.status_code == 200, r.text
    # The fixture league's players are all on waivers: none can play tonight, and it says so.
    out = r.json()
    assert out["move"] is None
    assert out["markdown"] == f"No same-day pickup: {out['reason']}.\n"


def test_the_title_leads_with_the_news_and_then_who_to_start():
    names = {1: "Player A", 2: "Player B", 3: "Player C"}

    def title(found, steps=(), returns=()):
        t, _ = tc.message(found, steps, returns, names, {}, None, at("17:35"))
        return t

    def step(player, frm, to, other=None):
        return {"player": player, "from_slot": frm, "to_slot": to, "with": other}

    def said(k, out):
        base = {"player": k, "name": names[k], "nba_team": "LAL", "slot": "C"}
        return {**base, "from": None, "to": None, "out": out}

    out = said(1, True)
    assert title([out], [step(2, "BN", "C", 1)]) == "Player A out: start Player B"
    # C only moves through the bench on the way to A's slot: B is the one who comes in.
    via = [step(2, "BN", "Util", 3), step(3, "BN", "C", 1)]
    assert title([out], via) == "Player A out: start Player B"
    assert title([out]) == "Player A out: nobody on the bench fits"
    back = said(2, False)
    assert title([back], [step(2, "BN", "C", 3)]) == "Player B cleared: start them"
    assert title([back], returns=[{"player": 2, "slot": "IL"}]) == "Player B cleared: off the IL"
    assert title([back]) == "Player B cleared: keep them in"
    assert title([out, back], [step(2, "BN", "C", 1)]) == (
        "Player A out, Player B cleared: start them"
    )


def test_the_pickup_is_the_private_leagues_and_needs_a_fresh_pool(client):
    assert client.get(f"/seasons/{LEAGUE}/tipcheck/pickup").status_code == 409
    make_private(client)
    r = client.get(f"/seasons/{LEAGUE}/tipcheck/pickup")
    assert r.status_code == 409 and "pool" in r.json()["detail"]


def test_late_in_the_evening_the_push_still_names_a_bench_player_who_fits(client):
    """A matchup read after 19:00 Eastern counts the week from tomorrow: no recommended lineup is
    left for today, so the best bench player who fits the slot is named, and no pickup is."""
    settled(client)
    make_private(client)
    late = datetime(2026, 10, 21, 23, 30, tzinfo=UTC)
    path = client.data_dir / "leagues" / LEAGUE / "season" / "state.json"
    body = json.loads(path.read_text())
    for key, part in body["parts"].items():
        if key.startswith("matchup/"):
            part["fetched_at"] = late.isoformat()
    path.write_text(json.dumps(body))
    pool_says(client, {STARTER: "O"})
    p = read(client)["private"]
    assert p["news"] == [{"player": STARTER, "out": True}] and p["pickup"] is False
    assert "- Start " in p["markdown"]


# --------------------------------------------------------------------------- the routine
SEASONS = [
    {"league": "31822", "public": False},
    {"league": "31153", "public": True},
]
PAGE = "https://basketball.fantasysports.yahoo.com/nba/31153/4/team?date=2026-11-09"
NEWS = {
    "league": "31822",
    "news": [{"player": 1, "out": True}],
    "title": "one is out",
    "markdown": "start two",
    "pickup": False,
}


def row(**over):
    base = {
        "league": "31153",
        "changes": [{"name": "Player 1", "out": True}],
        "again": False,
        "open": True,
        "reason": None,
        "page": PAGE,
        "steps": [],
        "returns": [],
    }
    return {**base, **over}


def api_for(clock, due=None, outcome="set", **answer):
    """The API of a check: its due answer, its read and a lineup run logged at the page."""
    logged: list[dict] = []
    base = {"date": "2026-11-09", "mode": "on", "league": "31822", "missed": []}
    due = {**base, "due": True, "tips": [SIX], **(due or {})}
    body = {"players": 93, "at": clock().isoformat(), "fields_new": [], "leagues": [], "errors": {}}
    body |= {"private": None, **answer}

    def runs(b):
        logged.append(b)
        return 200, {}

    def autopilot(_):
        run = {"trigger": "routine_tip", "at": clock().isoformat(), "outcome": outcome}
        return 200, {"today": [run] if outcome else []}

    api = FakeAPI(
        {
            ("GET", "/seasons"): (200, SEASONS),
            ("GET", "/autopilot/tipcheck/due"): (200, due),
            ("POST", "/autopilot/tipcheck/read"): (200, body),
            ("POST", "/autopilot/tipcheck/runs"): runs,
            ("GET", "/seasons/31153/autopilot"): autopilot,
            ("GET", "/seasons/31822/tipcheck/pickup"): (200, {"title": "pickup", "markdown": "m"}),
            ("POST", "/autopilot/passes"): (200, {"id": "p"}),
            ("POST", "/autopilot/passes/p/opening"): (200, {}),
            ("POST", "/autopilot/passes/p/done"): (200, {}),
        }
    )
    api.logged = logged
    return api


def go(tmp_path, api, clock, browser=None, sent=None, push_ok=True, **kw) -> Report:
    def push(title, text):
        sent.append(title)
        return push_ok, "sent" if push_ok else "ntfy answered 500"

    sent = [] if sent is None else sent
    ctx = make_ctx(api, clock, tmp_path, routine="tipcheck", browser=browser, push=push, **kw)
    return run("tipcheck", ctx, "http://api")


class Busy(FakeBrowser):
    busy = "the browser profile is in use by the late routine"

    def available(self):
        return False


def clock_at(hhmm: str) -> Clock:
    return Clock(f"2026-11-09T{hhmm}:00")


def test_a_check_not_due_is_refused_with_no_browser(tmp_path):
    clock = clock_at("17:00")
    api = api_for(clock, due={"due": False, "tips": [], "reason": "no game today"})
    browser = FakeBrowser(clock=clock)
    report = go(tmp_path, api, clock, browser)
    assert report.refused == "not due: no game today"
    assert browser.opened == [] and api.logged == []


def test_a_change_opens_only_its_league_with_the_checks_own_fragment(tmp_path):
    clock = clock_at("17:35")
    shut = row(league="99", open=False, reason="nothing to change")
    api = api_for(clock, leagues=[row(), shut])
    browser = FakeBrowser(clock=clock)
    report = go(tmp_path, api, clock, browser)
    assert [u for u, _ in browser.opened] == [f"{PAGE}#pickandroll-lineup-tip@1735"]
    [log] = api.logged
    assert (log["outcome"], log["opened"], log["retry"]) == ("done", ["31153"], [])
    assert not report.alerts and not [s for s in report.steps if s.status == "failed"]
    # No refresh, no solve, no export.
    assert not [p for _, p in api.calls if "refresh" in p or "/moves" in p]


def test_no_change_opens_nothing_and_pushes_nothing(tmp_path):
    clock, sent = clock_at("17:35"), []
    api = api_for(clock)
    browser = FakeBrowser(clock=clock)
    go(tmp_path, api, clock, browser, sent)
    assert browser.opened == [] and sent == [] and api.logged[0]["outcome"] == "done"


def test_the_private_push_goes_first_with_its_pickup(tmp_path):
    clock, sent = clock_at("17:35"), []
    api = api_for(clock, leagues=[row()], private={**NEWS, "pickup": True})
    go(tmp_path, api, clock, FakeBrowser(clock=clock), sent)
    assert sent == ["one is out"]
    told, end = api.logged
    assert (told["outcome"], told["told"], told["pickup_owed"]) == ("told", NEWS["news"], False)
    assert end["outcome"] == "done"
    paths = [p for _, p in api.calls]
    assert paths.index("/autopilot/tipcheck/runs") < paths.index("/autopilot/passes")


def test_a_slow_pickup_is_a_second_message_after_the_pages(tmp_path):
    clock, sent, answers = clock_at("17:35"), [], []

    def pickup(_):
        answers.append(1)
        ok = (200, {"title": "pickup", "markdown": "m", "seconds": 70, "reason": None})
        return (504, None) if len(answers) == 1 else ok

    api = api_for(clock, leagues=[row()], private={**NEWS, "pickup": True})
    api.answers["GET", "/seasons/31822/tipcheck/pickup"] = pickup
    go(tmp_path, api, clock, FakeBrowser(clock=clock), sent)
    assert sent == ["one is out", "pickup"]
    assert [(x["outcome"], x["pickup_owed"]) for x in api.logged] == [
        ("told", True),
        ("done", False),
    ]


def test_a_push_that_failed_is_not_logged_as_told_and_stays_due(tmp_path):
    clock = clock_at("17:35")
    api = api_for(clock, private={**NEWS, "pickup": True})
    report = go(tmp_path, api, clock, sent=(sent := []), push_ok=False)
    assert sent == ["one is out"]
    [log] = api.logged
    assert log["outcome"] == "failed" and "told" not in log
    assert not report.alerts


def test_watching_reads_and_logs_and_does_nothing_else(tmp_path):
    clock, sent = clock_at("17:35"), []
    api = api_for(clock, due={"mode": "watch"}, leagues=[row()], private=NEWS)
    browser = FakeBrowser(clock=clock)
    report = go(tmp_path, api, clock, browser, sent)
    assert browser.opened == [] and sent == []
    assert [(x["outcome"], x["mode"]) for x in api.logged] == [("done", "watch")]
    assert len(report.find("tip_read").data["lines"]) == 2


def test_a_busy_browser_leaves_the_league_for_the_next_check_without_an_alert(tmp_path):
    clock, sent = clock_at("17:35"), []
    api = api_for(clock, leagues=[row()], private=NEWS)
    report = go(tmp_path, api, clock, Busy(clock=clock), sent)
    assert sent == ["one is out"]  # The push needs no browser.
    assert (api.logged[-1]["outcome"], api.logged[-1]["retry"]) == ("failed", ["31153"])
    assert not report.alerts and report.find("lineup").status == "skipped"
    assert (
        lock_wait_s("tipcheck", at("17:35"))
        == TIPCHECK_LOCK_WAIT_S
        < lock_wait_s("late", at("15:00"))
    )


@pytest.mark.parametrize("outcome", ["skipped", "failed", None])
def test_a_run_that_did_not_settle_is_tried_again(tmp_path, outcome):
    clock = clock_at("17:35")
    api = api_for(clock, outcome=outcome, leagues=[row()])
    go(tmp_path, api, clock, FakeBrowser(clock=clock))
    assert (api.logged[-1]["outcome"], api.logged[-1]["retry"]) == ("failed", ["31153"])


def test_a_player_off_the_il_has_the_league_looked_at_once_more(tmp_path):
    clock = clock_at("17:35")
    api = api_for(clock, leagues=[row(returns=[7])])
    go(tmp_path, api, clock, FakeBrowser(clock=clock))
    assert (api.logged[-1]["outcome"], api.logged[-1]["retry"]) == ("again", ["31153"])


def test_a_read_that_failed_is_quiet_until_the_window_is_missed(tmp_path):
    clock = clock_at("17:35")
    api = api_for(clock)
    api.answers["POST", "/autopilot/tipcheck/read"] = (503, {"detail": "rate limited"})
    report = go(tmp_path, api, clock)
    assert api.logged[0]["outcome"] == "failed" and not report.alerts
    clock = clock_at("17:55")
    late = {"due": False, "tips": [], "missed": [{"tip": SIX, "attempts": 4}]}
    api = api_for(clock, due=late)
    report = go(tmp_path, api, clock)
    assert len(report.alerts) == 1 and "18:00" in report.alerts[0]
    assert report.find("tip_missed").status == "failed"
    assert [(x["outcome"], x["tips"]) for x in api.logged] == [("missed", [SIX])]


def test_the_check_opens_no_page_while_the_evening_build_exports(tmp_path):
    """At 21:05 the build has the browser: the news is pushed and the page waits for 21:15."""
    clock, sent = clock_at("21:05"), []
    api = api_for(clock, leagues=[row()], private=NEWS)
    browser = FakeBrowser(clock=clock)
    go(tmp_path, api, clock, browser, sent)
    assert browser.opened == [] and sent == ["one is out"]
    assert api.logged[-1]["retry"] == ["31153"]
    assert _tip_stop(at("20:52")) == "20:55" and _tip_stop(at("20:55")) is None
    assert _tip_stop(at("21:15")) == "21:21" and _tip_stop(at("22:36")) == "22:38"
    # The last check to open a page before the build is over, or killed, by the build's start.
    assert at("20:50") + timedelta(seconds=TIPCHECK_LIMIT_S) < at("21:00")


def test_the_evening_build_gives_the_browser_back_after_its_exports(tmp_path, monkeypatch):
    clock, seen = clock_at("21:00"), []
    browser = FakeBrowser(clock=clock)
    for name in ("export_all", "refresh_all", "solve_all", "queue_build"):
        monkeypatch.setattr(
            routines, name, lambda *a, name=name, **k: seen.append((name, browser.closed))
        )
    ctx = make_ctx(api_for(clock), clock, tmp_path, routine="evening-build", browser=browser)
    run("evening-build", ctx, "http://api")
    assert seen == [
        ("export_all", False),
        ("refresh_all", True),
        ("solve_all", True),
        ("queue_build", True),
    ]


# --------------------------------------------------------------------------- a past day's tips
def test_every_tip_off_of_a_past_day_has_a_check_before_it(tmp_path):
    """Seven tip-offs from noon to 22:00 Central, a timer every five minutes, each check done at
    once but one lost to a busy browser: each tip-off has its completed check before it."""
    knobs(tmp_path, mode="on")
    times = ["12:00", "14:30", "17:00", "18:00", "18:30", "21:00", "22:00"]
    tips = {f"T{n}": at(x).astimezone(UTC).isoformat() for n, x in enumerate(times)}
    done: dict[str, datetime] = {}
    now, tries = at("09:00"), 0
    while now < at("23:00"):
        d = tc.due(tmp_path, now, DAY, tips, False)
        assert d["missed"] == []
        if d["due"]:
            tries += 1
            outcome = "skipped" if tries == 3 else "done"
            started = f"{now:%H:%M}"
            tc.record(tmp_path, DAY, check(*d["tips"], started=started, outcome=outcome))
            if outcome == "done":
                done |= dict.fromkeys(d["tips"], now)
        now += timedelta(minutes=5)
    assert len(done) == 7
    for tip, when in done.items():
        ahead = datetime.fromisoformat(tip) - when
        assert timedelta(minutes=5) < ahead <= timedelta(minutes=25)
