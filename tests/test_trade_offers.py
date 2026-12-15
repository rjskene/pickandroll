"""My pending trade offers (#535): the Pending Transactions box's rows, the trades file the
extension's posts keep, its log, the raw samples and the routes. The markup of a trade row is the
box's own as read for claims (``extension/test/fixtures/pending-box.html``) with Yahoo's words for
an offer; team names are made up."""

from __future__ import annotations

import json
import stat
from datetime import date, timedelta

import pytest

from pickandroll.api import season_offers as so
from pickandroll.sources.yahoo import pages
from pickandroll.sources.yahoo.pages import SITE

from .test_season import LEAGUE, NOW, client, fixture, write_folder  # noqa: F401

FORM = '<form id="roster-edit-form" action="/nba/100001/4/editroster"></form>'
CLAIM = (
    '<a href="/nba/100001/4/viewwaiver?claim_id=4_10279_0" class="D-b">'
    "<div>Waiver 1 (Nov 2): <span>Bid $1</span> for 10279</div></a>"
)


def row(trid: int, words: str, team: int = 4) -> str:
    return (
        f'<a href="/nba/100001/{team}/viewtrade?trid={trid}&amp;.crumb=SECRET1" class="D-b">'
        f"<div>{words} <div><span>View Proposed Trade</span></div></div></a>"
    )


def to_me(trid: int, name: str = "Team 10") -> str:
    return row(trid, f"{name} has proposed a trade to you")


def from_me(trid: int, name: str = "Team 10") -> str:
    return row(trid, f"You have proposed a trade to {name}")


def box(*rows: str) -> str:
    return f'<div id="pending_transactions"><div class="Content">{"".join(rows)}</div></div>'


def team_page(*rows: str, signed_in: bool = True) -> str:
    body = (FORM if signed_in else "") + (box(*rows) if rows else "")
    return fixture("team4.html") + body


def post(client, html, at=NOW, path="/4", league=LEAGUE, **extra):  # noqa: F811
    page = {"url": f"{SITE}/{league}{path}", "html": html, "fetched_at": at.isoformat(), **extra}
    r = client.post(f"/seasons/{league}/snapshot", json={"pages": [page]})
    assert r.status_code == 200, r.text
    return r.json()


def refreshed(client):  # noqa: F811
    assert client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True}).status_code == 202


# --------------------------------------------------------------------------- the parser
def test_the_boxs_trade_rows_give_each_offer_its_id_and_direction():
    rows = pages.parse_pending_trades(team_page(CLAIM, to_me(3), from_me(5)))
    assert [(r["trid"], r["direction"]) for r in rows] == [(3, "to_me"), (5, "from_me")]
    assert "Team 10" in rows[0]["text"]
    # A team whose name begins "You" is still the one I proposed to.
    [mine] = pages.parse_pending_trades(team_page(from_me(6, "Young Ones")))
    assert mine["direction"] == "from_me"
    # Claims alone, or my page with no box: read, with no offer.
    assert pages.parse_pending_trades(team_page(CLAIM)) == []
    assert pages.parse_pending_trades(team_page()) == []
    # Not my signed-in page: not read, which is never "no offers".
    assert pages.parse_pending_trades(team_page(signed_in=False)) is None


def test_an_offers_words_beside_its_link_are_read_and_never_another_offers():
    link = '<a href="/nba/100001/4/viewtrade?trid={}">View Proposed Trade</a>'
    beside = "<li><p>{}</p>" + link + "</li>"
    html = team_page(
        "<ul>",
        beside.format("Team 2 has proposed a trade to you", 7),
        beside.format("You have proposed a trade to Team 6", 8),
        beside.format("A trade is under review", 9),
        "</ul>",
    )
    rows = pages.parse_pending_trades(html)
    assert [(r["trid"], r["direction"]) for r in rows] == [
        (7, "to_me"),
        (8, "from_me"),
        (9, None),
    ]


def test_an_offers_own_page_is_a_trade_page():
    url = f"{SITE}/100001/4/viewtrade?trid=12"
    assert pages.page_kind(url) == ("trade", {"league": "100001", "team_id": 4, "trid": 12})


def test_the_other_team_is_the_longest_name_in_the_words():
    teams = [(1, "Team 1"), (4, "Team 4"), (10, "Team 10"), (11, None)]
    assert so.other_team("Team 10 has proposed a trade to you", teams, 4) == 10
    assert so.other_team("Team 1 has proposed a trade to you", teams, 4) == 1
    assert so.other_team("Somebody has proposed a trade to you", teams, 4) is None
    assert so.other_team("Twins did", [(2, "Twins"), (3, "Twins")], 4) is None


