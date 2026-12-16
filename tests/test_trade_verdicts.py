"""The verdict on a trade offered to me and the counter search (#536): the rule at its edges, the
two margins just inside and just outside, the order of the search's groups, the other side's open
spot, and a search cut by its budget. Every league here is made up."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

from pickandroll.api import season_offers as so
from pickandroll.api import season_trades as st
from pickandroll.api import season_verdicts as sv
from pickandroll.season import offers as of
from pickandroll.season import progress as pg
from pickandroll.season import trades as tr
from tests.test_season import LEAGUE, NOW, client, fixture, trade_league  # noqa: F401
from tests.test_trade_offers import blocks, post, team_page, to_me
from tests.test_trades import LEVELS, MON, WEEKS, league, player, trade


def table(levels=LEVELS, season=None, pool=(), extra=None, spots=3, **knobs) -> of.Table:
    lg = league(levels, extra_rates=extra, spots=spots)
    seed = tr.Evaluator(lg)
    seed.project_all()
    lines = {k: r["pts"] * 10 for k, r in lg.rates.items()}
    return of.Table(lg, seed, 1, MON, {**lines, **(season or {})}, 0.25, pool=pool, **knobs)


def weighed(three=0.0, season=1.0, theirs=0.0, error=0.5, their_error=0.5) -> of.Weighed:
    return of.Weighed(
        trade=trade([11], [21]),
        week=0.0,
        three=three,
        season=season,
        their_three=theirs,
        drops={1: (), 2: ()},
        error=error,
        their_error=their_error,
    )


# --------------------------------------------------------------------------- the rule
@pytest.mark.parametrize(
    ("three", "season", "ok"),
    [
        (0.0, 1.0, True),  # the three weeks exactly even, the season up
        (-0.001, 1.0, False),
        (2.0, 0.0, False),  # the season exactly even is not up
        (2.0, -1.0, False),
        (0.5, 0.01, True),
    ],
)
def test_an_offer_is_accepted_only_with_the_season_up_and_the_three_weeks_no_worse(
    three, season, ok
):
    assert of.acceptable(weighed(three=three, season=season)) is ok


@pytest.mark.parametrize(
    ("kw", "ok"),
    [
        ({"three": 0.51, "theirs": -0.5}, True),  # they may lose up to their whole error
        ({"three": 0.50, "theirs": 0.0}, False),  # my gain is above the margin, not at it
        ({"three": 0.51, "theirs": -0.51}, False),
        ({"three": 0.51, "theirs": 0.0, "season": 0.0}, False),
    ],
)
def test_a_counter_clears_both_margins(kw, ok):
    assert of.passes(table(), weighed(**kw)) is ok


def test_the_margins_are_the_knobs():
    w = weighed(three=0.6, theirs=-0.3)
    assert of.passes(table(), w)
    assert not of.passes(table(margin=1.5), w)
    assert not of.passes(table(their_loss=0.5), w)


# --------------------------------------------------------------------------- the verdicts
def test_a_better_player_for_mine_is_accepted_without_a_search():
    v = of.judge(table(), trade([13], [21]))
    assert v.kind == of.ACCEPT and v.counter is None and v.tried == 0
    assert v.offer.season > 0 and v.offer.three > 0 and v.offer.error > 0


def test_a_worse_player_is_rejected_when_no_counter_passes():
    levels = {**LEVELS, 2: {21: 0.5, 22: 0.5, 23: 0.5}}
    v = of.judge(table(levels), trade([11], [21]))
    assert v.kind == of.REJECT and v.counter is None and v.tried > 0
    assert "the season does not go up" in v.reason and "the three weeks get worse" in v.reason
    assert f"({v.tried} tried)" in v.reason


def test_the_season_down_is_never_accepted_whatever_the_weeks_say():
    t = table(season={21: 1.0, 22: 1.0, 23: 1.0})
    v = of.judge(t, trade([13], [21]))
    assert v.offer.three > 0 and v.kind == of.REJECT
    assert v.reason.startswith("the season does not go up;")


def test_the_counter_gives_the_player_they_asked_for_first():
    levels = {
        1: {11: 1.0, 12: 0.8, 13: 0.6},
        2: {21: 1.4, 22: 1.0, 23: 0.5},
        **{k: LEVELS[k] for k in (3, 4)},
    }
    t = table(levels, their_loss=5.0, margin=0.0)
    v = of.judge(t, trade([12], [23]))
    assert v.kind == of.COUNTER and 12 in v.counter.trade.give
    best, _ = of.search(t, trade([12], [23]))
    assert v.counter == best and of.passes(t, best)


def test_my_other_players_are_tried_only_when_no_deal_with_the_asked_one_passes():
    # Nothing they have is worth 11 over my season, so every deal with 11 is out.
    levels = {
        1: {11: 1.0, 12: 0.8, 13: 0.6},
        2: {21: 0.9, 22: 0.9, 23: 0.5},
        **{k: LEVELS[k] for k in (3, 4)},
    }
    t = table(levels, season={11: 1000.0}, their_loss=5.0, margin=0.0)
    v = of.judge(t, trade([11], [23]))
    assert v.kind == of.COUNTER and 11 not in v.counter.trade.give


def test_the_stages_give_the_asked_for_set_first_and_an_even_swap_before_an_uneven_one():
    theirs = [21, 22, 23]
    even, uneven, other, other_uneven = map(list, of.stages([11], [11, 12, 13], theirs))
    assert even == [((11,), (y,)) for y in theirs]
    assert ((11,), (21, 22)) in uneven and ((11, 13), (22,)) in uneven
    assert all(11 in g and len(g) != len(get) for g, get in uneven)
    assert other == [((x,), (y,)) for x in (12, 13) for y in theirs]
    assert ((12, 13), (21,)) in other_uneven and ((12,), (21, 22)) in other_uneven
    # Two asked for: the whole set goes in every deal of the first two stages.
    both, back, *_ = map(list, of.stages([11, 12], [11, 12, 13], theirs))
    assert {g for g, _ in [*both, *back]} == {(11, 12)}
    assert {len(x) for _, x in both} == {2} and {len(x) for _, x in back} == {1}


def test_an_even_swap_that_passes_stops_the_search_before_the_uneven_deals():
    levels = {**LEVELS, 1: {11: 1.0, 12: 0.8, 13: 0.6}, 2: {21: 1.1, 22: 1.0, 23: 0.5}}
    t = table(levels, their_loss=5.0, margin=0.0)
    best, tried = of.search(t, trade([12], [23]))
    assert len(best.trade.give) == len(best.trade.get) == 1 and tried == 2


def test_an_even_swap_that_passes_beats_an_uneven_deal_that_scores_higher():
    levels = {
        1: {11: 1.0, 12: 0.8, 13: 0.2},
        2: {21: 0.9, 22: 0.85, 23: 0.3},
        **{k: LEVELS[k] for k in (3, 4)},
    }
    t = table(levels, their_loss=5.0, margin=0.0)
    offer = trade([12], [23])
    uneven = of.weigh(t, trade([12], [21, 22]))
    found, _ = of.search(t, offer)
    assert found.trade == trade([12], [21])
    assert of.passes(t, uneven) and uneven.three > found.three + 1


def full_search(t: of.Table, offer: tr.Trade) -> of.Weighed | None:
    """The search as the rule reads: every deal of a stage weighed whole, the best that passes."""
    for stage in of.stages(offer.give, t.players(t.me), t.players(offer.theirs)):
        deals = [
            d
            for d in stage
            if set(map(frozenset, d)) != {frozenset(offer.give), frozenset(offer.get)}
        ]
        ws = [of.weigh(t, trade(g, h)) for g, h in deals]
        ok = [w for w in ws if of.passes(t, w)]
        if ok:
            return max(ok, key=lambda w: w.three)
    return None


def test_the_search_finds_what_weighing_every_deal_finds():
    found = none = 0
    for seed in range(16):
        rng = random.Random(seed)
        levels = {
            n: {n * 10 + i: round(rng.uniform(0.3, 1.6), 2) for i in range(1, 5)}
            for n in range(1, 5)
        }
        extra = {90 + i: round(rng.uniform(0.2, 1.2), 2) for i in range(4)}
        pool = [(player(k), MON) for k in extra]
        # The season is not the three weeks': some players are worth less than nothing over it.
        season = {k: rng.uniform(-20, 100) for t in levels.values() for k in t}
        for margin, their_loss in ((0.0, 5.0), (0.25, 1.0), (1.0, 1.0), (0.5, 0.0)):
            t = table(levels, season, pool, extra, spots=4, margin=margin, their_loss=their_loss)
            offer = trade([rng.choice([11, 12, 13, 14])], [rng.choice([21, 22, 23, 24])])
            best = full_search(t, offer)
            assert of.search(t, offer)[0] == best, (seed, margin, their_loss)
            found, none = found + (best is not None), none + (best is None)
    assert found > 10 and none > 10


def test_an_unfinished_search_judges_nothing():
    calls = iter(range(100))
    with pytest.raises(of.Unfinished) as exc:
        of.judge(
            table({**LEVELS, 2: {21: 0.5, 22: 0.5, 23: 0.5}}),
            trade([11], [21]),
            stop=lambda: next(calls) >= 4,
        )
    assert exc.value.tried == 4


def test_a_player_without_a_projection_leaves_the_offer_unjudged():
    t = table()
    season = {k: v for k, v in t.season.items() if k != 21}
    with pytest.raises(of.NotJudged, match="a player in it has no projection"):
        of.judge(replace(t, season=season), trade([11], [21]))


def test_no_later_week_leaves_the_offer_unjudged():
    t = table()
    lg = replace(t.league, horizons={**t.league.horizons, "three": ()})
    with pytest.raises(of.NotJudged, match="no later week"):
        of.judge(replace(t, league=lg), trade([11], [21]))


# --------------------------------------------------------------------------- the model's parts
def test_the_spot_a_one_for_two_opens_for_them_is_priced_with_its_best_add():
    extra = {91: 1.3, 92: 0.2}
    pool = [(player(91), MON), (player(92), MON)]
    with_add = of.weigh(table(extra=extra, pool=pool), trade([11], [22, 23]))
    without = of.weigh(table(extra=extra), trade([11], [22, 23]))
    assert with_add.their_fill == 91 and without.their_fill is None
    assert with_add.their_three > without.their_three
    assert with_add.three == without.three  # my gain is the trade's alone


def test_the_error_grows_with_the_lines_error_and_is_none_without_it():
    t = table()
    w = of.weigh(t, trade([11], [21]))
    wide = of.weigh(replace(t, cv=0.5, _scaled={}), trade([11], [21]))
    none = of.weigh(replace(t, cv=0.0, _scaled={}), trade([11], [21]))
    assert 0 < w.error < wide.error and none.error == 0.0 == none.their_error


def test_a_later_week_plays_the_spots_and_the_return_dates_when_the_league_carries_them():
    levels = {**LEVELS, 1: {11: 1.0, 12: 0.8, 13: 0.6, 14: 0.5}}
    base = replace(league(levels), spots=3)
    legal = replace(base, legal=True)
    week, _ = tr.Evaluator(legal).week("three", 0, 1)
    assert week.players[14].games == 0 < tr.Evaluator(base).week("three", 0, 1)[0].players[14].games
    out = replace(league(LEVELS, statuses={11: "INJ"}), legal=True, returns={11: WEEKS[2][0]})
    ev = tr.Evaluator(out)
    assert [ev.week("three", i, 1)[0].players[11].games > 0 for i in range(3)] == [
        False,
        True,
        True,
    ]


def test_the_margins_are_file_knobs_the_monday_step_never_steps():
    assert set(of.KNOBS) <= set(pg.FILE_KNOBS) & pg.READ_UNSTEPPED
    assert not set(of.KNOBS) & {*pg.LIVE_KNOBS, *pg.DEFAULTS}
    read, problems = pg.knob_file({"in_force": {"trade_margin": 1.5, "trade_their_loss": -1}})
    assert read["in_force"] == {"trade_margin": 1.5} and len(problems) == 1
    assert of.knobs_of(pg.in_force_for(read, "1")) == {"trade_margin": 1.5, "trade_their_loss": 1.0}
    assert of.refused("trade_margin", True) and of.refused("trade_margin", 9)


# --------------------------------------------------------------------------- the API
def offered(client, give, get, trid=3, league=LEAGUE):  # noqa: F811
    """An offer to me on the league's file with its players read."""
    post(client, team_page(to_me(trid)), only="trades")
    folder = client.data_dir / "leagues" / league / "season"
    doc = so.load(folder)
    for o in doc["offers"]:
        if o["trid"] == trid:
            o |= {"give": give, "get": get}
    so.save(folder, doc)
    return folder


