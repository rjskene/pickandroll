// The shared day line (#283, #286): the day's actions as lanes on one 24-hour axis, Central
// time; a weekday, a Sunday or a Monday, with or without a live draft room on the API. The
// windows, the execute time, the veto rule, the tip-off lock, the hard stop, the Sunday turn and
// the pre-tip pass's slate and the private league's warnings are the routines' (routine/routines.py,
// api/season_pretip.py, api/season_obvious.py, season/autopilot.py, docs/AUTOPILOT.md); the run
// lengths, the 05:40 entry, the warned player and the 18:00 tip-off are an example day, the
// pre-tip pass shown on. The last lane is the deploy's own guard
// (ops/vm/update.sh). No React, so the test runs under Node.
import { M, hhmm } from "./lane.ts";
import type { Lane, Seg } from "./lane.ts";

export type Day = "week" | "sun" | "mon";

type Win = [number, number];

export const WIN: Record<string, Win> = {
  daily: [M(5), M(6, 20)],
  morning: [M(7, 45), M(14, 30)],
  late: [M(15), M(20, 30)],
  build: [M(21), M(21, 30)],
  evening: [M(22, 40), M(22, 58)],
  monday: [M(6), M(12)],
  pretip: [M(9), M(21)],
};

export const DAY_END = 1440;
export const DAY_SECONDS = 48;

const refuses = "a routine outside its window refuses to run";

/** A routine with a window: blocked before it opens, running then open inside, blocked after. */
function routine(w: Win, runEnd: number, runL: string, openL: string, closedL?: string): Seg[] {
  return [
    { a: 0, b: w[0], k: "block", l: `before its window opens at ${hhmm(w[0])}: ${refuses}` },
    { a: w[0], b: runEnd, k: "run", l: runL },
    { a: runEnd, b: w[1], k: "open", l: openL },
    { a: w[1], b: DAY_END, k: "block", l: closedL ?? `its window closed at ${hhmm(w[1])}: ${refuses}` },
  ];
}

/** The example day's first tip-off, and the pre-tip pass's slate for it (an hour before, due
 * until fifteen minutes before). */
const TIP = M(18);
const PRETIP_RUN: Win = [TIP - 60, TIP - 50];
/** The private league's warning (#565): the daily's push after its solve, held to 07:00, then the
 * pre-tip check's every five minutes to 20:55. */
const WARN_SEEN = M(5, 25);
const WARN_END = M(20, 55);

/** How long before a routine timer fires the deploy is refused (update.sh's 600 s). */
const SOON = 10;

/** The deploy's guard (ops/vm/update.sh): refused while a routine runs or a routine timer fires
 * within ten minutes (the pre-tip check's own five-minute timer left out; its pass running
 * holds it), and all day under a live draft room. */
function deployGuard(mon: boolean, room: boolean): Seg[] {
  if (room) return [{ a: 0, b: DAY_END, k: "block", l: "refused: a draft room is live on the API; run it again once the rooms answer empty" }];
  const runs: [string, number, number][] = [
    ["the 04:50 sign-in check", M(4, 50), M(4, 53)],
    ["the 05:00 daily", M(5), M(5, 30)],
    ["the 09:15 morning pass", M(9, 15), M(9, 25)],
    ["the 15:00 late pass", M(15), M(15, 10)],
    ["the 21:00 evening build", M(21), M(21, 15)],
    ["the 22:40 evening pass", M(22, 40), M(22, 50)],
  ];
  if (mon) runs.push(["the 06:00 Monday recorder", M(6), M(6, 20)]);
  const spans: { a: number; b: number; names: string[] }[] = [];
  for (const [name, at, end] of runs.sort((x, y) => x[1] - y[1])) {
    const prev = spans[spans.length - 1];
    if (prev && at - SOON <= prev.b) {
      prev.b = Math.max(prev.b, end);
      prev.names.push(name);
    } else spans.push({ a: at - SOON, b: end, names: [name] });
  }
  spans.push({ a: PRETIP_RUN[0], b: PRETIP_RUN[1], names: [] });
  spans.sort((x, y) => x.a - y.a);
  const out: Seg[] = [];
  let last = 0;
  const clear = "clear: no routine runs or fires within 10 minutes; the deploy may pull, rebuild and restart the API";
  for (const sp of spans) {
    if (sp.a > last) out.push({ a: last, b: sp.a, k: "open", l: clear });
    out.push({
      a: sp.a,
      b: sp.b,
      k: "block",
      l: sp.names.length
        ? `refused: ${sp.names.join(" and ")} due within 10 minutes or running; asked again before the API restart`
        : "refused: the pre-tip pass runs (its five-minute check alone does not hold a deploy)",
    });
    last = sp.b;
  }
  out.push({ a: last, b: DAY_END, k: "open", l: clear });
  return out;
}

