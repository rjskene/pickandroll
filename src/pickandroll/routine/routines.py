"""The six routines as step sequences, with their windows on the Central clock, and the
sign-in check. ``run`` is the entry: it refuses a start outside the routine's window (a timer
that fires late after a reboot must not run a morning pass at night), runs the sequence, and
always finishes the report."""

from __future__ import annotations

import contextlib
import json
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime, timedelta
from typing import Any

from .api import Unreachable
from .browser import NO_BROWSER, NOT_LOADED, SIGNED_IN
from .clock import before, seconds_until
from .report import Report
from .steps import (
    LINEUP_WAIT_S,
    MOVES_WAIT_S,
    PAGE_WAIT_S,
    PRIVATE_LEAGUE,
    SOLVE_TIMEOUT_S,
    YAHOO,
    Abort,
    Context,
    MovesPlan,
    Opening,
    Stopped,
    alert_once,
    all_leagues,
    api_check,
    cancel_plan,
    claim_page_plan,
    comeback_plan,
    digest,
    export_all,
    inputs_check,
    league_page_ok,
    lineup_pages,
    lineup_plan,
    monday_pages,
    monday_step,
    moves_plan,
    not_loaded,
    open_page,
    pass_done,
    pass_open,
    pass_opening,
    placed_il_plan,
    plan_lines,
    post_digest,
    private_pages,
    public_leagues,
    queue_build,
    ready_browser,
    record_all,
    record_retry,
    refresh_all,
    resolve,
    resolve_comebacks,
    scorecard,
    seasons,
    solve_all,
    start_active_plan,
    status_check,
    stop_check,
)

#: When each routine may start (Central): the trigger minute and the latest start that still
#: lands inside its purpose. A timer that fires later (a reboot, a busy box) is refused.
WINDOWS: dict[str, tuple[str, str]] = {
    "daily": ("05:00", "06:20"),
    "morning": ("07:45", "14:30"),
    "late": ("15:00", "20:30"),
    "evening-build": ("21:00", "21:30"),
    "evening-pass": ("22:40", "22:58"),
    "monday": ("06:00", "12:00"),
    "signin": ("00:00", "23:59"),
    # The pre-tip pass's check (#355): every five minutes; the due route says when a slate's pass
    # starts (no full pass past the knob's latest start, 20:40 by default; a push alone later).
    "pretip": ("09:00", "21:00"),
    # The status check before each tip-off (#560): every five minutes; the due route says when.
    "tipcheck": ("09:00", "23:00"),
    # An approved request's run (#565): every minute while one waits.
    "approve": ("07:00", "23:00"),
}
#: The daily's refresh retry pass runs only before this (the Monday recorder reads Yahoo at 06:00).
DAILY_RETRY_BEFORE = "05:45"
#: The evening build's exports must be over by this, its refresh retry pass before the next.
EVENING_EXPORTS_BY = "21:15"
EVENING_RETRY_BEFORE = "21:40"
#: The evening pass opens nothing from this minute: the queue's day ends at 23:00 Central.
EVENING_HARD_STOP = "22:58"
#: The this-week export is not due on these weekdays (the week's last day, or its last two for
#: the evening): Basketball Monster's Remaining Week then lists only the players with a game.
DAILY_WEEK_THIS_NOT_DUE = (6,)
EVENING_WEEK_THIS_NOT_DUE = (5, 6)
#: The daily's private warning (#565) reaches the phone no earlier than this.
WARN_NOT_BEFORE = "07:00"
MONDAY = 0
#: The pre-tip pass's exports (#355): the rest of the season and this week, under the daily's
#: not-due rule for this week.
PRETIP_KINDS = ("ros", "week_this")
#: The same-day lineup pass's fragment: the late pass's, run by the pre-tip pass while it is on
#: (#355 PR 3), so the extension, its trigger and its record are unchanged.
LATE_LINEUP_FRAGMENT = "pickandroll-lineup-late"
#: How long a run waits for the browser profile's lock (#355): the pre-tip pass a quarter hour,
#: then skips and stays due; every other run twenty minutes, then fails with the alert; the
#: evening pass never past its hard stop.
PRETIP_LOCK_WAIT_S = 15 * 60.0
LOCK_WAIT_S = 20 * 60.0
#: The tip-off check (#560) is the run that gives way: it waits three minutes for the browser and
#: comes again five minutes later; it opens pages for six minutes at most, and none while the
#: evening build's exports have the browser or the evening pass is near; and it is killed after
#: nine minutes (``scripts/routine.py``), so a check that hangs never holds the browser from them.
TIPCHECK_LOCK_WAIT_S = 3 * 60.0
TIPCHECK_PAGES = timedelta(minutes=6)
TIPCHECK_LIMIT_S = 9 * 60
TIPCHECK_QUIET = (("20:55", EVENING_EXPORTS_BY), ("22:38", "23:59"))
TIPCHECK_FRAGMENT = "pickandroll-lineup-tip"
#: An approved request's run (#565): how long it waits for the browser before it leaves the
#: request for the next minute, and how long its page has for the drop, the move and the start.
APPROVE_LOCK_WAIT_S = 2 * 60.0
APPROVE_WAIT_S = 150.0
#: A safe lineup fix's page (#565): the steps are built again before each click, then my plain team
#: page is read.
FIX_WAIT_S = 60.0
#: The fixes one pre-tip pass makes at most; the rest wait for the next.
FIX_RUNS = 6
#: How long the every-minute run stays quiet after it alerted a failure of its own.
APPROVE_QUIET = timedelta(minutes=30)
#: The app's page a push of an approval opens.
APPROVE_PAGE = "approve"
#: The run outcomes that settle a league's lineup; any other is tried again inside the window.
TIPCHECK_SETTLED = frozenset({"set", "nothing_to_do", "would_set", "stopped"})


def lock_wait_s(name: str, when: datetime) -> float:
    """The lock wait of routine ``name`` started at ``when``."""
    if name == "pretip":
        return PRETIP_LOCK_WAIT_S
    if name == "tipcheck":
        return TIPCHECK_LOCK_WAIT_S
    if name == "approve":
        return APPROVE_LOCK_WAIT_S
    if name == "evening-pass":
        return min(LOCK_WAIT_S, seconds_until(when, EVENING_HARD_STOP))
    return LOCK_WAIT_S


class Refused(RuntimeError):
    """Outside the routine's window: nothing ran."""


def check_window(ctx: Context, name: str, force: bool) -> None:
    start, end = WINDOWS[name]
    when = ctx.now()
    reason = None
    if name == "monday" and when.weekday() != MONDAY:
        reason = f"not a Monday ({when:%A})"
    elif before(when, start) or not before(when, end):
        reason = f"{when:%H:%M} is outside the {name} window {start}-{end} Central"
    if reason and not force:
        ctx.report.refused = reason
        raise Refused(reason)
    if reason:
        ctx.report.skipped("window", f"forced: {reason}")


# --------------------------------------------------------------------------- the browser passes
def browser_pass(
    ctx: Context,
    name: str,
    openings: Sequence[Opening],
    record: tuple[str, str, Sequence[str] | None] | None = None,
    hard_stop: str | None = None,
    site: str = "yahoo",
    idle: str = "nothing to open",
) -> list[str]:
    """Open each page in the routine's own tab and wait for the extension; with a pass record
    (kind, trigger, entries) the record is opened, told each opening and closed. Gives the
    leagues whose pages were opened. In a dry run, without a browser, or signed out, the plan
    is reported and nothing opens. ``idle`` is the step's line when nothing is planned."""
    ctx.report.begin(name)  # the floor names it (#459)
    if not openings:
        ctx.report.skipped(name, idle)
        return []
    plan = plan_lines(openings)
    browser = ready_browser(ctx, name, site, f"{len(openings)} pages would open", plan=plan)
    if browser is None:
        return []
    pass_id = (
        pass_open(ctx, record[0], record[1], [o.league for o in _dedupe(openings)], record[2])
        if record
        else None
    )
    opened: list[str] = []
    unopened: list[str] = []
    failed: list[str] = []
    stayed: list[str] = []
    pages = 0
    began = ctx.now()
    for o in openings:
        if hard_stop and not before(ctx.now(), hard_stop):
            unopened.append(o.entry or o.league)
            continue
        pass_opening(ctx, pass_id, o.league, o.entry)
        landed = open_page(ctx, browser, o.url, o.wait_s)
        if landed is None:
            failed.append(o.entry or o.league)
            continue
        pages += 1
        if o.league not in opened:
            opened.append(o.league)
        if o.kind == "il" and o.entry and on_team_page(landed, o.url):
            # Still on the team page (a build before 0.9.1, or STOP): the extension did not go on
            # to the entry's add page, so the pass opens it itself, as the Desktop routine did
            # ("open that entry's add page yourself as for any other entry").
            ctx.notes.setdefault("il_stayed", []).append(o.entry)
            if not o.then:
                continue
            if hard_stop and not before(ctx.now(), hard_stop):
                unopened.append(o.entry)
                continue
            pass_opening(ctx, pass_id, o.league, o.entry)
            if open_page(ctx, browser, o.then, MOVES_WAIT_S) is None:
                failed.append(o.entry)
                continue
            pages += 1
            stayed.append(o.entry)
    summary = f"{pages} pages opened in {len(opened)} leagues"
    # A moves pass counts its claims' outcomes (#403): one with a failed claim never reads "ok".
    counts = (
        claim_counts(ctx, opened, record[1], began) if record and record[0] == "moves" else None
    )
    if counts is not None:
        summary += f": {counts.words}"
    if stayed:
        summary += ", add pages opened by the pass after an IL stay: " + ", ".join(stayed[:15])
    if failed:
        summary += f", {len(failed)} failed to open: " + ", ".join(failed[:15])
    if unopened:
        shown = ", ".join(unopened[:15]) + (
            f" and {len(unopened) - 15} more" if len(unopened) > 15 else ""
        )
        summary += f", stopped at {hard_stop} with {len(unopened)} entries unopened: {shown}"
    pass_done(ctx, pass_id, summary)
    detail = summary + ("" if pass_id else "; no pass record" if record else "")
    status = ctx.report.failed if failed or (counts and counts.failed) else ctx.report.ok
    status(
        name,
        detail,
        plan=plan,
        pass_id=pass_id,
        unopened=unopened,
        failed=failed,
        stayed=stayed,
        **({"outcomes": dict(counts.outcomes)} if counts is not None else {}),
    )
    return opened


