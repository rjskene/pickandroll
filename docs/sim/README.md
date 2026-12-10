# SEASON SIM: a standalone whole-season simulator

Tracker #172. The simulator plays whole fantasy seasons, from the draft to the final, on recorded
NBA seasons: a made-up league (twelve teams by default, or a grid of league shapes) is drafted on a
forecaster's projection and played through a recorded season's game lines, the engine's own code
deciding each seat's moves, and the league scores the weeks, the standings and the bracket. It is
standalone (the user's ruling of 2026-11-07): it reads no live league, writes no knob file and is no
part of a live decision. A **path** in a replay varies only in its seats (which arm sits where), in
the told return dates of the absences, in a market rival's draw and in an oracle forecaster's draw;
the season's games are the same on every path. A run is a **room** (the arms rotated around the
table, `--seats`) or a **pair** (arm A and arm B in one seat in two seasons through one world, B
less A, `--arms`), on one or several recorded seasons and forecasters. The design study is the
master's note in the scratch repo; the user's rulings of 2026-10-23 amended it (five seasons behind
the fit, no data mining, projections taken as given), and those of 2026-11-07 made it standalone and
whole-season.

## Where it lives

The simulator is its own package, `src/pickandroll/sim/`, beside the in-season engine
(`src/pickandroll/season/`), not inside it. Its tests are in `tests/sim/`, this doc in `docs/sim/`
and its fits and runs under `data/sim/` (local, as all of `data/`). The commands run as
`python -m pickandroll.sim <command>`. The direction of imports is held by a test
(`tests/sim/test_boundary.py`): nothing outside the package imports it; it reaches the engine
through `sim/engine.py` only, the whole list of engine code it calls as library code (the
engine's files are never edited from here); only `sim/readers.py`, `sim/gamelogs.py` and
`sim/cli.py` may import `pickandroll.sources`, and since the standalone cut none does; and the
simulator imports nothing from `pickandroll.api`: the test's list of such imports (`API_TIES`)
is empty, and a new one fails it. Nothing under `tests/sim/` imports `pickandroll.api` or
`pickandroll.sources` either (PR D4a2): the made-up league parses its own players fixture. The
same test reads the core (`world`, `state`, `league`, `opponents`, `policy`, `run`, `fit`,
`checks`, `validate`, `engine`, `belief`, `nopeek`, `audit`, `counts`, `forecast`, `adp`,
`shapes`, `bids`, `screen`, `stake`, `bid_policy`, `tune`, `trace`, `capabilities`, and the lab's
`lab/model`, `lab/trace_view` and `lab/screen_view`) for any way to a file, a process or the
network: none of them imports `pathlib`, `io`, `shutil`, `tempfile`, `socket`, `ssl`, `urllib`,
`http`, `requests`, `httpx`, `subprocess`, `sqlite3` or `pickle`, none calls `open`, and only
`run.py` uses `os`, for the worker count and the workers' priority. The policy and the opponents reach nothing of `run.py`,
directly or through another module: the world is never among a seat's inputs.

## The world (`sim/world.py`, `run.World`)

A replay's world is the recorded season (`run.replay_world`): the recorded lines are the truth of
every game, and a game day without a line is an absence. What a path draws, every draw seeded by
`(seed, path, player, game, stream)` so two arms of a pair see one world and a stream added later
moves no other draw: the told return date of an absence (the `news` stream), a market rival's
moves (`market`) and an oracle forecaster's error (`error` and `forecast`: `world.errors` and
`world.true_rates`, the realized rate times `e^ε` a stat at a time; **The forecasters**). The
streams keep their numbers, those of the removed layers included.

**Beliefs** are what the policy decides on, never the truth: the forecaster's projection updated
each day with the games already played (the causal belief, **The replay: what a seat knows**),
and an absence heard only `lag` days after it began, with a told return date.

The drawn world went with the standalone cut (**What was removed and when**): a persistent error
on the projection shrunk toward a market view, game noise around the erred rate with a fitted
dispersion and minutes factor, absences from a fitted hazard, and a weekly refresh of the beliefs.

## The fit (`sim/fit.py`, `sim/gamelogs.py`, `sim/cli.py`)

ESPN's player view serves per-game logs for whole seasons, one request a season (`fetch-logs`),
cached under `data/external/espn/gamelogs/` and never committed. The fit (`fit`) estimates, per
season: the residual dispersion of each stat after the minutes factor (pooled, and per player
with thirty or more games, shrunk to the pool), the minutes factor's spread, the absence hazard
and its run-length mixture (runs before a player's first game are dropped, a run still open at
his last is censored). Games under five minutes are dropped and each player's share of them is
kept. Seasons are compared on the hazard and the
minutes spread and pooled where they agree within a fifth; a season that disagrees is kept apart
under its own id. The result is frozen as `data/sim/fit/<date>/fit.json` with its
SHA-256 beside it, naming every parameter and the hold-out season.

**What a run reads of the frozen fit** (`run.inputs_of`, since the standalone cut): the days
before an absence is heard (`lag`: the fitted refresh's when one is frozen, else the defaults',
else 1), the hold-out season and the file's hash, which every run records. The dispersions, the
minutes spread, the hazard and its mixture are still estimated and frozen by `fit` (`fit.py` is
unchanged) but no run reads them: they were the drawn world's. A frozen fit with or without `tau`
loads alike.

**The hold-out** is 2024-25 (ESPN season id 2025): the `fit` command refuses to fit on it, and a
replay and `validate` refuse to play it. **No data mining**: the fit is made once
and frozen; every comparison is one pre-registered A against B with its seed; the simulator never
proposes a change and writes no knob file. The frozen fit's figures stay under `data/` and are
described in words anywhere public.

## The rivals' book (`sim/bids.py`, `fit-bids`, PR Fd)

