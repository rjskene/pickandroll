# AUTOPILOT: the prize leagues run themselves, with a Monday scorecard and a weekly hill-climb

Tracker: #127. Filed 2026-10-22 from the user's ask, in their words: "for the public prize leagues my
goal is to run them completely autonomously, or at least as close to autonomous as possible. and we
set a hill climbing process where compare actual performance in the prior week and YTD versus
project at the various times we made waiver moves. then analyze for strategies to improve,
implement early Monday morning, then repeat the next week."

The private league is different, in the user's words: "my private league we utilize the
improvements but all moves need to be made manually by me. so you make the suggestions. i
ultimately decide and manually make the inputs." Since 2026-12-30 (#565) the user may let the
obvious moves there be approved from the phone, and the safe lineup changes be made for them.
Nothing else clicks in that league, and both are off until the user turns them on (section 3).

## 1. What runs where

| league | the engine | who acts |
|---|---|---|
| a public prize league the user has armed | every view, the daily moves solve, the lineup, the scorecard | the extension, in the routine host's browser (the user's own Chrome before the VM move, #225), inside the guardrails below |
| a public league the user has not armed | the same | nobody; the dashboard shows the recommendations |
| the private league | the same | the user, by hand, from the Waivers, Strategy and Lineup views and the daily digest; with `private.approve` on, the extension makes a comeback the user approved; with `private.lineup` on, it makes the safe lineup fixes; nothing else (#565, section 3) |

Arming is per league and is the user's own click on the dashboard, recorded in
`data/leagues/<id>/armed.json` as the draft's arming was (#67). The user armed every public
league in advance (2026-10-22), so a public league counts as armed unless the user disarms it on
the dashboard; the private league cannot be armed. A disarmed league is never touched. A file `data/autopilot/STOP` stops every executor at once; a session that sees it does
nothing and says so.

Every public league folder today (twelve) has the same waiver rules, read from Yahoo's public
settings: continuous waivers, a two-day waiver period, FAAB, four adds a week, the trade deadline
2027-03-04. The rules are read, never assumed, since a league can differ.

### Watching it run: the floor (#457)

The in-season page opens on the floor, a drawing of the routines at work over the week. The
flip icon or `f` switches to the leagues list. A phone shows the list only. The floor reads only;
the one thing it can change is the execute time, through the same control the landing has.

| on the floor | what it shows | where it comes from |
|---|---|---|
| the week strip | each day's runs as pips; the claims landed, held, failed or skipped | `GET /routine/runs?days=7`, and each day's `GET /autopilot/queue?date=` |
| the "now" panel and the agent at work | the run under way, its steps and the step in progress | `GET /routine/live` (the progress file `data/routine/live/<routine>.json`, rewritten after each step and removed when the run ends); the timers are in `web/src/floor/model.ts` |
| the day's gates (#472) | under the stage, one lane per agent from 04:30 to midnight Central: each routine's steps as bars (done, failed red, nothing to do grey), a run in flight pulsing, a gate still to come hollow, one 20 minutes late with no report amber and "not run", the watchdog a plain tick (it writes no report), the pre-tip check by its slates (one that would start past `latest_start` grey, not run by design), and the execute times on the Mover's lane with their counts | the run reports and their `pretip` block (each slate's start, tip-off and attempts, from `data/routine/pretip/<date>.json` and the day's tip-offs), `GET /routine/live`, the queue's `executes_at`; each routine's steps in `ROUTINE_AGENTS` (`web/src/floor/model.ts`) |
| the engine's lamps | outlined once a league is read, tinted once it is solved, filled while it solves | the run's steps and their per-league lines |
| the belt and the Solver's two signs | each held entry in the bay of the rule that held it; the keep rule and the season guard on the Solver | the queue's entries and reasons; each rule's knob from the queue's `settings.rules` |
| the execute-time gate | the time it opens and the entries waiting at it | the queue's `settings.in_force` and `executes_at` |
| the Mover's trips and the docks | a claim under way rides out to its league's dock; the result flies back | the queue's `active` pass while it runs, else `last_pass`; each entry's outcome |
| the ledger | the seven latest results and holds | the entries' outcomes, and their solve times (the decision stamp) |
| the Sources room | the Scout at Basketball Monster, ESPN or Yahoo | the run's export, refresh and read steps |

An entry stands on the floor from its own solve: its queue time when queued, else its decision
stamp, else the day's first build.

The gates follow the day picked on the week strip: today live, a past day its done and missed
gates, a future day its gates still to come (a day of the Demo moves the bent clock there instead).

The floor polls every three seconds while a run or a pass is in flight, once a minute at rest, and
never while the page is hidden.

The Live chip turns on the **Demo**: a sample week on a bent clock that skips the idle hours. Its
leagues, players and numbers are made up (`web/src/floor/sample.ts`).

Each name and stage title on the floor opens its term in Explain's glossary, and each stage's
number opens its step.

## 2. The rule change, and the guardrails that come with it

The standing rule that nothing clicks Add, Drop or Trade in Yahoo is lifted for Add, Drop and the
lineup, in an armed public league only (user, 2026-10-22). Trades stay suggestions everywhere.
The executor is the extension's content script on the league's own pages, the way the armed draft
clicked Draft, with the user's session and nothing typed by any Claude session. Yahoo's terms
frown on automated account actions; the user authorizes this per league, as they did the draft.

Guardrails, all of them required before the first real click:

- **A dry-run week first.** The executor logs what it would have clicked, with the page it saw,
  for a full week on the armed leagues before it clicks anything, and the log is reviewed.
- **The veto window.** The day's recommended moves are queued at a fixed time and executed an
  hour later unless the user strikes one from the dashboard (user, 2026-10-22). The queue shows
  each move with its projected gain, its FAAB bid and the lineup it implies. A lineup change
  needs no window: it is reversible until tip-off.
- **Caps.** The league's own add limit; at most two executed moves per league per day unless the
  user raises it; a move whose projected gain is below the week's noise floor (set in phase 2 from
  the scorecard) is not executed, only shown.
- **The keep rule** (section 4): the executor never drops a protected player.
- **Idempotence.** Before any click the executor re-reads the page: the player must still be
  available, the drop still on the roster, the add count still under the limit, the queue entry
  not struck. A page that does not match is logged and skipped, never forced.
- **The log.** Every click, the page state before and after, and the outcome go to
  `data/leagues/<id>/autopilot/<date>.json`; the daily digest's summary line counts them.
- **Never the private league, never a trade, never a sign-in.**