# --------------------------------------------------------------------------- the offer's own page
HEAD = '<div class="Fz-lg Mtop-xxl"><span>Players to Trade from...'
REED, FLAGG = 6450, 10468


def blocks() -> tuple[str, str, str, str]:
    """The fixture page in four parts: what comes before the blocks, mine, theirs, the rest."""
    html = fixture("viewtrade.html")
    i = html.index(HEAD)
    j, k = html.index(HEAD, i + 1), html.index('<div id="waivernote"')
    return html[:i], html[i:j], html[j:k], html[k:]


def test_the_offers_page_gives_each_teams_players_by_its_own_link():
    before, mine, theirs, after = blocks()
    terms = {4: [REED], 10: [FLAGG]}
    assert pages.parse_trade_page(before + mine + theirs + after, "100001") == terms
    # An offer made to me lists the other team first: the side is the link, never the place.
    assert pages.parse_trade_page(before + theirs + mine + after, "100001") == terms


def test_several_players_a_side_and_a_block_of_drops_beside_the_terms():
    before, mine, theirs, after = blocks()
    row = theirs[theirs.index("<tbody>") + 7 : theirs.index("</tbody>")]
    two = theirs.replace(row, row + row.replace(str(FLAGG), "5843"))
    drops = mine.replace("Players to Trade from", "Players to Drop from").replace("6450", "777")
    html = before + mine + two + drops + after
    assert pages.parse_trade_page(html, "100001") == {4: [REED], 10: [FLAGG, 5843]}


@pytest.mark.parametrize(
    "change",
    [
        lambda b, m, t, a: b + m + a,  # one block
        lambda b, m, t, a: b + m + t + t + a,  # three
        lambda b, m, t, a: b + m + t.replace('href="/nba/100001/10"', 'href="#"') + a,
        lambda b, m, t, a: b + m + t.replace("/nba/100001/10", "/nba/100001/4") + a,
        lambda b, m, t, a: b + m + t.replace("/nba/100001/10", "/nba/999999/10") + a,
        lambda b, m, t, a: b + m + t.replace("<h2>", '<a href="/nba/100001/7">x</a><h2>') + a,
        lambda b, m, t, a: b + m + t.replace("/nba/players/10468", "/nba/draft") + a,
        lambda b, m, t, a: b + m + t.replace("10468", "6450") + a,  # the same player twice
        lambda b, m, t, a: b + a,
        lambda b, m, t, a: "<html></html>",
    ],
)
def test_terms_that_are_not_certain_are_not_read(change):
    assert pages.parse_trade_page(change(*blocks()), "100001") is None


def test_the_offers_page_gives_the_day_the_trade_counts_from():
    html = fixture("viewtrade.html")  # "... the lineup for Friday, Dec 18."
    assert pages.parse_trade_day(html, date(2026, 12, 15)) == date(2026, 12, 18)
    assert pages.parse_trade_day(html, date(2026, 12, 18)) == date(2026, 12, 18)
    # Past, too far ahead, another year's weekday, no note, no such month or day: not known.
    for read in (date(2026, 12, 19), date(2026, 10, 21), date(2025, 12, 15)):
        assert pages.parse_trade_day(html, read) is None
    for words in ("Friday, Foo 18", "Friday, Dec 41", "soon"):
        assert (
            pages.parse_trade_day(html.replace("Friday, Dec 18", words), date(2026, 12, 15)) is None
        )
    # The page gives no year: a day in January is next year's.
    new_year = html.replace("Friday, Dec 18", "Saturday, Jan 2")
    assert pages.parse_trade_day(new_year, date(2026, 12, 30)) == date(2027, 1, 2)


def test_the_players_are_kept_with_the_offer_and_named_in_the_view(client):  # noqa: F811
    refreshed(client)
    before, mine, theirs, after = blocks()
    post(client, team_page(to_me(3)), only="trades")
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    assert "give" not in t["offers"][0] and t["players"] == {}
    page = before + theirs + mine + after
    assert post(client, page, path="/4/viewtrade?trid=3")["accepted"] == ["trade/3"]
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    [o] = t["offers"]
    assert (o["give"], o["get"], o["team_id"]) == ([REED], [FLAGG], 10)
    assert t["players"] == {str(REED): "Paul Reed", str(FLAGG): "Cooper Flagg"}
    # A later read of my team page, and a page whose terms are not certain, leave them.
    later = NOW + timedelta(hours=1)
    post(client, team_page(to_me(3)), at=later, only="trades")
    post(client, "<html>busy</html>", at=later, path="/4/viewtrade?trid=3")
    [o] = client.get(f"/seasons/{LEAGUE}/trades").json()["offers"]
    assert (o["give"], o["get"], o["page_read_at"]) == ([REED], [FLAGG], later.isoformat())
    # One page the parser could not read is kept, to see why.
    assert (client.data_dir / "trade_samples" / "unread-to_me-trade.html").exists()