#: How a moves pass's step names its claims' outcomes (#403), in this order; any other outcome
#: is named as logged.
CLAIM_WORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("claimed", ("claimed", "added")),
    ("failed", ("failed",)),
    ("skipped", ("skipped",)),
    ("waits on a blocked roster", ("waits",)),
    ("gone", ("gone",)),
    ("would claim", ("would_claim",)),
)


class ClaimCounts:
    """The outcomes of the claims a moves pass logged (#403): ``outcomes`` by the log's word,
    ``unread`` the leagues whose log did not answer."""

    def __init__(self, outcomes: Counter[str], unread: list[str]):
        self.outcomes, self.unread = outcomes, unread

    @property
    def failed(self) -> int:
        return self.outcomes.get("failed", 0)

    @property
    def words(self) -> str:
        known = {o for _, outs in CLAIM_WORDS for o in outs}
        parts = [
            f"{n} {word}"
            for word, outs in CLAIM_WORDS
            if (n := sum(self.outcomes.get(o, 0) for o in outs))
        ]
        parts += [f"{n} {o}" for o, n in sorted(self.outcomes.items()) if o not in known]
        text = ", ".join(parts) or "no claim logged"
        if self.unread:
            text += f" (the log of {', '.join(self.unread)} not read)"
        return text


def claim_counts(
    ctx: Context, leagues: Sequence[str], trigger: str, since: datetime
) -> ClaimCounts:
    """The claims the pass logged in ``leagues`` (``GET /seasons/<id>/autopilot/moves``,
    ``today``): its trigger's runs from ``since`` on, counted by outcome."""
    outcomes: Counter[str] = Counter()
    unread: list[str] = []
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/autopilot/moves", 60)
        if code != 200 or not isinstance(body, dict):
            unread.append(league)
            continue
        for r in body.get("today") or []:
            if isinstance(r, dict) and r.get("trigger") == trigger and _from(r.get("at"), since):
                # A claim refused for a blocked roster is a skip that waits for the comeback
                # (#533): counted apart, and like any skip it never fails the step.
                outcome = str(r.get("outcome"))
                outcomes["waits" if outcome == "skipped" and waits(r) else outcome] += 1
    return ClaimCounts(outcomes, unread)


#: The words the extension ends a blocked roster's skip with (#533, ``lib/moves.js`` ``WAITS``).
WAITS = "waits for the comeback"


def waits(run: Mapping[str, Any]) -> bool:
    """Whether a moves pass's run is a claim waiting on a blocked roster (#533): an entry
    skipped with the extension's :data:`WAITS`."""
    return any(
        isinstance(e, dict)
        and e.get("outcome") == "skipped"
        and str(e.get("reason") or "").endswith(WAITS)
        for e in run.get("entries") or []
    )


#: How long the fresh read waits on my team page (#403): the extension posts it within seconds.
FRESH_READ_WAIT_S = 8.0


def fresh_reads(ctx: Context, plan: MovesPlan, hard_stop: str | None = None) -> bool:
    """Before a pass's claims (#403): my team page in each league with something due, opened
    read-only so the extension posts it. The read carries every held player's status as it is
    now, so the pass plans again on it and the claims are judged on it (the #341 guard): a held
    player whose status cleared after the morning's read skips the claim, never submitting into
    Yahoo's refusal. Answers whether any read landed. A read that did not land (no
    ``roster/<team>`` read since the step began) fails the step; the pass goes on with the read
    it had."""
    name = "fresh_reads"
    pages = [(league, plan.teams[league]) for league in plan.leagues if league in plan.teams]
    unnamed = [league for league in plan.leagues if league not in plan.teams]
    if not pages:
        if plan.leagues:
            ctx.report.skipped(
                name, "no due answer named my team: the claims go on the read stored"
            )
        return False
    browser = ready_browser(ctx, name, "yahoo", f"{len(pages)} team pages would be read")
    if browser is None:
        return False
    began = ctx.now()
    landed: list[str] = []
    unread: list[str] = []
    failed: list[str] = []
    late: list[str] = []
    for league, team in pages:
        if hard_stop and not before(ctx.now(), hard_stop):
            late.append(league)
            continue
        if open_page(ctx, browser, f"{YAHOO}/nba/{league}/{team}", FRESH_READ_WAIT_S) is None:
            failed.append(league)
            continue
        (landed if read_since(ctx, league, team, began) else unread).append(league)
    detail = f"{len(landed)} of {len(pages)} team pages read"
    if unread:
        detail += f"; opened, no read landed: {', '.join(unread)}"
    if failed:
        detail += f"; failed to open: {', '.join(failed)}"
    if late:
        detail += f"; not opened, past {hard_stop}: {', '.join(late)}"
    if unnamed:
        detail += f"; no team named: {', '.join(unnamed)}"
    status = ctx.report.failed if unread or failed else ctx.report.ok
    status(name, detail, landed=landed, unread=unread, failed=failed, late=late)
    return bool(landed)


#: The fragment my team page is opened with for its trade offers alone (#535): the extension posts
#: it without its roster, so no league is solved again for the read, and clicks nothing.
TRADES_FRAGMENT = "pickandroll-trades"


def trades(ctx: Context, leagues: Sequence[str], hard_stop: str | None = None) -> None:
    """My pending trade offers read in every categories league (#535): my team page where no read
    landed since the run began (a page the pass opened for something else counts), then each open
    offer's own page, and that of one that just left. Reads only, the private league's too. A
    league whose read did not land is opened once more, then fails the step by its id."""
    name = "trades"
    ctx.report.begin(name)  # the floor names it (#459)
    views: dict[str, dict[str, Any]] = {}
    problems: list[str] = []
    for league in leagues:
        code, body, _ = ctx.get(f"/seasons/{league}/trades", 60)
        if code != 200 or not isinstance(body, dict):
            problems.append(f"{league} (route answered {code})")
        elif league_page_ok(league, body.get("page")):
            views[league] = body
    to_read = [k for k, v in views.items() if not _read_from(v.get("read_at"), ctx.report.started)]
    if not views:
        status = ctx.report.failed if problems else ctx.report.skipped
        status(name, "; ".join(problems) or "no categories league to read")
        return
    browser = ready_browser(ctx, name, "yahoo", f"{len(to_read)} team pages would be read")
    if browser is None:
        return
    late: list[str] = []

    def opened(league: str, url: str) -> bool:
        if hard_stop and not before(ctx.now(), hard_stop):
            late.append(league)
            return False
        if open_page(ctx, browser, url, FRESH_READ_WAIT_S) is None:
            problems.append(f"{league} (page did not open)")
            return False
        return True

    def team_read(league: str, page: str) -> dict[str, Any] | None:
        """My team page opened and the route read back; once more when no read landed."""
        why = ""
        for _ in range(2):
            if not opened(league, f"{page}#{TRADES_FRAGMENT}"):
                return None
            code, body, _ = ctx.get(f"/seasons/{league}/trades", 60)
            if code != 200 or not isinstance(body, dict):
                why = f"route answered {code}"
            elif _read_from(body.get("read_at"), ctx.report.started):
                return body
            else:
                why = "opened twice, no read landed"
        problems.append(f"{league} ({why})")
        return None

    offers = pages = 0
    to_me: list[str] = []
    for league, before_pass in views.items():
        view = before_pass
        if league in to_read:
            fresh = team_read(league, view["page"])
            if fresh is None:
                continue
            view = fresh
        open_ = view.get("offers") or []
        offers += len(open_)
        if any(o.get("direction") == "to_me" for o in open_):
            to_me.append(league)
        for url in view.get("pages") or []:
            if league_page_ok(league, url) and opened(league, url):
                pages += 1
    late = list(dict.fromkeys(late))
    detail = f"{len(views)} leagues, {offers} open offers, {pages} offer pages opened"
    if late:
        detail += f"; not opened, past {hard_stop}: {', '.join(late)}"
    if problems:
        detail += f"; not read: {', '.join(problems)}"
    status = ctx.report.failed if problems else ctx.report.ok
    status(name, detail, offers=offers, pages=pages, problems=problems, late=late)
    if to_me:
        trade_verdicts(ctx, to_me, hard_stop)


