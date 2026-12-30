// The explainer's data shapes (#283): a track is a list of steps, a step is a title, its bullets
// and a figure. Types only, so the track modules and the text-rule test run under Node.

/** One key idea, with its sub-ideas; two levels, never more (the user's rule, #282). A term in
 * the text is written `[id]` or `[id|the words shown]` and renders as a `dfn` that opens the
 * glossary on `id`. */
export interface Bullet {
  text: string;
  sub?: string[];
  /** The formula this idea rests on (#282): the bullet says it in words, and a Formula chip
   * opens the formal definition, every variable and a worked sample. */
  formula?: FormulaId;
}

/** The figure beside a step's bullets, by name; the screen maps each name to its component. */
export type FigureId =
  | "draft-intro"
  | "export-row"
  | "pool-passes"
  | "survival"
  | "objective"
  | "plan"
  | "price"
  | "solve-ahead"
  | "keeper-snake"
  | "yahoo-room"
  | "moves-intro"
  | "weekly-odds"
  | "horizons"
  | "keep-rule"
  | "queue-choice"
  | "fills-first"
  | "bids-claims"
  | "trade-verdict"
  | "day-line"
  | "signin-check"
  | "daily-flow"
  | "host-watchdog"
  | "warnings"
  | "entry-day"
  | "executor-modes"
  | "late-pass"
  | "pre-tip"
  | "evening-build"
  | "evening-pass";

export interface Step {
  /** The hash's name for the step (`#draft/projections`). */
  id: string;
  title: string;
  /** The words after the step count in the kicker ("step 1 of 9 · projections"). */
  kicker: string;
  /** The track's overview (#282): its first step only, unnumbered, the rail's "Overview" row;
   * the steps after it keep their numbers from one. */
  intro?: boolean;
  bullets: Bullet[];
  figure: FigureId;
  /** The figure takes the card's full width (the day line). */
  wide?: boolean;
  /** Where the rules shown come from: files in the repo, in the reader's words. */
  source: string[];
  /** The worked example the card's Example button opens. */
  example?: Example;
}

/** A small table in an example: the column heads, the rows as shown, the number columns. */
export interface ExampleTable {
  head: string[];
  rows: string[][];
  /** The columns set right-aligned (the numbers), by index. */
  num?: number[];
}

/** A step's worked example (#282): fictional players (Player A, Player B, ...) and made-up
 * numbers, never a real name, league or projection. Bullets like a card's: key ideas with their
 * sub-ideas, under the same text rule. */
export interface Example {
  /** The drawer's heading. */
  title: string;
  /** What the example sets up. */
  lead: Bullet[];
  table?: ExampleTable;
  /** What to read from it. */
  read?: Bullet[];
}

export type TrackId = "draft" | "moves" | "daily";

export interface Track {
  id: TrackId;
  /** The track control's label. */
  title: string;
  /** The track control's label on a phone. */
  short: string;
  /** The short muted sentence at the top of the step rail. */
  lede: string;
  /** The rail's short label per step, in step order: the whole planned track, so a row past
   * the written steps shows as still to come. */
  labels: string[];
  /** A bracket beside the rail, from one row back to an earlier one (0-based), with its short
   * caption: the draft's re-solve after every pick. */
  loop?: { from: number; to: number; label: string };
  /** Each step's hour of the day (#286), one per label, shown as the row's time; null for a row
   * without one (the day's overview). */
  hours?: (number | null)[];
  steps: Step[];
}

/** A glossary entry: one line each. */
export interface Term {
  id: string;
  term: string;
  def: string;
}

/** Display math as a tree (#282), drawn with HTML and CSS: a string is upright text (a number,
 * an operator, Φ, max); `v` an italic variable; the rest stack or stretch. */
export type MathNode =
  | string
  | MathNode[]
  | { v: string }
  | { frac: [MathNode, MathNode] }
  | { sub: [MathNode, MathNode] }
  | { sup: [MathNode, MathNode] }
  | { sqrt: MathNode }
  | { paren: MathNode }
  | { big: string; under?: MathNode }
  | { cases: [MathNode, MathNode][] };

export type FormulaId =
  | "zscore"
  | "impact"
  | "pool-spread"
  | "impact-spread"
  | "league-blend"
  | "adp-survival"
  | "ecw"
  | "piecewise-phi"
  | "plan-value"
  | "price"
  | "snake"
  | "category-odds"
  | "bid"
  | "claim-odds"
  | "trade-error"
  | "minutes-lift"
  | "executes-at";

/** How a sample's number is printed: decimals, a time of day from minutes, or dollars. */
export type Shown = { dp: number } | "hhmm" | "usd";

/** One line of a worked sample: what it works out, the expression with the sample's numbers,
 * and the result shown. The result is typed; the test recomputes it from the inputs. */
export interface SampleStep {
  say: string;
  math: MathNode;
  value: number;
  shown: Shown;
}

/** A formula's popout (#282): in words, formally, every variable, and a sample worked step by
 * step from typed inputs. */
export interface Formula {
  id: FormulaId;
  name: string;
  /** What it does, in words: one line. */
  what: string;
  /** The formal definition, one display line each. */
  lines: MathNode[];
  vars: { sym: MathNode; meaning: string }[];
  /** The sample's inputs as shown. */
  given: { sym: MathNode; value: string; say: string }[];
  steps: SampleStep[];
  /** Every step's result recomputed from the sample's inputs, in step order. */
  check: () => number[];
  /** Where the rule lives, in the reader's words. */
  source: string;
}
