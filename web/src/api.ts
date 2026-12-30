// Thin typed client for the pickandroll API. Vite proxies /api to the FastAPI server.

/** The nine categories, and a points league's one: fpts, the league's weights over the stats. */
export type Cat = "pts" | "threes" | "reb" | "ast" | "stl" | "blk" | "tov" | "fg_pct" | "ft_pct" | "fpts";
export const CATS: Cat[] = ["pts", "threes", "reb", "ast", "stl", "blk", "tov", "fg_pct", "ft_pct"];
export const CAT_LABEL: Record<Cat, string> = {
  pts: "PTS", threes: "3PM", reb: "REB", ast: "AST", stl: "STL", blk: "BLK", tov: "TO", fg_pct: "FG%", ft_pct: "FT%", fpts: "FPTS",
};
/** A points league's session: its one category is fpts. */
export const isPoints = (cats: readonly Cat[]): boolean => cats.length === 1 && cats[0] === "fpts";

export type Objective = "win" | "sum";
export type Scale = "wins" | "z";
export type WinLabel = "conceded" | "contested" | "secured";

export interface CurveSpec {
  mu: Record<Cat, number>;
  sigma: Record<Cat, number>;
  breaks: number[];
  source: string;
}

export type SurvivalMode = "none" | "simulate" | "file" | "league";
/** Where the win curve's μ and σ come from without a curve file: the simulated league, or the
 * league's own drafted rosters on the projections (#65). */
export type CurveChoice = "simulated" | "league";
/** curve=league: the seasons fitted, those left out and why, and the standings' σ in z units
 * (null for a category the standings cannot convert: the percentages). */
export interface CurveFit {
  /** A draft of the shared archive (#77) names its league too; one pooled from the other
   * format's archive, that format and its weight. */
  seasons: { year: number; league?: string; format?: string; weight?: number; rosters: number; picks: number; scored: number; unmatched: string[] }[];
  skipped: { year: number; league?: string; format?: string; weight?: number; reason: string }[];
  check: Partial<Record<Cat, number | null>>;
  check_seasons: string[];
  /** The sum of the fitted drafts' weights (#77). */
  drafts?: number;
  /** The rosters' curve shrunk toward the simulated league by weight = D/(D+1): toward the
   * static fit until today's run lands ("static"), then toward the run ("ready"). */
  blend?: { drafts: number; weight: number; prior: string; prior_status: "static" | "ready" } | null;
}
/** The ADP model's spread of a draft slot, SPREAD.base + SPREAD.growth × ADP picks, fitted on the
 * league's nine drafts, for the setup's text. A session reports the values it runs on. */
// Mirrors SPREAD_BASE / SPREAD_GROWTH in src/pickandroll/availability/adp.py: change both.
export const SPREAD = { base: 1.5, growth: 0.15 } as const;
/** A league table answers from this keeper-adjusted ADP on; earlier players keep the normal model. */
// Mirrors LEAGUE_FROM_ADP in src/pickandroll/availability/league.py: change both.
export const LEAGUE_FROM_ADP = 90;
/** The league table a session that names no survival uses, when data/ holds it (else it simulates). */
// Mirrors LEAGUE_SURVIVAL_DEFAULT in src/pickandroll/api/app.py: change both.
export const LEAGUE_SURVIVAL_DEFAULT = "yahoo_history/survival_by_adp_adjusted.csv";
export type AvailabilitySource = "adp" | "survival" | "league";
/** A league table's blend toward the ADP formula (#77): D drafts behind it, the sum of their
 * weights (the other format's at ``weight``); D/(D+1) of each cell is the drafts'. */
export interface SurvivalBlend {
  drafts: number;
  same_format: number;
  other_format: number;
  weight: number;
}
/** The league's shift of the ADP formula by keeper-adjusted ADP (#64): the table's file and fit. */
export interface AvailabilityBias {
  source: string | null;
  from_adp: number;
  half_life: number | null;
  seasons: number[];
  target: number | null;
}
export type AdpFrom = "market" | "rank" | "end" | "stand-in";

export interface SurvivalStatus {
  mode: SurvivalMode;
  status: "none" | "building" | "ready" | "failed";
  sims?: number;
  done?: number;
  source?: string | null;
  error?: string;
  seconds?: number;
  drafters?: string[];
  /** A league table: it answers from ADP from_adp to max_adp; the ADP model covers the rest. */
  from_adp?: number;
  max_adp?: number;
  /** The session named no survival and the league table could not serve it: why it simulates. */
  note?: string;
  /** A league table: its blend toward the ADP formula, null for a raw table (#77). */
  blend?: SurvivalBlend | null;
  /** Beside a league table: the simulation run for the curve alone (#77). */
  curve_run?: { status: "building" | "ready" | "failed"; sims?: number; done?: number; source?: string; seconds?: number; error?: string };
}

export interface SolverStatus {
  enabled: boolean;
  running: boolean;
  pending: boolean;
  runs: number;
  solved_version: number | null;
  last_started: string | null;
  last_finished: string | null;
  last_error: string | null;
  recommendation_version: number | null;
}

/** A keeper in the session's table, in draft order (docs/KEEPERS.md). */
export interface KeeperRow {
  position: number;
  round: number;
  overall: number;
  player_id: string;
  name: string;
  team: string;
  mine: boolean;
  /** His pick is in the log: the draft has reached his slot. */
  applied: boolean;
  /** The table named his pick outright (a traded pick): it does not move with the owner map. */
  by_overall: boolean;
}

/** A keeper as the API takes it: no position is mine; the player by id or by name. With traded
 * picks a team may hold two picks in a round or none: `overall` names the pick outright. */
export interface KeeperIn {
  position: number | null;
  round: number;
  overall?: number | null;
  player_id?: string | null;
  player?: string | null;
}

/** A games haircut in the session's table (#76): his totals are scaled to the games it leaves. */
export interface AdjustmentRow {
  player_id: string;
  name: string;
  team: string;
  /** As given: the share of his projected games he plays, or the games he misses. */
  games_fraction: number | null;
  games_out: number | null;
  note: string | null;
  /** The share of his projected games he keeps. */
  fraction: number;
  /** Projected games, and the games the haircut leaves him. */
  games: number;
  games_left: number;
  taken: boolean;
}

/** A haircut as the API takes it: the player by id or name; games out or a games fraction. A
 * haircut of nothing (no games out, a fraction of one) clears the player's. */
export interface AdjustmentIn {
  player_id?: string | null;
  player?: string | null;
  games_out?: number | null;
  games_fraction?: number | null;
  note?: string | null;
}

export interface SessionSummary {
  id: string;
  version: number;
  projection: string;
  num_teams: number;
  roster_size: number;
  cats: Cat[];
  slots: string[];
  /** The league folder the session was made from (data/leagues/<id>/), if any. */
  league: string | null;
  /** A points league's scoring: stat to points per unit. */
  points: Record<string, number> | null;
  my_team: string;
  my_position: number;
  /** My draftable picks: my keepers' rounds are not among them. */
  my_picks: number[];
  /** Every pick of mine (by the owner map, else the snake), keeper rounds included. */
  my_slots: number[];
  /** The draft position that owns each overall pick, pick 1 first; null is a pure snake. */
  pick_owners: number[] | null;
  /** The picks the owner map gives to another position than the snake's. */
  traded_picks: number[];
  keepers: KeeperRow[];
  /** Games haircuts (#76), and the league file's entries that were skipped. */
  adjustments: AdjustmentRow[];
  adjustments_note: string[];
  picks_made: number;
  next_overall: number;
  my_next_pick: number | null;
  on_the_clock: boolean;
  complete: boolean;
  my_roster: string[];
  unknown_positions: number;
  adp_source: string;
  adp_known: number;
  /** Players the ADP list lacks whose ADP is their rank mapped onto its scale, and the ranks'
   * source ("o_rank:<players file>" for Yahoo's own rank; null without one). */
  adp_fallback: number;
  adp_fallback_source: string | null;
  /** Keepers out of the market: each moves every player ranked behind him up a pick. */
  adp_keepers_ahead: number;
  /** The ADP model's spread of a draft slot: spread_base + spread_growth * ADP picks. */
  spread_base: number;
  spread_growth: number;
  objective: Objective;
  curve: CurveSpec | null;
  curve_fit?: CurveFit | null;
  sigma_scale: number;
  availability_source: AvailabilitySource;
  /** The ADP formula's shift, where the formula answers; null without a bias table. */
  availability_bias?: AvailabilityBias | null;
  survival: SurvivalStatus;
  solver: SolverStatus;
  /** The settings the next solve starts with: background, room and manual solves alike. */
  solve_params: SessionSolveParams;
}

/** The server's solve settings. A room sets its own budget (early, turn_time_limit, turn_n,
 * presolve); the candidate counts change with setSolveParams. */
export interface SessionSolveParams {
  /** Candidates priced exactly. */
  n: number;
  /** Candidates priced at my turn; null: n. */
  turn_n: number | null;
  horizon: boolean;
  scenarios: number;
  objective: Objective | null;
  early: boolean;
  turn_time_limit: number | null;
  presolve: boolean;
}

export interface BoardPlayer {
  player_id: string;
  name: string;
  team: string;
  positions: string;
  games: number;
  adp: number | null;
  /** ADP minus the keepers ranked ahead of him: where the market reaches him. */
  adp_eff: number | null;
  /** market: the ADP list; rank: his rank mapped onto its scale (he is not on the list); end:
   * neither knows him (past the end of the draft); stand-in: no rank source, a value rank. */
  adp_from: AdpFrom;
  keepers_ahead: number;
  p_next: number | null;
  /** Cost of taking this player with my next pick instead of the plan's choice: the exact
   * re-solve for priced candidates, else the first-order estimate from the plan's slopes. */
  cost: number | null;
  cost_exact: boolean;
  z: Record<Cat, number>;
  total: number;
  /** A points league's projected fantasy points over the projection's games. */
  fpts?: number | null;
  taken: boolean;
  /** The team that took him and its pick (a keeper's slot for a keeper); null while he is available. */
  taken_by: { team: string; overall: number } | null;
  /** The team keeping him, if he is a keeper. */
  keeper: string | null;
  /** His games haircut (#76); games above are what it leaves him. */
  adjustment: AdjustmentRow | null;
}

export interface BoardResponse {
  version: number;
  next_pick: number | null;
  prices_version: number | null;
  scale: Scale | null;
  players: BoardPlayer[];
}

export type SimStrategy = "z" | "adp" | "lp";

export interface AutoPickParams {
  count?: number | null;
  until_my_pick?: boolean;
  noise?: number;
  seed?: number | null;
  strategy?: SimStrategy;
}

export interface PickRow {
  overall: number;
  round: number;
  position: number;
  team: string;
  player_id: string;
  name: string;
  /** A keeper's pick, logged when the draft reached his slot. */
  keeper: boolean;
}

export interface Candidate {
  player: string;
  name: string;
  objective: number;
  cost_vs_best: number;
  cost_first_order: number | null;
  p_available_first?: number;
  p_available_next?: number;
  min_active_total: number;
  time_limited?: boolean;
  adp: number | null;
  /** Within the tie band of the best exact objective, along with at least one other candidate. */
  tie: boolean;
}

export interface PlanRow {
  pick: number;
  player: string;
  name: string;
  availability: number;
}

export interface CategoryRow {
  cat: Cat;
  drafted: number;
  expected: number;
  odds: number;
  label: WinLabel;
  slope: number;
  beaten_now: number;
  beaten_expected: number;
  mu: number;
  sigma: number;
}

export interface Opponent {
  team: string;
  cats_beaten: number;
  won: boolean;
  leads: Cat[];
}

export interface League {
  opponents: Opponent[];
  matchups_won: number;
  cats_beaten: number;
  teams_beaten: Record<Cat, number>;
}

export interface Scenario {
  gone: string;
  gone_name: string;
  pick: string | null;
  pick_name: string | null;
  objective: number;
  wins: number | null;
  time_limited: boolean;
}

export interface ScoreEntry {
  version: number;
  next_overall: number;
  my_pick: number | null;
  on_the_clock: boolean;
  mode: "horizon" | "roster";
  wins: number;
  value: number;
  matchups: number;
  top: string | null;
  drafted: number;
  at: string;
}

export interface Recommendation {
  version: number;
  on_the_clock: boolean;
  next_overall: number;
  my_next_pick: number | null;
  drafted: number;
  mode: "horizon" | "roster";
  objective: Objective;
  scale: Scale;
  /** Candidates this close to the best are a tie the model cannot separate. */
  tie_band: number;
  fallback: string | null;
  /** Why the horizon plan could not be built (mode "roster"); null otherwise. */
  roster_reason?: string | null;
  /** Mode "roster": the single roster's value with the #1 on it (no availability in it). */
  roster_objective?: number;
  timings: Record<string, number>;
  adp_source: string;
  availability_source: AvailabilitySource;
  availability_bias?: AvailabilityBias | null;
  availability_blend?: SurvivalBlend | null;
  candidates: Candidate[];
  plan: PlanRow[];
  scenarios: Scenario[];
  best_roster: {
    objective: number;
    wins: number;
    value: number;
    min_active_total: number;
    cat_totals: Record<Cat, number>;
    roster: { player: string; name: string; slot: string; slot_index: number; locked?: boolean }[];
    solve_seconds: number;
    time_limited: boolean;
  };
  categories: CategoryRow[];
  league: League;
  wins: number;
  value: number;
  score: ScoreEntry;
}

export interface RecommendationResponse {
  version: number;
  solved_version: number | null;
  stale: boolean;
  solver: SolverStatus;
  recommendation: Recommendation | null;
}

export interface FinalScore {
  wins: number;
  value: number;
  matchups: number;
  cats_beaten: number;
  opponents: Opponent[];
  categories: CategoryRow[];
}

export interface Score {
  version: number;
  objective: Objective;
  benchmark: ScoreEntry | null;
  best: ScoreEntry | null;
  latest: ScoreEntry | null;
  final: FinalScore | null;
  drafted: number;
  roster_size: number;
  drafted_wins: number;
  drafted_value: number;
  current_wins: number | null;
  vs_benchmark: number | null;
  vs_best: number | null;
  history: ScoreEntry[];
}

export interface TeamRow {
  team: string;
  position: number;
  /** Players on the roster: drafted, kept, and keepers still to come. */
  picks: number;
  mine: boolean;
  totals: Record<Cat, number>;
  projected: Record<Cat, number>;
  cats_beaten: number | null;
  won: boolean | null;
  leads: Cat[];
}

export interface TeamsResponse {
  version: number;
  cats: Cat[];
  my_final_from: "plan" | "replacement fill";
  teams: TeamRow[];
  matchups_won: number;
  cats_beaten: number;
  teams_beaten: Record<Cat, number>;
}

export interface SolveEvent {
  stage: "start" | "plan" | "prices" | "candidates" | "scenarios" | "roster" | "done" | "error";
  done: number;
  total: number;
  elapsed_ms: number;
  version?: number;
  /** The objective's name on the start event, the plan's objective value on the plan event. */
  objective?: Objective | number;
  wins?: number | null;
  first_pick?: string;
  first_pick_name?: string;
  time_limited?: boolean;
  fallback?: string | null;
  prices?: Record<string, number | null>;
  candidate?: Candidate & { failed?: boolean };
  gone?: string;
  gone_name?: string;
  message?: string;
}

export interface SurvivalEvent {
  status: "building" | "ready" | "failed";
  done?: number;
  total?: number;
  sims?: number;
  seconds?: number;
  error?: string;
}

/** A manual solve's settings; the ones left out (the candidate counts among them) keep their
 * session values. */
export interface SolveParams {
  horizon: boolean;
  scenarios: number;
  objective: Objective | null;
}

export interface SessionCreateBody {
  projection_file: string;
  /** A league folder (#67): the fields left out come from it; a field sent, even null, wins. */
  league?: string;
  num_teams?: number;
  my_position: number;
  my_team: string;
  bench?: number;
  positions_file?: string | null;
  adp_file?: string | null;
  objective: Objective;
  sigma_scale: number;
  curve_file: string | null;
  curve?: CurveChoice;
  /** Left out: the league's table when data/ holds one that covers the draft, else a simulation. */
  survival?: SurvivalMode;
  survival_sims: number;
  survival_file?: string | null;
  solve_ahead: boolean;
  time_limit: number;
  keepers?: KeeperIn[];
  keepers_file?: string | null;
}

export interface ProjectedPlayer {
  player_id: string;
  name: string;
  team: string;
}

export interface FileEntry {
  file: string;
  kind: string;
  modified: string;
}

// ---------------------------------------------------------------- YAHOO SYNC: a draft room
export type RoomMode = "mirror" | "autopilot";
/** What the room's client was last told: armed drafts for me, mirror only follows. */
export type RoomControl = "armed" | "mirror" | "absent";

