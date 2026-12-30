"""The tip-off check's read and the private league's pickup (#560): what ``season_tipcheck`` plans
and words, done on the season service. One read of Yahoo's player pool, the same players in every
league, each league's lineup judged on it in memory, and, for the private league, one move
evaluated for tonight. The pool is kept for the pickup alone and never saved: nothing here
refreshes a league, solves its moves or writes its state."""

from __future__ import annotations

import logging
import time
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime, timedelta
from typing import TYPE_CHECKING, Any

from fastapi import HTTPException

from ..season import Season, split
from ..season import lineup as lu
from ..season import moves as mv
from ..season import weekly as wk
from ..season.state import lineup_key, roster_key
from ..sources import schedule as nba_schedule
from ..sources.yahoo import public
from . import leagues, season_autopilot, season_lineup, season_moves, season_obvious, season_private
from . import season_tipcheck as tc
from .season_moves import Built
from .seasons import SCHEDULE_DIR, load_parts, nba_today

if TYPE_CHECKING:
    from .seasons import SeasonService

LOG = logging.getLogger("uvicorn.error")
#: How long the pool read stays good for the pickup that follows it.
POOL_GOOD = timedelta(minutes=20)
#: The pickup's search: the best free agents by general value it prices, the moves it takes
#: through the checks, and its seconds.
PICKUP_ADDS = 40
PICKUP_CHECKED = 25
PICKUP_BUDGET_S = 45.0
CLOSED_LATE = "the week already counts from tomorrow, so no pickup is judged tonight"


def read_pool(service: SeasonService) -> tuple[datetime, list[dict[str, Any]], list[str]]:
    """Yahoo's player pool, read once in its turn: when, its players, and the names of the fields
    never seen before."""
    league = service._reference_league()
    if league is None:
        raise HTTPException(409, "no public league to read the player pool from")
    url = public.players_url(league)
    try:
        body = public.read_json(public.once(service.fetch_factory()), url)
    except public.RateLimited as exc:
        raise HTTPException(503, str(exc)) from exc
    except public.FetchError as exc:
        raise HTTPException(502, str(exc)) from exc
    players = public.players_from_v3(body)
    if not players:
        raise HTTPException(502, f"{url}: no player in the pool")
    rows = body["service"]["player_list"]
    return service.clock(), players, tc.new_fields(service.data_dir, rows)


def _mine(
    service: SeasonService, league: str, today: date
) -> tuple[Season, list[tc.Mine], datetime | None]:
    """My players in ``league`` as last read: their slot today, their status on the newest page
    of mine (:func:`season_lineup.page_statuses`), and when that was."""
    base, _ = service._base(league)
    parts = load_parts(service.data_dir, league)
    season = Season.from_parts(base, parts)
    team = season.settings.my_team_id
    if team is None or team not in season.rosters:
        return season, [], None
    pages = season_lineup.page_statuses(parts, team, today)
    reads = season_lineup.yahoo_reads(season, team, today)
    slots = {sp.player.yahoo_id: sp.slot for sp in reads[today][0]} if today in reads else {}
    mine = [
        tc.Mine(
            k := sp.player.yahoo_id,
            sp.player.name,
            sp.player.nba_team,
            slots.get(k, sp.slot),
            pages.get(k, sp.player.status),
        )
        for sp in season.rosters[team]
    ]
    times = [
        part.fetched_at
        for key, part in parts.items()
        if key == roster_key(team) or key == lineup_key(team, today)
    ]
    return season, mine, max(times, default=None)


def _teams(service: SeasonService, today: date) -> tuple[dict[str, str] | None, frozenset[str]]:
    """Today's tip-offs and the teams with a game today that has not begun, one whose tip-off
    nobody knows among them."""
    folder = service.data_dir / SCHEDULE_DIR
    tips = nba_schedule.load_tips(today, folder)
    begun = season_lineup.begun_teams(tips, service.clock())
    return tips, frozenset(nba_schedule.load_teams(today, folder) or ()) - begun