#: The longest one pass judges offers, seconds, every league together, and the least worth
#: starting a league with. Over twice the dearest rejection measured on the droplet (PR of #536).
JUDGE_BUDGET_S = 360
JUDGE_LEAST_S = 5


def _seconds_to(now: datetime, hhmm: str) -> float:
    hour, minute = (int(x) for x in hhmm.split(":"))
    return (now.replace(hour=hour, minute=minute, second=0, microsecond=0) - now).total_seconds()


def trade_verdicts(ctx: Context, leagues: Sequence[str], hard_stop: str | None) -> None:
    """Each league's open offers to me judged (#536: accept, counter or reject; nothing is sent to
    Yahoo), and the phone alerts still due: an offer not judged yet, once, and its first verdict,
    once. An offer that could not be judged says why and is judged again by the next pass. The
    searches share one budget, the pass's hard stop inside it. A league whose route fails, or an
    alert that does not go out, fails the step; that alert is tried again by the next pass."""
    name = "trade_verdicts"
    if ctx.dry_run:
        ctx.report.skipped(name, f"dry run: offers in {', '.join(leagues)} would be judged")
        return
    ctx.report.begin(name)
    said: list[str] = []
    problems: list[str] = []
    pushed = 0
    total = float(JUDGE_BUDGET_S)
    if hard_stop:
        total = min(total, _seconds_to(ctx.now(), hard_stop))
    until = ctx.now() + timedelta(seconds=total)
    for league in leagues:
        budget = (until - ctx.now()).total_seconds()
        if budget < JUDGE_LEAST_S:
            said.append(f"{league} not judged: no time left in this pass")
            continue
        path = f"/seasons/{league}/trades/judge?budget_s={budget:.0f}"
        code, body, _ = ctx.post_json(path, None, budget + 120)
        if code != 200 or not isinstance(body, dict):
            problems.append(f"{league} (judging answered {code})")
            continue
        for offer in body.get("offers") or []:
            v = offer.get("verdict") or {}
            took = f" in {v['seconds']:.0f} s" if v.get("seconds") is not None else ""
            kind = v.get("verdict") or f"not judged: {v.get('reason')}"
            said.append(f"{league} offer {offer['trid']} {kind}{took}")
        for alert in body.get("alerts") or []:
            if not ctx.posting:
                continue
            ok, why = (
                (False, "no push channel in this run")
                if ctx.push is None
                else ctx.push(alert["title"], alert["text"])
            )
            if not ok:
                problems.append(f"{league} offer {alert['trid']} (alert: {why})")
                continue
            pushed += 1
            judged = "true" if alert.get("judged") else "false"
            path = f"/seasons/{league}/trades/{alert['trid']}/alerted?judged={judged}"
            code, _, _ = ctx.post_json(path, None)
            if code != 200:
                problems.append(f"{league} offer {alert['trid']} (alert not marked: {code})")
    detail = "; ".join(said) or "no offer judged"
    detail += f"; {pushed} alerts sent"
    if problems:
        detail += f"; failed: {', '.join(problems)}"
    status = ctx.report.failed if problems else ctx.report.ok
    status(name, detail, verdicts=said, pushed=pushed, problems=problems)


def _read_from(at: Any, since: datetime) -> bool:
    """A read's ``at`` is ``since`` or later; none, or one that does not read, is not."""
    try:
        when = datetime.fromisoformat(str(at))
    except ValueError:
        return False
    return (when if when.tzinfo else when.replace(tzinfo=UTC)) >= since


def read_since(ctx: Context, league: str, team: int, since: datetime) -> bool:
    """Whether the league's stored read of my team page (``roster/<team>``) is from ``since`` on."""
    code, body, _ = ctx.get(f"/seasons/{league}", 60)
    fetched = body.get("fetched") if code == 200 and isinstance(body, dict) else None
    entry = fetched.get(f"roster/{team}") if isinstance(fetched, dict) else None
    return _read_from((entry or {}).get("at"), since)


def on_team_page(landed: str, url: str) -> bool:
    """The tab is still on the team page it was sent to (the path, any query, any fragment)."""
    return landed.split("#")[0].startswith(url.split("#")[0].split("?")[0])


def _from(at: Any, since: datetime) -> bool:
    """A run's ``at`` is ``since`` or later; one whose time does not read is counted."""
    try:
        when = datetime.fromisoformat(str(at))
    except ValueError:
        return True
    return when.tzinfo is None or when >= since


def _dedupe(openings: Sequence[Opening]) -> list[Opening]:
    seen: set[str] = set()
    out = []
    for o in openings:
        if o.league not in seen:
            seen.add(o.league)
            out.append(o)
    return out


def pass_check(
    ctx: Context,
    leagues: Sequence[str],
    kinds: Sequence[str],
    trigger: str,
    since: datetime | None = None,
) -> None:
    """After a pass: each league's runs logged today (the lineup's ``today``, the moves' ``today``,
    ``il_today`` and ``start_active_today``), by trigger; with ``since``, only the runs from then
    (the pre-tip slates share the late trigger). A league opened with none is "no run logged";
    none anywhere is an alert."""
    if not leagues:
        return
    lines = []
    logged_any = False
    for league in leagues:
        parts = []
        for kind in kinds:
            path = f"/seasons/{league}/autopilot" + ("/moves" if kind == "moves" else "")
            code, body, _ = ctx.get(path, 60)
            if code != 200 or not isinstance(body, dict):
                parts.append(f"{kind} route {code}")
                continue
            runs = [
                r
                for r in body.get("today") or []
                if isinstance(r, dict)
                and r.get("trigger") == trigger
                and (since is None or _from(r.get("at"), since))
            ]
            outcomes = ", ".join(
                f"{r.get('outcome')} ({r.get('reason')})"
                if r.get("reason")
                else str(r.get("outcome"))
                for r in runs
            )
            parts.append(f"{kind}: {len(runs)} run(s)" + (f": {outcomes}" if outcomes else ""))
            waits = (ctx.notes.get("comeback_waits") or {}).get(league)
            if kind == "lineup" and waits:
                parts.append(waits)
            logged_any = logged_any or bool(runs)
            if kind == "moves":
                for extra in ("il_today", "start_active_today"):
                    rows = [r for r in body.get(extra) or [] if isinstance(r, dict)]
                    if rows:
                        parts.append(f"{extra}: " + ", ".join(str(r.get("outcome")) for r in rows))
        lines.append(f"{league}: " + "; ".join(parts))
    if not logged_any:
        ctx.report.failed("check", "no run logged in any league opened", lines=lines)
        ctx.report.alert(f"the {ctx.report.routine} pass opened pages but no run was logged")
    else:
        ctx.report.ok("check", f"{len(leagues)} leagues read", lines=lines)


# --------------------------------------------------------------------------- the six
def daily(ctx: Context, api: str) -> None:
    api_check(ctx, start=True)
    export_all(ctx, DAILY_WEEK_THIS_NOT_DUE, None)
    private_pages(ctx)
    lineup_pages(ctx)
    rows = seasons(ctx)
    pub = public_leagues(rows)
    refresh_all(ctx, pub, DAILY_RETRY_BEFORE)
    inputs_check(ctx)
    solve_all(ctx, all_leagues(rows))
    private_warn(ctx, hold=WARN_NOT_BEFORE)
    passes_from = ctx.now()
    sa = start_active_plan(ctx, "pickandroll-start-active-daily")
    opened = browser_pass(ctx, "start_active", sa)
    lineups = lineup_plan(ctx, pub, tomorrow=True, fragment="pickandroll-lineup")
    opened_lineups = browser_pass(ctx, "lineup", lineups)
    touched = sorted(set(opened) | set(opened_lineups))
    if touched:
        pass_check(ctx, touched, ["lineup", "moves"], "routine")
    # A comeback's drop (#360) or a live lineup step across the IL line (#415) changed the
    # roster after the solve: those leagues are solved again, and only those, before the queue
    # is built from the solve.
    resolve_comebacks(ctx, touched, passes_from)
    queue_build(ctx)
    # Last of the pages, so a Yahoo page that fails here holds back nothing (#535).
    trades(ctx, all_leagues(rows))
    post_digest(ctx, digest(ctx))