The lineup executor (#170, ruled on the issue 2026-10-23) is the first to run under these. Its API
side (PR 1) is in `api/season_autopilot.py`; the click is the extension's, on the team page:

- **The mode.** `armed.json`'s `lineups` key, `off`, `dry_run` or `live`, with when and by whom
  it was set (`PUT /leagues/{league}/lineups`, the Lineup view's switch). An armed public league
  starts in `dry_run`; the private league is always `off` and refuses the switch. Disarming the
  draft keeps the mode, and an `armed.json` holding only the mode reads as not armed.
- **The live guard.** `live` is refused until the league's log holds dry-run lineup runs on seven
  distinct days, on two of them a run whose steps all passed every check of the page, and STOP is
  absent. The review on #127 and the user's own click are the other two gates; no code sets it.
  The seven and the two are defaults: `data/autopilot/executor.json`'s
  `lineup_live_after: {dry_run_days, checked_days}`, read at request time, sets either (a whole
  number of at least 0, the master's on the user's word), beside the moves executor's
  `live_after`. In a live league the steps carry the guard again on every request (`live`), and
  the log checks it on every live run: where it fails, the page runs dry and says why
  ("live refused: …"). Live itself is PR 3 (ext 0.11.0, below).
- **STOP.** The file `data/autopilot/STOP` stops every executor: the steps answer `stop: true`
  with none, the log takes only a run that says it stopped, the view and the digest say so.
  Nothing in the code writes it; the user creates or removes it by hand.
- **The steps.** `GET /seasons/{league}/lineup/steps?date=` turns Yahoo's lineup as read into the
  recommended one for the day, from the Lineup view's own day (nothing is solved again): a list
  of single moves, each legal on its own, in groups that share no player and no slot. A group
  touching a player whose game has begun (the tip from the schedule copy) is dropped whole into
  `skipped`; the rest are ordered by the earliest tip. Held slots are never touched.
- **The statuses it judges on (#560).** A run opens my team's page dated the day it sets. That
  page is kept as the day's lineup, not as the roster, so its statuses are laid over the roster's
  when it was read later (`season_lineup.page_statuses`, `on_page`). Any dated page from today on
  counts, the newest first: each shows the status of the moment it is read.
  - A starter newly out gives the slot to a bench player who plays that day; a player cleared
    since the roster read starts when the recommendation prefers them.
  - A player cleared on the IL with an active spot open is activated. On a full roster they
    wait for the next roster read: no drop, and the lineup does not count on them.
  - A weekly export's game count gives way for a player who went out, or was cleared, since.
  - For the Lineup view, the steps and the digest's lineup lines alone. The moves, the queue and a
    comeback that needs a drop read the roster's own statuses, as before.
  - **An IL move since the roster read (#563).** A player that page shows in a held slot while the
    roster still has them active starts on no day, whatever their status, until the roster is read
    again. One it shows active while the roster has them on the IL keeps the roster's status, so an
    activation already made is not asked for again. No add, drop or activation comes of either.
- **When it runs.** On the daily routine's fragment `#pickandroll-lineup` or the side panel's
  button, never on a page load of its own (`trigger`: `routine`, `routine_late`, `panel`), or on a tip-off check's (`routine_tip`, #560).
- **The page check (PR 2, extension 0.6.0).** A run posts the team page, then takes the steps only
  when they were built from that post (`read.at` is the post's time) and the page's lineup is the
  one they read (`yahoo`). The page must be my team's own editable lineup form for the steps' day.
  Each step is checked on the form: the player in the step's slot with a select (a hidden field is
  a locked player), the target among his options, the player swapped back able to take the step's
  slot, or the target open (`slots`). A group with a failing step is skipped whole. The run logs
  the form's action and field names (never a value, never the crumb's), each moved player's
  control and the select values it would set; it sets nothing. The settings page's "Lineup
  executor in this browser" is the browser's own brake beside STOP.
- **The live run (PR 3, ext 0.11.0; the user's go 2026-10-31).** In a live league whose guard
  holds, the same page check runs, and then the steps are set with Yahoo's swap labels, the way
  the IL move does (#214): per step a click on the player's slot label (Yahoo marks the rows he
  may go to, `tr.swaptarget`), then a click on the target row's label (the player swapped back,
  or an empty row of the slot), which saves at once ("All changes saved"). Nothing else is
  clicked: no select is set, no hidden field touched, the form is never submitted, Start Active
  Players is never pressed, nothing is fetched from Yahoo. In order:
  - The day's tip-offs must be read (`tips`); the league's Start Active press of the day, when
    one is due and live (#215), must be logged before the page's read, else the run is skipped
    ("the lineup waits for its press"; a press after the read: "the next pass reads it again").
    `after_start_active` says whether the day's press came first.
  - The run is put on record in the browser before the page is touched: one live run per league
    per pass, never a second. A pass is the date the run happens (Eastern, as the API's today),
    its trigger and the lineup day it sets (#317): a daily's two lineup days both run, and
    tomorrow's daily runs on the day this one set as its look-ahead. The API has no rule of its
    own here; this guard in the extension's worker is the only one. A run that clicked nothing
    gives the record back, so it does not count. A run whose log never came is logged by the next
    visit as clicked, its answer not read.
  - The units go in order: first each `returns` player, a held player whose status cleared and
    whose comeback has an open active spot (the lineup's `cleared` alerts with no drop, today's
    page only), to an empty bench row; one whose comeback needs a drop runs as a comeback of its
    own (below) or, outside a live moves league, stays the user's (`skipped`, "needs a drop"), as
    does a return with no empty bench row on the page. Then the steps' groups. Before every unit, the first included, STOP, the browser's brake and the live
    guard are read again from the API: no click rests on the steps the visit started from.
  - Before each unit every step of it passes `checkSteps` on the lineup as the swap labels show it
    now (a swap saves through Yahoo's script, so the labels, not the form's selects, are the page's
    state); a unit that fails a check is skipped whole and the run goes on. Before each click the
    step is checked again, and no swap may be open on the page. Yahoo keeps the saved row marked
    open (`swapactive`) for a while past its notice, so an open swap is waited out first, up to
    3 s, and again after each save; one still open then skips the unit, or fails the step after
    a click in its group ("a swap is open on the page (still after 3 s)"), nothing more clicked
    (0.11.1, #288).
  - A step's save is a notice that came or changed after its click: an earlier step's "All
    changes saved", still showing, is not it. When none comes, the step is set only once its
    players landed and no error came in the whole save window, and its reason says so ("the save
    notice did not change; no error in 10 s"; 0.11.1, #288).
  - A step whose target does not show within 5 s, or whose first click Yahoo answers with an
    alert, is cancelled with a click on the player's own label (Yahoo leaves the swap, nothing
    saved). A step that fails after a click (an error notice, no save read within 10 s, the
    players not landed) stops the run: the rest is skipped.
  - The run's outcome is `set` (something set; the reason names any unit skipped), `failed` (a
    step failed after a click; how many units were set first), `stopped` (STOP, the brake or the
    mode between units), `skipped` (nothing clicked) or `nothing_to_do`. Each step has its
    outcome, its kind (`swap` or `return`) and Yahoo's words; the run has the lineup the labels
    show after it (`after`), the moved players off their target (`diff`) and Yahoo's save words.
    A live run never says it would; a dry run never says it set.
  - **A fresh read after a save (#514, ext 0.11.17).** The dated page posts its read when it
    loads, before any click, so after a live save the stored lineup and roster are the page as it
    was. A routine's live run that set any step therefore ends on my plain team page, once its log
    is sent, and that load posts `roster/<team>` as saved, so the re-solve that follows (#415, the
    daily's) and every other reader sees the saved roster. A run whose next stop is the press
    (`after_comeback`) goes there instead, since the press page is that same plain page. A dry
    run, a run that set nothing, and the panel's run on the user's own page stay put. 258332 on
    2026-12-01 and 251146 on 2026-12-03: a return off the IL was saved five seconds after the
    page's post, the re-solve read that post and planned the same open-spot add again.
  - The private league is never touched: the API refuses its steps and its log as before.
- **The log.** `POST /seasons/{league}/autopilot/lineup` appends one run to
  `data/leagues/<id>/autopilot/<date>.json` as `{"lineup": [...]}`, the only writer there; phase 2
  adds `moves` beside it, and a run never rewrites another. A run carries the page it read, the
  form's field names (never a value), the lineup before and after and each step's outcome. A run
  carrying the page's crumb is refused (422), as are a dry run that says it set something, a live
  run outside live, a live run that clicked while its guard fails now, a live run that says it
  would, and any run but a
  stopped one under STOP or with the mode off (409). A log
  file that does not read is refused, never overwritten.
- **The digest.** One line for the executor in the Lineups section (the leagues in dry run, how
  many had steps, how many none, how many did not run, the day-runs that would set, were
  skipped, failed), then a line per league only for a skip or a failure. Under STOP the line says
  nothing runs.
- **Yahoo's baseline: Start Active Players for the rest of the week (#215; PR 1 the API and the
  web, the extension's presses in PR 2, ext 0.9.0).** The user's rule (2026-10-27): at the start of every
  week and after every roster move, Yahoo's own Start Active Players fills the week's remaining
  days, and the lineup executor sets its days on top of it, never in its place. The read of
  2026-10-27 (step 0, #214):
  - pressing `button.start-active-players` runs Today Only at once (a `PUT` of the team's
    roster to Yahoo's API);
  - the dialog then lists "Rest of Week N" with its own Start (`button.start-players-interval`,
    no Fantasy Plus lock), whose press answers "N lineups updated";
  - a repeat re-posts and says the same, never "Already optimized".

  Its mode is the moves executor's (the user's moves switch) and STOP holds. `GET
  /autopilot/start-active/due` names each armed public league (moves mode not off) with `need`
  and its `reasons`:
  - `no_run`: no run yet in the league's mode (a dry run's `would_start` does not count once
    the league is live);
  - `week_start`: the last run's day is before the first day of the league's week, from its
    calendar, else the Monday. So on a Monday every armed league is due before any run of the
    week, and the Monday recorder needs no step of its own;
  - `roster_changed`: my players, or who is held (IL, IL+, NA), differ from the roster the
    last run recorded, with the ids `added`, `dropped`, `held` and `returned` (a won claim, a
    drop, a trade, an IL move);
  - `il_moved`: a live IL move (#214) landed since the last run;
  - `lineup_set`: a live lineup run set a swap since the last run on a day later than today
    (#289, the user's rule of 2026-11-01): a swap sets one day, and the press carries it to the
    rest of the week. Only a later day's (the master's ruling): Yahoo's main button runs Today
    Only at once, which could undo the swaps of a day set today with no pass left to fix them; a
    set of today after the 05:00 daily is checked again by the 15:00 late pass anyway. It is
    widened to every set once a week of the presses' `diffs` shows Yahoo never undoes a swap of
    two players who both play.
  A due press waits while a live lineup run sat a player today whose game has not begun (#482,
  `sit_held`, the master's ruling of 2026-11-22): a step set to the bench from a starting slot with
  nobody in his place, still on the bench by the day's last live run with a slot he may take
  open, which Yahoo's press would fill with him again. The need is false, the reasons it waits
  on under `held` and the players with their tip-offs under `sits`; once his tip-off passed the
  press runs. A press before a pass's lineup run is unaffected (its run benches him again), and a
  later day's sit holds nothing: that day's own runs solve it again. The cost: a player moved in
  after the last lineup run of the day waits for the next slate's run to start.

  No press follows an add (#289): in the live public leagues every add the extension submits is
  a pending claim until Yahoo's overnight waiver run, so the press would find nothing new; a
  claim that clears is `roster_changed` at the next pass, and every pass presses for every live
  league whose need is true. The trigger `after_add` is kept for a same-day free-agent add.

  The press is a lineup action, so a league runs live when either switch is (#327). Moves live is
  under the moves guard, as before. Moves `dry_run` with lineups live is a real press under the
  lineup guard, on every trigger, and the browser's lineup brake stops it as well as the moves
  brake; the row says which with `guard` (`moves`, `lineups`) and its `mode` is the run's. Neither
  live logs `would_start`. Moves `off` and the private league are as they were, whatever the
  lineups say. Placing claims and drops still follows the moves switch alone.

  Each row also carries the team page of today, my roster as last read, the last run and the
  live guard. Under STOP no league needs a run. A run is `POST
  /seasons/{league}/autopilot/start-active` (`StartActiveRun`: `day`, `mode`, `trigger`, which
  includes `routine_daily` for the 05:00 daily, `after_lineup` for the press right after a live
  lineup run and `after_add`, kept for an add that lands at once (#289), `outcome` of `would_start`, `started`,
  `already`, `skipped`, `failed` or `stopped`, `reason`, `reasons`, `today` and `rest_of_week`
  as the dialog printed them, `message`, `roster`, `page`, `controls`, `extension`). It is
  logged under `start_active` in the league's day file with the roster it ran on: the page's
  when the run carries it, else my roster as last read. Only `started` and `already` (live) or
  `would_start` (dry run) count as a run; a skip, a failure and a stop leave the league due.

  The log refuses, as the moves pass does: the private league, STOP but for a stopped run, off,
  a live run outside live or under a guard that refuses now, a crumb (422). It also refuses a
  live `would_start`, and a dry `started` or `already`: a dry run presses nothing, not even the
  main button, since that runs Today Only.

  A moves pass's run goes to the open moves pass under `start_active`, by league, apart from
  its claims and leaving the league not done; the 05:00 daily's, an `after_lineup` press's and
  an `after_add` one's go to none. The Queue card
  lists today's runs (`start_active_today`), the queue's payload carries each league's latest
  (`start_active`) and its fold line says "Start Active: N started, …". The digest counts the
  leagues it ran in and names a skip or a failure on its league's line.

  The extension (0.9.0, `extension/lib/startactive.js`) runs on my team page opened with a
  start-active fragment: `#pickandroll-start-active` (a moves pass), `-late`, `-evening`,
  `-daily` (the 05:00 daily, `routine_daily`) or the side panel's button (`panel`). Any other
  visit runs nothing. A run drops the fragment, posts the page, then reads the due route fresh
  and takes the league's row:
  - under STOP it logs `stopped`; a league not due logs nothing ("not due: nothing pressed");
  - the page checks: my team's page of the league, one visible, enabled
    `button.start-active-players` in Yahoo's root (`#fantasy_start_active_overlay`), its dialog
    there and closed; a failed check logs `skipped` with why and presses nothing;
  - a dry run, or a live league whose guard refuses now, logs `would_start` (with "live
    refused: …") and presses nothing, not even the main button;
  - live: one press per run. The press goes on record in this browser before the page is
    touched (`start_active_press:<league>`), with the page's roster (the run presses only from a
    page the API took). A second press in the league the same day is refused unless the page's
    roster differs from the one the day's press ran on (players or held); of the need rule's
    reasons only `il_moved` lifts it alone (#374, ext 0.11.13: the API's IL log by time, so a press
    after the move clears it, while the roster a row carries can lag the move), and an unknown
    roster never does (ruled on #214, ext 0.9.1). It also
    lifts once a live lineup run on record in this browser set a swap on a later day than the
    press's and was logged after it (#289, ext 0.11.2): one press per lineup set, then it holds
    again. The run then presses the main button, waits up to 10 s
    for the dialog's Rest of Week row with its Start enabled, reads it again, presses it once,
    and waits up to 15 s for Yahoo's words in the dialog (open or closed): "N lineups updated"
    or "We optimized …" log `started`, "Already optimized" `already`, the error `failed`; no
    words, a row that never shows (Today Only ran) or an alert Yahoo raises (kept as text, as
    on the add page) log `failed`, never pressed again. Yahoo's words are logged as words,
    never read as a count;
  - a press whose run never reached the log (the tab closed mid-run, a log that failed) is
    logged by the next run in the league after a minute: its run as read, else `failed`
    "pressed; Yahoo's answer was not read", with the press's roster as `roster`. A log the API
    refuses closes the press as it is.

  - after a live lineup run that set a swap on a later day than today is logged (any trigger,
    the panel's included), and the due says the league is live, due and not under STOP, the
    extension presses from today's page (#289, ext 0.11.2): it reads the set day's labels once
    settled (no swap open, up to 5 s) and keeps each moved player whose slot is not his target
    (the set day's diff) in the worker, then navigates the same tab to today's team page (the
    due row's `page`) with `#pickandroll-start-active-after-lineup`, trigger `after_lineup`.
    There the run is a start-active run as above: the page posted, the due, the need rule
    (`lineup_set`), STOP, the mode, the page checks and the lifted guard. Pressing from today's
    page keeps Today Only off the day just set; Rest of Week covers it either way. After Yahoo's
    answer it reads today's labels once Yahoo's refresh shows (up to 5 s) and logs `diffs`:
    `set_day` (`day`, `diff`) and `today` (`day`, `changed`: each player the press moved,
    `before` and `after`). The dialog's Today Only range is logged as `today.range`; when it is
    not today, `reason` says so. Nothing is set again. A set of today, a run that set nothing, a
    dry run and a log that failed navigate nowhere. The routines' rule never to open a page the
    extension already reached covers this navigation.

  The side panel shows the last run from this browser on my team page and has **Start active
  players now** (the same run, trigger `panel`). Which team pages the routines open is the
  routines' (the master's, after PR 2).

The moves executor (#171, ruled on the issue 2026-10-23) follows. Its API side (PR 1) is the queue
in `season/autopilot.py` (pure) and `api/season_queue.py`; the claim is the extension's, on the add
page, from PR 2:

- **The queue.** `POST /autopilot/queue/build` (the end of the 05:00 routine, again after the
  Monday hill-climb) takes each armed league's last moves solve of the day from the decision log
  and its three weeks' set (`three`, season first); it never solves, and a league not solved that
  day says so. Every move of the set is an entry with the set, the decision and the knobs in
  force, queued or with the first reason it is not: the private league or the mode off; a drop
  the keep rule protects (read from the engine, never re-solved, held players included, #221); a
  drop on a claim already placed and not yet processed (#332; a claim lost or lapsed frees him); a
  move flagged season-costly; an add the league dropped within the waiver days (or one the set
  drops); below the noise floor; held for the week's reserve or added within the re-cut days
  (#436, the solve's logged rules: docs/ADD_DROP.md, "The add reserve and the re-cut rule"); the
  week of its clear date's adds not fully read (the solve's
  `adds.complete` false: the transactions reads, joined, do not reach the week's start, so the
  count is a floor and no add of the week is placed on it, #383); no adds left in the week of its
  clear date; over the day's cap.
  Under fills first (#515, the user's ruling of 2026-12-07; docs/ADD_DROP.md, "Fills first") a
  fill (no drop) needs only a gain above zero, takes no place under the day's cap (`capped`
  false), may use the week's reserved adds, and is queued ahead of the swaps; a swap leaves the
  week's last two adds to the release day and bids $0 unless its add is flagged `add` or
  `must-add`. Public leagues only.
  The rest are queued by their gain
  on the three weeks after, highest first (a week plan's steps instead, below). The streaming
  plan stays a dashboard suggestion.
  `data/autopilot/queue/<date>.json` holds the day; nothing else writes it. Each entry carries its
  move's `basis` (`open`, `held`, `drop` or `churn`) and `held_move`, the held-slot move a `held`
  add or a churn needs (#187; null when the decision log entry was written before #187), and a
  churn's `held_drop`, the held player it drops and his slot (#221). The live claim (PR 3) reads
  them: a `held` add executes after its held move (its page then shows an open spot, #199), never
  before it as an open-spot claim. A churn is queued as one entry since #221 part 3: its held drop
  first, on its own (below), and its add only once that drop landed.
- **The week plan (#221 part 2, ruled 2026-10-29; the choice ruled 2026-11-06, #332).** Waiver
  pickups are not judged mainly on the three weeks ahead: a pickup, or a series of them, that
  improves this week goes in even when it does little for the three weeks after. A set's or
  plan's score is its week gain plus `three_weight` times its three-week gain, in expected
  categories (points in a points league), because standings count each category as a win; the
  matchup odds are a headline beside it. In a league whose standings count one win per matchup
  (#397) the gains are the matchup odds themselves, with the same weights and a plan floor of 3
  percentage points (docs/ADD_DROP.md, "A one-win league is judged on matchup odds"). When the day's solve logged a week plan for the queue
  (the set `week_plan`, docs/ADD_DROP.md "Week plans": the plan with the highest score that keeps
  the rules, passes the season guard on its total and beats the three weeks' set by the plan
  floor on the score; from `Season.first_playoff_week` on, the plan with the best matchup odds
  that beats the set's by 3 percentage points, the three weeks not counting, and none with no
  opponent read; trimmed of any step the plan does not need, docs/ADD_DROP.md), the build takes its
  steps instead of the three weeks' set, in the plan's order,
  each entry with the set `week_plan`, judged on the week, the three weeks (`three`) and the
  season beside it, the plan (`plan`: its id, day, step, steps and matchup odds, its and the
  set's) and the ids of the steps before it that it waits on (`after`). A step waits only on the
  earlier steps it does not stand without (#364, item 4; `plans.waits_on`). It stands without an
  earlier step when it keeps its room (it does not drop that step's add, and the steps up to it
  still fit with that step left out) and its worth (it adds at least `min_gain` on the plan's
  score with that step not made). So a claim with its own drop behind a no-drop claim goes in the
  night it is due, not after the earlier claim's 4 am run. An entry logged before keeps waiting on
  every earlier step. A step's bid scales on its `score`, what
  it adds to the plan's score, so a step that costs the three weeks is not bid at $1; in a
  playoff week the score is the odds, other units than the typical gain, and it scales on the
  week gain. The season guard and the keep rule stand: a great player with one game this week is
  still not dropped. The plan is the unit for the floor and the season guard: no step is held below
  the floor or as season-costly on its own. Only today's executable steps are queued (a free agent
  dated today, a claim dated at the day it clears when placed today); a later step's reason is
  "a later step of the week plan: queued at its day's build", and the build of its day re-derives
  it from that day's solve, never carrying it over. A step after one that is not queued (a churn,
  a protected drop, a later step) is "an earlier step of the week plan is not queued". A solve
  does not know the claims placed, so the next day's plan may repeat a placed step or spend its
  drop: a step whose add is on an open claim is "a claim on the add is already placed", not placed
  again and holding no later step; a step whose drop is on one is "its drop is on a claim already
  placed", and the steps after it are held. The due
  route holds a queued step until every step before it has landed (added, a claim won, or in a
  dry run a free agent it would claim): its `held` list gives each with `waits` ("waits for step N
  to land", that step's entry and add, and `slips` when both are claims: the line then adds
  "placed after its 4 am run, it clears later than <day>"), the Queue route's entries carry the same `waits`, and a
  moves pass's done writes the steps it left held in the pass record (`held`, by entry). A step
  whose earlier step failed or was lost is held all day, never executed out of order, and the
  day's cap counts only what executed. A churn step is queued like any other: its add also waits
  on its held drop (below).
- **Your picks (#434, ruled 2026-11-19).** The user may name players to add wherever they can:
  `data/autopilot/picks.json`, set and removed from the Queue screen's box (`GET` and
  `PUT /autopilot/picks`, `DELETE /autopilot/picks/{player}`), or by a session on the user's word
  in chat. Each pick holds a Yahoo player id, its leagues (all, or a list), an optional drop and
  bid, an expiry (7 days unless set), and who set it and when. Each league's moves solve makes
  the picks whose player is available before it searches (`season.picks`), and the queue carries
  them like its own moves: so this queue no longer takes only the solver's moves. Details in
  docs/ADD_DROP.md, "Your picks". The build queues the decision log's `pick` set first, each
  entry with the set and `decided_by` `pick`, judged on the week with the three weeks and its
  score beside it, under the same rules as a move except the noise floor, the season-costly flag
  and the re-add rule (the user's call): the private league or the mode off, a protected drop, a
  claim already placed on the add or its drop, the week's adds not fully read or none left, the
  day's cap, the picks counting first. The bid is the user's, clamped to the budget left, else
  the bid policy's on its score (the breakout factor applies); a free agent is $0. A dry-run
  league shows it; the private league shows it as a suggestion. A pick leaves a league once its
  player is on any team there (`left` on the pick), and every league at its expiry.
- **The noise floor.** The plan floor of the knobs against the move's gain; once 20 moves are
  scored, also the scorecard's spread (the standard deviation of realized less projected value of
  the public leagues' placed moves, by scoring, each on the decision that placed it, #527) against
  the move's value on its judging horizon, in the scorer's units. A move no placed entry made (by
  hand, or before the queue) is not in the spread, and the floor's record says `from: placed`. The scored floor never lets a move through below the plan floor: a move
  clears both, and the entry names both figures and which one stopped it. Both are in expected
  categories (points in a points league). A one-win league's gains are odds (#397), but its
  floor here is left as it is: the only one-win league is the private one, which is suggestions
  only and never enters the queue (the master's ruling on #397). Its suggestions are checked
  against the engine's own floor instead, `stream.floor_of` (`PLAN_FLOOR_ODDS`, #494, below).
- **The veto window and the execute time.** An entry executes at the later of an hour after it was
  queued and the day's execute time (07:00 Central until the user sets another on the landing
  page's Queue line, `PUT /autopilot/queue/settings`; the day's entries not executed are timed
  again, never inside their hour). The Queue card (9) strikes an entry or its bid alone (a $0
  claim) or undoes either, until it executes (`POST /autopilot/queue/{id}/strike`). A rebuild
  the same day keeps the struck and executed entries by id, leaves their moves out of the build,
  and gives an entry new to the queue its full hour.
  - **Sunday's own execute time (#209).** Null until the user sets one beside the execute time.
    It is set alone in `sunday_execute_time` on the same route, and null clears it. On a Sunday,
    when set, it holds instead of the day's (the settings' `in_force`). A Sunday claim clears on
    Monday, so set to the evening (22:30) it makes Sunday's claims wait for the evening's solve:
    the morning and late passes find nothing due, and the evening pass places what the evening
    rebuild queued. Monday to Saturday keep the day's.
  - **Superseded.** A queued entry not executed that a rebuild's solve no longer recommends is
    kept in the day's file, not queued, with the reason "superseded by a later solve"
    (`superseded_at`, the first rebuild that dropped it). It holds no place, is never due and
    has nothing to strike. If a later solve recommends it again, it is queued again with a new
    hour. The Monday re-solve's rebuild does the same. `struck` is set by the user alone.
- **The rules in the settings (FLOOR, #458).** `GET /autopilot/queue`'s `settings` carries
  `rules`, by league, for each league row of the day's build (`{}` before one): the values that
  league's gates read. `noise_floor` and `daily_cap` (`value`, `from`) are copied from the
  league's own row, so they never drift from it; `reserve_adds`, `reserve_release`,
  `reserve_price` and `recut_days` are read through the solve's own reader
  (`reserve.knobs_of` over `season_knobs.for_league`). A `reserve_price` of null is the typical
  gain at solve time (`reserve_price_from` "typical", else "the knob"); the resolved price is on
  each held entry's `reserve.price`. The floor reads it for its belt.
- **The History screen (#334).** `/history`, from the landing's History row or `h` there, Esc to go
  back. Every move and trade in every league, the private one too, newest first, filtered by league,
  kind and result; a row opens to why it was made. `GET /history` reads only and writes nothing: it
  joins my transactions from the week records and the latest snapshot (a group once, trades
  included), the queue's day files (so a claim that never landed is a row, lost or lapsed), the run
  logs (comebacks and IL moves) and the decision log (a move by hand against the latest
  recommendation, through `decisions.match`, with the figures the scorecard reads). A claim the
  queue stopped looking at, past `PENDING_DAYS` with nothing settled, reads lapsed. No trade has
  been seen live: a trade the page cannot place on a team is shown as an unread trade, and a trade's
  reason is not logged. Moves before 2026-10-24 have no queue record, and say so.
- **The Queue screen (#194).** `/queue`, from the landing's Queue line or `q` there (not from a
  field or a select): every league's proposed moves of the day in one view. It reads
  `GET /autopilot/queue` every minute and never solves, builds or executes; its only writes are
  the user's veto, the execute time and the moves executor's mode, as on the Queue card and the
  landing line, the same components. The head carries the build times and the execute time on the Central clock, STOP and
  the landing's line. A chip per league row (the private league's first, then by name; its name
  opens the league) gives the mode, the cap and where it is from, the adds left this week, what it
  queued and, with none, why: the row's reason, else the reason most of its entries share.
  **One switch (#205).** The head's off · dry run · live sets the moves executor's mode in every
  public league of the build's set, the points leagues the landing hides among them, and says so
  with the modes in force ("all 12 public leagues, the 3 points leagues the landing hides among
  them: 9 live · 3 dry run"); each chip has the same control for its league alone (the Queue
  card's `PUT /leagues/{league}/moves`, its cap sent back). One component (`ModeSwitch`) serves
  the card, the head and the chips, live behind its confirm line. The head's route,
  `PUT /autopilot/moves/mode {mode}`, follows the single switch's rules per league: live is
  checked on each league's own guard (`moves_live_check`, the counts in force, STOP included) and
  a league it refuses keeps its mode; a league already in the mode is left as it is; each keeps
  the user's own cap; `armed.json` records `by: "dashboard: every league"` and the time. It
  answers `{mode, leagues: [{league, mode, ok, reason}]}`, and the leagues it kept are listed
  under the head with why. It never writes the private league's file nor the lineup executor's
  keys. Since the rows are stored at build time, the payload reads each public row's `mode`,
  `user_cap` and `live` now; a row the build left off whose league was switched on since reads
  "switched on after today's build: its moves queue at the next build". The
  table lists the day's queued entries of every league, points leagues included, in the order
  they execute (the time, then the league's rank, then the league): the move, its gain on the
  three weeks and its season figure in the scorer's units, the flag, the bid, when it executes,
  its state and the veto. The moves the build left out are folded under it with their reasons.
  The private league is never queued: its recommended set is listed as suggestions to make by hand
  from `GET /seasons/{league}/best?system=bbm`, "not solved yet" before the league page solves it.
  **Its suggestions pass the queue's own checks (#494, the user's ruling of 2026-11-23).**
  `season.autopilot.suggestions_of` runs `queue_of` on the league's day with only the
  execution-only gates opened: the private stop, the mode and STOP, the day's cap, the claims
  already open and the entries a rebuild keeps. Every other check stays:
  - the floor on each move's judging horizon (`stream.floor_of`: `PLAN_FLOOR_ODDS` in the one-win
    league; never the scored floor, the private league being never pooled);
  - the season guard, the re-add rule, the drop the keep rule protects and the add reserve;
  - a week plan's later and waiting steps (no fallback to the three weeks' set);
  - the adds each week has left.

  The solve keeps the result on the private league's payload as `checks`
  (`api/season_private.py`): the set checked, its horizon and floor, and each move with why it
  does not pass. The landing row (`best_payload`) and the pre-tip push list only the moves that
  pass; the row's `gain` is then its move's own (`gain_of: "move"`). The push names the floor,
  and when nothing passes it says "no move clears the checks", or "adds not read today" when the
  week's adds were not read. The league page's moves view greys every move that is not
  suggested, with why: a refused move of the checked set, and any move of another set (the week
  set, another week plan, the streaming plan). No digest line lists the private league's moves.
  A public league's payload carries no `checks`, and its queue is built as before.
  **Planning ahead when the adds are spent (#526, the user's ruling of 2026-12-09).** When the
  private league's matchup still has days but no adds left, the solve plans from the next
  matchup's first day (`season_moves.plan_ahead_of`, `build(plan_ahead=True)` from
  `Seasons._built`):
  - each candidate's effective day is the later of its own and that day;
  - this matchup's limit stays at zero and the next one's adds count in full, as when a week has
    no days left (#209);
  - no streaming plan and no week plan, so the checks take the three weeks' set on the three
    weeks, against the next matchup's adds;
  - the week horizon's label reads "week N: no adds left".

  The payload and the landing row carry `plan_ahead` (`{"from": "<date>", "reason": "adds
  spent"}`). The moves page, the landing row and the push label the list "for <date>, when the
  adds reset", and the page and the push add that the free agents are as read today and rivals
  may take some first. With one add left the league plans as today. A public league never plans
  ahead and its payload carries no `plan_ahead`.
  The payload's `names` gives a name for every player the entries mention (the add, the drop, the
  held move's player), read from each league's snapshot at request time.
  **Pass results (#200).** A dry run moves no queue outcome, so the payload reads the passes from
  the leagues' logs:
  - Each entry's `pass` is the latest line naming it among the queue day's lines (the entry's
    outcome and reason, the pass's time, trigger and extension), and null before any pass has read
    it.
  - `passes` is the day's tally over every league: each entry counted once by its latest line
    (`would_claim`, `claimed` for a live claim or add, `skipped`, `gone`, `failed`), `pages` for
    every entry line logged, and `last` for the latest line's time.
  - Neither is stored on the queue.
  - The State column (and the Queue card's Today list) reads, in this order: a live outcome; not
    queued with its reason; struck; else the pass, "would claim · 9:32 AM CT" or "skipped 9:32 AM
    CT: <reason>" (gone and failed alike), its trigger and extension on hover; else the countdown.
  - The head and the landing's Queue line add the tally ("13 would claim · 7 skipped · last pass
    9:35 AM CT"), and a chip adds "n would claim".

  **A pass, live (#201).** A routine's pass is recorded while it runs, so the screen shows it:
  - **The record.** `data/autopilot/passes/<date>.json` (the NBA day of the open) holds the day's
    passes (`api/season_passes.py`), written whole under a lock like the queue. A pass is its
    `id` (`<date>:<kind>:<n>`), kind (`moves` or `lineup`), trigger (`routine`,
    `routine_late`, or for a moves pass `routine_evening`, #209), the leagues in the order the
    routine opens them, for a moves pass the entries it will check, `started` and `updated`,
    `current` (the league and entry being opened), the leagues done, each entry's (or a lineup
    pass's team page's) latest outcome, and `ended`, `end` (`done` or `stale`) and the routine's
    `summary`. A lineup pass opened with `routine_evening` is refused: the evening sets no
    lineup.
  - **The routine's three calls.**
    - `POST /autopilot/passes {kind, trigger, leagues, entries?}` opens a pass. It is refused
      (409) while a pass of the kind is open; a moves pass and a lineup pass may run together. The
      private league in `leagues` is refused (409), an unknown one is not found (404).
    - `POST /autopilot/passes/{id}/opening {league, entry?}` names what is opened now; a league
      the pass did not name is refused.
    - `POST /autopilot/passes/{id}/done {summary?}` closes it.
    - Either call on a pass that is done or stale is refused (409), and an unknown id is not
      found (404).
  - **Stale is read, not timed.** A pass with no word (an open, an opening, a post given to it)
    for 15 minutes reads as closed: `end: "stale"`, ended 15 minutes after its last word. No timer
    runs; the next open of the day writes the stale end down.
  - **The posts.** A post the league's log takes (`POST /seasons/{league}/autopilot/moves` or
    `…/lineup`) is given to the open pass of its kind when the pass names the league: the league
    done, each entry's latest outcome (`added` counts with `claimed`, as in #200), the pass's last
    word now. A panel's post, a post the log refuses, and a post with no pass open are the log's
    alone. The record changes nothing in what a post logs or answers, and a record that does not
    read never fails a post.
  - **The payload.** `active` is the newest open moves pass, else the newest open lineup pass,
    else null: `{id, kind, trigger, started, leagues: {done, total, order}, entries: {done,
    total} (a moves pass's; the total null without a list), current, results, …}`. `last_pass`
    is the day's most recently closed pass. A lineup pass's results are its own counts (would set,
    set, nothing to do, skipped, failed) and join no tally.
  - **The screen.** While a pass runs the Queue screen and the landing's Queue line read every 3 s
    (else every minute). Under the head a bar fills with the leagues done beside its words:
    "Morning moves pass running · league 5 of 12 · 8 of 20 checked · 6 would claim, 2 skipped"
    ("Late lineup pass running · 7 of 12 team pages · …"); the league being opened has an accent
    border and says "opening the add page…" (or the team page); the entry being opened reads
    "checking…" until a post about it lands, and every row takes its result through its `pass` as
    it lands. For ten minutes after the pass closes the head says "moves pass done 9:35 AM CT · 13
    would claim · 7 skipped" (or "stale"). The landing's Queue line adds "pass running · 5 of 12".
- **The caps.** The league's add limit, each claim counted in the week of its clear date from
  the moment it is placed (a claim placed and not yet processed counts, won or not; the next
  build reads the adds used from the page and the transactions); the day's cap, the knob's
  `daily_cap` unless the user set the league's own (`PUT /leagues/{league}/moves` `{mode, cap}`).
  A placed claim is resolved `won` or `lost` from the transactions at the next build. On a build
  after its clear day (its `from`, else its queue day), on transactions and roster pages read after
  that day, the player on my roster is `won` whatever the transactions show, and a claim nothing
  settles is `lapsed` (#324): neither a win nor a loss, it takes no add and holds its player no
  longer. The clear day's own build stays pending, and so does any build on an older read; the
  seven days the build looks back stay the backstop.
- **What the extension reads.** `GET /seasons/{league}/autopilot/moves/due`: the entries due now
  with the bid to place and the add page, my team, the players protected and why (the build's and
  the engine's now: the page check refuses a protected drop whatever the queue says), the claims
  still open (earlier days' placed and unresolved, and today's placed), the day's cap and how many
  of the day's entries took their place, the adds left as read less every claim since, and the
  budget; none when the mode is off, STOP is on or the day is not today. Each entry's `page` is
  its add page, `/nba/<league>/addplayer?apid=<add>` (Yahoo's own add link, a GET that adds
  nothing; no team in it). Every answer carries `live: {ok, reason, dry_run_days, checked_days,
  needs}`, the live guard now (PR 3): a pass places its claims only where the mode is `live` and
  `live.ok`. The extension fetches `due` afresh on each page and never keeps it.
- **The page check (PR 2, extension 0.7.0).** The routine opens the due pages: each due entry's
  `page` with `#pickandroll-moves` in a tab of its own (`#pickandroll-moves-late` for the late
  pass, trigger `routine_late`; `#pickandroll-moves-evening` for the evening's, trigger
  `routine_evening`, #209). The side panel's **Check moves now** lists the due entries as
  links with `#pickandroll-moves-panel` (trigger `panel`) for the user to open; the extension
  opens no tab. On an add page with one of those fragments the content script drops the fragment
  (a reload is a plain visit), takes the add from the address and the league from the path,
  fetches `due` and checks the one entry whose add it is; no such entry, nothing is logged. It
  fetches no Yahoo page and navigates nowhere. The checks, each a skip with its reason:
  - **The queue's:** the mode is dry run or live and STOP off; not struck; the drop, when the
    entry has one, not protected; no pending claim names the add; the day's cap not reached; the
    clear date's week has an add left.
  - **The page's identity:** the claim form (`form#add-drop-players-form`) posts to
    `/nba/<league>/<team>/addplayer` with the entry's league and `due.team`, carries `stage` and
    `apid`, and its `apid` is the add.
  - **The heading and the date:** the heading is "Claim Player From Waivers" and its waiver date
    is the entry's clear date. Any other heading skips with the heading's text, never `gone`.
  - **The drop:** exactly one `dpid` checkbox for it in my roster's table and no can't-cut or
    locked icon on its row; the reason names the marker found (`cantcut`, `locked` or `none`)
    and the id. Never a fallback drop. The engine knows the list too (#220): every logged pass
    row's `cantcut` ids go to `data/leagues/<league>/cantcut.json` (the newest read wins, an
    empty list replaces it, an open-spot page with no drop table leaves it), the next solve reads
    it and protects those players like the keep rule's (a held slot still allowed), and
    `due.protected` names them "on Yahoo's can't-cut list", so the queue never carries such a
    drop and this check is the backstop.
  - **No drop (#199, extension 0.8.1):** the page's drop section decides. None shown (no
    `table.statTable-drop` row and no `dpid` box) is an open spot: `would_claim` with reason
    "open spot". One shown means the roster is full, and the entry skips with the count: "the
    roster is full: <id> to IL first (the page lists N to drop)" for a `held` add, whose IL move
    the moves executor makes first on the team page (#214, below), else "the roster is full and
    the entry carries no drop (…)". Never
    a fallback drop. The markers are those read on 2026-10-26 (#199's plan): the full-roster page
    of a held add shows "Select a player to drop" over `table#statTable-drop-1.statTable-drop`, one
    row per player and a `dpid` box (`checkbox-<id>`) on each droppable one, the held player's
    included; nothing on it says a drop is required. No league had an open spot that day, so the
    open-spot rendering is unseen: the controls are logged on a skip too, and the first open-spot
    page's line shows what Yahoo drew.
  - **Adds left:** `due.adds_left` covers the claim and the add's row has no "no more roster
    moves" icon.
  - **The bid:** a whole dollar inside the page's "between $x and $y" and at most the budget.
  - **The submit:** the claim submit `submit_drop_player` is on the page.
  - **No cleared player on IL (#341, extension 0.11.8).** `GET …/moves/due` carries `held_cleared`:
    my players on IL or IL+ in this league whose newest status no longer fits the slot (IL takes
    O and OFS, IL+ also GTD and INJ). The status is the newest team-page read of the player
    (`roster/…` or `lineup/…` parts) in any league's stored state, this league's own when it is
    the newest: the NBA's status is the same in every league, and on 2026-11-07 223259's last read
    (05:28 CST) still said O while 31153's at 09:15 CST said Q. While one is listed every claim skips
    with "<id> sits on IL with status Q: Yahoo refuses every claim until they leave it (Error 845)",
    and the skip stays due. The limit: a player read in no league since their status changed is
    judged on the stale read. Each item is `{player, slot, status, read_at, league}`: the newest
    read's time and league, this league's when its own read is the newest (the scan covers every
    league, this one included), null only when no team-page read of them is stored. Since #403
    (extension 0.11.14) each pass reads it fresh:
    - **A fresh read before the claims.** The morning, late and evening passes open my team page
      in each league with something due, with no fragment, before its first page (step
      `fresh_reads`, eight seconds a page). The extension posts it as `roster/<team>`, the step
      checks that the read landed (`GET /seasons/<id>`, `fetched`), and the pass asks the due
      route again. Its IL moves, held drops and claims are then judged on that read. On 2026-11-16
      two of four claims at the 09:15 pass went into Yahoo's refusal: Fox (251146) and Reaves
      (223259) had gone to IL the night before as O and cleared by the morning, after the 05:18
      read. A read that did not land fails the step, and the pass goes on with the read it had.
    - **The trade offers are read through the day (#535, step 1 of #443; extension 0.11.20).** The
      daily (after its queue build), the late pass (last) and the evening pass (after its claims,
      under its hard stop) run a `trades` step over every categories league, the private one
      included. Yahoo lists a pending offer only to its owner, so the public refresh never sees
      one: the read is my own team page in the routine's signed-in browser.
      - It opens my team page with `#pickandroll-trades` where no read landed since the run began
        (a page the pass opened for something else counts). The extension posts that page for its
        offers alone and clicks nothing. It then opens each open offer's own page (`viewtrade`),
        and once more the page of an offer that left in the last two days.
      - The offers are kept in `data/leagues/<id>/season/trades.json`, never in `state.json`: the
        moves solve is keyed on that file, and a trade read must not solve a league again. An
        offer is its `trid`, its direction and the other team's id; one that comes back the other
        way round is new. One that leaves the page goes to the log with when it left.
      - A page without the box counts as "no offers" only when it is my signed-in page (the
        roster's form or the box is there). Any other page changes nothing.
      - A league whose read did not land is opened once more, then fails the step by its id. The
        claims and lineups are done by then.
      - One raw page of each kind is kept once in `data/trade_samples/`, crumbs and tokens
        blanked, for the parsers' fixtures, and one page the parser could not read.
      - An offer's own page gives who trades whom (`pages.parse_trade_page`). It has two blocks
        headed "Players to Trade from...", each with its team's link and a table of players. A side
        is the team its block links, never the block's place: my team is first on my own offer and
        second on one made to me. When the two teams or their players are not certain, the offer
        keeps no players and says so.
      - `GET /seasons/<id>/trades` gives the offers and the pages to open, and `GET
        /seasons/<id>` carries the offers. Points leagues are not read. Nothing acts on an offer,
        and no executor's due list names one.
    - **Each offer to me is judged once its players are read (#536, step 2 of #443).** After the
      `trades` step, a `trade_verdicts` step calls `POST /seasons/<id>/trades/judge` in each league
      with an offer to me: accept, counter or reject (`docs/ADD_DROP.md`, "The verdict on an
      offer").
      - The verdict is kept beside the offer in `season/trades.json` with what it was judged on:
        the day, the projection exports, both rosters (each player's slot and status), the terms
        and the two margins. When one of them changes the verdict is out of force, and the next pass
        judges the offer again. Until then `GET /seasons/<id>/trades` gives it as `last_verdict`:
        the page shows it with a line that its inputs changed, and the digest names it. `verdict` is
        always the one in force, the only one anything may act on. A new judging that fails replaces
        both with its reason.
      - The counter search tries the players they asked for in even swaps, then in uneven ones, then
        my other players in even swaps, then in uneven ones. The first of these with a deal that
        passes gives the counter, so an even swap wins over an uneven deal that scores higher.
      - The pass has 360 s for its searches, all leagues together, and the evening pass only until
        its hard stop. An offer not judged in time says so without failing the step, and the next
        pass judges it.
      - The phone is told of a new offer's first verdict once, with any counter, players by name and
        no league or team name. An offer not judged yet says so once, and its first verdict still
        follows, so an offer sends two alerts at most. An alert counts only once sent: one that
        failed goes out on the next pass. A verdict that changes later is on the digest's line
        ("earlier: ..."), never an alert.
      - The digest's Trade offers section has a line per offer: the players and the verdict, with no
        figure and no counter, since the digest is public and the figures come from the projections.
        The counter and the figures are in the alert and the app. The private league's line says
        only how many are open.
      - Offers from me keep their state only. Nothing is sent to Yahoo (#537).
    - **A blocked roster is read as such.** Yahoo's Error #845 ("Player … is in a IL position on
      your roster, but no longer qualifies for that position") on the drop's tick or the landing,
      or a landing on the claim form's own path headed "Subscribe in the app", logs the claim
      `skipped` with "blocked roster: <player> sits on IL …; waits for the comeback" (#533,
      extension 0.11.19; `failed` before). Yahoo placed nothing, the live log drops the submit's
      record, and a live skip does not stick, so the entry stays due and the late pass, comeback
      first, places it once the player leaves the IL. The evening pass runs no comeback: a claim
      still blocked there skips under the `held_cleared` rule. Every other refusal stays
      `failed`, and a first read the settle finds among the pending claims is `claimed`. The case:
      at the 09:15 pass on 2026-12-14 Keegan Murray (225248, 258901) and Dylan Harper (252098)
      went from O to Q at about 09:17, after the fresh read and before the claims; their four
      claims were logged `failed` and never retried. The held player is named from #845's
      words, else from the due route's `held_cleared` read after the landing (on my team page the
      page is posted first). The form's `disabled_add` marker is no sign of it: it is on every
      claim form read since 2026-10-24, the claims that went in included.
    - **The moves step counts its claims.** "4 pages opened in 4 leagues: 2 claimed, 1 failed, 1
      waits on a blocked roster": the pass's own runs (its trigger, from its start) by outcome, a
      skip that waits for the comeback counted apart (#533). A failed claim fails the step, so the
      watchdog and the slate reports see it; skips and waits never do, and the steps after it run
      either way. The digest's moves line adds "(n wait on a blocked roster)" after its skips, and
      the league's line gives the reason, held player named.
    - **The comeback before the claims (#403 PR 2, extension 0.11.15).** A fresh read that still
      names a cleared player blocks every claim in that league until the player leaves the IL. So
      the morning and late passes run that league's comeback first (step `comebacks`). The step
      reads today's `lineup/steps`. When the lineup executor is live and the day is open, and the
      steps hold a comeback or a return, it opens my team page on `#pickandroll-lineup-moves`:
      two minutes a chain, or thirty seconds for a return alone. The pass then asks the due route
      again.
      - The fragment's trigger is `routine_moves`, and its run sets the comeback alone: the drop,
        the move and Start Active (`-drop-comeback-moves`, `-start-active-comeback-moves`,
        `-lineup-moves-chain`). The day's lineup steps go under `skipped`. The day's lineup stays
        with the daily's, the late pass's and pre-tip's own runs, and none of them is refused
        after it. Nor is a second `routine_moves` run on the same day, since it sets only a player
        still cleared on IL.
      - The same gates hold as for the lineup passes' chains (below).
      - The evening pass runs no comeback: by 21:00 the drop's game or the player's has begun,
        and Yahoo's lock refuses both.
      - Since #403 a cleared player takes an open active spot before anyone is dropped. A
        comeback needs a drop only on a full roster (#318), so a roster with room shows a return,
        not a chain.
    - **The comeback counts at once (#508).** The comeback page posts its read before it saves,
      so the stored `roster/<team>` still holds the player on IL after the save. The due route
      therefore leaves out of `held_cleared` a player that today's lineup log moved off IL or
      IL+ after that read: a live run whose `return` step is `set`, with the player not in its
      `diff`. A team-page read newer than the run wins. On 2026-11-30 in 224319 the comeback
      moved 6038 IL → BN at 09:19:24 CT. The due answer at 09:19:47, from the 09:15:44 read,
      still named them, and both add pages skipped two claims Yahoo would have taken.
  - **A placed claim judged again when a held player clears (#345, PR 1).** A claim keeps its place
    until Yahoo settles it, and his comeback then dropped the least valuable active player (by
    per-game value until #360 PR 3, below), the claim's add included (31153, 2026-11-09: a $2 claim won at 04:17 and its add dropped by the
    comeback at 05:31; the claim was an add with a drop, not the spot his IL move opened). So
    every queue build, for a league with a held player cleared by his newest status in any league
    (as above), judges each open waiver claim of the league again (`claimed`, never a free agent
    `added` at once, which landed and has nothing to cancel), earlier days' and today's alike,
    as it judges a new entry: the move's gain on the entry's judging horizon from the moves
    evaluator with the cleared statuses applied, which charges each comeback's drop, the season
    guard, and the noise floor. A claim a comeback would drop the add of is cancelled whatever the
    gain. The verdict goes on the entry as `rejudge` (`at`, `verdict` keep, cancel or null, `reason`
    in words, `held`, `judged`, `gain`, `value`, `floor`, `season_costly`, `comeback_drops`), never
    its outcome; null when the add is out of the pool or the move no longer fits, and a verdict
    lapses (null, "no held player cleared any more…") once no one is cleared. The league's row on
    the queue lists its earlier days' open claims with their bid and verdict (`pending`). Where the
    executor does not cancel it (PR 2, below: a dry-run league, or a live cancel that did not
    take), a cancel verdict is the user's to act on: the digest's Moves section and the Queue
    screen's league chip say "cancel by hand" with the claim and the reason, while the claim is
    open. A comeback's digest line names a dropped
    player added that day or the day before, "(added <day>)".
  - **The claims pending, in the solve and in the re-judge (#360, PR 2).** On 2026-11-09 the 09:15
    pass placed a no-drop claim into the one open spot of 223259 and of 31153, and the 22:40 pass
    placed a second into the same spot (6707 then 10510, 6724 then 6017): the 21:00 solve read
    only the roster, where the spot was still open, and the re-judge ran only for a cleared held
    player. Now every build counts my waiver claims placed and open (`claimed`, not resolved)
    as made (`moves.with_pending`): each add is on the roster from his clear day, each drop off it,
    a no-drop claim takes its spot from now (anything else in it fails the claim), and no move
    drops a claim's add or its drop. So a solve never places a second claim into one spot, and
    its sets, comebacks and week plans are judged on the roster Yahoo's run will leave. A claim's
    drop plays until the clear day on Yahoo; the solve has him gone from now, alike in the base
    and in every set. A claim the read says Yahoo's run already settled is not pending: its add
    is on my roster (it landed, so it is never counted twice; the 05:00 daily reads an hour after
    the run, before the build marks the entry won), its drop is off it (Yahoo voids it), or its
    add is no longer on waivers (lost, or a free agent again after it failed). A churn whose held
    drop landed is read as Yahoo holds it, an open-spot claim with no drop (#411,
    `autopilot.claim_drop`, as the due list placed it): its H off my roster settles nothing, the
    fold gives its add the spot, the re-judge judges it as a no-drop claim, and its cancel names
    the no-drop claim's id. The solve's answer lists them (`pending`: add, drop, the day he joins) and so does its decision entry;
    the solve is kept per claims pending by their content, so a queue write that changes no
    claim never solves again. The lineup, the Matchup and the Season views keep Yahoo's roster
    as read (`Built.real`): the lineup can start only my players. The re-judge judges each claim
    with the other claims made and not itself, and it also runs when the claims hold more
    no-drop adds than the roster has spots (`moves.overfull`). The no-drop claims are then taken
    by their own gain on their judging horizon, highest first, each while the room left fits it,
    and one that no longer fits is cancelled ("no open spot left for it: <add> takes the room",
    `no_room` on the verdict); judged for the room alone, with no held player cleared, a claim
    that fits keeps its place as placed and no other verdict is given.
  - **The comeback's drop, on the queue's own score (#360, PR 3).** 224319, 2026-11-10: the
    comeback of a cleared IL player dropped the day's add, a streamer the week plan kept to
    11-13, because the comeback took the lowest per-game value. The user ruled (Q1 b) that the
    drop is the one that leaves the queue's own score of that day highest: the week plan's score
    when a plan leads, otherwise the three weeks. The solve now chooses it
    (`moves.choose_activation`) with the day's queued moves made, of the active players and him,
    never a player the keep rule keeps, and skips a drop the season guard would refuse in a set;
    when every legal drop is refused, the season-best goes. A first choice at build on the three
    weeks; after the solve a second on the queue's score, and one more solve when it changed. The
    choice is in the moves answer and the decision entry (`activation`: `by` `week_plan` or
    `three`, `drops` of `{player, drop}`), kept in memory and read back from today's decision log
    after a restart. The comeback's steps take it while the read still shows him cleared and the
    drop active; otherwise the build's own choice.
  - **The IL room a placed claim needs (#364, items 1 and 2).** 2026-11-11: two no-drop claims
    had been placed for one open spot in 251146 and in 258332 (before #362). At the 21:00 build
    the second "fit" because `moves.feasible` counted an Out player's IL move as room, and no
    pass made that move, so the 258332 claim lapsed at 4 am. Now:
    - the fold makes the held-slot move a no-drop claim beyond the open spots needs
      (`moves.owe_held`), so that IL spot backs that claim alone, in the solve, the week plans
      and the re-judge;
    - the re-judge admits the no-drop claims by gain as before, the first on the open spots and
      the rest on the held-slot moves, and writes the move each one needs on its entry as
      `il_need` (`player`, `slot`, `at`), apart from its verdict (a claim that fits still gets no
      verdict); the next build takes it off once the room is open, so a player no longer Out
      gives no move and the claim is judged on the room it has;
    - the moves due's `il_first` lists those moves first (`placed` true, any open day's claim,
      never one judged cancel or already moved or failed that day, each player once, never
      stopped by the day's cap), and the moves passes open them on the team page with the IL
      fragment, no add page after; the 22:40 pass does so in its own `placed_il` step before
      its cancels;
    - the IL log takes a placed claim's move (`il_need`) from any open day and writes `il` on
      that entry in its own day's file; a move that lands leaves the claim placed; one that
      fails makes its cancel due at once ("its IL move failed: no spot left for it"), so the
      22:40 pass cancels it in the same pass, before the 4 am run.
    The cancel step says "no claim to cancel" when it has nothing to do (was "nothing to open").
  - **The read of a pending claim's page (#345 step 0, extension 0.11.10).** Before the executor
    may cancel a claim, the evening pass reads one claim's page once, clicking nothing.
    `GET /autopilot/claim-page/due` is due until a read is on file and never after. It names the
    first public league by id whose moves executor is not off and that has a claim placed and
    not settled in the open days' queues, with the claim's id, add and drop and my team page
    there. It is never the private league, and under STOP nothing is due. After its claims and
    Start Active, the 22:40 pass opens that page with `#pickandroll-claim-read` for thirty
    seconds. The extension (lib/claimread.js) asks the due again, follows the Pending
    Transactions box's View Details link of that claim (else the box's first) with the fragment,
    and on Yahoo's claim page (`/nba/<league>/<team>/viewwaiver`) reads:
    - where it landed and its heading and notices;
    - each form by its id, name, method and action path, each field by its tag, type, name and
      id, and its buttons and links;
    - the buttons and claim links outside the forms.

    Words are a control's label (an input button's own), paths are without their query or
    fragment, and no field's value is read. `POST /seasons/<league>/autopilot/claim-page` files
    the read with its league in `data/autopilot/claim_page.json`. A read carrying a value, a
    query, the crumb or any other key is refused (422), and the private league is refused (409).
    `GET /autopilot/claim-page` lists the reads. The read filed on 2026-11-09 (league 223259)
    showed `form#edit-waiver-form` posting to `/nba/<league>/<team>/editwaiver` with hidden
    `stage`, `claim_id`, `crumb`, `mode` and `apid`, the text field `faab`, the player's
    `a#playernote-<add>` and two submits named `s`, "Save Bid" and "Cancel Waiver". Since PR 2 the
    read puts spaces between the heading's parts, leaves out number-only notices, and leaves out
    the links back to the page's own path that are not a claim's (the player card's stats tabs).
  - **A pending claim's cancel (#345 PR 2, extension 0.11.11).** Under the league's moves switch,
    never in the private league, and only in the 22:40 evening pass, first, before its claims (the
    05:00 daily, the late pass and the pre-tip pass never cancel). A claim is due a cancel when it
    is a waiver claim placed (`claimed`), not settled, whose `rejudge` verdict is `cancel` from a
    build of today (an older verdict cancels nothing), and whose cancel never ran live.
    `GET /autopilot/cancels/due` lists each public league with one, its moves mode, my team page
    there and the entries; `GET /seasons/<league>/autopilot/cancels` gives the league's cancels
    with Yahoo's claim id (`<team>_<add>_<drop>`, 0 for an open spot), the mode, STOP and the live
    guard. Nothing is due under STOP or with the executor off. The pass opens my team page with
    `#pickandroll-claim-cancel` once per cancel, forty-five seconds each. The extension
    (lib/cancel.js):
    - on my team page takes the league's next claim not run today and follows the Pending
      Transactions box's View Details link whose `claim_id` is exactly that claim, never another;
      a claim not in the box is logged `skipped`;
    - on the claim's page checks that the URL names that claim of my team, that the one
      `form#edit-waiver-form` posts to my team's `/editwaiver`, that the add's playernote link is
      in it and that it has exactly one submit `s` labelled "Cancel Waiver"; a page not as read
      is `skipped`;
    - in a dry run, or a live league whose guard refuses, logs `would_cancel` and clicks nothing;
    - in a live league puts the press on record in the worker (refused while one awaits its log
      or after a live press that stuck), then clicks that button once (the submitter's
      `s=Cancel Waiver` goes with Yahoo's own post; no form is submitted by script and the bid
      field is never touched).

    Yahoo's `confirm`, should it ask, is answered by addpage.js on that page alone: yes only while
    the press holds its one-shot flag (`data-pickandroll-confirm-armed`, taken down at once) and
    only when the words name cancelling the waiver or the claim; any other confirm is answered no
    and the run is `not_cancelled` with its words. Every confirm's words are kept. After the press
    Yahoo's form drawn again on the claim's pages (another stage) is `not_cancelled` and nothing
    more is clicked; any other landing goes to my team page, where the box without the claim is
    `cancelled` and the claim still listed is `not_cancelled`. No box at all is `cancelled` only
    when the box listed this claim alone when my team page was read before the press (the count
    is kept on the press's record as `pending_before`) and the page shows my roster: a box that
    failed to draw while the claim stands is never taken for a cancel. Any other missing box is
    `unconfirmed` ("the box is gone but listed N claims before the press"), as is a press whose
    answer never came within two minutes. `POST /seasons/<league>/autopilot/cancel` logs the run under `cancel` in the league's
    day file. A dry run never says it pressed, a live run only in a live league whose guard holds,
    the claim must be the queue's entry's (add, drop and Yahoo id), the private league is refused
    (409), and a run carrying the crumb or any other key is refused (422). A live `cancelled`,
    `not_cancelled`, `failed` or `unconfirmed` goes on the entry as `cancel` and is never pressed
    again; `cancelled` also resolves the claim `lapsed`, so it no longer counts as pending. The
    digest says "cancelled on Yahoo at HH:MM CT" (that day and the next morning); a claim whose
    live cancel did not take, or one in a dry-run league, stays "cancel by hand", with the
    executor's word when it ran. The Queue screen's chip says the same.

  `gone` only when the page shows the add on a team (an on-team icon on the add's row, or a
  page without the form saying so); a page without the claim form is skipped "page not read",
  so the late pass retries. A pass that passes logs `would_claim` with the fields the claim
  would fill (`{action, apid, dpid, faab, submit}`, `dpid` null for an open spot), the form's other field names (the
  anti-forgery field's left out), `token` (whether the form has that field), the heading, the
  waiver date, the budget, the bid range, the adds left, my roster's can't-cut ids, the add's
  row icons and when the page was read: ids, dollars and dates only. The waiver-order table is never read. A dry run toggles, sets and submits nothing. The
  control names are the DOM read on #171 (2026-10-24); the live claim below submits this
  rendered form, so the crumb travels only in the browser's own submission.
- **The live claim (PR 3, extension 0.8.0; ruled on #171 2026-10-26).** A pass is live only in a
  league whose mode is `live` and whose `due.live.ok` holds; a live league whose guard refuses now
  logs a dry run whose reason is "live refused: <reason>". In live, on a page opened with a moves
  fragment only, an entry that passes every check above is placed:
  1. The worker puts it on record first (`moves_submit:<entry>` in the extension's local storage,
     kept across a restart); while it is there no pass submits that entry again. Claims on record
     count as placed on the league's other pages (against the day's cap, as pending claims and
     against their week's adds), and the worker takes one record at a time, refusing one past the
     cap or on an add already in flight.
  2. The page, with a user's two clicks and nothing else (extension 0.8.2; 0.8.0 and 0.8.1 clicked
     the hidden `dpid` box, which Yahoo's script never hears, and the first live pass on 2026-10-26
     placed nothing). Yahoo's add page claims in two steps: its script, delegated on
     `.add-drop-trigger-btn`, takes a click on the button beside a drop box, ticks the box, posts
     the form's first stage and swaps its reply into the page (the player cards, the drop table and
     the submit container, whose `Hidden-submit` it then removes); the reply carries the final
     button, whose click runs Yahoo's bid check and submits the form. The `submit_drop_player`
     submit is only a `<noscript>`, never in the page. So the pass:
     - clicks the one `button.add-drop-trigger-btn` whose `data-check-box-value`, trimmed (Yahoo
       pads it with a space), is the drop; none or more than one is a skip, nothing touched;
     - waits up to 15 s for the reply's three signs (the final button in the submit container, the
       container no longer hidden, and the drop picked: the reply takes the boxes away and leaves
       the drop in one hidden `dpid` field, `#hidden-field-dpid`); a reply that does not come is a
       skip naming the signs missing;
     - types the whole-dollar bid into `faab` only then, after checking it as Yahoo does (a whole
       number from $0 to the field's `data-faab-balance`), so Yahoo's check never alerts;
     - reads the form back (one `dpid` field and it is the drop, the stage the reply set (3),
       `apid` the add, the bid as typed, and the final button by its identity: still the one Yahoo
       drew, `input#submit-add-drop-button.add-drop-player-submit-btn`, shown and named
       `submit_add_player`, not the noscript's `submit_drop_player`) and clicks the final button
       once.
     The markers are a hand tick's (2026-10-26, a dry-run reading in a public league: the user
     clicked a drop's button, the emissary read the page, the user clicked Cancel).
     A skip or failure after the first click leaves the page as it is: the extension never clicks
     Cancel, the routine navigates away, and the first stage places nothing.
     **Yahoo's alerts.** Yahoo answers an error in the first stage's reply, or a bid its check
     refuses, with `alert`, which would block the tab and the routine's pass with it. On an add page
     opened with a moves fragment, and nowhere else, a page-world script loaded at
     `document_start` (`extension/addpage.js`) keeps each alert's text on the root element
     instead. An alert on the first stage's reply logs the entry `failed` with Yahoo's words
     quoted, never retried that day; one on the final click logs it skipped, since Yahoo sent
     nothing. The final button is never clicked once an alert is kept. A page the user opens by
     hand keeps Yahoo's alerts.
  3. The page Yahoo lands on, any page of the league in the same tab within two minutes, logs the
     live pass: Yahoo's words that the claim went in, the claim's View Waiver link among the
     pending transactions (its `claim_id` is `<team>_<add>_<drop>`), or the add shown with
     "pending", are `claimed` with Yahoo's message, and a sign of placement wins over any error on
     the page; an error with words in it, or the claim form back with a worded message, is
     `failed` with it. The real page, read after a claim the user placed by
     hand on 2026-10-26, is my team page (`/nba/<league>/<team>?date=…`) with "You have
     successfully created a waiver claim for … dropping …", the claim's link under "Pending
     Transactions", and red stat figures such as "(-5)" in the error classes, which are never
     errors (0.8.0's reader would have logged that claim `failed`; fixed in 0.8.2). Anything else, a confirm step included, is `claimed` with "submitted HH:MM; Yahoo's
     answer was not read: check the pending claims", so a claim that may be placed counts against
     the cap and the adds and is never submitted again; the extension never clicks twice. The
     entry's line carries the fields filled and the landed page's path and heading.
  4. A submit whose answer was never read (the tab closed, a page the reader missed) is logged the
     same way by the next pass in the league, before anything else. The record is dropped only
     once the API has the pass.
  5. **The landing settled (#341, extension 0.11.8).** On 2026-11-07 a claim in 223259 landed on
     the claim form's own action path (`/nba/<league>/<team>/addplayer`) under the heading
     "Subscribe in the app", no words of Yahoo's read, and was logged `claimed` with its answer
     not read; it was never placed (its player sat on IL cleared to play, Error 845). A claim that
     goes in lands on my team page, so a page on the form's action path with no sign of placement
     is `failed` ("Yahoo stayed on the claim form (<path>, "<heading>"): not placed", Yahoo's
     words quoted when there are any). That answer, and one not recognised on any other page, is
     settled before it is logged: the worker keeps the first read on the submit's record
     (`moves_settling`, the record's time unchanged) and the tab goes to my team page, where the
     "Pending Transactions" box decides. The claim's line in the box (or its View Waiver link) is
     `claimed`; the box shown without it is `failed` "not among Yahoo's pending transactions",
     with the first read's reason beside; no box says nothing, and the first read's answer stands
     (`failed` on the form's path, `claimed` with its answer not read elsewhere). The run's
     `controls.landed` keeps the words read (`path`, `heading`, `form`, `notes`, `errors`, the
     bids) and, after a settle, the first page's read under `first`. A record past the landing
     window that holds a first read is logged with that read's answer. The routine's browser
     reads its tab's address every half second while a page opened with one of the extension's
     fragments waits, and screens each arrival on the form's action path once
     (`data/routine/screens/claim-form-*.png`: never committed, never posted). The extension has no
     capture permission and asks for none.

  Held back in live: free-agent adds (the "Add Player" page; a follow-up builds that form once the
  dry run has logged one) and an open spot whose page does not say "You currently have N empty
  spot(s) on your roster": it is skipped with "open spot, read only: the page does not say it has
  an empty spot", nothing on the page touched, and the skip stays due. Since #214 PR 4 (extension
  0.9.2) an open spot whose page says so is submitted, as step 0b read Yahoo's page (2026-10-27):
  no drop box ticked, the one bid field typed and read back with the stage (2) and the add's
  `apid`, then Yahoo's one visible "Add … now, don't drop anyone" button (`input.button-no-drop`,
  `submit_add_drop`) clicked once. The click is the submit; Yahoo lands on my team page with the
  claim pending and no confirm page. The landed reader finds the claim by its id
  (`<team>_<add>_0`) and its bid on the pending line ("Bid $N for …", none at $0): at step 0b a
  bid typed as $2 landed at $0, so a claim placed at another bid than the queue's is logged
  `claimed` with "placed at $N, the queue's $M: edit the bid in Yahoo's pending claims", and never
  submitted again. The side panel's links say "claim: …" where opening one places the claim. Nothing in the build or its tests reaches Yahoo; the first live
  claim is the user's own switch, after the Chrome reload to 0.8.0.

  **The landed bid (#239, extension 0.10.1).** The 0.9.2 reader never read a bid: Yahoo starts each
  pending line with an icon glyph (a private-use character), so the link's text never began
  "Waiver N (" and every live claim logged `landed.bid` null. The landed page now reads the bid
  off the team page's "Pending Transactions" box, found by its heading. The claim's line is the
  View Details link whose `claim_id` (`<team>_<add>_<drop>`) names the entry's add and its drop, 0
  for an open spot, so two claims for the same add read apart. Its words, less the glyphs, read
  "Waiver N (date): Bid $N for …, Drop …"; a matched line with no "Bid $" is $0. No box, no
  matching line, other words or two matching lines at two bids is null, which means "not read":
  never $0 and never a mismatch, and the Queue card says "bid not read". The link's own text
  stays the second reader: when the two differ, the box's bid wins and `controls.landed.bid_link`
  keeps the link's, so the runs show whether that reader is ever right. A bid other than the
  queue's stays `claimed` (the #171 ruling: a placed claim never frees its place and is never
  submitted again), with the reason to edit it in Yahoo and the Queue card's bad tone.
- **The IL move first (#214; PR 1 the API and the web, the extension's move in PR 3 after step
  0, the user's own move by hand read on the page).** A `held` add with no drop waits on its held player's
  move to his held slot: Yahoo's add page has no IL control, so the full roster shows a drop list
  and the claim skips. `GET …/moves/due` carries `il_first`: for each due entry with basis `held`,
  no drop and a `held_move` to `IL` or `IL+`, its held player once (in the queue's order), unless
  he was moved to the IL today, the entry's IL move failed today, the add has a claim open, or the
  entry's week has no adds left; none past the day's cap, and none in an answer that is closed
  (off, STOP, private, another day, no queue). Each item is `{entry, player, slot, accepts, date,
  tip, page}`: `accepts` the statuses the slot takes (`season.moves.HELD_ACCEPTS`: IL O and OFS,
  IL+ also INJ and GTD, #342), `date` the team page's day, today unless his NBA team's tip-off today has passed
  (today's page is locked: tomorrow's), `tip` that tip-off (null when the day's schedule copy does
  not know it) and `page` the team page of that day. The routine opens each item's team page before the
  league's add pages, in the moves executor's mode. The run is `POST /seasons/{league}/autopilot/il`
  (`ILRun`: `day`, `mode`, `trigger`, `outcome` of `would_move`, `moved`, `skipped`, `failed` or
  `stopped`, `reason`, `entry`, `player`, `from_slot`, `to_slot`, `dated`, `page`, `controls`,
  `landed`, `message`, `extension`), logged under `il` beside `moves` in the league's day file.
  Refused, beside the moves pass's own rules (private, STOP, off, a live run outside live or
  under a guard that refuses now, a crumb with 422): a live run that says `would_move`, a dry run
  that says `moved`, a run that does not name its entry, player and slot, an entry not in the
  day's queue or not a `held` add with no drop, a player or slot other than its `held_move`, a
  `would_move` or `moved` for a struck or unqueued entry, a player moved to the IL already that day,
  and an entry whose move failed that day. A live `moved` or `failed` goes on the queue's entry as
  `il` (`{outcome, at, reason, message}`); it is never the entry's outcome and never moves its
  place, so the claim is still due. The run goes to the open moves pass under `il`, apart from its
  claims, and leaves the league not done (its add pages come after); the pass's view carries the
  IL counts (`il`, null before one). The queue's payload and the Queue card carry each entry's
  latest IL run (`il_pass`) and the card today's runs (`il_today`); the Queue screen's State says
  "would move <player> to IL first", "moved <player> to IL <time>" (with the date when it was
  tomorrow's page) or the skip's reason after the claim's state.

  The extension's move (ext 0.9.1, `extension/lib/ilmove.js`, from step 0's read: the swap saves
  on its own, there is no Save step) runs on the item's team page opened with an IL fragment:
  `#pickandroll-il` (`routine`), `-il-late`, `-il-evening` or `-il-panel` (the side panel's due
  list links an entry behind an IL move to its team page, "move: …" in live). Any other visit runs
  nothing. A run drops the fragment, posts the page, reads `moves/due` fresh and takes the item
  whose `page` is this page (my team, the item's date); none logs nothing:
  - under STOP it logs `stopped` (no entry) and the tab stays;
  - the page checks: the swap manager editable, the player once on the page, his slot one visible
    label button (`span.pos-label[role=button]`) in an editable row and not IL / IL+ already, his
    status one the item's `accepts` lists (#342: the code in his row's `span.ysf-player-status`, as
    the season parser reads it, logged as `controls.status`; a status that changed since the build,
    O to Q, skips "no longer eligible for IL (status Q)", or "(no status)", since Yahoo then shows
    no held slot), an empty editable row with a label of the item's slot; a failed check logs
    `skipped`. A skip is not kept on the entry, so a later pass reads the page again, and the next
    build re-derives the claim from the status it reads (no held move, so a drop);
  - a dry run, or a live league whose guard refuses now, logs `would_move` and clicks nothing;
  - live: the move goes on record in this browser before any click (`il_move:<entry>`), never
    made twice that day. The run clicks the player's label once, waits up to 5 s for exactly one
    visible label of the slot in an empty row, reads it again and clicks it once; Yahoo saves on
    that click. It waits up to 10 s for the save notice (`.rostersave-msg.saved`, "All changes
    saved", one that was not on the page before) with the player's label now on the slot:
    `moved` with Yahoo's words; Yahoo's error, an alert (kept as text) or no answer log `failed`,
    never retried. The hidden Save button and fallback selects are never touched;
  - a move on record whose run never reached the log is logged by the next run as `failed`
    "clicked; Yahoo's answer was not read".

  After any logged run but a stop, the tab goes to the entry's add page with the moves fragment
  of the run's trigger (the ruling on #214: the routine opens one link per `il_first` item and
  the add pages of the due entries without one). There the claim reads the page again: an open
  spot (no drop section, or Yahoo's "You currently have N empty spot(s) on your roster" with the
  drop table beside it) is the open-spot claim, submitted since PR 4 (ext 0.9.2); a
  full roster after a move this browser made on a later day's page logs `skipped` "move dated
  <day>, claim waits", and the morning pass retries.
- **The held drop first (#221 part 3, ext 0.10.0; step 0c read 2026-10-30, amendments on #221).**
  A churn (`basis: churn`: the add Z, the held player H it drops, `held_drop {player: H, slot}`,
  and `held_move`, the active player Y moved into H's slot, null when an active spot is open) is
  one Yahoo chain: H dropped on his own on the drop page, then Y's IL move (above), then Z as an
  open-spot claim. Its add waits for H's drop: until a live run says `dropped`, the due route
  holds the entry (`held`, `waits` "waits for its held drop", or "its held drop failed: not
  claimed today" / "… unconfirmed: …"), lists it in neither `entries` nor `il_first`, and lists H
  in `drop_first`: `{entry, player, slot, add, page}`, `page` my team's drop page
  (`/nba/<league>/<team>/dropplayer`), for each due churn (queued, not struck, no outcome, its
  week plan's earlier steps landed, its add not claimed, an add left in its week), H once, never a
  player the keep rule protects, none in a closed answer. Once H is dropped the entry is due with
  `drop: null`, behind Y's IL move when it has one, and its claim and IL run are taken as an
  open-spot claim's; a claim naming H as its drop is "another move" then. The run is `POST
  /seasons/{league}/autopilot/drop` (`DropRun`: `day`, `mode`, `trigger`, `outcome` of
  `would_drop`, `dropped`, `skipped`, `failed`, `unconfirmed` or `stopped`, `reason`, `entry`,
  `player`, `page`, `controls`, `landed`, `message`, `extension`), logged under `drop`. Refused,
  beside the moves pass's own rules (private, STOP, off, live outside live or under a guard that
  refuses now, a crumb with 422): a live `would_drop`, a dry `dropped` or `unconfirmed`, a run
  that does not name its entry and player, an entry not in the day's queue or not a churn, a
  player other than its held drop, a protected player, a `would_drop` or `dropped` for a struck
  or unqueued entry, a player dropped already that day, and a retry after `failed` or
  `unconfirmed` that day. A live `dropped`, `failed` or `unconfirmed` goes on the entry as
  `drop_run` (`{outcome, at, reason, message}`), never its outcome or place; `failed` and
  `unconfirmed` hold the add all day. The run goes to the open moves pass under `drop`, apart
  from its claims; the queue's payload carries each entry's latest drop run (`drop_pass`) and the
  Queue card today's (`drop_today`).

  The extension's drop (`extension/lib/drop.js`) runs on the drop page opened with a drop
  fragment: `#pickandroll-drop` (`routine`), `-drop-late`, `-drop-evening` or `-drop-panel` (the
  side panel's due list links each `drop_first` item, "drop: …" in live). A run drops the
  fragment, reads `moves/due` fresh and takes the first item this browser has not run that day
  (one drop page serves every churn of the league; a live drop submitted or sticky that day, or a
  run of the same mode by the same pass, rules an item out); none logs nothing:
  - under STOP it logs `stopped`;
  - the page checks: the form (`form#add-drop-players-form`) at stage 1, exactly one visible row
    button `button.add-drop-trigger-btn` whose `data-check-box-value`, trimmed (Yahoo appends a
    space), is H's id exactly (never a prefix), his row's name link, no drop box ticked; a failed
    check logs `skipped`. The hidden `dpid` box is never ticked by us;
  - a dry run, or a live league whose guard refuses now, logs `would_drop` and clicks nothing;
  - live: the run clicks H's row button once; Yahoo's script posts the first stage and draws the
    form again in place. Within 15 s the confirm must read `stage=2`, one hidden `dpid` equal to
    H and one visible submit `input#submit-add-drop-button[name=submit_drop_player]` whose value
    is "Drop <their name>" (the name read from their row). Both names are compared in Unicode NFC, and
    a row's short name matches the confirm's full one: Yahoo writes a long name on the roster row
    with its first initial ("Y. Konan Niederhäuser" for "Yanic Konan Niederhäuser"), so the
    words after the first must be the same and the first word must begin with the initial
    (#514, extension 0.11.16). Anything else, or an alert (kept as text),
    is `failed` "stopped before the submit: …" with the page's words, and nothing is submitted.
    Otherwise the drop goes on record in this browser (`held_drop:<league>:<entry>` since 0.11.9,
    #346; a record under the old `held_drop:<entry>` key still holds its own league, and moves to
    the new key when its run is logged), the confirm is read
    again and its submit is clicked once;
  - the page Yahoo lands on (my team page) logs the run: `dropped` when its `_global_alerts`
    carries errno 933 saying he was dropped, or the notice "You have successfully dropped …";
    otherwise `unconfirmed`, never `dropped`. A submit on record whose run never reached the log
    is logged by the next visit as `unconfirmed` "submitted; Yahoo's answer was not read".

  After a logged `dropped` the tab reads `moves/due` again and goes on with the run's trigger:
  to the entry's IL move (its `il_first` page and IL fragment) or, with no IL move behind it, to
  its add page with the moves fragment. The routine opens the drop page once per `drop_first`
  item, before the league's IL and add pages.
- **The mode, the log and the live guard.** `armed.json`'s `moves` key and `moves_cap`, like the
  lineups'. A pass is `POST /seasons/{league}/autopilot/moves`, logged under `moves` beside
  `lineup` in the league's day file. A live pass sets its placed, failed and gone outcomes on the
  queue (`claimed`, `added`, `failed`, or `gone` when another team had the add first; none of
  them is retried that day); a live skip and a dry run move no queue outcome, so those entries
  stay due for the late pass (and, in a dry run, the next day's). Refused: a crumb (422); a dry
  run that claims, a live pass outside live or under a guard that refuses now ("live refused:
  …"), a live pass that says `would_claim`, an entry not in the day's queue, struck, already
  executed, failed or gone that day, or naming another move, and anything but a stopped pass
  under STOP or with the mode off (409). `live` waits for dry-run passes on seven days, two of
  them checked: a pass that opened the add page and logged its controls for at least one entry (a
  pass that found nothing due is a dry-run day, not a checked one). The seven and the two are
  defaults: `data/autopilot/executor.json`'s `live_after: {dry_run_days, checked_days}`, read at
  request time, sets either (a whole number of at least 0; the master sets it on the user's word,
  and the dashboard's execute-time Set keeps it). The guard's reasons name the counts in force; the
  lineup executor's has its own key, `lineup_live_after` (#170 PR 3, above). The
  queue's payload and the Queue card read each entry's latest line of the day and the day's tally
  from this log (#200, above), as the digest does.
- **The digest.** A Moves section: the latest queue's entries queued and struck, the last day's
  entries would-be-claimed (or claimed), skipped, failed and gone, then a line per league only for
  a skip, a failure or a claim placed with a reason (its answer not read), and the IL moves made
  (or that would be made) for open-spot claims with an IL skip or failure on its league's line
  (#214); under STOP the line says nothing runs. The Queue screen's State column shows a placed claim's reason beside it.

## 3. The weekly loop

Times are Central, the routine host's clock for every timer (`docs/OPS.md`; the host itself runs on
UTC). The routines are `scripts/routine.py`'s, run by systemd timers on the host from the VM move
(#225; until the cut-over the host ran them in dry run while the Mac stayed live, and until #306
the private league's solve was left out there with `--skip-solve 31822`, `docs/OPS.md` §1 and
§4); their steps are the master's to change through pull requests, never edited on the host.

| when | what | exists |
|---|---|---|
| daily 05:00 | Basketball Monster exports, public refresh, breakout digest on #99 | yes (`pickandroll-routine@daily`, window 05:00-06:20) |
| daily, after the refresh | the moves solve per league writes its decision-log entry (#125; one entry per routine call, from the kept answer with its `built_at` when a page look solved it first, #240; a page look is never logged); the lineup for today and tomorrow is set; the leagues a comeback dropped a player in (#360), or where a live lineup step moved a player across the IL line (#415: a return from IL or IL+ with no drop fills a spot the solve counted as open, a move to IL opens one), are solved again, and the step's detail names each league's reason; the queue is built from the armed leagues' recommended sets | phase 1, 2 |
| daily, after the refresh | the inputs check (#551, step `inputs`, `GET /seasons/inputs`): the step fails when the return dates' weekly export is over 24 hours old, when a day with games that ended over 24 hours ago has no box-score file, or when the NBA schedule's last good check is over 24 hours old (#556); its detail also names what the day's schedule check changed | yes (the daily only) |
| daily 09:15 | the moves pass opens the due entries' add pages, less what the user struck (the day's execute time, 07:00 Central unless the user set another, has passed; the user's is 09:00, so the timer fires at 09:15, the Mac's own 09:14 mirrored, and the window opens at 07:45 for a run by hand); the late pass at 15:00 catches the rest | yes (`pickandroll-routine@morning`, fires 09:15 Central, window 07:45 to 14:30, and `pickandroll-routine@late` at 15:00, window to 20:30; a league places its claims once the user switches it live, #171 PR 3; the routine opens, names each opening and closes its pass record, #201) |
| daily 21:00 | the evening build (#209): refresh, re-solve, the queue rebuilt | yes (`pickandroll-routine@evening-build`, window 21:00-21:30) |
| daily 22:40 | the evening pass opens the evening's pages, hard stop 22:58 | yes (`pickandroll-routine@evening-pass`, window 22:40-22:58) |
| Monday 06:00 | the recorder writes last week (#97) | yes (`pickandroll-routine@monday`, window 06:00-12:00) |
| Monday, after the recorder | the scorecard (#126): last week and YTD, projected against actual, posted on #127 | phase 0 |
| Monday, after the scorecard | the hill-climb step (section 6): the verdicts due and at most one change applied, the comment posted on #127 | yes (#152, `scripts/season.py monday`); the Monday routine runs it from 2026-10-26 |
| Monday, then | the week's first queue is built under the new setting, before the first claims | phase 2 |
| a game day, an hour before the first tip-off (and the late slate's) | the pre-tip pass for the private league (#355): Basketball Monster's rest-of-season and this-week exports, its pages, its solve, its suggestions pushed to the user privately; then the public leagues' same-day lineups (the late pass's lineup step, moved here while the pass is on) | yes (`pickandroll-routine@pretip`, every five minutes 09:00-20:55; off until the user sets `pretip.enabled`) |
| a game day, 25 minutes before each distinct tip-off | the status check (#560): one read of Yahoo's player pool; the private league's news pushed; the lineup page of each public league whose lineup it changes | yes (`pickandroll-routine@tipcheck`, every five minutes 09:00-22:55; off until the user sets `tipcheck.mode`) |

**The inputs check (#551, #556).** A refresh that cannot read an input goes on with the copy it
has, so a source that stops answering used to show only as a note. The `inputs` step names each
stale input, its age and its last error (`HTTP 403`), and the daily exits failed, which alerts as
any failed step does. The three inputs: the return dates (Basketball Monster's newest weekly
export, pulled within 24 hours), the box scores (still ESPN's, refused to the host since
2026-12-02) and the NBA schedule (checked against Hashtag Basketball within 24 hours;
`docs/ADD_DROP.md`, "The schedule check"). When that check changed a day, the step's detail names
the day and the teams, whether or not an input is stale. It stops nothing: the solves, the lineups, the queue and the digest run after
it on the copies there are. It asks once for every league, in the daily alone, and it is not one
of the marker's steps, which the watchdog reads: one alert a day at most. A day without games
needs no box scores; a past day the schedule has no copy of counts as one with games.

**A tip-off nobody knows (#556).** The schedule check adds a team to a day without a tip-off time,
since its source has none. Until the day is over:
- *The lineup steps* treat its players like any other: recommended, moved and started, `tip` null,
  never skipped for a game begun. The page's own lock is the last word: a player whose game began is
  locked there, and the extension leaves that group as a skip.
- *A comeback that needs a drop* waits when the player's or the drop's team is one, because a drop
  cannot be taken back. It is under `skipped` with its reason and `waits`, which the run's report
  names in the league's line, the moves pass in its `comebacks` step and the digest in its comeback
  line. A comeback that needs no drop does not wait, nor does the move after a drop already made.
- *The IL moves* go to today's page, as for a day whose copy has no tip-offs.
- *Start Active* stays held all day by a sit of its player (`sits` with a null `tip`), since that game
  may not have begun.
- *The pre-tip pass* times its slates on the tip-offs known. A day with games and none known has no
  slate: the check answers "no tip-off is known for today's games", the private league gets no
  pre-tip push that day, and the late pass sets the public lineups.

**The pre-tip pass (#355).** The 05:00 copy of the week's games is hours old by the first
tip-off of the private league's day, and its adds are same-day. A check every five minutes from
09:00 asks `GET /autopilot/pretip/due`, which reads today's tip-offs from the schedule copy and
the knobs under `pretip` in `data/autopilot/executor.json`: `enabled` (false until the user
says so; the flip is made on the host after an update, on the user's word only), `lead_min`
(60), `late_slate` (true), `late_gap_min` (150: the late slate is the first tip-off at least
that long after the first one) and `latest_start` (20:40, so no full pass runs into the 21:00
build). A slate is due from its tip-off less the lead until fifteen minutes before it. A check
with nothing due is refused: no browser, no lock, no report. A due slate runs the two exports
(this week under the daily's Sunday rule, so Sunday's games come from Saturday's copy), the
private league's pages and lineup pages, its solve, then `GET /seasons/<private>/pretip`
(names and teams only, never a Basketball Monster number), pushed to the user's ntfy topic,
the one `ops/vm/alert.sh` uses, read from the user's own file and never written to the repo;
never to #99, whose drops would name the private roster. The Moves card names the exports in
force by their pull time on the Central clock, in every league.

Each attempt is logged on the day file `data/routine/pretip/<date>.json` (`POST
/autopilot/pretip/runs`). A slate is done only once an attempt's solve and push both completed
(a late slate whose recommended set is the one pushed for the first slate, with no obvious item
open (#565, below), needs no push; a first-slate set that never reached the user is pushed again). A lock skip, a crash or
a failed push leaves it due, so the next check tries again until fifteen minutes before the
tip-off; an attempt that solved and only failed its push is retried as a push alone, opening
nothing. A slate whose window passes without it done fails the next check once, with an alert
naming it, and is logged `missed` on the day file. The day then keeps the daily's lineups and
the 05:00 suggestions. Suggestions only: the pass clicks nothing in the private league.

**The same-day lineups in the slates (#355 PR 3, the user's ruling 2026-11-09).** Each slate's
pass, first and late, ends with the public leagues' same-day lineup step, after the private
league's solve and push. It is the late pass's step as it was: the same pages, fragment
(`#pickandroll-lineup-late`), trigger (`routine_late`), pass record and extension, the same
modes and live guard (`lineup_live_after`, the per-league switches), then the re-solve and the
light of the leagues it opened. The pass check counts only the runs logged since the slate
began. A player whose game began is never moved: the steps leave out each group that holds
him, under `skipped` with the tip-off reason, and the run logs that reason, which is a skip and
never a failure (the late slate, and weekend days with early games). The private league stays
suggestions only. A slate's lineups run once: the attempt is logged again with `lineups_at`
once its lineup step ran, and a retry after a failed solve or push leaves them out with the
reason. A push alone, or a slate skipped for the lock, sets no lineup; the next full attempt
does. While `pretip.enabled` is on and today has a slate, the late pass at 15:00 leaves
its lineup step to the slates, and its moves and Start Active run as before. With the pass off,
no schedule copy, no game, or a due route that does not answer, 15:00 sets the lineups as it
always did. The daily's set for today and tomorrow (05:00) stays the baseline in every case.

Each slate names itself in the fragment (#560, extension 0.11.21): `#pickandroll-lineup-late@first`
or `@late`. The extension sets a league's lineup for a day once a pass, and until then it told
passes apart by trigger alone, so a late slate read as the first slate's second run and was
refused. The run on record and its log now carry `slate`, and a comeback's chain keeps it from
page to page. A second run of the same slate is still refused.

**The status check before each tip-off (#560).** A player ruled out after the last pass used to
stay in the lineup until the next one. The check looks once more before every distinct tip-off
time, at my players whose games have not begun.
- *The knobs* are under `tipcheck` in `data/autopilot/executor.json`, read at request time:
  - `mode`: `off` (the default); `watch`, which reads and logs what it would do, opens no page and
    pushes nothing; `on`.
  - `lead_min` (25) and `until_min` (5): a tip-off's window runs from 25 to 5 minutes before it.
    Tip-offs whose windows are open together share one check.
- *The read* is one request, Yahoo's player pool, the same players for every league. No export, no
  refresh and no solve. It takes its turn on the Yahoo pacer and tries once.
  - A rate limit it meets holds every paced Yahoo read for a minute, or for Yahoo's `Retry-After`
    when that is longer; over two minutes, the reads are refused until it ends instead.
  - After any rate limit the check reads nothing for the fifteen minutes of a cool-off, whatever
    tip-off's window is open; one that passes is reported missed as usual.
- *News* is a player of mine who went out, or was cleared, since the last read of my team's page.
  Going from healthy to game-time decision is none, nor is a player whose game began. The day file
  keeps when the pool first showed each one. A league without news is not judged and not opened.
- *A public league* with the lineup switch live: the lineup is worked out in memory on the pool's
  statuses, by the rule of every other run. Its page is opened only when that leaves a step to
  set, or a cleared player to take off the IL into an open spot (a full roster does nothing).
  - The page (`#pickandroll-lineup-tip@<HHMM>`, trigger `routine_tip`) runs the lineup executor
    with all its guards: it reads the page again before any click and never moves a player whose
    game began. No add and no drop, a comeback's included.
  - After a player comes off the IL the league is looked at once more, since they may start now.
- *The private league* gets one push: who is out or cleared, the changes to make in order, or that
  nobody on the bench can take the spot. A bench player who is out is no push. The same news is
  never sent twice, and news that reverses it is sent. Nothing is clicked.
  - When the bench does not make up the game, a same-day pickup is added: a free agent whose game
    tonight has not begun, who is not out and who fits an open slot, with the drop. It is the best
    on the queue's own score that passes every check a queued move passes. It gives the week's
    started games before and after, and says in words whether the gain is games or per game. When
    none passes it says why. A pickup that takes over a minute follows as a second message.
  - Once the matchup was read after 19:00 Eastern the week counts from tomorrow. The push then
    names the best bench player who fits, and no pickup is judged.
- *It gives way to every other run.* It waits three minutes for the browser, opens pages for six
  minutes at most, and is ended after nine. It opens none from 20:55 to 21:15, while the evening
  build exports, nor from 22:38, before the evening pass. The build closes its browser once its
  exports are over.
- *A check that did not complete* (a read that failed, a busy browser, a page that logged no run, a
  push that failed) is tried again every five minutes inside the window. A window that passes
  without a completed check is one failed step and one alert, and is not said again.
- *The day file* is `data/routine/tipcheck/<date>.json`: the attempts, each tip-off's end, the
  changes and what the user was told. `fields.json` beside it has the names of the pool's fields
  the app does not read, each logged once, never a value: a "not starting" flag would show there,
  and nothing acts on it.

**The private league's obvious list (#565).** A player healthy again sat on the IL while the pre-tip
push listed adds and drops alone, and the game was lost. The list is what the user would fix at a
glance, made from the Lineup view (`season_obvious.items`). Warnings only: nothing is clicked.
- *What is on it*, those that cost a game today first:
  - a player in a held slot whose status no longer fits it, with their next game and the drop the
    model would make;
  - a starter who is out, or whose team has no game today, while a bench player with a game can take
    the spot, moving others over when that is what it takes;
  - an empty starting spot a bench player with a game can take;
  - an active player whose status fits an open held slot.
- *What is not*: a healthy starter with a game is never benched for it, a sit the lineup chose is
  left alone, a player whose game began stays, and so does one whose week has no game left by the
  weekly export's count (starter or bench). A player activated by hand since the roster was read is
  not asked for again when a newer page of the team shows it.
- *It opens the pre-tip push*, under "Do first:". The moves below it are solved as if this week's
  comebacks and their drops were made, and the push says so, naming each. While an item is open the
  late slate is pushed even when its moves are the first slate's. The tip-off check's push opens
  with the held-slot items its own news does not cover.
- *A push of its own*, at high priority, for the items that cost a game today: every lineup spot,
  and a cleared player only when healthy (no status, or P), with a game today that has not begun,
  and not one the model would drop. One still Questionable is on the list and gets no push.
  - The daily sends it after its solve; ntfy holds it until 07:00 Central. The pre-tip check
    (every five minutes, 09:00 to 20:55) sends it otherwise: after a due slate's pages are read,
    else on the last roster read. It does so with `pretip.enabled` off and under STOP, which holds
    clicks and not warnings.
  - An item is pushed when first seen and once more inside the last hour before its tip-off, half an
    hour apart at least, never a third time that day. One first seen inside that hour gets one push.
  - A push that failed is not counted as sent: the next check tries again.
- *The knob* is `private.warn` in `data/autopilot/executor.json`, read at request time: `on` unless
  it says `off`, which also takes the list out of the other two pushes.
- *The routes* are `GET /autopilot/private/warn` (the items, and the push due now) and `POST
  /autopilot/private/warn/runs`. The day file is `data/routine/warn/<date>.json`: when each item was
  sent, and every attempt. The run report's `warn` step has counts and no names.

**The private league's approvals (#565).** With `private.approve` on, a healthy player held on the IL
who has a game today, and whose return needs a drop, becomes a request the user answers from the
phone. It ships off, and off means nothing is asked, shown or served.
- *The request* (`season_approvals`, `season_approve_run`) names one transaction: the player, the
  slot, the status, and up to three drops, the model's first and then the next two it would choose.
  Each drop has its own one-time code.
  - Never offered: a player on Yahoo's can't-cut list or the user's keep list, one whose game began,
    one whose tip-off is not known, or a drop the season guard refuses.
  - It ends at the player's tip-off. No answer means nothing happens.
- *The push* names the transaction and what happens to the lineup today, at high priority. It goes
  when the request is made, and once more about half an hour before the end. The daily's is held
  until 07:00 Central. It takes the place of the player's warning. It has no code, no button and,
  by default, no link: it says "open the app: Approvals", an entry on the landing page while
  approvals are on. Only when the user has put the app's address in `app_url` on the host does a tap
  open the page (`docs/OPS.md` section 2a).
- *The page* fetches the codes itself and sends the answer back in a POST. Opening it approves
  nothing, so a link preview cannot. It then shows what became of the request, and the result is
  pushed too.
- *An Approve is refused* when the code is not the request's, when it was answered or ended before,
  when STOP is on, and when the roster last read no longer shows the slot, the status or the drop.
- *The run* is the comeback's chain (section 2), with the request's id in every fragment
  (`#pickandroll-lineup-approved@<id>`, trigger `routine_approved`, extension 0.11.22):
  - my team page is read, the drop is made, the page is read again, the player goes to the bench,
    and then starts today in an empty spot or for a starter who is out or has no game;
  - no healthy starter with a game is benched for it. With no such spot the player stays on the
    bench, and the push and the page say so beforehand;
  - Start Active Players is never pressed there: it would write over the lineups the user set.
  - `GET /seasons/{league}/lineup/steps?approval=<id>` serves the steps, read again before every
    click: the switch, STOP, the request's state, its end and the roster. Every other route still
    answers that the private league is never touched.
- *When it does not finish*, the request stays approved and is run again the next minute, five runs
  in all. A drop that landed without the player's return is pushed at once at high priority; only
  the return is tried again, and nobody else is dropped. Yahoo's refusal of a drop ends the request
  with its words.
- *The timer* (`approve`, every minute 07:00 to 22:59) starts its unit only while an approved
  request waits: the API keeps the file `data/autopilot/approvals/run` for as long as one does, and
  removes it when the request is done, refused or ended. The run waits two minutes for the browser's
  lock, then leaves the request for the next one. Under STOP it is refused. A failure of its own is
  alerted once and then every half hour.
- *The day file* is `data/autopilot/approvals/<date>.json`, readable by its owner alone since it
  holds the codes. The run report's `approvals` and `settle` steps have counts and states, no names,
  and the public digest leaves the private league's comebacks out.
- *The routes* are `GET /autopilot/private/approvals` (never cached), `POST .../check`, and `POST
  .../{id}/answer`, `/pushed` and `/settle`.

**The private league's safe lineup fixes (#565).** With `private.lineup` on, the app makes the
obvious changes that drop nobody and that the user can undo (`season_fixes`). It ships off. The
pre-tip pass makes them, each slate, once the league's pages are read and before the approvals, the
warning and the solve, so those start from the roster as fixed.
- *What it changes*, in this order, one page run each, six at most in a pass:
  - an active player who is out goes to an open IL slot;
  - a healthy player (no status, or P) comes off IL to the bench when a roster spot is already open;
  - a bench player with a game starts in an empty spot, or for a starter who is out or has no game.
- *What it never does*: drop, add or trade anyone, press Start Active Players, bench a healthy
  starter with a game, or put a player who may still play on IL.
- *What it leaves alone*:
  - a day with a sit on record, the whole day;
  - a player whose game began, or starts at a time nobody knows;
  - a player whose comeback the user was asked about, and everything while an approved one runs;
  - more injured players than open IL slots: who goes is the user's choice.
- *Once a day.* A change made, or clicked and not confirmed, is not made again that day. Once the
  user benches a player a fix started, no more spots are filled that day. A run that clicked nothing
  is tried again ten minutes later at the earliest, three runs in all.
- *The run* is the lineup executor's (section 2) on its own fragment, `#pickandroll-lineup-fix@<id>`
  (trigger `routine_fix`, extension 0.11.23).
  - The page is posted, then `GET /seasons/{league}/lineup/steps?fix=<id>` builds the steps again
    from that post, and again before the click: the switch, STOP, the roster and the statuses.
  - Yahoo lists IL among a player's slots only when it takes them there, and the page's check needs
    that too.
  - Today's page is read again after the run, so the next fix and the warning see the result.
  - Without a fix's id, every route still answers that the private league is never touched.
- *A run cut short after the click* loses nothing. Each look first reads today's open fixes from
  their logs: a change made is recorded and pushed, and is not made again. One whose log never came
  counts as made once its item is gone, and its push says it was not confirmed. The pre-tip check
  asks for such a push every five minutes, with no slate due, under STOP and with the switch off
  since. That look clicks nothing.
- *The push*, at high priority, says what moved and why. A click whose result was not read says so and
  asks the user to look. A change that was not made is not pushed: the warning still covers it.
- *The knob* is `private.lineup` in `data/autopilot/executor.json`, read at request time: `off`
  unless it says `watch` or `on`. `watch` opens the page and logs what it would set; it clicks nothing
  and pushes nothing. STOP stops both; only a push still owed goes out. The pass runs only while
  `pretip.enabled` is on.
- *The day file* is `data/autopilot/fixes/<date>.json`. The run report's `fixes` step has counts and
  no names. The routes are `POST /autopilot/private/fixes/check` (the next fix, and the pushes),
  `.../owed` (the pushes alone), `.../{id}/settle` and `.../{id}/pushed`.

**The browser profile's lock (#355).** Every routine takes `data/routine/browser.lock` (`flock`)
when its browser launches and gives it back at close; the process ending gives it back too. The
pre-tip pass waits fifteen minutes for it, then skips and stays due; the tip-off check (#560)
three, then skips and comes again; every other run waits
twenty minutes, then fails its browser steps with an alert naming the holder; the evening pass
never waits past its 22:58 hard stop.

## 4. The strategy rule (user, 2026-10-22)

"It is fine to add/drop fringe players based on having only 2 games when a waiver option has 4
for example, but it doesn't make any sense to sacrifice the season by dropping a net positive
player that's better than any waiver pickup just because he plays few games or has an injury
for 3 or 4 weeks (should be IR spot for him). So you will have to figure out who to add/drop
from IL if the IL spots are full also."

In the model's terms, carried by #124:

- A rostered player is **protected** when he is net positive (his rest-of-season per-game value
  is above the pool's average under the league's scorer), the best available add's value does
  not beat his by the protection floor or more (section 6; a higher floor protects more, #164),
  and he returns this season (an Out For Season player,
  one whose return date is after the league's last day (#556), or one listed INJ, SUSP or NA with no return date, is not protected; an O without a date returns
  next Monday). Both values are Basketball Monster's rest-of-season line whatever system the solve
  runs on: Yahoo's values are week projections. A protected player is never a drop candidate on
  any horizon or strategy weight, whatever his games this week and whatever his absence. The
  three-week horizon and the season extrapolated from it value a player out three weeks at about
  nothing, so the rule is a forced keep, not a value term (ruled 2026-10-22).
- A protected player who is out goes to IL when Yahoo's rule makes him eligible (Out or Out For
  Season; see `docs/ADD_DROP.md`) and a slot is open. The stash is worth it when the freed spot's
  best add over the horizons beats what he gives after his return; the engine shows both. Several
  eligible players for fewer open slots: the latest to return goes first, roster order breaks ties.
- A player's value net of return is (his per-game value above an empty line, under the scorer
  that valued him) times his games from his return to the season's last day, from the schedule
  where it is read and his team's rate over the read days where it is not. It is shown for every
  protected player who is out, so a long absence's cost is visible, and it ranks the IL.
- When the IL is full, the engine says who leaves it, only while an active player is eligible for
  the slot: a cleared occupant first (activated, the weakest active player dropped), else the
  occupant with the least value net of return, dropped. The ranking governs on the IL even for a
  protected occupant, who is marked as such there; the executor still never drops him. A cleared
  occupant whose comeback has an open active spot is moved to the bench by the lineup executor's
  live run, before the day's steps (#170 PR 3); one whose comeback needs a drop runs as its own
  chain (#318, below).
- A cleared IL player makes the roster illegal, and Yahoo refuses every transaction until he leaves
  the IL (Error #845). While the roster is over its size Yahoo also refuses his move (Error #160:
  the first live run, 2026-11-05, moved first and was refused in all four leagues), so the drop comes
  first. A comeback that needs a drop (`cleared` alert with a `drop`, `comebacks` on the steps route,
  each with its `stage`) is run by the routines' two lineup passes, daily and late, and by the
  morning and late moves passes before their claims (#403, above), in a public
  league whose moves switch is live under its guard; the private league never runs one, and STOP or
  the browser's brake hold it. A lineup page with a chain stays open two minutes a chain. In order:
  1. **The drop.** The engine's `drop` on the drop page, with the chain's fragment: the solve's
     activation, chosen on the queue's own score (#360 PR 3, above). It is taken from
     today's steps read fresh there, never from `drop_first`, so only the chain makes it (entry
     `comeback:<player>`, no queue entry). It may be the player himself: then no move follows and the
     chain goes on to the press. The log takes the steps' drop and no other, except a run that says
     what landed (`dropped`, `unconfirmed`), which it takes whatever the steps name by then, since
     that record is what stops a second drop. A protected player is never dropped.
  2. **The move.** Back on today's dated page, whose fresh post is the read that confirms the drop:
     the steps say `stage: move` only when a read at or after the drop's run no longer shows him. He
     goes to an empty bench row, alone, on a record of his own in the browser
     (`comeback:<player>:<pass>`), so the pass's lineup run still comes. His click finds out whether a
     bench row shows: when none does the swap is cancelled by his own label, nothing is saved, the
     step logs `skipped` with the rows it saw and the alert stays.
  3. **The press.** My plain team page, whose post writes the roster: the roster changed, so Start
     Active Players is due (`after_comeback`). A press resets the remaining days, which is why the
     lineup comes after it.
  4. **The lineup.** The pass's own lineup run on today's dated page, the one the routine opens,
     since only its post writes the lineup the steps read: the rebuilt recommendation starts the
     returned player if he has a game and belongs, and fills the slot the drop left.
     A moves pass's chain (`routine_moves`, #403) ends at the press: its run sets no lineup.
- Every gate of the drop holds on the steps, before its first click: the moves switch and its guard,
  STOP, the private league, the lineup live under its own guard, the keep rule read (an unreadable
  one runs no comeback and logs no drop), the drop not protected ("no legal drop"; the engine's keep
  rule and the day's queue row), the day's tip-offs read, both teams' known (#556), and neither his game nor the drop's begun
  ("waits for the next day his page allows"). The reason goes under `skipped`.
- A step that does not land ends the chain: the pass's lineup run goes on from a fresh load with the
  `-chain` fragment, which starts no comeback and goes to no drop page, so the chain always ends. A
  refused drop logs `failed` with Yahoo's words, on the row's button or on the page after the submit
  when that page carries Yahoo's error number; no move follows. A later pass may try again; the same
  pass never does. After three live failures of the same drop for the same comeback inside seven days
  (a landed drop of it ends the count), the steps offer it no more: `skipped` "no more tries: the
  drop of <id> failed 3 times since <day>; the comeback is the user's". The digest says so once, on
  the failure that reached the cap (#514: 252098 retried one drop eight times over two days). A
  refused move logs `failed` with the words, and the next pass resumes at the move.
- The log is what a partial run resumes from. A drop that landed (`dropped`) with no `set` move after
  it is `pending` for seven days: the steps offer the move and never a second drop, on this pass or a
  later one, and a page that still shows him says so under `skipped` with no move. A drop whose
  answer was not read (`unconfirmed`) is settled by the page: gone, the move goes on; still shown, it
  did not land and a later pass may try again. In the browser a landed drop holds for the day
  whatever the pass, and one refused or unread holds that pass only. The day's page ends or resumes
  a comeback changed by hand: the drop already gone goes straight to the move, and a player off the
  held slots needs nothing more (`skipped` "the page shows him off the held slots: no comeback to
  run"). Only a `set` move ends a landed drop, so a second IL stint is a
  comeback of its own. The digest has a line per comeback, whatever became of it: dropped, moved, or
  why not, in Yahoo's words where it answered. Each run is in the first digest posted after it
  (#325), the last one read from the daily's marker, and a line from an earlier day names that day.
  A daily that posted nothing sends the next digest two days back, so a line may repeat but no chain
  goes unsaid.
- **The queue after a comeback (#360).** The daily solves every league before its lineup pass, so
  a comeback's drop in that pass changes a roster the solve never saw. On 2026-11-10 the queue
  built at 05:45 from the 05:25 solve carried three steps whose drop the 05:31-05:41 comebacks had
  already made, and each skipped at 09:15 ("the drop cannot be picked"). Since then the daily
  solves again, before it builds the queue, each league whose pass logged a live comeback drop
  (`dropped`, or `unconfirmed`, which may have dropped him) after the passes began
  (`resolve_comebacks`), and only those: a league without one keeps its 05:25 solve, and the step
  says so. The comeback's own team-page read already wrote the roster, so no refresh is needed. The
  15:00 late pass already solves again every league it opened.
- **No comeback left out without a word (#346, extension 0.11.9).** On 2026-11-09 the daily ran
  the chain in 31153 (drop 10313, 6038 to the bench, 11:31Z), then left the same player's comeback
  out in 258332. The browser kept a drop on record by its entry alone, and a comeback's entry
  (`comeback:<player>`) names no league. 31153's `dropped` record therefore held the drop in 258332.
  258332's drop page found no drop due, logged nothing and went on with the `-chain` fragment, and
  that run, which starts no comeback, logged `nothing_to_do` with no steps and nothing skipped.
  Since then:
  - the record is keyed by league and entry;
  - the steps put every cleared held player they run nothing for under `skipped`, marked
    `comeback`: on another day's page "a comeback runs on today's page only", on a page that shows
    him off the held slots the words above, and every gate's own reason as before. These first two
    never become the day's reason and never make a digest line;
  - a lineup run that does not run the steps' comeback puts it under its own `skipped`, with why: a
    dry run, a run no routine chains, the chain back from its drop page (whose run says why, and
    none logged means it found no drop due), or his move that did not run on the page. With no
    other step this is the run's reason, and it is a digest line;
  - the lineup run's record keeps the steps' `returns` and `comebacks` as offered.
- An absence shorter than a week keeps a player on the bench, not on waivers: a player who is
  better than the best available add over the rest of the season and returns within seven days is
  not a drop candidate for that solve, protected or not. A replacement-level player out for a few
  days is streamed like any other.
- Streaming runs among the spots below the waiver replacement level only.

The Waivers table and the Moves card say which players are protected and why; the executor reads
the same flag.

## 5. FAAB

FAAB is the Free Agent Acquisition Budget: in these leagues a claim on a player still on waivers
(the two days after he is dropped, and every player at the start) is a sealed bid from a budget
each team gets for the season, the highest bid wins, ties go to waiver priority, and a player who
has cleared waivers is added for nothing at once. The budget left is the "$" column on the
league page.

The default rule, until the user sets another or the hill-climb tunes it within these bounds:

- a free agent (cleared waivers) is added at once for $0;
- a claim's bid scales with the move's projected gain relative to the week's typical
  recommended gain: $0 for a routine stream (user, 2026-11-15, #391), more for a flagged
  breakout or a move that lifts the week's odds by a lot;
- no ceiling (user, 2026-10-22: valuable waiver pickups early in a season-long league are
  rare); the bid is sized to the move's value and the budget left, and the hill-climb may tune
  the sizing;
- the bid and its reason go in the queue, so a veto can strike the bid, not only the move.

As built (#171, the ruling's point 3; #391): the base is `round(gain / typical)`, half up. A
claim whose base is 1 or less with no breakout flag is a routine stream and bids $0, with the
reason "$0: a routine stream"; neither `faab_sizing` nor the budget lifts it. Any other claim
bids the base (at least 1 for a flagged claim, as before #391), doubled for a breakout flag and
tripled for a strong one, times `faab_sizing` (1.0 while it is unset), clamped to the budget
left and nothing else. The hill-climb does not tune the sizing (as built): `faab_sizing` is not
in `progress.HOOKED`, so the Monday step never changes it; only a hand edit of the knob file does. A move lifted by its add's flag (#435, its logged move carries `lift`)
bids as a flagged claim, its base at least 1, with no flag factor: the flag counts once, in the
gain (the master's ruling, 2026-11-19); a flagged add whose move is not lifted keeps the factor.
A struck bid is a $0 claim, and a routine stream's $0 takes the same
path: the due entry's `bid_placed` is 0, the extension types 0 into Yahoo's bid field (inside
the page's "between $0 and $N"), and the landed reader takes a pending line with no "Bid $" as
$0. The Queue shows it as a "$0 claim" with its reason on hover, and offers no "strike bid" on
a $0 bid. `typical` is the fortnight's median gain on the three weeks after of the armed
leagues' recommended moves, per scoring, or the plan floor until ten such moves exist.

Why $0 (user, 2026-11-15): in the public leagues every available player is on waivers, so every
add is a claim, and the stored transactions reads show other teams winning 47% of their waiver
adds at $0. A $1 floor on every routine stream spent budget the season needs later; the cost of
$0 is losing a contested routine stream, the lowest-value move, to a $1 bidder.

Fills first (#515, the user's ruling of 2026-12-07): in a public league whose solve ran with
`fills_first`, a swap bids $0 with the reason "$0: a swap bids the minimum under fills first (was
$N)" unless its add carries an `add` or `must-add` flag; a fill bids as above. `bid_of` itself is
unchanged. The swaps were 143 of 188 claims won and $199 of $312 spent in weeks 1-6, for about
nothing realized.

A standard-waivers league (#261: no FAAB, claims decided by waiver priority) bids nothing: its
queue entries carry `bid: null`, and a waiver add carries `claim: "priority"`. The odds of the
claim are shown beside the move (docs/ADD_DROP.md, "The two kinds of league") and stay outside
the objective. Their rival claim rate is a league-model assumption, not a knob the hill-climb
tunes: the settings file's `rival_claim_rate` (`data/autopilot/executor.json`, beside
`live_after`), a number from 0 to 1, 0.3 when unset or unreadable, read at request time so a
change needs no restart. The `claim` block carries the rate it used and `assumed: true`, which is
its provenance; the decision log's knobs do not record it.

Every moves solve keeps to a time budget (#306): the settings file's `moves_budget_s`, a number
above 0 in seconds, 90 when unset or unreadable, read at each solve. Past it no new trial runs:
each search keeps the best set it found, a move's re-solve not run prices it against the set
without it, and the answer's `search` block says so (`cut`, the searches `finished` of those
begun, and a `note`). 90 s sits under the late pass's 120 s wait for a public league's re-solve
and the daily's 300 s; on the routine host the private league's solve took 13.6 s on 2026-11-03,
so the budget bounds a slow day rather than shaping a normal one. A solve whose caller went (the
route sees its client disconnect) stops at its next trial and is neither kept nor logged. A
page's look never waits on a solve: with no answer of today kept it answers `solving`, and the
Moves card asks again every 3 s for up to 120 s.

A search's improve loop never goes round (#364, item 3). On 2026-11-11 21:00 one search of 258901
went round two sets until the budget ran out (1 of 11 searches finished, against 1.5 s with the
guard). A round undid a move worth less than `min_gain`, then took a swap that beat the undone set
but not the one the round started from, and the next round swapped back. The loop keeps the sets it
has stood on, keyed as sets (the moves' order never counts), and when a round would come back to one
of them it stops on the best set of that cycle, on the horizon with the season as the tie-break.
Since the user's ruling of 2026-11-12 a swap must beat the set its round started from, so that round
takes the undo instead, and the guard stays as a backstop. The answer's `search` block says so
(`cycle`, and `cycles` for how many), the decision log's `pool` keeps `cut` and `cycles`, and the
daily's `solve` step names the leagues the budget cut and those stopped on a cycle.


## 6. The hill-climb

**The metric.** For each executed move, the realized gain: the added player's actual line from
the move's date to the end of the horizon against the dropped player's over the same days, in
the units the move was valued in, summed YTD and compared with the projected gain at decision
time. Ruled 2026-10-22 on #126: the realized gain of a move is the added player's actual games in
the span less the dropped player's, valued in the league scorer's units (fantasy points, or the
z-sum net of an empty line) by the scorer of the decision log entry itself, on both horizons,
every game the two played counting; the actual lines come from ESPN's public box scores. The
set's expected categories stays the headline beside it. Beside it: the week odds' Brier score pooled across leagues, actual wins against expected,
and the standings. The scorecard (#126, docs/ADD_DROP.md "Scorecard") computes all of it from
the decision log (#125) and the recorder (#97).

Ruled 2026-10-23 (#143, #144): every move is judged on the horizon its set was recommended for,
everywhere the scorecard speaks (the summary, the sentences, the Monday markdown, the Progress
screen's tiles and Moves view): the week's set and the streaming plan on the week, the three weeks'
set on the three weeks after, the strategy's set under the week weight on the week, its even and
natural sets on the three weeks after, its set solved under the season weight on the season once that
horizon exists, a move with no projection of its own on the week. The season is what counts: a move that wins its week can still cost the season, so every move also carries a
season horizon (its projection from the move's day to the regular season's last day, games from the
schedule as far as read and extrapolated beyond it, and its realized value so far), shown beside the
judging figure, never in its place; a move whose recommended-horizon gain is positive and whose
season projection is below zero is flagged season-costly, and the scorecard
counts those and how many of them realized below zero. The check measures the keep rule; it does not
change the engine.
Every recommendation and comparison in the dashboard shows that season figure beside its two
horizons as the ROS column (#151), the same number the scorecard judges a move by; nothing ranks
on it. The season guard (#164, docs/ADD_DROP.md "The season guard") draws one line on it: no
recommended set, re-solve, streaming plan or strategy set (the program's included) has a rest of
the season below zero, in every league, the private one too. A set the guard held back is named
beside the recommended one, flagged season-costly, and the decision log records it, so the
autopilot never executes a move the guard refused.

Refined 2026-10-23 (#143, master's reading of the ruling's principle): a strategy set is judged by
its weight. The week weight (λ = 1, this week alone) is judged on the week. The even and natural
weights are judged on the three weeks after. The season weight is judged on the season.

The details (#144, plan ruled on the issue 2026-10-23; docs/ADD_DROP.md "Scorecard"):
- **The season's end.** The calendar's last day: the league's, the playoffs included, the day the
  keep rule's `games_left` counts to.
- **The games.**
  - On the week's and the three weeks' days, those horizons' own counts.
  - After them, from the day the player is back as the keep rule reads it:
    - on a day the schedule was read, his team's games;
    - on a day it was not, his team's games a day over the read days. These are extrapolated
      and counted in `extrapolated_games`.
  - Never the player's own three-week games, which are zero while he is out.
- **The flag.** `season_costly` is set at decision time when both hold:
  - the projection's value on the judging horizon is above zero;
  - the season projection is below zero, whatever the protection floor (#164).

  Both figures are in the league's units.
- **In the Monday markdown.** Counts and ratios only: no season sum, as for every value in
  scorer units.

**The knobs**, each with bounds the Monday step may move within:

| knob | where | bounds |
|---|---|---|
| projection system or blend weight | the moves solve | bbm, yahoo, blend 0.25 to 0.75 |
| horizon weight | the strategy objective | even, natural, season |
| the protection floor | the keep rule | the margin by which the best add must beat a player to unprotect him (#164); at or above the default, never below it (#150, ruled 2026-10-23) |
| the streaming floors | the streaming plan (#136) | the margin by which a plan's week must beat the set's, in a categories and a points league |
| the stash threshold | #124, read since #373 | the share of a returning player's value net of return by which the player who keeps his spot must beat it for him to leave; none (no test), or 0 and above, no maximum; read, never stepped |
| the FAAB sizing | section 5 | the sizing rule only; no ceiling |
| the daily move cap | section 2 | 1 to 3 |
| `three_weight`, the three weeks' weight in a week plan's score, default 0.33 | section 2 (#332), logged with each decision | 0 to 1; no Monday rule moves it |
| the breakout lift's weights, floors and marginal count (#435, `lift_*`), defaults 0.5/0.75/1.0, 0.10/0.15/0.25 and 3 | the moves solve (`docs/ADD_DROP.md`, "The lift"), logged with a decision only when a candidate is lifted | weights 0 to 1, floors 0 to 0.5, the count 0 to 10; read, never stepped; outside `LIVE_KNOBS` |
| my own players' lift (#547, `hold_lift_weight`), default 0.75 | the moves solve (`docs/ADD_DROP.md`, "My own players' lift"), logged with a decision only when a player of mine is lifted | 0 to 1; read, never stepped (`READ_UNSTEPPED`); outside `LIVE_KNOBS` |
| the add reserve and the re-cut rule (#436, `reserve_adds`, `reserve_release`, `reserve_price`, `recut_days`), defaults 1, Friday, the typical gain and 3 | the moves solve and the queue (`docs/ADD_DROP.md`, "The add reserve and the re-cut rule"), logged with a decision only when a rule applies | adds 0 to 3, days 0 to 14 (whole numbers), the release a weekday, the price none or 0 and above; read, never stepped; outside `LIVE_KNOBS` |
| fills first (#515, #516, `fills_first`), default on | the moves solve, the queue, the due route and the extension (`docs/ADD_DROP.md`, "Fills first"), logged with each decision; the private league never takes it | true or false; read, never stepped (`READ_UNSTEPPED`); outside `LIVE_KNOBS` |
| the recent-form blend (#486, `rate_shrink`, `rate_shrink_games`), defaults 0.5 and 4 | the moves solve and the week projection (`docs/ADD_DROP.md`, "The recent-form blend"), logged with each decision in `system.recent` | the shrink 0 to 1, the games 1 to 30; read, never stepped; outside `LIVE_KNOBS` |
| the trade verdict's margins (#536, `trade_margin`, `trade_their_loss`), both default 1 standard error | the verdict on a trade offer and its counter search (`docs/ADD_DROP.md`, "The verdict on an offer") | 0 to 5; read, never stepped, and the user's alone to change |
| the week's spread and missed games (#487, `rate_cv`, `miss_rate`), defaults 0.25 and 0.07 | every team week: the moves, the week view, the outlook, the matchup view, trades, lineups and sits (`docs/ADD_DROP.md`, "The week's spread and missed games"), logged with each decision in `system.spread` | the cv 0 to 1, the miss rate 0 to 0.3; read, never stepped; outside `LIVE_KNOBS` |

**The protocol.** One knob changes per week, pooled across the armed leagues; where the leagues
allow it, half of them take the change and half keep the setting (A/B), since nine to twelve
matchups and some twenty moves a week are noise enough to chase ghosts (the draft edge audit in
`docs/analysis` found the within-draft "edge" was an artifact). A change is judged on the next
two weeks, the year to date beside it, reverted when worse, and every change, its reason and its
result is a comment on #127 (the Monday step, below). The master applies the change (user, 2026-10-22: "you apply the rules"); the user can
override any of it afterwards: the live settings are `data/autopilot/knobs.json`, per league
where the user wants it, shown read-only on the Progress view (below), changed by the master in the session when the
user asks, and a knob the user has set is frozen until they free it.

**The Progress view** (user, 2026-10-22: "a separate module in the pickandroll UI that shows the
hill climb analysis and progress over time. some charts and graphs and also some narrative around
what is working and what isn't and what decisions were made and maybe actionable items ... although
i don't want any user inputs there ... we can handle action items in the session"). A screen of its
own at `/progress`, read-only: no form, no editable knob, no button beyond navigation. It reads the
decision log, the scorecard, the knob file and the Monday notes (`data/autopilot/notes/<monday>.md`,
sections "What is working", "What is not", "Decision", "Action items", which the Monday step writes;
the tracker gets the step's comment, below) and shows, per week since the first Monday, pooled and per league:
expected against actual wins and categories; the moves' projected against realized gain, per move
and cumulative; the week odds' Brier score and the category odds' hit rate by bucket; the standing
in each league; and the knob changes as events on every chart (the Monday, the knob, the leagues
that took it, the verdict two weeks later). The narrative is generated sentences from the numbers
beside the Monday notes; the newest note's action items are listed at the top, for the session to
act on. The private league is shown apart. Built after #125 and #126, with phase 3.

**Fills and swaps on their own decisions** (#517 PR 2, ruled 2026-12-07 with #515). Every move the
queue placed is also scored on the decision that placed it (`placed`, docs/ADD_DROP.md "Scorecard"),
fills and swaps apart, and each week lists the placed claims that never landed with the rival's
winning bid where a stored read shows it. The Progress view's week rows and pooled rows carry
`placed` (fills and swaps: how many, scored, bids, realized on the week, compared) and `lost` (by
kind: lost, lapsed, winning bids shown); the Moves view adds a fills · swaps tile, and a league's
panel a placed line and a not-landed line. The noise floor's spread is pooled from the placed
blocks since #527 (the user's ruling of 2026-12-09); the hill-climb's `over`, the `compared` tiles
and the gates ledger stay on the match.

**The gates' shadow ledger** (#517 PR 3). Each gate of the queue (the noise floor, the day's cap,
the add reserve, the season guard, and a claim lost to a rival) is judged on what it blocked against
what it let through: a blocked move is valued from the box scores as if it had been made, on the
solve that recommended it, and the placed moves the gate checked and passed are valued the same way
(docs/ADD_DROP.md "Scorecard"). Pooled over the public leagues of one scoring, the mean value per
decision on each side and their difference carry 95% bootstrap intervals over league-weeks, which
run somewhat narrow because the leagues share players. A shadow move holds both its players over the
whole span and ignores whether the spot was later filled another way; the blocked fills whose spot
was later filled are counted beside it so a reader can discount them. The
scorecard carries a league's counts and sums, the Progress view's Moves view the pooled table, and
the Monday note a "The gates" section (the #127 comment: counts and whether each interval excludes
zero). Reporting only: the frozen knobs stay frozen and no automatic step acts on it until the user
rules. The three rule-driven knobs stay frozen until the user frees them; when automatic steps return, a
step fires only when its gate's 95% interval excludes zero (`gates`).

**The knob file** (`data/autopilot/knobs.json`, #129). JSON the Monday step writes (#152) and the
master may edit by hand, and the Progress view only reads. It is meant to be edited by hand, so
the view reads it leniently: a key it does not know, or a change without a date or a knob, is
named in the view's problems and left out; a verdict or source of neither kind is named there and
the change kept with none; none of it fails the page. A value outside its bounds (a system or
weight not among the choices, a number that is not one, a cap that is not whole, under a minimum
or over a maximum) is a problem and left out, so the default stays.

**At solve time** (#152, `api/season_knobs.py`). Every solve of the moves, matchup, season,
lineup, strategy and trade routes reads the file again and runs with the code's defaults, then
`in_force`, then the league's own values (`season.progress.in_force_for`); a missing file or one
that is not JSON means the defaults (system `bbm`, horizon weight `natural`, protection floor 0.0,
plan floors 0.10 and 0.01, daily cap 2). The solves kept for the day are keyed to the file's
version, so a change is in force from the next solve. A route's named system wins over the
file's. The engine reads the hooked knobs, `season.progress.HOOKED`: the system and the blend
weight (the moves solve), the horizon weight (marked recommended on the Strategy panel, never
executed), the protection floor (the keep rule), the plan floors and the daily cap (the streaming
plan). The stash threshold is read but never stepped (`season.progress.READ_UNSTEPPED`, #373):
the move model reads it (docs/ADD_DROP.md, "The stash threshold"), none in every league until the
user rules on a value, and the Monday step never changes it. Fills first (`fills_first`, #515) is
read but never stepped too: on in the public leagues by the user's ruling. The FAAB sizing is unhooked: recorded
in the decision log as the file has them, read by nothing, and never changed by the Monday step.

**The system scored** (#152). Each decision log entry records `knobs.file_system`: the system the
knob file had in force for its league when it was logged, beside the system the solve ran on
(`bbm` without a file; an entry logged before entries kept it counts as `bbm`). With no system
named, the scorecard and the Progress view project each week on the system in force when it
began: the last week-start entry whose `file_system` is the one the week's first week-start entry
recorded, and that was solved on it. A change of system made on a week's Monday therefore leaves
that week projected on the old system for both halves, whatever is solved after the step, and a
revert loses no A week. A named system still wins. A move with no scorer of its own borrows the
nearest entry's solved on the system in force when it was logged.

**The Monday step** (#152; `season/hillclimb.py`, pure, and `api/season_hillclimb.py`;
`POST /autopilot/monday`, `scripts/season.py monday`). It runs after the recorder and the
scorecard, on the API's own data and under one lock. The armed leagues are the public ones
(section 1). The private league takes no change; the file is written so that its values stay as
they were, and no rollout reaches it.

- **The verdicts first.** A change whose source is the master is judged once its two weeks (the
  week of its Monday and the next) are recorded; a user's change never is. A is the leagues that
  took it, B the half it recorded (`b_leagues`), each armed, of its scoring and not frozen for the
  knob. The measures, in this order, each over the two weeks, with the gap the halves must differ
  by:
  1. wins above expected a league of the half, 0.5;
  2. categories above expected a league of the half, 1.0;
  3. the half's moves' realized share of their projection on their judging horizons, pooled by
     scoring, 0.10;
  4. the season-costly moves realized below zero so far a league of the half, 1.

  The first that clears decides: kept when A did no worse, reverted when worse. A change that none
  clears is kept: A did no worse. A half of one or two leagues is as noisy as it sounds; that is the
  sample. Beside the verdict, never deciding, the year to date is read as a difference in
  differences (`since`): each measure's A − B gap to the last recorded week less its gap before
  the change (a sum over no weeks counts nothing), with the raw figures. For the sums it equals the
  window while the judgement is on time; for the share it is the share gap now less the gap before.
  A revert writes back the values the change replaced in the A leagues. A kept change rolls out all
  it set to every armed league of its scope through `leagues` (`in_force` holds a value only while
  every league shares it), and `rolled_out` is set.
- **Then at most one change**, from the first rule in this order that clears and is not blocked.
  A sample counts only scored moves whose judging horizon is over.

  | rule | knob | sample | clears when | step |
  |---|---|---|---|---|
  | the season check, per scoring | `protection_floor` | the scoring's season-costly moves (#144) | 3 or more, more than half below zero over the season so far | +0.05 z a game (categories), +0.5 fantasy points a game (points) |
  | the streaming and week plans, per scoring | `plan_floor_cats`, `plan_floor_points` | the scoring's plan moves: the streaming plan's (#136) and the queue's week plan's steps (#221) | 5 or more, realized under half their projection | half its value up, never above four times the default |
  | the projection system | `system`, `blend` | the moves under the system in force, pooled across the scorings by realized share | 20 or more, realized under half their projection season to date | Basketball Monster's (or Yahoo's) to the blend at 0.5, never a flip; a kept blend 0.25 toward Yahoo's, never past 0.75 |

  Nothing reads the odds' calibration: that is the model's, not a knob's. A rule that clears is
  blocked when:
  - its knob is not one the step may step (`season.progress.HOOKED`): the stash threshold is read
    but never stepped (`season.progress.READ_UNSTEPPED`, #373) and the FAAB sizing has no hook, so
    neither changes;
  - the step would take the knob out of its bounds or under its minimum;
  - the knob, or the system's family (system and blend), was written in the last four weeks, by a
    change's Monday, its revert or its rollout;
  - a change of it is still being judged;
  - fewer than two leagues are left to split.

  The next rule then has its say, and the note names the rule passed over.
- **The A/B split.** The scope is the armed leagues of the rule's scoring (of both for the system),
  less those where the knob is frozen, holding the value most of them share. It splits by league
  id, alternately; the half that lagged on the rule's measure takes the change (A), the first half
  on a tie.
- **Once a Monday.** A second run answers that Monday's changes, note and comment and writes
  nothing. `force=true` undoes that Monday's own change, never one already judged, and runs again,
  rewriting the note and the comment; the verdicts judged that Monday stand. `dry_run=true` writes
  nothing and says so. A day that is not a Monday is refused (422), and so is a knob file the step
  cannot write without losing what is in it (409), which is never overwritten.
- **What it writes**, all under `data/autopilot/`: the knob file, the Monday note
  (`notes/<monday>.md`) and the Monday's comment for #127 (`comments/<monday>.md`).
  `scripts/season.py monday` prints the step's line and the note; `--comment` prints only the
  comment, for the routine to post.
- **The comment on #127.** It has five parts:
  - the armed leagues counted by scoring;
  - the rules, each with its sample in counts and ratios and whether it cleared, or why it was
    blocked;
  - the verdicts: the measure that decided, which way and past which gap, the year to date's
    direction, and the leagues reached, never a wins or categories figure (those are set against a
    projection);
  - the change, with its reason and its halves by league id;
  - what is judged next.

  No team or league name, no projection number (section 8). A dry run's comment says so in its first
  line.

- `in_force`: the value in force of each knob, by the names the decision log records them under
  (#125, `knobs` in an entry) and no other: `system` and `blend` (the projection system or blend
  weight), `horizon_weight`, `protection_floor`, `plan_floor_cats` and `plan_floor_points` (the
  streaming floors), `stash_threshold`, `faab_sizing` and `daily_cap`.
- `leagues`: by league id, the knobs whose value there differs from `in_force`: the half of a
  change that kept the setting, or the user's own value.
- `frozen`: by league id, the knobs the user set and has not freed. A rule that clears while every
  league it could change is frozen says so and sets nothing (#551).
- `changes`, one a change: `id` (K1, K2, ...), `monday` (the Monday it started, YYYY-MM-DD),
  `knob`, `from`, `to`, `leagues` (the half that took it, by league id), `source` (`master` or
  `user`), `reason`, `decided_at` (a time), `verdict` (`kept`, `reverted`, or null while it is
  judged), `judged_on` (the Monday it was judged) and `rolled_out` (the Monday a kept change
  reached every league). The Monday step's own changes also hold `scoring` (`categories` or
  `points` for a knob changed in one scoring only, its B half drawn from that scoring),
  `b_leagues` (the half that kept the setting, the one the verdict compares A against), `rule`,
  `set` (every value it wrote: a change of system sets the blend weight beside it), `was` (by
  knob, the value it replaced in each league of A) and, once judged, `judged` (the deciding
  measure, the window, both halves' leagues and figures, the year to date's `since` with the raw
  figures beside it, and the leagues reached). The reader keeps `scoring` and `b_leagues`; the
  rest is the step's record.

```json
{
  "in_force": {"system": "bbm", "blend": 0.5, "horizon_weight": "natural", "daily_cap": 2},
  "leagues": {"100001": {"blend": 0.6}},
  "frozen": {"100002": ["horizon_weight"]},
  "changes": [
    {"id": "K1", "monday": "2026-11-09", "knob": "blend", "from": 0.5, "to": 0.6,
     "leagues": ["100001"], "source": "master", "reason": "...",
     "decided_at": "2026-11-09T06:12:00-06:00", "verdict": null, "judged_on": null,
     "rolled_out": null}
  ]
}
```

**The Monday notes** (`data/autopilot/notes/<monday>.md`, #129). Markdown the Monday step writes
(#152), local: an optional first line `posted: <time>`, then four sections headed `## What is
working`, `## What is not`, `## Decision` and `## Action items`, the last a numbered list (a line
that continues an item is joined to it). The view shows a note under the week its Monday starts,
as the note of the week before, and lists the newest note's action items at the top. A file not
named for a date, or a section of another name, is named in the problems.

**`GET /progress`** (#129, `api/season_progress.py` and `season/progress.py`) reads every league's
scorecard (#126) over all its recorded weeks, the knob file and the notes, and writes nothing:

- the season's weeks to this one;
- each league's week rows, the private league's among them (`public` false, never pooled): the odds
  of winning the matchup against the result, the categories expected against won, the Brier score,
  the standing after it, the week's moves (by group, their value projected and realized on the week,
  the scored ones compared on their judging horizon once it is over, the FAAB paid) and the
  player-games lost to the lineup with the days read after they ended (#149; null when none
  was), each with its running sums to it;
- the public leagues pooled by week, the same, with the category odds' buckets of the week, and the
  calibration over the season;
- every move, with its league, its players' names, the knobs in force at the entry it matched, its
  projection and its realized value split by category;
- the knob file as read, each change placed on its week with its A/B halves over the weeks it is
  judged on (from its Monday, two of them as far as recorded): the wins above expected a league,
  the moves a league a week, the standing places climbed, the Brier score and the scored moves'
  realized value against their projected, and each week's wins above expected a league for both
  halves;
- the notes, and the newest note's action items;
- the sentences, written by rule (`season/progress.py`): the pooled wins track their expectation
  within a game, else are ahead or behind by the gap; a league a game or more off its own is named;
  the scored moves track their projection when they realized within 10% of it, else trail or beat
  it; by scoring, how many of the moves checked against the season were flagged season-costly and
  how many of those realized below zero so far (#144); the matchup odds' Brier score; a bucket of
  30 category odds or more off its results by 5 points or more reads over-confident (the results
  nearer a coin flip than the odds) or timid; and each change kept, reverted or pending with when
  it is judged;
- the problems met reading the two files, and the leagues whose scorecard failed.

A move's values are in its league's scorer's units, fantasy points or the categories' z-sum, so the
moves are pooled by scoring and never summed across the two; their realized share of the projection
compares across them.

**The screen** (#129, `web/src/components/ProgressScreen.tsx`, the arithmetic in `progress.ts`) is
the league page's shell: the views in a drawer at the left, the cards in a two-half panel at the
right with their rail, the same keys (`?` lists them), and nothing that writes. It is reached from
a line under the landing page's league grid and from `p` on a league page; a league opened from it
comes back to it.

- **Trend** (`t`): the scope (the public leagues pooled, or one league, the private one among them)
  and the metric (wins, categories, or the standing), and a week range stepped with ‹ ›. Three
  figures over the range: the record against the wins expected (or the categories, or the place);
  the scored moves' realized share of their projection, each on its judging horizon, one share for
  each unit with its sums beside it, never one sum across the two; and the Brier score last week
  and over the range.
  Then the scope's sentences, the chart (actual solid, expected dashed, both summed over the
  range; the standing alone; each knob change a mark on the time axis that opens its sheet; a
  tip by week, with each league's result when pooled), the week strip, and the league table
  (W-L, expected, the gap, moves, realized in the league's units, the player-games lost to the
  lineup over the days read after they ended, #149, its tooltip saying how many of the range's
  days were read and a dash when none was, the place), each row opening its weeks.
- **Moves** (`m`): the same scope and range, and the moves made by match (as recommended,
  differently, not recommended, no solve before it), each counted. Each move is judged on the
  horizon its set was recommended for (the week's set, the streaming plan's and the strategy's
  week-weight set on its week, the three weeks' set and the strategy's even and natural sets on the
  three weeks after, the strategy's season-weight set on the season), in its league's units. Four figures: projected and realized over the moves
  whose horizon is over, one for each unit, with the realized share of the projection; the season
  check (#144), the moves flagged season-costly of those checked and how many went below zero so
  far; and the FAAB paid, free against bid. Then the scope's moves sentences (the season check's
  among them), a chart of the realized against the projected summed to each week (one unit at a
  time, switched when both are present; the knob changes marked), and the table: date, league,
  add, for, horizon, bid, match, projected, realized ("so far" while the horizon runs), the gap
  once it is over, and the season beside them, never in their place (projected to the season's
  last day, realized so far, a "costly" mark for a flagged move; its tooltip gives the games, read
  and extrapolated). A row opens the move in card 3; ▸ opens its categories under it, a bar for
  the realized and a tick for the projected on one scale around zero.
- **Odds** (`o`): the matchup odds by their Brier score over the range (0.25 a coin flip, lower
  better), the record against the wins expected, and the category odds' share won against the
  odds said; the odds sentences; the Brier score by week against the coin flip, the knob changes
  marked; and the category odds by bucket over the range (the odds said, the categories, the
  share won and the gap). The buckets are the public leagues pooled whatever the scope: a league
  alone holds too few categories to read.
- **Table** (`b`): every league by week, the newest first, each week under a row with the public
  leagues' record against expected and the changes that started in it: the result, its odds, the
  gap, the categories against expected, the moves, their realized value and the place.
- **Cards:** 1 Note (one Monday note at a time, stepped with ‹ ›: the action items first, as
  handled in the session, then what is working, what is not and the decision), 2 Knobs (the
  changes with their half and verdict, the knobs in force, each league's own values and the knobs
  frozen, and any problem reading the files), 3 League (the league chosen: its record, place, its
  moves' realized share on their judging horizons, moves by match and sentences, and a link to its
  league page), or the Move in the Moves view (the
  move chosen: its projected and realized values, horizon and bid, its season figure, how it
  matched the solve and from which set, when it was solved and made, the knobs in force at that
  solve, its week's result and the set's odds of winning the matchup and expected categories
  before and after it, and over the season its projection with the games and its realized value
  so far, with the season-costly flag or the check's clearing), and
  4 Odds (the season's Brier score and the category odds by bucket, the public leagues pooled,
  with the odds sentences).
- **The knob sheet**, over the view (Esc closes it, ← → step through the changes): the change and
  its dates, its verdict as the file holds it, the wins above expected a league a week for A
  against B, the A/B table, why it was tried (the Decision of the note of its Monday, else the
  change's reason), the rule it is judged by and the leagues in A.

## 7. Phases

- **Phase 0, measurement, no clicks.** #125 the decision log and the transactions reader; #126
  the Monday scorecard with its markdown for #127. The Monday routine gains the scorecard step
  once #126 is merged.
- **Phase 1, lineups.** #107 and #124 first (the lineup route, the Lineup view, the IL rules and
  the no-drop add). Then the extension sets the lineup for today and tomorrow in an armed league
  from the lineup route's per-day slots: the first executor, reversible until tip-off. The
  executor is filed 2026-10-23 as #170 (user: "file both"), dry run first, `live` the user's click.
  Three PRs: the API's steps, mode, STOP, log, digest line and the Lineup view's switch (section 2);
  the extension's dry run; the live run once the dry run has logged its week (ext 0.11.0, Yahoo's
  swap labels, not the form's submit).
- **Phase 2, moves.** The queue, the veto window, the dry-run week, the caps, the FAAB rule, the
  executor for Add and Drop with the idempotence check, the autopilot log and the digest line.
  Filed 2026-10-23 as #171, behind #170, before phase 1 was in, at the user's direction
  ("file both"); built after #170, plan comment first.
- **Phase 3, the hill-climb step.** The Monday analysis over the scorecard, the knob file, the
  A/B split, the revert rule, the comment on #127. The Progress view of
  section 6, the Monday note it renders. Filed 2026-10-23 as #152, before two scored weeks, at the user's direction ("don't wait, we will work out the kinks as we go"); the engine reading the knob file is part of it.
  Built 2026-10-23 in three PRs: the engine reads the knob file at solve time, with the blend
  system (#162); the Monday step, its verdicts, the rule table and the knob file's write (#163);
  the comment on #127 and these docs. The first Monday step runs 2026-10-26.

## 8. What is never committed

Everything under `data/` stays local: the decision logs, the autopilot logs, the knob file, the
armed files, the transactions parts. Public text (issues, PR bodies, the scorecard's markdown on
#127, docs) carries player names, league ids and aggregates, never a Yahoo team or league name and
never a Basketball Monster number. The routine host's browser profile, downloads and screenshots
(`data/routine/`) and the user's settings in `~/.config/pickandroll` on the host are never committed
either (`docs/OPS.md`).

## 9. Decisions taken with the user

- 2026-10-22: the goal and the loop, in the user's words above. The private league is
  suggestions only. The extension may add, drop and set lineups in an armed public league. Moves
  go through a veto window. The master applies the Monday change; the user can override later.
  The strategy rule of section 4.
- 2026-10-22, later: no FAAB ceiling. Every public league is armed in advance; only the private
  league is excluded.
- 2026-10-22, evening: the hill-climb gets a read-only Progress view of its own (section 6):
  charts, narrative, decisions and action items, no inputs; action items are handled in the
  session.
- 2026-10-22, night: the keep rule as section 4 reads (#124, a forced keep on every horizon); the
  scorecard's realized gain per move in scorer units from ESPN's box scores, every game counting
  (#126).
- 2026-10-23, night: every move judged on its recommended horizon everywhere (#143); the season
  horizon, the season check and its flag (#144), the season being what counts.
- 2026-10-23, morning: the lineup-lost count is counted (#149); the protection floor has a minimum
  the hill-climb may not go below, the default (#150); phase 3 is filed now, not after two scored
  weeks (#152); every move and trade recommendation and comparison shows the rest of the season
  beside the week and the three weeks (#151). The test hygiene issues #121 and #122 build. The
  season dashboard gets a freshness light for the daily updates and shorter header text (#153).
  Multi-step plans cover the current week only (the streaming plan, #136); a sequence of moves
  over several weeks is never built: "too many unknowns".
- 2026-10-23, afternoon (#152, the plan ruled on the issue): the blend system is built, its weight
  Yahoo's share (0.5 when unset); the strategy marks the knob's weight recommended, natural by
  default; the stash threshold and the FAAB sizing stay unhooked, and the Monday step never changes
  an unhooked knob; the first rule table runs the season check first (per scoring, a step of 0.05 z
  or 0.5 points a game), then the plan floors (never above four times the default), then the system
  (20 scored moves, a step to blend 0.5, never a flip); the Monday write is an API route with a
  script, idempotent per Monday.
- 2026-10-23, later (#152, PR 2's judging ruled on the issue): the verdict is decided on the two
  judged weeks, year to date read as the change in the A − B gap since the change's Monday, the
  raw figure shown beside; a measure decides only past a threshold a league of the half (0.5 wins,
  1.0 category, 0.10 of realized share, 1 season-costly move below zero), and a change none clears
  is kept; each decision log entry records the file's system in force when it was logged, and a week's projection is the last week-start entry solved on the system in force when the week began (the
  one its first week-start entry recorded) unless the query names a system;
  armed is the public leagues; a per-scoring change carries its scoring; the blend's later step is
  0.25 toward Yahoo, never past 0.75.
- 2026-10-23, evening (#164, the plan ruled on the issue; user: the private league is theirs to
  judge, the public leagues are hardened): the season guard holds every recommended set, re-solve,
  streaming plan and strategy set, the program's included, to a rest of the season of zero or
  more, in every league; the set it held back is named beside the recommended one, flagged, and
  logged, so the autopilot never executes a move the guard refused; the protection floor becomes
  the margin an add must beat a player by (a higher floor protects more), and the season-costly
  flag reads a season projection below zero whatever the floor; a move with no season line counts
  as zero for the guard and marks the total partial.
- 2026-10-23, evening: the two executors are filed together (#170 lineups, #171 moves) and built in
  that order ("file both"); each starts in dry run, and only the user's own click on the dashboard
  switches a league to live, after its dry-run week is reviewed on #127.
- 2026-10-29 (#225): the routines move to the droplet: systemd timers running `scripts/routine.py`,
  Playwright's Chromium with the extension loaded from the checkout, the soak in dry run with the
  Mac live, cut-over Monday 2026-11-02 after the soak, moved up from 11-09 on 2026-10-31 (`docs/OPS.md` §5).
- 2026-11-13 (#373, the user's ruling "A" for the reader only; the plan ruled on the issue): the
  move model reads the stash threshold, a share of a returning player's value net of return, on the
  plain drop, a churn's held drop and the drop a comeback forces; none, the value in every league,
  is the engine as before. It is read but never stepped: the Monday step never changes it, and a
  value waits for the user's ruling after the season simulator has measured it (#172, its PR G).