/** One client event as the fidelity log keeps it (`recv` is the API's receive time). */
export interface RoomEventEntry {
  type: "control" | "turn_start" | "draft_attempt" | "pick_landed" | "intervention" | "heartbeat" | "note";
  t?: string | number;
  recv?: string;
  src?: string;
  overall?: number;
  [key: string]: unknown;
}

export interface RoomSummary {
  attached: true;
  draft_id: string;
  session_id: string;
  slot: number;
  mode: RoomMode;
  /** The user's pre-arm of the league's draft in the dashboard (#67) that armed this room's
   * first attach; kept when the mode is switched later. */
  pre_armed?: { armed: true; at: string; by: string } | null;
  control: RoomControl;
  /** Armed: the extension clicks when the clock is down to this many seconds, unless I pick
   * first; null, at once. */
  act_at_s: number | null;
  /** The pick clock the plan budget follows, as the room reported it; null when the attach fixed the budget. */
  clock_s?: number | null;
  plan_time_limit?: number;
  price_time_limit?: number;
  num_teams: number;
  /** The room's own team count when it disagrees with the session's; arming is refused then. */
  teams_mismatch: number | null;
  rounds: number;
  players_file: string;
  attached_at: string;
  resumed: boolean;
  mapped: number;
  players: number;
  room_picks: number;
  /** The last overall up to which the session holds every room pick. */
  synced_through: number;
  /** The first overall the room has not reported while a later one is in: a gap. */
  waiting_for: number | null;
  picks_applied: number;
  next_overall: number;
  my_next_pick: number | null;
  on_the_clock: boolean;
  complete: boolean;
  /** Room message to session pick, per pick, the latest 24. */
  recent_lags: { overall: number; lag_ms: number }[];
  version: number;
  solved_version: number | null;
  fresh: boolean;
  /** Room picks with no projection, held on the board by a stand-in until pinned; and gaps, picks
   * the room never sent (a keeper the table does not know about), held by a stand-in until the
   * keeper is named. */
  standins: Standin[];
  conflicts: Record<string, unknown>[];
  unresolved: { overall: number; label: string | null; team: string | null }[];
  unmatched_yahoo: { yahoo_player_id: string; name: string; team: string; adp: number | null }[];
  unmatched_projection: { player_id: string; name: string; team: string; total: number }[];
  heartbeat: RoomEventEntry | null;
  heartbeat_age_s: number | null;
  fidelity_log: string;
  /** The user's pending "Draft in Yahoo", until the draft tab clicks it or its turn ends. */
  request: DraftRequest | null;
}

export interface DraftRequest {
  overall: number;
  board: number;
  yahoo_player_id: string;
  player_id: string | null;
  name: string;
  t: string;
  id: string; // the draft tab serves each request once by it (#22)
}

/** What the draft tab drafts from: the plan's candidates by Yahoo id. */
export interface RoomPlan {
  board: number | null;
  fresh: boolean;
  candidates: { yahoo_player_id: string; player_id: string; name: string }[];
}

export type RoomStatus = RoomSummary | { attached: false };

/** A draft room open in Chrome with the extension that no session follows yet. */
export interface SeenRoom {
  draft_id: string;
  slot: number | null;
  /** The room's own team count, once its picks have shown it. */
  room_teams: number | null;
  age_s: number;
}

export interface RoomAttachBody {
  draft_id: string;
  slot: number;
  /** The room's own team count: an attach that disagrees with the session is refused (422). */
  room_teams?: number | null;
  mode?: RoomMode;
  clock_s?: number | null;
}

export interface LagStats {
  n: number;
  p50: number | null;
  p95: number | null;
  max: number | null;
}

/** One of my picks in the scorecard: the plan's top at the turn against what landed. */
export interface FidelityRow {
  overall: number;
  round: number;
  ref_name: string | null;
  ref_kind: string | null;
  final_name: string | null;
  churn: boolean;
  actual_yid: string | null;
  actual_name: string | null;
  /** Where the actual pick stood in the candidates the drafter acted on (1 = the top). */
  actual_rank: number | null;
  label: string;
  how: string | null;
  lag_ms: number | null;
  turn_to_land_ms: number | null;
  reco_ready_ms: number | null;
  attempts: number;
}

export interface Fidelity {
  draft_id: string;
  slot: number;
  num_teams: number;
  rounds: number;
  mode: RoomMode | null;
  picks_seen: number;
  total_picks: number;
  compliance: { compliant: number; denominator: number; manual: number; my_picks_seen: number };
  counts: Record<string, number>;
  guardrails: { G2: LagStats; G2_all: LagStats; [key: string]: unknown };
  rows: FidelityRow[];
  markdown: string;
}

// The page's own origin by default: Vite proxies /api to the API, so a phone on the tailnet
// that opens the dashboard reaches the API through it. VITE_PICKANDROLL_API_BASE (a full URL)
// points the app at an API elsewhere, which must then allow this page's origin (CORS); set but
// empty, it means the API at this page's own origin root, the build the routine host's API
// serves itself (ops/vm/install.sh, docs/OPS.md §2a).
const BASE: string = (import.meta.env?.VITE_PICKANDROLL_API_BASE as string | undefined) ?? "/api";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(BASE + path, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* keep statusText */
    }
    throw new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
  }
  return res.json() as Promise<T>;
}

/** A league folder in data/leagues/ (#67): its settings and the user's own pre-arm. */
export interface LeagueSummary {
  league: string;
  scoring: "points" | "categories";
  num_teams: number | null;
  draft_time: string | null;
  pick_seconds: number | null;
  players_file: boolean;
  survival_file: boolean;
  armed: { armed: true; at: string; by: string } | null;
  /** What a session for the league resolves to (#74); null, with the error, when its folder's
   * roster does not read. */
  resolved: LeagueResolved | null;
  error: string | null;
}

/** A league session's defaults from its folder and its format's archive (`leagues.resolved`). */
export interface LeagueResolved {
  survival: "league" | "simulate";
  /** The table under data/: the league's own, or its format's shared one. */
  survival_file: string | null;
  /** Why it simulates although its format has an archive. */
  note: string | null;
  /** The shared table's blend toward the ADP formula; null for the league's own table. */
  blend: SurvivalBlend | null;
  /** The curve the draft-day attach asks for: league once the shared table has rosters. */
  curve: CurveChoice;
  curve_drafts: number | null;
  adp_file: string | null;
  positions_file: string | null;
  rounds: number | null;
}

// ---------------------------------------------------------------- season (#92)
/** A refresh of a league's public sources: running in the background, done, failed, or refused
 * for a private league (its pages come from the extension). */
export interface SeasonRefresh {
  status: "running" | "done" | "failed" | "private";
  step: string;
  done: number;
  total: number;
  started_at: string;
  finished_at: string | null;
  error: string | null;
}

export interface SeasonTeamRef {
  team_id: number;
  name: string;
  record: string | null;
  rank: number | null;
  points_for?: number | null;
}

/** One league folder's season for the landing page's Leagues section. */
/** One step of a comeback's chain or an IL move (#334). */
export interface HistoryStep {
  stage: string;
  player: number | null;
  outcome: string | null;
  at: string | null;
  words: string | null;
}

/** Why a row of the History screen happened: the fields of its kind. */
export interface HistoryWhy {
  /** A note instead of a reason: no record, or a trade, which logs none. */
  note?: string;
  set?: string | null;
  step?: number | null;
  steps_of?: number | null;
  week?: number | null;
  three?: number | null;
  season?: number | null;
  matchup?: number | null;
  against?: number | null;
  bid_reason?: string | null;
  /** A move by hand against the latest recommendation (``decisions.match``). */
  match?: "as_recommended" | "differently" | "not_recommended" | "no_entry";
  entry?: string | null;
  move?: { add: number; drop: number | null } | null;
  /** A comeback's need in words, or the claim an IL move opened a spot for. */
  need?: string | { for: number | null; slot: string | null };
  from?: string | null;
  steps?: HistoryStep[];
}

export interface HistorySide {
  player: number;
  name: string;
  side: "got" | "gave" | null;
  detail: string | null;
}

export interface HistoryRow {
  id: string;
  league: string;
  date: string | null;
  at: string | null;
  kind: "claim" | "free_agent" | "drop" | "trade" | "comeback" | "il";
  /** Who moved, in a comeback or an IL move. */
  player: number | null;
  add: number | null;
  drop: number | null;
  sides: HistorySide[] | null;
  bid: number | null;
  result: "won" | "lost" | "lapsed" | "landed" | "by hand" | "pending" | "partial";
  who: string | null;
  /** A trade the page could not place on a team. */
  unread: boolean;
  why: HistoryWhy;
}

export interface HistoryPayload {
  rows: HistoryRow[];
  names: Record<string, string>;
  kinds: HistoryRow["kind"][];
  results: HistoryRow["result"][];
  first_record: string;
  skipped: { league: string; reason: string }[];
  generated_at: string;
}

export interface SeasonSummary {
  league: string;
  name: string | null;
  scoring: "points" | "categories";
  /** A categories league's head-to-head format (#397): every category counts in the standings,
   * or a week is one win; null for points or not known. */
  h2h?: "each_category" | "one_win" | null;
  num_teams: number;
  /** False for a private league: no public pages, the extension posts them. */
  public: boolean;
  week: number | null;
  end_week: number | null;
  my_team: SeasonTeamRef | null;
  opponent: SeasonTeamRef | null;
  has_snapshot: boolean;
  /** When the newest part of the snapshot was read. */
  updated_at: string | null;
  sources: ("public" | "extension")[];
  refresh: SeasonRefresh | null;
  /** The system the season views open on: the landing asks the Matchup view's odds in it (#303). */
  default_system?: ProjectionSystem;
  error?: string;
  /** The landing grid's card (#108), once the league is read: this week's score so far, mine
   * first (categories won, or points); null before the matchup is read. */
  score?: [number, number] | null;
  /** My adds this week against the league's weekly limit; null without the week calendar. */
  adds?: Omit<MoveAdds, "weeks"> | null;
  /** The dollars and adds left (#333); null when the queue's files do not read. */
  funds?: LeagueFunds | null;
  /** The pool's flagged players by level; null, with the error, when the flags do not make. */
  flags?: Partial<Record<FlagLevel, number>> | null;
  flags_error?: string;
}

/** What my team has left (#333), the one count of the league list and the Queue. A
 * standard-waivers league has ``priority`` of ``teams`` and no dollars; a league whose budget is
 * not read has neither. ``bids`` are the open claims' bids; ``adds.pending`` the open claims that
 * clear this week, already taken from ``adds.left``. */
export interface LeagueFunds {
  dollars: number | null;
  bids: number;
  priority: number | null;
  teams: number;
  adds: (Omit<MoveAdds, "weeks"> & { pending: number }) | null;
}

/** The landing grid's best move for a league (#108), from today's solved moves: never solved
 * by the look, only by its POST. */
export type BestMove =
  | { league: string; status: "not_solved"; system: ProjectionSystem }
  | {
      league: string;
      status: "solved";
      system: ProjectionSystem;
      /** The three weeks after this one, or the rest of this week when none follows. */
      horizon: MoveHorizon;
      label: string;
      /** The recommended move that adds most; null when none gains ``min_gain``. */
      move: BestMoveLine | null;
      /** The recommended set's size and its gain on the horizon. In the private league (#494)
       * only the moves that pass the queue's checks count, and ``gain`` is the shown move's own
       * (``gain_of`` "move"), null when none passes. */
      moves: number;
      gain: number | null;
      gain_of?: "move";
      checks?: PrivateChecks;
      /** The private league planning from the next matchup (#526); absent otherwise. */
      plan_ahead?: PlanAhead;
      /** The week plan the queue takes in place of the three weeks' set (#332): the line above is
       * then its step that adds most this week. Null or absent when the set leads. */
      plan?: BestPlan | null;
      min_gain: number;
      /** The landing table's panel (#191): the whole set on the horizon, the room and a name
       * for every player they mention (ids as strings); absent from a server before #191. */
      set?: BestSetLine[];
      room?: MoveRoom;
      names?: Record<string, string>;
    };

/** The queue's week plan beside this week's gain (#332): the matchup odds with it, and with the
 * three weeks' set (``against``), its three weeks and its rest of the season. */
export interface BestPlan {
  matchup: number | null;
  against: number | null;
  three: number;
  ros: MoveRos | null;
}

/** A move of the recommended set as the landing table's panel lists it (#191): its gain on the
 * best move's horizon, its basis and the held move that makes room for it (#187). */
export interface BestSetLine {
  add: number;
  drop: number | null;
  from: string;
  gain: number;
  basis: AddBasis;
  held: HeldMove | null;
  /** A churn's held drop and the slot he leaves (#221); absent before the API serves it. */
  held_drop?: HeldMove | null;
}

export interface BestMoveLine {
  add: number;
  add_name: string | null;
  /** Null: the add takes an open spot. */
  drop: number | null;
  drop_name: string | null;
  from: string;
  gain: number;
}

export interface SeasonPlayer {
  yahoo_id: number;
  name: string;
  nba_team: string | null;
  positions: string[];
  /** Yahoo's injury or availability code: O, Q, D, P, GTD, NA, INJ, SUSP... */
  status: string | null;
  status_full: string | null;
  note: string | null;
}

export interface SeasonWeek {
  number: number;
  start: string;
  end: string;
}

export interface RosterRow {
  slot: string;
  player: SeasonPlayer;
  /** Games the player's NBA team plays in the rest of this week; null without the schedule. */
  games_left: number | null;
}

export interface AvailableRow {
  player: SeasonPlayer;
  availability: "FA" | "W";
  clears: string | null;
  pct_rostered: number | null;
  pct_rostered_change: number | null;
  pct_started: number | null;
  pct_started_change: number | null;
  adds: number | null;
  drops: number | null;
  seen_at: string | null;
  games_left: number | null;
}

export interface SeasonTeam {
  team_id: number;
  name: string;
  rank: number | null;
  wins: number | null;
  losses: number | null;
  ties: number | null;
  points_for: number | null;
  waiver_priority: number | null;
  faab: number | null;
  moves: number | null;
  record: string | null;
}

export interface SeasonMatchup {
  week: number;
  teams: [number, number];
  /** Each team's week totals by Yahoo's column label (FG%, PTS...), keyed by team id. */
  totals: Record<string, Record<string, string>>;
  score: [number, number] | null;
  lines: Record<string, [number, number]>;
}

export interface SeasonTransaction {
  kind: "add" | "drop" | "trade";
  player: SeasonPlayer;
  team_id: number | null;
  team_name: string | null;
  detail: string | null;
  when: string | null;
  group: number;
}

// ---------------------------------------------------------------- week projection (#93)
/** The per-game stats a projection system gives. */
export type WeekStat = "pts" | "threes" | "reb" | "ast" | "stl" | "blk" | "tov" | "fgm" | "fga" | "ftm" | "fta";
export type Rates = Record<WeekStat, number>;
/** Basketball Monster's rest-of-season export, or Yahoo's projection for the next seven days. */
export type ProjectionSystem = "bbm" | "yahoo";
/** A solve's system: one of the two, or the blend of them the knob file may set (#152). */
export type SolveSystem = ProjectionSystem | "blend";

export interface ProjectionSystemInfo {
  label: string;
  file?: string | null;
  as_of: string | null;
  /** Players the system has a per-game line for. */
  players?: number;
}

export interface ProjectionWeek {
  number: number;
  start: string;
  end: string;
  /** The first day projected: today in the current week. */
  from: string;
  days: number;
  /** Where the week's games come from: the schedule less the out rule, or a BBM weekly export. */
  games_from: "schedule" | "bbm";
}

export interface WeekProjectionPlayer {
  /** Games per projected week: the current week from today, then the next ones. */
  games: number[];
  /** A roster's games in a starting slot per week (null for an available player). */
  started: number[] | null;
  bbm: Rates | null;
  yahoo: Rates | null;
}

export interface CategoryOddsRow {
  cat: Cat;
  /** Projected finals: the week so far plus the rest of the week. */
  mine: number | null;
  theirs: number | null;
  sd: number;
  p_win: number;
}

export interface WeekMatchupOdds {
  week: number;
  /** Mine, then the opponent. */
  teams: [number, number];
  system: ProjectionSystem;
  so_far_at: string | null;
  so_far: Record<string, Partial<Record<WeekStat | "fpts", number>>>;
  from: string;
  odds: CategoryOddsRow[];
  expected: number;
  rest: Record<string, Partial<Record<WeekStat | "fpts", number>>>;
  players_with_rates: Record<string, number>;
}

export interface WeekProjection {
  systems: Record<ProjectionSystem, ProjectionSystemInfo>;
  default: ProjectionSystem;
  phi_source: string;
  weeks: ProjectionWeek[];
  /** By Yahoo player id: my roster, this week's opponent and the available players. */
  players: Record<string, WeekProjectionPlayer>;
  matchup: WeekMatchupOdds | null;
}

// ---------------------------------------------------------------- matchup view (#116)
/** A category of my matchup: both projected finals, the week so far and the odds. */
export interface MatchupCategory extends CategoryOddsRow {
  /** The week so far, mine then theirs (a percentage's makes over attempts). */
  so_far: [number | null, number | null];
}

