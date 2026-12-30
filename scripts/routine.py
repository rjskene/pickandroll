"""The routines, from the terminal or a timer (#225, docs/AUTOPILOT.md §3):

    python scripts/routine.py daily                # 05:00: refresh, solve, queue, digest on #99
    python scripts/routine.py morning              # 09:15: the due entries' pages (the extension acts)
    python scripts/routine.py late                 # 15:00: lineups late, moves late, re-solve
    python scripts/routine.py evening-build        # 21:00: refresh, re-solve, rebuild the queue
    python scripts/routine.py evening-pass         # 22:40: the evening's pages, hard stop 22:58
    python scripts/routine.py monday               # Mon 06:00: record, scorecard, hill-climb, queue
    python scripts/routine.py signin               # the browser up, both sites' sign-in state
    python scripts/routine.py pretip               # every 5 min: the private league's pre-tip pass when due
    python scripts/routine.py tipcheck             # every 5 min: my players' statuses before a tip-off, when due
    python scripts/routine.py approve              # every minute while one waits: an approved request's run
    python scripts/routine.py daily --dry-run      # the plan from the live API; opens nothing
    python scripts/routine.py daily --force        # outside the window (a test, a re-run)
    python scripts/routine.py daily --no-browser   # the API steps only (the Mac, side by side)
    python scripts/routine.py daily --skip-solve 31822   # that league's solve left out

The API is ``PICKANDROLL_API`` (http://127.0.0.1:8000). ``--no-post`` keeps the GitHub comments
off (the soak); ``--no-marker`` keeps the daily from writing data/routine/daily.json; ``--json``
prints the report as JSON after the summary. ``--skip-solve LEAGUE`` (repeatable) leaves that
league's solve out and says so: the private league's search outruns the daily's window on a
slow host, and a solve the client gives up on keeps computing in the API. Every run writes
data/routine/runs/<day>-<name>.json unless it was a dry run. While it runs past its window check,
it keeps data/routine/live/<name>.json (FLOOR, #459): rewritten after each step, removed however
the run ends, none on a dry run; a write that fails is logged on stderr and the run goes on.

The browser (``routine/chromium.py``) is Playwright's Chromium with the extension from
``PICKANDROLL_EXTENSION`` (the checkout's ``extension/``) and the profile at
``PICKANDROLL_PROFILE`` (``data/routine/profile``, signed in once by the user); it is launched
by the first step that opens a page and its downloads land in ``data/routine/downloads``, where
the importers read them (``PICKANDROLL_DOWNLOADS``). Headed: it needs a display (Xvfb).

On the Mac, before the cut-over, run with ``--dry-run``, ``--no-marker`` or ``--no-browser``
only: a real daily would overwrite the Desktop task's data/routine/daily.json (the status light
turns amber) and the browser profile is the host's own. The droplet's data copy is its own;
every routine may run there in full (docs/OPS.md).

Exit codes: 0 every step ok or skipped by its rule; 1 a step failed; 2 the API is unreachable;
3 outside the routine's window (nothing ran); 4 STOP is set (nothing ran).
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from pickandroll.routine import CENTRAL, Context, Report, Unreachable, http, now, run
from pickandroll.routine.push import ntfy_pusher
from pickandroll.routine.report import Live, live_path, marker, write_json
from pickandroll.routine.routines import ROUTINES, TIPCHECK_LIMIT_S, lock_wait_s
from pickandroll.routine.steps import gh_comment, script_runner

API = os.environ.get("PICKANDROLL_API", "http://127.0.0.1:8000").rstrip("/")
DATA = Path(os.environ.get("PICKANDROLL_DATA", ROOT / "data"))
OK, FAILED, UNREACHABLE, REFUSED, STOPPED = 0, 1, 2, 3, 4


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("routine", choices=sorted(ROUTINES))
    p.add_argument("--api", default=API)
    p.add_argument(
        "--data", type=Path, default=DATA, help="the API's data folder (the marker, STOP)"
    )
    p.add_argument(
        "--dry-run", action="store_true", help="reads only; the plan from the live answers"
    )
    p.add_argument("--no-post", action="store_true", help="no GitHub comments")
    p.add_argument(
        "--no-marker", action="store_true", help="the daily writes no data/routine/daily.json"
    )
    p.add_argument("--force", action="store_true", help="run outside the routine's window")
    p.add_argument(
        "--no-browser",
        action="store_true",
        help="skip the browser steps (no profile, nothing opened)",
    )
    p.add_argument(
        "--skip-solve",
        action="append",
        default=[],
        metavar="LEAGUE",
        help="leave this league's solve out, reported as such (repeatable)",
    )
    p.add_argument("--json", action="store_true", help="print the report as JSON too")
    p.add_argument("--now", help="pretend it is this time (ISO, Central if naive); for tests")
    args = p.parse_args(argv)

    if args.now:
        fixed = datetime.fromisoformat(args.now)
        fixed = fixed.replace(tzinfo=CENTRAL) if fixed.tzinfo is None else fixed.astimezone(CENTRAL)
        started = time.monotonic()
        clock = lambda: fixed.fromtimestamp(fixed.timestamp() + time.monotonic() - started, CENTRAL)
    else:
        clock = now

    if args.routine == "tipcheck":
        # A check that hangs is ended by the system and gives the browser back (#560).
        signal.alarm(TIPCHECK_LIMIT_S)
    report = Report(args.routine, clock(), clock=clock)
    if not args.dry_run:
        # The live progress file (FLOOR, #459), as a dry run writes no run log, none for it.
        report.live = Live(live_path(args.data, args.routine))
    try:
        return _run(args, report, clock)
    finally:
        # Removed on every path: done, failed, refused, unreachable, stopped or an exception.
        if report.live is not None:
            report.live.remove()


def _run(args: argparse.Namespace, report: Report, clock) -> int:
    """The run itself, its report written as today; the progress file is the caller's."""
    downloads = args.data / "routine" / "downloads"
    browser = None
    if not args.no_browser:
        from pickandroll.routine.chromium import ChromiumBrowser

        browser = ChromiumBrowser(
            profile=Path(os.environ.get("PICKANDROLL_PROFILE", args.data / "routine" / "profile")),
            extension=Path(os.environ.get("PICKANDROLL_EXTENSION", ROOT / "extension")),
            downloads=downloads,
            # One run at a time on the profile (#355): the lock beside it, this run's wait.
            lock=args.data / "routine" / "browser.lock",
            holder=f"the {args.routine} routine",
            lock_wait_s=lock_wait_s(args.routine, clock()),
        )
    ctx = Context(
        call=http(args.api),
        now=clock,
        sleep=time.sleep,
        report=report,
        data_dir=args.data,
        run_script=script_runner(ROOT, sys.executable, {"PICKANDROLL_DOWNLOADS": str(downloads)}),
        post=gh_comment,
        browser=browser,
        dry_run=args.dry_run,
        posting=not args.no_post,
        skip_solve=frozenset(args.skip_solve),
        # The user's private push (#355): the topic file in the user's own config, never here.
        push=ntfy_pusher(
            Path(os.environ.get("PICKANDROLL_CONF", Path.home() / ".config" / "pickandroll"))
        ),
    )
    try:
        run(args.routine, ctx, args.api, force=args.force)
    except Unreachable as exc:
        report.failed("api", f"unreachable: {exc}")
        report.finished = clock()
        print(report.summary())
        return UNREACHABLE

    payload = report.to_dict()
    loaded = list(getattr(browser, "opened", []) or [])
    if loaded:
        payload["opened"] = loaded  # every page the browser loaded, the check pages included
    print(report.summary())
    if loaded:
        print(
            f"- pages loaded: {len(loaded)} ({loaded[0]}"
            + (f" .. {loaded[-1]}" if len(loaded) > 1 else "")
            + ")"
        )
    if args.json:
        print(json.dumps(payload, indent=1))
    if report.refused:
        return REFUSED  # nothing ran, nothing written
    if report.unreachable:
        return UNREACHABLE  # likewise: a run log of a silent API would hide the real one
    if not args.dry_run:
        day = report.started.date().isoformat()
        write_json(args.data / "routine" / "runs" / f"{day}-{args.routine}.json", payload)
        if args.routine == "daily" and not args.no_marker:
            write_json(args.data / "routine" / "daily.json", marker(report))
    if report.stopped:
        return STOPPED
    return FAILED if report.any_failed else OK


if __name__ == "__main__":
    sys.exit(main())