#: The comeback-only fragment a moves pass opens (#403): the extension's ``routine_moves`` trigger.
COMEBACK_FRAGMENT = "pickandroll-lineup-moves"


def comebacks(ctx: Context, plan: MovesPlan) -> bool:
    """Before a morning or late pass's claims (#403): in the leagues where a cleared player on IL
    or IL+ blocks every claim, the lineup executor's comeback alone (its drop, the move, Start
    Active) on the league's own team page. True when a page opened, so the pass asks for its due
    entries again. No evening chain: the drop's or the player's game has begun by then."""
    if not plan.cleared:
        ctx.report.skipped("comebacks", "no cleared player blocks a claim")
        return False
    openings = comeback_plan(ctx, plan.cleared, COMEBACK_FRAGMENT)
    idle = "; ".join(ctx.notes.get("comeback_skipped") or []) or "no comeback to set"
    return bool(browser_pass(ctx, "comebacks", openings, idle=idle))


def morning(ctx: Context, api: str) -> None:
    api_check(ctx)
    stop_check(ctx)
    pub = public_leagues(seasons(ctx))
    plan = moves_plan(ctx, pub, "pickandroll-moves", "pickandroll-il")
    if fresh_reads(ctx, plan):
        plan = moves_plan(ctx, pub, "pickandroll-moves", "pickandroll-il")
    if comebacks(ctx, plan):
        plan = moves_plan(ctx, pub, "pickandroll-moves", "pickandroll-il")
    _report_plan(ctx, plan)
    opened = browser_pass(ctx, "moves", plan.openings, ("moves", "routine", plan.entries))
    sa = start_active_plan(ctx, "pickandroll-start-active", only=opened)
    browser_pass(ctx, "start_active", sa)
    pass_check(ctx, opened, ["moves"], "routine")


def late(ctx: Context, api: str) -> None:
    api_check(ctx)
    stop_check(ctx)
    rows = seasons(ctx)
    pub = public_leagues(rows)
    pretip_on = _pretip_sets_lineups(ctx)
    if pretip_on:
        ctx.report.skipped("lineup", pretip_on)
        opened: list[str] = []
    else:
        lineups = lineup_plan(ctx, pub, tomorrow=False, fragment=LATE_LINEUP_FRAGMENT)
        opened = browser_pass(ctx, "lineup", lineups, ("lineup", "routine_late", None))
    plan = moves_plan(ctx, pub, "pickandroll-moves-late", "pickandroll-il-late")
    if fresh_reads(ctx, plan):
        plan = moves_plan(ctx, pub, "pickandroll-moves-late", "pickandroll-il-late")
    if comebacks(ctx, plan):
        plan = moves_plan(ctx, pub, "pickandroll-moves-late", "pickandroll-il-late")
    _report_plan(ctx, plan)
    opened_moves = browser_pass(
        ctx, "moves", plan.openings, ("moves", "routine_late", plan.entries)
    )
    sa = start_active_plan(ctx, "pickandroll-start-active-late", only=opened_moves)
    browser_pass(ctx, "start_active", sa)
    touched = [k for k in pub if k in opened or k in opened_moves]
    resolve(ctx, touched)
    pass_check(ctx, touched, ["lineup", "moves"], "routine_late")
    status_check(ctx, touched)
    trades(ctx, all_leagues(rows))


def evening_build(ctx: Context, api: str) -> None:
    api_check(ctx)
    stop_check(ctx)
    export_all(ctx, EVENING_WEEK_THIS_NOT_DUE, EVENING_EXPORTS_BY)
    if ctx.browser is not None:
        # The build opens no other page: a tip-off check may have the browser from here (#560).
        with contextlib.suppress(Exception):
            ctx.browser.close()
    pub = public_leagues(seasons(ctx))
    refresh_all(ctx, pub, EVENING_RETRY_BEFORE)
    solve_all(ctx, pub)
    queue_build(ctx)


def evening_pass(ctx: Context, api: str) -> None:
    api_check(ctx)
    stop_check(ctx)
    rows = seasons(ctx)
    pub = public_leagues(rows)
    # The IL moves my placed claims need before Yahoo's run (#364): before the cancels, so a move
    # that fails has its claim cancelled in this pass, not after the 4 am run.
    browser_pass(
        ctx,
        "placed_il",
        placed_il_plan(ctx, pub, "pickandroll-il-evening"),
        hard_stop=EVENING_HARD_STOP,
        idle="no placed claim needs an IL move",
    )
    # The pending claims judged again at 21:00 and cancelled (#345 PR 2): first, before the claims,
    # so the waiver run never processes one; the 05:00 daily never cancels.
    browser_pass(
        ctx,
        "cancel",
        cancel_plan(ctx),
        hard_stop=EVENING_HARD_STOP,
        idle=str(ctx.notes.get("cancel") or "no claim to cancel"),
    )
    plan = moves_plan(ctx, pub, "pickandroll-moves-evening", "pickandroll-il-evening")
    if fresh_reads(ctx, plan, EVENING_HARD_STOP):
        plan = moves_plan(ctx, pub, "pickandroll-moves-evening", "pickandroll-il-evening")
    _report_plan(ctx, plan)
    opened = browser_pass(
        ctx, "moves", plan.openings, ("moves", "routine_evening", plan.entries), EVENING_HARD_STOP
    )
    sa = start_active_plan(ctx, "pickandroll-start-active-evening", only=opened)
    browser_pass(ctx, "start_active", sa, hard_stop=EVENING_HARD_STOP)
    # The one read of a pending claim's page (#345 step 0): after the claims, clicking nothing.
    browser_pass(ctx, "claim_page", claim_page_plan(ctx), hard_stop=EVENING_HARD_STOP)
    pass_check(ctx, opened, ["moves"], "routine_evening")
    trades(ctx, all_leagues(rows), EVENING_HARD_STOP)
    if ctx.now().weekday() == 6:
        _sunday_adds(ctx)


def _pretip_sets_lineups(ctx: Context) -> str | None:
    """Why the late pass leaves today's lineups to the pre-tip pass (#355 PR 3, the user's Q2 =
    C), or None: only while ``pretip.enabled`` is on and today has a slate. A due route that
    does not answer, the pass off, no schedule copy or no game: the late pass sets them as ever."""
    try:
        code, body, _ = ctx.get("/autopilot/pretip/due", 60)
    except Unreachable:
        return None
    if code != 200 or not isinstance(body, dict):
        return None
    if not (body.get("knobs") or {}).get("enabled") or not body.get("slates"):
        return None
    # Each slate by its start, the tip beside it (#364): the start is when the pass runs.
    tips = ", ".join(
        f"{s.get('slate')} {str(s.get('start_at') or s.get('tip'))[11:16]}"
        + (f" for the {str(s.get('tip'))[11:16]} tip" if s.get("start_at") else "")
        for s in body["slates"]
        if isinstance(s, dict)
    )
    return f"the pre-tip pass sets today's lineups (pretip.enabled; slates {tips})"


