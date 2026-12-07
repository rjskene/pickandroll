"""#517 PR 2: each move the queue placed carries its own decision (``placed``) beside the match,
fills and swaps apart (#515), and the placed claims that never landed with the winning bid
where the stored reads show it."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from pickandroll.api import SessionStore, create_app, season_scorecard, sim_bids
from pickandroll.season import decisions as dl
from pickandroll.season import history as hs
from tests.test_record import write_league
from tests.test_scorecard import (
    PUBLIC,
    SCORER,
    box_game,
    entry,
    logged,
    moved,
    put_box,
    put_entries,
    put_week,
    record,
    write,
)

SUNDAY = "2026-10-26T04:00:00+00:00-moves-bbm"
MONDAY = "2026-10-26T12:00:00+00:00-moves-bbm"
TUESDAY = "2026-10-27T12:30:00+00:00-moves-bbm"


def queued(qid: str, day: str, add: int, drop: int | None, decision: str, **over: Any):
    """A placed claim as the queue keeps it."""
    return {
        "id": qid,
        "date": day,
        "league": PUBLIC,
        "set": "week",
        "decision": decision,
        "add": add,
        "drop": drop,
        "basis": "open" if drop is None else "swap",
        "outcome": "claimed",
        "outcome_at": f"{day}T10:00:00-04:00",
        "bid_placed": 2,
        "resolved": "won",
        **over,
    }


def put_queue(data_dir: Path, day: str, entries: list[dict[str, Any]]) -> None:
    write(data_dir / "autopilot" / "queue" / f"{day}.json", {"day": day, "entries": entries})


def put_read(data_dir: Path, name: str, fetched_at: str, rows: list[dict[str, Any]], **tx: Any):
    """A stored read of the league's transactions page."""
    part = {"fetched_at": fetched_at, "source": "public", "data": {"rows": rows}, **tx}
    folder = data_dir / "leagues" / PUBLIC / "season" / "snapshots"
    write(folder / f"{name}.json", {"parts": {"transactions": part}})


def rival_add(pid: int, team: int, amount: int, when: str) -> dict[str, Any]:
    player = {"yahoo_id": pid, "name": f"Player {pid}", "nba_team": "AAA"}
    detail = f"${amount} Waiver"
    return {"kind": "add", "player": player, "team_id": team, "when": when, "group": 0} | {
        "detail": detail
    }


@pytest.fixture
def placed_client(tmp_path):
    write_league(tmp_path, PUBLIC)
    # Week 2: a fill (15) on Monday 10:00 Eastern that Sunday night's solve recommended and the
    # queue placed, though Monday morning's solve, logged before it landed, did not; Tuesday's
    # swap (11 for 12) as Tuesday's solve recommended it; a lone drop by hand.
    rows = [
        moved("add", 15, "CCC", "Oct 26, 10:00 am", 0),
        moved("add", 11, "AAA", "Oct 27, 9:00 am", 1),
        moved("drop", 12, "BBB", "Oct 27, 9:00 am", 1),
        moved("drop", 16, "DDD", "Oct 30, 9:00 am", 2),
    ]
    put_week(tmp_path, PUBLIC, {**record(2), "transactions": rows})
    sunday = {
        **entry("2026-10-26T04:00:00+00:00", "2026-10-26", 0.6, moves=(logged(15, None, 5.0),)),
        "scorer": SCORER,
    }
    monday = entry("2026-10-26T12:00:00+00:00", "2026-10-26", 0.7)
    tuesday = {
        **entry("2026-10-27T12:30:00+00:00", "2026-10-27", 0.8, moves=(logged(11, 12),)),
        "scorer": SCORER,
    }
    put_entries(tmp_path, PUBLIC, "2026-10-25", [sunday])
    put_entries(tmp_path, PUBLIC, "2026-10-26", [monday])
    put_entries(tmp_path, PUBLIC, "2026-10-27", [tuesday])
    put_queue(tmp_path, "2026-10-26", [queued("q1", "2026-10-26", 15, None, SUNDAY, bid_placed=4)])
    put_queue(
        tmp_path,
        "2026-10-27",
        [
            queued("q2", "2026-10-27", 11, 12, TUESDAY, bid_placed=0),
            # Lost: a rival's $7 claim shows on Thursday's read.
            queued("q3", "2026-10-27", 20, 12, TUESDAY, resolved="lost", bid_placed=0),
        ],
    )
    put_queue(
        tmp_path,
        "2026-10-28",
        [
            # A lost fill whose winner no read shows, and a fill that lapsed.
            queued("q4", "2026-10-28", 22, None, TUESDAY, resolved="lost", bid_placed=3),
            queued("q5", "2026-10-28", 21, None, TUESDAY, resolved="lapsed", bid_placed=1),
            # Queued but never placed: not a claim.
            queued("q6", "2026-10-28", 23, None, TUESDAY, outcome=None, resolved=None),
        ],
    )
    # Week 3's lost claim is not week 2's.
    put_queue(
        tmp_path, "2026-11-03", [queued("q7", "2026-11-03", 24, None, TUESDAY, resolved="lost")]
    )
    put_read(
        tmp_path,
        "20261028T080000000000Z-public",
        "2026-10-28T08:00:00+00:00",
        [rival_add(20, 5, 9, "Oct 26, 3:00 am")],  # before my claim: never its winner
    )
    put_read(
        tmp_path,
        "20261029T080000000000Z-public",
        "2026-10-29T08:00:00+00:00",
        [rival_add(20, 5, 7, "Oct 29, 3:00 am"), rival_add(22, 1, 5, "Oct 29, 3:00 am")],
    )
    games = [
        box_game("2026-10-26", 23, ["CCC", "BBB"], e15=12.0, e12=30.0),
        box_game("2026-10-27", 23, ["AAA", "DDD"], e11=20.0),
        box_game("2026-10-28", 23, ["BBB", "EEE"], e12=8.0),
        box_game("2026-10-29", 23, ["AAA", "CCC"], e11=10.0, e15=6.0),
        box_game("2026-10-30", 23, ["DDD", "EEE"]),
    ]
    put_box(tmp_path, games, date(2026, 10, 26), date(2026, 11, 1))
    app = create_app(SessionStore(), data_dir=tmp_path, season_fetch=lambda: None)
    app.state.seasons.clock = lambda: datetime(2026, 11, 2, 12, 0, tzinfo=UTC)
    with TestClient(app) as c:
        c.data_dir = tmp_path  # type: ignore[attr-defined]
        yield c


