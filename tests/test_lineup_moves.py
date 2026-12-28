"""The Lineup view with moves made (#550, ``api.season_lineup_moves``): its totals are its cells',
a past day stays as it was, it starts no solve and writes nothing, and the lineup the executor
reads is untouched by it. The league is the season tests' made-up one."""

from __future__ import annotations

from dataclasses import replace
from datetime import timedelta

import pytest

from pickandroll.api import season_lineup_moves as slm
from pickandroll.api import season_moves
from pickandroll.api.seasons import base_settings, load_parts
from pickandroll.season import Season
from pickandroll.season import moves as mv
from tests.test_season import LEAGUE, NOW, TODAY, fixture_names, projection_csv, season_client

LINEUP = f"/seasons/{LEAGUE}/lineup"
WITH = f"{LINEUP}/moves"


@pytest.fixture
def client(tmp_path):
    with season_client(tmp_path) as c:
        projection_csv(c.data_dir / "bbm_projections_2026-10-21.csv", fixture_names())
        c.fake.every_day = True
        r = c.post(f"/seasons/{LEAGUE}/refresh", params={"wait": True})
        assert r.status_code == 202, r.text
        yield c


def files(client) -> dict[str, bytes]:
    return {str(f): f.read_bytes() for f in sorted(client.data_dir.rglob("*")) if f.is_file()}


def season_of(client) -> Season:
    base, _ = base_settings(client.data_dir, LEAGUE)
    return Season.from_parts(base, load_parts(client.data_dir, LEAGUE))


def some_move(client) -> mv.Move:
    p = client.app.state.seasons._built(LEAGUE, None).problem
    ev = mv.Evaluator(p)
    singles = [mv.Move(a, d) for a, _ in p.candidates for d, _ in p.roster]
    return max((m for m in singles if mv.feasible(p, [m])), key=lambda m: ev.gain("week", [m]))


def ask(client, m: mv.Move) -> dict:
    r = client.get(WITH, params={"add": m.add, "drop": m.drop})
    assert r.status_code == 200, r.text
    return r.json()


def checked(out: dict, o: dict) -> None:
    """The totals are the cells' and the players', and the parts the gain."""
    for d in o["days"]:
        if d["past"]:
            assert d["games"]["before"] == d["games"]["after"] and d["out"] == []
            continue
        assert d["date"] >= out["first"]
        filled = [c["player"] for c in d["cells"] if c["player"] is not None]
        assert len(set(filled)) == len(filled) == d["games"]["after"]
        assert [c["slot"] for c in d["cells"]] == out["slots"]
        fresh = sum(c["change"] in ("add", "start") for c in d["cells"])
        assert d["games"]["after"] - d["games"]["before"] == fresh - len(d["out"])
    games = o["games"]
    for k in ("before", "after"):
        assert games["rest"][k] == sum(d["games"][k] for d in o["days"] if not d["past"])
        assert games["week"][k] == games["played"] + games["rest"][k]
        assert games["scheduled"][k] >= games["week"][k]
    change = sum(x["after"]["started"] - x["before"]["started"] for x in o["players"])
    assert change == games["week"]["after"] - games["week"]["before"]
    s = o["split"]
    assert s["games"] + s["per_game"] == pytest.approx(s["gain"], abs=1e-9)


def test_one_moves_lineups_agree_with_their_cells_and_the_drawer(client):
    m = some_move(client)
    out = ask(client, m)
    (o,) = out["options"]
    assert o["sets"] == ["move"] and [(x["add"], x["drop"]) for x in o["moves"]] == [
        (m.add, m.drop)
    ]
    checked(out, o)
    drawer = client.get(f"/seasons/{LEAGUE}/moves/{m.add}", params={"drop": m.drop}).json()
    assert o["split"]["gain"] == drawer["horizons"]["week"]["gain"]
    # The added player is lit wherever the grid starts them, and the dropped one is gone.
    marks = {c["change"] for d in o["days"] for c in d["cells"] or [] if c["player"] == m.add}
    assert marks <= {"add"}
    assert all(c["player"] != m.drop for d in o["days"] if not d["past"] for c in d["cells"])


def test_days_already_played_stay_as_they_were_and_count_on_both_sides(client):
    m = some_move(client)
    out = ask(client, m)
    past = [d for d in out["options"][0]["days"] if d["past"]]
    assert [d["date"] for d in past] == ["2026-10-19", "2026-10-20"]
    default = {d["date"]: d for d in client.get(LINEUP).json()["days"]}
    for d in past:
        assert d["games"]["after"] == default[d["date"]]["games"]["yahoo"]
        assert all(c["change"] is None for c in d["cells"])
    assert out["options"][0]["games"]["played"] == sum(d["games"]["after"] for d in past)


