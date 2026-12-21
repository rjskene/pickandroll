"""My own players' lift (#547, the user's ruling of 2026-12-21): a player of mine playing above the
projected minutes is valued on a line lifted toward them wherever a drop is weighed over the
season: the keep rule's value, a forced drop's, the season's line and an activation's worth.
Every league here is made up (``test_moves``'s, ``test_lift``'s and ``test_season``'s)."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import replace
from datetime import UTC, datetime

import pytest

from pickandroll.api import season_decisions as sd
from pickandroll.api import season_flags
from pickandroll.api import season_moves as sm
from pickandroll.season import flags as fl
from pickandroll.season import lift as lf
from pickandroll.season import moves as mv
from pickandroll.season import progress as pg

from .test_activation import BACK, league
from .test_lift import bump, lifted, minutes, thin_league
from .test_moves import rates
from .test_recent_blend import knob_file, moves
from .test_season import (  # noqa: F401
    LEAGUE,
    NOW,
    client,
    fixture_names,
    past_days_csv,
    projection_csv,
)
from .test_season_guard import POINTS, built_of, drop_clocks

AT = datetime(2026, 10, 26, 12, tzinfo=UTC)


def facts(projected: float, *recent: float, games: tuple[int, int] = (4, 4)) -> dict:
    return dict(minutes(projected, *recent, games=games).facts)


# --------------------------------------------------------------------------- the factor
def test_the_factor_is_the_adds_own_formula_and_windows():
    line = rates(1.0)
    # Projected 20, lately 30 over the 7 days: at 0.75, 27.5 minutes, as a flagged add's.
    up = lf.holds({1: facts(20.0, 30.0, 18.0, games=(2, 4))}, {1: line}, {})
    assert up[1].factor == pytest.approx(1.375)
    flagged = fl.Flag("add", 1.6, {"minutes": minutes(20.0, 30.0, 18.0, games=(2, 4))})
    assert up[1].factor == lf.factor_of(flagged, lf.DEFAULTS)
    # Stat by stat: the percentages are unchanged.
    assert up[1].rates == {k: pytest.approx(v * 1.375) for k, v in line.items()}
    # One game in 7 days: the 14-day window; the knob weighs the gain.
    one = {1: facts(20.0, 30.0, 24.0, games=(1, 4))}
    assert lf.holds(one, {1: line}, {})[1].factor == pytest.approx(1.15)
    assert lf.holds(one, {1: line}, {lf.HOLD: 1})[1].factor == pytest.approx(1.2)


def test_minutes_at_or_under_the_projection_no_line_or_weight_zero_lift_nobody():
    line = {1: rates(1.0)}
    assert lf.holds({1: facts(30.0, 30.0)}, line, {}) == {}
    assert lf.holds({1: facts(30.0, 20.0)}, line, {}) == {}
    assert lf.holds({1: {}}, line, {}) == {}
    assert lf.holds({2: facts(20.0, 30.0)}, line, {}) == {}
    assert lf.holds({1: facts(20.0, 30.0)}, line, {lf.HOLD: 0}) == {}


# --------------------------------------------------------------------------- the four places
def held(p: mv.MoveProblem, key: int = 3, factor: float = 1.5) -> mv.MoveProblem:
    line = {k: v * factor for k, v in p.rates[key].items()}
    return replace(p, holds={key: lf.Hold(factor, line)})


def rated_of(table: dict, unblended: dict | None = None) -> sm.Rated:
    system = sm.sw.System(table, {}, frozenset())
    value = sm.wk.per_game_values(table, ("pts", "ast"))
    un = None if unblended is None else sm.wk.per_game_values(unblended, ("pts", "ast"))
    return sm.Rated(table, value, {}, {}, system, system, unblended, un)


def test_the_keep_rules_value_moves_for_the_lifted_player_alone():
    table = {k: {"pts": 5.0 + k, "ast": 1.0 + k % 3} for k in range(1, 9)}
    rated = rated_of(table)
    plain = sm.keep_inputs(rated, ("pts", "ast"), None, 6)
    holds = lf.holds({1: facts(20.0, 40.0)}, table, {})
    up = sm.keep_inputs(rated, ("pts", "ast"), None, 6, holds)
    assert up["season_value"][1] > plain["season_value"][1]
    assert {k: v for k, v in up["season_value"].items() if k != 1} == {
        k: v for k, v in plain["season_value"].items() if k != 1
    }
    assert (up["dead"], up["average"]) == (plain["dead"], plain["average"])
    # In a points league the points, times the factor; the pool's average as it was.
    points = {"pts": 1.0}
    flat, high = (sm.keep_inputs(rated, ("pts",), points, 6, h) for h in (None, holds))
    assert high["season_value"][1] == pytest.approx(flat["season_value"][1] * 1.75)
    assert high["average"] == flat["average"]


def test_a_forced_drops_value_is_the_lifted_one_on_the_line_before_the_blend():
    table = {k: {"pts": 5.0 + k, "ast": 1.0 + k % 3} for k in range(1, 9)}
    cold = {**table, 1: {"pts": 1.0, "ast": 0.1}}
    rated = rated_of(cold, table)
    holds = lf.holds({1: facts(20.0, 40.0)}, table, {})
    drops = sm.lifted_drops(rated, holds, ("pts", "ast"), None)
    assert rated.unblended_value is not None
    assert drops[1] > rated.unblended_value[1] > rated.value[1]
    assert {k: v for k, v in drops.items() if k != 1} == {
        k: v for k, v in rated.unblended_value.items() if k != 1
    }
    # The comeback then sends someone else: the lift chooses the drop.
    p = league()
    low = mv.comebacks(p, "week", ())[0].drop
    high = replace(p, drop_value={**p.value, low: 5.0})
    assert mv.comebacks(high, "week", ())[0].drop != low


def test_the_seasons_line_of_a_lifted_drop_is_the_lifted_one_and_the_weeks_are_not():
    p = replace(thin_league(), season_end=thin_league().horizons["three"][-1].days[-1])
    up = held(p)
    assert mv.season_line(up, 10, 3, 3) is up.holds[3].rates
    assert mv.season_line(up, 10, 3, 10) == p.rates[10]
    assert mv.season_line(up, 10, 2, 2) == p.rates[2]
    a, b = sm.ros_of(built_of(p), 10, 3), sm.ros_of(built_of(up), 10, 3)
    assert a is not None and b is not None and b["value"] < a["value"]
    assert sm.ros_of(built_of(up), 10, 2) == sm.ros_of(built_of(p), 10, 2)
    # A flagged add keeps its own lift beside it.
    both = held(lifted(p))
    assert mv.season_line(both, 10, 3, 10) is both.lifted[10].rates
    # The week and the three weeks play the lines as before.
    before, after = mv.Evaluator(p), mv.Evaluator(up)
    assert after.base == before.base
    for key in ("week", "three"):
        assert after.gain(key, [mv.Move(10, 3)]) == before.gain(key, [mv.Move(10, 3)])


def test_an_activations_worth_reads_the_lifted_line_when_it_is_worth_more():
    p = league()
    p = replace(p, season_end=p.horizons["three"][-1].days[-1])
    plain = sm.activation_worth(p, POINTS)
    up = sm.activation_worth(held(p), POINTS)
    low = sm.activation_worth(held(p, factor=0.5), POINTS)
    assert plain is not None and up is not None and low is not None
    assert up(BACK, 3) < plain(BACK, 3)
    assert up(BACK, 1) == plain(BACK, 1)
    # A hot week's blend above the lifted line stays.
    assert low(BACK, 3) == plain(BACK, 3)


# --------------------------------------------------------------------------- the record
def test_the_payload_and_the_log_carry_the_factor_and_nothing_with_nobody_lifted():
    p = replace(thin_league(), season_end=thin_league().horizons["three"][-1].days[-1])
    built = built_of(held(lifted(p), factor=1.02))
    built = replace(built, rule=mv.keep_rule(built.problem))
    out = sm._payload(built)
    (row,) = out["recommended"]["week"]["moves"]
    assert (row["add"], row["drop"], row["hold_lift"]) == (10, 3, 1.02)
    assert out["candidates"]["10"]["week"]["hold_lift"] == 1.02
    assert out["hold_lift"] == {"weight": 0.75, "players": {"3": 1.02}}
    kept = {r["player"]: r for r in out["keep_rule"]["players"]}
    assert kept[3]["hold_lift"] == 1.02 and "hold_lift" not in kept[1]
    e = sd.moves_entry(built, out, AT)
    assert e["sets"][0]["moves"][0]["hold_lift"] == 1.02 and e["hold_lift"] == out["hold_lift"]
    none = built_of(lifted(p))
    none = replace(none, rule=mv.keep_rule(none.problem))
    plain = sm._payload(none)
    assert "hold_lift" not in json.dumps(plain)
    assert "hold_lift" not in json.dumps(sd.moves_entry(none, plain, AT))


# --------------------------------------------------------------------------- the knob
def test_the_knob_file_takes_the_weight_within_its_bounds_and_nothing_steps_it():
    raw = {
        "in_force": {lf.HOLD: 0.5},
        "leagues": {"1": {lf.HOLD: 1.2}, "2": {lf.HOLD: -0.1}, "3": {lf.HOLD: "x"}},
    }
    knobs, problems = pg.knob_file(raw)
    assert problems == [
        "league 1: hold_lift_weight 1.2 is above its maximum 1",
        "league 2: hold_lift_weight -0.1 is below its minimum 0",
        "league 3: hold_lift_weight 'x' is not a number",
    ]
    assert lf.hold_weight(pg.in_force_for(knobs, "1")) == 0.5
    assert lf.hold_weight({}) == lf.hold_weight(None) == lf.HOLD_DEFAULT == 0.75
    assert lf.hold_weight({lf.HOLD: 0}) == 0.0
    assert lf.HOLD in pg.FILE_KNOBS and lf.HOLD in pg.READ_UNSTEPPED
    assert not {lf.HOLD} & {*pg.LIVE_KNOBS, *pg.DEFAULTS, *lf.KNOBS}


# --------------------------------------------------------------------------- the route
def surge(client, minutes_played: int) -> None:  # noqa: F811
    """A 7-day export of four games for a player of mine, projected at 30 minutes a game."""
    path = client.data_dir / "bbm_actual_7d_totals_20261021-1500.csv"
    past_days_csv(path, [("Kevin Durant", "HOU", "SF,PF", 4, minutes_played, 25.0)])
    t = NOW.timestamp()
    os.utime(path, (t, t))
    bump(client)


def test_my_players_minutes_reach_the_solve_and_weight_zero_is_the_solve_without_them(
    client,  # noqa: F811
    monkeypatch,
):
    projection_csv(client.data_dir / "bbm_projections_2026-10-21.csv", fixture_names())
    client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})
    surge(client, 160)
    on = moves(client)
    assert on["hold_lift"]["weight"] == 0.75
    ((key, factor),) = on["hold_lift"]["players"].items()
    assert factor == 1.25
    row = {r["player"]: r for r in on["keep_rule"]["players"]}[int(key)]
    assert row["hold_lift"] == 1.25
    knob_file(client, {lf.HOLD: 0})
    off = moves(client)
    # Weight 0 is the solve that never read my players' minutes.
    monkeypatch.setattr(season_flags, "roster_minutes", lambda *a, **k: {})
    bump(client)
    without = moves(client)
    assert json.dumps(off, sort_keys=True) == json.dumps(without, sort_keys=True)
    assert "hold_lift" not in json.dumps(off)
    before = {r["player"]: r["value"] for r in off["keep_rule"]["players"]}
    after = {r["player"]: r["value"] for r in on["keep_rule"]["players"]}
    assert {k for k in after if after[k] != before[k]} == {int(key)}


def test_minutes_that_match_the_projection_leave_the_solve_as_it_was(client):  # noqa: F811
    projection_csv(client.data_dir / "bbm_projections_2026-10-21.csv", fixture_names())
    client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})
    surge(client, 120)
    on = moves(client)
    knob_file(client, {lf.HOLD: 0})
    assert json.dumps(on, sort_keys=True) == json.dumps(moves(client), sort_keys=True)


def test_a_failed_read_logs_a_line_and_the_moves_solve_without_the_lift(
    client,  # noqa: F811
    monkeypatch,
    caplog,
):
    projection_csv(client.data_dir / "bbm_projections_2026-10-21.csv", fixture_names())
    client.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})

    def broken(*args, **kw):
        raise RuntimeError("no export")

    monkeypatch.setattr(season_flags, "roster_minutes", broken)
    surge(client, 160)
    with caplog.at_level(logging.WARNING, logger="uvicorn.error"):
        r = client.get(f"/seasons/{LEAGUE}/moves")
    assert r.status_code == 200 and "hold_lift" not in drop_clocks(r.json())
    assert any("solve without my players' lift: no export" in m for m in caplog.messages)