def test_a_placed_move_carries_its_own_decision_beside_the_match(placed_client):
    out = placed_client.get(f"/seasons/{PUBLIC}/scorecard").json()
    fill, swap, by_hand = out["card"]["moves"]
    # The match is unchanged: the fill is matched to Monday's solve, which did not recommend it,
    # and realized on the nearest scorer; the group stays realized only.
    assert fill["match"]["kind"] == "not_recommended" and fill["match"]["entry"] == MONDAY
    assert fill["group"] == "realized_only" and fill["projected"] is None
    # Placed: Sunday's decision projected it and its scorer realized it, so it is scored.
    p = fill["placed"]
    assert (p["entry"], p["decision"], p["kind"], p["bid_placed"]) == ("q1", SUNDAY, "fill", 4)
    assert p["projected"]["value"]["horizons"]["week"]["value"] == 5.0
    assert p["realized"]["scorer"] == {"entry": SUNDAY, "own": True}
    assert p["realized"]["horizons"]["week"]["value"] == 18.0
    assert (p["judged"], p["group"]) == ("week", "scored")
    # The swap was placed on the entry it matched: the row's realized value is reused.
    s = swap["placed"]
    assert (s["entry"], s["kind"], s["group"]) == ("q2", "swap", "scored")
    assert s["realized"] == swap["realized"] and s["projected"] == swap["projected"]
    assert by_hand["placed"] is None


def test_the_summary_splits_fills_and_swaps_and_leaves_compared_on_the_match(placed_client):
    moves = placed_client.get(f"/seasons/{PUBLIC}/scorecard").json()["to_date"]["moves"]
    # The match's comparison is the old one: only the swap is scored there.
    assert moves["compared"]["moves"] == 1 and moves["compared"]["projected"] == 7.25
    placed = moves["placed"]
    assert placed["not_placed"] == 1
    assert placed["fill"] | {"compared": None} == {
        "made": 1,
        "projected": 1,
        "scored": 1,
        "bid": 4,
        "realized_value": {"week": 18.0},
        "compared": None,
    }
    assert placed["fill"]["compared"] == {
        "moves": 1,
        "projected": 5.0,
        "realized": 18.0,
        "same_way": 1,
        "horizons": {"week": 1},
        "share": 3.6,
    }
    assert placed["swap"]["made"] == 1 and placed["swap"]["compared"]["realized"] == 22.0


def test_each_week_lists_its_placed_claims_that_never_landed_with_the_winning_bid(placed_client):
    out = placed_client.get(f"/seasons/{PUBLIC}/scorecard").json()
    lost = out["card"]["lost"]
    assert [(r["entry"], r["kind"], r["resolved"]) for r in lost] == [
        ("q3", "swap", "lost"),
        ("q4", "fill", "lost"),
        ("q5", "fill", "lapsed"),
    ]
    # The rival's $7 on Thursday, not the $9 before my claim was placed; my own team's add of
    # 22 is no rival's win, so its winner is not shown.
    assert lost[0]["winner"] == {
        "amount": 7.0,
        "at": "2026-10-29T03:00:00-04:00",
        "name": "Player 20",
    }
    assert lost[0]["outbid"] is True and lost[1]["outbid"] is None
    # The winner's read names the player.
    assert out["players"]["20"] == "Player 20"
    assert lost[1]["winner"] is None and lost[2]["winner"] is None
    assert out["card"]["lost_counts"] == {
        "fill": {"lost": 1, "lapsed": 1, "shown": 0, "outbid": 0, "winning": 0, "mine": 0},
        "swap": {"lost": 1, "lapsed": 0, "shown": 1, "outbid": 1, "winning": 7.0, "mine": 0},
    }
    assert out["to_date"]["lost"] == out["card"]["lost_counts"]


