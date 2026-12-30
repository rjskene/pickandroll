"""The steps the routines are made of, over the API, the two scripts and the GitHub poster.
Each takes the ``Context`` and records one ``Step`` on its report; a step that must end the run
raises ``Stopped`` (STOP is set) or ``Abort`` (the API is down)."""

from __future__ import annotations

import math
import os
import re
import tempfile
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from .api import Call, Unreachable
from .browser import NO_BROWSER, NOT_LOADED, SIGNED_IN, Browser, SignCheck
from .clock import before, seconds_until
from .report import EXPORT_KINDS, Report

REPO = "rjskene/pickandroll"
#: The tracker issues the routines post on: the breakout digest (#99) and AUTOPILOT (#127).
DIGEST_ISSUE = 99
AUTOPILOT_ISSUE = 127
#: Free leagues the user does not play; skipped wherever they appear.
IGNORED_LEAGUES = frozenset({"216752", "227293"})
#: The private league: fed by the extension, never refreshed, never in a pass.
PRIVATE_LEAGUE = "31822"
YAHOO = "https://basketball.fantasysports.yahoo.com"
#: Between one league's refresh and the next: twelve back to back trip Yahoo's limit (#180).
REFRESH_PACE_S = 60.0
#: The shortest cool-off before the retry pass after a 503.
RETRY_FLOOR_S = 600.0
REFRESH_TIMEOUT_S = 600.0
SOLVE_TIMEOUT_S = 300.0

RunScript = Callable[[Sequence[str]], tuple[int, str, str]]
Poster = Callable[[int, Path], tuple[int, str]]
#: The user's private push channel (#355): ``(title, text)`` to (ok, detail), with ``high`` and
#: ``at`` for a warning (#565).
Pusher = Callable[..., tuple[bool, str]]


class Stopped(RuntimeError):
    """The STOP file is set: the routine does nothing further."""


class Abort(RuntimeError):
    """The routine cannot go on (the API is down)."""


@dataclass
class Context:
    call: Call
    now: Callable[[], datetime]
    sleep: Callable[[float], None]
    report: Report
    data_dir: Path
    #: ``scripts/<name>.py <args...>`` with the checkout's interpreter: (code, stdout, stderr).
    run_script: RunScript
    #: ``gh issue comment <issue> --body-file <path>``: (code, stdout).
    post: Poster
    browser: Browser | None = None
    #: Reads only: the steps that write (refresh, solve, build, record, post, pass record) are
    #: reported as skipped. The plans are still computed from the live answers.
    dry_run: bool = False
    #: GitHub posts allowed (the soak runs with them off).
    posting: bool = True
    #: Leagues whose solve is left out (``--skip-solve``): the private league's search outruns
    #: the daily's window on a slow host, and a solve the client gives up on keeps computing in
    #: the API; the step reports them skipped.
    skip_solve: frozenset[str] = frozenset()
    #: The private push (``routine/push.py``); None: no channel in this run.
    push: Pusher | None = None
    notes: dict[str, Any] = field(default_factory=dict)

    def get(self, path: str, timeout: float = 60.0) -> tuple[int, Any, dict[str, str]]:
        return self.call("GET", path, None, timeout)

    def post_json(
        self, path: str, body: Any = None, timeout: float = 60.0
    ) -> tuple[int, Any, dict[str, str]]:
        return self.call("POST", path, body, timeout)


# --------------------------------------------------------------------------- the API and STOP
def api_check(ctx: Context, start: bool = False) -> None:
    """``GET /seasons`` must answer 200. With ``start`` (the daily and the Monday recorder),
    a silent API is started once through the launch entries and asked again after ten
    seconds; otherwise, or if that fails, the routine aborts and the master is alerted."""
    code = _seasons_code(ctx)
    if code == 200:
        ctx.report.ok("api", "200 on first check, not restarted")
        return
    ctx.report.unreachable = isinstance(code, str)
    if start and not ctx.dry_run:
        rc, out, err = ctx.run_script(["draft_day.py", "servers", "--start"])
        ctx.sleep(10)
        code = _seasons_code(ctx)
        if code == 200:
            ctx.report.ok("api", f"started through launch.json (servers --start exit {rc})")
            ctx.report.unreachable = False
            return
        ctx.report.unreachable = isinstance(code, str)
        detail = f"down ({code}) and servers --start (exit {rc}) did not bring it up: {err or out}"
    else:
        detail = f"down ({code}); the routine never starts or restarts a server"
    ctx.report.failed("api", detail[:300])
    ctx.report.alert(f"the API was down at the {ctx.report.routine} routine: {detail[:200]}")
    raise Abort(detail)


def _seasons_code(ctx: Context) -> int | str:
    try:
        code, _, _ = ctx.get("/seasons", timeout=20)
        return code
    except Unreachable as exc:
        return f"unreachable: {exc}"


def stop_check(ctx: Context) -> None:
    if (ctx.data_dir / "autopilot" / "STOP").exists():
        ctx.report.stopped = True
        ctx.report.skipped("stop", "data/autopilot/STOP exists: nothing done")
        raise Stopped("STOP")


# --------------------------------------------------------------------------- the leagues
def seasons(ctx: Context) -> list[dict[str, Any]]:
    code, body, _ = ctx.get("/seasons", timeout=60)
    if code != 200 or not isinstance(body, list):
        raise Abort(f"GET /seasons answered {code}")
    return [r for r in body if isinstance(r, dict) and r.get("league")]


def public_leagues(rows: Iterable[dict[str, Any]]) -> list[str]:
    """The public leagues in the API's order: no error, not private, not ignored."""
    out = []
    for r in rows:
        league = str(r["league"])
        if r.get("error") or league in IGNORED_LEAGUES or league == PRIVATE_LEAGUE:
            continue
        if r.get("public") is False:
            continue
        out.append(league)
    return out


def all_leagues(rows: Iterable[dict[str, Any]]) -> list[str]:
    """Every league with a season read, the private one included (its solve belongs to the
    daily once its pages landed)."""
    return [
        str(r["league"])
        for r in rows
        if not r.get("error") and str(r["league"]) not in IGNORED_LEAGUES
    ]


# --------------------------------------------------------------------------- refresh and solve
def refresh_all(
    ctx: Context, leagues: Sequence[str], retry_before: str, name: str = "refresh"
) -> None:
    """One paced refresh per public league, then one retry pass for the leagues Yahoo's limit
    stopped (503, after the longest ``Retry-After`` and at least ten minutes) while the clock is
    before ``retry_before``; a 502 is retried once in the same pass. A league that fails twice is
    reported failed with its data a day old."""
    ctx.report.begin(name)  # the floor names it (#459)
    if ctx.dry_run:
        ctx.report.skipped(
            name, f"dry run: would refresh {len(leagues)} leagues, {REFRESH_PACE_S:.0f} s apart"
        )
        return
    codes: dict[str, int] = {}
    limited: dict[str, float] = {}
    for i, league in enumerate(leagues):
        if i:
            ctx.sleep(REFRESH_PACE_S)
        code, retry = _refresh(ctx, league)
        if code == 502:
            code, retry = _refresh(ctx, league)
        codes[league] = code
        if code == 503:
            limited[league] = retry
    if limited:
        wait = max(RETRY_FLOOR_S, max(limited.values()))
        if before(ctx.now(), retry_before) and seconds_until(ctx.now(), retry_before) > wait:
            ctx.sleep(wait)
            for i, league in enumerate(limited):
                if i:
                    ctx.sleep(REFRESH_PACE_S)
                codes[league], _ = _refresh(ctx, league)
        else:
            ctx.notes["refresh_retry"] = f"no retry pass: past {retry_before} or too close to it"
    failed = sorted(k for k, v in codes.items() if not 200 <= v < 300)
    done = [k for k in leagues if k not in failed]
    detail = f"{len(done)} leagues refreshed"
    if failed:
        detail += f"; failed, data a day old: {', '.join(f'{k} ({codes[k]})' for k in failed)}"
        if ctx.notes.get("refresh_retry"):
            detail += f" ({ctx.notes['refresh_retry']})"
        ctx.report.failed(name, detail, codes=codes)
    else:
        ctx.report.ok(name, detail, codes=codes)


