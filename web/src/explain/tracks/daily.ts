// The daily automation track (#286): eleven steps on the hour line, Central time. The whole day
// first under one sweeping clock, then the day one gate at a time: the sign-in check, the daily
// chain, the watchdog and its host, the private league's warnings (#565), the execute time and
// one entry's day, the morning pass, the late pass, the pre-tip pass (#355), the evening build and
// the evening pass with its hard stop.
import type { Track } from "../types";

export const daily: Track = {
  id: "daily",
  title: "Daily play",
  short: "Daily",
  lede: "Central time. The armed public leagues run from a VM; the pinned private league (31822) gets suggestions only.",
  labels: ["The day", "Sign-in", "Daily", "Watchdog", "Warnings", "Execute", "Morning pass", "Late pass", "Pre-tip", "Evening build", "Evening pass"],
  hours: [null, 4.83, 5, 6.75, 7, 9, 9.25, 15, 17, 21, 22.67],
  steps: [
    {
      id: "the-day",
      title: "The day's gates, under a sweeping clock",
      kicker: "00:00",
      figure: "day-line",
      wide: true,
      bullets: [
        {
          text: "Before the steps, the whole day at once: every action on its own lane",
          sub: [
            "lit while its window or its gate allows it, hatched while it may not, amber once it ran",
            "the clock sweeps; what lies ahead is dimmed",
          ],
        },
        {
          text: "Switch the day to watch the gates move",
          sub: [
            "Sunday: the 22:30 [execute-time|execute time] holds the day's claims for the evening pass",
            "Monday: the recorder's window opens at 06:00",
            "a draft room live on the API: the deploy is refused all day; the routines run as ever",
          ],
        },
        { text: "The steps that follow take the day one gate at a time; the pre-tip pass is shown on, though off by default" },
      ],
      source: ["routine/routines.py · the windows and the hard stop", "season/autopilot.py · executes_at, due", "ops/vm/update.sh · the deploy's guard", "docs/AUTOPILOT.md"],
      example: {
        title: "A weekday as the logs saw it",
        lead: [{ text: "The armed public leagues and the pinned private league (31822); the counts are made up", sub: ["the pre-tip pass on, for an 18:00 first tip-off"] }],
        table: {
          head: ["Time", "routine", "what it did"],
          rows: [
            ["04:50", "sign-in", "both sites signed in"],
            ["05:00–05:26", "daily", "exports, refresh, solve, lineups; four entries queued"],
            ["06:45", "watchdog", "marker, API and copy stamp all fresh"],
            ["09:15", "morning pass", "three claims placed, one page skipped"],
            ["15:00", "late pass", "one claim and one IL move; today's lineups left to the pre-tip pass"],
            ["17:00", "pre-tip pass", "the private league solved again and pushed; then today's public lineups"],
            ["21:00–21:12", "evening build", "solved again; two new entries queued, placed claims judged again"],
            ["22:40", "evening pass", "two claims placed, done by 22:47"],
          ],
        },
        read: [{ text: "Every line is one routine's run log; each league's clicks are in its own day log" }],
      },
    },
    {
      id: "signin",
      title: "Check both sign-ins before the day starts",
      kicker: "04:50 · the sign-in check",
      figure: "signin-check",
      bullets: [
        {
          text: "Ten minutes before the daily, the headed browser opens one page on each site",
          sub: [
            "Yahoo: the private league's page, its My Team link waited for up to 15 s; never a Sign in link",
            "the projection source: its front page's Logout link",
            "a page that did not load is tried three times, 15 s and 45 s apart: an outage, not a sign-out",
          ],
        },
        {
          text: "A site signed out: a failed step and an alert naming the one command the user runs on the Mac",
          sub: [
            "each later browser step checks again: that site's steps fail, the other site's still run",
            "the day's API steps still run",
          ],
        },
        { text: "No session ever handles a credential: the sign-in is the user's own" },
      ],
      source: ["routine/routines.py · signin", "routine/chromium.py · the check pages", "docs/OPS.md §3 · the sign-in check"],
      example: {
        title: "A morning with the projection source signed out",
        lead: [{ text: "The headed browser opens both sites' own pages at 04:50" }],
        table: {
          head: ["Time", "check", "result"],
          rows: [
            ["04:50", "Yahoo: the league page's My Team link", "found: signed in"],
            ["04:50", "projections: the front page's Logout link", "missing: a failed step"],
            ["04:51", "the alert", "names the one command the user runs on the Mac"],
            ["05:00", "the daily", "the exports fail; the Yahoo pages and the API steps run"],
          ],
        },
        read: [
          { text: "The user signs in through that command; no session types a password" },
          { text: "Had the page not loaded in three tries, the alert would say: not a sign-out" },
        ],
      },
    },
    {
      id: "daily",
      title: "Build the day: export, refresh, solve, queue",
      kicker: "05:00 · the daily chain",
      figure: "daily-flow",
      bullets: [
        {
          text: "Window 05:00 to 06:20; a timer that fires late (a reboot, a busy box) is refused",
          sub: ["each step's line goes to the run's log, eight of them to the marker; a failed step alerts"],
        },
        {
          text: "The chain, in order",
          sub: [
            "the exports through the signed-in browser; the private league's pages opened read-only",
            "every public league refreshed from Yahoo, paced, with a retry pass before 05:45",
            "then [return-date|return dates], box scores and the [schedule-check|schedule check]: one stale fails the step, nothing stops",
            "the moves solve per league, 90 s each, a decision-log entry; the private [warning]; Start Active",
            "lineups for today and tomorrow, a cleared IL player's comeback with its drop first",
            "a league whose roster changed is solved again; then the [queue], my trade offers and the digest",
          ],
        },
        {
          text: "Mondays: a 06:00 recorder follows the daily",
          sub: [
            "last week recorded, the scorecard, the hill-climb's verdict and at most one change",
            "then every public league re-solved and the week's first queue under the new setting",
          ],
        },
      ],
      source: ["routine/routines.py · daily, monday, WINDOWS", "routine/report.py · the run log, the marker", "docs/AUTOPILOT.md · the inputs check, the weekly loop", "docs/ADD_DROP.md · the schedule check"],
      example: {
        title: "One day's run log, a line per step",
        lead: [{ text: "The window is 05:00 to 06:20; the times here are made up" }],
        table: {
          head: ["Step", "at", "result"],
          rows: [
            ["exports", "05:00", "ok"],
            ["private league's pages", "05:03", "ok, read-only"],
            ["public refresh", "05:04", "ok; one league retried at 05:31"],
            ["inputs", "05:35", "ok: none stale; the schedule check changed one day's teams"],
            ["moves solve", "05:36", "ok; a decision-log entry per league; Start Active where due"],
            ["lineups", "05:43", "today and tomorrow set; one comeback, its drop first"],
            ["re-solve", "05:46", "the comeback's league, on its new roster"],
            ["queue", "05:48", "four entries"],
            ["trade offers", "05:49", "every categories league read; one offer to me, judged"],
            ["digest", "05:52", "posted"],
          ],
        },
        read: [
          { text: "A failed line posts an alert; the watchdog reads the marker's eight steps at 06:45" },
          { text: "A stale input fails its line, once a day; the steps after it run on the copies there are" },
        ],
      },
    },
    {
      id: "watchdog",
      title: "The watchdog, and the host it watches",
      kicker: "06:45 · the watchdog and the host",
      figure: "host-watchdog",
      bullets: [
        {
          text: "The routines run on the VM as user timers that keep their Central times",
          sub: [
            "the browser is headed on a virtual display, with the extension and the user's own sign-in",
            "the API is a local service that restarts itself; the dashboard on the private network only",
          ],
        },
        {
          text: "One browser profile: a run waits up to 20 minutes for it, then fails with an alert",
          sub: ["the pre-tip pass waits a quarter hour, then stays due; the evening pass never past its stop"],
        },
        {
          text: "The watchdog checks three things at 06:45",
          sub: [
            "today's daily marker present, with no failed step",
            "the API answering",
            "the Mac's copy stamp under 72 hours old: the data folder copied at 03:30, never a delete",
          ],
        },
        { text: "Anything else posts an alert and a line on the ops issue" },
        {
          text: "A deploy is update.sh's guarded pull: refused while a routine runs or fires within 10 minutes",
          sub: ["refused too under a live draft room; asked again just before it restarts the API"],
        },
      ],
      source: ["ops/vm · the timers, watchdog.sh, update.sh", "routine/routines.py · the lock waits", "docs/OPS.md"],
      example: {
        title: "06:45 on a good morning and on a bad one",
        lead: [{ text: "Three checks, read at 06:45 Central" }],
        table: {
          head: ["Check", "a good morning", "a bad morning"],
          rows: [
            ["today's marker", "eight steps, none failed", "the refresh failed"],
            ["the API", "answers", "answers"],
            ["the copy stamp", "03:31 today", "03:30 four days ago"],
            ["the verdict", "silent", "an alert, and a line on the ops issue"],
          ],
        },
        read: [{ text: "A stamp over 72 hours old means the nightly copies to the Mac have stopped" }],
      },
    },
    {
      id: "warn",
      title: "The private league's warnings: what to fix first",
      kicker: "07:00 · then every five minutes to 20:55",
      figure: "warnings",
      bullets: [
        {
          text: "The pinned private league (31822): the fixes seen at a glance, as [do-first|Do first]; on unless turned off",
          sub: ["from the Lineup view, worst first; warnings only, nothing is clicked"],
        },
        {
          text: "On the list, each with the fix to make",
          sub: [
            "a player healthy again still on the IL: their next game and the model's drop",
            "a starter out or with no game, while a bench player with a game can take the spot",
            "an empty starting spot the bench can fill; an active player who fits an open IL slot",
          ],
        },
        {
          text: "Never on it: a healthy starter with a game benched, a sit the lineup chose, a game begun",
          sub: ["nor a player with no game left this week; one activated by hand is not asked for again"],
        },
        {
          text: "One costing a game today: a high-priority [warning]",
          sub: [
            "a lineup item; a cleared player only when healthy, their game not begun, and not the model's drop",
            "pushed when first seen, once more in the hour before its tip-off; never a third time that day",
            "the daily's held to 07:00; then each pre-tip check sends it, the pass on or off, under STOP too",
          ],
        },
      ],
      source: ["api/season_obvious.py · the list, the warning, due", "routine/routines.py · private_warn", "docs/AUTOPILOT.md §3 · the private league's obvious list"],
      example: {
        title: "A player healthy again left on the IL, with an 18:00 tip-off",
        lead: [{ text: "Player C is cleared but still sits on the IL; the roster is full", sub: ["the pre-tip pass on; the times are made up"] }],
        table: {
          head: ["Time", "who", "what happened"],
          rows: [
            ["05:40", "the daily", "Player C healthy, still on the IL, a game at 18:00: a warning, held to 07:00"],
            ["07:00", "the user's phone", "Player C is still on the IL, game at 18:00: activate them, drop Player F"],
            ["09:00 to 16:55", "each check", "already warned: nothing pushed"],
            ["17:00", "a check, the last hour", "the second warning, and the last today"],
            ["17:00", "the pre-tip push", "opens with Do first; its moves count Player C back, Player F dropped"],
            ["18:00", "the tip-off", "Player C's game begun: no more warnings today"],
          ],
        },
        read: [{ text: "Had Player C been Questionable, they would be listed under Do first with no push of their own" }],
      },
    },
    {
      id: "execute",
      title: "The veto window closes at the execute time",
      kicker: "09:00 · the execute time",
      figure: "entry-day",
      bullets: [
        {
          text: "A build reads, never solves",
          sub: [
            "each armed league's last moves entry of the day, the protected players, the breakout flags",
            "every available player's status and clear date, my budget, my recent drops, the adds left",
          ],
        },
        {
          text: "An entry executes at the later of two times",
          formula: "executes-at",
          sub: [
            "an hour after it was queued: the [veto-window|veto window]",
            "the day's [execute-time|execute time]: 07:00 Central by default; the user's own is 09:00",
            "a week plan's step also waits for each earlier step it cannot stand without",
          ],
        },
        {
          text: "Until then the user can [strike] the entry, or its bid alone, from the Queue screen",
          sub: ["a struck bid stands as a $0 claim; a struck entry makes no claim and stays struck by id"],
        },
        { text: "The pinned private league (31822): suggestions to make by hand, once they pass the queue's checks" },
        { text: "Press play, or strike the entry, and watch each gate open or close as the clock passes it" },
      ],
      source: ["season/autopilot.py · executes_at, due, effective_bid", "docs/AUTOPILOT.md · the queue"],
      example: {
        title: "Three entries on one morning, execute time 09:00",
        lead: [
          {
            text: "An entry executes at the later of an hour after queueing and the day's execute time",
            sub: ["A to F are players: add A, drop B is one entry"],
          },
        ],
        table: {
          head: ["Entry", "queued", "an hour on", "executes at", "taken by"],
          rows: [
            ["add A, drop B", "05:40", "06:40", "09:00", "the 09:15 pass"],
            ["add C, drop D", "08:30", "09:30", "09:30", "the 15:00 late pass"],
            ["add E, drop F", "05:40", "06:40", "struck at 07:30", "nobody: no claim"],
          ],
        },
        read: [{ text: "At 09:15 the second entry is not due yet; the late pass finds it due" }],
      },
    },
    {
      id: "morning",
      title: "The morning pass: open the page, check it, then act",
      kicker: "09:15 · the morning pass",
      figure: "executor-modes",
      bullets: [
        { text: "Window 07:45 to 14:30; the timer at 09:15, after the user's execute time" },
        {
          text: "First my team page in each league with something due, read fresh: the claims are judged on it",
          sub: ["a cleared player still on IL blocks claims: their comeback runs first where lineups are live"],
        },
        {
          text: "Then each due entry's page, IL moves before add pages; the extension re-reads each one",
          sub: [
            "the page check: add available, drop on the roster and not protected, under the cap, not struck",
            "[dry-run|dry run]: logs what it would claim; live: places the claim at the queued bid",
            "a page that does not match is logged and skipped, never forced; each entry's submit clicked once",
          ],
        },
        {
          text: "The mode is per league, set by the user's click: off, dry run, live",
          sub: [
            "live is refused until the [live-guard|live guard] passes, and read again on every live run",
            "a STOP file halts every executor at once; the private league is always off and refuses the switch",
          ],
        },
        { text: "Every click goes to the league's day log with the page before and after; then Start Active where opened" },
      ],
      source: ["routine/routines.py · morning", "docs/AUTOPILOT.md · the modes, the live guard, STOP, the page check"],
      example: {
        title: "The page check on one entry",
        lead: [{ text: "Add Player A, drop Player B, bid $6, in a league set to live" }],
        table: {
          head: ["Check", "the page and the log say", "passes"],
          rows: [
            ["the mode", "live, the live guard passed", "yes"],
            ["my team page", "read fresh at 09:15: no cleared player on IL", "yes"],
            ["not struck", "no strike since 05:40", "yes"],
            ["Player A available", "the claim form for this league and team", "yes"],
            ["Player B droppable", "on my roster, not protected", "yes"],
            ["no claim pending", "none on Player A", "yes"],
            ["adds left", "2 of 4 used this week", "yes"],
          ],
        },
        read: [
          { text: "Live places the claim at $6; a dry run logs that same claim and submits nothing" },
          { text: "One mismatch and the entry is logged and skipped, never forced" },
        ],
      },
    },
    {
      id: "late",
      title: "The late pass: lineups before the first tip-off",
      kicker: "15:00 · the late pass",
      figure: "late-pass",
      bullets: [
        {
          text: "Window 15:00 to 20:30; in order",
          sub: [
            "today's lineups, unless the pre-tip pass is on",
            "fresh team-page reads, comebacks, the claims due",
            "IL moves: an eligible player out to an open IL slot; a cleared one back, their drop first if full",
            "Start Active after any roster change; leagues opened solved again; last, my trade offers",
          ],
        },
        {
          text: "Start Active Players, Yahoo's baseline: live if either switch is",
          sub: [
            "pressed at the week's start, after a roster change or a later day's lineup",
            "never while a player sat today has yet to tip off; never after an add, a claim until the run",
          ],
        },
        {
          text: "A crowded day's starters: the set with the most expected categories won this week",
          sub: [
            "every legal set is scored; a smaller one sits a player only for 0.05 more, to guard a close % or TO",
            "a one-win league on matchup odds; later weeks and an unread matchup by value",
            "a near-tie keeps Yahoo's starters, never re-set",
          ],
        },
        { text: "A player whose game has begun is never touched, nor a held slot" },
      ],
      source: ["routine/routines.py · late", "season/lineup.py · SIT_MARGIN", "docs/AUTOPILOT.md · the steps, the live run, §2 the reasons (lineup_set)"],
      example: {
        title: "15:00 in one league",
        lead: [{ text: "One armed public league, the pre-tip pass off; the players and times are made up" }],
        table: {
          head: ["Job", "what it did"],
          rows: [
            ["lineups", "today's starters set before the 18:00 tip-off; Player C, out, to the bench"],
            ["fresh read", "my team page read at 15:02: no cleared player on IL"],
            ["moves", "the entry queued at 08:30, due since 09:30: claimed at $2"],
            ["IL", "Player D, out and listed eligible, to the open IL slot"],
            ["Start Active Players", "pressed after the roster change"],
            ["solve", "the league solved again on its new roster"],
            ["trade offers", "a new offer to me read and judged; the verdict sent to the user's phone"],
          ],
        },
        read: [
          { text: "A player whose game has begun keeps their slot: their group is skipped whole" },
          { text: "With the pre-tip pass on, the lineups wait for it, an hour before the tip-off" },
        ],
      },
    },
    {
      id: "pretip",
      title: "The pre-tip pass: solve again just before the tip-off",
      kicker: "17:00 · the pre-tip pass",
      figure: "pre-tip",
      bullets: [
        {
          text: "Off until the user turns it on; a check every five minutes from 09:00 asks if a slate is due",
          sub: ["while it is on, the late pass leaves today's lineups to it", "on or off, each check also sends a [warning] that is due"],
        },
        {
          text: "A slate is due from an hour before its tip-off until 15 minutes before",
          sub: [
            "the first tip-off's slate; a late slate when a tip-off is 150 minutes or more after the first",
            "no pass starts after 20:40, so each is over before the 21:00 build",
          ],
        },
        {
          text: "Due: the private league's exports, pages and solve; its suggestions pushed to the user privately",
          sub: ["the push opens with [do-first|Do first]; nothing is clicked in the private league"],
        },
        {
          text: "Then the public leagues' lineups for today, once a slate",
          sub: [
            "a lock, a failed solve or a failed push leaves the slate due for the next check",
            "a slate never done in its window is missed: an alert, and the daily's lineups stand",
          ],
        },
      ],
      source: ["routine/routines.py · pretip, WINDOWS", "api/season_pretip.py · the slates, the knobs", "docs/AUTOPILOT.md §3 · the pre-tip pass"],
      example: {
        title: "A day with two slates, the pass on",
        lead: [{ text: "Tip-offs at 18:00 and 21:00; a check every five minutes", sub: ["the times of each run are made up"] }],
        table: {
          head: ["Time", "the check", "what it did"],
          rows: [
            ["09:00 to 16:55", "not due", "refused: no slate within the hour"],
            ["15:00", "the late pass", "claims and IL; today's lineups left to the pre-tip pass"],
            ["17:00", "the 18:00 slate due", "exports, the private league solved, its suggestions pushed"],
            ["17:08", "the same run", "the public leagues' lineups for today, once"],
            ["20:00", "the 21:00 slate due", "a late slate: solved and pushed again, its lineups once"],
            ["20:45", "past the late slate's window", "nothing more today"],
          ],
        },
        read: [{ text: "Had the 18:00 slate failed every check to 17:45, it would be missed: an alert, the daily's lineups" }],
      },
    },
    {
      id: "build",
      title: "Build again on the day's information",
      kicker: "21:00 · the evening build",
      figure: "evening-build",
      bullets: [
        {
          text: "Window 21:00 to 21:30: the morning's chain without the lineups",
          sub: ["fresh exports by 21:15, every public league re-read from Yahoo and re-solved, the queue rebuilt"],
        },
        {
          text: "A rebuild keeps struck and executed entries by id, so a morning veto holds",
          sub: ["an entry the evening's solve no longer recommends is parked as superseded, never deleted"],
        },
        {
          text: "Each placed claim is judged again on the evening's solve",
          sub: ["a cancel verdict is carried out by the 22:40 pass; in a dry-run league it reads cancel by hand"],
        },
      ],
      source: ["routine/routines.py · evening_build", "season/autopilot.py · merge, SUPERSEDED", "docs/AUTOPILOT.md · the re-judge"],
      example: {
        title: "The morning's queue and the evening's rebuild",
        lead: [{ text: "The 21:00 build reads Yahoo again and solves again; the queue is rebuilt, not replaced" }],
        table: {
          head: ["Entry", "by evening", "after the rebuild"],
          rows: [
            ["add A, drop B", "claimed at 09:15", "kept: executed"],
            ["add C, drop D", "struck by the user", "kept: struck"],
            ["add E, drop F", "queued, not yet due", "parked: superseded"],
            ["add G, drop H", "—", "new: queued at 21:08"],
          ],
        },
        read: [
          { text: "A veto holds overnight: the rebuild keeps struck and executed entries by id" },
          { text: "The claim on A is judged again: kept, or cancelled by the 22:40 pass" },
        ],
      },
    },
    {
      id: "pass",
      title: "The evening pass, and the day is done",
      kicker: "22:40 · the evening pass",
      figure: "evening-pass",
      bullets: [
        {
          text: "In order: the IL moves my placed claims need, then the cancels the build judged",
          sub: ["an IL move that fails makes its claim's cancel due at once, in the same pass"],
        },
        {
          text: "Then my team pages read fresh, the remaining claims, Start Active, one read of a pending claim's page",
          sub: [
            "no comeback this late: the drop's or the player's game has begun",
            "last, my trade offers: read in every categories league, and each one to me judged",
          ],
        },
        {
          text: "A hard stop at 22:58: from then it opens nothing; the queue's day ends at 23:00",
          sub: ["a run past the stop ends where it is"],
        },
        {
          text: "Sunday: an execute time of its own, 22:30, so Sunday's claims wait for the evening pass",
          sub: ["a Sunday claim clears on Monday, against the new week; then the adds-left report for the new week"],
        },
        { text: "At 03:30 the VM's data folder is copied to the Mac; the day begins again at 04:50" },
      ],
      source: ["routine/routines.py · evening_pass, EVENING_HARD_STOP", "season/autopilot.py · day_time", "docs/AUTOPILOT.md · the cancels, the Sunday turn"],
      example: {
        title: "A weekday evening and a Sunday evening",
        lead: [{ text: "Sunday's entries wait for 22:30, so their claims clear on Monday, in the new week" }],
        table: {
          head: ["Day", "execute time", "the 22:40 pass", "from 22:58"],
          rows: [
            ["weekday", "09:00, the user's own", "IL moves, cancels, then what is still due", "opens nothing"],
            ["Sunday", "22:30", "claims the day's entries", "opens nothing"],
          ],
        },
        read: [{ text: "A pass still running at 22:58 ends where it is: the queue's day ends at 23:00" }],
      },
    },
  ],
};
