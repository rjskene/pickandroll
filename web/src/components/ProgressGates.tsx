import type { GatesPayload, Scoring } from "../api";
import {
  GATE_LIMITS,
  GATE_WORDS,
  GATES,
  gateLeagueLine,
  gateSides,
  gateVerdict,
  POOLED,
} from "../progress";
import { unitsLabel } from "../season";

const SCORINGS: Scoring[] = ["categories", "points"];

/** The gates' shadow ledger (#517 PR 3), reporting only: for the public leagues pooled, what each
 * gate of the moves queue blocked, valued as if made, against what it let through, a decision's
 * mean realized value on its judging horizon with a bootstrap interval over league-weeks; for one
 * league, its counts and sums. */
export default function ProgressGates({
  gates,
  scope,
  scoring,
}: {
  gates: GatesPayload | undefined;
  scope: string;
  scoring?: Scoring | null;
}) {
  if (!gates) return null;
  const title =
    "reporting only: each gate's blocked moves valued as if made (a waiver claim on its clear day, a free agent on its day), on the solve that recommended them, against the moves it let through; nothing here changes a knob";
  if (scope !== POOLED) {
    const s = gates.leagues[scope];
    const lines = s
      ? GATES.map((g) =>
          gateLeagueLine(g, s[g], (v) =>
            unitsLabel(v, scoring ?? "categories"),
          ),
        ).filter(Boolean)
      : [];
    if (!lines.length) return null;
    return (
      <div className="pg-gates" title={title}>
        <span className="k">The gates</span>
        <ul className="sc-lost">
          {lines.map((l) => (
            <li key={l} className="small">
              {l}
            </li>
          ))}
        </ul>
      </div>
    );
  }
  const scorings = SCORINGS.filter((s) => gates.pooled[s]);
  if (!scorings.length) return null;
  const range = (lo: number | null, hi: number | null, s: Scoring) =>
    lo == null || hi == null
      ? ""
      : ` (${unitsLabel(lo, s)} to ${unitsLabel(hi, s)})`;
  const delayed = GATES.filter((g) => gates.delayed[g]).map(
    (g) => `${g} ${gates.delayed[g]}`,
  );
  return (
    <div className="pg-gates" title={title}>
      <span className="k">The gates, the public leagues pooled</span>
      {scorings.map((s) => (
        <div key={s} className="pg-gates-scroll">
          <table className="season-table">
            <thead>
              <tr>
                <th>Gate ({s})</th>
                <th
                  className="num"
                  title="a decision's mean realized value on its judging horizon, with its interval"
                >
                  Blocked
                </th>
                <th className="num">Let through</th>
                <th
                  className="num"
                  title="blocked less let through, with the bootstrap's interval over league-weeks, and the verdict"
                >
                  Difference
                </th>
              </tr>
            </thead>
            <tbody>
              {GATES.map((gate) => {
                const g = gates.pooled[s]?.[gate];
                if (!g) return null;
                const [a, b] = gateSides(gate);
                return (
                  <tr key={gate}>
                    <td>{GATE_WORDS[gate]}</td>
                    <td
                      className="num"
                      title={`${g.blocked.decisions} ${a} judged of ${g.counted.blocked}`}
                    >
                      {g.blocked.mean == null
                        ? "—"
                        : unitsLabel(g.blocked.mean, s)}
                      <div className="dim small">
                        n={g.blocked.decisions}
                        {range(g.blocked.low, g.blocked.high, s)}
                      </div>
                      {g.counted.filled_later ? (
                        <div
                          className="dim small"
                          title="blocked fills whose spot I later filled another way within their span: the shadow holds the spot all along, so discount these"
                        >
                          {g.counted.filled_later} of {g.counted.blocked} {a}:
                          fills filled later
                        </div>
                      ) : null}
                    </td>
                    <td
                      className="num"
                      title={`${g.through.decisions} ${b} judged of ${g.counted.through}`}
                    >
                      {g.through.mean == null
                        ? "—"
                        : unitsLabel(g.through.mean, s)}
                      <div className="dim small">
                        n={g.through.decisions}
                        {range(g.through.low, g.through.high, s)}
                      </div>
                    </td>
                    <td className="num">
                      {g.difference.mean == null
                        ? "—"
                        : unitsLabel(g.difference.mean, s)}
                      <div className="dim small">
                        {range(g.difference.low, g.difference.high, s).trim()}
                      </div>
                      <div
                        className={
                          g.difference.excludes_zero ? "small" : "dim small"
                        }
                      >
                        {gateVerdict(g)}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ))}
      <p className="dim small">
        {Math.round(
          (Object.values(Object.values(gates.pooled)[0] ?? {})[0]?.level ??
            0.95) * 100,
        )}
        % intervals.
        {delayed.length
          ? ` Delayed, then made (not counted as blocked): ${delayed.join(", ")}.`
          : ""}
        {gates.lapsed ? ` Claims lapsed: ${gates.lapsed}.` : ""}
      </p>
      {GATE_LIMITS.map((l) => (
        <p key={l} className="dim small">
          {l}
        </p>
      ))}
    </div>
  );
}
