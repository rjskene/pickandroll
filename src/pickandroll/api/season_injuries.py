"""Who is out, and until when, from Basketball Monster's weekly export (#556): the newest
``bbm_week_this_*`` or ``bbm_week_next_*`` file on disk, whose injury column covers every player it
projects. Nothing is downloaded or read from a page for it.

Read by the return dates of the moves, the trades and the Week view
(``season_moves.return_dates``, #485) and by the breakout flag's opportunity signal
(``season_flags``, #95). Whether a player is in or out today stays Yahoo's status.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd

from ..sources.bbm.injuries import InjuryText, parse_injury
from . import season_week as sw

LOG = logging.getLogger(__name__)
WEEKLY = (sw.BBM_THIS_WEEK, sw.BBM_NEXT_WEEK)
#: The export's team abbreviations that differ from Yahoo's.
TO_YAHOO = {"NOR": "NOP", "PHO": "PHX"}


@dataclass(frozen=True)
class Listed:
    """A player the export has an injury text for."""

    #: The export's player id.
    key: str
    name: str
    team: str
    #: The export's positions, ``/`` between them.
    positions: str
    text: InjuryText
    #: The day back; past the season's last day for a player out for the season.
    returns: date | None


def weekly_path(data_dir: Path) -> Path | None:
    """The newest weekly export; None without one."""
    return sw._latest(data_dir, WEEKLY)


def read_at(path: Path) -> datetime:
    """When an export was pulled: its import's time, the file's."""
    return datetime.fromtimestamp(path.stat().st_mtime, UTC)


def season_over(day: date) -> date:
    """A day after the season ``day`` is in: the next 1 July, past any league's last week."""
    return date(day.year + (day.month >= 7), 7, 1)


def weekly_frame(data_dir: Path) -> tuple[Path, pd.DataFrame] | None:
    """The newest weekly export, normalized, its teams in Yahoo's abbreviations; None without one
    or when it does not read (logged): a bad file costs the dates, never the solve."""
    path = weekly_path(data_dir)
    if path is None:
        return None
    try:
        df = sw._frame(path)
        return path, df.assign(team=df["team"].replace(TO_YAHOO))
    except Exception:  # any reader's error is the same to the caller: no dates
        LOG.exception("the weekly export %s does not read: no return dates", path.name)
        return None


def listed(path: Path, df: pd.DataFrame) -> dict[str, Listed]:
    """Every player of the export with an injury text, by the id it gives."""
    if "injury" not in df:
        return {}
    over = season_over(read_at(path).astimezone(sw.NBA_TZ).date())
    out = {}
    for key, name, team, positions, raw in zip(
        df.index, df["player"], df["team"], df["positions"], df["injury"], strict=True
    ):
        text = parse_injury(raw)
        if text is not None:
            back = over if text.season_out else text.returns
            out[str(key)] = Listed(str(key), str(name), str(team), str(positions), text, back)
    return out
