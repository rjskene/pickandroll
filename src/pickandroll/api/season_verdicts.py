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

NO_TERMS = "the players in the offer are not read yet"
NO_SEASON = "the rest of the season cannot be valued"
CLOSED = "trades are closed in this league"


def table(
    built: season_trades.TradeLeague, moves: season_moves.Built, knobs: Mapping[str, Any]
) -> of.Table:
    """What the league's offers are judged on. A player's season is his value from the day a
    trade agreed today takes effect, as the trade report has it (#151)."""
    effective = built.first_day + timedelta(days=built.review_days)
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
    rosters: Iterable[Iterable[tuple[int, str]]],
    offer: Mapping[str, Any],
    knobs: Mapping[str, Any],
) -> str:
    """A digest of what a verdict rests on: the day, the projection exports, the two rosters (each
    player with his slot), the offer's terms and the two margins."""
    body = [
        today.isoformat(),
        sorted([n, t] for n, t in exports),
        [sorted([k, s] for k, s in roster) for roster in rosters],
        [sorted(side) for side in terms_of(offer) or ((), ())],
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
    """The offer as a trade, checked against the rosters as read (``season_trades.proposal``)."""
    terms = terms_of(offer)
    if terms is None or offer.get("team_id") is None:
        raise of.NotJudged(NO_TERMS)
    try:
        trade, _ = season_trades.proposal(
            built, int(offer["team_id"]), list(terms[0]), list(terms[1]), None, today
        )
    except season_trades.Refused as exc:
        raise of.NotJudged(exc.detail) from exc
    return trade
