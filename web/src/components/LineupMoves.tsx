import type { LineupMovesCell, LineupMovesDay, LineupMovesOption } from "../api";
import { shortName } from "../format";
import {
  cellChange,
  dayLabel,
  gamesChange,
  gamesTotal,
  lineupMovesNotes,
  moveGain,
  sitText,
  splitText,
  weekdayLabel,
  type LineupMoves,
} from "../season";

export const SPLIT_TITLE =
  "the week's gain in two parts: from games, the change in who plays when (the added player's schedule and positions for the dropped player's); per game, the better line. Each is the mean of changing it first and changing it last, so they add up to the gain. An add that takes nobody's spot is all from games";

/** This week with moves made (#550): the days across and the starting slots down, whoever the moves
 * add or move lit, the days already played as they were; the games started before and after, by
 * day, for the week and for each player whose games change. Nothing here is a lineup to set. */
export default function LineupMovesView({ p, o, name }: { p: LineupMoves; o: LineupMovesOption; name: (id: number) => string }) {
  const info = (k: number) => {
    const x = p.players[String(k)];
    return x ? `${x.name} · ${x.nba_team ?? "no team"} · ${x.positions.join(", ")}${x.status ? ` · ${x.status}` : ""}` : name(k);
  };
  const names = (ks: number[]) => ks.map((k) => shortName(name(k))).join(", ");
  const cell = (d: LineupMovesDay, c: LineupMovesCell | undefined) => {
    if (c?.player == null) return <td key={d.date} className={d.past ? "lv-past" : "dim"}>{d.cells ? "—" : ""}</td>;
    const change = cellChange(c, name);
    const tone = d.past ? "lv-past" : c.change === "add" ? "lv-start" : c.change ? "lv-moved" : undefined;
    return (
      <td key={d.date} className={tone} title={`${info(c.player)}${change ? `\n${change}` : d.past ? "\nalready played: Yahoo's lineup as read" : ""}`}>
        {shortName(name(c.player))}
      </td>
    );
  };
  const { week } = o.games;
  const tone = (n: number) => (n > 0 ? "good" : n < 0 ? "bad" : "dim");
  return (
    <>
      <p className="lv-note">
        <b>{gamesTotal(o)}</b>
      </p>
      <p className="lv-note muted" title={SPLIT_TITLE}>
        This week&apos;s gain {moveGain(o.split.gain, p.measure)}: {splitText(o, p.measure)}
      </p>
      {lineupMovesNotes(p, o, name).map((x) => (
        <p key={x} className="lv-note muted">
          {x}
        </p>
      ))}
      <div className="lv-table">
        <table className="season-table lv-grid lv-with">
          <thead>
            <tr>
              <th>Slot</th>
              {o.days.map((d) => (
                <th
                  key={d.date}
                  className={d.past ? "lv-past" : d.date === p.first ? "first" : undefined}
                  aria-disabled={d.past || undefined}
                  title={`${dayLabel(d.date)}${d.past ? (d.cells ? ": already played, as it was" : ": already played, Yahoo's lineup not read") : ""}`}
                >
                  {weekdayLabel(d.date)}
                </th>
              ))}
              <th title="the whole week, the days already played included">Week</th>
            </tr>
          </thead>
          <tbody>
            {p.slots.map((slot, i) => (
              <tr key={i}>
                <td className="dim">{slot}</td>
                {o.days.map((d) => cell(d, d.cells?.[i]))}
                <td />
              </tr>
            ))}
            <tr className="lv-sub">
              <td className="dim" title="players who start that day before the moves and not after: dropped, or on the bench">
                Out
              </td>
              {o.days.map((d) => (
                <td key={d.date} className="bad" title={d.out.map(info).join("\n") || undefined}>
                  {names(d.out)}
                </td>
              ))}
              <td />
            </tr>
            <tr className="lv-sub">
              <td className="dim" title="players with a game that day who do not start; one marked is a recommended sit, to protect close categories">
                Bench
              </td>
              {o.days.map((d) => (
                <td key={d.date} className={d.past ? "lv-past" : "dim"} title={d.bench.map((k) => (d.sits?.players.includes(k) ? `${info(k)}\n${sitText(d.sits, name, k)}` : info(k))).join("\n") || undefined}>
                  {d.bench.map((k, i) => (
                    <span key={k}>
                      {i > 0 && ", "}
                      <span className={d.sits?.players.includes(k) ? "lv-protect" : undefined}>{shortName(name(k))}</span>
                    </span>
                  ))}
                </td>
              ))}
              <td />
            </tr>
          </tbody>
          <tfoot>
            {(["before", "after"] as const).map((k) => (
              <tr key={k}>
                <td className="dim" title={k === "before" ? "the games my recommended lineup starts without the moves" : "the games it starts with the moves made"}>
                  {k === "before" ? "Before" : "After"}
                </td>
                {o.days.map((d) => (
                  <td key={d.date} className={`num ${d.past ? "lv-past" : k === "before" ? "dim" : ""}`}>
                    {d.games[k] ?? "·"}
                  </td>
                ))}
                <td className="num strong">{week[k]}</td>
              </tr>
            ))}
            <tr>
              <td className="dim" title="games gained or lost">
                Change
              </td>
              {o.days.map((d) => {
                const n = (d.games.after ?? 0) - (d.games.before ?? 0);
                return (
                  <td key={d.date} className={`num ${tone(n)}`}>
                    {d.past ? "" : gamesChange({ before: d.games.before ?? 0, after: d.games.after ?? 0 })}
                  </td>
                );
              })}
              <td className={`num strong ${tone(week.after - week.before)}`}>{gamesChange(week)}</td>
            </tr>
          </tfoot>
        </table>
      </div>
      {o.players.length > 0 && (
        <div className="lv-held-block">
          <span className="k" title="this week, the days already played counted on both sides">
            Games by player
          </span>
          <table className="season-table lv-players">
            <thead>
              <tr>
                <th>Player</th>
                <th title="games in a starting slot, before → after the moves">Started</th>
                <th title="games on the schedule while on my active roster, before → after">Scheduled</th>
              </tr>
            </thead>
            <tbody>
              {o.players.map((x) => (
                <tr key={x.player}>
                  <td>
                    {name(x.player)}
                    {o.moves.some((m) => m.add === x.player) ? <span className="dim"> · added</span> : o.moves.some((m) => m.drop === x.player) ? <span className="dim"> · dropped</span> : null}
                  </td>
                  <td className={tone(x.after.started - x.before.started)}>
                    {x.before.started} → {x.after.started}
                  </td>
                  <td className="dim">
                    {x.before.games} → {x.after.games}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <p className="dim lv-note">
        Both lineups are this view&apos;s recommended ones, on the roster the moves are valued on. The gain is the Moves card&apos;s, which starts the better player
        on a crowded day, so on such a day it can count another starter. Nothing here changes a lineup or makes a move.
      </p>
    </>
  );
}
