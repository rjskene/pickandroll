# ADD/DROP: the in-season programme (waivers, breakout flag, trades)

Status: programme approved for build by the user on 2026-10-21 ("now I want to implement waiver
pickup assessment tool"). The design sketch of 2026-10-15 is kept below with its decisions
resolved; what the user still has to decide is in the last section. Issue #4 was the placeholder
for the module, #79 the trade brainstorm, #91 the in-season test the draft edge audit asks for.
The build runs under tracker #99 with one issue per phase: #92 data layer and league picker, #98 extension page reader for the private league, #93 weekly projections and the Waivers table, #94 move optimiser, #95 breakout flag, #96 trade evaluator, #97 weekly recorder (filed 2026-10-21).

## What it is for

Once the season starts the draft tool's question changes from "who do I take now" to three
in-season questions: which free agent do I add this week and whom do I drop for him; which
free agent is a long-term asset rather than a one-week streamer; and whether a proposed trade
helps. The leagues are head-to-head, nine categories, weekly matchups, so a move is worth
exactly what it does to the categories I win in the coming weeks, not what it does to a
season-long z total. The same machinery as the draft (category curve, win objective, LP over a
roster with slots) applies, with three changes: the horizon is weeks instead of picks, totals
depend on the NBA schedule, and the opponent is one known team per week rather than a population.

## Objective

Expected categories won over a horizon of W weeks, shown for two horizons side by side
(resolved 2026-10-21): the rest of this week (W = 1, the streaming view, from Basketball
Monster's "this week" projection which already carries each player's remaining games), and
three weeks (the "is he worth a roster spot" view, from rest-of-season per-game projections
times the schedule):

    sum over weeks w, categories c  of  P(my total_{w,c} > opponent_{w}'s total_{w,c})

where a player's weekly total is his per-game projection times the games his NBA team plays in
that week, on the roster slots I can actually start (Yahoo's daily lineup: ten starters, so a
day with twelve players with games wastes two). The probability comes from the weekly spread
of each category, which is far wider than the season spread the draft curve uses; it is fit
from per-game variance and games played, and re-fit from the league's own weekly box scores
once a few weeks exist (the matchup pages record every week's totals per team).

There is no season-long tie-break: in a head-to-head each-category league standings are weekly
category wins. No punts: a conceded category is an outcome, never a target.

## Inputs, as found on 2026-10-21

Yahoo's Fantasy Sports API is still refused ("This application is not authorized to perform
this action", probed read-only with the saved token on 2026-10-21; the access request of
2026-09-21 is a month old). Nothing in-season waits for it. The prize leagues are public
leagues, and Yahoo serves everything the engine needs without a sign-in:

| input | source | notes |
|---|---|---|
| league settings, current week, roster slots, waiver and add rules | `pub-api.fantasysports.yahoo.com/fantasy/v3/settings/nba/<id>` (already used by `scripts/draft_day.py`) | `current_week`, `start_week`, `end_week`, `end_date`, `weekly_deadline`, `num_playoff_teams`, and the `settings` block; no week dates and no playoff start week |
| week dates | the public team page on a date, `/nba/<id>/<team>?date=YYYY-MM-DD`, whose "Week N stats may change" line names that day's matchup week | one request per Monday of the season, cached for every league in `data/leagues/_shared/season/calendar.json` (#92); 2026-27 has 22 weeks, week 1 Oct 19-25, week 17 Feb 15-28 across the All-Star break, week 22 Mar 29-Apr 4 |
| held slots, lineup rule, playoff weeks, the injured-add rule | the public settings page `/nba/<id>/settings`, a table of labels and values | "Roster Positions" (every slot, IL, IL+ and NA included), "Weekly Deadline" (`Daily - Today`, `Daily - Tomorrow` or weekly), "Playoffs" (`6 teams - Week 20, 21 and 22`) and whether an injured free agent may be added straight to an injury slot. v3's settings name no playoff week, and the roster the season used was the league folder's, from the draft, without IL (#107, see "Held slots") |
| my lineup on a day | my team page on that day, `/nba/<id>/<team>?date=YYYY-MM-DD` | the slots filled that day; an empty IL slot is not shown. Stored as `lineup/<team>/<day>`, apart from today's roster (#107, see "Lineups") |
| standings, waiver priority, FAAB left, moves, this week's pairs and their live scores | the public league page `/nba/<id>` | the `standingstable` and the matchups module: one `li[data-target="/nba/<id>/matchup?week=&mid1=&mid2="]` per pair with both scores (`div.Fz-lg`, in mid1/mid2 order) and no categories (#116). `?matchup_week=N` shows another week's pairs; it is stored as that week's pairings, never as the league page. Read once a week ahead for the Season view's opponents: a public refresh reads every regular week after this one whose pairs it lacks, and again only while a page lists none; the private league's pages are listed by the Monday recorder (#116) |
| a matchup's week totals and score | the public matchup page in its totals view, `/nba/<id>/matchup?date=totals&week=W&mid1=A&mid2=B` | each team's category totals; a points league adds Yahoo's original and live projected points. Without `date=totals`, while games are live, Yahoo serves the Live tab, whose teams and totals load by script: it names neither team (2026-10-22). A public refresh reads every pair's page of the week, mine first (#116); a page that names no two teams skips its pair, which keeps its last read, and the refresh's `warnings.matchups` says how many pairs and why. The two teams are the header's (`#matchup-header`), else the totals table's, never the page's navigation, which on a signed-in page links to my team first; a posted page whose teams are not its URL's `mid1` and `mid2` is skipped, and a stored matchup whose pair the league page does not list for its week is not read and is dropped at the next save (2026-10-22) |
| player pool: positions, NBA team, injury status and note, season stats, Yahoo ranks, ADP | `.../v3/players/nba/<id>?format=json&projected=1&average=1` (744 players) | `inj`, `inj_full`, `inj_note`, `display_pos`, `season_stats`; no per-league ownership |
| team list | `.../v3/teams/nba/<id>` | names and ids only |
| each team's roster, including mine and this week's opponent's | the public team page `basketball.fantasysports.yahoo.com/nba/<id>/<team>` | roster names are in the served HTML (checked on 258901) |
| free agents and waivers with clear dates, percent rostered and its change | the public players page `/nba/<id>/players?status=A&pos=P&stat1=R_O&sort=R_PO&sdir=1&count=<offset>` | checked in #92 on 258901: the rows are server-rendered, 25 a page; the Research view `R_O` carries roster status with the waiver date, percent rostered and started with the day's change, and Yahoo-wide adds, drops and trades. The same public page serves the stat views too, so a public league needs no sign-in for them: `S_PS7` and `S_PS14` (Yahoo's projections for the next 7 and 14 days), `S_PSR` (the remaining games), `S_L7`, `S_L14`, `S_L30` (last 7, 14 and 30 days, totals and averages) and the standard deviations (`S_SDL14` and the like) |
| the league's own adds and drops | the public `/nba/<id>/transactions` page | each move with its team, its time (`Oct 20, 3:57 am`, printed without a zone and read in US Eastern) and Yahoo's words for it (`$5 Waiver`, `Free Agent`, `To Waivers`); an add and the drop that came with it share a row group. Read on every public refresh; the private league's page is listed by the weekly recorder until read that day (#125, see "Decision log") |
| Yahoo-wide adds, drops and trades per player | the public buzz index `/nba/buzzindex` | the "surge in adds" signal for the breakout flag |
| this week's and next week's per-game projections with games, back-to-backs, minutes, injury, Yahoo ownership | Basketball Monster weekly export (imported with `scripts/draft_day.py week --this \| --next`, or `sources/bbm/fetch.py::weekly`, `this_week=True` for the rest of this week; `parse.py` already normalises it: `games`, `quality_games`, `back_to_backs`, `minutes`, `yahoo_owned_pct`, `bbm_adv_pct`, `injury`) | exported by the daily routine from the routine host's signed-in browser profile, as the season export is, never with typed credentials |
| rest-of-season per-game projections | Basketball Monster season export, per-game | refreshed daily in season |
| recent production (minutes and rates over the last 7 or 14 days) | Basketball Monster past-days rankings (`fetch.py::rankings_past_days`) | the "minutes trend" signal |
| final box scores, every player's line in every game | ESPN's public scoreboard JSON for the date, then each final game's summary (`site.api.espn.com/.../nba/summary?event=<id>`, about 0.5 MB, its `boxscore.players` and `injuries`) | read on refresh for the Monday scorecard's realized values (#126): a date cached under `data/boxscores/` once every game on it is over, never read again; about 15 to 60 KB a date kept |
| NBA schedule by team and date, with the tip-offs | the copies under `data/schedule/`, read from ESPN's public scoreboard to the season's end and no longer read from there (#556) | the next seven days' teams are checked once a day against Hashtag Basketball's advanced schedule grid ("The schedule check", below), which has no tip-off times |
| injuries and return dates | the injury text of Basketball Monster's newest weekly export on disk ("Return dates", below) | no download of its own (#556); whether a player is in or out today stays Yahoo's status |
| signed-in extras for every league (a signed-in browser, read-only): Yahoo's own projections per player for the next 7 and 14 days and the remaining games, last 7, 14 and 30 day totals, averages and standard deviations, percent rostered, roster status with the availability date, player notes; the home page's live matchup scores for every league | the players page and the home page in a signed-in browser: the routine host's profile through the extension, or the user's own Chrome (read with the extension or Claude in Chrome) | checked 2026-10-21 on league 31822; a second weekly projection system for the blend the draft edge audit recommends, and the recent-production signal for the breakout flag. For a public league the players page serves the same views without a sign-in (row above); only the private league and the home page need a signed-in browser |
| news | ESPN injuries and Rotowire headlines (`scripts/draft_prep/news.py`, already built) | teammate injuries are the "opportunity" signal |

The home league 31822 is private: the same pages are read through the extension in a signed-in
browser, the routine host's profile or the user's own Chrome (a content script on the team, players
and matchup pages posting a snapshot to the API), exactly as the draft room was read. Nothing in
this module handles credentials; the API path replaces the page readers the day Yahoo binds the app.

## The weekly projection, as built (#93)

`season/weekly.py` (core, no I/O) computes it and `api/season_week.py` loads its inputs; the
season view's payload carries it as `week_projection`, and the web multiplies per-game rates by
games.

- **Weeks.** The current matchup week and the next three. The current week counts from today,
  or from tomorrow once the matchup page was read at or after 19:00 ET, when the day's games
  are already in the week so far. On the week's last day (a Sunday) read from 19:00 ET, the
  week has no days left (#209). The moves solve still answers:
  - the week horizon is that week, empty and labelled "week N has no days left", with `from`
    null; no move changes it, and its streaming plan is null;
  - the three weeks after take every move, from Monday;
  - the adds are counted from the new week (a claim placed on Sunday clears on Monday).
- **Games.** The game days of the player's NBA team in the saved schedule, then the out
  rule: INJ, OFS, SUSP and NA play no games in any week; O misses the rest of this week, and so
  does a GTD whom Yahoo's projection gives no games; D, Q and P keep their games. The row shows
  the status. A Basketball Monster weekly export that covers the week overrides the rule with
  its games column, and the player plays the last n game days of the week. The exports are
  `bbm_week_this_*` (the rest of this week) and `bbm_week_next_*`, each with a `.json` sidecar
  (`start`, `end`) that `scripts/draft_day.py week --this | --next` writes when it imports the
  browser's download (#117), as `sources/bbm/fetch.py` does for its own; a this-week export
  without one counts only on the day it was made. An export counts only when its sidecar's
  dates are exactly the week's first day and last day. So a morning export of the rest of this
  week is not counted once the matchup page was read at or after 19:00 ET that day: the week
  then projects from tomorrow, while the export's games include today's, and the schedule rule
  gives the games until the next morning's export. A matchup week that does not end on the
  coming Sunday needs the export's calendars set to it and the same dates given with `--start`
  and `--end`.
- **Later weeks on a legal roster (#485).** A week after this one plays every team, mine
  included, on its active spots (the league's slots less IL, IL+ and NA): each day the most
  valuable players who can play that day hold them, a day without a game still holding the
  spot, and only their games count. An O or INJ with a return date (#556) is out until that day,
  for every team, and plays from it; an O without one is back next Monday, an INJ without one
  stays out. A held player takes a spot from his day back and the least valuable player gives
  it up. One projection (`season_week.project_team`) serves the moves' field, the Season view
  and the Week view. This week is the out rule's, as above, for every team. The moves'
  projection of my own roster keeps the comebacks below, which already keep it legal.
- **Starters.** Each day the players with a game fill the startable slots (the roster less BN,
  IL, IL+ and NA), best first by the chosen system's per-game value (a z-sum over the league's
  categories, or fantasy points). Augmenting paths let a starter move to another slot to make
  room, so the assignment is exact. `weekly.starters` takes any value vector, for #94.
- **Totals.** Per-game rate times games started, summed; FG% and FT% from makes and attempts.
  Since #487 each started game counts less its chance of being missed, `sum (1 − m)` ("The
  week's spread and missed games", below); the games and starts shown stay whole games.
- **Two systems.** Basketball Monster, the default: the newest rest-of-season export, per game
  as totals over games, matched to Yahoo ids. Yahoo: the players page's Next 7 Days (proj) view
  (`S_PS7`), its seven-day totals over its GP. The public refresh reads that view after the
  ownership view. The private league gets it when the user opens that view in Chrome, or when
  they arm a read from the side panel, which walks both views (extension 0.5.1). The Waivers
  table shows one system's nine totals, and hovering a total shows the other's.
- **The blend** (#152, `system=blend`). For a player Yahoo projects, each per-game rate is
  (1 − w) × Basketball Monster's + w × Yahoo's, w the knob file's `blend` (Yahoo's share, 0.5
  when the file names the blend system and no weight); everyone else keeps Basketball Monster's
  line, and a player only Yahoo projects keeps Yahoo's. The per-game values are that mixed table
  valued once (#500), as the `yahoo` system's are its own mixed table: Yahoo's table lists the
  available players only, so valued alone it would score them on the waiver wire's scale and
  mark every one up against the rostered players. The routes take `blend` as a system name; the dashboard's select still offers
  the two systems.
- **The system in force** (#152). A route that names no system solves on the one the knob file
  (`data/autopilot/knobs.json`, docs/AUTOPILOT.md section 6) has in force for the league,
  Basketball Monster's without one; a named system wins. The dashboard always names one, so the
  file's system reaches the routines' solves (the digest's moves and lineups) and not the panel.
  The decision log records it on each entry (`knobs.file_system`), and the scorecard projects a
  week on the system in force when the week began ("Scorecard", below).
- **Spread.** A counting category's weekly variance is φ_c times its weekly total, plus (since #487)
  the variance of the games played and the line's own error ("The week's spread and missed games",
  below). A percentage's
  variance sums, over started games, the binomial variance of makes on the attempts plus the
  attempts' own variance times (p − p_team)², taken over the team's total attempts. A points
  league uses Σ w_s² φ_s total_s. φ was fitted on ESPN's public 2025-26 game logs: 245 players
  with 30+ games and 20+ minutes a game, 15,767 games, fitted 2026-10-21, script in the scratch
  repository at `emissary/phi-2026-10-21`. The fitted values are PTS 3.17, 3PM 1.18, REB 1.34,
  AST 1.27, STL 1.07, BLK 1.12, TO 1.03, FGA 1.49 and FTA 2.24. Makes given attempts are
  binomial: FG 0.91, floored at 1, and FT 1.01. #97's recorder re-fits them from the leagues'
  own weeks.
- **Odds.** Each category's final adds the matchup page's week so far to the rest of the week.
  P(win) = Φ(Δ / √(σ₁² + σ₂²)), reversed for turnovers. Expected categories won is the sum of
  the nine. The opponent is projected for the current week only.
- **Matchup odds** (#116). The odds of winning the matchup take the categories as independent:
  the number of categories won is a Poisson binomial over the nine odds, and the matchup is won
  with more categories won than lost, a tie on categories counting half. Points and threes, or
  rebounds and blocks, move together, so this is a headline for the Matchup view; expected
  categories stays the measure the moves, the strategy and the standings use. A points league's
  one category is its own odds.

## The move model

A move is (add, drop), (add, nobody) when a slot is open, or (add, X to IL) when an injured
player can move into an open IL or IL+ slot, subject to the weekly add limit. Candidates are the
free agents available by the day the claim would process (a free agent now, a waiver player on
his clear date). A drop paired with a waiver claim takes effect when the claim clears, as
Yahoo's conditional drop does, so the dropped player keeps his games until then; a drop paired
with a free-agent add, and a free IL move, take effect on the first day. A move counts against
the add limit of the week in which it takes effect.

An IL move defers a drop; it does not avoid it (#97). The player moved comes back on the first
day of the first week the out rule lets him play: next Monday for an O, or the return date
when that is later, and he is held out until then. An INJ with a return date comes back
on it (#485); an OFS, SUSP or NA player, or an INJ with no date, stays out of every horizon and
costs nothing. On the day he comes back, the set drops its least valuable
active player by per-game value, the returning player included, and the drawer names that drop
("From Nov 4, X goes when Y returns"). This uses the starters' own ranking; it does not re-value
every choice.

Today's activation is the exception (#360, the user's ruling on Q1, 2026-11-10). A held player
whose status cleared is activated on the first day, and that drop is a decision made today, so it
is chosen by the objective (`moves.choose_activation`), not by per-game value: of the active
players, him included, the drop that leaves the queue's own score of that day highest, the week
plan's score (week gain + 0.33 × three-week gain, the matchup odds in a playoff week) when a plan
leads the queue, otherwise the three weeks, with the day's queued moves made (a move that drops
the same player is left out). A drop the keep rule keeps is never chosen. A drop the season guard
would refuse in a set (the player's rest-of-season value above the cleared player's) is skipped;
when every legal drop is refused, the season-best of them goes. The build makes a first choice on
the three weeks; the solve then chooses again on the queue's score and, when that changes the
drop, solves once more (never more). The answer and its decision entry carry it (`activation`:
`by`, `drops`), and the comeback executor (#318) runs the logged choice while it still holds on
the roster read. 224319, 2026-11-10: the comeback dropped the day's add, a streamer the plan kept
to 11-13, because his per-game value was the lowest. Held moves' and returning players' later
comebacks keep the per-game rule.

A player already in a held slot is charged the same way (#221, the ruling's fifth condition):
when he comes back inside a horizon (next Monday for an O, or his later return date), the set
drops its least valuable active player that day, him included, unless the set leaves an active
spot open for him; in the base and in every set (`moves.comebacks`, marked `returning`). Before,
the base counted his games after his return and never the drop they force, so it was optimistic
in every league with a short-term IL occupant. A set that drops him (a churn, below) has no
charge for him.

Solver (resolved 2026-10-21 by fantasyMASTER on fantasyEMISSARY's prototypes): exact search on
the #93 evaluator, not an LP. This spec first called for one LP per horizon as on the draft
board. The prototype on a prize league (13 rostered, 213 priced candidates) showed why not. The
MILP with slot-level starts, a no-benching constraint and the draft's piecewise Φ took about a
second for the rest of this week and found the exact best swap there, but on the three-week
horizon with 27 category curves it hit the 30 s limit at every k, and its k = 2 answer was worse
than its own k = 1. Summing the three weeks into nine curves brought it to 3.5–7 s per solve with
its objective about 0.05 categories low from the piecewise Φ, and the deviation prices would
have needed 2k further solves per horizon. Exact evaluation of every (add, drop) pair with
`project_week` and the odds takes 0.4 s for this week and 2.2 s for three weeks, and greedy
exact swaps found a better set than the MILP in 0.8 s in total. So:

- k = 1 is exhaustive over every candidate and every drop: exact and global, it feeds the gain
  columns and the drawer's alternative drops and adds with their prices.
- The recommended set under the add limit is greedy exact swaps (the best swap, then the best
  swap given it) followed by a replacement pass that tries every alternative for each chosen add
  and drop until nothing improves; it stops early when the next add does not pay. Each round of
  that pass keeps its best swap and its best undo apart and moves once: to the undo when it loses
  less than `min_gain` to the better of the round's start and its best swap, else to the swap when
  it beats the start (the user's ruling of 2026-11-12, #364: across 188 league-days it changed no
  recommendation and removed the one cycle seen). It is a strong
  heuristic, not a proof, so the UI says "recommended", never "optimal", and a test checks it
  against brute force on a small league where k = 2 can be enumerated.
- The deviation price of an alternative is the same search re-run with that choice forced, so
  the card can say "dropping X instead costs 0.3 categories over the next three weeks".
- Every number agrees with the Matchup card because it is the same evaluator.

Solver, revisited for the strategy engine (#110, fantasyMASTER's ruling of 2026-10-21): the
linear program is exact and fast for this week, and on the season side the exact search finds
the better set more often, which is why both run there. The Strategy card shows whichever set is
better on its weight's exact value, with its source (see "The strategy engine" below); the
Moves card keeps the search alone.

Horizons: "this week" is the rest of the current week against the named opponent, with the week
so far; "three weeks" is weeks 2–4 (the Waivers table's G 3wk span) against the field, the mean
over the eleven other teams of the per-opponent category odds on their projected rosters (the
mean of the odds, not the odds against an averaged roster), since the state holds only this
week's matchups. Every move shows both gains whichever horizon chose it, so a streaming drop's
long-term cost is visible: the solver prefers the free agent with four games to the better
player with two, which is right for that week and wrong for the next, and the user chooses.

IL: an active player whose status the slot accepts moves into an open IL, IL+ or NA slot for
free, which opens a spot without a drop; players already in a held slot whose status still fits
it stay put and are dropped only as a churn (#221, "IL churn" below). Which statuses fit which
slot, how many held slots the league has, and a held player whose status cleared are in "Held
slots" below.

Claims pending (#360): my waiver claims placed and not yet processed are made in the problem
before anything is solved (`moves.with_pending`). Each add is on the roster from his clear day
and each drop off it, a no-drop claim takes its active spot, and no move drops a claim's add or
its drop, so the searches, the streaming plan's spots line and the comebacks all count the room
the claims leave. A claim the read shows settled (its add on my roster, its drop off it, or its
add no longer on waivers) is not pending. The lineup and the views keep the roster as read.

A no-drop claim beyond the open spots makes its room through a held-slot move (#364): the fold
makes that move in the problem (`moves.owe_held`, in `held_moves` order), so the player is held
there and the IL spot taken. One IL spot therefore backs one add: a later no-drop add, a new
entry or another pending claim, finds no room through it (251146 and 258332, 2026-11-11: a
second claim "fit" on the IL move the first one needed). When fewer players can move than the
roster is over, it stays over, and the re-judge cancels the claim with no room. The moves pass
makes the move on Yahoo (AUTOPILOT §2).

### Held slots (#107, #124)

Yahoo's rule for basketball (help article SLN6863, also served as SLN28136, read 2026-10-22):
an IL slot takes a player listed O or OFS; P, Q and D are not eligible. A player in a held slot
whose real-life status no longer fits it blocks every add and claim until he is moved to an
active spot, which needs an open one.

| slot | takes | source |
|---|---|---|
| IL | O, OFS | Yahoo's help pages: confirmed |
| IL+ | INJ, O, OFS, GTD | a 2021 Yahoo post only: unverified |
| NA | NA | unverified |

INJ is no longer taken for IL: the help pages leave it out. A status the model does not know
(anything but P, Q, D, O, OFS, INJ, GTD, SUSP and NA) is ineligible for every slot, and the
lineup route says so. The table is `season.moves.HELD_ACCEPTS`, with `HELD_CONFIRMED` naming
the rows a Yahoo page confirms.

How many held slots: the league's settings page, which lists every roster position. It is read
by the public refresh after v3's settings (part `league_settings`), and the extension posts it
for the private league. Until it is read, the held slots are a lower bound, the most of each
kind any roster read fills, and the lineup route says so (`held_lower_bound`). The draft-time roster
in the league folder is never used for them: it lists no IL, which kept the stash moves of #97
from ever firing in nine of the thirteen leagues. The settings page also gives the lineup rule
(v3's `weekly_deadline` is the fallback: `intraday` is daily from today), the playoff weeks
(used before the estimate, see the Season view) and whether an injured free agent may be added
straight to an injury slot (#124's no-drop add).

A held player whose status cleared (an IL player now listed Q, say) is the first thing the
Moves card and the lineup route say: he blocks every add. The model activates him on the first
day, dropping the weakest active player by per-game value, him included, in every set the
search weighs, the empty one too, so every gain is counted from that baseline. His slot then
counts as open for a stash.

Several players eligible for fewer open slots: the latest to return takes one first (a player
not back this season before any), roster order breaking ties (`moves.stash_order`). An add with
no drop and no open spot names the held move that makes room for him (`held` on each move):
"after Brooks to IL" in the Waivers table's For column and the Moves card (#187), "Brooks to IL"
on the Strategy card. The
lineup route lists a player as eligible for every held kind the league has that his status fits,
a full one included, so the Lineup view can tell "eligible, IL full" from "eligible, 1 open" by
the slot's `open` count: when the IL is full the user decides whom to swap.

**An add's basis (#187).** Every recommended add has one of four bases, and the dashboard names
it with the rule that applied as its title:

- an open active spot, "free: open spot": no drop;
- a held move, "after Hurt to IL": an active player whose status fits an open held slot moves
  there to make room, and his return sends the weakest active player then;
- a drop, "for Reed";
- a churn (#221), "for Stash from IL, Hurt to IL": a held player dropped for the add (below).

The For columns (the Waivers table's, the Moves card's and the move drawer's drop list) show a
drop's name alone, since the header says For, and the other two bases in their words. The
drawer's line and the Queue card put the basis after the add: "Brooks for Reed", "Brooks after
Hurt to IL", "Brooks (free: open spot)".

**IL churn (#221).** A churn is an add whose drop H is a held player: `Move(add, H)`, nothing
new on the move. Dropping H opens his held slot, not an active spot, so the add still needs one:
an open active spot, or an eligible injured active player Y who moves into the freed slot and
gives the add his spot (`moves.held_moves`' `freed`, the stash order picking Y). "Drop H, Y to
IL, add Z" is so one move, one add against the weekly limit, priced against plain swaps, open
spots and stashes in the same search; with no open spot and no Y it does not fit. Its value needs
no new term: H is gone from the first day (he is dropped first, on his own), which costs the
games he would have played after his return inside the horizon and removes his return's charge;
Y's comeback is any held move's. Its rest of the season (#151) values H net of his return (none
for one out for the season), so the season guard sees the whole cost.

- **When it is offered** (the ruling's first answer): only for a free agent's add, which lands at
  once, or when H is worth nothing net of his return (out for the season, no return, or a line at
  or below a dead spot). A churn cannot be one Yahoo transaction (the roster is illegal between the
  drop and the add), so a lost claim would leave H dropped for nothing. `moves.churn_ok`; the
  problem's `claims` are the candidates on waivers.
- **Never H**: a held player the keep rule keeps (it runs its three tests on held players apart,
  `KeepRule.held`, listed as `keep_rule.held` in the payload) or whose status cleared (his
  activation is the cleared path above).
- **Shown**: basis `churn`; each row carries `held_drop` (H and his slot) beside `held` (Y's move,
  or null when an open spot takes the add), in the Waivers table, the Moves card, the drawer's drop
  list (held players are listed as drops there too) and the decision log. An `il_full` advice whose
  occupant a recommended set churns names it (`churn`: the add, what it adds to its set and the
  horizon, the three weeks' set first): "the churn adding Z below is the better use of the slot".
- **Ties go to the season** (the sixth condition). A churn and the plain swap that drops Y instead
  tie on a horizon when both are out past it. The search then takes the set worth more over the
  season, by the guard's own figure (`moves.search`'s `season`, the moves route only), so the one
  worth less net of his return goes. Each recommended move says which horizon decided it
  (`decided_by`): `season` when keeping its drop re-solves to a set worth the same on its horizon.
- **The queue** holds a churn as one entry: its held drop is made on its own first, then Y's IL
  move and the add as an open-spot claim (#221 part 3, docs/AUTOPILOT.md §2 "The held drop first").

The search prices the held move against every drop on each horizon and takes the better, and a
tie goes to the move with no drop (on the moves route, unless the drop is worth more over the
season: ties go to the season, #221). So the held move wins when the freed spot plays more than the
deferred drop costs. A plain drop wins when the drop the return would force costs more than
dropping now.

**The stash threshold** (#373, `stash_threshold`, docs/AUTOPILOT.md section 6). A knob the move
model reads at solve time and the Monday step never steps; none in every league until the user
rules on a value, and with none the engine is as described above, no test made.

- **A returning player** is one of mine, active or held, out now (back after the first day, his
  status not cleared, not a pending claim's add), back this season, and worth something then: his
  value net of return (`moves.net_of_return`) is above zero. Anyone else is never weighed by it.
- **The rule.** With a threshold `t`, he leaves the roster only when the player who keeps his
  spot is worth more than `(1 + t)` times his value net of return, both over the rest of the
  season: the alternative's per-game value above a dead spot times his games from the day
  (`moves.worth_from`). The unit is a share, so it means the same in a categories and a points
  league. At `t = 0` the alternative must beat his return at all; an alternative with no season
  value never does.
- **The plain drop and a churn's held drop** (`moves.stash_ok`, inside `moves.feasible`): the
  alternative is the move's add, from the day the move counts. A refused move is never searched,
  priced or planned. A claim's churn still needs its held drop worth nothing net of his return.
- **The drop a comeback forces** (`moves.guarded_pool`, in `moves.comebacks` and
  `moves.choose_activation`): the drop is still made. Each returning player in the pool is left out
  unless the weakest of the others by per-game value, the one who would go instead, beats his
  return by the share from that day; the weakest left goes, and with no one else the pool is as it
  was.
- **Monotone, per player.** A move a higher threshold admits a lower one admits, and a returning
  player a higher threshold leaves in a forced drop's pool a lower one leaves there too: the
  protection only grows. A whole set is not held to it: with one drop refused the search may take
  another returning player who still clears the bar.

The moves payload states the room (`room`, from `moves.room`), so the web never infers it:

- `open_spots`: the active spots free now;
- `held_open`: every held kind the league has with its open slots, a full one at 0;
- `eligible`: my active players whose status fits one of those kinds, open or full, in
  `stash_order`.

The Moves card's note reads it after the system: "1 open spot · IL open: 1" when either is above
zero, otherwise "roster full, IL full" with who waits for it, or "roster full, no held slots".

### The keep rule and the IL advice (#124)

The user's strategy rule of 2026-10-22, as ruled in docs/AUTOPILOT.md section 4. The three-week
horizon, and the season the Strategy card reads from it, value a player out for three weeks at
about nothing, so a good player out is a forced keep, not a value term (`season/moves.py`, "the
keep rule").

- **Values.** Each player's rest-of-season per-game value is Basketball Monster's line under the
  league's scorer, whatever system the solve runs on (Yahoo's are week projections). The pool's
  average is zero for a categories league's z-sums and, in a points league, the mean of the
  players the league rosters (its teams times their active spots, the best by value).
- **Protected**: all three of net positive (his value above the pool's average), not beaten by
  the best available add's value by the protection floor or more (his value plus the floor above
  the add's; the knob file's `protection_floor`, #152; `season_moves.PROTECTION_FLOOR`, zero,
  without one; a higher floor protects more, #164), and back this season. Out for the season, or INJ, SUSP or
  NA with no return date, is never protected; an O without a date is back next Monday.
- **Can't cut (#220).** A player on Yahoo's can't-cut list, as the moves executor last read it on
  an add page, is protected whatever the three tests say: Yahoo refuses his drop. Every logged
  pass row carries the page's can't-cut ids; the API keeps the newest read in
  `data/leagues/<league>/cantcut.json` (an empty list replaces it; a page with no drop table, an
  open spot, leaves it), and the solve reads it as it reads the knob file. Out, he still goes to
  an open held slot: Yahoo blocks drops, not IL moves. The queue names him protected "on Yahoo's
  can't-cut list"; a league with no file (the private league) has none.
- **Benched**: not beaten by the best add by the floor, not net positive, and back within seven
  days (`SHORT_ABSENCE_DAYS`). A replacement-level player out a few days is streamed like any
  other.
- **Forced keep.** Both are kept (`problem.kept`) on every horizon and every strategy weight,
  beside the user's locks: never a drop for the search (`drop_options`) or the program (no drop
  variable), and never the player a held player's return sends while another can go. The move
  drawer still lists them as drops, marked kept, to show what keeping them costs. A protected
  player out still goes to a held slot through the held move when one is open.
- **Value net of return**: his value above an empty line (a dead spot) times his games from his
  return to the season's last day, counted from the schedule on the days read and at the team's
  rate on the others (82 games in 174 days for a team with no day read). It ranks the IL and is
  shown for every protected player who is out; it never protects.
- **The advice** (`moves_payload`'s `stash`), for each of my players who is away (back after the
  first day, or not this season; a doubt who may play today is not): `stash` when he is
  protected and one of the league's held slots his status fits is open for him, with the best
  add for the spot it frees on each horizon; `il_full` when he is protected and eligible but the
  slots are taken, naming who should leave: a cleared occupant first, activated with the
  weakest active player dropped, else the occupant with the least value net of return, dropped
  and marked when the rule would protect him. The search drops a held player only as a churn
  (#221), named on the advice when a recommended set holds one. Then `bench` (protected with no
  slot for him, or the short absence)
  and `droppable` (the moves may take him).
- **The words.** The Waivers table says under its note whom the rule keeps and benches, and the
  Moves card lists them with their value a game against the best add's and why, then the out
  players' advice. A candidate with no move on either horizon carries the reason in words: "no
  adds left that week", or "no drop: every rostered player is protected or held", which the
  Moves card repeats.

Add limit: k is the league's weekly limit minus the adds already made this week, counted from
the transactions page. The page lists the newest 25 transactions, so a busy league's newest read
stops reaching the week's start; the count then joins the league's stored reads of the page since
the day before the week (`season/snapshots`, `api.season_reads`, #383), each transaction (an add
and its drop) once, a read joining only when it shares a transaction with those joined so far.
A read listing fewer than 25 is the league's whole list. When the joined reads still do not reach
back past the week's start, the payload's `complete` is false and its count is a floor: the
solve uses it as read, and the Queue holds the week's adds (AUTOPILOT §2).

Waiver claims (resolved 2026-10-21): the first version prices free agents and lists waiver
players with their clear dates without pricing the claim. Priority cost and FAAB bids come
later, keyed by the league's waiver setting.

The two kinds of league (#261) run under different rules, and each league's own are read:

- **The public leagues** come from Yahoo's v3 settings read: continuous waivers of 2 days, FAAB,
  4 adds a week. Their settings page says post-draft players go to waivers
  (`post_draft_players: waivers`). That is why their players pages list every available player
  as `W` with a clear date, and why no public add plays the same day: each lands at Yahoo's
  overnight run.
- **The pinned private league (31822)** has no v3 read. Its rules come from its settings page,
  which the daily opens while the route's `needs` lists it: until a stored read holds every
  field of `PAGE_FIELDS` (the rules and the scoring type), so a part parsed before a field existed catches up (#316). The page is
  not read on an interval, so a rule the league changes later is not picked up:
  - post-draft players are free agents (`free_agents`), so an add before a player's game plays
    that night;
  - waivers of 1 day, a continual rolling list decided by waiver priority, with no FAAB;
  - 5 adds a week, no season cap;
  - trades reviewed by league vote within 1 day.

**The head-to-head format (#397, the user's ruling 2026-11-15).** Yahoo runs categories
leagues in two formats:
- **Each category counts.** This is the nine public leagues: a 5-4 week adds five wins and
  four losses to the standings.
- **One win a matchup.** This is the private league: a week is one result, so a 5-4 win counts
  the same as a 9-0.

Each league's format is stored as `h2h` (`each_category` or `one_win`), with `h2h_from` saying
where it was read:
- From Yahoo's settings (`settings`). v3's `scoring_type` is `head` or `headone`. The settings
  page's "Scoring Type" row (`Head-to-Head - Categories`, or a one-win wording) is kept as
  printed in `scoring_type`.
- Else from the standings (`standings`). In a one-win league every team's wins, losses and ties
  sum to the weeks played; in a league where each category counts they sum to more.

A stored settings page parsed before the scoring type existed is listed in `needs` again (it is
part of `PAGE_FIELDS`). The league page and the landing label the format as "H2H categories",
"H2H one win" or "H2H points".

**A one-win league is judged on matchup odds (#397's second part).** In a one-win league a 5-4
week counts the same as a 9-0, so a week's value is the odds of winning the matchup
(`weekly.matchup_won`), not its expected categories. The move problem carries the format
(`MoveProblem.one_win`, from `SeasonSettings.one_win`). The evaluator's `value` for each week is
then the matchup odds, averaged over the week's opponents (this week's one, or the field's), and
summed over the horizon's weeks as before. Everything that ranks on the evaluator ranks on the odds,
with no second path:
- the single moves, the search and the recommended sets;
- the streaming plan and the week plans;
- the queue's score (the week plus `three_weight` × the three weeks, the same 0.33);
- a cleared player's drop (#360);
- the waits between a plan's steps.

What changes with it:
- **The floors.** The plan floor is 3 percentage points of odds (`stream.PLAN_FLOOR_ODDS`, the
  playoff week's floor). The categories knob `plan_floor_cats` does not apply there. `min_gain`
  stays 0.01, a point of odds.
- **The crowded-day lineup (#314)** ranks a day's sets on the odds, with a near-tie of
  `lineup.TIE_ODDS` (below).
- **The app.** The moves answer names its `measure` (`matchup`, `categories` or `points`). In a
  one-win league the Moves card, the league's row on the landing and its suggestions in Queue
  Central show each gain as points of win odds ("+2.1 pts win odds"). The card says the moves are
  ranked on matchup odds, and the move drawer shows the odds before and after.

What does not change:
- The season guard, the keep rule, the stash threshold and the weekly add rules, which rest on
  per-game values.
- The matchup odds a playoff week already used.
- The Strategy panel and trades, which still value expected categories. The Strategy panel's pool
  is ranked from the Moves card's single-move gains, which in a one-win league are odds.

A league where each category counts, or whose format is not known (`h2h` None), is valued exactly
as before. The private league stays suggestions only: nothing here places a move or sets a lineup
there.

`pages.parse_settings_page` reads the waiver, acquisition and trade rows, and
`SeasonSettings.with_slots` merges them: a field the v3 read set wins, and a field it left None
takes the page's. So the weekly cap (`adds.limit`, the solve's add limits) and the re-add span
(`season_queue.dropped_recently`) follow each league's own numbers.

A standard-waivers league's claim (#261, ruled on the issue) is priced in words, not in the
objective: the solve values a `W` add from its clear date in both kinds of league. The moves
view carries `claim` (null in a FAAB league): my waiver priority p from the league page, the
teams ahead (p − 1), the odds `(1 − q)^(p − 1)` that none of them claims the player first, and
where a win sends me (the back of the order, the league's team count). q is
`rival_claim_rate` in the autopilot settings file (docs/AUTOPILOT.md section 5, default 0.3),
a flat assumption and not a read of the players page's Adds column, so the odds say "assumed". The Waivers table's note,
its `W` cells' titles and the Moves card show "claim: odds 70% (assumed) at priority #2; a win
sends you to 12th"; a queue entry there carries no bid.

### The rest of the season beside the horizons (#151)

Every move and trade the dashboard recommends or compares also carries its rest of the season
(the ROS column): from the move's day to the calendar's last day, playoffs included, the
decision log's own figure (`decisions.move_projection`'s season horizon, #144). That is the
add's games less the drop's, each times his per-game value under the league's scorer net of an
empty line, the games counted on the horizons' days and then from the schedule as far as read,
extrapolated past it at the team's rate. The tables, the log and the scorecard so value a move
alike. It is in value units (category z or points, over the games), not expected categories,
so it sits beside the two horizons and ranks nothing; the season guard (#164, below) draws one
line on it.

The payloads carry it as `ros`, `{value, add_games, drop_games, extrapolated: {add, drop},
from, to}`:

- on each candidate's `week` and `three` option, priced on that option's drop (the move the
  row's For column shows);
- on each recommended move, with the set's `ros` the sum of its moves';
- on the move drawer's move, its drops and its other adds;
- on the streaming plan's kept moves and steps, each valued as kept to the season's end, with
  `dropped_by` naming the later step that drops a streamer; the plan's total (`ros.plan`) sits
  beside the set's (`ros.set`), and the guard's refused plan carries its own against the set;
- on the stash's freed-spot add (#124). An activation from a held slot is no pool add and
  keeps the keep rule's `net`.

A trade's sides carry `ros: {before, after, change, from, unvalued}`, and each moved player
and the fill carry `ros: {value, per_game, games, extrapolated}`. These use the moves' problem
and scorer and each player's games to the season's end as a move's are counted
(`decisions.season_games`). The fill is valued beside the trade, as on the horizons.

### The season guard (#164)

The season is what counts: a set that wins its week can still cost the season. The season
guard holds every recommended set to a rest of the season of zero or more: the sum the ROS
column shows, each move valued on its own from its day as the log values it
(`moves.season_guard`, the master's ruling on #164, 2026-10-23).

- **The line.** A set is allowed when its moves' rest of the season sums to zero or more;
  exactly zero is allowed. A move without a season figure (an add or a drop with no Basketball
  Monster line) counts as zero, so it neither blocks the set nor pays for the rest of it, and the
  total is marked partial. Nothing inside the allowed sets ranks on it. Without the league's
  scorer or a season end there is nothing to guard on, and the payload says so (`season_guard`
  null).
- **Where it holds.** The search tries every set beside the add limit's test and the guard's
  (`moves.admitted`), and so do the re-solves that price each move, so a re-solve never offers a
  set the guard refuses. The streaming plan keeps each spot's path to the guard with the plan
  around it (the base, the earlier spots' steps and the later spots' own moves); its base is the
  guarded set's, so it starts on the line. The strategy engine guards every weight's search and
  re-solves, and takes the linear program's set only when the guard allows it, else the
  search's stands (both options, A and B). The private league is guarded the same way: it is the
  same engine, and the user still makes every move there by hand.
- **The pool (#424).** The search, its re-solves and the solve without the guard all search
  one pool per horizon (`season.pool.pool_for`, pure since #430; the API passes `POOL`, `GUARD_POOL`, `MIN_GAIN`): the 30 candidates whose best single swap gains
  most (`POOL`, in that order), then the best 30 by their best single swap the guard admits
  (`GUARD_POOL`, above `MIN_GAIN`), each not already in. A pool cut before the guard ran left the
  search little or nothing when the guard refused most of the 30 (all 30 in 251146's three
  weeks on 2026-11-18), while adds just below it with an admitted move were never searched. The
  top 30 stay: an add whose best swap the guard refuses may come with another drop, or join a set
  the guard admits as a whole. Without a guard the pool is the 30 alone. The strategy engine
  appends the same list (the two horizons' interleaved, 30 in all) to its own `pool`. The
  payload's `search.pools` gives each horizon's `size` and `admitted` (how many the guard's list
  added), `search.guarded` the guard's list, and the log's `pool` block carries them (`pools`;
  the strategy entry's `size` and `admitted`). The guard itself stays a hard block.
- **What it held back.** On each horizon the engine solves once more without the guard,
  re-solves and all (a re-solve can find the costly set a plain search misses; only when the
  guard refused a set, since otherwise the solve was the unguarded one). When that set beats the guarded one on the horizon and its rest of the season is below
  zero, the horizon's `season_guard` names it: `{held_back: true, moves, gain, ros: {value,
  partial}, forgone, saved}`, each move with what it adds to the set, its rest of the season and
  the log's `season_costly` flag, then what the guarded set forgoes on each horizon and saves
  over the season. Otherwise `season_guard` is `{held_back: false}`. A strategy weight's names
  the better on the weighted value of its unguarded search's set (re-solved the same way) and a
  refused program set, with `program` when it was the program's.
- **The Moves card.** Under a set the guard changed, one muted line: "The season guard held back
  a set that gains +1.50 on the week but costs the season −95.0; this one forgoes 1.15." A
  partial total says so. The held set's moves are in its tooltip, flagged season-costly, never
  shown as recommended. The landing table's best move reads the guarded set, as it reads
  `recommended`. The Strategy card says when the guard held back the program's set.
- **The plan.** When the season guard, not the three-week guard, is what keeps the best-week
  plan out, its `reason` is `season` and `guard` gives the refused plan as for the three-week
  guard ("... but costs the season −12.4; the season guard holds it back.").
- **The log.** Each logged set carries `season_guard`: whether a set was held back and, when one
  was, its moves (add, drop, day, gain, rest of the season), its gain and its rest of the
  season, so the scorecard can tell a move the guard held back from one the user chose.

The keep rule and the season check stay as they are: the keep rule protects the players worth
more than the best add, and the check counts the moves flagged season-costly. The guard is what
keeps a set below the line from being recommended at all.

## The strategy engine (#110)

The Moves card answers one horizon at a time. The Strategy card weighs this week against the rest
of the season on one value, for a weight λ:

    λ · (expected categories this week) + (1 − λ) · (weeks left) · (a later week's)

where a later week is the three weeks ahead averaged: "rest of season, from the three weeks
ahead", the three-week horizon taken as the stationary later week, times the calendar's weeks
after this one. Since #151 it is labelled "season pace", so it is never read as the
schedule-based rest of the season the ROS column shows. Four weights make the frontier: this week alone (λ = 1); this week as much as all
the rest together (λ = w / (1 + w) for w weeks left); every week alike, the natural weight (λ = ½,
the season's own total halved); and the rest of the season alone (λ = 0). With no week after
this one there is only this week's. A points league counts matchups where a categories league
counts categories. Every value is the move model's evaluator, so the card agrees with the Moves
and Matchup cards.

The pool is the 30 candidates whose best single swap gains most, the two horizons' rankings
interleaved so the best on either is in; `pool` (up to 60) is a query parameter. Since #424 the
adds the season guard admits follow them, as on the Moves card ("The season guard"). Two solvers
answer each weight (option A, provisional until the user rules):

- **The exact search**: the move model's search (greedy exact swaps and the replacement pass) on
  the weighted value, its set then priced by re-solves as on the Moves card. Its sets are the
  first answer, about two seconds once the moves are valued.
- **The linear program**: the draft's roster MILP applied to the moves, HiGHS through PuLP.
  Binaries add a candidate and drop one of my players on one of the days an add arrives (the
  first day for a free agent, the clear date for a claim), each at most once and on each date no
  more drops than adds; a drop keeps his games before his date, and each week's adds stay within
  its limit. This week's starts are a matching of players to slots on each day; a later week's
  are capped by count at the number of starting slots. Each category's total goes through the
  draft's piecewise Φ: this week against the named opponent's final, a later week against the
  field (the other teams' projected weeks from every game their rosters play: the mean, and the
  spread between teams plus two teams' weekly noise). It starts from the search's set, runs for
  at most 10 s to a 10⁻⁴ gap, and HiGHS's own status says whether it solved, stopped at the time
  limit with a set, or found none. Since #124 it makes the held-slot moves too: a binary per
  eligible active player and open held kind, no more than that kind's open slots, never with a
  drop of his before his return. A stashed player's return day is one of the dates a drop may
  fall on, and on every date the adds arrived less the drops and the stashed players not yet
  back stay within the spots open now. The keep rule's players have no drop variable. Its set
  goes back through the evaluator, which picks the stashed players and charges the returns its
  own way, and the search's held moves and returns seed it.

The card recommends whichever set is better on the weight's exact value, and says which: the
search's, the program's, or both when they found the same adds with the same drops on the same
days. A program's set that a re-solve beats while it is priced becomes the search's answer, with
a note. Option B is one switch, `program_only`: the program's set whenever it solves to the gap,
the search's only when the program hits its limit or finds no set; the default stays on A. Under
either option the season guard (#164) holds the search and its re-solves, and a program's set
it refuses is never taken.

The field curve uses every game of the other teams' rosters rather than their projected starts.
The program's count cap ignores positions, so it overstates my own starts by the same token; on
the prize leagues' data an isolated check found the starts curve equal or worse at every point.

At the program's solution each player also gets a first-order value: the curves' slopes there
times his line over every game he plays, weighted as the program weighs the horizons. The card
lists the pool's highest outside the set and my lowest not dropped, as a ranking of whom to look
at next, not a price (the prices are the re-solves'). A player of mine whom the keep rule keeps
is marked "kept" there: low as he may rank, no move drops him (#124).

`GET /seasons/{id}/strategy?system=` returns today's run for the snapshot as far as it got and
never solves; `POST` with `pool`, `weights`, `lock` (my players never dropped, repeated) and
`program_only` starts one, replacing an older run of that league and system (`wait=true` blocks
until it finishes, for tests). A run searches every weight, then solves the programs in a
background process pool while the searches' sets are priced, then chooses. The card is the rail's
seventh: it opens on the recommended weight (the knob file's `horizon_weight`, #152, the natural
weight by default; its tab says "recommended", and nothing executes it) with a Solve button and
solves nothing on load; the
frontier plots each weight's set by its gain this week across and over the rest of the season
up, hollow the search's, solid the program's, half both, the natural weight ringed; a weight's
tab shows the set with a lock on each drop, the categories before and after, the first-order
lists and the solvers' seconds and sizes. Like every card it says "recommended", never
"optimal", and nothing in it acts in Yahoo.

## Lineups (#107)

`season/lineup.py` (core, no I/O) and `api/season_lineup.py`;
`GET /seasons/{league}/lineup?week=N&system=bbm|yahoo`, the current week when `week` is left
out, any of the Moves card's four weeks.

- **Recommended.** Each day, the players who play (the move model's schedule, out rule, games
  and returns, `weekly.playing_days`) placed by `weekly.starters`. The sets a lineup's slots can
  hold form a matroid, so the most valuable set is also the one that starts the most games: no
  legal lineup starts more. A league whose lineups change weekly gets one lineup for the week,
  each player worth his games times his per-game value. Held slots never start.
- **Crowded days this week (#314).** On a day with more players than the slots hold, in a
  categories league against a named opponent whose roster is read, the recommended starters are
  the legal set with the most expected categories won this week (`lineup.win_starters`), given
  both teams' week so far and rest of week. It is an exact search of the day's largest legal
  sets, since category odds do not add up across players; the sets are few. Days run in order,
  an earlier day as chosen, a later one as its anchor: Yahoo's starters as read, topped up by
  value, or the value set on a day not read. A set replaces its anchor only by a gain of `TIE`
  (0.015 expected categories), so the daily and late passes do not re-set Yahoo on noise; that
  figure rests on one snapshot and simulated noise. In a one-win league (#397) the sets rank on
  the odds of winning the matchup instead, and the near-tie is `TIE_ODDS` (0.005, half a point of
  odds): `TIE` converted at about a third, the share of a category's change that reaches the
  matchup when the category is likely to decide the week (0.3 to 0.5, the thin end). Today, a player whose game began (the
  schedule copy's tip-offs) stays where Yahoo has him, on or off the lineup, and his slot with
  him. Later weeks, an unread matchup, points leagues and weekly leagues rank by value. The
  Matchup and Season views' week ranks a crowded day's recommended starters first (`recommended`,
  their one source) and value fills a slot they leave; every other day stays on the value path,
  so a held player back this week keeps his games there, though the search itself counts the
  active roster only. The opponent's week stays by value, so the search is never circular. The
  Moves card and the streaming plans keep value's starters.
- **Sits to protect close categories (#482, the user's ruling of 2026-11-22).** On those same
  days, a day with no surplus included, every subset of the day's chosen set is scored the same
  way (`lineup.win_lineup`): the best replaces it only by a gain of `SIT_MARGIN` (0.05 expected
  categories, or 0.05 of the matchup's odds in a one-win league, a higher bar), and the players it
  leaves out sit with their slots open: a low-percentage shooter can lose a close FG% or FT%, a
  high-turnover player a close TO, where his counting stats swing nothing. Nobody starts in a sat
  player's place, a locked player is never sat, and there is no last-day rule: early in a week the
  odds are wide and a sit rarely pays. A day starts ten or so, so the search is about
  1,024 subsets a day. The Lineup view lists a sat player under Sit, marked, with the categories
  the sit moves and its one joint gain; the executor benches him with no fill, and Start Active
  waits while he is sat (`sit_held`, [AUTOPILOT](AUTOPILOT.md)).
- **First day.** A day before the first day a change counts (the move model's first day, or
  tomorrow in a league whose changes count from tomorrow) shows Yahoo's lineup only.
- **Yahoo's lineup.** My team page shown for the day (`lineup/<team>/<day>`), or for today the
  team page read today. A public refresh reads today and the days after it every time, and
  each day before today of this week or the last until it was read after the day (#149): a
  lineup read on its own day may change later that day. Lineup parts older than fourteen days
  are dropped when the season is saved. The private league's pages come from the routine host's
  browser, or the user's Chrome (extension 0.5.3): the route's `needs` lists the settings page until each field it gives was read (#316) and each day ahead
  not read today, and the weekly recorder's response lists them as `lineup_pages`, after the
  schedule pages, with each day of the week recorded not read after it.
- **Comparison.** Per day, the players each lineup starts who play that day; the games lost are
  the recommended count less Yahoo's, and `start` and `sit` name the difference. Two lineups that
  start the same players in other slots are no difference.
- **Games lost (#149).** The weekly record counts my player-games lost to the lineup as set:
  per day, the most of my starters and benched players who played that the starting slots can
  hold, less my starters who played (`season.lineup.lost_games`). That is the issue's rule made
  exact, and it supersedes the issue's one-by-one wording: a benched player who played counts
  when a slot he fits was open or held a player without a game, or could be freed by moving its
  starter to one, and two benched players who could take only one such slot count once. Held
  slots neither start nor count. Who played is the box-score cache's (#126): a line that is not
  empty. A day counts only with its lineup read after the day and its box scores cached; any
  other day is not read and adds nothing. The record's `lineup` is `{lost, days_read, days,
  unmatched}` (`lost` None when no day was read; `unmatched` the players of a read day's
  starting slots or bench whom no box score of the week matched), kept until a record that read
  more of its days. The scorecard's card carries it, the Progress view's league table shows it
  with the days read, and the Monday markdown sums it over the public leagues.
  A sit the recommended lineup made (#482) is sat, not lost: every fresh solve of this week's
  lineup records today's sits in the league's season folder (`sits.json`, a day's players with
  when each was first sat, the gain and the categories then), in every league, the
  suggestions-only one included, since the executor's log does not tell a sit from another bench
  move. `lost_games` leaves a recorded sit out, and the record's `lineup` gains `sat`, the games
  that would otherwise have counted as lost; the Progress view's tooltip names them.
- **Payload.** For an executor to consume later, every recommended day is slot by slot in the
  league's slot order with Yahoo player ids (`recommended: [{slot, player}]`, the bench beside
  it), and Yahoo's as read the same way with when and from which page it was read. Then the held
  slots one by one with their occupants (cleared ones marked), the open ones and the active
  players eligible for one; the rule and its source; the alerts in order (a cleared occupant
  first, then an unknown status, the held lower bound, an unknown rule); a summary (games lost,
  the days that differ, the days not read); and the players named. Each day also lists my
  players who play that day (`playing`), for the view's bench row, and `weeks` the weeks the
  route answers. Nothing here applies a lineup.
- **View.** The dashboard's Lineup view (`l`, "In the dashboard") shows the payload: a grid of
  slots by days with the differences lit, the games lost per day, and the held slots.
- **Digest.** `GET /flags/digest`'s markdown carries a Lineups section. First comes a line
  per league whose held slot holds a player whose status cleared: he blocks every add until
  activated, and the activation's drop is named. Then comes one line per league whose lineup as
  set loses a game today or tomorrow, with the players to start and to sit and the games lost.
  Both use names only, and the section is left out when there is neither. The daily routine
  posts the field as it is.
- **Script.** `scripts/season.py lineup [league ...] --all [--days 2] [--json]` prints the same
  line per league for the terminal.

### The lineup with the moves made (#550)

`season/split.py` (core, no I/O) and `api/season_lineup_moves.py`;
`GET /seasons/{league}/lineup/moves?system=bbm|yahoo`, with `add` and `drop` for one move. This
week only, and display only: no score, set, queue entry, threshold or knob reads any of it.

- **What it shows.** The rest of this week's lineup with moves made, beside the same lineup
  without them. The sets are those of the solve already made: the private league's moves that
  pass the queue's checks (`suggested`), the week plan the queue takes (`plan`), the three weeks'
  set, the week's, and each of their moves alone; or the one move the page names. The same set
  under two names is listed once. It never starts a solve: with none of today kept the answer is
  `{"solved": false}`; one made before the latest read is shown and says `stale`.
- **Kept apart from the lineup to set.** The route, its service method and its cache are its own.
  It records no sit, writes no file and logs nothing. The executor, the digest and the pre-tip run
  read `lineup`, whose payload it leaves as it was.
- **Two lineups, one rule.** Both are the Lineup view's recommended lineup
  (`season_lineup.recommended`: win odds on a crowded day, sits to protect close categories) on the
  roster the moves are valued on: my pending claims and picks made (a claim's drop gone from now,
  as the moves have it), and my held players back on their day with the drop that sends. So the count before can differ from the default view's,
  which has the active roster as read only, and the page names whoever comes back. A move counts
  from its own first day; until then its drop plays.
- **Days already played** show Yahoo's lineup as read, greyed out, with no change in them. The
  week's total counts their started games on both sides, with the rest of the week beside it; a
  day not read is named and not counted.
- **Cells.** Slot by slot in the league's order, marked `add` (the added player), `start` (started
  only after the moves) or `slot` (starts either way, in another slot). As many starters as can
  keep the slot they had before (`lineup.target_lineup`), so that a cell is lit for the moves and
  not for the order of the slots. `out` lists who started that day before and does not after.
- **Games.** Per day, for the rest of the week and for the whole week, started before and after;
  the games scheduled; and per player whose games change, started and scheduled. The totals are
  the cells'.
- **The split.** The week's gain in two parts that sum to it: **games**, the change in who plays
  when, and **per game**, the added players' better lines. Each add is paired with the player whose
  spot it takes: its drop, or through a chain of steps the player the chain began with. Two more
  teams are scored: the added player's schedule and positions with the other's line, and the
  other's schedule and positions with the added player's line. The order by value that fills the
  slots goes with the line. Each part is its mean over the two orders, so neither gets the credit
  for the two together. A set changes every pair at once.
  - An add into an open spot, or one a held-slot move or a churn frees, has nobody's line to
    replace: all games.
  - A swap can move the value with neither the schedule nor the line changed. That goes to games
    when it changes how many games I start (the drop would have gone for a returning player
    anyway), else to per game (the spread over two players in place of one).
  - With as many games before as after, the games part is one of the schedule: other days, or
    another player left on the bench. The page says "from the schedule" then.
- **Whose starters.** The counts and the cells use the Lineup view's starters; the gain and its
  parts are the Moves card's, which starts the better player by value. On a crowded day the two
  can start different players.
- **In the dashboard.** The Lineup view's head has a selector: the roster as it is (the default, the
  view as it was), the recommended sets, each move alone. The short form, "46 to 48 games, +0.12
  from games, +0.06 per game", stands on each recommended set and move, on the queue's week plan and
  in the move drawer; a click opens the Lineup view with it made, for a move that is not
  recommended too.

### The executor's steps (#170)

`season/lineup.py`'s `target_lineup`, `lineup_steps` and `apply_steps` (core, no I/O), served by
`GET /seasons/{league}/lineup/steps?date=` (`api/season_autopilot.py`; the guardrails are in
docs/AUTOPILOT.md section 2).

- **Target.** The starters are Yahoo's as read, less the comparison's `sit`, plus its `start`:
  the recommended set, never re-solved. They are placed in the league's starting slots so the
  most of them stay where Yahoo has them (an exact search over the slots), everyone else goes
  to the bench, and a held slot's player stays where he is. None when the set does not fit the
  slots as read.
- **Steps.** From Yahoo's lineup to the target one move at a time, each legal on its own: a
  player into an open starting slot first, then a bench player into his slot with its occupant
  to the bench, then a starter into another starting slot when the occupant can take his, then
  a move to the bench. The bench takes anyone (Yahoo lets it run over its count while a starting
  slot is empty), and a player moves at most once to his slot. Steps that share a slot or a
  player form a group; groups share neither, so a group can be dropped without breaking another.
- **Payload.** The day, the team page, the mode and STOP; whether the day still takes changes
  and why not; the read the steps came from; the steps with the player swapped, his tip-off and
  his group; the groups left out because a game began; each moved player's final slot; and the
  games each lineup starts (recommended, Yahoo's, after the steps). Tips come from the schedule
  copy of the day (kept beside the teams since #170); a day copied before that has none, which
  a dry run allows and live will refuse, and a team the schedule check added to the day has none
  either (#556: its player is moved like any other, the page's own lock the last word). For the page's own check the
  payload also carries the league's starting slots (`slots`) and each player's slot as read
  (`yahoo`): the extension runs only against the lineup the steps were built from.

### The moves executor's queue (#171)

`season/autopilot.py` (core, no I/O: the entries, the floor, the bid, the veto window) and
`api/season_queue.py` (the store and what a build reads); the routes and the guardrails are in
docs/AUTOPILOT.md section 2, the bid in section 5.

- **Reads, never a solve.** A build reads each armed league's last moves entry of the day in the
  decision log, its three weeks' set and knobs; the keep rule's protected players from the
  engine's build of the day (`Built.rule`, the same rule the solve ran under); the breakout
  flags; each available player's `FA` or `W` and clear date; my team's FAAB budget; my drops
  within the waiver days from the transactions page; the adds left per week from the entry's
  `adds`, less the claims placed and not processed, and its first week held when `adds.complete`
  is false (#383).
- **The scored floor's spread** pools the public leagues' scorecard rows of group `scored` whose
  judging horizon is complete (`season_scorecard.compared_move`, the rows the Monday summary
  compares; a week plan's steps one difference, `compared_units`, #221), by scoring, and never
  the private league.
- **The typical gain** is the median of the armed leagues' three weeks' moves over the last 14
  days (each day's last moves entry), by scoring.
- **The dry-run pass (PR 2, extension 0.7.0).** The routine opens each due entry's add page with
  `#pickandroll-moves` (and later `#pickandroll-moves-late`); the extension checks that entry on
  the rendered claim form and logs the claim it would place, submitting nothing (AUTOPILOT
  section 2, "The page check"). The due route gives it my team, each entry's page, the claims
  still pending, the day's entries executed and the adds left less every claim since. A dry
  run moves no queue outcome: the pass is in the log and the digest, and the entry stays due.
- **The basis (#187).** Each entry copies its move's `basis` and its held move as `held_move`,
  beside the set's `held` list, and the Queue card names it ("Brooks after Hurt to IL"). Both are
  null in an entry built from a log written before #187, and the card then says only "with no
  drop".

## Decision log (#125)

`season/decisions.py` (core, no I/O) and `api/season_decisions.py`;
`GET /seasons/{league}/decisions?from=YYYY-MM-DD&to=YYYY-MM-DD`, the last seven days to today
when left out.

- **Page looks and the routine's call (#240, ruled 2026-10-30: A and (i)).** The dashboard asks
  `GET /seasons/{league}/moves?source=page` (the web's flag only). A page look is never logged
  and never waits on a solve while an answer of today is kept for the league and system. That
  answer comes back at once with `stale: {built_at, inputs_at, reason}`: when it was built, the
  newest of the inputs being solved, and "inputs newer than this answer; solving". The solve of
  the newer inputs then runs on the page's one thread (never on the process pool from the route),
  at most one a key, under the cache's gate for that key. A second look while it runs gets the same stale
  answer. With no answer of today kept (the first look after a restart or of a new day), the
  page waits for the solve, still unlogged. The Moves card says "solving: …", asks again every
  3 s, and after 120 s stops with "still solving (this answer built …): refresh to look again";
  a refresh starts it again. A call without `source` (the routine's) is as before: it waits for
  its solve and writes that solve's entry. When the answer was already kept (a page's solve, or
  its own earlier call), it writes one entry from that answer with `built_at`, the time it was
  built, beside its own `at`. That is one entry per routine call, never two. So every call
  without `source=page` writes an entry, a look by hand (a curl, a script) included: a look by
  hand carries `?source=page`. No search deadline: the page's set and the routine's are the same
  solve.
- **Entries.** Each solve of the moves route without a source (once per day and inputs), each
  routine call that found its answer kept (with `built_at`, above) and each strategy run that
  solved appends one entry to
  `data/leagues/<id>/season/decisions/<date>.json`, the date in US Eastern, for every system
  solved. An entry holds its time, the route, the projection system with its export file, the
  knobs the solve ran with (`knobs`, #152: every knob of docs/AUTOPILOT.md section 6, the
  league's from the knob file over the code's defaults, with the system the solve ran on: the
  system and the blend weight, the horizon weight the strategy marks recommended, the keep rule's
  protection floor, #124, the streaming plan's floors, #136, and its moves a day, and the stash
  threshold, read by the move model and never stepped (#373), and the FAAB sizing, recorded
  though nothing reads it; beside them `file_system`,
  the system the knob file had in force for the league, which a route naming another overrode;
  a strategy entry also names its `recommended` weight and marks that weight's set), the first day a
  move counts, the adds left, the horizons' labels and the pool (the moves route's search pool,
  candidates and floor; the strategy's players and settings). Then one set per horizon (moves)
  or per weight (strategy):
  its moves (add, drop or nobody, the day it counts from, and the bid to make, null until the
  FAAB sizing of phase 2), the held slots it uses and the comebacks it implies (moves), the
  weight and where the set came from (strategy), its gains, and this week against the named
  opponent before and after it: each category's finals and odds, the expected categories won
  and the odds of winning the matchup. A recommended streaming plan (#136) is one more set of
  the moves route's, `plan`, its moves counting from their days. Since #164 each set also
  carries the season guard's record, `season_guard` ("The season guard"). From #187 each move
  records its basis on every set (the moves route's, the plan's and the strategy's): `basis`
  (`open`, `held` or `drop`, `decisions.basis_of`) and `held`, the held move it takes (null
  except for `held`). Both are read from the set as a whole, as the payload reads them. An entry
  logged before #187 has neither, which reads as unknown; the scorecard's split by basis comes
  later. A strategy run cut off before it solved logs nothing. A failure to write loses that entry, never the answer.
- **Moves in value units (#126).** From 2026-10-22 an entry also keeps its `scorer`: the
  league's, the keep rule's (Basketball Monster's lines over the players the league rosters),
  as data (`weekly.scorer_of`: a points league's weights, or each category's spread and, for
  a percentage, the pool's rate its impact column weighs a line's attempts by, unrounded), so
  the scorecard values the actual lines exactly as the solve valued the projections, without
  rebuilding the scorer from an export that may be gone (master's ruling, 2026-10-22). Each
  recommended move keeps its own `gain` on each horizon as
  the solve priced it (the set with it against the set without it; null for a strategy move
  left unpriced) and its `value`: the add's and the drop's per-game value under the scorer net
  of an empty line, and on each horizon its first and last days, the games each was assumed to
  play there (the add's from the day the move counts, the drop's given up from that day or from
  his return when later) and the move's value, the add's games' less the drop's. An entry
  logged before them projects no move in value units, and the scorecard values the moves
  matched to it with the scorer of the entry nearest them ("Scorecard", realized value). From
  2026-10-23 each horizon of a move's value also splits it by category (`cats`: a categories
  league's categories, a points league's scoring stats, summing to the value; #129).
- **My moves.** My team's rows on the transactions page, one per row group: an add with the
  drop that came with it, a lone add or a lone drop, with its time and the bid as read (`bid`,
  dollars, from Yahoo's `$5 Waiver`; null for a free agent's add). A trade is not a move here.
  The page prints its times without a zone, in the zone of the Yahoo account that opened it;
  they are read in US Eastern (`season_decisions.TRANSACTIONS_TZ`), an assumption, since the
  user's Mac runs on US Central.
- **Match.** Each move against the latest entry logged before it, over every set of that entry:
  `as_recommended` (a set holds the same add with the same drop, nobody being an open spot or a
  held slot), `differently` (a set adds the same player for another drop or drops the same
  player for another add), `not_recommended` (no set names either player) or `no_entry`
  (nothing logged before it). The entry may be older than the range shown. A move with an
  entry within an hour of it, before or after, is flagged `near`: a wrong zone could have
  matched it to another entry, so its kind is checked before it is scored.
- **Payload.** The entries in the range, oldest first; my moves in it, each with its match and
  the entry it was matched to; the count per kind and of the near ones; when the transactions
  page was read; and the names of the players in both. The private league answers the same from
  its posted page. The Monday scorecard (#126) reads it.
- **Pages.** A public league's refresh reads its transactions page. The private league's is read in
  the routine host's browser, or the user's Chrome: the weekly recorder's response lists it as `transactions_page` until a page
  read that day is posted, and `scripts/season.py record` prints it after the lineup pages.
- **Script.** `scripts/season.py decisions <league ...> [--from] [--to] [--json]` prints each
  solve with its sets, then each move with its match ("near a solve" when flagged), one per
  line, times in US Eastern.
- **Routine.** An entry is written only when something solves: the Moves card, the landing
  grid's solve button and the Strategy panel's run. The digest solves nothing, so for an entry
  every day the daily routine asks `GET /seasons/{id}/moves` of each league after its refresh
  (docs/AUTOPILOT.md, the daily row).

## Scorecard (#126)

`season/scorecard.py` (core, no I/O) and `api/season_scorecard.py`;
`GET /seasons/{league}/scorecard?week=N&system=bbm` and `GET /seasons/scorecard?week=N`, the
last recorded week when left out, each week on the system in force when it began when `system`
is left out (#152). The metric is docs/AUTOPILOT.md's, section 6.

- **The projection.** A week's is the decision log's last entry on the system scored whose
  first day is the week's first: a solve that saw the whole week, before its first game (once a
  day's games begin, a solve's first day is the next) and whose week block is that week (#488:
  the block's `week`, or for an entry logged before it the week its horizon's label names). A
  Sunday-night solve is stamped with Monday's first day while its week block is the week just
  finished ("week N has no days left"), so it never projects the week after; when that week's
  Monday solve failed, the week is unprojected, as intended. Its week block before any move gives each
  category's finals and odds, the expected categories won and the odds of winning the matchup.
  A week without one is unprojected: shown, but in no sum. Week 1 is unprojected (the log began
  on Oct 22). With no system named (#152), the system scored is the one in force when the week
  began: the `file_system` its first week-start entry recorded (`bbm` for an entry logged before
  entries kept it). The projection is then the last week-start entry with that `file_system` that
  was solved on it, so a change of system made on the week's Monday leaves the week on the old
  system for both halves. A named `system` wins. A move with no scorer of its own borrows the
  nearest entry's solved on the system in force when it was logged.
- **The result.** The weekly record's (#97): my categories won, lost and tied (a points
  league's points), the outcome, and each category's totals, a percentage from its makes and
  attempts to Yahoo's three decimals, the lower turnovers winning; my rank and record after it.
- **My moves.** The week's transactions as the record keeps them (`transactions`: every
  transactions page read from the day before the week to a week after it, a row group once
  however many pages listed it; the page lists only the latest few dozen), or for a week
  recorded before the record kept them, the season's page. Each is matched to the entry before
  it as the decision log matches (`as_recommended`, `differently`, `not_recommended`,
  `no_entry`, `near`); a move made as recommended carries the entry's `gain` and `value` for it.
- **Pooled.** Over the public leagues that projected the week: the matchup odds' Brier score
  (a tie half a win) and the category odds in five buckets of 20 points, each with its count,
  its mean odds and its share won; a points league's one category is its matchup, in the Brier
  score only. The leagues that did not project it and those not recorded are named; the
  season to date pools every projected week the same way. The private league is shown apart
  and never pooled: its moves are suggestions only.
- **Season to date.** Per league: the record, the projected weeks' expected wins (the matchup
  odds summed) against the wins (a tie half), the expected categories against those won, the
  standing after the last week, and the moves by match with the logged projections' value
  summed on each horizon.
- **Realized value (part 2).** `season/realized.py` (core, no I/O) and
  `sources/boxscores.py`. Each move's added player's games in its span less the dropped
  player's, both from the move's time on (a game that began before it is neither's), each
  game's actual line valued with the entry's scorer (`weekly.net_value`, the units the entry
  priced the move in), every game the two played counting whoever started. The spans are the
  projection's horizons from the move: `week`, from its day to its week's end, and `three`, the
  three matchup weeks after it (master's ruling, 2026-10-22). `lag_days` is the days from the
  matched entry's first day to the move's: a late execution's shortfall reads for what it is,
  and at zero the spans are the logged ones. A span counts through its last day read without a
  gap from its first (`through`, `complete`, and the days over but not read in `missing`). The
  scorer is the matched entry's; a move with no entry, or one matched to an entry logged before
  entries kept their scorer, borrows the scorer of the entry nearest it on the league's system
  scored (`scorer.own` false) and is realized only (ruled 2026-10-22). A later move that drops
  the added player counts his games from then on against itself, so a stream's moves add up to
  what the spot made. Each span also splits its value by category (`cats`, as the logged
  projection does; #129). A move made as recommended carries its set's odds of winning the matchup
  and its expected categories before and after the set (`projected.odds`), and every move the
  knobs in force at the entry it matched (`knobs`).
  - *Box scores.* A refresh (a public league's, and a private league's extras) caches every day
    of the season to yesterday not cached yet, oldest first, at most 14 a refresh: the date's
    scoreboard, then each final regular-season game's summary, every player's line (minutes,
    points, makes and attempts, threes, rebounds offensive and defensive, assists, steals,
    blocks, turnovers) and the injury report's players with no line. A date is written to
    `data/boxscores/<date>.json` only once every game on it is over or will not be played on
    it, and is never read again. The scorecard reads the cache only.
  - *Matching.* A Yahoo player's ESPN id once matched is kept (`data/boxscores/ids.json`);
    otherwise he is matched by name among his NBA team's players in the span's games, else by
    the name alone over every team (a trade inside the span), with the names normalised as the
    projections' are. A player matched by neither is a gap: his team's games in the span are
    counted in `gaps` and the span has no value, never a zero; until his team plays there is
    nothing to miss. On 2026-10-22 the rostered players of every league whose team had played
    matched 185 of 188, all on their own team; the three left were in neither the box score nor
    the injury report of their team's game.
  - *Groups.* A move has a realized value (`valued`) when its time is on the page, a scorer
    values it and its week's span has a day read and a value; else `reason` says why
    (`no_time`, `no_scorer`, `not_read`, `unmatched`). Each move is then in one `group`:
    `scored`, projected by its own entry (made as recommended) and realized under its scorer;
    `realized_only`, realized with no projection of its own or under a borrowed scorer; or
    `unscored`. The moves summary counts the three, sums the realized value of every move
    realized on each horizon through the days read, counts the spans complete, the unscored by
    reason and the gap games, and over the scored moves whose judging span is complete
    (`compared`, null for none) sums their projected and realized values, the realized share of
    the projected (none when the projected sum is not positive), how many realized in the
    projected direction (`same_way`) and how many were judged on each horizon (`horizons`).
  - *The judging horizon* (#143, ruled 2026-10-23). Every move is judged on the horizon its set
    was recommended for, written on its row as `judged`: the week's set and the streaming plan on
    the week, the three weeks' set on the three weeks after, the strategy's set under the week
    weight on the week and its others (the even and the natural weights) on the three weeks after,
    a move with no projection of its own on the week, and (#144) a strategy set solved under the
    season weight on the season once its projection has that horizon. `compared`, the sentences, the markdown
    and the Progress screen all count the same moves on the same horizon; a move keeps its
    values on every horizon beside it.
  - *The season horizon* (#144, ruled 2026-10-23). The season is what counts, so every move
    also carries a `season` horizon, shown beside its judging figure, never in its place. The
    decision log projects it from the move's day to the calendar's last day (the league's, the
    playoffs included, where the keep rule's `games_left` counts to). Its games are:
    - on the week's and the three weeks' days, those horizons' own counts;
    - after them, from the day the player is back as the keep rule reads it (none when he does
      not return this season), his team's games on each day the schedule was read, and on the
      others his team's games a day over the read days. Those last games are extrapolated, and
      `extrapolated_games` says how many, for the add and the drop. The rate is never the
      player's own three-week games, which are zero while he is out.

    The realized value has a `season` span over the same days, complete only once the season
    ends and "so far" until then. The summary sums it beside the others; its gaps are not
    counted, since it overlaps the other spans.
  - *The season check* (#144). At decision time the log flags a move `season_costly` when both
    hold:
    - its projected value on its judging horizon is above zero;
    - its season projection is below zero, whatever the keep rule's protection floor (#164:
      the floor only decides who is protected; the season guard draws the same line).

    A move logged before the flag has none. The row carries the flag. The summary counts the
    moves projected below zero over the season (`season_negative`) and the flagged
    (`season_costly`, of those `checked`), each with how many of the scored among them realized
    below zero so far (`below_so_far`). A sentence on the Progress screen says the same by unit.
    The check measures the keep rule; it changes nothing in the engine.
- **Markdown.** `markdown` in the all-leagues answer, for #127: leagues by id, no team or
  league names, no projected player line; the odds, results and standings as aggregates, a row
  per league, the private league in its own table, and my moves by the players' names and how
  they matched, then the moves realized, this week's and the season's to date, pooled over the
  public leagues and apart for the private one, in counts and ratios only: the scored with
  their realized share of the projected and how many went in the projected direction, each on
  its judging horizon, the realized only, the unscored by reason and the gap games, and once a
  move has a season projection, the moves projected below zero over the season and the flagged
  season-costly, each with how many of them realized below zero so far. No value in scorer units
  appears there, for a move or summed (master's ruling, 2026-10-22: docs/AUTOPILOT.md section
  8 keeps Basketball Monster numbers and what reduces to one out of the issue); the values stay
  in the JSON, the script's lines and the card. Since #149 a line sums the player-games lost to
  the lineup over the public leagues, with the league-days read of those recorded ("Lineup: N
  player-games lost over the public leagues (D of T league-days read)"), left out when no day
  was read.
- **Script.** `scripts/season.py scorecard [league ...] [--week N] [--json]`: the week's
  markdown, or one line per league named.
- **The card (part 3).** Card 8 on the league page's rail, Scorecard: the last recorded week
  by default, the arrows stepping through the others; its line (the matchup odds and expected
  categories projected, or "not projected", the result, the standing after it), then its moves,
  each with its day and how it matched under it, its projected value on its week, and its
  realized value on its week and on the three weeks after, in the scorer's units (a points
  league's to one decimal, a categories league's to two). A move realized only, or unscored,
  shows its values dimmed or a dash; a row's tooltip lists each span's games, how far it was
  read, its gaps and missing days, a borrowed scorer and the lag. Then the season to date: the
  record, the wins and categories against the projected weeks' expected, the Brier score, and
  the moves summary (the three groups, the realized sum, and the scored moves' realized sum
  against their projected, its share and how many went the projected way). In the private
  league the card says "suggestions only".
- **Placed on its own decision, fills and swaps apart (#517 PR 2, #515).** The match above pins
  a move to the last solve logged before Yahoo processed it, which is often not the solve that
  placed the claim: a claim placed at night lands at the 4 am run, after the next solve. So each
  move the queue placed also carries `placed`, beside `match` and `group`, which stay as they
  were:
  - *The join* (`season.history.placed_made`, the History screen's): over the weeks shown, in
    the queue's order (day, then id), a placed entry (`claimed` or `added`) takes the oldest add
    of its player on or after its day, each add once; a claim the queue settled `lost` or
    `lapsed` takes none. A move no placed entry made (by hand, before the queue) has `placed`
    null.
  - *The block:* the queue entry's id, its `decision` (the decision log entry that placed it),
    its set and basis, its `kind` (`fill` when the entry drops nobody, `swap` otherwise, a churn
    among them: `fills.is_fill`), the bid placed, the decision's projection of the move, its
    judging horizon, its realized value on the decision's scorer (the row's own when the decision
    is the entry it matched) and its group.
  - *The summary* (`moves_summary`'s `placed`): fills and swaps apart, each with how many, how
    many projected and scored, the bids placed, the realized value on each horizon and the scored
    ones compared on their judging horizons (`compared`, as above); and `not_placed`.
  - *Not landed:* each week lists the claims the queue placed on its days that never landed
    (`lost`, by the entry's day): kind, bid placed, `lost` or `lapsed`, and for a lost one the
    rival's winning bid where a stored public read of the transactions page shows it
    (`sim_bids.winners`: the first other team's `$N Waiver` add of the player from the claim's
    placing to four days after, read only from the snapshots named for those days); none shown
    otherwise. `lost` means another team has the player, not that my bid lost: a winning bid
    below mine (`outbid` false) means my claim failed for another reason; on the 12-07 copy two
    of the five lost claims with a winner shown were such (a $0 win against my $1 and $4).
    `lost_counts` and the season's `lost` count them by kind, with `outbid`.
  - The noise floor's spread (`scored_differences`) is pooled from these blocks since #527 (the
    user's ruling of 2026-12-09): each placed move on the decision that placed it, a week plan's
    steps one decision, and a move no placed entry made left out. The hill-climb's `over`, the
    Progress view's `compared` and the gates ledger stay on the match.
  - On the card each placed row says `fill` or `swap`, the bid placed, and "on an earlier solve"
    when the decision is not the solve it matched; the week's claims that never landed follow
    its moves; the season to date adds a placed line and a not-landed line.
- **The gates' shadow ledger (#517 PR 3).** What each gate of the moves queue held back, valued
  from the box scores as if it had been made, against what the same gate let through
  (`season.gates`, pure; the payload's `gates`). Reporting only: no knob, threshold or switch
  reads it, the frozen knobs stay frozen, and no automatic step acts on it until the user rules.
  - *The gates:* the noise floor (`below the noise floor`), the day's cap (`over the day's cap`),
    the add reserve (`held for the week's reserve` and the recut's hold), the season guard
    (`season-costly`), and a claim a rival got (placed and resolved `lost`).
  - *Blocked:* a held (add, drop) counts once per gate, on its first held day. It is left out as
    delayed when I added the same player on or after that day: the gate only moved it. A shadow
    move lands as a waiver claim at 04:15 Eastern on its logged clear day (`from`), or as a free
    agent at 08:00 Eastern on its own day, and is valued on its decision's scorer (`placed_move`,
    the scorer of the solve that recommended it) on the judging horizon. A lost claim is valued as
    if it had been won.
  - *Its limit:* a shadow move holds both its players over the whole span and ignores whether
    the spot was later filled another way. A blocked fill (no drop) is marked `filled_later` when
    I added a player without a drop between its day and the end of its judged span; those are
    counted on each side's summary and pooled (`counted.filled_later`) so a reader can discount
    them.
  - *Let through:* the placed moves that landed and that the gate checked: the floor, a move
    neither on a week plan nor a fill under fills first, with `floor.below` empty; the guard, one
    whose `season_costly` was checked and false; the cap, a move on a day the cap held another;
    the reserve, a swap on a day of a week whose reserve held another; the lost claims, the claims
    won.
  - *Values:* a decision's realized value on its judging horizon, counted once the horizon is
    over; a week plan's steps make one decision, valued once every step is.
  - *Per league* (the scorecard's `gates`): per gate and side, how many decisions, how many
    valued and their sum; the rows themselves (`rows`), the delayed count and the claims lapsed.
    The card adds a Gates line.
  - *Pooled* (Progress `gates.pooled`, by scoring, the public leagues only): per gate, the mean
    value of a blocked decision and of one let through, and blocked less let through, each with a
    95% percentile interval (the Monday review's level) from 2,000 bootstrap draws over
    league-weeks (seed 517, so every read gives the same answer). The leagues share players, so
    these intervals run somewhat narrow; the display and the note say so. Under five blocked
    decisions, under three league-weeks or nothing let through is "too few to judge". The Moves
    view shows the table; a league's panel its counts.
  - *The Monday note* gains "## The gates": each gate's counts, means, difference and interval,
    and whether the interval excludes zero, with the two limits above. The #127 comment says
    counts, that verdict and the limits only, no values.

## Streaming plans (#136)

A marginal spot is worth more as a stream than as a seat (user, 2026-10-22). When an active
spot's occupant is below the waiver replacement level, turning the spot over several times in a
week buys more games, and more of the week's categories, than any single add, and costs nothing
on the three-week side because nobody worth keeping is lost. The Moves card's single moves
cannot say "add A now, drop A for B on Thursday"; the plan can.

- **The model.** A move gains a `day`, its effective day, at or after the candidate's earliest
  (the first day for a free agent, the clear date for a claim), and a drop may be an earlier add.
  A set of dated moves is a roster timeline: the evaluator derives each player's `available_from`
  and `gone` from it and values it with `project_week` as it values single moves, which keep
  their one day and are unchanged.
- **Stream spots.** The active spots whose occupant is below the waiver replacement level, the
  best available add by rest-of-season per-game value, and neither protected nor bench-kept by
  the keep rule. The weakest two at most (`STREAM_SPOTS`); the planner takes them one after the
  other, each with the earlier spots' plans made and the later spots' own moves from the set, so
  a spot never takes the adds the set gives another. The base is the week's set less its moves
  that drop a stream spot's occupant. Open spots are not streamed: the set fills them as before.
- **The plan.** For a spot, a path over the days left in the week: who holds the spot each day,
  under Yahoo's rules and the autopilot's: the week's adds left, one per step; a free agent
  available at once, a player I drop on waivers for the league's waiver period
  (`waiver_days`) and not re-addable inside it, a waiver player available from his clear date;
  a player whose game has begun locked until the next day; at most two executed moves per league
  per day (docs/AUTOPILOT.md, section 2); the step's add with a start slot that day under the
  lineup rules.
- **The search.** A dynamic programme over days (`season/stream.py`) with a cheap score per day
  and holder: his per-game value under the league scorer, net of an empty line, when he has a
  game that day and would start it beside the rest of the roster. A whole path also counts its
  last holder's games in the three weeks after at the same value. It keeps the best five partial
  paths per holder and adds used (`KEEP`); nobody holds a spot twice in a week, which is stricter
  than Yahoo's waiver period and keeps each player's timeline to one interval. The best eight
  whole paths (`EXACT`) are valued exactly with the Moves card's evaluator against the spot as
  the set leaves it (its own move for the spot, else the occupant kept), and the spot's plan is
  the one with the best week among those no worse on the three weeks after. The single-move set
  stays the baseline: a plan is recommended only when its exact week value beats the set's by
  more than the floor until the scorecard (#126) sets a noise floor: `PLAN_FLOOR_CATS`, 0.10
  expected categories, in a categories league, and in a points league, whose week is the
  matchup's win odds on [0, 1], the same share of the scale, `PLAN_FLOOR_POINTS`, 0.01. Both are
  knobs (docs/AUTOPILOT.md, section 6) the decision log records. It is a heuristic, so the card
  says "recommended", never "optimal", and a test checks it against brute force on a small league.
- **Horizons.** A plan lives inside the current week, and its final holder stays: the
  three-week horizon values him as it does any add. A plan never costs the three weeks after
  against the set (above), a hard rule for the autopilot, which cannot weigh a week's gain
  against a later cost the way the user can; its three-week change shows beside its week gain.
  When the plan with the best week would clear the floor but costs the weeks after, the payload
  says the guard refused it and gives its steps, games and gain on both horizons, so the user
  sees the trade and can make it by hand. The season guard (#164) holds the plan too: when it,
  not the three-week guard, keeps the best-week plan out, the reason is `season`.
- **Output.** The moves payload's `plan` beside `recommended` (null without a stream spot):
  `base`, the set's moves it keeps; `steps` by day, each a move (`add`, `drop`, `from`, its day)
  with the `spot` it turns over and its own gain on both horizons (`marginal`, the plan up to it
  less the plan before it, so the gains telescope); `spots`; my started `games` this week with no
  move, the set and the plan; the `held` slots and `comebacks` as a set has them; the `adds` of
  the set and the plan; the expected categories (`value`) with no move, the set and the plan on
  both horizons, and the plan's `gain` on the set; `recommended`, and `short`, how far its week
  falls short of the floor, and `reason`, why it is not recommended: `short`, under the floor,
  `guard`, or `season` (the season guard's refusal, #164), with `guard` the refused plan (its
  steps by day, the spots, my started games with it, its gain on the set on both horizons and
  its rest of the season less the set's). The Moves card shows a Streaming plan section
  under the week's set when it is recommended: the steps by day with each one's gain, then the started games and the
  adds against the set and the set's moves it keeps. A plan not recommended is one muted line
  instead, what it would have bought ("Streaming Grant's spot buys 2 more started games for +0.04
  this week, under the 0.10 floor."), or for the guard's refusal what it buys and costs
  ("... for +0.15 this week but costs 0.47 over three weeks; not recommended.", its steps in the
  line's tooltip). Every moves entry of the decision log (#125) carries the plan's verdict,
  `plan`, whatever it is: recommended or not and why, the plan's and the set's expected values
  on both horizons, the shortfall, the floor and the refused plan's gain and rest of the season
  when a guard refused one, so the scorecard can count the plans foregone and judge the floor; null without a stream
  spot. The log keeps a recommended plan's steps as one more set, `plan`: the kept moves, then
  the steps, each with its `from` and the #126 fields, the step's `value` counting the add's games and the drop's from the step's
  day (the drop may be an earlier step's add), so the steps' values sum to the plan's and the
  scorecard scores a stream like any move. `scripts/season.py decisions` prints the plan's moves
  by day. The executor (docs/AUTOPILOT.md, phase 2) takes the day's step only; the plan is
  re-solved every morning.
- **Out of scope.** FAAB bids on a stream's claims (section 5 of docs/AUTOPILOT.md applies
  unchanged), plans across weeks, the executor's clicks.

## Week plans (#221 part 2)

The streaming plan turns over a weak spot; a week plan orders the week's moves of every kind
(user ruling on #221, 2026-10-29: current week only, beam 8, the step's seconds in the payload).
`season/plans.py` (pure) and `season_moves.week_plans_payload`.

- **A plan** is at most four dated moves (`PLAN_STEPS`) inside this week: each step a
  `moves.Move` with its day, its drop on the roster, held, or an earlier step's add, at most the
  daily cap a day, and `moves.feasible` on the whole (room, the churn rule, the weekly adds). A
  churn is a step like any other.
- **The pool** is blocks: the week's twelve best single moves (`SINGLES`, each with its two best
  drops, `DROPS`) from the week's `single_swaps`, each a block of one, and each stream spot's
  chain from the streaming plan, whole, so a step that drops an earlier step's add never comes
  without it; the chain the three-week guard would refuse (`guard=False`, the season guard kept,
  #332) unless the moves budget has run out (#306), when it is the guarded chain. The three weeks'
  set's moves join too, so a plan can carry a lasting pickup with the week's streamers.
- **The search** is a beam over the blocks, eight wide (`BEAM`), by a cheap score (each block's
  own score, below; its week gain in a playoff week); the eight best (`EXACT`) are valued exactly
  with the Moves card's evaluator.
  Every searched plan passes the season guard. A heuristic: "recommended", never "optimal".
- **The steps' increments.** A step's gain on each horizon is the plan up to it less the plan
  before it, so the increments telescope to the plan's total.
- **The roster's own changes** inside the week are zero-choice steps on their day (`backs`): a
  cleared player's activation, a held move's comeback, a held player's return (#221 part 1), each
  with the drop it forces. A held return's `gain` is the plan with him back less the plan with
  him held past the horizons; shown, never summed in the total (null for the others).
- **Plan 1** is the recommended week set unless a searched plan beats its week by the plan floor
  (`stream.floor_of`); the others by their week, five at most (`WEEK_PLANS`), distinct by adds
  and days (`plans.key_of`, never the drops: of the searched plans with the same adds on the same
  days only the best score is kept, and none with the set's). The queue's plan outside the five
  takes the last place. Plan 1, the week's recommended set, may take more steps than four or more
  moves a day than the cap; the searched plans may not.
- **The queue's plan** (the user's ruling of 2026-11-06, #332). A set's or plan's score is its
  week gain plus `three_weight` times its three-week gain (`plans.score`; the knob, default 0.33,
  0 to 1, never moved by the Monday step), in expected categories, points in a points league:
  standings count each category as a win, and the matchup odds are a headline beside it. In a
  one-win league (#397) the gains are the matchup odds themselves, the week's plus `three_weight`
  times the three weeks' summed, and the floor is 3 percentage points. The
  queue takes the plan with the highest score among those that keep the rules (`plans.valid`, so
  plan 1 over the step limit or the daily cap never does), pass the season guard and beat the
  three weeks' set by the plan floor on the score (`plans.for_queue`), else the set. From
  `Season.first_playoff_week` on the score is the matchup odds (`ev.odds("week", moves)`), the
  floor 3 percentage points and the three weeks do not count; with no opponent read no plan
  leads. The plan that leads is then trimmed (`plans.trimmed`, ruled 2026-11-06): a step comes out
  when the plan without it stays valid and passes the season guard and its score falls by less
  than half the floor, leave-one-out rather than by increment, the lowest first, until none
  qualifies, and the trimmed plan must still beat the set. A weekly add and a claim are not spent
  on a step that gives the plan nothing. A chain step a later step drops stays, since the plan
  without it is not valid. The Moves card keeps the plan as searched; the queue, the log and what
  executes are the trimmed plan, in the last place when it is not among the five. The decision log
  keeps it as
  one more set, `week_plan`, its steps by day, each with its increment as `gain`, its `score`
  (what it adds to the plan's, its bid's measure), its `after` (the
  steps before it) and `plan` (the plan's id, `<entry id>:week_plan`, its day, its step and
  steps, its matchup odds and the set's); the queue then takes its steps instead of the three weeks' set (docs/AUTOPILOT.md
  section 2, "The week plan"). The plan is the unit for the floor and the season guard, and the
  scorecard judges its steps made as one decision (`season_scorecard.compared_units`: their
  projected and realized values summed on the week, its judging horizon, with the three weeks and
  the season beside it), in the Monday summary and in the noise floor's spread.
- **Output.** The moves payload's `week_plans`: `plans` (each with `source`, `set` or `search`;
  `steps` with `add`, `drop`, `from`, `held`, `held_drop`, `basis`, `gain` on both horizons,
  `score`, `ros` and `after`; `backs`; `total`; `ros`; `score`; `matchup`), `queue` (an index,
  null for none), `judged` (`weight`, `playoff`, `floor` on the score and the three weeks' set's
  `set`: `score`, `matchup`), `floor`, `limits` and `seconds`; null with no day left in the week.
  `search.seconds` beside it times the whole moves solve. Every moves entry of the decision log
  carries `week_plans`: each plan's source, moves, total, rest of the season, score and matchup
  odds, the queue's index, `judged`, the floor and the seconds, so the choice can be replayed.
- **Out of scope.** Plans across weeks; the Moves card's section is part 2b.

## Your picks (#434)

The user ruled on 2026-11-19 that we take chances on players who may outplay their projections,
above all when the drop is a marginal player. A pick is a player the user names: the moves solve
makes it, and the solver fills the adds left around it.

- **Where.** In each league the pick names (all by default) where its player is available, on no
  team and with a projection. A pick leaves a league once its player is on any team there, mine
  included, and every league at its expiry (7 days unless set).
- **The move.** `season.picks.forced`, on the roster the pending claims leave (#360): the pick
  takes its add's effective day (a claim's clear day) and one add of that day's week, the picks
  before it counted; a week with no add left skips it, and it waits for the next week's adds. Its
  drop is the one the user named where that player is mine, else the option (an open spot, a held-slot
  move, a drop or a churn) whose set with the picks before it scores best on the queue's score:
  the week plus `three_weight` times the three weeks, the matchup odds in a playoff week. The keep
  rule, Yahoo's can't-cut list, the held-slot logic, the stash threshold and the pending claims
  apply as for any move: a named drop the keep rule keeps skips the pick. The season guard and the
  noise floor do not: the pick is the user's call.
- **The solve.** The picks made are folded into the problem like pending claims
  (`season.picks.fold`): each add on my roster from its day, never a later move's drop or held-slot
  move, its drop gone, and one add fewer in its week's limit. The keep rule is read again on that
  roster. Every set, re-solve, plan, guard and comeback is then solved with the picks made. The
  lineup and the roster views keep Yahoo's roster as read (`Built.real`).
- **The record.** The moves payload's `picks` (only with a pick in force): `moves`, each with
  `decided_by` `pick`, what it adds to the picks on each horizon (`marginal`) and to the queue's
  score (`score`), its rest of the season, whether its drop is the one named, the user's bid and
  its expiry; and `skipped`, each with why. The decision log adds the set `pick` after the others,
  its moves logged on the roster before the picks, and `picks.skipped`. The Moves card shows them
  as "Your picks"; the queue takes the set first (docs/AUTOPILOT.md, "Your picks"). With no pick in
  force the payload and the log are today's, byte for byte.

## The breakout flag

A pickup that might be a long-term asset deserves a sign on the card distinct from his
three-week number, because the number is built from projections that lag a role change by days.
The flag combines four signals, each shown with its evidence, and never adds anyone by itself:

1. **Adds surge.** Yahoo-wide adds in the last day from the buzz index, and the change in
   percent rostered on the players page, both against the player's own baseline (a player at
   2 percent rostered gaining 5 points is a louder signal than a star gaining 5).
2. **Minutes trend.** Minutes and usage over the last 7 and 14 days from the past-days export
   against his season per-game projection; a player playing eight more minutes than projected
   for two weeks is a role change.
3. **Value gap.** Basketball Monster's rest-of-season value against percent rostered: a player
   ranked inside the top 120 and rostered in under half of leagues is undervalued by the market.
4. **Opportunity.** A teammate at his position on the injury list with a multi-week note
   (from the news sweep), which is why the minutes moved.

Each signal is a score from 0 to 1 and the flag has three levels (watch, add, must-add) from
their sum, with the thresholds tuned on last season's buzz index history once two weeks of
data exist. The flag appears on the Moves card and on the free-agent list, and a daily digest
of flagged players across all leagues can go out as an alert (channel: see the open decisions).

As built (#95, PR #104, 2026-10-21). The flag is computed when read and cached like the moves;
a refresh stores the day's buzz index, keyed by the NBA day, under
`data/leagues/_shared/season/`, the injuries are the newest weekly export's (#556), and the past-days export is imported from the browser's download
with `draft_day.py past-days 7|14`. Scores: adds surge is the louder of the day's gain in percent
rostered over yesterday's level (floored at 1 percent; a gain of 2.5 times the level scores 1)
and today's Yahoo-wide adds against his median over at least three earlier days (log-scaled, 8
times scores 1), with his rank on the buzz index as the fallback until that history exists (first
1.0, fiftieth 0.3). Minutes trend is the smaller of the 7- and 14-day gains in minutes a game over
the rest-of-season projection, over 8 minutes, with floors of 2 and 4 games, and a usage gain over
5 points at half weight, combined by max. Value gap is (1 − rank/240)(1 − pct/50) for a rank
inside 120 on the league's own scoring and under 50 percent rostered. Opportunity is the
projected minutes of teammates in his position group listed out in the weekly export for 14 or more days,
over 30 (15 for a teammate without a line), nothing for a player out himself, and it counts
toward the flag only beside another signal: on 2026-10-21 it alone made 14 of the watches in
each of two leagues, every guard on a team with two injured guards. Levels 0.8, 1.5 and 2.2 are
first guesses. `GET /seasons/{league}` carries the flags with their evidence and `GET
/flags/digest` every league's flagged players plus a markdown field for the public comment:
leagues by id, player names, Yahoo adds and percent-rostered changes, no
team or league names and nothing from Basketball Monster: the opportunity signal is named alone,
without who is out or until when (the signed-in app shows both); add and must-add players
with their evidence, the watch level folded into one line per league.

### Return dates (#556)

ESPN has refused the routine's host since 2026-12-02 (#551), so who is out and until when come from
Basketball Monster's weekly export: the newest `bbm_week_this_*` or `bbm_week_next_*` file on disk,
whose injury column covers every player it projects (`api/season_injuries.py`, the text's parser in
`sources/bbm/injuries.py`). Nothing is downloaded for it.

- The text is `<status> - <injury> (<n>g) - <m/d/yyyy>`, the count and the date optional. `Injured`,
  `Out` and `Out for season` are out; every other status is not. A text in another shape gives no
  date, and a file that does not read gives none at all: neither fails a solve.
- The dates go to every rostered player Yahoo lists O or INJ, matched by name and team, and to the
  breakout flag's opportunity signal. A player with no date falls back on the rules for one without.
- Out for the season is a date past the season's end, whatever date the text has.
- A return date after the league's last day is no return this season: the keep rule no longer
  protects such a player for it (`moves.back_from`, under `MoveProblem.late_return_is_none`,
  which the live build sets; the season simulator plays without it until it takes it in). A date on the last day is one. A player on
  Yahoo's can't-cut list stays protected.
- A week that a weekly export covers keeps that export's own games count.

### The schedule check (#556)

Once an NBA day (US Eastern) the first refresh compares the next seven days' teams with Hashtag
Basketball's advanced schedule grid (`sources/hashtag.py`, `api/season_schedule.py`): one request,
or two when the seven days run past the page's week (the second posts the page's own form). The
daily's report says how many it made and, when one failed, which (`request 2: HTTP 403`).

- The same teams: the copy and its tip-offs stand.
- Other teams: the copy takes the grid's. A team that still plays keeps its tip-off, one that no
  longer does loses it, and one added has none. The daily's report names the days and the teams.
- A request refused, a page that does not parse, a day it lacks, or more than six teams changed at
  once changes nothing: the check failed, and it is tried again the next day. A day of the All-Star
  break, which the page leaves out, is a day without games.
- `data/leagues/_shared/season/schedule_check.json` keeps the last try, the last good check and what
  it changed.
- Not seen: a tip-off moved within its day. The grid has no times, so the copy keeps the old one.

The explainer and the breakdown (#113). An "i" beside the Flag column's header on Waivers and
on the Flags card says what each signal reads and how it scores, the levels and the caveat that
they are first guesses, with every threshold taken from the API (`flag_config` on `GET
/seasons/{league}`, built from the constants in `season/flags.py`, so the text follows a
retune). Clicking a player's flag, on Waivers or on the Flags card, opens his breakdown under
the row: the four signals as bars from 0 to 1 with their evidence, the sum on a scale marked at
the three levels with the distance to the next one, and an "evaluate move" button. One breakdown
is open at a time across the page, and Esc closes it before the move drawer. A signal that
scores nothing because its input is missing says so rather than reading as a zero
(`flag_inputs.silent`: no rest-of-season export silences the minutes trend and the value gap, a
past-days export older than its limit the minutes trend, no weekly export the opportunity);
an opportunity score on its own is marked as not counted.

The legend (#185). The "i" is the flags' legend: the levels lowest first, each drawn as the
table's tag with its floor and what it recommends (watch: no move on the flag alone; add: open
his move and take it if the Moves card recommends it; must-add: look first today, the Moves card
saying whether the add is recommended), then each signal's rule with what it reads, the rule that
opportunity alone flags no one, what the flags were read from today and the signals that input
leaves silent; every floor and threshold from `flag_config`. On the Flags card it is labelled
"how flags work" in the card's header row, whose note counts the flagged players by level ("2
must-add · 3 add · 5 watch"); on Waivers it is the Flag column header's "i". Every "i" in the
app opens its explanation through a portal on the page's body, above the columns and the drawer,
so a scrolling column never clips it; it follows its button when a column scrolls and closes
once the button leaves the column's view.

The tag (#186). A flag's tag reads its level and score, "ADD 1.7" (the score cut to one decimal,
never rounded up to a floor it has not reached), in the level's colour with the score in the
text colour, over a thin meter that fills the score's share of `flag_config.max` and is ticked
at each level's floor, a reached tick brighter and thicker. "Show under watch" on the Flags card,
off by default and kept per browser, adds the players under the watch level (a score above zero,
below its floor) after the flagged ones, with a dimmed "UNDER 0.6" tag there and on Waivers; an
opportunity score alone is still no flag. The Flags card sorts by level, then by score, and
shows the signals that spoke as chips; the legend draws the same tags, a dimmed "under" sample
and a meter at the add floor.

### The lift (#435)

The user ruled on 2026-11-19 that the moves take chances on players who may outplay their
projections. A flagged available player is valued on a lifted line (`season/lift.py`), on a move
that drops one of my marginal players or nobody:

- **The factor.** The minutes move toward the recent minutes by the level's weight:
  `M' = projected + w[level] × (recent − projected)`, where `recent` is the minutes signal's
  7-day window when it has at least 2 games, else its 14-day one (the smaller of the two lags
  exactly the role changes this is for). The factor is
  `M' / projected`, never below 1: a flag never lowers a line. When the adds surge spoke, the
  factor is at least `1 + floor[level]`, so the market alone lifts with no minutes gain.
- **The line.** Every stat times the factor (a per-minute line at `M'`). Makes and attempts scale
  alike, so the percentages are unchanged.
- **Marginal.** My `lift_marginal` active players lowest by the keep rule's rest-of-season
  per-game value, those it keeps left out (`moves.marginal_of`). A move dropping one of them, or
  nobody (an open spot or a held-slot move), is lifted (`moves.is_lifted`). A churn's held drop,
  a plan step's earlier add or any other player is not: the add plays on the plain line.
- **Where.** The evaluator plays a lifted move's add on the lifted line (`moves.rates_with`), so
  every horizon, search, re-solve, week plan, streaming plan and single swap sees the lift where
  the rule allows it. The starters' order stays the plain values. The season guard's figure and
  the log's (`decisions.move_projection`) take the lifted line too (`moves.line_of`). The keep
  rule, the strategy engine's curves and the lineup views stay plain.
- **The knobs**, the first guesses ruled live as the code's defaults (`lift.DEFAULTS`):
  `lift_weight_watch` 0.5, `lift_weight_add` 0.75, `lift_weight_must_add` 1.0 (0 to 1);
  `lift_floor_watch` 0.10, `lift_floor_add` 0.15, `lift_floor_must_add` 0.25 (0 to 0.5);
  `lift_marginal` 3 (0 to 10). Stronger than a plain move would take, since the lift applies only
  against a marginal drop. The knob file may set any of them in force or per league; the
  Monday step never steps them, and they stay out of `LIVE_KNOBS` so the simulator's arms are
  unchanged until it tunes them (#172). Every weight and floor at 0, or no marginal player, lifts
  nothing: the moves as before #435.
- **The record.** A lifted move carries `lift: {factor, level, signals}` on its candidate row, its
  recommended row and its logged move. The payload and the decision log entry gain `lift` (the
  knobs, my marginal players and each lifted candidate's lift) only in a league with a lifted
  candidate. The Moves card says "lifted by its flag (x1.38, add)" on such a row. The digest is
  unchanged.
- **The bid.** A lifted move's queue entry carries its `lift`, and it bids as a flagged claim
  (its base at least one typical) with no x2 or x3 flag factor: the flag counts once, in the
  gain (`autopilot.bid_of(..., lifted=True)`, the master's ruling of 2026-11-19). A flagged add
  whose move is not lifted keeps its factor.
- **The flags read.** The build takes the league's flags (`SeasonService._flags`); the moves stamp
  carries the flags' inputs, so a new buzz day or past-days export solves again. A flag read that
  fails leaves the solve without the lift.

### My own players' lift (#547)

The user ruled on 2026-12-21 that a player of mine gets the lift a flagged add gets. Before it, an
add was valued at the minutes played now and the drop at the projected ones.

- **The factor.** The add's formula and windows (`lift.minutes_factor`, `lift.holds`):
  `M' = projected + hold_lift_weight × (recent − projected)`, the 7-day window with at least 2
  games, else the 14-day one, the factor `M' / projected` never below 1. No level and no surge
  floor: a rostered player has no adds to read. Every stat scales alike.
- **Where.** The four places a drop is weighed over the season:
  1. the keep rule's value (`MoveProblem.season_value`), so its three tests, my marginal players,
     the streaming spots and the stash threshold;
  2. a forced drop's value (`MoveProblem.drop_value`);
  3. the drop's line over the season (`moves.season_line`): the season guard and every
     rest-of-season figure of a move;
  4. an activation's worth over the season (`season_moves.activation_worth`), where the better of
     the lifted line and the one played counts.
- **What stays.** The week and three-week lines, the starters' order, the trade search and
  everyone else's values: a lifted line is scored against the table as it was. The best add in
  the keep rule stays on its plain line. The per-minute line does not move toward recent form here
  (#486 stands).
- **What it does not do.** It counts minutes, not better play per minute, so it can leave a surging
  player the lowest of mine (the 2026-12-21 case). A player back from injury has no recent games,
  so no lift, while teammates have one.
- **The knob.** `hold_lift_weight`, default 0.75 (`lift.HOLD_DEFAULT`, the add's), 0 to 1, in
  force or per league. Read, never stepped (`progress.READ_UNSTEPPED`), outside `LIVE_KNOBS`.
  0 lifts nobody: every payload and log entry as before #547.
- **The record.** `hold_lift`, the factor, on the player's keep rule row and on a move that drops
  the player, in the payload and the decision log; both also gain `hold_lift: {weight, players}`
  when someone is lifted. The Moves card says "at recent minutes (x1.24)" beside the drop.
- **The minutes read.** `season_flags.roster_minutes`, from the exports the flags read. A failed
  read logs a line and the moves solve without it.

### The add reserve and the re-cut rule (#436)

The user ruled on 2026-11-19 that adds and recent adds should not go cheaply: six of nine public
leagues had used the week's adds by Thursday when a breakout came free. Two rules
(`season/reserve.py`) hold with the season guard in every search, re-solve, streaming plan, week
plan and strategy weight (`reserve.both`, the `allowed` they already take):

- **The reserve.** Before the week's release day (`reserve_release`, a weekday; from that day on
  the reserve is free) a set may use the week's last `reserve_adds` adds only through moves that
  add more than the price to the set on the queue's own score (the week plus `three_weight` times
  the three weeks; the matchup odds in a playoff week), or whose add carries an `add` or
  `must-add` flag. A move lifted by a `watch` flag (#435) gets no exemption. The moves that use
  the held adds are the set's lowest-scoring ones of the week, so the rule reads the same in any
  order. The user's picks (#434) are folded before the search and count toward the week's adds;
  they are never refused.
- **No quick re-cut.** A move dropping a player I added within `recut_days` days (my adds in the
  league's transactions, `moves.when_date`) is allowed only when it adds more than the price, or
  when that player is out (an O, a status that keeps a player out of every week, or a held slot).
  A pick's drop is never refused. A set's own earlier add counts as added on its move's day
  (the master's review): a streaming chain's or week plan's later step dropping it within the
  days pays the price too, so a plan never counts on a chain the queue refuses on the later
  step's day. A move a later step needs (its add is that step's drop) is worth what it adds to
  the moves before its day.
- **What a move adds.** The set's value on the queue's score less the set's without the move
  (`reserve.worths`); the solve and the queue compare the same number to the price.
- **The price.** `reserve_price` when set, else the typical recommended gain the bid policy scales
  by (`autopilot.typical_gain`): the armed public leagues of the same scoring, their logged
  recommended moves of the fortnight up to yesterday (`SeasonService._typical`, cached a day; not
  in the moves stamp, so today's logged solves never move it), the plan floor until ten such
  moves exist.
- **The knobs**, the master's first guesses as the code's defaults (`reserve.DEFAULTS`):
  `reserve_adds` 1 (0 to 3), `reserve_release` `friday` (its solves place claims that land on
  Saturday), `reserve_price` none (the typical gain), `recut_days` 3 (0 to 14). Like the lift's,
  they stay out of `LIVE_KNOBS` (the simulator tunes them later, #172), and the Monday step never
  steps them. `reserve_adds` and `recut_days` both 0 apply nothing: the moves as before #436.
- **The record.** The payload and the decision log entry gain `reserve` (the knobs, the week held
  and its adds, how many are held, the price, the exempt adds, my players added within the
  re-cut days and those of them out) only when a rule applies (`recut_days` above 0 is enough).
  A horizon whose set a rule held back carries `reserve` with the set without the rules
  (`held_back`, its moves, its gain, what this one forgoes, the rule and the move that refused
  it, the price). The log's three sets and the week plan the queue takes carry `reserve.adds`,
  each move's worth as the solve computed it, with the held-back set when there is one. A streaming plan the rules refuse says so (`reason` `reserve`). The
  Moves card says what is held ("One add held for the week's reserve until Fri; P added Wed Nov
  18 (only for more than 0.30)") and what was held back.
- **The queue.** The build reads the solve's logged `reserve` and leaves out, after the noise
  floor, a move that would use one of the week's held adds (its week's adds left at or under the
  held count) or re-cut a recent add who is not out, for no more than the price, on the move's
  logged `adds` (what its bid scales by, a three-weeks move's gain or a plan step's score, only
  for an entry logged without it); it counts the adds left on its own. Reasons `held for the week's
  reserve` and `added within the re-cut days`, the entry's `reserve` giving its worth, the price
  and the days. A pick's own entry is never refused, and its add counts first.
- **The release in a long matchup (#516, the user's ruling of 2026-12-07).** A matchup's adds are
  counted over the whole matchup (Yahoo: the weekly transaction limits do not reset during a
  two-week fantasy week), so the release day is the matchup's last day on `reserve_release`'s
  weekday (`reserve.release_day`): a two-week matchup holds its reserve until its second Friday.
  A matchup of seven days or fewer keeps its start's offset, as before. This holds whether or not
  fills first is on.

### Fills first (#515, #516)

The user ruled on 2026-12-07 (the Monday review of that day) that fills come first in the public
leagues. A **fill** adds a player with no drop: into an open spot or into a spot a held-slot move
frees (basis `open` or `held`). A **swap** adds one player and drops another; a churn, which drops
a held player, is a swap. In weeks 1-6 the fills realized most of what the moves added and the
swaps about none, while the swaps spent the adds early and the floor, the day's cap and low bids
stopped about as many fills as were made. Under the knob `fills_first` (`season/fills.py`):

- **The floor.** A fill skips the noise floor (the plan floor and the scored floor) and needs only
  a gain above zero on its judging horizon (`floor.below` `zero` otherwise). A placed fill judged
  again when a held player clears keeps the same rule. A swap keeps the floor.
- **The cap.** A fill takes no place under the day's cap: not in the queue's count, the due
  route's `done`, the strike undo, the extension's check or its claims in flight, nor a week
  plan's or streaming plan's moves a day (`plans.valid`, `stream._room`). The trim never takes a
  fill out of a week plan.
- **The reserve.** The week holds at least two adds (`fills.SWAP_RESERVE`, or `reserve_adds` when
  larger) until the release day. A fill may use them; a swap may not, whatever it adds, unless its
  add carries an `add` or `must-add` flag (picks are folded first, as before). In a matchup longer
  than seven days, while its first week runs, a swap also leaves the adds past half the matchup's
  limit (`reserve.first_week_held`, from the league's `max_weekly_adds`): with four adds, at most
  two go to swaps before the second week. The queue puts the set's fills ahead of its swaps.
- **The bids.** A fill bids as before (`autopilot.bid_of`). A swap bids the minimum, $0 (every
  public league's range starts at $0), unless its add carries an `add` or `must-add` flag
  (`autopilot.swap_bid`); a pick (#434) keeps its bid, the user's call.
- **The knob.** One switch, read at solve time from `data/autopilot/knobs.json` per league
  (`fills_first`, true or false, on by default; `fills.on`), in `FILE_KNOBS` and
  `progress.READ_UNSTEPPED`, never stepped by the Monday step and outside `LIVE_KNOBS`. The
  private league never takes it: the service sets it off there whatever the file says. A problem
  built without the knob file (the season simulator's) has `MoveProblem.fills_first` false and
  plans as before. The decision log entry carries `fills_first`, the reserve's record carries it
  too, and each queue entry carries `fills_first` and `capped` (false for a fill under it).

### The recent-form blend (#486)

A calibration of the public leagues' week odds (weeks 2 to 5, 36 league-weeks, ODDS CALIBRATION
#489) found them too high on average: we draft and add by the projection's value, so its
overestimates collect on our rosters. The master ruled on 2026-11-23 that every player's
per-game line moves toward the player's recent actual line (`season/recent.py`), mine and
everyone else's by the same rule:

- **The line.** `line = (1 − w) × projected + w × recent`, `w = rate_shrink × g / (g +
  rate_shrink_games)`, where `g` is the player's games in the recent window. The window is the 7-day
  export when it holds at least 3 of the player's games, else the 14-day one (`recent.window_of`). Every
  stat blends, makes and attempts too, so a percentage moves toward the recent one weighted by
  the attempts. A player with no recent games keeps the projected line.
- **The exports.** The newest 7-day and 14-day Basketball Monster actual exports
  (`season_flags.PAST_DAYS`, the breakout flag's). One pulled more than
  `season_flags.PAST_DAYS_MAX_AGE` before the solve's day is stale and not read, and one that
  cannot be read is left out (`unreadable`, never a failed solve); with none read, nothing
  blends.
- **Where.** Basketball Monster's line, before the systems mix (#152); Yahoo's seven-day line is
  near-term already and stays as read (`season_moves.system_rates`). The blended rates are the
  moves problem's `rates`: the week and three-week horizons, the field, every search, week plan,
  streaming plan and the strategy engine's later weeks, the starters' order, and the in-season
  page's week projection and its odds (`season_week.week_projection`, `played`). The rows'
  Basketball Monster line stays the one read.
- **What stays on the line before the blend.** The keep rule (`keep_inputs` reads `Rated.bbm`),
  the season guard and every rest-of-season figure (`decisions.move_projection`'s season horizon,
  `ros.value`, `season_costly`, through `moves.season_line` and `MoveProblem.season_rates`), the
  breakout lift (#435), which moves its own line toward the recent minutes, and the drop a
  comeback forces with the stash threshold's alternative (`moves.drop_value` on
  `MoveProblem.drop_value`, the master's ruling of 2026-11-23: a forced drop is a permanent cut,
  and a cold week should not choose who goes). A 7- or 14-day
  window is no signal for a season. The trade evaluator, the draft (`api/app.py` `load_bbm`) and
  the simulator (`sim/forecast.system_rates`, which imports nothing from `api`) never see it.
- **The knobs**, the master's ruling as the code's defaults (`recent.DEFAULTS`): `rate_shrink` 0.5
  (0 to 1), `rate_shrink_games` 4 (1 to 30). Like the lift's, they stay out of `LIVE_KNOBS` (the
  simulator tunes them later, #172), and the Monday step never steps them. `rate_shrink` 0
  blends nothing: the moves as before #486, byte for byte.
- **The record.** The moves payload's and the decision log's `system` gains `recent`: the knobs,
  each window's file and date (`stale` when not read), the players blended and a status:
  `blended`, `no blend: export stale (<file> (<date>), …)`, `no blend: export unreadable
  (<file>)`, `no blend: no export` or `no blend: no player in the exports`.

### The week's spread and missed games (#487)

The same calibration found the week's spread too narrow early in the week (the standardized gap's
spread 1.23 on Monday, 1.29 on Tuesday) and both sides' games about 8% over the games played. The
master ruled on 2026-11-23 (`season/spread.py`, `weekly.Noise`):

- **Missed games.** Each started game is missed with a probability: a healthy player's
  `miss_rate` times `spread.SHAPE` at the game's days ahead (a status read today says more about
  today's game than Sunday's: 0.031 on the day to 0.102 six days on, measured), or, this week
  only, the measured rate of a Q, D or P listing (`spread.STATUS_MISS`: Q by days ahead, 0.497
  to 0.226; D 0.698; P 0.126). O and INJ keep the out rule, a GTD the zero-games rule. A team
  week counts the started games expected to be played, `sum (1 − m)`; the games and starts it
  shows stay whole games.
- **The spread.** Each player adds the variance of the games played (`sum m (1 − m)` times the
  line squared) and the line's own error (`(rate_cv × expected games × line)^2`), a percentage's
  on its makes less the team's share of its attempts. Both count only the games left, so the
  spread narrows through the week.
- **Where.** Every team week: the moves' field and my weeks in the evaluator
  (`MoveProblem.noise`), the week view and its odds, the outlook, the matchup view, the trade
  evaluator (so a trade's week before it is the moves' base) and the lineup and sits
  (`win_lineup`'s `miss` and `cv`, each player's chance the mean over the days left), so my
  starts carry the spread the opponent's finals do. The days ahead count from the problem's
  first day. The decision log's move figures (`decisions.move_projection`) count whole games on
  every horizon, so the season guard and every rest-of-season figure are unchanged. The
  simulator passes no noise.
- **The knobs**, the master's ruling as the code's defaults (`spread.DEFAULTS`): `rate_cv` 0.25
  (0 to 1) and `miss_rate` 0.07 (0 to 0.3). `miss_rate` 0 turns off the missed games, the status
  rates with them. Like the blend's, they stay out of `LIVE_KNOBS` (the simulator tunes them,
  #172), and the Monday step never steps them. Both at 0 give the week before #487, byte for
  byte.
- **The record.** The moves payload's and the decision log's `system`, and the week view, gain
  `spread`: the knobs, the shape, the status rates and their source.

## The trade evaluator

The trading counterpart (from #79), built on the same data layer and objective. Given a
proposed trade (players on each side, between my roster and one opponent's, entered on the
dashboard), score both rosters before and after on expected categories won on the move model's
two horizons (resolved 2026-10-21: the rest of this week, each side against its own opponent,
and weeks 2–4 against the field with the other side's changed roster in it; the rest of the
season sits beside them since #151, "The rest of the season beside the horizons"), report the change for me and
for the counterparty per category and in total, the slot feasibility of each resulting roster
(an over-full side is not valid in Yahoo as entered and is shown with the least costly drop
named; a freed spot on my side is shown with its best free-agent fill, apart from the trade's own
change), the games and expected starts behind each traded player on both rosters, and the margin
that would make the trade neutral: the scale on the received players' counting production that
brings my three-week change to zero, read as "neutral if what I receive produces N percent of
its projection". The trade takes effect the morning after the league's reject window (Yahoo's
`trade_reject_time`, two days when a league does not say; the next day when nothing ratifies
trades), assumed accepted today, so the given players play for their old side until then. Yahoo's
own pages say so: in a league with two days, an offer read on 2026-12-14 was for the lineup of
12-17, and one read on 12-15 for 12-18. Other windows have not been seen on a page yet. The
route answers 409 once the league's trade deadline has passed. The proposer (search the league for trades worth offering) stays a later
phase; the honest output of either is "no worse on our model", never "they will accept".
Nothing sends a proposal or acts in Yahoo.

Since #536 a trade's later weeks play every team on its legal roster with the return dates
(#485), the moves' own field.

### The verdict on an offer (#536)

The user's rule of 2026-12-15, in `season/offers.py` (pure). Every offer to me is judged on the
rest of the season and on the three weeks in total; this week's change is shown and decides
nothing.

- **Accept** only when my season goes up and my three weeks do not get worse.
- **Counter** when they ask for one of my players and the search finds a deal that takes my season
  up and gains me more over the three weeks than the margin of error.
- **Reject** otherwise.

**The two margins** (the user's ruling of 2026-12-15, both 1 standard error; knobs `trade_margin`
and `trade_their_loss`, read and never stepped):

- A deal's standard error is worked out for each side (`trades.errors`). Each traded player's line
  is off by `rate_cv` of itself (#487), one at a time: the line goes up and down by it, half the
  difference in the side's change is that player's part, and the parts add as independent errors.
- My gain must be above mine. Their change may be down by no more than theirs.
- The placed noise floor (#527) is not used: it is in the scorer's value units and comes from
  single adds and drops.
- One error filters noise and proves no gain: the counter is the best of many deals.

**The search** tries these in order, and a later one only when no deal of an earlier one passes:

1. the players they asked for, all of them, for as many of theirs;
2. the players they asked for, for one or two of theirs, or a single one with another of mine, for
   one of theirs;
3. another player of mine for one of theirs;
4. two others for one, and one other for two.

Within a step the deal that gains me most over the three weeks is the counter. An even swap goes
before an uneven one because a side that sends two for one gives up more than the model shows:
its open spot is priced with the best free agent. My own open spot is never counted in my gain.

An offer counts from the day its own page gives ("reflected on the lineup for ..."), kept as the
days from the read (`days_out`) so that it moves on with the day. Without one, and for every
counter, the day is the league's review as above. Each player's rest of season is valued from that
second day for the offer and the counters alike, so the two compare.

A search its budget ends leaves the offer unjudged, with the reason. So does an offer with a player
who has no projection, or no later week read.

## In the dashboard

Everything here lives inside the pickandroll web app and API, not in scripts or a second app
(user, 2026-10-21: "I need this to be inside pickandroll so it has UI to pick which league and
then UI to evaluate available waiver options"). The flow:

1. **Pick a league.** In season the landing page lists the leagues as a table (#191, after the
   #108 grid), two rows per league folder under `data/leagues/`. Row 1 has a header's columns:
   the league's name (a button that opens the season view at `?league=<id>`), this week's score
   (mine first) with the opponent, my place (green in the top two, red when last), the adds
   left, the pool's flag counts, the best recommended move with its gain over the three weeks
   after this one, the freshness light with the snapshot's age, and refresh for a public league
   (Solve while today's moves are not solved). Row 2, muted: the format, my team, the week, the
   recommended set in a line ("3 moves recommended together add +0.60 over weeks 2-4 against
   the field") and, when the light's recommendations row is not green, its reason. A chevron
   opens a panel under the rows: the whole recommended set, each move with its gain on that
   horizon and its basis (a drop, an open spot, or a spot an IL move frees), the room, the
   league's facts and the buttons Open league, Lineup (the season view on its Lineup view),
   Solve when not solved, and refresh. The private league is pinned first whatever the sort,
   on the accent border and tint with a PRIVATE tag, and opens expanded; the others sort below
   it by most to gain or by name. The points leagues are hidden behind "3 points leagues hidden
   · show them" (kept in the browser); this is the landing page only, and the routines and the
   executors still cover every armed public league. A league with a read error or no snapshot
   is one row with its error and the read-it-now link. On a narrow screen the table scrolls
   sideways. The table never solves a move on load: each league reads
   `GET /seasons/{id}/best`, which answers from the moves already solved today (the best move,
   and for the panel the set with each move's `basis` and `held`, the `room` and the players'
   `names`), and a league without an answer says "not solved yet" and solves on its button
   (`POST`). A Layout control in the top bar switches between this
   page and the draft-season one; auto shows the draft-season page while a league's draft runs
   or is less than fourteen days away. In season the drafts fold into one line and a Drafts
   drawer (the drafts ahead with Arm, live and finished drafts, the sessions, a New draft).
2. **Evaluate the waiver options.** The season view keeps the draft view's shape (rail, board
   column, cards drawer) with the board replaced by the Waivers table: every available player
   (free agents and waivers, with the clear date), his games left this week and over three
   weeks, his one-week and three-week gain if added in place of the best drop, that drop's name,
   the price of the next-best drop, percent rostered and its change, injury status, and the
   breakout flag with its evidence on hover and its breakdown under the row on a click (#113). Filters for position, status, NBA team, games this
   week and minimum percent rostered; sort by either gain. Selecting a row opens the move in
   the drawer: the add/drop pair, the per-category change for this week against the named
   opponent and over three weeks, and the alternatives with their prices.
3. **Cards in the drawer.** Roster (my players with games this week, IL and slot use),
   Matchup (both teams' projected totals and win odds per category for the week), Moves (the
   recommended pairs for the week under the add limit, then whom the keep rule keeps and the
   advice for the players who are out, #124), Trade (enter a proposal, read both
   sides' change), and the Flag digest (every flagged player across the league's pool).
   Built in #109 on the draft's rail and keys: the rail numbers the cards 1 Waivers, 2 Moves,
   3 Trade, 4 Flags, 5 My roster, 6 The league, 7 Strategy (#110, "The strategy engine"), 8
   Scorecard (#126, "Scorecard"); a
   digit opens a card in the drawer's top half
   and shift with a digit in its bottom half (Moves over Flags by default, the split
   draggable), and 1 gives the Waivers board the full width. `]` collapses the drawer to the
   rail, `/` jumps to the Waivers search, `j`/`k` move a highlight through its rows and Enter
   opens that player's move, `t` and `m` swap Trade and Moves, `r` refreshes a public league,
   `p` opens the Progress screen (#129), `?` lists the keys, and Esc leaves a field, then closes the move, then collapses the drawer.
   Card 6, The league (#116), has two tabs: Standings (the standings, the recorded weeks and the
   league's recent moves) and Matchups (this week's pairings with their live scores, mine
   first; a click on one opens its category totals as far as its matchup page was read, or says
   it was not read).
4. **Views** (#116). Where the board stands, the pane shows a view picked from a narrow drawer
   at its left edge: Waivers (`w`, the table above), Matchup (`h`), Season (`s`) and Lineup (`l`, #107). The chevron
   at its foot, or `[`, takes the drawer down to a 22 px handle whose dots mark the view on show;
   the view letters switch views either way, and the view and the drawer persist in the browser like the panel.
   1 Waivers shows the Waivers view first, and only there gives the board the full width. `/`
   comes back to the Waivers view for its search; `j`, `k` and Enter act only in it.
5. **The Matchup view** (#116), `GET /seasons/{league}/matchup?system=bbm|yahoo`. A scoreboard:
   the odds of winning the matchup large in the middle (the matchup odds above), Yahoo's count
   so far (won, lost, tied), the days left and the expected categories, my team on the left in
   amber and the opponent's on the right in blue, with the projection system's select. Then a
   row per category: my projected final with the week so far beneath it, a diverging bar (mine
   from the centre leftward, as long as my odds; theirs rightward, as long as theirs), the
   category and its odds as a pill (green at 60% or better, red at 40% or worse), and their
   final. The finals are the move model's own for the rest of the week (the same first day,
   games and rates as the Moves card), a crowded day ranking the recommended starters first
   (#314): those days can differ a little from the Moves card's, which ranks by value.
   Beneath, my players and theirs: slot, games left, the nine per-game rates of the chosen
   system, Cats and Matchup. A player's Cats is the expected categories his team has with him
   less without him from the first day on, his starts going to the bench, the other starters
   staying (the move model's drop path), and Matchup the same for the matchup odds; a player with no
   start left adds nothing. Theirs are what each adds for them. Sorted by Matchup, the players
   with no game left last. A team whose page was never read projects as an empty roster, and
   the view says so above the categories. An "i" on the Cats and Matchup headers (#226) opens the explainer:
   both are with him minus without him for the rest of the week, Cats in categories and Matchup
   in percentage points of the matchup odds, why the two disagree, the signs and the points-league
   variant.
   A switch above the players' tables (#304) picks their line: **So far**, **Rest of week**,
   **Week total** (the default) or **Per game**, kept per browser (`pickandroll.matchup.line`);
   the G column follows it. So far is his week on that team as Yahoo counts it (only the days he
   sat in an active slot): the matchup page's player table, which prints his counting stats and
   rounded percentages but not his makes, attempts or games. Those come from his cached box
   scores (#126, `season/so_far.py`): the one set of his games this week (at most seven) whose
   counting stats sum exactly to Yahoo's row and whose makes over attempts round to Yahoo's
   percentages. No such set, two or more, or no box scores for him: Yahoo's row as printed, its
   percentage titled without attempts, his games and his week-total percentage `—`. Rest of week
   is the projection of his starts left; Week total the two added, percentages made over
   attempted. Under each table, the team's line in the same terms: so far Yahoo's count, with a
   "Not on a player's row" line for a player dropped this week and the makes and attempts not
   placed, so the rows reconcile with the scoreboard; Week total the projected final. A finished
   day the matchup page was read before is in neither half and is listed above the tables.
6. **The Season view** (#116, `s`), `GET /seasons/{league}/outlook?system=bbm|yahoo`. Every
   week left of my season. A summary line: the wins expected in the regular weeks left (their
   matchup odds summed) and, where the standings count every category or the format was not
   read, the categories expected beside them (their category odds summed, #488; the line's
   tooltip says which figure the standings count), my record today, and how many of the named weeks are favoured (60% or
   better), toss-ups and underdogs (40% or worse). Then a strip of chips, one a week: its
   number, the opponent's name and the odds of winning it, filled green, amber or red by those
   lines, grey for a week against the field; a divider marks the playoffs. A click opens that
   week beneath the strip as a smaller scoreboard (the odds, the days and games, a bar per
   category) and my players that week with Cats and Matchup worked out as in the Matchup view;
   next week opens first.

   This week is the move model's own (the same span, opponent and week so far as the Matchup
   view). A later week is projected the same way from its Monday with today's rosters (nobody
   added or dropped), every team on its legal roster with the return dates (#485, "Later
   weeks on a legal roster" above). Its opponent is the one the league page
   shown for that week pairs me with. A week whose pairs were never read, and a playoff week,
   is played against the field: its odds and finals are the average over every other team
   whose roster was read. The playoffs are the settings page's weeks (#107); before it is
   read they are estimated from v3's settings, one week a round of the bracket ending with the
   season's last week (six teams: weeks 20 to 22 of 22), because v3 names no playoff week; a
   private league whose settings page was not read begins them at the first week read with no
   pairs and none after it. A week without a roster faced has no odds and counts as none in the
   summary.
7. **The Lineup view** (#107, `l`), `GET /seasons/{league}/lineup?week=N&system=bbm|yahoo`
   ("Lineups"). The week's days across and the starting slots down, each cell the recommended
   starter; a day before the first day a change counts shows Yahoo's lineup as read, dimmed. A
   starter whom Yahoo's lineup has on the bench is lit amber. Under the slots, a Sit row (Yahoo's
   starters to take out) and a Bench row (the bench players who play that day); in the foot, the
   games each lineup starts and those Yahoo's loses. A day whose Yahoo lineup was not read is
   marked in its head. Above the grid: the week (this one and the moves' three after it), the
   rule and its source, the week's summary, the alerts (a cleared held occupant first, in red),
   and for the private league the pages a signed-in browser still needs to open. Under the grid, the held slots
   one by one with their occupants (a cleared one flagged: he blocks every add), the bound when
   the settings page is not read, and each active player eligible for a held slot with "eligible,
   1 open" or "eligible, IL full", so the user knows whether a swap is needed (#124). Nothing
   there sets a lineup.

   The schedule's sources: the public refresh reads the league page for each regular week
   after this one once (and again only while it lists no pairs), and the NBA schedule to the
   season's end. For the private league, `POST /seasons/{id}/record` answers with `ahead`, the
   league page of each week whose pairs are missing, and `scripts/season.py record` prints them
   as "schedule pages" after the record's own: for the routine host's browser, or the user's
   signed-in Chrome, to open once, read only, as the record's pages are.

The league page shown for another week (`?matchup_week=N`, the week select) used to land as
the league part and move the current week with it. It is stored as its own part,
`pairings/<week>`, and moves neither the standings nor the current week (#116).

Nothing on these screens acts in Yahoo. The add and drop stay the user's clicks on Yahoo's
pages; an armed queue through the extension is a later, opt-in phase.

### The freshness light (#153)

`GET /seasons/status` says whether the daily updates landed: the routine's run, the five
Basketball Monster exports (rest of season, this week, next week, the last 7 and 14 days, each
the newest file with its as-of), each league's Yahoo reads (a public league's last refresh
by its newest read, the private league's matchup, lineup, schedule and transactions pages) and
each league's recommendations (the moves set and the streaming plan from the latest solve,
against the newest projection export and Yahoo read; the strategy run and the trade evaluation
are made on request and carry no state). The latest solve is the API's own on the league's
current inputs when it has one, logged or not (#305): the Moves view's solve is never logged
(#240), and the routine's page posts after its solve would otherwise leave every public league
amber until the evening build. Without one it is the decision log's latest entry. The states are decided in
`season/status.py`, on the routine host's Central clock, where the daily runs: **red** when something failed,
or is missing once the run is due at 06:30 (`ROUTINE_DUE`); **amber** when something is stale
or not due yet (a solve older than an input is amber, "solves when the Moves view opens"); **green**
otherwise. A league is its worst section with the exports; the whole is its worst league with
the exports and the run.

The this-week export is not due on a Sunday (#181). Basketball Monster's Remaining Week then
covers that one day and lists only the players with a game (139 on 2026-10-25). The routine
skips that export, and nothing downstream reads a one-day file: the week solve runs on per-game
rates and the schedule. On a Sunday on the light's own clock (never a file's dates), the row is
green, "not due on the week's last day", unless today's file is there, and it still names the
newest file. If the user imports a Sunday export by hand, the import's floor scales with the
span: `scripts/draft_prep/week.py`'s `min_players` asks for `ceil(300 × days / 7)` players on
`--this` (43 for one day), and 300 on `--next`.

The routine writes its run marker as its last step, `data/routine/daily.json`:

```json
{
  "started_at": "2026-10-23T05:00:12-05:00",
  "finished_at": "2026-10-23T05:52:40-05:00",
  "steps": {"<name>": {"status": "ok | failed | skipped", "detail": "<one line>"}},
  "exports": {"<kind>": "<file>"}
}
```

A failed step is red and a skipped one amber; a missing marker, or one from another day, reads
as "no run recorded today", amber before the due time and red after, never an error.

Every public refresh logs its start and its end, each a JSON line with the time it was written
(`at`) and the job's status, step, counts, error and warnings, to
`data/leagues/<id>/season/refreshes.jsonl`, and a line to the server's own log (uvicorn's
access lines carry no times). The light shows the service's own job, or after a restart the
last line of that log: a start with no end is red, "refresh never finished".

A refresh has a deadline (#166): `REFRESH_DEADLINE`, 300 seconds from its start. It is
checked before every read and between the steps, and whenever anything reads the job:
`?wait=true`'s wait, the status light, the season summary and a new refresh. Past it, the
job ends `failed`, and its error names the step, the last page read and the time it ran ("past
the 300-second deadline after 301 s: at available 26-50, reading …"). The end is logged, the light
reads "refresh failed" with that error, and the league's next refresh can start. A read in
flight at the deadline finishes or times out on its own socket timeout (30 seconds,
`public.HttpFetch`). A worker stuck in one stops at its next check and changes nothing: the
job keeps the deadline's end. The step the deadline cut is not retried in the same job, and the
broad handlers of the box scores, the schedule and the flag inputs let the deadline through
rather than turn it into warnings. One refresh runs at a time per league: `?wait=true` takes
the running job, or starts one, under the service's guard as the background path does, so two
waiting callers share one job.

Yahoo rate limits its readers (#180). On 2026-10-24 and 10-25 it answered HTTP 999 at 05:18,
once the daily routine had read about 380 pages in four minutes (twelve leagues of 47 pages back
to back, a read every 0.3 s). An immediate retry failed the same way, and a read three and a
half hours later worked.

- **The pace.** Every Yahoo read of the API process goes through one pacer
  (`public.Pacer`): one read at a time, a second after the last one ended. That covers the
  refreshes, the 15:00 pass and the Monday recorder, which all read through the API.
- **The backoff.** A page that answers 999 or 429 is read again after a minute, then after two,
  then the reader gives up. A refresh's backoff waits only while 30 seconds would remain before
  its deadline; otherwise the read gives up at once.
- **The cool-off.** After a give-up every Yahoo read of the process is refused for 15 minutes,
  or for Yahoo's own `Retry-After` when longer, without a request.
- **What the refresh answers.** A refresh the limit ends is `failed` with `rate_limited: true`
  and `retry_after`. Its error reads "rate limited by Yahoo (HTTP 999) at <step> <done>/<total>;
  <n> pages held until HH:MM; read again in 15 min". `POST /seasons/<id>/refresh` answers 503
  with a `Retry-After` header (any other failure is 502), and the recorder's route does the
  same. The light reads "rate limited by Yahoo".
- **The resume.** The refresh keeps the Yahoo pages it read, gzipped, each with its read time.
  The league's next refresh within an hour takes them instead of reading them, so it reads from
  the page the limit stopped on, and its parts carry their own page's read time; the summary's
  `updated_at` is the completing refresh's newest read. Nothing is saved until a refresh
  completes, so the season never mixes a half-read. A completed refresh or any other failure
  drops the pages.
- **The log.** Each `refreshes.jsonl` line has the last page reached (`page`), `rate_limited`,
  `retry_after`, the pages `held` and those `resumed`.
- **In memory only.** The pace, the cool-off and the held pages are never on disk: an API
  restart starts clean, at the first page.
- **Outside the pacer.** The reads the extension's page posts start (a private league's extras:
  the schedule, the box scores, the flag inputs) are never paced with, nor refused by, the
  limit, and other hosts are never paced as Yahoo.

## Phases

Each phase is one issue under the ADD/DROP tracker, built by fantasyEMISSARY in a worktree with
a PR, in dependency order; every phase ships its UI with its engine so the app is usable from
phase 2 on.

1. **Data layer and league picker.** `src/pickandroll/season/` (core, no I/O): a `Season` state
   with league settings, week calendar, the twelve rosters, the free-agent and waiver pool with
   ownership, injuries and the schedule. Loaders in `sources/yahoo/` for the three v3 endpoints
   and parsers for the public team, players and transactions pages, with saved pages as
   fixtures; `POST /seasons/{league}/snapshot` for the extension's reads of a private league,
   `POST /seasons/{league}/refresh` for the public sources, `GET /seasons/{league}` for the
   dashboard; snapshots written under `data/leagues/<id>/season/`. UI: the Leagues section on
   the landing page and a season view showing the roster and the raw available-player table.
2. **Weekly projection and the Waivers table.** Load the weekly and the rest-of-season
   Basketball Monster exports and Yahoo's own weekly projection from the signed-in players
   page; the saved NBA schedule; per-player weekly totals for the rest of this week and the next
   three weeks on the startable slots; the weekly category spread; per-category win odds
   against a named opponent. UI: the Waivers table with games, projections and ownership
   columns, and the Matchup card.
3. **Move optimiser and the Moves drawer.** Exact search on the #93 evaluator with both
   horizons (see the move model), deviation prices for alternative adds and drops, the weekly
   add limit, positions and IL;
   `GET /seasons/{league}/moves`. UI: the gain columns and the move drawer with per-category
   change and alternatives.
4. **Breakout flag.** The four signals, their scores and levels, the buzz index and past-days
   loaders; the flag column, hover evidence and the Flag digest card; the daily digest alert
   (built in #95; the alert is a scheduled session, see the decisions). The "i" explainer and
   the per-player breakdown under the row (#113).
5. **Trade evaluator.** `POST /seasons/{league}/trade` scoring both rosters before and after;
   the Trade card.
6. **Weekly recorder.** Every Monday, for each league: standings, each team's category totals
   and games played, the matchup results, and season-to-date lines for the drafted players
   (what #91's in-season test needs), appended under `data/leagues/<id>/season/weeks/`, with a
   small history view in the season rail. Built in #97: `POST /seasons/{league}/record?week=`
   writes one file per week, and recording it again writes only on a change (`revised_at`).
   A private league answers 409 with the pages it needs, for the extension to read in the
   routine host's browser, or the user's Chrome. `GET /seasons/{league}/weeks` serves the Weeks block on the league card.
   `scripts/season.py record --all` prints one line per league and exits non-zero only when
   the API is unreachable. Since #126 a record also keeps the week's transactions, merged
   across the transactions pages read through it, for the Monday scorecard's moves, and since
   #149 my player-games lost to the lineup ("Lineups", games lost). The `monday` routine (`pickandroll-routine@monday`, 06:00 Central on
   the routine host) runs it and opens the private league's needed pages read-only in the host's
   own signed-in browser profile (a Desktop task on the Mac from 2026-10-21 until the VM move,
   #225).

Automation (queueing a claim through the extension with the draft's arming rule) is a later,
opt-in phase and is not in this batch.

## What the draft archive already gives us

`data/yahoo_history` holds drafts, standings, ADP and keepers for 2015-2025, not weekly rosters
or transactions. The weekly data starts accumulating this season once phases 1 and 7 run, so
they ship before the first full matchup week to capture the baseline. The first scoring week of
the prize leagues is week 1 (`current_week` 1 on 2026-10-21, season end 2027-04-04, 22 weeks).

## Decisions taken with the user

- **Leagues (2026-10-21):** all nine prize leagues from the public sources and the home league
  31822 through the extension's page reader, from day one. One engine, one season view per
  league.
- **Alert channel for the breakout digest:** a daily comment on the programme's tracker issue,
  posted by a scheduled session the way the draft scorecards were; a desktop notification can
  be added once the digest has run for a week. The `daily` routine (`pickandroll-routine@daily`, 05:00 Central on the routine
  host; a Desktop task on the Mac from 2026-10-21 until the VM move, #225) makes the day's
  Basketball Monster exports through the host's own signed-in browser profile and imports them
  (rest of season with `draft_day.py projections`, this week and next
  week with `week --this` and `week --next`, past 7 and 14 days with `past-days`), refreshes the public leagues on the running API, reads `GET /flags/digest`
  and posts the markdown field on #99. The export buttons are clicked as real clicks, never from
  JavaScript: Chromium silently blocks script-triggered downloads after the first one of a session,
  and an import then re-saves an older download under the wrong name (seen 2026-10-22).
- **Default view on the Moves card:** the three-week gain, with the one-week gain beside it.