/** A timer that fires once: idle, a short run, then ran. */
function point(at: number, runL: string, afterL: string, waitL: string): Seg[] {
  return [
    { a: 0, b: at, k: "idle", l: waitL },
    { a: at, b: at + 3, k: "run", l: runL },
    { a: at + 3, b: DAY_END, k: "after", l: afterL },
  ];
}

/** The day's lanes for one kind of day, with or without a live draft room on the API. */
export function dayLanes(day: Day, room: boolean): Lane[] {
  const sun = day === "sun";
  const mon = day === "mon";
  const exec = sun ? M(22, 30) : M(9);
  const claim = sun ? M(22, 40) : M(9, 15);
  return [
    { name: "nightly copy", sub: "03:30 · after the cut-over", segs: point(M(3, 30), "the VM's data folder copied to the Mac: adds and updates, never deletes", "copied at 03:30; the watchdog checks the stamp at 06:45", "waits for its 03:30 timer") },
    { name: "sign-in check", sub: "04:50 · both sites", segs: point(M(4, 50), "one page a site: the private league's My Team link, the projection source's Logout link; a page that did not load tried three times", "both signed in; a site out would post an alert naming the one command the user runs on the Mac", "waits for its 04:50 timer") },
    { name: "daily chain", sub: "window 05:00 to 06:20", segs: routine(WIN.daily, M(5, 30), "exports → the private league's pages → every public league refreshed, paced, the schedule checked → the inputs checked → the solves → the private warning, held to 07:00 → Start Active → lineups today and tomorrow, comebacks drop first → a changed roster solved again → the queue → my trade offers read and judged → the digest", "window open to 06:20: a retry pass before 05:45 for a league the refresh missed") },
    { name: "watchdog", sub: "06:45", segs: point(M(6, 45), "today's daily marker with no failed step, the API answering, the Mac's copy stamp under 72 hours old", "checked at 06:45; anything else posts an alert and a line on the ops issue", "waits for 06:45") },
    { name: "Monday recorder", sub: "window 06:00 to 12:00, Mondays", segs: mon ? routine(WIN.monday, M(6, 20), "last week recorded; the scorecard, projected against actual; the hill-climb's verdict and at most one change; the week's first queue under the new setting", "window open to 12:00") : [{ a: 0, b: DAY_END, k: "block", l: "not a Monday: the recorder runs once a week" }] },
    {
      name: "queue entry · queued 05:40",
      sub: "due at the later of 06:40 and the execute time",
      marks: [{ at: exec, k: "tick" }],
      segs: [
        { a: 0, b: M(5, 40), k: "idle", l: "not queued yet: the daily builds the queue from the armed leagues' recommended sets" },
        { a: M(5, 40), b: M(6, 40), k: "block", l: "veto window: not before an hour after it was queued (06:40); the user may strike the entry, or its bid alone" },
        { a: M(6, 40), b: exec, k: "block", l: `veto window: not before the day's execute time (${hhmm(exec)}${sun ? ", Sunday's own: a Sunday claim clears on Monday against the new week" : ", the user's; 07:00 by default"}); the user may strike the entry, or its bid alone` },
        { a: exec, b: claim, k: "open", l: `due since ${hhmm(exec)}: the next pass takes it` },
        { a: claim, b: DAY_END, k: "done", l: `claimed at ${hhmm(claim)}: the page check passed and the claim was placed; it lands at Yahoo's overnight run, and a rebuild keeps an executed entry by id` },
      ],
    },
    { name: "morning pass", sub: "window 07:45 to 14:30 · timer 09:15", segs: routine(WIN.morning, M(9, 25), sun ? "nothing due: Sunday's entries wait for the 22:30 execute time; Start Active Players where due" : "my team pages read fresh, comebacks where a cleared IL player blocks claims, then each due entry's page checked and the claim placed (live) or logged (dry run); Start Active Players where opened", "window open to 14:30: a pass run by hand still may") },
    { name: "late pass", sub: "window 15:00 to 20:30", segs: routine(WIN.late, M(15, 10), "the moves still due after fresh reads and comebacks, IL moves, Start Active Players after a roster change, the opened leagues solved again, my trade offers read and judged; today's lineups left to the pre-tip pass, which is on", "window open to 20:30") },
    {
      name: "pre-tip pass · when on",
      sub: "checks every 5 min from 09:00 · off by default",
      marks: [{ at: TIP, k: "tick" }],
      segs: [
        { a: 0, b: WIN.pretip[0], k: "block", l: "before 09:00: its five-minute check has not begun" },
        { a: WIN.pretip[0], b: PRETIP_RUN[0], k: "idle", l: "checked every five minutes: no slate is due until an hour before the 18:00 tip-off; a due warning is sent either way" },
        { a: PRETIP_RUN[0], b: PRETIP_RUN[1], k: "run", l: "the 18:00 slate due: the private league's exports, pages and solve, its suggestions pushed to the user under Do first; then the public leagues' lineups for today, once" },
        { a: PRETIP_RUN[1], b: WIN.pretip[1], k: "after", l: "the slate done; a later tip-off, 150 min or more after the first, would get its own pass, none starting after 20:40" },
        { a: WIN.pretip[1], b: DAY_END, k: "block", l: "its check window closed at 21:00, before the evening build" },
      ],
    },
    {
      name: "private warning",
      sub: "the daily's, then each pre-tip check",
      marks: [{ at: TIP, k: "tick" }],
      segs: [
        { a: 0, b: WARN_SEEN, k: "idle", l: "waits for the daily's solve" },
        { a: WARN_SEEN, b: WARN_SEEN + 3, k: "run", w: "pushed", l: "the daily: a healthy player still on the IL, a game at 18:00; pushed at high priority" },
        { a: WARN_SEEN + 3, b: M(7), k: "block", w: "held", l: "held by the push service until 07:00, so the daily wakes nobody" },
        { a: M(7), b: WIN.pretip[0], k: "after", l: "on the user's phone since 07:00; nothing is clicked" },
        { a: WIN.pretip[0], b: TIP - 60, k: "idle", l: "checked every five minutes, the pass on or off: already warned, nothing pushed" },
        { a: TIP - 60, b: TIP - 57, k: "run", w: "pushed", l: "the hour before the 18:00 tip-off: the second push, and the last today" },
        { a: TIP - 57, b: TIP, k: "after", l: "pushed twice: never a third time today" },
        { a: TIP, b: WARN_END, k: "idle", l: "the game begun: no more warnings for it; a new item is still pushed when first seen" },
        { a: WARN_END, b: DAY_END, k: "block", l: "the last check was at 20:55; the next warning is tomorrow's daily" },
      ],
    },
    { name: "evening build", sub: "window 21:00 to 21:30", segs: routine(WIN.build, M(21, 15), "exports again, every public league re-read and re-solved, the queue rebuilt on the day's information (struck and executed entries kept by id), each placed claim judged again", "window open to 21:30") },
    { name: "evening pass", sub: "22:40 · hard stop 22:58", marks: [{ at: M(22, 58), k: "stop" }], segs: routine(WIN.evening, M(22, 50), sun ? "the IL moves and cancels placed claims need, then Sunday's claims, due since 22:30; my trade offers read and judged; then the adds-left report for the new week" : "the IL moves placed claims need, the cancels the build judged, fresh reads, the remaining due claims, Start Active, one read of a pending claim's page, my trade offers read and judged", "open to the hard stop", "from 22:58 it opens nothing: the queue's day ends at 23:00") },
    {
      name: "lineup move · tip-off 18:00",
      sub: "no veto window: reversible until their tip-off",
      marks: [{ at: TIP, k: "tick" }],
      segs: [
        { a: 0, b: TIP, k: "open", l: "allowed: a lineup is reversible until tip-off, so the passes set today and tomorrow without a veto window" },
        { a: TIP, b: DAY_END, k: "block", l: "their game has begun: a step touching them is skipped and held slots are never touched; the team page's day is tomorrow, and the rest-of-week projection's first day flips with it (19:00 ET)" },
      ],
    },
    { name: "deploy · update.sh", sub: "the VM's guarded pull after a merge", segs: deployGuard(mon, room) },
  ];
}

/** The axis ticks: every three hours, every six on a phone. */
export function dayTicks(phone: boolean): { v: number; l: string }[] {
  const out: { v: number; l: string }[] = [];
  for (let h = 0; h <= 24; h += phone ? 6 : 3) out.push({ v: h * 60, l: `${String(h).padStart(2, "0")}:00` });
  return out;
}

/** The clock's reading on the day line. */
export function dayNow(t: number, day: Day): string {
  return hhmm(t) + (day === "sun" ? " Sun" : day === "mon" ? " Mon" : "");
}