def test_a_page_of_other_teams_gives_the_offer_no_players(client):  # noqa: F811
    refreshed(client)
    before, mine, theirs, after = blocks()
    post(client, team_page(to_me(3), to_me(5, "Team 2")), only="trades")
    stranger = before + mine.replace("/nba/100001/4", "/nba/100001/7") + theirs + after
    post(client, stranger, path="/4/viewtrade?trid=3")
    post(client, before + mine + theirs + after, path="/4/viewtrade?trid=5")  # the row says team 2
    offers = client.get(f"/seasons/{LEAGUE}/trades").json()["offers"]
    assert [(o["team_id"], o.get("give")) for o in offers] == [(10, None), (2, None)]
    # A row whose team's name was not read takes it from the page.
    o = so.with_terms({"trid": 1, "team_id": None}, {4: [REED], 10: [FLAGG]}, 4)
    assert (o["team_id"], o["give"], o["get"]) == (10, [REED], [FLAGG])


# --------------------------------------------------------------------------- the posts
def test_a_post_for_the_offers_alone_is_kept_apart_from_the_season(client):  # noqa: F811
    refreshed(client)
    state = client.data_dir / "leagues" / LEAGUE / "season" / "state.json"
    before = state.read_bytes(), state.stat().st_mtime_ns
    r = post(client, team_page(to_me(3), from_me(5, "Team 2")), only="trades")
    assert r["accepted"] == ["trades"] and r["skipped"] == []
    # The moves solve is keyed on the state file: a trade read never solves a league again.
    assert (state.read_bytes(), state.stat().st_mtime_ns) == before
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    assert [(o["trid"], o["direction"], o["team_id"]) for o in t["offers"]] == [
        (3, "to_me", 10),
        (5, "from_me", 2),
    ]
    assert t["read_at"] == NOW.isoformat() and t["reason"] is None
    assert t["page"] == f"{SITE}/{LEAGUE}/4"
    assert t["pages"] == [f"{SITE}/{LEAGUE}/4/viewtrade?trid={n}" for n in (3, 5)]
    view = client.get(f"/seasons/{LEAGUE}").json()["trades"]
    assert view["offers"] == t["offers"]
    # No team's name in the file: the offer is its ids.
    assert "Team" not in so.path_of(state.parent).read_text()


def test_a_plain_post_of_my_team_page_gives_its_roster_and_its_offers(client):  # noqa: F811
    refreshed(client)
    assert post(client, team_page(to_me(3)))["accepted"] == ["roster/4", "trades"]
    # Another team's page, my page for a day, and a page not signed in read no offer.
    assert post(client, team_page(to_me(9)), path="/10")["accepted"] == ["roster/10"]
    dated = post(client, team_page(to_me(9)), path="/4?date=2026-10-22")
    assert dated["accepted"] == ["lineup/4/2026-10-22"]
    later = NOW + timedelta(hours=1)
    assert post(client, team_page(signed_in=False), at=later)["accepted"] == ["roster/4"]
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    assert [o["trid"] for o in t["offers"]] == [3] and t["read_at"] == NOW.isoformat()
    # Asked for its offers alone, the page not signed in says so.
    r = post(client, team_page(signed_in=False), at=later, only="trades")
    assert r["accepted"] == [] and "not my own signed-in team page" in r["skipped"][0]["reason"]


def test_an_offer_that_leaves_goes_to_the_log_and_one_countered_back_is_new(client):  # noqa: F811
    refreshed(client)
    post(client, team_page(to_me(3)), only="trades")
    t1 = NOW + timedelta(hours=5)
    client.app.state.seasons.clock = lambda: t1
    post(client, team_page(to_me(3)), at=t1, only="trades")
    [o] = client.get(f"/seasons/{LEAGUE}/trades").json()["offers"]
    assert (o["first_seen"], o["last_seen"]) == (NOW.isoformat(), t1.isoformat())
    # The same trid the other way round: the old offer left, a new one is open.
    t2 = t1 + timedelta(hours=5)
    client.app.state.seasons.clock = lambda: t2
    post(client, team_page(from_me(3)), at=t2, only="trades")
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    assert [(o["direction"], o["first_seen"]) for o in t["offers"]] == [("from_me", t2.isoformat())]
    [gone] = t["left"]
    assert (gone["direction"], gone["left_at"], gone["state"]) == ("to_me", t2.isoformat(), "left")
    # An older page posted late changes nothing.
    post(client, team_page(), at=t1, only="trades")
    assert len(client.get(f"/seasons/{LEAGUE}/trades").json()["offers"]) == 1
    # The box gone from my signed-in page: no offer is open, and its page is asked for once more.
    t3 = t2 + timedelta(hours=5)
    client.app.state.seasons.clock = lambda: t3
    post(client, team_page(), at=t3, only="trades")
    t = client.get(f"/seasons/{LEAGUE}/trades").json()
    url = f"/{LEAGUE}/4/viewtrade?trid=3"
    assert t["offers"] == [] and t["pages"] == [SITE + url]
    assert post(client, "<html>gone</html>", at=t3, path="/4/viewtrade?trid=3")["accepted"] == [
        "trade/3"
    ]
    log = json.loads(so.path_of(client.data_dir / "leagues" / LEAGUE / "season").read_text())["log"]
    assert [r.get("left_page_at") for r in log] == [None, t3.isoformat()]
    # The earlier row of the trid stays due until two days after it left, never for good.
    client.app.state.seasons.clock = lambda: t3 + timedelta(days=3)
    assert client.get(f"/seasons/{LEAGUE}/trades").json()["pages"] == []


