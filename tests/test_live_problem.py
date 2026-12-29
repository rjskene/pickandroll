"""Every live path plays on a problem whose late returns are none (#556,
``MoveProblem.late_return_is_none``). The field is off by default, so the season simulator's own
build is not changed by it, and a live path without it would go unnoticed."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import pickandroll
from pickandroll.season import moves as mv

from .test_season import LEAGUE, strategy_league
from .test_trade_verdicts import client, judge, offered, trade_league  # noqa: F401

SRC = Path(pickandroll.__file__).parent


def test_only_the_live_build_makes_a_problem_and_it_sets_the_field():
    """A second builder outside the simulator would need the field too: this names it."""
    found = []
    for path in sorted(SRC.rglob("*.py")):
        if path.relative_to(SRC).parts[0] == "sim":
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "attr", getattr(node.func, "id", None))
            if name == "MoveProblem":
                on = {k.arg: getattr(k.value, "value", None) for k in node.keywords}
                found.append((str(path.relative_to(SRC)), on.get("late_return_is_none")))
    assert found == [("api/season_moves.py", True)]


@pytest.fixture
def made(monkeypatch) -> list[bool]:
    """The field of every problem made, a ``replace`` copy included: each goes through init."""
    out: list[bool] = []
    init = mv.MoveProblem.__init__

    def spy(self, *args, **kwargs):
        init(self, *args, **kwargs)
        out.append(self.late_return_is_none)

    monkeypatch.setattr(mv.MoveProblem, "__init__", spy)
    return out


def test_every_problem_the_live_routes_make_has_it_on(client, made):  # noqa: F811
    """The moves and its drawer, the Lineup view with the moves, the weights' search, and the
    copies each makes along the way."""
    strategy_league(client)
    url = f"/seasons/{LEAGUE}"
    m = client.get(f"{url}/moves").json()
    add = client.get(url).json()["available"][0]["player"]["yahoo_id"]
    assert made and m["candidates"]
    for path in ("moves/" + str(add), "lineup/moves", "lineup/steps", "trades"):
        r = client.get(f"{url}/{path}")
        assert r.status_code == 200, (path, r.text)
    before = len(made)
    r = client.post(f"{url}/strategy", params={"wait": True})
    assert r.status_code < 300, r.text
    assert len(made) > before  # the search made its own copies
    built = client.app.state.seasons._built(LEAGUE, None)
    assert all(made), f"{made.count(False)} of {len(made)} problems without it"
    for problem in (built.problem, built.real, built.unpicked):
        assert problem is None or problem.late_return_is_none


def test_an_offers_verdict_is_judged_on_problems_with_it_on(client, made):  # noqa: F811
    ids = trade_league(client)
    offered(client, [ids["Paul Reed"]], [ids["Cooper Flagg"]])
    assert judge(client)["judged"] == [3]
    assert made and all(made)