def inputs_check(ctx: Context, name: str = "inputs") -> None:
    """``GET /seasons/inputs`` (#551): stale return dates, box scores or NBA schedule fail this
    step, which names each with its age and last error. It also names what the day's schedule check
    changed and how many requests it made (#556), stale or not. It stops nothing: the steps after it run.
    One step for every league, in the daily alone and not in its marker (``MARKER_STEPS``), which
    the watchdog reads: so one alert a day."""
    try:
        code, body, _ = ctx.get("/seasons/inputs", 60)
    except Unreachable as exc:
        ctx.report.failed(name, f"unreachable: {exc}")
        return
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed(name, f"answered {code}")
        return
    rows = body.get("inputs") or []
    stale = [r for r in rows if r.get("stale")]
    changed = [f"{r.get('input')} changed: {r['changed']}" for r in rows if r.get("changed")]
    changed += [f"{r.get('input')} check: {r['check']}" for r in rows if r.get("check")]
    if stale:
        ctx.report.failed(
            name,
            "; ".join(["stale: " + "; ".join(str(r.get("text")) for r in stale), *changed]),
            stale=[r.get("input") for r in stale],
        )
    else:
        fresh = "return dates, box scores and NBA schedule fresh"
        ctx.report.ok(name, "; ".join([fresh, *changed]))


def _refresh(ctx: Context, league: str) -> tuple[int, float]:
    try:
        code, _, headers = ctx.post_json(
            f"/seasons/{league}/refresh?wait=true", None, REFRESH_TIMEOUT_S
        )
    except Unreachable:
        return 599, 0.0
    retry = 0.0
    if code == 503:
        try:
            retry = float(headers.get("retry-after", "0"))
        except ValueError:
            retry = 0.0
    return code, retry


def solve_all(
    ctx: Context,
    leagues: Sequence[str],
    name: str = "solve",
    timeout: float = SOLVE_TIMEOUT_S,
    why: Mapping[str, Sequence[str]] | None = None,
) -> dict[str, int]:
    """``GET /seasons/<id>/moves`` per league, one at a time: each writes the day's decision-log
    entry (#125); nothing is posted or changed by it. The detail names the leagues whose search
    the budget cut (#306) or stopped on a cycle (#364), from each answer's ``search``, and, for a
    re-solve, each league's reasons (``why``, #415)."""
    ctx.report.begin(name)  # the floor names it (#459)
    left_out = [k for k in leagues if k in ctx.skip_solve]
    leagues = [k for k in leagues if k not in ctx.skip_solve]
    note = f"; left out by --skip-solve: {', '.join(left_out)}" if left_out else ""
    if why:
        note += "; " + resolved_because(why)
    if ctx.dry_run:
        ctx.report.skipped(name, f"dry run: would solve {len(leagues)} leagues{note}")
        return {}
    codes: dict[str, int] = {}
    searched: dict[str, dict[str, Any]] = {}
    for league in leagues:
        try:
            code, body, _ = ctx.get(f"/seasons/{league}/moves", timeout)
        except Unreachable:
            code, body = 599, None
        codes[league] = code
        search = body.get("search") if isinstance(body, dict) else None
        if isinstance(search, dict):
            searched[league] = search
    cut = [
        f"{k} ({s.get('finished')} of {s.get('searches')})"
        for k, s in searched.items()
        if s.get("cut")
    ]
    cycled = [k for k, s in searched.items() if s.get("cycle")]
    if cut:
        note += f"; cut by the budget: {', '.join(cut)}"
    if cycled:
        note += f"; stopped on a cycle: {', '.join(cycled)}"
    failed = [k for k, v in codes.items() if not 200 <= v < 300]
    detail = f"{len(leagues) - len(failed)} leagues solved"
    if failed:
        detail += f"; failed: {', '.join(f'{k} ({codes[k]})' for k in failed)}"
        ctx.report.failed(
            name, detail + note, codes=codes, left_out=left_out, cut=cut, cycled=cycled
        )
    else:
        ctx.report.ok(
            name,
            detail + ", all 200" + note,
            codes=codes,
            left_out=left_out,
            cut=cut,
            cycled=cycled,
        )
    return codes


def queue_build(ctx: Context, name: str = "queue_build") -> dict[str, Any] | None:
    """``POST /autopilot/queue/build``: the day's queue from the decision log; solves nothing,
    clicks nothing."""
    ctx.report.begin(name)  # the floor names it (#459)
    if ctx.dry_run:
        ctx.report.skipped(name, "dry run: would build the queue")
        return None
    try:
        code, body, _ = ctx.post_json("/autopilot/queue/build", None, 300)
    except Unreachable as exc:
        ctx.report.failed(name, f"unreachable: {exc}")
        return None
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed(name, f"answered {code}")
        return None
    rows = body.get("leagues") or []
    entries = body.get("entries") or []
    by_status: dict[str, list[str]] = {}
    for r in rows:
        by_status.setdefault(str(r.get("status")), []).append(str(r.get("league")))
    queued = sum(1 for e in entries if e.get("queued"))
    superseded = sum(1 for e in entries if e.get("superseded_at"))
    detail = f"{queued} entries queued" + (f", {superseded} superseded" if superseded else "")
    detail += "; leagues " + ", ".join(f"{k} {len(v)}" for k, v in sorted(by_status.items()))
    ctx.report.ok(name, detail, leagues=by_status, queued=queued, superseded=superseded)
    return body


def resolve(ctx: Context, leagues: Sequence[str]) -> None:
    """The late pass's 4c: one re-solve per league whose page was opened, so the recommendations
    post-date the afternoon read; a failure is noted, never retried."""
    if not leagues:
        ctx.report.skipped("resolve", "no page opened: nothing to re-solve")
        return
    solve_all(ctx, leagues, name="resolve", timeout=120)


#: A comeback's drop run on the log (#318): its entry is ``comeback:<player>``.
COMEBACK_ENTRY = "comeback:"
#: A live drop run's outcomes after which the roster may have changed: ``unconfirmed`` may have
#: dropped him, so it counts.
ROSTER_CHANGED = frozenset({"dropped", "unconfirmed"})


def comeback_touched(ctx: Context, leagues: Sequence[str], since: datetime) -> list[str]:
    """The leagues among ``leagues`` whose comeback dropped a player live since ``since`` (#360):
    a live drop run of a comeback entry, ``dropped`` or ``unconfirmed``. Their solve predates the
    drop, so their queue would carry steps on a player already gone. A league whose route does
    not answer is not counted: its earlier solve stands, as it did before."""
    out = []
    for league in leagues:
        try:
            code, body, _ = ctx.get(f"/seasons/{league}/autopilot/moves", 60)
        except Unreachable:
            continue
        if code != 200 or not isinstance(body, dict):
            continue
        if any(
            isinstance(r, dict)
            and r.get("mode") == "live"
            and str(r.get("entry") or "").startswith(COMEBACK_ENTRY)
            and r.get("outcome") in ROSTER_CHANGED
            and (at := _when(r.get("at"))) is not None
            and (at.tzinfo is None or at >= since)
            for r in body.get("drop_today") or []
        ):
            out.append(league)
    return out


#: The held slots (#214): a lineup step into or out of one changes the roster's open spots.
IL_SLOTS = frozenset({"IL", "IL+"})
#: The reasons a league is solved again before the daily's queue (#415), as the detail names them.
COMEBACK_DROP = "comeback drop"
IL_RETURNS = "IL returns"
IL_MOVES = "IL moves"


