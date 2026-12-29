"""The injury text of a Basketball Monster export (its ``Inj`` column, ``injury`` once normalized),
read as data: the return dates of the season view (#485) and the breakout flag's opportunity
signal (#95) come from the weekly export's (#556).

The text is ``<status> - <injury> (<n>g) - <m/d/yyyy>``, the count and the date optional, or a
status alone.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from typing import Any

SEASON_OUT = "out for season"
#: The statuses of a player who is out. Every other one (Questionable, Probable, G-League, Has
#: Returned, ...) is not.
OUT = frozenset({"injured", "out", SEASON_OUT})
_SEP = " - "
_DATE = re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{4})$")
_GAMES = re.compile(r"\s*\((\d+)g\)$")


@dataclass(frozen=True)
class InjuryText:
    status: str
    #: What is hurt, as the export writes it; None for a status alone.
    injury: str | None = None
    #: The games the export expects them to miss.
    games: int | None = None
    #: The estimated return date; None without one, and always for :attr:`season_out`, whatever
    #: date the text has: they do not play again this season.
    returns: date | None = None

    @property
    def out(self) -> bool:
        return self.status.lower() in OUT

    @property
    def season_out(self) -> bool:
        return self.status.lower() == SEASON_OUT


def parse_injury(text: Any) -> InjuryText | None:
    """The injury text as data, None for an empty one. A text in another shape keeps its first
    part as the status and has no date; it never raises."""
    if not isinstance(text, str) or not text.strip():
        return None
    status, *rest = (p.strip() for p in text.strip().split(_SEP))
    returns = _date(rest[-1]) if rest else None
    if returns is not None:
        rest = rest[:-1]
    injury = _SEP.join(rest)
    count = _GAMES.search(injury)
    if count is not None:
        injury = injury[: count.start()]
    out = InjuryText(status, injury or None, int(count.group(1)) if count else None, returns)
    return InjuryText(out.status, out.injury, out.games) if out.season_out else out


def _date(text: str) -> date | None:
    found = _DATE.match(text)
    if found is None:
        return None
    month, day, year = map(int, found.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None