def pretip(ctx: Context, api: str) -> None:
    """The private league's pre-tip pass (#355): when the due route names a slate, Basketball
    Monster's rest-of-season and this-week exports, the league's pages, its solve, and its
    suggestions pushed to the user's private channel; each attempt logged on the day file; then
    the public leagues' same-day lineups, the late pass's lineup step at the slate's time (PR 3).
    Not due: refused, no browser and no report. A lock skip, a failed solve or a failed push
    leaves the slate due for the next check; an attempt that solved and failed only its push is
    pushed again alone. A slate whose window passed without it done fails the check once, with
    an alert: the daily's lineups and suggestions stand. Suggestions only in the private league:
    nothing is clicked there but the safe lineup fixes, when the user turned them on (#565,
    :func:`private_fixes`), before the warning and the solve. Every check, due or not and under
    STOP too, sends the private league's warning when one is due (#565, :func:`private_warn`)."""
    api_check(ctx)
    if (ctx.data_dir / "autopilot" / "STOP").exists():
        private_fixes(ctx, run=False)  # a change made and not told of
        private_warn(ctx)  # STOP holds the clicks, never a warning (#565)
    stop_check(ctx)
    code, due, _ = ctx.get("/autopilot/pretip/due", 60)
    if code != 200 or not isinstance(due, dict):
        ctx.report.failed("pretip_due", f"the due route answered {code}")
        return
    if not due.get("due") or due.get("push_only"):
        private_fixes(ctx, run=False)
        private_warn(ctx)  # else once the slate's pages are read
    _pretip_missed(ctx, due.get("missed") or [])
    if not due.get("due") and ctx.report.find("pretip_missed") is not None:
        return
    if not due.get("due"):
        reason = f"not due: {due.get('reason') or 'nothing due'}"
        ctx.report.refused = reason
        raise Refused(reason)
    league, slate = str(due.get("league") or ""), str(due["slate"])
    if league != PRIVATE_LEAGUE:
        ctx.report.failed("pretip_due", f"the due names league {league}, not {PRIVATE_LEAGUE}")
        return
    started = ctx.now()
    ctx.report.ok(
        "pretip_due",
        f"{slate} slate, started {str(due.get('start_at') or due['tip'])[11:16]}"
        f" for the {str(due['tip'])[11:16]} tip"
        + (", the push alone (the solve is in)" if due.get("push_only") else ""),
        slate=slate,
        tip=due["tip"],
        push_only=bool(due.get("push_only")),
    )
    attempt: dict[str, Any] = {"slate": slate, "started_at": started.isoformat()}
    if due.get("push_only"):
        _pretip_push(ctx, league, due, attempt, {})
        return
    browser = ctx.browser
    if browser is not None and not ctx.dry_run and not browser.available():
        busy = getattr(browser, "busy", None)
        if busy:
            ctx.report.skipped("browser", f"{busy}: the {slate} slate stays due")
            private_warn(ctx)
            _pretip_log(ctx, {**attempt, "outcome": "skipped", "reason": busy})
            return
    try:
        export_all(ctx, DAILY_WEEK_THIS_NOT_DUE, None, kinds=PRETIP_KINDS)
        private_pages(ctx)
        lineup_pages(ctx)
        private_fixes(ctx)
    finally:
        private_warn(ctx)  # on the roster just read, or on the last one when that failed
    exports = ctx.report.find("exports")
    lines = dict((exports.data.get("lines") if exports else None) or {})
    pulls = {
        k: "pulled" if k in ctx.report.exports else lines.get(k, "not made") for k in PRETIP_KINDS
    }
    codes = solve_all(ctx, [league])
    if not ctx.dry_run:
        if codes.get(league) != 200:
            why = f"the solve answered {codes.get(league)}"
            _pretip_log(ctx, {**attempt, "outcome": "failed", "reason": why, "pulls": pulls})
        else:
            _pretip_push(ctx, league, due, {**attempt, "solved_at": ctx.now().isoformat()}, pulls)
    if due.get("lineups_done"):
        # Once per slate (#355 PR 3): a retry, after a failed solve or push, never runs them again.
        at = str(due.get("lineups_at") or "")[11:16]
        ctx.report.skipped("lineup", f"the {slate} slate's lineups ran at {at}: not again")
        return
    if _pretip_lineups(ctx, started, slate) and not ctx.dry_run:
        logged = ctx.notes.get("pretip_logged")
        if logged is not None:
            _pretip_log(ctx, {**logged, "lineups_at": ctx.now().isoformat()}, "lineups_logged")


def private_warn(ctx: Context, hold: str | None = None) -> None:
    """The private league's warning (#565): the obvious items that cost a game today, pushed at
    high priority, each at most twice a day; the API says which are due. The step names counts
    only, since a failed step's words reach the public ops issue. A push that fails is tried on
    the next check. ``hold`` (``HH:MM`` Central): a push made earlier is held by ntfy until then,
    so the 05:00 daily wakes nobody. The approvals come first (:func:`private_approvals`): a
    comeback asked for has its own push and is not warned of too."""
    private_approvals(ctx, hold)
    name = "warn"
    try:
        code, body, _ = ctx.get("/autopilot/private/warn", 120)
    except Unreachable as exc:
        code, body = str(exc)[:200], None
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed(name, f"the warnings route answered {code}: nothing pushed")
        return
    push, found = body.get("push"), body.get("items") or []
    if not push:
        ctx.report.skipped(
            name,
            f"{len(found)} obvious items open, none to push now"
            if body.get("on")
            else "the warnings are off (executor.json private.warn)",
        )
        return
    count = len(push["items"])
    if ctx.dry_run or not ctx.posting:
        why = "dry run" if ctx.dry_run else "posting off"
        ctx.report.skipped(name, f"{why}: {count} items not pushed")
        return
    now, at = ctx.now(), held_until(ctx, hold)
    if ctx.push is None:
        ok, detail = False, "no push channel in this run"
    else:
        ok, detail = ctx.push(str(push["title"]), str(push["markdown"]), high=True, at=at)
    run = {"at": now.isoformat(), "outcome": "pushed" if ok else "failed", "items": push["items"]}
    try:
        code, _, _ = ctx.post_json(
            "/autopilot/private/warn/runs", run if ok else {**run, "reason": detail[:600]}, 60
        )
    except Unreachable:
        code = 599
    if not ok:
        ctx.report.failed(name, f"{count} items not pushed: {detail}; the next check tries again")
    elif code != 200:
        ctx.report.failed(name, f"{count} items pushed, not logged ({code}): they may go again")
    else:
        held = f", held until {hold}" if at is not None else ""
        ctx.report.ok(name, f"{count} items {detail}{held}")


def fixes_mode(ctx: Context) -> str:
    """``private.lineup`` of the executor's file (#565): ``watch``, ``on``, else ``off``."""
    try:
        body = json.loads((ctx.data_dir / "autopilot" / "executor.json").read_text())
        word = body["private"]["lineup"]
    except (OSError, ValueError, KeyError, TypeError):
        return "off"
    return word if word in ("watch", "on") else "off"


def fixes_owed(ctx: Context) -> bool:
    """Whether a lineup fix of today may still owe its push: the API's day file has one handed out
    or made and not pushed. A run cut short after the click leaves one."""
    path = ctx.data_dir / "autopilot" / "fixes" / f"{ctx.now().date().isoformat()}.json"
    try:
        rows = json.loads(path.read_text())["fixes"]
        return any(
            r["mode"] == "on"
            and r["pushed_at"] is None
            and r["state"] in ("open", "set", "failed", "unread")
            for r in rows
        )
    except (OSError, ValueError, KeyError, TypeError):
        return False


def private_fixes(ctx: Context, run: bool = True) -> None:
    """The private league's safe lineup fixes (#565): the API names the next one, my team page is
    opened on its fragment, where the extension makes it (``watch``: logs it, clicking nothing),
    and the API reads from the log what became of it; then the next. Each change made is pushed.
    ``run`` false (STOP, or no slate due), or the switch off since: no page is opened, and there is
    a step only when a change may still owe its push. After a page or a settle that failed the
    owed ones are asked for once more, so a change made is told of in the same pass. The step has
    counts only: names never reach a report."""
    word = fixes_mode(ctx)
    run = run and word != "off"
    if not run and not fixes_owed(ctx):
        return
    name = "fixes"
    if ctx.dry_run or not ctx.posting:
        ctx.report.skipped(name, "dry run" if ctx.dry_run else "posting off")
        return
    states: list[str] = []
    bad: list[str] = []
    sent, reason = 0, None
    n = 0
    while True:
        run = run and n < FIX_RUNS
        route = "check" if run else "owed"
        try:
            code, body, _ = ctx.post_json(f"/autopilot/private/fixes/{route}", None, 180)
        except Unreachable as exc:
            code, body = str(exc)[:200], None
        if code != 200 or not isinstance(body, dict):
            bad.append(f"the fixes route answered {code}")
            break
        for p in body.get("push") or []:
            ok, detail = _fix_push(ctx, p)
            sent += ok
            if detail and detail not in bad:
                bad.append(detail)
        reason, x = body.get("reason"), body.get("run")
        if not run or not isinstance(x, dict):
            break
        n += 1
        rid, page = str(x.get("id")), str(x.get("page"))
        if not league_page_ok(PRIVATE_LEAGUE, page):
            bad.append("the page is not the private league's own: not opened")
            run = False
            continue
        openings = [Opening(PRIVATE_LEAGUE, "fix", page, FIX_WAIT_S)]
        if word == "on":
            # Today's page once more: the result as Yahoo shows it, for the next fix and the
            # warning. The extension's own reload, my plain team page, does not carry the day.
            again = page.split("#")[0]
            openings.append(Opening(PRIVATE_LEAGUE, "read", again, PAGE_WAIT_S))
        if not browser_pass(ctx, "fixed", openings):
            bad.append("the page did not open")
            run = False
            continue
        try:
            code, body, _ = ctx.post_json(f"/autopilot/private/fixes/{rid}/settle", None, 120)
        except Unreachable as exc:
            code, body = str(exc)[:200], None
        if code != 200 or not isinstance(body, dict):
            bad.append(f"the settle route answered {code}")
            run = False
            continue
        states.append(str(body.get("state")))
    counts = ", ".join(f"{states.count(s)} {s}" for s in dict.fromkeys(states))
    said = f"{word}: {counts or reason or 'nothing to fix'}; {sent} pushed"
    if bad:
        ctx.report.failed(name, f"{said}; {'; '.join(bad)[:300]}")
    else:
        ctx.report.ok(name, said)