def judge(client, **params):  # noqa: F811
    r = client.post(f"/seasons/{LEAGUE}/trades/judge", params=params)
    assert r.status_code == 200, r.text
    return r.json()


def told(client, alert):  # noqa: F811
    """The alert went out, as the routine says so."""
    r = client.post(
        f"/seasons/{LEAGUE}/trades/{alert['trid']}/alerted", params={"judged": alert["judged"]}
    )
    assert r.status_code == 200, r.text


def the_offer(client):  # noqa: F811
    [o] = client.get(f"/seasons/{LEAGUE}/trades").json()["offers"]
    return o


def test_an_offer_is_judged_kept_and_not_judged_again_on_the_same_inputs(client):  # noqa: F811
    ids = trade_league(client)
    folder = offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    state = (folder / "state.json").read_bytes()
    out = judge(client)
    assert out["judged"] == [3] and out["unjudged"] == []
    v = the_offer(client)["verdict"]
    assert v["verdict"] == "accept" and v["counter"] is None
    assert v["offer"]["three"] > 0 and v["offer"]["season_up"] is True
    assert v["offer"]["three_error"] > 0 and v["seconds"] >= 0
    # The same numbers as the trade screen's.
    body = {"team": 10, "give": [ids["Paul Reed"]], "get": [ids["Cooper Flagg"]]}
    t = client.post(f"/seasons/{LEAGUE}/trade", json=body).json()
    assert v["offer"]["three"] == t["sides"]["mine"]["horizons"]["three"]["change"]
    assert v["offer"]["season"] == pytest.approx(t["sides"]["mine"]["ros"]["change"], abs=2e-3)
    assert judge(client)["judged"] == []
    assert (folder / "state.json").read_bytes() == state
    names = client.get(f"/seasons/{LEAGUE}/trades").json()["players"]
    assert set(names.values()) == {"Paul Reed", "Cooper Flagg"}