def il_crossings(run: Mapping[str, Any]) -> list[str]:
    """What a lineup run's ``set`` steps did across the IL line (#415): :data:`IL_RETURNS` for a
    player out of IL or IL+ to an active or bench slot (a spot the solve counted as open is
    filled), :data:`IL_MOVES` for one into IL or IL+ (a spot opens that the solve did not see).
    A step between IL and IL+, or between two active slots, crosses nothing."""
    out: list[str] = []
    for s in run.get("steps") or []:
        if not isinstance(s, dict) or s.get("outcome") != "set":
            continue
        held_from = str(s.get("from_slot")) in IL_SLOTS
        held_to = str(s.get("to_slot")) in IL_SLOTS
        if held_from and not held_to and IL_RETURNS not in out:
            out.append(IL_RETURNS)
        elif held_to and not held_from and IL_MOVES not in out:
            out.append(IL_MOVES)
    return out


def _since(at: Any, since: datetime) -> bool:
    when = _when(at)
    return when is not None and (when.tzinfo is None or when >= since)


def lineup_touched(ctx: Context, leagues: Sequence[str], since: datetime) -> dict[str, list[str]]:
    """The leagues among ``leagues`` whose live lineup run since ``since`` set a step across the
    IL line (#415), with what it did (:func:`il_crossings`): a return from IL with no drop fills
    a spot the solve counted as open, so its queue would place an open-spot add on a full
    roster. Read from ``GET /seasons/<id>/autopilot``'s ``today``; a dry run, a step not ``set``
    and a run before ``since`` count for nothing. A league whose route does not answer is not
    counted: its earlier solve stands."""
    out: dict[str, list[str]] = {}
    for league in leagues:
        try:
            code, body, _ = ctx.get(f"/seasons/{league}/autopilot", 60)
        except Unreachable:
            continue
        if code != 200 or not isinstance(body, dict):
            continue
        found: list[str] = []
        for r in body.get("today") or []:
            if isinstance(r, dict) and r.get("mode") == "live" and _since(r.get("at"), since):
                found += [k for k in il_crossings(r) if k not in found]
        if found:
            out[league] = found
    return out


def resolved_because(why: Mapping[str, Sequence[str]]) -> str:
    """The detail's words for a re-solve (#415): the leagues by their reasons, in the order the
    leagues came, e.g. ``re-solved 224319, 251146 (IL returns)``."""
    groups: dict[str, list[str]] = {}
    for league, reasons in why.items():
        groups.setdefault(", ".join(reasons), []).append(league)
    return "; ".join(f"re-solved {', '.join(ls)} ({r})" for r, ls in groups.items())


def resolve_comebacks(ctx: Context, leagues: Sequence[str], since: datetime) -> None:
    """The daily's re-solve before its queue: only the leagues whose roster the passes changed
    since ``since``, so the queue is built from a solve that saw it; nothing when none did.

    - A comeback dropped a player (#360, :func:`comeback_touched`).
    - A live lineup step crossed the IL line (#415, :func:`lineup_touched`): a return from IL
      with no drop fills a spot the solve counted as open, a move to IL opens one.

    The detail names each league's reason."""
    name = "resolve_comebacks"
    ctx.report.begin(name)  # the floor names it (#459)
    if ctx.dry_run:
        ctx.report.skipped(
            name,
            "dry run: would re-solve the leagues a comeback dropped a player in or a lineup "
            "step moved a player across the IL line in",
        )
        return
    dropped = set(comeback_touched(ctx, leagues, since))
    crossed = lineup_touched(ctx, leagues, since)
    why = {
        k: ([COMEBACK_DROP] if k in dropped else []) + crossed.get(k, [])
        for k in leagues
        if k in dropped or k in crossed
    }
    if not why:
        ctx.report.skipped(
            name,
            "no comeback dropped a player and no lineup step crossed the IL line: the solve stands",
        )
        return
    solve_all(ctx, list(why), name=name, timeout=120, why=why)


def status_check(ctx: Context, leagues: Sequence[str]) -> None:
    """``GET /seasons/status``: each re-solved league's moves row must be built after its last
    Yahoo read, else it is "still behind the Yahoo read"."""
    if not leagues:
        return
    code, body, _ = ctx.get("/seasons/status", 120)
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed("status", f"answered {code}")
        return
    behind = behind_the_read(body, leagues)
    if behind:
        ctx.report.failed("status", "still behind the Yahoo read: " + ", ".join(behind))
    else:
        ctx.report.ok("status", f"{len(leagues)} leagues re-solved after their reads")


def behind_the_read(status: dict[str, Any], leagues: Sequence[str]) -> list[str]:
    """The leagues whose ``moves`` recommendation row was built before their newest Yahoo read.
    Pure, over the status payload."""
    rows = {str(r.get("league")): r for r in status.get("leagues") or [] if isinstance(r, dict)}
    behind = []
    for league in leagues:
        row = rows.get(league)
        if not row:
            behind.append(f"{league} (no status row)")
            continue
        reads = [
            _when(x.get("read_at"))
            for x in (row.get("yahoo") or {}).get("rows") or []
            if isinstance(x, dict)
        ]
        recs = [
            _when(x.get("built_at"))
            for x in (row.get("recommendations") or {}).get("rows") or []
            if isinstance(x, dict) and x.get("kind") == "moves"
        ]
        newest_read = max((r for r in reads if r), default=None)
        built = max((r for r in recs if r), default=None)
        if built is None or (newest_read is not None and built <= newest_read):
            behind.append(league)
    return behind


def _when(x: Any) -> datetime | None:
    try:
        return datetime.fromisoformat(str(x)) if x else None
    except ValueError:
        return None


# --------------------------------------------------------------------------- the plans
#: An IL opening's wait: the extension posts the page, makes (or logs) the move and goes on to
#: the entry's add page itself; a moves opening's wait: it reads the rendered claim form.
IL_WAIT_S = 30.0
MOVES_WAIT_S = 12.0
#: A lineup opening's wait: the extension posts the page about four seconds in (loaded, then
#: settled), reads the steps and, live, sets each change and reads Yahoo's answer before the
#: next. Eight seconds cut five of nine live runs off mid-set on 2026-11-02 (#301): thirty, as
#: for Start Active, leaves room for several changes.
LINEUP_WAIT_S = 30.0
#: A comeback's chain in one tab (#318): the drop page, the move, the press, the lineup run.
COMEBACK_WAIT_S = 120.0


@dataclass
class Opening:
    """One page a pass opens: the league, the fragment's kind, the URL and the wait after it.
    An IL opening also carries ``then``, the entry's add page with the moves fragment, which the
    pass opens itself when the tab is still on the team page after the wait (a build before
    0.9.1, or STOP), as the Desktop routine did."""

    league: str
    kind: str
    url: str
    wait_s: float
    entry: str | None = None
    date: str | None = None
    then: str | None = None


def league_page_ok(league: str, page: Any) -> bool:
    return isinstance(page, str) and page.startswith(f"{YAHOO}/nba/{league}/")


def add_page_ok(league: str, page: Any) -> bool:
    return isinstance(page, str) and page.startswith(f"/nba/{league}/addplayer?apid=")


def comeback_waits(steps: Mapping[str, Any]) -> str | None:
    """The comebacks of a league's ``lineup/steps`` that wait for a tip-off nobody knows (#556),
    each with its reason; None for none."""
    groups = [g for g in steps.get("skipped") or [] if g.get("waits")]
    said = [f"comeback of {', '.join(map(str, g['players']))} waits: {g['reason']}" for g in groups]
    return "; ".join(said) or None