def _fix_push(ctx: Context, p: Mapping[str, Any]) -> tuple[bool, str | None]:
    """One made fix's push, logged as sent: whether it went out, and what went wrong."""
    if ctx.push is None:
        return False, "no push channel in this run"
    ok, detail = ctx.push(str(p["title"]), str(p["markdown"]), high=True)
    if not ok:
        return False, detail
    try:
        code, _, _ = ctx.post_json(f"/autopilot/private/fixes/{p['id']}/pushed", None, 60)
    except Unreachable:
        code = 599
    return True, None if code == 200 else f"pushed, not logged ({code}): it may go again"


def held_until(ctx: Context, hold: str | None) -> datetime | None:
    """When ntfy may deliver a push made now: at ``hold`` (``HH:MM``), None when that has passed."""
    now = ctx.now()
    if hold is None or not before(now, hold):
        return None
    hour, minute = map(int, hold.split(":"))
    return now.replace(hour=hour, minute=minute, second=0, microsecond=0)


def approvals_on(ctx: Context) -> bool:
    """Whether the private league's approvals are on: only when the file says so (#565)."""
    try:
        body = json.loads((ctx.data_dir / "autopilot" / "executor.json").read_text())
        return body["private"]["approve"] == "on"
    except (OSError, ValueError, KeyError, TypeError):
        return False


def private_approvals(ctx: Context, hold: str | None = None) -> list[dict[str, Any]]:
    """The approvals' look (#565): what the API asks now, each push it names sent and logged, and
    the approved requests that wait for a run. Off, nothing is asked and the report has no step.
    The step has counts only: names and codes never reach a report."""
    if not approvals_on(ctx):
        return []
    name = "approvals"
    if ctx.dry_run or not ctx.posting:
        ctx.report.skipped(name, "dry run" if ctx.dry_run else "posting off")
        return []
    try:
        code, body, _ = ctx.post_json("/autopilot/private/approvals/check", None, 180)
    except Unreachable as exc:
        code, body = str(exc)[:200], None
    if code != 200 or not isinstance(body, dict):
        ctx.report.failed(name, f"the approvals route answered {code}: nothing asked or run")
        return []
    sent, bad = 0, []
    for p in body.get("push") or []:
        if ctx.push is None:
            ok, detail = False, "no push channel in this run"
        else:
            ok, detail = ctx.push(
                str(p["title"]),
                str(p["markdown"]),
                high=True,
                at=held_until(ctx, hold),
                page=APPROVE_PAGE,
            )
        if not ok:
            bad.append(detail)
            continue
        sent += 1
        try:
            code, _, _ = ctx.post_json(
                f"/autopilot/private/approvals/{p['id']}/pushed", {"stage": p["stage"]}, 60
            )
        except Unreachable:
            code = 599
        if code != 200:
            bad.append(f"pushed, not logged ({code}): it may go again")
    waiting = [x for x in body.get("run") or [] if isinstance(x, dict)]
    said = f"{sent} pushed, {len(waiting)} approved to run"
    if bad:
        ctx.report.failed(name, f"{said}; {'; '.join(bad)[:300]}")
    else:
        ctx.report.ok(name, said)
    return waiting


def approve(ctx: Context, api: str) -> None:
    """An approved request's run (#565): the timer starts it each minute while one waits. My team
    page is opened on the request's own fragment, where the extension makes the drop, the move and
    the start the API still serves; then the API reads from the logs what became of it, and the
    result is pushed. Nothing approved, or STOP: refused, no browser and no report. A browser
    another run holds leaves the request for the next minute. An API that does not answer is
    alerted once and then every half hour, not every minute (:func:`_approve_quiet`)."""
    if not approvals_on(ctx):
        ctx.report.refused = "the approvals are off"
        raise Refused(ctx.report.refused)
    if (ctx.data_dir / "autopilot" / "STOP").exists():
        ctx.report.refused = "STOP is on: the request waits until its end"
        raise Refused(ctx.report.refused)
    try:
        api_check(ctx)
    except Abort:
        _approve_quiet(ctx)
        raise
    waiting = private_approvals(ctx)
    if not waiting:
        found = ctx.report.find("approvals")
        if found is None or found.status != "failed":
            ctx.report.refused = "no approved request waits"
            raise Refused(ctx.report.refused)
        _approve_quiet(ctx)
        return
    browser = ctx.browser
    if browser is not None and not browser.available():
        busy = getattr(browser, "busy", None)
        if busy:
            ctx.report.skipped("approved", f"{busy}: the request waits for the next minute")
            return
    for x in waiting:
        rid, page = str(x.get("id")), str(x.get("page"))
        if not league_page_ok(PRIVATE_LEAGUE, page):
            ctx.report.failed("approved", "the page is not the private league's own: not opened")
            continue
        opening = Opening(PRIVATE_LEAGUE, "approved", page, APPROVE_WAIT_S)
        browser_pass(ctx, "approved", [opening])
        # Settled whether or not the page opened: a run that could not is counted, so a request
        # that never gets through ends with a push that says so.
        try:
            code, body, _ = ctx.post_json(f"/autopilot/private/approvals/{rid}/settle", None, 120)
        except Unreachable as exc:
            code, body = str(exc)[:200], None
        if code != 200 or not isinstance(body, dict):
            ctx.report.failed("settle", f"the settle route answered {code}")
        else:
            ctx.report.ok("settle", f"the request is {body.get('state')}")
    private_approvals(ctx)


def _approve_quiet(ctx: Context) -> None:
    """A failure that comes back every minute: refused, so not alerted again, while the last one
    alerted is younger than :data:`APPROVE_QUIET`; else noted, and the run fails as any other."""
    path, now = ctx.data_dir / "routine" / "approve_failed", ctx.now()
    try:
        last = datetime.fromisoformat(path.read_text().strip())
    except (OSError, ValueError):
        last = None
    if last is not None and now - last < APPROVE_QUIET:
        ctx.report.refused = "still failing: alerted already"
        raise Refused(ctx.report.refused)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(now.isoformat())


def _pretip_missed(ctx: Context, missed: Sequence[Mapping[str, Any]]) -> None:
    """Each slate whose window passed without it done (PR 3): a failed step and an alert, and the
    slate logged missed so the next check says nothing more of it."""
    for m in missed:
        slate = str(m.get("slate"))
        line = (
            f"the {slate} slate (tip {str(m.get('tip'))[11:16]}) passed without its solve and push"
            f" ({m.get('attempts', 0)} attempts): today's lineups are the daily's, its suggestions"
            " the 05:00 ones"
        )
        ctx.report.failed("pretip_missed", line, slate=slate)
        alert_once(ctx, f"the pre-tip pass missed a slate: {line}")
        _pretip_log(
            ctx,
            {"slate": slate, "started_at": ctx.now().isoformat(), "outcome": "missed"},
        )


def _pretip_lineups(ctx: Context, since: datetime, slate: str) -> bool:
    """The public leagues' same-day lineups inside the slate (#355 PR 3): the late pass's lineup
    step as it was (its pages, fragment, trigger and record, the extension's steps, which leave
    out a group whose tip-off passed as a skip with its reason), then the re-solve and the light
    of the leagues opened. The fragment names the slate (#560): both slates share the late pass's
    trigger, and the extension sets a league's lineup once a trigger, slate and day. The daily's
    set for the day stays the baseline. True when the step
    ran: a page opened, or none was due; False when the browser never opened one."""
    pub = public_leagues(seasons(ctx))
    fragment = f"{LATE_LINEUP_FRAGMENT}@{slate}"
    lineups = lineup_plan(ctx, pub, tomorrow=False, fragment=fragment)
    opened = browser_pass(ctx, "lineup", lineups, ("lineup", "routine_late", None))
    resolve(ctx, opened)
    pass_check(ctx, opened, ["lineup"], "routine_late", since=since)
    status_check(ctx, opened)
    return not lineups or bool(opened)


def _pull_line(pulls: Mapping[str, str]) -> str:
    """This pass's own pulls in words: the inputs' line has the times of the files in force."""
    if not pulls:
        return ""
    words = {"ros": "projections", "week_this": "this week"}
    parts = [
        f"{words.get(k, k)} {v}"
        if v == "pulled"
        else f"{words.get(k, k)} not pulled ({v}): the last copy stands"
        for k, v in pulls.items()
    ]
    return "This pass: " + "; ".join(parts) + ".\n"


