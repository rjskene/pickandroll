// The moves and trades track (#285): the overview (#282), then seven steps, from the weekly odds
// to the queue's choice, fills first, bids and claims, and the verdict on a trade offer (#536).
// Every card is bullets: key ideas with their sub-ideas, two levels, no paragraphs (the user's
// rule, #282). Sources are docs/ADD_DROP.md, docs/AUTOPILOT.md, season/weekly.py, season/plans.py,
// season/picks.py, season/reserve.py, season/fills.py, season/offers.py, season/trades.py,
// api/season_queue.py and the keep rule in season/moves.py;
// the overview's times are the routines' (the daily track's day line).
import type { Track } from "../types";

export const moves: Track = {
  id: "moves",
  title: "Moves & trades",
  short: "Moves",
  lede: "Which add and drop raises my expected categories, this week and over three, without costing the season.",
  labels: ["Overview", "Weekly odds", "Horizons", "Keep rule", "The queue", "Fills first", "Bids & claims", "Trade offers"],
  steps: [
    {
      id: "overview",
      title: "Win the week, never at the season's cost",
      kicker: "the whole season",
      intro: true,
      figure: "moves-intro",
      bullets: [
        { text: "The goal: the most [ecw|expected categories won] a week, or matchup odds where a week is one win; [season-first|season first]" },
        { text: "The [queue] scores this week plus 0.33 times weeks 2 to 4, the season beside; the user's [pick|picks] go first" },
        {
          text: "The [protected|keep rule] and the [guard|season guard] stand outside the horizons",
          sub: ["a protected player is never dropped; every recommended set keeps the season at zero or more"],
        },
        {
          text: "Claims: a sized [faab|FAAB] bid in the public leagues; claim odds in the private league",
          sub: ["a trade offer to me is judged on the season and the three weeks: accept, counter or reject"],
        },
        {
          text: "Automated on the VM: the day's [queue] is built at 05:00 and again at 21:00",
          sub: [
            "passes at 09:15, 15:00 and 22:40 place claims; lineups at 05:00, then 15:00 or the pre-tip pass",
            "no claim goes before the [execute-time|execute time]; until then the user can [strike] it",
          ],
        },
        {
          text: "The user's switch decides each league: off, [dry-run|dry run] or live",
          sub: ["the pinned private league (31822): suggestions only, made by hand"],
        },
      ],
      source: ["docs/ADD_DROP.md · the odds, the horizons, the keep rule", "docs/AUTOPILOT.md · the queue, the modes", "routine/routines.py · the times"],
      example: {
        title: "One day of one move in a public league, from build to claim",
        lead: [
          {
            text: "An armed public league set to live, the execute time at 09:00",
            sub: ["the players, the gains and the bid are made up"],
          },
        ],
        table: {
          head: ["Time", "what happens"],
          rows: [
            ["05:00", "the daily exports, reads Yahoo and solves: the week projected on my slots"],
            ["05:20", "add Player A, drop Player B: +0.30 this week, +0.12 on weeks 2 to 4, score 0.34, season +0.4"],
            ["05:24", "the move is queued with a $5 bid; it executes at 09:00, at least an hour after queueing"],
            ["07:40", "the user reads the Queue screen and lets it stand; a strike would stop it"],
            ["09:15", "the morning pass opens the add page, checks it and places the $5 claim"],
            ["15:00", "the late pass sets the lineup before the first tip-off"],
            ["21:00", "the evening build solves again; the placed claim is kept by its id"],
          ],
        },
        read: [
          { text: "Set to dry run, the 09:15 pass logs the same claim and submits nothing" },
          { text: "In the pinned private league (31822) the same move is listed for the user to make by hand" },
        ],
      },
    },
    {
      id: "weekly-odds",
      title: "Project the week on the slots I can start",
      kicker: "the weekly odds",
      figure: "weekly-odds",
      bullets: [
        {
          text: "Each player's per-game rates times the games they are expected to play, on the ten startable slots",
          sub: [
            "rates: the source's line moved toward [recent-form|recent form], Yahoo's seven-day line, or a [blend]",
            "each day the players with a game fill the slots exactly, best first",
            "a started game counts less its chance of being missed, by status and the days ahead",
          ],
        },
        {
          text: "A category's variance: a fitted dispersion times its total, plus the line's error and missed games",
          sub: ["the extras count only the games left, so the spread narrows as the week is played"],
        },
        {
          text: "The odds of winning a category: my lead over the opponent, measured in our combined spread",
          formula: "category-odds",
          sub: ["the matchup's week so far is added to both totals first"],
        },
        {
          text: "[ecw|Expected categories won] is the sum of the nine",
          sub: ["where a week is one win, moves are valued on the odds of winning the matchup instead"],
        },
        {
          text: "A move's week gain is shown in two parts: from games, who plays when; per game, the better lines",
          sub: [
            "each add against whose spot it takes; a fill is all games",
            "display only; the Lineup view shows the week with them made",
          ],
        },
      ],
      source: ["docs/ADD_DROP.md · the weekly projection, the moves made", "season/weekly.py, spread.py, recent.py, split.py"],
      example: {
        title: "One matchup week: four of the nine",
        lead: [
          {
            text: "My finals and the opponent's: the week so far plus the projected rest",
            sub: ["the spread from the fitted dispersion alone: points 3.17, rebounds 1.34", "the line's error and missed games set at zero, to keep the sums short"],
          },
        ],
        table: {
          head: ["Cat", "mine", "theirs", "my lead", "spread", "P(win)"],
          num: [1, 2, 3, 4, 5],
          rows: [
            ["PTS", "610", "570", "40", "61.2", "0.74"],
            ["REB", "260", "285", "−25", "27.0", "0.18"],
            ["AST", "150", "140", "10", "19.2", "0.70"],
            ["STL", "40", "42", "−2", "9.4", "0.42"],
          ],
        },
        read: [
          { text: "A 40-point lead is 0.65 of the combined spread: 0.74 to win points" },
          { text: "These four add to 2.04 expected wins; the nine add up the same way" },
        ],
      },
    },
    {
      id: "horizons",
      title: "Rank moves on two horizons, show the season beside",
      kicker: "horizons and the search",
      figure: "horizons",
      bullets: [
        {
          text: "This week: the rest of the current week against the named opponent, the week so far included",
          sub: ["its first day is today, or tomorrow once today's games have begun"],
        },
        {
          text: "Three weeks: weeks 2 to 4 against the field",
          sub: ["the mean of per-opponent odds; every roster legal, an O or INJ out until their [return-date|return date]"],
        },
        {
          text: "[season-first|Season first]: the rest of the season sits beside both, in value units",
        },
        {
          text: "The search values single moves exactly, then builds the set under the weekly add limit",
          sub: [
            "among the 30 best adds, then 30 more the season guard admits: greedy swaps, a replacement pass",
            "placed claims count as made, each add on the roster from their clear day",
            "a heuristic, 90 seconds a solve: recommended, no more",
          ],
        },
        {
          text: "A flagged add against one of my three marginal players, or no drop, plays on a [lift|lifted line]",
          sub: ["a player of mine gets the lift too, on the season alone"],
        },
        { text: "A player I dropped within the league's waiver days is never added back the same stretch" },
      ],
      source: ["docs/ADD_DROP.md · horizons, the search", "season/pool.py, season/lift.py", "api/season_week.py · first_day", "api/season_queue.py · dropped_recently"],
      example: {
        title: "Three candidate moves on both horizons",
        lead: [
          {
            text: "Gains in expected categories won; the season in value units",
            sub: ["this week: against the named opponent; three weeks: against the field"],
          },
        ],
        table: {
          head: ["Move", "this week", "three weeks", "season"],
          num: [1, 2, 3],
          rows: [
            ["add Player A, drop Player B", "+0.31", "+0.12", "+4.0"],
            ["add Player C, drop Player D", "+0.05", "+0.40", "+9.5"],
            ["add Player E, drop Player B", "+0.42", "−0.10", "−6.0"],
          ],
        },
        read: [
          { text: "On this week alone Player E for Player B wins; on three weeks, Player C for Player D" },
          { text: "Player E for Player B costs the season: the guard holds that set back and says so" },
        ],
      },
    },
    {
      id: "keep-rule",
      title: "Never drop a great player for one week",
      kicker: "the keep rule and the season guard",
      figure: "keep-rule",
      bullets: [
        { text: "A three-week horizon values a player out for three weeks at about nothing, so the keep rule stands outside it" },
        {
          text: "[protected|Protected]: all three, on their rest-of-season line; then never a drop on any horizon",
          sub: [
            "net positive: above the pool's average",
            "not beaten by the best available add by the [floor|protection floor]",
            "back by the league's last day, an INJ from their [return-date|return date]; out, they go to an open IL slot",
          ],
        },
        {
          text: "A player of mine on more minutes than projected is judged on a [lift|lifted line]",
          formula: "minutes-lift",
          sub: [
            "wherever a drop is weighed over the season",
            "minutes only, never down; the two horizons stay as they are",
          ],
        },
        {
          text: "Benched: fails only net positive, back within seven days",
          sub: ["a replacement-level player out is streamed like any other"],
        },
        { text: "Yahoo's can't-cut list protects on its own" },
        { text: "A cleared IL player takes an open spot; with none, their drop is chosen on the queue's score" },
        {
          text: "The [guard|season guard] holds every recommended set to a rest of the season of zero or more",
          sub: ["it says what it held back, and what the guarded set forgoes"],
        },
      ],
      source: ["docs/ADD_DROP.md · the keep rule, the season guard, my own players' lift, return dates", "season/moves.py, season/lift.py"],
      example: {
        title: "Six players on my roster, one add on offer",
        lead: [
          {
            text: "The best available add is worth 0.3 a game; the floor is 0.5 here, zero by default",
            sub: ["values: rest-of-season z per game, where zero is the pool's average"],
          },
        ],
        table: {
          head: ["Player", "value", "status", "verdict"],
          num: [1],
          rows: [
            ["Player A", "2.4", "out 12 days", "protected: to an open IL slot"],
            ["Player B", "0.1", "healthy", "protected: 0.1 plus the floor beats 0.3"],
            ["Player C", "−0.1", "out 4 days", "benched: kept, back within a week"],
            ["Player D", "−0.4", "healthy", "can go: −0.4 plus the floor is under 0.3"],
            ["Player E", "1.0", "out for the season", "can go: never protected"],
            ["Player F", "0.4", "healthy, 32 minutes for a projected 24", "protected on the lifted line"],
          ],
        },
        read: [
          { text: "Player A stays though out twelve days: a three-week horizon alone would drop them" },
          { text: "With the floor at zero, neither Player B nor Player C would be kept" },
          { text: "Player F is worth −0.3 on the projected minutes and could go; on the lifted line, 0.4, they stay" },
          { text: "A lifted player who does go is marked on the Moves card: at recent minutes, with the factor" },
        ],
      },
    },
    {
      id: "queue",
      title: "Choose the week's moves: picks, a plan or the set",
      kicker: "the queue's choice",
      figure: "queue-choice",
      bullets: [
        {
          text: "The user's [pick|picks] come first, each with the drop they named or the one that costs least",
          sub: [
            "the keep rule and held slots hold; the season guard, the floor and the re-add rule do not",
            "a pick leaves once its player is on any team, or after seven days",
          ],
        },
        {
          text: "Then a [week-plan|week plan] or the three weeks' set, each scored: this week plus 0.33 times weeks 2 to 4",
          sub: [
            "the plan leads when it keeps the rules and beats the set's score by the plan floor, 0.10",
            "where a week is one win, both are scored in matchup odds and the floor is 0.03",
          ],
        },
        { text: "A playoff week counts the matchup odds alone, on a 0.03 floor" },
        {
          text: "A plan step whose loss costs under half the floor is trimmed: no add or claim is spent on it",
          sub: ["the Moves card keeps the plan as searched; the queue and what executes are the trimmed plan"],
        },
        {
          text: "The last two adds: a [reserve] from swaps until Friday",
          sub: [
            "[fill|fills] and flagged adds may use them; one in the private league",
            "[recut|no quick re-cut]: a player added within three days goes only for over the typical gain, or when out",
          ],
        },
      ],
      source: ["docs/ADD_DROP.md · week plans", "docs/AUTOPILOT.md · the queue, picks", "season/plans.py · for_queue, trimmed", "season/picks.py, season/reserve.py"],
      example: {
        title: "One public league's queue on a Friday",
        lead: [
          {
            text: "Friday, so no add is held back: all four of the week's adds left; the plan floor 0.10, the typical gain 0.15",
            sub: ["score: this week plus 0.33 times weeks 2 to 4; the players and gains are made up"],
          },
        ],
        table: {
          head: ["Line", "this week", "three weeks", "score"],
          num: [1, 2, 3],
          rows: [
            ["the user's pick: Player F for Player G", "+0.08", "+0.10", "0.11"],
            ["the three weeks' set: Player C for Player D", "+0.05", "+0.40", "0.18"],
            ["plan step 1, Friday: Player A for Player B", "+0.24", "+0.12", "0.28"],
            ["plan step 2, Saturday: Player E for Player A", "+0.07", "0.00", "0.07"],
            ["plan step 3, Sunday: Player H for Player E", "+0.02", "0.00", "0.02"],
            ["the week plan, trimmed to steps 1 and 2", "+0.31", "+0.12", "0.35"],
          ],
        },
        read: [
          { text: "The pick goes first; the keep rule judges it, the guard and the floor leave it to the user" },
          { text: "Step 3 is trimmed: leaving it out costs 0.02, under half the 0.10 floor" },
          { text: "The plan leads: 0.35 beats the set's 0.18 by 0.17, more than the floor" },
          { text: "Step 2 waits for step 1 to land; with the held adds free on Friday, three of the four go" },
        ],
      },
    },
    {
      id: "fills",
      title: "Fill open spots first; swaps wait and bid low",
      kicker: "fills first",
      figure: "fills-first",
      bullets: [
        {
          text: "In the public leagues a [fill] comes first: an add with no drop, into an open spot or one an IL move frees",
          sub: ["the ruling: in weeks 1 to 6 the fills realized most gains, the swaps about none"],
        },
        {
          text: "A fill needs only a gain above zero: no noise floor, and no place under the day's cap",
          sub: ["in the three weeks' set, queued ahead of the swaps; never trimmed out of a week plan"],
        },
        {
          text: "Until Friday a [swap] leaves the week's last two adds",
          sub: [
            "fills may use them, as may a swap flagged add or must-add",
            "the user's picks count first; from Friday all the adds are free",
          ],
        },
        {
          text: "A swap bids $0 unless its add is flagged add or must-add; a fill's bid is sized as before",
          sub: ["a pick's bid is never cut to $0: the pick is the user's call"],
        },
        {
          text: "A two-week matchup counts its adds over both weeks and keeps the last two until its second Friday",
          sub: ["in week one, swaps stop once half the matchup's adds are used"],
        },
        { text: "The pinned private league (31822) never takes fills first: its reserve stays one add, as before" },
      ],
      source: ["docs/ADD_DROP.md · fills first", "docs/AUTOPILOT.md · the queue", "season/fills.py, season/reserve.py, season/autopilot.py"],
      example: {
        title: "A public league's Tuesday: a fill and two swaps",
        lead: [
          {
            text: "Four adds left this week and one open spot; the plan floor 0.10, the typical gain 0.15",
            sub: ["gains on the three weeks, the queue's horizon; the players and gains are made up"],
          },
        ],
        table: {
          head: ["Move", "kind", "three weeks", "the queue"],
          num: [2],
          rows: [
            ["add Player H to the open spot", "fill", "+0.32", "first; its bid sized as before: $2"],
            ["add Player A, drop Player B", "swap", "+0.28", "next; bid $0, its add unflagged"],
            ["add Player C, drop Player D", "swap", "+0.18", "left out: two adds left, kept from swaps"],
          ],
        },
        read: [
          { text: "Player H takes no place under the day's cap; at +0.04, under the floor, they would still go" },
          { text: "Player A's swap would bid $2 as sized; flagged add or must-add, it would keep its sized bid" },
          { text: "From Friday the last two adds are free: Player C for Player D may go then" },
        ],
      },
    },
    {
      id: "bids-claims",
      title: "Size the bid, show the odds",
      kicker: "bids and claims",
      figure: "bids-claims",
      bullets: [
        {
          text: "Public leagues: [faab|FAAB], continuous waivers of two days, four adds a week",
          formula: "bid",
          sub: [
            "a cleared free agent is added at once for $0; a claim lands at Yahoo's overnight run",
            "the bid: the gain in typical gains; one or less with no flag is a routine stream at $0",
            "a flag doubles or triples it, unless the flag already lifted the move's line; [queue|queued] with its reason",
            "a [swap] bids $0 unless flagged add or must-add: [fill|fills] first",
          ],
        },
        {
          text: "The pinned private league (31822): free agents, one-day [priority] waivers, five adds a week",
          formula: "claim-odds",
          sub: [
            "an add before a player's game plays that night",
            "no bid: the odds that no team ahead in priority claims them, at an assumed rate, shown as assumed",
            "one win a week, valued on matchup odds; suggestions by hand, each passing the queue's checks",
            "adds spent: the list is for the next matchup's first day",
          ],
        },
        { text: "Bid sizing is a knob at 1.0; the hill-climb never steps it" },
      ],
      source: ["docs/ADD_DROP.md · the two kinds of league", "docs/AUTOPILOT.md · the bid rule, planning ahead", "season/autopilot.py · bid_of", "api/season_queue.py"],
      example: {
        title: "A claim in a public league, and one in the private league",
        lead: [
          {
            text: "Public: a swap worth 0.42 when the typical gain is 0.15, its add flagged add (a breakout)",
            sub: ["$40 of budget left; the pinned private league (31822): 4th in waiver priority"],
          },
        ],
        table: {
          head: ["Line", "public league", "private league"],
          rows: [
            ["the gain in typicals", "0.42 over 0.15 is 2.8: rounds to 3", "no bid"],
            ["the flag", "a breakout: doubled to $6", "—"],
            ["the budget", "$40 left: $6 stands", "—"],
            ["the queue's reason", "$6: gain 3x the typical, x2 for a breakout flag", "—"],
            ["the claim's odds", "the highest bid wins", "three teams ahead at 0.3 each: 0.34, assumed"],
          ],
        },
        read: [
          { text: "Had the flag lifted the move's line, the bid would stay $3: the gain already counts it" },
          { text: "With no add or must-add flag the swap would bid $0; a fill of the same worth would bid $3" },
          { text: "A struck bid stands as a $0 claim; a cleared free agent is added at once for $0" },
        ],
      },
    },
    {
      id: "trade-offers",
      title: "Judge each trade offer to me",
      kicker: "trade offers",
      figure: "trade-verdict",
      bullets: [
        {
          text: "Judged on my rest of season and my three weeks",
          sub: ["this week's change is shown and decides nothing"],
        },
        { text: "Accept: my season goes up, my three weeks no worse" },
        {
          text: "Counter: they ask for a player of mine, and a search finds a deal that clears two margins",
          formula: "trade-error",
          sub: [
            "my season up, my three weeks up by over my [trade-error|margin of error]",
            "their three weeks down by no more than theirs",
            "both margins are the user's knobs, one standard error each",
          ],
        },
        { text: "The search: the players they asked for, then my others; in each, even swaps before uneven deals" },
        {
          text: "Reject: everything else",
          sub: ["an offer not judged says why; the next pass tries again"],
        },
        {
          text: "Verdicts: at the foot of the league page's Moves card",
          sub: [
            "each deal's figures, and the day it would count from",
            "a verdict out of date stays, with when it was judged",
            "the user's phone gets an offer's first verdict, once",
          ],
        },
        {
          text: "A trade the user enters is scored too, for both sides",
          sub: ["both horizons; the drop, fill and neutral margin named"],
        },
        { text: "Verdicts only: the user answers on Yahoo, and nothing here accepts, rejects or sends a trade" },
      ],
      source: ["docs/ADD_DROP.md · the verdict on an offer", "docs/AUTOPILOT.md · the verdicts", "season/offers.py · judge, stages", "season/trades.py"],
      example: {
        title: "One offer to me, judged: their Player B for my Player A",
        lead: [
          {
            text: "As offered it is not one to accept, so the search tries other players of theirs for Player A",
            sub: ["three-week changes in expected categories, each with its error; players and figures made up"],
          },
        ],
        table: {
          head: ["Deal", "my season", "my three weeks", "their three weeks", "result"],
          rows: [
            ["as offered: A for B", "down", "−0.10", "+0.21", "not accepted: the search starts"],
            ["A for Player C", "up", "+0.12, error 0.15", "−0.02, error 0.14", "fails: my gain is inside my error"],
            ["A for Player D", "up", "+0.42, error 0.18", "−0.11, error 0.16", "passes: the counter"],
            ["A for Player E", "up", "+0.55, error 0.20", "−0.34, error 0.17", "fails: their loss is beyond their error"],
          ],
        },
        read: [
          { text: "The verdict: counter, asking for Player D in place of Player B" },
          {
            text: "The league page shows two of these deals: as offered, and the counter",
            sub: ["a roster, the projections or the day changes: both stay until the next pass judges again"],
          },
          { text: "An even swap passed, so no uneven deal was tried, nor any other player of mine" },
          { text: "Had my season gone up with my three weeks no worse, the verdict was accept, with no search" },
        ],
      },
    },
  ],
};