def test_an_offer_read_from_yahoos_own_pages_is_judged(client):  # noqa: F811
    trade_league(client)
    before, mine, theirs, after = blocks()
    post(client, team_page(to_me(3)), only="trades")
    assert judge(client)["unjudged"] == [{"trid": 3, "reason": sv.NO_TERMS}]
    post(client, before + theirs + mine + after, path="/4/viewtrade?trid=3")
    assert judge(client)["judged"] == [3]
    o = the_offer(client)
    assert o["verdict"]["verdict"] == "accept" and o["verdict"]["offer"]["give"] == o["give"]


def test_a_trade_counts_from_the_morning_after_the_review_whenever_the_rosters_were_read():
    """Yahoo's pages of 2026-12-14 and 2026-12-15, in a league with two review days."""

    def counts(today, review=2, read_late=False):
        first = today + timedelta(days=int(read_late))
        built = SimpleNamespace(today=today, first_day=first, review_days=review)
        return st.TradeLeague.counts_from.fget(built)

    assert counts(date(2026, 12, 14)) == date(2026, 12, 17)
    assert counts(date(2026, 12, 15)) == date(2026, 12, 18)
    # A week read once the day's games began projects from tomorrow: the trade's day stays.
    assert counts(date(2026, 12, 15), read_late=True) == date(2026, 12, 18)
    assert counts(date(2026, 12, 15), review=0) == date(2026, 12, 16)


