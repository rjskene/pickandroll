"""#517 PR 3: the gates' shadow ledger. What each gate of the moves queue blocked, valued as if
made, against what it let through, pooled with bootstrap intervals over league-weeks; on the
scorecard, Progress and the Monday note. Reporting only."""

from __future__ import annotations

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

from pickandroll.season import autopilot as qa
from pickandroll.season import gates as gt
from pickandroll.season import hillclimb as hc
from pickandroll.season import progress as pg
from tests.test_placed_517 import PUBLIC, SUNDAY, TUESDAY, placed_client, queued  # noqa: F401

ET = ZoneInfo("America/New_York")


def held(qid: str, day: str, add: int, drop: int | None, reason: str, **over):
    """An entry the queue held back for ``reason``."""
    return {
        "id": qid,
        "date": day,
        "league": PUBLIC,
        "add": add,
        "drop": drop,
        "queued": False,
        "reason": reason,
        "outcome": None,
        "resolved": None,
        "availability": "W",
        "from": None,
        **over,
    }


def test_each_gate_is_read_from_the_queues_reason_or_a_lost_claim():
    for reason, gate in (
        (qa.BELOW_FLOOR, gt.FLOOR),
        (qa.OVER_CAP, gt.CAP),
        (qa.RESERVE_HELD, gt.RESERVE),
        (qa.RECUT_HELD, gt.RESERVE),
        (qa.SEASON_COSTLY, gt.GUARD),
        (qa.NO_ADDS, None),
        (qa.SUPERSEDED, None),
    ):
        assert gt.gate_of(held("x", "2026-10-27", 1, 2, reason)) == gate
    assert (
        gt.gate_of({"queued": True, "reason": None, "outcome": "claimed", "resolved": "lost"})
        == gt.LOST
    )
    assert (
        gt.gate_of({"queued": True, "reason": None, "outcome": "claimed", "resolved": "won"})
        is None
    )
    assert gt.gate_of({"queued": True, "reason": None}) is None


def test_a_move_is_blocked_once_on_its_first_day_and_one_made_later_was_only_delayed():
    entries = [
        held("b", "2026-10-28", 5, 6, qa.BELOW_FLOOR),
        held("a", "2026-10-27", 5, 6, qa.BELOW_FLOOR),
        held("c", "2026-10-27", 5, 6, qa.OVER_CAP),
        held("d", "2026-10-27", 7, None, qa.SEASON_COSTLY),
        held("e", "2026-10-29", 8, None, qa.BELOW_FLOOR),
    ]
    # 7 was added on the 28th, after its block; 8 on the 20th, before it.
    landed = {7: [date(2026, 10, 28)], 8: [date(2026, 10, 20)]}
    out, delayed = gt.blocked(entries, landed)
    assert [(g, e["id"]) for g, e in out] == [("floor", "a"), ("cap", "c"), ("floor", "e")]
    assert delayed == {"guard": 1}


def test_a_shadow_move_lands_as_its_claim_or_its_free_agent_would_have():
    w = held("w", "2026-10-27", 5, None, qa.BELOW_FLOOR, **{"from": "2026-10-29"})
    assert gt.landing(w, ET) == datetime(2026, 10, 29, 4, 15, tzinfo=ET)
    fa = held("f", "2026-10-27", 5, None, qa.OVER_CAP, availability="FA", **{"from": "2026-10-29"})
    assert gt.landing(fa, ET) == datetime(2026, 10, 27, 8, 0, tzinfo=ET)
    # A claim with no clear day logged lands on its own day.
    assert gt.landing(held("n", "2026-10-27", 5, 6, qa.OVER_CAP), ET).day == 27


def test_the_gates_a_landed_move_went_through():
    base = {
        "date": "2026-10-27",
        "drop": 9,
        "plan": None,
        "floor": {"plan": 0.15, "applies": "plan", "below": None},
        "season_costly": False,
        "outcome": "claimed",
        "resolved": "won",
    }
    assert set(gt.passed(base)) == {gt.FLOOR, gt.GUARD, gt.LOST}
    assert gt.CAP in gt.passed(base, cap_days={"2026-10-27"})
    assert gt.RESERVE in gt.passed(base, reserve_days={"2026-10-27"})
    # A fill under fills first skips the floor and the reserve; a plan's step skips the floor.
    fill = {**base, "drop": None, "fills_first": True}
    assert gt.FLOOR not in gt.passed(fill) and gt.RESERVE not in gt.passed(
        fill, reserve_days={"2026-10-27"}
    )
    assert gt.FLOOR not in gt.passed({**base, "plan": {"id": "p1"}})
    # The guard counts only an entry it checked and cleared; a free agent's add is no claim won.
    assert gt.GUARD not in gt.passed({**base, "season_costly": None})
    assert gt.LOST not in gt.passed({**base, "outcome": "added", "resolved": None})