def test_the_solves_sets_are_offered_and_no_solve_is_started(client):
    service = client.app.state.seasons
    assert client.get(WITH).json() == {"league": LEAGUE, "solved": False}
    assert service.moves_cache.latest((LEAGUE, "bbm", "moves")) is None
    solved = client.get(f"/seasons/{LEAGUE}/moves").json()
    out = client.get(WITH).json()
    assert out["solved"] and not out["stale"]
    named = {name: o for o in out["options"] for name in o["sets"]}
    for key in ("three", "week"):
        rows = solved["recommended"][key]["moves"]
        assert (key in named) == bool(rows)
        if rows:
            o = named[key]
            assert {x["add"] for x in o["moves"]} == {x["add"] for x in rows}
            if key == "week":
                assert o["split"]["gain"] == solved["recommended"]["week"]["gain"]["week"]
    assert out["options"], "the league has a recommended set"
    for o in out["options"]:
        checked(out, o)


def test_it_writes_nothing_and_leaves_the_default_lineup_as_it_was(client):
    client.get(f"/seasons/{LEAGUE}/moves")
    default = client.get(LINEUP).json()
    m = some_move(client)
    before = files(client)
    client.get(WITH)
    ask(client, m)
    assert files(client) == before
    assert client.get(LINEUP).json() == default
    # Nor does a view made fresh after it differ.
    client.app.state.seasons.moves_cache = season_moves.MovesCache()
    assert client.get(LINEUP).json() == default


def test_a_move_that_cannot_be_made_is_not_found(client):
    m = some_move(client)
    assert client.get(WITH, params={"add": 999999, "drop": m.drop}).status_code == 404
    assert client.get(WITH, params={"add": m.add, "drop": 999999}).status_code == 404


def test_a_pending_claim_counts_on_both_sides_and_its_drop_is_named(client):
    built = client.app.state.seasons._built(LEAGUE, None)
    claim = some_move(client)
    # The league has one available player: a second of the same line, for a move beside the claim.
    p, other = built.problem, 999
    twin = replace(dict(p.candidates)[claim.add], yahoo_id=other, name="P999")
    p = replace(
        p,
        candidates=(*p.candidates, (other, twin)),
        effective={**p.effective, other: TODAY},
        rates={**p.rates, other: p.rates[claim.add]},
        value={**p.value, other: p.value[claim.add]},
    )
    day = TODAY + timedelta(days=1)
    pending = mv.Pending(claim.add, dict(p.candidates)[claim.add], claim.drop, day)
    folded, _ = season_moves.fold(p, (pending,))
    waiting = replace(built, problem=folded, pending=(pending,), base=p, real=p)
    ev = mv.Evaluator(folded)
    singles = [mv.Move(a, d) for a, _ in folded.candidates for d, _ in folded.roster]
    m = max((m for m in singles if mv.feasible(folded, [m])), key=lambda m: ev.gain("week", [m]))
    out = slm.payload(waiting, season_of(client), TODAY, [(["move"], (m,))])
    (o,) = out["options"]
    checked(out, o)
    assert out["pending"] == [{"add": claim.add, "drop": claim.drop, "from": day.isoformat()}]
    assert {str(claim.add), str(claim.drop)} <= set(out["players"])
    # The claim is no change of the move's: the added player is not marked, the drop starts nowhere.
    ahead = [c for d in o["days"] if not d["past"] for c in d["cells"]]
    assert all(c["player"] != claim.drop for c in ahead)
    assert all(c["change"] != "add" for c in ahead if c["player"] == claim.add)


def test_a_weekly_league_keeps_its_one_lineup(client):
    service = client.app.state.seasons
    m = some_move(client)
    built = service._built(LEAGUE, None)
    season = season_of(client)
    season = replace(season, settings=replace(season.settings, lineup_changes="weekly"))
    out = slm.payload(built, season, TODAY, [(["move"], (m,))])
    (o,) = out["options"]
    checked(out, o)


def test_a_day_later_the_first_day_is_past(client):
    service = client.app.state.seasons
    service.clock = lambda: NOW + timedelta(days=1)
    m = some_move(client)
    out = ask(client, m)
    assert out["first"] == (TODAY + timedelta(days=1)).isoformat()
    assert sum(d["past"] for d in out["options"][0]["days"]) == 3


# --------------------------------------------------------------------------- one day's cells
POS = {1: ("PG",), 2: ("PG", "SG"), 3: ("C",), 4: ("SG",)}


def test_a_player_who_can_keep_a_slot_is_not_marked():
    was = {1: "PG", 2: "SG", 3: "C"}
    out = slm.cells(was, {4: "SG", 2: "PG", 3: "C"}, ("PG", "SG", "C"), POS, {4})
    assert [(c["player"], c["change"]) for c in out] == [(2, "slot"), (4, "add"), (3, None)]
    # The same starters in other slots than before are put back where they were.
    out = slm.cells({2: "Util", 1: "PG"}, {1: "PG", 2: "SG"}, ("PG", "SG", "Util"), POS)
    assert [(c["player"], c["change"]) for c in out] == [(1, None), (None, None), (2, None)]


def test_a_bench_player_who_now_starts_is_marked_started():
    out = slm.cells({3: "C"}, {3: "C", 4: "SG"}, ("SG", "C"), POS, set())
    assert [(c["player"], c["change"]) for c in out] == [(4, "start"), (3, None)]