def test_an_offer_counts_from_the_day_on_its_own_page(client):  # noqa: F811
    trade_league(client)
    html = fixture("viewtrade.html")
    path = "/4/viewtrade?trid=3"
    post(client, team_page(to_me(3)), only="trades")
    # A page whose day cannot be right gives its players and no day: the league's review, 10-24.
    post(client, html, path=path)
    judge(client)
    o = the_offer(client)
    assert "days_out" not in o and o["verdict"]["offer"]["effective"] == "2026-10-24"
    # The page's own day, four days out here, is another input: judged again from that day.
    post(client, html.replace("Friday, Dec 18", "Sunday, Oct 25"), path=path)
    assert the_offer(client)["verdict"]["reason"] == sv.CHANGED
    assert judge(client)["judged"] == [3]
    o = the_offer(client)
    assert o["days_out"] == 4 and o["verdict"]["offer"]["effective"] == "2026-10-25"
    # It stays with the offer when my team page is read again.
    post(client, team_page(to_me(3)), at=NOW + timedelta(hours=1), only="trades")
    assert the_offer(client)["days_out"] == 4


def test_a_verdict_is_judged_again_when_a_roster_changes(client):  # noqa: F811
    ids = trade_league(client)
    folder = offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    judge(client)
    state = json.loads((folder / "state.json").read_text())
    spots = state["parts"]["roster/4"]["data"]["spots"]
    spots[:] = [x for x in spots if x["player"]["name"] != "Paul Reed"] + [
        x | {"slot": "BN"} for x in spots if x["player"]["name"] == "Paul Reed"
    ]
    spots[0]["player"]["status"] = "INJ"
    (folder / "state.json").write_text(json.dumps(state))
    # The verdict on the old roster is out of force: shown apart as the last one, with its figures,
    # and named in the digest. The next call judges the offer again.
    o = the_offer(client)
    assert o["verdict"]["verdict"] is None and o["verdict"]["reason"] == sv.CHANGED
    last = o["last_verdict"]
    assert last["verdict"] == "accept" and last["offer"]["three"] > 0 and last["at"]
    line = f"- {LEAGUE}: they offer Cooper Flagg for Paul Reed: accept\n"
    assert line in client.get("/flags/digest").json()["markdown"]
    assert judge(client)["judged"] == [3]
    o = the_offer(client)
    assert o["verdict"]["verdict"] == "accept" and "last_verdict" not in o