def _pretip_push(
    ctx: Context,
    league: str,
    due: Mapping[str, Any],
    attempt: dict[str, Any],
    pulls: Mapping[str, str],
) -> None:
    """The suggestions pushed (or, for a late slate whose set is the first's, not needed), and the
    attempt logged with what completed."""
    slate = str(due["slate"])
    code, body, _ = ctx.get(f"/seasons/{league}/pretip", SOLVE_TIMEOUT_S)
    if code != 200 or not isinstance(body, dict):
        why = f"the pre-tip route answered {code}"
        ctx.report.failed("push", why)
        _pretip_log(ctx, {**attempt, "outcome": "failed", "reason": why, "pulls": dict(pulls)})
        return
    if not attempt.get("solved_at"):
        attempt = {**attempt, "solved_at": ctx.now().isoformat()}
    moves = [{"add": m["add"], "drop": m.get("drop")} for m in body.get("moves") or []]
    attempt = {**attempt, "moves": moves, "pulls": dict(pulls)}
    first = due.get("first_moves")
    # An obvious item still open is said again before the late slate (#565).
    if slate == "late" and first is not None and _same(moves, first) and not body.get("obvious"):
        ctx.report.ok("push", "the late slate's set is the first's: nothing pushed")
        _pretip_log(ctx, {**attempt, "outcome": "done", "unchanged": True})
        return
    if ctx.dry_run or not ctx.posting:
        why = "dry run" if ctx.dry_run else "posting off"
        ctx.report.skipped("push", f"{why}: nothing pushed; the slate stays due")
        _pretip_log(ctx, {**attempt, "outcome": "skipped", "reason": why})
        return
    if ctx.push is None:
        ctx.report.failed("push", "no push channel in this run: the slate stays due")
        _pretip_log(ctx, {**attempt, "outcome": "failed", "reason": "no push channel"})
        return
    title = f"pickandroll {league} pre-tip, {slate} slate (tip {str(due['tip'])[11:16]})"
    ok, detail = ctx.push(title, str(body.get("markdown") or "") + _pull_line(pulls))
    if not ok:
        ctx.report.failed("push", f"{detail}; the slate stays due")
        _pretip_log(ctx, {**attempt, "outcome": "failed", "reason": detail})
        return
    ctx.report.ok("push", f"{len(moves)} suggestions pushed: {detail}", moves=moves)
    _pretip_log(ctx, {**attempt, "outcome": "done", "pushed_at": ctx.now().isoformat()})


def _same(a: Sequence[Mapping[str, Any]], b: Sequence[Mapping[str, Any]]) -> bool:
    """The same set of moves, in any order."""

    def key(ms: Sequence[Mapping[str, Any]]) -> list[tuple[int, int]]:
        return sorted((int(m["add"]), -1 if m.get("drop") is None else int(m["drop"])) for m in ms)

    return key(a) == key(b)


def _pretip_log(ctx: Context, attempt: Mapping[str, Any], name: str = "day_file") -> None:
    """The attempt on the day file (``POST /autopilot/pretip/runs``), kept in the notes for the
    lineup step to log again; never in a dry run."""
    if ctx.dry_run:
        return
    code, body, _ = ctx.post_json("/autopilot/pretip/runs", dict(attempt), 60)
    if code != 200:
        ctx.report.failed(name, f"the attempt was not logged: {code} {str(body)[:200]}")
        return
    ctx.notes["pretip_logged"] = dict(attempt)
    slate = (body.get("slates") or {}).get(attempt["slate"]) or {}
    if name != "day_file":
        ctx.report.ok(name, f"{attempt['slate']} slate's lineups logged")
        return
    done = bool(slate.get("done"))
    ctx.report.ok(
        "day_file", f"{attempt['slate']} slate {'done' if done else 'still due'}", done=done
    )


# --------------------------------------------------------------------------- the tip-off check
def tipcheck(ctx: Context, api: str) -> None:
    """The status check before a tip-off (#560): when the due route names one, Yahoo's player pool
    read once; the private league's news pushed first, its pickup with it when that answers
    within a minute, else as a second message at the end; then the team page of each public
    league whose lineup the news changes, for the lineup executor. Not due: refused, no browser and no report. ``watch`` reads and logs, and
    opens and pushes nothing. What did not complete is left for the next check in the window; a
    window that passed without a completed check is one failed step and one alert. No add, no
    drop, no export and no solve; in the private league nothing is clicked."""
    api_check(ctx)
    stop_check(ctx)
    code, due, _ = ctx.get("/autopilot/tipcheck/due", 60)
    if code != 200 or not isinstance(due, dict):
        ctx.report.failed("tip_due", f"the due route answered {code}")
        return
    _tip_missed(ctx, due)
    if not due.get("due"):
        if ctx.report.find("tip_missed") is not None:
            return
        reason = f"not due: {due.get('reason') or 'nothing due'}"
        ctx.report.refused = reason
        raise Refused(reason)
    started = ctx.now()
    tips = [str(t) for t in due["tips"]]
    watch = due.get("mode") != "on"
    times = ", ".join(t[11:16] for t in tips)
    ctx.report.ok("tip_due", f"the {times} tip" + (", watching only" if watch else ""), tips=tips)
    if ctx.dry_run:
        ctx.report.skipped("tip_read", "dry run: the player pool would be read")
        return
    run = {"tips": tips, "started_at": started.isoformat(), "mode": "watch" if watch else "on"}
    code, read, _ = ctx.post_json("/autopilot/tipcheck/read", {}, 180)
    if code != 200 or not isinstance(read, dict):
        why = f"the read answered {code}: {str(read)[:200]}"
        ctx.report.skipped("tip_read", f"{why}; the next check tries again")
        _tip_log(ctx, {**run, "outcome": "failed", "reason": why})
        return
    errors = {str(k): str(v) for k, v in (read.get("errors") or {}).items()}
    rows = [r for r in read.get("leagues") or [] if isinstance(r, dict)]
    private = read.get("private")
    _tip_read(ctx, read, rows, errors)
    run |= {"read_at": read.get("at")}
    if watch:
        _tip_log(ctx, {**run, "outcome": "done"})
        return
    failed = [f"{k}: {v}" for k, v in errors.items()]
    if private and private.get("news"):
        text, owed = str(private["markdown"]), bool(private.get("pickup"))
        pickup = _tip_pickup(ctx, str(private["league"])) if owed else None
        if pickup is not None:
            text, owed = f"{text}\n{pickup[1]}", False
        elif owed:
            text += "A pickup, if one clears the checks, follows in a second message.\n"
        why = _tip_push(ctx, "push", str(private["title"]), text)
        if why:
            failed.append(why)
        else:
            # Logged at once, so a run that ends here never sends the same news again.
            private = {**private, "pickup": owed}
            _tip_log(ctx, {**run, "outcome": "told", "told": private["news"], "pickup_owed": owed})
    opened, retry, again = _tip_lineups(ctx, rows, started)
    retry += [k for k in errors if k != str(due.get("league"))]
    if private and private.get("pickup") and not (private.get("news") and failed):
        pickup = _tip_pickup(ctx, str(private["league"]), SOLVE_TIMEOUT_S)
        why = "no pickup answered" if pickup is None else _tip_push(ctx, "pickup", *pickup)
        if why:
            failed.append(why)
        else:
            run |= {"pickup_owed": False}
    failed += [f"{k}: its lineup is not set" for k in retry]
    _tip_log(
        ctx,
        {
            **run,
            "outcome": "failed" if failed else "again" if again else "done",
            "reason": "; ".join(failed)[:600] or None,
            "opened": opened,
            "retry": sorted({*retry, *again}),
        },
    )


def _tip_missed(ctx: Context, due: Mapping[str, Any]) -> None:
    """The tip-offs whose window passed without a completed check: said once, together."""
    missed = [str(m["tip"]) for m in due.get("missed") or []]
    if not missed:
        return
    times = ", ".join(t[11:16] for t in missed)
    tries = sum(int(m.get("attempts") or 0) for m in due["missed"])
    line = (
        f"no status check completed before the {times} tip ({tries} attempts):"
        " the lineups are the last pass's"
    )
    ctx.report.failed("tip_missed", line, tips=missed)
    alert_once(ctx, line)
    mode = "on" if due.get("mode") == "on" else "watch"
    now = ctx.now().isoformat()
    _tip_log(ctx, {"tips": missed, "started_at": now, "outcome": "missed", "mode": mode})


def _tip_read(
    ctx: Context,
    read: Mapping[str, Any],
    rows: Sequence[Mapping[str, Any]],
    errors: Mapping[str, str],
) -> None:
    """What the check found, one line a league, and the names of the pool's new fields."""

    def words(changes: Sequence[Mapping[str, Any]]) -> str:
        return ", ".join(f"{c['name']} {'out' if c['out'] else 'cleared'}" for c in changes)

    lines = [
        f"{r['league']}: {words(r['changes']) or 'looked at again'}; "
        + ("its page is to be opened" if r["open"] else str(r["reason"]))
        for r in rows
    ]
    private = read.get("private") or {}
    if private.get("news"):
        lines.append(f"{private['league']}: news to push: {private['title']}")
    lines += [f"{k}: {v}" for k, v in errors.items()]
    detail = f"{read.get('players')} players read, {len(rows)} public leagues with a change"
    ctx.report.ok("tip_read", detail, lines=lines, at=read.get("at"))
    if read.get("fields_new"):
        names = ", ".join(read["fields_new"])
        ctx.report.ok("tip_fields", f"fields of the pool never seen before: {names}")