def lineup_plan(
    ctx: Context, leagues: Sequence[str], tomorrow: bool, fragment: str
) -> list[Opening]:
    """The lineup executor's pages: each league's own team page for today (and tomorrow in the
    daily), from ``lineup/steps``, when the mode is not off and the day is open. A comeback that
    waits today for a tip-off nobody knows is noted for :func:`~.routines.pass_check` (#556)."""
    out: list[Opening] = []
    skipped: list[str] = []
    waits = ctx.notes["comeback_waits"] = {}
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/lineup/steps", 120)
        if code != 200 or not isinstance(body, dict):
            skipped.append(f"{league} ({code})")
            continue
        waits.update({league: w} if (w := comeback_waits(body)) else {})
        days = [body]
        if tomorrow and body.get("date"):
            day = datetime.fromisoformat(str(body["date"])).date() + timedelta(days=1)
            code2, body2, _ = ctx.get(f"/seasons/{league}/lineup/steps?date={day}", 120)
            if code2 == 200 and isinstance(body2, dict):
                days.append(body2)
        for d in days:
            if d.get("mode") == "off" or not d.get("open"):
                continue
            page = d.get("page")
            if not league_page_ok(league, page):
                skipped.append(f"{league}: page not the league's own ({page!r})")
                continue
            chains = len(d.get("comebacks") or ())
            wait = COMEBACK_WAIT_S * chains if chains else LINEUP_WAIT_S
            out.append(Opening(league, "lineup", f"{page}#{fragment}", wait, date=d.get("date")))
    ctx.notes["lineup_skipped"] = skipped
    return out


def start_active_plan(
    ctx: Context, fragment: str, only: Sequence[str] | None = None
) -> list[Opening]:
    """``GET /autopilot/start-active/due``: the leagues that need Yahoo's Start Active Players
    (``need`` true, no error), their own team page with the pass's fragment, thirty seconds each.
    ``only`` limits it to the leagues a pass opened."""
    code, body, _ = ctx.get("/autopilot/start-active/due", 120)
    if code != 200 or not isinstance(body, dict):
        ctx.notes["start_active"] = f"due route answered {code}"
        return []
    if body.get("stop"):
        ctx.notes["start_active"] = "STOP: nothing due"
        return []
    out = []
    for row in body.get("leagues") or []:
        league = str(row.get("league"))
        if only is not None and league not in only:
            continue
        if not row.get("need") or row.get("error"):
            continue
        page = row.get("page")
        if not league_page_ok(league, page):
            ctx.notes.setdefault("start_active_skipped", []).append(league)
            continue
        reasons = ",".join(str(r) for r in row.get("reasons") or [])
        out.append(Opening(league, f"start_active:{reasons}", f"{page}#{fragment}", 30.0))
    return out


#: The read of a pending claim's page (#345 step 0): the team page, the box's link followed, the
#: claim's page read and posted.
CLAIM_PAGE_WAIT_S = 30.0


def claim_page_plan(ctx: Context) -> list[Opening]:
    """``GET /autopilot/claim-page/due``: the one read of a pending claim's page (#345 step 0),
    my team page in the league it names with the read's fragment, thirty seconds; nothing once
    a read is on file, under STOP or with no open claim, and never the private league."""
    code, body, _ = ctx.get("/autopilot/claim-page/due", 120)
    if code != 200 or not isinstance(body, dict):
        ctx.notes["claim_page"] = f"due route answered {code}"
        return []
    if not body.get("due"):
        ctx.notes["claim_page"] = str(body.get("reason") or "not due")
        return []
    league, page = str(body.get("league")), body.get("page")
    if league == PRIVATE_LEAGUE or not league_page_ok(league, page):
        ctx.notes["claim_page"] = f"page not a public league's own ({league}: {page!r})"
        return []
    fragment = str(body.get("fragment") or "pickandroll-claim-read")
    return [Opening(league, "claim_page", f"{page}#{fragment}", CLAIM_PAGE_WAIT_S)]


#: A pending claim's cancel (#345 PR 2): my team page, the claim's link followed, its page checked
#: and its button pressed once, the page Yahoo lands on, then my team page again for the box.
CANCEL_WAIT_S = 45.0


def cancel_plan(ctx: Context) -> list[Opening]:
    """``GET /autopilot/cancels/due``: one opening per pending claim to cancel (#345 PR 2), my team
    page in its league with the cancel's fragment, forty-five seconds each; the extension takes
    the league's next claim due and logs it. Never the private league; nothing under STOP or
    when no claim is due."""
    code, body, _ = ctx.get("/autopilot/cancels/due", 120)
    if code != 200 or not isinstance(body, dict):
        ctx.notes["cancel"] = f"due route answered {code}"
        return []
    fragment = str(body.get("fragment") or "pickandroll-claim-cancel")
    out: list[Opening] = []
    refused: list[str] = []
    for row in body.get("leagues") or []:
        if not isinstance(row, dict):
            continue
        league, page = str(row.get("league")), row.get("page")
        if league == PRIVATE_LEAGUE or not league_page_ok(league, page):
            refused.append(league)
            continue
        for entry in row.get("cancels") or []:
            out.append(
                Opening(league, "cancel", f"{page}#{fragment}", CANCEL_WAIT_S, entry=str(entry))
            )
    if refused:
        ctx.notes["cancel_refused"] = refused
    if not out:
        ctx.notes["cancel"] = str(body.get("reason") or "no claim to cancel")
    return out


def placed_il_plan(ctx: Context, leagues: Sequence[str], il_fragment: str) -> list[Opening]:
    """``GET /seasons/<id>/autopilot/moves/due`` per league: the IL moves my placed claims need
    before Yahoo's run (#364, the ``il_first`` items marked ``placed``), each on its team page
    with the IL fragment for thirty seconds, no add page after (the claim is in). The evening
    pass opens them before its cancels, so a move that fails has its claim cancelled in the same
    pass. Off, STOP or none needed opens nothing."""
    out: list[Opening] = []
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/autopilot/moves/due", 120)
        if code != 200 or not isinstance(body, dict):
            ctx.notes.setdefault("placed_il", {})[league] = f"due route answered {code}"
            continue
        if body.get("mode") == "off" or body.get("stop"):
            continue
        for item in placed_items(body):
            page, entry = item.get("page"), str(item.get("entry"))
            if not league_page_ok(league, page):
                ctx.notes.setdefault("placed_il", {})[f"{league}:{entry}"] = (
                    f"IL page not the league's own ({page!r})"
                )
                continue
            out.append(
                Opening(league, "il", f"{page}#{il_fragment}", IL_WAIT_S, entry, item.get("date"))
            )
    return out