def test_a_points_league_reads_no_offers_and_an_offer_never_seen_is_refused(client):  # noqa: F811
    write_folder(client.data_dir, "100003", scoring="points", points={"pts": 1.0})
    r = post(client, team_page(to_me(3)), league="100003", only="trades")
    assert r["accepted"] == [] and r["skipped"][0]["reason"] == so.POINTS_REASON
    t = client.get("/seasons/100003/trades").json()
    assert (t["page"], t["pages"], t["reason"]) == (None, [], so.POINTS_REASON)
    refreshed(client)
    assert client.get(f"/seasons/{LEAGUE}/trades").json()["reason"] == so.NO_READ_REASON
    r = post(client, "<html></html>", path="/4/viewtrade?trid=99")
    assert r["accepted"] == [] and "not seen on my team page" in r["skipped"][0]["reason"]


def test_the_private_leagues_offers_are_in_no_executors_due_list(client):  # noqa: F811
    refreshed(client)  # the shared calendar
    private = "100002"
    for path, name in (("", "league.html"), ("/7", "team4.html")):
        post(client, fixture(name), path=path, league=private)
    due = (
        "/autopilot/queue",
        "/autopilot/cancels/due",
        "/autopilot/claim-page/due",
        "/autopilot/start-active/due",
        f"/seasons/{private}/autopilot/moves/due",
        f"/seasons/{private}/lineup/steps",
    )
    before = [client.get(u) for u in due]
    assert post(client, team_page(to_me(3)), path="/7", league=private, only="trades")[
        "accepted"
    ] == ["trades"]
    assert len(client.get(f"/seasons/{private}/trades").json()["offers"]) == 1
    after = [client.get(u) for u in due]
    assert [(r.status_code, r.json()) for r in after] == [(r.status_code, r.json()) for r in before]
    assert not any("trid" in r.text or "viewtrade" in r.text for r in after)


# --------------------------------------------------------------------------- the raw samples
def test_one_raw_page_of_each_kind_is_kept_with_its_crumbs_blanked(client):  # noqa: F811
    refreshed(client)
    folder = client.data_dir / so.SAMPLES
    post(client, team_page(CLAIM), only="trades")
    assert not folder.exists()
    post(client, team_page(from_me(5)), at=NOW + timedelta(minutes=1), only="trades")
    post(client, "<p>first</p>", path="/4/viewtrade?trid=5&.crumb=SECRET2")
    assert sorted(p.name for p in folder.iterdir()) == ["from_me-team.html", "from_me-trade.html"]
    # A later page the parser cannot read is kept once too, beside the first of its kind.
    for words in ("second", "third"):
        post(client, f"<p>{words}</p>", path="/4/viewtrade?trid=5")
    assert len(list(folder.iterdir())) == 3
    assert (folder / "from_me-trade.html").read_text() == "<p>first</p>"
    assert (folder / "unread-from_me-trade.html").read_text() == "<p>second</p>"
    kept = folder / "from_me-team.html"
    assert "SECRET1" not in kept.read_text() and "viewtrade?trid=5" in kept.read_text()
    assert stat.S_IMODE(kept.stat().st_mode) == 0o600


def test_crumbs_and_tokens_are_blanked_wherever_they_sit():
    html = (
        '<a href="/x?a=1&amp;crumb=AbC.1&amp;trid=3">x</a><div data-crumb="Q9/z" '
        "data-x='{&quot;token&quot;:&quot;T0k&quot;}'>crumb</div>"
    )
    out = so.blank_secrets(html)
    assert not any(x in out for x in ("AbC", "Q9", "T0k"))
    assert "a=1" in out and "trid=3" in out