def test_a_new_judging_that_fails_replaces_the_verdict_with_its_reason(client):  # noqa: F811
    ids = trade_league(client)
    folder = offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    judge(client)
    state = json.loads((folder / "state.json").read_text())
    spots = state["parts"]["roster/4"]["data"]["spots"]
    spots[:] = [x for x in spots if x["player"]["name"] != "Paul Reed"]
    (folder / "state.json").write_text(json.dumps(state))
    assert the_offer(client)["last_verdict"]["verdict"] == "accept"
    assert judge(client)["unjudged"] == [{"trid": 3, "reason": sv.GONE["yours"]}]
    o = the_offer(client)
    assert o["verdict"]["reason"] == sv.GONE["yours"] and "last_verdict" not in o
    digest = client.get("/flags/digest").json()["markdown"]
    assert ": not judged; earlier: accept\n" in digest


def test_a_changed_verdict_keeps_the_one_before_it_and_a_read_keeps_both(client):  # noqa: F811
    ids = trade_league(client)
    folder = offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    judge(client)
    doc = so.load(folder)
    worse = {"verdict": "reject", "reason": "x", "counter": None, "inputs": "y", "at": "z"}
    so.save(folder, so.with_verdict(doc, 3, worse))
    post(client, team_page(to_me(3)), at=NOW + timedelta(hours=1), only="trades")
    [o] = so.load(folder)["offers"]
    assert o["verdict"]["verdict"] == "reject" and o["was"]["verdict"] == "accept"
    assert o["give"] == [ids["Paul Reed"]]
    names = {ids["Paul Reed"]: "Paul Reed", ids["Cooper Flagg"]: "Cooper Flagg"}
    assert sv.line(o, names) == "they offer Cooper Flagg for Paul Reed: reject; earlier: accept"
    # The same verdict again is no change.
    assert (
        "was"
        not in so.with_verdict(
            {"offers": [{"trid": 3, "direction": "to_me", "verdict": worse}]}, 3, worse
        )["offers"][0]
    )


