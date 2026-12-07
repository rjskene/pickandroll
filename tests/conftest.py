from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

FINE_POSITIONS = ("PG", "SG", "SF", "PF", "C")

DATA = Path(__file__).resolve().parents[1] / "data"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
#: An anonymised 12-team order with ten traded picks (shared with the extension's tests).
TRADED = json.loads((FIXTURES / "traded_picks_12.json").read_text())


def traded_owners(
    num_teams: int = TRADED["num_teams"],
    rounds: int = TRADED["rounds"],
    trades: dict | None = None,
) -> list[int]:
    """The draft position on each overall pick: the snake with ``trades`` (overall -> position,
    the fixture's when ``None``) moved."""
    from pickandroll.draft import pick_owner

    moved = {int(k): int(v) for k, v in (TRADED["trades"] if trades is None else trades).items()}
    return [moved.get(k, pick_owner(num_teams, k)[1]) for k in range(1, num_teams * rounds + 1)]


def synthetic_pool(n: int = 60, seed: int = 7) -> pd.DataFrame:
    """A plausible season-total projection table with positions spread over the five spots."""
    rng = np.random.default_rng(seed)
    games = rng.integers(55, 80, n).astype(float)
    minutes = rng.uniform(18, 36, n) * games
    fga = rng.uniform(6, 20, n) * games
    fg_pct = rng.uniform(0.40, 0.58, n)
    fta = rng.uniform(1, 9, n) * games
    ft_pct = rng.uniform(0.60, 0.92, n)
    rows = {
        "player": [f"Player {i}" for i in range(n)],
        "team": rng.choice(["BOS", "LAL", "DEN", "MIL", "OKC"], n),
        "positions": [
            "/".join(sorted(set(rng.choice(FINE_POSITIONS, rng.integers(1, 3)).tolist())))
            for _ in range(n)
        ],
        "games": games,
        "minutes": minutes,
        "pts": (fga * fg_pct * 2.1 + fta * ft_pct),
        "threes": rng.uniform(0.2, 3.5, n) * games,
        "reb": rng.uniform(2, 12, n) * games,
        "ast": rng.uniform(1, 9, n) * games,
        "stl": rng.uniform(0.3, 1.8, n) * games,
        "blk": rng.uniform(0.1, 2.2, n) * games,
        "tov": rng.uniform(0.8, 4.0, n) * games,
        "fgm": fga * fg_pct,
        "fga": fga,
        "ftm": fta * ft_pct,
        "fta": fta,
    }
    df = pd.DataFrame(rows, index=[f"p{i}" for i in range(n)])
    df.index.name = "player_id"
    return df


def pytest_sessionfinish(session, exitstatus) -> None:
    """Stop the process pools' workers at the end of the run, an interrupted one too (#241). A
    run killed outright leaves them to their orphan guard."""
    from pickandroll.optim.pool import shutdown_pool

    shutdown_pool(terminate=True)


@pytest.fixture
def pool() -> pd.DataFrame:
    return synthetic_pool()


@pytest.fixture
def traded() -> list[int]:
    return traded_owners()


@pytest.fixture
def bbm_totals_path() -> Path:
    path = DATA / "bbm_sample_ros_totals.xls"
    if not path.exists():
        pytest.skip("no Basketball Monster sample export in data/")
    return path


@pytest.fixture
def bbm_pergame_path() -> Path:
    path = DATA / "bbm_sample_week_pergame.xls"
    if not path.exists():
        pytest.skip("no Basketball Monster sample export in data/")
    return path


@pytest.fixture
def big_pool() -> pd.DataFrame:
    """Enough players for a 12-team, 13-round draft (traded-pick tests)."""
    return synthetic_pool(220, seed=3)


@pytest.fixture
def stop_solves(monkeypatch):
    """A function that makes every later solve stop as HiGHS does at its time limit with
    nothing found (#122): status Not Solved and every variable at zero, so the objective still
    reads a number."""
    import pulp

    def solve(self, solver=None, **kwargs):
        for var in self.variables():
            var.varValue = 0.0
        self.status = pulp.LpStatusNotSolved
        return self.status

    return lambda: monkeypatch.setattr(pulp.LpProblem, "solve", solve)


@pytest.fixture(autouse=True)
def _fills_first_off_unless_asked(request):
    """Fills first (#515) is on by default in the live knob read (``season.fills.RULED``). The
    tests written before it pin the public fixture league's solves and queues as they were, so
    they run with the default off; a test of the rule asks for it with the ``fills_first``
    marker, which keeps the ruled default. Its own patch, so a test's ``monkeypatch.undo()``
    leaves it in place."""
    if request.node.get_closest_marker("fills_first") is not None:
        yield
        return
    from pickandroll.season import fills

    with pytest.MonkeyPatch.context() as mp:
        mp.setitem(fills.DEFAULTS, fills.FILLS_FIRST, False)
        yield


def pytest_configure(config):
    config.addinivalue_line(
        "markers", "fills_first: run with fills first (#515) on by default, as the live read is"
    )
