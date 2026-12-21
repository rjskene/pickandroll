// The moves and trades track's figures (#285): React SVG, one per step after the weekly odds,
// and the overview's loop and day (#282).
import { M } from "./lane";
import { WIN } from "./dayline";
import { Arrow } from "./svg";

/** The user's execute time on a weekday: the day line's (#286). */
const EXEC = M(9);

/** The season at once (#282): the loop every day goes round (build, rank, queue, act), and one
 * weekday on the VM with the routines' windows from the day line, the execute time marked. */
export function MovesIntro() {
  const t0 = M(4);
  const x = (m: number) => 40 + ((m - t0) * 360) / (M(23) - t0);
  const steps: [string, string][] = [
    ["build", "refresh and solve"],
    ["rank", "week first, guard"],
    ["queue", "veto, then execute"],
    ["act", "claims, lineups"],
  ];
  const block = (w: [number, number], cls: string) => <rect className={cls} x={x(w[0])} y="126" width={Math.max(3, x(w[1]) - x(w[0]))} height="16" />;
  return (
    <svg viewBox="0 0 420 218" role="img" aria-label="The day's loop, build to rank to queue to act, and one weekday on the VM: the daily at 05:00, the execute time, the three passes and the evening build">
      <Arrow id="ex-ah-mintro" />
      <Arrow id="ex-ah-mintro-loop" accent />
      <text className="ac sm" x="211" y="10" textAnchor="middle">
        every day, and again at the 21:00 build
      </text>
      <path className="arrow loop" d="M364 26V15H58V23" markerEnd="url(#ex-ah-mintro-loop)" />
      {steps.map(([label, sub], k) => (
        <g key={label}>
          <rect className={`node${k === 1 ? " hot" : ""}`} x={16 + k * 102} y="26" width="84" height="36" rx="7" />
          <text className={`lbl${k === 1 ? " ink" : ""}`} x={58 + k * 102} y="49" textAnchor="middle">
            {label}
          </text>
          <text className="sm" x={58 + k * 102} y="78" textAnchor="middle">
            {sub}
          </text>
          {k < 3 && <path className="arrow" d={`M${100 + k * 102} 44h15`} markerEnd="url(#ex-ah-mintro)" />}
        </g>
      ))}
      <text className="lbl xs" x="16" y="104">
        one weekday on the VM, Central time
      </text>
      <rect className="bar" x={x(t0)} y="126" width={x(M(23)) - x(t0)} height="16" rx="3" />
      {block(WIN.daily, "bar in")}
      {block(WIN.morning, "fill a")}
      {block(WIN.late, "fill a")}
      {block(WIN.build, "bar in")}
      {block(WIN.evening, "fill a")}
      <text className="sm" x={x(WIN.daily[0])} y="119" textAnchor="middle">
        daily
      </text>
      <text className="sm" x={x((WIN.morning[0] + WIN.morning[1]) / 2)} y="119" textAnchor="middle">
        morning pass
      </text>
      <text className="sm" x={x((WIN.late[0] + WIN.late[1]) / 2)} y="119" textAnchor="middle">
        late pass
      </text>
      <text className="sm" x={x(WIN.build[0])} y="119" textAnchor="middle">
        build
      </text>
      <line className="ref ac" x1={x(EXEC)} y1="121" x2={x(EXEC)} y2="147" />
      <line className="ref bad" x1={x(WIN.evening[1])} y1="121" x2={x(WIN.evening[1])} y2="147" />
      <text className="sm" x={x(WIN.daily[0])} y="160" textAnchor="middle">
        05:00
      </text>
      <text className="ac sm" x={x(EXEC)} y="160">
        09:00 execute time
      </text>
      <text className="sm" x={x(WIN.late[0])} y="160">
        15:00 lineups
      </text>
      <text className="sm" x={x(WIN.build[0])} y="160" textAnchor="middle">
        21:00
      </text>
      <text className="sm" x="16" y="174">
        04:50 sign-in
      </text>
      <text className="bad sm" x={x(M(23))} y="174" textAnchor="end">
        22:40 pass, 22:58 stop
      </text>
      <text className="sm" x="16" y="196">
        each league off, dry run or live, by the user's own switch
      </text>
      <text className="ac sm" x="16" y="210">
        the pinned private league (31822): suggestions only, made by hand
      </text>
    </svg>
  );
}