def row(gate, side, unit, value, week=1, league="1", scoring="categories", filled_later=None):
    return {
        "gate": gate,
        "side": side,
        "unit": unit,
        "value": value,
        "week": week,
        "league": league,
        "scoring": scoring,
        "filled_later": filled_later,
    }


def test_a_week_plans_steps_are_one_decision_valued_once_every_step_is():
    rows = [
        row("floor", "through", "plan:p", 2.0),
        row("floor", "through", "plan:p", 3.0),
        row("floor", "through", "plan:q", 1.0),
        row("floor", "through", "plan:q", None),
    ]
    out = {u["unit"]: (u["value"], u["valued"]) for u in gt.units(rows)}
    assert out == {"plan:p": (5.0, True), "plan:q": (1.0, False)}


def test_the_bootstrap_resamples_league_weeks_and_says_when_too_few():
    blocked = [((lg, w), -2.0 + 0.1 * w) for lg in "ab" for w in range(1, 5)]
    through = [((lg, w), 3.0 + 0.1 * w) for lg in "ab" for w in range(1, 5)]
    out = gt.interval(blocked, through)
    assert out["too_few"] is False and out["clusters"] == 8
    assert out["blocked"]["mean"] == -1.75 and out["through"]["mean"] == 3.25
    d = out["difference"]
    assert d["mean"] == -5.0 and d["low"] <= -5.0 <= d["high"] and d["excludes_zero"] is True
    # The same answer every read: the seed is fixed.
    assert gt.interval(blocked, through) == out
    # Fewer than five blocked decisions, or fewer than three league-weeks: no interval.
    few = gt.interval(blocked[:4], through)
    assert few["too_few"] is True and few["difference"]["low"] is None
    assert few["difference"]["mean"] == round(few["blocked"]["mean"] - few["through"]["mean"], 4)
    two = gt.interval([(("a", 1), 1.0)] * 5, [(("a", 2), 1.0)])
    assert two["too_few"] is True
    # A difference the noise covers is no verdict.
    mixed = [((lg, w), (-1.0) ** w) for lg in "abc" for w in range(1, 4)]
    assert gt.interval(mixed, mixed)["difference"]["excludes_zero"] is False


def test_pooled_keeps_each_scoring_apart_and_counts_every_decision():
    rows = [row("cap", "blocked", f"entry:{i}", float(i), week=i, league="1") for i in range(6)]
    rows += [row("cap", "through", f"entry:t{i}", 5.0 + i, week=i, league="1") for i in range(6)]
    rows += [row("cap", "blocked", "entry:x", None)]
    rows += [row("floor", "blocked", "entry:p", 1.0, scoring="points")]
    out = gt.pooled(rows)
    assert set(out) == {"categories", "points"}
    cap = out["categories"]["cap"]
    assert cap["counted"] == {"blocked": 7, "through": 6, "filled_later": 0}
    assert cap["blocked"]["decisions"] == 6
    assert cap["difference"]["mean"] == -5.0 and cap["too_few"] is False
    assert out["points"]["floor"]["too_few"] is True
    assert out["points"]["cap"]["counted"] == {"blocked": 0, "through": 0, "filled_later": 0}
    assert out["categories"]["cap"]["level"] == 0.95


def test_a_blocked_fill_whose_spot_was_later_filled_is_counted_for_the_reader_to_discount():
    rows = [
        row("floor", "blocked", "entry:a", 1.0, filled_later=True),
        row("floor", "blocked", "entry:b", 2.0, filled_later=False),
        row("floor", "blocked", "plan:p", 1.0, filled_later=None),
        row("floor", "blocked", "plan:p", 1.0, filled_later=True),
        row("floor", "through", "entry:t", 3.0),
    ]
    assert gt.pooled(rows)["categories"]["floor"]["counted"]["filled_later"] == 2
    assert gt.league_summary(rows)["floor"]["blocked"]["filled_later"] == 2
    assert gt.lines(gt.pooled(rows))[0].startswith(
        "- The noise floor (categories): 3 blocked and 1 let through judged "
        "(2 blocked fills whose spot was later filled); too few"
    )