def read(service: SeasonService) -> dict[str, Any]:
    """One check (``POST /autopilot/tipcheck/read``): the pool read, my players' changes of status
    in every league it acts for, and what each asks for.

    ``leagues``: the public leagues whose lineup switch is live with a change, or left by the
    last check to look at again, each with ``open`` (its lineup has a step to set, or a cleared
    player to activate) and why not otherwise. ``private``: the private league's push, None when
    nothing is new. A league with no change is not even judged."""
    now = service.clock()
    today = nba_today(now)
    knobs = tc.settings(service.data_dir)
    if knobs["mode"] == tc.OFF:
        raise HTTPException(409, "the tip-off check is off (executor.json tipcheck.mode)")
    if season_autopilot.stopped(service.data_dir):
        raise HTTPException(409, "STOP is on (data/autopilot/STOP)")
    at, players, fields = read_pool(service)
    pool = {p["yahoo_id"]: p["status"] for p in players}
    service.tip_pool = (at, pool)
    tips, waiting = _teams(service, today)
    day = tc.read_day(service.data_dir, today)
    private = service.private_league()
    out: dict[str, Any] = {
        "date": today.isoformat(),
        "mode": knobs["mode"],
        "at": at.isoformat(),
        "players": len(pool),
        "fields_new": fields,
        "leagues": [],
        "private": None,
        "errors": {},
    }
    for league in sorted(leagues.leagues(service.data_dir)):
        try:
            if league == private:
                out["private"] = _private(service, league, today, pool, tips, waiting, day, at)
            elif leagues.lineup_mode(service.data_dir, league)["mode"] == "live":
                row = _public(service, league, today, pool, waiting, day, at)
                if row is not None:
                    out["leagues"].append(row)
        except Exception as exc:  # noqa: BLE001 - one league never stops the others
            LOG.warning("the tip-off check, league %s: %s: %s", league, type(exc).__name__, exc)
            out["errors"][league] = f"{type(exc).__name__}: {exc}"[:200]
    return out


def _public(
    service: SeasonService,
    league: str,
    today: date,
    pool: Mapping[int, str | None],
    waiting: frozenset[str],
    day: Mapping[str, Any],
    at: datetime,
) -> dict[str, Any] | None:
    _, mine, _ = _mine(service, league, today)
    found = tc.news(mine, pool, waiting)
    tc.log_changes(service.data_dir, today, league, found, at)
    again = league in day["retry"]
    if not found and not again:
        return None
    ids = {m.player for m in mine}
    s = service.lineup_steps(league, None, {k: v for k, v in pool.items() if k in ids})
    live = s.get("live") or {}
    todo = bool(s["steps"] or s["returns"])
    reason = None
    if not s["open"]:
        reason = s["reason"]
    elif not live.get("ok"):
        reason = f"live refused: {live.get('reason')}"
    elif not todo:
        reason = s["reason"] or "nothing to change"
    return {
        "league": league,
        "changes": found,
        "again": again,
        "open": reason is None,
        "reason": reason,
        "page": s["page"],
        "steps": [
            {k: x[k] for k in ("player", "from_slot", "to_slot", "with")} for x in s["steps"]
        ],
        "returns": [r["player"] for r in s["returns"]],
    }


