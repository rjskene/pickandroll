"""The verdict kept beside each trade offered to me (#536): the table ``season.offers`` judges on,
built from the trade evaluator's league (``season_trades``) and the moves' problem, and the entry
``season/trades.json`` keeps.

An entry names what it was judged on (:func:`inputs_of`): the day, the projection exports, both
rosters, the offer's terms and the margins. One whose inputs changed is not served as a verdict;
the next pass judges the offer again. An offer whose players are not read, or a search its budget
ended, keeps the reason and no verdict.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Mapping
from datetime import date, datetime, timedelta
from typing import Any

from ..season import offers as of
from ..season import spread
from ..season import trades as tr
from . import season_moves, season_trades
from .season_offers import TO_ME

NO_TERMS = "the players in the offer are not read yet"
NO_SEASON = "the rest of the season cannot be valued"
#: A player in the offer left their team since: said in words, for the phone.
GONE = {
    "yours": "a player in it is no longer on your roster",
    "theirs": "a player in it is no longer on their roster",
}
#: The verdict's inputs changed since it was judged.
CHANGED = "a roster, the projections or the day changed since: the next pass judges it again"


def table(
    built: season_trades.TradeLeague, moves: season_moves.Built, knobs: Mapping[str, Any]
) -> of.Table:
    """What the league's offers are judged on. A player's season is his value from the day a
    trade agreed today takes effect, as the trade report has it (#151): one day for the offer and
    every counter, so they compare."""
    effective = built.counts_from
    season = {}
    for key in built.league.rates:
        player = built.players.get(key)
        row = season_trades.ros_player(moves, key, player, effective)
        if row is not None:
            season[key] = row["value"]
    if not season:
        raise of.NotJudged(NO_SEASON)
    margins = of.knobs_of(knobs)
    # With the line's error switched off there is no margin to take: the calibrated share stands.
    cv = spread.knobs_of(knobs)[spread.CV] or spread.DEFAULTS[spread.CV]
    return of.Table(
        league=built.league,
        seed=built.seed,
        me=built.me,
        effective=effective,
        season=season,
        cv=cv,
        margin=margins[of.MARGIN],
        their_loss=margins[of.THEIR_LOSS],
        pool=built.pool,
    )


def terms_of(offer: Mapping[str, Any]) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
    """The players I would give and get, None when the offer's page did not say."""
    give, get = offer.get("give"), offer.get("get")
    if give is None or get is None or not (give or get):
        return None
    return tuple(int(k) for k in give), tuple(int(k) for k in get)


def inputs_of(
    today: date,
    exports: Iterable[tuple[str, int]],
    rosters: Iterable[Iterable[tuple[int, str, str | None]]],
    offer: Mapping[str, Any],
    knobs: Mapping[str, Any],
) -> str:
    """A digest of what a verdict rests on: the day, the projection exports, the two rosters (each
    player with his slot and status), the offer's terms, its day and the two margins."""
    body = [
        today.isoformat(),
        sorted([n, t] for n, t in exports),
        [sorted([k, slot, status or ""] for k, slot, status in r) for r in rosters],
        [sorted(side) for side in terms_of(offer) or ((), ())],
        offer.get("days_out"),
        of.knobs_of(knobs),
    ]
    return hashlib.sha256(json.dumps(body).encode()).hexdigest()[:16]


def _weighed(w: of.Weighed) -> dict[str, Any]:
    t = w.trade

    def r(x: float | None) -> float | None:
        return None if x is None else round(x, 3)

    return {
        "give": list(t.give),
        "get": list(t.get),
        "effective": t.effective.isoformat(),
        "week": r(w.week),
        "three": r(w.three),
        "three_error": r(w.error),
        "season_up": w.season > of.EPS,
        "season": r(w.season),
        "their_three": r(w.their_three),
        "their_three_error": r(w.their_error),
        "my_drops": list(w.drops.get(t.mine, ())),
        "their_drops": list(w.drops.get(t.theirs, ())),
        "their_fill": w.their_fill,
    }


def entry(v: of.Verdict, inputs: str, at: datetime, seconds: float) -> dict[str, Any]:
    return {
        "verdict": v.kind,
        "reason": v.reason,
        "offer": _weighed(v.offer),
        "counter": None if v.counter is None else _weighed(v.counter),
        "tried": v.tried,
        "seconds": round(seconds, 1),
        "inputs": inputs,
        "at": at.isoformat(),
    }


def unjudged(reason: str, inputs: str, at: datetime) -> dict[str, Any]:
    return {"verdict": None, "reason": reason, "inputs": inputs, "at": at.isoformat()}


def offer_trade(
    built: season_trades.TradeLeague, offer: Mapping[str, Any], today: date
) -> tr.Trade:
    """The offer as a trade, checked against the rosters as read (``season_trades.proposal``). It
    counts from the day its own page gave, moved on when that was read on an earlier day, else
    from the day the league's review gives."""
    terms = terms_of(offer)
    if terms is None or offer.get("team_id") is None:
        raise of.NotJudged(NO_TERMS)
    out = offer.get("days_out")
    day = None if out is None else today + timedelta(days=int(out))
    try:
        trade, _ = season_trades.proposal(
            built, int(offer["team_id"]), list(terms[0]), list(terms[1]), day, today
        )
    except season_trades.Refused as exc:
        for team, players, whose in (
            (built.me, terms[0], "yours"),
            (int(offer["team_id"]), terms[1], "theirs"),
        ):
            if (r := built.league.teams.get(team)) is not None:
                on = {k for k, _ in r.active} | {k for k, _, _ in r.held}
                if not on.issuperset(players):
                    raise of.NotJudged(GONE[whose]) from exc
        raise of.NotJudged(exc.detail) from exc
    return trade


# --------------------------------------------------------------------------- what is said of it
def players_of(offer: Mapping[str, Any]) -> set[int]:
    """Every player an open offer's entry names, to show by name."""
    out = {*(offer.get("give") or ()), *(offer.get("get") or ())}
    for v in (offer.get(k) or {} for k in ("verdict", "last_verdict", "was")):
        for side in (v.get("offer") or {}, v.get("counter") or {}):
            for k in ("give", "get", "my_drops", "their_drops"):
                out |= set(side.get(k) or ())
            if side.get("their_fill") is not None:
                out.add(side["their_fill"])
    return {int(k) for k in out}


def _named(ids: Iterable[int], names: Mapping[int, str]) -> str:
    return " and ".join(names.get(int(k), f"player {k}") for k in ids) or "nobody"


def _kind(v: Mapping[str, Any]) -> str:
    return str(v.get("verdict") or "not judged")


def line(offer: Mapping[str, Any], names: Mapping[int, str]) -> str:
    """An offer to me and its verdict in one line for the public digest: the players and the
    verdict, with no team and no figure, since the figures come from the projections. A verdict
    whose inputs changed since still stands here until the next pass judges the offer again."""
    terms = terms_of(offer)
    if terms is None:
        said = "an offer whose players are not read"
    else:
        said = f"they offer {_named(terms[1], names)} for {_named(terms[0], names)}"
    was = offer.get("was")
    return f"{said}: {_kind(offer.get('last_verdict') or offer.get('verdict') or {})}" + (
        f"; earlier: {_kind(was)}" if was else ""
    )


def _changes(w: Mapping[str, Any]) -> str:
    """What a deal does to me: "you lose 0.10 categories over the next three weeks and the season
    gets worse"."""
    three = round(w["three"], 2)
    if three:
        weeks = f"you {'gain' if three > 0 else 'lose'} {abs(three):.2f} categories over the next"
        weeks += " three weeks"
    else:
        weeks = "the next three weeks stay even"
    up, season = w["season_up"], w["season"]
    said = "gets better" if up else "gets worse" if season < 0 else "stays the same"
    against = (three > 0 and season < 0) or (three < 0 and up)
    return f"{weeks} {'but' if against else 'and'} the season {said}"


def _dropping(w: Mapping[str, Any], names: Mapping[int, str]) -> str:
    return f", and drop {_named(w['my_drops'], names)}" if w.get("my_drops") else ""


def _answer(offer: Mapping[str, Any], names: Mapping[int, str]) -> str:
    """The verdict in plain sentences for the phone."""
    v = offer.get("verdict") or {}
    kind, w, c = v.get("verdict"), v.get("offer"), v.get("counter")
    if kind is None or not w:
        return f"Not judged: {v.get('reason') or 'no verdict yet'}."
    if kind == of.ACCEPT:
        return f"Accept{_dropping(w, names)}: {_changes(w)}."
    if kind == of.COUNTER and c:
        wanted = _named(c["get"], names)
        same = set(c["give"]) == set(w["give"])
        ask = f"Ask for {wanted}" if same else f"Offer {_named(c['give'], names)} for {wanted}"
        gains = f"The counter gains you {c['three']:.2f}."
        return f"{ask} instead{_dropping(c, names)}. As offered, {_changes(w)}. {gains}"
    return f"Reject: {_changes(w)}. No counter is good enough."


def alert(league: str, offer: Mapping[str, Any], names: Mapping[int, str]) -> dict[str, Any]:
    """The phone alert of a new offer, with no league or team name, and whether it gives a verdict
    (``judged``; ``season_offers.alert_due`` says when one is sent)."""
    terms = terms_of(offer)
    if terms is None:
        said = "They made an offer."
    else:
        said = f"They offer {_named(terms[1], names)} for your {_named(terms[0], names)}."
    return {
        "title": f"Trade offer in league {league}: {_kind(offer.get('verdict') or {})}",
        "text": f"{said} {_answer(offer, names)}",
        "judged": bool((offer.get("verdict") or {}).get("verdict")),
    }


def digest_lines(
    league: str, offers: Iterable[Mapping[str, Any]], names: Mapping[int, str], private: bool
) -> list[str]:
    """The public digest's lines for the open offers to me. The private league's say only that
    there is one: its players are not named there."""
    open_ = [o for o in offers if o.get("direction") == TO_ME]
    if private:
        n = len(open_)
        said = "1 trade offer" if n == 1 else f"{n} trade offers"
        return [f"- {league}: {said} open, judged in the app"] if n else []
    return [f"- {league}: {line(o, names)}" for o in open_]


def digest_section(lines: Iterable[str]) -> str:
    """The digest's trades section; nothing without a line."""
    rows = list(lines)
    return "\n".join(["", "### Trade offers", "", *rows]) + "\n" if rows else ""