/** A player's line in the Matchup view: his games and starts left, his per-game rates and what
 * he adds to his team's matchup. */
export interface MatchupPlayer {
  player: number;
  slot: string;
  games: number;
  started: number;
  /** One game of his rates, the percentages and fantasy points worked out (null: no line). */
  per_game: Partial<Record<WeekStat | Cat, number | null>> | null;
  /** Expected categories he adds for his team: with him less without him from the first day. */
  cats: number;
  /** The matchup odds he adds for his team. */
  matchup: number;
  /** His week on this team so far, as Yahoo counts it (#304): makes, attempts and games from
   * his box scores, or Yahoo's row as printed with ``why`` they could not be placed. */
  so_far: MatchupSoFar;
  /** The projection of his starts left (``games`` left, ``started`` of them); null: no rates. */
  rest: MatchupLine | null;
  /** The two added: a stat unknown in either half is null. */
  total: MatchupLine;
}

/** A week line (#304): the stats, the percentages made over attempted and in a points league the
 * fantasy points, with the games it counts; null where it is not known. */
export type MatchupLine = Partial<Record<WeekStat | Cat, number | null>> & { games: number | null; started?: number };
export type MatchupSoFar = MatchupLine & { why: string | null };

/** A team's lines (#304): Yahoo's count so far, what of it is on no player's row (null when
 * nothing), the projection of the rest and the projected final. */
export interface MatchupTeamLines {
  so_far: MatchupLine;
  gap: MatchupLine | null;
  rest: MatchupLine;
  total: MatchupLine;
}

export interface MatchupPayload {
  league: string;
  system: ProjectionSystemInfo & { key: ProjectionSystem; fallback?: string };
  week: number;
  start: string | null;
  end: string | null;
  /** The first day projected; null when the week has no day left (a Sunday read once its games
   * began, #209). */
  from: string | null;
  /** Days left, from the first day projected. */
  days: number;
  /** Mine, then the opponent. */
  teams: [number, number];
  /** Whether each team's page was read: one never read projects as an empty roster. */
  rosters_read: [boolean, boolean];
  so_far_at: string | null;
  /** Yahoo's count so far, mine first: categories won (or points). */
  score: [number, number] | null;
  tied: number | null;
  cats: MatchupCategory[];
  /** Expected categories won: the sum of the category odds. */
  expected: number;
  /** The odds of winning the matchup (independent categories, a tie half). */
  win: number;
  players: { mine: MatchupPlayer[]; theirs: MatchupPlayer[] };
  team_lines: { mine: MatchupTeamLines; theirs: MatchupTeamLines };
  /** Finished days the matchup page was read before: in neither half, each side's games that
   * day (mine first). */
  unread: { day: string; games: [number, number] }[];
}

// ---------------------------------------------------------------- season view (#116)
/** A category of a week ahead: my projected final, the opponent's (the field's average) and the
 * odds of winning it; null when no roster faced was read. */
export interface OutlookCategory {
  cat: Cat;
  mine: number | null;
  theirs: number | null;
  p_win: number | null;
}

/** A player of mine in a week ahead: his games and starts, and what he adds to the week. */
export interface OutlookPlayer {
  player: number;
  slot: string;
  games: number;
  started: number;
  cats: number;
  matchup: number;
}

export interface OutlookWeek {
  week: number;
  start: string;
  end: string;
  /** The first day projected: today's first in this week, Monday in a later one. */
  from: string;
  days: number;
  this_week: boolean;
  playoffs: boolean;
  /** The opponent the week's pairs name; null: the week is played against the field. */
  opponent: number | null;
  /** The teams averaged over when against the field. */
  field: number | null;
  /** False when no roster faced was read: the week has no odds. */
  rosters_read: boolean;
  /** Whether the NBA schedule covers every day the week counts games on. */
  scheduled: boolean;
  /** Yahoo's count so far, mine first (this week only). */
  score: [number, number] | null;
  tied: number | null;
  expected: number | null;
  win: number | null;
  games: number;
  started: number;
  cats: OutlookCategory[];
  players: OutlookPlayer[];
}

export interface OutlookSummary {
  /** The regular weeks left, this one included. */
  weeks: number;
  /** The matchup odds of the regular weeks, summed. */
  expected_wins: number;
  expected_cats: number;
  favoured: number;
  toss_up: number;
  underdog: number;
  /** Regular weeks against the field (their pairs not read). */
  field: number;
  /** Regular weeks without odds (no roster faced read). */
  unread: number;
}

export interface OutlookPayload {
  league: string;
  system: ProjectionSystemInfo & { key: ProjectionSystem; fallback?: string };
  today: string;
  team: number;
  record: string | null;
  /** Estimated from the bracket and the last week, or the first week read with no pairs. */
  first_playoff_week: number | null;
  summary: OutlookSummary;
  weeks: OutlookWeek[];
}

// ---------------------------------------------------------------- lineups (#107)
/** A slot and who is in it (null: nobody who plays can fill it). */
export interface LineupSlot {
  slot: string;
  player: number | null;
}

/** One day of a week's lineups: the recommended starters (null before the first day a change
 * counts) and bench, Yahoo's lineup as read (null: not read), the games each starts, the games
 * Yahoo's loses, whom to start and to sit, and whoever of mine plays. */
export interface LineupDay {
  date: string;
  past: boolean;
  recommended: LineupSlot[] | null;
  bench: number[] | null;
  yahoo: { read_at: string; page: string; stale: boolean; slots: { slot: string; player: number }[] } | null;
  games: { recommended: number | null; yahoo: number | null };
  lost: number | null;
  start: number[];
  sit: number[];
  /** The day's recommended sit (#482): players with a game left out together to protect close
   * categories, the one joint gain (expected categories, or the matchup's odds in a one-win
   * league) and each category it moves, its odds before and after. Null: nobody sits. */
  sits?: LineupSits | null;
  playing?: number[];
}

export interface LineupSits {
  players: number[];
  gain: number;
  unit: "categories" | "odds";
  cats: { cat: Cat; before: number; after: number }[];
}

/** A held slot and its occupant (null: open); a cleared one blocks every add. */
export interface HeldSlot {
  slot: string;
  player: number | null;
  cleared: boolean;
}

export type LineupAlert =
  | ({ kind: "cleared" } & ClearedPlayer)
  | { kind: "unknown_status"; player: number; status: string }
  | { kind: "held_lower_bound"; slots: Record<string, number> }
  | { kind: "rule_unknown" };

export interface LineupPayload {
  week: number;
  /** The weeks the route answers: this one and the moves' three after it. */
  weeks?: number[];
  start: string;
  end: string;
  /** The first day a change counts. */
  first: string;
  this_week: boolean;
  system: ProjectionSystemInfo & { key: ProjectionSystem; fallback?: string };
  rule: { changes: "daily" | "weekly" | null; from: "today" | "tomorrow" | null; deadline: string | null; source: string | null };
  slots: string[];
  held: {
    slots: HeldSlot[];
    /** Open slots by kind, every kind the league has (0: full). */
    open: Record<string, number>;
    /** My active players eligible for a kind the league has, a full one included. */
    eligible: { player: number; slots: string[] }[];
    source: string;
    lower_bound: boolean;
  };
  alerts: LineupAlert[];
  days: LineupDay[];
  summary: { lost: number; differ: string[]; unread: string[] };
  /** A private league's pages for the user's Chrome to open. */
  needs: string[];
  players: Record<string, { name: string; nba_team: string | null; positions: string[]; status: string | null }>;
}

/** Before and after a set of moves (#550). */
export interface BeforeAfter<T = number> {
  before: T;
  after: T;
}

/** A starting slot's player with the moves made (#550), what changed from the lineup before
 * (null: nothing), and who held the slot then. */
export interface LineupMovesCell {
  slot: string;
  player: number | null;
  change: "add" | "start" | "slot" | null;
  was?: number | null;
}

/** A day with the moves made (#550). A past day is Yahoo's lineup as read (cells null: not
 * read); ``out`` are those who started before the moves and do not after. */
export interface LineupMovesDay {
  date: string;
  past: boolean;
  cells: LineupMovesCell[] | null;
  out: number[];
  bench: number[];
  sits: LineupSits | null;
  games: BeforeAfter<number | null>;
}

/** What a set of the solve is (#550): the private league's moves that pass the checks, the week
 * plan the queue takes, the three weeks' set, the week's, or one move on its own. */
export type LineupMovesSet = "suggested" | "plan" | "three" | "week" | "move";

export interface LineupMovesOption {
  /** Every set these moves are. */
  sets: LineupMovesSet[];
  moves: (MoveRef & { from: string; held?: HeldMove | null; held_drop?: HeldMove | null })[];
  held: HeldMove[];
  back: Comeback[];
  days: LineupMovesDay[];
  /** My started games: already played, the rest of the week and the whole week; and every game
   * my active players have, started or not. */
  games: { played: number; rest: BeforeAfter; week: BeforeAfter; scheduled: BeforeAfter };
  /** Whoever's games change, the days played counted on both sides. */
  players: ({ player: number } & BeforeAfter<{ started: number; games: number }>)[];
  /** The week's gain and its two parts, which sum to it. */
  split: { gain: number; games: number; per_game: number };
}

/** This week's lineup with moves made (#550): a look at the solve already made; ``solved`` false
 * with none of today kept. */
export type LineupMovesAnswer =
  | { league: string; solved: false }
  | {
      league: string;
      solved: true;
      /** The solve is of today, on inputs since read again. */
      stale: boolean;
      week: number;
      start: string;
      end: string;
      first: string;
      measure: "matchup" | "points" | "categories";
      slots: string[];
      /** Days already played whose lineup was not read: their games are not counted. */
      unread: string[];
      /** Made on both sides: claims waiting on Yahoo's run, the user's picks. */
      pending: (MoveRef & { from: string })[];
      back: Comeback[];
      options: LineupMovesOption[];
      players: LineupPayload["players"];
    };

// ---------------------------------------------------------------- the lineup executor (#170)
/** The lineup executor's mode in a league: off, a dry run (the extension logs what it would set
 * and clicks nothing), or live (the user's own click, once the dry run has passed: the extension
 * sets the steps with Yahoo's swap labels, #170 PR 3). */
export type LineupMode = "off" | "dry_run" | "live";

/** One step of a run, as the executor saw it on the team page. */
export interface LineupStepLog {
  player: number;
  from_slot: string;
  to_slot: string;
  /** The player in ``to_slot`` who goes to ``from_slot``; null for an empty slot. */
  with: number | null;
  tip: string | null;
  group: number | null;
  /** A swap of the steps, or a cleared held player's return to the bench (live, #170 PR 3). */
  kind?: "swap" | "return";
  outcome: "would_set" | "skipped" | "set" | "failed";
  reason: string | null;
  /** Yahoo's words on a live step's save. */
  message?: string | null;
}

/** A run of the executor on one team page, as the league's log keeps it. */
export interface LineupRunLog {
  at: string;
  /** The day the run set (or would have set). */
  day: string;
  mode: "dry_run" | "live";
  trigger: "routine" | "routine_late" | "panel" | "routine_moves" | "routine_tip" | "routine_approved" | "routine_fix";
  outcome: "would_set" | "nothing_to_do" | "skipped" | "set" | "failed" | "stopped";
  reason: string | null;
  steps: LineupStepLog[];
  /** The groups the API left out: a player's game began. */
  skipped: { reason: string; players: number[] }[];
}

/** The Lineup view's executor panel: the mode, STOP, whether live may be switched on, the runs. */
export interface AutopilotView {
  league: string;
  mode: { mode: LineupMode; at: string | null; by: string | null; set: boolean; private: boolean };
  stop: boolean;
  live: {
    ok: boolean;
    reason: string | null;
    dry_run_days: number;
    checked_days: number;
    needs: { dry_run_days: number; checked_days: number };
  };
  last: LineupRunLog | null;
  today: LineupRunLog[];
  days: string[];
}

// ---------------------------------------------------------------- the moves executor (#171)
/** Why a move of the day is not queued, in the ruling's order. */
export type QueueReason =
  | "the private league is never touched"
  | "the moves executor is off in this league"
  | "the drop is protected"
  | "season-costly"
  | "the add is a player this queue drops today or dropped within the waiver days"
  | "below the noise floor"
  | "no adds left this week"
  | "over the day's cap"
  | "a later step of the week plan: queued at its day's build"
  | "an earlier step of the week plan is not queued"
  | "its drop is on a claim already placed"
  | "a claim on the add is already placed"
  | "held for the week's reserve"
  | "added within the re-cut days"
  | "superseded by a later solve";

/** An execute pass's outcome for one entry: ``gone`` when another team had the add first. */
export type MoveOutcome = "would_claim" | "claimed" | "added" | "skipped" | "failed" | "gone";

/** The noise floor a move must clear (the ruling's point 2): the plan floor against its gain,
 * and once twenty moves are scored the scorecard's spread against its value. */
export interface QueueFloor {
  plan: number;
  scored: number | null;
  moves: number;
  needs: number;
  applies: "plan" | "plan and scored";
  /** What the spread is measured on (#527): the moves the queue placed; absent before. */
  from?: "placed";
}

/** A move of the day's queue: the three weeks' set's, queued or with its reason. */
export interface QueueEntry {
  id: string;
  date: string;
  league: string;
  scoring: "categories" | "points";
  /** The three weeks' set, or the day's week plan in its place (#221 part 2), or the user's pick
   * (#434), queued first. */
  set: "three" | "week_plan" | "pick";
  /** "pick" on the user's pick (#434); absent on any other entry. */
  decided_by?: "pick";
  decision: string | null;
  add: number;
  drop: number | null;
  /** The day the claim clears. */
  from: string | null;
  availability: "FA" | "W" | null;
  /** The three weeks after; the week for a week plan's step (#332). */
  judged: "three" | "week";
  gain: number | null;
  /** A plan step's gain on the three weeks and what it adds to the plan's score; null for a move
   * of the three weeks' set, absent from a server before #332. */
  three?: number | null;
  score?: number | null;
  /** The move's value on the judging horizon and over the season, in the scorer's units. */
  value: number | null;
  season: number | null;
  season_costly: boolean | null;
  /** The move's basis and the held-slot move it takes (#187); absent or null in an entry logged
   * before. */
  basis?: AddBasis | null;
  held_move?: HeldMove | null;
  /** A churn's held drop and the slot he leaves (#221). */
  held_drop?: HeldMove | null;
  /** A week plan's step (#221 part 2): its plan and the ids of the steps before it; null and empty
   * for a move of the three weeks' set, absent from a server before it. */
  plan?: QueuePlanStep | null;
  after?: string[];
  /** What a queued step waits for, read at request time: null when nothing. */
  waits?: QueueWait | null;
  flag: FlagLevel | null;
  floor: QueueFloor & { below: "plan" | "scored" | null };
  /** What the add reserve or the re-cut rule held back (#436): what the move's bid scales by,
   * the price it did not clear and the re-cut days; only on such a move. */
  reserve?: { worth: number | null; price: number; days: number | null };
  /** Null in a standard-waivers league (#261): a claim goes by waiver priority, no bid. */
  bid: { amount: number; reason: string; base: number; factor: number; sizing: number; typical: number; typical_from: string } | null;
  /** "priority" for a standard league's waiver claim; absent from a server before #261. */
  claim?: "priority" | null;
  queued: boolean;
  reason: QueueReason | null;
  rank: number | null;
  queued_at: string | null;
  executes_at: string | null;
  struck: boolean;
  bid_struck: boolean;
  struck_at?: string;
  /** When a rebuild superseded the entry (#209): not queued, holding no place; absent otherwise. */
  superseded_at?: string;
  outcome: MoveOutcome | null;
  outcome_reason: string | null;
  outcome_at: string | null;
  bid_placed?: number | null;
  /** A placed claim the morning after, from the transactions; `lapsed` past its clear day with
   * no transaction to settle it and the player not on my roster (#324). */
  resolved: "won" | "lost" | "lapsed" | null;
  /** The latest pass line naming the entry on the queue's day (#200), read from the league's log;
   * null when no pass has read it, absent from a server before it. */
  pass?: QueuePass | null;
  /** A live IL move made or failed for the entry's open-spot claim (#214): the held player is not
   * moved again that day, and a failed move is never retried that day. Never the entry's outcome
   * or place. Absent before one. */
  il?: { outcome: "moved" | "failed"; at: string; reason: string | null; message: string | null } | null;
  /** The latest IL run naming the entry on the queue's day (#214), read from the league's log;
   * null before one, absent from a server before it. */
  il_pass?: QueueILPass | null;
  /** A placed claim judged again once a held player of mine cleared (#345); absent before one. */
  rejudge?: ClaimRejudge | null;
  /** The executor's live cancel of the claim on Yahoo (#345 PR 2); absent before one. */
  cancel?: ClaimCancel | null;
}

