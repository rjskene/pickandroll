"""My pending trade offers as Yahoo's pages show them (#535, step 1 of the trades tracker #443).

Yahoo lists a pending offer only to its owner, in the Pending Transactions box of my own team
page, so every read is a page the extension posted from a signed-in browser. This module keeps
the read in ``season/trades.json``: the open offers, replaced whole by each read, and the log of
those that left. It is a file of its own, never a part of ``season/state.json``: the moves are
solved again whenever that file changes, and an offer changes nothing they read.

No name is kept but by the raw samples: an offer is its ``trid``, its direction, the other
team's id and, once its own page was read, the ids of the players I would give and get, with the
verdict on it (#536, ``season_verdicts``) and when the phone was told of it. Nothing here acts on
an offer (#537).
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from ..sources.yahoo.pages import FROM_ME, TO_ME

FILE = "trades.json"
#: The key the snapshot route answers with for a read of the offers.
KEY = "trades"
POINTS_REASON = "points league: trade offers are not read"
NO_READ_REASON = "no trade read yet"
#: An offer that left my team page without its page saying why.
LEFT = "left"
#: How long after an offer left its own page is still asked for, to see what Yahoo says of it.
LEFT_PAGE_FOR = timedelta(days=2)
#: The log rows the league's view carries, newest first.
LOG_SHOWN = 10

#: What an open offer keeps from one read to the next, when it has it: the players I would give
#: and get, the verdict, the one before it when that said something else, and the phone alert.
CARRIED = ("give", "get", "days_out", "verdict", "was", "alerted_at", "verdict_alerted_at")

#: One raw page of each kind, kept once under ``data/`` (never committed) for the parsers' test
#: fixtures: my team page and the offer's page by direction, and the page of an offer that left.
SAMPLES = "trade_samples"
_SECRET = re.compile(
    r"""((?:crumb|token|signature)[\w.-]*(?:"|'|&quot;)?\s*[=:]\s*(?:"|'|&quot;)?)[^"'&<>\s]+""",
    re.IGNORECASE,
)


def path_of(season_dir: Path) -> Path:
    return season_dir / FILE


def load(season_dir: Path) -> dict[str, Any]:
    """The league's trades file; an empty one when missing or not readable."""
    try:
        doc = json.loads(path_of(season_dir).read_text())
    except (OSError, ValueError):
        doc = None
    if not isinstance(doc, dict):
        doc = {}
    return {
        "read_at": doc.get("read_at"),
        "offers": list(doc.get("offers") or []),
        "log": list(doc.get("log") or []),
    }


def save(season_dir: Path, doc: Mapping[str, Any]) -> None:
    path = path_of(season_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(doc, separators=(",", ":")))
    tmp.replace(path)


def _when(at: Any) -> datetime | None:
    try:
        when = datetime.fromisoformat(str(at))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def other_team(text: str, teams: Iterable[tuple[int, str | None]], mine: int | None) -> int | None:
    """The team an offer's row names, by the longest of the league's team names in its words;
    None when none is there or two teams share the name."""
    low = " ".join(text.lower().split())
    hits = [
        (len(words), team_id)
        for team_id, name in teams
        if team_id != mine and (words := " ".join((name or "").lower().split())) and words in low
    ]
    if not hits:
        return None
    longest = max(n for n, _ in hits)
    best = [team_id for n, team_id in hits if n == longest]
    return best[0] if len(best) == 1 else None


def read_offers(
    doc: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    at: datetime,
    teams: Sequence[tuple[int, str | None]],
    mine: int | None,
) -> dict[str, Any]:
    """The file after a read of my team page at ``at``: ``rows`` (``pages.parse_pending_trades``)
    are the open offers, and an offer open before and not among them goes to the log as left. An
    offer is its ``trid`` and direction: one that comes back the other way round is new. A page
    older than the last read changes nothing."""
    before = _when(doc.get("read_at"))
    if before is not None and at < before:
        return dict(doc)
    stamp = at.isoformat()
    open_before = {(o["trid"], o["direction"]): o for o in doc.get("offers") or []}
    offers = []
    for row in rows:
        was = open_before.pop((row["trid"], row["direction"]), None) or {}
        offers.append(
            {
                "trid": row["trid"],
                "direction": row["direction"],
                "team_id": other_team(row["text"], teams, mine) or was.get("team_id"),
                "first_seen": was.get("first_seen") or stamp,
                "last_seen": stamp,
                "page_read_at": was.get("page_read_at"),
                **{k: was[k] for k in CARRIED if k in was},
            }
        )
    gone = [{**o, "left_at": stamp, "state": LEFT} for o in open_before.values()]
    return {"read_at": stamp, "offers": offers, "log": [*(doc.get("log") or []), *gone]}


def with_terms(
    offer: Mapping[str, Any],
    sides: Mapping[int, Sequence[int]] | None,
    mine: int | None,
    days_out: int | None = None,
) -> dict[str, Any]:
    """The offer with the players its page lists (``pages.parse_trade_page``) and, when the page
    says it, how many days after an acceptance the trade counts (``pages.parse_trade_day``). A page whose terms
    are not certain, that is not my team's or that names another team than the offer's row
    changes nothing: an offer's terms never change under its ``trid``, so those read before
    stand."""
    if sides is None or mine not in sides or len(sides) != 2:
        return dict(offer)
    [other] = [t for t in sides if t != mine]
    if offer.get("team_id") not in (None, other):
        return dict(offer)
    out = {**offer, "team_id": other, "give": list(sides[mine]), "get": list(sides[other])}
    return out if days_out is None else {**out, "days_out": days_out}


def read_page(
    doc: Mapping[str, Any],
    trid: int,
    at: datetime,
    sides: Mapping[int, Sequence[int]] | None = None,
    mine: int | None = None,
    days_out: int | None = None,
) -> tuple[dict[str, Any], str | None]:
    """The file after the offer's own page was read at ``at`` with the terms on it
    (:func:`with_terms`), and which offer it was: its direction while open, :data:`LEFT` for the
    newest one of that ``trid`` that left, None for one never seen on my team page."""
    stamp = at.isoformat()
    offers, log = [dict(o) for o in doc.get("offers") or []], [dict(r) for r in doc["log"]]
    out = {"read_at": doc.get("read_at"), "offers": offers, "log": log}
    for offer in offers:
        if offer["trid"] == trid:
            offer |= {**with_terms(offer, sides, mine, days_out), "page_read_at": stamp}
            return out, offer["direction"] or "unknown"
    for row in reversed(log):
        if row["trid"] == trid:
            row |= {**with_terms(row, sides, mine, days_out), "left_page_at": stamp}
            return out, LEFT
    return out, None


def open_offer(doc: Mapping[str, Any], trid: int) -> dict[str, Any] | None:
    """The open offer to me with that ``trid``."""
    rows = doc.get("offers") or []
    return next((o for o in rows if o["trid"] == trid and o["direction"] == TO_ME), None)


def _says(verdict: Mapping[str, Any] | None) -> tuple[Any, ...]:
    """What a verdict tells me to do: its kind and the counter's players."""
    counter = (verdict or {}).get("counter") or {}
    sides = (tuple(sorted(counter.get(k) or ())) for k in ("give", "get"))
    return ((verdict or {}).get("verdict"), *sides)


def with_verdict(
    doc: Mapping[str, Any], trid: int, verdict: Mapping[str, Any]
) -> dict[str, Any] | None:
    """The file with ``verdict`` on the open offer ``trid``, None when it is no longer open. A
    verdict it replaces that said something else is kept as ``was`` (the digest names both)."""
    out = {**doc, "offers": [dict(o) for o in doc.get("offers") or []]}
    offer = open_offer(out, trid)
    if offer is None:
        return None
    before = offer.get("verdict")
    if before and before.get("verdict") and _says(before) != _says(verdict):
        offer["was"] = {k: before.get(k) for k in ("verdict", "counter", "at")}
    offer["verdict"] = dict(verdict)
    return out


def alert_due(offer: Mapping[str, Any]) -> bool:
    """Whether the phone is still to be told of the offer (#536): once that it was not judged,
    then once its first verdict. A verdict that changes later is not told again."""
    if offer.get("verdict_alerted_at"):
        return False
    return bool((offer.get("verdict") or {}).get("verdict")) or not offer.get("alerted_at")


def alerted(offer: dict[str, Any], judged: bool, at: datetime) -> None:
    """Mark an alert sent on the offer, ``judged`` when it gave a verdict."""
    offer["alerted_at"] = offer.get("alerted_at") or at.isoformat()
    if judged:
        offer["verdict_alerted_at"] = offer.get("verdict_alerted_at") or at.isoformat()


def pages_due(doc: Mapping[str, Any], now: datetime) -> list[int]:
    """The offers whose own page a pass opens: every open one, and one that left in the last two
    days whose page was not read since."""
    open_ = [int(o["trid"]) for o in doc.get("offers") or []]
    left = [
        int(r["trid"])
        for r in doc.get("log") or []
        if not r.get("left_page_at")
        and (at := _when(r.get("left_at"))) is not None
        and now - at <= LEFT_PAGE_FOR
    ]
    return list(dict.fromkeys([*open_, *left]))


def view(doc: Mapping[str, Any], scoring: str | None, now: datetime) -> dict[str, Any]:
    """The offers as the league's view and the routine read them: when they were read, why not
    when they were not, the open ones, those that left (newest first) and the offers whose page
    is due."""
    if scoring == "points":
        return {"read_at": None, "reason": POINTS_REASON, "offers": [], "left": [], "due": []}
    return {
        "read_at": doc.get("read_at"),
        "reason": None if doc.get("read_at") else NO_READ_REASON,
        "offers": list(doc.get("offers") or []),
        "left": list(reversed(doc.get("log") or []))[:LOG_SHOWN],
        "due": pages_due(doc, now),
    }


def blank_secrets(html: str) -> str:
    """The page with every crumb's, token's and signature's value blanked."""
    return _SECRET.sub(r"\1", html)


def keep_sample(data_dir: Path, name: str, html: str) -> bool:
    """Keep ``html`` as the one raw sample ``name``, readable by the owner alone; False when
    there is one already."""
    path = data_dir / SAMPLES / f"{name}.html"
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.touch(mode=0o600)
    tmp.write_text(blank_secrets(html))
    tmp.replace(path)
    return True


def team_samples(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    """The sample names a team page with ``rows`` serves: one per direction it shows."""
    kinds = {r["direction"] or "unknown" for r in rows}
    return [f"{k}-team" for k in (TO_ME, FROM_ME, "unknown") if k in kinds]
