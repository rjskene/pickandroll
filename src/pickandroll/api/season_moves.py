"""The season view's moves (docs/ADD_DROP.md phase 3, #94): the move problem built from a
league's season state, and the payloads of ``GET /seasons/{league}/moves`` and of the move
drawer.

Two horizons: the rest of this week against the named opponent, from the week so far, and the
three weeks after it against the field (the other teams, each on its projected roster). The
rates are the chosen system's: Basketball Monster's, or Yahoo's next seven days for the available
players (the only ones its players page lists) with Basketball Monster's line for everyone else. Every candidate's single moves are valued
exactly; the recommended set is a search (``season.moves``), priced by re-solves over the
candidates whose best single move gains most.

A player of mine listed O is held out past next Monday when ESPN's injury report gives a later
return date (#97): the day a held-slot move's deferred drop is charged from. Since #485 every
team's O and INJ players get ESPN's date, and a later week plays each opponent on a legal roster
(``season_week.project_team``).

The keep rule (#124, ``season.moves``) reads Basketball Monster's rest-of-season per-game line
for my players and the candidates under every system, scored by the league's scorer: Yahoo's
values are seven-day projections, the wrong horizon for a season comparison. The players it keeps
are no drop anywhere; the payload names them with their values and the best add's, and advises
each player with an absence on the IL.

The streaming plan (#136, ``season.stream``) turns the weakest spots over inside the week: a
dated sequence of adds and drops the payload shows beside the week's recommended set, and
recommends only when its week beats the set's by the planner's floor.

The week plans (#221 part 2, ``season.plans``) are a few dated sequences of at most four moves
over the rest of this week, each step with what it adds to the plan before it on both horizons
and the roster's own changes on their day (``week_plans``): plan 1 the week set unless a plan
beats it by the plan floor; ``queue`` names the plan the queue takes instead of the three weeks'
set, when one beats it there by the floor. Their search's seconds sit beside the solve's.

The season guard (#164, ``season.moves.season_guard``) holds every recommended set, its re-solves
and the plan to a rest of the season of zero or more, on the log's own figure for each move
(:func:`ros_of`). When the search without it finds a set that beats the guarded one on the
horizon and costs the season, the horizon names that set (``season_guard``): shown flagged, never
recommended.

A churn (#221, ``season.moves``) drops a held player for an add: its rows name the held drop and
his slot (``held_drop``) beside the held-slot move that gives the add an active spot (``held``),
and its basis is ``churn``. Ties on a horizon go to the season (the guard's own figure); each
recommended move says which horizon decided it (``decided_by``): the season when keeping its
drop re-solves to a set worth the same on the horizon.

The user's picks (#434, ``season.picks``) are made before any search, on the roster the pending
claims leave: each with the drop the user named or the one that costs least on the queue's score,
the keep rule kept and the season guard not applied. They are folded into the problem like
pending claims, so the sets are solved around them; the payload's ``picks`` (only with a pick in
force) lists the moves made, valued on the problem before them (:func:`picked`), and the picks
skipped with why.
"""

from __future__ import annotations

import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import pandas as pd

from ..season import Player, Season, fills
from ..season import autopilot as qa
from ..season import decisions as dl
from ..season import flags as fl
from ..season import lift as lf
from ..season import moves as mv
from ..season import picks as pk
from ..season import plans as pl
from ..season import pool as sp
from ..season import progress as pg
from ..season import recent as rc
from ..season import reserve as rs
from ..season import spread as spr
from ..season import stream as st
from ..season import weekly as wk
from ..sources.injuries import Listed
from ..sources.matching import match_players
from . import season_cantcut, season_flags, season_reads
from . import season_week as sw

#: The weeks the moves look at: this week and the three after it.
WEEKS_AHEAD = 4
#: The candidates the recommended set and its re-solves search: those whose best single move
#: gains most on the horizon.
POOL = 30
#: The adds the season guard admits that join that pool (#424): the best this many by their best
#: single move the guard admits, appended to the ``POOL`` without repeating one
#: (``season.pool.pool_for``, #430).
GUARD_POOL = 30
#: A move must add at least this many expected categories to be recommended.
MIN_GAIN = 0.01
#: The alternative adds the drawer lists for a drop.
ALTERNATIVE_ADDS = 8
#: How far a protected player's rest-of-season per-game value must exceed the best add's: the
#: keep rule's protection floor, a knob the hill-climb may set within its minimum
#: (docs/AUTOPILOT.md, section 6; ``season.progress.KNOB_MINIMUMS``).
PROTECTION_FLOOR = mv.PROTECTION_FLOOR
HORIZONS = ("week", "three")


@dataclass(frozen=True)
class Built:
    problem: mv.MoveProblem
    system: dict[str, Any]
    horizons: dict[str, dict[str, Any]]
    adds: dict[str, Any]
    #: Available players in the pool without a projection in the system (no move is valued).
    unprojected: int
    #: The matchup weeks after this one in the league's calendar (the strategy engine's, #110).
    weeks_left: int = 0
    #: The keep rule on my active players (#124).
    rule: mv.KeepRule | None = None
    #: The league's scorer as data (``weekly.scorer_of``), the keep rule's: the decision log
    #: values each recommended move with it and the scorecard the moves made (#126). None
    #: without Basketball Monster's lines.
    scorer: dict[str, Any] | None = None
    #: The knobs the solve ran with (#152; ``season.progress.in_force_for``), its system
    #: among them.
    knobs: dict[str, Any] = field(default_factory=lambda: dict(pg.DEFAULTS))
    #: The system the knob file had in force for the league, which a route naming another
    #: overrode for this solve (#152); the scorecard scores each week on it.
    file_system: str = pg.DEFAULTS["system"]
    #: A standard-waivers league's claim terms (#261): my waiver priority (None when not read)
    #: and the league's team count; None in a FAAB league. The odds take the rate at request
    #: time (``claim_of``).
    priority: tuple[int | None, int] | None = None
    #: Whether this week is a playoff week (``Season.first_playoff_week``): a week plan then leads
    #: on the matchup odds, not on its score (``season.plans.for_queue``).
    playoff: bool = False
    #: My claims placed and not yet processed (#360), folded into ``problem``
    #: (``moves.with_pending``): the moves are solved on the roster Yahoo's run will leave.
    pending: tuple[mv.Pending, ...] = ()
    #: Before the fold, keep inputs set and nobody kept: what the re-judge folds the other claims
    #: into (:func:`fold`); None when no claim is pending (``problem`` is then the same roster).
    base: mv.MoveProblem | None = None
    #: Yahoo's roster as read, the claims not made, its own keep rule's kept: the lineup and the
    #: views that show my roster (:attr:`as_read`); None when no claim is pending.
    real: mv.MoveProblem | None = None
    #: The user's picks made in the solve (#434, ``season.picks.forced``), folded into ``problem``
    #: like claims pending: the solver fills the adds left around them.
    picks: tuple[pk.Forced, ...] = ()
    #: The league's picks in force that the solve could not make, each with why.
    skipped_picks: tuple[pk.Skipped, ...] = ()
    #: The problem before the picks were made, what their moves are valued on; None without one.
    unpicked: mv.MoveProblem | None = None
    #: The add reserve and the re-cut rule on this solve (#436, ``season.reserve``); None when
    #: neither applies.
    reserve: rs.ReserveRule | None = None
    #: ESPN's return dates for every rostered player listed O or INJ (#485): a later week holds
    #: each team's dated players until then (``season_week.project_team``). ``problem.returns``
    #: holds mine.
    returns: Mapping[int, date] = field(default_factory=dict)
    #: The private league's plan ahead (#526, :func:`plan_ahead_of`): this matchup's adds are
    #: spent, so the moves take effect from the next matchup's first day (``from``); None when
    #: the solve plans from today, and always in a public league.
    plan_ahead: dict[str, str] | None = None

    @property
    def as_read(self) -> mv.MoveProblem:
        """The problem on Yahoo's roster as read (#360): the lineup can start only my players."""
        return self.real if self.real is not None else self.problem


@dataclass(frozen=True)
class Rated:
    """A system's rates and per-game values for the season's players."""

    rates: dict[int, wk.Rates]
    value: dict[int, float]
    info: dict[str, Any]
    players: dict[int, Player]
    #: Basketball Monster's line as read, before the recent-form blend: the keep rule's, the
    #: scorer's and the season guard's (#486).
    bbm: sw.System
    yahoo: sw.System
    #: The system's rates before the recent-form blend (#486): the breakout lift's line and every
    #: rest-of-season figure's; None when nothing was blended (``rates`` are then those).
    unblended: dict[int, wk.Rates] | None = None
    #: The per-game values on ``unblended`` (#486): a forced drop's; None when nothing blended.
    unblended_value: dict[int, float] | None = None


def blend_rates(
    bbm: Mapping[int, wk.Rates], yahoo: Mapping[int, wk.Rates], weight: float
) -> dict[int, dict[str, float]]:
    """Each player Yahoo projects at ``weight`` Yahoo's and the rest Basketball Monster's, stat
    by stat (Yahoo's alone for a player Basketball Monster has no line for)."""
    out = {}
    for k, y in yahoo.items():
        b = bbm.get(k)
        if b is None:
            out[k] = dict(y)
            continue
        stats = set(b) | set(y)
        out[k] = {
            st_: (1 - weight) * float(b.get(st_, 0.0)) + weight * float(y.get(st_, 0.0))
            for st_ in stats
        }
    return out


def recent_lines(
    data_dir: Path, players: Mapping[int, Player], today: date
) -> tuple[dict[int, dict[int, rc.Recent]], dict[str, Any]]:
    """Each player's recent line (#486): the games and the per-game line of the newest 7-day and
    14-day actual exports (``season_flags.PAST_DAYS``), by window; and what was read. An export
    pulled more than ``season_flags.PAST_DAYS_MAX_AGE`` before ``today`` is stale: not read. One
    that cannot be read is left out with the reason (``unreadable``), never failing the solve."""
    windows: dict[int, dict[int, rc.Recent]] = {}
    info: dict[str, Any] = {}
    for days in rc.WINDOWS:
        path = sw._latest(data_dir, (season_flags.PAST_DAYS[days],))
        if path is None:
            info[f"{days}d"] = None
            continue
        as_of = datetime.fromtimestamp(path.stat().st_mtime, UTC)
        info[f"{days}d"] = {"file": path.name, "as_of": as_of.isoformat()}
        if today - as_of.date() > season_flags.PAST_DAYS_MAX_AGE:
            info[f"{days}d"]["stale"] = True
            continue
        try:
            df = sw._frame(path, season_flags._past_frame)
            lines: dict[int, rc.Recent] = {}
            for yid, pid in sw._match(path, df, players, data_dir).items():
                row = df.loc[pid]
                line = sw._per_game(row)
                if line is not None:
                    lines[yid] = (float(row.get("games") or 0.0), line)
        except Exception as e:  # noqa: BLE001 - a bad export blends nothing, the solve goes on
            info[f"{days}d"]["unreadable"] = str(e)
            continue
        windows[days] = lines
    return windows, info


def played_bbm(
    bbm: sw.System,
    data_dir: Path,
    players: Mapping[int, Player],
    knobs: Mapping[str, Any] | None,
    today: date | None,
) -> tuple[sw.System, dict[str, Any] | None]:
    """Basketball Monster's line blended toward recent form (#486, ``season.recent``) under the
    league's ``knobs``, and what the blend read; ``bbm`` itself and None when the blend is off
    (``rate_shrink`` 0, or no ``today``). With every export stale or missing nothing is blended,
    and the info says why."""
    k = rc.knobs_of(knobs)
    if today is None or k[rc.SHRINK] <= 0 or not bbm.rates:
        return bbm, None
    windows, read = recent_lines(data_dir, players, today)
    rates, used = rc.blend(bbm.rates, windows, k[rc.SHRINK], k[rc.GAMES])
    info: dict[str, Any] = {**k, "windows": read, "players": len(used), "status": "blended"}
    if not windows:
        stale = [f"{w['file']} ({w['as_of'][:10]})" for w in read.values() if w and w.get("stale")]
        bad = [w["file"] for w in read.values() if w and "unreadable" in w]
        why = []
        if stale:
            why.append(f"export stale ({', '.join(stale)})")
        if bad:
            why.append(f"export unreadable ({', '.join(bad)})")
        info["status"] = f"no blend: {'; '.join(why)}" if why else "no blend: no export"
    elif not used:
        info["status"] = "no blend: no player in the exports"
    if not used:
        return bbm, info
    return sw.System(rates, bbm.info, bbm.zero), info