/** This week against the opponent, three weeks against the field, the rest of the season beside. */
export function Horizons() {
  return (
    <svg viewBox="0 0 420 182" role="img" aria-label="This week, three weeks, rest of season">
      <rect className="win a" x="20" y="30" width="90" height="40" rx="6" />
      <text className="lbl" x="65" y="48" textAnchor="middle">
        this week
      </text>
      <text className="sm" x="65" y="63" textAnchor="middle">
        vs my opponent
      </text>
      <rect className="win b" x="118" y="30" width="200" height="40" rx="6" />
      <text className="lbl" x="218" y="48" textAnchor="middle">
        three weeks (2–4)
      </text>
      <text className="sm" x="218" y="63" textAnchor="middle">
        vs the field, mean of per-opponent odds
      </text>
      <rect className="win" x="326" y="30" width="74" height="40" rx="6" />
      <text className="lbl" x="363" y="48" textAnchor="middle">
        rest
      </text>
      <text className="sm" x="363" y="63" textAnchor="middle">
        to the last day
      </text>
      <line className="axis" x1="20" y1="86" x2="400" y2="86" />
      <text className="sm" x="20" y="100">
        today
      </text>
      <text className="sm" x="110" y="100" textAnchor="middle">
        Mon
      </text>
      <text className="sm" x="318" y="100" textAnchor="middle">
        Mon
      </text>
      <text className="sm" x="400" y="100" textAnchor="end">
        season end
      </text>
      <text className="ac" x="20" y="130">
        gain shown on both ranking horizons, whichever chose the move
      </text>
      <text x="20" y="148">rest of season in value units; the season guard holds a set to zero or</text>
      <text x="20" y="160">more on it</text>
    </svg>
  );
}

/** The keep rule as a decision flow. */
export function KeepRule() {
  return (
    <svg viewBox="0 0 420 274" role="img" aria-label="The keep rule as a decision flow: net positive, not beaten by the floor, back this season: protected; the season line is lifted for a player on more minutes than projected">
      <Arrow id="ex-ah-keep" />
      <rect className="node" x="20" y="16" width="230" height="38" rx="7" />
      <text className="lbl" x="135" y="40" textAnchor="middle">
        net positive on their season line?
      </text>
      <rect className="node" x="20" y="82" width="230" height="38" rx="7" />
      <text className="lbl" x="135" y="106" textAnchor="middle">
        best add beats them by the floor?
      </text>
      <rect className="node" x="20" y="148" width="230" height="38" rx="7" />
      <text className="lbl" x="135" y="172" textAnchor="middle">
        back this season?
      </text>
      <rect className="win g" x="20" y="212" width="230" height="30" rx="7" />
      <text className="lbl" x="135" y="232" textAnchor="middle">
        protected: never a drop
      </text>
      <rect className="win" x="290" y="82" width="110" height="104" rx="7" />
      <text className="lbl" x="345" y="120" textAnchor="middle">
        droppable
      </text>
      <text className="sm" x="345" y="140" textAnchor="middle">
        or benched if back
      </text>
      <text className="sm" x="345" y="154" textAnchor="middle">
        within seven days
      </text>
      <path className="arrow" d="M135 54v22" markerEnd="url(#ex-ah-keep)" />
      <path className="arrow" d="M135 120v22" markerEnd="url(#ex-ah-keep)" />
      <path className="arrow" d="M135 186v20" markerEnd="url(#ex-ah-keep)" />
      <text className="sm" x="142" y="70">
        yes
      </text>
      <text className="sm" x="142" y="136">
        no
      </text>
      <text className="sm" x="142" y="202">
        yes
      </text>
      <path className="arrow" d="M250 35H330V82" markerEnd="url(#ex-ah-keep)" />
      <text className="sm" x="262" y="30">
        no
      </text>
      <path className="arrow" d="M250 101h32" markerEnd="url(#ex-ah-keep)" />
      <text className="sm" x="256" y="96">
        yes
      </text>
      <path className="arrow" d="M250 167h40" markerEnd="url(#ex-ah-keep)" />
      <text className="sm" x="256" y="162">
        no
      </text>
      <text className="ac sm" x="20" y="264">
        their season line: lifted toward their recent minutes when they play more than projected
      </text>
    </svg>
  );
}