def _private(
    service: SeasonService,
    league: str,
    today: date,
    pool: Mapping[int, str | None],
    tips: Mapping[str, str] | None,
    waiting: frozenset[str],
    day: Mapping[str, Any],
    at: datetime,
) -> dict[str, Any] | None:
    """The private league's push, or None: news of a starter out with a game to come, or of a
    player cleared whom the lineup would now start or an open spot take off the IL. News already
    sent is not sent again. ``pickup``: a starter is out and the bench does not make up the game."""
    season, mine, read_at = _mine(service, league, today)
    known = tc.told_since(mine, day["told"], read_at)
    found = tc.news(known, pool, waiting)
    tc.log_changes(service.data_dir, today, league, found, at)
    owed = {"league": league, "news": [], "title": None, "markdown": None, "pickup": True}
    if not found:
        return owed if day["pickup_owed"] else None
    ids = {m.player for m in mine}
    fresh = {k: v for k, v in pool.items() if k in ids}
    s, lineup = _steps(service, league, today, tips, fresh)
    before, _ = _steps(service, league, today, tips, None)
    starting = {m.player for m in mine if m.starting}
    steps, closed = list(s["steps"]), s["games"] is None
    if closed:
        fit = _late_fit(service, league, today, lineup, fresh, waiting, season)
        if fit is not None:
            steps = [{"player": fit[0], "from_slot": lu.BENCH, "to_slot": fit[1], "with": None}]
    started = {x["player"] for x in steps if x["to_slot"] != lu.BENCH}
    returns = [r for r in s["returns"] if r["player"] in {n["player"] for n in found}]
    back = started | {r["player"] for r in returns}
    outs = [n for n in found if n["out"] and n["player"] in starting]
    # One the user was told is out and who plays after all: news, whatever the last read shows.
    kept = {m.player for m, k in zip(mine, known, strict=True) if m.status != k.status}
    kept &= starting
    told = outs + [n for n in found if not n["out"] and n["player"] in back | kept]
    if not told:
        return owed if day["pickup_owed"] else None
    if closed:
        short = bool(outs) and not steps
    else:
        short = bool(outs) and s["games"]["after"] < (before["games"] or {"yahoo": 0})["yahoo"]
    names = {m.player: m.name for m in mine}
    title, text = tc.message(
        told,
        steps,
        returns,
        names,
        tips,
        read_at,
        at,
        kept - back,
    )
    if short and closed:
        text += f"No pickup: {CLOSED_LATE}.\n"
    text = _obvious(service, league, lineup, today, {n["player"] for n in told}) + text
    return {
        "league": league,
        "news": [{"player": n["player"], "out": n["out"]} for n in told],
        "title": title,
        "markdown": text,
        "pickup": (short and not closed) or bool(day["pickup_owed"]),
    }


def _obvious(
    service: SeasonService,
    league: str,
    lineup: dict[str, Any],
    today: date,
    told: Collection[int],
) -> str:
    """The obvious items that open the push (#565), on the lineup just judged: those the news
    (``told``) and the changes listed below it do not already cover."""
    if not season_obvious.warn_on(service.data_dir):
        return ""
    try:
        found, _ = service._obvious(league, lineup)
    except Exception as exc:  # noqa: BLE001 - the news still goes, and says what is missing
        LOG.warning("league %s: no obvious list: %s: %s", league, type(exc).__name__, exc)
        return "The roster check failed: look at your IL yourself.\n\n"
    lines = [
        season_obvious.line(x, lineup["players"], today)
        for x in found
        if x["kind"] in (season_obvious.CLEARED, season_obvious.IL) and x["player"] not in told
    ]
    return "\n".join(["Do first:", *lines, "", ""]) if lines else ""