/** A live cancel of a pending claim (#345 PR 2): ``cancelled`` resolves the claim as lapsed; any
 * other outcome pressed (or may have) and is never pressed again. */
export interface ClaimCancel {
  outcome: "cancelled" | "not_cancelled" | "failed" | "unconfirmed";
  at: string;
  reason: string | null;
  message: string | null;
}

/** A placed claim's verdict judged again (#345): ``cancel`` when it no longer pays with the cleared
 * held players back (or his comeback would drop the add), ``keep`` when it still does, null when it
 * could not be judged or no one is cleared any more; ``reason`` in words. */
export interface ClaimRejudge {
  at: string;
  verdict: "keep" | "cancel" | null;
  reason: string;
  held?: number[];
}

/** An earlier day's placed claim still open, on its league's row (#171; bid and verdict #345). */
export interface QueuePending {
  id: string;
  add: number;
  drop: number | null;
  from: string | null;
  bid?: number | null;
  rejudge?: ClaimRejudge | null;
  /** The executor's live cancel of the claim on Yahoo (#345 PR 2); absent before one. */
  cancel?: ClaimCancel | null;
}

/** A week plan's step on the queue (#221 part 2): the plan's id and day, the step and the steps. */
export interface QueuePlanStep {
  id: string;
  day: string;
  step: number;
  steps: number;
  /** The matchup odds with the plan and with the three weeks' set (#332). */
  matchup?: number | null;
  against?: number | null;
}

/** The earlier step a week plan's step waits for: its entry, step and add, and the line. */
export interface QueueWait {
  entry: string;
  step: number | null;
  add: number | null;
  text: string;
}

/** An entry's IL move as a pass last made (or would make) it (#214): the run's outcome and reason,
 * the player and slot, the team page's date, the run's time, trigger and extension. */
export interface QueueILPass {
  at: string | null;
  trigger: ILRunLog["trigger"] | null;
  outcome: ILRunLog["outcome"];
  reason: string | null;
  player: number | null;
  to_slot: "IL" | "IL+" | null;
  dated: string | null;
  extension: string | null;
}

/** An IL move on the team page for an open-spot claim (#214), as the league's log keeps it. */
export interface ILRunLog {
  at: string;
  day: string;
  mode: "dry_run" | "live";
  trigger: MovesPassLog["trigger"];
  outcome: "would_move" | "moved" | "skipped" | "failed" | "stopped";
  reason: string | null;
  entry: string | null;
  player: number | null;
  from_slot: string | null;
  to_slot: "IL" | "IL+" | null;
  dated: string | null;
  message: string | null;
  extension: string | null;
}

/** Yahoo's Start Active Players on a team page, rest of the week (#215), as the league's log keeps
 * it: the dialog's rows and Yahoo's words as the page printed them, and the roster it ran on. */
export interface StartActiveRunLog {
  at: string;
  day: string;
  mode: "dry_run" | "live";
  trigger: MovesPassLog["trigger"] | "routine_daily" | "after_lineup" | "after_add" | "after_comeback";
  outcome: "would_start" | "started" | "already" | "skipped" | "failed" | "stopped";
  reason: string | null;
  reasons: string[];
  today: { label?: string; range?: string; words?: string } | null;
  rest_of_week: { label?: string; range?: string; words?: string } | null;
  message: string | null;
  roster: { players: number[]; held: number[] } | null;
  extension: string | null;
}

/** An entry as a pass last read it (#200): the entry's own outcome and reason, the pass's time,
 * trigger and extension; a live claim's bid as its landed page read it (#239, null: not read)
 * beside the bid it was placed for. */
export interface QueuePass {
  at: string | null;
  trigger: MovesPassLog["trigger"] | null;
  outcome: MoveOutcome;
  reason: string | null;
  extension: string | null;
  bid?: number | null;
  bid_queued?: number | null;
}

/** The day's pass results over every league (#200): each entry once, by its latest line; ``pages``
 * every entry line logged; ``last`` the latest line's time. */
export interface PassTally {
  last: string | null;
  would_claim: number;
  claimed: number;
  skipped: number;
  gone: number;
  failed: number;
  pages: number;
}

/** A league's row of the day's queue. */
export interface QueueLeague {
  league: string;
  scoring: "categories" | "points";
  mode: LineupMode;
  status: "queued" | "not_solved" | "off" | "private" | "failed";
  reason: string | null;
  decision?: string;
  system?: string;
  cap?: number;
  cap_from?: "the user" | "the knob";
  budget?: number | null;
  adds_left?: { start: string; end: string; adds: number | null }[];
  pending?: QueuePending[];
  protected?: Record<string, string>;
  floor?: QueueFloor;
  typical?: { value: number; from: string };
  queued?: number;
  built_at?: string;
  /** Read at request time (#205), on every public row: the mode above is the executor's now, and
   * these are the user's own cap now (null: the knob's) and the live guard now. */
  user_cap?: number | null;
  live?: AutopilotView["live"];
  /** Read at request time on every row, the private one too (#333). */
  funds?: LeagueFunds | null;
}

/** The Queue screen's one switch's answer (#205): each public league's mode after it, and why a
 * league kept its mode (the live guard's reason, or its file's error). */
export interface AllModesAnswer {
  mode: LineupMode;
  leagues: { league: string; mode: LineupMode; ok: boolean; reason: string | null }[];
}

/** A day's queue, with the execute time (Central) and STOP. */
export interface QueuePayload {
  date: string;
  built: string[];
  execute_time: string | null;
  leagues: QueueLeague[];
  entries: QueueEntry[];
  /** The execute times (Central): the day's, and Sunday's own (#209, null until set), with
   * ``in_force`` the one that holds on the payload's day. */
  settings: {
    execute_time: string;
    at: string | null;
    by: string | null;
    set: boolean;
    sunday_execute_time: string | null;
    sunday_at: string | null;
    sunday_by: string | null;
    in_force: string;
    /** The values each league's gates read (FLOOR, #458), by league, for each row of the day's
     * build; empty before one, absent from a server before it. */
    rules?: Record<string, QueueRules>;
  };
  stop: boolean;
  now: string;
  /** A name for every player the entries mention (ids as strings), read from each league's
   * snapshot (#194); absent from a server before it. */
  names?: Record<string, string>;
  /** The day's pass results (#200); null before any pass names an entry. */
  passes?: PassTally | null;
  /** The routine's pass while it runs (#201): the moves pass when both kinds run; null when none
   * runs. Absent from a server before it. */
  active?: RoutinePass | null;
  /** The day's most recently closed pass, done or stale (#201). */
  last_pass?: RoutinePass | null;
  /** Each league's latest Start Active run of the day (#215); absent from a server before it. */
  start_active?: Record<string, StartActiveRunLog>;
}

/** A league's queue gates as the build read them (#458): the noise floor and the day's cap from
 * its row, the add reserve's and the re-cut rule's knobs as the solve reads them. A null price is
 * the typical gain at solve time. */
export interface QueueRules {
  noise_floor: QueueFloor | null;
  daily_cap: { value: number | null; from: "the user" | "the knob" | null };
  reserve_adds: number;
  reserve_release: string;
  reserve_price: number | null;
  reserve_price_from: "typical" | "the knob";
  recut_days: number;
}

// ---------------------------------------------------------------- the routines' runs (#458)
/** A step of a routine's run log, as ``scripts/routine.py`` writes it. */
export interface RoutineStepLog {
  name: string;
  status: "ok" | "failed" | "skipped";
  detail: string;
  started?: string;
  finished?: string;
  data?: Record<string, unknown>;
}

/** A routine's run log, ``data/routine/runs/<day>-<routine>.json``. */
export interface RoutineRunLog {
  routine: string;
  started_at: string;
  finished_at: string | null;
  refused: string | null;
  stopped: boolean;
  steps: RoutineStepLog[];
  alerts: string[];
  exports: Record<string, string>;
  failed: boolean;
  opened?: string[];
}

/** ``GET /routine/runs``: the run logs of a window of days, oldest day first; a file that does
 * not read is listed under its day's ``unread``. */
/** A pre-tip attempt as the floor reads it (#472): its times and outcome, never its moves. */
export interface RoutinePretipAttempt {
  started_at: string;
  outcome: "done" | "skipped" | "failed" | "missed";
  reason: string | null;
  solved_at: string | null;
  pushed_at: string | null;
  unchanged: boolean | null;
  lineups_at: string | null;
}

/** A pre-tip slate (#472): planned from the day's tip-offs (null with no schedule copy), with the
 * day file's attempts. */
export interface RoutinePretipSlate {
  slate: "first" | "late";
  tip: string | null;
  start_at: string | null;
  until: string | null;
  /** It would start at or past ``latest_start``: no pass runs it, by design (absent before #473's fix). */
  past_latest?: boolean;
  done: boolean;
  missed: boolean;
  attempts: RoutinePretipAttempt[];
}

export interface RoutinePretipDay {
  enabled: boolean;
  lead_min: number;
  /** No slate starts at or past this, ``HH:MM`` Central. */
  latest_start?: string;
  slates: RoutinePretipSlate[];
}

export interface RoutineRunsPayload {
  date: string;
  days: number;
  by_day: {
    date: string;
    runs: Record<string, RoutineRunLog>;
    unread: { routine: string; file: string; reason: string }[];
    /** The pre-tip slates of the day (#472); absent from an API before it. */
    pretip?: RoutinePretipDay;
  }[];
}

/** A run's live progress file (#459): the step under way is named when it said so, else null
 * with the step it follows, since that one finished. */
export interface RoutineProgress {
  routine: string;
  started_at: string;
  written_at: string | null;
  current: { name: string | null; after: string | null; started: string };
  steps: RoutineStepLog[];
}

/** ``GET /routine/live``: each live progress file, stale an hour after its last write. */
export interface RoutineLivePayload {
  now: string;
  live: {
    routine: string;
    file: string;
    written_at: string;
    stale: boolean;
    progress: RoutineProgress | null;
    reason: string | null;
  }[];
}

/** A routine's execute pass as the record keeps it (#201): the leagues done of those it named (in
 * the order named), a moves pass's entries checked of those named (the total null without a list;
 * a lineup pass has none), the league and entry it is opening, and its results, each entry (or
 * team page) by its latest post. */
export interface RoutinePass {
  id: string;
  kind: "moves" | "lineup";
  /** ``routine_evening`` is a moves pass's alone (#209), ``routine_tip`` a lineup pass's (#560). */
  trigger: "routine" | "routine_late" | "routine_evening" | "routine_tip";
  started: string;
  updated: string;
  ended: string | null;
  end: "done" | "stale" | null;
  leagues: { done: number; total: number; order: string[] };
  entries: { done: number; total: number | null } | null;
  current: { league: string; entry: string | null; since: string } | null;
  results: Record<string, number>;
  /** A moves pass's IL runs by outcome, each entry by its latest run (#214); null before one,
   * absent from a server before it. */
  il?: Record<"would_move" | "moved" | "skipped" | "failed", number> | null;
  /** Its Start Active runs by outcome, each league by its latest run (#215). */
  start_active?: Record<"would_start" | "started" | "already" | "skipped" | "failed", number> | null;
  /** The week plan's steps a moves pass left held on an earlier step, by entry (#221 part 2): null
   * before it is done, absent from a server before it. */
  held?: Record<string, QueueWait & { add: number }> | null;
  summary: string | null;
}

/** An execute pass in one league, as its log keeps it. */
export interface MovesPassLog {
  at: string;
  day: string;
  mode: "dry_run" | "live";
  trigger: "routine" | "routine_late" | "routine_evening" | "panel";
  outcome: "would_claim" | "nothing_due" | "skipped" | "claimed" | "failed" | "stopped";
  reason: string | null;
  entries: { id: string; add: number; drop: number | null; bid: number | null; outcome: MoveOutcome; reason: string | null }[];
}

/** The league's Queue card: the moves executor's mode with the user's cap, STOP, the live check,
 * the passes, and its row and entries of today's queue. */
export interface MovesView extends Omit<AutopilotView, "mode" | "last" | "today"> {
  mode: AutopilotView["mode"] & { cap: number | null };
  last: MovesPassLog | null;
  today: MovesPassLog[];
  /** Today's IL runs (#214); absent from a server before it. */
  il_today?: ILRunLog[];
  /** Today's Start Active runs (#215); absent from a server before it. */
  start_active_today?: StartActiveRunLog[];
  entries: QueueEntry[];
  row: QueueLeague | null;
  settings: QueuePayload["settings"];
}

// ---------------------------------------------------------------- moves (#94)
/** The moves' horizons: the rest of this week against the opponent, and the three weeks after
 * it against the field. */
export type MoveHorizon = "week" | "three";

/** A horizon's search pool (#424): the candidates whose best single move adds most, and how many
 * more the season guard's list added (the adds whose best move it allows). */
export interface MovesPool {
  size: number;
  admitted: number;
}
/** The horizons the scorecard values a move on: the solve's two and the rest of the season (#144). */
export type JudgedHorizon = MoveHorizon | "season";

/** A move's rest of the season (#151): the decision log's own figure for it (#144), from its day
 * to the season's last day, playoffs included, in the scorer's units (category z or points, net
 * of an empty line): the add's games less the drop's, each at his per-game value, with how many
 * are extrapolated past the schedule read. Shown beside the horizons; nothing ranks on it. Kept
 * apart from ``MoveHorizon``: it is not expected categories. Its value null when the add or the
 * drop has no line. */
export interface MoveRos {
  value: number | null;
  add_games: number;
  /** Null: no drop (an open spot). */
  drop_games: number | null;
  extrapolated: { add: number; drop: number | null };
  from: string;
  to: string;
}

/** A set's rest of the season: the sum of its moves'. */
export interface RosTotal {
  value: number;
}

/** An add, the player dropped for him (null: an open spot) and the day he plays from (a waiver
 * claim's clear date). */
export interface MoveRef {
  add: number;
  drop: number | null;
  from: string;
}

/** A candidate's best single move on a horizon, and what the next best drop costs. */
export interface CandidateGain {
  /** Expected categories won over the horizon (a points league: matchups won). */
  gain: number;
  drop: number | null;
  /** With no drop and no open spot: the held-slot move that makes room for him (#124). */
  held?: HeldMove | null;
  /** A churn's held drop and the slot he leaves (#221). */
  held_drop?: HeldMove | null;
  next_drop: number | null;
  next_price: number | null;
  /** This move to the season's end (#151). */
  ros?: MoveRos | null;
  /** A lifted move (#435): the factor its add's line was valued on. */
  lift?: MoveLift;
  /** The drop is a lifted player of mine (#547): the factor on their season's line. */
  hold_lift?: number;
}

/** A flagged add's lift (#435): the factor on the player's line, the flag's level and its signals'
 * scores. On a move that drops a marginal player or nobody. */
export interface MoveLift {
  factor: number;
  level: string;
  signals: Record<string, number>;
}

/** The breakout lift in force in a league (#435): its knobs, my marginal players and each lifted
 * candidate's lift. Absent with no lifted candidate. */
export interface MovesLift {
  knobs: Record<string, number>;
  marginal: number[];
  lifted: Record<string, MoveLift>;
}

/** The add reserve and the re-cut rule in force (#436): the week whose last adds are held and
 * how many, the price, the adds that may use them whatever they gain, my players added within
 * the re-cut days (by player, the day added) and those of them out. Absent when neither applies. */
export interface MovesReserve {
  knobs: { reserve_adds: number; reserve_release: string; reserve_price: number | null; recut_days: number };
  week: { start: string; end: string; adds: number | null } | null;
  reserved: number;
  price: number;
  exempt: number[];
  recent: Record<string, string>;
  out: number[];
}

export interface MoveCandidate {
  from: string;
  /** Null when no move with him fits (no adds left, no drop). */
  week: CandidateGain | null;
  three: CandidateGain | null;
  /** Why no move fits on either horizon, in words. */
  reason?: string;
}

export interface RecommendedMove extends MoveRef {
  /** With no drop and no open spot: the held-slot move that makes room for him (#124). */
  held?: HeldMove | null;
  /** A churn's held drop and the slot he leaves (#221). */
  held_drop?: HeldMove | null;
  /** The horizon that decided the move (#221): "season" when keeping its drop ties on the set's
   * horizon and the season broke the tie. */
  decided_by?: MoveHorizon | "season";
  /** What the move adds to its set on each horizon. */
  marginal: Record<MoveHorizon, number>;
  ros?: MoveRos | null;
  /** The set less the re-solve without this add, and with this drop kept (null: no drop). */
  price_without: number;
  price_keep: number | null;
  instead_without: HeldRef[];
  instead_keep: HeldRef[] | null;
  /** A lifted move (#435). */
  lift?: MoveLift;
  /** The drop is a lifted player of mine (#547): the factor on their season's line. */
  hold_lift?: number;
}

/** A move of a re-solve's set, naming the held-slot move an add without a drop needs (#124). */
export interface HeldRef extends MoveRef {
  held?: HeldMove | null;
  held_drop?: HeldMove | null;
}

export interface HeldMove {
  player: number;
  slot: string;
}