def test_an_offer_without_its_players_or_its_time_is_not_judged_and_says_so(client):  # noqa: F811
    ids = trade_league(client)
    post(client, team_page(to_me(3)), only="trades")
    out = judge(client)
    assert out["unjudged"] == [{"trid": 3, "reason": sv.NO_TERMS}]
    # A search with no time left: nothing half-searched is kept, and the next call judges it.
    folder = offered(client, [ids["Paul Reed"]], [ids["Josh Hart"]])
    [left] = judge(client, budget_s=0)["unjudged"]
    assert "did not finish (0 deals tried)" in left["reason"]
    assert so.load(folder)["offers"][0]["verdict"]["verdict"] is None
    out = judge(client)
    assert out["judged"] == [3] and out["unjudged"] == []


def test_an_offer_is_alerted_once(client):  # noqa: F811
    ids = trade_league(client)
    offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    [a] = judge(client)["alerts"]
    assert a["trid"] == 3 and a["title"] == f"Trade offer in league {LEAGUE}: accept"
    assert a["text"].startswith("They offer Cooper Flagg for your Paul Reed. Accept: you gain ")
    assert "Team" not in a["text"]
    # Not marked sent: it is offered again. Marked: never again, whatever the verdict becomes.
    assert len(judge(client)["alerts"]) == 1
    assert a["judged"] is True
    told(client, a)
    assert judge(client)["alerts"] == []
    folder = client.data_dir / "leagues" / LEAGUE / "season"
    worse = {"verdict": "reject", "reason": "x", "counter": None, "inputs": "y", "at": "z"}
    so.save(folder, so.with_verdict(so.load(folder), 3, worse))
    [o] = so.load(folder)["offers"]
    assert o["was"]["verdict"] == "accept" and not so.alert_due(o)
    assert judge(client)["judged"] == [3] and judge(client)["alerts"] == []
    r = client.post(f"/seasons/{LEAGUE}/trades/9/alerted", params={"judged": True})
    assert r.status_code == 404


def test_the_first_verdict_after_not_judged_is_still_alerted(client):  # noqa: F811
    ids = trade_league(client)
    post(client, team_page(to_me(3)), only="trades")
    [a] = judge(client)["alerts"]
    assert a["judged"] is False and a["text"] == f"They made an offer. Not judged: {sv.NO_TERMS}."
    # Not marked sent: still due. Marked: not judged again is not said twice.
    assert len(judge(client)["alerts"]) == 1
    told(client, a)
    assert judge(client)["alerts"] == []
    # Its players are read: the first verdict goes out, once, also after another read of the page.
    offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    [a] = judge(client)["alerts"]
    assert a["judged"] is True and a["title"].endswith(": accept")
    post(client, team_page(to_me(3)), at=NOW + timedelta(hours=1), only="trades")
    assert len(judge(client)["alerts"]) == 1
    told(client, a)
    post(client, team_page(to_me(3)), at=NOW + timedelta(hours=2), only="trades")
    assert judge(client)["alerts"] == []


