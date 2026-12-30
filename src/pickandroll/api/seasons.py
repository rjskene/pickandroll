"""The in-season state of each league folder (docs/ADD_DROP.md, phase 1, issue #92).

Routes:

``GET /seasons``
    One row per league folder for the dashboard's Leagues section: name, week, my record,
    this week's opponent, when the snapshot was last read, and any refresh in progress.
``GET /seasons/{league}``
    The season view: settings, the week and the next ones, standings, every roster, my
    matchup, the available players and the league's transactions, and the breakout flag of
    the available players (#95, ``season_flags``) with the signals today's inputs leave silent
    and the flag's thresholds for the explainer (#113).
``POST /seasons/{league}/refresh``
    Reads the league's public sources (a public league: the prize leagues) in the background;
    ``?wait=true`` returns once it is done. One refresh runs at a time per league, and each
    within :data:`REFRESH_DEADLINE` (#166). A private league answers ``409`` with what to do.
    Yahoo's rate limit answers ``503`` with a ``Retry-After`` header, any other failure ``502``;
    the next refresh resumes at the page the limit stopped (#180).
``POST /seasons/{league}/snapshot``
    The extension's reads of a private league: whole pages (``{url, html}``, parsed here by
    the same parsers) or parts already parsed (``{key, data}``).
    My own team page also gives my pending trade offers, kept apart in ``season/trades.json``
    (#535, ``season_offers``); one posted with ``only: "trades"``, and an offer's own page, give
    those alone.
``GET /seasons/{league}/trades``
    My pending trade offers, to me and from me, as last read, those that left, and the pages a
    routine's pass opens to read them; an offer whose page was read has the players I would
    ``give`` and ``get``, named in ``players``, and each offer to me its verdict (#536): ``verdict`` is the one in
    force, ``last_verdict`` one whose inputs changed since, only to show.
``POST /seasons/{league}/trades/judge``
    A verdict on every open offer to me that has none in force: accept, counter or reject
    (``season.offers``), kept beside it, with the phone alerts not sent yet;
    ``POST /seasons/{league}/trades/{trid}/alerted?judged=`` marks one sent.
``GET /seasons/{league}/moves``
    Every available player's best move this week and over the next three, and the recommended
    moves under the weekly add limit (#94, ``season_moves``); ``?system=yahoo`` for Yahoo's
    projection, ``?system=blend`` for the blend of the two (#152), the knob file's system
    (``api.season_knobs``) when the route names none.
``GET /seasons/{league}/moves/{player}``
    The move drawer: adding ``player`` (for ``?drop=``) per category on both horizons, with
    every other drop and the best other adds.
``GET /seasons/{league}/lineup``
    The Lineup view (#107, ``season_lineup``): my recommended starters for each day of a week
    (``?week=``, this one by default) against Yahoo's lineup as read, the games it loses, the
    held slots with who is eligible for them, and first any held player whose status cleared.
``GET /seasons/{league}/lineup/steps``
    The lineup executor's steps for ``?date=`` (today by default; #170, ``season_autopilot``):
    the legal changes from Yahoo's lineup as read to one that starts the recommended players,
    with each player's tip-off; none when the mode is off, STOP is on or the day is closed.
``GET /seasons/{league}/autopilot``, ``POST /seasons/{league}/autopilot/lineup``
    The executor's mode, STOP, the live check and its runs; a run appended to the league's log
    (``data/leagues/<id>/autopilot/<date>.json``). ``PUT /leagues/{league}/lineups`` sets the
    mode, the dashboard's own click; ``live`` waits for the dry run.
``GET /autopilot/queue``, ``POST /autopilot/queue/build``, ``POST /autopilot/queue/{id}/strike``,
``PUT /autopilot/queue/settings``
    The moves executor's queue (#171, ``season_queue``): built from the day's moves solves in the
    decision log, never solved; the user's veto and execute time. ``GET`` and ``POST
    /seasons/{league}/autopilot/moves``, ``GET …/moves/due``: the league's Queue card, its pass
    log under ``moves`` and the entries due for the extension, with the IL moves their open-spot
    claims need first (``il_first``, #214) and the held drops its churns need first
    (``drop_first``, #221 part 3); ``POST /seasons/{league}/autopilot/il`` and ``…/drop`` log
    those under ``il`` and ``drop``; ``PUT /leagues/{league}/moves`` sets the mode and the user's cap. ``GET
    /autopilot/start-active/due`` and ``POST /seasons/{league}/autopilot/start-active``: the
    leagues that want Yahoo's Start Active Players for the rest of the week and the runs' log
    under ``start_active`` (#215).
``GET /seasons/{league}/decisions``
    The decision log (#125, ``season_decisions``): every moves and strategy solve of the days
    ``?from=``..``?to=`` (the last week by default) and my moves of those days from the
    transactions page, each matched to the latest solve before it.
``GET /seasons/{league}/strategy``
    The Strategy panel (#110, ``season_strategy``): today's run of the strategy engine, the
    recommended set at each weight of this week against the rest of the season, from the exact
    search and the linear program; never solves (``not_solved`` until a POST).
``POST /seasons/{league}/strategy``
    Start that run (``?pool=`` 30 by default, up to 60, ``?weights=``, ``?lock=`` players never
    dropped, ``?program_only=true`` for the linear program with the search as its fallback only,
    ``?wait=true`` to answer once it is done).
``POST /seasons/{league}/trade``
    The Trade card (#96, ``season_trades``): a proposal between my roster and one other team's
    (``{team, give, get}``, players by Yahoo id), both sides before and after on the moves'
    horizons, each resulting roster's slots, the traded players' games and the margin that
    leaves the trade neutral on my side. Nothing is proposed or sent to Yahoo.
``POST /seasons/{league}/record``
    The weekly recorder (#97, ``season_record``): a finished week's standings, each team's
    totals, games and result, the matchups and the drafted players' season lines, written to
    ``season/weeks/<week>.json``; ``?week=`` for a past week, by default the latest one over.
    Recording a week again writes only what changed. A private league answers ``409`` with the
    pages still to open in the user's Chrome.
``GET /seasons/{league}/weeks``
    The recorded weeks: my opponent, result and place after each (``/weeks/{week}``: a record).
``GET /seasons/{league}/scorecard``
    The Monday scorecard (#126, ``season_scorecard``): the league's recorded weeks to ``?week=``
    (the last recorded by default), each against the decision log's projection of it, my moves
    of each matched to the solve before them, the season to date and the odds' calibration.
``GET /seasons/scorecard``
    Every league's scorecard of ``?week=`` (the last any league recorded), the odds pooled over
    the public leagues that projected it (the private league apart), and the week as markdown
    for the AUTOPILOT tracker (#127). Unless ``?system=`` names one, both score each week on the
    system in force when it began (#152): the knob file's for the league, as the decision log
    recorded it, so a change of system scores its first week on the old one for both halves.
``POST /autopilot/monday``
    The Monday hill-climb step (#152, ``season_hillclimb``): the verdicts due, at most one knob
    change from the rule table, written to the knob file with the Monday note and the Monday's
    comment for #127 (``comment``: counts and ratios, leagues by id, no team or league name, no
    projection number); once a Monday (``?force=true`` undoes that Monday's change and runs
    again), ``?dry_run=true`` writes nothing.
``GET /history``
    Every move and trade in every league, the private one too, newest first, with why each was
    made and how it came out (#334, ``season_history``); ``?league=``, ``?from=`` and ``?to=``
    narrow it. It joins what is already on disk and writes nothing.
``GET /flags/digest``
    The day's breakout flags across every league with a season: each league's flagged players
    with their evidence, and the digest as markdown for a public issue (leagues by id, no team
    or league names, no number derived from Basketball Monster).

Storage, all under ``data/`` and never committed: ``data/leagues/<id>/season/state.json`` holds
the latest read of every part with its time and source, and every refresh or snapshot is kept
as ``season/snapshots/<UTC time>-<source>.json``. The matchup weeks are the same for every league
of the season, so their calendar is shared in ``data/leagues/_shared/season/calendar.json``; the
NBA schedule is cached by date in ``data/schedule/``.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import logging
import math
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import Executor, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, tzinfo
from pathlib import Path
from typing import Any, Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from fastapi import Path as FastPath
from pydantic import BaseModel, Field, ValidationError

from ..projections.names import normalize_name
from ..season import (
    EXTENSION,
    PUBLIC,
    YAHOO_WEEK,
    Calendar,
    Part,
    Player,
    Season,
    SeasonSettings,
    Transaction,
    Week,
    build_calendar,
    fills,
    lineup_key,
    matchup_key,
    merge_part,
    monday_of,
    mondays,
    pairings_key,
    roster_key,
    unpaired_matchups,
)
from ..season import autopilot as qa
from ..season import moves as mv
from ..season import offers as of
from ..season import record as season_rec
from ..season import spread as season_spread
from ..season import status as st
from ..season import weekly as wk
from ..sources import boxscores
from ..sources import schedule as nba_schedule
from ..sources.yahoo import pages, public
from . import (
    leagues,
    routine_runs,
    season_approvals,
    season_approve_run,
    season_autopilot,
    season_cantcut,
    season_decisions,
    season_fixes,
    season_flags,
    season_hillclimb,
    season_history,
    season_inputs,
    season_knobs,
    season_lineup,
    season_lineup_moves,
    season_matchup,
    season_moves,
    season_obvious,
    season_offers,
    season_outlook,
    season_passes,
    season_picks,
    season_pretip,
    season_private,
    season_progress,
    season_queue,
    season_reads,
    season_record,
    season_schedule,
    season_scorecard,
    season_status,
    season_strategy,
    season_tipcheck,
    season_trades,
    season_verdicts,
    sim_bids,
)
from .season_week import (
    BBM_NEXT_WEEK,
    BBM_ROS,
    BBM_THIS_WEEK,
    DEFAULT_SYSTEM,
    NBA_TZ,
    System,
    exports_in_force,
    week_projection,
)

SEASON_DIR = "season"
STATE = "state.json"
SNAPSHOTS = "snapshots"
SCHEDULE_DIR = "schedule"
CALENDAR = "calendar.json"
#: The weeks a season view looks ahead: this one and the next three (the Moves card's horizon).
WEEKS_AHEAD = 4
#: The NBA's dates (and Yahoo's pages) run on US Eastern time.
TRANSACTIONS_SHOWN = 30
#: The most days of box scores a refresh reads (each a scoreboard and a summary per game): a
#: daily refresh reads one, and a cache begun late catches up over a few refreshes.
BOX_DAYS = 14

FetchFactory = Callable[[], public.Fetch]
#: The server's own log, where uvicorn writes beside its access lines (which carry no times
#: and no app lines): each refresh's start and end, with its time (#153).
LOG = logging.getLogger("uvicorn.error")


# --------------------------------------------------------------------------- storage
def season_dir(data_dir: Path, league: str) -> Path:
    return leagues.league_dir(data_dir, league) / SEASON_DIR


def calendar_path(data_dir: Path) -> Path:
    return data_dir / leagues.LEAGUES_DIR / leagues.SHARED / SEASON_DIR / CALENDAR


def base_settings(data_dir: Path, league: str) -> tuple[SeasonSettings, bool]:
    """The league folder's settings as a season's base, and whether Yahoo serves the league
    publicly (``"public": false`` in settings.json marks a private league)."""
    s = leagues.load_settings(data_dir, league)
    cats = leagues.league_cats(s)
    return (
        SeasonSettings(
            league=str(league),
            scoring=s["scoring"],
            cats=tuple(c.value for c in cats) if cats else ("fpts",),
            roster=tuple(str(x) for x in s.get("roster") or ()),
            num_teams=int(s.get("num_teams") or 12),
            my_team_id=s.get("my_team_id"),
            points=s.get("points"),
            name=s.get("name"),
        ),
        bool(s.get("public", True)),
    )


def load_parts(data_dir: Path, league: str) -> dict[str, Part]:
    path = season_dir(data_dir, league) / STATE
    try:
        raw = json.loads(path.read_text())
    except FileNotFoundError:
        return {}
    except ValueError as exc:
        raise HTTPException(500, f"{path}: {exc}") from exc
    return {key: Part.from_dict(key, d) for key, d in (raw.get("parts") or {}).items()}


def _write_json(path: Path, body: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(body, separators=(",", ":")))
    tmp.replace(path)


#: A day's lineup is kept this long: this week's and last week's days.
LINEUP_KEPT = timedelta(days=14)


def save(
    data_dir: Path,
    league: str,
    parts: dict[str, Part],
    received: list[Part],
    source: str,
    now: datetime,
) -> None:
    """The season's parts, less the matchup pages whose teams were misread
    (``unpaired_matchups``) and the lineup pages older than :data:`LINEUP_KEPT` at ``now`` (the
    service's clock), and a snapshot of what was received, named for when it was written."""
    misread = unpaired_matchups(parts)
    parts = {k: p for k, p in parts.items() if k not in misread}
    folder = season_dir(data_dir, league)
    oldest = (now - LINEUP_KEPT).date().isoformat()
    parts = {k: p for k, p in parts.items() if not (k.startswith("lineup/") and k[-10:] < oldest)}
    _write_json(
        folder / STATE, {"league": league, "parts": {k: p.to_dict() for k, p in parts.items()}}
    )
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    _write_json(
        folder / SNAPSHOTS / f"{stamp}-{source}.json",
        {
            "received_at": datetime.now(UTC).isoformat(),
            "source": source,
            "parts": {p.key: p.to_dict() for p in received},
        },
    )


#: A page's look at the moves (#240): ``source=page`` on the route, the web's flag only.
PAGE = "page"
#: Why a page's answer is an older one while the moves of newer inputs are solved (#240).
STALE_REASON = "inputs newer than this answer; solving"
#: A page's look with no answer of today kept (#306): it never waits on the solve.
SOLVING_REASON = "no answer of today yet; solving"
#: How often a waiting moves route looks whether its client is still there (#306), seconds.
CLIENT_POLL_S = 1.0


class Abandoned(Exception):
    """A moves solve stopped because its client went (#306): never kept, the next call solves."""


#: The page's solves run here, one at a time, never on the process pool from the route (#240).
_PAGE_SOLVES = ThreadPoolExecutor(max_workers=1, thread_name_prefix="moves-page")


def nba_today(now: datetime) -> date:
    return now.astimezone(NBA_TZ).date()


def _iso(at: datetime | None) -> str | None:
    return None if at is None else at.isoformat(timespec="seconds")


# --------------------------------------------------------------------------- refresh jobs
#: How long a public refresh may run, in seconds (#166): checked before every read and between
#: the steps, and by everything that reads the job. Past it the job ends failed, naming the step,
#: the page and the time it ran, and the league's next refresh can start. A read in flight
#: finishes or times out on its own socket timeout (``public.HttpFetch``); the step it cut is not
#: retried in the same job.
REFRESH_DEADLINE = 300.0
#: The seconds a refresh keeps for its reads after a backoff on Yahoo's rate limit: a wait that
#: would leave less before the deadline is not slept and the read gives up (#180).
WAIT_MARGIN = 30.0
#: How long the Yahoo pages of a refresh the rate limit ended are kept for the league's next one
#: (#180): a page read longer ago is read again.
HOLD = timedelta(minutes=60)
#: Who ``armed.json`` says set a moves mode from the Queue screen's one switch (#205); the
#: Queue card's single switch records ``dashboard``.
EVERY_LEAGUE = "dashboard: every league"
#: The evening routine's pass is a moves pass (#209): the evening sets no lineup.
EVENING_MOVES_ONLY = "the evening pass is a moves pass"
TIP_LINEUPS_ONLY = "a tip-off check is a lineup pass"


class RefreshDeadline(BaseException):
    """A refresh past its deadline. Like ``asyncio.CancelledError``, a ``BaseException``: the
    refresh's broad handlers (a flag input, a box score day, a schedule date) let it through,
    since the deadline ends the job and is never one more warning."""


@dataclass
class RefreshJob:
    league: str
    status: str = "running"
    step: str = "starting"
    done: int = 0
    total: int = 0
    started_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    finished_at: datetime | None = None
    error: str | None = None
    #: What failed without failing the job: the breakout flag's inputs, by input, and the
    #: matchup pages skipped.
    warnings: dict[str, str] = field(default_factory=dict)
    #: The seconds the job may run (a public refresh's :data:`REFRESH_DEADLINE`, #166); None
    #: for none.
    deadline: float | None = None
    #: The last page the job read, for the deadline's reason.
    page: str | None = None
    #: Yahoo's rate limit ended the job (#180), and the seconds before Yahoo may be read again.
    rate_limited: bool = False
    retry_after: float | None = None
    #: The Yahoo pages kept for the league's next refresh when the limit ended the job, and the
    #: pages this job took from an earlier one's instead of reading them (#180).
    held: int = 0
    resumed: int = 0
    _began: float = field(default_factory=time.monotonic, repr=False, compare=False)
    _ending: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)
    _ended: threading.Event = field(default_factory=threading.Event, repr=False, compare=False)

    def elapsed(self) -> float:
        """The seconds since the job began."""
        return time.monotonic() - self._began

    def overdue(self) -> bool:
        return self.deadline is not None and self.elapsed() > self.deadline

    def late(self) -> str:
        """The deadline's reason: the step and the page the job was on, and the time it ran."""
        page = f", reading {self.page}" if self.page else ""
        return (
            f"past the {self.deadline:g}-second deadline after {self.elapsed():.0f} s: at "
            f"{self.step}{page}"
        )

    def check(self) -> None:
        """Raise :class:`RefreshDeadline` once the job is past its deadline."""
        if self.overdue():
            raise RefreshDeadline(self.late())

    def at(self, step: str) -> None:
        """Go on to ``step``, the deadline allowing."""
        self.check()
        self.step = step

    def may_wait(self, seconds: float) -> bool:
        """Whether a backoff of ``seconds`` on Yahoo's rate limit still leaves
        :data:`WAIT_MARGIN` before the deadline (#180)."""
        return self.deadline is None or self.elapsed() + seconds + WAIT_MARGIN <= self.deadline

    def end(
        self,
        status: str,
        error: str | None = None,
        log: Callable[[RefreshJob], None] | None = None,
        **fields: Any,
    ) -> bool:
        """End the job once: the first end sets ``status``, ``error``, ``fields`` and the time
        and says so; a later one (a stalled worker's, after the deadline ended its job) changes
        nothing. The first end calls ``log`` with the ended job before it wakes whoever waits on
        it (#396): a waiter, and a reader of the refresh log after it, always find the end line."""
        with self._ending:
            if self.finished_at is not None:
                return False
            for name, value in fields.items():
                setattr(self, name, value)
            self.status, self.error, self.finished_at = status, error, datetime.now(UTC)
            try:
                if log is not None:
                    log(self)
            finally:
                self._ended.set()
            return True

    def wait(self, timeout: float) -> bool:
        """Wait up to ``timeout`` seconds for the job to end; whether it has."""
        return self._ended.wait(timeout)

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "step": self.step,
            "done": self.done,
            "total": self.total,
            "started_at": self.started_at.isoformat(),
            "finished_at": self.finished_at.isoformat() if self.finished_at else None,
            "error": self.error,
            "warnings": self.warnings,
            "page": self.page,
            "rate_limited": self.rate_limited,
            "retry_after": self.retry_after,
            "held": self.held,
            "resumed": self.resumed,
        }


class Hold:
    """The Yahoo pages a refresh reads, kept for the league's next refresh when the rate limit
    ends it (#180): by URL, gzipped, each with the time it was read. The next refresh takes a
    page an earlier one read within :data:`HOLD` from here and reads the rest, from the page the
    limit stopped on; its parts carry their own page's read time (:meth:`stamp`). A page read
    twice in one refresh is read twice, as before. Nothing reaches the season until a refresh
    completes, so the state never mixes a half-read. In memory only, never on disk: an API
    restart starts clean, at the first page."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        self.clock = clock
        #: The pages earlier refreshes read, and the ones this one read.
        self.earlier: dict[str, tuple[datetime, bytes]] = {}
        self.pages: dict[str, tuple[datetime, bytes]] = {}
        #: The earlier pages taken instead of read.
        self.taken: set[str] = set()
        self._read_at: datetime | None = None

    def wrap(self, fetch: public.Fetch) -> public.Fetch:
        """``fetch`` through the hold: an earlier page still fresh comes from here, any other
        is read and, a Yahoo page, kept."""

        def read(url: str) -> str:
            kept = self.earlier.get(url)
            if kept is not None and self.clock() - kept[0] <= HOLD:
                self._read_at = kept[0]
                self.taken.add(url)
                return gzip.decompress(kept[1]).decode("utf-8")
            text = fetch(url)
            self._read_at = self.clock()
            if public.is_yahoo(url):
                self.pages[url] = (self._read_at, gzip.compress(text.encode("utf-8")))
            return text

        return read

    def stamp(self) -> datetime:
        """When the page last returned was read: the stamp of the part built from it."""
        return self._read_at or self.clock()

    def kept(self) -> Hold:
        """The pages still fresh, earlier ones and this refresh's, for the next refresh."""
        out = Hold(self.clock)
        now = self.clock()
        pages = {**self.earlier, **self.pages}
        out.earlier = {u: v for u, v in pages.items() if now - v[0] <= HOLD}
        return out

    def until(self) -> datetime | None:
        """When the oldest page kept is too old to take."""
        times = [t for t, _ in self.earlier.values()]
        return min(times) + HOLD if times else None


def log_refresh(data_dir: Path, job: RefreshJob) -> None:
    """A refresh job's start or end, with when it was written, appended to the league's refresh
    log (``season_status.REFRESHES``) and a line in the server's log. The light reads the last
    one after a restart, and a start with no end is a refresh that never finished (#153)."""
    line = {"at": datetime.now(UTC).isoformat(), "league": job.league, **job.to_dict()}
    path = season_dir(data_dir, job.league) / season_status.REFRESHES
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a") as f:
            f.write(json.dumps(line, separators=(",", ":")) + "\n")
    except OSError as exc:
        LOG.warning("refresh %s: the job was not logged: %s", job.league, exc)
    LOG.info(
        "%s refresh %s %s at %s %d/%d%s",
        line["at"],
        job.league,
        job.status,
        job.step,
        job.done,
        job.total,
        f": {job.error}" if job.error else "",
    )


def _pairs(stamp: Any) -> Iterator[tuple[str, int]]:
    """The (file name, time) pairs of a nested stamp (``season_flags.stamp``), the missing left
    out: the moves stamp's own shape."""
    if isinstance(stamp, tuple) and len(stamp) == 2 and isinstance(stamp[0], str):
        yield stamp
    elif isinstance(stamp, tuple):
        for x in stamp:
            yield from _pairs(x)


def retry_after(seconds: float | None) -> dict[str, str]:
    """The ``Retry-After`` header of a 503 on Yahoo's rate limit (#180), the cool-off's length
    when Yahoo named none."""
    return {"Retry-After": str(math.ceil(seconds if seconds is not None else public.COOL_OFF))}


def deadlined(fetch: public.Fetch, job: RefreshJob) -> public.Fetch:
    """``fetch`` for ``job``: each read first checks the job's deadline and then notes its
    page (#166)."""

    def read(url: str) -> str:
        job.check()
        job.page = url
        return fetch(url)

    return read