`python -m pickandroll.sim fit-bids [--data DIR] [--dry-run]` makes the **price book** the market
rivals bid on under `--rival-bids book` ("FAAB", below) from the public leagues' winning-bids
table, `data/external/bids/winning_bids.csv` (written on the box by the live code, never
committed). It checks the table's `.sha256` first and refuses by name a table without one or one
it does not match. Of the table's columns it reads only `league`, `teams`, `faab_budget`, `at`,
`amount`, `ours` and `our_bid` (`bids.READ`): no player, no team, and nothing from
`pickandroll.api` (the column names are restated). It reads no game log, so no season is
involved and the hold-out is not near it. It writes `data/sim/bids/<date>/book.json` and
`book.sha256` (canonical JSON, the hash the fit's), and `--dry-run` prints what it would write
and writes nothing. A run on the book reads the newest one, its hash checked, as it reads the
fit. The book holds:

- the table's hash, the rows read and kept, the leagues, the first and last claim date;
- `prices`: **the rivals' wins** (the rows whose `ours` is empty) as shares of their league's
  budget, `amount ÷ faab_budget`, as the distinct shares with their counts: the whole empirical
  distribution. A `lost` row repeats a rival's win already in the table, beside the user's losing
  bid, and a `won` row is the user's own rule, so neither is a price;
- `adds`: the rivals' wins per rival team (`teams − 1`) per league-week, Monday to Sunday by the
  claim's date, over the whole weeks inside a league's first and last claim dates in the table,
  a week with no rival win counted 0 (a working default): the median and the quartiles over the
  league-weeks. It is a lower bound: each read of a league keeps a limited number of
  transactions, so a busy week's wins can be missed;
- `adds_by_week` (PR records): the same whole weeks one by one (`bids.weeks_of`), each by its
  Monday and its place among the table's whole weeks (`week`, from one), with how many leagues'
  spans hold it:
  - `rivals`: the rivals' wins per rival team in that week, the median, the quartiles and the
    mean over those leagues, counted as `adds` counts them;
  - `ours`: the table's own team's wins that week (its `won` rows), the same figures over the
    leagues whose rows mark its claims (a league with no `won` and no `lost` row does not tell
    its team apart, so it is left out of `ours`);
  - its own `note` says what it is; the book's `notes` do not move;
- `ours`: the user's claims won and lost in the table;
- `notes`: what the book does not model, the list below.

What `adds_by_week` is not:
- **More weeks.** It holds the weeks `adds` holds, one by one: three whole weeks at the start of
  one season in the table on the box. It says nothing of later weeks (item 7 below).
- **An upper figure.** Each week's `rivals` is a lower bound, as `adds` is.
- **A rival's figure in `ours`.** `ours` is one manager, the user, not a rival: the nearest the
  table comes to a seat's own adds.
- **In the book on file.** A book written with it would have a new hash: a pair played on the
  book on file would then trace as drifted (its book's hash not the one on file), and a tune
  would name a screen played on it as played under another (`cli.screen_differs`). So the book
  on file stays the book every record names, and the weeks are read from `fit-bids --dry-run`,
  which prints them and writes nothing (the lead's decision, a working default).

What the book does not model, each plainly (its `notes` say the first six; the last two are of
a run on the book, not of the table):

1. **It is of winning bids, not of all bids.** Where several claims meet, a rival drawn on it bids
   as a winner did, so the simulated winning prices sit above the book.
2. **A few weeks of one season**, the public leagues' own sizes and budgets. Late-season bidding
   is assumed alike; `--rival-scale` is the sweep.
3. **A bid does not read the rival's dollars left** beyond the clamp, nor the player.
4. **The rate and `among` are the arm's**, set by hand against the book's `adds` and `ours`. No
   measured figure is a default in the code. As a working default the rate is chosen on the weeks
   the book covers only: the rivals' wins a rival team in each simulated path's first whole
   weeks, as many as a league of the table holds, against the book's median. A rate so chosen
   holds for the `among` and the `held` it was chosen at (a rival with `held` adds once a held
   stint more): `among` changes how often the rivals' claims meet one
   another, and so their adds, more than it changes how often the seat's claims are lost, which
   the book's `ours` does not settle.
5. **One view for every rival**; `among` stands for the managers' different tastes and needs.
6. **`adds` is a lower bound**, as above.
7. **The rivals' adds fall through the season, at every rate tried.** A rival that draws a move
   makes one only when one of its best few is worth more than its weakest, and under `view`
   `season` such mornings grow rarer as the weeks pass: the wire's best are soon on a roster, and
   a belief is a running mean (`sim/belief.py`), which moves less with each game played. So a
   rate that matches the book's `adds` in a season's first weeks gives fewer adds a week later
   on, and a higher rate lifts the season's figure by much less than its own rise. The book holds
   only a season's first weeks, so whether real managers slow the same way is not known here; a
   refit when the table holds later weeks is the check.
8. **A bid's rank reads the fortnight before, which is not like today while the season is
   young.** In a season's first weeks the wire's best are being taken, so a move gains less than
   the fortnight's before it, ranks low, and the rivals' bids sit under the book. Those are the
   weeks the book covers: it holds only a season's first weeks (item 7). Over all their wins
   the simulated winning prices then sit about on the book, and above it only where claims meet
   (item 1).

## The league (`sim/league.py`)

Weeks are scored as the record scores a real one: percentages from makes and attempts to Yahoo's
three decimals, the lower turnovers winning, a tie half. Standings order by win percentage, then
a parameterised tiebreak (total category wins, then head to head; the settings page does not print
the regular season's rule). The bracket seeds the top `playoff_teams` with the byes the rounds
need (`2^rounds − playoff_teams`), reseeds each round or plays the fixed bracket as the league
does, and sends the higher seed through a tie. A points league scores on the weighted points: a
week is one result on its fantasy points, which the week's result and the standings keep (points
for), and a tie on win percentage goes to points for, then head to head (`TIEBREAK_POINTS`, PR
D4c): its category wins are its wins again, so the team's number would decide it otherwise.

**The head-to-head format** (`LeagueSpec.h2h`, the format PR; the user's ruling of 2026-11-17, #172
comment 6956804083: "lets do win per matchup for now; but we should be able to run sims just as
easily on every category as well"). A categories league counts **one win per matchup** by
default (`one_win`): a week is one result, won by the side with more categories, and the
standings order as above. A league that counts **every category** (`each_category`) scores each
category of each week as a win, a loss or a tie, and orders its teams by the category percentage
(category wins, a tie half, over the categories played), then head to head (the weeks' results
between the tied teams), then the team's number (`TIEBREAK_EACH`). That tiebreak is a working
default: a league may break a tie otherwise, and none is read. Each team's `matchup_wins`,
`category_wins` and record are kept in either format: only the rank, and what rests on it (the
playoffs made, the title, the verdict), reads the format. The playoffs are the same bracket play
in both: a playoff matchup goes to the side with more categories, the higher seed through a tie.
A points league's week is one result already, and it names no format. The names are the engine's
(`season.state.ONE_WIN`, `EACH_CATEGORY`, through `sim/engine.py`).

A replay's league is made up, so its bracket is the replay's own: on the fixed shape the top six of
twelve over the last three weeks (a league shape names its own, **The league shapes**), the byes the
rounds need, reseeded, the higher seed through a tie (`run.replay_setup`). A round's matchups on
its first morning are `round_pairs(spec, totals, week)`: the same bracket played on the weeks
finished so far, as team ids with the higher seed first, which a seat reads its opponent from
(**A bracket week**); `round_weeks(spec)` names the weeks the rounds are played in. A spec the
bracket cannot play raises there as it does at the season's end, so on the first bracket morning.
`LeagueSpec.from_settings` builds a spec from a league's settings and refuses (`BracketUnread`) one
with divisions or a tie-breaker the bracket does not play; since the standalone cut no command reads
a league's settings, and a run without a spec writes no playoff odds and reports rank and category
wins only.

## The gates (`sim/validate.py`)

`validate` is gate 5 alone: whether the surrogate, the fast seat, can stand in for the exact one.
For seats 1, 6 and 12, on five sampled league-days each of a replay of a recorded season, a seat
passes when its surrogate's sets keep at least 95% of the exact search's gain (PR g5; **The gates
as they stand**), in the head-to-head format named (`--h2h`, one win per matchup by default, the
format PR), so the two tiers are compared in the measure the seats weigh.
Gates 1 and 4 tested the drawn world (team-week totals and missed games under its noise and its
hazard) and went with it; gates 2, 3 and 6 read a live league's recorded weeks, scorecard and
exports (**What was removed and when**).

## The state and the policy (`sim/state.py`, `sim/policy.py`)

A **setup** is one league as a run starts it: the calendar and pairings, the rosters, the
free agents, the shared projection, the schedule, the statuses and return dates on day one, the
market's view and rate, and the bracket. A **state** is one arm's position on a day: rosters, pool,
adds used this week, the moves queued to land tomorrow (in a league whose adds play the same day,
a free agent's land that day: **A league whose adds play the same day**, below), every week's
totals so far and each round
of the bracket as it was seeded on its first morning (**A bracket week**, below). Beliefs,
lines, absences and news belong to the world and are shared by every arm; two arms whose states
agree share one solve (a seat that reads the week, only where their view of the week agrees too:
**The runner**).

The policy is the engine's own code on that state. `problem_of` builds the live moves route's
`MoveProblem` from the setup and the state, in memory, as `api.season_moves.build` builds it from a
live league's recorded season: the week against the pairing's opponent (in a round of the
bracket, the round's: **A bracket week**), three weeks against the
field, the free agents landing tomorrow (today in a same-day league), the weekly add limit net of
the adds made, the keep rule,
the protection floor, the plan floor and the daily cap from the knobs (every one is checked
against the engine's own bounds; a missing knob of the first twelve is refused, below **The
knobs**). Three
tiers decide on it. **Exact** is the live route: single swaps on every candidate, the recommended
set on the three-week horizon with the season guard (an arm's `guard` may switch it off, "The
season guard and the week's stake" below), the streaming plan beside it (or the strategy
route's weighted set when the arm executes `weighted`, or the live queue's rule when it executes
`queue`: **The queue's rule**, below). **Surrogate** is the same evaluator on the
arm's `pool` (thirty by default) best candidates by value times games this week, the greedy search
alone, on the arm's `surrogate_days` (Mondays and Thursdays by default). **Ranking** swaps the
pool's best for the roster's worst the keep rule does not keep, when it gains, with no evaluator.
What of the live route a seat here plays, and what it does not (brought up to date by PR gates 1):

- **The breakout lift** (#439): played by no seat. A seat's `MoveProblem` always has `lifted`
  and `marginal` empty, and no breakout flag is modelled, so neither is what live reads a flag
  for: the reserve's exemption and a flagged swap's bid under fills first.
- **The add reserve and the no-quick-re-cut rule** (#436, PR #441): played by no seat. Live
  builds them where it builds its solve, in the API's layer, into every search's `allowed`, and
  refuses again at its queue (`autopilot.queue_of`); the simulator calls neither. With them goes
  the reserve's hold of adds for fills under fills first. Whether the simulator gets readers for
  them is open with the user.
- **The floor of live's queue** (#171): an arm's `floor_gate`, off by default (**The gates of
  live's queue**, below). With it off, no seat leaves a move of its set out for the move's own
  gain.
- **The scored floor**: played by no seat. From twenty scored moves on, live's public queue
  raises the floor to the scorecard's spread (`noise_floor`); a simulated season keeps no
  scorecard, so the floor gate plays the league's floor alone.
- **The private list's open cap** (#494): an arm's `open_cap`, off by default. With it off,
  every seat takes its arm's `daily_cap`, at most three a day by the engine's own bound.
- **Fills first** (#515): an arm's `fills_first`, off by default; the reserve's side and the
  flagged swap's bid are the two items above.
- **The order of live's queue**: live sorts the set's moves by their own gain on the three
  weeks (the fills first, under that rule); a seat queues them in its search's order (under
  fills first the fills, then the swaps, each in that order). The order decides which moves the
  day's cap or the week's adds leave out.
- **The user's own picks** (#434): live's queue takes them ahead of the set, outside the floor
  and the cap; a seat has no user.

So "Exact is the live route" holds for an arm that plays the three gates, but for the breakout
lift, the reserve and the re-cut rule, the scored floor, the order of the queue and the user's
picks.
The executor lands yesterday's queue team by team in a rotating order. First its return rule: a held
player whose status no longer fits his slot comes back to the bench that morning and, while the
active roster is then over the league's spots, a player goes to the pool, counted as a forced
drop: the one the team's seat named for him the day before, when the seat plans with the engine
and he is still one of its active players (PR G, "The stash threshold and the morning a held
player comes back", below); else the least valuable active player by the day's value, the
returning player included. The world reads no keep rule and no knob there: both reach the morning
only through the seat's own choice. Then a churn's held drop goes first, on his own, the
held-slot moves a set needs
are made, and the adds land: a drop goes to the pool and the add takes his slot, an add that needs
an active spot takes a bench slot or is gone when none is open, an add another team took first is
gone and counted. A queued move is carried out against the day it lands: a held-slot move is made
only while the slot has room and accepts the status the player has that morning (`moves.eligible`,
the engine's own test). A player queued for IL while he was out whose status has cleared overnight
stays active and the move is refused (counted in `held_refused`); it frees no spot, so an add that
needed it meets the same check and is gone when no spot is open. The alternative, honouring the
status of the day the move was decided and activating him the same morning (the add lands and the
weakest active player is dropped), was not taken: it breaks the executor's one rule. Without
waivers every add is a free agent landing the next day (`EXECUTIONS = "free_agents_next_day"`; the
same day in a same-day league, `free_agents_same_day`, **A league whose adds play the same day**): no
clear dates, no bids, the caps the autopilot's; a waiver league's adds are "The waivers" (below),
and under continuous waivers every add is a claim ("Continuous waivers", below). An add is charged to the week of the day it is made, as Yahoo
charges a free agent, never the week it lands in: one made on Sunday spends the ending week's adds
and plays from Monday (in a same-day league, from Sunday), and Monday's count starts over only once
it is in (in a same-day league before the morning, since nothing waits from Sunday but claims, each
charged to the week it clears in). Each day's starters are
the most valuable set the slots hold among the players whose team plays and whom the policy has not
heard are out; their lines are the week's totals.

**The pool the exact tier searches** (PR pool). The live route does not search every free agent
with every drop: it searches a pool. Until #424 that pool was the best adds by single-move gain,
cut before the season guard saw anything, so on a day when the guard refuses most of them the
search had little left. Since #424 live searches a union (`season.pool`): the best adds by
single-move gain, in that order, then the adds whose best single move the guard admits (the
guard's list), each not already in. Live passes thirty for each of the two sizes.

An arm takes the union by setting its field `guard_pool`, the size of the guard's list, above 0
(the head's size stays its `pool`). At 0, the default, the pool is cut before the guard, as
before the field: the same lines run, and the rule is not called. So too under the arm's guard
`off` (the guard PR): with no season guard there is no guard's list, the pool is the head alone
as at 0, the field is not read and the reads table says so. Above 0, while the arm's guard
blocks:

- **the three weeks' set** (`executes: three`) is searched among `pool.pool_for` on the single
  swaps the arm ranks that day (the season term on them when it has one), with the guard and
  the arm's two sizes;
- **the weighted search** (`executes: weighted`) among its head as at 0 (each horizon's best in
  turn), then each horizon's guard's list (`pool.admitted_swaps`) taken in turn up to
  `guard_pool` and joined (`pool.joined`): the live strategy run's form, put together from the
  engine's own functions;
- **the queue's rule** (`executes: queue`, PR E) has two sets, and each is searched among a
  union of its own: the three weeks' set as above, and the week's set among `pool.pool_for` on
  the week's single swaps, as the live route builds each horizon's pool. The plans are then
  drawn by the engine from both sets' moves, as before;
- the rule is the engine's, called through `sim/engine.py` (`sp`), and no line of it is written
  again here. The guard is the one object every search of the day is handed, so what it works
  out for the list is not worked out again.

The decision keeps what its union was (`Decision.union`: the adds the list brought that the
head did not hold, the ones of them the decided set takes, and how many of the head's adds the
guard refuses on their best single move), for the counts ("The audit and the counts"); no
decision reads it. Under the queue's rule it is the day's, the two sets' together. What the
field does not reach, each plainly:

1. **The week plan's set** (`with_plan`) searches the first `pool` candidates in candidate
   order, not by gain, whatever the field: it is not a gain ranking, so it has no head for a
   list to join. The live form of that set is the queue's rule's week set, which does take the
   union (above).
2. **Gate 5** runs at the default fields and does not change. A check of the surrogate against
   an arm with the field on (`checks.surrogate_records` takes the arm's fields) compares the
   surrogate, whose pool the field does not touch, with the wider exact search.
3. **The season scale** does not read the field: an arm's scale is over its best `pool` by
   single swap at any `guard_pool`, the one figure it is for every arm.
4. **The surrogate, the ranking tier and the rivals** search as they did; a mirror rival is the
   surrogate, so nothing reads the field through a mirror.

**The seat's measure** (the format PR). In a categories league that counts one win per matchup
(the default) the problem says so (`MoveProblem.one_win`, as `api.season_moves.build` passes
`SeasonSettings.one_win`), and every tier that weighs (the exact and the surrogate tiers, a mirror
rival) values a week as the matchup's win odds (`weekly.matchup_won`, averaged over the week's
opponents and summed over the horizon's weeks) instead of its expected categories won, through
the engine's own `Evaluator`: the simulator names neither. The exact tier executing `weighted`
follows the format too, one measure a seat; live, the Strategy panel stays on expected
categories in every league (`api/season_strategy.py`, the master's ruling on #397), a working
default here. In a one-win league the plan's floor is the engine's own (`stream.floor_of`:
`PLAN_FLOOR_ODDS`, 3 points of the matchup's odds), ahead of the `plan_floor_cats` knob, which
nobody reads there. A league that counts every category, and a points league, are valued as
before. The ranking tier, a market rival and a static seat read no odds and do not change. The
record names the measure once, beside `executions` (`measure`: `matchup`, `categories` or
`points`, `moves.measure_of`'s words, `policy.measure`): what the format gives a seat that
weighs, recorded even when no seat of the run does.

What the format does not model, each plainly:

1. **The lineup.** Live, a one-win league's crowded-day lineup is picked on the matchup's odds
   (`lineup.win_starters`); the simulator's lineup (`policy.starters_of`) has never been that
   optimiser, in either format.
2. **The Strategy panel's measure** is not the simulator's: live it stays on expected
   categories; here the exact tier executing `weighted` weighs the format's measure (above).
3. **A league's own tiebreak** for every category is not read: the standings break a tie on head
   to head, then the team's number (**The league**).

**A bracket week** (PR bracket). The setup's pairings hold the regular weeks only, so before this
PR a problem built in a week of the bracket had no opponent, and the engine values a week with
no opponent at nothing: the weighted set weighed a blind week, and no week's plan was drawn
there at all (no path of the stream beats its set in a week worth nothing, so there was no step
to execute or to bid on). Now each round is seeded on its first simulated
morning, each variant's from its own totals (`policy.seed_round`): its pairs are the season's own
bracket on the weeks finished before it (`league.round_pairs`, built on `league.season`, no rule
of its own), kept on the state (`SimState.seeded`), and they read no total of the round's own
week. A problem takes its week's opponent from one place (`policy.opponent_of`): the pairings,
and where they have no entry the round's pair the state holds. So in a round a seat plays, the
week is against the round's opponent, projected on the same beliefs with both sides' totals so
far, exactly as a regular week is; the later weeks and the measure are as before. The weighted
set weighs the matchup, a week's plan can be drawn against it, an arm that executes its plan
queues the plan's steps, and in a FAAB league a step's claim bids on its week gain. An exact arm
that executes `queue` (PR E) hands the engine a bracket week as the live route does, the weight
0 and the playoff flag ("The queue's rule"), on a problem that now names the round's opponent:
in a round the seat plays the gate reads the matchup's odds against the engine's own playoff
floor, and the queue can take a plan there; on a bye, out of the field or knocked out the gate
has no odds, no plan leads and the queue takes the three weeks' set, as in every bracket week
before this PR. Two arms whose
seasons differ seed their own rounds and each seat meets its own opponent. There is no switch:
a round is always seeded. The exact tier's recommended set on the three weeks, the surrogate,
the ranking, a market, a mirror and a static rival search no week: no move of theirs reads the
round's opponent, and their seasons do not change, with one exception that is the bid policy's
(PR F2): a seat or a mirror rival whose `bid` weighs the week sizes its claims on each move's
gain on the week, so in a round it plays its claims are sized against the round's opponent,
where a blind week gave them nothing on that horizon. Its moves are the same; what its claims
bid, and so what they win, is not. An exact seat on the three weeks' set that
draws the week's plan and does not execute it (an arm's default) does search the week, for the
plan alone: in a round it plays its day's record can hold a plan where a blind week drew none,
and it plays the same season, move for move and solve for solve. The audit holds the pairs
every day of a round (`bracket_pairs`, **The audit and the counts**).

What a bracket week does not model, each plainly:

1. **Later rounds are read against the field.** A week after this one, a later round too, is
   weighed against every other team, not against a likely opponent.
2. **A seat with no matchup still moves.** A team out of the field, on a bye or knocked out is
   in no pair: its week has no opponent and is worth nothing, as before, and it still makes the
   moves its later weeks ask for.
3. **Every category in a round.** In a league that counts every category the problem weighs the
   expected categories of a bracket week, as of any week, while the bracket itself is decided by
   the matchup (**The league**). The queue's rule alone reads the matchup's odds there: its gate
   in a week of the bracket is the engine's `plans.matchup`, in either format.
4. **A tie.** The bracket sends the higher seed through a tied matchup; the engine counts a tie
   as half a win for either side.
5. **The season's last week on the three weeks' set.** The three weeks' set holds the weeks
   after this one, so in the last week it is empty: a seat that executes it, with no season
   term, makes no gain-based move there, as live's three weeks' set does not.
6. **A set's claims in the season's last week bid $0, unless the arm's `bid` sizes them.** In
   a FAAB league a claim of a seat's set bids on its move's own gain on the three weeks,
   whatever set the seat executes and without the season term (**FAAB**, the `gain` row), on
   an arm that names no `bid` block; and in the last week the three weeks hold nothing. So
   every claim a set places there is sized on a gain of exactly 0 and bids $0, whatever the
   week is worth against the round's opponent, whatever the season term saw in the move and
   whatever the seat has left: it wins a player only when no higher bid on him stands (a
   higher bid that fails sends him to the next claim; a tie at $0 goes by priority). Under continuous waivers that is every add of the
   set; under the default rule, its claim on a dropped player. Two kinds of seat place such
   claims:
   - **A seat with a season term** (a `season_weight` above 0), on the weighted set or the
     three weeks', on the exact tier or the surrogate. The term counts a player's games to the
     season's last day, so the seat can move in the last week whether or not the week has an
     opponent. This was so before this PR, in the blind week, and is not changed by it.
   - **A weighted set with no season term**, which is new with this PR. In a season with a
     bracket its last week was blind: it had nothing to gain there and the seat placed no claim
     in it. Now a finalist weighs its matchup, and any claim of the set it finds goes in at $0.

   A plan's step in the same week bids on its week gain, so one seat's two kinds of claim are
   sized on two things; and the set's zeros count in the seat's fortnight of gains, whose
   median a later bid of that week scales by (a step's bid, for an arm that executes its plan
   beside such a set). How a set's claim is sized is not changed here. The way out is the arm's
   `bid` block ("The bid policy", PR F2), for either kind of seat: with `bid.week` above 0 a
   claim is worth its move's gain on the week in typicals, so a finalist's claim is valued
   against the final's opponent; with `bid.season` above 0 it is worth its move's season
   figure. A claim worth a typical and a half or more then bids above $0, and a smaller one the
   block's `routine` dollar, which is $0 unless the block names it. Before a seat's tenth move
   on a horizon a gain there counts one typical (the bid policy's last limit), so such a
   claim bids the routine. Both are held by seasons (`tests/sim/test_sim_bracket_run.py`).
7. **The stake reads no pair.** The week's stake (the guard PR, "The week's stake") is 1 for a
   seat inside the field in a week of the bracket, but for a top seed in the week of its bye,
   and 0 outside the field. It is set from the weeks finished before the week and does not read
   the round's pairs: who is still alive is not read, so a seat that lost its round keeps a
   stake of 1.

## The knobs, the fields and the season term (`sim/policy.py`, PR C)

**Seventeen knobs.** An arm's spec names the first twelve: the engine's ten live ones
(`season.progress.LIVE_KNOBS`, read through `sim/engine.py`) and the simulator's two. The
take-in's five (`policy.TAKEIN_KNOBS`, PR take-in: live's odds calibration, below) take live's
value when an arm leaves them out, so an arm file written before the take-in plays live's engine
of now; the arm's record names all seventeen. `policy.check_knobs` refuses a missing knob of the
twelve, a name that is not one, and a value outside the engine's own bounds (`progress.refused`,
`recent.refused`, `spread.refused`), naming the knob and the reason:

| knob | kind | bounds | default |
|---|---|---|---|
| `system` | choice | `bbm`, `yahoo`, `blend` | `bbm` |
| `blend` | number or None | 0.25 to 0.75 | None |
| `horizon_weight` | choice | `even`, `natural`, `season` | `natural` |
| `protection_floor` | number | 0 or more | 0 |
| `plan_floor_cats`, `plan_floor_points` | number | any | 0.10, 0.01 |
| `stash_threshold` | number or None | 0 or more | None |
| `faab_sizing` | any value or None | none (the engine checks nothing) | None |
| `daily_cap` | whole number | 1 to 3 | 2 |
| `three_weight` | number | 0 to 1 | 0.33 |
| `season_weight` | number | 0 or more, finite | 0 |
| `playoff_weight` | number | 0 or more, finite | 1 |
| `later_weeks` | choice | `legal`, `uncapped` | `legal` |
| `rate_shrink` | number | 0 to 1 | live's (`recent.DEFAULTS`) |
| `rate_shrink_games` | number | 1 to 30 | live's (`recent.DEFAULTS`) |
| `rate_cv` | number | 0 to 1 | live's (`spread.DEFAULTS`) |
| `miss_rate` | number | 0 to 0.3 | live's (`spread.DEFAULTS`) |

None stays a value only where the engine's default is None (`blend`, `stash_threshold`,
`faab_sizing`); anywhere else it is refused, the take-in's four rates included. Gate 5 runs at the
defaults (`policy.KNOB_DEFAULTS`), which since the take-in hold live's odds calibration; no knob
file is read.

**Live's odds calibration** (PR take-in). Live's engine changed three times on 2026-11-23
(#485, #486, #487). The simulator takes each in as a knob of the arm, live's value by default,
with a value that plays the simulator as it was before, so a screen can price each change:

- **`later_weeks`** (#485). `legal`, live's rule: every team's later weeks are projected on its
  whole roster, held slots included, each player held out until his told return date and each
  day's active spots given to the most valuable who can play (`weekly.legal`); this week is as it
  was. `uncapped`: the simulator before the take-in, the team's active players with no cap and no
  return dates. Live has no such knob; it is kept so the change can be measured. Under `legal`
  the field's members are every rostered player in this week too, as live passes them. The seat's
  own roster is its active players under either rule.
  - The return dates are the world's (`World.status_on`): an absence heard after the news lag,
    with the date the managers were told, for every team. That is news a manager has, as live
    reads ESPN's for every team. But ESPN's is sometimes missing or poor, and the told date is
    the truth with a couple of days' noise either way, so the simulator's later weeks know the
    field's returns better than live's do. That gap is not modelled.
- **`rate_shrink` and `rate_shrink_games`** (#486). The seat's beliefs are blended toward the
  lines it has seen (`recent.blend`, the engine's own). The recent lines (`World.recent_on`) are
  the recorded lines dated in the 7 and 14 days before the day, per game over the games played,
  so the no-peek check holds with the blend on. The 7-day window is read when it holds enough of
  a player's games, else the 14-day one, as live.
  - The blended line is the problem's `rates` and `value`: the near horizons, every team's week
    and the candidates. The seat's lineup ranks on it too.
  - The season's figures stay on the beliefs as read: `season_rates` and `drop_value` (the
    season horizon, the guard and a forced drop read them, as live), the keep rule's inputs, the
    scorer, the season term, and the stake's and the guard's season figure. A drop forced by a
    landing add keeps the unblended value.
  - At `rate_shrink` 0 nothing is blended, and `rate_shrink_games` reads nothing.
  - The windows are always fresh. Live's export can be a few days old; that staleness is not
    modelled.
  - **The split seats.** Live blends the first source's line only, never the second's. So
    `yahoo`'s rostered players, and the available players the second stand-in does not project,
    read the first's line blended; the available players it projects keep its line as read.
  - Under `blend`, a player both project reads `(1 − share) × the first's blended line + share ×
    the second's own belief`. The world holds the second stand-in's belief for it (`run.World`'s
    `seconds`, from `cli.seconds_of`), and a world without it refuses to blend such a seat.
- **`rate_cv` and `miss_rate`** (#487). The week's spread is widened (`spread.noise_of`) in every
  team's week and in the seat's own weeks in the search (`MoveProblem.noise`), counted from the
  day.
  - The world marks no player Q, D or P, only O heard after the lag. So the status rates never
    fire, and the healthy rate with its shape by days ahead covers every missed game.
  - Not modelled: the tag before a game, and a tagged player's higher miss chance this week.

**Who takes them.** The seat, and a mirror rival, which takes the arm's five as it takes its
other knobs. So a row's two worlds differ in their mirror rivals too, as for every knob a mirror
takes (the lead's decision). A market or a static rival builds no problem and takes none. Its
lineup ranks on the line as read, as every team's did before.

**The lineup rule** is still the simulator's own: the most valuable set (`policy.starters_of`),
now on the blended value for the seat and its mirror rivals. Live's lineup (`lineup.win_lineup`,
#483, #484), with #487's miss chance and spread, is not mirrored.

**An INJ with a date** (#485, the engine's own). Since #485 the engine brings a player marked INJ
with a return date back in the later weeks of the seat's own horizons (`moves.dated`,
`comes_back`, `project_mine`), where before an INJ stayed out of every horizon. It reached the
simulator with no knob, because the simulator's problem carries `returns`. It never fires in a
replay, where the world marks only O; only a made-up fixture can make one. No version stepped
for it (the lead's decision).

**All off is the version before.** With `later_weeks: uncapped` and the three rates at 0
(`policy.TAKEIN_OFF`, the tests' own arms), a season plays as the simulator before the take-in,
outcome for outcome. `test_sim_takein_equality` holds it on the made-up league:
- both tiers, the queue's rule and an arm that executes its plan on floors of -1;
- held slots, points, waivers by priority, FAAB and continuous, both formats and same-day adds;
- a `yahoo` and a `blend` split seat.

**The take-in's five are pinned** (PR dynamic knobs). They are live's defaults, read from the
engine, so a change to live's code changes what every arm that leaves them out plays.
`test_sim_knobs` pins the five this replay version plays. If that test fails, live's defaults
have moved: that is a capability change, so step the replay version, add an `engine` mark to the
capability log and move the pin.

**Dynamic knobs** (PR dynamic knobs). A knob may take another value in a named situation: an
**override**, named in the arm's `knobs` as `knob@axis.situation`
(`"daily_cap@standing.behind": 3`). Where no override names the situation, the knob's base value
holds. The question an override answers is the user's: does a setting that follows the season beat
the best static one, on seasons it was not chosen on?

- **The axes** (`policy.AXES`, `policy.SITUATIONS`). Each has cut points fixed before any run,
  never tuned.
  - `phase`, from the league's calendar alone, known before the draft (`policy.phase_of`). With
    `R` regular weeks and `T = round(R / 3)`, `opening` is the first `T` regular weeks, `run_in`
    the last `T`, `middle` the weeks between, and `bracket` the bracket's weeks. Thirds give
    each situation about as many days.
  - `standing`, the seat's place against the cut line as the stake reads it
    (`policy.standing_of`). It uses the standings over the regular weeks finished before this one
    (the running week is not read). The seat's lead over the cut line is taken in units of one
    week's spread and divided by the swing the later regular weeks can make, `sqrt(2n + 1)` for
    `n` of them. At `z >= 1` the seat is `safe`, at `z <= -1` it is `behind`, otherwise it is on
    the `line` (`policy.STANDING_CUT`). Before a week is finished every seat is on the line. In a
    bracket week, or in a league with no cut line, the axis names no situation and the base holds.
    The runner sets each team's standing once a week (`SimState.standing`), as it sets the stake.
  - **Budget waits.** A third axis, the dollars left against the bid pace's path, is not built.
    The pace already scales a bid by exactly that reading, only `faab_sizing` has a reason to
    follow it, the private ruleset has no budget, and one axis fewer is one set fewer of crossing
    tests. The place in the week is not an axis either: on the surrogate tier `surrogate_days`
    already screens the solve days.
- **Refused by name** (`policy.check_overrides`, `policy.season_of`):
  - `system` and `blend`, which are fixed at setup;
  - one knob on two axes;
  - every situation of an axis overridden on one knob, which would leave the base never read;
  - an override equal to its base, or outside the knob's own bounds;
  - more than three overrides (`policy.MAX_OVERRIDES`, a cap on a schedule's freedom set before
    any run);
  - `playoff_weight@phase.bracket`, since in a bracket week the term is
    `season_weight × playoff_weight`, one product (name `season_weight@phase.bracket`);
  - `season_weight@standing.*` beside a stake above 0: the stake already scales the term by the
    standing, so the two would say it twice;
  - a name that is no knob, axis or situation.
  - A run whose league has no bracket read refuses any override, as it refuses a stake
    (`run.override_refused`).
- **Not refused.** An override that the tier or the league never reads is allowed. The reads table
  has a row for every override the arm names (`policy.override_reads`): the knob's own reason
  where the knob is not read; "the league's bracket is not read, so phase is not cut"; "the league
  has no cut line, so standing names no situation"; and "a bracket week's queue weighs the week
  alone (live's rule), so three_weight@phase.bracket is never read". A knob above 0 in only some
  situations (`season_weight`, `rate_shrink`) counts as above 0 for what it opens, the stake
  among them.
- **Where the override is read.** `policy.in_force` resolves the knobs in one place, and a seat
  and a mirror rival call it each morning in their own situation (`opponents.in_force`). The
  resolved knobs feed `policy.problem_of`, the executor's daily cap (`run._cap`), the blend
  toward recent form for the decisions and the lineup (`run.blend_of`), and the season scale on
  day one (the opening, and the line). A mirror rival reads its own situation, never the seat's.
  `problem_of`, the tiers and the code that mirrors the engine see plain knobs: `problem_of`
  refuses an override's name, so a caller that forgets to resolve fails loudly. A market or a
  static rival holds no knobs and takes no override.
- **The cache.** The runner's decision key gains the overrides in force that morning
  (`policy.forced_on`), since the state's key holds neither the totals nor the standing. A
  strategy that names none keeps the key it had.
- **What already moves.** The stake scales the later part of the season term by the standing.
  `playoff_weight` already weighs the bracket's games, `three_weight` is already 0 in a bracket
  week, and the bid pace already follows the budget. An override of any other knob, on either axis,
  is new.
- **The record.** A replay's record keeps each arm's knobs as played (`resolved`: every knob's
  base value, the take-in's five included where the spec leaves them out, and every override)
  beside the specs as given. A screen's record keeps the baseline's. In a run where an arm names
  an override, every arm's seat counts its days in each situation (`counts.SITUATIONS`:
  `days_opening` to `days_behind`), so a reader sees how much of a season an override governed.
  A trace's day carries each overridden knob's value in force under its own name, which the
  viewer charts, and a `situation` block. A trace with no override is byte for byte as before
  (no trace version step).
- **An arm that names none plays as before**, outcome for outcome: `test_sim_dynamic_cross`
  holds it on the made-up league, as `test_sim_takein_equality` does.
- **Live has no reader for an override.** A schedule that wins is a finding for the user. Taking
  it to live needs their ruling and a change asked on #172.

**Five fields.** An arm may also name five fields of its own, on the arm and on its seat
(`policy.Fields`, in the seat's repr, so two seats that differ in one never share a solve):

- `pool` (30, a whole number, 1 or more): the candidates the exact tier's recommended set and
  week plan search, the weighted search's, and the surrogate's best by value times games;
- `min_gain` (0.01, a number, 0 or more): the least gain a candidate or a set must make, on the key
  the arm executes and with the season term when it is on, so it is the combined figure's. The
  gain is in the league's measure: 0.01 is a point of the matchup's win odds in a one-win league
  (of a matchup won on the points in a points league) and a hundredth of a category under
  `--h2h each_category`, so a `min_gain` set in one format is not the other's, as with
  `season_weight`, while its default is one number in every format, as the live build's is;
- `weeks_ahead` (4, a whole number, 2 or more): the weeks a problem looks ahead, this one included;
  the "three weeks" horizon is the `weeks_ahead − 1` after it (fewer near the season's end), so a
  gain on it, and what `min_gain` asks of one, grows with `weeks_ahead`;
- `surrogate_days` (Monday and Thursday, a non-empty set of weekdays 0 to 6): the days the
  surrogate solves;
- `guard_pool` (0, a whole number, 0 or more; PR pool): the size of the guard's list the exact
  tier's pools take beside their best `pool` ("The pool the exact tier searches", above). 0 is
  off; live's is thirty. A value that is not a whole number, 0 or more, is refused by name
  when the arm is read. A value on a tier that does not read the field is not refused: the
  reads table says why it is not read, and a pair that differs only in it there is refused as
  the same seat (below).

**The `bid` block (PR F2).** An arm may also name `bid`, a mapping that makes its seat's FAAB bid
one of a family of rules whose default member is the live rule (`sim/bid_policy.py`; "The bid
policy", under the league shapes, says each key, the order and the walls). Like the fields it is
on the arm and on its seat, in the seat's repr, and it is no axis of the grid. An arm that names
none bids by the live rule.

A mirror rival takes the arm's knobs, its fields and its `bid`, but for the stash threshold, which a
rival keeps at None (PR G, below). Every payload records the fields of every arm (the first
four always, and `guard_pool` only when it is above 0, so an arm that leaves it off is recorded
as before the field) and, under `surrogate`, the surrogate's pool and days as the arm sets
them; gate 5's check (`checks.surrogate_records`) takes the arm's. Nothing in the engine that
the moves route reaches assumes exactly three later weeks.

**Two season fields** (the guard PR, `policy.SEASON_FIELDS`). An arm may also name `guard`
(`block`, the default, or `off`) and `stake` (a number from 0 to 1, 0 by default): "The season
guard and the week's stake", below. They are the arm's own seat's, in its repr like the fields; a
mirror rival does not take them. A payload carries one, among the arm's `fields` and in its reads
table, only when the arm's spec names it, and then as the value in force (a stake typed `1` is
recorded 1.0).

**The season term.** At `season_weight` above 0 an arm's score on the key it executes gains
`season_weight × ROS_w(moves)`. A player's `worth_w` is his season value above a dead spot (the
keep rule's per-game figure, `season_value − dead`) times his team's games from the day he counts
from to the season's last day, a game in one of the bracket's weeks counted `playoff_weight` times.
He counts from the move's day, or from his return when that is later (`moves.back_from`); one who
does not return this season is worth 0, one without a season value has none. A move's `ROS_w` is
the add's less the drop's (the add's alone without a drop; none when either has no value, and
that move counts 0); a set's is the sum. The games are the schedule's and none is extrapolated: a
league's schedule reaches the season's last day (the reader refuses one that does not). A replay's
schedule is the season's log: a day with no entry has no game (an off day for the whole league,
and in the synthetic logs every day after the log ends, before the replay's calendar does), and
there the engine's own figures extrapolate games the term does not count. So the unit is per-game value times games, the unit of the stash threshold
(#373): at `playoff_weight` 1 a healthy player's `worth_w` is `moves.worth_from` and an absent
one's `moves.net_of_return` wherever the schedule keys every day. The season guard's figure
(`decisions.move_projection`'s season horizon) is also per-game value times games, but it counts
every game once and extrapolates past the schedule read; the term does not touch it.

The term is a wrapper (`policy.Seasoned`, the engine's evaluator shape) that adds it on the
executed key only; at `season_weight` 0 it is never built, so every decision is the engine's as it
was. It enters the exact tier's single swaps, the candidates' ranking for its set and the
recommended set (`three`), the weighted search's key (`weighted`), and the surrogate's search. It
does not enter the ranking tier, the week plan (the streaming plan beside a set stays the
engine's; so do the week plans of an arm that executes `queue` and the gate that weighs them
against the set, **The queue's rule**), the season guard, or the stream's spots.

**The season scale.** On each path's first simulated day, in the arm's own seat, the payload takes
each candidate's best single swap over the arm's pool on the executed key, without the term, and
records four figures: `gain`, the median of their gains; `ros`, the median of their `ROS_w` at
the arm's `playoff_weight` (both signed); `ratio`, the median size of the gain over the median
size of `ROS_w`, over the swaps that have a `ROS_w`, 0 or more by construction: the
`season_weight` at which the term is the week gain's size; and `against`, the share of those
swaps whose `ROS_w` is below 0, where the week's best swap costs season value (PR C2: the ratio
was the signed medians' quotient, which flips sign or blows up when the season figures straddle
zero). It is recorded per arm (`season_scale.by_season`, then the arm: the mean over paths of
each figure, and how many paths have a row and how many a ratio, below) for every replay, at any
`season_weight`, 0 included; null on
the ranking tier and a static seat. A dry run prints the four. It draws nothing, changes no
outcome and is no part of a solve. Its gain is in the league's measure: in a one-win league the
matchup's win odds (the note says so in every one-win run, the format PR), as it is in matchups
won on the points in a points league, so its `ratio` differs by format: a `season_weight` set in
one format is not the other's. The term itself (a value times games) is the same in both.

A path can have a row and no ratio (the guard PR). The scale is read from the seat's single swaps
on that first day: a seat with no feasible swap that day (it keeps its whole roster), or none that
has a `ROS_w`, has a row whose `ratio` is null. `paths` counts the paths that have a row, and
`paths_with_ratio`, beside it, those whose row holds a ratio: what the ratio's mean rests on. That
key is in every run that has a scale, whatever its arms name; no figure moves with it.

**The stash threshold and the morning a held player comes back** (PR G). `stash_threshold` says
by how much the player who keeps a spot must beat a returning player's value net of his return
before the returning player may leave (the engine's reader, #373: a share, `worth > (1 + t) × net`;
a returning player is one of the seat's own, active or held, who is out now, back this season and
worth something then, `moves.returning_net`). `problem_of` sets it on the seat's problem from the
arm's knob (`policy.stash_of`): None stays None, no test, and the problem is the one before PR G;
a number is the share. No decision reads the knob but through the problem: the runner reads it
only to name the count (below), and a mirror rival is made without it. A number that is not
finite is refused like any knob's (the engine's own check passes a NaN).

- **The searches.** On the exact and the surrogate tier every set the engine's searches try is
  held to it (`moves.stash_ok` in `moves.feasible`): a set that drops a returning player the
  threshold keeps is refused, on the plain drop of an active player who is out and on a churn's
  held drop alike. The ranking tier does not search with the engine: its one swap is checked as
  before the reader (the threshold is taken off its problem), so it does not read the knob.
- **Rivals keep None.** A mirror rival takes the arm's knobs and its fields but for this
  knob (`policy.rival_knobs`, dropped when the rival is made): two arms that differ only in it
  face one rival.
- **The morning a held player comes back.** A seat that plans with the engine (the exact and the
  surrogate tiers, a mirror rival) names who leaves, and the world checks it. Its decision
  carries, for each of its held players the three weeks' plan brings back, the player the plan
  drops for him then (`policy.sends_of`: `moves.comebacks` on the seat's own problem with what
  the seat queues that night made, so the keep rule, which never sends a kept player while
  another can go, and the threshold, which leaves a returning player it keeps out of the choice
  while another can go, `moves.guarded_pool`, are the seat's own; nothing of either is written
  in the simulator).
  The names live one night on the state (`SimState.sends`). The morning (`policy.arrive`) takes a
  team's named player when its held player's status has cleared, its active roster is over the
  spots and the named player is still one of its active players (the returning player himself,
  when the plan named him); with no name, or one who is not on the roster (he has left, or he
  is a queued move's own add, who lands after the returns), and for every seat that names none (a
  static, a market or a ranking seat), the rule before PR G: the least valuable active player
  by the day's values. The roster is legal either way and the audit holds it to the same
  rules. The surrogate names on every day, its solve days or not (it builds its problem every
  day; no solve is added), since a player comes back on any morning.
  The names are made with what the seat means to queue that night made (PR E's refit of the
  names): the decided set's moves; with them, for an arm that executes its plan, the plan's
  steps due (a step dated tomorrow, or in a waiver league by its add's clear date,
  `policy.due_by`'s rule); or, under the queue's rule on a day a plan leads, that plan's steps
  due and nothing of the set, which is not queued. It is one rule, written once where the queue
  is gathered: `policy.gathered` is the list the executor queues from, and `policy.named` makes
  the names with it. Of that list the part that can land together is made (`policy.distinct`):
  each add and each drop taken once, by the first move of the list that takes it. A streaming
  plan beside the set is drawn against the week's set, so a step due can take the add or the
  drop of a move of the three weeks' set; the executor queues one move an add, and a second
  move of one drop finds its drop gone, so such a step is left out of the names (the queue
  itself is what it was). The add of a step that is gone never arrives, so a later step that
  drops him is left out too (PR F2, from the review of PR E). The engine's charge leaves a dropped player out, so a named player is
  never the drop of a move queued for the same morning. The list is what the seat means to
  queue, not what the day's cap, the week's adds or the claim rules then leave of it (limits,
  item 7, says what follows, and the one case the refit leaves).
- **Whose date.** The engine dates a return by its own reading (an `O` is back next Monday, or
  on his return date when later); the world brings him back the morning after his told date. So
  the seat names every held player its plan charges inside the three weeks, whatever day the plan
  gives him, and the name is used the morning he does come back. A held player the plan charges
  nobody for (the set leaves him an active spot, or he is out past the three weeks) is not named.
  **In the season's last week no `O` is named:** the engine reads an `O` as out for the rest of
  this week and there is no later week, so its plan brings him back inside no horizon and charges
  nobody; a held player told back in that week comes back to the rule before, and the keep rule
  and the threshold do not reach that morning (the final's week, where the calendar ends with
  the bracket). (The week's pass of `sends_of` names there only a held player the engine reads
  as back inside the week: a `GTD` in an `IL+` slot, a day-one status, since a replay hears
  every absence as `O`.)
- **Read a result at two levels of the told return's spread.** The knob weighs a return date the
  seat was only told: the world draws it around the true one (`world.NEWS_SD_DAYS`, `replay
  --news-sd`). A result on this knob is to be read at two levels of that spread, and one that
  holds at one level only is said as that level's.
- **The count.** In a run where an arm names a threshold (and in no other), every seat's counts
  carry `returning_dropped`: the players who left its roster (a move's drop, a churn's held
  drop, a drop a returning held player forced) whom the engine read as returning on the seat's
  problem the day before. A claim's drop is off the seat's problem while the claim is open (the
  problem is the roster the claim will leave), so he is counted as he was read the day the
  claim was placed, however many mornings it waits. A seat that builds no problem (a market or
  a static rival) has none.

Two limits, each plainly. **The day's choice of an activation's drop** (`moves.choose_activation`,
#360) is still not made: live chooses it for a player whose status has already cleared, by the
queue's own score, and no problem a simulated seat decides on holds such a player (the morning
has brought every one back before the seat decides); the season guard's figure for it lives in
the live route, not in the engine's library. So the simulated seat's plan and its morning agree
on the engine's fallback (the least valuable of those the keep rule and the threshold leave),
where live would choose among them. And **a league with held slots may play another season at
every threshold, None included** (Rule 1's exception in this PR): its mornings now follow the
seat's plan, so wherever the keep rule moves the drop a held record of before PR G is not this
one's at None; a comparison across thresholds then changes one thing only. A league without
held slots at None is the one before, key for key, but for one word of the record: the reads
table's row for `stash_threshold` ("What each knob reads"), which every record carries and which
now says who reads the knob, at None too. No figure moves.

**No add lands in a held slot** (`policy.land`). An arm that executes its streaming plan beside
its set queues two plans together, and a plan step due can drop the player the set's held-slot
move takes to a held slot that same morning. The step is then gone, as a claim whose drop is no
longer an active player fails. Before this PR the step's add took the slot its drop sat in, a
healthy player in a held slot, which the audit finds (`held_kind`). The landing's line was
main's, and main meets it with no threshold named (a made-up season of such an arm breaks the
audit there); a threshold makes the night more frequent, since the players it keeps are moved
to a held slot where the search at None drops them, so it is fixed here (found by PR E's refit
review and the lead's sweep of this PR). Rule 1 so has a second exception, in a league with
held slots only: a season the audit refused before plays now, and an arm that executes its plan
may differ from main on such a morning, at any threshold, None included.

**The season guard and the week's stake** (the guard PR; `policy.allowed_of`,
`policy.season_figure_of`, `sim/stake.py`). Two fields of an arm, both about how a seat trades
the weeks near at hand against the rest of the season. Live runs the hard block and reads no
stake. Both are here to be measured, and a result here changes nothing live without the user.

- **`guard`**: `block` (the default) or `off`. Under `block` every search of the arm's tier is
  handed the engine's season guard (`moves.season_guard`: a set whose rest of the season is below
  0 is not allowed), as live. Under `off` no search of the tier is handed an allowed set: the
  exact tier's recommended set (or its weighted search), its week set and its streaming plan, and
  the surrogate's search; and for an arm that executes `queue` (PR E) every call of its rule,
  the week's plans and the queue's choice among them too (`policy.draw_queue`). A set that loses
  on the rest of the season may then be queued, and what
  holds it back is the season term at the arm's `season_weight`, which may be 0. The week plan
  takes no season term, so under `off` the season guard no longer holds its steps back; the
  stream's own check (a step's path must be no worse on the weeks after, `stream.plan`) still
  does. The ranking tier and a static seat search under no guard: an arm that names `guard`
  there is refused by name.
- **`stake`**: a number from 0 to 1 (default 0). The season term on a day is

      season_weight × (this week's part + (1 − stake × L) × the rest)

  where `L`, between 0 and 1, is the week's stake for the seat (how much this week's result can
  move whether it makes the playoffs) and a move's `ROS_w` is split at the running week's last
  day: "this week's part" is its figure over the days from its landing to that day, "the rest"
  its figure over the days after, a bracket day counted `playoff_weight` times in both as
  before. At `stake` 0, and in a week whose `L` is 0, the term is the figure as it was, on the
  path it had, and nothing changes. At `stake` 1 a seat whose week decides its season (`L` 1)
  keeps the term on that week's games and weighs nothing after it. One place hands every reader
  of the term its figure (`policy.season_figure_of`, through `policy.seasoned`; the share
  `1 − stake × L` is `policy.later_share`): both tiers' searches, and gate 5's worth, which
  gate 5 measures at the defaults (the block, no stake). The season scale is measured without
  the term and does not change. An arm with `stake` above 0 and `season_weight` 0 is
  refused by name (there is nothing to scale); so is one in a league whose bracket is not read
  (the cut line and the bracket's weeks are not trusted), before any path. Both refusals are by
  the field, on any tier: an arm on the ranking tier, whose seat reads no stake, is refused the
  same.

`L` in a regular week is a working default: the ruling fixes the idea (the gap to the cut line
against the weeks left, and full in the playoffs), not the formula.

- The standings are the league's own (`league.standings` over `league.week_results`: its order,
  its format and its tiebreaks) over the regular weeks finished before the running week. The
  running week is not read. With no week finished every seat is level with the line.
- A team's measure, in weeks: its wins plus half its ties in a league that counts one win a
  matchup and in a points league; where every category counts, its category wins (a tie half)
  over the number of categories.
- The seat's lead is its measure less the cut line's team's: the best team outside the field when
  the seat is inside it, the last team inside when it is outside. A league with no cut line
  (every team in the field, or no field) has `L` 0 in every regular week.
- `δ` is the lead in units of one week's spread: the lead over the root of the variance of one
  team's one week at even odds. That variance is a quarter where a week is one result, and a
  quarter over the number of categories where every category counts. Two assumptions: every
  matchup is taken as even, and the categories as independent.
- With `n` regular weeks after this one,

      L = [Φ((δ + 1) / √(2n + 1)) − Φ((δ − 1) / √(2n + 1))] ÷ [Φ(1) − Φ(−1)]

  the chance that everything else (both teams' later weeks and the line's team's this week, each
  a draw of that spread) leaves the lead within one week's swing of zero, so that this week
  decides it, scaled so that a seat level with the line in the last regular week has `L` 1. It is
  small early, rises as the weeks run out for a seat near the line, and falls to nothing for a
  seat far from it, ahead or behind.

In the bracket's weeks `L` is 1 for a seat inside the field by the regular season's final
standings and 0 for a seat outside, and 0 as well for a top seed in the week of its bye: a week
that decides nothing for a seat has no stake. The bye is read from the final standings and the
league's own bracket rule (its `byes` top seeds sit out the bracket's first week;
`stake.has_bye`), never from a result of the bracket. Without it the split below would keep that
seat's term on the games of the week it sits out and take it off the rounds it will play. A field
of six over three weeks, the replay's default league, has two such seats a season; a field of
four or of eight has none, and there nothing changes. A working default, as the formula is. Who
has been knocked out inside the bracket is not read (a limit, below).

**What a stake moves, and its limit.** The set a seat queues is searched on `three`, the weeks
after the running one: no day of the running week is in that key, and a move lands the day after
it is decided (under the default lineup rule; in a same-day league a free agent's add lands the
day it is decided). Of a queued set's score the season term is then the only part that counts the
rest of the running week (`ROS_w` runs from the day the move lands to the season's end). So the
stake does not scale the term whole. A weight of `season_weight × (1 − stake × L)` on the whole
figure would take away, in the week that is decisive, the one term that counts that week; and in
the bracket's last week, where no week comes after and the key is empty, a seat inside the field
at `stake` 1 would decide no set. The figure is split at the running week's last day instead
(`policy.StakedFigure`), and a decisive week moves the term's weight from the later season to
the week itself:

- In the bracket's last week nothing comes after the week. A seat inside the field at `stake` 1
  (`L` 1) adds a player who plays the final as it does at `stake` 0, on either tier.
- In the last regular week, for a seat level with the line (`L` 1), a free agent who plays only
  the rest of that week is still added at `stake` 1: his games are this week's part.
- A player whose games are all after the running week has no season term at `stake` 1 in a week
  whose `L` is 1, and `1 − stake × L` of it otherwise.

The limit that stays, a limit of the default lineup rule: `L` is the stake of the week the day is
in, and a move lands the day after it is decided. (In a same-day league, **A league whose adds play
the same day**, a free agent's add decided on a week's last day plays that day, in the running
week, and this limit is a claim's alone.) A move decided on a week's last day lands in the next
week, so it has no part in
the running week and its whole figure is scaled by the ending week's `L`, not by the `L` of the
week it plays in (the exact tier decides every day; the default surrogate, on Mondays and
Thursdays, does not meet it). The same on any day for the games after the week: a move decided
in the last regular week counts the bracket's games at that week's `L`, whatever the seat's `L`
in the bracket will be. A claim that clears after the running week is scaled whole too, and a
player who is away counts from his return: one back after the running week has no part in it. An
exact arm's week plan takes no season term and reads no stake. An exact arm that executes
`weighted` searches on a key that holds the running week as well; its term is the same split
figure.

A second limit, in the bracket: who has been knocked out is not read. A seat that lost its round
still has `L` 1 in the weeks after, so at `stake` 1 its term stays on the games of weeks that
decide nothing for it. The round's pairs are on the state since PR bracket (`SimState.seeded`)
and the stake does not read them: a later PR could read who is alive.

The season guard reads no stake, and neither does a bid (PR F2: `bid.season` sizes a claim on
the move's season figure as it is, "The bid policy", item 1). The guard's figure is the
engine's own, the whole rest of the season,
at any `stake`. So under `block` a stake chooses among the sets the block allows and cannot take
a set that gains the decisive week and loses the season as a whole; under `off` it can. "A
decisive week wins over the rest of the season" is true of the term at any guard, and of a
decision only under `off`.

The split is a working default, as the formula of `L` is: the ruling fixes the idea (a decisive
week wins over the rest of the season). The three cases, the week's edge, the seat with a bye,
the player who counts from after the week and the block's reading are pinned by name in
`tests/sim/test_sim_guard.py`; the bye's rule and the bracket's limit in
`tests/sim/test_sim_stake.py`.

`Φ` is from `math.erf`, and `L` is rounded to twelve decimals before anything reads it, so two
machines decide alike. The runner computes it once a week for each seat that reads or counts one,
from the weeks finished before that week (`SimState.stakes`). It is a pure function of those
weeks' totals, the league and the team, so the seat knows nothing a manager could not, and the
no-peek check holds with a stake. It reads the standings and no forecaster: a split seat's `L` is
the figure any seat in its place would have.

Both fields are the arm's own seat's. A rival stays on the block and reads no stake, a mirror
rival too: it runs the surrogate on the arm's knobs (less the stash threshold, PR G) and four
fields, at the `season_weight` as the knob. In a run where an arm names `guard` the counts gain
`sets_past_guard`, and where one names `stake`, `stake_mean` and `stake_weeks_above_half` ("The
counts"). With neither named every decision, count and payload key is as before, with one
exception: the scale's `paths_with_ratio` (above), which every run that has a scale now writes.

With a stash threshold (PR G, above). The threshold is part of a set's feasibility
(`moves.stash_ok`), not of the season guard: under `off`, where no search is handed an allowed
set, the engine still refuses a set that drops a returning player the threshold keeps. The names
a seat makes for the morning a held player comes back (`policy.sends_of`) are made on the seat's
problem, which neither field touches, with the decided set made. They read no season term: a
stake reaches them only through the set it decides, and the names of a set decided past the
guard are made as any other's. Where the plan charges that set's own add, the morning falls back
to the least valuable active player, under either guard (limits, item 7). A run whose arms name
a threshold and these fields counts `returning_dropped`, then `sets_past_guard`, then the
stake's two. PR G's made-up days and one season on each tier hold this
(`tests/sim/test_sim_guard.py`, its last section).

**What each knob reads.** `policy.reads(arm, shape)` says for each knob `read` (a different value
can change what the seat queues in a league of that shape) or why not; a change that only alters
what is recorded, such as a plan drawn and not executed, is not read. The shape is the league's
scoring, whether it has held slots, whether its bracket is read and whether the run names the two
sources' stand-ins (below). A rival that mirrors the arm reads what the surrogate reads, but
believes by the run's forecaster: `system` and `blend` are read by the arm's own seat only. As
built:

| knob or field | read by | otherwise, and the PR that makes it read |
|---|---|---|
| `protection_floor` | any seat that moves (exact, surrogate, ranking) | a static seat makes no move |
| `daily_cap` | exact, surrogate | the ranking tier queues one move a day, under any cap |
| `horizon_weight` | exact executing `weighted` | any other arm |
| `plan_floor_cats` | exact drawing and executing the week plan, or executing `queue` (the gate a week plan clears, PR E), in a categories league that counts every category; in such a FAAB run any exact or surrogate seat and a mirror rival (the typical gain on the three weeks until ten moves, PR Fb), unless the arm's `bid` gives the three weeks no weight (PR F2; an arm that executes `queue` still reads the floor as its gate) | any other arm or league; in a one-win league nobody: the engine's plan floor is its own there (the format PR) |
| `plan_floor_points` | the same, points | any other arm or league |
| `season_weight` | exact, surrogate: with a `stake` the term counts a game after the running week `1 − stake × L` times, and the figure as it was at `stake` 0; under `queue` on the three weeks' set only, not in the plans' gate and not in the season guard, which never reads it (the payload's `notes`) | the ranking tier holds no odds |
| `playoff_weight` | `season_weight` above 0 on exact or surrogate, bracket read; in a FAAB run also a seat that bids on an arm whose `bid` weighs the season (`bid.season` above 0), bracket read (PR F2) | no term and no such `bid`, or no bracket |
| `three_weight` | exact executing `queue` (PR E): the weight of the three weeks in the queue's score, 0 in a week of the bracket | any other arm: nothing else weighs a week plan against a set |
| `later_weeks`, `rate_cv`, `miss_rate` | exact, surrogate, a mirror rival: every team's week and the seat's own in the search (PR take-in) | the ranking tier holds no odds and a static seat makes no move |
| `rate_shrink` | every seat: the near horizons on the weighing tiers, and on any tier the seat's lineup (PR take-in) | |
| `rate_shrink_games` | the same, while `rate_shrink` is above 0 | at `rate_shrink` 0 nothing is blended |
| `system` | the arm's own seat, on a replay that names the two sources' stand-ins | a run without stand-ins |
| `blend` | the same, when the arm's `system` is `blend` | no stand-ins, or another system |
| `faab_sizing` | in a FAAB run (PR Fb), a seat that bids by the live rule: exact, surrogate, a mirror rival | no budget in the world (no waivers, or waivers by priority); the ranking tier holds no gain in the engine's units and bids $0 |
| `bid` (the arm's block, PR F2) | in a FAAB run, a seat that bids: exact, surrogate, a mirror rival | no budget in the world (no waivers, or waivers by priority); the ranking tier bids $0 whatever it says |
| `stash_threshold` | the arm's own seat on exact or surrogate, with or without a held slot (PR G) | the ranking tier's one swap is not held to it; a mirror rival keeps None; a static seat makes no move |
| `pool`, `min_gain`, `weeks_ahead` | exact, surrogate | the ranking tier |
| `surrogate_days` | surrogate, or a mirror rival | the exact tier decides every day |
| `guard` (the arm's own seat) | exact, surrogate | the ranking tier searches no set and a static seat makes no move: naming it there is refused |
| `stake` (the arm's own seat) | `season_weight` above 0 on exact or surrogate, bracket read | no season weight to scale (refused when above 0), no bracket read (refused when above 0), or the ranking tier |
| `guard_pool` | exact, while the arm's guard blocks (PR pool) | under the arm's guard `off` there is no guard to make a list, so the pool is the head alone, as at 0; the surrogate ranks its pool by value times games and has no single swap to ask the guard about; the ranking tier searches no set; never through a mirror, which is the surrogate |

`rival_claim_rate` (the autopilot settings file's assumed chance that a team ahead claims a player)
gets no knob and no reader: live it only labels a claim's odds in the moves answer
(`moves.priority_claim`), and no decision reads it.

Every replay payload carries the table, one per arm (`reads`; the row of `guard_pool` only for
an arm that sets it above 0, as with its `fields`): no league shape moves what a seat
reads, and the league rules (the scoring, the held slots and the waivers, "The league shapes") are
the run's, one set for every path. In a points run (`--scoring points`) `plan_floor_points` is read where
`plan_floor_cats` was, and `plan_floor_cats` is not, with the reason. In a one-win league (the
default since the format PR) nobody reads `plan_floor_cats`: the engine's floor there is its own
constant (`stream.PLAN_FLOOR_ODDS`), ahead of the knob; a seat that would read it under
`--h2h each_category` says so, and every other reason is the same in both formats. A pair that
differs only on `plan_floor_cats` is refused in a one-win run and runs under `each_category` on
an arm that executes the plan or executes `queue`. For an arm that executes `queue` the table
carries one block more beside `knobs` and `fields`, `notes` (`policy.read_notes`): where the
season term stands in the queue's rule (and, for an arm whose guard is `off`, that the season
guard refuses no set and no plan); an arm that does not has no such key. The shape's label leaves the format out: one format a run, named in
`league.rules.h2h`. A replay refuses two arms
that differ only in knobs and fields that neither reads in the run: they are the same seat, and
the message names each such knob, why it is not read and what would read it (a pair that
differs only on `plan_floor_points` is refused in a categories run and runs in a points run on
an arm that executes the plan; a pair that differs only on `faab_sizing` is refused without
`--waivers faab` and runs with it, PR Fb; so is a pair that differs only on `bid`, compared as
the policy in force, PR F2). Two arms alike in everything are a check that the difference is
zero and run; an arm that names an empty `bid` and one that names none are alike. The guard and
the stake are judged the same way, by their values in force
(`policy.season_reads`): a pair that differs only on a stake neither arm reads (two arms on the
ranking tier) is refused, and an arm that names `guard: block` and `stake: 0` is the seat of one
that names neither, so that pair runs as the same arm twice does. Two `bid`
blocks apart only on a pace at `k` 0 (or one such block against none) are the same seat in a
FAAB run too, refused by name: such a pace follows no path, whatever its `shape` and `reserve`.
In a FAAB run a pair apart only on its league's plan floor is refused when both arms' `bid`
gives the three weeks no weight and neither executes a week plan: a seat that bids reads the
floor only as its typical gain on the three weeks ("The bid policy", who reads it).

The `bid` block's row (`policy.bid_reads`) is in the payload's table for an arm that names one,
beside its knobs' and its fields'.

## The queue's rule (`sim/policy.py`, PR E)

**What live runs.** The live queue does not simply take the three weeks' recommended set. It also
builds the week's plans (`season/plans.py`: dated sequences of moves inside this week, drawn from
the week's best single swaps, the streaming plan's chains and the three weeks' set's moves, each
valid for the league's caps and admitted by the season guard) and takes the plan with the highest
score when it beats the three weeks' set by the plan floor. The score is the week's gain plus
`three_weight` times the three weeks' gain; in a playoff week it is the matchup's odds, and the
three weeks do not count. An arm's `executes` names which of three things its exact tier does:

| `executes` | the seat queues | it reads |
|---|---|---|
| `three` (the default) | the recommended set on the three weeks' horizon; with `execute_plan`, the streaming plan's due steps beside it | `with_plan`, `execute_plan`, and the plan floor when it executes the plan |
| `weighted` | the strategy route's weighted set; with `execute_plan`, the streaming plan's due steps beside it, as under `three` | `horizon_weight`; `with_plan`, `execute_plan`, and the plan floor when it executes the plan |
| `queue` | the live queue's rule: the week plan that leads, else the three weeks' set | `three_weight`, the plan floor |

`queue` is the exact tier's: on another tier it is refused by name, and so is `with_plan` or
`execute_plan` named beside it, whatever its value (the rule draws and executes its own plan).
`three` stays the default of an arm file.

**No rival takes `queue`.** A queue arm's rivals are what they were: static, the market, or its
mirror, the surrogate on its knobs, which is handed nothing an arm executes. The reason is the
runner's shared solve: two variants of a run share a decision when the seat and the state's key
agree, and the key holds no week totals. A rival is the same seat in both arms' seasons; one
that read the week, as the queue's rule does (the week's totals so far are in its problem),
would share a decision between two seasons whose totals differ. An arm's own seat is never
shared between two arms (its name is in the seat), and in a room every seat is an arm's, in one
season. Since PR F2 a strategy that says it reads the week is keyed on its view of it (**The
decision's key**), which is what such a rival would need; none is built.

**The rule** (`policy.queue_rule`, `draw_queue`), each day:

1. the three weeks' set as `three` finds it that day: the season term on it, the arm's guard;
2. the week's set (the recommended set on the week's horizon, over the arm's `pool` of
   candidates by single swap), the week's single swaps, and the streaming plan against the
   week's set without the three-week guard, as the live route builds them
   (`api/season_moves.py`, read as the reference and never imported);
3. the weight: the arm's `three_weight`, and 0 in a week of the bracket (`policy.queue_weight`,
   `in_bracket`), where the gate is the matchup's odds against the round's opponent (**A
   bracket week**, PR bracket; with no opponent, on a bye or out of the bracket, no plan leads);
4. the engine's own calls, through the door (`sim/engine.py`, `pl`): `plans.held_out`,
   `plans.every_plan` and `plans.for_queue`, which also takes out of the leading plan each step
   that gives it nothing (`plans.trimmed`). Nothing of the plans, the gate or the floor is
   written again in the simulator;
5. the seat queues the chosen plan's steps when there is one, else the three weeks' set.

**A plan's steps land on their days.** The seat decides again every day, as the live queue is
rebuilt on every run. On a day a plan leads (`Decision.plan_leads`) the executor queues the steps
due (dated tomorrow, or in a waiver league by the add's clear date) and nothing of the set; a
step dated later waits, the state carries no plan, and the next day's queue is made of the next
day's own decision. The caps are the executor's, as for any move.

**Who leaves when a held player comes back.** The seat names him (PR G, **The stash threshold
and the morning a held player comes back**), with what it queues that night made. On a day a
plan leads that is the plan's steps due and nothing of the set, which is not queued; on a day
none leads, the set's moves. An arm that executes its streaming plan beside its set
(`execute_plan` under `three` or `weighted`) names with the set's moves and the plan's steps due
made. It is one rule for both, written once where the queue is gathered: `policy.gathered` is
the list the executor queues from, by `policy.due_by`'s reading of the day a step is due, and
`policy.named` makes the names with that list by the engine's own charge (`moves.comebacks`; no
rule of the engine is written again). A decision carries the names for an arm that queues its
plan's steps and for one that does not, and the executor keeps the ones that match what it
queues. The set and a streaming plan beside it are two plans queued together, the plan drawn
against the week's set, so the list cannot always land whole: a step due can take the add or the
drop of a move of the three weeks' set. The executor queues one move an add and skips such a
step; of two moves of one drop the second to land finds its drop gone, its add never arrives,
and a later step that drops that add finds nobody (left out too since PR F2). The names are made with
the part of the list that can land together, each add and each drop taken once by the first move
that takes it (`policy.distinct`, held to the executor's own queue and landing by a test, list
by list); the queue itself is what it was. So a named player is never the drop of a move queued
for the same morning: a step that can land beside the set lands on the roster it was planned on,
where PR G's names, made with the set alone, could send a queued step's own drop. A third way
the two plans meet is settled at the landing, not here: a step due whose drop the set's
held-slot move took to a held slot that morning is gone (**No add lands in a held slot**,
above, on main since PR G). One case
stays a limit (limits, item 7): when the engine's plan, with the queue made, charges a queued
move's own add, he has not arrived when the held player returns (the adds land after the
returns), so the morning falls to the rule before, the least valuable active player. No rule of
the seat's own is written for it. Rule 1 keeps PR G's exception and no other: a seat that holds
no player names nobody and its decision is the one before, so a league without held slots plays
as before; in a league with held slots an arm that executes its streaming plan may play another
season than before this PR, on the mornings a plan step due meets a return.

**The floor** is the engine's (`plans.gate_floor`): the knob of the league's kind
(`plan_floor_cats` where every category counts, `plan_floor_points` in a points league), in a
one-win league the engine's own floor in the matchup's odds, and in a playoff week its playoff
floor.

**The season term's place.** The library's functions do not take the season wrapper:
`policy.Seasoned` holds no matchup odds, which a playoff week's gate asks for, and
`plans.held_out` builds the engine's plain evaluators itself. So the gate is the library's own
score, and at a `season_weight` above 0 the term reaches the choice in one place only: the
three weeks' set (step 1). The week's set, the swaps, the streaming plan, every plan's value and
the gate that weighs a plan against the set are the engine's, without the term. The season guard
does not read the term either (**The knobs, the fields and the season term**): it admits or
refuses every set and every plan on the engine's own season figure, the same at any weight. A
set the term chose can therefore be worth little on the engine's score, and a plan then passes
it; the guard holds every plan all the same. That is under the arm's `guard: block`, the default.
Under `off` (**The season guard and the week's stake**) the rule hands the engine no allowed
set at all: the three weeks' set, the week's set, the streaming plan, the plans and the queue's
choice are searched without the season guard, and the count of sets decided past the guard asks
about the three weeks' set only, never about a leading plan's steps. The reads table says so beside `season_weight` for
an arm that executes `queue`, and the count of the days the queue took a plan (below) is where a
run shows it. At `season_weight` 0 the rule is the library's choice on the plain set.

**The bids.** In a FAAB league a step of the plan the queue took bids on its score, the week
increment plus the queue's weight times its three weeks' increment (`plans.step_score`,
`policy.step_bids`), as the live queue bids it; in a week of the bracket on the week increment
alone. The fortnight's typical gain keeps the day's recommended moves, the three weeks' set's,
as live keeps it on a day a plan leads. A streaming plan beside a set (`execute_plan` under
`three` or `weighted`) bids on its week increment, as before.

**The counts.** In a run where an arm names `queue`, every seat's row carries `plan_days` and
`plan_steps` (**The audit and the counts**).

**The cost.** The rule counts three solves a decision day (`solves`): the three weeks' set; the
week's set with its streaming plan, counted as one as under `three`; and the plans' search, in
which the engine builds and values every plan and weighs them against the set. A path under
`queue` costs more than one under `three`. No constant holds that cost. A run times one task of
its own arms before it estimates (`replay` one task, the slowest by its league; `screen` one
task of each pair), so the estimate of a run with a `queue` arm is measured on a `queue` task.

What the rule does not mirror, each plainly:

1. **The season term is not in the gate** (above).
2. **The pool**, by default only. At `guard_pool` 0, the default, the sets are searched over the
   arm's `pool` of candidates by single swap, cut before the season guard, where live takes a
   union with the adds the guard admits (#424). Since PR pool an arm with `guard_pool` above 0,
   while its guard blocks, searches each of the two sets among a union of its own, as live
   does: the three weeks' set among `pool.pool_for` on the single swaps the arm ranks, the
   week's set among it on the week's single swaps ("The pool the exact tier searches", above).
   The sizes are the arm's own (live passes thirty for each); under the guard `off` the field is
   not read.
3. **The season tie-break** live hands its recommended sets is not passed, as for `three`.
4. **The activation's choice.** Live chooses whom a cleared player's activation drops on the
   queue's own score (`moves.choose_activation`); the simulator's executor has its return rule
   (the player the seat named with its queue made, above, else the least valuable) and plays
   no such choice, on any tier.
5. **A step that waits.** Live holds a step that does not stand without an earlier step not yet
   queued (`plans.waits_on`). The simulator queues every due step in the plan's order under its
   caps; a step whose drop is not there the morning it lands is gone, and counted.
6. **The budget.** Live builds the week plans on the guarded streaming plan when its solve
   budget has run out; the simulator has no budget and always solves the unguarded one.

## Planning ahead when the adds are spent (`sim/policy.py`, PR plan-ahead)

**What live does** (#526, the user's ruling of 2026-12-09; `api/season_moves.py`, read as the
reference and never imported). In the private league only, when the matchup still has days but
its adds are spent, the moves are planned from the next matchup's first day
(`season_moves.plan_ahead_of`, `build(plan_ahead=True)` from `Seasons._built`): each candidate's
effective day is the later of its own and that day; this matchup's limit stays at zero and the
next one's adds count in full; there is no streaming plan and no week plan, so the checks take
the three weeks' set. The page, the landing row and the push label the list "for <date>, when the
adds reset". With one add left, and in a public league, nothing changes. Live never plans ahead
in a public league; the simulator lets a public run name it too, as every rule crosses.

**The arm's key.** An arm's spec may name `plan_ahead` (true or false, false by default): the
seat's own, as live's rule is the user's team's, so a mirror rival never plans ahead. The exact
and the surrogate tiers read it; it is refused by name on the ranking tier, which decides nothing
on a day its week's adds are spent (it stops on this week's zero), and on a static seat. An arm
that names it false is the arm that names nothing: the same seat and the same record. Two arms
apart in it are not one seat (`run.same_seat`), and the key is part of the seat
(`opponents.Seat.plan_ahead`), so of the runner's decision key. The payload's `fields` carry
`plan_ahead: true` for an arm that plans ahead and nothing for one that does not. A private-ruleset
run that mirrors live names it in its arms (the lead's decision, a working default, not a ruling:
an arm's key rather than a run's flag, so that one pair can compare the flag on and off).

**The day** (`policy.reset_of`, live's `plan_ahead_of`): this week's adds are read and none is
left, and a next week is in the seat's spans. Live's day is the next matchup's first day, the day
a move is made on. A move's day here is the day it lands, one after it is made unless a free
agent's add plays the day it is made (PR today), and the add windows are shifted by the same
lag. So the day is the next week's add window's first: its Monday in a same-day league, its
Tuesday otherwise, a move made on its Monday. A day is simulated whole, so live's #209 (a
Sunday read once its games began, a week with no days left) has no twin: a Sunday still has its
games, and with its adds spent the seat plans from the next week as on any other day. With one
add left, in the season's last week, with one week in the spans (`weeks_ahead` 1) or in a league
with no limit, the problem is as before. The flag acts only for a seat that can spend its week's
adds: a surrogate that decides on its days alone (`surrogate_days`) under a daily cap whose
product with those days falls short of the league's adds never reaches the limit, so the flag
never fires for it, and its season is the one without the flag. Live decides every day.

**The problem** (`policy.problem_of`, `plan_ahead`): every candidate's effective day is the
later of his own and that day (a player on waivers who clears after it keeps his clear date);
the limits are as without the flag, this week's zero and the next week's in full. The problem's
`reset` is the day whatever the flag (the counts read it on the arm without it), and `ahead` says
the seat plans from it.

**The tiers.** The exact tier draws no streaming plan (one solve where it drew two), and the
queue's rule draws no week plan: its decision is the three weeks' set, one solve, with that
set's union pool, as live's checks take it. The weighted set is searched on the same problem.
The surrogate's pool still ranks its candidates by value times games this week, the days of the
week left from the day a move would first play, which live has no twin of; its set is then
dated from the reset like any other. The ranking tier is as before. A decision carries the
problem's `reset` and `ahead` (`Decision.reset`, `ahead`).

**The executor holds the whole decision to that day** (the lead's decision, a working default,
not a ruling). Live's private league is never queued: its list is the user's to act on, labelled
for the day the adds reset, and on that day live's route plans from the new adds and lists
again. So on a day the seat plans ahead nothing is queued (`policy.held_ahead`): no free
agent's add, no held-slot move and no claim, a claim that would clear in the next week included,
which main places that day, charged to the next week. Each move of the set is left out as
`for the reset day` (`policy.FOR_RESET`, which a trace shows). The seat decides again every
day; on the reset day its week's adds are new, it plans as on any other day, and that day's
decision is what lands. What the held day keeps: the fortnight's record of the recommended
moves' gains, as on any day (live's typical gain reads the day's recommended set, planned ahead
or not); the names of who leaves when a held player comes back, made with nothing queued
(`policy.decide`, `named`), since nothing is; and, in a waiver league, the claims the queue
would have placed, counted (`ahead_claims_held`).

**Days lost by a held claim: none, but one case.** A claim main places on a spent day is charged
to the next week, so its player clears in it. If he clears after the reset day and is still the
seat's pick that day, the claim placed then is decided on the same morning as main's: no day is
lost. In a same-day league a claim that would clear on the reset morning itself is the next
week's, and main places it on the spent Sunday; held, he clears that morning with no claim of the
seat's and is on the wire, so the seat's add of him that day is a free agent's and plays that
day, as the won claim would have, unless a rival's claim took him that morning. Under the
default rule such a claim is the ending week's and main refuses it too. Tests hold both
(`tests/sim/test_sim_plan_ahead.py`).

**The counts** (**The audit and the counts**): `ahead_spent_days`, `ahead_days`,
`ahead_claims_placed` and `ahead_claims_held`, on the arms' seats in a run where an arm plans
ahead. **The trace** keeps the day planned from as the decision's `ahead`, on such a day only,
and the lab says "the week's adds spent: planned for <date>, held to that day".

What still differs from live, each plainly:

1. **The user may act on the planned list itself.** Live hands the user the list for the reset
   day; the simulator's seat decides again on that day and lands that day's decision, which
   live's route lists that day too. A user who acts on the earlier list instead is not played.
2. **The user may place a claim early.** A claim in the list whose player clears in the next week
   could be placed before the reset day; the simulator holds it (and counts it).
3. **No time of day, and no value in preparing.** A day is simulated whole (no #209 state), and
   the seat gains nothing from seeing the next week's list early: knowing the list ahead is
   live's purpose, and the simulator has no manager who prepares.
4. **The surrogate's pool** ranks on this week's games (above); live has no surrogate.

**Versions.** `replay_version` 26: an arm that names no `plan_ahead` plays version 25's season,
outcome for outcome. A screen's or a tune's base arm that names it carries it to every arm it
plays (the arms are made from its spec), and their own versions do not step.

## The gates of live's queue (`sim/policy.py`, PR gates 1)

**What live does** (`season/autopilot.queue_of`, read as the reference; the simulator takes its
names through `sim/engine.py` alone). Live's queue judges a day's set before it is placed, and
three of its gates were played by no seat here:

- **The floor** (#171): a move of the set whose own gain on the three weeks (its leave-one-out
  gain: the set's value less the set without it) is below the league's floor is left out
  (`BELOW_FLOOR`), before the day's cap. A week plan's steps are not judged; the plan is gated as
  a whole. The public queue's floor is the knob (`plan_floor_cats`, `plan_floor_points`),
  raised by the scored floor from twenty scored moves on; the private list's is the engine's own
  in the matchup's odds (`stream.PLAN_FLOOR_ODDS`).
- **The private list's open cap** (#494): the private list is checked with the day's cap open
  (`autopilot.UNCAPPED`), where a public league's queue takes the user's cap or the knob's. The
  knob is bounded by the engine, so no arm could play the private list as live checks it.
- **Fills first** (#515; the public leagues, the private league's knobs set it off): the set's
  fills (an add with no drop) go ahead of its swaps, take no place under the day's cap and pass
  the floor on any gain above zero (`ZERO`); a swap's claim bids `fills.SWAP_BID` unless its add
  is flagged; the reserve holds adds for fills; and the engine's plans count a fill outside the
  day's cap (`plans.counts_free`, `stream._room`).

**The arm's keys.** An arm's spec may name `floor_gate`, `open_cap` and `fills_first`, each true
or false, false by default: the seat's own, as live's rules are the user's team's, so a mirror
rival plays none. The exact and the surrogate tiers read them; each is refused by name on the
ranking tier (it holds no gain in the engine's units, queues one move a day under any cap, and
makes one swap a day and no fill) and on a static seat, which never moves. An arm that names
one false is the arm that names nothing: the same seat and the same record. The keys are part of
the seat (`opponents.Seat`), so of the runner's decision key, and two arms apart in one are two
seats. The payload's `fields` carry each key an arm plays, `true`, and nothing for one it does
not, and a run says before any path which arm plays which gate (`cli.gate_lines`). Live plays
the floor in both rulesets, the open cap in the private league alone and fills first in the
public leagues alone; a run of either ruleset may name any of the three, as every rule crosses.

**The floor gate** (`policy.gated`, `policy.queue`). Each decision of the seat carries the
league's floor, `stream.floor_of` of its problem (in a one-win league the engine's own figure in
the matchup's odds, whatever the knob; else the arm's `plan_floor_cats` or `plan_floor_points`),
and each move's own gain on the three weeks on a plain evaluator of the problem (`policy.gains_of`,
the gains a FAAB seat bids on). The executor leaves out a move of the set whose gain is below the
floor, judged by live's own `autopilot.Floor`, and does so before the day's cap, as live gives
its reasons in that order: a move below the floor takes no place under the cap. A week plan that
leads under the queue's rule, and a streaming plan's steps an arm executes beside the set, are
not judged. In a one-win league the gate reads no knob; in a league that counts every category,
or one that scores points, it reads the plan floor, and two arms apart in it alone are then two
seats (`run.same_seat`). Live's public queue takes the knob whatever its league counts, and its
private list the engine's figure: in the runs of each ruleset (the public leagues counting every
category, the private league one win) the two agree; a run in the other format plays its
format's figure.

**The open cap** (the runner). A seat whose arm opens the cap is queued at `policy.OPEN_CAP`
(live's `autopilot.UNCAPPED`) in place of its knob's `daily_cap`. The exact tier's plans still
read the problem's day's cap for their room (a streaming plan's, and the queue's rule's), so an
exact arm that executes a plan still reads `daily_cap`, and so does a mirror rival, which plays
the arm's knobs without its gates. Nothing else reads it: two arms that open the cap, execute no
plan and play no mirror rivals, apart in it alone, are one seat. The cap binds where a day's set is larger
than the knob's cap, as on the reset day of a seat that planned ahead.

**Fills first** (`policy.problem_of`, `policy.queue`). The seat's problem takes `fills_first`, so
the exact tier's plans count a fill outside the day's cap, as live's do. The executor puts the
set's fills ahead of its swaps, each group in the search's order, and queues a fill whatever the
day's cap; a fill still counts toward the week's adds. Under the floor gate a fill is queued on
any gain above zero and left out with none (`ZERO`). A swap's claim bids `fills.SWAP_BID`, its
value unchanged; a fill's claim bids as before. No breakout flag is modelled, so no swap is
exempt. The reserve's hold for fills is not played (the reserve is open with the user).

**With every key off** the executor's order, cap and bids are as before: the day's cap, which
ended the queue's loop, now leaves out each move past it, and says the same of each.

**The counts** (**The audit and the counts**): for each gate an arm of the run plays, its group,
on the arms' seats on the exact or the surrogate tier, the arm without the gate too:
`floor_refused` and `floor_zero`; `cap_days` and `cap_moves`; `fills_queued`,
`fills_past_floor` and `fills_past_cap`.

What still differs from live, each plainly (and the list at the top, "What of the live route a
seat here plays"):

1. **The scored floor.** A simulated season keeps no scorecard, so the public floor is never
   raised by it.
2. **The order.** Live sorts the set's moves by their own gain on the three weeks, the fills
   first under that rule; a seat queues them in its search's order. The order decides which
   moves the day's cap or the week's adds leave out.
3. **No flags.** A flagged swap's claim is never exempt from the swap's bid.
4. **The reserve's side of fills first**, with the reserve itself.
5. **The format's floor** in a run whose format is not its ruleset's (above).

**Versions.** `replay_version` 27: an arm that names no gate plays version 26's season, outcome
for outcome. Its mark (kind `engine`) takes in #171, #494 and #515. A screen's or a tune's base
arm that names one carries it to every arm it plays (the arms are made from its spec), and their
own versions do not step.

## The other seats (`sim/opponents.py`)

The ladder from the design note. **Static** makes no move. **Market** moves on a day with the
setup's rate (a replay records none, so a market rival names its `rate`) and takes the pool's best
by the market's view for its weakest by the same view, within the caps; on a replay the view is the
run's forecaster's draft-day ranking, or under a table of average draft positions the table's
(PR D4a). **Mirror** runs the surrogate on the shared beliefs. **Seat**
is a named arm in another seat: the equal room's opponent.

A market rival's block reads two more keys (PR Fd, `opponents.of`), each off by default and each
working in every kind of league (no waivers, by priority, FAAB, either waiver rule):

- **`view`**: `draft` (the default: the view above, all season) or `season`. Under `season` its
  view on a day is each player's per-game value on the run's forecaster's beliefs that morning
  (`wk.per_game_values`, the figure the runner values the day by and lands forced drops on,
  computed once a morning for every rival): a rival still believes the run's forecaster, whatever
  the arm believes. It picks no player whose status that morning is one a seat never starts
  (`O`, `INJ`, `OFS`, `SUSP`, `NA`, as `policy.starters_of` leaves out), its drop is its weakest
  by the same view, and a table of draft positions plays no part after the draft.
- **`among`**: a whole number, 1 or more (default 1: the best it may add). With K above 1 it
  keeps, of the best K it may add by its view, those worth more than its weakest it may drop,
  and takes one of them, each as likely; none left, no move. The one number it draws is from its
  day's generator, after the rate's draw and before the bid's noise, and is drawn whenever a
  candidate is left, even a single one (a working default), so what it draws never depends on
  how many are left; with 1 none is drawn. With one view and no spread every rival that moves on
  a day claims the same player: `among` is how often two claims meet.

A third key (PR rivals, `opponents.hold_of`), off by default and working in every kind of league:

- **`held`**: `true` or `false` (the default: today's rival, which never holds a player). With
  `true` the rival uses the league's held slots. On a day it draws a move, before any swap, it
  looks for an active player of its heard out whom an open held slot takes on that morning's
  status and who is told back a week or more later (`SHORT_ABSENCE_DAYS`, the engine's line for an
  absence worth more than the best add on the bench), or not told back. Of several, the one told
  back latest goes, then the lower id. Its decision is then that held-slot move with an add and no
  drop: its pick by its view, the best or one of its best `among` by the same draw, with no test
  against its weakest, since the spot is empty. A slot is open when the league has more of it
  than the team's held players in it, its held moves queued for tomorrow and those its open
  claims carry, so a slot is never promised twice.
  - The executor makes the held move with the add as it makes a seat's: a free agent's add the
    next morning, a claim's only if it is won. A lost claim leaves the player active, to be tried
    again on a later move day. A held move whose slot no longer takes him is refused and counted.
  - The morning he is back over the spots, the rule for a seat that names none sends away the
    least valuable active player by that day's per-game values, him included ("The held slots").
  - A rival that uses held slots reads statuses under either view, so its pool leaves out players
    heard out, as under `season`. With no such player it decides as without the key, draw for
    draw.
  - **In a FAAB league the held add bids on its gain as the swap it stands for**: its value less
    the weakest of the rest of its roster, at least 0. So on the book it ranks low among the
    rivals' moves, a cheap claim for a player who fills a spot. This is a working default, not a
    fact: a held add's own gain, its whole value, would rank it above every swap.

A value out of those, or any of the three keys on a kind other than `market`, is refused by name.
The rate and `among` are set by hand against the price book ("The rivals' book"); no figure of it
is a default.

## The runner (`sim/run.py`)

One **world** a path, a replay of a recorded season: the recorded lines are the truth of every game
(no game noise, no hazard: the logs happened), a player's game days are his team's, a game day
without a line is an absence, and the world says what the policy has heard of each absence (an `O`
with the told return date, `lag` days after it began; a status read on day one stands until its
return). Every draw comes from `(seed, path, player, game, stream)` and never from an arm, so a
roster change in one arm reshuffles nothing: common random numbers. What its seats believe is below
(**The replay**): the causal belief, read every day from the games already played, one for each
forecaster a seat names. `simulate` can hand a caller a **day record** for each variant and day,
taken after the lineup is set and before the day's lines are scored: the beliefs, the statuses and
return dates heard, the moves that landed, each seat's decision, the queue, every team's starters
and the state. With a caller to hand them to, each seat's queue is also asked why it left out
any move it gathered (`policy.queue`'s `why`, `policy.UNQUEUED`: the day's cap, the week's adds,
an add not on the wire or gathered twice, the floor and a fill's zero under the gates of live's
queue (`BELOW_FLOOR`, `ZERO`, PR gates 1), and in a waiver league `READD`, `DROP_CLAIMED`,
`ALREADY_CLAIMED` and `NO_ADDS`), and the day record carries it (`unqueued`, PR trace). Without a
caller nothing is asked, unless the run counts a gate of live's queue (PR gates 1: the count
reads what each gate left out); either way the seasons are the same. `paired` and `paired_apart`
can also hand a caller the two seasons' results before the pair's result is made of them
(`on_end`); a result carries every week's totals at the season's end (`totals`), which no
decision reads.

`simulate` advances variants of one league through one world a day at a time: yesterday's queue
lands (a held player whose status has cleared comes back to the bench first and the roster is
trimmed to the league's spots, then a churn's held drop, the held-slot moves and the adds, an add
with no active spot gone), Monday resets the adds, a round of the bracket is seeded on
its first morning (**A bracket week**), each seat decides (a decision cached by team, seat and
state, so arms in lockstep solve once; a seat that reads a stake is cached on its week's `L`
too, which the runner sets on each week's first simulated day, and a strategy that reads the
week on its team's view of the week, **The decision's key** below), the day is played and
scored; the season is then scored by the league.
`paired` runs arm A and arm B in one seat and returns each outcome (playoff
odds, rank, category wins, matchup wins, title) and their difference. **The difference is B less
A**: arm B's outcome less arm A's, path by path, so a positive difference is what B gains over A
in playoff odds, category wins, matchup wins and titles; rank is better when lower, so there a
negative difference is B finishing higher. `room` seats the arms given around the table, seat
`i` taking arm `(i + path) mod n` so every arm sits in every seat across paths. The process pool
is the simulator's own (cores less two workers at `nice 10`; the API's pools are untouched). Its
workers start by `spawn` on every machine: Linux's default, `fork`, copies a parent that has
already solved (each command runs its first task in the parent), and a HiGHS solve in such a
worker can spin for ever; a spawned worker is a fresh process, as on macOS by default.

**The decision's key** (`run.decision_key`, PR F2; the round's pairs, PR bracket). Two variants
share a team's decision on a day when they hold the same strategy in its seat (by its `repr`)
and their states agree in `SimState.key()`: the day, the rosters, the wire, the adds used, the
queue and a waiver league's claims. The key holds no totals and no round's pairs, and most
decisions read neither. A strategy that reads the value of this week does (`policy.reads_week`:
the exact tier when it executes the weighted set or the queue's rule or draws the week's plan;
and a seat on the exact or the surrogate tier, or a mirror rival, whose `bid` weighs the week,
for its claims' size alone), so its key also holds its team's **view of the week**
(`policy.week_view`): its opponent, a round's included, and both sides' totals so far. The view
is the one thing `problem_of` builds the week's span from, so what the problem tells apart the
cache tells apart. Before PR F2 the key had no view. That left a hole on main: two arms of one
name whose seats are one `repr`, apart only in their rivals or in `execute_plan`, could be
handed each other's decision once their states agreed again on different totals (a screen names
its second arm apart, a room is one variant, and a pair of two names never shared a seat). A
`bid` that weighs the week would have widened it to a plain pair: the two arms' mirror rivals
are one `repr` when the arms are apart only in the seat's own things, sharing that rival's
decisions is the design, and its claims would have been sized on the other season's week. Found
by reading PR F2 beside the bracket PR and closed in PR F2 for every strategy that reads the
week; the bracket PR added the round's pairs to the view, which two seasons can seed
differently. Every other strategy is keyed as before (a seat that reads a stake on its week's
`L` too, the guard PR), so what a run shares and solves is the same wherever no such pair is
played, and the same arm twice still shares every decision. Who reads the week is held by
behaviour: each kind of strategy, and a seat with each setting an arm can name, decides on
states of one key and different views of a week, and one that does not say it reads the week
gives one decision (`tests/sim/test_sim_bid_key.py` in a regular week;
`tests/sim/test_sim_bracket_run.py` on three views of a round, two opponents and none, in a
first round, in a FAAB league and in the season's last week). That the round's pairs are no
part of `SimState.key()` is held by a season too: two variants that seed a round differently
share their mirror's solve in it, and `shared` and `solves` are those of the same run with no
round seeded.

**Determinism.** The same spec, seed and fit give the same outcomes in one process and across
worker counts, except at an exact tie: there an order-dependent sum in the engine's evaluator can
fall either way with the process's hash seed (a week plan whose gap over its set is 0.0 in one
process and 1e-16 in another, against a plan floor of exactly 0, is taken in one and not the
other). A real run sets `PYTHONHASHSEED=0`. The run record keeps the value (`hash_seed`, `"random"`
when it is unset), and replay, validate, screen and tune print one line on stderr when it is
unset and the run is not a dry run.

## The readers (`sim/readers.py`) and the runs (`sim/cli.py`)

The core is pure; the readers bring the inputs, from ESPN's cached logs and the frozen fit only. The
newest frozen fit is read with its hash checked against the file. A replay reads a season's log:
every player is his own team in the schedule, his game days his own entries, played or not, so a
trade or a team read later than the season moves nothing; scoring period `p` is the season's first
period plus `p − 1` days, the first periods verified against ESPN's scoreboard on 2026-10-24 (named
in every payload).

Each command runs as `python -m pickandroll.sim <command>`:

- `replay --seasons 2022,2023,2024 --forecasters prior,espn,marcel,oracle:0.1 --seats A.json
  B.json`: a made-up league on each recorded season named (below; twelve teams by default, "The
  league shapes"), the arms rotated across paths, once for each season and forecaster that serves it
  (a **cell**; default forecaster `prior`). The hold-out anywhere in the list, a season named twice
  or a season with no log on file is refused by name before anything runs. Before any path each
  season is read on its own (its lines, the forecasters' figures, each label's weights, the league's
  shape) and the cells are printed as a table, seasons across and forecasters down: a forecaster
  that cannot serve a season leaves that cell skipped, with the reader's reason; a stand-in that
  cannot serve a season refuses the run by name (a system label cannot be built there); a run with
  no cell left is refused. The tasks are the served cells by the paths, and the estimate counts
  them; `--dry-run` runs one task of the first served cell (path 0; on a grid the timed one, "The
  league shapes"). `--shape stat|minutes` sets how an oracle's error is drawn (default `stat`).
  `--news-sd` sets the told return date's spread in days (default 2). `--no-peek YYYY-MM-DD` runs
  the no-peek check instead, on one season only and its first served forecaster, and writes nothing.
  `--bbm-as espn --yahoo-as marcel` names the two live sources' stand-ins, and each arm then
  believes by its `system` (below). `--adp espn --adp-spread <base>,<growth>` drafts the league on
  the season's table of average draft positions instead ("The draft market"); `--adp none` is the
  default. `--grid full` visits the grid of league shapes and `--league` names one, and
  `--scoring points` (with `--points`), `--held`, `--waivers` (with `--waiver-days` and
  `--waiver-rule`, and under `faab` `--budget`, `--rival-scale` and `--rival-bids`) and `--h2h` set
  the run's league rules ("The league shapes"). The payload (`replay_version` 27) keys by season
  what is one season's: the forecasters,
  the sources, the weights, the players, the shape, the results, the counts, the season scale and
  the unprojected count; `cells` says which were served and why the others were not, and `adp` what
  the league was drafted on, and `league` the league shapes the paths played and the league rules.
- `replay --seasons 2022,2023,2024 --arms A.json B.json`: the paired design on a replay, arm A and
  arm B in one seat through one recorded season's world. A run names `--seats` (a room, as above) or
  `--arms` (exactly two spec files), never both and never neither. Each task drafts the league on
  its cell's forecaster as a room does, then puts arm A in seat `teams[path mod 12]` (on a league
  shape, `teams[turn mod n]`) in one season and arm B in the same seat in a second, through one
  world in lockstep (`run.paired`), each arm believing by its own label; the other seats (eleven on
  the fixed shape) are each arm's `opponents` block and believe the run's forecaster, whatever the
  arm believes. `--paths` is rounded up to a multiple of the league's seats (twelve on the fixed
  shape; on a grid, of its shapes), and the command says so (20 becomes 24), so every seat is taken
  equally often in every cell. A replay records no market rate, so a `market` rival without a `rate`
  would never move: it is refused by name. A market rival's view is the run's forecaster's draft-day
  ranking, or under `--adp espn` the season's table (PR D4a, "The draft market"), or with `view`
  `season` the day's beliefs (PR Fd, "The other seats"). A pair that is one
  seat by construction is refused by name, the knobs and fields it differs in listed with why none
  is read (**What each knob reads**); the same arm twice stays allowed (a check that the difference
  is zero). An arm with a `stake` above 0 is refused by name before any path when a league of the
  run has no bracket read (the guard PR), whatever its tier. Every league a replay plays today
  has its bracket read, so this refusal guards a later league kind.
  `--no-peek` checks the design the run names: with `--arms` it compares both arms'
  seasons' day records on path 0. The payload (`design: paired`) carries the seat rule and each
  path's seat, and per cell each arm's outcomes, the `difference` (B less A) with its standard error
  over the paths, the count of paths and how many are distinct (by the seat, both arms' metrics and
  their mechanism counts: the season's games are the same on every path, so paths repeat when
  nothing is drawn, and an SE over repeats is over copies), the counts by arm and for the rivals,
  each arm's season scale, the unprojected count by arm, and the rivals each arm faced with the line
  that they believe the run's forecaster. A dry run prints its first task's pair.
- **The pair's verdict, by forecaster and season** (`run.replay_verdict`, pure; `--arms` only, a
  room compares levels and gets none). Per cell, the paired change in every metric with its SE
  over the paths. Per forecaster, the pooled change: the mean of its season means, with the SE
  taken from those means (the seasons are the clusters); with one season it is that season's
  mean, without an SE, and says so, and it says "over k of n seasons" when a cell was skipped
  or left out. Two kinds of figure are shown and marked but not read by the rule: an oracle's
  row (`[y]`, a labelled yardstick) and an `espn` season whose projection fails the freeze check
  (`[f]`, left out of `espn`'s pooled figure too). The advisory rule (ruled 2026-11-07: no grand
  figure across forecasters) holds when the change in playoff odds is not below zero by more
  than one SE in any cell the rule reads and every forecaster's pooled change is above zero; it
  gives no verdict, with the reason, when the audit voided a path, a cell it reads has no SE, or
  no forecaster is left for it to rest on. No block and no promotion: the simulator never
  writes a live knob file. The command prints the table (a row a forecaster, a column a season
  and the pooled column, each figure in points with its SE, "n/a" for a skipped cell, the marks
  under it), then the notes and the verdict's line; the payload's `verdict` carries the same
  and every metric's pooled figure. The notes say, every time, what each SE is over (in a cell:
  the paths, that is the seats and the draws, not the season's own chance, one recorded season
  being one draw of the world; in the pooled column: the seasons), how many paths of each cell
  are distinct when fewer than all, and against which rivals, who believe the run's forecaster;
  with stand-ins named, that both stand-ins learn from the same played games, so a `system`
  difference fades through the season while the live sources stay apart all year, and that
  under `--arms` it is the one seat's result against rivals on the run's forecaster. Under
  `--seats` it is a room's result (an arm's outcome moves with the seats it shares the room
  with), and a room's payload with stand-ins carries that line (`result_is`).
- **Guidance for a `system` comparison**: run it with the run's forecaster equal to the first
  stand-in (`--forecasters prior --bbm-as prior --yahoo-as espn`). The draft then reads the
  first stand-in's projection, a `bbm` seat believes it and a `yahoo` or `blend` seat reads it
  for every rostered player, so no seat holds a drafted player its belief does not project (the
  unprojected count is zero for every arm); with another run's forecaster a seat can, and the
  command says so.
- **The confirmation season's ledger.** The confirmation season (2025-26, ESPN id 2026,
  `cli.CONFIRMATION`) is looked at sparingly: a written replay that names it appends one line to
  `data/sim/confirmation-looks.jsonl` (when it started, the run's name, the design, the seasons,
  the forecasters, a hash of each spec, the fit's hash, the code's commit), and its payload
  (`confirmation`) and its last printed lines say "look n", n the line's number. A dry run and a
  no-peek check add no line. A search never plays the season: a screen refuses it by name, and a
  tune refuses it in its search and reads it once, at the end, as one more line of the same
  ledger (**The tune**).
- `validate --season 2024 --forecaster prior`: gate 5 on a replay of the season named (default
  the latest replayable season on file; the hold-out is refused as the replay refuses it, the
  confirmation season because a gate needs no look at it), drafted on the forecaster named
  (default `prior`); since the standalone cut it is the only gate (**The gates as they stand**).
  `--h2h one_win|each_category` names the format it plays (default `one_win`).
- `screen --arm BASE.json [--levers NAME ...]`: each lever of a fixed list nudged once against
  the baseline arm, every pair played as `replay --arms` plays one, and a table of what moved
  (**The screen**). It takes `replay`'s flags for the cells and the world, `--max-minutes` to play
  a piece of it, and writes a folder under `data/sim/screens/`.
- `tune --arm BASE.json --screen NAME [--levers NAME ...]`: the values of the levers a screen left
  standing, searched one lever at a time on the seasons named, then the final set played against
  the baseline once on a season the search never played (**The tune**). It takes `replay`'s flags
  for the cells and the world, `--passes`, `--confirm`, `--max-minutes`, and writes a folder under
  `data/sim/tunes/`. It recommends; it promotes nothing.

An arm's spec file names its tier, every one of the twelve knobs (the take-in's five may be left
to live's values), its opponents and what it
executes (`executes`: `three`, the default, `weighted` or `queue`, **The queue's rule**; with
`three` or `weighted` it may name `with_plan` and `execute_plan`, the streaming plan beside the
set, and with `queue` neither), may name its five fields (their defaults otherwise), its `guard`
and its `stake` (the block and 0 otherwise), may name its `bid` block (PR F2; the live rule
otherwise), may name `plan_ahead` (PR plan-ahead, **Planning ahead when the adds are spent**;
false otherwise) and may name the fit it was written
for (`fit_sha`; another fit on disk refuses the run). Every run writes
`data/sim/runs/<stamp>-<kind>-<name>.json` with the code's commit, the fit's hash and file (whose
`lag` the run reads), on the book the book's hash, file and table's hash (`book_sha`, `book_file`,
`book_table_sha256`, PR Fd), the hold-out, the spec files verbatim, the execution model, each arm's
fields and its surrogate's pool and days, an arm's `bid` when it names one (every key with its
value in force), the reads table, the season scale, the period calendar's
source, and the results. A run first times one task and estimates the whole; the guard then refuses
a span that would touch 04:45-06:45 in the machine's local time, a draft room open on the API, or a
run over an hour without `--announced` (such a run is announced on the tracker and starts on the
user's word).

## The forecasters (`sim/forecast.py`, PR D1)

A replay's **forecaster** is its projection source: the figure each projected player's belief
starts from and the draft's ranking. A run names one or several (`--forecasters`, comma
separated, in order) for one or several seasons (`--seasons`); a **cell** is a season under one
forecaster, and every path is played once in each cell served. A forecaster that cannot serve a
season leaves that cell skipped, by name and with the reader's reason, before any path; a run
with no cell left is refused, and so is a run whose stand-in (`--bbm-as`, `--yahoo-as`) cannot
serve a season named. The payload keys its results and counts by season, then by the
forecaster's label. Four names:

- `prior`: the prior season's per-game rates of the players with twenty played games in it. It
  needs the prior season's log.
- `espn`: ESPN's stored season projection for the replayed season, from the cached log's season
  block (split 0, source 1), per game, for every player whose block has games above zero; a block
  without a games count is left out. It needs that block in the log.
- `marcel`: the seasons before the replayed one, back from the one just before while each is on
  file, up to three, most recent first, weighted 5, 4 and 3 by recency (5 and 4 with two seasons,
  not renormalized). Per player and stat, `(Σ wᵢ · totalᵢ + 100 · mean) / (Σ wᵢ · gamesᵢ + 100)`
  over the seasons he played in, makes and attempts each a stat of their own; `mean` is the mean
  per-game rate over the players with twenty games in the most recent season read. A player with
  twenty games in at least one season read is projected. It needs two earlier seasons. The
  constants are named in the module and not fitted. A replay of 2025-26 reads 2024-25's lines
  here as preseason information, as `prior` does; the hold-out is never a replayed season.
- `oracle:σ`: the replayed season's realized rates of the players with twenty played games,
  noised on the log scale: a labelled look-ahead whose error is known. `--shape stat` (the
  default) draws `ε = σ · z_stat` a player and stat, the draws the first replays used, bit for
  bit. `--shape minutes` draws `ε = σ · (√0.7 · z_player + √0.3 · z_stat)`: `z_stat` the same
  draw and `z_player` one draw a player from the world's `forecast` stream, shared by every stat,
  makes and attempts included, so the shared part leaves his percentages alone.

`espn`, `marcel` and the oracle pass their rates through `consistent` (makes within attempts,
threes within field goals). `prior` stays as the first replays read it: a recorded season keeps
those identities on its own.

Two diagnostics go to the payload's `forecasters` block and never to a seat. **The error**
(`error_of`): over the projected players with twenty played games in the replayed season, per
stat, the mean and the spread of `log(realized rate / forecast rate)` where both are above zero,
with the count; how many players the forecaster projects and how many of them played twenty; the
median spread over the stats. An oracle's is measured on path 0 and should sit at its spread, a
check of the draw. **The freeze check** (`freeze_of`, `espn` only, the replayed season only):
ESPN updates its stored block through the season, so it may not be the preseason figure. Among
the projected players who played thirty games or fewer, the check takes their count and the
median of their projected games, and it counts the projected players whose projected games equal
the games they played. A preseason projection cannot know who will miss the season, so a median
below 50 means the block was updated in season: it is flagged, never refused.

## The replay: what a seat knows (`sim/belief.py`, `sim/nopeek.py`)

A replay plays a made-up league on a season that happened, so its seats must know only what a
manager could have known on each day. Before #172's PR B1 they did not: every seat's belief moved
each week toward the season's realized rates, its whole-season average, and the draft and the pool
took only players who went on to play twenty games. Replay figures from before it (payloads with
no `replay_version`) are superseded. A replay wrote `replay_version: 2` from then; 3 since a run
names its forecasters (PR D1), its results and counts keyed by the forecaster's label (`prior`,
`oracle:0.1`) where version 2 keyed them `prior:0`; it writes 4 since a run names several seasons
(PR D2), what is one season's keyed by season; 5 since the standalone cut (PR D3), its figures
version 4's; 6 since the draft market (PR D4a), its figures version 5's under `--adp none`; 7
since the league shapes (PR D4b), its figures version 6's on the fixed shape; and 8 since the
league rules (PR D4c), its figures version 7's with nothing named (the nine categories, no held
slot); 9 since the waivers (PR Fa), its figures version 8's with nothing named (no waivers); 10
since FAAB (PR Fb), its figures version 9's with nothing named and by priority; 11 since the
head-to-head format (the format PR), its figures version 10's under `--h2h each_category` and in
a run whose seats weigh nothing, while with nothing named a seat that weighs now weighs the
matchup's odds; 12 since continuous waivers (PR Fc), its figures version 11's with the rule not
named; 13 since the rivals' adds and bids (PR Fd), its figures version 12's with nothing new named
(a FAAB run's league block now records `rival_bids`, `assumed` by default); 14 since the arm's
seat's draft under a table (the draft PR), its figures version 13's with no table, or under one
with `--seat-draft own` named; 15 since the stash threshold (PR G), its figures version 14's
in a league without held slots with no threshold named (one word of the record apart: the reads
table's row for the knob), while a league with held slots may move at any threshold, None
included, on the mornings a returning held player forces a drop (the seat's plan names who
leaves); 16 since the season guard as an arm's choice and the week's stake (the guard PR),
its figures version 15's with neither named (the season scale's rows now say how many paths
their ratio rests on, `paths_with_ratio`, in every run that has a scale); 17 since the
queue's rule (PR E), its figures version 16's with no arm naming `queue` and none executing a
streaming plan in a league with held slots; 18 since the bid policy (PR F2), its figures
version 17's with no `bid` named (a FAAB run's counts gain three keys), but for two arms of one
name whose seat reads the week, which the decision's key now keeps apart on two views of a week
(**The decision's key**); 19 since the bracket's rounds (PR bracket), its figures version
18's for a seat that executes the three weeks' set alone and names no `bid` on the week (**A
bracket week**); 20 since the union pool as an arm's choice (PR pool), its figures version
19's with the field left off; 21 since a league whose free-agent adds play the same day (PR
today, `--lineup-from today`), its figures version 20's with the rule left off (**A league whose
adds play the same day**); and 22 since live's odds calibration (PR take-in), its figures
version 21's with every change of it off (**Live's odds calibration**), while an arm that names
none of its knobs now plays live's engine of 2026-11-23; 23 since dynamic knobs (PR dynamic
knobs), its figures version 22's for an arm that names no override (**Dynamic knobs**); and 24
since the seat's draft handicap (PR handicap, `--seat-handicap`), its figures version 23's with
none named (**The seat's draft handicap**). #500 moved live to the simulator's
split-seat table (one mixed table valued once, the rule since version 3), so no version moved for
it. Each step, and each of the screen's and the tune's, has its mark in the capability log
(**The capability log**, PR capabilities): a version stepped without a mark fails the
simulator's tests.

**The belief.** On day `d`, stat by stat, a seat believes
`(w · the forecaster's figure + the sum of his lines dated before d) / (w + his games before d)`,
read every day. "Before" is strict: the line of a game played on `d` is in the belief of `d + 1`.
Makes and attempts are shrunk as stats of their own and the percentages follow from them; the
result keeps makes within attempts and threes within field goals. The forecaster's figure is the
run's forecaster's (`sim/forecast.py`, above); each forecaster gets its own belief.

**The weights.** One `w` per stat, in games, from the grid 2, 4, 6, 10, 16, 25, 40, 65, 100,
chosen by the least squared error of each projected player's next game against the belief before
it, summed over his games in date order; a tie takes the larger weight. Since PR D2 each belief
label (each of the run's forecasters, each system label an arm holds, and the first stand-in's
when a label is split) gets its own weights, fitted on that label's own projection of every
season on file earlier than the one replayed that the label can serve (`readers.label_weights`):

- `prior`: the season before's rates, as before PR D2 and bit for bit;
- `espn`: the season's stored projection; a season whose projection fails the freeze check gives
  no sample, its projection having seen part of its own season;
- `marcel`: its projection of the season, where two seasons before it are on file;
- an oracle: a draw of the season at the label's spread and shape, on keys of its own on the
  `forecast` stream (`forecast.FIT_KEYS`, one for the run's oracle and one for each role, the
  fitted season a last key), so no path of any run shares a draw with it;
- a system label: the system's table (`forecast.system_rates`) on the two stand-ins' projections
  of the season, where both serve it.

A sample names every season its projection read (`prior` the season before, `espn` and an
oracle the season itself, `marcel` the seasons it read, a system label its two stand-ins'
together); the fit refuses one whose season or whose read seasons hold the hold-out, and the
reader never makes one or opens what it would read. A label with no sample takes the prior
forecaster's weights for this replay when those were fitted, else 10 for every stat. Each label's
record (`belief.weights`, by label) says which of the three it is (`own`, `the prior
forecaster's`, `the default`), the seasons fitted on and, for each earlier season that gave no
sample, why; the command prints one line a label. The weights are computed once per command,
from the logs alone; the frozen fit is not touched.

**What a belief does not project.** A seat whose belief has no line for a drafted player values
him at zero until he plays. For each belief label an arm holds, each path counts the drafted
players its table has no line for on the first day (a split label: its rostered side's), on the
rosters of the seats that hold the label and on all twelve; the payload's `unprojected` block
gives the mean and the largest over paths. The run's own label counts zero by construction (the
draft read its projection). When stand-ins are named and none of the run's forecasters is the
first stand-in, the command prints a line saying a seat can hold such players.

**The league and the draft.** The league is everyone the season's log lists with a scheduled game.
The draft is a snake on the run's forecaster's values over the projected players with a scheduled
game in the season's first seven days, as an opening-night roster shows; everyone else is on the
wire. Who is projected is the forecaster's (above). Under a table of average draft positions
(`--adp espn`, PR D4a) the seats draft on boards instead ("The draft market", below).

**A belief for each seat (PR D1).** A replay's world holds a causal belief for each forecaster a
seat names, each from its own projection with its own newcomer's prior (the mean of its own
projected players left undrafted), at its own weights (above). A seat names its forecaster
(`opponents.Seat.forecaster`, set from the arm's `forecaster`, which a run sets and a spec file
does not name); None is the run's. Each day such a seat decides, sets its lineup, is charged its
forced drops and is scored (the lineup's fallback) on its own forecaster's beliefs and per-game
values; every other seat, the market, mirror and static rivals among them, on the run's. The label
is part of the seat and so of the decision cache's key: two arms on different forecasters share no
decision and both seasons are played in full, while the world's draws (lines, absences, news, the
market's generator) stay common to them. A day record carries the other forecasters' beliefs a
variant's seats hold and which team holds which (`held`, `holds`), and the no-peek digest hashes
them when they are not empty, so a run whose seats all hold the run's forecaster records and
digests as it did. A waiver league's record carries the claims each team placed that day and the
morning's claims decided (`claims`, `cleared`, PR Fa), hashed the same way when not empty; in a
FAAB league each claim and each decision carries its bid (PR Fb), so a bid is part of the day. The season scale reads the arm's own forecaster. Under `--adp none` the draft
and the market's ranking stay the run's forecaster's: an arm on a forecaster of its own reads it
from the season's first day. Under a table its seat drafts on it (PR D4a, "The draft market").

**The two sources' stand-ins (PR D1).** The live engine reads two projection systems, Basketball
Monster and Yahoo, and an arm's `system` knob picks the one it believes (`blend`, a mix at the
`blend` share). The simulator holds neither, so a replay may name a forecaster to stand in for
each: `replay --bbm-as F --yahoo-as G`. It names both or neither, the two differ, and each must
serve the season, else the run is refused by name before any path. With them named, each arm's
seat believes by its `system`. As modelled:

- `bbm`: the first stand-in's forecast.
- `yahoo`: a player on no roster that morning reads the second's line where the second projects
  him and the first's elsewhere; every rostered player, the seat's own and every opponent's,
  reads the first's.
- `blend`: the same split; on the available side, for every player the second projects,
  `share · second + (1 − share) · first` stat by stat (the second's alone where the first has
  none), the first's for everyone else; `share` is the arm's `blend`, or the engine's default
  (`progress.BLEND`) when it is None.

The split is the live route's: there the second source's table holds the available players
only, so an add is judged on the second source against a drop on the first. The available
side's table is `forecast.system_rates` (a mix passes through `consistent`), believed causally
like any forecaster; a `yahoo` or `blend` seat's day table (`run.split_beliefs`) takes the first
stand-in's belief of every player on any roster of its own league that morning, held slots
included, and that table's belief of every other player. The table follows the rosters: the
forced drops at the landing that the seat did not name are weighed on the rosters as they stand
before anything lands (a drop it named the day before, PR G, was chosen on that day's table), and
the decision, the lineup, the day record and the score on the rosters after it, so a player
dropped yesterday reads the available side today and one added yesterday the first's. The seat
reads one table a day and its values are that table's. The world holds the first stand-in's
belief whenever an arm's system is `yahoo` or `blend`, with or without a `bbm` arm (the run's
own belief when the first stand-in is the run's forecaster).

The belief's label names it: `espn`, `yahoo(marcel else espn)`, `blend:0.5(marcel with espn)`,
and each label gets its own belief (above). The run's forecaster still drafts, runs the market
and believes for every rival. With stand-ins named, `system` is read by the arm's own seat and
`blend` when its system is `blend`; without, neither is, and two arms that differ only in them
are the same seat. A rival never reads them: a mirror believes by the run's forecaster.

What still differs from the live route (`forecast.LIVE_DIFFERENCES`, and the payload's
`sources.differs`):

1. The second stand-in is a season forecaster; the live second source is a line for the next
   seven days, so it moves with the week's news and schedule.
2. Both stand-ins learn from the same played games (each at its own weights since PR D2), so
   their beliefs close on each other as the season goes, where the two live sources stay apart
   all year: a `system` difference measured here is weighted to the early weeks.
3. "Available" is "on no roster in the seat's own league that morning".

Live valued each source on its own table and a blended player at the mix of the two until #500;
since then it values the seat's one mixed table once, under `yahoo` as under `blend`, the rule
the simulator has played since replay version 3. Live came to the simulator's rule, so no version
moved.

An oracle stand-in draws from its role's own keys on the `forecast` stream (labelled
`oracle:0.2@bbm`, `oracle:0.2@yahoo`), so two oracle stand-ins have independent errors and
neither shares the run's oracle's draws; two real sources' errors are correlated, so with oracle
stand-ins the mix's benefit is an upper bound. The payload's `sources` block names the two
stand-ins, the rule as modelled, what still differs, each system's label, share and rostered
side (the first stand-in's label for `yahoo` and `blend`, null for `bbm`) with the error of its
table (the available side's for a split label), and that the result is about two sources with
these errors, not about the two real sources; `beliefs` names each arm's label, and the
`forecasters` block carries each stand-in, which role it stands for and its error.

**A newcomer.** A player nobody projected (a rookie, a player who missed most of the prior season)
is on the wire from day one but in no belief, so no seat can add him, until the day after his first
recorded game; from then his prior is the mean projection, stat by stat, over the projected players
left undrafted: an average wire player until his games say otherwise. The opponents' market view
stays the projected players' values.

**The no-peek check.** Two replay worlds that agree on the preseason inputs, the schedule, every
line dated before `d` and every absence that begins on or before `d` (its start and its end), and
differ in the lines dated `d` or later and in the absences that begin after it, must hand every
seat the same day records through `d`. `tests/sim/test_no_peek.py` holds this on a small league
with seats that move, on three days, one a Monday; it also shows the check catches a belief that
counts the day's own line and news heard a day early. `replay --no-peek YYYY-MM-DD` runs it on the
real log: it builds the second season from the first by a seeded change with exactly that
agreement, runs one path of each, prints whether they agree through the date and where they first
part, writes nothing, and exits non-zero on a difference at or before the date.

Under a table of average draft positions (`--adp espn`, PR D4a2) the check's league is drafted
as the run's path 0 drafts it, and a pair whose two arms draft apart has two leagues, both built
before either world, both leagues' seasons compared. What the check shows, and what it does not:
the league is built once, before either world, so the check is about the season's decisions never
reading a later line. That the draft reads nothing of the season rests on what it is built from
(the table, the forecasters' draft-day figures and the schedule of the opening days), not on the
check.

**What a replay still assumes.**

- The date a seat is told for a return is the true one, the day after the last missed game, plus a
  rounded normal error of `--news-sd` days (default 2), never before the absence is heard; the
  absence is heard `lag` days after it begins.
- A player's game days are those of the team the log records him on, all season: the schedule of
  a player who was later traded is known from day one.
- The prior forecaster knows no rookie and nobody who missed the prior season; they arrive by the
  newcomer's rule. The oracle is a labelled look-ahead: its figures are the replayed season's own
  realized rates, noised. `espn`'s stored block may have moved through the season (its freeze
  check).
- A replay reads no status on day one, so a drafted player out from opening night is heard to be
  out only `lag` days after his first missed game.

## The draft market (`sim/adp.py`, PR D4a)

**The table.** ESPN's season logs, the files a replay already reads, carry each player's average
draft position over ESPN's drafts (`player.ownership.averageDraftPosition`). A season's table is
read from its own log, by ESPN's ids, so it needs no request, no file of its own and no matching of
names. Three things were settled on the logs on file before anything was built on the figure:

- **It is that season's own draft position.** Players in their first season on file carry
  figures off the ceiling, so it is no earlier season's draft. Players in their last season on
  file do too, so it is no later season's; this was checked where a later log is on file (the
  hold-out's log was not opened for it). And the order agrees with the season's own stored
  projection at least as well as with another season's.
- **An undrafted player carries the ceiling:** the figure the most players share, at the top of
  the range, with an auction value of about nothing and, nearly always, almost no ownership. Such
  a player is not listed; every listed player sits ahead of him. A few players carry figures a
  little past the ceiling (drafted late somewhere); they are listed.
- **Whose drafts:** `ownership.leagueType` is one value for every player of every season, so the
  figure pools ESPN's drafts whatever their scoring. Its order sits close to both of ESPN's own
  preseason ranks, the points one and the categories one, nearer one in one season and the other
  in the next. So this market is ESPN's public drafts, not a nine-category league's: a limit.

A log whose players all carry one and the same figure holds no table, and a run that asks for it
is refused by name before any path. The confirmation season's log is such a log today. The hold-out
is refused before its log is opened. The table's counts (players, listed, at the ceiling, with no
figure) and the log's hash are what a run records of it; the figures stay in the log.

**The draft on a table** (`replay --adp espn --adp-spread <base>,<growth>`). Every seat picks, in
the snake, the best player left on its own board:

- **A rival's board.** A listed player's place is his average pick plus a normal draw at
  `base + growth × pick` picks, with no bias; one draw for every listed player of the table, in
  the order of his pick, drafted or not. The players the table does not list sit below every
  listed one, by the run's forecaster's value. Each seat draws its board from a generator of its
  own on the path's `(seed, path)` and the `draft` stream (appended to `world.STREAMS`, so no
  other stream moved): two arms' seasons on a path meet the same rivals' boards.
- **An arm's seat's board** follows the run's rule, `--seat-draft` (the draft PR). The rule is
  the run's, one for every path and for both arms of a pair, and never an arm's field: it says
  how the league was drafted.
  - `market`, the default. The user's ruling of 2026-11-18: under a table the arm's seat drafts
    as a rival does, from the market's board, with a draw of its own. Its board is a rival's
    board as above, on the draw the rival in that seat on that path would take
    (`world.rng(seed, path, team, 0, draft)`), **less the players its own forecaster has no
    value for on draft day**: it passes on a player it cannot value, as it never drafts him
    under `own`. The draw is still taken over every listed player, so no draw moves with who is
    passed. Why it passes: a seat values a player its forecaster has no line for at nothing
    until he plays. Drafting as a rival in full, the seat took such players on most paths of a
    real season (the season's best newcomers in the early rounds among them, under a forecaster
    built on earlier seasons) and dropped them at its first move, most on the first day. A
    `yahoo` or `blend` seat ("The two sources' stand-ins", above) passes by its rostered side's
    table, the first stand-in's, and not by the available side's it ranks free agents on: a
    drafted player is on its roster, so the first's belief is what it will read of him
    (`cli.passing_label`). It therefore passes on exactly the players a `bbm` seat passes on.
  - `own`, the rule before the ruling, kept so that a record made under it can be run again:
    the board is the arm's own forecaster's per-game value on draft day (the run's forecaster's
    when the arm names none, a `system` or `blend` seat's stand-in belief as the run builds it
    for the first day). A player that forecaster does not project is not on it: the seat cannot
    value him and never drafts him. One limit, as it was before the draft PR: a `yahoo` or
    `blend` seat's board is its available side's table, which holds the players only the second
    stand-in projects, and once drafted such a player reads the first stand-in's belief, which
    has no line for him. So under `own` a split seat can draft a player it then values at
    nothing until he plays (the record counts them, `unprojected`); `market` does not.
  - The rule is read only under a table. With `--adp none`, naming `--seat-draft` is refused by
    name before any path: nobody drafts from a market there.
- **Who can be drafted:** every member with a game in the season's first seven days who is
  projected by the run's forecaster or listed by the table. So a rival may draft a player the
  run's forecaster does not project (a rookie under `prior`), who is then valued at zero by the
  seats on that forecaster until he plays. Under `market` an arm's seat never drafts a player
  it will have no line for once he is on its roster. Under `own` that holds for every seat but
  a `yahoo` or `blend` one (the limit above).
- **The spread is given, not fitted here.** `--adp espn` without `--adp-spread` is refused, and
  both figures are at least zero. No default sits in the code. A fit of the spread made
  elsewhere, on public leagues' drafts, is kept on the box under `data/` and read by no code: a
  run that uses it names its two figures on the command line and its record carries them, like
  any other given spread.
- **The market's view** (what a `market` rival ranks its adds and drops by) is the table's: a
  listed player's view is the negative of his average pick, and an unlisted one sits below every
  listed one, by the run's forecaster's value. It is the preseason's and does not refresh through
  the season: a limit.
- **The room** (`--seats`): every seat holds an arm. Under `market` every seat drafts as the
  rival in its seat would, each on its own draw, less the players its own arm cannot value; so
  the room's draft is the market's, and the arms differ in how they play the season. Under
  `own` every seat drafts on its arm's own board and no board is a rival's; the table then
  reaches the room only through the market's view.
- **The pair** (`--arms`): the arm's seat drafts by the rule and the other eleven on rivals'
  boards. When arm A's and arm B's seats are named with one label's table, there is one draft
  and one league, and the pair shares what it always shared: two arms on one draft-day belief,
  and under `market` also a `bbm` arm with a `yahoo` or `blend` arm on the same stand-ins, who
  pass by the same table (so a `system` or `blend` pair is one league on every path). When
  they differ, each arm's league is drafted. Under `market` the two drafts are one league
  whenever the two forecasters pass on the same players (or differ only on players the seat
  never reached): every roster is then
  equal, and the pair shares that league, both arms starting the season with the same thirteen
  players among the same rivals. The test is the rosters and not the boards because a league
  is its rosters: two boards that differ only below the seat's picks draft the same thirteen,
  and nothing else of a league reads the arm, so the pair keeps one world and one set of
  rivals wherever it can. Otherwise, and always under `own`, each arm's season is its
  own league from the draft on: two setups and two worlds on the same `(seed, path)`, so the
  world's draws and the rivals' boards stay common. The world's newcomer prior reads who went
  undrafted, so one world cannot serve two drafts. The seat still rotates with the path under
  either rule. As the command stands, under `market` every pair it can name is one league on
  every path: an arm's label is the run's forecaster's, the first stand-in's, or a split of
  the two stand-ins, and all of them pass by one table. A pair drafts apart only under `own`,
  or when built from the library on two labels that are not a split of one another (the tests
  hold that branch); the code keeps it for the day an arm names a forecaster of its own.
- `--no-peek` under a table (PR D4a2) builds the league as the run's path 0 drafts it: the table,
  the spread and the seats' boards by the run's rule; a pair whose arms draft apart has its two
  leagues, both built before either world, and both leagues' seasons are compared ("The no-peek
  check", above).

**The seat's draft handicap** (`--seat-handicap R`, PR handicap). On a real season the arm's
seat, drafting as a rival does, could finish near the top with its playoff odds at the ceiling,
so its finish could not tell two settings apart. The user agreed to a harder test league
(2026-12-05). Its form is the lead's working default: the arms' seat forfeits its picks in the
first `R` rounds and makes them up after the last round, in the league as it otherwise is.

- **The draft** (`state.board_draft`'s `forfeit`, `adp.Draft.handicap`). In the first `R` rounds
  the seat's turn is skipped: nobody picks in its place, and every other seat keeps its own
  turn. After the last round the snake goes on with the seat alone until it has picked `R` more
  times, from what the whole draft left. So it still fills every active spot, its last `R`
  players at about the wire's level.
- **What it does not move.** No board reads it: every seat's board, the seat's own included, and
  every draw are those of the draft without it. The rest of the league is the same as well: the
  calendar, the pairings, the schedule, the market's view and the rules. Only who holds whom
  differs, and so the wire. The first waiver priority stays the reverse of the draft's order,
  which the handicap does not change.
- **Who may name it.** A pair (`--arms`) under a table (`--adp espn`) whose seat drafts as the
  market does (`--seat-draft market`, the default). These are refused by name before any path:
  a run without a table, one under `own`, a room (`--seats`, where every seat is an arm's), an
  `R` past the rounds of the smallest league the run plays, and anything but a whole number
  from 0. At 0, the default, there is no handicap. Both arms of a pair draft under it, so a
  pair still shares its draft wherever the two drafts come out the same league.
- **What a run records.** When `R` is above 0, the `adp` block names it (`seat_handicap`) and
  says its rule in words (`handicap`). At 0 the block is the one before. A screen's and a
  tune's world name it the same way: only above 0, as it is in force. So a screen started with
  none is taken up by a command naming `--seat-handicap 0`, and refused by one naming another.
  A tune refuses a screen played at another handicap, since its survivors were chosen in another
  league. The league kind does not move: a tune's looks are counted by the league's own kind.
- **Rule 1.** With none named, or 0, a replay's record is the record before the PR key for key,
  apart from the version and its reason (`replay_version` 24).

`--adp none`, the default, is the draft as it was: a snake on the run's forecaster's values, the
market's view the same values. It is there so that a run before PR D4a can be run again and
compared: what the market changes is read against it.

**What a run records.** The payload's `adp` block names the source. Under a table it adds the
spread as given, the seat's rule in force (`seat_draft`, `market` or `own`), the rules above in
words (the seat's and the pair's by the rule in force), the limit of that rule in words (`limit`,
"Its limits" below), and per season the table in counts (the players the
log lists, those listed, those at the ceiling, those with no figure), the log's hash, and the
drafted players the run's forecaster does not project over the drafts of the paths that stand.
A pair also says whether its two arms shared one draft or each drafted apart, and
`drafts_per_path` lists the counts its paths met: under `market` one, for every pair the command
can name (above); under `own` one or two. A run whose seat forfeits rounds names them
(`seat_handicap`, above). The figures stay in the log. A dry run prints each
season's table in counts, the seat's rule and the first task's drafts.

**The two rules.**

1. With `--adp none`, nothing moves: a replay's record equals the record before PR D4a key for
   key, apart from the added `adp` block, the version and its reason, and what names the run (its
   sha, times, host, path and name). Every pin the replay's tests held before stands unedited
   but the version's.
2. The tables are data. No player's name, no average draft position and no count measured on a
   real log goes into the code, the tests, these docs, a PR or an issue: the tests draw made-up
   positions (`tests/sim/sim_league.py`), and public text says in words what a real log shows.

The draft PR kept both and moved one thing. Without a table a run is the record before it, key
for key, apart from the version and its reason. Under a table, `--seat-draft own` is the record
before it apart from the version, its reason, the named rule (`adp.seat_draft`) and the last
clause of the limit, which now says the ruling replaced the rule. What moved: a run under a
table that names no rule drafts the ruling's way, and the version's reason says so
(`replay_version` 14). The tests that pinned a draft or an outcome under a table name `own` and
keep their pins; new tests hold `market` (`tests/sim/test_sim_seat_draft.py`). In the code a
draft names its arms' seats under both rules and `adp.Draft.rule` says how they draft; a draft
that names no rule is `own`'s.

**Its limits.** The rivals' error is one spread for every rival, given and not fitted; nobody
reaches for a position, a need or a run on a category. The market's view is the preseason's and
never refreshed. The table pools drafts of every scoring (above), so it is not a nine-category
league's. And the figure is the season's average as the log holds it, so the few drafts held after
the season began are pooled in: it is not strictly a preseason figure.

**The seat's draft, by rule.** Under `own` the arm's seat drafts on per-game value alone, with no
regard for the games a player is expected to miss or for where the room would take him; a market
prices both. On the logs on file the effect ran both ways by forecaster: under `espn` the seat's
rosters held clearly more players who then barely played than a rival's, under `prior` it ran the
other way or nearly even. So the seat can finish near the top or near the bottom of the room on
every path. The paired change in playoff odds is then zero with no spread, and the advisory verdict
cannot hold in that cell; rank and category wins still separate two arms. That is what the user
ruled on (2026-11-18): under a table the arm's seat drafts as a rival does, `--seat-draft market`,
the default.

Under `market` the seat's roster is an average manager's on the table and not what its forecaster
likes, so nothing a seat could gain at the draft is in a result. These limits stay:

- **An average roster is not an average finish, and how far above average is not settled.** A
  surrogate seat that starts from the market's roster finishes above the middle of the room: it
  plays the season harder than its rivals do, adding far more often. That is true of the
  surrogate seat of those looks only: on the same rosters and paths the ranking seat finished
  near the bottom of the room at all three seeds, as it does without a table, which is its
  tier's weakness and not the draft's. How far above was read on looks of twelve paths of one
  real season in the public leagues' kind, and they do not agree. At one seed the surrogate
  seat finished near the top of the room and made the playoffs on every path, so the
  paired change in playoff odds had no spread and the advisory verdict could not hold. At two
  more seeds it finished above the middle and missed the playoffs on a share of the paths, and
  the change had a spread. Under `own` at one of those two seeds a seat on the same forecaster
  was near the top again: there the draft carried it. So no ceiling on playoff odds is claimed,
  in either direction: whether the seat is safe in the playoffs depends on the paths drawn, and
  a verdict on playoff odds needs more paths than a look plays. What the rule changed is where
  the seat's finish comes from (its season, no longer its draft) and that the season scale has
  a figure on every path.
- **The seat never drafts a player its forecaster has no line for** (a `yahoo` or `blend`
  seat: its rostered side's): the season's rookies under `prior` and `marcel`, a few rotation
  players under `espn`. The rivals do. So the season's best
  newcomers always start on rivals' rosters, and the seat meets them only as adds.
- **The rivals who draft such players value them at nothing until they have played**, on the
  run's forecaster as the seat would. A rival on the season view drops some of them in the first
  days; a static rival holds them.
- **A starting belief taken from the market** for a player with no line (so that a seat could
  hold a high pick it cannot project) is a possible later PR. It is not built.
- The seat passes on any player its own forecaster cannot value, listed by the table or not.
  With stand-ins named that table is the first stand-in's for every arm, which need not be the
  run's forecaster's.

## The league shapes (`sim/shapes.py`, PR D4b)

Every league a policy was judged in had twelve teams, thirteen slots, four adds a week and six
playoff teams over three weeks, so a result could hold only there. The user's ruling of
2026-11-06 has a league generator vary the team count, the roster slots, the weekly add limit
and the playoff format over modest ranges, and the ruling of 2026-11-07 makes the add limit a
parameter with the rest and sets the grid.

- **A league shape** (`LeagueShape`): the team count, the roster slots, the weekly add limit (or
  none) and the playoff format (how many teams, over how many weeks). A shape says nothing of the
  scoring or the held slots: those are the run's league rules (below). The season stays 22
  weeks; the playoffs are its last weeks and the regular season is what they leave. (The name
  `shape` is taken twice already: `replay --shape` is the oracle's error shape and `policy.Shape`
  decides which knobs a seat reads.)
- **The fixed shape**, the default (`replay --grid fixed`): the league before, twelve teams, the
  thirteen slots, four adds a week, six playoff teams over three weeks. On it nothing moves: a
  replay's record equals the one before PR D4b key for key, apart from the added `league` block,
  the version and its reason, and what names the run.
- **The grid** (`replay --grid full`): ten, twelve or fourteen teams; the thirteen slots or
  fifteen (two more bench); two, three or four adds a week or no limit; four playoff teams over
  two weeks, six over three or eight over three. Seventy-two shapes, in the order of
  `itertools.product(playoffs, adds, slots, teams)`, the team count fastest. The order is part of
  the record and is never changed (a test pins it).
- **One shape for a run** (`--league teams=10,slots=15,adds=none,playoffs=4/2`): the teams, the
  slots and the playoffs each one of the grid's values, the adds any positive whole count or
  `none` (since PR today: the private league allows five a week, no value of the grid's; the
  grid's own axis does not change, and zero, a negative or a word is refused by name), a key left
  out the fixed shape's; refused with `--grid full`. A pair's paths round up to that shape's team
  count. It is for the tests, a real look and a question about one shape.

**The visit rule** (`shapes.visit`, a pure function of the path and the grid). With N shapes, path
`i` plays shape `c = i mod N` in round `j = i div N`. Inside a round each team count's 24 shapes
take 24 turns in a row, each at its place `x = (16·p + 9·y) mod 24`, where `p` is the playoff
format's index and `y = 2·a + r` with `a` and `r` the adds' and the slots' indices: so `x mod 3` is
the playoff format and `x mod 8` is `y`. The turn is `24·j + (x + 5·j) mod 24`, the pair's seat is
`teams[turn mod n]` and the room's rotation is by the turn. Both arms of a pair share the shape, the
seat and the world, and the world's draws stay on `(seed, path)`: the turn decides seats only. On
one shape the turn is the path, so the fixed shape's seats are as before.

What it balances: at every whole round each shape is played once, a team count's seats are taken
within one visit of even (a room's seats and arms too), and a shape moves to a new seat each
round for at least five rounds. The places keep each axis's values near even draft positions;
the grid's own order in their place would put one playoff format on the first picks and another
on the last, and a test keeps that as the reason. The tie is small, not zero: the team count
itself sits 24 turns over 10 or 14 seats, the slots ride the seat's parity at an odd number of
rounds, and the adds keep a small tie that does not shrink with more rounds.

**A run on the grid.** `--grid full` rounds `--paths` up to a multiple of 72 (100 becomes 144), for
a pair and for a room. One round is one path a shape: it can say how the grid as a whole treats two
arms, and next to nothing about one shape. The verdict does not change: per forecaster and season
over all the run's paths, pooled as before, and on the grid those paths vary the league as well as
the seat and the draft. A pair on a grid adds the **by-axis table** (`by_axis`): for each cell, each
axis and each of its values, the paired change's mean, standard error and paths for every metric. No
verdict reads it; it is a description, not a test, the paths behind a value are few, and an axis's
values sit on nearly but not exactly even seats. The dry run times one path on the grid's largest
draft (fourteen teams of fifteen) with no add limit, so its estimate errs long; a full-grid run on
real seasons is far over an hour, and the guard's rule stands: it is announced and starts on the
user's word. `validate` stays on the fixed shape and says so.

**A draft that cannot be filled.** A draft takes the teams times the slots that are not held.
`cli.short_drafts` finds each draft of the run's shapes that may not fill: the season's draftable
players on the cell's forecaster are fewer, or under a table an arm's seat's own board (the
players its forecaster projects) is. Rivals could take every player on that board, so it is held
to the whole draft's need, and a draft refused on it might have filled; the pool's and a rival's
board are exact. A run that names a shape (`--grid full`, `--league`) is refused on any of them,
by name, before any path. On the fixed shape a short draft is played as it always was (the
made-up folder's 85 projected players fill seven or eight spots a seat; the pins rest on it),
and the run prints it and records it (`league.short_draft`).

**What a run records.** The `league` block: the grid's name, its axes, its shapes in order, the
visit rule in a sentence, each path's shape index and turn, the short drafts, and the league
rules (`rules`: the scoring, the points table or null, the held slots, and in a waiver run the
waivers, the wait and the waiver rule, `waiver_rule` (PR Fc), in a FAAB run the budget and the
rivals' bid scale, and in a categories run the head-to-head format, `h2h`; a points run adds
`points_note`, what its metrics are, and its season scale's note says what the gain is there; a
FAAB run adds `faab_note`, how the bids are made, and that the live rule's flags are not modelled;
a run that counts every category adds `h2h_note`, how its standings rank; a run under continuous
waivers adds `waiver_rule_note`, that every add is a claim and how the morning decides it, and in
a FAAB run its `faab_note` says, in the one clause that differs, that every add is bid on). Beside `executions` every replay records its `measure`, what
the format gives a seat that weighs (**The state and the policy**). A pair's
`seat.by_path` is each path's seat (on the fixed shape, as before), and since PR trace its
`by_path` is each path that stands with arm A's and arm B's outcomes on it, by season and
forecaster: what a trace of one path checks itself on. It adds a key and moves no outcome, so
`replay_version` did not move (the lead's decision); a record written before it has none, and
every reader takes a record with it or without it. The knob reads table is one
per arm, as before: no axis of the grid changes what a seat reads (`policy.Shape`), and a test
says so.

**The finish measures** (PR measures). Rank, playoff odds and title odds are coarse, and they
ride on the draw of the schedule and the bracket. So since PR measures each cell of a pair's
record keeps two finish measures beside the five outcomes. They sit under the cell's own
`finish`, by arm (`a`, `b`) and as the difference (`difference`, B less A), each a mean with its
SE and count over the paths that stand. The record's top-level `finish` names them in words in
the run's league units (`cli.finish_words`). Both are read from each path's own weekly totals
and standings (`league.finish`, from `VariantResult.totals`), so no season is played otherwise.
- **`all_play`** (`league.all_play`). Each regular week, the seat's week is scored against every
  other team's, as a matchup is, and averaged over those teams; then averaged over the regular
  weeks. In a one-win league it is the share of those matchups the seat wins (a tie half); in a
  points league the same on fantasy points; in a league that counts every category, the
  categories it wins in one matchup (a tie half). It reads every team's week, not the schedule's
  pairs, so whom the schedule drew does not move it.
- **`playoff_margin`** (`league.playoff_margin`). After the regular weeks, the seat's standing
  measure less the line's, in the standings' units: its category wins in a league that counts
  every category, else its matchup wins (a tie half).
  - When the seat is in, the line is the first team out; when it is out, the last team in.
  - So the margin is above 0 for a seat clear of the line, below 0 for one short of it, and 0 for
    one level with it (the tiebreak decided).
  - A league with no line (no playoff team, or every team in) has none.
- **Expected title** is not recorded. The title is one draw of the bracket, and an exact
  expectation would need each round's odds, which no path holds; any model of them would not be
  exact.

What does not move:
- The screens and the tunes still search on their measure. No verdict and no default reads the
  finish measures.
- The five outcomes, `by_path` (and so a trace's check), the paths' distinctness, the by-axis
  table and a room's record are as they were.
- A screen's record takes only a cell's `difference`, so it gains nothing.
- The finish measures add keys and move no outcome, so `replay_version` did not move, as with
  `by_path` (the capability log dates them: mark `pr-512`, kind `measure`).
- A record written before them has none, and every reader takes a record with or without them.

**Adds by week, and the finish by path** (PR records). Two keys more in a pair's record, so the
rivals' rate can be read against the price book from the record itself, and a pooled SE of a
finish measure over seeds is exact:
- **`counts.adds_by_week`**, by season and forecaster (`cli.adds_by_week_of`):
  - `weeks`, the league's own weeks the season played, Monday to Sunday, and `days`, the
    simulated days of each. A replay plays from the Monday on or before its opener
    (`state.weeks_from`), so each of its weeks has seven days and its first holds the opener
    and the days before it. The book's whole weeks begin at the first Monday on or after a
    league's first claim, and on the table on the box every league's first claim falls in the
    opener's week: so the book's weeks are read against a record's second to fourth weeks,
    not its first three;
  - `start`, the season's first simulated day;
  - for each arm (`a`, `b`), `seat`, its seat's adds in each week, and `rivals`, the mean of its
    rival teams' (None with no rival), each the mean over the paths that stand.
  - The adds are the ones the weekly cap and `adds_per_week` count (`counts.Tally.by_week`): an
    add landed on a morning counts in the week of the day before, in a same-day league in its
    own day's. So over a season's weeks their mean is the counts' `adds_per_week` and their sum
    its `landed` (with any adds made before day one in their week). The book counts a win on
    its claim's date, so a Monday morning's landing is the book's new week and the record's
    ending one.
  - It is not a list a path: the record grows by six lists a season and forecaster.
- **`by_path`'s `finish`**: on each path that stands, each arm's `all_play` and
  `playoff_margin`, beside its five outcomes (which do not move, so a trace's check does not).
- No figure moves, so `replay_version` did not move (as with `by_path` and the finish
  measures; the capability log dates them: a mark of kind `measure`). A record written before
  has neither, and every reader takes a record with or without them.
- A screen's and a tune's pair files are pair records, so they keep both keys too. The screen's
  and the tune's own records take only a cell's difference, so they gain nothing, and a room's
  record is as it was.

**The league rules** (`shapes.LeagueRules`, PR D4c, PR Fa, PR Fb, the format PR). How the run's
league scores, what it holds, how it waives and how its standings count: one set for every path of a run, never an axis of the grid. The grid is the user's ruling
and its order is part of every record; as axes they would multiply it by twelve (two scorings,
six sets of held slots); a week in a points league and one in a categories league are different
quantities, and one verdict pooled over both would mix them; and the knobs they exist for are
read in one kind only (a run that asks about `plan_floor_points` is a points run).

- **The scoring** (`--scoring categories|points`, default `categories`). A points league scores a
  line on its table, a stat's points per unit (`--points pts=1,reb=1.2,...`: each key a stat of a
  line, a stat left out scoring nothing; a table that scores nothing is refused). Without
  `--points` the table is ESPN's published default for head-to-head points leagues: points 1,
  threes 1, field goals made 2 and attempted −1, free throws made 1 and attempted −1, rebounds 1,
  assists 2, steals 4, blocks 4, turnovers −2. It is a platform's default, a working default the
  user may replace. The draft values players by fantasy points (each seat's own board under a
  table too), a week is one result on the week's points, and the standings break a tie on points
  for ("The league"). A seat that weighs its moves (the exact and the surrogate tiers, a mirror
  rival) reads a week as the live build does: its odds are on fantasy points alone, each
  opponent's projected week carries its fantasy points and their spread, and the week so far is
  each side's score, the sum the standings count. PR 2b's move problem gave the opponents' weeks
  no table, a gap only a points league reaches: every week looked won and no move gained, so
  those seats stood still until PR D4c filled it. No new metric: `category_wins` is the week's
  one result (a win, a half, nothing), so it equals `matchup_wins`; the verdict's rule is
  untouched.
- **The held slots** (`--held IL=2,IL+=1`): `IL` 0 to 2 and `IL+` 0 or 1, after the bench; `NA`
  is refused. The draft takes the active spots only, so a held slot starts the season empty; a
  short draft's rule is unchanged, and under points the draftable players are the same players
  in another order.
- **The waivers** (`--waivers none|priority|faab`, default `none`; `--waiver-days N`, 1 to 7,
  default 2, named only with `priority` or `faab`). Below, "The waivers".
- **The waiver rule** (PR Fc, `--waiver-rule dropped|continuous`, default `dropped`, named only
  with `priority` or `faab`): which adds are claims. `dropped`, a dropped player's in his wait,
  every other add a free agent's; `continuous`, every add. The run's, never an axis of the grid,
  as the waivers themselves. The label says `continuous waivers` and leaves the default unsaid, so
  today's labels hold. Below, "Continuous waivers".
- **The budget and the rivals' bids** (PR Fb, named only with `--waivers faab`): `--budget`, the
  whole dollars each team starts with, 1 to 1000, default 100; `--rival-scale`, what a market
  rival's bid is multiplied by, above 0, default 1; `--rival-bids assumed|book` (PR Fd, default
  `assumed`), whether a market rival bids by the assumed form or on the price book ("The rivals'
  book"), refused by name without `--waivers faab` and when no book is on file. All three are the
  run's settings, never axes of the grid. The label says `on the book` and leaves the default
  unsaid; a FAAB run's league block records `rival_bids` either way. Below, "FAAB".
- **The head-to-head format** (the format PR, `--h2h one_win|each_category`, default `one_win`,
  refused by name with `--scoring points`: a points league's week is one result already). One
  win per matchup, or every category ("The league"). It is the run's, never an axis of the grid:
  a sweep over both formats is two runs. The label says `every category counted` under
  `each_category` and nothing under the default, as it says nothing of a league without waivers,
  so today's label is unchanged. The format moves the standings and the seats together: a seat
  that weighs weighs the format's measure (**The state and the policy**), so no run can name
  the mix every replay played before it (one-win standings, seats on expected categories).
- **The default** (`shapes.PLAIN`): the nine categories counted one win per matchup, no held
  slot, no waivers. With nothing named nothing moves: a replay's record equals the one before PR
  D4c key for key, apart from `league.rules`, the version and its reason (the claim counts and
  the waivers' keys in `league.rules` are a waiver run's only, PR Fa; the bid counts, the
  budget's keys and `faab_note` a FAAB run's, PR Fb, and a run by priority records as it did
  before; since the format PR a categories run's `league.rules` names its format, `one_win` by
  default, and `h2h_note` is an `each_category` run's; since PR Fc a waiver run's `league.rules`
  names its waiver rule, `dropped` by default, and `waiver_rule_note` is a continuous run's: with
  the rule not named every other key, `faab_note` among them, is as before, byte for byte, and a
  test pins it). A run that names rules prints one line
  with them, and the no-peek check and the dry run say them too. `validate` takes none of the three:
  it plays the fixed shape, the nine categories and no held slot, and says so; it takes `--h2h`
  (the format PR), one win per matchup by default. Since the format PR a seat that weighs moves
  under the default, which it weighs in the matchup's odds; under `--h2h each_category`, and in a
  run whose seats weigh nothing, the figures are the ones before it.

What a replay with them does not model, each plainly:

1. **A replay hears one status, `O`.** An absence is heard its lag after it begins and until its
   told return. `IL` and `IL+` both accept `O`, so in a replay an `IL+` slot is one more `IL`
   slot. Nothing is ever heard as questionable or game-time.
2. **Every absence is heard that way**, a single missed game too, so a held stint can be a day
   long. The counts (`held_stints`, `held_days`, `forced_drops`, `held_refused`) say how many and
   how long.
3. **Who uses a held slot:** a seat on the exact or the surrogate tier, a mirror rival, and,
   since PR rivals, a `market` rival whose block names `held` ("The other seats"). The ranking
   tier queues one plain swap and never holds a player, and a static rival makes no move. A
   `market` rival without `held` swaps on its view and never holds a player either, so a league
   of such rivals with held slots is one where only the arm's seat uses them. A rival with
   `held` holds only on a day it draws a move, only a player out for a week or more, and never
   activates him early: he comes back the morning his status no longer fits the slot.
4. **Gate five has never seen such a league.** `validate` plays the fixed shape, nine categories,
   no held slot. What the surrogate tier does in a points league or with held slots rests on a
   gate that did not test it.
5. `stash_threshold` is read since PR G ("The stash threshold and the morning a held player comes
   back"): a replay hears every absence as `O` with a told return, so an absent player of a seat
   is a returning player to the engine while he is told back inside the season and is worth
   something then. Without waivers a dropped player is on the wire the next morning, held or
   not; with them he waits ("The waivers").
6. The points table is the run's, and the default a platform's; a league's own table is given
   with `--points`.
7. **What the executor sees since PR G, and what it still does not.** When a cleared held player
   comes back over the spots, the player who leaves is the one the seat's plan charged
   (`policy.sends_of`, `moves.comebacks` on the seat's problem), checked by the world
   (`policy.arrive`): the keep rule and the stash threshold reach the morning through the seat's
   choice, and in the plain case (everything the seat means to queue is queued, the set's
   moves and the plan's steps due alike since PR E, and the charged player is on the roster)
   the seat's queue lands on the roster it was planned on. A seat that
   names none (a static, a market or a ranking seat), and a name that is not on the roster, get
   the rule before: the least valuable active player by the day's per-game values, him included,
   a tie broken by the id as text as the engine breaks it. Still not seen, each plainly:
   - **the day's choice of an activation's drop** (`moves.choose_activation`, #360), which the
     simulator never calls: it chooses only for a player already cleared in the problem, and the
     morning has brought every such player back before a seat decides; live's objective and its
     season-guard figure for that choice are not in the engine's library (`season/`). So the
     plan and the morning both hold the engine's fallback, its weakest of those the keep rule
     and the threshold leave, where live would choose among them;
   - **the day he comes back**: the engine dates a return by its own reading (an `O` is back
     next Monday, or on his return date when later), the world brings him back the morning after
     his told date. The name is used on the world's morning, whatever day the plan gave it;
   - **an add with no drop queued for the morning a held player comes back** meets the morning's
     order: he takes the open spot first and the add is gone;
   - **the plan can charge a queued move's own add** (the set's, or a plan step's for an arm
     that executes its plan or takes the queue's rule), who is on the roster the plan weighs
     and not on the one the morning finds (the adds land after the returns). He has not
     arrived when the held player returns, so the name is not on the roster and the morning
     falls to the rule before: the least valuable active player leaves, who may be another
     than the plan charged, and may be a queued move's drop (that move then finds its drop
     gone, counted in `gone`). No rule of the seat's own is written for it;
   - **the queue can land less than the seat meant.** The names are made with everything the
     seat means to queue that can land together made (a step that takes the add or the drop of
     an earlier move of the list is left out: the executor queues one move an add, and a second
     move of one drop finds its drop gone); the queue then keeps what the day's cap, the week's
     adds and the claim rules allow. On a day they cut the list the name is the engine's charge
     on a roster the morning does not find (it can be the returning player himself, where with
     the queued moves alone another would go; and where a claim rule cuts the set's move, a
     plan step of the same drop can be the one queued, the names made with the set's);
   - **the season's last week**: no `O` is named there ("Whose date", above), so a held player
     told back in it comes back to the rule before.

**The waivers** (`policy.clear_waivers`, `policy.queue`, PR Fa). Under `--waivers priority` a player
who leaves a roster on the morning of day `d` (a seat's drop, a churn's held drop, a drop the world
forces) is on waivers until `d` plus the waiver days, his clear date, and nobody adds him as a free
agent before it. The draft's leftovers and a player who enters the league are free agents at once: a
free agent lands the next morning (the same day in a same-day league), a contested one by the day's
rotation. An add of a player on
waivers is a **claim**: it waits for his clear date, and its drop and its held-slot moves are made
only if it is won, but for a churn on a claim: its held player leaves the next morning, won or not,
as the autopilot drops him on his own before the claim (which is why the engine offers a churn on a
claim only when the held player is worth nothing net of his return). **The morning's order**, in
every waiver league (`run.simulate`; Fc's review): first each team's cleared held players come
back, its active roster is trimmed to its spots and the held players its churns' claims drop
leave (`policy.arrive`); then the claims due are decided (`policy.clear_waivers`); then the rest
of yesterday's queue lands (`policy.land`). A claim so meets the roster its team has that
morning: a trim cannot take the player just claimed (it takes its weakest before he comes, and
a claim whose drop it took fails), and a churn's claim finds the slot its held player leaves.
Until Fc's review the claims came first, which let both happen; it moved only a league with held
slots, on a morning a held player came back or a churn's held player left. On the clear morning
the claims on him are decided by rolling priority: the team with the best
priority that still has a claim open that morning wins its first (in the order it placed them) and
goes to the back of the order; every other claim on that player is lost (no drop, counted as lost);
repeat until no claim is open. A player nobody claimed is a free agent from that morning. A won
claim its roster cannot take (its drop gone, no active spot open) fails, is counted apart from a
lost one and among the moves gone, and the player goes to the next claim on him. The first order is
the reverse of the draft's. The executor mirrors the autopilot's claim rules in its own code
(`READD`, a claim on a player the team dropped who still waits; `DROP_CLAIMED`, a move whose drop an
open claim takes; `ALREADY_CLAIMED`, a second claim on one add; `NO_ADDS`, a claim whose week has no
add left, the claims in flight counted), and the daily cap counts claims and free agents alike. The
seat's problem is built as the live build builds it: a candidate on waivers takes effect on his
clear date and is among `claims` (a churn on one only when the held player is worth nothing net of
his return), and the seat's claims in flight are folded in (`moves.with_pending`, as the live build
folds the queue's open claims). A market rival's pick may be a claim; its rate and view do not
change, and in a waiver league it picks among what it may add and drop (limit 4). The payload names
the model (`executions`), the audit holds two more rules and the counts count the claims (below).

What the waivers do not model, each plainly:

1. **Under the default rule a claim is charged to the week of the day before it lands.** Yahoo
   charges a claim to the week it clears in. They agree except on a Monday clear, which the
   simulator charges to the week before, as the engine's plan does under that rule: its add
   windows are shifted a day for a move that lands the next morning, and it shares them with the
   claims. A same-day league charges a claim to the week it clears in, as Yahoo does: its windows
   are the weeks' own days, as live's, so the plan weighs a Monday clear against the new week,
   and the executor and the morning charge it there too (**A league whose adds play the same
   day**, the lead's decision). Under continuous waivers the rule moves nothing and this limit
   stands.
2. **The first order is the draft's reverse**, and a league that sets its own (last season's
   standings, a continual list) is not read. A failed claim keeps its team's place.
3. **A budget and bids** are FAAB's, below.
4. **Rivals claim on their own rules.** A market rival claims its view's best when he waits (or
   one of its best few, `among`, PR Fd).
   Its pick is the best player it may add, not one it already claims and not its own drop still
   waiting, and its drop the weakest it may drop, not one an open claim of its takes: the
   executor would refuse either (`ALREADY_CLAIMED`, `READD`, `DROP_CLAIMED`), and the rival would
   idle while its claim waits. Without waivers its pick is the pool's best and its weakest, as
   before. No rival is fitted to a league's claims: its rate and `among` are the arm's, set by
   hand against the book (PR Fd).
5. **Waivers run at one clear time, the morning.** Game-time waivers (a player locked until his
   game ends) and a clear time read from a league are not modelled.
6. `validate` plays the fixed league without waivers.
7. **Only a dropped player is claimed**, with the rule not named; under continuous waivers every
   add is a claim (below).

**FAAB** (`--waivers faab`, `policy.clear_waivers`, `policy.queue`, PR Fb). The wait, the claims and
the executor's claim rules are as by priority. Each team starts the season with the budget
(`--budget`, default $100), and its dollars left are on the state (`SimState.dollars`). A free
agent costs nothing: only a claim carries a bid. A bid is sealed when its claim is placed and
clamped then to its team's dollars left that day; the bids of its claims still open are not taken
out, as the live queue clamps to the budget the league reports (`season_queue.budget_of` returns
the team's FAAB balance as Yahoo gives it, and nothing there subtracts the bids in flight). On the
clear morning the claims are decided one at a time: the highest bid first, a tie by waiver priority
(best first), a team's own claims in the order placed. A claim whose player is gone is lost; one
whose roster cannot take him (its drop gone, no active spot open) or whose team's dollars left are
below its bid fails, and the player goes to the next; otherwise it is won, the team pays exactly
its bid and the claim is made as by priority. The order rolls (the winner to the back) only when
the win broke a tie, another claim on him open with the same bid. That is a working default: a
league may set it otherwise (rolling on every win, or never). The payload names the model
(`executions`: `free_agents_next_day_claims_by_sealed_bids`).

Who bids, and how:

- **The seat on the exact or the surrogate tier, and a mirror rival,** bid as the live queue bids:
  `autopilot.bid_of`, called through `sim/engine.py` with `typical_gain` and their constants, never
  copied. Its six inputs:

  | input | here | live |
  |---|---|---|
  | `gain` | the move's own gain on the judging horizon from the seat's own solve: the set's value less the set without it (`policy.gains_of`), on the engine's evaluator without the season term; a streaming plan's step beside a set, its week increment (`stream.step_gains`); a step of the plan the queue took (an arm that executes `queue`, PR E), its score at the queue's weight (`plans.step_score`, `policy.step_bids`) | the logged gain on `three` (`marginal`, the same difference); a plan step's score, its week increment plus the queue's weight times its three weeks' increment (`plans.step_score`) |
  | `typical` | `typical_gain` over the gains of the moves the seat recommended in the last 14 days, today's included: the plan floor until ten (the engine's, `stream.floor_of`: the knob, or in a one-win league its own floor in the matchup's odds, the format PR) | `typical_gain` over `season_queue.recent_gains`, the last 14 days' recommended three weeks' sets, today's included |
  | `budget` | the seat's dollars left that day | `season_queue.budget_of`, the league's FAAB balance |
  | `flag` | none: the live rule's flags are not modelled, and the payload says so | the day's flag on the player |
  | `sizing` | the arm's `faab_sizing` | the knob |
  | `availability` | `W` for a claim; a free agent places none | the player's mark (`W`, or `FA`, which bids $0) |

  Live scores a step as its week increment plus the queue's weight (`plans.THREE_WEIGHT`, the
  `three_weight` knob) times its three weeks' increment. An arm that executes `queue` bids a
  step of the plan it took on that score, at its own `three_weight` (PR E, **The queue's rule**);
  a streaming plan's step beside a set is the simulator's own arm, not the queue's, and bids on
  its week increment alone (below). The decision carries what its claims bid on
  (`policy.Basis`): the bid is set in the queue on the state's dollars that day, so two arms
  still share a decision while their states agree (and, for a seat that reads the week, their
  view of the week: **The decision's key**). An arm that names a `bid` block bids by the
  bid policy in place of this rule ("The bid policy", below, PR F2); an arm that names none
  bids exactly so.
- **The ranking tier** holds no gain in the engine's units (it ranks by per-game value) and bids
  $0. Its claims go by priority among the $0 bids.
- **A market rival** bids by an assumed form (`--rival-bids assumed`, the default) or on the
  price book (`--rival-bids book`, PR Fd, below). The assumed form is
  `round(rival_scale × gain ÷ typical × noise)` whole dollars, half up, clamped to its dollars
  left, where `gain` is its move's gain on its own view (the add's market value less the drop's),
  `typical` the median of every market rival's moves' gains in the 14 days before today (pooled
  over the rivals, today's left out, so the order the rivals decide in moves nothing), its own
  gain until there are ten (a bid of `rival_scale × noise`), and `noise` uniform on [0.5, 1.5) from
  the path's draw for its team and day, drawn after the pick (so nothing else it draws moves). The
  form's parameters sit in one place (`policy.RivalBids`), so a fit replaces them and not the
  world. `--rival-scale` sweeps it: a result whose sign flips across 0.5, 1 and 2 depends on how
  the league bids, which the simulator does not know.

  **On the book** its bid is `round(rival_scale × budget × Q(u))` whole dollars, half up, clamped
  to its dollars left (`bids.book_bid`), where `Q` is the book's quantile over its prices (the
  least share at or below which a fraction `u` of the rivals' winning bids falls) and
  `u = (below + U) ÷ (n + 1)`: `below` counts the market rivals' moves of the 14 days before
  today whose gain on the view is under this move's (the pool `typical` is read from, today's
  left out), `n` how many there are, and `U` the rival's draw on [0, 1) for its team and day,
  the one draw a claim the assumed form takes too (it takes `0.5 + U`). Until there are ten such
  moves, `u = U`. So a bigger move than the fortnight's usual bids higher on the book, and the
  book's spread is kept whole while the gains of one fortnight are like the next's ("The rivals'
  book", item 8, says when they are not). The prices travel with the run's rules and are never
  recorded but by the book's hash; `--rival-scale` multiplies the price as it multiplies the
  assumed form, and the seat's bids do not change.
- **A static seat** never claims.

In a FAAB run `faab_sizing` is read by a seat that bids, and the plan floor of the league's scoring
by the same seats (the typical gain on the three weeks until ten moves; not on an arm whose
`bid` gives the three weeks no weight, "The bid policy"); in a one-win league that floor is the
engine's own and `plan_floor_cats` is read by nobody (the format PR). The audit holds the bids to three rules in
place of `claim_priority` and the counts count the dollars (below).

What FAAB does not model, each plainly:

1. **The rivals' bids are assumed**, their form and their typical gain alike, unless
   `--rival-bids book` names the price book, whose limits are its own ("The rivals' book"). The
   counts of what the seat paid above the next bid and fell short by are the world's
   knowledge of every bid: no seat reads them.
2. **Flags are not modelled**: live, a flagged player's bid is raised by its flag's factor; here
   no player is flagged.
3. **Only a dropped player waiting his days is bid on**, with the rule not named. A free agent
   lands the next morning (the same day in a same-day league) at $0, contested by the day's
   rotation. Under continuous waivers every
   add is a claim and is bid on (below).
4. **The order rolls only on a tie** (above), the first order the draft's reverse.
5. **No pacing, cap or shading unless the arm names them.** An arm without a `bid` block bids by
   the live rule, which has none; they are levers of the bid policy (below, PR F2), each off by
   default.
6. **A streaming plan's step beside a set bids on its week increment** (`execute_plan` under
   `three` or `weighted`): no queue weighs it, so no weight is its. A step of the plan an arm
   that executes `queue` took bids on its score, as live (PR E).
7. `validate` plays the fixed league without waivers.
8. **A one-win league's bid has no live rule.** Live, the one league that counts one win per
   matchup never enters the queue, and the queue's floors stay in categories
   (`docs/AUTOPILOT.md`, #412). Here its gain is the matchup's odds and its typical gain until ten
   moves the engine's floor in odds, a working default (the format PR).

**Continuous waivers** (`--waiver-rule continuous`, with `--waivers priority` or `faab`, PR Fc).
The nine public leagues of the winning-bids table run them (the master, #172, 2026-11-17): every
unowned player is on waivers at all times, so **every add is a claim**, and no add is a free
agent's. The draft's leftovers and a player who enters the league are claimable from the first
morning, with no wait. A claim is placed today and decided on the morning its player clears: one
on a player nobody dropped lately the next morning (the daily run), one on a dropped player on his
clear date, the drop's morning plus the waiver days, as above. The next-morning landing and the
day's rotation decide nothing. The clear morning (`policy.clear_waivers`), once the cleared held
players are back, the rosters trimmed and the churns' held players gone (the morning's order,
above; under the rule nothing else lands, so a claim meets the morning's roster), decides every
claim due that morning in one pass, the claims on a free agent and on a dropped player alike, by the
league's waivers as above: by priority the best priority with a claim open takes its first and
goes to the back; by FAAB the highest bid first, a tie by priority, the winner paying its bid, the
order rolling only on a tie. Won, lost and failed mean what they mean above, a claim's drop and
its held-slot moves are made only if it is won, and a churn's held player leaves the next
morning, won or not. The executor's claim rules (`READD`, `DROP_CLAIMED`, `ALREADY_CLAIMED`,
`NO_ADDS`) apply to every add, the daily cap counts claims as before, and a claim is charged to
the week of the day before it lands (one placed on a Sunday on a player nobody dropped lands
Monday and spends the ending week's adds, as a free agent's add made that Sunday did).

- **The seat's problem** (`policy.problem_of`): every candidate is among `claims` and takes effect
  tomorrow, or on his clear date when later, as the live build marks the wire in such a league:
  every entry of the live queue in the nine leagues is a waiver entry. So the engine offers a
  churn (an add dropping a held player) on any add only when the held player is worth nothing net
  of his return (#221): a lost claim then costs nothing.
- **The bids**, in a FAAB run: every add carries one. The seat on the exact or the surrogate tier
  and a mirror rival bid by the live rule (`policy.live_bid`, the mark `W`), the ranking tier $0,
  a market rival by the assumed form (`policy.rival_bid`) or on the book (`bids.book_bid`),
  drawing its noise on every pick since every pick is a claim (with the rule not named it draws
  only on a pick on waivers, as before).
- **A market rival's pick** is among what it may claim, as in a waiver league. **A static seat**
  never claims.
- **The record**: `league.rules.waiver_rule`; `executions` names the model,
  `claims_only_by_priority` or `claims_only_by_sealed_bids`; the league block's
  `waiver_rule_note` says every add is a claim and how the morning decides it, and a FAAB run's
  `faab_note` says so in its clause on which adds are bid on. The dry run and the no-peek check
  print the rule with the others. The reads table is unchanged: no knob gains or loses a reader,
  so `policy.Shape` does not carry the rule.
- **The audit** holds what it holds by the league's waivers, and `claims_only` after them
  (below). **The counts** gain no key: the claim counts cover every add, so `landed` equals
  `claims_won` and `gone` equals `claims_failed` (no free agent's move is lost); no count is
  always zero.

What continuous waivers do not model, each plainly (the brief's working defaults):

1. **A player nobody dropped clears the next morning**, at the daily run; no league's clear time
   is read, and game-time waivers are not modelled.
2. **The draft's leftovers wait no days**: they are claimable from the first morning.
3. **The order** rolls as above, the first order the draft's reverse.
4. `validate` plays the fixed league without waivers.

**A league whose adds play the same day** (`--lineup-from today`, `Setup.same_day`, PR today).
Yahoo names a league's daily lineup rule "Daily - Tomorrow" or "Daily - Today", and the engine
reads it as `lineup_from` (`season.state.SeasonSettings`). Until this PR every simulated league
played the first: a free agent's add decided on a day landed the next morning, and the player's
first line for his new team was that day's. That is the public leagues' rule, where every add is a
claim that lands at the overnight run. A league of the other rule adds a free agent the same day,
before his game, so a run may now name it: `--lineup-from today` (the default, `tomorrow`, is the
rule above). It is a rule of the league, the same for every seat and every season of a run: the
seat, the rivals of each kind (market, mirror; the ranking tier's swap and a static seat's
nothing alike) and every path.

- **A free agent's add** decided on day d lands on d, before the day's lineups: the player is on
  the roster, may start, and his line of d is his new team's; his move's drop leaves at the same
  moment, his held-slot moves are made then, and the drop's line of d is nobody's.
- **A claim is as before**: a player on waivers is added on the morning his claim is decided, his
  clear date. Under continuous waivers no add is a free agent's, so the rule moves nothing there:
  the season is the default rule's, day for day, and the record says so (below). It is not
  refused.
- **The week's adds**: a move counts against the week its day falls in, with no shift. An add
  made on a week's last day plays that day and spends that week's adds, and a seat at its week's
  limit sends none.
- **Two seats on one free agent the same day**: every seat decides on the morning's wire and
  none sees another's add of the day; the day's adds land in the day's rotation (the morning's
  order), so the first gets him, and the other's move is lost (counted in `gone`) and its drop is
  kept.
- **A plan's step dated today** (the streaming plan beside the set, the queue's rule's plan) is
  sent and lands today; a later step on its day, as before.
- **The tiers**: the surrogate's pool and the ranking tier count a candidate's games this week
  from the day he would first play, today.

The seat's problem is the live build's (`api.season_moves.build`). Live never reads the lineup
rule when it builds a move problem: a free agent's `effective` day is the problem's first day
(today, or tomorrow once the day's games began), a waiver player's the later of it and his clear
date, and the weekly add windows are the weeks' own days. Under `today` the simulator's
`problem_of` is that build: a free agent effective today, a claim on his clear date (or under
continuous waivers the next morning, as before), each week's window its own days. Under the
default rule a free agent is effective tomorrow and each window is its week's days shifted by one,
which is that rule's version of the same charge. A claim is charged where the problem weighs it,
under both rules: under the rule to the week it clears in (the lead's decision, a working default
the user may reopen), so a claim that clears on a week's first morning is the new week's in the
problem, in the queue's `NO_ADDS` test (the adds landed in that week and its claims in flight)
and in the morning's charge; under the default rule to the week of the day before it lands, as
before (the waivers' limit 1).

**The day under the rule**, in order (the default rule's day is the same without step 3, its free
agents landing at step 1 of the next day, and its week starting over after that landing):

1. The morning: on a Monday the week starts over first. Then the claims due are decided and the
   held players who cleared come back, as before, charged to today's week: a claim that clears
   on a Monday is the new week's first add, and a held player's return is no add. No free
   agent's add waits from yesterday.
2. The seats decide, each on the morning's wire, and queue: a free agent's add for today, a claim
   placed as before.
3. The day's free-agent adds land, team by team in the day's rotation, with the held-slot moves
   they need and their drops (a drop goes on waivers in a waiver league); charged to this week.
   An add that needs an active spot and finds none is lost, as at the morning's landing, so the
   landing forces no drop.
4. The lineups are set on the rosters after the landing (a split seat's on its table read on
   them).
5. The audit reads the day (below), then the day's lines are scored.

**The record**: `league.rules.lineup_from` when it is `today` (a run of the default rule records
the keys it did before); the label says "a free agent's add plays the same day"; `executions`
has a name of its own for each kind, `free_agents_same_day`, `..._claims_by_priority` and
`..._claims_by_sealed_bids` (under continuous waivers the claims' own names); the league block's
`lineup_note` says what the rule does and does not model, or under continuous waivers that it
moves nothing. The dry run and the no-peek check print the rule with the others. The screen and
the tune take the flag as a world flag, and a same-day league is another league kind
(`league_kind`): a screen played under one value is refused to a tune under the other. A
screen's or a tune's world records the flag only when it is named. The decision's key and what a
run shares hold nothing new: the rule is the setup's, the same in every season of a run.

**The audit** holds a same-day league to `lands_same_day` in the place of `lands_next_day`
(below), and its claim rules (`claim_priority`, `bid_order`) hold each winner to its roster after
the morning, before the day's landing (`audit.Day.decided`): a team may win a claim in the morning
and drop that player the same day for a free agent (a market rival's drop is its weakest, which a
player it took among the best few can be), where under the default rule that drop lands the next
morning, after the audit has read the claim's day. A run without the rule reads the day's state as
before. **The counts** gain no key: `landed`, `gone`, the claims' and the held stints' are true
as before, a same-day add counted on the day it lands.

What the rule does not model, each plainly (the brief's working defaults):

1. **A game's tip-off time.** Every add of the day plays that day; on Yahoo a player whose game
   has begun cannot be started, and an add made after it plays from the next day.
2. **The hour a manager acts**: every seat decides in the morning.
3. **News that arrives between the morning and the tip**: a seat decides on what it heard that
   morning.

**The bid policy** (`sim/bid_policy.py`, `policy.with_bid`, `policy.queue`, PR F2). The live rule
reads one horizon, never paces, never looks at another team's dollars or at what claims have cost
in the league, and clamps only to the dollars left. An arm's spec may name a `bid` block, which
makes its seat's FAAB bid one of a family of rules whose default member is the live rule, so two
arms can differ in how they bid and a verdict says which finishes better. Every key is optional;
an unknown key or a bad value is refused by name, as a field is:

| key | default (the live rule) | what |
|---|---|---|
| `week` | 0 | the weight of the move's gain on the week, 0 to 1 |
| `season` | 0 | the weight of the move's gain over the rest of the season, 0 to 1; the three weeks take the rest, `1 − week − season`, so the two sum to at most 1 |
| `pace` | none | `{k, shape, reserve}`, all three named: bid up when ahead of a spending path, down when behind (`k` 0 or more, `shape` above 0, `reserve` 0 or more and below 1) |
| `routine` | 0 | what a claim worth no more than a typical one bids: 0 or 1 dollars |
| `rival_cap` | false | never more than the richest other team's dollars left, plus one |
| `shade` | none | `{q, least}`, both named: never more than a quantile of the other teams' winning bids, plus one (`q` above 0 and at most 1; `least` a whole number, 1 or more) |

An arm that names no `bid` bids by the live rule itself (`policy.live_bid`, above), and its run is
what it was but for three new counts ("The counts"). An arm that names an empty block bids by the
family's default member, which a parity test holds to `autopilot.bid_of`'s amount over a grid of
gains, typicals, dollars and sizings, called through `sim/engine.py`
(`tests/sim/test_sim_bid_policy.py`).

The family is one pure function, `bid_policy.amount`, of the block and of one frozen value
(`bid_policy.Seen`): no file, no generator, nothing of the world. In order:

1. **The value**, in typicals: `v = Σ a[h] × gain[h] ÷ typical[h]` over the week, the three weeks
   and the season.
   - `gain[three]` and `gain[week]` are the move's own gain to the set on that horizon
     (`policy.gains_of`, on the engine's plain evaluator, as the live basis reads the three
     weeks). `gain[season]` is the season term's figure for the move (`SeasonFigure.move`, at the
     arm's `playoff_weight`); a move with none counts 0. It is the figure with no stake: an
     arm's `stake` (the guard PR) moves the term's weight inside the seat's decision, and what
     a claim bids on is the move's season figure as it is, whatever the week's stake.
   - `typical[three]` is the live rule's: the median of the three weeks' gains of the moves the
     seat recommended in the last 14 days, today's counted (`autopilot.typical_gain`'s rule and
     constants), and the plan floor until that fortnight holds ten moves.
   - `typical[week]` and `typical[season]` are the fortnight's median on that horizon when the
     fortnight holds ten moves or more. Else they are the median, by the same rule, of the
     seat's last ten moves on that horizon whatever their age, once it has made ten (the lead's
     working default, 2026-11-19: a seat that decides twice a week seldom holds ten moves in a
     fortnight, and would read no size on either). Before its tenth move there is none yet.
   - A horizon's ratio is the gain over the typical where the typical is above 0. With no typical
     yet, or one at or below 0, a gain above 0 counts as one typical (the live rule's base of 1)
     and a gain of 0 or less as nothing. That is one rule for every member, the default included
     (the lead's working default, 2026-11-19): a claim worth nothing never rides a pace. The live
     rule takes a base of 1 there whatever the gain; both are routine claims, so the default
     member's amount is the live rule's, and the parity test holds those cells.
   - A horizon at a weight of 0 is not read: the decision carries no gain for it
     (`policy.Basis.week`, `.season`) and the state keeps none of the seat's moves on it.
   - A week-plan step keeps the live value: what its claim bids on over the three weeks'
     typical. That is its week increment for a streaming plan's step beside a set, and its
     score for a step of the plan an arm that executes `queue` took (PR E). The horizon weights
     are not applied to a step. On a day a plan leads, the steps are queued and none of the
     set's moves, so every claim placed that day is a step's; the set's gains on the week and
     the season still count as the day's recommended moves in the seat's typicals, as the
     three weeks' do (`tests/sim/test_sim_bid_queue.py`).
2. **The pace**: `p = ((left ÷ start) ÷ path(t)) ** k`, `left` the seat's dollars now and `start`
   the league's budget. `t` is the share of the regular season gone on the morning the claim is
   decided: 0 on the season's first day, 1 on the first day of the bracket's first week. Up to
   there `path(t) = reserve + (1 − reserve) × (1 − t) ** shape`; from there the path falls in a
   straight line from `reserve` to 0 on the season's last day, the last morning a claim can be
   decided. On the path `p` is 1 and the bid is the live rule's; ahead of it (more left than the
   path holds) the bid is more, behind it less. Where the path is 0 the pace has no bound: a claim
   worth more than nothing (item 1's value above 0) bids every dollar left (no `faab_sizing`;
   then the caps and the clamp), and one worth nothing or less bids `routine`. A pace so far
   ahead of its path at so large a `k` that the power, or its product with the value, is beyond
   a float has no bound either, and bids the same way. With no `pace` named, or at `k` 0, `p`
   is 1 and no calendar is read. In a league whose bracket is not read the whole season is the
   regular season: the path has no straight line and falls towards `reserve` without reaching
   it (`t` is still below 1 on the season's last day), so a reserve there is dollars never
   spent, the arm's own choice.
3. **The base** is `v × p`, rounded half up. At 1 or less the claim is routine and bids `routine`
   dollars.
4. Otherwise the amount is the base times `faab_sizing`, rounded half up, as the live rule.
5. **The rival cap**, when on: at most the richest other team's dollars left, plus one.
6. **The shade**, when named: at most the `q` quantile of the other teams' winning bids of the
   season so far (the least bid at or below which that share of them falls), plus one, once at
   least `least` of them are seen. The seat's own wins are not in the pool.
7. **The clamp** to the dollars left, last, as the live rule.

Items 5 and 6 refuse only dollars that cannot be needed to win; they are no ceiling on a move's
value. Both are levers and both are off by default (the user's "no ceiling", 2026-10-22, and
ruling of 2026-11-18), and a result is reported with and without them.

**The walls.** The policy reads what a manager sees and nothing else:

- the seat's own dollars, and every other team's dollars left;
- the other teams' winning bids of the season so far, as a league's transactions page shows them
  (`SimState.won_bids`, a FAAB league's only);
- the calendar: the morning the claim is decided, the season's first day, the bracket's first day
  and the last morning a claim can be decided;
- the move's gains and the seat's own typicals (`SimState.recent`, and `recent_by` for the week
  and the season, kept only for an arm whose `bid` weighs them: the fortnight's moves and,
  where those are fewer than ten, the seat's last ten).

It never reads a sealed bid (another team's open claim), a losing bid, the price book, the
rivals' bid form, its scale or its noise, or anything of a later day. `policy.bid_seen` builds the
one value the function takes, each part only when the block reads it, and a test changes each
forbidden thing and holds the seat's bid of the day (`tests/sim/test_sim_bid_seat.py`). The
clear morning a pace reads is a date after the day the bid is sealed, so the no-peek check is
also run with a `bid` naming every key on a day a claim of the seat is waiting to be decided,
and a bid that reads that morning's lines is caught (`tests/sim/test_sim_bid_seasons.py`). The
audit's three bid rules stand as they are.

**Who reads it.** In a FAAB league: the seat on the exact or the surrogate tier, and a mirror
rival of the arm, which takes the block as it takes the arm's knobs and fields (all but the
stash threshold, PR G). The ranking tier
bids $0 whatever the block says, a market rival bids by its own rule, and outside a FAAB league
the block is named and read by nobody (`policy.bid_reads`; "What each knob reads"). The policy
changes no seat's choice of moves, only what its claims bid. One knob gains a reader: an arm whose
`bid` weighs the season reads `playoff_weight` in a FAAB league whose bracket is read, whatever
its `season_weight`, since the season's figure counts a bracket game that many times. And one
can lose its reader: a seat that bids reads its league's plan floor only as its typical gain on
the three weeks until ten moves, so on an arm whose `bid` gives the three weeks no weight
(`week` and `season` sum to 1) the floor moves no bid of a move of the set. The reads table then
says so, and the floor is read there only by an exact arm that draws and executes its week plan
(the plan's own floor, and a step's bid, which keeps the live value). A pace at `k` 0 follows no
path, so a block that names one bids as the block without it, whatever its `shape` and
`reserve`; the record still lists the block as named.

**The record.** A run whose arm names a `bid` lists it under `bid`, by the arm's key, every key of
the block with its value in force, and says what the block is beside it (`bid_note`); a run whose
arms name none has neither key. Before any path the run prints the block in words, and why its
league does not read it when it does not; a dry run and the no-peek check print the same line.

What the bid policy does not model, each plainly:

1. **Flags**: live, a flagged player's bid is raised by its flag's factor; the simulator has no
   flag, under the policy as under the live rule.
2. **Tiers in the shade**: one pool of winning bids, not one for each kind of player.
3. **Losing bids** are never seen, here as in a league.
4. **The rivals do not pace**: a market rival bids by its form or on the book whatever it has
   left (PR Fd).
5. **A week-plan step** keeps the live value, under the queue's rule too: no member weighs a
   step's week or season, so an arm that executes `queue` bids by its block's weights only on
   the days its set leads.
6. **No lever is chosen here.** No value of the block is a default or a recommendation of the
   code: the screen and the tune are real runs, on the user's word.
7. **The pace reads two days.** Its `t` is the morning the claim is decided, a date the manager
   knows when the bid is sealed; its `left` is the dollars on the day the claim is placed, a day
   or more earlier.
8. **Dollars in open bids are not set aside**, as under the live rule: each bid is set on the
   dollars left that day, and a claim its team cannot pay on its morning fails.
9. **The season's last week holds no gain on the three weeks, and on the week only for a
   finalist.** No week follows it, so the three weeks hold nothing; and the week has an
   opponent only for a seat that plays the final (**A bracket week**, PR bracket: the round's
   opponent), so for any other seat the engine values it at nothing. A seat with no season
   term that is out of the final makes no move there. Any other seat can: a finalist on the
   weighted set or under the queue's rule, a seat with a season term (`season_weight` above
   0). Its claim's gain on the three weeks is nothing, so at the default weights the claim is
   worth nothing and bids `routine`, on the path, ahead of it and where the path is 0. So in
   the last week only an arm whose `bid.season` is above 0, or a finalist whose `bid.week` is
   above 0, values a claim, and only it spends a reserve there. In an earlier bracket week a
   claim is valued on the three weeks ahead as in any week, and a pace spends its reserve on
   it; a week plan's step keeps its own value in any week (item 1 of the family). The path's
   last morning, where every dollar left is bid, is held on the pure function
   (`tests/sim/test_sim_bid_policy.py`), not in a season.
10. **Before a seat's tenth move the week's weight and the season's read no size.** A seat that
    has recommended fewer than ten moves has no typical on those two horizons, and a move that
    gains there counts as one typical whatever it gains (item 1 of the family). The weight then
    only takes its share of the claim's value off the three weeks, and a block at a weight on the
    week bids as one at the same weight on the season wherever both gains are above 0. From its
    tenth move the seat reads a size on each. Two sizes can still round to one dollar: the two
    weights then bid alike, and part only in the value their claims are sized on (`value_won`,
    a count no decision reads). On the tests' made-up seasons of six weeks a surrogate seat on
    its two days a week makes its tenth move late in the season or not at all, and never holds
    ten in a fortnight; on one found path of the command tests' league of three weeks its seat
    does hold ten in one, and there the two weights part in that value alone (no dollar parted
    on the seeds tried). A look at a real season says on which day its seat makes its tenth
    move.

**Not yet.** The ruling of 2026-11-07
makes the market rivals' add rate a parameter of the league shape, with a default written as a
number; it is not one yet. As a working default, open with the user, the rate stays what the
arm's file names (`{"kind": "market", "rate": ...}`), and a market block with no rate never
adds: the default was to come from a live league's record, the box holds no league, and a
measured figure does not go in the code. Since PR Fd the price book's `adds` says how often the
public leagues' rivals win a claim (a lower bound, "The rivals' book"), and an arm's rate and
`among` are set by hand against it and its `ours`; the rate is still the arm's, and no figure of
the book is a default in the code.

## The audit and the counts (`sim/audit.py`, `sim/counts.py`)

The policy decides and the world checks. On every simulated day of every run of every command
(a replay and the no-peek check, dry runs too), for each variant and every seat, the
rivals' included, the audit reads the day at the point the day record is taken: yesterday's queue
landed, the day's moves queued, the lineup set, the day's lines not yet read. No hook is needed;
`simulate` runs it. Its rules are a list (`audit.RULES`), each named, each a function of the
setup, the day and the same variant's day before; a later rule is one more entry.

- `roster_slots`: a roster within the league's slots, its active players within the active spots,
  each held kind within its count.
- `one_place`: nobody on two rosters, nobody on a roster and on the wire.
- `weekly_adds`: the adds charged to the week, landed and queued today, and in a waiver league the
  claims in flight charged to it, within the cap.
- `lands_next_day`: every player who joined a roster today is the add of a move the same team
  queued the day before, or of a claim it had open whose player clears today (the auditor keeps
  each variant's day before; on day one the setup's rosters stand for it, with nothing queued).
  A same-day league (PR today, `Setup.same_day`) is held to `lands_same_day` in its place
  (`audit.LANDS_SAME_DAY`): every player who joined a roster today is the add of a move the same
  team queued today, or of a claim as above; each move queued today whose add is not on the
  team's roster was lost at the day's landing (counted in `gone` there: an earlier team of the
  rotation took him, his drop had gone, or no spot was open); and a player a move that landed
  today dropped starts nowhere for that team today, so no line of his day is credited to the
  team that let him go. The audit reads the day after the landing, and the state before it
  (`audit.Day.decided`) for the day's queue.
- `held_kind`: a player placed in a held slot today is one the slot's kind accepts
  (`moves.eligible`) under the status heard today.
- `lineup`: each starter on his team's active roster and eligible for his slot, no more starters
  in a slot than the league starts, every starter's team playing that day, nobody started whom the
  seat had heard was out. The lineup is a function of the setup, the state, the team, the day, the
  statuses and the values (`policy.starters_of`): no line reaches it, and changing a day's lines
  changes nobody's starters that day.

A league whose bracket is read and has a round, which every replay's league is, is held to one
rule more after the six (`audit.BRACKET_PAIRS`, PR bracket; `audit.has_round`):

- `bracket_pairs`: on every day of a round of the bracket, the round's pairs the state holds
  (`SimState.seeded`) are the pairs the league gives from the state's totals that day
  (`league.round_pairs`, which reads no total of the round's own week), and no team is in two of
  them. A round that was never seeded, pairs another rule made and pairs that a finished week's
  totals no longer give are each a breach; so at the season's end the pairs a state holds are
  the rounds the bracket played.

A waiver league is held to two rules more (`audit.WAIVER_RULES`, PR Fa; a run without waivers
reads the six and the bracket's, and the payload lists the rules it read):

- `waiver_wait`: nobody who left a roster joins one before his clear date.
- `claim_priority`: every contested claim went to the best priority that morning (the day before's
  order replayed through the morning's decisions, a failed claim's team passed over), each winner
  then last, every lost claim's player to another team, every winner holding its player after
  the morning (in a same-day league before the day's landing, PR today), and the order after the
  morning the state's.

A FAAB league is held to the wait and three rules in place of `claim_priority`, a run by priority's
rule only (`audit.BID_RULES`, PR Fb):

- `budget_floor`: no team's dollars go below zero.
- `bid_paid`: a won claim costs exactly its bid as placed, and nothing else moves the dollars:
  each team's dollars left are the day before's (the budget on day one) less its won bids.
- `bid_order`: each player went to the highest bid among the claims open on him that could be
  taken, a tie to the better priority: every claim on a won player that stood ahead of the winner
  (a higher bid, or the same bid and a better place in the day before's order) failed; every lost
  claim's player went to another team on a bid at least its own; the order rolls only on a win
  that broke a tie, every winner holds its player after the morning (as `claim_priority` reads
  it), and the order after the morning is the state's.

A league under continuous waivers (PR Fc) is held to one rule more, after its waivers' rules
(`audit.CLAIMS_ONLY`; the rule not named reads none):

- `claims_only`: nobody joins a roster but by a claim won that morning (the morning's decisions,
  `state.resolved`); the draft's rosters stand for the day before the first. `waiver_wait` still
  holds for a dropped player, and `claim_priority`, or the three bid rules, over every player
  decided.

A breach (path, day, variant, seat, rule, what was found) voids its path: the runner records it,
the command leaves the task out of every aggregate (a replay voids a season, forecaster and
path), lists every breach and the voided tasks in
the payload's `audit` block with the rules, writes the payload and exits 3. A dry run audits its
one task and exits 3 on a breach too; the no-peek check prints the breaches of either season and
exits 3 before it reads a difference. Nothing is repaired.

**The counts.** An edge that comes from an artefact (four adds a week against rivals who never move)
shows in what happened, so every replay payload carries, per arm and pooled like the outcomes (a
seat's season, the mean over the arm's seats a path, then over the paths that stand): the moves
landed; the moves lost because the add or the drop was gone or no active spot was open; the adds
charged to each week, their mean and the share of weeks at the cap (an add counts in the week it was
made, the adds made before day one in week one); the drops forced by a returning held player; the
held-slot moves refused because the slot no longer accepted the player the morning they landed; the
held-slot stints and their days; and the starters' games played. In a waiver league only (a run
without waivers has no such keys, so its counts are as before PR Fa): the claims placed, won, lost
to a better priority and failed, and of those decided, how many had a team ahead of the seat's
when their player was decided and how many of those were lost (by priority under continuous
waivers, PR Fc, that is nearly every claim, a team being ahead in the order on almost every
morning: it is not a count of contests). In a FAAB league only (PR Fb; a
run by priority has none, so its counts are as before), after those: the dollars spent and the
dollars left at the season's end; the claims won at $0, lost to a higher bid, lost on a tie and
won with no other claim on the player that morning; the dollars won claims paid above the next
bid that could have been taken (the whole bid when there was none); and the dollars lost claims
fell short of the winning bid by. Then three for the bid policy (PR F2), for every seat of a FAAB
run whatever its `bid`, so a pair compares: `dollars_at_bracket`, the dollars left on the first
simulated day of the bracket's first week, after that morning's claims (none where no bracket is
read): did it pace; `weeks_at_zero`, the days the seat stood at $0, in weeks (0 when it never ran
dry): did it run dry; and `value_won`, the value in typicals of the claims it won, each as its
bid was sized on the day it was placed (`Claim.value`), summed, so that over `dollars_spent` it
says what a dollar bought (0 for a seat that holds no gain in the engine's units: the ranking
tier, a market rival; a claim whose gain is 0 or less on a typical at or below 0 counts 0, and
one whose gain is above 0 there counts 1, "The bid policy", item 1). A claim is "behind" there
when another claim on its player was
decided before it (the winner's, or one that failed). Under continuous waivers (PR Fc) the claim
counts cover every add, so `landed` equals `claims_won` and `gone` equals `claims_failed`; no key
is added. These counts are the world's knowledge of
every bid, not the seat's: no decision reads them. In a run where an arm names a stash threshold
only (PR G; a run that names none has no such key, so its counts are as before), after them:
`returning_dropped`, the players who left the seat's roster whom the engine read as returning
on the seat's problem the day before, a claim's drop as he was read the day the claim was placed
(null for a seat that builds no problem). In a run where an arm names its `guard` only (the guard
PR; a run that does not has no such key), after it, on the seats of the run's arms on the exact or
the surrogate tier and never a
rival's: `sets_past_guard`, the sets the seat decided that the season guard would have refused
(the engine's own guard asked about the decided set, before the day's cap and the week's adds
cut it). It is 0 for an arm on the block, by construction. For an arm with the guard off it is a
lower bound on how often the block would have turned its decision, not that number: the block
tests every set a search tries, so its search can be turned at a step and end on another set
where the set decided under `off` passes as a whole and is not counted; and on the exact tier
the week set and the week plan's steps are not asked about. It is a count of decisions, not of
the season, so the screen's "did nothing" sets it aside (`counts.APART_BY_CONSTRUCTION`): a set
decided past the guard and never queued is no difference in the season, and one that is queued
shows in the other counts. In a run where an arm names its
`stake` only, on the same seats: `stake_mean`, the mean of the week's stake `L` over the weeks
the seat played, and `stake_weeks_above_half`, the weeks `L` was above a half. They are counted
for every arm of the run on those two tiers, whichever names the field (an arm on the ranking
tier, and a static one, has no such key): `L` is a fact of a seat's season, read by the season
term only where the arm has a stake. In a run where an arm on the exact tier sets `guard_pool`
above 0 only (PR pool; a run that leaves it off has none, so its counts are as before), after
the guard's and the stake's, on each of the run's arms' seats on the exact tier and never a
rival's, over the seat's decision days:
`union_days`, the days its search took a union pool (every decision day of an arm with the
field on whose guard blocks); `union_admitted`, the adds the guard's list brought that the head
did not hold, summed (over `union_days`, their mean a day), and `union_admitted_days`, the days
it brought any; `union_taken_days`, the days the seat queued or claimed a move of its set whose
add the set took from the list and not from the head, the day's cap and the week's adds
applied: a listed add went out (a set the cap cut back to what the arm at 0 sends is not
counted; and the list can change a day's set without one of its own adds going out, which
shows in the other counts and not here); and `union_head_refused_days`, the days the guard
refused the best single move of at least one add of the head. That last one is of the best move
only: such an add can still come with another drop or inside a set the guard admits. An arm at
0 in such a run shows 0 in all five, by construction, and so does an arm whose guard is `off`.
Under the queue's rule a day has two sets, each searched among a union of its own, and the
day's figures are the two together: the adds the two lists brought and the head's adds refused
are summed over the sets, and a taken add is one of the three weeks' set's while the set
stands. A day a plan leads is never a taken day: the engine draws the plans from every
candidate's single swaps on the week beside the two sets' moves, so no step can be said to have
come from a list, and what the lists changed that day is in the plan itself (`plan_days`,
`plan_steps` and the other counts).
Four of them (all but `union_taken_days`) describe the arm's own
search, not what it played, and are declared so (`counts.APART_BY_CONSTRUCTION`), which the
screen reads ("The screen"). In a run where an arm executes
`queue` only (PR E; a run that names none has no such keys, so its counts are as before), after
every other count and in every seat's row, 0 for a seat that does not take the rule:
`plan_days`, the days the queue took a week plan instead of the three weeks' set, and
`plan_steps`, the steps of those plans queued (a free agent's add for the next morning, or the same
day in a same-day league, or a
claim placed; whether each landed is in `landed`, `gone` and the claim counts with every other
move). A streaming plan executed beside a set is not counted there. In a run where an arm names
an override (PR dynamic knobs; a run that names none has no such keys), after the queue's, on
every arm's seat whatever its tier and on no rival's: the simulated days the seat spent in each
situation (`counts.SITUATIONS`), `days_opening`, `days_middle`, `days_run_in` and
`days_bracket` by the week's phase, and `days_safe`, `days_line` and `days_behind` by its
standing that week. The standing's three sum to the regular weeks' days, and every day before a
week is finished is a `days_line` day. In a run where an arm plans ahead (PR plan-ahead; a run
whose arms name no `plan_ahead` has no such keys), after the union pool's, on each of the run's
arms' seats on the exact or the surrogate tier, the arm without the flag too, and never a
rival's: `ahead_spent_days`, the days the seat decided with its week's adds spent and a next
week in its spans (the days the flag fires on, flag or not); `ahead_days`, the days it planned
from the next week and held its decision (as many with the flag, none without it);
`ahead_claims_placed`, the claims it placed on such days (none with the flag, which holds them);
and `ahead_claims_held`, the claims the executor held on the days it planned ahead that it
would have placed (none without the flag). Side by side in a pair of the flag on and off, the
last two say how much of a difference is claims placed later. `ahead_days` parts by
construction between two such arms and is declared so (`counts.APART_BY_CONSTRUCTION`). In a
run where an arm plays a gate of live's queue (PR gates 1; a run whose arms play none has no
such keys), after the plan ahead's, on the same seats, the arm without the gate too, and never a
rival's, each gate's group. For `floor_gate`: `floor_refused`, the moves of the set left out
below the floor, and `floor_zero`, the fills left out with no gain above zero under fills first.
For `open_cap`: `cap_days` and `cap_moves`, on an arm whose cap is open the days its queue took
more than its knob's cap and the moves past it, on one capped the days the cap cut and the moves
it left out. For `fills_first`: `fills_queued`, the fills queued, with the rule or without;
`fills_past_floor`, those queued under the rule whose gain was below the floor; and
`fills_past_cap`, those queued under the rule past the knob's cap on an arm whose cap is not
open. All but `fills_queued` part by construction between two arms and are declared so. A pair
(`--arms`) adds the
rivals'
seats as one row, both arms' seasons pooled. The landing counters are per seat on the state
(`SimState.executed_by`, `gone_by`, `forced_by`, `held_refused_by`, their sums the whole-state
counters); the rest is tallied by `sim/counts.py`.

## The gates as they stand (PR 2b; gate 5 alone since PR D3; its rule since PR g5)

`validate` is gate 5 on a replay of one recorded season (`--season`, by default the latest
replayable season on file, never the hold-out or the confirmation season) drafted on one
forecaster (`--forecaster`, default `prior`), at `--seed` (default 1). A season it cannot replay,
or a forecaster that cannot serve it, is refused before the gate runs; nothing is reported as not
run.

- Gate 5 on a replay: the league, the belief's weights and the world built as `replay` builds
  them for the season and forecaster named (`cli.read_season`, `replay_setup_of`,
  `run.replay_world` at the label's own weights), path 0. For three seats, the first, the middle
  (the lower of two) and the last of the draft order, on the season's first simulated day and the
  3rd, 7th, 10th and 14th days after it (`GATE_DAYS`), from day one's rosters and on the day's
  belief, the surrogate's set is compared with the exact set: fifteen league-days. One gate row
  a seat, and the gate passes when every seat does. The knobs are `policy.KNOB_DEFAULTS` and the
  fields `policy.DEFAULT_FIELDS`, both in the payload's `surrogate_gate` block with the season,
  the forecaster, the seats, the days and the label's weights; no knob file is read.
- The rule (PR g5; the user's ruling of 2026-11-18, `validate.surrogate_gate`): **a seat passes
  when its surrogate keeps at least 95% of the exact search's gain.**
  - A day's gain for a tier is its set's worth less the worth of standing still, both by the
    exact tier's own objective (the day's record, below).
  - A seat's gain is the sum over its five sampled days (`SURROGATE_OF`). The two sums are
    compared, not each day: a day that keeps less is made up by the others.
  - The seat passes when the surrogate's gain is at least `SURROGATE_KEEPS` (0.95) times the
    exact search's, less a tolerance far below the least gain a move must make (`EPS`), so a
    float's last bits never decide. It is one inequality with no division:
    - where the exact tier stood still on every day (a gain of 0), the seat passes when the
      surrogate's gain is not below 0;
    - a surrogate that found more than the exact tier passes. It happens: both searches are
      heuristics, each over a pool of its own; the exact tier's pool is ranked before the
      season guard is asked, and the surrogate's can hold an add it lacks;
    - an exact gain below 0, which the exact search does not give, is the one case the
      inequality is not applied to as written: the surrogate is held to that gain itself, not
      to a share of it, so the same sets never fail (`validate.keeps`).
  - A seat with a day left out (fewer than five compared) fails.
  - The rule it replaced asked for the identical set on four of the five days. That was
    stricter than what the gate is for, which is whether the fast seat can stand in for the
    exact one: two different sets of the same worth serve a seat alike, and a seat whose
    surrogate found them failed. The count of days on which the two sets are equal stays in
    the row as information (`matched`); it no longer decides.
  - On the real replay (the 2024 season drafted on `prior`, path 0; the look of 2026-11-19): the
    gate passes in both head-to-head formats, each of the three seats in each. The rule it
    replaced failed the same records in both: most of the seats under one win per matchup, and
    every seat under every category, had too few days of equal sets for it. One seat under one
    win per matchup passes close to the bar, and by the sum: on some of its days the surrogate
    keeps less than the share needed of that day's gain, and its other days make it up. One
    season, one seed and one path: one replay's answer, not a general limit.
  - A row's `detail`: `matched` of the `of` days compared, the two gains (`gain`, `exact` and
    `surrogate`), the share kept (`kept`, the surrogate's gain over the exact search's; null
    where the exact gain is not above 0, which leaves no share to name) and the share needed
    (`needs`). The block's `rule` says the rule in words.
- What gate 5 compared (PR D4a2, `checks.surrogate_records`): each seat's row carries, in
  `detail.records`, a record for each sampled day.
  - It holds the exact tier's set and the surrogate's set as moves (the add and the drop, by
    id), and whether they are equal, which the gate counts.
  - It holds each set's worth by the exact tier's own objective: one evaluator of the exact
    tier's, on the key it searches (`QUEUE_SET`), with the season term when the knobs carry
    one, scores both sets on that day's problem, beside the worth of standing still. These
    three worths are what the rule reads.
  - A day left out says why instead: outside the calendar's weeks, or no problem built.

  `validate` prints a line for each seat (`cli.seat_line`): its verdict, `passed` or `FAILED`,
  the share of the exact search's gain its surrogate kept with the two gains to four decimals
  and the share needed, then the days with equal sets.
  - The share is cut, not rounded, to a tenth of a percent, then held to the rule's verdict on
    the two gains (`cli.kept_words`). The rule's tolerance is on the gain and the cut's is on
    the share, so within that tolerance of the bar the cut alone could read as the share needed
    for a seat the rule fails, or as under it for one the rule passes. The line says neither: a
    seat that fails by the gain never reads as at the share needed, and one that keeps it never
    reads under it. The record's `kept` is the share itself, not cut.
  - Where the exact search made no gain there is no share to print: the line says so and gives
    the two gains.
  - A seat with a day left out also says how many of the five days were compared, and that a
    seat needs every one. The share it prints is what it kept on the days compared.

  Under a seat's line, a line for each of its days: equal or not, and the two worths to four
  decimals, or why the day is left out. It names no player. `validate`'s exit code is what it
  was: 0 for a gate that ran, whatever it said (the record's `passed` holds the verdict).
- The format (the format PR): `--h2h one_win|each_category`, default `one_win`. Gate 5 builds its
  league in the format named, so the two tiers solve the problem the seats play and the worths,
  and so the gain kept, are in its measure (the matchup's odds by default). Under
  `each_category` the sets it compares are the ones before the format PR. The block's `rules`
  names the format; the record holds no `measure` (the format's words say it).

## The screen (`sim/screen.py`, `cli.cmd_screen`, PR H1)

A screen answers one question: **which levers move a season at all?** It nudges each lever once
against a baseline arm, on the same paths, and lists what moved. It chooses no value, writes no
knob file and reads no live league.

    python -m pickandroll.sim screen --arm BASE.json [--levers NAME ...] [replay's flags]

- `--arm` is the baseline. For each lever, arm A is the baseline on the cheapest tier that reads
  the lever, set to whatever else makes it read, and arm B is A with the one nudge. The row and
  the pair's record say what both arms were set to.
- `--levers` names a subset; the default is the whole list. The rows always come in the list's
  order.
- The cells and the world are named with `replay`'s flags: `--seasons` (default the latest season
  on file that is neither the hold-out nor the confirmation season), `--forecasters`, `--paths`
  (default 48), `--seed`, `--workers`, the league's shape and rules, the table, the waivers,
  `--rival-bids`, `--name`, `--dry-run`, `--announced`.
- The hold-out is refused as everywhere. The confirmation season is refused too: a screen is a
  search.

**A screen is replays.** Each pair is planned, played, audited and recorded by the code `replay`
plays a pair with (`cli.replay_plan`, `replay_tasks`, `replay_payload`, which `cmd_replay` now
calls too): the same world, the same paired paths, the same audit, counts and record. `screen`
adds the list, the loop and the table, and nothing to a season. A `replay` run is main's, key for
key, and `replay_version` did not move.

**The list** is a table in the code (`screen.LEVERS`), written before any result. A lever is
added by the PR that builds it, and no flag invents a nudge.

| lever | nudge | tier | both arms are set to |
|---|---|---|---|
| `protection_floor` | one step down and one step up | surrogate | |
| `daily_cap` | minus 1 and plus 1 | surrogate | |
| `plan_floor_cats`, `plan_floor_points` | one step each way | exact | the week plan drawn and executed |
| `plan_floor_cats`, `plan_floor_points` | one step each way, under queue | exact | `executes: queue` |
| `horizon_weight` | to each neighbour on the frontier | exact | `executes: weighted` |
| `three_weight` | to 0 and to 0.67 | exact | `executes: queue` |
| `stash_threshold` | from none to 0 and to 0.25 (PR G) | surrogate | |
| `faab_sizing` | to 0.5 and to 2 | surrogate | |
| `season_weight` | plus a quarter of the run's season scale, and plus a half | surrogate | |
| `playoff_weight` | to 1.5 | surrogate | a season weight: the baseline's, or with none a quarter of the season scale |
| `pool` | to 45 | surrogate | |
| `min_gain` | twice the baseline's | surrogate | |
| `weeks_ahead` | to 6 | surrogate | |
| `surrogate_days` | Monday only | surrogate | |
| `executes` | to each other choice (of `three`, `weighted`, `queue`) | exact | |
| `execute_plan` | flipped | exact | the week plan drawn |
| `system` | to each other source; to the mix at 0.5 | surrogate | |
| `blend` | to 0.25 and to 0.75 | surrogate | `system: blend` (the mix at 0.5 when the baseline names none) |
| `guard` | the block to `off` | surrogate | |
| `stake` | to 0.5 and to 1 | surrogate | |
| `bid.week`, `bid.season` | one step (0.25) each way | surrogate | |
| `bid.pace.k` | to 0.5 and to 1 | surrogate | a pace: the baseline's, or with none `k` 0 on the list's path (`shape` 1, `reserve` 0.2) |
| `bid.pace.reserve` | one step (0.2) up | surrogate | a pace that follows its path: the baseline's; the baseline's at the list's `k` 1 where it holds `k` 0; the list's (`shape` 1, `reserve` 0.2, `k` 1) where it names none |
| `bid.routine` | flipped | surrogate | |
| `bid.rival_cap` | to on | surrogate | |
| `bid.shade` | to on, at `q` 0.9 once 10 wins are seen | surrogate | |
| `guard_pool` | to 30, the size of the list the live search takes (PR pool) | exact | |
| `later_weeks` | to the other rule (PR take-in) | surrogate | |
| `rate_shrink` | to 0, and to half and one and a half times the baseline's | surrogate | |
| `rate_shrink_games` | to half and one and a half times the baseline's | surrogate | |
| `rate_cv` | to 0, and to half and one and a half times the baseline's | surrogate | |
| `miss_rate` | to 0, and to half and one and a half times the baseline's | surrogate | |
| `rate_cv` (row `noise-off`) | the spread off: `rate_cv` and `miss_rate` both to 0 | surrogate | |
| `later_weeks` (row `all-off`) | all off: `uncapped`, and `rate_shrink`, `rate_cv` and `miss_rate` to 0 | surrogate | |

The seven `bid.` rows are the bid policy's (PR F2): keys of the arm's `bid` block, named by their dotted
path (`--levers bid.pace.k`) and read only in a FAAB run. A baseline that names no `bid` holds
the default member. Where it names no pace, both arms of the pace's two rows hold the list's path
(`shape` 1, `reserve` 0.2): at `k` 0 for `bid.pace.k`, where a pace reads no path, so arm A bids
as the baseline does; at `k` 1 for `bid.pace.reserve`, since a reserve moves nothing at `k` 0. A
baseline that names a pace at `k` 0 keeps its own `shape` and `reserve` in the reserve's row, at
the list's `k` 1 in both arms. The
shade goes on at the list's block (`q` 0.9, `least` 10). The path's `shape` has no row.
The union pool's row (PR pool) is the guard's list at the size the live search
takes, with the season guard blocking in both arms. On a baseline whose guard is `off` it is
not read, and the row says so.

**The take-in's rows** (PR take-in, **Live's odds calibration**). Each change is priced from the
new baseline:
- One row a knob, each of its nudges one at a time. A rate's nudges multiply the baseline's
  value, so a baseline at 0 lists them **not played** with the reason.
- `noise-off`: #487, which is one change in two knobs.
- `all-off`: every change at once. Its arm B is the simulator before the take-in.

The rows that undo one change do not add up to `all-off`: the gap is how the changes work
together. There is no row for the blend's window, which is a constant of the engine, not a
knob; `rate_shrink_games` is its lever. `--levers rate_cv` names both of `rate_cv`'s rows, and
`--levers later_weeks` both of its.

**All off against an earlier screen** (`screen.before`). The all-off row's arm B, on the same
seed and paths, must play what an earlier screen's arm A played on the surrogate tier from the
same baseline, path for path, as the take-in's equality test holds on the made-up league.
`screen.before(earlier, all_off)` reads the two pair records' `by_path`. It counts the paths
that agree, lists the ones that differ, and lists the paths only one record stands on. A record
written before the trace keeps no `by_path`, as every screen before the take-in: then each
cell's figures are compared instead, the earlier arm A's against the all-off arm B's, metric by
metric (the mean, its SE and the paths), which agree to the last bit when the two arms played
the same paths alike.

The tier each lever is played on, in both arms, whatever tier the baseline names (the cheapest
that reads the lever):

- **the surrogate tier**, twenty-six levers: `protection_floor`, `daily_cap`, `stash_threshold`,
  `faab_sizing`, `season_weight`, `playoff_weight`, `pool`, `min_gain`, `weeks_ahead`,
  `surrogate_days`, `system`, `blend`, `guard`, `stake`, the bid policy's seven, and the
  take-in's five (`later_weeks` and `rate_cv` each on the list twice);
- **the exact tier**, seven levers: `plan_floor_cats` and `plan_floor_points` (each on the list
  twice), `horizon_weight`, `three_weight`, `executes`, `execute_plan`, `guard_pool`.

No lever is played on the static or the ranking tier.

**Split levers** (PR dynamic knobs, `screen.SPLITS`). A screen can ask whether a knob's best value
depends on the situation (**Dynamic knobs**, above). One rule, written before any result, makes the
split levers. Every lever of the list whose name is a knob that takes an override, and whose nudge
moves that knob alone, has a split lever on each axis, named `knob@axis` (thirty in all). Its rows
are the lever's own nudges, each in one situation of the axis alone:

- arm A is the lever's own arm A;
- arm B is A with the override `knob@axis.situation` at the nudge's value, the nudge taken from
  the knob's value in force in A in that situation;
- its pair is keyed `knob@axis.situation-tag`, and the row keeps its `override`;
- its `values` are `a`, the value in force in A in that situation, and `b`, B's override.

The spread-off and all-off rows move several knobs at once and have no split lever. A split lever
is played only when `--levers` names it, as `knob@axis` or one situation, `knob@axis.situation`. A
screen that names none plays the list as before. The spec keeps the split names in one order
whatever the order typed (`screen.split_order`: the split levers' order, a whole `knob@axis`
before its situations), so the same names in another order take the same folder up. A split row that an override's refusal meets (for
example `playoff_weight@phase.bracket`, or a nudge equal to the base) is listed as not played, with
the refusal's words. It does not refuse the screen.

If a lever's split rows agree in sign, a schedule adds nothing over the static value. If they
disagree, a schedule can beat every static value. A screen sizes this; it never judges it.

Before a split row is read, the occupancy of each situation is read from the counts
(`days_opening` to `days_behind`). If a situation holds under a tenth of the seat's days in a
ruleset, the lead is told before anything else is played, and any new cut is fixed in writing
before an outcome is read. No cut moves after a result.

**The first set** (the design's, with the lead's decision of 2026-11-24). Four split levers are
screened first in each ruleset, each with a reason to vary. They are chosen from the first
screens' survivors, which were played before the take-in and so are advisory only:

| split lever, as `--levers` names it | why | rows |
|---|---|---|
| `season_weight@phase` | survived in both rulesets; the season term's worth against the week changes as the season runs out, and nothing moves it by phase now | 8: two nudges in each phase (they wait on the season scale, as the lever's own rows do) |
| `daily_cap@phase` | survived in both, in opposite directions; the cap after the draft and the cap in the run-in are different uses | 8 |
| `daily_cap@standing.safe` and `daily_cap@standing.line` | a seat that is safe may churn less, one on the line more | 4 of the lever's six |
| `stash_threshold@phase` | survived in both; a stash pays only with games left after the return, and those run out in the run-in | 8: from none to 0 and to 0.25 in each phase |

That is 28 rows a ruleset, beside the static rows already on the list. `daily_cap@standing` names
`safe` and `line` alone, because a look's occupancy led the first standing levers there. `behind`
governed too few days to size, and a seat that far behind seldom reaches the best finish whatever
it does. Its days play the arm's base value. The list keeps all six rows; the names given choose. A
`behind` row joins only by a later written decision, and is recorded in the lab's assessment log as
a row added after the first set was read. Occupancy is read again on the screen's own baseline and
paths before that screen is announced. Not first: the take-in's five (no screen has played them
yet, and the fresh screens come first) and the exact tier's levers (an exact pair costs many times
a surrogate's).

**The queue's rule on the list** (PR E):

- **A plan floor is on the list twice**: where the streaming plan is drawn and executed beside
  the set (the rows `plan_floor_cats-down` and `-up`), and under `queue`, where the floor is the
  gate a week plan clears (`plan_floor_cats-queue-down` and `-up`). `--levers plan_floor_cats`
  names both. Which baseline plays which: one that does not execute `queue` plays both pairs
  of rows; one that executes `queue` plays the rows under queue, and its rows beside the set
  are listed **not played** with the reason (a pair in a regime the baseline does not play
  answers nothing about it).
- **`executes` goes to each other choice**: from `three`, to `weighted` and to `queue`; from
  `queue`, to `three` and to `weighted`.
- **`three_weight`** is nudged with both arms executing `queue`, whatever the baseline executes.
- **The plan is one lever**, `execute_plan`, with the week plan drawn in both arms. `with_plan`
  is no lever of a season: from a baseline that executes its plan, not drawing it is the season
  of not executing it, so flipping each was one season twice. Asked for by name (`--levers
  with_plan`) it is refused with that reason.
- **A baseline that executes `queue`** is an exact arm. For a lever played on the surrogate
  tier both arms are moved to the surrogate without `executes` (the surrogate reads nothing an
  arm executes, and the parser refuses `queue` off the exact tier); the row's note says so.

- A lever with two nudges is two pairs.
- A floor's step is the Monday step's own grid, read through `sim/engine.py` and never run: the
  protection floor's step a game (0.05 in a categories league, 0.5 in a points league); a plan
  floor times 1.5 up, never above four times its default, and divided by 1.5 down.
- The frontier's order is the engine's (`week`, `even`, `natural`, `season`).
- **The season scale** is measured once, before any pair: the mean, over the first cell's paths
  that have one, of the baseline's scale on the surrogate tier on the path's first simulated day
  (the ratio: the `season_weight` at which the season term is the week gain's size). No day is
  played for it. The record keeps the figure, and a later piece uses the one on file.
  - **A path can have no scale.** The scale is read from the seat's single swaps on that first
    day. A path whose seat keeps its whole roster that day (the engine's keep rule protecting
    every player it holds) has no swap to read, and so no ratio. The mean rests on the paths that
    have one, and the record (`scale.paths` of `scale.of`) and the run's output say on how many
    of how many, so a nudge sized on few paths is seen as one.
  - A screen with no such path lists the season weight's nudges **not played**, and the playoff
    weight's too when the baseline holds no season weight.
  - Under a draft table this is common with `--seat-draft own`: the arm's seat drafts on
    per-game value among rivals who draft from the board, so on the first day every player it
    holds beats the best free agent. Under `market`, the default since the draft PR, the seat
    drafts as the rival in its seat would, less the players it cannot value, and every path of
    that PR's look had a scale ("The draft market", above). A seat that drafted as a rival in
    full would not: a swap that drops a player with no season value has no season figure, and
    such a seat held one on most paths.

What a row can be:

- **played**: the pair's figures (below).
- **not read here**, with the reason: the run's league does not read the lever. A knob and a field
  go by the reads table (`policy.reads`, `policy.field_reads`) on arm A as the pair would play
  it. `executes` is read on the exact tier. `execute_plan` is not read by a baseline that
  executes `queue`, whose rule draws and executes its own plan. The guard and the stake go by
  their own rows (`policy.season_reads`): the stake is read only where the baseline's season
  weight is above 0, and only when every league of the run has its bracket read (an arm with a
  stake is refused in a run that holds one that has not). The screen sets no season weight for
  it. A key of the `bid` block goes by the block's row (`policy.bid_reads`): a FAAB run alone
  reads it.
- **not played**, with the reason: the knob's own bounds refuse the nudge (the protection floor
  below its minimum, a daily cap of 0 or 4, the `week` weight), the `bid` block's own bounds
  refuse it (a weight below 0, the two weights above 1 together, a reserve of 1 or more), the
  grid has no step (a plan floor at its cap or at zero, twice a `min_gain` of 0), or no path has
  a season scale. The lever's other nudge is still played.
- **refused**: a nudge equal to the baseline's value (`pool` to 45 from 45) refuses the whole
  screen by name, before any path. Leave the lever out with `--levers`, or screen another
  baseline. A baseline that already holds a bid row's target meets the same refusal: the rival
  cap on, the shade at the list's block, a pace at `k` 0.5 or 1.
- In a FAAB run a plan floor's row adds one sentence: a seat that bids also reads the floor as
  its typical gain until ten moves, on the surrogate tier too, and that is not what the row
  screens. Under a baseline whose `bid` gives the three weeks no weight no seat's set reads the
  floor that way, and the row adds nothing.

**What a played row reports.** The paired difference B less A and its SE on every outcome the
verdict knows (category wins, matchup wins, rank, playoff odds, title), by cell, and both arms'
mechanism counts.

- **A lever survives** when its difference clears one SE, either way, on the measure the league's
  standings count: matchup wins in a one-win league and in a points league, category wins where
  every category is a result. With more than one cell, clearing it in one is enough.
- **Mechanism first.** A lever whose two arms' counts (the same adds, claims, bids and stints)
  and outcomes are equal on every standing path is marked "did nothing" and does not survive:
  the two arms played one season, and its difference is zero by construction. "Did nothing"
  compares the outcomes and the counts, less the counts that part by construction between two
  arms. Those are declared once, where the counts are defined (`counts.APART_BY_CONSTRUCTION`;
  the screen names no count and reads that tuple): a count that can differ between two arms
  that played one season is no difference of the season. One of them is `value_won`, what a
  seat's won claims were sized on (PR F2): a weight of the `bid` block moves it by itself,
  whatever the arm then bids, so two arms apart in it alone placed the same claims at the same
  bids and played one season. Four more are the union pool's (PR pool: all but
  `union_taken_days`), which an arm with `guard_pool` on counts and an arm at 0 never does,
  whatever either plays, so the `guard_pool` row can read "did nothing" as any other. So is
  `ahead_days` (PR plan-ahead): an arm that plans ahead counts its days planned ahead and one
  without the flag never does; a claim it held shows in the claim counts. So are the gates'
  own counts (PR gates 1, all but `fills_queued`): a move below the floor that the cap would
  have left out anyway is counted under the floor on the arm with the gate and under the cap on
  the arm without it, in one season. Both
  rows are recorded whole. Both
  arms play one world, so equal counts with an outcome that differs is a lever that changed
  which moves were made, not how many; it did something, and the row keeps both facts
  (`counts_equal`, `outcomes_equal`).
- The table prints every row in the list's order, then the survivors.

**What a screen cannot say.** One season, one forecaster and forty-eight paths by default, and a
lenient bar by design. A survivor is a candidate for the tune (**The tune**), not a finding; a
lever that does not survive one screen is not shown to be idle in another league, season or
baseline. The SE is over the paths, not over the season's own chance.

**It survives the quiet windows.** A long screen is hours, and no job crosses a window.

- Each pair is its own unit. When it ends its record is written to
  `data/sim/screens/<name>/<lever>-<nudge>.json`: the pair's record as `replay` writes it, with
  one `screen` block (the screen's name and version, the row, and its result). A split row's
  key holds an `@` its file does not: `daily_cap@standing.line-minus` is kept as
  `daily_cap-standing.line-minus.json` (`readers.pair_file`, every character but a letter, a
  digit and `-_.` made `-`). A played row names its file in the record, so a reader never
  rebuilds it from the key. Two pairs of one screen that would be kept in one file are refused by
  name before any path.
- `screen.json` in the same folder is the screen's record: the spec, `screen_version` 8 (7 before
  the split levers, PR dynamic knobs; 6 before
  the take-in's seven rows joined the list; 5 before
  the union pool's row joined the list and four of its counts joined the ones "did nothing"
  sets aside; 4 before
  the bid policy's seven rows joined the list and `value_won` joined the counts "did nothing"
  sets aside; 3 before
  PR E's list: `executes` to each other choice, `three_weight` under `queue`, a plan floor
  twice, the plan as one lever and `with_plan` off it; 2 before the guard's and the stake's
  rows joined the list and the rule for "did nothing" set aside the counts that part by
  construction between two arms; 1 before the stash threshold's two rows),
  the
  code's commit, the fit's hash, the season scale, the measure and the rule, every row, the
  survivors and what is left. Everything that is a time sits under its `timing` (each pair's
  estimate, each piece's start and end), so a screen played in pieces records what one played
  unbroken does, apart from `timing`. It is written when a piece starts, after every pair and
  when the piece ends.
- Running the same command again plays only the pairs with no record yet. It first checks the
  spec against the one the folder was started with: the baseline arm, the levers named, the
  world's flags, `screen_version`, `replay_version`, the fit's hash and, when the rivals bid on
  the price book (`--rival-bids book`), the book's. Another spec is refused by name. The
  seat's draft rule is held as it is in force, not as typed: a screen started under a table
  with no rule named is `market`'s, so the same command naming `--seat-draft market` takes it
  up and one naming `own` is refused. The seat's handicap is held the same way, recorded only
  above 0 (PR handicap). Each piece records the code's commit it ran on, and a
  piece on another commit than the first says so. A run with nothing left to play is no piece:
  it writes the record again from the pairs' files and prints the table.
- `--max-minutes N` starts no pair whose estimate would pass N minutes from the start; the screen
  stops cleanly and says what is left.
- **The progress file** (PR live screen). While a pair is played, its folder keeps
  `in-play.progress` (`readers.PROGRESS_FILE`, `cli.PairWatch`). It is rewritten whole (written
  beside, then renamed) each time one of the pair's tasks comes back, never appended, and holds:
  the run, the pair's key and the measure; the tasks done of the total; when the pair started and
  when the file was last written; and each path that has come back, with its season, forecaster
  and path, when it came back, its paired difference on the measure (B less A, that path alone)
  and whether the audit will void it. The timed task is done at the pair's start. The file is
  removed once the pair's record is written. A pair stopped inside its tasks by an error or an
  interrupt leaves it saying so (`state` `cut`, with why); one killed outright leaves it as last
  written, its time saying when. It changes nothing played or recorded:
  - `run.run_tasks` takes a watch that only reads each result as it comes back, in the parent,
    and returns the results in the tasks' order as before;
  - no worker waits on the file, and a failed write warns once while the run plays on;
  - no `replay_version`, `screen_version` or `tune_version` moved;
  - a test holds a pair's record byte for byte the same with the file written and with the
    writing off (`cli.PROGRESS`), on the surrogate tier and the exact.

  Its name is not a `.json` name, so nothing that reads a folder's records takes it for one (a
  tune's resume, the lab's model). Only the lab's live view of a screen reads it (`/api/screen`,
  which the Runs tab polls). A tune's folder keeps one
  the same way, its search's pairs and its confirmation's alike. A plain `replay` writes none: it
  has no folder, and its record is written once at its end.
- **The estimate.** Before any pair is played, one task of each pair still to play is timed, on
  the run's workers (a pair timed by an earlier piece is not timed again; the task timed is the
  pair's first, so it is not played twice). `--dry-run` prints the list as it would be played,
  each pair's estimate and the total, audits the timed tasks and writes nothing.
- **The guard.** The rule for a run over an hour (`--announced`) reads the whole screen's
  estimate, pairs already played included, whatever a piece of it takes. The routines' window
  is read against the piece: what is left, or `--max-minutes` when that is less.

## The tune (`sim/tune.py`, `cli.cmd_tune`, PR H2)

A tune answers the question after the screen's: **for the levers that moved a season, which values
does the simulator recommend, and does that hold on a season it never searched?** It recommends.
It promotes nothing, writes no knob file and reads no live league. Live changes only on the user's
word.

    python -m pickandroll.sim tune --arm BASE.json --screen NAME [--levers ...] [replay's flags]

- `--arm` is the baseline: the search starts from it, and the final set is played against it.
- `--screen NAME` names a finished screen of the same baseline arm in the same league kind. The
  tune takes its survivors, **the strongest first** by the size of the difference over its SE (a
  lever's place is its strongest surviving row's; a tie goes in the list's order).
  - **A screen that played the season the tune confirms on is refused by name.** Its survivors
    and their order were chosen on that season, so the season would not be withheld from what
    chose the levers. (A screen never plays the confirmation season itself; this is about
    `--confirm` naming another one.)
  - The league kind is read in force: the screen's shapes as its flags name them, whatever
    order they were typed in, and its rules.
  - The arm's seat's draft handicap (PR handicap): a screen played at another one than the
    tune's is refused, since its survivors were chosen in another league. A screen whose world
    names none played at 0.
  - A screen played under another `replay_version`, `screen_version`, fit, seed, paths or cells
    than the tune's is **not refused: it is said**. The tune prints what differs and keeps it in
    its record (`screen.differs`). The survivors and their order are taken as they stand, and
    each step rests on the tune's own pairs. An early screen stays usable after a lever PR
    lands; whether its order is still the right one to search in is the reader's call.
- `--levers` names levers by hand. With a screen they take the screen's order, the ones it did
  not play after them; with none, the list's order.
- `--seasons` names the search's seasons (default every season on file that is neither the
  hold-out, the confirmation season nor `--confirm`'s), `--forecasters` its forecasters; the
  world is named with `replay`'s flags, as a screen's.
- `--passes N` (default 1): the passes over the levers. A pass that moves no lever ends the
  search.
- `--confirm SEASON` (default the confirmation season, 2025-26): the season the final set is
  played on. `--confirm none` plays no confirmation: a look at the machinery, marked in the
  record and the output as "no confirmation, not a verdict".
  - **Whether that season can be played in the tune's world is asked before the first pair**,
    and in the dry run, not after the search. The check reads what is on file of the season
    before it begins, and plans no pair of it: the ledger's own lines, the season's draft table
    under `--adp`, the stand-ins' figures and each forecaster's. A refusal names the reason and
    the way out (another `--confirm` season, or `--confirm none`).
  - **Under a draft table the confirmation season is refused today**: its log carries one draft
    position for every player ("The draft market"), so it has no table. A tune under a table
    names another season to confirm on, which counts no look, or none.
  - **A forecaster the search reads must serve the season confirmed on.** The verdict is stated
    for every forecaster the search read, so a tune whose `prior` or `marcel` has no earlier
    season there is refused by name before anything is played.

**A tune is replays**, as a screen is. Every pair, the search's and the confirmation's, is
planned, played, audited and recorded by the code `replay` plays a pair with. A `replay` run is
main's, key for key, and `replay_version` did not move.

**Every choice is fixed before a result**: the levers and their order, each lever's values, the
measure, the seasons, the passes and the season confirmed on. They are the tune's spec, written
when its folder is started, and no flag lets a caller pick after seeing a figure.

**The search** goes one lever at a time, in the order above.

- **A lever's values** are the current one, each of the list's nudges, and **each nudge again**:
  three values a direction, and a lever with two directions is tried both ways, so up to five.
  The second step is derived from the list's row as it is:
  - a nudge written from the arm's own value is taken again by asking the lever from the nudged
    arm (a floor's step, the cap's, twice the `min_gain`, a share of the season scale);
  - a step along the frontier goes on to the next neighbour;
  - a step to a fixed number goes on by the same difference (`pool` 30 to 45, then 60);
  - a switch, a choice and a list (`executes`, `system`, `surrogate_days`, a flip) have no second
    step. The sizing's two start from no value at all, so they are written out in the code
    (`tune.SECOND`: half again is a quarter, double again is four);
  - the knob's own bounds refuse a second step as they refuse a first, a nudge equal to the
    current value is not played, and neither is a second step that lands on a value already
    listed. Each is listed with its reason;
  - a row that is **no step of one lever from the current arm** is not played, with its reason
    (`tune.alone`). A step taken moves the arm by what arm B holds that arm A does not, and two
    rows of the list cannot be taken so from every arm. `executes` to `queue` from an arm off
    the exact tier: the arm's own parser refuses the arm the step would make (the way there is
    a baseline on the exact tier, from which every surrogate lever is still played on the
    surrogate tier). The pace's reserve on an arm that follows no path: its pair sets the pace
    in both arms, inside the `bid` block, which a step moves whole, so the step would turn the
    pace on with it, measured by no pair against the current arm; once the tune has moved
    `bid.pace.k` the row is played. What a pair sets in both arms outside the lever's own block
    is never part of a step: the final arm does not hold it, and the verdict names a lever the
    final arm then does not read.
- **Each value is a pair against the current arm**, on the same paths, on every season and
  forecaster the search names. Arm A is the current arm on the cheapest tier that reads the
  lever, set to whatever else makes it read, exactly as a screen's row.
- **A value's difference** is the mean over those cells of the paired difference B less A on the
  measure the league's standings count (matchup wins in a one-win league and in a points league,
  category wins where every category is a result). Its SE is over the paths: a path shares its
  seat and its draws across the cells, so a path's figure is the mean over its cells. A path the
  audit voided is set aside in its cell: a cell's mean is over the paths that stand in it, and
  the SE is over the paths that stand in every cell read (`whole_paths` in the record). The
  value's line says how many paths were voided, and the step still chooses: unlike the
  confirmation, the search neither stops nor withholds on a voided path, and the command's exit
  code says the audit voided one. The record keeps every outcome for every pair (category wins,
  matchup wins, rank, playoff odds, title) and both arms' mechanism counts.
- **The sign rule.** A value counts only when its difference is above zero in **every** cell. A
  value that helps in one season and hurts in another does not count however large its mean, and
  the step says so: "depends on the season" ("depends on the forecaster" when it is one season's
  forecasters that disagree).
- **The step.** A value is eligible when it counts and its mean is above one SE. The lever takes
  the eligible value with the largest mean (a tie to the first in the lever's order); with none
  eligible it stays. A noisy value does not block a sure one: a value with a larger mean that
  is not above one SE is passed over, and the step says so in words. A value with no SE at all
  (fewer than two paths stand) is not "passed over": its standing says it has none. The step is
  lenient by design, and the confirmation at the end is what guards it. The record keeps each
  value's pair, its standing and the reason for the choice. A value whose two arms played one
  season on every path "did nothing", as in a screen.
- An oracle's cells and a season that fails `espn`'s freeze check are shown and not read, as in
  a replay's own verdict.
- **What the current arm carries** is the lever's own value and nothing else. A value found on
  the exact tier, or with something else set in both arms, is recorded with what it was found
  under; the final set says which of its values the final arm does not read, and a final arm
  that reads none of them is the baseline's seat and is not confirmed.
- The season scale, where a lever waits on it, is the baseline's, measured once before the first
  pair and kept in the record. Two figures within the rounding a measured figure is kept to
  (four significant digits) are one value: a quarter of the scale taken twice is the half, and
  is not played beside it.
- **A later pass does not play a pair again.** A lever whose current arm no step has changed
  since its last try would be the same two arms on the same paths. The step takes the earlier
  pass's result, says so, and names that pair's file (`same_as`).

**The second stage: overrides** (PR dynamic knobs, `tune.DYNAMIC_RULE`). After the static search
stops, its final arm is the static best, and a second stage starts from it. Its levers are
override names (`knob@axis.situation`), fixed before any pair (`tune.split_order_of`): the
surviving split rows of the screen named, strongest first by the first stage's rule, or those
`--overrides` names (with a screen too, those the screen played first). An override's values
are:

- none, which is the current arm;
- each of its split lever's nudges in that situation, taken from the knob's value in force there;
- each of those nudges again.

The choice follows the first stage's rule. The second stage plays one pass over its levers, and
stops early when the arm holds three overrides (`policy.MAX_OVERRIDES`, `tune.FULL`). A value the
arm cannot hold is not played, with the refusal's words: a second axis on a knob already
overridden, or an override's own refusal. Its pairs are keyed `d1-…` beside the first stage's
`p1-…`, and each step names its `stage`. The record keeps the stage's rule (`dynamic_rule`) and
its order (`overrides_order`; the spec's `overrides`), and the final set keeps the static best
(`static_best`), the overrides held (`overrides`) and, when the cap stopped the stage, why
(`dynamic_stop`). A tune that names no override, and whose screen has no surviving split row, has
no second stage and plays what it played before.

**Against over-fitting**:

- the cut points are constants;
- an arm holds three overrides at most;
- the confirmation is on a season the search did not play;
- the confirmation sets **the dynamic best against the static best** beside the final set against
  the baseline (`confirmation.against_static`, `confirm-static-*` pairs), each against the run's
  rivals and against static ones, so the record and the lab hold both ends. That pair plays on
  the cheapest tier that reads every override taken (`tune.tier_of`, the confirmation's own rule
  for the levers its two arms differ in). That tier can be below the final set's when the first
  stage moved an exact-tier lever; the record keeps it (`against_static.tier`) and the run names
  it.

When the first stage moved nothing, the static best is the baseline, and the record says so
instead (`tune.STATIC_IS_BASE`).

**The confirmation, and why a season is withheld.** A search picks the values that did best on
the seasons it played. Some of that is the values and some is those seasons' luck, and the search
cannot tell the two apart. So one season is kept out of every search and read once, at the end.

- **The hold-out (2024-25) is refused everywhere**, in the search and as `--confirm`, by name.
- **The confirmation season (2025-26) is refused in the search** by name, as is whatever season
  `--confirm` names, in the search's seasons and in the seasons of the screen named.
- When the search has ended, the final set (arm B) is played against the baseline (arm A) on
  that season, once, for each forecaster that serves it, on the cheapest tier that reads every
  value that moved. **Both arms are on that tier**, and the output says which it is, and which
  the baseline's own is when the two differ (an exact baseline whose only moved lever is the
  surrogate's is confirmed surrogate against surrogate).
- A named forecaster with no cell on that season is listed in the record
  (`confirmation.skipped`) and under the printed table, with `replay`'s reason. If the search
  read it, there is **no verdict**: the rule does not rest on the forecasters left. (The check
  before the first pair refuses such a tune, so this is met only when the files changed under a
  tune in flight.)
- **A cell that is there and not read is another thing.** It is `espn`'s when that season
  fails its freeze check, which only the season's own games show. (An oracle's row is a
  yardstick in the search too, so it is never one the search read.) The two cases side by side,
  for a forecaster the search read:
  - **no cell at all** on the season confirmed on: no verdict;
  - **a cell there and not read**: its row is in the table, marked "not read", and the verdict
    is stated on the other forecasters. Its line never says "recommended" alone: it says which
    forecasters the set was confirmed on and names each one that went unconfirmed, with why
    ("confirmed on prior alone, not confirmed on espn (its stored projection of that season
    fails the freeze check), which the search read"). The record's verdict block lists the two
    (`verdict.read`, `verdict.unconfirmed`).

  A set confirmed that way is confirmed under fewer forecasters than it was searched under,
  and the line is there so that it is read so.
- **The rivals.** The pair is played against the run's rivals, and again against static ones
  when the baseline's rivals are not static. Both cells are in the record. An edge against one
  kind of rivals only is flagged: against rivals that never move it may be an edge over nobody,
  and against one model of rivals only it may be an edge over that model.
- **A pair that is one seat is not planned.** Against static rivals the final arm can be the
  baseline's seat: what moved is read there only through the run's rivals (a mirror reads the
  surrogate's days on the exact tier). `replay` would refuse that pair, so the tune asks before
  the look is counted, plays the pair against the run's rivals alone, records the other kind as
  "the baseline's seat" (`confirmation.one_seat`, with each name the two arms differ in), and
  flags an edge against the run's rivals as one kind's only.
- **What only the pair's own plan finds** (a draft a named league shape cannot fill on that
  season) is met at the end. The tune then ends refused, with the final set in its record and
  `confirmation.status` saying why it was not played. No look is counted: the line is appended
  after the pair is planned and before it is played.
- **The verdict is stated on the finish**, the user's aim: playoff odds and final rank. A cell is
  ahead when its change in playoff odds is above zero, or its change in final rank below zero
  (a better finish), by more than one SE, and neither is the other way by more than one SE. The
  final set **holds** when every forecaster read is ahead against the run's rivals, is
  **against** when one is behind, and is **not shown** otherwise. The standings' measure is
  printed beside and decides nothing here. A path the audit voided, a forecaster the search
  read with no cell, or a cell with no SE, is no verdict.

**What a verdict means, and what it does not.**

- It is advisory. The words are "recommended" and "not recommended", never more.
- **One withheld season is one realization of the world.** Its SE is over the paths (the seats
  and the draws), not over the season's own chance: another season could have gone the other
  way. A verdict that holds is evidence, not proof.
- It is one league kind's. The flags name the league (its shapes, its scoring and format, its
  held slots, its waivers and budget), a tune's search and confirmation are played in it, and
  nothing is pooled across kinds. The kind is the shapes as played and the rules, not the name
  a flag gave them: one shape named with `--grid fixed` or with `--league` is one kind, and
  its looks are counted together.
- It is the forecasters' the search read, every one of them. A set ahead under one forecaster
  and not under another does not hold, and a forecaster with no cell on the season is no
  verdict. The one exception is a cell the season's freeze check leaves out: the verdict is
  stated on the others, and its line names that forecaster as not confirmed ("The
  confirmation", above).
- A tune with `--confirm none`, or one whose search moved nothing, has no verdict. A search's
  set alone is no recommendation: it was chosen on the seasons it was searched on.

**The ledger.** A look at the confirmation season spends it: after enough looks a set can be
chosen to suit it. So every look is counted.

- The ledger is `data/sim/confirmation-looks.jsonl`, the one a written `replay` of the season
  already appends to. It lives under the data folder a run names, never in the repo.
- A tune appends one line before its first confirmation pair is played: when, the tune's name,
  its spec's hash, the code's commit, the fit's hash, the search's seasons and forecasters, and
  the league kind. One line covers both kinds of rivals.
- The record (`confirmation.look`) and the printed verdict say **"look n for this league kind"**
  and the line's number in the whole ledger, where a replay's looks are counted too.
- A second look is counted, never hidden and never refused.
- A tune taken up again counts once. The same tune started again in a new folder reads the season
  again and is another look.
- A piece learns whether it may play the confirmation's pair (the hour's rule, the routines'
  window, `--max-minutes`) before that pair is planned, so a piece that is stopped there has
  read none of the season's games. What the check before the first pair reads of the season is
  what was on file before it began (its draft table, a stored projection), in every piece and
  in the dry run.
- A finished tune whose line the ledger no longer holds (the file removed, the folder copied
  without it) says which look it was from its confirmation pair's own record, says the ledger
  lost it, and adds no line. A folder with pairs and no `tune.json` is refused by name: the
  record says when the tune was started, which is how its look is found again.
- A dry run writes no line. Neither does `--confirm none`, nor a tune confirmed on another
  season: the ledger's numbers are looks at the confirmation season.

**Pieces, the estimate and the guard** are a screen's.

- Each pair is its own unit, written when it ends to `data/sim/tunes/<name>/`: a value's pair as
  `p<pass>-<lever>-<nudge>.json`, a second stage's as `d1-<knob>-<axis>.<situation>-<nudge>.json`
  (its key's `@` made `-`, as a screen's split pair's), the confirmation's as `confirm-run.json`
  and `confirm-static.json`. Each is the pair's record as `replay` writes it with one `tune`
  block. A step names each played value's file, and two pairs that would be kept in one file are
  refused by name.
- `tune.json` is the tune's record: the spec, `tune_version` 2 (1 before the second stage), the
  order and where each place
  comes from, what the screen named was played under that the tune is not, every step (each
  value's pair with its result, the choice and why), the final set, the confirmation (each
  cell's differences, finish, mechanism counts and `replay`'s mark when the rule does not read
  it, a forecaster with no cell, a kind of rivals that is one seat, the look, the verdict) and
  what is left. Everything that is a time sits under `timing`.
- Running the same command again plays only what has no record yet. It first checks the spec
  against the one the folder was started with (a screen's spec, and the tune's own: the levers
  in their order, the passes, the season confirmed on, the screen named, `tune_version`).
  Another spec is refused by name.
- `--max-minutes N` starts no pair whose estimate would pass N minutes from the start.
- **The estimate.** One task of each lever's first pair is timed before anything is played. The
  whole tune's estimate is every value of every lever, as the baseline lists them, for every
  pass, **and the confirmation's pairs**. `--dry-run` prints the order, the values, the
  confirmation and the total, and writes nothing, the ledger included. The total is "about":
  a later pass from a moved value can list more pairs, and a lever that has no pair from the
  baseline (it is read only once another has moved) is timed inside the search, when it first
  has one.
- **The guard.** The rule for a run over an hour (`--announced`) reads the whole tune's estimate,
  the confirmation included, whatever a piece of it takes. The routines' window is read against
  the piece. Because a search can grow past its plan, **the hour's rule is read again before
  every pair**: the pairs met so far, this one and the confirmation still ahead. A tune that
  comes past the hour that way stops refused, its record written, until it is announced. A
  tune that was announced, or whose estimate the caller gave (`--expected-hours`), is not asked
  again. `--announced` is passed only on the user's word: it says the run was announced on the
  tracker and that the user said to start it.

**What a tune cannot say.** It searches one lever at a time, so it does not see two levers that
only help together. It tries a few values a lever, so "the best of those tried" is all a step
claims. The estimate lists the values from the baseline, and a later pass may play values it did
not list. The check before the first pair asks what a season's files say; what only a whole plan
of the confirmation's pair finds is still met at the end.

## The capability log (`sim/capabilities.py`, PR capabilities)

The user's ask (2026-11-23): mark when the simulator's capabilities change, so a change in a
result can be read as "a knob did this" or "the simulator changed", never left to guess. The log
is a table of marks in the package, oldest first. Each mark has an `id`, the `date` it landed on
main, its `pr`, a `kind`, a `title`, `words` (two lines at most, plain, no number), the versions
it is the first to have (`replay_version`, `screen_version`, `tune_version`; none for a change
that stepped none) and `takes_in`, the live engine's changes it brought in, by issue.

- **Kinds**: `world` (the simulated league: its rules, the rivals, the draft, waivers), `seat`
  (what the seat's policy can do, a knob given a reader), `engine` (a live rule the simulator
  mirrors, taken in), `measure` (how outcomes are counted or recorded).
- **Backfilled** from the version comments and `REPLAY_VERSION_WHY` in `cli.py`, `screen.py` and
  `tune.py`, and main's history: one mark for each version step from the first replay to today,
  and a mark with no version for a change that added a capability or moved what a run plays
  without stepping one (an add's week, the executor's held-slot moves, a held move's slot, the
  daily audit and counts, the season term, gate five's record and its kept-gain rule, the
  trace).
- **The rule that makes it stick.** `tests/sim/test_sim_capabilities.py` fails when
  `REPLAY_VERSION`, `SCREEN_VERSION` or `TUNE_VERSION` is not the last one the log holds, or a
  version from one to its last is held by no mark or by two. So a PR that steps a version (the
  replay's history is in **The replay: what a seat knows**, the screen's and the tune's in their
  sections) cannot merge without its mark. A change that adds a capability without a version
  step gets a mark too, of its kind, with no version.
- **A run's capability** is its `replay_version` and the last mark at or below it that steps the
  replay's version (`capabilities.at`). A mark with no version is dated only, so a run's version
  cannot place it; the lab draws it on the time line by its day.
- **One zone for days: Central.** A mark's date is the Central day its PR merged, the notes
  date live's changes the same way, and a run's start is read as its Central day
  (`capabilities.central_day`, the US rule written out so the core reads no zone database).

## The lab (`sim/lab/`, `cli.cmd_lab`, PR lab)

    python -m pickandroll.sim [--data DIR] lab [--host H] [--port P] [--notes FILE]
        [--explainer FILE] [--check]

The simulator's own small app: one page over the records on the box, for reading what was played,
what it found and how far to trust it. Five parts: a pure model (`lab/model.py`, in the core the
boundary test reads), a pure view of a trace (`lab/trace_view.py`, in the core too, PR viewer),
the records' reader (`lab/records.py`), a stdlib HTTP server (`lab/server.py`), and the page
(`lab/static/`: plain script and style, no build step, served beside the module; the Season
tab's player is `season.js`, the Runs tab's `runs.js`). A pure
view of a screen as it is played (`lab/screen_view.py`, PR live screen) sits in the core beside
the trace's, and so does the Runs tab's road (`lab/road.py`, PR runs view).

**What it never does.** It answers `GET` only; any other method gets 405. It writes nothing, plays
nothing and starts no process (the code's commit is read from the checkout's `.git` files, not by
running `git`), and the server asks nothing of anywhere. The page's two font links (Google
Fonts, linked as the live site links them, with system fonts behind them) are the only things
the viewer's browser loads from elsewhere. It binds the one address it is given, loopback
(`127.0.0.1`) by default, on port 8790 unless told otherwise; a wildcard address (`0.0.0.0`,
`::`, an empty host) is refused by name, so serving on the tailnet means naming the box's own
tailnet address. It simulates nothing, so it takes no guard, and it never starts itself: the
lead starts it.

**Routes.** `/` is the page and `/static/<file>` its files (a path that leaves that folder is not
found); `/api/model` is the model as JSON (a model that fails to build answers 500 with one line
naming the error's kind, never a dropped connection); `/explainer` is the explainer's built file
(`--explainer`) wrapped in a plain document for the Explainer tab's frame, or a short page saying
none was given; `/healthz` answers `ok`. `/api/traces` lists the traces as the model does, and
`/api/trace/<name>` is one trace as the Season tab plays it (its view, kept until its file
changes). `/api/screen/<name>` is one screen as it is played (PR live screen; the Runs tab reads it): a
name that is not a folder's shape (letters, digits, `-` and `_`, up to sixty) or not a folder of
`data/sim/screens/` once resolved (a link out of it is not followed) is not found; a record that
cannot be read or is not a screen is refused by name (422), unless an earlier read of it was
good (below). A name that is not a trace's shape (letters, digits, `-` and `_`, as the `trace`
command makes it) or not a file of `data/sim/traces/` is not found, before any path is made of
it; a file there that is not JSON, not a trace or a trace of another version is refused by name
(422). Each answer carries `no-store`, `nosniff` and `no-referrer`.

**The model.** Built from the records each time a request finds them or the notes file changed
(each file's path, modification time and size), and kept otherwise. It reads every screen's
folder, every tune's folder, the written replays under `data/sim/runs/` (a run of another kind
is counted and not shown), each trace's line under `data/sim/traces/` (PR viewer), the
confirmation ledger and the notes. A record that is not JSON is
refused by name and the rest is read. A replay writes `seasons` and `cells`; one written before
them holds `season` and `forecasters`, and both forms are read. A time written without an offset
is read as UTC, so runs whose times differ in that way sort and lie on one time line together.
Nothing a record holds is shown as a list's or a mapping's repr: a shape's `slots`, its list of
positions, is shown as their count. Every number the page shows is in the model; the script
formats it and lays it out. What a section needs and no record holds is said as "not recorded",
and the model lists those gaps (`generated.lacks`).

- **Rulesets.** A run's ruleset is its league's rules less the rivals' (`rival_bids`,
  `rival_scale`): runs whose leagues differ only in how the rivals bid are one ruleset. Its key
  is `rs-` and a short hash of those rules' canonical JSON. No ruleset is named in the code: one
  is called by its format and waivers unless the notes name it, and ordered by its first run
  unless the notes order it. A ruleset with no screen and no tune (written replays alone) is
  not listed on Overview or Checks; its runs stay on Runs under its name.
- **The baseline.** Arm A of a played screen row whose `both` holds nothing but its `tier` (every
  row records the tier it plays on there; a row that sets anything else in both arms plays
  another baseline), the first such row in the screen's order. It is never simply the first
  row. With none, the overview's first stage says "not recorded".
- **Survives and did nothing.** These are the record's own, on the league's measure, in that
  cell. A row that did nothing is no try. On another outcome, "clears one SE" is worked out from
  that outcome's mean and SE (the mean's size above the SE), and the page says that is not the
  screen's rule.
- **Levers.** A table gives each lever a label and this README's words for it (`model.LEVERS`).
  A lever not in it shows its name. Every row shows its values, a to b as the record holds them,
  and the record's nudge text. `season_weight`'s baseline is 0 and its nudges add a weight.
  Each lever also has a `plain` line (`model.lever_plain`, PR runs view): what the knob does for
  the seat, in the seat's words, short and in none of the simulator's shorthand. The Runs tab
  shows it and keeps the README's words for the hover; a test holds every lever to one.
- **Performance.** Four stages a ruleset, on its league's measure: the baseline; the strongest
  gain a screen saw upward (a screen's row, not a recommendation); the tuned set on the season
  its search played; and the tuned set on the season it confirmed on. Without a tune the last
  two say "not run". With one, they show the final set, the search's gain, the confirmation's
  gain against the run's rivals and against static rivals, and the share of the search's gain
  the confirmation kept. The search's gain is the sum of the taken steps' means; the steps share
  paths, so it has no SE.
- **Runs** (the Records tab since PR runs view). Each screen, tune and written replay: its ruleset, seasons, paths, seed, pairs done
  and left, the rows not played, what cleared, its pieces with their recorded start and end on
  one time line, its audit and its code. A tune also gets its own table: the search lever by
  lever, each value's mean, SE and standing, the final set, and the confirmation's cells and
  verdict. The traces have a table of their own (PR viewer): the pair and its values, the season,
  the path and seed, the days the arms decide differently, the check, the code and when it was
  made; a trace's name opens it on the Season tab. The lab plays nothing: the lead makes a trace
  with the `trace` command.
- **The seasons' ledger.** Every season a record or the notes name. Its role comes from the notes
  when they give one. Otherwise it is the code's hold-out; a season a tune confirmed on, or the
  code's confirmation season; a season a screen or a search played; or a replay's. Beside each
  role, how many screens, searches, confirmations, replays and traces (PR viewer) played it and
  how many of the ledger's looks name it. A season kept back to
  confirm on is in no record until a tune confirms on it, so it comes from the notes.

**The checks.** Recomputed on every build, a ruleset at a time, on its latest screen.

- **Luck.** A try is a played cell that did something, and not a bracket test (the measure
  cannot see it: the panel says the bracket tests apart, with their count). With no real
  effect, a difference over its SE is about normal. So about 0.317 of tries clear one SE (half
  each way), about 0.0455 clear two SE, and the bar corrected for the number of tries (the
  normal quantile of 0.025 over that number) is cleared by luck alone 0.05 times in all,
  however many tries there are. The page sets what was seen beside what luck alone would give.
- **The flags.** Each is computed from the records:
  - **one season** and **one seed**: every searched figure is from one season, or one seed;
  - **fast tier only**: no row played on the exact tier;
  - **shared baseline**: every pair is measured against the same baseline paths, so the rows are
    not independent tries;
  - **size of what cleared**: most of what cleared one SE is within two;
  - **strict bar**: nothing clears the corrected bar;
  - **direction**: what cleared splits both ways about as luck would;
  - **confirmation season**, a problem: a season kept to confirm on was played by a screen or a
    search; a watch, naming them, when only a written replay played it or a look on the
    confirmation ledger names it (a tune's own confirmation is what the season is kept for, and
    is neither), or when one ruleset's tunes confirmed on it more than once (it was unseen only
    the first time; two rulesets confirming once each is no watch), or when a trace played it
    (PR viewer); ok when nothing has;
  - **hold-out**, a problem: the code's hold-out is in a run's or a trace's seasons; a record
    that names another hold-out is a watch;
  - **audit**, a problem: a breach or a voided path in a played pair.

  A flag about one ruleset's world (its rivals, say) is the notes' own, shown with the others and
  marked as the lead's.
- **What they do not prove.** A clean set of flags says the records hold no sign of these faults.
  It does not say a lever helps: the luck figures treat tries as independent, and a screen's rows
  are not (the shared-baseline flag). A flag reads the records, not the simulator's code. Nothing
  on the page is a recommendation. A tune's confirmation is the only figure meant to be
  believed, and it is one season, played once.

**The notes file** (`--notes`, JSON, the lead's). An object whose sections are all optional:

- `state`: `{"running": text or null, "text": text}`, the header's line, and optionally
  `pieces`, the planned pieces in words, one line the live view carries as its `plan` (PR live
  screen; the lab's version 2; the Runs tab does not draw it);
- `queue`: items of `title`, `what`, `state` (`word`, `running`, `later`, `done` or `planned`),
  and optionally `size`, `say` and `station` (PR runs view): one of the Runs tab's stations
  (`model.ROAD_STATIONS`: `first`, `engine`, `fresh`, `tunes`, `situation`, `dynamic`,
  `exact`, `many`). A ruleset with no run on that station shows the item's state there (`word`
  as "waits for your word", `running` as "next", `later` and `planned` as "later", `done` as
  "no run"); a station no item names says "later";
- `assessments`: items of `date` (YYYY-MM-DD), `level` (`ok`, `watch` or `problem`) and `text`,
  and optionally `run` and `ruleset`;
- `looks`: items of `name`, `date`, `what`, `result`, and optionally `issue`;
- `openings`: items of `title`, `why`, `state` (`asked`, `planned`, `idea`, `later` or `done`),
  and optionally `cost`;
- `proposals`: items of `date`, `title` and `text`, and optionally `state` (`asked`, `taken` or
  `declined`);
- `seasons`: items of `id` (a season said as 2022-23), `role` (`search`, `confirm`, `holdout`,
  `current` or `replay`) and optionally `note`;
- `rulesets`: by ruleset key, `{"name", "order", "flags"}`, each optional, a flag being
  `{"level", "title", "text"}`;
- `engine` (PR capabilities): the live engine's changes, items of `date`, `issue` (`#485`),
  `title` and `words`, and optionally `taken_in`, the replay version that took it in, or null
  while the simulator has not. The lead writes one for each word the master posts on #172. A
  mark of the capability log whose `takes_in` names the issue closes it whatever the notes say.

Every text must be non-empty. A section, a field or a value outside this is refused by name: the
command will not start, and a file that turns bad while the lab runs is said in the model's
`generated.notes` and left out. Without a notes file, the sections that need one say "no notes
file".

**The pages.** Runs (**The Runs tab** below; the first tab, and the page a bare address opens,
since PR runs view; `#results` and `#screen`, the Results and Screen tabs' addresses until then,
land on it); Overview (a card a ruleset, the four stages, the queue and the latest
assessments); Knobs (a line at its top: one row is one pair of a screen, one knob moved one step
against today's settings; then one ruleset, or the first two side by side with whether a shared row agrees
or splits, by outcome, raw or in SEs, by lever or best first); Checks (the luck bars and the flags
a ruleset, the seasons' ledger, the assessment log); Records (the table, the time line, the
short looks, the traces, the tunes; a screen's or a tune's name opens its board on the Runs tab;
the Runs page until PR runs view, its hash now `#records`); Season (**The Season
tab** below); Openings (the proposals and the
openings from the notes); Explainer (a frame of `/explainer` under the header). The layout holds from a wide
screen to a phone. The tabs keep their width and wrap on a narrow page; the header's line yields
to them: it wraps under the tabs, and a line longer than the page is cut, its full text on
hover. A row's tip shows on hover, or on a tap on a touch screen (a tap elsewhere
hides it). Everything drawn from a record goes through the page's escape, numbers included.
While the tab is visible the page asks for the model about once a minute and draws again only
when the model was built again, keeping the reader's tab, Knobs switches and scroll (the
Explainer's frame is not reloaded); a tune's pieces show as they land. A model that could not be
built leaves the last one on the page and says so in the header.

**The Runs tab** (PR runs view) shows the programme as a road and each run as a board, for a
reader who has never seen the simulator: plain words on the page, the code's terms on hover
only. It is the model's `road` (`road.of`, which `model.build` calls last), read from the
model's own sections and the records it was built from: each screen's record and its pair
records, each tune's record, the notes (`queue` and its `station`, `assessments`, `stands`) and
the capability log. For a screen in play or paused between pieces it also asks
`/api/screen/<folder>` (**A screen as it is played**, below) every fifteen seconds while the tab
is visible.
Every figure is a record's; the page types none.

A poll draws again only what the view feeds (the track and its words, the Played chart and the
test in view), and each only when its drawing changed; the bar of the pair in play fills in
place. So the road, the strip of the run's facts, a hover, the focus and a box's scroll stay as
the reader left them. A pick draws again only the chart, the strip and the test in view. A model
built again (read about once a minute) redraws the tab in place and keeps the run, the outcome,
the test in view, the focus and the scrolls.

- **The road's head**: the lead's "where it stands", its first line (the rest is in the footer),
  and the legend of the marks' shapes. Nothing in it opens or folds.
- **The road**: the stations left to right in the order of work (`model.ROAD_STATIONS`), a lane
  a listed ruleset (private above, public below), each run a mark on its station with its
  state (played, in play, paused between pieces) and one headline: how many separate tests and
  how many came out clearly better, a bar of tests written while it plays, a tune's verdict in
  short. A run's station is the record's (`road.station_of`): a screen whose rows split a knob
  by situation is a situation screen, one played on the exact tier alone an exact-rows screen,
  one of an engine live has left a first screen, any other a fresh screen; a tune with a dynamic
  stage or a split knob is the dynamic stage, any other a short tune. A station with no run for
  a lane takes the notes' queue item that names it, else "later". The capability that took in
  live's update is the dashed line the road crosses, and a run of an engine live has left is
  dimmed (its shape and words fade; the pill stays solid over the lane's line). The road scrolls sideways on a narrow page, its lane names kept in view: on load and
  on a jump it brings the chosen run's mark into view, and otherwise stays where the reader left
  it.
- **A board** (the lead's third brief, after the user picked a sample): nothing waits behind a
  click. Top to bottom: the board's head (the run, its days and state, and the transport for a
  screen in play or paused); one strip of the run's own facts, five groups in a row on a wide
  page (Built's census; what both sides of every test hold the same, as one wrapping line; the
  knobs on the list at today's values, the one the test in view moves lit with its step; Read;
  today's settings on every outcome, as a small table); then two panels, Played in full on the
  left and the test in view on the right (side by side, a screen's test in view stays in sight
  under the page's header while a chart longer than the window scrolls, and a panel taller than
  the window scrolls in its own box; stacked, it does not stick; a tune's panels stay put); then
  a footer of three open columns (what this does
  not show and the lead's reading; where the whole programme stands; how to read this: what a
  knob is, `road.KNOB_LINE`, and `road.ABOUT`). A tune's strip holds its census, what its sides
  hold the same, its search then its test, and its Read; its left panel is the search's
  ladders, its right the test of the set it kept, then the search's rule in plain words
  (`road.RULE_PLAIN`) with the record's exact words small under them.
  A click only changes the test in view, the outcome, the run or the playback. Left and right
  walk the runs along the road (by station, then lane, then day); up and down step the test in
  view to the one before or after it in reading order (a fresh screen's chart top to bottom, a
  situation screen's grid a line at a time); the panel's two buttons do the same, and a click on
  a row or a cell puts its test in view (on a narrow page, where the panels stack, it also
  brings the panel into view). Side by side, a key or a button that moves the test in view to a
  row or cell out of the window scrolls it in by the nearest edge, below the page's header; one
  in sight, or one clicked, stays put. Stacked, a key or a button leaves the page where it is,
  since the reader is on the panel. Every point has an address, `#runs/<run>/<outcome>/<test>` (a
  tune's is `#runs/<run>`). A key with Alt, Ctrl, Cmd or Shift held, a key in a field and a
  step past either end are left to the browser. A hash that names no run keeps the run in
  view; with none in view, or for a run not on the road, the tab opens on the run in play, else
  the one paused, else the newest. An old address that names one of the board's old panels
  (`#runs/<run>/<panel>[/<outcome>]`, `road.PANELS`) lands on its run, its outcome kept; an
  unknown test falls back to the run's first. A model with no road, or a road with no run, says
  so. A situation screen's title says so.
  - **The census** (PR runs view, the statistics pass), first on the strip: what the run
    played, as a drawn multiplication, each factor its number and label and the product large
    (`board.census`): the numbers and signs keep one row, and a label breaks into lines under
    its own number. A screen's: its tests that play (written, in play or waiting) × the
    simulated seasons a test (× its cells, when a test plays more than one season or set of
    projections) × the two plays (today's settings, then with the one change) = the seasons
    played; what one season is (the teams, how many make the playoffs, the playoff weeks, from
    the pairs' league when they played one shape); the tests listed and not played, apart; and
    while it plays, the tests written of those that play and their seasons played so far. A
    tune's: its search (the values tried, so far while it plays, × the seasons a value × the two
    plays), then its test (a test a kind of rivals and set of projections in the record × their
    seasons × the two plays), or the test's status while it is not played. A factor the record
    does not hold reads "n/a" and no product is made up. The road's mark carries the product on
    hover. For a run in play the head's line names the test in play's seasons played so far
    (the progress file) beside the tests written.
  - **The test in view**: a screen's board always has one. On load and on a jump to a run it is
    the first played test in reading order, else the first test; it holds through a poll, a
    model built again and the playback (drawn as of the playhead). Its panel gives the test's
    number, the knob's label and its plain line; its step ("Today 2. In this test 3, in the
    opening only. Nothing else changed."), with a situation screen's situations (the one it is
    changed in lit) and the share of the seat's days spent in that situation (the record's
    `days_*` counts, on the side with the change, over the axis's days); its **statistics
    card**: a row an outcome, today's side → the side with the change, and the change ± SE with
    its look (◆ marks the outcome the screen reads on, ↓ final rank, where lower is better);
    live's update's columns read update on, update off, on against off. An outcome a bracket
    test cannot move reads "cannot move" and one the record does not hold "not in its record",
    never a 0. Then the seasons' split on the measure from the pair's `by_path` (better, the
    same, worse, as a three-part bar with its numbers, and the change season by season as small
    bars), or, with no `by_path`, a sentence that says the record keeps none; the test's size
    as a picture (the simulated seasons as a block of dots drawn twice, today's settings and
    with the one change, the count large over each and a dashed line joining each row of one
    block to the same row of the other: the same seasons both ways); what the seat did, a
    season, today's side and the test's (the counts the record keeps, in plain words); the
    record's file; and buttons to the tests before and after it. A test not yet played, or in
    play, gives its step and its state in words, no number (the one in play its seasons played
    so far, from the progress file). The first column of a situation screen's grid (the fresh
    screen's same step in every situation at once) can be put in view by a click; it has no
    number of its own, so up and down and the default pass over it.
  - **Played**: how many separate tests, and that each moved one knob alone (in one situation
    only, for a situation screen); a screen's tests numbered in the chart's order, the knobs'
    groups first and live's update (on against off) last, each a dot and a bar of one SE either
    way, its change and SE in a column; a situation screen's grid, a line a knob's step and a
    column a situation, its first column the fresh screen's same step in every situation at
    once; a tune's ladders. The test in view is marked on the chart. A **bracket test** (a cell
    of `phase` at `bracket`, told by its axis and situation, never by a zero): the regular
    season is over before the bracket starts, so the matchup and category wins, the playoff
    odds and the final rank cannot move whatever the knob, and its record shows no change on any
    of them. Its cell reads on the record's title odds instead, with their SE and their own look
    (`road.BRACKET_OUTCOME`), in a column set apart on an axis of its own and labelled so, never
    on the grid's shared axis; one line says why (`road.BRACKET_LINE`), under the grid, in the
    test in view and on the hover; a record with no title odds says so ("no title odds"). A line
    of bracket cells alone has no reference in the first column: a step in every situation at
    once is not a step in the bracket alone.
    **The outcome switch** over the chart or grid (matchup wins, category wins, playoff odds,
    final rank, title odds) draws every test's change on the outcome chosen, on one axis an
    outcome (`played.domains`, over the tests that read on it). The screen's own measure keeps
    the record's rule for "clearly"; another outcome is judged by its size against its SE. On
    the measure a bracket test keeps its column apart on the title odds; on the title odds
    every cell shares the axis; on any other outcome a bracket cell and its column read "cannot
    move". Final rank says lower is better, and its marks fall on the side its direction says
    (◀ worse, better ▶). The address keeps the outcome; a jump to another screen keeps it, and
    an outcome the road does not list is ignored.
  - **Read**, on the strip: a screen's counts of how many tests came out clearly better, clearly
    worse or with no clear difference, of the tests the measure can see, by the record's own
    rule as the model's results count them (`model.screen_result`), its head naming the measure
    they are on; its bracket tests counted apart, "bracket tests, read on title odds", here and
    on the road's mark's hover, and never among the largest changes, which are on the measure;
    the largest gain and the largest loss on the measure, each its test's number, knob, step and
    situation and its change ± SE, of the knob tests the measure can see (never live's update,
    which reads the other way round, nor a bracket test), or that none moved it that way; the
    rule behind "clearly" (one SE) as a line of its own. Beside it, today's settings on every
    outcome, the baseline play's mean ± SE (an outcome the baseline does not hold left blank).
    The tests written and the seasons played are the census's. A tune's Read: its test's change
    in the playoff odds and the final rank, and its verdict as one chip.
- **The transport**, in the run's header for a screen in play or paused: play and pause, three
  speeds, Now (follow it live) and a track to drag, over the screen's story (its pieces, pauses
  and tests written) from the live view. At the playhead a test written later is drawn as
  waiting and the one then in play as in play, on the chart and in the test in view.
- **Words and layout.** No block of the tab's text runs past about 140 characters, no result's
  figure stands inside a sentence, and none of the simulator's shorthand (B less A, arm, paths,
  pair) shows outside a hover: a test renders the tab on made-up records, every run and every
  test in view, and holds it to that. The reference words (the lead's reading, where the
  programme stands, how to read this, a tune's rule step by step) are open on the page and kept
  free of shorthand, but may run longer. The Runs tab uses the page's whole width with small
  margins (the other tabs keep theirs). At 1440 by 900 the road, the board's head, the strip
  and both panels of a 36-test situation screen fit one screen, the footer below; a wider
  screen is used, not centred; narrower, the strip wraps, then the panels and the footer stack;
  at phone width it is one column with no sideways scroll of the page (the road, the chart and
  the grid scroll sideways in their own boxes, the transport wraps).

- **The census's names.** A screen's census names its counts as the Played panel's head does:
  until it is finished, the tests to play and their "seasons in all" (beside "seasons played so
  far"); once finished, the tests played and the seasons played. When a screen lists tests it
  does not play, the head says both counts, "N tests listed, M played" (or "to play"), and so
  does the road's mark's hover; the census says the rest apart, "more listed, not played".

The Results and Screen tabs are gone since this PR (the lead's direction, after the user's
look): each run's outcome is on its board here and a screen as it is played under its
transport, and their old addresses land on this tab. What the Screen tab drew that this tab
does not: the work left by the screen's estimates with its end "played on without a pause",
the notes' planned pieces, and the live view's cautions (the view still holds them). The lab's
version is 4 since this PR (the model's `road`, a lever's plain line, a screen row's
`override`, a queue item's optional `station`, a bracket row told apart, below, and no
`screen_view` section).

**A bracket test on Knobs, Overview and Checks.** A bracket test's record holds 0 with SE 0 on
every outcome the standings decide, which is no reading: nothing there could move. The model
tells it by its axis and situation (`model.bracket_row`, never by a zero): its Knobs row is
marked `bracket` and holds no difference on those outcomes (`cannot`, said "cannot move: the
standings are final before the bracket starts", `knobs.cannot`), only the title odds' as the
record has them, so Knobs draws it as cannot move there and with its figure on the title odds;
Overview's "changes tried" leaves it out of the tests tried, the cleared counts, the luck
expected, the spark and the strongest gain, and counts it apart (`tried.bracket`, "bracket
tests, read on title odds"); Checks' luck bars leave it out of the tries, a ruleset's and in
all; a shift across capabilities leaves it out.

**The results** (PR results tab) say what each run found, in plain words, for a reader who has
never seen the simulator: one card a screen or tune under the data root, newest first (a written
replay has none). It is the model's `results` (`model.results_of`): every figure on it is a
record's, every line the model's. The Results tab drew the cards until PR runs view; the Runs
tab's road and boards read them now (a run's state and counts, a tune's search and its test,
the lead's reading, where it stands). A card holds:

- **How to read this**, always at the top: a pair, a screen and a tune in a line each
  (`model.READ_HOW`); a screen finds candidates and judges none, and only a tune's last step is
  evidence.
- **Where it stands**, under it, only when the notes hold `stands` (`{"date", "lines"}`, one
  line or more, optional): the lead's own summary across runs, with its date. It is the one place
  on the page whose figures are typed, not read from a record, and it says so.
- **A card's head**: its title in plain words, the ruleset and the kind ("Public leagues: tune";
  two runs of one ruleset and kind are told apart by their days); then the Central days it was
  played (from its pieces), the folder's name, its state (played, in play, paused between pieces
  or not started), and the capability it was played on. A
  run of an engine live has left (behind live when it started, or live changed since: the
  Overview's "of an engine live has left") is folded shut, and says so in words: a figure from
  before a capability mark is not carried across the mark.
- **What it did**, a sentence from the record: a screen's single changes played (so the
  sentence and the counts under it add up), those listed and not played and those left, apart,
  its paths and season, and the engine row; a tune's levers, its paths and season and the season
  of its test. A tune not finished says its next step in a line: how many levers are searched
  while the search goes on, "Search done; the test is next." once the final set is chosen and
  the confirmation is not played.
- **What came out.** A screen: today's settings on the league's measure and the playoff odds (arm
  A of the baseline row); how many single changes cleared one SE upward, downward, both ways in
  different cells, stayed inside one SE (level), did nothing, were not played or are left; every
  change that cleared upward, best first, and the three largest that cleared downward (and how
  many more), each with its values, its difference and SE on the measure and on the playoff
  odds. The row that turns live's update off at once (`all-off`, `screen.ALL_OFF`) is not a knob:
  it is shown apart as the engine's own update, in two sentences: what the update is (live's
  changes the capability mark `model.ENGINE_MARK` took in, by issue, and the day live made them,
  from the notes' `engine`; the knobs it moves in a tip), switched off as a whole in this one
  pair, the engine's change and not a knob's; and the difference with the update on, against it
  off (the row read the other way round). A tune: each lever searched, its values with their differences and the record's
  standing, "moved to" or "stayed at"; the levers not searched yet (the first "in play now" while
  a piece plays). The record holds a lever's step only once its search is decided, so the lever in
  its search (in play, or paused between pieces) lists the pairs of that search already written
  in the folder (`model.written_of`), each as a searched value is listed, with how many are played
  so far and that nothing is decided until all its values are played. Only this tune's pairs of
  the first stage's first pass for that lever, that no step names, are shown; a pair whose audit
  voided a path is counted and not shown, and a pair that cannot say all of that is left out.
  Then the final set; and its test on the season no search has played, against the
  run's rivals and against static rivals, under one fixed line (`model.TEST_READS`): the verdict
  reads the finish (playoff odds and final rank) against the run's rivals, and the league's
  measure is shown beside it and decides nothing. Each cell says the record's own finish for it
  first (`tune.finish_of`'s words: ahead, behind, both, no difference beyond one SE, no SE), then
  the playoff odds and the final rank (lower is better) with their SEs, and last the league's
  measure, labelled as deciding nothing and drawn in no side's colour, so a measure that clears
  one SE beside a finish that does not is not read as the verdict. Then the record's verdict in
  its own words (or the record's status: not played yet, nothing to confirm).
- **The lead's reading**: the newest assessment in the notes whose `run` names the run, else "not
  written yet".
- **What this does not show**, by kind: the run's seasons and one seed; that a screen sizes and
  never judges, or that a tune's search is not evidence and its confirmation is; and that nothing
  here changes a live setting.

A difference is better or worse only beyond one SE, on the outcome's own direction, and always
with its SE; inside one SE it is level. A screen's card reads its rows as the Knobs page does, so
a screen of version 6 (whose pair records hold no `by_path`) reads as one of version 8. A tune's
state is read as a screen's is (`model.tune_state`): its record writes `left` only when a piece
ends with work left, so while a piece plays the open piece says it is in play, and the Records
page's tune says "in play" too (it said "finished" before). The lab's version is 3 since this PR.

**The Season tab** (PR viewer) plays a trace: one path of one pair, both arms at once, day by
day. A picker lists the traces on the box (the pair and its values, where it came from, the
season, the path and its check, whose level sits beside it), and one line never leaves the tab
(it rides in the bar): one path proves nothing, a pair is judged on its record's figures over
every path, on the Knobs page. The layout (the mock's third cut) has the user's ok of
2026-11-23. From the top:

- **the bar**, kept on screen while the page scrolls: play and pause, the clock (the week, the
  day, day n of N), a scrubber, three speeds, and a strip of the weeks with both arms' results
  for the weeks played (a week's button goes to its first day). It starts playing when the tab
  opens. A day plays in three steps, the engine's solve, the day's moves riding in, the games
  going in, and the clock slows while a move rides so it can be seen;
- the trace's check at its level (checked; checked on its world and seat only; drifted, with
  what differed; not from a record), where it came from and the league;
- **the pair**: the lever and its values A to B, every setting of the two arms' specs that
  differs, and the ones they share folded away; then **where the arms decide differently**, the
  trace's days whose decisions differ (the set, what was queued, the claims) as buttons that go
  there, the first marked;
- **the knobs in force**: charts are for what moves (the lead's decision). A key of the days'
  knobs gets one when it changes through the season in either arm's own series, both arms on
  it, a needle at the day, the bracket's weeks shaded, the values at the needle beside its
  name in the ticks' own words (three significant digits, so a small fraction never reads as
  zero). A key the same every day in each arm gets no chart, even where the arms differ: one
  row above the charts says each such key's value, both arms' where they differ, marked. The
  week's stake level gets a chart only when an arm reads it; otherwise a line says it moves
  and neither arm reads it. A count and its cap share a chart (adds this week, adds today, the
  dollars left against the budget) and a cap gets none of its own. The charts come from the
  keys, so a knob that becomes a schedule is drawn with no change here; a table gives the known
  keys their words. One axis a chart;
- **each arm's move of the day**: two lanes, A above B. The roster in a steady order (a player
  keeps his spot; one who arrives takes the spot of the player his own move dropped, a landed
  add or a claim won, and only what no move names is paired by order; on the first day the
  roster before is that day's less its landed adds plus their drops, so a move that lands on
  day one rides too), each with the day's
  lineup slot, the day's arrivals riding in and the leavers riding out, a lit chip for a
  player who arrived today and a dashed one for a player only that arm holds; the arm's day in
  words (the tier and its solves, the set, what was queued and claimed with its bid, what
  landed or was decided, what was lost, and what the queue left out and the rule that stopped
  it); and a line saying whether the two arms did the same today;
- **the week's matchup**: a bar a category an arm, the seat's share against its opponent (for a
  category the lower total wins, the opponent's share), filling in as the day's games go in,
  and both arms' scores so far, won-lost-tied. A points league's running score is not in a
  trace (the trace names the points table, not its weights), so there the week strip carries the
  week's result;
- **the season's race**: the seat's place before each week for both arms against the playoff
  line, a tile an arm, then each arm's regular-season place and record, its bracket in words and
  any audit breach.

The view (`lab/trace_view.py`) works out everything the tab draws that a trace does not hold as
such: a category's share and lead and the score so far (the engine's own percentage and winner
rules), the steady roster and the spots that differ, the charts and which keys get one, the
day's words and the legends', and the places. The script draws and moves the clock and works
nothing out. On a wide screen the middle parts sit in two columns, each as tall as its own
parts (the pair, then the lanes; the knobs, then the matchup); on a narrower one they stack in
one column in the order above, the lanes fit a phone's width without a sideways scroll, and the
charts are drawn at their panel's own width so their labels keep their size. Players' names are
shown: the page is the lead's, on the box, and a trace lives under `data/` only.

**A screen as it is played** (PR live screen) is one screen's live view (`/api/screen/<folder>`,
`lab/screen_view.view`). The Screen tab drew it until PR runs view; the Runs tab reads it now,
for a screen in play or paused between pieces (its transport, the test in play on its board,
the seasons played so far). It reads only what a
screen already writes: its record (`screen.json`, written whole when a piece starts, after each
pair and when the piece ends) and, of each played pair's record, only when it started and
landed and its `by_path` (each file read once while it is unchanged); the run's progress file
while a pair is played; and the notes' `state.pieces` for the plan.
It plays nothing and writes nothing. It holds:

- **the story**: the pieces (an open one marked), the pauses between them and each landing,
  which the Runs tab's transport plays back (its "Now" follows the screen as it is played). The
  tab asks for the screen again every fifteen seconds while it is in play or paused and the tab
  is visible, and a reader at now stays at now: a test that lands appears without a reload;
- the screen's state (in play: a piece is open; paused between pieces, never "failed"; finished;
  not started), its league, measure, seasons, forecaster, seed, paths a pair, whether the
  baseline's knobs are as played (the record's `resolved`, version 8 on) or as given, and its
  rule in its own words;
- **the board**: every row in the list's order, grouped by lever under the lab's label (an
  override's row says its situation), each marked played (its difference B less A on the
  league's measure, its SE, whether it cleared one SE and which way, and the record's own
  "survives"; a pair that did nothing says that alone), in play, waiting, or not played (with
  the record's words for why);
- **the clock**: the pair in play since when, and how far it has come (its paths so far from the
  run's progress file, below, else an estimate); the counts played and left; the work left by the screen's own estimates, and once a pair has landed, the work left
  at the pace so far (the landed pairs' time over their own estimates, the pairs left taken at
  that share), each with when it would end if played on without a pause; each piece, its
  start and end and why it stopped;
- **the pair**: the one in play (or a row tapped), as two arms: the lever's values A and B, what
  both arms set (the tier), and the baseline's other knobs, the same in both;
- **the cautions**: a screen sizes and never judges (a lever that survives is a candidate for the
  tune, never a winner); one season and one seed; the capability it was played on, and when the
  simulator has moved since, that it is not set beside a screen of the current engine without
  saying so; and what is an estimate.

**Real progress.** When the screen's folder holds the run's progress file (the screen command's
**progress file** above), the pair in play shows its tasks done of the total as its bar, one mark
a finished path (B ahead, behind or level on the measure; a path the audit will void is marked as
such), and the mean of the paths that stand so far with their count, worded "so far, n of N
paths". The screen's rule reads a whole pair, so a pair in play is never set against it. A file
whose pair has landed is the record's to say, and one that says its pair was stopped inside its
tasks, or names a pair that is not the one in play, is said as such (nothing of that pair is
recorded) and nothing of it is drawn on the pair in play. A file that names the pair in play and
has gone quiet, last written longer ago than three times one path's own time (the pair's
`seconds_one` in the screen's estimates, `screen_view.QUIET_PATHS`), is said in words: no path
has come back since, and the piece may have been stopped from outside. With no estimate for the
pair nothing is said of it, and the file's time is still shown. The
story replays a landed pair's paths from its record's `by_path`, a mark a path drawn evenly over
the pair's time (the record keeps no time for a path, and the page says so). A pair record
written since PR trace keeps `by_path`; one written before does not, and its pair replays as a bar
alone. Without the file (a screen played on code before it) the view falls back to the estimate.

What is an **estimate**: without the progress file, how far the pair in play has come is the time
since its piece started or the last pair landed, against that pair's estimate in the record (`seconds_one` times
`tasks` over the piece's workers, taken before the first pair), never above the whole: past
it the pair reads "longer than estimated". The work left is the same estimates (and the pace so
far), in pieces: the screen plays between the box's quiet hours, which its record does not
know, so the end it gives is "played on without a pause", not a time of day. What it **cannot
know**: whether an open piece is still playing or was stopped from outside before it wrote its
end (a piece that is not the last and has no end is said to have stopped without writing it).
A record that is half written or cannot be read while the page asks again keeps the last good
read on the page, saying why and when; the screen writes its files whole (beside, then
renamed), so that is rare. The model is pure (a record and a clock handed in), and the board is
shaped so a tune's steps could take it later. Screen versions 6 and 8 are read; a record
without its rows, its `left` or its pieces is refused by name. The lab's model names each
screen's folder and its state (the lab's version 2).

**The capabilities** (PR capabilities) are read from the capability log (below) and the notes'
`engine` section:

- **each run** shows the capability it was played on (its `replay_version` and the log's last
  mark at or below it; "no recorded version" when it records none), what it was behind live in
  (`behind_live`: the live changes its version had not taken in, dated before the Central day it
  started) and what live changed since (`live_since`: the same, dated on or after that day): in
  either case its figures are of an engine live has left;
- **now**: Overview's strip "The simulator's capabilities" says the current capability, the last
  update of any kind and when, what the simulator is behind live in, and which runs' figures
  are of an engine live has left;
- **"Is the seat getting better?"**: each stage says the capability its run was played on, and
  a line says so when the stages were played on more than one;
- **shifts**: where two screens of one ruleset, one after the other, were played on different
  capabilities, what moved between them that no knob did, shown on Overview as the capability's
  effect: the baseline cell by cell when both screens' baseline arms are the same arm (its name
  aside), and each row both played with the same values (a row that did nothing in both is left
  out), with whether the seed and the paths were the same too (when not, part of a shift is the
  draw);
- **three flags**, a ruleset at a time, with the others on Checks: **capabilities**, a watch
  when its runs were played on more than one capability (saying which run sits where) or none
  records a version; **behind live**, a problem when a tune started behind live (it tuned an
  engine live had left), a watch when its latest screen was played before the simulator took a
  live change in, or live has changed since it was played (its figures are of the earlier
  engine), or it records no version, and ok otherwise (saying when the notes list no live
  change); **tune's screen**, a problem when a tune reads a screen played on another capability
  (the tune's own record says the screen's version when it differs);
- **Runs**: a column with each run's capability, what it was behind and what live changed
  since; on the time line one
  line a day the simulator changed, through every run's track, with the day's count of marks
  above it (a tap lists them), and a diamond for a change to the live engine; under it the
  capability log as a table, newest first, and the live engine's changes with what took each in;
- **the Season tab**: the trace's head says the version it was played on, and whether that was
  read from its source's record.

**`lab --check`** builds the model once and prints a line a section, counts and words only:
what was read and refused, the rulesets, the knobs, each ruleset's checks and stages, the runs,
the traces by their check's level, a screen in play or paused (`live:`, its name, its state and
its pairs played and left; PR live screen), the model's result cards (`results:`, by kind, how many
are folded shut and how many have the lead's reading; PR results tab), the capabilities (now, the last update, the versions the runs
were played on, what the simulator is behind live in, the runs of an engine live has left), the
seasons' ledger, the notes, the
explainer and what is not recorded. Then it exits.

## The trace (`sim/trace.py`, `cli.cmd_trace`, PR trace)

A **trace** is one path of one pair played again with a recorder watching: arm A's and arm B's
seasons on that path's draws, day by day, in one file under `data/sim/traces/`. It is the data
the lab's season view plays. A trace is a look at one path of its season, and one path proves
nothing: a pair is judged on its record's figures over every path (the screen's table, the
lab's Knobs page).

`python -m pickandroll.sim trace` takes one of three forms:

- `--screen NAME --row KEY --path N`: a screen's played pair. Its two arms are the pair
  record's own specs, and its world is the screen's spec's `world`, every flag back as `replay`
  reads it.
- `--tune NAME --row KEY --path N`: a pair of a tune's search, the same way. A tune's
  confirmation pair is refused: a trace never plays a tune's confirmation season.
- `--arms A B --seasons T --path N`, with the world's flags as `replay` takes them: no record,
  so nothing to check on.

From a record, a trace plays only a season that record searched (`--season` when the pair played
more than one), names no world flag of its own (the record's world is the world), and runs under
the record's `PYTHONHASHSEED`, or is refused. The arms form plays one season and refuses what
`replay` refuses (the hold-out); one on the confirmation season (2025-26) is a look, one line in
the ledger, as a written replay's is. `--forecaster` names the cell when a season has more than
one. A trace of a name already on file is refused.

**How it plays.** The pair is planned exactly as its screen or tune planned it (`screen_pair`:
`replay_plan`, `replay_tasks`), and path N's task is the pair's own task function on that path's
arguments (`task_paired`), handed a `watch`. Once the path's leagues are built the watch makes a
`trace.Recorder` on them, which reads `run.paired`'s day records (`on_day`) and the two seasons'
results (`on_end`). The recorder only reads. Besides the records it calls only pure functions:
the week's view, the standings before a week, the week's stake, a week's result and the pace's
factor. It draws nothing, reads no game's line and asks the engine nothing. A season played with
it is the season played without it; a test holds that on both tiers, for the results and for
every day record's digest.

**How it checks itself.** Before any day is played, a trace from a record rebuilds the screen's
spec from the world it was given and compares it to the record's spec, by the screen's own
test. It also compares the replay's version, the fit's hash and the book's to the pair's, and
path N's seat and league shape to the record's. After the path is played, a record that keeps
its paths' outcomes (`by_path`) is compared on them too.

- **checked:** a trace whose outcomes equal the record's path.
- **world and seat only:** a trace of a record that keeps no path's outcome (both first screens,
  played before PR trace), or of a path the record voided, was compared on everything else and
  says so. Both first screens' records are of an earlier replay version than the code's, so a
  trace of one now drifts on its version first, before this check is reached.
- **drifted:** when anything differs, the command says what and stops, and writes nothing.
  With `--drifted` it writes the trace marked drifted, with what differed. A record older than
  the take-in (replay version 21 or lower) drifts on its version, and under `--drifted` its arms
  play the take-in's five knobs at today's defaults (live's engine), not as the record played them.
  A record of version 22 drifts on its version too (PR dynamic knobs). Its arms name no override,
  so under `--drifted` they play version 22's season, outcome for outcome. A record of version
  23 drifts on its version as well (PR handicap). It names no handicap, so under `--drifted` it
  plays version 23's season, outcome for outcome.
- **not from a record:** the arms form has nothing to check on.

**What a trace holds.** The run's common part (the fit's and the code's hashes, the hash seed,
the fields), and:

- the source and the check;
- the season, the forecaster, the seed, the path, the seat, and the league's rules, shape and
  turn;
- the pair: its lever, its `values` (a to b), both arms' specs and knobs;
- the path's outcomes and the season scale;
- the league's weeks (bracket or not, the regular weeks' pairs), teams and categories;
- the players met, by id, with their names. A trace holds real players' names, so it lives
  under `data/` only.

For each arm, each day:

- the date, the week and whether it is a bracket week.
- `knobs`: a small dict keyed by name, so a knob that later becomes a schedule is one more key.
  It holds:
  - the season term's weight on this week's games (`season_weight`) and on the games after it
    (`season_weight_later`, the weight times `1 - stake x L`, `later_share`). A bracket day's
    games count `playoff_weight` times inside the term's figure, so the weight is not one
    number;
  - `stake` and the week's `L` as the seat reads it, or as it would read it for an arm that
    reads none (`reads_stake` says which);
  - the adds this week and today against their caps;
  - under FAAB, the dollars left and the pace's factor, None where the pace has no bound;
  - each at the value in force that morning (PR dynamic knobs); for an arm that names
    overrides, each knob they name too, under its own name, at its value in force. The viewer
    charts a number that moves, so a schedule shows as a step.
- `situation` (PR dynamic knobs), only for an arm that names an override: the day's `phase`
  and the seat's `standing`. An arm that names none has the day it had before, byte for byte,
  so the trace's version does not move.
- `decision`:
  - the tier and its solves (a surrogate's day off is the tier with no solve), the set, its
    held-slot moves, the plan's steps and whether the plan led;
  - `past_guard` (under the arm's guard `off`, a set the guard would have refused) and the union
    pool's refused count (at a `guard_pool`);
  - what was queued and the claims placed with their bids, and what the queue left out and why;
  - what landed this morning, the claims decided this morning, and what was lost.
  - A tier that found nothing has an empty set. Why it found nothing (the guard under `block`,
    the floor, `min_gain`) happens inside the engine's search and is not in a trace.
- `roster`: each player and his slot in the day's lineup (a starting slot, the bench, or the
  held slot he is in).
- `matchup`: the opponent and both sides' totals as they stood that morning. The day's games
  show in the next morning's.

For each arm, each week:

- the week's final totals and its result under the league's format;
- every team's record and place in the standings before it.

At the season's end, for each arm:

- the whole league's standings, the bracket's seeds, rounds and champion;
- the seat's outcome, counts, executed and gone moves, and any audit breach. A traced path with
  a breach is written and the command exits with the audit's code.

For the pair:

- `differ`: the days the arms' decisions for the seat differ (the set, what was queued or the
  claims placed), and the first.

**What it costs.** One task of the pair: the same play the pair's own run made of that path,
with the recorder's small share beside it. A dry run (`--dry-run`) plans and checks, plays
nothing and writes nothing, and prints the record's own estimate of one task. The guard is given
that estimate with a margin (`TRACE_MARGIN`), or half an hour (`TRACE_HOURS`) when no record
holds one. The file is plain JSON, players by id with one names table. The trace has its own
version (`TRACE_VERSION`, 2 since PR capabilities): a replay's `replay_version` is not a trace's,
and since version 2 a trace also names the `replay_version` it was played under, so the lab can
say which capability it shows. The lab plays versions 1 and 2; for a version 1 trace whose check
found the code at its source's version (checked, or checked on its world and seat only) it reads
the source run's.

## Runs

Every command that plays runs through the commands' guard (`lab` plays nothing and takes
none): low priority, never when its span touches 04:45 to 06:45 in the machine's local time,
never while a draft room is open on the API, and a run expected over an hour is announced on the
tracker and starts on the user's word (`--announced` says that has happened, and is passed only
then). The no-peek check runs two seasons before it
can time one, so the guard gives it a span of a quarter of an hour (`NO_PEEK_HOURS`) and refuses
it when that span touches the window. A trace plays one task and times none: the guard is given
its record's estimate of one task with a margin, or `TRACE_HOURS` (**The trace**).

**A tune under a draft table names its `--confirm` season.** The default, the confirmation season
(2025-26), cannot serve such a tune today: its log carries one draft position for every player,
so it has no draft table ("The draft market"), and a league drafted on a table cannot be played
on it. The tune is refused before its first pair, and in its dry run, until it names a season
that has a table and that neither its search nor the screen it names played, or `--confirm none`.
A confirmation on another season counts no look. Which season that is belongs to the run's plan,
not to the command.

## What was removed and when

The simulator began as a forward run from each live league's state today, meant to sit beside the
Monday scorecard. The user's ruling of 2026-11-07 made it standalone and whole-season, and PR D3
(#172) removed what only a live league could feed:

- `compare` (arm A against arm B in my seat in each league, at three shrinks of the projection
  error, with its one-SE line) and `room` (the arms around a league's recorded table). The paired
  design and the room both live on in `replay` (`--arms`, `--seats`).
- `validate --league`, gate 2 (the matchup odds against the engine's), gate 1's rows on a
  league's recorded weeks, gate 3's not-run line (the scorecard's realized share) and gate 6
  (the fitted refresh against the exports); gate 5 moved onto a replay of a recorded season.
- `fit --tau residual`, `--refresh` and `--league` (week six's re-freeze from the exports), and
  `--today` and `--system` from every command.
- The readers of a league's recorded state, settings, week records, decisions, exports, the two
  systems' gap and spread, and the ESPN ids; every import from `pickandroll.api` and from
  `pickandroll.sources`. The run record's `gap`, `today`, `system`, `leagues` and `skipped` keys
  went with them, and `replay_version` is 5 (a replay's figures are version 4's).

The same PR then removed the drawn world, which a whole season on a recorded season does not use:

- `run.forward_world`: the projection with a persistent error as the truth (`ε` around
  `−s·gap`, the shrinks `SHRINKS`), game lines with game noise and a minutes factor
  (`world.game_line`, `minutes_factor`), absences from the fitted hazard (`world.absences`,
  `run.hazard_of`, a day-one status's run), the weekly `refresh` belief (`κ`, `σ_η`) and the
  `fixed` belief, with `world.refresh`, `news`, `player_season` and `team_week` and the world's
  `truth`, `kind`, `beliefs(week)` and `week_index`. Every world is a replay.
- Gates 1 and 4 (team-week totals and missed games under the drawn world, on the hold-out and
  the cached logs, gate 1 in a league of its own: `cli.hold_out_setup`,
  `gate_hold_out_team_weeks`, `gate_absences`, `GATE_PATHS`, `readers.missed_games`) and
  `validate`'s list of gates not run. Their first reading, on the hold-out with the frozen fit
  of 2026-10-24: gate 4 passed; gate 1 failed, realized team-weeks above the simulator's
  distribution, the drafted population healthier than the pool the hazard was fitted on.
  `validate` is gate 5 alone.
- The run record's `refresh` and `tau` keys (and `validate`'s `not_run`); a run reads the frozen
  fit's `lag` and hash only, and `fit.py` is unchanged (**The fit**).
- The setup's `league`, `gap`, `espn_ids` and `assumed_pairings`, which nothing read, and the
  aliases `Season`, `KNOBS`, `BINOMIAL` and `starters` in `sim/engine.py`, which nothing used.