def _steps(
    service: SeasonService,
    league: str,
    today: date,
    tips: Mapping[str, str] | None,
    statuses: Mapping[int, str | None] | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The private league's lineup judged on ``statuses`` and the steps to it, for the user to
    make: the executor's own list, which never runs there."""
    lineup = service.lineup(league, None, None, statuses)
    team = service._base(league)[0].my_team_id
    mode = {"mode": "dry_run", "private": False}
    folder = service.data_dir / SCHEDULE_DIR
    untimed = nba_schedule.without_tip(today, folder)
    s = season_autopilot.steps_payload(
        league, team, today, today, service.clock(), lineup, tips, mode, False, None, None, untimed
    )
    return s, lineup


def _late_fit(
    service: SeasonService,
    league: str,
    today: date,
    lineup: Mapping[str, Any],
    statuses: Mapping[int, str | None],
    waiting: frozenset[str],
    season: Season,
) -> tuple[int, str] | None:
    """The bench player for a day with no recommended lineup left (:func:`tc.bench_fit`)."""
    day = next((d for d in lineup["days"] if d["date"] == today.isoformat()), None)
    team = season.settings.my_team_id
    if day is None or day["yahoo"] is None or team is None:
        return None
    locked = {
        sp.player.yahoo_id for sp in season.rosters[team] if sp.player.nba_team not in waiting
    }
    gone = {k for k, status in statuses.items() if tc.is_out(status)}
    value = service._built(league, None).as_read.value
    return tc.bench_fit(day, lineup["slots"], lineup["players"], locked, gone, value)


# --------------------------------------------------------------------------- the pickup
def on_pool(
    built: Built, pool: Mapping[int, str | None], held: Mapping[int, bool] | None = None
) -> Built:
    """``built`` judged on the pool's statuses, in memory: my players' as the lineup lays them
    (:func:`season_lineup.on_page`), and each candidate's; one out is no candidate, and one
    cleared since loses the counts and the return date made for the status before. A player my
    newest page shows on the IL (``held``, :func:`season_lineup.page_held`) whom the roster still
    has active is not cleared by the pool: they play no game before they are activated (#563)."""
    mine = {k: v for k, v in pool.items() if not (held or {}).get(k) or tc.is_out(v)}
    roster = season_lineup.on_page(replace(built, real=None), mine, held).as_read
    week = roster.horizons["week"][0]
    games = dict(week.games) if week.games is not None else None
    returns = dict(roster.returns)
    candidates = []
    for k, player in roster.candidates:
        status = pool.get(k, player.status)
        if tc.is_out(status):
            continue
        if tc.is_out(player.status):
            returns.pop(k, None)
            if games is not None:
                games.pop(k, None)
        candidates.append((k, replace(player, status=status)))
    spans = (replace(week, games=games), *roster.horizons["week"][1:])
    problem = replace(
        roster,
        candidates=tuple(candidates),
        returns=returns,
        horizons={**roster.horizons, "week": spans},
    )
    return replace(built, problem=problem, real=None)


def one_move(built: Built, ev: mv.Evaluator, move: mv.Move) -> dict[str, Any]:
    """The solve's payload as if ``move`` alone were each horizon's set, for the checks a queued
    move passes (``season_private.checks``)."""
    p = built.problem
    row = {
        **season_moves._move(move, p),
        "marginal": {h: round(ev.gain(h, [move]), 3) for h in season_moves.HORIZONS},
    }
    rec = {
        "moves": [row],
        "held": [{"player": k, "slot": slot} for k, slot in mv.held_used(p, [move])],
        "comebacks": {
            h: season_moves.comebacks_rows(mv.comebacks(p, h, [move]))
            for h in season_moves.HORIZONS
        },
        "gain": row["marginal"],
        "season_guard": None,
        "reserve": None,
    }
    return {
        "recommended": dict.fromkeys(season_moves.HORIZONS, rec),
        "plan": None,
        "week_plans": None,
    }


def pickup(service: SeasonService, league: str) -> dict[str, Any]:
    """The private league's same-day pickup (``GET /seasons/{league}/tipcheck/pickup``): the free
    agent with a game still to come tonight who fits a starting slot nobody plays from, with the
    drop that goes with them, best on the queue's own score, the first to pass every check a
    queued move passes. ``{league, move, reason, title, markdown, seconds}``."""
    began = time.monotonic()
    if league != service.private_league():
        raise HTTPException(409, "the tip-off pickup is the private league's only")
    kept = service.tip_pool
    now = service.clock()
    if kept is None or now - kept[0] > POOL_GOOD:
        raise HTTPException(409, "no player pool read just now: run the check first")
    today = nba_today(now)
    tips, waiting = _teams(service, today)
    season = service.season(league)
    parts = load_parts(service.data_dir, league)
    held = season_lineup.page_held(parts, season.settings.my_team_id, today)
    built = on_pool(service._built(league, None), kept[1], held)
    p = built.problem
    move, reason = None, None
    if p.first_day > today:
        reason = CLOSED_LATE
    else:
        ids = {k for k, _ in (*p.roster, *p.held)}
        fresh = {k: v for k, v in kept[1].items() if k in ids}
        _, lineup = _steps(service, league, today, tips, fresh)
        day = next(d for d in lineup["days"] if d["date"] == today.isoformat())
        free = [x["slot"] for x in day["recommended"] or [] if x["player"] is None]
        move, reason = _best(service, league, built, season, free, waiting, began)
    names = {k: x.name for k, x in (*p.roster, *p.held, *p.candidates)}
    teams = {k: x.nba_team for k, x in (*p.roster, *p.held, *p.candidates)}
    title, text = tc.pickup_message(move, names, teams, tips, reason)
    return {
        "league": league,
        "date": today.isoformat(),
        "move": None if move is None else {"add": move["add"], "drop": move["drop"]},
        "reason": reason,
        "title": title,
        "markdown": text,
        "seconds": round(time.monotonic() - began, 1),
    }


def _best(
    service: SeasonService,
    league: str,
    built: Built,
    season: Season,
    free: Sequence[str],
    waiting: frozenset[str],
    began: float,
) -> tuple[dict[str, Any] | None, str | None]:
    p = built.problem
    if not free:
        return None, "no starting slot is open tonight"
    agents = {a.player.yahoo_id for a in season.available if a.availability == "FA"}

    def fits(k: int, positions: Sequence[str]) -> str | None:
        ready = k in agents and p.effective.get(k, p.first_day) <= p.first_day
        return next((s for s in free if wk.accepts(s, positions)), None) if ready else None

    slots = {
        k: slot
        for k, x in p.candidates
        if x.nba_team in waiting and (slot := fits(k, x.positions)) is not None
    }
    if not slots:
        return None, "no free agent with a game still to come fits an open slot"
    teams = {k: x.nba_team for k, x in (*p.roster, *p.held)}
    today = set(p.schedule.get(p.first_day, ()))
    # A player whose game began is locked until tomorrow: dropping them opens no spot tonight.
    drops = [
        d for d in mv.drop_options(p) if d is None or teams[d] in waiting or teams[d] not in today
    ]
    ev = mv.Evaluator(p)
    worth = season_moves.queue_value(built)
    base = worth(ev, [])
    ranked: list[tuple[float, mv.Move]] = []
    adds = sorted(slots, key=lambda k: (-p.value.get(k, 0.0), k))[:PICKUP_ADDS]
    for add in adds:
        if time.monotonic() - began > PICKUP_BUDGET_S:
            break
        for drop in drops:
            m = mv.Move(add, drop)
            if mv.feasible(p, (m,)) and (gain := worth(ev, [m]) - base) > mv.EPS:
                ranked.append((gain, m))
    ranked.sort(key=lambda x: (-x[0], x[1].add, x[1].drop or 0))
    unread = False
    for _, m in ranked[:PICKUP_CHECKED]:
        if time.monotonic() - began > PICKUP_BUDGET_S:
            break
        checks = service._private_checks(league, built, one_move(built, ev, m))
        if checks["status"] != season_private.CHECKED:
            return None, f"not checked ({checks['reason']})"
        if any(x["passes"] for x in checks["moves"]):
            parts = split.split(ev, [m])
            held = season_moves.held_by_add(p, [m]).get(m.add) if mv.needs_spot(p, m) else None
            return {
                "add": m.add,
                "drop": m.drop,
                "slot": slots[m.add],
                "held": held,
                "games": (split.started(ev, []), split.started(ev, [m])),
                "gain": tc.gain_words(parts.games, parts.per_game),
            }, None
        unread = unread or bool(checks["adds_unread"])
    return None, season_private.ADDS_NOT_READ if unread else season_private.NONE_CLEAR