def placed_items(body: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The due answer's IL moves for placed claims (#364)."""
    return [i for i in body.get("il_first") or [] if isinstance(i, dict) and i.get("placed")]


@dataclass
class MovesPlan:
    openings: list[Opening]
    #: The due entries' ids, in opening order (for the pass record).
    entries: list[str]
    leagues: list[str]
    reasons: dict[str, str]
    #: My team's id in each league of ``leagues`` whose due answer names it: where the pass's
    #: fresh read opens (#403).
    teams: dict[str, int] = field(default_factory=dict)
    #: The leagues whose due answer names a player of mine on IL or IL+ whose status no longer
    #: fits (``held_cleared``): Yahoo refuses every claim there until they leave it (#403).
    cleared: list[str] = field(default_factory=list)


def moves_plan(ctx: Context, leagues: Sequence[str], fragment: str, il_fragment: str) -> MovesPlan:
    """``GET /seasons/<id>/autopilot/moves/due`` per league: the IL moves first (each item's
    team page, thirty seconds, the entry's own add page as its follow-up), then the other due
    entries' add pages (twelve seconds), the page paths checked against the league. Off, STOP
    or nothing due is a reason, not a page."""
    openings: list[Opening] = []
    entries: list[str] = []
    opened: list[str] = []
    reasons: dict[str, str] = {}
    teams: dict[str, int] = {}
    cleared: list[str] = []
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/autopilot/moves/due", 120)
        if code != 200 or not isinstance(body, dict):
            reasons[league] = f"due route answered {code}"
            continue
        if body.get("held_cleared") and not body.get("stop"):
            cleared.append(league)
        # A placed claim's IL move (#364) is due with no entry due.
        if (
            body.get("mode") == "off"
            or body.get("stop")
            or not (body.get("entries") or placed_items(body))
        ):
            reasons[league] = str(body.get("reason") or body.get("mode") or "nothing due")
            continue
        il_first = [i for i in body.get("il_first") or [] if isinstance(i, dict)]
        il_entries = {str(i.get("entry")) for i in il_first}
        add_pages = {
            str(e.get("id")): e.get("page") for e in body["entries"] if isinstance(e, dict)
        }
        league_openings: list[Opening] = []
        for item in il_first:
            page = item.get("page")
            entry = str(item.get("entry"))
            if not league_page_ok(league, page):
                reasons[f"{league}:{entry}"] = f"IL page not the league's own ({page!r})"
                continue
            add = add_pages.get(entry)
            then = f"{YAHOO}{add}#{fragment}" if add_page_ok(league, add) else None
            if then is None and not item.get("placed"):
                reasons[f"{league}:{entry}"] = (
                    f"IL entry without an add page of the league's ({add!r}): no follow-up"
                )
            league_openings.append(
                Opening(
                    league, "il", f"{page}#{il_fragment}", IL_WAIT_S, entry, item.get("date"), then
                )
            )
        for e in body.get("entries") or []:
            if not isinstance(e, dict):
                continue
            eid = str(e.get("id"))
            if eid in il_entries:
                continue
            page = e.get("page")
            if not add_page_ok(league, page):
                reasons[f"{league}:{eid}"] = f"add page not the league's ({page!r})"
                continue
            league_openings.append(
                Opening(league, "moves", f"{YAHOO}{page}#{fragment}", MOVES_WAIT_S, eid)
            )
        if league_openings:
            opened.append(league)
            openings.extend(league_openings)
            entries.extend(o.entry for o in league_openings if o.entry)
            team = body.get("team")
            if isinstance(team, int) and not isinstance(team, bool):
                teams[league] = team
        else:
            reasons[league] = "no page passed the checks"
    return MovesPlan(openings, entries, opened, reasons, teams, cleared)


def comeback_plan(ctx: Context, leagues: Sequence[str], fragment: str) -> list[Opening]:
    """A moves pass's comebacks (#403): in each league whose due answer named a cleared player,
    today's ``lineup/steps`` when the lineup executor is live and the day open, with a comeback
    (its drop, the move, the press) or a return that needs no drop; the league's own team page
    with the pass's comeback-only fragment, the chain's wait per comeback. The day's lineup stays
    with its own runs: the extension sets the comeback alone on this fragment."""
    out: list[Opening] = []
    skipped: list[str] = []
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/lineup/steps", 120)
        if code != 200 or not isinstance(body, dict):
            skipped.append(f"{league} ({code})")
            continue
        if body.get("mode") != "live":
            skipped.append(f"{league}: lineups {body.get('mode') or 'off'}, not live")
            continue
        if not body.get("open"):
            skipped.append(f"{league}: the day is locked")
            continue
        chains = len(body.get("comebacks") or ())
        if not chains and not body.get("returns"):
            why = comeback_waits(body) or "no comeback or return in today's steps"
            skipped.append(f"{league}: {why}")
            continue
        page = body.get("page")
        if not league_page_ok(league, page):
            skipped.append(f"{league}: page not the league's own ({page!r})")
            continue
        wait = COMEBACK_WAIT_S * chains if chains else LINEUP_WAIT_S
        out.append(Opening(league, "comeback", f"{page}#{fragment}", wait, date=body.get("date")))
    ctx.notes["comeback_skipped"] = skipped
    return out


def plan_lines(openings: Sequence[Opening]) -> list[str]:
    return [
        f"{o.league} {o.kind} {o.url} ({o.wait_s:.0f} s)"
        + (f", then {o.then} ({MOVES_WAIT_S:.0f} s) if the tab stays" if o.then else "")
        for o in openings
    ]


# --------------------------------------------------------------------------- the pass record
def pass_open(
    ctx: Context, kind: str, trigger: str, leagues: Sequence[str], entries: Sequence[str] | None
) -> str | None:
    """Open the pass (#201); None when refused (an older API, or one still open: 409), the pages
    are opened all the same."""
    if ctx.dry_run or not leagues:
        return None
    body: dict[str, Any] = {"kind": kind, "trigger": trigger, "leagues": list(leagues)}
    if entries is not None:
        body["entries"] = list(entries)
    try:
        code, answer, _ = ctx.post_json("/autopilot/passes", body, 30)
    except Unreachable:
        return None
    if code == 200 and isinstance(answer, dict) and answer.get("id"):
        return str(answer["id"])
    ctx.notes[f"pass_{kind}"] = f"record not opened ({code})"
    return None


def pass_opening(ctx: Context, pass_id: str | None, league: str, entry: str | None = None) -> None:
    if not pass_id:
        return
    body: dict[str, Any] = {"league": league}
    if entry:
        body["entry"] = entry
    try:
        code, _, _ = ctx.post_json(f"/autopilot/passes/{pass_id}/opening", body, 30)
    except Unreachable:
        return
    if code != 200:
        ctx.notes.setdefault("pass_opening_codes", []).append(f"{league}:{code}")


def pass_done(ctx: Context, pass_id: str | None, summary: str) -> None:
    if not pass_id:
        return
    try:
        ctx.post_json(f"/autopilot/passes/{pass_id}/done", {"summary": summary[:500]}, 30)
    except Unreachable:
        return


# --------------------------------------------------------------------------- the digest
def digest(ctx: Context) -> dict[str, Any] | None:
    try:
        code, body, _ = ctx.get("/flags/digest", 300)
    except Unreachable as exc:
        ctx.report.failed("digest", f"unreachable: {exc}")
        ctx.report.alert(f"the digest route did not answer: {exc}")
        return None
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed("digest", f"answered {code}")
        ctx.report.alert(f"the digest route answered {code}")
        return None
    leagues = body.get("leagues") or []
    skipped = body.get("skipped") or []
    notes = body.get("notes") or []
    counts = []
    for league in leagues:
        if not isinstance(league, dict):
            continue
        flagged = league.get("players") or league.get("flagged") or []
        counts.append(f"{league.get('league')}: {len(flagged)}")
    detail = f"{len(leagues)} leagues, {len(skipped)} skipped, {len(notes)} notes"
    ctx.report.ok("digest", detail, counts=counts, skipped=skipped, notes=notes)
    return body


def post_markdown(
    ctx: Context, name: str, issue: int, markdown: str, retry_after_s: float = 30.0
) -> str | None:
    """Post ``markdown`` verbatim as one comment on ``issue``; retried once; nothing added."""
    if not ctx.posting or ctx.dry_run:
        ctx.report.skipped(name, "posting off" if not ctx.posting else "dry run: nothing posted")
        return None
    with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False, encoding="utf-8") as f:
        f.write(markdown)
        path = Path(f.name)
    try:
        code, out = ctx.post(issue, path)
        if code != 0:
            ctx.sleep(retry_after_s)
            code, out = ctx.post(issue, path)
    finally:
        path.unlink(missing_ok=True)
    if code != 0:
        ctx.report.failed(name, f"gh issue comment {issue} failed twice: {out.strip()[:200]}")
        return None
    url = out.strip().splitlines()[-1] if out.strip() else f"#{issue}"
    ctx.report.ok(name, url, url=url)
    return url