def test_the_mondays_note_and_comment_carry_the_gates():
    rows = [row("guard", "blocked", f"entry:{i}", -1.0 - i, week=i) for i in range(6)]
    rows += [row("guard", "through", f"entry:t{i}", 2.0 + i, week=i) for i in range(6)]
    pooled = gt.pooled(rows)
    note = hc.note("2026-12-14", [], [], None, [], [], pooled)
    assert "## The gates" in note and hc.GATES_NOTE in note
    # The limits are said with it: the shadow holds its spot, and the leagues share players.
    assert all(limit in note for limit in gt.LIMITS)
    line = next(x for x in note.splitlines() if x.startswith("- The season guard"))
    assert line.startswith(
        "- The season guard (categories): 6 blocked and 6 let through judged; blocked "
    )
    assert "−8.00 (" in line and "95%, over 6 league-weeks): excludes zero." in line
    # The note reads back with the section.
    read, problems = pg.note(note, "2026-12-14")
    assert problems == [] and "The season guard" in read["gates"]
    # A note before #517 PR 3 has none, and reads as before.
    assert "## The gates" not in hc.note("2026-12-14", [], [], None, [], [])
    # The public comment counts only.
    said = hc.comment("2026-12-14", {"1": "categories"}, [], None, [], [], pooled)
    assert "### The gates (reporting only)" in said
    assert (
        "- The season guard (categories): 6 blocked and 6 let through judged; the difference's 95% interval excludes zero."
        in said
    )
    assert "- Lost claims (categories): 0 lost and 0 won judged; too few to judge." in said
    assert "−8.00" not in said and all(limit in said for limit in gt.LIMITS)


def put_more(data_dir, day: str, extra: list[dict], change: dict[str, dict] | None = None) -> None:
    path = data_dir / "autopilot" / "queue" / f"{day}.json"
    body = json.loads(path.read_text())
    body["entries"] = [{**e, **(change or {}).get(e["id"], {})} for e in body["entries"]] + extra
    path.write_text(json.dumps(body))


def test_the_scorecard_and_progress_carry_each_gates_blocked_and_let_through(placed_client):  # noqa: F811
    data = placed_client.data_dir
    # Tuesday: the floor held a free agent's add of 12; the swap of 11 for 12 cleared the floor
    # and the guard.
    floor = {"plan": 0.15, "applies": "plan", "below": None}
    # Sunday: the cap held a free agent's add of 22, and I filled a spot with 15 that day.
    put_more(
        data,
        "2026-10-26",
        [held("b0", "2026-10-26", 22, None, qa.OVER_CAP, availability="FA", decision=SUNDAY)],
    )
    put_more(
        data,
        "2026-10-27",
        [held("b1", "2026-10-27", 12, None, qa.BELOW_FLOOR, availability="FA", decision=TUESDAY)],
        {"q2": {"floor": floor, "season_costly": False}},
    )
    out = placed_client.get(f"/seasons/{PUBLIC}/scorecard").json()
    gates = out["gates"]
    rows = {(r["gate"], r["side"], r["entry"]): r for r in gates["rows"]}
    # As if added Tuesday 08:00 Eastern: their Wednesday game, valued on Tuesday's scorer.
    b1 = rows[("floor", "blocked", "b1")]
    assert (b1["value"], b1["judged"], b1["week"]) == (8.0, "week", 2)
    assert rows[("floor", "through", "q2")]["value"] == 22.0
    assert rows[("guard", "through", "q2")]["value"] == 22.0
    # The claims won are what the lost one is set against; the lost claim's player is not known.
    assert rows[("lost", "through", "q1")]["value"] == 18.0
    assert rows[("lost", "blocked", "q3")]["value"] is None
    assert gates["summary"]["floor"] == {
        "blocked": {"decisions": 1, "valued": 1, "value": 8.0, "filled_later": 0},
        "through": {"decisions": 1, "valued": 1, "value": 22.0, "filled_later": 0},
    }
    # 22's spot was filled by 15 within its span; 12's was not (15 came the day before).
    assert rows[("cap", "blocked", "b0")]["filled_later"] is True
    assert b1["filled_later"] is False and rows[("lost", "blocked", "q3")]["filled_later"] is None
    assert gates["summary"]["cap"]["blocked"]["filled_later"] == 1
    assert gates["lapsed"] == 1
    p = placed_client.get("/progress").json()["gates"]
    assert p["leagues"][PUBLIC] == gates["summary"]
    floor_pooled = p["pooled"]["categories"]["floor"]
    assert floor_pooled["too_few"] is True and floor_pooled["difference"]["mean"] == -14.0