/** An add's basis (#187): an open active spot, a held-slot move that makes room, a drop, or a
 * churn: a held player dropped for the add (#221). */
export type AddBasis = "open" | "held" | "drop" | "churn";

/** The room an add without a drop has (#187): the open active spots, each held kind's open
 * slots (a full one at 0) and my active players whose status fits one, open or full. */
export interface MoveRoom {
  open_spots: number;
  held_open: Record<string, number>;
  eligible: number[];
}

/** A player moved to a held slot who comes back inside a horizon, and whom the return sends:
 * the least valuable active player then, maybe the player himself (#97). */
export interface Comeback {
  player: number;
  slot: string;
  from: string;
  drop: number;
}

export interface RecommendedSet {
  moves: RecommendedMove[];
  gain: Record<MoveHorizon, number>;
  /** Players the set moves to an IL or NA slot to open a spot. */
  held: HeldMove[];
  /** By horizon, the drops their returns force. */
  comebacks?: Partial<Record<MoveHorizon, Comeback[]>>;
  ros?: RosTotal | null;
  /** The season guard on the set (#164); null where none ran (no scorer or season end). */
  season_guard?: SeasonGuard | null;
  /** The add reserve and the re-cut rule on the set (#436); absent where neither applies. */
  reserve?: ReserveHeld;
}

/** What the add reserve or the re-cut rule held back from a set (#436): the set without them,
 * what it gains and what this one forgoes, the rule and the move that refused it, the price. */
export interface ReserveHeld {
  held_back: boolean;
  moves?: RecommendedMove[];
  gain?: Record<MoveHorizon, number>;
  forgone?: Record<MoveHorizon, number>;
  rule?: "reserve" | "recut" | null;
  refused?: { add: number; drop: number | null; adds: number } | null;
  price?: number;
}

/** A streamer valued to the season's end as kept there: the later step that drops him (#151). */
export interface DroppedBy {
  add: number;
  from: string;
}

/** A streaming plan's step (#136): a dated move turning a stream spot over, its drop the spot's
 * holder before (the occupant, or an earlier step's add). */
export interface PlanStep extends MoveRef {
  /** The occupant whose spot the step turns over. */
  spot: number;
  /** The step's own gain on each horizon: the plan up to it less the plan before it. */
  marginal: Record<MoveHorizon, number>;
  /** The log's figure for the step, its add kept to the season's end; a later step that drops
   * him says which, and the plan's total telescopes over the two. */
  ros?: MoveRos | null;
  dropped_by?: DroppedBy | null;
}

/** The week's streaming plan (#136) against its recommended set. */
export interface StreamPlan {
  /** The set's moves the plan keeps (those that do not drop a stream spot's occupant). */
  base: (MoveRef & { held?: HeldMove | null; marginal: Record<MoveHorizon, number>; ros?: MoveRos | null; dropped_by?: DroppedBy | null })[];
  /** By day. */
  steps: PlanStep[];
  spots: { player: number; steps: number }[];
  /** My started games over the rest of the week with no move, the set and the plan. */
  games: { none: number; set: number; plan: number };
  held: HeldMove[];
  comebacks: Partial<Record<MoveHorizon, Comeback[]>>;
  adds: { set: number; plan: number };
  /** Expected categories won on each horizon with no move, the set and the plan. */
  value: Record<"none" | "set" | "plan", Record<MoveHorizon, number>>;
  /** The plan less the set, on each horizon. */
  gain: Record<MoveHorizon, number>;
  /** The set's and the plan's rest of the season: the sums of their moves'. */
  ros?: { set: RosTotal | null; plan: RosTotal | null };
  /** Its week beats the set's by more than the floor; else by how much it falls short. */
  recommended: boolean;
  short: number | null;
  floor: number;
  /** Why it is not recommended: under the floor, or the plan with the best week would clear it
   * but costs the three weeks after, which the planner never trades (``guard``), or the season
   * (``season``, the season guard, #164), or the add reserve or the re-cut rule (``reserve``,
   * #436). */
  reason: "short" | "guard" | "season" | "reserve" | null;
  guard: PlanGuard | null;
}

/** The season guard (#164): a set is recommended only when its moves' rest of the season sums to
 * zero or more. When the search without it finds a set that beats the guarded one and costs the
 * season, that set is held back and named here: shown flagged, never recommended. */
export type SeasonGuard =
  | { held_back: false }
  | {
      held_back: true;
      moves: (MoveRef & { held?: HeldMove | null; marginal: Record<string, number>; ros?: MoveRos | null; season_costly?: boolean | null })[];
      /** Its gain on each horizon. */
      gain: Record<string, number>;
      /** Its rest of the season; ``partial`` when a move without a line counted as zero. */
      ros: { value: number; partial: boolean };
      /** What the guarded set gives up on each horizon, and keeps over the season. */
      forgone: Record<string, number>;
      saved: { value: number; partial: boolean };
      /** A strategy weight's: the held set was the linear program's. */
      program?: boolean;
    };

/** The plan a guard refused (#136, the season guard's #164): what it would buy, for the user to weigh. */
export interface PlanGuard {
  steps: (MoveRef & { spot: number })[];
  spots: number[];
  /** My started games over the rest of the week with it. */
  games: number;
  /** Its gain on the set on each horizon (the three weeks' negative). */
  gain: Record<MoveHorizon, number>;
  /** Its moves' rest of the season less the set's. */
  ros?: RosTotal | null;
}

export interface MoveHorizonInfo {
  label: string;
  weeks: number[];
  from: string | null;
  opponent: number | null;
  /** My roster's expected categories over the horizon without a move. */
  base: number;
}

export interface MoveAdds {
  /** The league's weekly limit (null: none). */
  limit: number | null;
  /** My adds this week on the transactions page; a floor when the page may not reach back. */
  used: number;
  complete: boolean;
  left: number | null;
  weeks: { start: string; end: string; adds: number | null }[];
}

/** A held player whose status cleared: Yahoo refuses every add until he is activated, which
 * drops ``drop`` (maybe himself) on ``from`` (#124). */
export interface ClearedPlayer {
  player: number;
  slot: string;
  status: string | null;
  from: string;
  drop: number | null;
}

/** One of my active players under the keep rule (#124): his rest-of-season per-game value, when
 * he is back, and its three tests. Protected: all three, never dropped; bench: better than the
 * best add and back within a week, not dropped either. */
export interface KeptPlayer {
  player: number;
  value: number | null;
  back: string | null;
  net_positive: boolean;
  beats_best: boolean;
  returns: boolean;
  protected: boolean;
  bench: boolean;
  /** On Yahoo's can't-cut list as the moves executor last read it (#220): protected whatever the
   * three tests say. */
  cantcut?: boolean;
  /** Valued on a line lifted toward the recent minutes (#547): the factor. */
  hold_lift?: number;
}

export interface KeepRule {
  /** What the best add's value must beat a player's by to unprotect him (#164). */
  floor: number;
  /** The pool's average per-game value (0 for category sums). */
  average?: number;
  best: { player: number; value: number } | null;
  players: KeptPlayer[];
  /** My held players under the same three tests (#221): one kept is never a churn's drop. */
  held?: KeptPlayer[];
}

/** What to do with one of my players who is out (#124): stash him in an open held slot, say who
 * leaves a full one, keep him on the bench, or nothing (droppable). */
export type StashAdvice = "stash" | "il_full" | "bench" | "droppable";

export interface Stash {
  player: number;
  status: string | null;
  back: string | null;
  /** The held slots his status allows, and the one open for him (null: none). */
  slots: string[];
  slot: string | null;
  protected: boolean;
  bench: boolean;
  /** His per-game value above an empty line times his games from his return; null without a line. */
  net: number | null;
  advice: StashAdvice;
  /** A full slot's occupant who should leave it: activated (dropping ``drop``) or dropped. */
  leave: { player: number; slot: string; how: "activate" | "drop"; drop: number | null; net: number | null; protected: boolean } | null;
  /** A stash: the best add for the spot it frees, by horizon. */
  add: Record<MoveHorizon, { player: number; gain: number; ros?: MoveRos | null } | null> | null;
  /** A full slot whose occupant a recommended set drops as a churn (#221): its add, what it adds
   * to its set and the horizon. */
  churn?: { add: number; gain: number; horizon: MoveHorizon } | null;
}

/** A standard-waivers league's claim (#261): the odds no team ahead claims the player first, at
 * an assumed rate each rival claims, and where a win sends me in the order. */
export interface PriorityClaim {
  kind: "priority";
  priority: number;
  ahead: number;
  teams: number;
  /** The rival claim rate the odds used: the autopilot settings file's, an assumption. */
  rate: number;
  assumed: boolean;
  odds: number;
  after: number;
}

/** A pick the solve made (#434): its move, what it adds to the picks on each horizon and to the
 * queue's score, whether its drop is the one the user named, the user's bid and its expiry. */
export interface PickMove extends MoveRef {
  held?: HeldMove | null;
  held_drop?: HeldMove | null;
  decided_by: "pick";
  named_drop: boolean;
  marginal: Record<MoveHorizon, number>;
  score: number;
  ros?: MoveRos | null;
  bid: number | null;
  expires: string;
  by: string;
}

/** A pick in force that the solve could not make, with why. */
export interface PickSkipped {
  player: number;
  name: string | null;
  reason: string;
  expires: string;
  by: string;
}

export interface MovesPicks {
  moves: PickMove[];
  skipped: PickSkipped[];
}

/** One of the user's picks (#434): its player, leagues (null: all), the drop to make where that
 * player is mine (null: the cheapest), the bid (null: the bid policy's), its last day, who set it and when,
 * and the leagues it has left (its player on a team there). */
export interface PlayerPick {
  player: number;
  name: string | null;
  leagues: string[] | null;
  drop: number | null;
  bid: number | null;
  expires: string;
  by: string;
  at: string;
  left: Record<string, string>;
  active: boolean;
}

export interface PicksPayload {
  picks: PlayerPick[];
  /** A pick's days when none are sent. */
  days: number;
}

export interface PickBody {
  player?: number;
  name?: string;
  leagues?: string[] | null;
  drop?: number | null;
  bid?: number | null;
  days?: number;
}

export interface MovesPayload {
  system: ProjectionSystemInfo & { key: ProjectionSystem; fallback?: string };
  /** What the values and gains are in (#397): a one-win league's matchup win odds, "points" or
   * "categories"; absent before the API serves it. */
  measure?: "matchup" | "points" | "categories";
  cleared?: ClearedPlayer[];
  /** Absent until the API serves it (#187). */
  room?: MoveRoom;
  keep_rule?: KeepRule;
  stash?: Stash[];
  horizons: Record<MoveHorizon, MoveHorizonInfo>;
  adds: MoveAdds;
  /** A standard-waivers league's claim terms (#261); null in a FAAB league, absent before. */
  claim?: PriorityClaim | null;
  /** By Yahoo player id. */
  candidates: Record<string, MoveCandidate>;
  recommended: Record<MoveHorizon, RecommendedSet>;
  /** The week's streaming plan (#136); null without a stream spot. */
  plan?: StreamPlan | null;
  /** The week plans (#221 part 2); null with no day left in the week, absent before. */
  week_plans?: WeekPlans | null;
  /** Available players without a line in the system (no move valued). */
  unprojected: number;
  /** The user's picks in force in the league (#434); absent without one. */
  picks?: MovesPicks;
  /** The breakout lift in force (#435); absent with no lifted candidate. */
  lift?: MovesLift;
  /** My own players' lift in force (#547): its weight and each lifted player's factor; absent
   * with nobody lifted. */
  hold_lift?: { weight: number; players: Record<string, number> };
  /** The add reserve and the re-cut rule in force (#436); absent when neither applies. */
  reserve?: MovesReserve;
  /** ``seconds``: the whole solve's (#221 part 2), absent before. The budget (#306): its
   * seconds, whether it ran out (``cut``), the searches finished of those begun, and ``note``
   * when it ran out; absent before. */
  search: {
    pool: number;
    /** The adds the season guard allows that join each horizon's pool (#424), at most this many. */
    guard_pool?: number;
    /** Each horizon's pool (#424): ``size`` candidates by their best single move, ``admitted``
     * more from the guard's list (absent from an answer made before). */
    pools?: Partial<Record<MoveHorizon, MovesPool>>;
    min_gain: number;
    seconds?: number;
    budget_s?: number;
    cut?: boolean;
    searches?: number;
    finished?: number;
    note?: string | null;
  };
  /** A page's look while the moves of newer inputs are solved (#240): this answer is the kept
   * one; absent on a fresh answer. */
  stale?: MovesStale;
  /** The Basketball Monster exports the moves rest on, by kind, with their pull time (#355);
   * absent before. */
  exports?: MovesExports;
  /** The private league's moves checked by the public queue's own checks (#494); absent for a
   * public league. */
  checks?: PrivateChecks;
  /** The private league with this matchup's adds spent (#526): the moves are planned from the
   * next matchup's first day. Absent when the moves are today's, and always in a public league. */
  plan_ahead?: PlanAhead;
}

/** Why and from when the private league's moves are planned ahead (#526). */
export interface PlanAhead {
  from: string;
  reason: string;
}

/** The private league's checks (#494): the set checked (the week plan the queue takes, else the
 * three weeks' set), its horizon and floor, and each move with why it does not pass (null when it
 * does) and, for a week plan's later step, the day it becomes today's. ``failed``: not checked,
 * nothing suggested, with why. */
export interface PrivateChecks {
  status: "checked" | "failed";
  reason: string | null;
  set: "three" | "week_plan" | null;
  horizon: MoveHorizon | null;
  floor: number | null;
  one_win: boolean | null;
  /** No move passes and the week's adds were not read: the push says "adds not read today". */
  adds_unread: boolean;
  moves: PrivateCheck[];
}

export interface PrivateCheck {
  add: number;
  drop: number | null;
  from: string | null;
  passes: boolean;
  reason: string | null;
  on: string | null;
}

/** One export in force (#355): its file and when it was pulled, an ISO instant. */
export interface ExportInForce {
  file: string;
  at: string;
}

/** The exports in force by kind (#355); null: no file of that kind. */
export interface MovesExports {
  ros: ExportInForce | null;
  week_this: ExportInForce | null;
  week_next: ExportInForce | null;
}

/** A page's look with no answer of today kept (#306): the API solves, within its budget, while
 * the page asks again. */
export interface MovesSolving {
  solving: { reason: string; budget_s: number };
}

/** A page's look at the moves: the answer, or that it is being solved (#306). */
export type MovesAnswer = MovesPayload | MovesSolving;

/** Why a page's moves answer is an older one (#240): when it was built, the time of the newer
 * inputs being solved and the API's words. */
export interface MovesStale {
  built_at: string | null;
  inputs_at: string | null;
  reason: string;
}

/** A week plan's step (#221 part 2): a dated move, its basis and held moves, what it adds to the
 * plan before it on each horizon, its rest of the season and the steps before it. */
export interface WeekPlanStep extends MoveRef {
  held: HeldMove | null;
  held_drop: HeldMove | null;
  basis: AddBasis;
  gain: Record<MoveHorizon, number>;
  ros: MoveRos | null;
  after: number[];
}

/** The roster's own change inside the week, a step with no choice: a cleared player's activation,
 * a held move's comeback or a held player's return, with the drop it forces; a return's ``gain``
 * is the plan with him back less with him held (shown, never in the total), else null. */
export interface WeekPlanBack {
  player: number;
  slot: string;
  day: string;
  drop: number;
  returning: boolean;
  gain: Record<MoveHorizon, number> | null;
}

export interface WeekPlan {
  /** The recommended week set as dated steps, or a searched plan. */
  source: "set" | "search";
  steps: WeekPlanStep[];
  backs: WeekPlanBack[];
  /** Its steps' gains summed, on each horizon: the plan less no move. */
  total: Record<MoveHorizon, number>;
  ros: RosTotal | null;
  /** The plan's score (the matchup odds in a playoff week) and its matchup odds (#332); absent
   * from a server before it. */
  score?: number | null;
  matchup?: number | null;
}

export interface WeekPlans {
  plans: WeekPlan[];
  /** The plan the queue takes in place of the three weeks' set; null for none. */
  queue: number | null;
  /** What the queue chose on (#332): the three weeks' weight, a playoff week (the score is then
   * the matchup odds), the floor on the score and the three weeks' set's figures. */
  judged?: { weight: number; playoff: boolean; floor: number; set: { score: number | null; matchup: number | null } };
  floor: number;
  limits: { plans: number; steps: number; beam: number; exact: number };
  seconds: number;
}

/** A category over a horizon: expected wins summed over its weeks (its odds of winning it each week, added up); this week's finals too. */
export interface MoveCategory {
  wins: number;
  mine?: number | null;
  theirs?: number | null;
}