/** How the queue chooses a league's moves (#332, #434, #436): the user's picks first, then a week
 * plan against the three weeks' set on one score, the plan trimmed, the last add held back. */
export function QueueChoice() {
  return (
    <svg viewBox="0 0 420 330" role="img" aria-label="The queue's choice: the user's picks first, then the week plan or the three weeks' set on one score, trimmed, with the week's last adds held until Friday">
      <Arrow id="ex-ah-queue" />
      <rect className="node" x="20" y="12" width="380" height="38" rx="7" />
      <text className="lbl" x="32" y="28">
        the user's picks, first
      </text>
      <text className="sm" x="32" y="42">
        their drop or the cheapest · the keep rule holds; the guard and the floor do not
      </text>
      <path className="arrow" d="M210 50v16" markerEnd="url(#ex-ah-queue)" />
      <rect className="win a" x="20" y="72" width="185" height="40" rx="7" />
      <text className="lbl" x="112" y="89" textAnchor="middle">
        a week plan
      </text>
      <text className="sm" x="112" y="103" textAnchor="middle">
        up to four dated steps, this week
      </text>
      <rect className="win b" x="215" y="72" width="185" height="40" rx="7" />
      <text className="lbl" x="307" y="89" textAnchor="middle">
        the three weeks' set
      </text>
      <text className="sm" x="307" y="103" textAnchor="middle">
        the Moves card's recommended set
      </text>
      <text className="ac sm" x="210" y="128" textAnchor="middle">
        score: week + 0.33 × weeks 2–4
      </text>
      <path className="arrow" d="M112 112v30H196" markerEnd="url(#ex-ah-queue)" />
      <path className="arrow" d="M307 112v30H224" markerEnd="url(#ex-ah-queue)" />
      <rect className="node hot" x="20" y="150" width="380" height="38" rx="7" />
      <text className="lbl ink" x="32" y="166">
        the plan leads if it beats the set by the plan floor
      </text>
      <text className="sm ink" x="32" y="180">
        0.10 categories · a playoff week: the matchup odds alone, the floor 0.03
      </text>
      <path className="arrow" d="M210 188v14" markerEnd="url(#ex-ah-queue)" />
      <rect className="node" x="20" y="208" width="380" height="34" rx="7" />
      <text className="lbl" x="32" y="229">
        trim: a step worth under half the floor spends no add
      </text>
      <path className="arrow" d="M210 242v14" markerEnd="url(#ex-ah-queue)" />
      <rect className="node" x="20" y="262" width="380" height="38" rx="7" />
      <text className="lbl" x="32" y="278">
        the week's last adds, held until Friday
      </text>
      <text className="sm" x="32" y="292">
        public: the last two, from swaps · private: the last one, as before
      </text>
      <text className="sm" x="20" y="320">
        a step waits only for the earlier steps it cannot stand without
      </text>
    </svg>
  );
}

const FILL = ["an open spot, or one IL frees", "any gain above zero is enough", "no noise floor, outside the cap", "never trimmed out of a plan", "its bid sized as before"];
const SWAP = ["it clears the noise floor", "it counts under the day's cap", "leaves the last two adds", "bids $0 unless flagged", "a pick keeps its bid"];

/** Fills first in the public leagues (#515, #516): the week's adds, the last two kept from swaps
 * until Friday; a fill and a swap side by side; the queue's order. */