def post_digest(ctx: Context, payload: dict[str, Any] | None) -> None:
    ctx.report.begin("post")  # the floor names it (#459)
    if payload is None:
        ctx.report.skipped("post", "no digest to post")
        return
    if not payload.get("leagues"):
        ctx.report.skipped("post", "no league with a season read: nothing posted")
        return
    markdown = payload.get("markdown")
    if not isinstance(markdown, str) or not markdown.strip():
        ctx.report.failed("post", "the digest has no markdown")
        return
    post_markdown(ctx, "post", DIGEST_ISSUE, markdown)


# --------------------------------------------------------------------------- the Monday scripts
def record_all(ctx: Context, api: str) -> list[str]:
    """``scripts/season.py record --all``: one line per league; non-zero only when the API is
    unreachable (then the routine aborts)."""
    if ctx.dry_run:
        ctx.report.skipped("record", "dry run: would run season.py record --all")
        return []
    rc, out, err = ctx.run_script(["season.py", "record", "--all", "--api", api])
    lines = [l for l in out.splitlines() if l.strip()]
    if rc != 0:
        ctx.report.failed("record", f"season.py record exit {rc}: {(err or out).strip()[:200]}")
        ctx.report.alert(
            f"the Monday recorder could not reach the API: {(err or out).strip()[:200]}"
        )
        raise Abort("record: API unreachable")
    failed = [l for l in lines if ": failed (" in l]
    needs = [l for l in lines if "needs pages" in l]
    detail = f"{len(lines)} leagues; {len(failed)} failed, {len(needs)} need pages"
    ctx.notes["record_lines"] = lines
    (ctx.report.failed if failed else ctx.report.ok)("record", detail, lines=lines)
    return lines


def record_retry(ctx: Context, api: str, lines: Sequence[str]) -> None:
    """Each ``failed (5xx)`` league once more after sixty seconds."""
    again = [l.split(":", 1)[0].split()[0] for l in lines if ": failed (5" in l]
    if not again or ctx.dry_run:
        return
    results = []
    for league in again:
        ctx.sleep(60)
        rc, out, _ = ctx.run_script(["season.py", "record", league, "--api", api])
        results.append(out.strip().splitlines()[-1] if out.strip() else f"{league}: exit {rc}")
    ctx.report.ok("record_retry", "; ".join(results)[:300], lines=results)


def scorecard(ctx: Context) -> None:
    """``season.py scorecard`` posted on #127 only when its first line is a week's heading."""
    if ctx.dry_run:
        ctx.report.skipped("scorecard", "dry run: would run season.py scorecard")
        return
    rc, out, _err = ctx.run_script(["season.py", "scorecard"])
    if rc == 2:
        ctx.report.failed("scorecard", "not posted, the API is unreachable")
        return
    first = out.splitlines()[0] if out.strip() else ""
    if not first.startswith("## Scorecard, week "):
        ctx.report.skipped("scorecard", "no week recorded, nothing posted")
        return
    post_markdown(ctx, "scorecard", AUTOPILOT_ISSUE, out)


def monday_step(ctx: Context, api: str) -> None:
    """``season.py monday --comment``: the hill-climb step (#152), its comment posted on #127
    when the script wrote one; exit 1 (refused) or 2 (unreachable) posts nothing."""
    if ctx.dry_run:
        ctx.report.skipped("monday", "dry run: would run season.py monday --comment")
        return
    rc, out, err = ctx.run_script(["season.py", "monday", "--api", api, "--comment"])
    line = err.strip().splitlines()[-1] if err.strip() else ""
    if rc != 0 or not out.strip():
        why = {1: "the API refused the step", 2: "the API is unreachable"}.get(
            rc, "no comment written"
        )
        ctx.report.skipped("monday", f"{why}: {line or out.strip()[:200]}")
        return
    url = post_markdown(ctx, "monday", AUTOPILOT_ISSUE, out)
    if url:
        ctx.report.steps[-1].detail = f"{line} | posted {url}"[:400]