def system_rates(
    season: Season,
    data_dir: Path,
    system: str,
    blend: float | None = None,
    knobs: Mapping[str, Any] | None = None,
    today: date | None = None,
) -> Rated:
    """The rates of ``system``: Basketball Monster's; Yahoo's next seven days for the
    available players with Basketball Monster's line for everyone else; or the ``blend`` of the
    two (#152), Yahoo's share ``blend`` for each player Yahoo projects. Each per-game value is
    the system's own table valued once (#500), on one scale for every player.

    With ``knobs`` and ``today``, Basketball Monster's line is first blended toward each player's
    recent form (#486, :func:`played_bbm`); Yahoo's seven-day line is near-term already and stays
    as read. ``Rated.bbm`` keeps the line as read, and ``Rated.unblended`` the system's rates
    before the blend."""
    s = season.settings
    players = sw.season_players(season)
    read = sw.bbm_system(data_dir, players)
    yahoo = sw.yahoo_system(season)
    points = dict(s.points) if s.scoring == "points" and s.points else None
    cats = tuple(s.cats)
    bbm, recent = played_bbm(read, data_dir, players, knobs, today)
    rates, value, info = _system(system, blend, bbm, yahoo, cats, points)
    unblended = unblended_value = None
    if bbm is not read:
        unblended, unblended_value, _ = _system(system, blend, read, yahoo, cats, points)
    if recent is not None:
        info = {**info, "recent": recent}
    return Rated(rates, value, info, players, read, yahoo, unblended, unblended_value)


def _system(
    system: str,
    blend: float | None,
    bbm: sw.System,
    yahoo: sw.System,
    cats: tuple[str, ...],
    points: dict[str, float] | None,
) -> tuple[dict[int, wk.Rates], dict[int, float], dict[str, Any]]:
    """:func:`system_rates`' rates, values and info on Basketball Monster's line ``bbm``.

    ``yahoo`` and ``blend`` value their own mixed table once (#500): Yahoo's table lists the
    available players only, so a scorer fitted on it alone would score them on the waiver wire's
    scale and mark every one up against the rostered players. One table puts every player on
    the scale of the league's best, as ``bbm`` does."""
    if system == "blend":
        w = pg.BLEND if blend is None else float(blend)
        rates = {**bbm.rates, **blend_rates(bbm.rates, yahoo.rates, w)}
        value = wk.per_game_values(rates, cats, points)
        info = {
            **yahoo.info,
            "label": f"Blend: Yahoo {w:.0%}, Basketball Monster {1 - w:.0%}",
            "blend": w,
            "file": bbm.info.get("file"),
            "fallback": "Basketball Monster for rostered players and anyone Yahoo does not project",
        }
    elif system == "yahoo":
        rates = {**bbm.rates, **yahoo.rates}
        value = wk.per_game_values(rates, cats, points)
        # Yahoo's view of the players page lists the available players only: my roster, the
        # opponents and anyone it does not project keep Basketball Monster's line.
        info = {
            **yahoo.info,
            "fallback": "Basketball Monster for rostered players and anyone Yahoo does not project",
        }
    else:
        rates = dict(bbm.rates)
        value = wk.per_game_values(bbm.rates, cats, points)
        info = dict(bbm.info)
    return rates, value, info


def espn_returns(data_dir: Path, members: list[mv.Member]) -> dict[int, date]:
    """ESPN's return dates for ``members`` listed O or INJ (``weekly.DATED``, #485), matched by
    name and team."""
    out_ = [(k, p) for k, p in members if p.status in wk.DATED]
    path = season_flags.injuries_path(data_dir)
    if not out_ or not path.exists():
        return {}
    body = season_flags._read(path) or {}
    listed = [Listed.from_dict(d) for d in body.get("players") or []]
    dated = [x for x in listed if x.returns is not None]
    if not dated:
        return {}
    espn = pd.DataFrame(
        {"name": [x.name for x in dated], "team": [x.team for x in dated]},
        index=[x.key for x in dated],
    )
    espn = espn[~espn.index.duplicated()]
    mine = pd.DataFrame(
        {"player": [p.name for _, p in out_], "team": [p.nba_team for _, p in out_]},
        index=[k for k, _ in out_],
    )
    found = match_players(espn, mine).mapping
    returns = {x.key: x.returns for x in dated}
    return {int(k): returns[key] for key, k in found.items()}


def add_limits(
    season: Season, team: int, ahead: list[sw.Span], today: date, data_dir: Path | None = None
) -> tuple[mv.AddsUsed, tuple[mv.AddLimit, ...]]:
    """The adds ``team`` made this week and each week's add limit, this week's net of them: the
    newest transactions read joined by the league's stored reads under ``data_dir`` (#383)."""
    limit = season.settings.max_weekly_adds
    this = ahead[0].week
    older = (
        season_reads.older_reads(data_dir, season.settings.league, this.start)
        if data_dir is not None
        else ()
    )
    used = mv.adds_used(season.transactions, team, this.start, this.end, today, older)
    limits = tuple(
        mv.AddLimit(
            sp.week.start,
            sp.week.end,
            None if limit is None else (max(0, limit - used.count) if i == 0 else limit),
        )
        for i, sp in enumerate(ahead)
    )
    return used, limits


#: Why the private league plans from the next matchup (#526).
ADDS_SPENT = "adds spent"


def plan_ahead_of(ahead: list[sw.Span], limits: Sequence[mv.AddLimit]) -> date | None:
    """The next matchup's first day when the moves must wait for it (#526, the user's ruling of
    2026-12-09): this matchup still has days but its adds are spent (read, and none left), and a
    next matchup is in the spans; None otherwise."""
    if len(ahead) < 2 or not ahead[0].days or not limits:
        return None
    left = limits[0].adds
    if left is None or left > 0:
        return None
    return ahead[1].week.start