export interface MoveDetail extends MoveRef {
  held: HeldMove[];
  horizons: Record<
    MoveHorizon,
    {
      before: number;
      after: number;
      /** After less before, unrounded: the drop list's figure. */
      gain: number;
      cats: { before: Partial<Record<Cat, MoveCategory>>; after: Partial<Record<Cat, MoveCategory>> };
      comebacks?: Comeback[];
      /** The weeks the categories' wins are summed over (#350); absent from a server before it. */
      weeks?: number;
      /** The odds of winning the matchup without and with the move (#350): this week's on the week,
       * the average week's against the field on the three weeks; null with no opponent read. */
      matchup?: { before: number | null; after: number | null };
    }
  >;
  /** The move to the season's end, beside its two horizons (#151). */
  ros?: MoveRos | null;
  /** Every drop the add can come with, best over three weeks first; ``kept``: the keep rule keeps
   * him, so the search never takes it (#124). */
  drops: ({ drop: number | null; kept?: boolean; held?: HeldMove | null; ros?: MoveRos | null; matchup?: number | null } & Record<MoveHorizon, number>)[];
  /** The best other adds for this drop; ``matchup`` on each, the change in this week's matchup
   * odds (#350). */
  adds: ({ add: number; ros?: MoveRos | null; matchup?: number | null } & Record<MoveHorizon, number>)[];
}

// ---------------------------------------------------------------- strategy (#110)
/** The frontier's weights of this week against the rest of the season. */
export type StrategyWeightKey = "week" | "even" | "natural" | "season";
/** Which solver's set a point recommends. */
export type StrategySource = "search" | "milp" | "both";
/** HiGHS's own word: solved to the gap, stopped at the time limit with a set, or no set. */
export type MilpStatus = "optimal" | "time_limited" | "failed";

/** A set's exact gains: this week, the three weeks after it, the season pace (the three weeks'
 * average week times the weeks left, in category-weeks; the ROS column is the schedule-based
 * figure, #151) and the weight's own value. */
export interface StrategyGain {
  week: number;
  three: number;
  season: number;
  weighted: number;
}

/** One solver's set at a weight. */
export interface StrategyBlock {
  seconds: number;
  moves: MoveRef[];
  gain: StrategyGain;
  /** The search's: seconds spent pricing its set by re-solves. */
  pricing?: number;
}

export interface MilpBlock extends Partial<StrategyBlock> {
  status: MilpStatus | "pending";
  size?: { variables: number; binaries: number; constraints: number };
  /** The program's own value of its set on the horizons it modelled. */
  model?: Partial<Record<"week" | "later", number>>;
}

/** A move of a point's recommended set, priced by re-solves once ``priced``. */
export interface StrategyMove extends MoveRef {
  priced: boolean;
  held?: HeldMove | null;
  marginal?: Record<MoveHorizon | "weighted", number>;
  ros?: MoveRos | null;
  price_without?: number;
  price_keep?: number | null;
  instead_without?: HeldRef[];
  instead_keep?: HeldRef[] | null;
}

export interface StrategyPoint {
  key: StrategyWeightKey;
  label: string;
  lambda: number;
  natural: boolean;
  /** The weight the knob file recommends (#152): marked, never executed. */
  recommended?: boolean;
  /** waiting → searched (the search's set) → priced → done (the program in). */
  stage: "waiting" | "searched" | "priced" | "done";
  source?: StrategySource;
  /** How the shown set came about when it is not simply one solver's. */
  note?: string | null;
  /** The shown set's weighted value less the other solver's (null: the same set). */
  ahead?: number | null;
  /** The season guard on the weight's set (#164). */
  season_guard?: SeasonGuard | null;
  moves?: StrategyMove[];
  /** The held-slot moves the set's adds without a drop need. */
  held?: HeldMove[];
  gain?: StrategyGain;
  /** The set's rest of the season, the sum of its moves' (#151). */
  ros?: RosTotal | null;
  cats?: Record<MoveHorizon, { before: Partial<Record<Cat, MoveCategory>>; after: Partial<Record<Cat, MoveCategory>> }>;
  search?: StrategyBlock;
  milp?: MilpBlock | null;
  /** At a program's solution: each pool player's and each of mine's first-order value. */
  first_order?: Record<string, number>;
}

export interface StrategySettings {
  pool: number;
  weights: StrategyWeightKey[];
  keep: number[];
  program_only: boolean;
}

export interface StrategyPayload {
  league: string;
  status: "not_solved" | "solving" | "solved" | "failed" | "cancelled";
  system: ProjectionSystemInfo & { key: SolveSystem; fallback?: string; blend?: number };
  step?: string | null;
  error?: string | null;
  weeks_left?: number;
  settings?: StrategySettings;
  /** The knob file's horizon weight (#152), natural by default. */
  recommended?: StrategyWeightKey | null;
  keep_rule?: KeepRule;
  pool?: number[];
  horizons?: Record<MoveHorizon, MoveHorizonInfo> & { season: { label: string; title?: string; weeks_left: number; base: number | null } };
  adds?: MoveAdds;
  points?: StrategyPoint[];
  time_limit?: number;
  min_gain?: number;
  started_at?: string;
  finished_at?: string | null;
  timing?: Partial<Record<"moves" | "first" | "done", number>>;
}

export interface StrategyOptions {
  lock?: number[];
  program_only?: boolean;
  pool?: number;
}

// ---------------------------------------------------------------- trades (#96)
/** A proposal between my roster and one other team's, by Yahoo player id. */
export interface TradeBody {
  team: number;
  give: number[];
  get: number[];
  system?: ProjectionSystem;
  /** The day it takes effect; by default when Yahoo would process it if accepted today. */
  effective?: string | null;
}

export interface TradePlayerRef {
  player: number;
  name: string;
  nba_team: string | null;
  positions: string[];
  status: string | null;
}

/** A category's expected wins over a horizon, before and after the trade. */
export interface TradeCategory {
  cat: Cat;
  before: number;
  after: number;
  change: number;
}

export interface TradeSide {
  team: number;
  name: string;
  /** This week's named opponent. */
  opponent: number | null;
  opponent_name: string | null;
  /** False when the side's matchup page was not read: its week starts from nothing so far. */
  so_far_read: boolean;
  horizons: Record<MoveHorizon, { before: number; after: number; change: number; cats: TradeCategory[] }>;
  /** Its roster's rest of the season from the trade's day (#151): the change is what it
   * receives less what it sends and drops; ``unvalued``: players with no line, counted as
   * nothing. Null without the league's scorer. */
  ros?: { before: number; after: number; change: number; from: string; unvalued: number } | null;
  roster: {
    spots: number;
    /** Active players after the trade and its held-slot moves, before any drop. */
    active: number;
    open: number;
    /** False when the side must drop someone: the trade as entered is not valid in Yahoo. */
    valid: boolean;
    held_moves: HeldMove[];
    /** The players it misses least, chosen by the evaluator. */
    drops: TradePlayerRef[];
  };
}

export interface TradeGames {
  games: number;
  started: number;
}

/** A player's rest of the season from a day (#151): his per-game value times his games to the
 * season's last day, as the decision log counts a move's. */
export interface PlayerRos {
  value: number;
  per_game: number;
  games: number;
  extrapolated: number;
}

export interface TradePlayer extends TradePlayerRef {
  from: number;
  to: number;
  /** On his old team as if no trade, and with it on his old team (until the date) and new one. */
  games: Record<MoveHorizon, { before: TradeGames; old: TradeGames; new: TradeGames }>;
  /** From the trade's day. */
  ros?: PlayerRos | null;
}

export type MarginReading = "crosses" | "wins_at_zero" | "loses_at_max";

export interface TradeMargin {
  horizon: MoveHorizon;
  /** The share of what I receive's projection that leaves my change at zero. */
  neutral: number | null;
  reading: MarginReading;
  /** My change at the full projection. */
  change: number;
  max: number;
}

export interface TradePayload {
  trade: { team: number; give: number[]; get: number[] };
  effective: string;
  /** "review": accepted today and processed after the league's review; "requested": the body's. */
  effective_rule: "review" | "requested";
  review_days: number;
  first_day: string;
  system: ProjectionSystemInfo & { key: ProjectionSystem; fallback?: string };
  horizons: Record<MoveHorizon, { label: string; weeks: number[]; from: string | null }>;
  /** The horizon the drops, the fill and the margin are taken on. */
  lead: MoveHorizon;
  sides: { mine: TradeSide; theirs: TradeSide };
  players: TradePlayer[];
  margin: TradeMargin | null;
  /** The best free agent for a spot the trade frees on my side, valued beside the trade. */
  fill: (TradePlayerRef & { from: string; gain: Record<MoveHorizon, number>; ros?: PlayerRos | null }) | null;
}

/** A recorded week's result for one team (#97): categories won, lost and tied, or a points
 * league's points and the opponent's. */
export interface WeekResult {
  won?: number;
  lost?: number;
  tied?: number;
  points?: number;
  against?: number;
  outcome: "W" | "L" | "T";
}

/** A recorded week, as the season's history lists it. */
export interface RecordedWeek {
  week: number;
  start: string;
  end: string;
  recorded_at: string | null;
  /** When a later record of the week changed it (a stat correction). */
  revised_at: string | null;
  opponent: number | null;
  opponent_name: string | null;
  result: WeekResult | null;
  games: { played: number; scheduled: number } | null;
  /** My place and record in the standings as of the week's end. */
  rank: number | null;
  record: string | null;
  standings_through: string | null;
  players: number;
  /** What the record lacks: drafted players without a line, teams without a page. */
  missing: Record<string, number | string>;
}

export interface SeasonWeeks {
  league: string;
  my_team_id: number | null;
  weeks: RecordedWeek[];
}

/** How a move made compares with the solve logged before it (#125). */
export type MatchKind = "as_recommended" | "differently" | "not_recommended" | "no_entry";
/** A move's group on the scorecard (#126): projected by its own entry and realized, realized
 * only (no projection of its own, or a borrowed scorer), or neither. */
export type MoveGroup = "scored" | "realized_only" | "unscored";
export type UnscoredReason = "no_time" | "no_scorer" | "not_read" | "unmatched";

/** A move's projection as its entry logged it, in the scorer's units, on each horizon. */
export interface LoggedSpan {
  from: string;
  to: string;
  add_games: number;
  drop_games: number | null;
  value: number | null;
  /** The value by category (a points league's by scoring stat); entries logged before #129 have none. */
  cats?: Record<string, number> | null;
  /** The season's games past the schedule read, at the team's rate (#144): the season horizon only. */
  extrapolated_games?: { add: number; drop: number | null };
}

/** A move's realized span: its games from the move on, through the last day read. */
export interface RealizedSpan {
  from: string;
  to: string;
  through: string | null;
  complete: boolean;
  /** The days over but not read yet. */
  missing: string[];
  add_games: number | null;
  drop_games: number | null;
  add: number | null;
  drop: number | null;
  /** The games of a player not matched to the box scores. */
  gaps: number;
  value: number | null;
  /** The value by category (a points league's by scoring stat); null while a side is unmatched. */
  cats?: Record<string, number> | null;
}

export interface RealizedSide {
  yahoo: number;
  espn: string | null;
  by: "id" | "team" | "name" | null;
}

export interface Realized {
  valued: boolean;
  reason: UnscoredReason | null;
  add: RealizedSide | null;
  drop: RealizedSide | null;
  horizons: Partial<Record<JudgedHorizon, RealizedSpan>>;
  /** The entry whose scorer valued it; ``own`` false for a borrowed one. */
  scorer: { entry: string; own: boolean } | null;
  /** The days from the matched entry's first day to the move's. */
  lag_days: number | null;
}

export interface ScorecardMove {
  group: MoveGroup;
  day: string | null;
  at: string | null;
  add: number | null;
  drop: number | null;
  detail: string | null;
  bid: number | null;
  match: { kind: MatchKind; entry: string | null; move: { add: number; drop: number | null } | null; near: boolean };
  projected: {
    set: string;
    gain: Partial<Record<MoveHorizon, number | null>>;
    value: { add: number | null; drop: number | null; horizons: Partial<Record<JudgedHorizon, LoggedSpan>> };
    /** The set's odds of winning the matchup and its expected categories, before and after it (#129). */
    odds?: Record<"before" | "after", { matchup: number | null; expected: number | null } | null>;
    /** Whether the decision log flagged it as costing the season (#144); null before the flag. */
    season_costly?: boolean | null;
  } | null;
  realized: Realized | null;
  /** The horizon it is judged on: the one its set was recommended for (#143, the season #144). */
  judged?: JudgedHorizon;
  /** Projected positive on its judging horizon and below zero over the season (#144, #164);
   * null for a move with no flag logged. */
  season_costly?: boolean | null;
  /** The knobs in force at the entry it matched (#129). */
  knobs?: Partial<Record<KnobName, unknown>> | null;
  /** The queue entry that placed it, on the decision that placed it (#517); null for a move no
   * placed entry made (by hand, or before the queue). Reporting only: the floor reads ``match``. */
  placed?: PlacedMove | null;
}

/** A claim's kind (#515): a fill drops nobody, a swap drops a player. */
export type ClaimKind = "fill" | "swap";

export interface PlacedMove {
  /** The queue entry's id and the decision log entry that placed it. */
  entry: string;
  decision: string | null;
  set: string | null;
  basis: string | null;
  kind: ClaimKind;
  bid_placed: number | null;
  projected: ScorecardMove["projected"];
  judged: JudgedHorizon;
  realized: Realized | null;
  group: MoveGroup;
}

/** A placed claim that never landed (#517): lost to a rival, or never settled. */
export interface LostClaim {
  entry: string;
  date: string;
  at: string | null;
  add: number | null;
  drop: number | null;
  kind: ClaimKind;
  bid_placed: number | null;
  resolved: "lost" | "lapsed";
  /** The rival's winning bid where the stored reads show it; null when they do not. */
  winner: { amount: number; at: string; name?: string } | null;
  /** The winning bid at or above mine; false when below it (my claim failed otherwise); null
   * when no read shows the winner. */
  outbid?: boolean | null;
}

export interface LostCounts {
  lost: number;
  lapsed: number;
  /** Of the lost, how many show the winning bid, of those how many were outbid, the bids shown
   * summed, and mine on them. */
  shown: number;
  outbid?: number;
  winning: number;
  mine: number;
}

export type LostSummary = Record<ClaimKind, LostCounts>;

/** The placed moves of one kind on their own decisions (#517). */
export interface PlacedKind {
  made: number;
  projected: number;
  scored: number;
  bid: number;
  realized_value: Partial<Record<JudgedHorizon, number>>;
  compared: MovesCompared | null;
}

export type PlacedSummary = Record<ClaimKind, PlacedKind> & { not_placed: number };

/** A week's or a scoring's placed moves on the Progress view (#517). */
export interface PlacedRow {
  made: number;
  scored: number;
  bid: number;
  realized: number | null;
  compared: MovesCompared | null;
}

export type PlacedRows = Record<ClaimKind, PlacedRow> & { not_placed: number };

export interface ScorecardCat {
  cat: string;
  p_win: number | null;
  projected: { mine: number | null; theirs: number | null } | null;
  actual: { mine: number | null; theirs: number | null } | null;
  won: number | null;
}

/** A recorded week against the decision log's projection of it (#126). */
export interface ScorecardWeek {
  week: number;
  start: string;
  end: string;
  scoring: "categories" | "points" | null;
  projected: { entry: string; at: string; source: string | null; expected: number | null; matchup: number | null } | null;
  actual: { opponent: number; result: WeekResult; won: number; categories: number | null } | null;
  cats: ScorecardCat[];
  standing: { rank: number | null; record: string | null; teams: number } | null;
  moves: ScorecardMove[];
  /** The week's placed claims that never landed, and their counts (#517). */
  lost?: LostClaim[];
  lost_counts?: LostSummary;
}

export interface MovesCompared {
  moves: number;
  projected: number;
  realized: number;
  /** How many realized in the projected direction. */
  same_way: number;
  /** The realized sum over the projected; null when the projected is not positive. */
  share: number | null;
  /** How many were judged on each horizon: the one each move's set was recommended for (#143). */
  horizons?: Partial<Record<JudgedHorizon, number>>;
}

/** Moves counted against the season (#144), with how many of the scored realized below zero so far. */
export interface SeasonCount {
  moves: number;
  below_so_far: number;
  /** The moves the decision log flagged or cleared (``season_costly`` only). */
  checked?: number;
}

export interface MovesSummary {
  made: number;
  as_recommended: number;
  differently: number;
  not_recommended: number;
  no_entry: number;
  near: number;
  projected: number;
  projected_value: Partial<Record<JudgedHorizon, number>>;
  scored: number;
  realized_only: number;
  unscored: number;
  realized_value: Partial<Record<JudgedHorizon, number>>;
  complete: Partial<Record<JudgedHorizon, number>>;
  /** The scored moves whose judging horizon is over, each on it (#143); null for none. */
  compared: MovesCompared | null;
  /** The moves projected below zero over the season and the flagged season-costly (#144). */
  season_negative?: SeasonCount;
  season_costly?: SeasonCount;
  unscored_by: Partial<Record<UnscoredReason, number>>;
  gaps: number;
  /** The placed moves, fills and swaps apart, each on its own decision (#517). */
  placed?: PlacedSummary;
}