def gh_comment(issue: int, path: Path) -> tuple[int, str]:
    """The real poster: ``gh issue comment``."""
    import subprocess

    r = subprocess.run(
        ["gh", "issue", "comment", str(issue), "--repo", REPO, "--body-file", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    return r.returncode, (r.stdout or "") + (r.stderr or "")


def script_runner(repo: Path, python: str, env: Mapping[str, str] | None = None) -> RunScript:
    """Run ``scripts/<name>.py`` with the checkout's interpreter, from the checkout, with
    ``env`` added to the environment (the importers' ``PICKANDROLL_DOWNLOADS``)."""
    import subprocess

    environment = {**os.environ, **(env or {})}

    def run(args: Sequence[str]) -> tuple[int, str, str]:
        name, *rest = args
        r = subprocess.run(
            [python, str(repo / "scripts" / name), *rest],
            cwd=str(repo),
            capture_output=True,
            text=True,
            check=False,
            env=environment,
        )
        return r.returncode, r.stdout, r.stderr

    return run


def ceil_minutes(seconds: float) -> int:
    return math.ceil(seconds / 60)


# --------------------------------------------------------------------------- the browser
#: The import each export's download goes through (``scripts/draft_day.py``), by kind.
IMPORTS: dict[str, tuple[str, ...]] = {
    "ros": ("draft_day.py", "projections"),
    "week_this": ("draft_day.py", "week", "--this"),
    "week_next": ("draft_day.py", "week", "--next"),
    "actual_7d": ("draft_day.py", "past-days", "--days", "7"),
    "actual_14d": ("draft_day.py", "past-days", "--days", "14"),
}
#: The private league's players views the daily opens (12 pages of 25 each): rest-of-season
#: ranks and the next seven days' projections.
PLAYER_VIEWS = ("R_O", "S_PS7")
PLAYER_PAGES = 12
#: A player's link on a players page: none means the page lists no player.
PLAYER_LINK = 'a[href*="/nba/players/"]'
PAGE_WAIT_S = 5.0
#: The daily's lineup pages (2f) and the Monday recorder's lineup + schedule pages, at most.
LINEUP_PAGE_CAP = 10
MONDAY_PAGE_CAP = 30
_SAVED = re.compile(r"\bsaved data/(\S+)")
_IDENTICAL = re.compile(r"not saved: \S+ is identical to ([^\s,]+)")


def alert_once(ctx: Context, line: str) -> None:
    if line not in ctx.report.alerts:
        ctx.report.alert(line)


def ready_browser(ctx: Context, name: str, site: str, would: str, **data: Any) -> Browser | None:
    """The browser for a step that opens pages, or None with the step recorded: a dry run and
    ``--no-browser`` skip it, a browser that cannot start skips it with the reason (alerted
    once), a profile signed out of ``site`` fails it (alerted once), and so does a sign-in check
    page that did not load, which is not a sign-out and never says so (#364). Nothing opens but
    the sign-in check."""
    if ctx.dry_run:
        ctx.report.skipped(name, f"dry run: {would}", **data)
        return None
    browser = ctx.browser
    if browser is None:
        ctx.report.skipped(name, f"{NO_BROWSER}; {would}", **data)
        return None
    if not browser.available():
        busy = getattr(browser, "busy", None)
        if busy:
            # Another run held the profile past this run's wait (#355): a failure, alerted.
            ctx.report.failed(name, f"{busy}: nothing opened; {would}", **data)
            alert_once(ctx, f"the {ctx.report.routine} routine could not have the browser: {busy}")
            return None
        ctx.report.skipped(name, f"browser unavailable ({browser.reason}); {would}", **data)
        alert_once(
            ctx,
            f"the browser could not start at the {ctx.report.routine} routine: {browser.reason}",
        )
        return None
    check = browser.sign_check(site)
    if check.state == SIGNED_IN:
        return browser
    data = {**data, "signin": check.record()}
    if check.state == NOT_LOADED:
        ctx.report.failed(name, f"{not_loaded(site, check)}; nothing opened; {would}", **data)
        alert_once(
            ctx,
            f"the {site} sign-in check page did not load at the {ctx.report.routine} routine:"
            " not a sign-out, the steps that needed it did not run (their detail says why)",
        )
        return None
    ctx.report.failed(
        name,
        f"the browser profile is not signed in to {site} ({check.reason}): nothing opened; {would}",
        **data,
    )
    alert_once(ctx, f"the browser profile is signed out of {site}")
    return None


def not_loaded(site: str, check: SignCheck) -> str:
    """A sign-in check page that did not load, in words (#364): never the user's sign-in."""
    tries = f"{check.tries} {'try' if check.tries == 1 else 'tries'}"
    return (
        f"the {site} sign-in check page did not load after {tries} ({check.reason}): not a sign-out"
    )


def one_line(exc: BaseException) -> str:
    text = " ".join(str(exc).split())
    return (f"{type(exc).__name__}: {text}" if text else type(exc).__name__)[:300]


def open_page(ctx: Context, browser: Browser, url: str, wait_s: float) -> str | None:
    """The page opened in the routine's tab and the URL it landed on; a page that fails to load
    is tried once more after ten seconds, then noted and given up (None)."""
    last: BaseException | None = None
    for attempt in (1, 2):
        try:
            return browser.open(url, wait_s)
        except ValueError as exc:  # refused: never retried
            last = exc
            break
        except Exception as exc:  # noqa: BLE001 - a load that failed
            last = exc
            if attempt == 1:
                ctx.sleep(10)
    ctx.notes.setdefault("open_failed", []).append(f"{url}: {one_line(last) if last else '?'}")
    return None


def saved_name(line: str) -> str | None:
    """The file an import's line says stands under data/: the one saved, or the identical one
    already there."""
    m = _IDENTICAL.search(line) or _SAVED.search(line)
    return m.group(1) if m else None


def _first_line(out: str, err: str) -> str:
    for text in (out, err):
        for line in text.splitlines():
            if line.strip():
                return line.strip()
    return ""


def export_all(
    ctx: Context,
    not_due_on: Sequence[int] = (),
    by: str | None = None,
    name: str = "exports",
    kinds: Sequence[str] = EXPORT_KINDS,
) -> None:
    """The five Basketball Monster exports (the SKILL's 3a-3d), each imported as soon as it
    lands: ``report.exports[kind]`` is the file that stands under data/. The this-week export is
    not due on the ``not_due_on`` weekdays (the daily's Sunday, the evening's Saturday and
    Sunday); from ``by`` on (the evening's 21:15) the kinds still to make are skipped and
    named. A refused import is reported with its line and never retried. ``kinds``: the ones
    this run makes (the pre-tip pass's two, #355)."""
    ctx.report.begin(name)  # the floor names it (#459)
    today = ctx.now()
    lines: dict[str, str] = {}
    if today.weekday() in not_due_on and "week_this" in kinds:
        lines["week_this"] = f"not due on a {today:%A}"
    due = [k for k in kinds if k not in lines]
    browser = ready_browser(ctx, name, "bbm", f"would export {len(due)} kinds: {', '.join(due)}")
    if browser is None:
        return
    failed: list[str] = []
    late: list[str] = []
    seconds: dict[str, int] = {}
    for kind in kinds:
        if kind in lines:
            continue
        if by and not before(ctx.now(), by):
            late.append(kind)
            continue
        started = ctx.now()
        try:
            path = browser.export(kind)
        except Exception as exc:  # noqa: BLE001 - reported, the next export still runs
            lines[kind] = f"export failed: {one_line(exc)}"
            failed.append(kind)
            seconds[kind] = ceil_seconds(ctx.now() - started)
            continue
        if not path.is_file() or path.stat().st_size == 0:
            lines[kind] = f"no file landed at {path.name}: import skipped"
            failed.append(kind)
            seconds[kind] = ceil_seconds(ctx.now() - started)
            continue
        rc, out, err = ctx.run_script(IMPORTS[kind])
        line = _first_line(out, err) or f"import exit {rc} with no output"
        lines[kind] = line
        seconds[kind] = ceil_seconds(ctx.now() - started)
        saved = saved_name(line) if rc == 0 else None
        if saved:
            ctx.report.exports[kind] = saved
        else:
            failed.append(kind)
    made = [k for k in kinds if k in ctx.report.exports]
    detail = f"{len(made)} of {len(due)} due saved"
    if "week_this" in kinds and "week_this" not in due:
        detail += f"; this week {lines['week_this']}"
    if failed:
        detail += "; failed: " + ", ".join(f"{k} ({lines[k]})" for k in failed)
    if late:
        detail += f"; skipped past {by}: " + ", ".join(late)
    # A kind skipped past ``by`` is said, not failed: the SKILL's rule is "say which were
    # skipped", and a failed step would wake the alert every evening the exports run long.
    status = ctx.report.failed if failed else ctx.report.ok
    status(name, detail[:600], lines=lines, seconds=seconds, late=late)


def ceil_seconds(delta: timedelta) -> int:
    return math.ceil(delta.total_seconds())


def private_page_urls(body: Mapping[str, Any]) -> list[tuple[str, str | None]]:
    """The private league's pages the daily opens for the extension (the SKILL's 2e), in
    order, each with the players view it belongs to (None otherwise): the league page, every
    team's page, my matchup (left out without an opponent), the transactions, the two players
    views."""
    base = f"{YAHOO}/nba/{PRIVATE_LEAGUE}"
    out: list[tuple[str, str | None]] = [(base, None)]
    teams = int(body.get("num_teams") or 12)
    out += [(f"{base}/{t}", None) for t in range(1, teams + 1)]
    week = body.get("week")
    me = (body.get("my_team") or {}).get("team_id")
    opponent = (body.get("opponent") or {}).get("team_id")
    if week and me is not None and opponent is not None:
        out.append((f"{base}/matchup?date=totals&week={week}&mid1={me}&mid2={opponent}", None))
    out.append((f"{base}/transactions", None))
    for view in PLAYER_VIEWS:
        for offset in range(0, PLAYER_PAGES * 25, 25):
            out.append(
                (
                    f"{base}/players?status=A&pos=P&stat1={view}&sort=R_PO&sdir=1&count={offset}",
                    view,
                )
            )
    return out


def private_pages(ctx: Context, name: str = "private_pages") -> None:
    """The daily's 2e: the private league's pages opened read-only, five seconds each, so the
    extension posts them; a players view stops at a page that lists no player; afterwards the
    league is read back (its ``updated_at`` and the parts fetched)."""
    browser = ready_browser(ctx, name, "yahoo", f"would open the pages of {PRIVATE_LEAGUE}")
    if browser is None:
        return
    code, body, _ = ctx.get(f"/seasons/{PRIVATE_LEAGUE}", 60)
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed(name, f"GET /seasons/{PRIVATE_LEAGUE} answered {code}: nothing opened")
        return
    urls = private_page_urls(body)
    stopped: set[str] = set()
    opened = 0
    for url, view in urls:
        if view in stopped:
            continue
        if open_page(ctx, browser, url, PAGE_WAIT_S) is None:
            continue
        opened += 1
        if view and browser.count(PLAYER_LINK) == 0:
            stopped.add(view)
    code, body, _ = ctx.get(f"/seasons/{PRIVATE_LEAGUE}", 60)
    fetched = len(body.get("fetched") or {}) if isinstance(body, dict) else 0
    updated = body.get("updated_at") if isinstance(body, dict) else None
    failed = [f for f in ctx.notes.get("open_failed", []) if f"/nba/{PRIVATE_LEAGUE}" in f]
    detail = f"{opened} pages opened; updated_at {updated}, {fetched} fetched keys"
    if stopped:
        detail += f"; views stopped early: {', '.join(sorted(stopped))}"
    if failed:
        detail += f"; {len(failed)} failed to open: " + "; ".join(failed[:3])
    status = ctx.report.failed if failed or not opened else ctx.report.ok
    status(name, detail[:600], opened=opened, fetched=fetched, failed=failed)


def lineup_pages(ctx: Context, name: str = "lineup_pages") -> None:
    """The daily's 2f: the private league's lineup pages it still needs (``GET
    /seasons/31822/lineup``, ``needs``), at most ten, read-only; the route read again says
    whether they landed."""
    browser = ready_browser(
        ctx, name, "yahoo", f"would open the lineup pages {PRIVATE_LEAGUE} needs"
    )
    if browser is None:
        return
    code, body, _ = ctx.get(f"/seasons/{PRIVATE_LEAGUE}/lineup", 120)
    if code != 200 or not isinstance(body, dict):
        ctx.report.skipped(name, f"lineup route answered {code}")
        return
    needs = [u for u in body.get("needs") or [] if isinstance(u, str)]
    if not needs:
        ctx.report.ok(name, "nothing needed")
        return
    prefix = f"{YAHOO}/nba/{PRIVATE_LEAGUE}"
    good = [u for u in needs if u.startswith(prefix)]
    foreign = [u for u in needs if not u.startswith(prefix)]
    plan = good[:LINEUP_PAGE_CAP]
    opened = [u for u in plan if open_page(ctx, browser, u, PAGE_WAIT_S) is not None]
    code, body, _ = ctx.get(f"/seasons/{PRIVATE_LEAGUE}/lineup", 120)
    still = [u for u in body.get("needs") or []] if code == 200 and isinstance(body, dict) else []
    not_landed = [u for u in opened if u in still]
    detail = f"{len(opened)} of {len(plan)} pages opened"
    if len(good) > len(plan):
        detail += f", {len(good) - len(plan)} left for the next run"
    if foreign:
        detail += f"; skipped, not the league's: {len(foreign)}"
    if not_landed:
        detail += f"; lineup pages did not land: {len(not_landed)} still needed"
        alert_once(
            ctx, f"the private league's lineup pages did not land ({len(not_landed)} still needed)"
        )
        ctx.report.failed(name, detail, opened=opened, still=still)
    elif len(opened) < len(plan):
        ctx.report.failed(name, detail + "; some pages failed to open", opened=opened, still=still)
    else:
        ctx.report.ok(
            name, detail + ("; needs now empty" if not still else ""), opened=opened, still=still
        )


@dataclass
class PrivatePages:
    """What the recorder's line for the private league lists: the pages it needs before it
    can record, its lineup pages and its schedule pages."""

    line: str
    needs: list[str]
    lineup: list[str]
    schedule: list[str]


def parse_private_line(lines: Iterable[str], league: str = PRIVATE_LEAGUE) -> PrivatePages | None:
    """The private league's line among ``season.py record``'s, parsed; None without one."""
    line = next((ln for ln in lines if re.match(rf"{league}\b", ln)), None)
    if line is None:
        return None
    return PrivatePages(
        line,
        _urls_after(line, "needs pages"),
        _urls_after(line, "lineup pages"),
        _urls_after(line, "schedule pages"),
    )


def _urls_after(line: str, label: str) -> list[str]:
    m = re.search(rf"{label} \((\d+)\): ([^;]*)", line)
    return m.group(2).split() if m else []


def monday_pages(ctx: Context, api: str, lines: Sequence[str], name: str = "private_pages") -> None:
    """The Monday recorder's 3, 3b and 3c: the private league's needed pages opened and the
    league recorded again (one more round if it still needs pages, then stop), then its
    lineup pages and then its schedule pages, at most thirty together, the league recorded
    once more after the lineup pages."""
    pages = parse_private_line(lines)
    if pages is None:
        ctx.report.skipped(name, f"no record line for {PRIVATE_LEAGUE}")
        return
    if not (pages.needs or pages.lineup or pages.schedule):
        ctx.report.ok(name, f"{PRIVATE_LEAGUE} needs no page")
        return
    would = (
        f"would open {len(pages.needs)} needed, {len(pages.lineup)} lineup and "
        f"{len(pages.schedule)} schedule pages of {PRIVATE_LEAGUE}"
    )
    browser = ready_browser(ctx, name, "yahoo", would)
    if browser is None:
        return
    problems: list[str] = []
    counts = {"needs": 0, "lineup": 0, "schedule": 0}
    needs = pages.needs
    rounds = 0
    while needs and rounds < 2:
        rounds += 1
        counts["needs"] += _open_each(ctx, browser, needs, problems)
        ctx.sleep(10)
        again = _record_private(ctx, api)
        if again is not None:
            pages = again
        needs = again.needs if again else []
    lineup = pages.lineup[:MONDAY_PAGE_CAP]
    schedule = pages.schedule[: MONDAY_PAGE_CAP - len(lineup)]
    left = len(pages.lineup) + len(pages.schedule) - len(lineup) - len(schedule)
    not_landed: list[str] = []
    if lineup:
        counts["lineup"] += _open_each(ctx, browser, lineup, problems)
        ctx.sleep(10)
        again = _record_private(ctx, api)
        if again is not None:
            today = ctx.now().date()
            not_landed = [u for u in again.lineup if u in lineup and drops_off(u, today)]
            pages = again
    if schedule:
        counts["schedule"] += _open_each(ctx, browser, schedule, problems)
    detail = (
        f"{counts['needs']} needed pages opened in {rounds} round(s), {counts['lineup']} lineup, "
        f"{counts['schedule']} schedule; {left} left"
    )
    if needs:
        detail += f"; still needs {len(needs)} pages after {rounds} rounds"
    if not_landed:
        detail += f"; lineup pages did not land: {len(not_landed)} still needed"
        alert_once(ctx, "the private league's lineup pages did not land at the Monday recorder")
    if problems:
        detail += "; " + "; ".join(problems[:5])
    status = ctx.report.failed if needs or not_landed or problems else ctx.report.ok
    status(
        name,
        detail[:600],
        counts=counts,
        left=left,
        line=pages.line[:300],
        problems=problems,
        not_landed=not_landed,
    )


def drops_off(url: str, today: date) -> bool:
    """Whether a private-league lineup page leaves the record's list once it has landed: the
    settings page, and my team page for a day before today (the recorded week's, #149). My team
    page for today and each later day of this week stays listed on every record call, read or
    not (#107), so the Monday recorder never counts it as not landed (#298)."""
    m = re.search(r"[?&]date=(\d{4}-\d{2}-\d{2})", url)
    if m is None:
        return True
    try:
        return date.fromisoformat(m.group(1)) < today
    except ValueError:
        return True


def _open_each(ctx: Context, browser: Browser, urls: Sequence[str], problems: list[str]) -> int:
    prefix = f"{YAHOO}/nba/{PRIVATE_LEAGUE}"
    opened = 0
    for url in urls:
        if not url.startswith(prefix):
            problems.append(f"skipped, not the league's: {url}")
            continue
        if open_page(ctx, browser, url, PAGE_WAIT_S) is None:
            problems.append(f"failed to open: {url}")
            continue
        opened += 1
    return opened


def _record_private(ctx: Context, api: str) -> PrivatePages | None:
    rc, out, err = ctx.run_script(["season.py", "record", PRIVATE_LEAGUE, "--api", api])
    last = (
        out.strip().splitlines()[-1]
        if out.strip()
        else f"{PRIVATE_LEAGUE}: exit {rc}: {err.strip()[:100]}"
    )
    ctx.notes.setdefault("record_private", []).append(last)
    return parse_private_line([last])