def build(
    season: Season,
    today: date,
    data_dir: Path,
    system: str,
    knobs: Mapping[str, Any] | None = None,
    open_claims: Iterable[Mapping[str, Any]] = (),
    picks: Sequence[pk.Pick] = (),
    flags: Mapping[int, fl.Flag] | None = None,
    typical: float | None = None,
    plan_ahead: bool = False,
    minutes: Mapping[int, Mapping[str, Any]] | None = None,
) -> Built | None:
    """The move problem for my team, or None when the season lacks my team or its weeks; the
    solve runs on ``system`` with ``knobs``, the league's knobs as ``api.season_knobs`` reads
    them (the code's defaults when None), and Yahoo's can't-cut list as the executor last read
    it (``api.season_cantcut``, #220). ``open_claims`` are the queue's entries of the league in its
    open days: those still pending on this read (:func:`pending_claims`) are made in the problem
    (#360), the lineup and the views keeping Yahoo's roster as read (``Built.real``). ``picks``
    are the user's picks in force in the league (#434): those the solve can make are made on that
    roster first, each with the drop the user named or the one that costs least on the queue's
    score (``season.picks.forced``), and the solve fills the adds left around them. ``flags``
    are the league's breakout flags (#435, ``api.season_flags``): a flagged candidate's move that
    drops one of my marginal players or nobody plays that player on a line lifted by the flag
    (``season.lift``, the lift's knobs in ``knobs`` else the code's first guesses). ``typical``
    is the fortnight's typical recommended gain (``autopilot.typical_gain``), the add reserve's
    and the re-cut rule's price unless the knobs set one (#436, ``season.reserve``); the plan
    floor when None. ``plan_ahead`` (the private league's, #526): when this matchup's adds are
    spent the moves are planned from the next matchup's first day (:func:`plan_ahead_of`), each
    candidate's effective day the later of his own and that day, this matchup's limit kept at
    zero and the next matchup's adds counted in full. ``minutes`` are my players' minutes facts
    (#547, ``season_flags.roster_minutes``): one playing above the projected minutes is valued on
    a line lifted toward them wherever a drop is weighed over the season (``season.lift.holds``)."""
    s = season.settings
    mine = s.my_team_id
    if mine is None or not season.calendar or mine not in season.rosters:
        return None
    file_system = (knobs or {}).get("system") or pg.DEFAULTS["system"]
    knobs = {**pg.DEFAULTS, **(knobs or {}), "system": system}
    if system == "blend" and knobs["blend"] is None:
        knobs["blend"] = pg.BLEND
    points = dict(s.points) if s.scoring == "points" and s.points else None
    cats = tuple(s.cats)
    rated = system_rates(season, data_dir, system, knobs["blend"], knobs, today)
    rates, value, info, yahoo = rated.rates, rated.value, rated.info, rated.yahoo
    # The week's spread for the line's error and missed games (#487): every team week takes it.
    noise = spr.noise_of(knobs)
    if noise is not None:
        info = {**info, "spread": spr.record(noise)}
    players = rated.players
    matchup, read_at = sw.matchup_read(season, mine)
    since = sw.first_day(read_at, today) if matchup is not None else today
    ahead = sw.spans(season, today, data_dir, WEEKS_AHEAD, players, since)
    # This week with no days left (a Sunday read once its games began, #209) stays the week
    # horizon, an empty one no move changes; every move takes effect in the weeks after it.
    over = bool(ahead) and not ahead[0].days
    if not ahead or (over and len(ahead) < 2):
        return None
    slots = wk.starting_slots(s.roster)
    slot_count = Counter(s.roster)
    active_spots = wk.active_spots(s.roster)
    # Every team's return dates, read once (#485): mine go on the problem, all on the Built.
    returns = espn_returns(
        data_dir,
        [(sp.player.yahoo_id, sp.player) for spots in season.rosters.values() for sp in spots],
    )

    def project(team: int, i: int) -> wk.TeamWeek:
        members = [(sp.player.yahoo_id, sp.player) for sp in season.rosters.get(team, ())]
        return sw.project_team(
            members,
            rates,
            ahead[i].days,
            i == 0,
            season.schedule,
            slots,
            value,
            active_spots,
            games=ahead[i].games,
            points=points,
            no_games=yahoo.zero,
            returns=returns,
            noise=noise,
            today=since,
        )

    other = matchup.opponent_of(mine) if matchup is not None else None
    week_span = mv.WeekSpan(
        tuple(ahead[0].days),
        True,
        (project(other, 0),) if other is not None else (),
        sw.so_far(matchup, mine, points is not None),
        (sw.so_far(matchup, other, points is not None),) if other is not None else (),
        ahead[0].games,
    )
    field_teams = [t for t in season.rosters if t != mine]
    later = tuple(
        mv.WeekSpan(
            tuple(ahead[i].days),
            False,
            tuple(project(t, i) for t in field_teams),
            games=ahead[i].games,
        )
        for i in range(1, len(ahead))
    )
    spots = [sp for sp in season.rosters[mine]]
    roster = tuple((sp.player.yahoo_id, sp.player) for sp in spots if sp.slot not in mv.HELD)
    held = tuple((sp.player.yahoo_id, sp.player) for sp in spots if sp.slot in mv.HELD)
    held_slots = {sp.player.yahoo_id: sp.slot for sp in spots if sp.slot in mv.HELD}
    # A held player whose status cleared is activated on the first day: his slot is open.
    taken = Counter(
        sp.slot
        for sp in spots
        if sp.slot in mv.HELD and not mv.is_cleared(sp.player.status, sp.slot)
    )
    held_open = {k: slot_count.get(k, 0) - taken.get(k, 0) for k in mv.HELD}
    on_roster = {k for k, _ in roster} | {k for k, _ in held}
    pool = [a for a in season.available if a.player.yahoo_id not in on_roster]
    candidates = tuple((a.player.yahoo_id, a.player) for a in pool if a.player.yahoo_id in rates)
    effective = {
        a.player.yahoo_id: max(since, a.clears) if a.availability == "W" and a.clears else since
        for a in pool
        if a.player.yahoo_id in rates
    }
    limit = s.max_weekly_adds
    this = ahead[0].week
    # The adds are counted from the first week a move can take effect in: the next one when
    # this week is over (a claim placed on Sunday clears on Monday, #209).
    used, limits = add_limits(season, mine, ahead[1:] if over else ahead, today, data_dir)
    # The private league with this matchup's adds spent plans from the next one (#526): every
    # move takes effect on its first day or later, counted on its adds; this matchup keeps its
    # zero, so no move can be dated in it.
    ahead_from = plan_ahead_of(ahead, limits) if plan_ahead and not over else None
    if ahead_from is not None:
        effective = {k: max(d, ahead_from) for k, d in effective.items()}
    claims = frozenset(
        a.player.yahoo_id for a in pool if a.player.yahoo_id in rates and a.availability == "W"
    )
    problem = mv.MoveProblem(
        roster=roster,
        held=held,
        spots=active_spots,
        held_open={k: n for k, n in held_open.items() if n > 0},
        candidates=candidates,
        effective=effective,
        first_day=since,
        rates=rates,
        schedule=season.schedule,
        slots=slots,
        value=value,
        cats=cats,
        points=points,
        no_games=yahoo.zero,
        horizons={"week": (week_span,), "three": later},
        limits=limits,
        returns={k: returns[k] for k in on_roster if k in returns},
        held_slots=held_slots,
        claims=claims,
        # A one-win league's moves rank on the matchup odds (#397).
        one_win=s.one_win,
        # The rest of the season on the line before the recent-form blend (#486).
        season_rates=rated.unblended,
        # A forced drop is a permanent cut: chosen on the values before the blend (#486).
        drop_value=rated.unblended_value,
        noise=noise,
    )
    # My own players' lift (#547), on the lines before the blend as the add's is.
    holds = lf.holds(
        {k: f for k, f in (minutes or {}).items() if k in on_roster},
        rated.unblended if rated.unblended is not None else rates,
        knobs,
    )
    if holds:
        problem = replace(problem, holds=holds, drop_value=lifted_drops(rated, holds, cats, points))
    names = {t.team_id: t.name for t in season.teams}
    horizons = {
        "week": {
            "label": (
                f"week {this.number} has no days left"
                if over
                # Planning from the next matchup (#526): no move changes this one.
                else f"week {this.number}: no adds left"
                if ahead_from is not None
                else f"rest of week {this.number}"
                + (f" against {names.get(other, f'team {other}')}" if other is not None else "")
            ),
            "weeks": [this.number],
            "from": None if over else since.isoformat(),
            "opponent": other,
        },
        "three": {
            "label": f"weeks {ahead[1].week.number}-{ahead[-1].week.number} against the field"
            if len(ahead) > 1
            else "no later weeks",
            "weeks": [sp.week.number for sp in ahead[1:]],
            "from": ahead[1].week.start.isoformat() if len(ahead) > 1 else None,
            "opponent": None,
        },
    }
    adds = {
        "limit": limit,
        "used": used.count,
        "complete": used.complete,
        "left": limits[0].adds,
        "weeks": [
            {"start": lim.start.isoformat(), "end": lim.end.isoformat(), "adds": lim.adds}
            for lim in limits
        ],
    }
    unprojected = sum(1 for a in pool if a.player.yahoo_id not in rates)
    weeks_left = sum(1 for w in season.calendar.weeks if w.number > this.number)
    problem = replace(
        problem,
        **keep_inputs(rated, cats, points, s.num_teams * problem.spots, holds),
        season_end=max(w.end for w in season.calendar.weeks),
        floor=float(knobs["protection_floor"]),
        plan_floor=float(knobs["plan_floor_points" if points else "plan_floor_cats"]),
        daily_cap=int(knobs["daily_cap"]),
        # Fills first (#515): on unless the league's knobs turn it off (the private league's
        # are, ``Seasons._built``).
        fills_first=fills.on(knobs),
        stash_threshold=stash_threshold(knobs),
        cantcut=season_cantcut.load(data_dir, s.league),
    )
    pending = pending_claims(
        on_roster,
        {a.player.yahoo_id: a for a in pool if a.player.yahoo_id in rates},
        open_claims,
    )
    base = problem
    problem, rule = fold(base, pending)
    playoff = (opens := season.first_playoff_week) is not None and this.number >= opens
    made: list[pk.Forced] = []
    skipped: list[pk.Skipped] = []
    unpicked = None
    if picks:
        weight = 0.0 if playoff else float(knobs.get("three_weight", pl.THREE_WEIGHT))
        made, skipped = pk.forced(problem, picks, plan_value(weight, playoff))
        if made:
            unpicked = problem
            problem = pk.fold(problem, made)
            rule = mv.keep_rule(problem)
            problem = replace(problem, kept=rule.kept | problem.pending)
    real = replace(base, kept=mv.keep_rule(base).kept) if pending or made else None
    # The breakout lift (#435), on the roster the claims and the picks leave.
    # Its line is the system's before the recent-form blend (#486): the lift moves toward the
    # recent minutes itself.
    lifts = lf.lifts(
        flags or {},
        rated.unblended if rated.unblended is not None else problem.rates,
        (c for c, _ in problem.candidates),
        knobs,
    )
    if lifts:
        marginal = mv.marginal_of(problem, int(lf.knobs_of(knobs)[lf.MARGINAL]))
        problem = replace(problem, lifted=lifts, marginal=marginal)
    # The add reserve and the re-cut rule (#436), on the same roster.
    plan = float(knobs["plan_floor_points" if points else "plan_floor_cats"])
    days = int(rs.knobs_of(knobs)[rs.RECUT_DAYS])
    recent = rs.added_within(
        (
            (t.player.yahoo_id, mv.when_date(t.when, today))
            for t in season.transactions
            if t.kind == "add" and t.team_id == mine
        ),
        today,
        days,
    )
    levels = {k: f.level for k, f in (flags or {}).items()}
    reserve = rs.rule_of(
        problem,
        today,
        knobs,
        plan if typical is None else typical,
        levels,
        recent,
        s.max_weekly_adds,
    )
    pool = max(1, s.num_teams * problem.spots)
    scorer = wk.scorer_of(rated.bbm.rates, cats, points, pool) if rated.bbm.rates else None
    # Today's activations, a first choice on the three weeks before any search (#360): the solve
    # chooses again on the queue's own score once it knows the plan (:func:`solve`).
    first = mv.choose_activation(problem, three_value, activation_worth(problem, scorer))
    if first:
        problem = replace(problem, activation=first)
        real = replace(real, activation=first) if real is not None else None
    # A standard-waivers league's claims go by waiver priority, not a bid (#261).
    me = next((t for t in season.teams if t.team_id == mine), None)
    priority = (me.waiver_priority if me else None, s.num_teams) if s.uses_faab is False else None
    return Built(
        problem,
        {"key": system, **info},
        horizons,
        adds,
        unprojected,
        weeks_left,
        rule,
        scorer,
        knobs,
        file_system,
        priority,
        playoff,
        pending,
        base if pending else None,
        real,
        tuple(made),
        tuple(skipped),
        unpicked,
        reserve,
        returns,
        None if ahead_from is None else {"from": ahead_from.isoformat(), "reason": ADDS_SPENT},
    )


def pending_claims(
    mine: Iterable[int], pool: Mapping[int, Any], claims: Iterable[Mapping[str, Any]]
) -> tuple[mv.Pending, ...]:
    """My placed waiver claims still pending on this read (#360): ``claims`` are the queue's
    entries, each counted once by its add. A claim is settled, so not pending, when the read says
    Yahoo's run passed it: its add is on my roster (it landed: never counted twice), its drop is
    off it (Yahoo voids the claim), or its add is no longer on waivers in the pool (lost to
    another team, or a free agent again after it failed). ``mine`` is my roster, held slots
    included; ``pool`` the league's available players by id. Its clear day is the entry's, else
    the pool's. A churn whose held drop landed is an open-spot claim (#411,
    ``autopilot.claim_drop``): Yahoo holds it with no drop, so its H off my roster settles nothing."""
    mine = set(mine)
    out: dict[int, mv.Pending] = {}
    for c in claims:
        if c.get("outcome") != qa.CLAIMED or c.get("resolved") or c.get("add") is None:
            continue
        add, drop = int(c["add"]), qa.claim_drop(c)
        a = pool.get(add)
        if add in mine or (drop is not None and drop not in mine) or a is None:
            continue
        if a.availability != "W" or add in out:
            continue
        day = date.fromisoformat(c["from"]) if c.get("from") else a.clears
        if day is None:
            continue
        out[add] = mv.Pending(add, a.player, drop, day)
    return tuple(out.values())


def fold(base: mv.MoveProblem, pending: Sequence[mv.Pending]) -> tuple[mv.MoveProblem, mv.KeepRule]:
    """``base`` with ``pending`` made (``moves.with_pending``) and the keep rule read on that
    roster: a claim's add is kept too, since no move may drop him before Yahoo's run."""
    p = mv.with_pending(base, pending)
    rule = mv.keep_rule(p)
    return replace(p, kept=rule.kept | p.pending), rule


def stash_threshold(knobs: Mapping[str, Any]) -> float | None:
    """The stash threshold in force (#373): the knob file's number, None when it sets none (the
    engine as before the reader)."""
    value = knobs.get("stash_threshold")
    return None if value is None else float(value)


def lifted_drops(
    rated: Rated,
    holds: Mapping[int, lf.Hold],
    cats: tuple[str, ...],
    points: dict[str, float] | None,
) -> dict[int, float]:
    """The values a forced drop is chosen on (#486) with my lifted players' on their lifted lines
    (#547), each scored against the table as it stands, so that nobody else's value moves."""
    table = rated.unblended if rated.unblended is not None else rated.rates
    plain = rated.unblended_value if rated.unblended_value is not None else rated.value
    score = wk.line_value(table, cats, points)
    return {**plain, **{k: score(h.rates) for k, h in holds.items()}}


def keep_inputs(
    rated: Rated,
    cats: tuple[str, ...],
    points: dict[str, float] | None,
    pool: int,
    holds: Mapping[int, lf.Hold] | None = None,
) -> dict[str, Any]:
    """The keep rule's values whatever the system: Basketball Monster's per-game line under the
    league's scorer, a dead spot's (an empty line) under the same scorer, and the pool's
    average, all over ``pool``, the players the league rosters (its teams times their active
    spots): the z-scores' pool, whose average is zero, or in a points league the best ``pool``'s
    mean. A lifted player of mine (``holds``, #547) is valued on the line times his factor under
    that same scorer; nobody else's value, nor the average, moves."""
    bbm = rated.bbm.rates
    if not bbm:
        return {"season_value": {}, "dead": 0.0, "average": 0.0}
    pool = max(1, pool)
    values = wk.per_game_values(bbm, cats, points, pool)
    score = wk.line_value(bbm, cats, points, pool)
    dead = score({})
    average = 0.0
    if points:
        best = sorted(values.values(), reverse=True)[:pool]
        average = sum(best) / len(best)
    for k, h in (holds or {}).items():
        if k in bbm:
            values[k] = score({stat: v * h.factor for stat, v in bbm[k].items()})
    return {"season_value": values, "dead": dead, "average": average}


# --------------------------------------------------------------------------- the payloads
def _move(m: mv.Move, problem: mv.MoveProblem) -> dict[str, Any]:
    return {"add": m.add, "drop": m.drop, **_day(m, problem), **lift_of(problem, m)}


def lift_of(problem: mv.MoveProblem, m: mv.Move) -> dict[str, Any]:
    """A lifted move's ``lift`` (#435): the factor on its add's line, the flag's level and its
    signals' scores; nothing for a move not lifted (``moves.is_lifted``). Beside it ``hold_lift``
    (#547), the factor on the season's line of a drop of mine who is lifted."""
    out: dict[str, Any] = {}
    if mv.is_lifted(problem, m.add, m.drop):
        out["lift"] = problem.lifted[m.add].to_dict()
    if m.drop is not None and m.drop in problem.holds:
        out["hold_lift"] = round(problem.holds[m.drop].factor, 3)
    return out


def holds_payload(built: Built) -> dict[str, Any] | None:
    """My own players' lift in force (#547): its weight and each lifted player's factor; None
    when nobody is lifted."""
    p = built.problem
    if not p.holds:
        return None
    return {
        "weight": lf.hold_weight(built.knobs),
        "players": {str(k): round(h.factor, 3) for k, h in sorted(p.holds.items())},
    }