def _tip_push(ctx: Context, name: str, title: str, text: str) -> str | None:
    """A message to the user's private channel; why it did not go, None when it did."""
    if not ctx.posting:
        why = "posting off"
    elif ctx.push is None:
        why = "no push channel in this run"
    else:
        ok, detail = ctx.push(title, text)
        if ok:
            ctx.report.ok(name, f"pushed: {detail}")
            return None
        why = detail
    ctx.report.skipped(name, f"{why}: nothing pushed; the next check tries again")
    return f"{name}: {why}"


def _tip_pickup(ctx: Context, league: str, timeout: float = 60.0) -> tuple[str, str] | None:
    """The private league's pickup, title and text; None when the route did not answer in time."""
    try:
        code, body, _ = ctx.get(f"/seasons/{league}/tipcheck/pickup", timeout)
    except Unreachable as exc:
        code, body = str(exc)[:200], None
    if code != 200 or not isinstance(body, dict):
        ctx.report.skipped("pickup", f"the pickup route answered {code}")
        return None
    ctx.report.ok("pickup", f"answered in {body.get('seconds')} s: {body.get('reason') or 'one'}")
    return str(body["title"]), str(body["markdown"])


def _tip_stop(when: datetime) -> str | None:
    """Until when a check started at ``when`` may open pages; None when it may open none."""
    for start, end in TIPCHECK_QUIET:
        if not before(when, start) and before(when, end):
            return None
    last = f"{when + TIPCHECK_PAGES:%H:%M}"
    return min([last, *(start for start, _ in TIPCHECK_QUIET if before(when, start))])


def _tip_lineups(
    ctx: Context, rows: Sequence[Mapping[str, Any]], started: datetime
) -> tuple[list[str], list[str], list[str]]:
    """The team page of each league to open, for the extension's lineup executor under its own
    guards; the leagues opened, those not settled, and those to look at once more since a player
    came off the IL and may start now."""
    due = [r for r in rows if r["open"] and league_page_ok(str(r["league"]), r["page"])]
    bad = [str(r["league"]) for r in rows if r["open"] and r not in due]
    leagues = [str(r["league"]) for r in due]
    if not due:
        return [], bad, []
    stop = _tip_stop(ctx.now())
    if stop is None:
        ctx.report.skipped("lineup", "an evening routine has the browser: the next check tries")
        return [], bad + leagues, []
    browser = ctx.browser
    if browser is not None and not browser.available() and getattr(browser, "busy", None):
        ctx.report.skipped("lineup", f"{browser.busy}: the next check tries again")
        return [], bad + leagues, []
    # The attempt's time in the fragment: the extension sets a league once a trigger, slate and
    # day, so a second try is a slate of its own.
    fragment = f"{TIPCHECK_FRAGMENT}@{started:%H%M}"
    pages = [
        Opening(str(r["league"]), "lineup", f"{r['page']}#{fragment}", LINEUP_WAIT_S) for r in due
    ]
    opened = browser_pass(ctx, "lineup", pages, ("lineup", "routine_tip", None), stop)
    settled, lines = [], []
    for league in opened:
        code, body, _ = ctx.get(f"/seasons/{league}/autopilot", 60)
        runs = [
            r
            for r in (body.get("today") or [] if code == 200 and isinstance(body, dict) else [])
            if r.get("trigger") == "routine_tip" and _from(r.get("at"), started)
        ]
        outcomes = [str(r.get("outcome")) for r in runs]
        lines.append(f"{league}: {', '.join(outcomes) or 'no run logged'}")
        if TIPCHECK_SETTLED.intersection(outcomes):
            settled.append(league)
    if lines:
        ctx.report.ok("check", f"{len(settled)} of {len(due)} leagues settled", lines=lines)
    back = [str(r["league"]) for r in due if r["returns"] and str(r["league"]) in settled]
    return opened, bad + [k for k in leagues if k not in settled], back


def _tip_log(ctx: Context, run: Mapping[str, Any]) -> None:
    """The check on the day file (``POST /autopilot/tipcheck/runs``)."""
    if ctx.dry_run:
        return
    code, body, _ = ctx.post_json("/autopilot/tipcheck/runs", dict(run), 60)
    if code != 200:
        ctx.report.failed("day_file", f"the check was not logged: {code} {str(body)[:200]}")
    elif run["outcome"] not in ("told", "missed"):
        ctx.report.ok("day_file", f"the check is logged {run['outcome']}")


def monday(ctx: Context, api: str) -> None:
    api_check(ctx, start=True)
    lines = record_all(ctx, api)
    monday_pages(ctx, api, lines)
    record_retry(ctx, api, lines)
    scorecard(ctx)
    monday_step(ctx, api)
    pub = public_leagues(seasons(ctx))
    solve_all(ctx, pub)
    queue_build(ctx)


def signin(ctx: Context, api: str) -> None:
    """The sign-in check (the 04:50 timer of the operations PR): the browser up with the
    extension's worker, then each site's state in the profile. A site signed out is a failed
    step and an alert; the routines still run their API steps that day. No API needed."""
    if ctx.dry_run or ctx.browser is None:
        ctx.report.skipped("browser", "dry run: nothing launched" if ctx.dry_run else NO_BROWSER)
        return
    browser = ctx.browser
    if not browser.available():
        ctx.report.failed("browser", f"unavailable ({browser.reason})")
        alert_once(ctx, f"the browser could not start at the signin routine: {browser.reason}")
        return
    ctx.report.ok("browser", "launched, the extension's worker up")
    for site in ("bbm", "yahoo"):
        check = browser.sign_check(site)
        if check.state == SIGNED_IN:
            ctx.report.ok(site, "signed in", signin=check.record())
        elif check.state == NOT_LOADED:
            # A page that did not load is not a sign-out (#364): never the user's step.
            ctx.report.failed(site, not_loaded(site, check), signin=check.record())
            alert_once(
                ctx,
                f"the {site} sign-in check page did not load at the signin routine: not a sign-out",
            )
        else:
            ctx.report.failed(
                site,
                f"signed out ({check.reason}): the profile needs the user's sign-in (docs/OPS.md)",
                signin=check.record(),
            )
            alert_once(ctx, f"the browser profile is signed out of {site}")


def _report_plan(ctx: Context, plan: MovesPlan) -> None:
    reasons = "; ".join(f"{k}: {v}" for k, v in sorted(plan.reasons.items()))
    detail = f"{len(plan.entries)} entries due in {len(plan.leagues)} leagues"
    if reasons:
        detail += f"; skipped: {reasons}"
    ctx.report.ok(
        "due", detail[:600], entries=plan.entries, leagues=plan.leagues, reasons=plan.reasons
    )


def _sunday_adds(ctx: Context) -> None:
    """The Sunday report: each league's adds left in the new week (the queue payload's
    ``adds_left`` weeks starting Monday)."""
    code, body, _ = ctx.get("/autopilot/queue", 60)
    if code != 200 or not isinstance(body, dict):
        ctx.report.skipped("sunday", f"queue route answered {code}")
        return
    lines = []
    for row in body.get("leagues") or []:
        if not isinstance(row, dict):
            continue
        weeks = [w for w in row.get("adds_left") or [] if isinstance(w, dict)]
        nxt = next(
            (
                w
                for w in weeks
                if _weekday(w.get("start")) == MONDAY
                and str(w.get("start")) > str(ctx.now().date())
            ),
            None,
        )
        if nxt:
            lines.append(
                f"{row.get('league')}: {nxt.get('adds')} adds in the week of {nxt.get('start')}"
            )
    ctx.report.ok("sunday", f"{len(lines)} leagues' new-week adds read", lines=lines)


def _weekday(day: Any) -> int | None:
    try:
        return datetime.fromisoformat(str(day)).weekday()
    except ValueError:
        return None


ROUTINES: dict[str, Callable[[Context, str], None]] = {
    "daily": daily,
    "morning": morning,
    "late": late,
    "evening-build": evening_build,
    "evening-pass": evening_pass,
    "monday": monday,
    "signin": signin,
    "pretip": pretip,
    "tipcheck": tipcheck,
    "approve": approve,
}


def run(name: str, ctx: Context, api: str, force: bool = False) -> Report:
    """Run routine ``name``; the report is always finished, whatever ended the run."""
    report = ctx.report
    try:
        check_window(ctx, name, force)
        report.start_live()  # past the window: a refused run writes nothing
        ROUTINES[name](ctx, api)
    except Refused:
        pass
    except Stopped:
        pass
    except Abort as exc:
        if not report.steps or report.steps[-1].status != "failed":
            report.failed("abort", str(exc)[:300])
    finally:
        report.finished = ctx.now()
        if ctx.browser is not None:
            with contextlib.suppress(Exception):  # closing is best effort
                ctx.browser.close()
    return report