def test_a_player_who_left_a_roster_is_said_in_words(client):  # noqa: F811
    ids = trade_league(client)
    offered(client, [999999], [ids["Cooper Flagg"]])
    [a] = judge(client)["alerts"]
    assert a["text"].endswith("Not judged: a player in it is no longer on your roster.")
    offered(client, [ids["Paul Reed"]], [999999])
    [left] = judge(client)["unjudged"]
    assert left["reason"] == "a player in it is no longer on their roster"


NAMES = {1: "A", 2: "B", 3: "C", 4: "D"}


def said(kind, three, season, counter=None, my_drops=(), reason="x") -> str:
    """The alert's text for an offer of B for my A, with made-up figures."""

    def deal(give, get, three, season, drops=()):
        up = season > 0
        return {"give": give, "get": get, "three": three, "season": season, "season_up": up} | {
            "my_drops": list(drops)
        }

    v = {"verdict": kind, "reason": reason, "offer": deal([1], [2], three, season, my_drops)}
    v["counter"] = deal(*counter) if counter else None
    return sv.alert("100001", {"give": [1], "get": [2], "verdict": v}, NAMES)["text"]


def test_the_alert_says_each_verdict_in_plain_words():
    offer = "They offer B for your A. "
    weeks = "categories over the next three weeks"
    assert said("accept", 0.4, 9.0) == (
        f"{offer}Accept: you gain 0.40 {weeks} and the season gets better."
    )
    assert said("accept", 0.001, 9.0, my_drops=[4]) == (
        f"{offer}Accept, and drop D: the next three weeks stay even and the season gets better."
    )
    assert said("counter", -0.2, -5.0, ([1], [3], 0.5, 2.0)) == (
        f"{offer}Ask for C instead. As offered, you lose 0.20 {weeks} and the season gets worse. "
        "The counter gains you 0.50."
    )
    assert said("counter", -0.2, 5.0, ([1, 4], [3], 0.5, 2.0)).startswith(
        f"{offer}Offer A and D for C instead. As offered, you lose 0.20 {weeks} but the season gets"
    )
    assert said("counter", 0.2, 0.0, ([1], [3, 2], 0.5, 2.0, [4])).startswith(
        f"{offer}Ask for C and B instead, and drop D. As offered, you gain 0.20 {weeks} and the "
        "season stays the same."
    )
    assert said("reject", 0.2, -5.0) == (
        f"{offer}Reject: you gain 0.20 {weeks} but the season gets worse. No counter is good enough."
    )
    late = {"give": [1], "get": [2], "verdict": {"verdict": None, "reason": "out of time"}}
    assert sv.alert("100001", late, NAMES) == {
        "title": "Trade offer in league 100001: not judged",
        "text": f"{offer}Not judged: out of time.",
        "judged": False,
    }
    unread = {"verdict": {"verdict": None, "reason": sv.NO_TERMS}}
    assert sv.alert("100001", unread, NAMES)["text"].startswith("They made an offer. Not judged: ")


def test_the_digest_names_the_offer_and_the_private_leagues_only_by_count(client):  # noqa: F811
    ids = trade_league(client)
    offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    judge(client)
    md = client.get("/flags/digest").json()["markdown"]
    assert "### Trade offers" in md
    # The players and the verdict, and no figure: the digest is public.
    assert f"- {LEAGUE}: they offer Cooper Flagg for Paul Reed: accept\n" in md
    o = {"trid": 1, "direction": "to_me", "give": [1], "get": [2]}
    private = sv.digest_lines("100002", [o, {**o, "direction": "from_me"}], {1: "A", 2: "B"}, True)
    assert private == ["- 100002: 1 trade offer open, judged in the app"]
    assert sv.digest_section([]) == ""