def lift_payload(built: Built) -> dict[str, Any] | None:
    """The lift in force (#435): its knobs, my marginal players and each lifted candidate's
    lift; None when no candidate is lifted."""
    p = built.problem
    if not p.lifted:
        return None
    return {
        "knobs": lf.knobs_of(built.knobs),
        "marginal": sorted(p.marginal),
        "lifted": {str(k): x.to_dict() for k, x in sorted(p.lifted.items())},
    }


def _day(m: mv.Move, problem: mv.MoveProblem) -> dict[str, str]:
    return {"from": mv.day_of(problem, m).isoformat()}


def _r(x: float) -> float:
    return round(float(x), 3)


def ros_of(
    built: Built, add: int, drop: int | None, day: date | None = None
) -> dict[str, Any] | None:
    """A move's rest of the season (#151): the decision log's own figure for it
    (``decisions.move_projection``'s season horizon, #144), from its day to the calendar's last
    day, playoffs included, in the league's value units (category z or points, net of an empty
    line, over the games each plays), with those games and how many are extrapolated beyond the
    schedule read. The tables, the log and the scorecard so value a move alike; nothing ranks
    on it. None without the league's scorer or a season end; its value None when the add or
    the drop has no line."""
    proj = dl.move_projection(built.problem, built.scorer, add, drop, day)
    s = ((proj or {}).get("horizons") or {}).get(dl.SEASON)
    if s is None:
        return None
    return {
        "value": s["value"],
        "add_games": s["add_games"],
        "drop_games": s["drop_games"],
        "extrapolated": s["extrapolated_games"],
        "from": s["from"],
        "to": s["to"],
    }


def ros_move(built: Built, m: mv.Move) -> dict[str, Any] | None:
    """:func:`ros_of` for ``m`` from its day, the day the payload's row gives."""
    return ros_of(built, m.add, m.drop, mv.day_of(built.problem, m))


def ros_total(rows: list[dict[str, Any] | None]) -> dict[str, Any] | None:
    """A set's rest of the season: the sum of its moves' (each valued on its own, as the log
    values them; a set's moves have distinct adds and drops); None when one has no value."""
    values = [None if r is None else r["value"] for r in rows]
    if any(v is None for v in values):
        return None
    return {"value": round(float(sum(v for v in values if v is not None)), 4)}


def guard_ros(built: Built) -> Callable[[mv.Move], float | None] | None:
    """Each move's rest of the season for the season guard (#164): :func:`ros_move`'s value,
    cached by add, drop and day; None without the league's scorer or a season end, when there is
    nothing to guard on."""
    p = built.problem
    if built.scorer is None or p.season_end is None:
        return None
    seen: dict[tuple[int, int | None, date], float | None] = {}

    def ros(m: mv.Move) -> float | None:
        k = (m.add, m.drop, mv.day_of(p, m))
        if k not in seen:
            r = ros_of(built, *k)
            seen[k] = None if r is None else r["value"]
        return seen[k]

    return ros


def season_of(ros: Callable[[mv.Move], float | None] | None) -> mv.Season | None:
    """The searches' tie-break (#221: ties go to the season): a set's rest of the season by the
    guard's own figure (``moves.season_total``); None without it."""
    if ros is None:
        return None
    return lambda moves: mv.season_total(ros, moves)[0]


def decided_by(pm: mv.PricedMove, key: str, season: mv.Season | None) -> str:
    """The horizon that decided a recommended move (#221): the season when keeping its drop
    re-solves to a set worth the same on ``key`` (the tie the season broke), else ``key``."""
    tied = pm.price_keep is not None and abs(pm.price_keep) <= mv.EPS
    return dl.SEASON if season is not None and tied else key


class Watched:
    """A guard that counts the sets it refused: a solve it never refused is the unguarded
    one's."""

    def __init__(self, allowed: mv.Allowed) -> None:
        self.allowed, self.refused = allowed, 0

    def __call__(self, moves: Sequence[mv.Move]) -> bool:
        ok = self.allowed(moves)
        self.refused += not ok
        return ok


def held_back(
    built: Built,
    ev: mv.Valued,
    key: str,
    moves: Sequence[mv.Move],
    ros: Callable[[mv.Move], float | None] | None,
    free: Sequence[mv.Move] | None,
    source: str = "moves",
    set_key: str | None = None,
) -> dict[str, Any] | None:
    """The season guard on horizon ``key``'s guarded set ``moves`` (#164): ``held_back`` when
    ``free``, the set the engine recommends without the guard, beats it on the horizon and its
    rest of the season is below zero. Then that set's moves, each with what it adds to the set, its rest of
    the season and the decision log's season-costly flag (judged as the log judges the set's,
    ``source`` and ``set_key``); its gain and its rest of the season (``partial`` when a move
    without a line counted as zero); and what the guarded set forgoes on each horizon and saves
    over the season. None without the guard; not held back without a ``free`` set (the guard
    refused nothing, so the solve was the unguarded one)."""
    if ros is None:
        return None
    if free is None:
        return {"held_back": False}
    total, partial = mv.season_total(ros, free)
    if total >= -mv.EPS or ev.value(key, free) <= ev.value(key, moves) + mv.EPS:
        return {"held_back": False}
    p = ev.problem
    mine, mine_partial = mv.season_total(ros, moves)
    by_add = held_by_add(p, list(free))
    horizons = list(ev.base)
    rows = []
    for m in free:
        rest = [x for x in free if x != m]
        proj = dl.move_projection(p, built.scorer, m.add, m.drop, mv.day_of(p, m))
        judged = dl.judging_horizon(source, set_key or key, proj)
        rows.append(
            {
                **_move(m, p),
                "held": by_add.get(m.add),
                "marginal": {h: _r(ev.value(h, free) - ev.value(h, rest)) for h in horizons},
                "ros": ros_move(built, m),
                "season_costly": dl.season_costly(proj, judged),
            }
        )
    gain = {h: ev.gain(h, free) for h in horizons}
    return {
        "held_back": True,
        "moves": rows,
        "gain": {h: _r(v) for h, v in gain.items()},
        "ros": {"value": round(total, 4), "partial": partial},
        "forgone": {h: _r(gain[h] - ev.gain(h, moves)) for h in horizons},
        "saved": {"value": round(mine - total, 4), "partial": partial or mine_partial},
    }


def comebacks_rows(cs: list[mv.Comeback] | tuple[mv.Comeback, ...]) -> list[dict[str, Any]]:
    return [
        {"player": c.player, "slot": c.slot, "from": c.day.isoformat(), "drop": c.drop} for c in cs
    ]


def cleared_payload(problem: mv.MoveProblem) -> list[dict[str, Any]]:
    """My held players whose status cleared, each with the slot, his status and the active
    player his activation drops on the first day (maybe himself): Yahoo refuses every add until
    he is activated (#124)."""
    players = dict(problem.held)
    sends = {c.player: c.drop for c in mv.comebacks(problem, "week", ())}
    return [
        {
            "player": k,
            "slot": slot,
            "status": players[k].status,
            "from": problem.first_day.isoformat(),
            "drop": sends.get(k),
        }
        for k, slot in mv.cleared(problem)
    ]


def pending_payload(built: Built) -> list[dict[str, Any]]:
    """My claims pending that the solve counted made (#360): each add, his drop and the day he
    joins the roster."""
    return [{"add": c.add, "drop": c.drop, "from": c.day.isoformat()} for c in built.pending]


def room_payload(problem: mv.MoveProblem) -> dict[str, Any]:
    """The room an add without a drop has (#187, ``moves.room``): the open active spots, each
    held kind's open slots (a full one at zero) and my active players whose status fits one,
    so the web says which case applies without inferring it."""
    r = mv.room(problem)
    return {
        "open_spots": r.open_spots,
        "held_open": dict(r.held_open),
        "eligible": list(r.eligible),
    }


#: Why a candidate has no move: the week's adds are used, or no player can go for him.
NO_ADDS_LEFT = "no adds left that week"
NO_DROP = "no drop: every rostered player is protected or held"


def _held_for(problem: mv.MoveProblem, move: mv.Move) -> dict[str, Any] | None:
    """The held-slot move an add that needs an active spot takes (None: an open spot, or a drop
    of an active player)."""
    return held_by_add(problem, [move]).get(move.add)


def held_by_add(
    problem: mv.MoveProblem, moves: list[mv.Move] | tuple[mv.Move, ...]
) -> dict[int, Any]:
    """The held-slot move each add that needs an active spot (``moves.needs_spot``: no drop, or
    a churn's held one) takes, in the set's order once the open spots are taken
    (``moves.held_used``): who goes to which slot to make room for him."""
    free = [m.add for m in moves if mv.needs_spot(problem, m)][mv.open_spots(problem) :]
    used = mv.held_used(problem, moves)
    return {a: {"player": k, "slot": slot} for a, (k, slot) in zip(free, used, strict=False)}


def held_drop(problem: mv.MoveProblem, move: mv.Move) -> dict[str, Any] | None:
    """A churn's held drop and the slot he leaves (#221); None for any other move."""
    if not mv.is_churn(problem, move):
        return None
    return {"player": move.drop, "slot": problem.held_slots[move.drop]}


def basis(problem: mv.MoveProblem, move: mv.Move, held: Mapping[str, Any] | None) -> str:
    """A move's basis (#187, #221): ``decisions.basis_of`` with whether its drop is held."""
    return dl.basis_of(move.drop, held, mv.is_churn(problem, move))


def moves_with_held(
    problem: mv.MoveProblem, moves: list[mv.Move] | tuple[mv.Move, ...]
) -> list[dict[str, Any]]:
    """A set's moves, each add that needs an active spot naming the held-slot move that makes
    room for him (None: an open spot, or a drop of an active player), a churn its held drop."""
    held = held_by_add(problem, moves)
    return [
        {**_move(m, problem), "held": held.get(m.add), "held_drop": held_drop(problem, m)}
        for m in moves
    ]


def no_move(problem: mv.MoveProblem, cand: int) -> str:
    """Why ``cand`` has no feasible move."""
    lim = mv.limit_of(problem, problem.effective[cand])
    if lim is not None and lim.adds is not None and lim.adds <= 0:
        return NO_ADDS_LEFT
    return NO_DROP


def _kept_row(key: int, k: mv.Kept, p: mv.MoveProblem) -> dict[str, Any]:
    return {
        "player": key,
        "value": None if k.value is None else _r(k.value),
        "back": k.back.isoformat() if k.back else None,
        "net_positive": k.net_positive,
        "beats_best": k.beats_best,
        "returns": k.returns,
        "protected": k.protected,
        "bench": k.bench,
        "cantcut": k.cantcut,
        # Valued on a lifted line (#547): only on a lifted player's row.
        **({"hold_lift": round(p.holds[key].factor, 3)} if key in p.holds else {}),
    }


def keep_payload(built: Built) -> dict[str, Any]:
    """The keep rule (#124): the best add's rest-of-season per-game value, the floor, and each of
    my active players with his own value, when he is back and the three tests; my held players
    apart (``held``, #221), the churns' drops."""
    p, rule = built.problem, built.rule
    if rule is None:
        return {
            "floor": p.floor,
            "average": _r(p.average),
            "best": None,
            "players": [],
            "held": [],
        }
    best = None
    if rule.best is not None and rule.best_value is not None:
        best = {"player": rule.best, "value": _r(rule.best_value)}
    return {
        "floor": rule.floor,
        "average": _r(p.average),
        "best": best,
        # A claim's add is not mine before Yahoo's run (#360): kept, and not listed as mine.
        "players": [
            _kept_row(key, k, p) for key, k in rule.players.items() if key not in p.pending
        ],
        "held": [_kept_row(key, k, p) for key, k in rule.held.items()],
    }


