import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { api, type LostClaim, type ScorecardMove, type ScorecardPayload } from "../api";
import { GATES, gateLeagueLine } from "../progress";
import {
  dayLabel,
  lostClaimLine,
  lostSummaryLine,
  MATCH_WORDS,
  movesSummaryLine,
  moveWhat,
  placedLine,
  placedSummaryLine,
  realizedLabel,
  realizedTitle,
  scorecardToDateLine,
  scorecardWeekLine,
  unitsLabel,
  valueUnits,
  weekDates,
} from "../season";

/** The Scorecard card (#126): a recorded week against the decision log's projection of it, the
 * season to date, and the week's moves with their projected and realized values in the scorer's
 * units. The last recorded week by default; the arrows step through the others. */
export default function Scorecard({ league }: { league: string }) {
  const q = useQuery({ queryKey: ["scorecard", league], queryFn: () => api.scorecard(league), refetchInterval: 300_000 });
  const [shown, setShown] = useState<number | null>(null);
  const d = q.data;
  if (q.error) return <p className="error small">{q.error.message}</p>;
  if (!d) return <p className="dim small">Reading the scorecard…</p>;
  if (d.status === "no_team") return <p className="dim small">My team is not known in this league.</p>;
  if (!d.weeks.length) return <p className="dim small">No week recorded yet: each week is scored the Monday after it ends.</p>;
  const i = shown == null ? d.weeks.length - 1 : Math.min(shown, d.weeks.length - 1);
  const w = d.weeks[i];
  const name = (id: number) => d.players?.[String(id)] ?? `player ${id}`;
  return (
    <>
      <div className="block">
        <div className="row">
          <span className="k">
            Week {w.week} · {weekDates(w)}
          </span>
          {d.weeks.length > 1 && (
            <span>
              <button className="small" disabled={i === 0} onClick={() => setShown(i - 1)} title="the week before" aria-label="the week before">
                ‹
              </button>{" "}
              <button className="small" disabled={i === d.weeks.length - 1} onClick={() => setShown(i + 1)} title="the week after" aria-label="the week after">
                ›
              </button>
            </span>
          )}
        </div>
        <p className="small" title={w.projected ? `the solve of ${dayLabel(w.projected.at.slice(0, 10))}, the last before the week's first game` : "no solve logged saw the whole week"}>
          {scorecardWeekLine(w)}
        </p>
        <Moves moves={w.moves} scoring={w.scoring} name={name} />
        <Lost claims={w.lost ?? []} name={name} />
      </div>
      {d.to_date && (
        <div className="block">
          <span className="k">Season to date</span>
          <p className="small">{scorecardToDateLine(d.to_date, d.calibration?.brier)}</p>
          <p className="small muted" title="scored: projected by its own solve and realized; realized only: no projection of its own, or valued with the nearest solve's scorer">
            {movesSummaryLine(d.to_date.moves, w.scoring)}
          </p>
          {placedSummaryLine(d.to_date.moves.placed, w.scoring) && (
            <p className="small muted" title="the moves the queue placed, fills (no drop) and swaps apart, each on the solve that placed it (#517); reporting only">
              Placed: {placedSummaryLine(d.to_date.moves.placed, w.scoring)}
            </p>
          )}
          {gatesLine(d, w.scoring) && (
            <p className="small muted" title="reporting only (#517): what each gate of the queue blocked, valued as if made on the solve that recommended it, against what it let through; judged once the horizon is over">
              Gates: {gatesLine(d, w.scoring)}
            </p>
          )}
          {lostSummaryLine(d.to_date.lost) && (
            <p className="small muted" title="the claims the queue placed that never landed: lost to a rival, or never settled; the winning bid where a stored read of the transactions page shows it">
              Not landed: {lostSummaryLine(d.to_date.lost)}
            </p>
          )}
        </div>
      )}
    </>
  );
}

function Moves({ moves, scoring, name }: { moves: ScorecardMove[]; scoring: ScorecardPayload["weeks"][number]["scoring"]; name: (id: number) => string }) {
  if (!moves.length) return <p className="dim small">No move made this week.</p>;
  const units = valueUnits(scoring);
  return (
    <table className="season-table">
      <thead>
        <tr>
          <th title="the move, its day, and how it compares with the solve logged before it">Move</th>
          <th className="num" title={`its projected value over its week, as its solve logged it, in ${units}`}>
            Proj
          </th>
          <th className="num" title={`its realized value over its week, from the box scores of the games the two played, in ${units}`}>
            Real
          </th>
          <th className="num" title="its realized value over the three weeks after its week, as far as they are read">
            +3wk
          </th>
        </tr>
      </thead>
      <tbody>
        {moves.map((m, k) => {
          const proj = m.projected?.value.horizons.week?.value;
          const tone = m.group === "scored" ? undefined : "dim";
          return (
            <tr key={k} title={realizedTitle(m, scoring)}>
              <td>
                {moveWhat(m, name)}
                <div className="dim small" title={m.match.near ? "within an hour of a solve: a time zone off by an hour could change the match" : undefined}>
                  {[dayLabel(m.day), MATCH_WORDS[m.match.kind], placedLine(m) || null, m.judged === "three" ? "judged on the three weeks" : m.judged === "season" ? "judged on the season" : null, m.season_costly ? "season-costly" : null].filter(Boolean).join(" · ")}
                  {m.match.near ? " *" : ""}
                </div>
              </td>
              <td className="num">{proj != null ? unitsLabel(proj, scoring) : ""}</td>
              <td className={["num", tone].filter(Boolean).join(" ")}>{realizedLabel(m, "week", scoring)}</td>
              <td className={["num", tone].filter(Boolean).join(" ")}>{realizedLabel(m, "three", scoring)}</td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}

function Lost({ claims, name }: { claims: LostClaim[]; name: (id: number) => string }) {
  if (!claims.length) return null;
  return (
    <div className="small" title="the claims the queue placed this week that never landed (#517)">
      <span className="k">Not landed</span>
      <ul className="sc-lost">
        {claims.map((c) => (
          <li key={c.entry} className="dim">
            {lostClaimLine(c, name)}
            {c.winner?.at ? ` (${dayLabel(c.winner.at.slice(0, 10))})` : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

function gatesLine(d: ScorecardPayload, scoring: ScorecardPayload["weeks"][number]["scoring"]): string {
  const s = d.gates?.summary;
  if (!s) return "";
  return GATES.map((g) => gateLeagueLine(g, s[g], (v) => unitsLabel(v, scoring)))
    .filter(Boolean)
    .join(" · ");
}