export interface ScorecardToDate {
  weeks: number;
  projected: number;
  record: string;
  expected_wins: number | null;
  wins: number;
  expected_categories: number | null;
  categories: number | null;
  standing: ScorecardWeek["standing"];
  moves: MovesSummary;
  /** The placed claims that never landed (#517). */
  lost?: LostSummary;
}

export interface CalibrationBucket {
  from: number;
  to: number;
  count: number;
  odds: number | null;
  won: number | null;
}

export interface ScorecardPayload {
  league: string;
  public: boolean;
  /** The system named in the query; null when each week is scored on its own in force (#152). */
  system: string | null;
  status: "recorded" | "not_recorded" | "no_team";
  week: number | null;
  card: ScorecardWeek | null;
  weeks: ScorecardWeek[];
  to_date?: ScorecardToDate;
  calibration?: { weeks: number; brier: number | null };
  /** The names of the players the moves name, by Yahoo id. */
  players?: Record<string, string>;
  /** The league's gates (#517 PR 3): what each blocked and let through. */
  gates?: { summary: Record<Gate, Record<GateSide, GateSideSum>>; delayed: Partial<Record<Gate, number>>; lapsed: number };
}

/** A gate of the moves queue (#517 PR 3): the noise floor, the day's cap, the add reserve, the
 * season guard, and a claim a rival got. */
export type Gate = "floor" | "cap" | "reserve" | "guard" | "lost";
export type GateSide = "blocked" | "through";

export interface GateSideSum {
  decisions: number;
  /** Of them, those whose judging horizon is over and valued, and their values summed. */
  valued: number;
  value: number;
  /** Of the blocked, the fills whose spot I later filled another way within their span. */
  filled_later?: number;
}

export interface GateMean {
  decisions: number;
  mean: number | null;
  low: number | null;
  high: number | null;
}

/** A gate pooled over the public leagues of one scoring: what it blocked against what it let
 * through, a decision's mean value with a bootstrap interval over league-weeks. */
export interface GatePooled {
  counted: Record<GateSide, number> & { filled_later?: number };
  blocked: GateMean;
  through: GateMean;
  difference: { mean: number | null; low: number | null; high: number | null; excludes_zero: boolean | null };
  clusters: number;
  level: number;
  too_few: boolean;
}

export interface GatesPayload {
  pooled: Partial<Record<Scoring, Partial<Record<Gate, GatePooled>>>>;
  leagues: Record<string, Record<Gate, Record<GateSide, GateSideSum>>>;
  delayed: Partial<Record<Gate, number>>;
  lapsed: number;
}

// ---------------------------------------------------------------- the Progress view (#129)
/** The knobs of docs/AUTOPILOT.md section 6, as the decision log records them. */
export type KnobName =
  | "system"
  | "blend"
  | "horizon_weight"
  | "protection_floor"
  | "plan_floor_cats"
  | "plan_floor_points"
  | "stash_threshold"
  | "faab_sizing"
  | "three_weight"
  | "daily_cap";
export type Scoring = "categories" | "points";

/** Wins and categories summed over some weeks: the wins and the matchup odds over the projected
 * weeks, every win, and the categories over the weeks with both. */
/** The player-games lost to the lineup over some weeks (#149): summed over the weeks that read
 * a day (null when none did), with the days read after they ended and the days. */
export interface LineupLost {
  lost: number | null;
  days_read: number;
  days: number;
  /** The player-games sat as recommended (#482), not in ``lost``. */
  sat?: number;
}

export interface ProgressRunning {
  weeks: number;
  expected: number;
  won: number;
  won_all: number;
  expected_categories: number | null;
  categories: number | null;
  lineup?: LineupLost;
}

/** A league's week on the Progress view, with its running sums to it. */
export interface ProgressWeek {
  week: number;
  start: string;
  end: string;
  scoring: Scoring | null;
  /** The odds of winning the matchup, on a week with a result. */
  expected: number | null;
  won: number | null;
  outcome: "W" | "L" | "T" | null;
  expected_categories: number | null;
  categories: number | null;
  brier: number | null;
  rank: number | null;
  teams: number | null;
  record: string | null;
  moves: {
    made: number;
    scored: number;
    realized_only: number;
    unscored: number;
    /** On the week, in the league's scorer's units. */
    projected: number | null;
    realized: number | null;
    compared: MovesCompared | null;
    paid: number;
    /** Fills and swaps apart on their own decisions, and the claims that never landed (#517). */
    placed?: PlacedRows;
    lost?: LostSummary;
  };
  /** The player-games lost to the lineup (#149): a player who played while benched with a slot
   * he fit open or idle, over the days whose lineup was read after the day; null when none was. */
  lineup_lost: number | null;
  /** The days read after they ended, and the week's days the record counted. */
  lineup_days_read?: number;
  lineup_days?: number;
  /** The player-games the recommended lineup sat on purpose (#482): sat, not lost. */
  lineup_sat?: number;
  cum: ProgressRunning & {
    moves: { made: number; realized_value: Partial<Record<MoveHorizon, number>>; compared: MovesCompared | null };
  };
}

/** A scoring's moves pooled: never summed with the other scoring's, whose units differ. */
export interface ScoringMoves {
  made: number;
  realized: number | null;
  compared: MovesCompared | null;
  /** Fills and swaps apart, and the claims that never landed (#517). */
  placed?: PlacedRows;
  lost?: LostSummary;
}

export interface PooledWeek extends ProgressRunning {
  week: number;
  leagues: number;
  brier: number | null;
  buckets: CalibrationBucket[];
  record: string;
  moves: Partial<Record<Scoring, ScoringMoves>>;
  cum: ProgressRunning & { moves: Partial<Record<Scoring, ScoringMoves>> };
}

export interface ProgressLeague {
  league: string;
  public: boolean;
  status: ScorecardPayload["status"];
  scoring: Scoring | null;
  weeks: ProgressWeek[];
  to_date?: ScorecardToDate;
}

export interface ProgressMove extends ScorecardMove {
  league: string;
  public: boolean;
  week: number;
  scoring: Scoring | null;
  names: { add: string | null; drop: string | null };
}

/** One half of a knob change over the weeks it is judged on. */
export interface AbHalf {
  leagues: string[];
  wins_above: number | null;
  moves_a_week: number | null;
  standing_climbed: number;
  brier: number | null;
  moves: Partial<Record<Scoring, { moves: number; projected: number; realized: number; share: number | null }>>;
}

export interface KnobChange {
  id: string;
  monday: string;
  knob: KnobName;
  from: unknown;
  to: unknown;
  /** The leagues that took it: the A half. */
  leagues: string[];
  source: "master" | "user" | null;
  reason: string | null;
  decided_at: string | null;
  verdict: "kept" | "reverted" | null;
  judged_on: string | null;
  rolled_out: string | null;
  /** A change of one scoring's knob (#152): its B half is that scoring's other leagues. */
  scoring?: "categories" | "points" | null;
  /** The B half the Monday step recorded (#152); null on a change that names none. */
  b_leagues?: string[] | null;
  week: number | null;
  ab: {
    window: [number, number] | null;
    a: AbHalf;
    b: AbHalf;
    /** Each week's wins above expected a league, both halves, from two weeks before it. */
    series: { week: number; a: number | null; b: number | null }[];
  } | null;
}

export interface ProgressNote {
  monday: string;
  posted: string | null;
  working: string | null;
  not_working: string | null;
  decision: string | null;
  /** The gates section (#517 PR 3); null in a note without it. */
  gates?: string | null;
  actions: string[];
  week: number | null;
  /** The week the note looks back on. */
  scored_week: number | null;
}

export interface ProgressSentence {
  topic: "wins" | "league" | "moves" | "odds" | "knobs";
  /** "pooled" or a league's id. */
  scope: string;
  tone: "good" | "bad" | "neutral";
  text: string;
}

export interface ProgressPayload {
  /** The system named in the query; null when each week is scored on its own in force (#152). */
  system: string | null;
  today: string;
  week: number | null;
  last_recorded: number | null;
  weeks: { week: number; start: string; end: string }[];
  leagues: ProgressLeague[];
  pooled: { weeks: PooledWeek[]; to_date: PooledWeek["cum"] | null; calibration: { weeks: number; brier: number | null; buckets: CalibrationBucket[] } };
  moves: ProgressMove[];
  knobs: {
    in_force: Partial<Record<KnobName, unknown>>;
    leagues: Record<string, Partial<Record<KnobName, unknown>>>;
    frozen: Record<string, KnobName[]>;
    changes: KnobChange[];
  };
  notes: ProgressNote[];
  action_items: { monday: string; items: string[] } | null;
  /** The gates' shadow ledger (#517 PR 3), reporting only. */
  gates?: GatesPayload;
  sentences: ProgressSentence[];
  sources: {
    leagues: number;
    recorded: number;
    public: number;
    moves: Record<"made" | "as_recommended" | "differently" | "not_recommended" | "no_entry" | "near", number>;
    knob_file: boolean;
    notes: number;
  };
  problems: string[];
  skipped: { league: string; reason: string }[];
}

/** One pending trade offer of mine (#535), as my team page lists it: to me or from me, the other
 * team when its name read, and when it was seen. */
export interface TradeOffer {
  trid: number;
  direction: "to_me" | "from_me" | null;
  team_id: number | null;
  first_seen: string;
  last_seen: string;
  /** The offer's own page, last read. */
  page_read_at?: string | null;
  /** The players I would give and get, by Yahoo id; absent until that page was read for certain. */
  give?: number[];
  get?: number[];
  /** Offers to me only (#536); absent until a pass judged it. */
  verdict?: TradeVerdict;
  /** The last verdict, when its inputs changed since: to show, never to act on (#443). */
  last_verdict?: TradeVerdict;
  /** The last verdict that said something else. */
  was?: Pick<TradeVerdict, "verdict">;
}
/** A deal as the verdict weighs it (#536): changes in expected categories over the three weeks,
 * each side's standard error, and my rest of season in the scorer's value units. */
export interface WeighedDeal {
  give: number[];
  get: number[];
  three: number;
  three_error: number;
  season: number;
  season_up: boolean;
  their_three: number;
  their_three_error: number;
  my_drops: number[];
  /** The day the deal counts from; absent in a verdict from before it was kept. */
  effective?: string;
}
/** The verdict on an offer to me; ``verdict`` null with the ``reason`` when it is not judged. */
export interface TradeVerdict {
  verdict: "accept" | "counter" | "reject" | null;
  reason: string;
  at: string;
  offer?: WeighedDeal;
  counter?: WeighedDeal | null;
}
/** An offer that left my team page: when, and how as far as Yahoo says. */
export interface TradeOfferLeft extends TradeOffer {
  left_at: string;
  state: string;
}
export interface SeasonTrades {
  read_at: string | null;
  /** Why nothing was read: a points league, or no read yet. */
  reason: string | null;
  offers: TradeOffer[];
  left: TradeOfferLeft[];
  /** The names of the players in the offers, by Yahoo id. */
  players?: Record<string, string>;
}

/** The season view: the summary plus the week, standings, rosters, matchup and the pool. */
export interface SeasonView extends SeasonSummary {
  settings: {
    cats: Cat[];
    points: Record<string, number> | null;
    max_weekly_adds: number | null;
    waiver_rule: string | null;
    uses_faab: boolean | null;
    end_date: string | null;
  };
  today: string;
  current_week: SeasonWeek | null;
  weeks_ahead: SeasonWeek[];
  calendar_estimated: boolean | null;
  teams: SeasonTeam[];
  roster: RosterRow[];
  rosters: Record<string, RosterRow[]>;
  matchups: SeasonMatchup[];
  matchup: SeasonMatchup | null;
  available: AvailableRow[];
  transactions: SeasonTransaction[];
  /** My pending trade offers (#535); absent from a server before them. */
  trades?: SeasonTrades;
  fetched: Record<string, { at: string; source: "public" | "extension" }>;
  schedule: { days: number; first: string | null; last: string | null };
  week_projection: WeekProjection;
  /** The breakout flag (#95) of every available player a signal speaks for, by Yahoo id. */
  flags?: Record<string, PlayerFlag>;
  flag_inputs?: FlagInputs;
  /** The flag's own thresholds, for the explainer (#113). */
  flag_config?: FlagConfig;
}

// ---------------------------------------------------------------- breakout flag (#95)
export type FlagLevel = "watch" | "add" | "must-add";
export type FlagSignalKey = "surge" | "minutes" | "value" | "opportunity";
export interface FlagSignal {
  /** 0 to 1. */
  score: number;
  /** The evidence with every number; null when the signal says nothing. */
  reason: string | null;
  facts: Record<string, unknown>;
}
export interface PlayerFlag {
  /** From the sum of the four scores; null under watch. */
  level: FlagLevel | null;
  score: number;
  signals: Record<FlagSignalKey, FlagSignal>;
}
export interface FlagInputs {
  buzz?: { today: string | null; rows: number; earlier_days: number; same_hour?: number };
  injuries?: { read_at: string | null; players: number };
  /** The rest-of-season export the minutes, value and opportunity read. */
  projection?: string | null;
  past_days?: Record<string, { file: string; as_of: string; stale?: boolean } | null>;
  /** The signals today's inputs cannot score for anyone, each with why. */
  silent?: Partial<Record<FlagSignalKey, string>>;
  /** The flags could not be made. */
  error?: string;
}
/** ``season/flags.py``'s constants, as the season view sends them. */
export interface FlagConfig {
  /** Highest first. */
  levels: { level: FlagLevel; floor: number }[];
  /** The most the four scores add up to. */
  max: number;
  opportunity_needs_another: boolean;
  past_days_max_days: number;
  signals: {
    surge: { name: string; jump_full: number; jump_floor: number; history_days: number; adds_full: number; adds_floor: number; buzz_rows: number; buzz_last: number };
    minutes: { name: string; minutes_full: number; usage_full: number; usage_weight: number; min_games: Record<string, number> };
    value: { name: string; rank: number; pct: number; rank_scale: number };
    opportunity: { name: string; out_days: number; full: number; unknown_mpg: number };
  };
}

/** The strategy run's query: the system, the locks, the program alone and the pool. */
export function strategyQuery(system: ProjectionSystem, o: StrategyOptions): string {
  const q = new URLSearchParams({ system });
  for (const id of o.lock ?? []) q.append("lock", String(id));
  if (o.program_only) q.set("program_only", "true");
  if (o.pool) q.set("pool", String(o.pool));
  return q.toString();
}

// ---------------------------------------------------------------- the freshness light (#153)
/** Red: failed, or missing once the routine's run is due; amber: stale or not due yet. */
export type StatusState = "green" | "amber" | "red";

/** One row of the light's sheet: what it is, its time, its state (none: on request) and why. */
export interface StatusRow {
  kind: string;
  state: StatusState | null;
  reason: string;
}

export interface RoutineRow extends StatusRow {
  started_at: string | null;
  finished_at: string | null;
  steps: Record<string, { status: "ok" | "failed" | "skipped" | null; detail: string | null }>;
}

export interface ExportRow extends StatusRow {
  label: string;
  file: string | null;
  as_of: string | null;
}

/** A public league's last refresh, or one of the private league's pages. */
export interface YahooRow extends StatusRow {
  read_at: string | null;
  /** The last refresh job: the service's own, or after a restart the last its log has (logged). */
  status?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
  step?: string | null;
  done?: number | null;
  total?: number | null;
  error?: string | null;
  warnings?: Record<string, string>;
  logged?: boolean;
  snapshot_at?: string | null;
}

export interface BuiltRow extends StatusRow {
  built_at: string | null;
  system?: string | null;
  projection_file?: string | null;
  inputs?: Record<string, string | null>;
}

export interface StatusSection<R extends StatusRow> {
  state: StatusState;
  rows: R[];
}

/** A league; one whose settings do not read carries only its error. */
export interface StatusLeague {
  league: string;
  name?: string | null;
  public?: boolean;
  state: StatusState;
  error?: string;
  yahoo?: StatusSection<YahooRow>;
  recommendations?: StatusSection<BuiltRow> & { inputs: Record<string, string | null> };
}

export interface StatusPayload {
  generated_at: string;
  today: string;
  due_at: string;
  state: StatusState;
  routine: RoutineRow;
  exports: StatusSection<ExportRow>;
  leagues: StatusLeague[];
}

/** A request of the private league's approvals (#565): ``open`` until the user answers or the
 * player's game begins; ``approved`` until a run has made it. */
export type ApprovalState = "open" | "approved" | "skipped" | "expired" | "changed" | "done" | "failed";
export interface ApprovalRequest {
  id: string;
  state: ApprovalState;
  player: string;
  slot: string;
  ends_at: string;
  answered_at: string | null;
  /** The drop approved, null before the answer. */
  drop: string | null;
  /** Why the player is not back although the drop is made. */
  partial: string | null;
  reason: string | null;
  /** The Skip's one-time code, and each choice's: on an open request only. */
  skip: string | null;
  options: { drop: string; start: string; code: string }[];
}
export interface ApprovalsPayload {
  on: boolean;
  stop: boolean;
  requests: ApprovalRequest[];
}