def test_progress_shows_fills_and_swaps_and_the_claims_lost(placed_client):
    out = placed_client.get("/progress").json()
    league = next(lg for lg in out["leagues"] if lg["league"] == PUBLIC)
    moves = league["weeks"][-1]["moves"]
    assert moves["placed"]["fill"]["made"] == 1 and moves["placed"]["fill"]["realized"] == 18.0
    assert moves["placed"]["swap"]["made"] == 1 and moves["placed"]["not_placed"] == 1
    assert moves["lost"]["fill"]["lost"] == 1 and moves["lost"]["swap"]["shown"] == 1
    pooled = out["pooled"]["weeks"][-1]["moves"]["categories"]
    assert pooled["placed"]["fill"]["scored"] == 1
    assert pooled["lost"]["swap"]["winning"] == 7.0
    # The old comparison is untouched.
    assert moves["compared"]["moves"] == 1


def made(group: int, day: str, add: int | None, drop: int | None = None) -> dl.Made:
    return dl.Made(group, date.fromisoformat(day), None, add, drop)


def test_the_join_takes_each_add_once_in_the_queues_order_from_the_entrys_day():
    early, late, other = (
        made(1, "2026-10-26", 15),
        made(2, "2026-10-28", 15),
        made(3, "2026-10-27", 11),
    )
    queue = [
        queued("b", "2026-10-27", 15, None, SUNDAY),
        queued("a", "2026-10-25", 15, None, SUNDAY),
        queued("c", "2026-10-26", 11, None, SUNDAY, resolved="lost"),
        queued("d", "2026-10-26", 11, None, SUNDAY, outcome=None),
    ]
    out = hs.placed_made(queue, [late, other, early])
    # ``a`` (the older day) takes the oldest add on or after its day; ``b`` the next, from its
    # own day on; a lost claim and an entry never placed take nothing.
    assert {m.group: e["id"] for m, e in out.items()} == {1: "a", 2: "b"}


def test_the_winner_is_read_only_from_the_reads_of_the_claims_window(tmp_path, monkeypatch):
    write_league(tmp_path, PUBLIC)
    put_read(
        tmp_path,
        "20261101T080000000000Z-public",
        "2026-11-01T08:00:00+00:00",
        [rival_add(20, 5, 7, "Oct 31, 3:00 am")],
    )
    put_read(
        tmp_path,
        "20261028T080000000000Z-ext",
        "2026-10-28T08:00:00+00:00",
        [rival_add(20, 6, 3, "Oct 28, 3:00 am")],
        source="extension",
    )
    put_read(
        tmp_path,
        "20261120T080000000000Z-public",
        "2026-11-20T08:00:00+00:00",
        [rival_add(20, 7, 1, "Nov 19, 3:00 am")],
    )
    seen: list[str] = []
    real = sim_bids._public_wins

    def spy(path: str, size: int, mtime_ns: int):
        seen.append(Path(path).name)
        return real(path, size, mtime_ns)

    monkeypatch.setattr(sim_bids, "_public_wins", spy)
    claim = queued("q", "2026-10-27", 20, None, SUNDAY, resolved="lost")
    out = sim_bids.winners(tmp_path, PUBLIC, 1, [claim])
    # The extension's read is no winner (its times are another zone); November's is past the span.
    assert out == {"q": {"amount": 7.0, "at": "2026-10-31T03:00:00-04:00", "name": "Player 20"}}
    assert "20261120T080000000000Z-public.json" not in seen
    assert sim_bids.winners(tmp_path, PUBLIC, 5, [claim]) == {}


def test_a_payload_without_queue_entries_has_no_placed_moves():
    assert season_scorecard.lost_claims([], date(2026, 10, 26), date(2026, 11, 1)) == []
    assert season_scorecard.placed_summary([]) == {
        "fill": {
            "made": 0,
            "projected": 0,
            "scored": 0,
            "bid": 0,
            "realized_value": {},
            "compared": None,
        },
        "swap": {
            "made": 0,
            "projected": 0,
            "scored": 0,
            "bid": 0,
            "realized_value": {},
            "compared": None,
        },
        "not_placed": 0,
    }
    assert json.loads(json.dumps(season_scorecard.lost_summary([])))["fill"]["lost"] == 0


def test_a_winning_bid_below_mine_is_no_outbid():
    claim = queued("q", "2026-10-28", 22, None, SUNDAY, resolved="lost", bid_placed=4)
    winners = {"q": {"amount": 0.0, "at": "2026-10-29T03:00:00-04:00", "name": "Player 22"}}
    (row,) = season_scorecard.lost_claims([claim], date(2026, 10, 26), date(2026, 11, 1), winners)
    assert row["outbid"] is False
    counts = season_scorecard.lost_summary([row])["fill"]
    assert (counts["lost"], counts["shown"], counts["outbid"]) == (1, 1, 0)