class SeasonService:
    def __init__(
        self,
        data_dir: Path,
        fetch_factory: FetchFactory,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.data_dir = data_dir
        self.fetch_factory = fetch_factory
        #: Now, for the NBA date the views count games from (tests pin it).
        self.clock = clock
        #: The Mac's clock, the daily routine's day and due time (#153); None: the system's.
        self.local_tz: tzinfo | None = None
        self.jobs: dict[str, RefreshJob] = {}
        #: Each league's Yahoo pages kept from a refresh the rate limit ended (#180).
        self.held: dict[str, Hold] = {}
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()
        #: One reader of ESPN's box scores at a time: two refreshes read a date once (#126).
        self._box_lock = threading.Lock()
        #: What the box scores' last read raised, by its day (#551, ``season_inputs``): a refresh
        #: goes on without an input, so the daily's ``inputs`` step names it.
        self.input_errors: dict[str, dict[str, str]] = {}
        #: One check of the schedule at a time: two refreshes make a day's one check once (#556).
        self._schedule_lock = threading.Lock()
        #: One writer of the ESPN ids the scorecards match.
        self._ids_lock = threading.Lock()
        self.moves_cache = season_moves.MovesCache()
        #: The armed leagues' recommended gains up to yesterday, by (today, scoring): the add
        #: reserve's price (#436). Yesterday's logs are closed, so a day's pool never changes.
        self._typicals: dict[tuple[date, str], list[float]] = {}
        #: When each kept moves answer was made, by its cache key (#240).
        self._moves_at: dict[tuple[Any, ...], datetime] = {}
        #: The page solves started and not done, by key: at most one a key (#240).
        self._page_solving: set[tuple[Any, ...]] = set()
        self._page_lock = threading.Lock()
        #: The Built each kept moves answer was solved on (#360: its activations chosen on the
        #: queue's score), by the answer's key; and the day's activations by league and day.
        self._solved_on: dict[tuple[Any, ...], season_moves.Built] = {}
        self._activations: dict[tuple[str, date], dict[int, int]] = {}
        #: Where a page's solve runs (tests run it at once).
        self.page_solves: Executor = _PAGE_SOLVES
        #: The player pool the last tip-off check read, and when (#560): the pickup's, never saved.
        self.tip_pool: tuple[datetime, dict[int, str | None]] | None = None
        self.flags_cache = season_moves.MovesCache()
        self.strategy_runs = season_strategy.Runs()
        #: The strategy engine's programs run in the background process pool; 1: in process.
        self.strategy_workers: int | None = None

    def lock(self, league: str) -> threading.Lock:
        with self._guard:
            return self._locks.setdefault(league, threading.Lock())

    # ------------------------------------------------------------------ reading
    def season(self, league: str) -> Season:
        base, _ = self._base(league)
        return Season.from_parts(base, load_parts(self.data_dir, league))

    def _base(self, league: str) -> tuple[SeasonSettings, bool]:
        try:
            return base_settings(self.data_dir, league)
        except leagues.LeagueError as exc:
            raise HTTPException(404, str(exc)) from exc

    def summary(self, league: str) -> dict[str, Any]:
        base, is_public = self._base(league)
        parts = load_parts(self.data_dir, league)
        season = Season.from_parts(base, parts)
        out = _summary(season, is_public, bool(parts), self.job(league))
        if not parts:
            return out
        # The landing grid's card (#108): the week's score, the adds left and the flags.
        today = nba_today(self.clock())
        week = season.current(today)
        older = season_reads.older_reads(self.data_dir, league, week.start) if week else ()
        out |= _glance(season, today, older)
        out["funds"] = self._funds(league, season, today, older)
        if out["funds"] is not None:
            out["adds"] = out["funds"]["adds"]
        try:
            players, flags, _ = self._flags(league)
            out["flags"] = dict(Counter(f.level for _, f in season_flags.flagged(players, flags)))
        except Exception as exc:  # noqa: BLE001 - the card reads without its flags
            out["flags"] = None
            out["flags_error"] = f"{type(exc).__name__}: {exc}"
        return out

    def _funds(
        self,
        league: str,
        season: Season,
        today: date,
        older: Sequence[Sequence[Transaction]] = (),
    ) -> dict[str, Any] | None:
        """The league's dollars and adds left (#333), the one count of the league list and the
        Queue: claims the transactions now settle are out, since the count already has them.
        None when the queue's files do not read."""
        since = today - timedelta(days=season_queue.PENDING_DAYS)
        try:
            queues = [
                q
                for d in season_queue.days(self.data_dir)
                if since <= d <= today and (q := season_queue.read(self.data_dir, d)) is not None
            ]
        except season_queue.QueueError:
            return None
        claims = season_queue.pending(queues, league)
        settled = season_queue.resolutions(season, claims, today)
        open_ = [c for c in claims if c["id"] not in settled]
        return season_queue.funds(season, open_, today, older)

    def view(self, league: str) -> dict[str, Any]:
        base, is_public = self._base(league)
        parts = load_parts(self.data_dir, league)
        season = Season.from_parts(base, parts)
        today = nba_today(self.clock())
        try:
            _, flags, inputs = self._flags(league)
            flag_view = {
                "flags": season_flags.payload(flags),
                "flag_inputs": {**inputs, "silent": season_flags.silent(inputs)},
            }
        except Exception as exc:  # noqa: BLE001 - the season reads without its flags
            flag_view = {"flags": {}, "flag_inputs": {"error": f"{type(exc).__name__}: {exc}"}}
        # The explainer's thresholds come from the flag itself, never from copies in the web.
        flag_view["flag_config"] = season_flags.config()
        return {
            **_summary(season, is_public, bool(parts), self.job(league)),
            **_view(season, today),
            "trades": self.trades_view(league),
            "week_projection": week_projection(
                season,
                today,
                self.data_dir,
                WEEKS_AHEAD,
                self._returns(season),
                self._played(league, today),
                season_spread.noise_of(season_knobs.for_league(self.data_dir, league)),
            ),
            **flag_view,
        }

    def _played(self, league: str, today: date) -> Callable[[System, Mapping[int, Player]], System]:
        """Basketball Monster's line as the league's weeks play it (#486: blended toward recent
        form under the league's knobs, ``season_moves.played_bbm``)."""
        knobs = season_knobs.for_league(self.data_dir, league)

        def played(bbm: System, players: Mapping[int, Player]) -> System:
            return season_moves.played_bbm(bbm, self.data_dir, players, knobs, today)[0]

        return played

    def _returns(self, season: Season) -> dict[int, date]:
        """The return dates of every rostered player of ``season`` listed O or INJ (#485)."""
        members = [
            (sp.player.yahoo_id, sp.player) for spots in season.rosters.values() for sp in spots
        ]
        return season_moves.return_dates(self.data_dir, members)

    # ------------------------------------------------------------------ breakout flags
    def _flags(
        self, league: str
    ) -> tuple[list[season_flags.fl.Pickup], dict[int, season_flags.fl.Flag], dict[str, Any]]:
        """The league's flags, made again when its state or a flag input changes, or the day."""
        base, _ = self._base(league)
        now = self.clock()
        today = nba_today(now)
        state = season_dir(self.data_dir, league) / STATE
        stamp = (
            state.stat().st_mtime_ns if state.exists() else None,
            season_flags.stamp(self.data_dir, today),
        )

        def make() -> Any:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            return season_flags.league_flags(season, today, self.data_dir, now)

        return self.flags_cache.get((league, "flags", "flags", today, stamp), make)

    def digest(self) -> dict[str, Any]:
        """Every league's flagged players with their evidence, and the digest as markdown."""
        now = self.clock()
        today = nba_today(now)
        rows: list[dict[str, Any]] = []
        lineups: list[dict[str, Any]] = []
        lineup_lines: list[str] = []
        cleared_lines: list[str] = []
        trade_lines: list[str] = []
        shown: list[tuple[str, list[tuple[season_flags.fl.Pickup, season_flags.fl.Flag]]]] = []
        skipped: list[dict[str, str]] = []
        inputs: dict[str, Any] | None = None
        for league in leagues.leagues(self.data_dir):
            try:
                base, _ = base_settings(self.data_dir, league)
            except leagues.LeagueError as exc:
                skipped.append({"league": league, "reason": str(exc)})
                continue
            parts = load_parts(self.data_dir, league)
            if not parts:
                skipped.append({"league": league, "reason": NO_SEASON})
                continue
            try:
                name = Season.from_parts(base, parts).settings.name
                players, flags, inputs = self._flags(league)
            except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
                skipped.append({"league": league, "reason": f"{type(exc).__name__}: {exc}"})
                continue
            top = season_flags.flagged(players, flags)
            rows.append(season_flags.digest_league(league, name, top))
            shown.append((league, top))
            line = self._lineup_line(league, today)
            if line.get("line"):
                lineup_lines.append(line["line"])
            if line.get("cleared_line"):
                cleared_lines.append(line["cleared_line"])
            lineups.append({"league": league, **line})
            try:
                trade_lines += self._trade_lines(league)
            except Exception:  # the digest goes out without the league's offers
                LOG.exception("the trade lines of league %s failed", league)
        notes = season_flags.stale(inputs, now) if inputs is not None else []
        # The markdown is public: a league's own failure text stays in the JSON.
        unread = [(x["league"], _public_reason(x["reason"])) for x in skipped]
        markdown = season_flags.fl.digest_markdown(today, shown, notes, unread)
        executor = season_autopilot.digest_lines(self.data_dir, self._lineup_modes(), now)
        executor += season_autopilot.comeback_digest_lines(
            self.data_dir,
            # The digest is a public issue: an approved comeback of the private league (#565)
            # names its roster, and is pushed to the user alone.
            [lg for lg in leagues.leagues(self.data_dir) if not self._is_private(lg)],
            today,
            season_autopilot.last_digest(season_status.routine_marker(self.data_dir), now),
        )
        moves_executor = season_autopilot.moves_digest_lines(
            self.data_dir,
            self._modes(leagues.MOVES),
            season_queue.latest(self.data_dir, today),
            now,
        )
        # The placed claims judged again and cancelled (#345): the user's to cancel by hand.
        moves_executor += season_autopilot.cancel_digest_lines(self.data_dir, today)
        return {
            "date": today.isoformat(),
            "generated_at": now.isoformat(),
            "inputs": inputs,
            "notes": notes,
            "leagues": rows,
            "skipped": skipped,
            "lineups": lineups,
            "executor": executor,
            "moves_executor": moves_executor,
            "trades": trade_lines,
            "markdown": markdown
            + season_lineup.digest_section([*cleared_lines, *executor, *lineup_lines])
            + season_autopilot.moves_digest_section(moves_executor)
            + season_verdicts.digest_section(trade_lines),
        }

    def _lineup_modes(self) -> dict[str, dict[str, Any]]:
        """Every league's lineup executor mode (#170)."""
        return self._modes(leagues.LINEUPS)

    def _lineup_line(self, league: str, today: date) -> dict[str, Any]:
        """A league's lineup for the digest: today's and tomorrow's games lost as set and the
        line saying so (None when nothing is lost or nothing was read), and the line naming a
        held player whose status cleared; the failure, if any, stays in the JSON."""
        try:
            out = self.lineup(league, None, None)
        except HTTPException as exc:
            return {"line": None, "error": str(exc.detail)}
        except Exception as exc:  # noqa: BLE001 - a lineup's failure leaves the digest
            return {"line": None, "error": f"{type(exc).__name__}: {exc}"}
        last = today + timedelta(days=season_lineup.DIGEST_DAYS - 1)
        days = [d for d in out["days"] if not d["past"] and d["date"] <= last.isoformat()]
        return {
            "line": season_lineup.digest_line(league, out, today),
            "lost": sum(d["lost"] or 0 for d in days),
            "unread": [d["date"] for d in days if d["yahoo"] is None],
            "cleared": [a for a in out["alerts"] if a["kind"] == "cleared"],
            "cleared_line": season_lineup.cleared_line(league, out),
        }

    def _flag_inputs(self, job: RefreshJob, fetch: public.Fetch, today: date) -> None:
        """Read the flag's network inputs; a failure is a warning on the job, never its end."""
        try:
            job.warnings |= season_flags.read_inputs(self.data_dir, fetch, today, self.clock())
        except Exception as exc:  # noqa: BLE001 - a flag input is not worth a failed refresh
            job.warnings["flag inputs"] = f"{type(exc).__name__}: {exc}"

    def _box_scores(
        self, job: RefreshJob, fetch: public.Fetch, today: date, calendar: Calendar | None
    ) -> None:
        """Cache the final box scores the scorecard's realized values read (#126): each day of
        the season to yesterday not cached yet, oldest first, at most :data:`BOX_DAYS` a
        refresh. What is not read is a warning on the job, never its end."""
        days = _played_days(calendar, today)
        errors: dict[str, str] = {}
        try:
            with self._box_lock:
                read = boxscores.read_days(
                    days,
                    fetch,
                    self.data_dir / season_scorecard.BOXSCORES_DIR,
                    self.clock(),
                    BOX_DAYS,
                    errors,
                )
        except Exception as exc:  # noqa: BLE001 - the box scores are not worth a failed refresh
            job.warnings["box scores"] = f"{type(exc).__name__}: {exc}"
            self.input_errors[season_inputs.BOX_SCORES] = {"": job.warnings["box scores"]}
            return
        self.input_errors[season_inputs.BOX_SCORES] = errors
        left = [
            f"{len(read[k])} {words}"
            for k, words in (("failed", "failed"), ("left", "left for the next refresh"))
            if read[k]
        ]
        if left:
            job.warnings["box scores"] = "days " + ", ".join(left)

    def inputs(self) -> dict[str, Any]:
        """Whether the return dates, the box scores and the schedule are fresh (#551, #556,
        ``season_inputs``); reads files only."""
        now = self.clock()
        today = nba_today(now)
        return season_inputs.payload(
            self.data_dir,
            self.data_dir / season_scorecard.BOXSCORES_DIR,
            self.data_dir / SCHEDULE_DIR,
            _played_days(self._cached_calendar(), today),
            now,
            self.input_errors,
        )

    def _record_adds(self, league: str, today: date) -> None:
        """Keep the pool's Yahoo-wide adds read today, the adds history every league shares."""
        try:
            season = self.season(league)
            adds = season_flags.pool_adds(season, today)
            if adds:
                season_flags.record_adds(self.data_dir, today, adds, at=self.clock())
        except Exception:  # noqa: BLE001, S110 - the history misses a day's adds, nothing more
            pass

    # ------------------------------------------------------------------ moves
    def _moves_stamp(self, league: str) -> tuple[Any, ...]:
        """What the moves of a league depend on beyond the day: the state file, the projection
        exports (an O's return date is the weekly one's), the knob file (#152) and Yahoo's
        can't-cut list (#220)."""
        files = [
            season_dir(self.data_dir, league) / STATE,
            self.data_dir / "aliases.json",
            season_knobs.autopilot_dir(self.data_dir) / season_knobs.KNOBS_FILE,
            season_cantcut.path_of(self.data_dir, league),
            # The user's picks (#434): a pick set or removed solves again.
            season_picks.path_of(self.data_dir),
        ]
        for pattern in (*BBM_ROS, BBM_THIS_WEEK, BBM_NEXT_WEEK):
            files += sorted(self.data_dir.glob(pattern))
        stamp = tuple((f.name, f.stat().st_mtime_ns) for f in files if f.exists())
        # The breakout flags' inputs (#435): a flag lifts a line in the solve.
        stamp += tuple(_pairs(season_flags.stamp(self.data_dir, nba_today(self.clock()))))
        # The claims placed and open (#360) by their content, not the queue file's time: a queue
        # write that changes no claim never solves again.
        claims = tuple(
            (str(c.get("id")), c.get("add"), c.get("drop"), c.get("from"))
            for c in self._league_claims(league)
        )
        return (*stamp, ("pending", claims)) if claims else stamp

    def _league_claims(self, league: str) -> list[dict[str, Any]]:
        """The league's waiver claims placed in the open days and not resolved (#360): what the
        moves solve counts as pending, once the read says Yahoo's run has not passed them
        (``season_moves.pending_claims``)."""
        today = nba_today(self.clock())
        return [
            e
            for e in self._open_claim_entries(today)
            if e.get("league") == league
            and e.get("outcome") == qa.CLAIMED
            and not e.get("resolved")
        ]

    def _begun(self, today: date) -> frozenset[str]:
        """The teams whose game ``today`` began (#314): the lineups' players who stay put. In the
        lineups' cache keys, so a tip-off passing re-places them."""
        tips = nba_schedule.load_tips(today, self.data_dir / SCHEDULE_DIR)
        return season_lineup.begun_teams(tips, self.clock())

    def _system(self, league: str, system: str | None) -> str:
        """``system``, or when the route names none the one the knob file has in force for
        ``league`` (#152; Basketball Monster's without one)."""
        return system or season_knobs.for_league(self.data_dir, league)["system"]

    def _built(self, league: str, system: str | None) -> season_moves.Built:
        base, _ = self._base(league)
        system = self._system(league, system)
        today = nba_today(self.clock())
        key = (league, system, "built", today, self._moves_stamp(league))

        def make() -> season_moves.Built | None:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            knobs = season_knobs.for_league(self.data_dir, league)
            # Fills first (#515) is the public leagues' alone: the private league's suggestions
            # keep the rules as before, whatever the knob file says.
            private = not leagues.load_settings(self.data_dir, league).get("public", True)
            if private:
                knobs = {**knobs, fills.FILLS_FIRST: False}
            claims = self._league_claims(league)
            # A pick leaves the league once its player is on a team there (#434).
            rostered = [sp.player.yahoo_id for spots in season.rosters.values() for sp in spots]
            picks = season_picks.mark_left(self.data_dir, league, rostered, today)
            # The breakout flags lift a flagged add's line (#435).
            try:
                _, flags, _ = self._flags(league)
            except Exception as exc:  # noqa: BLE001 - the moves solve without the lift
                LOG.warning(
                    "moves of league %s solve without the lift: its flags failed: %s", league, exc
                )
                flags = {}
            # My own players' recent minutes lift their lines where a drop is weighed (#547).
            try:
                minutes = season_flags.roster_minutes(season, self.data_dir, self.clock())
            except Exception as exc:  # noqa: BLE001 - the moves solve without the lift
                LOG.warning("moves of league %s solve without my players' lift: %s", league, exc)
                minutes = {}
            typical = self._typical(base.scoring, today, knobs)
            # The private league plans from the next matchup once this one's adds are spent
            # (#526): its list is the user's to act on when the adds reset.
            return season_moves.build(
                season,
                today,
                self.data_dir,
                system,
                knobs,
                claims,
                picks,
                flags,
                typical,
                plan_ahead=private,
                minutes=minutes,
            )

        built = self.moves_cache.get(key, make)
        if built is None:
            raise HTTPException(409, f"league {league} has no season of my team to move in yet")
        return built

    def moves(
        self,
        league: str,
        system: str | None,
        source: str | None = None,
        entry: bool = False,
        stop: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """``_moves``, with a standard-waivers league's claim at the rival claim rate the settings
        file holds now (#261): read at request time, past the kept solve. ``stop``: the client
        went (#306), the solve stops and raises :class:`Abandoned`."""
        out = self._moves(league, system, source, entry, stop)
        claim = out.get("claim")
        if claim is None:
            return out
        rate = season_queue.rival_claim_rate(self.data_dir)
        return {**out, "claim": mv.priority_claim(claim["priority"], claim["teams"], rate)}

    def _moves(
        self,
        league: str,
        system: str | None,
        source: str | None = None,
        entry: bool = False,
        stop: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """Today's moves on the league's current inputs, solved once a key within the moves
        budget (#306). A solve without ``source`` writes its decision entry; ``entry`` (the
        route's call without a source, the routine's) writes one every call, from the answer kept
        when there was no solve to write it, with that answer's build time (#240 (i)).
        ``source="page"`` (#240): never logged and never waits on a solve: an answer of today
        kept comes back at once with ``stale`` while the solve of the newer inputs runs on the
        page's thread, and with none kept the answer is ``solving`` alone (#306)."""
        system = self._system(league, system)
        today = nba_today(self.clock())
        stamp = self._moves_stamp(league)
        key = (league, system, "moves", today, stamp)
        if source == PAGE:
            kept = self.moves_cache.peek(key)
            if kept is not None:
                return kept
            older = self.moves_cache.latest(key[:3])
            self._solve_later(league, system, key)
            if older is None or older[0][3] != today:
                budget = season_queue.moves_budget_s(self.data_dir)
                return {"solving": {"reason": SOLVING_REASON, "budget_s": budget}}
            # The newest input file's time: the stamp's file entries only, never the open claims'
            # entry (#360), whose second half is the claims, not a time (#438).
            inputs = max((ns for _, ns in stamp if isinstance(ns, int)), default=None)
            stale = {
                "built_at": _iso(self._moves_at.get(older[0])),
                "inputs_at": None
                if inputs is None
                else _iso(datetime.fromtimestamp(inputs / 1e9, UTC)),
                "reason": STALE_REASON,
            }
            return {**older[1], "stale": stale}
        made: list[bool] = []
        out = self._solve_moves(league, system, key, log=True, made=made, stop=stop)
        if entry and not made:
            built = self._solved_on.get(key) or self._built(league, system)
            built_at = _iso(self._moves_at.get(key))
            self._log(
                league,
                lambda at: {**season_decisions.moves_entry(built, out, at), "built_at": built_at},
            )
        return out

    def _solve_moves(
        self,
        league: str,
        system: str,
        key: tuple[Any, ...],
        log: bool,
        made: list[bool] | None = None,
        stop: Callable[[], bool] | None = None,
    ) -> dict[str, Any]:
        """The moves of ``key``, solved once under the cache's gate for it within the moves
        budget (#306, the settings file's ``moves_budget_s``); ``made`` gets True when this call
        solved them, and ``log`` writes the decision entry of that solve. A solve that ``stop``
        ended (the client went) is never kept or logged: it raises :class:`Abandoned`."""
        built = self._built(league, system)

        def make() -> dict[str, Any]:
            budgets: list[mv.Budget] = []

            def budget() -> mv.Budget:
                b = mv.Budget.start(season_queue.moves_budget_s(self.data_dir), stop=stop)
                budgets.append(b)
                return b

            solved, out = season_moves.solve(built, budget)
            if any(b.stopped for b in budgets):
                raise Abandoned(f"league {league}: the client went; the solve stopped")
            # The exports this solve rests on, by their pull times on the Central clock (#355):
            # the key's stamp is their mtimes, so a kept answer names its own inputs.
            out["exports"] = exports_in_force(self.data_dir, season_pretip.CENTRAL)
            # The private league's moves checked as the queue checks a public league's (#494):
            # kept with the answer, so the landing row, the push and the moves view agree.
            if self._is_private(league):
                out["checks"] = self._private_checks(league, solved, out)
            at = self.clock()
            with self._page_lock:
                for old in [k for k in self._moves_at if k[:3] == key[:3]]:
                    del self._moves_at[old]
                    self._solved_on.pop(old, None)
                self._moves_at[key] = at
                self._solved_on[key] = solved
                if out.get("activation") is not None:
                    self._activations[(league, key[3])] = dict(solved.problem.activation)
            if made is not None:
                made.append(True)
            if log:
                self._log(league, lambda at: season_decisions.moves_entry(solved, out, at))
            return out

        return self.moves_cache.get(key, make)

    def _is_private(self, league: str) -> bool:
        """Whether ``league`` is the private league (its settings' ``public`` false)."""
        return not leagues.load_settings(self.data_dir, league).get("public", True)

    def _private_checks(
        self, league: str, built: season_moves.Built, payload: Mapping[str, Any]
    ) -> dict[str, Any]:
        """The private league's moves checked by the queue's own checks (#494); a failure to
        check suggests nothing and says why, never fails the solve."""
        now = self.clock()
        try:
            _, flags, _ = self._flags(league)
            levels = {k: f.level for k, f in flags.items()}
            season = self.season(league)
            return season_private.checks(
                league, built, payload, season, levels, nba_today(now), now
            )
        except Exception as exc:  # noqa: BLE001 - the moves stand; the list says why it is empty
            return season_private.failed(_failure(exc))

    def _solve_later(self, league: str, system: str, key: tuple[Any, ...]) -> None:
        """Solve ``key``'s moves on the page's thread, unless a page solve of it is on already;
        a failure leaves the next look to try again."""
        with self._page_lock:
            if key in self._page_solving:
                return
            self._page_solving.add(key)

        def run() -> None:
            try:
                self._solve_moves(league, system, key, log=False)
            except Exception:  # noqa: BLE001, S110 - the next look solves again
                pass
            finally:
                with self._page_lock:
                    self._page_solving.discard(key)

        self.page_solves.submit(run)

    def _log(self, league: str, entry: Callable[[datetime], dict[str, Any]]) -> None:
        """Keep a finished solve in the decision log (#125); a failure to log loses the entry,
        never the answer."""
        try:
            season_decisions.append(season_dir(self.data_dir, league), entry(self.clock()))
        except Exception:  # noqa: BLE001, S110 - the log misses one solve, nothing more
            pass

    def decisions(self, league: str, start: date | None, end: date | None) -> dict[str, Any]:
        """The decision log (#125): the entries of ``start``..``end`` and my moves in those days,
        each matched to the latest entry before it."""
        base, _ = self._base(league)
        today = nba_today(self.clock())
        season = Season.from_parts(base, load_parts(self.data_dir, league))
        entries = season_decisions.load(season_dir(self.data_dir, league), end)
        return season_decisions.payload(entries, season, today, start, end)

    def best(self, league: str, system: str | None, solve: bool = False) -> dict[str, Any]:
        """The landing grid's best move (#108): from the moves already solved today, or, with
        ``solve``, solved now. Without it nothing is solved: a cold league says so."""
        system = self._system(league, system)
        if solve:
            self.moves(league, system)
        else:
            self._base(league)
        today = nba_today(self.clock())
        stamp = self._moves_stamp(league)
        payload = self.moves_cache.peek((league, system, "moves", today, stamp))
        built = self.moves_cache.peek((league, system, "built", today, stamp))
        if payload is None or built is None:
            return {"league": league, "status": "not_solved", "system": system}
        return {"league": league, **season_moves.best_payload(built, payload)}

    # ------------------------------------------------------------------ strategy
    def strategy(self, league: str, system: str | None) -> dict[str, Any]:
        """Today's strategy run on the league's current inputs; never solves."""
        self._base(league)
        system = self._system(league, system)
        today = nba_today(self.clock())
        run = self.strategy_runs.get(league, system, today, self._moves_stamp(league))
        if run is None:
            return {"league": league, "status": "not_solved", "system": system}
        return {"league": league, **run.payload()}

    def solve_strategy(
        self,
        league: str,
        system: str | None,
        settings: season_strategy.Settings,
        wait: bool = False,
    ) -> dict[str, Any]:
        """Start the strategy run with ``settings`` (or find it), and its payload so far."""
        system = self._system(league, system)
        built = self._built(league, system)
        today = nba_today(self.clock())
        stamp = self._moves_stamp(league)
        mine = {k for k, _ in built.problem.roster}
        settings = season_strategy.Settings(
            settings.pool,
            settings.weights,
            tuple(sorted(k for k in set(settings.keep) if k in mine)),
            settings.program_only,
        )
        run = self.strategy_runs.start(
            league,
            system,
            (today, stamp, settings),
            lambda: season_strategy.Run(
                (today, stamp, settings),
                built,
                lambda: self.moves(league, system),
                settings,
                self.strategy_workers,
                on_solved=lambda run: self._log(
                    league, lambda at: season_decisions.strategy_entry(built, run.payload(), at)
                ),
            ),
        )
        if wait:
            run.done.wait()
        return {"league": league, **run.payload()}

    def matchup(self, league: str, system: str | None) -> dict[str, Any]:
        """The Matchup view (#116): my matchup's scoreboard and what each player adds to it."""
        system = self._system(league, system)
        built = self._built(league, system)
        base, _ = self._base(league)
        today = nba_today(self.clock())
        cache = self.data_dir / season_scorecard.BOXSCORES_DIR
        # The box-score days cached so far (#304): a day landing re-places the week so far.
        box = tuple(sorted(p.name for p in cache.glob("????-??-??.json")))
        begun = self._begun(today)
        key = (league, system, "matchup", today, self._moves_stamp(league), box, begun)

        def make() -> dict[str, Any] | None:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            lines = season_matchup.box_lines(cache, season, today)
            return season_matchup.payload(built, season, today, lines, begun)

        out = self.moves_cache.get(key, make)
        if out is None:
            raise HTTPException(409, f"league {league} has no matchup of my team this week")
        return {"league": league, **out}

    def outlook(self, league: str, system: str | None) -> dict[str, Any]:
        """The Season view (#116): every week left of my season as win odds, each with its
        scoreboard and what my players add to it."""
        system = self._system(league, system)
        built = self._built(league, system)
        base, _ = self._base(league)
        today = nba_today(self.clock())
        begun = self._begun(today)
        key = (league, system, "outlook", today, self._moves_stamp(league), begun)

        def make() -> dict[str, Any] | None:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            return season_outlook.payload(built, season, today, self.data_dir, begun)

        out = self.moves_cache.get(key, make)
        if out is None:
            raise HTTPException(409, f"league {league} has no season of my team to look ahead in")
        return {"league": league, **out}

    # ------------------------------------------------------------------ the lineup executor
    def lineup_steps(
        self, league: str, day: date | None, statuses: Mapping[int, str | None] | None = None
    ) -> dict[str, Any]:
        """The lineup executor's steps for ``day``, today by default (#170): the Lineup view's
        day of its week, never solved again; in a live league with the live guard now
        (``live``, #170 PR 3). ``statuses``: as :meth:`lineup`."""
        base, _ = self._base(league)
        now = self.clock()
        today = nba_today(now)
        day = day or today
        mode = leagues.lineup_mode(self.data_dir, league)
        season = Season.from_parts(base, load_parts(self.data_dir, league))
        weeks = season.calendar.weeks if season.calendar is not None else []
        week = next((w.number for w in weeks if w.start <= day <= w.end), None)
        lineup = None
        if week is not None and base.my_team_id is not None:
            try:
                lineup = self.lineup(league, None, week, statuses)
            except HTTPException as exc:
                if exc.status_code != 404:
                    raise
        tips = nba_schedule.load_tips(day, self.data_dir / SCHEDULE_DIR)
        untimed = nba_schedule.without_tip(day, self.data_dir / SCHEDULE_DIR)
        stop = season_autopilot.stopped(self.data_dir)
        live = (
            season_autopilot.live_check(self.data_dir, league, mode)
            if mode["mode"] == "live"
            else None
        )
        wanted = lineup is not None and any(
            a.get("kind") == "cleared" and a.get("drop") is not None for a in lineup["alerts"]
        )
        comeback = None if stop else self._comeback_gate(league, today, wanted)
        return season_autopilot.steps_payload(
            league,
            base.my_team_id,
            day,
            today,
            now,
            lineup,
            tips,
            mode,
            stop,
            live,
            comeback,
            untimed,
        )

    def _protected_now(self, league: str, row: Mapping[str, Any] | None) -> dict[str, Any]:
        """The players never dropped now: the day's queue row's and the engine's own (keep rule,
        Yahoo's can't-cut, held)."""
        protected = dict((row or {}).get("protected") or {})
        try:
            rule = self._built(league, (row or {}).get("system")).rule
            protected |= {str(k): why for k, why in season_queue.protected_of(rule).items()}
        except Exception:  # noqa: BLE001, S110 - the build's keep rule still holds
            pass
        return protected

    def _comeback_protected(self, league: str, day: date) -> set[int] | None:
        """The players a comeback never drops (#318): the engine's own and, when the day's queue
        reads, its row's. None when the engine's keep rule does not read: a drop cannot be taken
        back, so unlike the queue's path, where the row was built under the rule, this one holds
        nothing else and runs nothing."""
        try:
            body = self._read_queue(day) or {}
        except HTTPException:
            body = {}
        row = next((r for r in body.get("leagues") or [] if r.get("league") == league), None)
        try:
            rule = self._built(league, (row or {}).get("system")).rule
            engine = season_queue.protected_of(rule)
        except Exception:  # noqa: BLE001 - no keep rule, no drop
            return None
        return {int(k) for k in (*((row or {}).get("protected") or ()), *engine)}

    def _comeback_gate(
        self, league: str, today: date, wanted: bool = True
    ) -> dict[str, Any] | None:
        """What a comeback runs under (#318): None unless the moves switch is live, its guard
        holds and the keep rule reads, the private league never. ``protected`` the players never
        dropped, ``pending`` the comebacks whose drop is on the log and whose move is still due,
        ``failed`` the comeback drops that failed lately, by player and drop: one failed
        ``DROP_FAIL_CAP`` times is tried no more (#514). ``wanted`` false: no alert asks for one,
        so with none pending nothing is built."""
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        if mode.get("private") or mode["mode"] != "live":
            return None
        if not season_autopilot.moves_live_check(self.data_dir, league, mode).get("ok"):
            return None
        pending = season_autopilot.comeback_pending(self.data_dir, league, today)
        if not wanted and not pending:
            return {"protected": set(), "pending": []}
        protected = self._comeback_protected(league, today)
        if protected is None:
            return None
        return {
            "protected": protected,
            "pending": pending,
            "failed": season_autopilot.comeback_failures(self.data_dir, league, today),
        }

    def autopilot(self, league: str) -> dict[str, Any]:
        """The Lineup view's executor panel (#170)."""
        self._base(league)
        mode = leagues.lineup_mode(self.data_dir, league)
        return season_autopilot.view(self.data_dir, league, mode, nba_today(self.clock()))

    def log_lineup_run(self, league: str, run: season_autopilot.LineupRun) -> dict[str, Any]:
        """Append a run of the lineup executor to the league's log (#170), refused (409) when
        the mode, STOP, the live guard (a live run, #170 PR 3) or the run's own outcome says it
        should not have run."""
        self._base(league)
        if run.trigger == season_approve_run.TRIGGER:
            return season_approve_run.log_lineup(self, league, run)
        if run.trigger == season_fixes.TRIGGER:
            return season_fixes.log_lineup(self, league, run)
        mode = leagues.lineup_mode(self.data_dir, league)
        live = (
            season_autopilot.live_check(self.data_dir, league, mode) if run.mode == "live" else None
        )
        why = season_autopilot.check_run(run, mode, season_autopilot.stopped(self.data_dir), live)
        if why is not None:
            raise HTTPException(409, why)
        record = {
            "at": self.clock().isoformat(timespec="seconds"),
            **run.model_dump(mode="json", by_alias=True),
        }
        try:
            out = season_autopilot.append_run(
                self.data_dir, league, record, nba_today(self.clock())
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        self._attribute("lineup", league, run.trigger, {league: run.outcome})
        return out

    def set_lineup_mode(self, league: str, mode: str) -> dict[str, Any]:
        """The dashboard's mode switch (#170): the private league is refused, and ``live``
        until the dry run passes (``season_autopilot.live_check``)."""
        self._base(league)
        current = leagues.lineup_mode(self.data_dir, league)
        if current.get("private"):
            raise HTTPException(409, "the private league is never touched")
        if mode == "live":
            check = season_autopilot.live_check(self.data_dir, league, current)
            if not check["ok"]:
                raise HTTPException(409, check["reason"])
        leagues.set_lineups(self.data_dir, league, mode, by="dashboard")
        return self.autopilot(league)

    # ------------------------------------------------------------------ the moves executor
    def _typical(self, scoring: str, today: date, knobs: Mapping[str, Any] | None) -> float:
        """The typical recommended gain of ``scoring``'s armed leagues up to yesterday, the add
        reserve's price (#436): the queue's pool (``build_queue``) of the days before ``today``,
        else the plan floor of ``knobs``. Not in the moves stamp: today's logged solves never move
        a solve's price."""
        key = (today, scoring)
        gains = self._typicals.get(key)
        if gains is None:
            gains = []
            yesterday = today - timedelta(days=1)
            for league, mode in sorted(self._modes(leagues.MOVES).items()):
                if mode.get("private") or mode["mode"] == "off":
                    continue
                try:
                    base, _ = base_settings(self.data_dir, league)
                    if base.scoring != scoring:
                        continue
                    entries = season_decisions.load(season_dir(self.data_dir, league), yesterday)
                except Exception:  # noqa: BLE001, S112 - a league that does not read adds no gains
                    continue
                gains.extend(season_queue.recent_gains(entries, yesterday))
            self._typicals[key] = gains
        return qa.typical_gain(gains, season_queue.plan_floor(knobs, scoring))[0]

    def _modes(self, kind: str) -> dict[str, dict[str, Any]]:
        """Every league's mode of an executor (``leagues.LINEUPS``, ``leagues.MOVES``); a folder
        that does not read is left out."""
        out = {}
        for league in leagues.leagues(self.data_dir):
            try:
                out[league] = leagues.executor_mode(self.data_dir, league, kind)
            except leagues.LeagueError:
                continue
        return out

    def _read_queue(self, day: date) -> dict[str, Any] | None:
        try:
            return season_queue.read(self.data_dir, day)
        except season_queue.QueueError as exc:
            raise HTTPException(409, str(exc)) from exc

    def _queue_payload(self, day: date, body: dict[str, Any] | None) -> dict[str, Any]:
        out = {
            "date": day.isoformat(),
            "built": [],
            "execute_time": None,
            "leagues": [],
            "entries": [],
            **(body or {}),
            "settings": {
                **season_queue.settings(self.data_dir, day),
                "rules": season_queue.rules(self.data_dir, (body or {}).get("leagues") or []),
            },
            "stop": season_autopilot.stopped(self.data_dir),
            "now": self.clock().isoformat(),
        }
        lines = {
            league: season_autopilot.day_lines(self.data_dir, league, day)
            for league in sorted({str(e["league"]) for e in out["entries"]})
        }
        latest = {
            k: v for x in lines.values() for k, v in season_autopilot.latest_passes(x).items()
        }
        il = {
            k: v
            for league in lines
            for k, v in season_autopilot.latest_il(
                season_autopilot.il_lines(self.data_dir, league, day)
            ).items()
        }
        dropped = {
            k: v
            for league in lines
            for k, v in season_autopilot.latest_drop(
                season_autopilot.drop_lines(self.data_dir, league, day)
            ).items()
        }
        passes = self._passes(day)
        by_id = {e["id"]: e for e in out["entries"]}
        cancels = {
            str(e["id"]): e["cancel"]
            for e in self._open_claim_entries(day)
            if e.get("cancel") and e.get("id")
        }
        return {
            **out,
            # The routine's pass while it runs, and the day's last one closed (#201).
            "active": season_passes.active(passes),
            "last_pass": season_passes.last_closed(passes),
            # The modes now (#205): a switch after the build shows on the next read.
            # An earlier day's open claim carries its cancel once one ran live (#345 PR 2).
            "leagues": [_with_cancels(self._row_now(r), cancels) for r in out["leagues"]],
            # The day's pass results (#200), read from the leagues' logs: never stored on the queue.
            # A week plan's step (#221 part 2) with what it waits for, None for nothing.
            "entries": [
                {
                    **e,
                    "pass": latest.get(str(e["id"])),
                    "il_pass": il.get(str(e["id"])),
                    "drop_pass": dropped.get(str(e["id"])),
                    "waits": qa.waits(e, by_id),
                }
                for e in out["entries"]
            ],
            "passes": season_autopilot.pass_tally(lines),
            # Each league's latest Start Active run of the day (#215), read from its log.
            "start_active": {
                str(r["league"]): runs[-1]
                for r in out["leagues"]
                if (
                    runs := season_autopilot.start_active_lines(
                        self.data_dir, str(r["league"]), day
                    )
                )
            },
            "names": self._queue_names(out["entries"]),
        }

    def _queue_names(self, entries: Iterable[Mapping[str, Any]]) -> dict[str, str]:
        """Every player the day's entries mention (the add, the drop, the held move's player), by
        id (#194): each league's read from its own snapshot at request time; a league whose
        snapshot does not read names none, and the web says "player N"."""
        wanted: dict[str, set[int]] = {}
        for e in entries:
            held = e.get("held_move") or {}
            for k in (e.get("add"), e.get("drop"), held.get("player")):
                if k is not None:
                    wanted.setdefault(str(e["league"]), set()).add(int(k))
        out: dict[str, str] = {}
        for league, ids in wanted.items():
            try:
                base, _ = base_settings(self.data_dir, league)
                players = Season.from_parts(base, load_parts(self.data_dir, league)).players
            except Exception:  # noqa: BLE001, S112 - one league's snapshot leaves the others
                continue
            out |= {str(k): players[k].name for k in sorted(ids) if k in players}
        return out

    def picks(self) -> dict[str, Any]:
        """The user's picks (#434); reads only."""
        try:
            return season_picks.payload(self.data_dir, nba_today(self.clock()))
        except season_picks.PicksError as exc:
            raise HTTPException(409, str(exc)) from exc

    def _find_player(self, player: int | None, name: str | None) -> tuple[int, str | None]:
        """The pick's player by Yahoo id or by name, as the first league that lists him (its
        rosters or its available players) names him; 422 when none does, or a name is two
        players."""
        want = None if name is None else normalize_name(name)
        found: dict[int, str] = {}
        for league in leagues.leagues(self.data_dir):
            try:
                base, _ = base_settings(self.data_dir, league)
                season = Season.from_parts(base, load_parts(self.data_dir, league))
            except Exception:  # noqa: BLE001, S112 - a league that does not read names nobody
                continue
            listed = [
                *(sp.player for spots in season.rosters.values() for sp in spots),
                *(a.player for a in season.available),
            ]
            for p in listed:
                if (player is not None and p.yahoo_id == player) or (
                    want is not None and normalize_name(p.name) == want
                ):
                    found.setdefault(p.yahoo_id, p.name)
            if player is not None and player in found:
                break
        if player is not None:
            if player not in found:
                raise HTTPException(422, f"no league lists player {player}")
            return player, found[player]
        if len(found) != 1:
            why = "no league lists" if not found else "two or more players match"
            raise HTTPException(422, f"{why} the name {name!r}: send the Yahoo player id")
        return next(iter(found.items()))

    def set_pick(self, body: PickBody) -> dict[str, Any]:
        """Set one pick (#434), the dashboard's or a session's on the user's word."""
        if body.player is None and not body.name:
            raise HTTPException(422, "send the pick's player id or name")
        player, name = self._find_player(body.player, body.name)
        today = nba_today(self.clock())
        expires = body.expires or season_picks.pk.expiry(today, body.days)
        if expires < today:
            raise HTTPException(422, "a pick's last day is today or later")
        try:
            season_picks.set_pick(
                self.data_dir, player, name, body.leagues, body.drop, body.bid, expires, body.by
            )
        except season_picks.PicksError as exc:
            raise HTTPException(409, str(exc)) from exc
        return self.picks()

    def remove_pick(self, player: int) -> dict[str, Any]:
        """Remove a pick (#434)."""
        try:
            gone = season_picks.remove(self.data_dir, player)
        except season_picks.PicksError as exc:
            raise HTTPException(409, str(exc)) from exc
        if not gone:
            raise HTTPException(404, f"no pick of player {player}")
        return self.picks()

    def queue(self, day: date | None = None) -> dict[str, Any]:
        """A day's queue of the moves executor (#171), today's by default; reads only."""
        day = day or nba_today(self.clock())
        return self._queue_payload(day, self._read_queue(day))

    def build_queue(self) -> dict[str, Any]:
        """Build today's queue (#171) from each armed league's last moves solve of the day in the
        decision log: never a solve. A rebuild keeps the entries struck or executed by id and
        gives an entry new to the queue its full window; a league the build cannot read keeps
        its entries as they were. Claims placed on earlier days are resolved from the leagues'
        transactions on the way."""
        now = self.clock()
        today = nba_today(now)
        execute_time = season_queue.settings(self.data_dir, today)["in_force"]
        modes = self._modes(leagues.MOVES)
        since = today - timedelta(days=season_queue.PENDING_DAYS)
        try:
            earlier = {
                d: q
                for d in season_queue.days(self.data_dir)
                if since <= d < today and (q := season_queue.read(self.data_dir, d)) is not None
            }
            old = season_queue.read(self.data_dir, today) or {}
        except season_queue.QueueError as exc:
            raise HTTPException(409, str(exc)) from exc
        rows: list[dict[str, Any]] = []
        reads: dict[str, tuple[Season, list[dict[str, Any]]]] = {}
        scoring: dict[str, str] = {}
        for league in leagues.leagues(self.data_dir):
            try:
                base, _ = base_settings(self.data_dir, league)
            except leagues.LeagueError:
                continue
            scoring[league] = base.scoring
            mode = modes.get(league)
            if mode is None:
                continue
            row = {"league": league, "scoring": base.scoring, "mode": mode["mode"]}
            if mode.get("private"):
                rows.append({**row, "status": season_queue.PRIVATE, "reason": qa.PRIVATE})
                continue
            if mode["mode"] == "off":
                rows.append({**row, "status": season_queue.OFF, "reason": qa.OFF})
                continue
            try:
                season = Season.from_parts(base, load_parts(self.data_dir, league))
                entries = season_decisions.load(season_dir(self.data_dir, league), today)
            except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
                rows.append({**row, "status": season_queue.FAILED, "reason": _failure(exc)})
                continue
            reads[league] = (season, entries)
        try:
            payloads, _ = self._all_scorecards(None)
        except Exception:  # noqa: BLE001 - without the scorecards the plan floor applies
            payloads = []
        differences = season_queue.scored_differences(payloads, scoring)
        gains: dict[str, list[float]] = {}
        for league, (_, entries) in reads.items():
            gains.setdefault(scoring[league], []).extend(season_queue.recent_gains(entries, today))
        resolved: dict[str, str] = {}
        rejudged: dict[str, dict[str, Any]] = {}
        #: The held-slot move each placed claim needs before Yahoo's run (#364), None for none.
        needs: dict[str, dict[str, Any] | None] = {}
        builds: dict[str, list[dict[str, Any]]] = {}
        for league, (season, entries) in sorted(reads.items()):
            mode, kind = modes[league], scoring[league]
            row = {"league": league, "scoring": kind, "mode": mode["mode"]}
            claims = season_queue.pending(earlier.values(), league)
            settled = season_queue.resolutions(season, claims, today)
            resolved |= settled
            claims = [c for c in claims if c["id"] not in settled]
            entry = season_queue.day_entry(entries, today)
            if entry is None:
                reason = season_queue.NOT_SOLVED_REASON
                rows.append({**row, "status": season_queue.NOT_SOLVED, "reason": reason})
                continue
            system = (entry.get("system") or {}).get("key")
            try:
                built = self._built(league, system)
                _, flags, _ = self._flags(league)
            except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
                rows.append({**row, "status": season_queue.FAILED, "reason": _failure(exc)})
                continue
            knobs = entry.get("knobs") or {}
            plan = season_queue.plan_floor(knobs, kind)
            floor = qa.noise_floor(differences.get(kind, []), plan)
            typical = qa.typical_gain(gains.get(kind, []), plan)
            cap, cap_from = season_queue.daily_cap(mode, knobs)
            todays = [e for e in old.get("entries") or [] if e.get("league") == league]
            keep = [e for e in todays if qa.kept(e)]
            holding = [e for e in keep if qa.holds_place(e)]
            protected = season_queue.protected_of(built.rule)
            left = season_queue.adds_left(entry.get("adds"), [*claims, *holding])
            placed_today = season_queue.pending([old], league)
            gone = season_queue.resolutions(season, placed_today, today)
            budget = season_queue.budget_of(season)
            open_claims = [*claims, *(c for c in placed_today if c["id"] not in gone)]
            # The placed claims judged again when a held player cleared (#345).
            judged, need = self._rejudge(season, built, open_claims, floor, now)
            rejudged |= judged
            needs |= need
            day = season_queue.league_day(
                league,
                kind,
                entry,
                mode["mode"],
                season,
                built.rule,
                {k: f.level for k, f in flags.items()},
                today,
                cap=cap,
                left=left,
                kept=frozenset(e["id"] for e in keep),
                # A fill kept under fills first holds no place under the cap (#515).
                done=sum(1 for e in holding if qa.takes_cap(e)),
                open_claims=open_claims,
            )
            builds[league] = qa.queue_of(day, today, floor, typical, knobs.get("faab_sizing"))
            rows.append(
                {
                    **row,
                    "status": season_queue.QUEUED,
                    "reason": None,
                    "decision": entry.get("id"),
                    "system": system,
                    "cap": cap,
                    "cap_from": cap_from,
                    "budget": budget,
                    "adds": entry.get("adds"),
                    "adds_left": [
                        {"start": s.isoformat(), "end": e.isoformat(), "adds": n}
                        for (s, e), n in left.items()
                    ],
                    "pending": [
                        {
                            **{k: c.get(k) for k in ("id", "add", "drop", "from")},
                            "bid": c.get("bid_placed"),
                            "rejudge": rejudged.get(c["id"], c.get("rejudge")),
                        }
                        for c in claims
                    ],
                    "protected": {str(k): why for k, why in protected.items()},
                    "floor": floor.to_dict(),
                    "typical": {"value": typical[0], "from": typical[1]},
                    "queued": sum(1 for e in builds[league] if e["queued"]) + len(holding),
                    "built_at": now.isoformat(),
                }
            )

        def change(body: dict[str, Any] | None) -> dict[str, Any]:
            body = body or {}
            # Merged with the queue as read under the store's lock: a strike made while the
            # leagues were read is kept.
            out = []
            for e in body.get("entries") or []:
                if e.get("league") not in builds:
                    out.append(e)
            for league, new in builds.items():
                todays = [e for e in body.get("entries") or [] if e.get("league") == league]
                out += qa.merge(todays, new, today, execute_time, now)
            _rejudge_into(out, rejudged, needs)
            return {
                "date": today.isoformat(),
                "built": [*(body.get("built") or []), now.isoformat()],
                "execute_time": execute_time,
                "leagues": sorted(rows, key=lambda r: r["league"]),
                "entries": sorted(out, key=season_queue.sort_key),
            }

        try:
            for day, q in earlier.items():
                ids = {e["id"] for e in q.get("entries") or []}
                if ids & (set(resolved) | set(rejudged) | set(needs)):
                    season_queue.update(
                        self.data_dir, day, _resolver(resolved, now, rejudged, needs)
                    )
            body = season_queue.update(self.data_dir, today, change)
        except season_queue.QueueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return self._queue_payload(today, body)

    def strike(self, entry_id: str, bid_only: bool, undo: bool) -> dict[str, Any]:
        """The user's veto on a queue entry (#171): strike it, or its bid alone (a $0 claim), or
        undo either; refused once it executed, and an undone strike refused while the league's
        cap is full."""
        day = season_queue.day_of(entry_id)
        if day is None:
            raise HTTPException(404, f"no queue entry {entry_id}")
        now = self.clock()

        def change(body: dict[str, Any] | None) -> dict[str, Any]:
            entries = (body or {}).get("entries") or []
            e = next((x for x in entries if x.get("id") == entry_id), None)
            if body is None or e is None:
                raise HTTPException(404, f"no queue entry {entry_id}")
            if e.get("outcome"):
                raise HTTPException(409, "executed already: a strike comes before the pass")
            if not e.get("queued"):
                raise HTTPException(409, "not queued: there is nothing to strike")
            if bid_only:
                e["bid_struck"] = not undo
            else:
                if undo and e.get("struck"):
                    row = next(
                        (r for r in body.get("leagues") or [] if r["league"] == e["league"]), {}
                    )
                    holding = sum(
                        1
                        for x in entries
                        if x["league"] == e["league"]
                        and x["id"] != entry_id
                        and qa.holds_place(x)
                        and qa.takes_cap(x)
                    )
                    # A fill under fills first takes no place under the cap (#515).
                    if row.get("cap") is not None and qa.takes_cap(e) and holding >= row["cap"]:
                        raise HTTPException(
                            409, "the day's cap is full: strike another entry first"
                        )
                e["struck"] = not undo
            e["struck_at"] = now.isoformat()
            e["struck_by"] = "dashboard"
            return body

        try:
            body = season_queue.update(self.data_dir, day, change)
        except season_queue.QueueError as exc:
            raise HTTPException(409, str(exc)) from exc
        return self._queue_payload(day, body)

    def set_execute_time(self, body: QueueSettings) -> dict[str, Any]:
        """The execute times, the dashboard's own click (#171): the day's and Sunday's (#209),
        each when sent; today's entries not executed are timed again by the one in force today,
        never sooner than a full window after they were queued."""
        sent = body.model_fields_set
        if body.execute_time is None and "sunday_execute_time" not in sent:
            raise HTTPException(422, "send an execute time, Sunday's, or both")
        try:
            if body.execute_time is not None:
                season_queue.set_execute_time(self.data_dir, body.execute_time, by="dashboard")
            if "sunday_execute_time" in sent:
                season_queue.set_sunday_execute_time(
                    self.data_dir, body.sunday_execute_time, by="dashboard"
                )
        except season_queue.QueueError as exc:
            raise HTTPException(422, str(exc)) from exc
        today = nba_today(self.clock())
        value = season_queue.settings(self.data_dir, today)["in_force"]
        if self._read_queue(today) is not None:

            def change(body: dict[str, Any] | None) -> dict[str, Any]:
                body = body or {}
                entries = qa.retime(body.get("entries") or [], today, value)
                return {**body, "execute_time": value, "entries": entries}

            season_queue.update(self.data_dir, today, change)
        return self.queue(today)

    def moves_view(self, league: str) -> dict[str, Any]:
        """The league's Queue card (#171): the mode, STOP, the live check, the passes, and its
        row and entries of today's queue."""
        self._base(league)
        today = nba_today(self.clock())
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        try:
            body = season_queue.read(self.data_dir, today) or {}
        except season_queue.QueueError:
            body = {}
        mine = [e for e in body.get("entries") or [] if e.get("league") == league]
        # A week plan's step with what it waits for (#221 part 2), as the Queue route reads it.
        by_id = {e["id"]: e for e in mine}
        entries = [{**e, "waits": qa.waits(e, by_id)} for e in mine]
        row = next((r for r in body.get("leagues") or [] if r["league"] == league), None)
        return {
            **season_autopilot.moves_view(self.data_dir, league, mode, today, entries),
            "row": self._row_now(row) if row else None,
            "settings": season_queue.settings(self.data_dir, today),
        }

    def moves_due(self, league: str, day: date | None) -> dict[str, Any]:
        """The entries of the league due now (#171), for the extension's execute pass: queued,
        not struck, not executed, their window over, each with the bid to place and its add page;
        with my team, the players protected and why (the stored keep rule's and the engine's now:
        the page check refuses a protected drop whatever the queue says), the claims still open
        (earlier days' placed and unresolved, and today's placed), the day's cap and how many of
        today's entries took their place, the adds left as read less every claim since, and the
        budget, and my players on IL or IL+ whose newest status no longer fits (``held_cleared``,
        #341). None when the mode is off, STOP is on or the day is not today. Every answer
        carries ``live``, the live guard now (``season_autopilot.moves_live_check``): a pass
        places its claims only in a live league where it holds (#171 PR 3)."""
        base, _ = self._base(league)
        now = self.clock()
        today = nba_today(now)
        day = day or today
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        stop = season_autopilot.stopped(self.data_dir)
        out: dict[str, Any] = {
            "league": league,
            "date": day.isoformat(),
            "mode": mode["mode"],
            "stop": stop,
            "reason": None,
            "team": base.my_team_id,
            "entries": [],
            "next": None,
            "protected": {},
            "pending": [],
            "cap": None,
            "done": 0,
            "adds_left": [],
            "budget": None,
            "il_first": [],
            "drop_first": [],
            "held": [],
            "held_cleared": [],
            "live": season_autopilot.moves_live_check(self.data_dir, league, mode),
            "at": now.isoformat(),
        }

        def closed(reason: str) -> dict[str, Any]:
            return {**out, "reason": reason}

        if mode.get("private"):
            return closed(qa.PRIVATE)
        if mode["mode"] == "off":
            return closed(qa.OFF)
        if stop:
            return closed("STOP is on (data/autopilot/STOP)")
        if day != today:
            return closed("only today's queue executes")
        body = self._read_queue(day)
        if body is None:
            return closed("no queue today: the build runs at the end of the morning routine")
        row = next((r for r in body.get("leagues") or [] if r["league"] == league), None)
        if row is None or row.get("status") != season_queue.QUEUED:
            return closed((row or {}).get("reason") or "the league is not in the day's queue")
        protected = self._protected_now(league, row)
        mine = [e for e in body.get("entries") or [] if e.get("league") == league]
        # A churn is due on its add page only once its held drop landed, and its claim then goes
        # in with no drop (#221 part 3).
        due = [
            {
                **e,
                "bid_placed": qa.effective_bid(e),
                "page": qa.add_page(league, e["add"]),
                **({"drop": None} if qa.churn_drop(e) is not None else {}),
            }
            for e in qa.due(mine, now)
        ]
        done = [e for e in mine if e.get("outcome") in qa.EXECUTED]
        # The executed entries that count toward the day's cap: a fill under fills first does not
        # (#515), so the cap never stops one.
        capped = [e for e in done if qa.takes_cap(e)]
        earlier = [p for p in row.get("pending") or [] if isinstance(p, Mapping)]
        placed = [e for e in done if e.get("outcome") in qa.PLACED]
        left = season_queue.adds_left(row.get("adds"), [*earlier, *done])
        later = sorted(
            at
            for e in mine
            if e.get("queued")
            and not e.get("struck")
            and not e.get("outcome")
            and e.get("executes_at")
            and (at := datetime.fromisoformat(e["executes_at"])) > now
        )
        pending = [
            {k: c.get(k) for k in ("id", "add", "drop", "from")} for c in [*earlier, *placed]
        ]
        adds_left = (
            [
                {"start": s.isoformat(), "end": e.isoformat(), "adds": n}
                for (s, e), n in left.items()
            ]
            if row.get("adds")
            else row.get("adds_left") or []
        )
        blocked = row.get("cap") is not None and len(capped) >= row["cap"]
        held = qa.held(mine, now)
        return {
            **out,
            "reason": None if due else (held[0]["waits"]["text"] if held else "nothing due now"),
            "entries": due,
            # A week plan's steps whose window is over, held on an earlier step (#221 part 2).
            "held": held,
            "next": later[0].isoformat() if later else None,
            "protected": protected,
            "pending": pending,
            "cap": row.get("cap"),
            "done": len(capped),
            "adds_left": adds_left,
            "budget": row.get("budget"),
            # The cap stops new claims, never the IL move a placed claim needs (#364).
            "il_first": self._il_first(
                league,
                base,
                mine,
                [e for e in due if not qa.takes_cap(e)] if blocked else due,
                pending,
                adds_left,
            ),
            "drop_first": []
            if blocked
            else self._drop_first(league, base, mine, now, pending, adds_left, protected),
            # A player on IL or IL+ whose newest status no longer fits: the claims wait (#341).
            "held_cleared": self._held_cleared(league, base),
        }

    def _held_cleared(self, league: str, base: Any) -> list[dict[str, Any]]:
        """My players on IL or IL+ in this league whose newest status in any league no longer
        fits the slot (``qa.held_cleared``): Yahoo refuses every claim while one sits there. The
        leagues' states are read only when someone is on IL or IL+ here. A player today's live
        lineup log moved off IL or IL+ after the roster read is not held (#508): the comeback page
        posts its read before it saves, so the stored roster is from before the pass's own
        comeback."""
        if base.my_team_id is None:
            return []
        try:
            parts = load_parts(self.data_dir, league)
            spots = Season.from_parts(base, parts).rosters[base.my_team_id]
        except Exception:  # noqa: BLE001 - no roster read: nothing to say
            return []
        read = parts.get(roster_key(base.my_team_id))
        try:
            runs = (
                season_autopilot.read_log(self.data_dir, league, nba_today(self.clock())) or {}
            ).get(season_autopilot.LINEUP) or []
        except season_autopilot.LogError:
            runs = []
        back = qa.returned_since(
            [r for r in runs if isinstance(r, Mapping)], read.fetched_at if read else None
        )
        return [c for c in self._cleared_of(spots) if c["player"] not in back]

    def _cleared_of(self, spots: Iterable[Any]) -> list[dict[str, Any]]:
        """:meth:`_held_cleared` on a roster already read: its spots."""
        held = [
            (sp.player.yahoo_id, sp.slot, sp.player.status)
            for sp in spots
            if sp.slot in qa.CLEARED_SLOTS
        ]
        if not held:
            return []
        root = self.data_dir / leagues.LEAGUES_DIR
        states = []
        for folder in sorted(root.iterdir()) if root.is_dir() else ():
            try:
                raw = json.loads((folder / SEASON_DIR / STATE).read_text())
            except (OSError, ValueError):
                continue
            if isinstance(raw, Mapping):
                states.append((folder.name, raw.get("parts") or {}))
        return qa.held_cleared(held, qa.newest_statuses(states, [h[0] for h in held]))

    def _rejudge(
        self,
        season: Season,
        built: season_moves.Built,
        claims: list[dict[str, Any]],
        floor: qa.Floor,
        now: datetime,
    ) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any] | None]]:
        """The league's placed claims judged again (#345) when a held player of mine cleared, by
        the newest status in any league (#341): as the build judges a new entry, his comeback's
        drop charged, and cancelled when it no longer pays or the comeback would drop the add.
        By entry id; a verdict from an earlier build lapses (:data:`qa.NO_CLEARED`) once no one
        is cleared. Nothing when no claim is open. Only a waiver claim is judged: a free agent
        added at once has landed and has nothing to cancel. The claims are judged too when they
        hold more no-drop adds than the roster has spots (#360, ``moves.overfull``): then only a
        claim the room no longer fits gets a verdict, a cancel.

        Beside the verdicts, by entry id, the held-slot move each claim that fits only through one
        needs before Yahoo's run (#364: ``{player, slot, at}``, the next moves pass makes it), and
        None for a claim that had one and needs none now (judged again on the room it has)."""
        claims = [c for c in claims if c.get("outcome") == qa.CLAIMED]
        if not claims:
            return {}, {}
        stale = {c["id"]: None for c in claims if c.get("il_need")}
        at = now.isoformat()
        me = season.settings.my_team_id
        spots = season.rosters.get(me) if me is not None else None
        cleared = self._cleared_of(spots or ())
        # The claims pending hold more no-drop adds than the roster has spots (#360): judged too.
        crowded = mv.overfull(built.problem) > 0
        lapsed = {
            c["id"]: {"at": at, "verdict": None, "reason": qa.NO_CLEARED}
            for c in claims
            if (c.get("rejudge") or {}).get("verdict")
        }
        if not cleared and not crowded:
            return lapsed, stale
        statuses = {int(x["player"]): x["status"] for x in cleared}
        held = sorted(statuses)
        try:
            judged = season_moves.rejudge_claims(built, claims, statuses)
        except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
            reason = f"not judged: {_failure(exc)}"
            return {
                c["id"]: {"at": at, "verdict": None, "held": held, "reason": reason} for c in claims
            }, {}
        out: dict[str, dict[str, Any]] = {}
        needs: dict[str, dict[str, Any] | None] = dict(stale)
        for c in claims:
            j = judged.get(c["id"])
            need = (j or {}).get("il_need")
            if need is not None:
                needs[c["id"]] = {**need, "at": at}
            if not cleared and (j is None or j.get("no_room") is None):
                # Judged for the room alone: a claim that fits keeps its place, as placed.
                if c["id"] in lapsed:
                    out[c["id"]] = lapsed[c["id"]]
                continue
            if j is None:
                out[c["id"]] = {"at": at, "verdict": None, "held": held, "reason": qa.NOT_JUDGED}
                continue
            verdict, reason = qa.rejudge_verdict(
                int(c["add"]),
                held,
                j["gain"],
                j["value"],
                floor,
                j["season_costly"],
                j["comeback_drops"],
                j.get("no_room"),
                fill=not qa.takes_cap(c),
            )
            out[c["id"]] = {
                "at": at,
                "verdict": verdict,
                "reason": reason,
                "held": held,
                "judged": j["judged"],
                "gain": None if j["gain"] is None else round(j["gain"], 4),
                "value": j["value"],
                "floor": floor.to_dict(),
                "season_costly": j["season_costly"],
                "comeback_drops": {str(k): v for k, v in j["comeback_drops"].items()},
                **({"no_room": j["no_room"]} if j.get("no_room") is not None else {}),
            }
        return out, needs

    def _drop_first(
        self,
        league: str,
        base: Any,
        mine: list[dict[str, Any]],
        now: datetime,
        pending: list[dict[str, Any]],
        adds_left: list[dict[str, Any]],
        protected: Mapping[str, Any],
    ) -> list[dict[str, Any]]:
        """The held drops the due churns need first (#221 part 3), for the routine to open the
        drop page before anything else of the league: each churn whose window is over, queued,
        not struck, its drop not on record today, its earlier plan steps landed, whose claim
        nothing else stops (no claim on the add open, an add left in its week) and whose H the
        keep rule does not protect; each H once, in the queue's order. After a logged drop the
        extension reads the due answer again and goes on to the IL move or the add page."""
        if base.my_team_id is None:
            return []
        by_id = {e["id"]: e for e in mine}
        claimed = {c.get("add") for c in pending}
        out: list[dict[str, Any]] = []
        for e in mine:
            h = qa.churn_drop(e)
            if h is None or not e.get("queued") or e.get("struck") or e.get("outcome"):
                continue
            if not e.get("executes_at") or datetime.fromisoformat(e["executes_at"]) > now:
                continue
            if qa.drop_outcome(e) is not None or str(h) in protected:
                continue
            if any(not qa.landed(by_id.get(k) or {}) for k in e.get("after") or ()):
                continue
            if e.get("add") in claimed or any(x["player"] == h for x in out):
                continue
            week = next(
                (w for w in adds_left if e.get("from") and w["start"] <= e["from"] <= w["end"]),
                None,
            )
            if week is not None and week.get("adds") is not None and week["adds"] < 1:
                continue
            out.append(
                {
                    "entry": e["id"],
                    "player": h,
                    "slot": (e.get("held_drop") or {}).get("slot"),
                    "add": e["add"],
                    "page": public.drop_url(league, base.my_team_id),
                }
            )
        return out

    def _il_first(
        self,
        league: str,
        base: Any,
        mine: list[dict[str, Any]],
        due: list[dict[str, Any]],
        pending: list[dict[str, Any]],
        adds_left: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        """The IL moves the due open-spot claims need first (#214), for the routine to open the
        team page before the league's add pages: each due entry whose basis is ``held`` and whose
        claim nothing else stops (no claim on the add open, an add left in its week), its held
        player once, in the queue's order, unless he was moved to the IL today or the entry's
        move failed today. ``date`` is the first day he can still be moved: today, or tomorrow
        once his team's game has tipped off (null tip: today's page says). ``accepts`` are the
        statuses his slot takes: the page skips the move when his shows another (#342).

        First, the held-slot moves my placed claims need before Yahoo's run (#364,
        ``season_autopilot.placed_il_due``, ``placed`` true): a claim of any open day, with no add
        page to follow."""
        today = nba_today(self.clock())
        out: list[dict[str, Any]] = [
            {**x, "accepts": sorted(mv.HELD_ACCEPTS.get(x["slot"], ()))}
            for x in season_autopilot.placed_il_due(self._open_claim_entries(today), league, today)
        ]
        moved = {
            (e.get("held_move") or {}).get("player")
            for e in mine
            if (e.get("il") or {}).get("outcome") == "moved"
        }
        claimed = {c.get("add") for c in pending}
        for e in due:
            held = e.get("held_move") or {}
            player, slot = held.get("player"), held.get("slot")
            # A churn is due only once its held drop landed, its drop then None (#221 part 3).
            if e.get("basis") not in ("held", qa.CHURN) or e.get("drop") is not None:
                continue
            if player is None or slot not in season_autopilot.IL_SLOTS:
                continue
            if player in moved or (e.get("il") or {}).get("outcome") in season_autopilot.IL_STICKS:
                continue
            if e.get("add") in claimed or any(x["player"] == player for x in out):
                continue
            week = next(
                (w for w in adds_left if e.get("from") and w["start"] <= e["from"] <= w["end"]),
                None,
            )
            if week is not None and week.get("adds") is not None and week["adds"] < 1:
                continue
            # The statuses the slot takes, for the page's own check before the click (#342).
            accepts = sorted(mv.HELD_ACCEPTS.get(slot, ()))
            out.append({"entry": e["id"], "player": player, "slot": slot, "accepts": accepts})
        if not out:
            return out
        now = self.clock()
        today = nba_today(now)
        tips = nba_schedule.load_tips(today, self.data_dir / SCHEDULE_DIR) or {}
        try:
            players = Season.from_parts(base, load_parts(self.data_dir, league)).players
        except Exception:  # noqa: BLE001 - no team read: today's page says whether he is locked
            players = {}
        for x in out:
            team = players[x["player"]].nba_team if x["player"] in players else None
            tip = season_autopilot.tip_at(tips, team)
            day = today + timedelta(days=1) if tip is not None and tip <= now else today
            x |= {
                "date": day.isoformat(),
                "tip": tip.isoformat() if tip is not None else None,
                "page": public.team_url(league, base.my_team_id, day)
                if base.my_team_id is not None
                else None,
            }
        return out

    def log_moves_run(self, league: str, run: season_autopilot.MovesRun) -> dict[str, Any]:
        """Append an execute pass to the league's log under ``moves`` (#171) and, for a live pass,
        set its placed, failed and gone outcomes on the queue's entries: a dry run moves none (the
        ruling on #171) and a live skip none (#171 PR 3), so the late pass reads those entries
        again; refused (409) when the mode, STOP, the live guard, the queue or the pass's own
        outcome says it should not have run."""
        self._base(league)
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        body = self._read_queue(run.day) or {}
        mine = {e["id"]: e for e in body.get("entries") or [] if e.get("league") == league}
        live = (
            season_autopilot.moves_live_check(self.data_dir, league, mode)
            if run.mode == "live"
            else None
        )
        why = season_autopilot.check_moves_run(
            run, mode, season_autopilot.stopped(self.data_dir), mine, live
        )
        if why is not None:
            raise HTTPException(409, why)
        now = self.clock()
        record = {"at": now.isoformat(timespec="seconds"), **run.model_dump(mode="json")}
        try:
            season_autopilot.append_run(
                self.data_dir, league, record, nba_today(now), season_autopilot.MOVES
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        # The page's can't-cut ids, for the next solve (#220): the newest read wins.
        season_cantcut.record(self.data_dir, league, record.get("entries") or [])
        checks = {c.id: c for c in run.entries if c.outcome in season_autopilot.STICKS}
        if checks and run.mode == "live":

            def change(q: dict[str, Any] | None) -> dict[str, Any]:
                q = q or {}
                for e in q.get("entries") or []:
                    c = checks.get(e.get("id"))
                    if c is not None and e.get("league") == league:
                        e.update(
                            outcome=c.outcome,
                            outcome_reason=c.reason,
                            outcome_at=now.isoformat(),
                            bid_placed=c.bid,
                        )
                return q

            season_queue.update(self.data_dir, run.day, change)
        self._attribute("moves", league, run.trigger, {c.id: c.outcome for c in run.entries})
        return record

    def log_il_run(self, league: str, run: season_autopilot.ILRun) -> dict[str, Any]:
        """Log an IL move the extension made (or would make) on the team page for an open-spot
        claim (#214), or for a placed claim's room (#364, its ``il_need``, from any open day),
        under ``il`` in the league's day file. A live ``moved`` or ``failed`` goes
        on the queue's entry as its ``il`` (never its outcome or place): the player is not moved
        again that day, and a failed move is never retried that day. Refused (409) when the mode,
        STOP, the live guard or the queue says it should not have run, or names another move than
        the entry's ``held_move``. The run goes to the open moves pass, apart from its claims."""
        self._base(league)
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        body = self._read_queue(run.day) or {}
        mine = {e["id"]: e for e in body.get("entries") or [] if e.get("league") == league}
        # The open days' placed claims, whose room an IL move makes before Yahoo's run (#364).
        for e in self._open_claim_entries(nba_today(self.clock())):
            if e.get("league") == league and e.get("id") not in mine and e.get("il_need"):
                mine[e["id"]] = e
        live = (
            season_autopilot.moves_live_check(self.data_dir, league, mode)
            if run.mode == "live"
            else None
        )
        why = season_autopilot.check_il_run(
            run, mode, season_autopilot.stopped(self.data_dir), mine, live
        )
        if why is not None:
            raise HTTPException(409, why)
        now = self.clock()
        record = {"at": now.isoformat(timespec="seconds"), **run.model_dump(mode="json")}
        try:
            season_autopilot.append_run(
                self.data_dir, league, record, nba_today(now), season_autopilot.IL
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        if run.mode == "live" and run.outcome in season_autopilot.IL_STICKS:

            def change(q: dict[str, Any] | None) -> dict[str, Any]:
                q = q or {}
                for e in q.get("entries") or []:
                    if e.get("id") == run.entry and e.get("league") == league:
                        e["il"] = {
                            "outcome": run.outcome,
                            "at": now.isoformat(),
                            "reason": run.reason,
                            "message": run.message,
                        }
                return q

            # On the entry's own day: a placed claim may be an earlier day's (#364).
            day = season_queue.day_of(run.entry) if run.entry else None
            season_queue.update(self.data_dir, day or run.day, change)
        if run.entry is not None:
            self._attribute("moves", league, run.trigger, {run.entry: run.outcome}, key="il")
        return record

    def log_drop_run(self, league: str, run: season_autopilot.DropRun) -> dict[str, Any]:
        """Log a churn's held drop the extension made (or would make) on the drop page (#221 part
        3), under ``drop`` in the league's day file. A live ``dropped``, ``failed`` or
        ``unconfirmed`` goes on the queue's entry as its ``drop_run`` (never its outcome or
        place): H is not dropped again that day, and the churn's add goes on only after
        ``dropped``. Refused (409) when the mode, STOP, the live guard, the keep rule or the queue
        says it should not have run, or names another drop than the churn's. The run goes to the
        open moves pass, apart from its claims."""
        self._base(league)
        if run.trigger == season_approve_run.TRIGGER:
            return season_approve_run.log_drop(self, league, run)
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        body = self._read_queue(run.day) or {}
        mine = {e["id"]: e for e in body.get("entries") or [] if e.get("league") == league}
        row = next((r for r in body.get("leagues") or [] if r.get("league") == league), None)
        protected = {int(k) for k in self._protected_now(league, row)}
        live = (
            season_autopilot.moves_live_check(self.data_dir, league, mode)
            if run.mode == "live"
            else None
        )
        comebacks: dict[str, int] = {}
        if run.outcome != "stopped" and season_autopilot.is_comeback(run.entry):
            keep = self._comeback_protected(league, run.day)
            if keep is None:
                raise HTTPException(409, season_autopilot.NO_KEEP_RULE)
            protected |= keep
            # The drop the steps offer: a comeback has no queue entry to name it.
            try:
                steps = self.lineup_steps(league, None)
                comebacks = {c["entry"]: c["drop"] for c in steps["comebacks"]}
            except Exception:  # noqa: BLE001, S110 - a drop that landed is still logged
                pass
        why = season_autopilot.check_drop_run(
            run, mode, season_autopilot.stopped(self.data_dir), mine, live, protected, comebacks
        )
        if why is not None:
            raise HTTPException(409, why)
        now = self.clock()
        record = {"at": now.isoformat(timespec="seconds"), **run.model_dump(mode="json")}
        try:
            season_autopilot.append_run(
                self.data_dir, league, record, nba_today(now), season_autopilot.DROP
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        if run.mode == "live" and run.outcome in season_autopilot.DROP_STICKS:

            def change(q: dict[str, Any] | None) -> dict[str, Any]:
                q = q or {}
                for e in q.get("entries") or []:
                    if e.get("id") == run.entry and e.get("league") == league:
                        e["drop_run"] = {
                            "outcome": run.outcome,
                            "at": now.isoformat(),
                            "reason": run.reason,
                            "message": run.message,
                        }
                return q

            season_queue.update(self.data_dir, run.day, change)
        if run.entry is not None:
            self._attribute("moves", league, run.trigger, {run.entry: run.outcome}, key="drop")
        return record

    # ------------------------------------------------------------------ Start Active (#215)
    def _my_roster(self, league: str) -> tuple[Any, Season | None, dict[str, list[int]] | None]:
        """The league's base, season and my roster as the need rule keeps it; the season and
        roster None when the snapshot does not read or has no team of mine."""
        base, _ = self._base(league)
        try:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
        except Exception:  # noqa: BLE001 - no read: the need rule goes on the runs alone
            return base, None, None
        spots = season.rosters.get(base.my_team_id) if base.my_team_id is not None else None
        return base, season, season_autopilot.roster_record(spots) if spots else None

    def start_active_due(self) -> dict[str, Any]:
        """The armed public leagues and whether each wants Yahoo's Start Active Players for the
        rest of the week (#215): ``season_autopilot.start_active_need`` on the league's
        ``season_autopilot.start_active_mode`` (#327), the week's first day from the league's
        calendar (else the Monday) and my roster as last read, with the team page of today to
        open, the live guard and which switch it is. On a Monday every armed league's
        last run is last week's, so it says ``week_start`` before any run of the week. Under STOP
        none needs a run. Nothing here opens a page."""
        now = self.clock()
        today = nba_today(now)
        stop = season_autopilot.stopped(self.data_dir)
        no_tip = nba_schedule.without_tip(today, self.data_dir / SCHEDULE_DIR)
        rows = []
        for league, moves in self._modes(leagues.MOVES).items():
            if moves.get("private") or moves["mode"] == "off":
                continue
            mode = season_autopilot.start_active_mode(self.data_dir, league, moves)
            row: dict[str, Any] = {"league": league, "mode": mode["mode"], "guard": mode["guard"]}
            try:
                base, season, roster = self._my_roster(league)
            except HTTPException as exc:
                rows.append({**row, "need": False, "reasons": [], "error": str(exc.detail)})
                continue
            week = season.calendar.week_of(today) if season and season.calendar else None
            start = week.start if week is not None else today - timedelta(days=today.weekday())
            slots = wk.starting_slots(season.settings.roster) if season is not None else None
            mine = season.rosters.get(base.my_team_id or -1, ()) if season is not None else ()
            untimed = {sp.player.yahoo_id for sp in mine if sp.player.nba_team in no_tip}
            need = season_autopilot.start_active_need(
                self.data_dir, league, mode, start, roster, today, now, slots, untimed
            )
            if stop:
                need = {**need, "need": False}
            team = base.my_team_id
            rows.append(
                {
                    **row,
                    **need,
                    "team": team,
                    "week": {"start": start.isoformat(), "end": week.end.isoformat()}
                    if week is not None
                    else {"start": start.isoformat(), "end": None},
                    "roster": roster,
                    "page": public.team_url(league, team, today) if team is not None else None,
                    "live": mode["live"],
                }
            )
        return {
            "date": today.isoformat(),
            "stop": stop,
            "reason": "STOP is on (data/autopilot/STOP)" if stop else None,
            "leagues": rows,
            "at": now.isoformat(),
        }

    # ------------------------------------------------------------------ the pre-tip pass (#355)
    def private_league(self) -> str | None:
        """The private league (its settings' ``public`` false), the first by id; None without."""
        return next(
            (
                k
                for k in sorted(leagues.leagues(self.data_dir))
                if not leagues.load_settings(self.data_dir, k).get("public", True)
            ),
            None,
        )

    def pretip_due(self) -> dict[str, Any]:
        """Whether a slate's pre-tip pass is due now, from today's tip-offs and the day file
        (``season_pretip.due``), with the private league it is for. Nothing here opens a page."""
        now = self.clock()
        today = nba_today(now)
        tips = nba_schedule.load_tips(today, self.data_dir / SCHEDULE_DIR)
        games = bool(nba_schedule.load_teams(today, self.data_dir / SCHEDULE_DIR))
        stopped = season_autopilot.stopped(self.data_dir)
        out = season_pretip.due(self.data_dir, now, today, tips, stopped, games)
        return {**out, "league": self.private_league()}

    def pretip(self, league: str) -> dict[str, Any]:
        """The private league's recommended set for the pre-tip push (#355), solved now when it
        is not (a cache hit after the routine's solve): its moves, the exports in force and the
        push's text, names and teams only. Refused for a public league."""
        if league != self.private_league():
            raise HTTPException(409, "the pre-tip pass is the private league's only")
        today = nba_today(self.clock())
        best = self.best(league, None, solve=True)
        moves = (best.get("set") or []) if best.get("status") == "solved" else []
        p = self._built(league, None).problem
        players = {k: player for k, player in (*p.roster, *p.held, *p.candidates)}
        names = {k: pl.name for k, pl in players.items()}
        teams = {k: pl.nba_team for k, pl in players.items()}
        exports = exports_in_force(self.data_dir, season_pretip.CENTRAL)
        found, first = self._obvious_lines(league, today, moves)
        return {
            "league": league,
            "date": today.isoformat(),
            "status": best.get("status"),
            "moves": [{"add": m["add"], "drop": m["drop"]} for m in moves],
            # The open obvious items (#565): the late slate's push is sent while there is one.
            "obvious": found,
            "exports": exports,
            "markdown": season_pretip.markdown(
                league,
                today,
                moves,
                names,
                teams,
                exports,
                str(best.get("status")),
                best.get("checks"),
                best.get("plan_ahead"),
                first,
            ),
        }

    # ------------------------------------------------------------------ the obvious list (#565)
    def _obvious(
        self, league: str, lineup: dict[str, Any] | None = None
    ) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """The private league's obvious items now (``season_obvious.items``) and the Lineup view
        they come from (``lineup``, the tip-off check's own, when given). Nothing is solved and
        no page is read."""
        lineup = self.lineup(league, None, None) if lineup is None else lineup
        now = self.clock()
        today = nba_today(now)
        folder = self.data_dir / SCHEDULE_DIR
        copies: dict[date, tuple[set[str], dict[str, str]]] = {}
        for n in range(season_obvious.NEXT_DAYS + 1):
            day = today + timedelta(days=n)
            teams = nba_schedule.load_teams(day, folder)
            if teams is not None:
                copies[day] = (set(teams), nba_schedule.load_tips(day, folder) or {})

        def next_game(team: str | None) -> tuple[date, datetime | None] | None:
            for day, (teams, tips) in copies.items():
                tip = season_autopilot.tip_at(tips, team)
                if team in teams and (tip is None or tip > now):
                    return day, tip
            return None

        parts = load_parts(self.data_dir, league)
        teams, tips = copies.get(today, (None, None))
        found = season_obvious.items(
            lineup,
            today,
            now,
            tips,
            teams,
            next_game,
            season_lineup.page_held(parts, self._base(league)[0].my_team_id, today),
            self.sat_today(league),
            self._built(league, None).as_read.value,
        )
        try:
            made = season_approve_run.drops_made(self, league)
        except season_approvals.Refusal:
            made = {}  # the approvals' own step says the day's file does not read
        for x in found:
            if x["kind"] == season_obvious.CLEARED and x["player"] in made:
                x["made"] = made[x["player"]]  # never "and drop another" after an approved drop
        return found, lineup

    def _obvious_lines(
        self, league: str, today: date, moves: Sequence[Mapping[str, Any]]
    ) -> tuple[list[dict[str, Any]], list[str]]:
        """The items and their lines for the pre-tip push, with what the ``moves`` below them
        count as made. A list that could not be made says so: the push still goes."""
        if not season_obvious.warn_on(self.data_dir):
            return [], []
        try:
            found, lineup = self._obvious(league)
            players = dict(lineup["players"])
            lines = [season_obvious.line(x, players, today) for x in found]
            if moves:
                built = season_moves.logged_activation(
                    self._built(league, None), self._day_activation(league, today)
                )
                p = built.problem
                back = mv.comebacks(p, "week", [mv.Move(m["add"], m["drop"]) for m in moves])
                for k, x in (*p.roster, *p.held, *p.candidates):
                    players.setdefault(str(k), {"name": x.name, "nba_team": x.nba_team})
                rows = season_moves.comebacks_rows(back)
                lines += season_obvious.assumed(rows, players, today)
        except Exception as exc:  # noqa: BLE001 - the suggestions still go, and say what is missing
            LOG.warning("league %s: no obvious list: %s: %s", league, type(exc).__name__, exc)
            return [], ["- The roster check failed: look at your IL and your lineup yourself"]
        return found, lines

    def private_warn(self) -> dict[str, Any]:
        """The private league's warnings (#565): its obvious items, and under ``push`` the title
        and text of those that cost a game today and were not sent yet at this stage
        (``season_obvious.due``), None when there is none to send."""
        league = self.private_league()
        now = self.clock()
        today = nba_today(now)
        out: dict[str, Any] = {
            "league": league,
            "date": today.isoformat(),
            "on": season_obvious.warn_on(self.data_dir),
            "items": [],
            "push": None,
        }
        if league is None or not out["on"]:
            return out
        out["items"], lineup = self._obvious(league)
        sent = season_obvious.read_day(self.data_dir, today)["sent"]
        asked = self._asked(league, today)
        ready = [
            (x, stage)
            for x, stage in season_obvious.due(out["items"], sent, now)
            if x["kind"] != season_obvious.CLEARED or x["player"] not in asked
        ]
        if ready:
            day = next((d for d in lineup["days"] if d["date"] == today.isoformat()), None) or {}
            read_at = (day.get("yahoo") or {}).get("read_at")
            title, text = season_obvious.warning(
                [x for x, _ in ready], lineup["players"], today, read_at
            )
            out["push"] = {
                "title": title,
                "markdown": text,
                "items": [{"key": x["key"], "stage": stage} for x, stage in ready],
            }
        return out

    def _asked(self, league: str, today: date) -> set[int]:
        """The players whose comeback has its own push (#565): a request open or approved now. One
        the user skipped is warned of no more either; one that failed or ended is."""
        if not season_approvals.approve_on(self.data_dir):
            return set()
        quiet = {*season_approvals.LIVE, season_approvals.SKIPPED}
        try:
            requests = season_approvals.read_day(self.data_dir, today)
        except season_approvals.Refusal:
            return set()
        return {r["player"] for r in requests if r["league"] == league and r["state"] in quiet}

    def nba_day(self) -> date:
        return nba_today(self.clock())

    def schedule_dir(self) -> Path:
        return self.data_dir / SCHEDULE_DIR

    def sat_today(self, league: str) -> frozenset[int]:
        """The players today's record sat on purpose (#482)."""
        sat = season_lineup.sits_read(season_dir(self.data_dir, league))
        return sat.get(self.nba_day(), frozenset())

    # ------------------------------------------------------------------ the approvals (#565)
    def log_approval_push(self, rid: str, stage: str) -> dict[str, Any]:
        """A push of request ``rid`` that went out."""
        r = season_approvals.pushed(self.data_dir, self.nba_day(), self.clock(), rid, stage)
        return {"id": rid, "pushed": r["pushed"]}

    def log_warn_run(self, run: season_obvious.WarnRun) -> dict[str, Any]:
        """One warning push, on today's day file."""
        return season_obvious.record(self.data_dir, nba_today(self.clock()), run)

    def log_pretip_run(self, run: season_pretip.PretipRun) -> dict[str, Any]:
        """One attempt of a slate's pass, on today's day file; the slate is done only by
        ``season_pretip.done_of``."""
        return season_pretip.record(self.data_dir, nba_today(self.clock()), run)

    # ------------------------------------------------------------------ the tip-off check (#560)
    def tipcheck_due(self) -> dict[str, Any]:
        """Whether a tip-off's status check is due now (``season_tipcheck.due``), with the private
        league. Nothing here reads Yahoo."""
        now = self.clock()
        today = nba_today(now)
        folder = self.data_dir / SCHEDULE_DIR
        tips = nba_schedule.load_tips(today, folder)
        games = bool(nba_schedule.load_teams(today, folder))
        stopped = season_autopilot.stopped(self.data_dir)
        out = season_tipcheck.due(self.data_dir, now, today, tips, stopped, games)
        return {**out, "league": self.private_league()}

    def tipcheck_read(self) -> dict[str, Any]:
        """One check: the pool read once, and what each league asks for."""
        from . import season_tipcheck_run  # it reads this module: imported when used

        return season_tipcheck_run.read(self)

    def tipcheck_pickup(self, league: str) -> dict[str, Any]:
        """The private league's same-day pickup after a check."""
        from . import season_tipcheck_run

        return season_tipcheck_run.pickup(self, league)

    def log_tipcheck_run(self, run: season_tipcheck.TipcheckRun) -> dict[str, Any]:
        """One check on today's day file."""
        return season_tipcheck.record(self.data_dir, nba_today(self.clock()), run)

    def claim_page_due(self) -> dict[str, Any]:
        """The one read of Yahoo's page of a pending claim (#345 step 0): due until a read is on
        file, then never again. The league is the first public league by id whose moves
        executor is not off with a claim placed and not settled on a queue of the open days
        (``season_queue.PENDING_DAYS``), never the private one; the page is my team page there,
        whose Pending Transactions box links the claim's page. Under STOP nothing is due.
        Nothing here opens a page."""
        now = self.clock()
        today = nba_today(now)
        reads = season_autopilot.claim_page_reads(self.data_dir)
        out: dict[str, Any] = {
            "date": today.isoformat(),
            "fragment": season_autopilot.CLAIM_PAGE_FRAGMENT,
            "reads": len(reads),
            "due": False,
        }
        if reads:
            return {**out, "reason": "a read of the claim page is on file"}
        if season_autopilot.stopped(self.data_dir):
            return {**out, "reason": "STOP is on (data/autopilot/STOP)"}
        open_ = [
            e
            for q in season_autopilot.open_queues(self.data_dir, today)
            for e in q.get("entries") or []
            if e.get("outcome") == qa.CLAIMED and not e.get("resolved")
        ]
        for league, mode in sorted(self._modes(leagues.MOVES).items()):
            if mode.get("private") or mode["mode"] == "off":
                continue
            claims = [e for e in open_ if e.get("league") == league]
            if not claims:
                continue
            try:
                base, _ = base_settings(self.data_dir, league)
            except leagues.LeagueError:
                continue
            if base.my_team_id is None:
                continue
            return {
                **out,
                "due": True,
                "reason": None,
                "league": league,
                "claim": claims[0].get("id"),
                "add": claims[0].get("add"),
                "drop": claims[0].get("drop"),
                "page": public.team_url(league, base.my_team_id, today),
            }
        return {**out, "reason": "no claim placed and open in a public league"}

    def log_claim_page_read(
        self, league: str, read: season_autopilot.ClaimPageRead
    ) -> dict[str, Any]:
        """File the extension's read of a pending claim's page (#345 step 0): refused in the
        private league and in a league with no moves executor on file."""
        mode = self._modes(leagues.MOVES).get(league)
        if mode is None:
            raise HTTPException(404, f"league {league} has no moves executor")
        if mode.get("private"):
            raise HTTPException(409, "the private league's pages are never read for this")
        return season_autopilot.append_claim_page_read(self.data_dir, league, read)

    # ------------------------------------------------------------------ the claim's cancel (#345)
    def _open_claim_entries(self, today: date) -> list[dict[str, Any]]:
        """Every entry of the queues a claim can still be open on, oldest day first."""
        return [
            e
            for q in season_autopilot.open_queues(self.data_dir, today)
            for e in q.get("entries") or []
        ]

    def cancels_due(self, league: str) -> dict[str, Any]:
        """The league's pending claims to cancel on Yahoo now (#345 PR 2), for the extension on my
        team page: :func:`season_autopilot.cancel_due` over the open queues, with the moves
        executor's mode, STOP and its live guard, my team and the claim's Yahoo id. None in the
        private league, with the executor off, under STOP or without a team of mine. Nothing here
        opens a page."""
        base, _ = self._base(league)
        now = self.clock()
        today = nba_today(now)
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        stop = season_autopilot.stopped(self.data_dir)
        out: dict[str, Any] = {
            "league": league,
            "date": today.isoformat(),
            "mode": mode["mode"],
            "stop": stop,
            "reason": None,
            "team": base.my_team_id,
            "fragment": season_autopilot.CANCEL_FRAGMENT,
            "cancels": [],
            "live": season_autopilot.moves_live_check(self.data_dir, league, mode),
            "at": now.isoformat(),
        }
        if mode.get("private"):
            return {**out, "reason": qa.PRIVATE}
        if mode["mode"] == "off":
            return {**out, "reason": qa.OFF}
        if stop:
            return {**out, "reason": "STOP is on (data/autopilot/STOP)"}
        if base.my_team_id is None:
            return {**out, "reason": "no team of mine in this league"}
        cancels = [
            {**c, "claim": season_autopilot.claim_id(base.my_team_id, c["add"], c["drop"])}
            for c in season_autopilot.cancel_due(self._open_claim_entries(today), league, today)
        ]
        return {**out, "cancels": cancels, "reason": None if cancels else "no claim to cancel"}

    def cancels_due_all(self) -> dict[str, Any]:
        """The public leagues with a pending claim to cancel now (#345 PR 2), for the evening
        pass: each league's team page and its cancels, by league; never the private one, nor a
        league whose moves executor is off. Under STOP nothing is due."""
        now = self.clock()
        today = nba_today(now)
        out: dict[str, Any] = {
            "date": today.isoformat(),
            "fragment": season_autopilot.CANCEL_FRAGMENT,
            "leagues": [],
            "reason": None,
        }
        if season_autopilot.stopped(self.data_dir):
            return {**out, "reason": "STOP is on (data/autopilot/STOP)"}
        entries = self._open_claim_entries(today)
        rows = []
        for league, mode in sorted(self._modes(leagues.MOVES).items()):
            if mode.get("private") or mode["mode"] == "off":
                continue
            due = season_autopilot.cancel_due(entries, league, today)
            if not due:
                continue
            try:
                base, _ = base_settings(self.data_dir, league)
            except leagues.LeagueError:
                continue
            if base.my_team_id is None:
                continue
            rows.append(
                {
                    "league": league,
                    "mode": mode["mode"],
                    "page": public.team_url(league, base.my_team_id, today),
                    "cancels": [c["entry"] for c in due],
                }
            )
        return {**out, "leagues": rows, "reason": None if rows else "no claim to cancel"}

    def log_cancel_run(self, league: str, run: season_autopilot.CancelRun) -> dict[str, Any]:
        """Log a pending claim's cancel the extension made (or would make) on Yahoo's page of it
        (#345 PR 2), under ``cancel`` in the league's day file. A live run that pressed (or may
        have: ``cancelled``, ``not_cancelled``, ``failed``, ``unconfirmed``) goes on the queue's
        entry as its ``cancel``, so it is never pressed again; ``cancelled`` also resolves the
        claim as lapsed (Yahoo never processes it). Refused (409) when the mode, STOP or the live
        guard says it should not have run, the private league always, or the run names another
        claim than the queue's."""
        base, _ = self._base(league)
        now = self.clock()
        today = nba_today(now)
        mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        day = season_queue.day_of(run.entry) if run.entry else None
        entry = None
        if day is not None:
            body = self._read_queue(day) or {}
            entry = next(
                (
                    e
                    for e in body.get("entries") or []
                    if e.get("id") == run.entry and str(e.get("league")) == league
                ),
                None,
            )
        live = (
            season_autopilot.moves_live_check(self.data_dir, league, mode)
            if run.mode == "live"
            else None
        )
        why = season_autopilot.check_cancel_run(
            run,
            mode,
            season_autopilot.stopped(self.data_dir),
            entry,
            today,
            base.my_team_id,
            live,
        )
        if why is not None:
            raise HTTPException(409, why)
        record = {"at": now.isoformat(timespec="seconds"), **run.model_dump(mode="json")}
        try:
            season_autopilot.append_run(
                self.data_dir, league, record, today, season_autopilot.CANCEL
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        if run.mode == "live" and run.outcome in season_autopilot.CANCEL_STICKS and day:

            def change(q: dict[str, Any] | None) -> dict[str, Any]:
                q = q or {}
                for e in q.get("entries") or []:
                    if e.get("id") == run.entry and str(e.get("league")) == league:
                        e["cancel"] = {
                            "outcome": run.outcome,
                            "at": now.isoformat(),
                            "reason": run.reason,
                            "message": run.message,
                        }
                        if run.outcome == "cancelled" and not e.get("resolved"):
                            e["resolved"] = season_autopilot.CANCEL_RESOLVED
                            e["resolved_at"] = now.isoformat()
                return q

            try:
                season_queue.update(self.data_dir, day, change)
            except season_queue.QueueError as exc:
                raise HTTPException(409, str(exc)) from exc
        return record

    def log_start_active_run(
        self, league: str, run: season_autopilot.StartActiveRun
    ) -> dict[str, Any]:
        """Log a Start Active run the extension made (or would make) on the team page (#215),
        under ``start_active`` in the league's day file, with the roster it ran on: the page's
        when the run carries it, else my roster as last read. Refused (409) when the mode, STOP or
        the live guard says it should not have run. A routine's moves-pass run goes to the open moves
        pass, by league."""
        _, _, roster = self._my_roster(league)
        moves = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        mode = season_autopilot.start_active_mode(self.data_dir, league, moves)
        live = mode["live"] if run.mode == "live" else None
        why = season_autopilot.check_start_active_run(
            run, mode, season_autopilot.stopped(self.data_dir), live
        )
        if why is not None:
            raise HTTPException(409, why)
        now = self.clock()
        record = {
            "at": now.isoformat(timespec="seconds"),
            **run.model_dump(mode="json"),
            "roster": run.roster if run.roster is not None else roster,
        }
        try:
            season_autopilot.append_run(
                self.data_dir, league, record, nba_today(now), season_autopilot.START_ACTIVE
            )
        except season_autopilot.LogError as exc:
            raise HTTPException(409, str(exc)) from exc
        # The 05:00 daily opens no moves pass: its runs are logged and go to none. Nor does a
        # press that follows a lineup run or an add (#289): it is that run's, not the pass's.
        if run.trigger not in ("routine_daily", "after_lineup", "after_add", "after_comeback"):
            self._attribute("moves", league, run.trigger, {league: run.outcome}, key="start_active")
        return record

    # ------------------------------------------------------------------ the pass record (#201)
    def _attribute(
        self,
        kind: str,
        league: str,
        trigger: str,
        outcomes: Mapping[str, str],
        key: str = "outcomes",
    ) -> None:
        """Give a post the log took to the open pass of its kind (#201); a panel's never. The
        record changes nothing in what the post logged or answers: a record that does not take
        it is logged here and left. ``key`` ``il`` is an IL run's (#214)."""
        if trigger == "panel":
            return
        now = self.clock()
        try:
            season_passes.attribute(
                self.data_dir, nba_today(now), now, kind, league, outcomes, key=key
            )
        except Exception:  # the record never fails the log's post
            LOG.warning("the pass record did not take %s's %s post", league, kind, exc_info=True)

    def open_pass(self, body: PassOpen) -> dict[str, Any]:
        """Open a routine's pass (#201): the leagues it will open, in order, and the entries a
        moves pass will check; the private league is refused, as everywhere."""
        if body.kind == "lineup" and body.trigger == "routine_evening":
            raise HTTPException(409, EVENING_MOVES_ONLY)
        if body.kind == "moves" and body.trigger == "routine_tip":
            raise HTTPException(409, TIP_LINEUPS_ONLY)
        for league in body.leagues:
            _, is_public = self._base(league)
            if not is_public:
                raise HTTPException(409, qa.PRIVATE)
        now = self.clock()
        try:
            p = season_passes.open_pass(
                self.data_dir,
                nba_today(now),
                now,
                body.kind,
                body.trigger,
                body.leagues,
                body.entries,
            )
        except season_passes.PassError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        return season_passes.view(p)

    def pass_opening(self, pass_id: str, body: PassOpening) -> dict[str, Any]:
        """The league (and entry) the routine opens now."""
        try:
            p = season_passes.opening(self.data_dir, pass_id, self.clock(), body.league, body.entry)
        except season_passes.PassError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        return season_passes.view(p)

    def pass_done(self, pass_id: str, body: PassDone) -> dict[str, Any]:
        """The routine's end of its pass, with the week plan's steps of its leagues it leaves
        held on an earlier step (#221 part 2), read from the day's queue."""
        now = self.clock()
        try:
            held = self._held_of(pass_id, now)
            p = season_passes.done(self.data_dir, pass_id, now, body.summary, held)
        except season_passes.PassError as exc:
            raise HTTPException(exc.status, str(exc)) from exc
        return season_passes.view(p)

    def _held_of(self, pass_id: str, now: datetime) -> dict[str, dict[str, Any]]:
        """The day's queued entries of the pass's leagues (those it named, if any) that
        ``autopilot.held`` holds now, by id; none when the queue does not read."""
        day = season_passes.day_of(pass_id)
        p = next((x for x in self._passes(day) if x["id"] == pass_id), None)
        if p is None or p["kind"] != "moves":
            return {}
        try:
            body = season_queue.read(self.data_dir, day)
        except season_queue.QueueError:
            LOG.warning("the queue of %s does not read: the pass records no holds", day)
            return {}
        if body is None:
            return {}
        named = p.get("entries")
        mine = [e for e in body.get("entries") or [] if str(e.get("league")) in p["leagues"]]
        return {
            h["id"]: {"add": h["add"], **h["waits"]}
            for h in qa.held(mine, now)
            if named is None or h["id"] in named
        }

    def _passes(self, day: date) -> list[dict[str, Any]]:
        """The day's passes as they read now; none when the record does not read (the queue
        still answers)."""
        try:
            return season_passes.read(self.data_dir, day, self.clock())
        except season_passes.PassError:
            LOG.warning("the pass record of %s does not read", day, exc_info=True)
            return []

    def set_moves_mode(self, league: str, mode: str, cap: int | None) -> dict[str, Any]:
        """The Queue card's mode switch and cap, the user's own click (#171): the private league
        is refused, and ``live`` until the dry run passes
        (``season_autopilot.moves_live_check``)."""
        self._base(league)
        current = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        if current.get("private"):
            raise HTTPException(409, qa.PRIVATE)
        if mode == "live":
            check = season_autopilot.moves_live_check(self.data_dir, league, current)
            if not check["ok"]:
                raise HTTPException(409, check["reason"])
        leagues.set_executor(self.data_dir, league, leagues.MOVES, mode, by="dashboard", cap=cap)
        return self.moves_view(league)

    def set_all_moves_modes(self, mode: str) -> dict[str, Any]:
        """The Queue screen's one switch (#205), the user's own click: ``mode`` for every public
        league of the queue build's set, the points leagues the landing hides among them, under
        the single switch's rules. ``live`` is checked per league (``moves_live_check``, STOP
        included) and a league it refuses keeps its mode; a league already in the mode is left
        as it is; each keeps the user's own cap. The private league's file and the lineup
        executor's keys are never written."""
        out: list[dict[str, Any]] = []
        for league in leagues.leagues(self.data_dir):
            try:
                base_settings(self.data_dir, league)
                current = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
            except leagues.LeagueError:
                continue
            if current.get("private"):
                continue
            row = {"league": league, "mode": current["mode"], "ok": True, "reason": None}
            if current["mode"] != mode and mode == "live":
                check = season_autopilot.moves_live_check(self.data_dir, league, current)
                if not check["ok"]:
                    row |= {"ok": False, "reason": check["reason"]}
            if current["mode"] != mode and row["ok"]:
                try:
                    done = leagues.set_executor(
                        self.data_dir, league, leagues.MOVES, mode, EVERY_LEAGUE, current["cap"]
                    )
                    row["mode"] = done["mode"]
                except (OSError, leagues.LeagueError) as exc:
                    row |= {"ok": False, "reason": _failure(exc)}
            out.append(row)
        return {"mode": mode, "leagues": out}

    def _row_now(self, row: Mapping[str, Any]) -> dict[str, Any]:
        """A league's row of the day's queue with what has moved since the build (#205): the
        moves executor's mode and the user's own cap now, and the live guard now; a row the build
        left off whose league was switched on since says so, and its dollars and adds now (#333).
        The private row is as built, its dollars and adds apart."""
        league = str(row["league"])
        try:
            season = self.season(league)
            funds = self._funds(league, season, nba_today(self.clock()))
        except Exception:  # noqa: BLE001 - a league that does not read keeps its row
            funds = None
        built = {**row, "funds": funds}
        if row.get("status") == season_queue.PRIVATE:
            return built
        try:
            mode = leagues.executor_mode(self.data_dir, league, leagues.MOVES)
        except leagues.LeagueError:
            return built
        live = season_autopilot.moves_live_check(self.data_dir, league, mode)
        out = {**built, "mode": mode["mode"], "user_cap": mode["cap"], "live": live}
        if row.get("status") == season_queue.OFF and mode["mode"] != "off":
            out["reason"] = qa.SWITCHED_ON
        return out

    def lineup(
        self,
        league: str,
        system: str | None,
        week: int | None,
        statuses: Mapping[int, str | None] | None = None,
    ) -> dict[str, Any]:
        """The Lineup view (#107): my recommended starters for each day of ``week`` (this one
        by default) against Yahoo's lineup as read. ``statuses`` are my players' as the tip-off
        check just read them (#560), over every page's: a look in memory, nothing recorded."""
        system = self._system(league, system)
        base, is_public = self._base(league)
        today = nba_today(self.clock())
        # The comeback executes the day's solve's activations (#360), on Yahoo's roster as read.
        logged = self._day_activation(league, today)
        built = season_moves.logged_activation(self._built(league, system), logged)
        begun = self._begun(today)
        chosen = tuple(sorted(built.as_read.activation.items()))
        key = (league, system, "lineup", week, today, self._moves_stamp(league), begun, chosen)
        if statuses is not None:
            key = (*key, tuple(sorted((k, v or "") for k, v in statuses.items())))

        def make() -> dict[str, Any] | None:
            parts = load_parts(self.data_dir, league)
            season = Season.from_parts(base, parts)
            # A dated page of mine read after the roster: its statuses, for the lineup (#560).
            newer = season_lineup.page_statuses(parts, season.settings.my_team_id, today)
            newer |= statuses or {}
            # The same page's slots: an IL move since the roster read (#563).
            held = season_lineup.page_held(parts, season.settings.my_team_id, today)
            fresh = season_lineup.on_page(built, newer, held) if newer else built
            off = frozenset(k for k, on in held.items() if on)
            return season_lineup.payload(fresh, season, today, week, is_public, begun, off)

        out = self.moves_cache.get(key, make)
        if out is None:
            raise HTTPException(404, f"week {week} of league {league} has no lineup to show")
        if out.get("this_week") and statuses is None:
            # The day's sits on record, for the weekly record to tell from games lost (#482). A
            # record that fails is logged and the lineup still answers: the executor and the
            # digest read it, and a lost record only counts those games as lost again.
            try:
                season_lineup.record_sits(
                    season_dir(self.data_dir, league), out, today, self.clock()
                )
            except (OSError, ValueError, TypeError) as exc:
                LOG.warning("league %s: today's sits not recorded: %s", league, exc)
        return {"league": league, **out}

    def lineup_moves(
        self, league: str, system: str | None, add: int | None = None, drop: int | None = None
    ) -> dict[str, Any]:
        """The Lineup view with moves made (#550, ``season_lineup_moves``): the sets of the
        league's solve already made, or the one move named. It never starts a solve: with none of
        today kept, ``solved`` is False and there is nothing else. It records nothing and is no
        lineup to set: the executor, the digest and the pre-tip run read :meth:`lineup`."""
        system = self._system(league, system)
        base, _ = self._base(league)
        today = nba_today(self.clock())
        stamp = self._moves_stamp(league)
        begun = self._begun(today)
        sets: list[tuple[list[str], tuple[mv.Move, ...]]]
        if add is not None:
            built = self._built(league, system)
            move = mv.Move(add, drop)
            p = built.problem
            mine = {k for k, _ in (*p.roster, *p.held)}
            known = add in p.effective and (drop is None or drop in mine)
            if not known or not mv.feasible(p, [move]):
                raise HTTPException(404, f"no move adds {add} for {drop or 'nobody'} in {league}")
            sets = [([season_lineup_moves.MOVE], (move,))]
            key = (league, system, "lineup_move", add, drop, today, stamp, begun)
        else:
            kept = self._kept_solve(league, system, today, stamp)
            if kept is None:
                return {"league": league, "solved": False}
            solve, built, out = kept
            sets = season_lineup_moves.sets_of(built, out)
            key = (league, system, "lineup_moves", solve, today, stamp, begun)

        def make() -> dict[str, Any] | None:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            return season_lineup_moves.payload(built, season, today, sets, begun)

        made = self.moves_cache.get(key, make)
        if made is None:
            raise HTTPException(404, f"this week of league {league} has no lineup to show")
        # A solve of today on inputs since read again: the Moves card is solving the new ones.
        stale = add is None and solve != (league, system, "moves", today, stamp)
        return {"league": league, "solved": True, "stale": stale, **made}

    def _kept_solve(
        self, league: str, system: str, today: date, stamp: tuple[Any, ...]
    ) -> tuple[tuple[Any, ...], season_moves.Built, dict[str, Any]] | None:
        """Today's solve as the Moves card shows it (:meth:`_moves` for the page): the one on the
        current inputs, else the last one made today, with the problem it was solved on; None when
        none is kept. Nothing is solved."""
        key: tuple[Any, ...] = (league, system, "moves", today, stamp)
        out = self.moves_cache.peek(key)
        if out is None:
            older = self.moves_cache.latest(key[:3])
            if older is None or older[0][3] != today:
                return None
            key, out = older
        with self._page_lock:
            built = self._solved_on.get(key)
        return None if built is None else (key, built, out)

    def _day_activation(self, league: str, today: date) -> dict[int, int]:
        """Today's activations as the league's last solve chose them (#360): kept from the
        solve, else its decision entry's (a restart since), else none."""
        found = self._activations.get((league, today))
        if found is not None:
            return found
        found = {}
        path = season_decisions.decisions_dir(season_dir(self.data_dir, league))
        try:
            entries = json.loads((path / f"{today.isoformat()}.json").read_text())
        except (OSError, ValueError):
            entries = []
        for e in reversed(entries if isinstance(entries, list) else []):
            act = e.get("activation") if isinstance(e, Mapping) else None
            if act:
                found = {int(x["player"]): int(x["drop"]) for x in act.get("drops") or []}
                break
        self._activations[(league, today)] = found
        return found

    def move_detail(
        self, league: str, add: int, drop: int | None, system: str | None
    ) -> dict[str, Any]:
        out = season_moves.detail_payload(self._built(league, system), add, drop)
        if out is None:
            raise HTTPException(404, f"no move adds {add} for {drop or 'nobody'} in {league}")
        return out

    # ------------------------------------------------------------------ trades
    def _trade_league(self, league: str, system: str | None) -> season_trades.TradeLeague:
        base, _ = self._base(league)
        system = self._system(league, system)
        today = nba_today(self.clock())
        key = (league, system, "trade", today, self._moves_stamp(league))

        def make() -> season_trades.TradeLeague | None:
            season = Season.from_parts(base, load_parts(self.data_dir, league))
            knobs = season_knobs.for_league(self.data_dir, league)
            return season_trades.build(
                season,
                today,
                self.data_dir,
                system,
                knobs["blend"],
                season_spread.noise_of(knobs),
            )

        built = self.moves_cache.get(key, make)
        if built is None:
            raise HTTPException(409, f"league {league} has no season of my team to trade in yet")
        return built

    def trade(self, league: str, body: TradeBody) -> dict[str, Any]:
        system = self._system(league, body.system)
        built = self._trade_league(league, system)
        # The moves' problem and scorer, for the rest of the season (#151); a trade is valued
        # on its horizons without them.
        try:
            moves = self._built(league, system)
        except HTTPException:
            moves = None
        try:
            return season_trades.evaluate(
                built,
                body.team,
                body.give,
                body.get,
                body.effective,
                nba_today(self.clock()),
                moves,
            )
        except season_trades.Refused as exc:
            raise HTTPException(exc.status, exc.detail) from exc

    # ------------------------------------------------------------------ the weekly recorder
    def _reference_league(self) -> str | None:
        """A public league whose players pages give the season's lines (NBA statistics, the same
        in every league) for a private one."""
        for league in leagues.leagues(self.data_dir):
            try:
                _, is_public = base_settings(self.data_dir, league)
            except leagues.LeagueError:
                continue
            if is_public:
                return league
        return None

    def record(self, league: str, number: int | None) -> dict[str, Any]:
        """Record a finished week of ``league`` (#97): read it, and write its record when it is
        new or its content changed."""
        base, is_public = self._base(league)
        now = self.clock()
        today = nba_today(now)
        with self.lock(f"record/{league}"):
            parts = load_parts(self.data_dir, league)
            season = Season.from_parts(base, parts)
            calendar = season.calendar or self._cached_calendar()
            if calendar is None:
                raise HTTPException(409, f"league {league} has no week calendar yet: refresh it")
            try:
                week = season_record.week_to_record(calendar.weeks, today, number)
            except LookupError as exc:
                raise HTTPException(404, str(exc)) from exc
            except ValueError as exc:
                raise HTTPException(409, str(exc)) from exc
            # The weeks ahead whose pairs the Season view lacks: a public league's refresh reads
            # them; a private league's are for the user's Chrome to open with the record's pages.
            ahead = (
                []
                if is_public
                else [
                    public.pairings_url(league, w) for w in season.weeks_unpaired(today, calendar)
                ]
            )
            # The private league's lineup pages (#107): its settings page until read, my team
            # page shown for each day of this week from today, and for each day of the week
            # recorded not read after it (#149).
            lineup_pages = [] if is_public else _lineup_pages(season, calendar, today, week)
            # And its transactions page until read today, for the decision log's match (#125).
            read = season.fetched.get("transactions")
            moves_page = (
                public.transactions_url(league)
                if not is_public and (read is None or nba_today(read[0]) < today)
                else None
            )
            fetch = self.fetch_factory()
            try:
                if is_public:
                    draft = parts.get(season_record.DRAFT)
                    inputs = season_record.public_inputs(
                        league, week, fetch, now, draft.data["picks"] if draft else None
                    )
                    if inputs.picks_read:
                        self._save_part(
                            league, Part(season_record.DRAFT, now, PUBLIC, {"picks": inputs.picks})
                        )
                    source, owners, owners_at = league, None, None
                else:
                    inputs = season_record.private_inputs(league, week, parts, season.settings)
                    source = self._reference_league()
                    owners = {
                        sp.player.yahoo_id: team
                        for team, spots in season.rosters.items()
                        for sp in spots
                    }
                    times = [at for k, (at, _) in season.fetched.items() if k.startswith("roster/")]
                    owners_at = min(times) if times else None
                lines = lines_at = None
                count: dict[str, int] = {}
                if inputs.picks is not None and source is not None:
                    wanted = {
                        int(p["player"]["yahoo_id"]): p["player"]["name"] for p in inputs.picks
                    }
                    lines, count = season_record.read_lines(
                        source, wanted, fetch, season_record.season_year(week)
                    )
                    lines_at = self.clock()
            except season_record.NeedsPages as exc:
                raise HTTPException(
                    409,
                    {
                        "message": f"league {league} is private: open these pages in Chrome "
                        "with the extension, then record again",
                        "week": week.number,
                        "needs": exc.urls,
                        "ahead": ahead,
                        "lineup_pages": lineup_pages,
                        "transactions_page": moves_page,
                    },
                ) from exc
            except public.RateLimited as exc:
                raise HTTPException(503, str(exc), headers=retry_after(exc.retry_after)) from exc
            except (public.FetchError, pages.PageError) as exc:
                raise HTTPException(502, str(exc)) from exc
            folder = season_dir(self.data_dir, league)
            read_pages = season_record.transaction_pages(
                folder / SNAPSHOTS, week, parts.get("transactions")
            )
            box = season_scorecard.BoxScores.at(self.data_dir, today)
            lineup = season_lineup.week_lost(
                season, week, box, season_lineup.sits_read(season_dir(self.data_dir, league))
            )
            self._save_ids(box)
            new = season_record.assemble(
                league,
                week,
                season.settings,
                inputs,
                lines,
                lines_at,
                source if lines is not None else None,
                owners,
                owners_at,
                season_rec.week_transactions(read_pages, week),
                lineup,
            )
            out, status = season_rec.settle(
                season_record.load_record(folder, week.number), new, self.clock()
            )
            if out is not None:
                season_record.write_record(folder, out)
            written = out or season_record.load_record(folder, week.number) or new
        return {
            "league": league,
            "week": week.number,
            "status": status,
            "pages": count,
            "missing": written.get("missing") or {},
            "summary": season_rec.summary(written, season.settings.my_team_id),
            "ahead": ahead,
            "lineup_pages": lineup_pages,
            "transactions_page": moves_page,
        }

    def _save_part(self, league: str, part: Part) -> None:
        with self.lock(league):
            parts = merge_part(load_parts(self.data_dir, league), part)
            save(self.data_dir, league, parts, [part], part.source, self.clock())

    def weeks(self, league: str) -> dict[str, Any]:
        base, _ = self._base(league)
        mine = Season.from_parts(base, load_parts(self.data_dir, league)).settings.my_team_id
        rows = season_record.records(season_dir(self.data_dir, league))
        return {
            "league": league,
            "my_team_id": mine,
            "weeks": [season_rec.summary(r, mine) for r in rows],
        }

    def week(self, league: str, number: int) -> dict[str, Any]:
        self._base(league)
        out = season_record.load_record(season_dir(self.data_dir, league), number)
        if out is None:
            raise HTTPException(404, f"week {number} of league {league} is not recorded")
        return out

    # ------------------------------------------------------------------ the scorecard (#126)
    def scorecard(
        self,
        league: str,
        week: int | None = None,
        system: str | None = None,
        box: season_scorecard.BoxScores | None = None,
        queue: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    ) -> dict[str, Any]:
        """A league's recorded weeks against the decision log (#126): ``week`` (the last
        recorded by default) and every week to it, its moves realized from the cached box
        scores, the season to date and the calibration; on ``system``, by default each week on
        the one in force when it began (#152, ``season.scorecard.projection``). Each move the
        queue placed carries its entry, and each week the placed claims that never landed with
        the winning bid where the stored reads show it (#517 PR 2); ``queue`` is every league's
        queue entries (``season_history.queue_entries``), read here when not given."""
        base, is_public = self._base(league)
        season = Season.from_parts(base, load_parts(self.data_dir, league))
        folder = season_dir(self.data_dir, league)
        own = box is None
        box = box or season_scorecard.BoxScores.at(self.data_dir, nba_today(self.clock()))
        if queue is None:
            queue = season_history.queue_entries(self.data_dir)
        queued = list(queue.get(league) or [])
        lost = [
            e
            for e in queued
            if e.get("outcome") in qa.PLACED and e.get("resolved") == season_scorecard.LOST
        ]
        winners = sim_bids.winners(self.data_dir, league, season.settings.my_team_id, lost)
        out = season_scorecard.league_payload(
            league,
            season,
            is_public,
            season_record.records(folder),
            season_decisions.load(folder),
            system,
            week,
            box,
            queued,
            winners,
        )
        if own:
            self._save_ids(box)
        return out

    def _save_ids(self, box: season_scorecard.BoxScores) -> None:
        with self._ids_lock:
            box.save()

    def scorecards(self, week: int | None = None, system: str | None = None) -> dict[str, Any]:
        """Every league's scorecard of ``week`` (the last any league recorded by default), the
        public leagues' odds pooled, and the week as markdown for the AUTOPILOT tracker."""
        payloads, skipped = self._all_scorecards(system)
        # The markdown is public: a league's own failure text stays in the JSON.
        out = season_scorecard.all_payload(
            payloads, week, [{**x, "reason": "its scorecard failed"} for x in skipped]
        )
        return {**out, "skipped": skipped, "generated_at": self.clock().isoformat()}

    def _all_scorecards(
        self, system: str | None
    ) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
        """Every league's scorecard of all its recorded weeks, read with one box-score cache,
        and the leagues whose scorecard failed with the reason."""
        payloads, skipped = [], []
        box = season_scorecard.BoxScores.at(self.data_dir, nba_today(self.clock()))
        queue = season_history.queue_entries(self.data_dir)
        for league in leagues.leagues(self.data_dir):
            try:
                payloads.append(self.scorecard(league, None, system, box, queue))
            except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
                reason = exc.detail if isinstance(exc, HTTPException) else type(exc).__name__
                skipped.append({"league": league, "reason": str(reason)})
        self._save_ids(box)
        return payloads, skipped

    def progress(self, system: str | None = None) -> dict[str, Any]:
        """The Progress view (#129): every league's scorecard over the season as series by week,
        pooled over the public leagues, with the knob file and the Monday notes; reads only."""
        payloads, skipped = self._all_scorecards(system)
        knobs, problems = season_knobs.load_knobs(self.data_dir)
        notes, found = season_progress.load_notes(self.data_dir)
        calendar = self._cached_calendar()
        out = season_progress.payload(
            payloads,
            knobs,
            notes,
            nba_today(self.clock()),
            calendar.weeks if calendar is not None else (),
            [*problems, *found],
            skipped,
            system,
        )
        return {**out, "generated_at": self.clock().isoformat()}

    def history(
        self,
        league: str | None = None,
        start: date | None = None,
        end: date | None = None,
    ) -> dict[str, Any]:
        """The History screen (#334): every move and trade in every league, the private one too,
        each with why it was made and how it came out; reads only. A league that does not read
        leaves the others, and says so."""
        today = nba_today(self.clock())
        queue = season_history.queue_entries(self.data_dir)
        rows: list[dict[str, Any]] = []
        names: dict[str, str] = {}
        skipped: list[dict[str, str]] = []
        for lg in leagues.leagues(self.data_dir):
            if league is not None and lg != league:
                continue
            try:
                base, _ = base_settings(self.data_dir, lg)
                got, said = season_history.league_rows(
                    lg,
                    Season.from_parts(base, load_parts(self.data_dir, lg)),
                    season_dir(self.data_dir, lg),
                    self.data_dir,
                    queue.get(lg, ()),
                    today,
                    season_decisions.TRANSACTIONS_TZ,
                )
            except Exception as exc:  # noqa: BLE001 - one league's failure leaves the others
                skipped.append({"league": lg, "reason": _failure(exc)})
                continue
            rows += got
            names |= said
        out = season_history.payload(rows, names, league, start, end, skipped)
        return {**out, "generated_at": self.clock().isoformat()}

    def monday(
        self, monday: date | None = None, dry_run: bool = False, force: bool = False
    ) -> dict[str, Any]:
        """The Monday hill-climb step (#152) for ``monday``, this week's by default: the
        verdicts due, at most one knob change, the knob file and the Monday note written."""
        day = monday or season_hillclimb.monday_of(nba_today(self.clock()))
        return season_hillclimb.run(
            self.data_dir,
            day,
            self.clock(),
            self.progress,
            season_hillclimb.scorings(self.data_dir, self._base),
            dry_run,
            force,
        )

    # ------------------------------------------------------------------ freshness
    def status(self) -> dict[str, Any]:
        """The freshness light (#153): the daily exports, each league's Yahoo reads and its
        recommendations against the inputs they rest on; reads only."""
        # The Mac's clock, where the routine runs: its day and its due time.
        now = self.clock().astimezone(self.local_tz)
        found = season_status.exports_found(self.data_dir)
        exports = st.exports(found, now)
        projection_at = max((found[k][1] for k in st.RESTS_ON if found.get(k)), default=None)
        out = []
        for league in leagues.leagues(self.data_dir):
            try:
                base, is_public = self._base(league)
            except HTTPException as exc:
                out.append({"league": league, "state": st.RED, "error": str(exc.detail)})
                continue
            parts = load_parts(self.data_dir, league)
            fetched = {k: p.fetched_at for k, p in parts.items()}
            read_at = max(fetched.values(), default=None)
            folder = season_dir(self.data_dir, league)
            if is_public:
                # The service's own job; after a restart, the last one its log has.
                job = self.job(league)
                last = job.to_dict() if job else season_status.last_refresh(folder)
                snapshot = season_status.snapshot_at(folder / SNAPSHOTS, PUBLIC)
                rows = [st.refresh_row(last, read_at, snapshot, now, live=job is not None)]
                kind = "Yahoo"
            else:
                rows = st.pages(fetched, now)
                newest = max(fetched, key=fetched.__getitem__, default=None)
                kind = newest.split("/", 1)[0] if newest else "Yahoo"
            entries = season_status.latest_entries(folder, nba_today(now))
            solved = self._solved(league)
            recs = st.recommendations(entries, projection_at, read_at, now, kind, solved)
            name = Season.from_parts(base, parts).settings.name
            out.append(st.league(league, name, is_public, rows, recs, exports["state"]))
        routine = st.routine_row(season_status.routine_marker(self.data_dir), now)
        return st.payload(routine, exports, out, now)

    def _solved(self, league: str) -> dict[str, Any] | None:
        """Today's moves solve on the league's current inputs, kept by this service in the
        system in force, logged or not (the Moves view's own is not, #240): its time, system
        and plan, for the light (#305); None when there is none."""
        system = self._system(league, None)
        key = (league, system, "moves", nba_today(self.clock()), self._moves_stamp(league))
        payload = self.moves_cache.peek(key)
        at = self._moves_at.get(key)
        if payload is None or at is None:
            return None
        built = self.moves_cache.peek((*key[:2], "built", *key[3:]))
        return {
            "at": at.isoformat(),
            "system": built.system if built is not None else {"key": system},
            "plan": payload.get("plan"),
        }

    # ------------------------------------------------------------------ refresh
    def start_refresh(self, league: str) -> RefreshJob:
        """The league's refresh: the one running, else a new one in the background, within
        :data:`REFRESH_DEADLINE` (a running job past it is ended first, #166)."""
        self._base(league)
        with self._guard:
            job = self.jobs.get(league)
            self.expire(job)
            if job is not None and job.status == "running":
                return job
            job = self.jobs[league] = RefreshJob(league, deadline=REFRESH_DEADLINE)
        threading.Thread(
            target=self.run_refresh, args=(job,), daemon=True, name=f"season-{league}"
        ).start()
        return job

    def job(self, league: str) -> RefreshJob | None:
        """The league's last refresh job, ended first when it ran past its deadline (#166)."""
        job = self.jobs.get(league)
        self.expire(job)
        return job

    def expire(self, job: RefreshJob | None) -> None:
        """End ``job`` failed when it is running past its deadline (#166), its worker perhaps
        still in a read: logged, and the light and the next refresh see it ended."""
        running = job is not None and job.status == "running"
        if running and job.overdue():
            job.end("failed", job.late(), log=self._log_refresh)

    def run_refresh(self, job: RefreshJob) -> RefreshJob:
        league = job.league
        log_refresh(self.data_dir, job)
        status, error = "failed", "the refresh stopped before it ended"
        # The pages an earlier refresh read before the rate limit stopped it (#180).
        hold = self.held.pop(league, None) or Hold(self.clock)
        hold.clock = self.clock
        limited: public.RateLimited | None = None
        try:
            base, is_public = self._base(league)
            if not is_public:
                raise public.PrivateLeague(
                    f"league {league} is private: open its pages in Chrome with the extension"
                )
            # Every read checks the deadline, and so does every step (#166); a backoff on the
            # rate limit waits only inside it, and the pages read are held for a resume (#180).
            fetch = deadlined(hold.wrap(public.bounded(self.fetch_factory(), job.may_wait)), job)
            today = nba_today(self.clock())

            def progress(step: str, done: int, total: int) -> None:
                job.check()
                job.step, job.done, job.total = step, done, total

            received = public.refresh_parts(
                league,
                base,
                fetch,
                today,
                progress=progress,
                warn=job.warnings.__setitem__,
                clock=hold.stamp,
            )
            settings = base.merged(next(p.data for p in received if p.key == "settings"))
            job.at("calendar")
            calendar = self._calendar(league, settings, fetch, today)
            job.at("pairs")
            weeks = self._unpaired(league, base, received, calendar, today)
            received += public.pairings_parts(league, weeks, fetch, step=job.at, clock=hold.stamp)
            job.at("lineups")
            received += (
                public.lineup_parts(
                    league,
                    base.my_team_id,
                    self._lineup_days(league, base.my_team_id, calendar, today),
                    fetch,
                    step=job.at,
                    clock=hold.stamp,
                )
                if base.my_team_id is not None
                else []
            )
            job.at("schedule")
            self._save_with_schedule(league, received, calendar, today)
            job.at("box scores")
            self._box_scores(job, fetch, today, calendar)
            job.at("flag inputs")
            self._record_adds(league, today)
            self._flag_inputs(job, fetch, today)
            job.check()
            status, error = "done", None
        except RefreshDeadline as exc:
            status, error = "failed", str(exc)
        except public.PrivateLeague as exc:
            status, error = "private", str(exc)
        except public.RateLimited as exc:
            limited = exc
            status, error = "failed", self._limited(job, hold, exc)
        except (public.FetchError, pages.PageError) as exc:
            status, error = "failed", str(exc)
        except HTTPException as exc:
            status, error = "failed", str(exc.detail)
        except Exception as exc:  # noqa: BLE001 - the job reports what broke instead of dying silently
            status, error = "failed", f"{type(exc).__name__}: {exc}"
        finally:
            # The total counted every players page; the pool may have ended sooner. A job the
            # deadline already ended keeps that end (#166). Only the rate limit keeps the pages
            # read for the next refresh (#180).
            done = {"step": "done", "total": job.done} if status == "done" else {}
            if limited is not None:
                kept = self.held[league] = hold.kept()
                done |= {
                    "rate_limited": True,
                    "retry_after": limited.retry_after,
                    "held": len(kept.earlier),
                }
            job.end(status, error, log=self._log_refresh, resumed=len(hold.taken), **done)
        return job

    def _log_refresh(self, job: RefreshJob) -> None:
        log_refresh(self.data_dir, job)

    def _limited(self, job: RefreshJob, hold: Hold, exc: public.RateLimited) -> str:
        """The error of a refresh Yahoo's rate limit ended: the answer, where the job got to and
        the pages held for the next one, until when on the Mac's clock (#180)."""
        why = f"HTTP {exc.status}" if exc.status else "its reads paused"
        kept = hold.kept()
        until = kept.until()
        held = (
            f"{len(kept.earlier)} pages held until {until.astimezone(self.local_tz):%H:%M}"
            if until is not None
            else "no pages held"
        )
        wait = f"; read again in {math.ceil((exc.retry_after or 0) / 60)} min"
        return f"rate limited by Yahoo ({why}) at {job.step} {job.done}/{job.total}; {held}{wait}"

    def _lineup_days(
        self, league: str, team: int | None, calendar: Calendar | None, today: date
    ) -> list[date]:
        """The days whose lineup a refresh reads: today and the days after it in this week every
        time (#107), and each day before today of this week or the last until it was read after
        the day (#149), since a lineup read on its own day may change later that day."""
        week = calendar.week_of(today) if calendar is not None else None
        if calendar is None or week is None or team is None:
            return []
        last = calendar.week_of(week.start - timedelta(days=1))
        parts = load_parts(self.data_dir, league)
        past = [d for w in (last, week) if w is not None for d in w.days() if d < today]
        again = [d for d in past if not _read_after(parts.get(lineup_key(team, d)), d)]
        return again + week.days(today)

    def _unpaired(
        self,
        league: str,
        base: SeasonSettings,
        received: list[Part],
        calendar: Calendar | None,
        today: date,
    ) -> list[int]:
        """The regular weeks ahead whose pairs the season lacks once ``received`` is merged:
        each is read once, and again only while its page lists no pairs."""
        parts = load_parts(self.data_dir, league)
        for part in received:
            parts = merge_part(parts, part)
        if calendar is not None:
            parts = merge_part(parts, Part("calendar", self.clock(), PUBLIC, calendar.to_dict()))
        return Season.from_parts(base, parts).weeks_unpaired(today)

    def _save_with_schedule(
        self,
        league: str,
        received: list[Part],
        calendar: Calendar | None,
        today: date,
    ) -> None:
        """Merge ``received`` with the calendar and the NBA schedule for the days the view counts
        games on into the league's season, and save it. The day's first call checks the next
        days' copies first (:meth:`_check_schedule`)."""
        if calendar is not None:
            received.append(Part("calendar", self.clock(), PUBLIC, calendar.to_dict()))
        # Before the league's lock: a snapshot posted meanwhile does not wait on the check.
        days = _schedule_days(calendar, today)
        self._check_schedule(days[: season_inputs.DAYS_AHEAD], today)
        read = nba_schedule.saved_days(days, self.data_dir / SCHEDULE_DIR)
        with self.lock(league):
            parts = load_parts(self.data_dir, league)
            old = (parts.get("schedule").data if "schedule" in parts else {}).get("days", {})
            received.append(Part("schedule", self.clock(), PUBLIC, {"days": {**old, **read}}))
            for part in received:
                parts = merge_part(parts, part)
            save(self.data_dir, league, parts, received, PUBLIC, self.clock())

    def _check_schedule(self, days: list[date], today: date) -> None:
        """The day's one check of ``days``' copies against Hashtag Basketball's grid (#556,
        ``season_schedule``), by whichever refresh comes first. Its reader is its own: a job's
        (:func:`deadlined`, :class:`Hold`) posts no form, and its deadline inside the check would
        read as a failed check. Never paced with Yahoo's."""
        with self._schedule_lock:
            if not season_schedule.due(self.data_dir, today):
                return
            folder, now = self.data_dir / SCHEDULE_DIR, self.clock()
            read = public.unpaced(self.fetch_factory())
            body = season_schedule.check(self.data_dir, folder, days, read, now, today)
        if body["error"]:
            LOG.warning("the schedule check failed, the copies stand: %s", body["error"])
        elif body["changes"]:
            LOG.warning("schedule: %s", season_schedule.changes_text(body["changes"]))

    # ------------------------------------------------------------------ a private league's extras
    def start_extras(self, league: str) -> RefreshJob | None:
        """A private league's public parts, in the background, when its season lacks them or
        its schedule is older than :data:`nba_schedule.MAX_AGE`: the week calendar (the shared
        cache a public league's refresh writes; no page of a private league answers the probe),
        the NBA schedule and the box scores. Its Yahoo pages come from the extension's
        snapshots."""
        parts = load_parts(self.data_dir, league)
        schedule = parts.get("schedule")
        fresh = schedule is not None and self.clock() - schedule.fetched_at < nba_schedule.MAX_AGE
        if fresh and ("calendar" in parts or self._cached_calendar() is None):
            return None
        with self._guard:
            job = self.jobs.get(league)
            if job is not None and job.status == "running":
                return job
            job = self.jobs[league] = RefreshJob(league, step="schedule")
        threading.Thread(
            target=self.run_extras, args=(job,), daemon=True, name=f"season-extras-{league}"
        ).start()
        return job

    def run_extras(self, job: RefreshJob) -> RefreshJob:
        try:
            today = nba_today(self.clock())
            # The extension's page posts start these reads: never paced with, nor refused by,
            # the public refreshes' Yahoo limit (#180).
            fetch = public.unpaced(self.fetch_factory())
            calendar = self._cached_calendar()
            self._save_with_schedule(job.league, [], calendar, today)
            job.step = "box scores"
            self._box_scores(job, fetch, today, calendar)
            job.step = "flag inputs"
            self._flag_inputs(job, fetch, today)
            job.status, job.step = "done", "done"
        except Exception as exc:  # noqa: BLE001 - the job reports what broke instead of dying silently
            job.status, job.error = "failed", f"{type(exc).__name__}: {exc}"
        finally:
            job.finished_at = datetime.now(UTC)
        return job

    def _cached_calendar(self) -> Calendar | None:
        try:
            return Calendar.from_dict(json.loads(calendar_path(self.data_dir).read_text()))
        except (OSError, ValueError, KeyError):
            return None

    def _calendar(
        self, league: str, settings: SeasonSettings, fetch: public.Fetch, today: date
    ) -> Calendar | None:
        """The season's matchup weeks, from the shared cache when it reaches the season's end;
        else read once from the league's team page, one request per Monday."""
        end = settings.end_date
        if end is None:
            return None
        cached = self._cached_calendar()
        if (
            cached is not None
            and cached.weeks
            and cached.weeks[-1].end >= end
            and not cached.estimated
        ):
            return cached
        week = settings.current_week or 1
        first = monday_of(today) - timedelta(weeks=week - 1)
        team = settings.my_team_id or 1
        labels = public.week_labels(league, team, mondays(first, end), fetch)
        calendar = build_calendar(first, end, labels)
        _write_json(calendar_path(self.data_dir), calendar.to_dict())
        return calendar

    # ------------------------------------------------------------------ snapshot
    def snapshot(self, league: str, body: SnapshotBody) -> dict[str, Any]:
        base, is_public = self._base(league)
        today = nba_today(self.clock())
        received: list[Part] = []
        skipped: list[dict[str, str]] = []
        trades: list[str] = []
        for page in body.pages:
            at = page.fetched_at or self.clock()
            try:
                key, alone = self._read_trades(league, page, at)
                if key is not None:
                    trades.append(key)
                if alone:
                    continue
                received.extend(_page_parts(league, page.url, page.html, at, today))
            except pages.PageError as exc:
                skipped.append({"url": page.url, "reason": str(exc)})
        for given in body.parts:
            if not _known_key(given.key):
                skipped.append({"key": given.key, "reason": "unknown part"})
                continue
            received.append(
                Part(given.key, given.fetched_at or self.clock(), EXTENSION, given.data)
            )
        with self.lock(league):
            parts = load_parts(self.data_dir, league)
            for part in received:
                parts = merge_part(parts, part)
            try:
                Season.from_parts(base, parts)
            except (KeyError, TypeError, ValueError) as exc:
                raise HTTPException(400, f"the snapshot does not read: {exc}") from exc
            if received:
                save(self.data_dir, league, parts, received, EXTENSION, self.clock())
        if any(p.key == "available" for p in received):
            self._record_adds(league, today)
        summary = self.summary(league)
        if received and not is_public:
            self.start_extras(league)
        accepted = [p.key for p in received] + trades
        return {"accepted": accepted, "skipped": skipped, "season": summary}

    # ------------------------------------------------------------------ trade offers (#535)
    def _read_trades(
        self, league: str, page: SnapshotPage, at: datetime
    ) -> tuple[str | None, bool]:
        """The trade offers a posted page shows (#535), kept in ``season/trades.json``: my own
        team page of today, and an offer's own page. Answers the key accepted, None when the page
        reads no offer, and whether the page is done with: an offer's page, or one posted for its
        offers alone, gives no season part, so ``state.json`` is not written and no league is
        solved again for it."""
        alone = page.only == season_offers.KEY
        kind, info = pages.page_kind(page.url)
        mine = kind == "team" and "date" not in info
        if kind != "trade" and not mine:
            if alone:
                raise pages.PageError(f"a {kind} page shows no trade offers")
            return None, False
        if info["league"] != str(league):
            raise pages.PageError(f"the page is league {info['league']}'s, not {league}'s")
        season = self.season(league)
        s = season.settings
        if s.scoring == "points" or s.my_team_id is None or info["team_id"] != s.my_team_id:
            if kind == "trade" or alone:
                why = season_offers.POINTS_REASON if s.scoring == "points" else "not my team's page"
                raise pages.PageError(why)
            return None, False
        folder = season_dir(self.data_dir, league)
        if kind == "trade":
            with self.lock(league):
                sides = pages.parse_trade_page(page.html, league)
                counts = pages.parse_trade_day(page.html, nba_today(at))
                days_out = None if counts is None else (counts - nba_today(at)).days
                doc, which = season_offers.read_page(
                    season_offers.load(folder), info["trid"], at, sides, s.my_team_id, days_out
                )
                if which is None:
                    raise pages.PageError(f"offer {info['trid']} was not seen on my team page")
                season_offers.save(folder, doc)
            first = season_offers.keep_sample(self.data_dir, f"{which}-trade", page.html)
            if sides is None and not first:  # one page the parser could not read, to see why
                season_offers.keep_sample(self.data_dir, f"unread-{which}-trade", page.html)
            return f"trade/{info['trid']}", True
        rows = pages.parse_pending_trades(page.html)
        if rows is None:
            if alone:
                raise pages.PageError("not my own signed-in team page: no trade offers read")
            return None, False
        teams = [(t.team_id, t.name) for t in season.teams]
        with self.lock(league):
            doc = season_offers.load(folder)
            season_offers.save(
                folder, season_offers.read_offers(doc, rows, at, teams, s.my_team_id)
            )
        for name in season_offers.team_samples(rows):
            season_offers.keep_sample(self.data_dir, name, page.html)
        return season_offers.KEY, alone

    def trades_view(self, league: str) -> dict[str, Any]:
        """``GET /seasons/{league}/trades``: my open trade offers as last read, those that left,
        and the pages a pass opens for them (my team page, then each offer's own)."""
        season = self.season(league)
        s = season.settings
        doc = season_offers.load(season_dir(self.data_dir, league))
        view = season_offers.view(doc, s.scoring, self.clock())
        view["offers"] = [self._with_verdict_in_force(league, season, o) for o in view["offers"]]
        rows = [*view["offers"], *view["left"]]
        named = {k for o in rows for k in season_verdicts.players_of(o)}
        names = _player_names(season)
        view["players"] = {str(k): names[k] for k in sorted(named) if k in names}
        page = None
        if s.my_team_id is not None and s.scoring != "points":
            page = public.team_url(league, s.my_team_id)
        due = [public.trade_url(league, s.my_team_id, t) for t in view.pop("due")] if page else []
        return {"league": league, "page": page, "pages": due, **view}

    def _verdict_inputs(self, league: str, season: Season, offer: Mapping[str, Any]) -> str:
        """The digest of what a verdict on ``offer`` rests on now (#536)."""
        exports = [
            (f.name, f.stat().st_mtime_ns)
            for pattern in (*BBM_ROS, BBM_THIS_WEEK, BBM_NEXT_WEEK)
            for f in self.data_dir.glob(pattern)
        ]
        sides = (season.settings.my_team_id, offer.get("team_id"))
        rosters = [
            [
                (sp.player.yahoo_id, sp.slot, sp.player.status)
                for sp in season.rosters.get(t, ())  # type: ignore[arg-type]
            ]
            for t in sides
        ]
        knobs = season_knobs.for_league(self.data_dir, league)
        return season_verdicts.inputs_of(nba_today(self.clock()), exports, rosters, offer, knobs)

    def _with_verdict_in_force(
        self, league: str, season: Season, offer: Mapping[str, Any]
    ) -> dict[str, Any]:
        """The offer with the verdict in force. One whose inputs changed is out of force:
        ``verdict`` then says why there is none, and the old one moves to ``last_verdict``, to be
        shown and never acted on."""
        v = offer.get("verdict")
        if not v or not v.get("verdict"):
            return dict(offer)
        if v.get("inputs") == self._verdict_inputs(league, season, offer):
            return dict(offer)
        stale = {"verdict": None, "reason": season_verdicts.CHANGED, "at": v.get("at")}
        return {**offer, "verdict": stale, "last_verdict": v}

    def judge_trades(self, league: str, budget_s: float) -> dict[str, Any]:
        """``POST /seasons/{league}/trades/judge`` (#536): a verdict on every open offer to me
        that has none in force, kept beside it. One whose players are not read, or whose counter
        search outruns ``budget_s`` (the call's, over all its offers), keeps the reason and is
        judged on the next call. Answers the offers with their verdicts and, for each one the
        phone was not told of, its alert."""
        season = self.season(league)
        folder = season_dir(self.data_dir, league)
        judged: list[int] = []
        until = time.monotonic() + budget_s
        # One judging of a league at a time; the reads of its pages wait for neither.
        with self.lock(f"trades/{league}"):
            offers = [
                o
                for o in season_offers.load(folder)["offers"]
                if o["direction"] == season_offers.TO_ME
            ]
            table = None
            for offer in offers if season.settings.scoring != "points" else ():
                inputs = self._verdict_inputs(league, season, offer)
                kept = offer.get("verdict") or {}
                if kept.get("verdict") and kept.get("inputs") == inputs:
                    continue
                start = time.monotonic()
                try:
                    if season_verdicts.terms_of(offer) is None:
                        raise of.NotJudged(season_verdicts.NO_TERMS)
                    knobs = season_knobs.for_league(self.data_dir, league)
                    built = self._trade_league(league, None)
                    if table is None:
                        table = season_verdicts.table(built, self._built(league, None), knobs)
                    trade = season_verdicts.offer_trade(built, offer, nba_today(self.clock()))
                    found = of.judge(table, trade, lambda: time.monotonic() > until)
                    entry = season_verdicts.entry(
                        found, inputs, self.clock(), time.monotonic() - start
                    )
                except (of.NotJudged, of.Unfinished) as exc:
                    entry = season_verdicts.unjudged(str(exc), inputs, self.clock())
                except HTTPException as exc:
                    entry = season_verdicts.unjudged(str(exc.detail), inputs, self.clock())
                with self.lock(league):
                    doc = season_offers.with_verdict(
                        season_offers.load(folder), offer["trid"], entry
                    )
                    if doc is not None:
                        season_offers.save(folder, doc)
                        judged.append(offer["trid"])
        names = _player_names(season)
        now_open = [
            o
            for o in season_offers.load(folder)["offers"]
            if o["direction"] == season_offers.TO_ME and season.settings.scoring != "points"
        ]
        return {
            "league": league,
            "judged": judged,
            "offers": now_open,
            "unjudged": [
                {"trid": o["trid"], "reason": (o.get("verdict") or {}).get("reason")}
                for o in now_open
                if not (o.get("verdict") or {}).get("verdict")
            ],
            "alerts": [
                {"trid": o["trid"], **season_verdicts.alert(league, o, names)}
                for o in now_open
                if season_offers.alert_due(o)
            ],
        }

    def trade_alerted(self, league: str, trid: int, judged: bool) -> dict[str, Any]:
        """``POST /seasons/{league}/trades/{trid}/alerted?judged=``: an alert of the offer went
        out. One that gave a verdict (``judged``) is the last; after one that said "not judged",
        the first verdict is still told."""
        folder = season_dir(self.data_dir, league)
        with self.lock(league):
            doc = season_offers.load(folder)
            offer = season_offers.open_offer(doc, trid)
            if offer is None:
                raise HTTPException(404, f"no open offer {trid} to me in {league}")
            season_offers.alerted(offer, judged, self.clock())
            season_offers.save(folder, doc)
        return {"league": league, "trid": trid, "alerted_at": offer["alerted_at"]}

    def _trade_lines(self, league: str) -> list[str]:
        """The digest's lines for the league's open offers to me (#536)."""
        season = self.season(league)
        if season.settings.scoring == "points":
            return []
        offers = self.trades_view(league)["offers"]
        return season_verdicts.digest_lines(
            league, offers, _player_names(season), self._is_private(league)
        )


#: The budget of one call that judges a league's trade offers, seconds (#536).
JUDGE_BUDGET_S = 360.0


def _player_names(season: Season) -> dict[int, str]:
    """Every player the league's state names, by id."""
    names = {a.player.yahoo_id: a.player.name for a in season.available}
    for spots in season.rosters.values():
        names |= {sp.player.yahoo_id: sp.player.name for sp in spots}
    return names


#: The skip reasons the public digest prints as they are; any other reads as a failure.
NO_SEASON = "no season read yet"


def _failure(exc: Exception) -> str:
    """A league's failure for the queue's row: an HTTP refusal's own words, else the type."""
    if isinstance(exc, HTTPException):
        return str(exc.detail)
    return f"{type(exc).__name__}: {exc}"


def _resolver(
    resolved: dict[str, str],
    now: datetime,
    rejudged: Mapping[str, dict[str, Any]] | None = None,
    needs: Mapping[str, dict[str, Any] | None] | None = None,
) -> Callable[[dict[str, Any] | None], dict[str, Any]]:
    """An earlier queue's change that sets the claims the transactions settled (#171), and the
    open claims' verdicts once judged again (#345) and the held-slot moves they need (#364)."""

    def change(body: dict[str, Any] | None) -> dict[str, Any]:
        body = body or {}
        for e in body.get("entries") or []:
            if e.get("id") in resolved and not e.get("resolved"):
                e["resolved"] = resolved[e["id"]]
                e["resolved_at"] = now.isoformat()
        _rejudge_into(body.get("entries") or [], rejudged or {}, needs or {})
        return body

    return change


def _with_cancels(row: dict[str, Any], cancels: Mapping[str, Any]) -> dict[str, Any]:
    """The row with each open claim's live cancel (#345 PR 2), as its entry has it now."""
    pending = row.get("pending")
    if not pending or not cancels:
        return row
    return {
        **row,
        "pending": [
            {**c, "cancel": cancels[str(c.get("id"))]}
            if isinstance(c, Mapping) and str(c.get("id")) in cancels
            else c
            for c in pending
        ],
    }


def _rejudge_into(
    entries: list[dict[str, Any]],
    rejudged: Mapping[str, dict[str, Any]],
    needs: Mapping[str, dict[str, Any] | None] | None = None,
) -> None:
    """Each open claim's verdict judged again (#345) on its entry, and the held-slot move it
    needs (``il_need``, #364; removed once it needs none): never on one resolved, nor on a free
    agent added at once."""
    needs = needs or {}
    for e in entries:
        if e.get("outcome") != qa.CLAIMED or e.get("resolved"):
            continue
        if e.get("id") in rejudged:
            e["rejudge"] = rejudged[e["id"]]
        if e.get("id") in needs:
            if needs[e["id"]] is None:
                e.pop("il_need", None)
            else:
                e["il_need"] = needs[e["id"]]


def _public_reason(reason: str) -> str:
    return reason if reason == NO_SEASON else "its flags failed"


def _known_key(key: str) -> bool:
    fixed = {
        "settings",
        "players",
        "league",
        "available",
        "transactions",
        "calendar",
        "schedule",
        "draft",
        "league_settings",
        YAHOO_WEEK,
    }
    return key in fixed or key.startswith(("roster/", "matchup/", "pairings/", "lineup/"))


def _read_after(part: Part | None, day: date) -> bool:
    """Whether a day's lineup was read after the day, so that it is final (#149)."""
    return part is not None and nba_today(part.fetched_at) > day


def _lineup_pages(
    season: Season, calendar: Calendar | None, today: date, recorded: Week | None = None
) -> list[str]:
    """The pages a private league's lineups need from the user's Chrome: the settings page
    until every field it gives was read (#316), my team page shown for each day of this week from today, and for each
    day of the ``recorded`` week not read after it (#149)."""
    s = season.settings
    out = [] if s.page_rules_read else [public.settings_page_url(s.league)]
    week = calendar.week_of(today) if calendar is not None else None
    if week is not None and s.my_team_id is not None:
        out += [public.team_url(s.league, s.my_team_id, d) for d in week.days(today)]
    if recorded is not None and s.my_team_id is not None:
        final = season_lineup.final_reads(season, s.my_team_id, recorded.days())
        out += [
            public.team_url(s.league, s.my_team_id, d)
            for d in recorded.days()
            if d < today and d not in final
        ]
    return out


def _page_parts(league: str, url: str, html: str, at: datetime, today: date) -> list[Part]:
    """The season parts one league page gives: one, except that the players page in Yahoo's
    projection view also gives the projection rows."""
    kind, info = pages.page_kind(url)
    part = _page_part(league, kind, info, html, at, today)
    if kind == "players" and info.get("view") == pages.PROJECTION_VIEW:
        rows = pages.parse_projection_page(html)["rows"]
        seen = at.isoformat()
        data = {"upsert": True, "rows": [{**r, "seen_at": seen} for r in rows]}
        return [part, Part(YAHOO_WEEK, at, EXTENSION, data)]
    return [part]


def _page_part(
    league: str, kind: str, info: dict[str, Any], html: str, at: datetime, today: date
) -> Part:
    if info["league"] != str(league):
        raise pages.PageError(f"the page is league {info['league']}'s, not {league}'s")
    if kind == "league":
        if "matchup_week" in info:
            # Another week's pairs (the week select): its own part, never this week's league
            # part, so it moves neither the standings nor the current week.
            week = int(info["matchup_week"])
            return Part(pairings_key(week), at, EXTENSION, pages.parse_pairings(html, week))
        return Part("league", at, EXTENSION, pages.parse_league_page(html))
    if kind == "team":
        d = pages.parse_team_page(html, info["team_id"])
        if "date" in info:
            # Another day's lineup (#107): its own part, never the roster today's page holds.
            return Part(lineup_key(info["team_id"], info["date"]), at, EXTENSION, d)
        return Part(roster_key(info["team_id"]), at, EXTENSION, d)
    if kind == "settings":
        return Part("league_settings", at, EXTENSION, pages.parse_settings_page(html))
    if kind == "players":
        d = pages.parse_players_page(html, today)
        return Part(
            "available",
            at,
            EXTENSION,
            {**d, "upsert": True, "rows": [{**r, "seen_at": at.isoformat()} for r in d["rows"]]},
        )
    if kind == "matchup":
        # The pair the URL asked for: a page showing another is skipped, never stored as it.
        d = pages.parse_matchup_page(html, info.get("week"), info.get("teams"))
        return Part(matchup_key(d["week"], d["teams"]), at, EXTENSION, d)
    if kind == "transactions":
        return Part("transactions", at, EXTENSION, pages.parse_transactions_page(html))
    if kind == "draftresults":
        return Part("draft", at, EXTENSION, pages.parse_draft_results(html))
    raise pages.PageError(f"no parser for a {kind} page")


def _played_days(calendar: Calendar | None, today: date) -> list[date]:
    """The season's days to yesterday, whose box scores are kept; the last :data:`BOX_DAYS` when
    the calendar is not known."""
    if calendar is not None and calendar.weeks:
        first, end = calendar.weeks[0].start, calendar.weeks[-1].end
    else:
        first, end = today - timedelta(BOX_DAYS), today
    last = min(end, today - timedelta(1))
    return [first + timedelta(n) for n in range((last - first).days + 1)]


def _schedule_days(calendar: Calendar | None, today: date) -> list[date]:
    """The dates the season view counts games on: the rest of the season, for the Season view
    (#116; four weeks of days when the calendar is not known)."""
    if calendar is not None:
        weeks = [w for w in calendar.weeks if w.end >= today]
        if weeks:
            last = weeks[-1].end
            return [today + timedelta(n) for n in range((last - today).days + 1)]
    return [today + timedelta(n) for n in range(7 * WEEKS_AHEAD)]


# --------------------------------------------------------------------------- views
def _team(season: Season, team_id: int | None) -> dict[str, Any] | None:
    if team_id is None:
        return None
    t = season.team(team_id)
    if t is None:
        return {"team_id": team_id, "name": f"Team {team_id}", "record": None, "rank": None}
    return {
        "team_id": t.team_id,
        "name": t.name,
        "record": t.record,
        "rank": t.rank,
        "points_for": t.points_for,
    }


def _summary(
    season: Season, is_public: bool, has_snapshot: bool, job: RefreshJob | None
) -> dict[str, Any]:
    s = season.settings
    opponent = season.opponent
    sources = sorted({src for _, src in season.fetched.values()})
    updated = season.updated_at
    return {
        "league": s.league,
        "name": s.name,
        "scoring": s.scoring,
        # A categories league's head-to-head format (#397), and where it was read.
        "h2h": s.h2h,
        "h2h_from": s.h2h_from,
        "num_teams": s.num_teams,
        "public": is_public,
        "week": s.current_week,
        "end_week": s.end_week,
        "my_team": _team(season, s.my_team_id),
        "opponent": _team(season, opponent.team_id) if opponent else None,
        "has_snapshot": has_snapshot,
        "updated_at": updated.isoformat() if updated else None,
        "sources": sources,
        "refresh": job.to_dict() if job else None,
        # The system the season views open on: the landing asks the Matchup view's own odds in it
        # (#303).
        "default_system": DEFAULT_SYSTEM,
    }


def _glance(
    season: Season, today: date, older: Sequence[Sequence[Transaction]] = ()
) -> dict[str, Any]:
    """My week at a glance: the score so far, mine first, and the adds left this week (the
    transactions page's ``older`` reads joined, #383)."""
    mine = season.settings.my_team_id
    matchup = season.matchup_of(mine)
    score = None
    if matchup is not None and matchup.score is not None:
        a, b = matchup.score
        score = [a, b] if matchup.teams[0] == mine else [b, a]
    week = season.current(today)
    adds = None
    if mine is not None and week is not None:
        limit = season.settings.max_weekly_adds
        used = mv.adds_used(season.transactions, mine, week.start, week.end, today, older)
        adds = {
            "limit": limit,
            "used": used.count,
            "complete": used.complete,
            "left": None if limit is None else max(0, limit - used.count),
        }
    return {"score": score, "adds": adds}


def _view(season: Season, today: date) -> dict[str, Any]:
    week = season.current(today)
    days_left = week.days(since=today) if week else None
    weeks_ahead = season.calendar.ahead(today, WEEKS_AHEAD) if season.calendar else []

    def games(nba_team: str | None) -> int | None:
        return season.games(nba_team, days_left) if days_left is not None else None

    rosters = {
        str(team_id): [
            {**spot.to_dict(), "games_left": games(spot.player.nba_team)} for spot in spots
        ]
        for team_id, spots in season.rosters.items()
    }
    mine = season.settings.my_team_id
    matchup = season.matchup_of(mine)
    return {
        "settings": season.settings.to_dict(),
        "today": today.isoformat(),
        "current_week": week.to_dict() if week else None,
        "weeks_ahead": [w.to_dict() for w in weeks_ahead],
        "calendar_estimated": season.calendar.estimated if season.calendar else None,
        "teams": [{**t.to_dict(), "record": t.record} for t in season.teams],
        "roster": rosters.get(str(mine), []) if mine is not None else [],
        "rosters": rosters,
        "matchups": [m.to_dict() for m in season.matchups],
        "matchup": matchup.to_dict() if matchup else None,
        "available": [
            {**a.to_dict(), "games_left": games(a.player.nba_team)} for a in season.available
        ],
        "transactions": [t.to_dict() for t in season.transactions[:TRANSACTIONS_SHOWN]],
        "fetched": {
            k: {"at": at.isoformat(), "source": src}
            for k, (at, src) in sorted(season.fetched.items())
        },
        "schedule": {
            "days": len(season.schedule),
            "first": min(season.schedule).isoformat() if season.schedule else None,
            "last": max(season.schedule).isoformat() if season.schedule else None,
        },
    }


# --------------------------------------------------------------------------- routes
class SnapshotPage(BaseModel):
    url: str = Field(description="the page's address, which says what page it is")
    html: str = Field(description="the page's HTML as the user's Chrome rendered it")
    fetched_at: datetime | None = None
    #: ``trades``: my team page read for its trade offers alone (#535), its roster left as it was.
    only: Literal["trades"] | None = None


class SnapshotPart(BaseModel):
    key: str = Field(
        description="a season part: settings, players, league, roster/<team>, available, matchup/<week>/<a>-<b>, transactions"
    )
    data: Any
    fetched_at: datetime | None = None


class SnapshotBody(BaseModel):
    pages: list[SnapshotPage] = Field(default_factory=list)
    parts: list[SnapshotPart] = Field(default_factory=list)


class TradeBody(BaseModel):
    #: The counterparty's team id.
    team: int
    #: My players who go to them, and theirs who come to me, by Yahoo id.
    give: list[int] = Field(default_factory=list)
    get: list[int] = Field(default_factory=list)
    #: The projection system; the knob file's when None (#152).
    system: str | None = Field(None, pattern="^(bbm|yahoo|blend)$")
    #: The day the trade takes effect; by default when Yahoo would process it if accepted today.
    effective: date | None = None


class LineupMode(BaseModel):
    #: The lineup executor's mode (#170): ``off``, ``dry_run`` or ``live``.
    mode: str = Field(pattern="^(off|dry_run|live)$")


class PassOpen(BaseModel):
    #: A routine's pass (#201): its kind and trigger, the leagues in the order it opens them and,
    #: for a moves pass, the entries it will check.
    kind: Literal["moves", "lineup"]
    #: ``routine_evening`` opens a moves pass only (#209): the evening has no lineup pass.
    #: ``routine_tip`` opens a lineup pass only: a tip-off's status check (#560).
    trigger: Literal["routine", "routine_late", "routine_evening", "routine_tip"]
    leagues: list[str] = Field(min_length=1)
    entries: list[str] | None = None


class PassOpening(BaseModel):
    league: str
    entry: str | None = None


class PassDone(BaseModel):
    summary: str | None = Field(None, max_length=500)


class AllMovesMode(BaseModel):
    #: The Queue screen's one switch (#205): the moves executor's mode for every public league.
    #: No cap: each league keeps the user's own.
    mode: str = Field(pattern="^(off|dry_run|live)$")


class MovesMode(BaseModel):
    #: The moves executor's mode (#171), and the user's own cap on the day's moves (None: the
    #: knob's). The body is the whole setting: a mode sent without a cap clears the user's.
    mode: str = Field(pattern="^(off|dry_run|live)$")
    cap: int | None = Field(None, ge=0, le=10)


class StrikeBody(BaseModel):
    #: Strike the bid alone (the claim placed for $0), and undo a strike.
    bid_only: bool = False
    undo: bool = False


class PickBody(BaseModel):
    """One pick (#434): its player by Yahoo id or by name; its leagues (null: all), the drop to
    make for him where he is mine (null: the cheapest), the bid (null: the bid policy's), its
    days from today (7 by default) or its last day, and who set it."""

    player: int | None = Field(None, ge=1)
    name: str | None = Field(None, min_length=2, max_length=80)
    leagues: list[str] | None = Field(None, min_length=1)
    drop: int | None = Field(None, ge=1)
    bid: int | None = Field(None, ge=0, le=1000)
    days: int | None = Field(None, ge=0, le=60)
    expires: date | None = None
    by: str = Field("dashboard", pattern=r"^[A-Za-z][A-Za-z -]{0,39}$")


class QueueSettings(BaseModel):
    #: The day's execute time on the Central clock, and Sunday's own (#209): either may be sent
    #: alone; Sunday's sent null clears it.
    execute_time: str | None = Field(None, pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")
    sunday_execute_time: str | None = Field(None, pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")


def register(
    app: FastAPI, data_dir: Path, fetch_factory: FetchFactory | None = None
) -> SeasonService:
    service = SeasonService(data_dir, fetch_factory or public.HttpFetch)
    app.state.seasons = service
    league_id = FastPath(pattern=leagues.LEAGUE_ID)
    approval_id = FastPath(pattern="^[0-9a-f]{8}$")

    @app.get("/seasons")
    def list_seasons() -> list[dict[str, Any]]:
        """Every league folder's season, for the Leagues section of the landing page."""
        out = []
        for league in leagues.leagues(data_dir):
            try:
                out.append(service.summary(league))
            except HTTPException as exc:
                out.append({"league": league, "error": str(exc.detail)})
        return out

    week_q = Query(None, ge=1, description="the week; by default the last recorded")
    scorecard_system_q = Query(
        None,
        pattern="^(bbm|yahoo|blend)$",
        description="the system scored; by default each week's in force when it began (#152)",
    )

    # Before ``/seasons/{league}``, whose pattern would refuse the word.
    @app.get("/seasons/scorecard")
    async def get_scorecards(
        week: int | None = week_q, system: str | None = scorecard_system_q
    ) -> dict[str, Any]:
        """Every league's scorecard of a week (#126), pooled, with the markdown for #127."""
        return await asyncio.to_thread(service.scorecards, week, system)

    @app.get("/seasons/status")
    async def get_status() -> dict[str, Any]:
        """The freshness light (#153): the daily exports, every league's Yahoo reads and when
        its recommendations were built against their inputs; reads only."""
        return await asyncio.to_thread(service.status)

    @app.get("/seasons/inputs")
    async def get_inputs() -> dict[str, Any]:
        """Whether the return dates, box scores and schedule are fresh (#551, #556), each stale
        one with its age and last error; reads only."""
        return await asyncio.to_thread(service.inputs)

    runs_day_q = Query(None, alias="date", description="the last day; today (Central) by default")
    runs_days_q = Query(
        1,
        ge=routine_runs.MIN_DAYS,
        le=routine_runs.MAX_DAYS,
        description="how many days back from the last day, it included",
    )

    @app.get("/routine/runs")
    def get_routine_runs(day: date | None = runs_day_q, days: int = runs_days_q) -> dict[str, Any]:
        """The routines' run logs over the days (FLOOR, #458), as written, each day with its
        pre-tip slates (#472); reads only."""
        today = service.clock().astimezone(routine_runs.CENTRAL).date()
        schedule = data_dir / SCHEDULE_DIR
        return routine_runs.runs(
            data_dir, day or today, days, lambda d: nba_schedule.load_tips(d, schedule)
        )

    @app.get("/routine/live")
    def get_routine_live() -> dict[str, Any]:
        """The routines' live progress files (FLOOR, #458), stale after an hour; reads only."""
        return routine_runs.live(data_dir, service.clock().astimezone(routine_runs.CENTRAL))

    @app.get("/progress")
    async def get_progress(system: str | None = scorecard_system_q) -> dict[str, Any]:
        """The hill-climb over the season (#129): every league's weeks against their
        projection, pooled, the moves, the knob changes and the Monday notes; reads only."""
        return await asyncio.to_thread(service.progress, system)

    history_league_q = Query(None, description="one league; every league by default")
    history_from_q = Query(None, alias="from", description="the first day")
    history_to_q = Query(None, alias="to", description="the last day")

    @app.get("/history")
    async def get_history(
        league: str | None = history_league_q,
        start: date | None = history_from_q,
        end: date | None = history_to_q,
    ) -> dict[str, Any]:
        """Every move and trade, why it was made and how it came out (#334); reads only."""
        return await asyncio.to_thread(service.history, league, start, end)

    monday_q = Query(None, description="the Monday; this week's by default")

    @app.post("/autopilot/monday")
    async def post_monday(
        monday: date | None = monday_q,
        dry_run: bool = Query(False, description="answer the step, write nothing"),
        force: bool = Query(
            False, description="undo the Monday's own change (never one judged) and run again"
        ),
    ) -> dict[str, Any]:
        """The Monday hill-climb step (#152): the verdicts due, at most one knob change from
        the rule table, the knob file and the Monday note; once a Monday."""
        return await asyncio.to_thread(service.monday, monday, dry_run, force)

    queue_day_q = Query(None, alias="date", description="the day; today by default")

    @app.get("/autopilot/queue")
    def get_queue(day: date | None = queue_day_q) -> dict[str, Any]:
        """A day's queue of the moves executor (#171); reads only."""
        return service.queue(day)

    @app.post("/autopilot/queue/build")
    async def post_queue_build() -> dict[str, Any]:
        """Build today's queue from the day's moves solves in the decision log (#171); never a
        solve. Again the same day, it keeps what was struck or executed."""
        return await asyncio.to_thread(service.build_queue)

    @app.put("/autopilot/queue/settings")
    def put_queue_settings(body: QueueSettings) -> dict[str, Any]:
        """The execute times, the dashboard's own click (#171, Sunday's #209)."""
        return service.set_execute_time(body)

    @app.get("/autopilot/picks")
    def get_picks() -> dict[str, Any]:
        """The user's picks (#434); reads only."""
        return service.picks()

    @app.put("/autopilot/picks")
    async def put_pick(body: PickBody) -> dict[str, Any]:
        """Set one pick (#434): the Queue screen's box, or a session on the user's word."""
        return await asyncio.to_thread(service.set_pick, body)

    @app.delete("/autopilot/picks/{player}")
    def delete_pick(player: int) -> dict[str, Any]:
        """Remove a pick (#434)."""
        return service.remove_pick(player)

    @app.post("/autopilot/queue/{entry}/strike")
    def post_strike(entry: str, body: StrikeBody | None = None) -> dict[str, Any]:
        """The user's veto on a queue entry (#171): strike it or its bid, or undo either."""
        body = body or StrikeBody()
        return service.strike(entry, body.bid_only, body.undo)

    @app.get("/seasons/{league}")
    def get_season(league: str = league_id) -> dict[str, Any]:
        return service.view(league)

    @app.get("/seasons/{league}/scorecard")
    async def get_scorecard(
        league: str = league_id, week: int | None = week_q, system: str | None = scorecard_system_q
    ) -> dict[str, Any]:
        """A league's recorded weeks against the decision log (#126)."""
        return await asyncio.to_thread(service.scorecard, league, week, system)

    @app.post("/seasons/{league}/refresh", status_code=202)
    async def refresh_season(
        league: str = league_id,
        wait: bool = Query(False, description="return once the refresh is done"),
    ) -> dict[str, Any]:
        """Read the league's public sources again. A private league answers 409."""
        # One job per league, the running one or a new one, under the service's guard (#166).
        job = service.start_refresh(league)
        while wait and job.status == "running":
            await asyncio.to_thread(job.wait, 1.0)
            service.expire(job)
        if job.status == "private":
            raise HTTPException(409, job.error)
        if job.status == "failed" and job.rate_limited:
            raise HTTPException(503, job.error, headers=retry_after(job.retry_after))
        if job.status == "failed":
            raise HTTPException(502, job.error)
        return {"refresh": job.to_dict(), "season": service.summary(league)}

    system_q = Query(
        None,
        pattern="^(bbm|yahoo|blend)$",
        description="the projection system; the knob file's (#152) by default",
    )
    from_q = Query(None, alias="from", description="the first day; a week before the last")
    to_q = Query(None, alias="to", description="the last day; today")

    @app.get("/seasons/{league}/moves")
    async def get_moves(
        request: Request,
        league: str = league_id,
        system: str | None = system_q,
        source: str | None = Query(
            None,
            pattern="^page$",
            description="page: the web's look, answered at once and never logged (#240)",
        ),
    ) -> dict[str, Any]:
        """Every available player's best move on both horizons and the recommended moves. A call
        without ``source`` (the routine's) waits for the solve, within the moves budget, and
        writes one decision entry; a client that goes stops it (#306)."""
        gone = threading.Event()
        task = asyncio.ensure_future(
            asyncio.to_thread(service.moves, league, system, source, source is None, gone.is_set)
        )
        while not task.done():
            await asyncio.wait({task}, timeout=CLIENT_POLL_S)
            if not task.done() and not gone.is_set() and await request.is_disconnected():
                gone.set()
        try:
            return task.result()
        except Abandoned as exc:
            raise HTTPException(499, str(exc)) from exc

    @app.get("/seasons/{league}/best")
    async def get_best(league: str = league_id, system: str | None = system_q) -> dict[str, Any]:
        """The best recommended move when today's moves are solved; never solves them."""
        return await asyncio.to_thread(service.best, league, system)

    @app.post("/seasons/{league}/best")
    async def post_best(league: str = league_id, system: str | None = system_q) -> dict[str, Any]:
        """Solve today's moves and give the best recommended move."""
        return await asyncio.to_thread(service.best, league, system, True)

    @app.get("/seasons/{league}/moves/{player}")
    async def get_move(
        player: int,
        league: str = league_id,
        drop: int | None = Query(None, description="the player dropped for it; none: a free spot"),
        system: str | None = system_q,
    ) -> dict[str, Any]:
        """The move drawer for adding ``player``."""
        return await asyncio.to_thread(service.move_detail, league, player, drop, system)

    lock_q = Query([], description="my players no move may drop")

    @app.get("/seasons/{league}/matchup")
    async def get_matchup(league: str = league_id, system: str | None = system_q) -> dict[str, Any]:
        """My matchup this week: the projected finals and odds per category, the matchup odds,
        and what each player of both teams adds to them (#116)."""
        return await asyncio.to_thread(service.matchup, league, system)

    @app.get("/seasons/{league}/outlook")
    async def get_outlook(league: str = league_id, system: str | None = system_q) -> dict[str, Any]:
        """Every week left of my season: the win odds against its opponent (or the field), the
        summary of the regular weeks, and each week's scoreboard and my players (#116)."""
        return await asyncio.to_thread(service.outlook, league, system)

    @app.get("/seasons/{league}/lineup")
    async def get_lineup(
        league: str = league_id,
        system: str | None = system_q,
        week: int | None = Query(
            None, description="a week of the moves' four; this one by default"
        ),
    ) -> dict[str, Any]:
        """My recommended lineup for each day of the week against Yahoo's as read (#107)."""
        return await asyncio.to_thread(service.lineup, league, system, week)

    @app.get("/seasons/{league}/lineup/moves")
    async def get_lineup_moves(
        league: str = league_id,
        system: str | None = system_q,
        add: int | None = Query(None, description="one move's add; none: the solve's sets"),
        drop: int | None = Query(None, description="the player dropped for it; none: a free spot"),
    ) -> dict[str, Any]:
        """This week's lineup before and after the recommended moves, or one move (#550): a look
        at the solve already made, nothing to set."""
        return await asyncio.to_thread(service.lineup_moves, league, system, add, drop)

    steps_day_q = Query(None, alias="date", description="the day; today by default")

    @app.get("/seasons/{league}/lineup/steps")
    async def get_lineup_steps(
        league: str = league_id,
        day: date | None = steps_day_q,
        approval: str | None = Query(None, description="an approved request's id (#565)"),
        fix: str | None = Query(None, description="a safe lineup fix's id (#565)"),
    ) -> dict[str, Any]:
        """The lineup executor's steps for a day (#170); nothing here sets a lineup. With
        ``approval`` the private league's approved request's steps, and only those, and with
        ``fix`` one safe lineup fix's (#565)."""
        if fix is not None:
            return await asyncio.to_thread(
                approving, lambda: season_fixes.steps(service, league, fix, day)
            )
        if approval is not None:
            return await asyncio.to_thread(
                approving, lambda: season_approve_run.steps(service, league, approval, day)
            )
        return await asyncio.to_thread(service.lineup_steps, league, day)

    @app.get("/seasons/{league}/autopilot")
    def get_autopilot(league: str = league_id) -> dict[str, Any]:
        """The lineup executor's mode, STOP, the live check and its runs (#170)."""
        return service.autopilot(league)

    @app.post("/seasons/{league}/autopilot/lineup")
    def post_lineup_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """A run of the lineup executor, for the league's log (#170). The page's crumb is never
        posted here: a run carrying one is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a run never carries the page's crumb")
        try:
            run = season_autopilot.LineupRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_lineup_run(league, run)

    @app.put("/leagues/{league}/lineups")
    def put_lineup_mode(body: LineupMode, league: str = league_id) -> dict[str, Any]:
        """The Lineup view's mode switch, the user's own click (#170). No session, script or
        routine sets ``live``."""
        try:
            return service.set_lineup_mode(league, body.mode)
        except leagues.LeagueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.get("/seasons/{league}/autopilot/moves")
    def get_moves_autopilot(league: str = league_id) -> dict[str, Any]:
        """The moves executor's mode, STOP, the live check, its passes and the league's entries
        of today's queue (#171)."""
        return service.moves_view(league)

    @app.get("/seasons/{league}/autopilot/moves/due")
    def get_moves_due(league: str = league_id, day: date | None = steps_day_q) -> dict[str, Any]:
        """The league's queue entries due now, for the extension's execute pass (#171); nothing
        here claims or drops anyone."""
        return service.moves_due(league, day)

    @app.post("/seasons/{league}/autopilot/moves")
    def post_moves_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """An execute pass of the moves executor, for the league's log (#171). The page's crumb
        is never posted here: a pass carrying one is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a pass never carries the page's crumb")
        try:
            run = season_autopilot.MovesRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_moves_run(league, run)

    @app.post("/seasons/{league}/autopilot/drop")
    def post_drop_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """A churn's held drop on the drop page (#221 part 3), for the league's log. The page's
        crumb is never posted here: a run carrying one is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a run never carries the page's crumb")
        try:
            run = season_autopilot.DropRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_drop_run(league, run)

    @app.post("/seasons/{league}/autopilot/il")
    def post_il_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """An IL move on the team page for an open-spot claim, for the league's log (#214). The
        page's crumb is never posted here: a run carrying one is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a run never carries the page's crumb")
        try:
            run = season_autopilot.ILRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_il_run(league, run)

    @app.get("/autopilot/pretip/due")
    def get_pretip_due() -> dict[str, Any]:
        """Whether the private league's pre-tip pass is due now, and which slate (#355)."""
        return service.pretip_due()

    @app.get("/seasons/{league}/pretip")
    async def get_pretip(league: str = league_id) -> dict[str, Any]:
        """The private league's pre-tip suggestions and their push text (#355)."""
        return await asyncio.to_thread(service.pretip, league)

    @app.post("/autopilot/pretip/runs")
    def post_pretip_run(run: season_pretip.PretipRun) -> dict[str, Any]:
        """One attempt of a slate's pre-tip pass, for the day file (#355)."""
        return service.log_pretip_run(run)

    @app.get("/autopilot/private/warn")
    async def get_private_warn() -> dict[str, Any]:
        """The private league's obvious items and the warning to push now, if any (#565)."""
        return await asyncio.to_thread(service.private_warn)

    @app.post("/autopilot/private/warn/runs")
    def post_private_warn_run(run: season_obvious.WarnRun) -> dict[str, Any]:
        """One warning push, for the day file (#565)."""
        return service.log_warn_run(run)

    def approving(call: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        try:
            return call()
        except season_approvals.Refusal as no:
            raise HTTPException(no.code, no.reason) from no

    @app.get("/autopilot/private/approvals")
    async def get_approvals(response: Response) -> dict[str, Any]:
        """The approval page's requests of today, with an open one's codes (#565). Never cached,
        and reading it approves nothing."""
        response.headers["Cache-Control"] = "no-store"
        return await asyncio.to_thread(approving, lambda: season_approve_run.view(service))

    @app.post("/autopilot/private/approvals/check")
    async def post_approvals_check() -> dict[str, Any]:
        """The routine's look (#565): what to ask, push and run now."""
        return await asyncio.to_thread(approving, lambda: season_approve_run.check(service))

    @app.post("/autopilot/private/approvals/{rid}/answer")
    async def post_approval_answer(
        body: season_approvals.Answer, response: Response, rid: str = approval_id
    ) -> dict[str, Any]:
        """The user's Approve or Skip, with the page's one-time code (#565)."""
        response.headers["Cache-Control"] = "no-store"
        return await asyncio.to_thread(
            approving, lambda: season_approve_run.answer(service, rid, body.answer, body.code)
        )

    @app.post("/autopilot/private/approvals/{rid}/pushed")
    def post_approval_pushed(
        body: season_approvals.PushRun, rid: str = approval_id
    ) -> dict[str, Any]:
        """A request's push that went out (#565)."""
        return approving(lambda: service.log_approval_push(rid, body.stage))

    @app.post("/autopilot/private/approvals/{rid}/settle")
    async def post_approval_settle(rid: str = approval_id) -> dict[str, Any]:
        """What a request's run did, from its logs (#565)."""
        return await asyncio.to_thread(approving, lambda: season_approve_run.settle(service, rid))

    @app.post("/autopilot/private/fixes/check")
    async def post_fixes_check() -> dict[str, Any]:
        """The next safe lineup fix to run, and the pushes of the ones made (#565)."""
        return await asyncio.to_thread(approving, lambda: season_fixes.check(service))

    @app.post("/autopilot/private/fixes/owed")
    async def post_fixes_owed() -> dict[str, Any]:
        """The pushes of the fixes made, and no fix to run (#565)."""
        return await asyncio.to_thread(approving, lambda: season_fixes.check(service, run=False))

    @app.post("/autopilot/private/fixes/{rid}/settle")
    async def post_fix_settle(rid: str = approval_id) -> dict[str, Any]:
        """What a fix's run did, from its log (#565)."""
        return await asyncio.to_thread(approving, lambda: season_fixes.settle(service, rid))

    @app.post("/autopilot/private/fixes/{rid}/pushed")
    def post_fix_pushed(rid: str = approval_id) -> dict[str, Any]:
        """A fix's push that went out (#565)."""
        return approving(lambda: season_fixes.pushed(service, rid))

    @app.get("/autopilot/tipcheck/due")
    def get_tipcheck_due() -> dict[str, Any]:
        """Whether a status check before a tip-off is due now, and for which (#560)."""
        return service.tipcheck_due()

    @app.post("/autopilot/tipcheck/read")
    async def post_tipcheck_read() -> dict[str, Any]:
        """One status check: Yahoo's player pool read once, the leagues whose page to open and the
        private league's push (#560). Refused while the check is off."""
        return await asyncio.to_thread(service.tipcheck_read)

    @app.get("/seasons/{league}/tipcheck/pickup")
    async def get_tipcheck_pickup(league: str = league_id) -> dict[str, Any]:
        """The private league's same-day pickup and its push text (#560)."""
        return await asyncio.to_thread(service.tipcheck_pickup, league)

    @app.post("/autopilot/tipcheck/runs")
    def post_tipcheck_run(run: season_tipcheck.TipcheckRun) -> dict[str, Any]:
        """One status check, for the day file (#560)."""
        return service.log_tipcheck_run(run)

    @app.get("/autopilot/claim-page/due")
    def get_claim_page_due() -> dict[str, Any]:
        """Whether the one read of a pending claim's page is due, and the team page to start
        from (#345 step 0); nothing here opens a page."""
        return service.claim_page_due()

    @app.get("/autopilot/claim-page")
    def get_claim_page_reads() -> dict[str, Any]:
        """The reads of a pending claim's page on file (#345 step 0)."""
        return {"reads": season_autopilot.claim_page_reads(service.data_dir)}

    @app.post("/seasons/{league}/autopilot/claim-page")
    def post_claim_page_read(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """The extension's read of a pending claim's page (#345 step 0): names and words only.
        A read carrying the page's crumb, a field's value, a query or any other key is
        refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a read never carries the page's crumb")
        try:
            read = season_autopilot.ClaimPageRead.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_claim_page_read(league, read)

    @app.get("/autopilot/cancels/due")
    def get_cancels_due() -> dict[str, Any]:
        """The public leagues with a pending claim to cancel now and their team pages (#345 PR
        2), for the evening pass; nothing here opens a page."""
        return service.cancels_due_all()

    @app.get("/seasons/{league}/autopilot/cancels")
    def get_cancels(league: str = league_id) -> dict[str, Any]:
        """The league's pending claims to cancel now, with the mode, STOP and the live guard
        (#345 PR 2), for the extension on my team page."""
        return service.cancels_due(league)

    @app.post("/seasons/{league}/autopilot/cancel")
    def post_cancel_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """A pending claim's cancel the extension made or would make (#345 PR 2). A run carrying
        the page's crumb or any key the run does not have is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a run never carries the page's crumb")
        try:
            run = season_autopilot.CancelRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_cancel_run(league, run)

    @app.get("/autopilot/start-active/due")
    def get_start_active_due() -> dict[str, Any]:
        """The armed public leagues that want Yahoo's Start Active Players for the rest of the
        week, and why (#215); nothing here presses anything."""
        return service.start_active_due()

    @app.post("/seasons/{league}/autopilot/start-active")
    def post_start_active_run(body: dict[str, Any], league: str = league_id) -> dict[str, Any]:
        """A Start Active run on the team page, for the league's log (#215). The page's crumb is
        never posted here: a run carrying one is refused."""
        if season_autopilot.has_crumb(body):
            raise HTTPException(422, "a run never carries the page's crumb")
        try:
            run = season_autopilot.StartActiveRun.model_validate(body)
        except ValidationError as exc:
            raise HTTPException(422, exc.errors(include_url=False, include_context=False)) from exc
        return service.log_start_active_run(league, run)

    @app.put("/leagues/{league}/moves")
    def put_moves_mode(body: MovesMode, league: str = league_id) -> dict[str, Any]:
        """The Queue card's mode switch and cap, the user's own click (#171). No session, script
        or routine sets ``live``."""
        try:
            return service.set_moves_mode(league, body.mode, body.cap)
        except leagues.LeagueError as exc:
            raise HTTPException(404, str(exc)) from exc

    @app.post("/autopilot/passes")
    def post_pass(body: PassOpen) -> dict[str, Any]:
        """Open a routine's execute pass (#201), for the Queue screen to show it live; refused
        while a pass of its kind is open."""
        return service.open_pass(body)

    @app.post("/autopilot/passes/{pass_id}/opening")
    def post_pass_opening(pass_id: str, body: PassOpening) -> dict[str, Any]:
        """The league (and entry) the routine's pass opens now (#201)."""
        return service.pass_opening(pass_id, body)

    @app.post("/autopilot/passes/{pass_id}/done")
    def post_pass_done(pass_id: str, body: PassDone | None = None) -> dict[str, Any]:
        """The routine's end of its pass (#201); refused once it is done or stale."""
        return service.pass_done(pass_id, body or PassDone())

    @app.put("/autopilot/moves/mode")
    def put_all_moves_modes(body: AllMovesMode) -> dict[str, Any]:
        """The Queue screen's one switch for every public league's moves executor, the user's
        own click (#205): each league's live guard is checked on its own and a league it refuses
        keeps its mode. No session, script or routine sets ``live``."""
        return service.set_all_moves_modes(body.mode)

    @app.get("/seasons/{league}/decisions")
    async def get_decisions(
        league: str = league_id,
        start: date | None = from_q,
        end: date | None = to_q,
    ) -> dict[str, Any]:
        """The decision log (#125): each solve's recommended sets and my moves matched to them."""
        return await asyncio.to_thread(service.decisions, league, start, end)

    @app.get("/seasons/{league}/strategy")
    async def get_strategy(
        league: str = league_id, system: str | None = system_q
    ) -> dict[str, Any]:
        """Today's strategy run, as far as it got; never solves."""
        return await asyncio.to_thread(service.strategy, league, system)

    @app.post("/seasons/{league}/strategy")
    async def post_strategy(
        league: str = league_id,
        system: str | None = system_q,
        pool: int = Query(
            season_strategy.POOL,
            ge=1,
            le=season_strategy.MAX_POOL,
            description="the candidates both solvers search, by single-move gain",
        ),
        weights: str = Query(
            ",".join(season_strategy.st.WEIGHT_KEYS),
            pattern=r"^(week|even|natural|season)(,(week|even|natural|season))*$",
            description="the frontier's weights, by key",
        ),
        lock: list[int] = lock_q,
        program_only: bool = Query(
            False, description="the linear program's set, the search only its fallback"
        ),
        wait: bool = Query(False, description="answer once the run is done"),
    ) -> dict[str, Any]:
        """Start the strategy run (or find the one with these settings)."""
        keys = [k for k in season_strategy.st.WEIGHT_KEYS if k in weights.split(",")]
        settings = season_strategy.Settings(pool, tuple(keys), tuple(lock), program_only)
        return await asyncio.to_thread(service.solve_strategy, league, system, settings, wait)

    @app.post("/seasons/{league}/trade")
    async def post_trade(body: TradeBody, league: str = league_id) -> dict[str, Any]:
        """Both sides of a proposed trade before and after. Nothing is sent to Yahoo."""
        return await asyncio.to_thread(service.trade, league, body)

    @app.post("/seasons/{league}/record")
    async def post_record(
        league: str = league_id,
        week: int | None = Query(None, description="a past week; by default the latest one over"),
    ) -> dict[str, Any]:
        """Record a finished week (#97). A private league answers 409 with the pages to open."""
        return await asyncio.to_thread(service.record, league, week)

    @app.get("/seasons/{league}/weeks")
    def get_weeks(league: str = league_id) -> dict[str, Any]:
        """The recorded weeks, for the season's history."""
        return service.weeks(league)

    @app.get("/seasons/{league}/weeks/{week}")
    def get_week(week: int, league: str = league_id) -> dict[str, Any]:
        """One recorded week."""
        return service.week(league, week)

    @app.get("/flags/digest")
    async def get_flag_digest() -> dict[str, Any]:
        """The day's breakout flags across leagues, for the daily alert on #99."""
        return await asyncio.to_thread(service.digest)

    @app.get("/seasons/{league}/trades")
    def get_trades(league: str = league_id) -> dict[str, Any]:
        """My pending trade offers, both directions, as the extension last read them (#535)."""
        return service.trades_view(league)

    judge_budget_q = Query(
        JUDGE_BUDGET_S, ge=0, le=600, description="seconds for the counter searches of the call"
    )

    @app.post("/seasons/{league}/trades/judge")
    async def judge_trades(
        league: str = league_id, budget_s: float = judge_budget_q
    ) -> dict[str, Any]:
        """A verdict on every open offer to me that has none in force (#536): accept, counter
        or reject. Nothing is sent to Yahoo."""
        return await asyncio.to_thread(service.judge_trades, league, budget_s)

    @app.post("/seasons/{league}/trades/{trid}/alerted")
    def trade_alerted(trid: int, judged: bool, league: str = league_id) -> dict[str, Any]:
        """The phone was told of the offer, with a verdict (``judged``) or that it had none."""
        return service.trade_alerted(league, trid, judged)

    @app.post("/seasons/{league}/snapshot")
    def post_snapshot(body: SnapshotBody, league: str = league_id) -> dict[str, Any]:
        """Pages or parsed parts of a league read in the user's own Chrome (the extension, for
        the private league)."""
        return service.snapshot(league, body)

    return service