export const api = {
  approvals: () => request<ApprovalsPayload>("/autopilot/private/approvals", { cache: "no-store" }),
  approvalAnswer: (id: string, body: { answer: "approve" | "skip"; code: string }) =>
    request<ApprovalsPayload>(`/autopilot/private/approvals/${encodeURIComponent(id)}/answer`, { method: "POST", body: JSON.stringify(body) }),
  /** Every league folder's season (#92), for the landing page. */
  seasons: () => request<SeasonSummary[]>("/seasons"),
  season: (league: string) => request<SeasonView>(`/seasons/${encodeURIComponent(league)}`),
  /** Every available player's best move on both horizons and the recommended sets (#94): a
   * page's look, answered at once and never logged (#240), or ``solving`` with none of today
   * kept (#306). */
  moves: (league: string, system: ProjectionSystem) =>
    request<MovesAnswer>(`/seasons/${encodeURIComponent(league)}/moves?system=${system}&source=page`),
  /** My matchup this week as a scoreboard, and what each player adds to it (#116). */
  matchup: (league: string, system: ProjectionSystem) =>
    request<MatchupPayload>(`/seasons/${encodeURIComponent(league)}/matchup?system=${system}`),
  /** A week's lineups, recommended against Yahoo's as read, and the held slots (#107). */
  lineup: (league: string, system: ProjectionSystem, week?: number) =>
    request<LineupPayload>(`/seasons/${encodeURIComponent(league)}/lineup?system=${system}${week == null ? "" : `&week=${week}`}`),
  /** This week's lineup before and after the solve's sets, or one move (#550); reads only. */
  lineupMoves: (league: string, system: ProjectionSystem, move?: Pick<MoveRef, "add" | "drop">) =>
    request<LineupMovesAnswer>(
      `/seasons/${encodeURIComponent(league)}/lineup/moves?system=${system}${move ? `&add=${move.add}${move.drop == null ? "" : `&drop=${move.drop}`}` : ""}`,
    ),
  /** The lineup executor's mode, STOP, whether live may be switched on, and its runs (#170). */
  autopilot: (league: string) => request<AutopilotView>(`/seasons/${encodeURIComponent(league)}/autopilot`),
  /** The user's own click: the lineup executor's mode; live is refused until the dry run passes. */
  setLineupMode: (league: string, mode: LineupMode) =>
    request<AutopilotView>(`/leagues/${encodeURIComponent(league)}/lineups`, { method: "PUT", body: JSON.stringify({ mode }) }),
  /** The user's picks (#434); reads only. */
  playerPicks: () => request<PicksPayload>("/autopilot/picks"),
  /** The user's own click: set one pick (#434), by Yahoo player id or by name. */
  setPlayerPick: (body: PickBody) => request<PicksPayload>("/autopilot/picks", { method: "PUT", body: JSON.stringify(body) }),
  /** The user's own click: remove a pick (#434). */
  removePlayerPick: (player: number) => request<PicksPayload>(`/autopilot/picks/${player}`, { method: "DELETE" }),
  /** A day's queue of the moves executor (#171), today's by default; reads only. */
  queue: (date?: string) => request<QueuePayload>(`/autopilot/queue${date ? `?date=${date}` : ""}`),
  /** The routines' run logs of ``days`` days up to ``date`` (#458), as written; reads only. */
  routineRuns: (date?: string, days = 1) =>
    request<RoutineRunsPayload>(`/routine/runs?days=${days}${date ? `&date=${date}` : ""}`),
  /** The routines' live progress files (#458), stale after an hour; reads only. */
  routineLive: () => request<RoutineLivePayload>("/routine/live"),
  history: () => request<HistoryPayload>("/history"),
  /** The user's veto: strike a queue entry, or its bid alone, or undo either. */
  strike: (id: string, body: { bid_only?: boolean; undo?: boolean }) =>
    request<QueuePayload>(`/autopilot/queue/${encodeURIComponent(id)}/strike`, { method: "POST", body: JSON.stringify(body) }),
  /** The user's own click: the day's execute time on the Central clock (HH:MM). */
  setExecuteTime: (execute_time: string) =>
    request<QueuePayload>("/autopilot/queue/settings", { method: "PUT", body: JSON.stringify({ execute_time }) }),
  /** Sunday's own execute time (#209); null clears it, and Sunday keeps the day's. */
  setSundayExecuteTime: (sunday_execute_time: string | null) =>
    request<QueuePayload>("/autopilot/queue/settings", { method: "PUT", body: JSON.stringify({ sunday_execute_time }) }),
  /** The league's Queue card: the moves executor's mode, its passes and today's entries (#171). */
  movesView: (league: string) => request<MovesView>(`/seasons/${encodeURIComponent(league)}/autopilot/moves`),
  /** The user's own click: the moves executor's mode and cap (null: the knob's); live waits. */
  setMovesMode: (league: string, mode: LineupMode, cap: number | null) =>
    request<MovesView>(`/leagues/${encodeURIComponent(league)}/moves`, { method: "PUT", body: JSON.stringify({ mode, cap }) }),
  /** The user's own click (#205): the moves executor's mode in every public league, each keeping
   * its cap; a league whose live guard refuses keeps its mode. */
  setAllMovesModes: (mode: LineupMode) => request<AllModesAnswer>("/autopilot/moves/mode", { method: "PUT", body: JSON.stringify({ mode }) }),
  /** Every week left of my season as win odds, each with its scoreboard and my players (#116). */
  outlook: (league: string, system: ProjectionSystem) =>
    request<OutlookPayload>(`/seasons/${encodeURIComponent(league)}/outlook?system=${system}`),
  /** The best recommended move when today's moves are solved (#108); never solves them. */
  best: (league: string, system: ProjectionSystem) =>
    request<BestMove>(`/seasons/${encodeURIComponent(league)}/best?system=${system}`),
  /** Solve today's moves and give the best recommended move. */
  solveBest: (league: string, system: ProjectionSystem) =>
    request<BestMove>(`/seasons/${encodeURIComponent(league)}/best?system=${system}`, { method: "POST" }),
  /** The move drawer: adding ``player`` for ``drop`` (null: an open spot). */
  move: (league: string, player: number, drop: number | null, system: ProjectionSystem) =>
    request<MoveDetail>(
      `/seasons/${encodeURIComponent(league)}/moves/${player}?system=${system}${drop == null ? "" : `&drop=${drop}`}`,
    ),
  /** Today's strategy run (#110), as far as it got; never solves. */
  strategy: (league: string, system: ProjectionSystem) =>
    request<StrategyPayload>(`/seasons/${encodeURIComponent(league)}/strategy?system=${system}`),
  /** Start the strategy run (or find the one with these settings). */
  solveStrategy: (league: string, system: ProjectionSystem, o: StrategyOptions = {}) =>
    request<StrategyPayload>(`/seasons/${encodeURIComponent(league)}/strategy?${strategyQuery(system, o)}`, { method: "POST" }),
  /** Both sides of a proposed trade before and after (#96); nothing is sent to Yahoo. */
  trade: (league: string, body: TradeBody) =>
    request<TradePayload>(`/seasons/${encodeURIComponent(league)}/trade`, { method: "POST", body: JSON.stringify(body) }),
  /** The weeks the weekly recorder has kept (#97), my result in each. */
  weeks: (league: string) => request<SeasonWeeks>(`/seasons/${encodeURIComponent(league)}/weeks`),
  /** The recorded weeks against the decision log, the season to date and my moves realized (#126). */
  scorecard: (league: string) => request<ScorecardPayload>(`/seasons/${encodeURIComponent(league)}/scorecard`),
  /** Every league's season against its expectation, the knob changes and the Monday notes (#129). */
  progress: () => request<ProgressPayload>("/progress"),
  /** Whether the daily updates landed (#153): the run, the exports, each league's reads and solves. */
  status: () => request<StatusPayload>("/seasons/status"),
  /** Read the league's public sources again, in the background; 409 for a private league. */
  refreshSeason: (league: string) =>
    request<{ refresh: SeasonRefresh; season: SeasonSummary }>(`/seasons/${encodeURIComponent(league)}/refresh`, { method: "POST" }),
  leagues: () => request<LeagueSummary[]>("/leagues"),
  /** The user's own click: arm (or disarm) a league's draft before it starts. */
  armLeague: (league: string, armed: boolean) =>
    request<LeagueSummary>(`/leagues/${encodeURIComponent(league)}/arm`, { method: "PUT", body: JSON.stringify({ armed }) }),
  projections: () => request<FileEntry[]>("/projections"),
  files: (kind: "survival" | "league" | "curve" | "adp" | "keepers") => request<FileEntry[]>(`/files?kind=${kind}`),
  /** A keepers CSV in data/, its rows as written with their line labels. */
  keepersFile: (file: string) =>
    request<{ file: string; rows: (KeeperIn & { label: string })[] }>(`/keepers-file?file=${encodeURIComponent(file)}`),
  /** A projection file's players by name, for the keeper typeahead before a session exists. */
  projectionPlayers: (file: string) => request<ProjectedPlayer[]>(`/projections/players?file=${encodeURIComponent(file)}`),
  sessions: () => request<SessionSummary[]>("/sessions"),
  session: (id: string) => request<SessionSummary>(`/sessions/${id}`),
  createSession: (body: SessionCreateBody) => request<SessionSummary>("/sessions", { method: "POST", body: JSON.stringify(body) }),
  board: (id: string, limit = 300) => request<BoardResponse>(`/sessions/${id}/board?limit=${limit}`),
  picks: (id: string) => request<PickRow[]>(`/sessions/${id}/picks`),
  addPick: (id: string, body: { team: string; player_id: string }) =>
    request<PickRow>(`/sessions/${id}/picks`, { method: "POST", body: JSON.stringify(body) }),
  /** Takes back the last real pick and the keeper picks logged behind it. */
  undoPick: (id: string) => request<PickRow & { keepers_undone: PickRow[] }>(`/sessions/${id}/picks/last`, { method: "DELETE" }),
  /** Replace the keeper table: any slot the draft has not reached (409 for one in the log). */
  setKeepers: (id: string, keepers: KeeperIn[]) =>
    request<{ keepers: KeeperRow[]; version: number }>(`/sessions/${id}/keepers`, { method: "PATCH", body: JSON.stringify({ keepers }) }),
  /** Games haircuts mid-draft: each row sets or clears its player's (`replace`: the whole
   * table). Totals are scaled, z recomputed and the plan solves again; the picks stay. */
  setAdjustments: (id: string, adjustments: AdjustmentIn[], replace = false) =>
    request<{ adjustments: AdjustmentRow[]; changed: string[]; version: number }>(`/sessions/${id}/adjustments`, {
      method: "PATCH",
      body: JSON.stringify({ adjustments, replace }),
    }),
  autopick: (id: string, body: AutoPickParams) =>
    request<{ added: PickRow[]; version: number }>(`/sessions/${id}/autopick`, { method: "POST", body: JSON.stringify(body) }),
  /** Candidates priced exactly, for every solve that starts from now on (a running one keeps
   * its own). */
  setSolveParams: (id: string, patch: { n?: number; turn_n?: number | null }) =>
    request<{ solve_params: SessionSolveParams; version: number }>(`/sessions/${id}/solve-params`, { method: "PATCH", body: JSON.stringify(patch) }),
  /** Queue a background solve; the result arrives as a `recommendation` event. */
  solve: (id: string, params: SolveParams) =>
    request<{ queued: boolean; version: number; solver: SolverStatus }>(`/sessions/${id}/solve`, { method: "POST", body: JSON.stringify(params) }),
  recommendation: (id: string) => request<RecommendationResponse>(`/sessions/${id}/recommendation`),
  teams: (id: string) => request<TeamsResponse>(`/sessions/${id}/teams`),
  score: (id: string) => request<Score>(`/sessions/${id}/score`),
  eventsUrl: (id: string) => `${BASE}/sessions/${id}/events`,
  yahooStatus: (id: string) => request<{ attached: boolean; running?: boolean; league?: string; polls?: number; last_error?: string | null }>(`/sessions/${id}/yahoo`),
  // YAHOO SYNC: the draft room open in the user's Chrome, read by the extension.
  room: (id: string) => request<RoomStatus>(`/sessions/${id}/yahoo/room`),
  attachRoom: (id: string, body: RoomAttachBody) =>
    request<RoomSummary>(`/sessions/${id}/yahoo/room`, { method: "POST", body: JSON.stringify(body) }),
  /** A field left out keeps the room's setting. */
  setRoomMode: (draftId: string, body: { mode?: RoomMode; act_at_s?: number | null }) =>
    request<RoomSummary>(`/rooms/${draftId}`, { method: "PATCH", body: JSON.stringify(body) }),
  detachRoom: (draftId: string) => request<{ attached: false; draft_id: string }>(`/rooms/${draftId}`, { method: "DELETE" }),
  pinAlias: (draftId: string, body: { yahoo_player_id: string; player_id: string }) =>
    request<{ yahoo_player_id: string; player_id: string; repaired: number[] }>(`/rooms/${draftId}/aliases`, { method: "POST", body: JSON.stringify(body) }),
  fidelity: (draftId: string) => request<Fidelity>(`/rooms/${draftId}/fidelity`),
  seenRooms: () => request<SeenRoom[]>("/rooms/seen"),
  /** Every attached room, live or finished: the landing page's live-draft panel (#74). */
  rooms: () => request<RoomSummary[]>("/rooms"),
  roomPlan: (draftId: string) => request<RoomPlan>(`/rooms/${draftId}/plan`),
  /** "Draft in Yahoo": the draft tab clicks this player for my pick on the clock. */
  requestPick: (draftId: string, body: { overall: number; board: number; yahoo_player_id: string }) =>
    request<{ request: DraftRequest }>(`/rooms/${draftId}/request`, { method: "POST", body: JSON.stringify(body) }),
};

export type Standin =
  | { overall: number; yid: string; name: string; as: string; gap?: false }
  | { overall: number; yid: null; name: null; as: string; gap: true };

/** A pick the room never sent: whose it was (the team and round are known, the player is not)
 * and the stand-in holding it. */
export interface GapPick {
  overall: number;
  position: number;
  round: number;
  standin: string;
}

/** The room's gaps still held by a stand-in. */
export function gapPicks(room: RoomStatus | undefined, session: OwnerMap): GapPick[] {
  if (!room?.attached) return [];
  return room.standins
    .filter((x) => x.gap)
    .map((x) => ({ overall: x.overall, ...ownerOf(session, x.overall), standin: x.as }));
}

/** The room's stand-ins for Yahoo players the projections do not match (pinning repairs them). */
export function unmatchedStandins(room: RoomSummary): Extract<Standin, { gap?: false }>[] {
  return room.standins.filter((x): x is Extract<Standin, { gap?: false }> => !x.gap);
}

/** The marker's text for a gap. */
export function gapText(session: SessionSummary, g: GapPick): string {
  const whose = g.position === session.my_position ? "my" : teamLabel(session, g.position);
  return `unknown keeper at pick ${g.overall}, ${whose} round ${g.round}: add him to the table`;
}

export function teamLabel(session: SessionSummary, position: number): string {
  return position === session.my_position ? session.my_team : `Team ${position}`;
}

/** The overall pick of a team's round in the snake. */
export function snakeOverall(numTeams: number, position: number, round: number): number {
  return (round - 1) * numTeams + (round % 2 === 1 ? position : numTeams + 1 - position);
}

export function pickOwner(numTeams: number, overall: number): { round: number; position: number } {
  const round = Math.floor((overall - 1) / numTeams);
  const idx = (overall - 1) % numTeams;
  const position = round % 2 === 0 ? idx + 1 : numTeams - idx;
  return { round: round + 1, position };
}

/** What the owner helpers need of a session: the team count and the owner map, if any. */
export type OwnerMap = Pick<SessionSummary, "num_teams" | "pick_owners">;

/** The round and the draft position that owns `overall`: the owner map's (traded picks), else
 * the snake's. */
export function ownerOf(session: OwnerMap, overall: number): { round: number; position: number } {
  const owners = session.pick_owners;
  const round = Math.floor((overall - 1) / session.num_teams) + 1;
  if (owners && overall >= 1 && overall <= owners.length) return { round, position: owners[overall - 1] };
  return pickOwner(session.num_teams, overall);
}

/** The first pick a team holds in a round: by the owner map (null when it holds none there),
 * else the snake's. */
export function positionPick(owners: number[] | null | undefined, numTeams: number, position: number, round: number): number | null {
  if (!owners) return snakeOverall(numTeams, position, round);
  for (let k = (round - 1) * numTeams + 1; k <= round * numTeams && k <= owners.length; k++) if (owners[k - 1] === position) return k;
  return null;
}