export function FillsFirst() {
  const col = (x: number, lines: string[]) => lines.map((l, i) => <text key={l} className="sm" x={x} y={152 + i * 14}>{l}</text>);
  const order: [string, string][] = [
    ["the user's picks", "count first"],
    ["fills", "each by its gain"],
    ["swaps", "each by its gain"],
  ];
  return (
    <svg viewBox="0 0 420 334" role="img" aria-label="Fills first: the week's last two adds kept from swaps until Friday; a fill skips the floor and the cap, a swap bids $0 unless flagged; picks, then fills, then swaps">
      <Arrow id="ex-ah-fills" />
      <text className="lbl" x="20" y="22">
        the week's four adds, until Friday
      </text>
      <rect className="win b" x="20" y="32" width="185" height="40" rx="7" />
      <text className="lbl" x="112" y="49" textAnchor="middle">
        the first two
      </text>
      <text className="sm" x="112" y="63" textAnchor="middle">
        fills or swaps
      </text>
      <rect className="win a" x="215" y="32" width="185" height="40" rx="7" />
      <text className="lbl" x="307" y="49" textAnchor="middle">
        the last two
      </text>
      <text className="sm" x="307" y="63" textAnchor="middle">
        fills, or flagged swaps
      </text>
      <text className="sm" x="20" y="88">
        the user's picks count first · from Friday all four are free
      </text>
      <text className="sm" x="20" y="101">
        a two-week matchup: held to its second Friday; swaps use half in week one
      </text>
      <rect className="win b" x="20" y="114" width="185" height="112" rx="7" />
      <text className="lbl" x="32" y="134">
        a fill: no drop
      </text>
      {col(32, FILL)}
      <rect className="node" x="215" y="114" width="185" height="112" rx="7" />
      <text className="lbl" x="227" y="134">
        a swap: one in, one out
      </text>
      {col(227, SWAP)}
      <text className="sm" x="20" y="242">
        the queue's order in the three weeks' set; a week plan keeps its own
      </text>
      {order.map(([l, s], k) => (
        <g key={l}>
          <rect className={`node${k === 1 ? " hot" : ""}`} x={20 + k * 135} y="250" width="110" height="38" rx="7" />
          <text className={`lbl${k === 1 ? " ink" : ""}`} x={75 + k * 135} y="267" textAnchor="middle">
            {l}
          </text>
          <text className={`sm${k === 1 ? " ink" : ""}`} x={75 + k * 135} y="281" textAnchor="middle">
            {s}
          </text>
        </g>
      ))}
      <path className="arrow" d="M130 269h22" markerEnd="url(#ex-ah-fills)" />
      <path className="arrow" d="M265 269h22" markerEnd="url(#ex-ah-fills)" />
      <text className="sm" x="20" y="308">
        flagged: the add carries an add or must-add breakout flag
      </text>
      <text className="sm" x="20" y="324">
        public leagues only: the private league (31822) never takes fills first
      </text>
    </svg>
  );
}

const PUBLIC = ["continuous waivers, 2 days", "every available player is W", "claims land at the overnight run", "cleared free agent: $0, at once", "4 adds a week", "a swap: $0 unless flagged", "struck bid: a $0 claim", "an armed league claims it live"];
const PRIVATE = ["free agents, not waivers", "an add plays the same night", "1-day waivers by priority", "no FAAB, so no bid", "odds at an assumed rival rate", "5 adds a week", "a week is one win: matchup odds", "suggestions only, by hand"];

/** How a bid is sized, and the two kinds of league apart. */
export function BidsClaims() {
  const col = (x: number, lines: string[]) => lines.map((l, i) => <text key={l} className="sm" x={x} y={126 + i * 14}>{l}</text>);
  return (
    <svg viewBox="0 0 420 272" role="img" aria-label="How a bid is sized, and the public FAAB leagues beside the pinned private league">
      <Arrow id="ex-ah-bid" />
      <rect className="node" x="20" y="20" width="110" height="40" rx="7" />
      <text className="lbl" x="75" y="38" textAnchor="middle">
        gain in typicals
      </text>
      <text className="sm" x="75" y="53" textAnchor="middle">
        rounded; 1 or less: $0
      </text>
      <rect className="node" x="155" y="20" width="110" height="40" rx="7" />
      <text className="lbl" x="210" y="38" textAnchor="middle">
        times the flag
      </text>
      <text className="sm" x="210" y="53" textAnchor="middle">
        ×2 or ×3 unless lifted
      </text>
      <rect className="node hot" x="290" y="20" width="110" height="40" rx="7" />
      <text className="lbl ink" x="345" y="38" textAnchor="middle">
        bid
      </text>
      <text className="sm ink" x="345" y="53" textAnchor="middle">
        clamped to budget left
      </text>
      <path className="arrow" d="M130 40h22" markerEnd="url(#ex-ah-bid)" />
      <path className="arrow" d="M265 40h22" markerEnd="url(#ex-ah-bid)" />
      <rect className="win b" x="20" y="84" width="185" height="156" rx="7" />
      <text className="lbl" x="32" y="106">
        public leagues: FAAB
      </text>
      {col(32, PUBLIC)}
      <rect className="win a" x="215" y="84" width="185" height="156" rx="7" />
      <text className="lbl" x="227" y="106">
        private league (31822)
      </text>
      {col(227, PRIVATE)}
      <text className="sm" x="20" y="262">
        the sizing knob stays at 1.0: the hill-climb does not step it
      </text>
    </svg>
  );
}