def _freed(built: Built, swaps: dict[str, dict[int, list[mv.SwapGain]]]) -> dict[str, Any]:
    """The best add for a spot a held-slot move frees, on each horizon: the best single move
    with no drop, with its rest of the season (#151)."""
    out: dict[str, Any] = {}
    for key in HORIZONS:
        free = [(c, g.gain) for c, gs in swaps[key].items() for g in gs if g.drop is None]
        best = max(free, key=lambda x: (x[1], -x[0]), default=None)
        out[key] = (
            None
            if best is None
            else {
                "player": best[0],
                "gain": _r(best[1]),
                "ros": ros_move(built, mv.Move(best[0])),
            }
        )
    return out


def stash_payload(
    built: Built,
    swaps: dict[str, dict[int, list[mv.SwapGain]]] | None = None,
    recommended: Mapping[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """The IL advice (#124, "can and should"): each of my players with an absence, the held slots
    his status allows and the one open for him, his value net of return, and what to do; a
    stash names the best add for the freed spot, a full slot who should leave it, and the churn
    of that player a recommended set holds (``churn``, #221: its add, what it adds to the set and
    the horizon, the three weeks' set first)."""
    p, rule = built.problem, built.rule
    if rule is None:
        return []
    freed = _freed(built, swaps) if swaps is not None else None
    out = []
    for a in mv.stash_advice(p, rule):
        row: dict[str, Any] = {
            "player": a.player,
            "status": a.status,
            "back": a.back.isoformat() if a.back else None,
            "slots": list(a.slots),
            "slot": a.slot,
            "protected": a.protected,
            "bench": a.bench,
            "net": None if a.net is None else _r(a.net),
            "advice": a.advice,
            "leave": None,
            "add": freed if a.advice == mv.STASH else None,
        }
        row["churn"] = None
        if a.leave is not None:
            lv = a.leave
            row["leave"] = {
                "player": lv.player,
                "slot": lv.slot,
                "how": lv.how,
                "drop": lv.drop,
                "net": None if lv.net is None else _r(lv.net),
                "protected": lv.protected,
            }
            row["churn"] = churn_of(recommended, lv.player) if lv.how == "drop" else None
        out.append(row)
    return out


def churn_of(recommended: Mapping[str, Any] | None, player: int) -> dict[str, Any] | None:
    """The recommended churn that drops held ``player`` (#221), the three weeks' set first: its
    add, what it adds to its set on that horizon and the horizon; None when no set holds one."""
    for key in ("three", "week"):
        for m in ((recommended or {}).get(key) or {}).get("moves") or []:
            if (m.get("held_drop") or {}).get("player") == player:
                return {"add": m["add"], "gain": m["marginal"][key], "horizon": key}
    return None


def claim_of(built: Built, rate: float = mv.RIVAL_CLAIM_RATE) -> dict[str, Any] | None:
    """A standard-waivers league's claim (#261, ``moves.priority_claim``) at the rival claim
    rate ``rate``; None in a FAAB league."""
    return None if built.priority is None else mv.priority_claim(*built.priority, rate)


def three_value(ev: mv.Evaluator, moves: Sequence[mv.Move]) -> float:
    """A set's worth on the three weeks: the queue's objective when no week plan leads it."""
    return ev.value("three", moves)


def queue_value(built: Built) -> mv.Objective:
    """The queue's own score on ``built`` (:func:`plan_value`): the week plus ``three_weight``
    times the three weeks, the matchup odds in a playoff week."""
    return plan_value(pick_weight(built), built.playoff)


def reserve_guard(built: Built, ev: mv.Evaluator) -> mv.Allowed | None:
    """The add reserve and the re-cut rule (#436) as an ``allowed`` on ``ev``; None when neither
    applies."""
    return rs.guard(ev, built.reserve, queue_value(built))


def reserve_held(
    built: Built,
    ev: mv.Evaluator,
    key: str,
    moves: Sequence[mv.Move],
    free: Sequence[mv.Move] | None,
) -> dict[str, Any] | None:
    """The add reserve and the re-cut rule on horizon ``key``'s set ``moves`` (#436):
    ``held_back`` when ``free``, the set the engine recommends without them, beats it on the
    horizon. Then that set's moves, each with what it adds to the set, its gain, what the
    rules' set forgoes on each horizon, the rule that refused it and the price. None when
    neither rule applies; not held back without a ``free`` set (the rules refused nothing)."""
    rule = built.reserve
    if rule is None:
        return None
    if free is None or ev.value(key, free) <= ev.value(key, moves) + mv.EPS:
        return {"held_back": False}
    p = ev.problem
    horizons = list(ev.base)
    why = rs.refusal(ev, rule, queue_value(built), free)
    rows = [
        {
            **_move(m, p),
            "marginal": {
                h: _r(ev.value(h, free) - ev.value(h, [x for x in free if x != m]))
                for h in horizons
            },
        }
        for m in free
    ]
    gain = {h: ev.gain(h, free) for h in horizons}
    return {
        "held_back": True,
        "moves": rows,
        "gain": {h: _r(v) for h, v in gain.items()},
        "forgone": {h: _r(gain[h] - ev.gain(h, moves)) for h in horizons},
        "rule": None if why is None else why.rule,
        "refused": None if why is None else {**_move(why.move, p), "adds": _r(why.adds)},
        "price": _r(rule.price),
    }


def reserve_adds(built: Built, ev: mv.Evaluator, moves: Sequence[mv.Move]) -> list[dict[str, Any]]:
    """What each of ``moves`` adds to the set on the queue's score (#436, ``reserve.worths``),
    the number the rules compare to the price: logged so the queue judges on the same one."""
    worths = rs.worths(ev, queue_value(built), moves)
    return [
        {"add": m.add, "drop": m.drop, "adds": _r(w)} for m, w in zip(moves, worths, strict=True)
    ]


def reserve_payload(built: Built) -> dict[str, Any] | None:
    """The rules in force on the solve (#436): the week the reserve holds adds in, how many,
    the price, my players added within the re-cut days and those of them out; None when neither
    applies."""
    r = built.reserve
    if r is None:
        return None
    return {
        "knobs": rs.knobs_of(built.knobs),
        "week": None
        if r.week is None
        else {
            "start": r.week.start.isoformat(),
            "end": r.week.end.isoformat(),
            "adds": r.week.adds,
        },
        "reserved": r.reserved,
        # Fills first (#515): the held adds are the fills'; a swap's worth never opens them.
        "fills_first": r.fills_first,
        "price": _r(r.price),
        "exempt": sorted(r.exempt),
        "recent": {str(k): d.isoformat() for k, d in sorted(r.recent.items())},
        "out": sorted(r.out),
    }


def plan_value(weight: float, playoff: bool) -> mv.Objective:
    """A plan's worth as the queue scores it (``plans.gate``, #221 part 2) in values, not gains:
    the week plus ``weight`` times the three weeks, or in a playoff week the matchup odds."""

    def value(ev: mv.Evaluator, moves: Sequence[mv.Move]) -> float:
        if playoff:
            odds = pl.matchup(ev, moves)
            if odds is not None:
                return odds
        return ev.value("week", moves) + weight * ev.value("three", moves)

    return value


def activation_worth(problem: mv.MoveProblem, scorer: Mapping[str, Any] | None) -> mv.Worth | None:
    """The season guard's figure for an activation (#360): the cleared player kept for a drop is
    the move "him for the drop", worth his rest of the season less the drop's, each his per-game
    value under the league's scorer net of an empty line times his games from the first day
    (``decisions.season_games``, as the guard values a move). A lifted player of mine (#547)
    is valued on the lifted line when it is worth more. None without a scorer or a season end,
    when there is nothing to guard on."""
    if scorer is None or problem.season_end is None:
        return None
    players = dict(problem.roster) | dict(problem.held)
    seen: dict[int, float | None] = {}

    def season(k: int) -> float | None:
        if k not in seen:
            line, player = problem.rates.get(k), players.get(k)
            games = None
            if line is not None and player is not None:
                games = dl.season_games(problem, k, player, problem.first_day)
            if games is None:
                seen[k] = None
            else:
                value = wk.net_value(scorer, line)
                if k in problem.holds:
                    value = max(value, wk.net_value(scorer, problem.holds[k].rates))
                seen[k] = games[0] * value
        return seen[k]

    def worth(k: int, d: int) -> float | None:
        a, b = season(k), season(d)
        return None if a is None or b is None else a - b

    return worth


def with_activation(built: Built, chosen: Mapping[int, int]) -> Built:
    """``built`` with today's activations ``chosen``, on the solve's roster and on Yahoo's."""
    return replace(
        built,
        problem=replace(built.problem, activation=dict(chosen)),
        real=None if built.real is None else replace(built.real, activation=dict(chosen)),
    )


def logged_activation(built: Built, logged: Mapping[int, int]) -> Built:
    """``built`` with the activations the day's solve logged (#360), each while its player is
    still cleared on Yahoo's roster and its drop is still active there (or the player himself):
    the comeback executes the solve's decision, and a roster changed since keeps the build's own."""
    p = built.as_read
    now = {k for k, _ in mv.cleared(p)}
    active = {k for k, _ in p.roster}
    valid = {k: d for k, d in logged.items() if k in now and (d == k or d in active)}
    if not valid or all(p.activation.get(k) == d for k, d in valid.items()):
        return built
    return with_activation(built, {**p.activation, **valid})


def queue_moves(built: Built, out: Mapping[str, Any]) -> tuple[list[mv.Move], mv.Objective, str]:
    """What the queue takes from a solve (#360, the user's ruling on Q1): the week plan's steps
    and its score when a plan leads, else the three weeks' set and its value; and which."""
    wp = out.get("week_plans") or {}
    if wp.get("queue") is not None:
        rows = wp["plans"][wp["queue"]]["steps"]
        knob = float(built.knobs.get("three_weight", pl.THREE_WEIGHT))
        weight = 0.0 if built.playoff else knob
        objective, by = plan_value(weight, built.playoff), pl.QUEUE_PLAN
    else:
        rows = out["recommended"]["three"]["moves"]
        objective, by = three_value, "three"
    moves = [
        mv.Move(
            int(r["add"]),
            None if r.get("drop") is None else int(r["drop"]),
            date.fromisoformat(r["from"]) if r.get("from") else None,
        )
        for r in rows
    ]
    return moves, objective, by


def solve(
    built: Built, budget: Callable[[], mv.Budget | None] = lambda: None
) -> tuple[Built, dict[str, Any]]:
    """The moves of ``built`` (:func:`moves_payload`, each solve under a fresh ``budget()``) with
    today's activations chosen on the queue's own score (#360): the build's first choice is on the
    three weeks; once the solve knows what the queue takes, each cleared player's drop is chosen
    again on it (``moves.choose_activation``), and the moves are solved once more when it changed.
    The answer says what was chosen and on what (``activation``); the Built returned is the one
    the answer was solved on."""
    b = budget()
    out = moves_payload(built, b)
    if not mv.cleared(built.problem) or (b is not None and b.stopped):
        return built, out
    moves, objective, by = queue_moves(built, out)
    worth = activation_worth(built.problem, built.scorer)
    chosen = mv.choose_activation(built.problem, objective, worth, moves)
    if chosen != dict(built.problem.activation):
        built = with_activation(built, chosen)
        b = budget()
        out = moves_payload(built, b)
    out["activation"] = {
        "by": by,
        "drops": [{"player": k, "drop": d} for k, d in built.problem.activation.items()],
    }
    return built, out


def moves_payload(built: Built, budget: mv.Budget | None = None) -> dict[str, Any]:
    """The table's gains for every candidate and the recommended set on each horizon, and first
    the held players whose cleared status blocks every add and the room a no-drop add has; the
    keep rule and the IL advice; the streaming plan and the week plans; the solve's seconds.
    Under ``budget`` (#306) every search keeps to it, and ``search`` says whether it ran out
    (``cut``), how many searches finished of those begun, and ``note`` when it ran out; ``cycle``
    whether a search's improve loop came round to a set it had stood on and stopped there
    (#364), ``cycles`` how many did."""
    with mv.budgeted(budget):
        out = _payload(built)
    # The private league planning from the next matchup (#526): the page, the landing row and the
    # push label the list with its date. A public league's payload never carries the key.
    if built.plan_ahead is not None:
        out["plan_ahead"] = dict(built.plan_ahead)
    if budget is not None:
        planned = budget.searches + budget.skipped
        finished = budget.searches - budget.cut
        out["search"] |= {
            "budget_s": budget.seconds,
            "cut": budget.spent,
            "searches": planned,
            "finished": finished,
            "cycle": budget.cycles > 0,
            "cycles": budget.cycles,
            "note": f"searched {finished} of {planned} within the budget"
            f" ({budget.seconds:g} s): the best sets found by then"
            if budget.spent and budget.seconds is not None
            else None,
        }
    return out


def _payload(built: Built) -> dict[str, Any]:
    began = time.perf_counter()
    p = built.problem
    ev = mv.Evaluator(p)
    swaps = {key: mv.single_swaps(ev, key) for key in HORIZONS}
    candidates: dict[str, Any] = {}
    for cand, _ in p.candidates:
        row: dict[str, Any] = {"from": p.effective[cand].isoformat()}
        for key in HORIZONS:
            gains = swaps[key][cand]
            if not gains:
                row[key] = None
                continue
            best = gains[0]
            nxt = gains[1] if len(gains) > 1 else None
            move = mv.Move(cand, best.drop)
            row[key] = {
                "gain": _r(best.gain),
                "drop": best.drop,
                "held": _held_for(p, move) if mv.needs_spot(p, move) else None,
                "held_drop": held_drop(p, move),
                "next_drop": nxt.drop if nxt else None,
                "next_price": _r(best.gain - nxt.gain) if nxt else None,
                # This horizon's move to the season's end: the move the row's For shows.
                "ros": ros_move(built, mv.Move(cand, best.drop)),
                **lift_of(p, move),
            }
        if all(row[key] is None for key in HORIZONS):
            row["reason"] = no_move(p, cand)
        candidates[str(cand)] = row
    recommended = {}
    sets: dict[str, list[mv.Move]] = {}
    ros = guard_ros(built)
    season_guard = None if ros is None else mv.season_guard(ros)
    # The add reserve and the re-cut rule (#436) hold with the season guard everywhere it does.
    rules = reserve_guard(built, ev)
    guard = rs.both(season_guard, rules)
    season = season_of(ros)
    pools: dict[str, sp.Pool] = {}
    guarded: dict[str, list[tuple[int, mv.SwapGain]]] = {}
    for key in HORIZONS:
        # The pool takes the adds the guard admits beside the best by single move (#424): the
        # guarded solve and the unguarded one behind held_back search the same adds.
        pools[key], guarded[key] = sp.pool_for(swaps[key], season_guard, POOL, GUARD_POOL, MIN_GAIN)
        pool = pools[key]
        watched = None if season_guard is None else Watched(season_guard)
        held_by = None if rules is None else Watched(rules)
        rec = mv.recommend(
            ev,
            key,
            list(pool.players),
            min_gain=MIN_GAIN,
            allowed=rs.both(watched, held_by),
            season=season,
        )
        sets[key] = [pm.move for pm in rec.moves]
        # The set the engine recommends without the guard, re-solves and all (a re-solve can
        # find the costly set the plain search misses), solved only when the guard refused a set:
        # else the guarded solve was the unguarded one. The reserve's rules hold in it.
        free = None
        if watched is not None and watched.refused:
            unguarded = mv.recommend(
                ev, key, list(pool.players), min_gain=MIN_GAIN, allowed=rules, season=season
            )
            free = [pm.move for pm in unguarded.moves]
        # Likewise the set without the reserve's rules, the season guard holding (#436).
        unreserved = None
        if held_by is not None and held_by.refused:
            plain = mv.recommend(
                ev, key, list(pool.players), min_gain=MIN_GAIN, allowed=season_guard, season=season
            )
            unreserved = [pm.move for pm in plain.moves]
        held = held_by_add(p, sets[key])
        rows = [
            {
                **_move(pm.move, p),
                "held": held.get(pm.move.add),
                "held_drop": held_drop(p, pm.move),
                "decided_by": decided_by(pm, key, season),
                "marginal": {h: _r(v) for h, v in pm.marginal.items()},
                "ros": ros_move(built, pm.move),
                "price_without": _r(pm.price_without),
                "price_keep": None if pm.price_keep is None else _r(pm.price_keep),
                "instead_without": moves_with_held(p, pm.instead_without),
                "instead_keep": None
                if pm.instead_keep is None
                else moves_with_held(p, pm.instead_keep),
            }
            for pm in rec.moves
        ]
        recommended[key] = {
            "moves": rows,
            "gain": {h: _r(v) for h, v in rec.gain.items()},
            "ros": ros_total([r["ros"] for r in rows]),
            "held": [{"player": k, "slot": slot} for k, slot in rec.held],
            "comebacks": {h: comebacks_rows(cs) for h, cs in rec.comebacks.items()},
            "season_guard": held_back(built, ev, key, sets[key], ros, free),
        }
        if (held := reserve_held(built, ev, key, sets[key], unreserved)) is not None:
            recommended[key]["reserve"] = held
    # Planning from the next matchup (#526), no move can land in this one: no streaming plan and
    # no week plan (``week_plans_payload``), the queue's set the three weeks'.
    ahead = built.plan_ahead is not None
    stream = None if ahead else stream_of(built, ev, sets["week"], guard)
    picks = picks_payload(built)
    # The week plans' pool takes the chain the three-week guard would refuse, the season guard
    # kept, unless the budget has run out (#306): the plans weigh the week first themselves.
    free = None if ahead or mv.budget_out() else stream_of(built, ev, sets["week"], guard, False)
    return {
        "pending": pending_payload(built),
        "cleared": cleared_payload(p),
        "room": room_payload(p),
        "keep_rule": keep_payload(built),
        "stash": stash_payload(built, swaps, recommended),
        "system": built.system,
        # What the values and gains are in (#397): "matchup" (a one-win league's win odds),
        # "points" or "categories".
        "measure": mv.measure_of(p),
        "horizons": {key: {**built.horizons[key], "base": _r(ev.base[key])} for key in HORIZONS},
        "adds": built.adds,
        "claim": claim_of(built),
        "candidates": candidates,
        "recommended": recommended,
        "plan": plan_payload(
            built, ev, sets["week"], recommended["week"]["moves"], stream, guard, free
        ),
        "week_plans": week_plans_payload(
            built, ev, sets["week"], sets["three"], swaps["week"], free or stream, guard
        ),
        "unprojected": built.unprojected,
        "search": {
            "pool": POOL,
            # Each horizon's pool (#424): ``size`` adds by single-move gain, ``admitted`` more
            # from the guard's list; ``guarded`` that list, best first (the strategy's pool
            # takes it too).
            "guard_pool": GUARD_POOL,
            "pools": {key: pools[key].counts() for key in HORIZONS},
            "guarded": {
                key: [{"player": c, "drop": g.drop, "gain": _r(g.gain)} for c, g in guarded[key]]
                for key in HORIZONS
            },
            "min_gain": MIN_GAIN,
            "seconds": round(time.perf_counter() - began, 3),
        },
        # The user's picks (#434): only in a league with one in force.
        **({"picks": picks} if picks is not None else {}),
        # The breakout lift (#435): only in a league with a lifted candidate.
        **({"lift": lift} if (lift := lift_payload(built)) is not None else {}),
        # My own players' lift (#547): only with one lifted.
        **({"hold_lift": h} if (h := holds_payload(built)) is not None else {}),
        # The add reserve and the re-cut rule (#436): only when one applies.
        **({"reserve": r} if (r := reserve_payload(built)) is not None else {}),
    }


def picked(built: Built) -> Built:
    """``built`` on the problem before its picks were made (#434): what their moves are valued
    on, as any set's moves are on the problem they change."""
    return built if built.unpicked is None else replace(built, problem=built.unpicked)


def pick_weight(built: Built) -> float:
    """The three weeks' weight in the queue's score (``plan_value``): none in a playoff week."""
    return 0.0 if built.playoff else float(built.knobs.get("three_weight", pl.THREE_WEIGHT))


def picks_payload(built: Built) -> dict[str, Any] | None:
    """The league's picks in force (#434), None without one: those the solve made (``moves``),
    each with what it adds to the picks on each horizon and to the queue's score (``score``),
    its held-slot move or held drop, its rest of the season, the drop named or chosen, the
    user's bid and the pick's expiry; and those it could not make (``skipped``), each with why."""
    if not built.picks and not built.skipped_picks:
        return None
    b = picked(built)
    p = b.problem
    moves = [f.move for f in built.picks]
    ev = mv.Evaluator(p)
    held = held_by_add(p, moves)
    weight = pick_weight(built)
    rows = []
    for f in built.picks:
        m = f.move
        rest = [x for x in moves if x != m]
        marginal = {h: ev.value(h, moves) - ev.value(h, rest) for h in HORIZONS}
        rows.append(
            {
                **_move(m, p),
                "held": held.get(m.add) if mv.needs_spot(p, m) else None,
                "held_drop": held_drop(p, m),
                "decided_by": pk.PICK,
                "named_drop": f.pick.drop is not None and f.pick.drop == m.drop,
                "marginal": {h: _r(v) for h, v in marginal.items()},
                "score": _r(marginal["week"] + weight * marginal["three"]),
                "ros": ros_move(b, m),
                "bid": f.pick.bid,
                "expires": f.pick.expires.isoformat(),
                "by": f.pick.by,
            }
        )
    return {
        "moves": rows,
        "skipped": [
            {
                "player": x.pick.player,
                "name": x.pick.name,
                "reason": x.reason,
                "expires": x.pick.expires.isoformat(),
                "by": x.pick.by,
            }
            for x in built.skipped_picks
        ],
    }


def _started(ev: mv.Evaluator, moves: list[mv.Move]) -> int:
    """My started games over the rest of this week with ``moves`` made."""
    return sum(pw.started for pw in ev.mine("week", moves)[0].players.values())


def stream_of(
    built: Built,
    ev: mv.Evaluator,
    against: list[mv.Move],
    allowed: mv.Allowed | None = None,
    guard: bool = True,
) -> st.Plan | None:
    """The week's streaming plan (#136) against ``against``, for the Moves card's section; without
    the three-week ``guard`` for the week plans' pool (#332) and the section's refused plan; None
    without the league's scorer."""
    if built.rule is None or built.scorer is None:
        return None
    per_game = {k: wk.net_value(built.scorer, r) for k, r in built.problem.rates.items()}
    return st.plan(ev, built.rule, against, per_game, guard=guard, allowed=allowed)


def plan_payload(
    built: Built,
    ev: mv.Evaluator,
    against: list[mv.Move],
    rows: list[dict[str, Any]],
    plan: st.Plan | None,
    allowed: mv.Allowed | None = None,
    unguarded: st.Plan | None = None,
) -> dict[str, Any] | None:
    """The week's streaming plan (#136, ``plan``: :func:`stream_of` on the same set and guard; the
    same without the three-week guard in ``unguarded``, solved here when not given)
    against its recommended set (``against``, whose payload rows are ``rows``): the set's moves it keeps, its steps by day with each one's own gain on
    both horizons, the spots it turns over, my started games and the adds with no move, the set
    and the plan, and the plan's value beside the set's; recommended only when its week beats
    the set's by the floor (``season.stream.floor_of``), else by how much it falls short and
    why: ``short``, under the floor; ``guard``, when the plan with the best week would clear
    it but costs the three weeks after, which the planner never trades; or ``season``, when the
    season guard (``allowed``, #164) is what keeps it out, its rest of the season below zero;
    or ``reserve``, when the add reserve or the re-cut rule (#436, in ``allowed`` too) refuses it.
    The refused plan's steps, games and gains are given (``guard``) so the user can make the
    trade by hand. None without a stream spot or the league's scorer (the keep rule's)."""
    p = built.problem
    if built.rule is None or built.scorer is None:
        return None
    per_game = {k: wk.net_value(built.scorer, r) for k, r in p.rates.items()}
    if plan is None:
        return None
    spot_of = {m: sp.occupant for sp in plan.spots for m in sp.steps}
    gains = st.step_gains(ev, plan)
    value = {
        name: {h: ev.value(h, moves) for h in HORIZONS}
        for name, moves in (("none", []), ("set", list(plan.against)), ("plan", list(plan.moves)))
    }
    gap = value["plan"]["week"] - value["set"]["week"]
    floor = st.floor_of(p)
    recommended = st.recommended(ev, plan)
    reason, guard = (None, None) if recommended else ("short", None)
    if not recommended:
        free = unguarded or st.plan(ev, built.rule, against, per_game, guard=False, allowed=allowed)
        if free is not None and free.steps:
            gain = {h: ev.value(h, list(free.moves)) - value["set"][h] for h in HORIZONS}
            if gain["week"] > floor and gain["three"] < -mv.EPS:
                reason, guard = "guard", _guarded(built, ev, free, gain, rows)
    if reason == "short" and allowed is not None:
        # The plan with the season guard off: when it would clear the floor on the three-week
        # guard alone, the season guard is what refused it.
        wild = st.plan(ev, built.rule, against, per_game)
        if wild is not None and wild.steps and not allowed(wild.moves):
            gain = {h: ev.value(h, list(wild.moves)) - value["set"][h] for h in HORIZONS}
            if gain["week"] > floor:
                rules = reserve_guard(built, ev)
                held = rules is not None and not rules(wild.moves)
                reason = "reserve" if held else "season"
                guard = _guarded(built, ev, wild, gain, rows)
    kept = set(plan.base)
    base = [
        {k: row[k] for k in ("add", "drop", "from", "held", "marginal", "ros")}
        for m, row in zip(against, rows, strict=True)
        if m in kept
    ]
    steps = [
        {
            **_move(m, p),
            "spot": spot_of[m],
            "marginal": {h: _r(g[h]) for h in HORIZONS},
            "ros": ros_move(built, m),
        }
        for m, g in zip(plan.steps, gains, strict=True)
    ]
    # Each move valued to the season's end as kept there, as the log values it: a streamer a
    # later step drops says which (#151); the plan's total telescopes over them.
    for row in base:
        row["dropped_by"] = _dropped_by(row["add"], plan.steps, p)
    for j, row in enumerate(steps):
        row["dropped_by"] = _dropped_by(row["add"], plan.steps[j + 1 :], p)
    return {
        "base": base,
        "steps": steps,
        "spots": [{"player": sp.occupant, "steps": len(sp.steps)} for sp in plan.spots],
        "games": {
            "none": _started(ev, []),
            "set": _started(ev, list(plan.against)),
            "plan": _started(ev, list(plan.moves)),
        },
        "held": [{"player": k, "slot": slot} for k, slot in mv.held_used(p, list(plan.moves))],
        "comebacks": {h: comebacks_rows(mv.comebacks(p, h, plan.moves)) for h in p.horizons},
        "adds": {"set": len(plan.against), "plan": len(plan.moves)},
        "value": {name: {h: _r(v) for h, v in vs.items()} for name, vs in value.items()},
        "gain": {h: _r(value["plan"][h] - value["set"][h]) for h in HORIZONS},
        "ros": {
            "set": ros_total([r["ros"] for r in rows]),
            "plan": ros_total([r["ros"] for r in (*base, *steps)]),
        },
        "recommended": recommended,
        "short": None if recommended else _r(max(0.0, floor - gap)),
        "floor": floor,
        "reason": reason,
        "guard": guard,
    }


def week_plans_payload(
    built: Built,
    ev: mv.Evaluator,
    week_set: list[mv.Move],
    three_set: list[mv.Move],
    swaps: dict[int, list[mv.SwapGain]],
    stream: st.Plan | None,
    allowed: mv.Allowed | None = None,
) -> dict[str, Any] | None:
    """The week plans (#221 part 2, ``season.plans``; ``stream``, the week's streaming plan whose
    chains join the pool with the three weeks' set's moves): each plan's steps by day, each with
    its basis, its held moves, what it adds to the plan before it on both horizons and to its
    score, its rest of the season and the earlier steps it waits on (``after``, the ruling's
    condition: every earlier step), the roster's own changes on their day, the plan's total, its
    rest of the season, its ``score`` (what the queue chooses on: the matchup odds in a playoff
    week) and its matchup odds; the plan the queue takes instead of the three weeks' set
    (``queue``, an index, None for none) and what it was chosen on (``judged``: the weight, the
    playoff week, the floor on the score, the set's score and matchup odds); ``floor``, the plan
    floor plan 1 is ranked by, the search's limits and its seconds. None with no day left in the
    week."""
    p = built.problem
    if not p.horizons["week"][0].days or built.plan_ahead is not None:
        return None
    began = time.perf_counter()
    knob = float(built.knobs.get("three_weight", pl.THREE_WEIGHT))
    weight = 0.0 if built.playoff else knob
    held = pl.held_out(ev)
    every = pl.every_plan(ev, week_set, swaps, stream, allowed, held, three_set, weight)
    chosen = pl.for_queue(ev, every, three_set, weight, built.playoff, allowed, held)
    plans = pl.shown(every, chosen)

    def judged(moves: Sequence[mv.Move]) -> dict[str, float | None]:
        score = pl.gate(ev, moves, weight, built.playoff)
        odds = pl.matchup(ev, moves)
        return {
            "score": None if score is None else _r(score),
            "matchup": None if odds is None else round(odds, 4),
        }

    seconds = time.perf_counter() - began
    return {
        "plans": [{**_week_plan(built, w, weight, ev), **judged(w.moves)} for w in plans],
        "queue": None if chosen is None else pl.place(plans, chosen),
        "judged": {
            "weight": knob,
            "playoff": built.playoff,
            "floor": pl.gate_floor(p, built.playoff),
            "set": judged(three_set),
        },
        "floor": st.floor_of(p),
        "limits": {
            "plans": pl.WEEK_PLANS,
            "steps": pl.PLAN_STEPS,
            "beam": pl.BEAM,
            "exact": pl.EXACT,
        },
        "seconds": round(seconds, 3),
    }


def _week_plan(
    built: Built, w: pl.WeekPlan, weight: float = 0.0, ev: mv.Evaluator | None = None
) -> dict[str, Any]:
    """A week plan's answer: its steps, each with the earlier steps it waits on (#364, item 4:
    ``plans.waits_on``, every earlier step when no ``ev`` is given), its returns and its spots."""
    p = built.problem
    held = held_by_add(p, list(w.moves))
    steps = []
    for i, s in enumerate(w.steps):
        h = held.get(s.move.add) if mv.needs_spot(p, s.move) else None
        steps.append(
            {
                **_move(s.move, p),
                "held": h,
                "held_drop": held_drop(p, s.move),
                "basis": basis(p, s.move, h),
                "gain": {k: _r(v) for k, v in s.gain.items()},
                "score": _r(pl.step_score(s, weight)),
                "ros": ros_move(built, s.move),
                "after": list(range(i))
                if ev is None
                else pl.waits_on(ev, w.steps, i, weight, MIN_GAIN),
            }
        )
    backs = [
        {
            "player": b.player,
            "slot": b.slot,
            "day": b.day.isoformat(),
            "drop": b.drop,
            "returning": b.returning,
            "gain": None if b.gain is None else {k: _r(v) for k, v in b.gain.items()},
        }
        for b in w.backs
    ]
    return {
        "source": w.source,
        "steps": steps,
        "backs": backs,
        "total": {k: _r(v) for k, v in w.total.items()},
        "ros": ros_total([r["ros"] for r in steps]),
    }


def _dropped_by(add: int, later: tuple[mv.Move, ...], p: mv.MoveProblem) -> dict[str, Any] | None:
    """The first of the ``later`` steps that drops ``add``, with its day; None when none does."""
    step = next((m for m in later if m.drop == add), None)
    return None if step is None else {"add": step.add, **_day(step, p)}


def _guarded(
    built: Built,
    ev: mv.Evaluator,
    plan: st.Plan,
    gain: dict[str, float],
    rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """The plan a guard refused (the three-week guard, or the season guard, #164): its steps by
    day with the spots they turn over, the spots, my started games with it and its gain on the
    set on both horizons, and on the rest of the season (#151) its moves' less the set's
    (``rows``)."""
    p = ev.problem
    spot_of = {m: sp.occupant for sp in plan.spots for m in sp.steps}
    mine = ros_total([ros_move(built, m) for m in plan.moves])
    theirs = ros_total([r["ros"] for r in rows])
    return {
        "steps": [{**_move(m, p), "spot": spot_of[m]} for m in plan.steps],
        "spots": [sp.occupant for sp in plan.spots if sp.steps],
        "games": _started(ev, list(plan.moves)),
        "gain": {h: _r(v) for h, v in gain.items()},
        "ros": None
        if mine is None or theirs is None
        else {"value": round(mine["value"] - theirs["value"], 4)},
    }


def best_payload(built: Built, payload: dict[str, Any]) -> dict[str, Any]:
    """The landing table's line for a league (#108, #191): the queue's choice (#332). The
    recommended move that adds most on the three weeks ahead (the rest of this week when no week
    follows), with the set's gain; or, when a week plan leads, its step that adds most this week,
    with the plan's gain, and in ``plan`` its matchup odds against the three weeks' set's, its
    three weeks and its season. For the row's panel the whole set on that horizon, each move with
    its basis and held move, the room, and the names of every player they mention. The private
    league's payload carries ``checks`` (#494, ``season_private``): its line and set keep only
    the moves that pass them, and its ``gain`` is the shown move's own (``gain_of``)."""
    wp = payload.get("week_plans") or {}
    chosen = None if wp.get("queue") is None else wp["plans"][wp["queue"]]
    key = "week" if chosen else "three" if built.horizons["three"]["weeks"] else "week"
    rec = (
        {
            "moves": [{**s, "marginal": s["gain"]} for s in chosen["steps"]],
            "gain": chosen["total"],
        }
        if chosen
        else payload["recommended"][key]
    )
    # The private league (#494): only the moves that pass the queue's own checks, the best of
    # them its line, and its gain that move's own, the filtered list having no set gain.
    checks = payload.get("checks")
    if checks is not None:
        ok = {(int(m["add"]), m["drop"]) for m in checks["moves"] if m["passes"]}
        rec = {**rec, "moves": [m for m in rec["moves"] if (int(m["add"]), m["drop"]) in ok]}
    p = built.problem
    names = {k: player.name for k, player in (*p.roster, *p.held, *p.candidates)}
    lines = [
        {
            "add": m["add"],
            "drop": m["drop"],
            "from": m["from"],
            "gain": m["marginal"][key],
            "basis": dl.basis_of(m["drop"], m["held"], m.get("held_drop") is not None),
            "held": m["held"],
            "held_drop": m.get("held_drop"),
        }
        for m in rec["moves"]
    ]
    room = payload.get("room")
    named = [
        *(k for m in lines for k in (m["add"], m["drop"])),
        *(m["held"]["player"] for m in lines if m["held"]),
        *(room["eligible"] if room else ()),
    ]
    best = max(rec["moves"], key=lambda m: m["marginal"][key], default=None)
    move = None
    if best is not None:
        move = {
            "add": best["add"],
            "add_name": names.get(best["add"]),
            "drop": best["drop"],
            "drop_name": None if best["drop"] is None else names.get(best["drop"]),
            "from": best["from"],
            "gain": best["marginal"][key],
        }
    if checks is not None:
        gain = None if move is None else move["gain"]
    else:
        gain = rec["gain"][key]
    out = {
        "status": "solved",
        "system": built.system["key"],
        "horizon": key,
        "label": built.horizons[key]["label"],
        "move": move,
        "moves": len(rec["moves"]),
        "gain": gain,
        "plan": {
            "matchup": chosen["matchup"],
            "against": wp["judged"]["set"]["matchup"],
            "three": chosen["total"]["three"],
            "ros": chosen["ros"],
        }
        if chosen
        else None,
        "min_gain": MIN_GAIN,
        "set": lines,
        "room": room,
        "names": {str(k): names[k] for k in named if k is not None and k in names},
    }
    if checks is not None:
        # ``gain`` is the shown move's own (``gain_of``), and the checks ride along for the panel.
        out |= {"gain_of": "move", "checks": checks}
    if payload.get("plan_ahead") is not None:
        # The private league planning from the next matchup (#526): the row says for when.
        out["plan_ahead"] = payload["plan_ahead"]
    return out


def _cats(ev: mv.Evaluator, key: str, moves: list[mv.Move]) -> dict[str, dict[str, Any]]:
    """Per category over horizon ``key``: expected wins summed over the weeks (each week's odds
    averaged over its opponents), and in a one-opponent week my final and theirs."""
    out: dict[str, dict[str, Any]] = {c: {"wins": 0.0} for c in ev.problem.cats}
    spans = ev.problem.horizons[key]
    for span, odds in zip(spans, ev.odds(key, moves), strict=True):
        for per_opp in odds:
            for o in per_opp:
                out[o.cat]["wins"] += o.p_win / len(odds)
        if len(spans) == 1 and len(odds) == 1:
            for o in odds[0]:
                out[o.cat] |= {"mine": o.mine, "theirs": o.theirs}
    return {
        c: {k: None if v is None else round(float(v), 4) for k, v in d.items()}
        for c, d in out.items()
    }


def matchup_odds(ev: mv.Evaluator, key: str, moves: Sequence[mv.Move]) -> float | None:
    """The odds of winning the matchup over horizon ``key`` with ``moves`` made
    (``weekly.matchup_won``), averaged over each week's opponents and then over its weeks: this
    week's matchup on the week, the average week against the field on the three weeks (#350).
    None with no opponent read. A headline beside the expected categories won, which rank."""
    weeks = [w for w in ev.odds(key, moves) if w]
    if not weeks:
        return None
    return sum(sum(wk.matchup_won(o) for o in w) / len(w) for w in weeks) / len(weeks)


def _odds_change(ev: mv.Evaluator, before: float | None, moves: Sequence[mv.Move]) -> float | None:
    after = matchup_odds(ev, "week", moves)
    return None if before is None or after is None else _r(after - before)


def detail_payload(built: Built, add: int, drop: int | None) -> dict[str, Any] | None:
    """The move drawer: per category before and after on both horizons, with the matchup odds
    (#350), every drop the add can come with and the best other adds for this drop, each with
    both gains and the change in this week's matchup odds."""
    p = built.problem
    if add not in p.effective:
        return None
    ev = mv.Evaluator(p)
    move = [mv.Move(add, drop)]
    if not mv.feasible(p, move):
        return None
    horizons = {}
    for key in HORIZONS:
        horizons[key] = {
            "before": _r(ev.base[key]),
            "after": _r(ev.value(key, move)),
            "gain": _r(ev.gain(key, move)),
            "cats": {"before": _cats(ev, key, []), "after": _cats(ev, key, move)},
            "comebacks": comebacks_rows(mv.comebacks(p, key, move)),
            # The weeks the categories' wins are summed over, and the matchup odds (#350).
            "weeks": len(p.horizons[key]),
            "matchup": {
                when: None if x is None else _r(x)
                for when, x in (
                    ("before", matchup_odds(ev, key, [])),
                    ("after", matchup_odds(ev, key, move)),
                )
            },
        }
    week_odds = matchup_odds(ev, "week", [])
    # Every drop the add can come with, those the keep rule keeps too, marked: the drawer shows
    # what keeping them costs.
    drops = [
        {
            "drop": d,
            "kept": d in p.kept,
            "held": _held_for(p, mv.Move(add, d)) if mv.needs_spot(p, mv.Move(add, d)) else None,
            "held_drop": held_drop(p, mv.Move(add, d)),
            **{key: _r(ev.gain(key, [mv.Move(add, d)])) for key in HORIZONS},
            "matchup": _odds_change(ev, week_odds, [mv.Move(add, d)]),
            "ros": ros_move(built, mv.Move(add, d)),
        }
        for d in [None, *(k for k, _ in p.roster), *(k for k, _ in p.held)]
        if mv.feasible(p, [mv.Move(add, d)])
    ]
    drops.sort(key=lambda r: -r["three"])
    others = [
        {"add": c, **{key: _r(ev.gain(key, [mv.Move(c, drop)])) for key in HORIZONS}}
        for c, _ in p.candidates
        if c != add and mv.feasible(p, [mv.Move(c, drop)])
    ]
    others.sort(key=lambda r: -r["three"])
    shown = [
        {
            **r,
            "matchup": _odds_change(ev, week_odds, [mv.Move(r["add"], drop)]),
            "ros": ros_move(built, mv.Move(r["add"], drop)),
        }
        for r in others[:ALTERNATIVE_ADDS]
    ]
    return {
        "add": add,
        "drop": drop,
        "from": p.effective[add].isoformat(),
        "held": [{"player": k, "slot": s} for k, s in mv.held_used(p, move)],
        "horizons": horizons,
        # The move to the season's end (#151), beside its two horizons.
        "ros": ros_move(built, move[0]),
        "drops": drops,
        "adds": shown,
    }


# --------------------------------------------------------------------------- a claim re-judged (#345)
def with_statuses(problem: mv.MoveProblem, statuses: Mapping[int, str | None]) -> mv.MoveProblem:
    """The problem with my held players' statuses as ``statuses`` has them: the newest read in
    any league (#341) can clear a player this league's own read still shows out."""
    if not statuses:
        return problem
    held = tuple(
        (k, replace(p, status=statuses[k]) if k in statuses else p) for k, p in problem.held
    )
    return replace(problem, held=held)


def rejudge_claims(
    built: Built,
    claims: Sequence[Mapping[str, Any]],
    statuses: Mapping[int, str | None],
) -> dict[str, dict[str, Any] | None]:
    """Each placed claim (``claims``, queue entries) judged again (#345), with my cleared held
    players back (``statuses``: their newest statuses) and the other claims pending made (#360).
    By entry id: the move's gain on the entry's judging horizon with every cleared player's
    comeback drop charged (the evaluator's own, :func:`moves.comebacks`), its value there and its
    season guard as the decision log reads them, and whom each cleared player's comeback sends
    with the claim made; None when the add is out of the pool or the move no longer fits.

    A no-drop claim needs an active spot, and the claims pending can hold more of them than the
    roster has (#360): the no-drop claims are taken by their own gain, highest first, each while
    the room left fits it (:func:`moves.feasible`), and one that no longer fits says so
    (``no_room``: the adds that take the room) instead of a gain; one with no room even alone has
    ``no_room`` empty. The first admitted take the open spots, the rest the held-slot moves the
    fold made for them (#364): each of those names its move (``il_need``, ``{player, slot}``),
    else None. A claim the read already settled (not in ``built.pending``) is judged on the
    problem as built."""
    out: dict[str, dict[str, Any] | None] = {}
    pend = {(c.add, c.drop): c for c in built.pending}
    base = with_statuses(built.base if built.base is not None else built.problem, statuses)
    # Today's activations as the solve chose them (#360); one cleared since, on the three weeks.
    base = replace(base, activation=dict(built.problem.activation))
    missing = [k for k, _ in mv.cleared(base) if k not in base.activation]
    if missing:
        more = mv.choose_activation(base, three_value, activation_worth(base, built.scorer))
        base = replace(base, activation={**more, **base.activation})
    folds: dict[frozenset[int], tuple[mv.MoveProblem, mv.Evaluator]] = {}

    def folded(made: Iterable[mv.Pending]) -> tuple[mv.MoveProblem, mv.Evaluator]:
        made = list(made)
        key = frozenset(c.add for c in made)
        if key not in folds:
            p = fold(base, made)[0] if built.base is not None else base
            folds[key] = (p, mv.Evaluator(p))
        return folds[key]

    def move_of(c: Mapping[str, Any]) -> mv.Move:
        # The claim as Yahoo holds it: a churn whose held drop landed has no drop (#411).
        return mv.Move(int(c["add"]), qa.claim_drop(c))

    def pending_of(c: Mapping[str, Any]) -> mv.Pending | None:
        m = move_of(c)
        return pend.get((m.add, m.drop))

    # The room: the no-drop claims by their own gain, with the claims that drop someone made.
    with_drop = [c for c in built.pending if c.drop is not None]
    open_spot = [c for c in claims if pending_of(c) is not None and qa.claim_drop(c) is None]
    alone: dict[str, float] = {}
    roomless: set[str] = set()
    for c in open_spot:
        p, ev = folded(with_drop)
        judged = c.get("judged") or dl.THREE
        move = move_of(c)
        if judged not in p.horizons or move.add not in p.effective:
            continue
        if mv.feasible(p, [move]):
            alone[c["id"]] = ev.gain(judged, [move])
        else:
            # No spot and no held-slot move even alone (#364): it has no room at all.
            roomless.add(c["id"])
    admitted: list[mv.Pending] = []
    taken: list[str] = []
    no_room: dict[str, list[int]] = {c: [] for c in roomless}
    order = sorted(open_spot, key=lambda c: -alone.get(c["id"], float("-inf")))
    for c in order:
        if c["id"] not in alone:
            continue
        p, _ = folded([*with_drop, *admitted])
        mine_c = pending_of(c)
        if mine_c is not None and mv.feasible(p, [move_of(c)]):
            admitted.append(mine_c)
            taken.append(c["id"])
        else:
            no_room[c["id"]] = [a.add for a in admitted]
    made = [*with_drop, *admitted]
    # The held-slot move each admitted claim beyond the open spots takes (#364): the first ones
    # admitted take the open spots, the rest the moves the fold made for them, in order.
    spots = mv.open_spots(folded(with_drop)[0])
    owed = folded(made)[0].il_owed
    il_need = {
        cid: {"player": k, "slot": slot}
        for cid, (k, slot) in zip(taken[spots:], owed, strict=False)
    }
    for c in claims:
        add = int(c["add"])
        judged = c.get("judged") or dl.THREE
        if c["id"] in no_room:
            out[c["id"]] = {
                "judged": judged,
                "gain": None,
                "value": None,
                "season_costly": None,
                "comeback_drops": {},
                "no_room": no_room[c["id"]],
                "il_need": None,
            }
            continue
        if pending_of(c) is None:
            p = with_statuses(built.problem, statuses)
            ev = mv.Evaluator(p)
        else:
            p, ev = folded(x for x in made if x.add != add)
        cleared = {k for k, _ in mv.cleared(p)}
        mine = {k for k, _ in (*p.roster, *p.held)}
        move = move_of(c)
        fits = (move.drop is None or move.drop in mine) and add in p.effective
        if not fits or judged not in p.horizons or not mv.feasible(p, [move]):
            out[c["id"]] = None
            continue
        proj = dl.move_projection(p, built.scorer, move.add, move.drop, mv.day_of(p, move))
        on = ((proj or {}).get("horizons") or {}).get(judged) or {}
        out[c["id"]] = {
            "judged": judged,
            "gain": ev.gain(judged, [move]),
            "value": on.get("value"),
            "season_costly": dl.season_costly(proj, judged),
            "comeback_drops": {
                cb.player: cb.drop for cb in mv.comebacks(p, judged, [move]) if cb.player in cleared
            },
            "il_need": il_need.get(c["id"]),
        }
    return out


# --------------------------------------------------------------------------- the cache
class MovesCache:
    """The moves of a league per system, snapshot and day: the search takes seconds."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._payloads: dict[tuple[Any, ...], Any] = {}
        self._building: dict[tuple[Any, ...], threading.Lock] = {}

    def peek(self, key: tuple[Any, ...]) -> Any:
        """The value for ``key`` when it was made, else None; nothing is made."""
        with self._lock:
            return self._payloads.get(key)

    def latest(self, prefix: tuple[Any, ...]) -> tuple[tuple[Any, ...], Any] | None:
        """The key and value kept for ``prefix`` (``(league, system, kind)``), the one made last,
        else None; nothing is made. A value being made for a newer key leaves it kept until
        then (#240)."""
        with self._lock:
            for key, payload in self._payloads.items():
                if key[: len(prefix)] == prefix:
                    return key, payload
        return None

    def get(self, key: tuple[Any, ...], make: Callable[[], Any]) -> Any:
        """The value for ``key`` (``(league, system, kind, ...)``), made once; a newer key of
        the same league, system and kind replaces the older."""
        with self._lock:
            if key in self._payloads:
                return self._payloads[key]
            gate = self._building.setdefault(key, threading.Lock())
        with gate:
            with self._lock:
                if key in self._payloads:
                    return self._payloads[key]
            payload = make()
            with self._lock:
                # The latest only: an older snapshot's value is never asked again.
                for old in [k for k in self._payloads if k[:3] == key[:3]]:
                    del self._payloads[old]
                self._payloads[key] = payload
                self._building.pop(key, None)
            return payload