const VERDICTS: [string, string, string[]][] = [
  ["accept", "win g", ["my season goes up", "my three weeks no worse"]],
  ["counter", "win a", ["not one to accept, but a", "deal clears both margins"]],
  ["reject", "node", ["no deal clears both, or", "they ask for none of mine"]],
];
const SEARCH: [string, string, string][] = [
  ["1", "asked for", "even swaps"],
  ["2", "asked for", "uneven deals"],
  ["3", "my others", "even swaps"],
  ["4", "my others", "uneven deals"],
];

/** The verdict on a trade offer (#536): what it is judged on, the three answers, a counter's two
 * margins and the order the search tries its deals in. */
export function TradeVerdict() {
  return (
    <svg viewBox="0 0 420 330" role="img" aria-label="A trade offer judged on my season and my three weeks: accept, counter or reject; a counter clears two margins of error, and the search tries the players asked for first, even swaps before uneven ones">
      <Arrow id="ex-ah-trade" />
      <rect className="node hot" x="20" y="14" width="380" height="38" rx="7" />
      <text className="lbl ink" x="210" y="30" textAnchor="middle">
        an offer to me: my rest of season, my three weeks
      </text>
      <text className="sm ink" x="210" y="45" textAnchor="middle">
        this week is shown beside, and decides nothing
      </text>
      {VERDICTS.map(([name, cls, why], i) => {
        const x = 20 + i * 130;
        return (
          <g key={name}>
            <path className="arrow" d={`M${x + 60} 52v16`} markerEnd="url(#ex-ah-trade)" />
            <rect className={cls} x={x} y="74" width="120" height="58" rx="7" />
            <text className="lbl" x={x + 60} y="93" textAnchor="middle">
              {name}
            </text>
            {why.map((l, k) => (
              <text key={l} className="sm" x={x + 60} y={109 + k * 13} textAnchor="middle">
                {l}
              </text>
            ))}
          </g>
        );
      })}
      <text className="lbl" x="20" y="160">
        a counter clears two margins, over the three weeks
      </text>
      <rect className="win b" x="20" y="170" width="185" height="40" rx="7" />
      <text className="lbl" x="112" y="187" textAnchor="middle">
        my gain
      </text>
      <text className="sm" x="112" y="201" textAnchor="middle">
        above my margin of error
      </text>
      <rect className="win b" x="215" y="170" width="185" height="40" rx="7" />
      <text className="lbl" x="307" y="187" textAnchor="middle">
        their loss
      </text>
      <text className="sm" x="307" y="201" textAnchor="middle">
        no more than their margin of error
      </text>
      <text className="lbl" x="20" y="238">
        the search, one group at a time
      </text>
      {SEARCH.map(([n, who, how], i) => {
        const x = 20 + i * 98;
        return (
          <g key={n}>
            <rect className="node" x={x} y="248" width="86" height="40" rx="7" />
            <text className="lbl xs" x={x + 43} y="265" textAnchor="middle">
              {n} · {who}
            </text>
            <text className="sm" x={x + 43} y="280" textAnchor="middle">
              {how}
            </text>
            {i < 3 && <path className="arrow" d={`M${x + 86} 268h9`} markerEnd="url(#ex-ah-trade)" />}
          </g>
        );
      })}
      <text className="sm" x="20" y="307">
        the next group only when no deal of this one passes
      </text>
      <text className="sm" x="20" y="321">
        in a group, the deal that gains me most over the three weeks is the counter
      </text>
    </svg>
  );
}
