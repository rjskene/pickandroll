// node --test extension/test/*.test.js
// A churn's held drop (#221 part 3, ext 0.10.0): the drop_first item matched to the drop page,
// the page's checks, the two clicks on a fake drop page built from step 0c's read (2026-10-30: the
// row's button, Yahoo's confirm drawn in place, its submit "Drop <name>"), the landed page's
// answer (errno 933 or the notice, else unconfirmed), the content script on a drop page opened
// with a drop fragment and on the page Yahoo lands on, and the worker's record of a drop. Nothing
// here reaches Yahoo. Fixtures carry Yahoo ids and Yahoo's own words only; the name is made up.
"use strict";
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const vm = require("node:vm");
const D = require("../lib/drop.js");

const DIR = path.join(__dirname, "..");
const SITE = "https://basketball.fantasysports.yahoo.com";
const LEAGUE = "100001";
const TEAM = 7;
const DAY = "2026-10-30";
const HELD = 6219;
const OTHER = 62190;
const ADD = 6038;
const MOVED = 5767;
const ENTRY = `${DAY}:${LEAGUE}:${ADD}:${HELD}`;
const NAME = "Test Player";
const PAGE = `/nba/${LEAGUE}/${TEAM}/dropplayer`;
const DROPPED_ALERTS = `abc123|${JSON.stringify([{ errno: 933, status: 0, params: [` dropped ${NAME}`] }])}`;

/** The due route's drop_first item, and the due answer (GET /seasons/{league}/autopilot/moves/due). */
const item = (over = {}) => ({ entry: ENTRY, player: HELD, slot: "IL", add: ADD, page: `${SITE}${PAGE}`, ...over });
const LIVE = { mode: "live", live: { ok: true, reason: null } };
const due = (over = {}, items = [item()]) => ({
  league: LEAGUE,
  team: TEAM,
  date: DAY,
  mode: "dry_run",
  stop: false,
  reason: null,
  entries: [],
  il_first: [],
  drop_first: items,
  ...over,
});
/** The due answer once the drop landed: the entry due with no drop, behind its IL move. */
const after = (il = true) => ({
  ...due(LIVE, []),
  entries: [{ id: ENTRY, add: ADD, drop: null, basis: "churn", page: `/nba/${LEAGUE}/addplayer?apid=${ADD}` }],
  il_first: il ? [{ entry: ENTRY, player: MOVED, slot: "IL", date: DAY, page: `${SITE}/nba/${LEAGUE}/${TEAM}?date=${DAY}` }] : [],
});

test("the triggers, the drop page and the item for it", () => {
  assert.equal(D.dropTriggerOf("#pickandroll-drop"), "routine");
  assert.equal(D.dropTriggerOf("#pickandroll-drop-late"), "routine_late");
  assert.equal(D.dropTriggerOf("#pickandroll-drop-evening"), "routine_evening");
  assert.equal(D.dropTriggerOf("#pickandroll-drop-panel"), "panel");
  assert.equal(D.dropTriggerOf("#pickandroll-il"), null);
  assert.deepEqual(Object.keys(D.DROP_THEN).sort(), [...new Set(Object.values(D.DROP_TRIGGERS))].sort());
  assert.deepEqual(D.dropPageOf(`${SITE}${PAGE}#pickandroll-drop`), { league: LEAGUE, team: TEAM });
  assert.equal(D.dropPageOf(`${SITE}/nba/${LEAGUE}/${TEAM}`), null);
  assert.equal(D.dropPageOf(`${SITE}/nba/${LEAGUE}/addplayer?apid=${ADD}`), null);
  // One page serves every churn of the league: each visit takes the next not done.
  const two = due({}, [item(), item({ entry: "e2", player: OTHER })]);
  assert.equal(D.dropItemFor(two, PAGE).entry, ENTRY);
  assert.equal(D.dropItemFor(two, `${PAGE}/`, (x) => x.entry === ENTRY).entry, "e2");
  assert.equal(D.dropItemFor(two, PAGE, () => true), null);
  assert.equal(D.dropItemFor(two, `/nba/${LEAGUE}/8/dropplayer`), null);
  // A live drop submitted or sticky that day rules it out; a skip only for the same pass.
  assert.equal(D.ranToday(null, DAY, "live", "routine"), false);
  assert.equal(D.ranToday({ day: DAY, mode: "live", logged: false }, DAY, "live", "routine_late"), true);
  for (const o of D.DROP_STICKS) assert.equal(D.ranToday({ day: DAY, mode: "live", logged: true, outcome: o, trigger: "routine" }, DAY, "live", "routine_late"), true);
  const skipped = { day: DAY, mode: "live", logged: true, outcome: "skipped", trigger: "routine" };
  assert.equal(D.ranToday(skipped, DAY, "live", "routine"), true);
  assert.equal(D.ranToday(skipped, DAY, "live", "routine_late"), false);
  const dry = { day: DAY, mode: "dry_run", logged: true, outcome: "would_drop", trigger: "routine" };
  assert.equal(D.ranToday(dry, DAY, "dry_run", "routine"), true);
  assert.equal(D.ranToday(dry, DAY, "live", "routine"), false);
  assert.equal(D.ranToday({ ...dry, day: "2026-10-29" }, DAY, "dry_run", "routine"), false);
});

test("the next page after the drop: its IL move, else its add page, with the trigger's fragment", () => {
  assert.equal(D.dropNext(after(), ENTRY, "routine_late", SITE), `${SITE}/nba/${LEAGUE}/${TEAM}?date=${DAY}#pickandroll-il-late`);
  assert.equal(D.dropNext(after(false), ENTRY, "panel", SITE), `${SITE}/nba/${LEAGUE}/addplayer?apid=${ADD}#pickandroll-moves-panel`);
  assert.equal(D.dropNext(due(LIVE), ENTRY, "routine", SITE), null);
  assert.deepEqual(D.dropLinks(due(), true), [{ id: ENTRY, href: `${SITE}${PAGE}#pickandroll-drop-panel`, text: `drop: ${HELD} from IL, then its add ${ADD}` }]);
  assert.equal(D.dropLinks(due())[0].text, `${HELD} from IL, then its add ${ADD}`);
});

test("the page's checks: the form at stage 1, his one shown button with his name, nothing ticked", () => {
  const raw = (over = {}) => ({ path: PAGE, form: true, stage: "1", rows: [{ player: String(HELD), name: true, visible: true }, { player: String(OTHER), name: true, visible: true }], ticked: 0, ...over });
  const c = D.readDropPage(raw(), item());
  assert.deepEqual(c, { path: PAGE, form: true, stage: "1", rows: 1, trigger: true, name: true, ticked: 0 });
  assert.equal(D.dropProblem(c), null);
  const problem = (over) => D.dropProblem(D.readDropPage(raw(over), item()));
  assert.equal(problem({ form: false }), "the drop form is not on this page");
  assert.equal(problem({ stage: "2" }), "the drop form is at stage 2, not its first");
  assert.equal(problem({ rows: [] }), "the player is not on this page");
  // The id matched exactly: a longer id holding his is not his row.
  assert.equal(problem({ rows: [{ player: String(OTHER), name: true, visible: true }] }), "the player is not on this page");
  assert.equal(problem({ rows: [{ player: String(HELD), name: true, visible: false }] }), "the player's drop button is not shown");
  assert.equal(problem({ rows: [{ player: String(HELD), name: false, visible: true }] }), "the player's name is not on his row");
  assert.equal(problem({ ticked: 1 }), "a drop box was ticked before the run");
});

/** A fake drop page from step 0c: my rows at stage 1, each with a hidden box, a visible button
 * whose ``data-check-box-value`` is its id and a trailing space, and its name link. The button of
 * ``HELD`` re-renders the form ``after`` looks later as ``confirm`` says: ``ok`` (stage 2, one
 * hidden dpid, "Drop <name>"), ``dpid`` (another id), ``name`` (another name), ``stage`` (stage 1
 * still), ``none`` (never), ``alert`` (Yahoo's alert, no re-render). ``rowName`` is the name the row
 * link shows, ``submitName`` the one the confirm's submit says (#514). */
function dropDom({ confirm = "ok", after = 2, ticked = false, held = HELD, rowName = NAME, submitName = NAME } = {}) {
  const touched = [];
  const attrs = {};
  const field = (name, type, value, extra = {}) => ({ name, type, value: String(value), checked: false, ...extra });
  const shown = () => [{}];
  const link = (id, name) => ({ getAttribute: (a) => (a === "data-ys-playerid" ? String(id) : null), textContent: ` ${name} ` });
  const rowOf = (id, name) => ({ querySelectorAll: (sel) => (sel === D.DROP_NAME ? [link(id, name)] : []) });
  const button = (id, name, onClick) => ({
    getAttribute: (a) => (a === D.DROP_VALUE_ATTR ? `${id} ` : null),
    getClientRects: shown,
    closest: (sel) => (sel === "tr" ? rowOf(id, name) : null),
    click: () => onClick(),
  });
  let looks = null;
  let elements = [field("stage", "hidden", 1), field("stat1", "hidden", "S"), field("dpid", "checkbox", held, { checked: ticked }), field("dpid", "checkbox", OTHER)];
  let buttons;
  let submits = [];
  let text = "Drop Player Cancel";
  const submit = (value) => ({
    getAttribute: (a) => (a === "name" ? D.DROP_SUBMIT_NAME : null),
    value,
    getClientRects: shown,
    click: () => touched.push("click submit"),
  });
  const render = () => {
    buttons = [];
    if (confirm === "stage") return;
    const dpid = confirm === "dpid" ? OTHER : held;
    elements = [field("stage", "hidden", 2), field("stat1", "hidden", "S"), field("dpid", "hidden", dpid)];
    submits = [submit(`Drop ${confirm === "name" ? "Someone Else" : submitName}`)];
    text = `Drop ${NAME} Cancel`;
  };
  buttons = [
    button(held, rowName, () => {
      touched.push("click button");
      if (confirm === "alert") attrs["data-pickandroll-alerts"] = JSON.stringify(["You cannot drop this player."]);
      else if (confirm !== "none") looks = 0;
    }),
    button(OTHER, "Other Player", () => touched.push("click other")),
  ];
  const form = {
    get elements() {
      return elements;
    },
    get textContent() {
      return text;
    },
    querySelectorAll: (sel) => (sel === D.DROP_ROW_BUTTON ? buttons : sel === D.DROP_SUBMIT ? submits : []),
  };
  return {
    touched,
    look() {
      if (looks === null) return;
      looks += 1;
      if (looks === after) render();
    },
    querySelector: (sel) => (sel === D.DROP_FORM ? form : null),
    querySelectorAll: () => [],
    documentElement: { getAttribute: (a) => attrs[a] ?? null, setAttribute: (a, v) => (attrs[a] = v) },
    raw() {
      return {
        path: PAGE,
        form: true,
        stage: elements.filter((e) => e.name === "stage").map((e) => e.value).join(", "),
        rows: buttons.map((b) => ({ player: b.getAttribute(D.DROP_VALUE_ATTR).trim(), name: true, visible: true })),
        ticked: elements.filter((e) => e.name === "dpid" && e.checked).length,
      };
    },
  };
}
const drop = (dom, opts = {}, it = item()) => D.dropPlayer(dom, it, { wait: async () => dom.look(), every: 200, ...opts });

test("the drop: his row's button, then the confirm read as planned, then its one submit", async () => {
  const dom = dropDom();
  const confirms = [];
  const got = await drop(dom, { onConfirm: async (c) => confirms.push(c) > 0 });
  assert.equal(got, null);
  assert.deepEqual(dom.touched, ["click button", "click submit"]);
  assert.deepEqual(confirms, [{ stage: "2", dpid: `hidden=${HELD}`, submit: `Drop ${NAME}`, shown: true, name: true }]);
});

test("the confirm's name matches the row's: NFC on both, and a first initial for the first name (#514)", () => {
  // 252098, 2026-11-20: the row shows the short name, the confirm the full one.
  assert.equal(D.dropNames("Drop Yanic Konan Niederhäuser", "Y. Konan Niederhäuser"), true);
  assert.equal(D.dropNames("Drop Test Player", " Test  Player "), true);
  // The same letters in another Unicode form (NFD on the row, NFC in the submit, and back).
  const nfd = "Yanic Konan Niederha\u0308user";
  assert.equal(D.dropNames("Drop Yanic Konan Niederhäuser", nfd), true);
  assert.equal(D.dropNames(`Drop ${nfd}`, "Y. Konan Niederhäuser"), true);
  // Never another player: another initial, other words after it, a bare initial, no "Drop".
  assert.equal(D.dropNames("Drop Yanic Konan Niederhäuser", "K. Konan Niederhäuser"), false);
  assert.equal(D.dropNames("Drop Yanic Konan Niederhäuser", "Y. Niederhäuser"), false);
  assert.equal(D.dropNames("Drop Yanic Konan Niederhäuser", "Y. Konan Niederhauser"), false);
  assert.equal(D.dropNames("Drop Y Konan Niederhäuser", "Y. Konan Niederhäuser"), false);
  assert.equal(D.dropNames("Drop Y. Konan Niederhäuser", "Yanic Konan Niederhäuser"), false);
  assert.equal(D.dropNames("Yanic Konan Niederhäuser", "Y. Konan Niederhäuser"), false);
  assert.equal(D.dropNames("Drop Someone Else", "Test Player"), false);
  assert.equal(D.dropNames("Drop Test Player", ""), false);
});

test("a row's short name and a confirm's full one: the drop goes through (252098, #514)", async () => {
  const dom = dropDom({ rowName: "Y. Konan Niederhäuser", submitName: "Yanic Konan Niederhäuser" });
  const confirms = [];
  const got = await drop(dom, { onConfirm: async (c) => confirms.push(c) > 0 });
  assert.equal(got, null);
  assert.deepEqual(dom.touched, ["click button", "click submit"]);
  assert.equal(confirms[0].submit, "Drop Yanic Konan Niederhäuser");
  // Another player's full name in the confirm still stops it.
  const other = dropDom({ rowName: "Y. Konan Niederhäuser", submitName: "Kevin Konan Niederhäuser" });
  const no = await drop(other, { cap: 1000 });
  assert.equal(no.outcome, "failed");
  assert.deepEqual(other.touched, ["click button"]);
});

test("anything but the planned confirm stops before the submit, with the page's words", async () => {
  for (const confirm of ["dpid", "name", "stage", "none"]) {
    const dom = dropDom({ confirm });
    const got = await drop(dom, { cap: 1000 });
    assert.equal(got.outcome, "failed", confirm);
    assert.match(got.reason, /^stopped before the submit: the confirm did not show stage 2, dpid 6219 and "Drop Test Player" within 1 s$/);
    assert.ok(got.message, confirm);
    assert.deepEqual(dom.touched, ["click button"], confirm);
  }
  const dom = dropDom({ confirm: "alert" });
  const got = await drop(dom);
  assert.deepEqual([got.outcome, got.reason, dom.touched], ["failed", 'stopped before the submit: Yahoo answered the row\'s button: "You cannot drop this player."', ["click button"]]);
  assert.match(got.message, /^You cannot drop this player\./);
  // Not put on record: no submit.
  const held = dropDom();
  const no = await drop(held, { onConfirm: async () => false });
  assert.deepEqual([no.outcome, no.reason, held.touched], ["skipped", "the drop could not be put on record", ["click button"]]);
});

test("the drop clicks nothing when the page is not as planned", async () => {
  let dom = dropDom({ ticked: true });
  assert.deepEqual([(await drop(dom)).reason, dom.touched], ["a drop box was ticked before the run", []]);
  // A row whose id only begins with his is never his.
  dom = dropDom();
  assert.deepEqual([(await drop(dom, {}, item({ player: 621 }))).reason, dom.touched], ["no single shown drop button for 621 (0 on the page)", []]);
  dom = dropDom();
  assert.deepEqual([(await drop(dom, {}, item({ player: 1 }))).reason, dom.touched], ["no single shown drop button for 1 (0 on the page)", []]);
  const gone = { querySelector: () => null, documentElement: { getAttribute: () => null } };
  assert.equal((await D.dropPlayer(gone, item())).reason, "the drop form is gone");
});

test("only dropPlayer clicks among the drop code: two clicks, no field set, nothing fetched", () => {
  const dropped = D.dropPlayer.toString();
  const src = fs.readFileSync(path.join(DIR, "lib/drop.js"), "utf8").replace(dropped, "");
  assert.ok(!/\.click\(|dispatchEvent|submit\(|requestSubmit/.test(src), "lib/drop.js clicks outside dropPlayer");
  assert.ok(!/\.(value|selectedIndex|checked)\s*=[^=]/.test(src));
  assert.equal(dropped.match(/\.click\(\)/g).length, 2, "the row's button and the confirm's submit");
  assert.ok(!/\.(value|checked|selectedIndex)\s*=[^=]|dispatchEvent|submit\(|fetch\(|XMLHttpRequest|crumb|select/.test(dropped));
  assert.ok(!/\bfetch\(|XMLHttpRequest|DOMParser/.test(fs.readFileSync(path.join(DIR, "lib/drop.js"), "utf8")));
});

test("the landed page: errno 933 or the notice is dropped; anything else unconfirmed, never dropped", () => {
  let got = D.readDropLanded({ path: `/nba/${LEAGUE}/${TEAM}`, alerts: DROPPED_ALERTS, notices: [], shown: false });
  assert.deepEqual(got, { outcome: "dropped", message: `dropped ${NAME}`, landed: { path: `/nba/${LEAGUE}/${TEAM}`, errnos: [933], notice: null, shown: false } });
  got = D.readDropLanded({ alerts: null, notices: [` You have successfully dropped ${NAME} `] });
  assert.deepEqual([got.outcome, got.message], ["dropped", `You have successfully dropped ${NAME}`]);
  got = D.readDropLanded({ alerts: null, notices: [] });
  assert.deepEqual([got.outcome, got.message], ["unconfirmed", null]);
  got = D.readDropLanded({ alerts: `x|${JSON.stringify([{ errno: 12, status: 1, params: ["Something went wrong"] }])}`, notices: [] });
  assert.deepEqual([got.outcome, got.message, got.landed.errnos], ["unconfirmed", "Something went wrong", [12]]);
  assert.deepEqual(D.alertCodes("no bar"), []);
  assert.deepEqual(D.alertCodes("x|not json"), []);
  const record = { day: DAY, entry: ENTRY, player: HELD, trigger: "routine", page: PAGE, controls: { stage: "1" } };
  const run = D.landedDrop(record, D.readDropLanded({ alerts: DROPPED_ALERTS }), "0.10.0");
  assert.deepEqual([run.mode, run.outcome, run.reason, run.entry, run.player, run.extension], ["live", "dropped", null, ENTRY, HELD, "0.10.0"]);
  const unsure = D.landedDrop(record, D.readDropLanded({ alerts: null }));
  assert.deepEqual([unsure.outcome, unsure.reason], ["unconfirmed", "the landed page did not say he was dropped (no errno 933, no notice)"]);
  assert.deepEqual([D.landedDrop(record, null).outcome, D.landedDrop(record, null).reason], ["unconfirmed", "submitted; Yahoo's answer was not read"]);
});

test("the strip's lines", () => {
  const run = D.dropRun({ item: item(), day: DAY, trigger: "routine", mode: "live", outcome: "dropped", message: `You have successfully dropped ${NAME}` });
  assert.equal(D.dropStripText({ run, next: "x" }), `live · dropped ${HELD} · You have successfully dropped ${NAME} · going on`);
  assert.equal(D.dropStripText({ run: { ...run, mode: "dry_run", outcome: "would_drop", message: null } }), `dry run · would drop ${HELD}`);
  assert.equal(D.dropStripText({ browserOff: true }), "off in this browser (options page)");
});

test("the alert recorder: also on the drop page opened with a drop fragment", () => {
  const R = require("../addpage.js");
  assert.deepEqual([...R.DROP_FRAGMENTS].sort(), Object.keys(D.DROP_TRIGGERS).sort());
  const installed = (pathname, hash) => {
    const attrs = {};
    return R.install({ location: { pathname, hash }, alert() {}, document: { documentElement: { getAttribute: (a) => attrs[a] ?? null, setAttribute: (a, v) => (attrs[a] = v) } } });
  };
  for (const hash of Object.keys(D.DROP_TRIGGERS)) assert.equal(installed(PAGE, `#${hash}`), true);
  assert.equal(installed(PAGE, ""), false);
  assert.equal(installed(`/nba/${LEAGUE}/${TEAM}`, "#pickandroll-drop"), false);
});

// ---------------------------------------------------------------- the content script
/** league.js at ``url`` over ``dom`` (a drop page, or a landed page with its notices), a chrome
 * whose worker answers each op with ``answer``. Returns the messages sent, the URLs replaced and
 * assigned, the strip and the clicks. */
async function visit({ url = `${SITE}${PAGE}#pickandroll-drop`, answer, dom = dropDom(), notices = [], ids = [] }) {
  const nodes = {};
  const doc = {
    ...dom,
    querySelectorAll: (sel) => (sel === ".Alert, [role=alert]" ? notices.map((t) => ({ textContent: t })) : []),
    querySelector: (sel) => (sel.startsWith("[data-ys-playerid=") ? (ids.some((id) => sel === `[data-ys-playerid="${id}"]`) ? {} : null) : dom.querySelector(sel)),
    body: { textContent: "" },
    getElementById: (id) => nodes[id] || null,
    createElement: () => ({ style: {}, setAttribute() {}, textContent: "" }),
    documentElement: {
      ...dom.documentElement,
      append: (e) => {
        nodes[e.id] = e;
      },
      cloneNode: () => ({ querySelectorAll: () => [], outerHTML: "<html></html>" }),
    },
  };
  const u = new URL(url);
  const assigned = [];
  const location = { href: u.href, hash: u.hash, pathname: u.pathname, search: u.search, origin: u.origin, assign: (x) => assigned.push(x) };
  const sent = [];
  const replaced = [];
  const timers = [];
  const chrome = {
    runtime: {
      connect: () => ({}),
      getManifest: () => ({ version: "0.10.0" }),
      onMessage: { addListener() {} },
      sendMessage: async (msg) => {
        sent.push({ ...JSON.parse(JSON.stringify(msg)), clicks: dom.touched.length });
        return answer(msg, sent);
      },
    },
  };
  const ctx = vm.createContext({
    chrome,
    location,
    document: doc,
    history: { replaceState: (_s, _t, x) => replaced.push(x) },
    setTimeout: (fn) => {
      if (!ctx.started) timers.push(fn);
      else {
        dom.look();
        fn();
      }
    },
    URL,
    URLSearchParams,
    Date,
    console,
  });
  ctx.window = ctx;
  ctx.globalThis = ctx;
  for (const file of ["lib/league.js", "lib/lineup.js", "lib/moves.js", "lib/startactive.js", "lib/ilmove.js", "lib/drop.js", "lib/claimread.js", "lib/cancel.js", "league.js"]) vm.runInContext(fs.readFileSync(path.join(DIR, file), "utf8"), ctx);
  ctx.started = true;
  for (const fn of timers.splice(0)) await fn();
  return { sent, replaced, assigned, strip: nodes["pickandroll-strip"], touched: dom.touched };
}

/** The worker's answers: the settings, the due route (``d``, then ``next`` once a drop logged),
 * the record on file, a drop put on record (``kept``), the landing record and the log. */
const worker =
  (d = due(), { settings = {}, record = null, kept = true, landing = null, next = after(), steps = {} } = {}) =>
  (msg, sent) => {
    if (msg.op === "settings") return { ok: true, data: { lineup_executor: "on", moves_executor: "on", ...settings } };
    if (msg.op === "moves_landed") return { ok: true, data: null };
    if (msg.op === "drop_landed") return { ok: true, data: landing };
    if (msg.op === "moves_due") return { ok: true, data: sent.some((m) => m.op === "drop_log") ? next : d };
    if (msg.op === "drop_record") return { ok: true, data: record };
    if (msg.op === "drop_dropping") return kept ? { ok: true, data: { kept: true } } : { ok: false, error: "this drop awaits its log" };
    if (msg.op === "drop_log") return { ok: true, data: { at: "x" } };
    if (msg.op === "season_page") return { ok: true, data: { post: { accepted: [] }, follow: null } };
    if (msg.op === "lineup_steps") return { ok: true, data: { page: `${SITE}/nba/${LEAGUE}/${TEAM}?date=${DAY}`, ...steps } };
    return { ok: false, error: `unexpected ${msg.op}` };
  };
const ops = (v) => v.sent.map((m) => m.op);
const logOf = (v) => v.sent.filter((m) => m.op === "drop_log");
const RUN = ["moves_landed", "drop_landed", "cancel_landed", "settings", "moves_due", "drop_record"];

test("a dry run on the drop page logs would_drop and clicks nothing", async () => {
  const v = await visit({ answer: worker() });
  assert.deepEqual(ops(v), [...RUN, "drop_log"]);
  assert.deepEqual(v.replaced, [PAGE]);
  const [{ run }] = logOf(v);
  assert.deepEqual([run.mode, run.trigger, run.outcome, run.entry, run.player, run.page, run.extension], ["dry_run", "routine", "would_drop", ENTRY, HELD, PAGE, "0.10.0"]);
  assert.deepEqual(run.controls, { path: PAGE, form: true, stage: "1", rows: 1, trigger: true, name: true, ticked: 0 });
  assert.deepEqual([v.touched, v.assigned], [[], []]);
  assert.equal(v.strip.textContent, `pickandroll held drop: dry run · would drop ${HELD}`);
  // A live league whose guard refuses is a dry run that says why.
  const refused = await visit({ answer: worker(due({ mode: "live", live: { ok: false, reason: "the bar is red" } })) });
  assert.deepEqual([logOf(refused)[0].run.mode, logOf(refused)[0].run.reason, refused.touched], ["dry_run", "live refused: the bar is red", []]);
});

test("a live drop is put on record before its submit, and its submit is the last thing the page does", async () => {
  const v = await visit({ answer: worker(due(LIVE)) });
  assert.deepEqual(ops(v), [...RUN, "drop_dropping"]);
  const put = v.sent.find((m) => m.op === "drop_dropping");
  assert.deepEqual([put.clicks, put.record.entry, put.record.player, put.record.trigger, put.record.page], [1, ENTRY, HELD, "routine", PAGE]);
  assert.deepEqual(put.record.controls.confirm, { stage: "2", dpid: `hidden=${HELD}`, submit: `Drop ${NAME}`, shown: true, name: true });
  assert.deepEqual(v.touched, ["click button", "click submit"]);
  assert.equal(logOf(v).length, 0);
  assert.equal(v.strip.textContent, `pickandroll held drop: live · drop of ${HELD} submitted: reading Yahoo's answer…`);
  // Not put on record: skipped, no submit.
  const no = await visit({ answer: worker(due(LIVE), { kept: false }) });
  assert.deepEqual([logOf(no)[0].run.outcome, logOf(no)[0].run.reason, no.touched], ["skipped", "the drop could not be put on record: this drop awaits its log", ["click button"]]);
  // A confirm not as planned: failed, its words logged, no submit.
  const off = await visit({ answer: worker(due(LIVE)), dom: dropDom({ confirm: "dpid" }) });
  const [{ run }] = logOf(off);
  assert.deepEqual([run.mode, run.outcome, off.touched, off.assigned], ["live", "failed", ["click button"], []]);
  assert.match(run.reason, /^stopped before the submit: the confirm did not show/);
  assert.equal(run.controls.confirm.dpid, `hidden=${OTHER}`);
});

test("a drop on record or done today, STOP, no item and the brake click nothing", async () => {
  // Dropped live today: not taken again.
  let v = await visit({ answer: worker(due(LIVE), { record: { day: DAY, mode: "live", logged: true, outcome: "dropped", trigger: "routine" } }) });
  assert.deepEqual([ops(v), v.touched], [RUN, []]);
  assert.equal(v.strip.textContent, "pickandroll held drop: no held drop due on this page");
  // A submit on record past its landing whose run never came: logged unconfirmed first, then not taken.
  const stale = { day: DAY, entry: ENTRY, player: HELD, mode: "live", trigger: "routine", page: PAGE, logged: false, at: Date.now() - D.DROP_LANDING_MS - 1 };
  let reads = 0;
  const answer = worker(due(LIVE));
  v = await visit({ answer: (msg, sent) => (msg.op === "drop_record" ? { ok: true, data: reads++ ? { ...stale, logged: true, outcome: "unconfirmed" } : stale } : answer(msg, sent)) });
  assert.deepEqual([logOf(v)[0].run.outcome, logOf(v)[0].run.reason, v.touched], ["unconfirmed", "submitted; Yahoo's answer was not read", []]);
  // STOP: the run says it stopped.
  v = await visit({ answer: worker(due({ ...LIVE, stop: true, reason: "STOP is on" })) });
  assert.deepEqual([logOf(v)[0].run.outcome, logOf(v)[0].run.entry, v.touched], ["stopped", null, []]);
  // Off in this browser, and off in the league.
  v = await visit({ answer: worker(due(LIVE), { settings: { moves_executor: "off" } }) });
  assert.deepEqual([ops(v), v.touched], [["moves_landed", "drop_landed", "cancel_landed", "settings"], []]);
  v = await visit({ answer: worker(due({ mode: "off" })) });
  assert.deepEqual([ops(v).includes("drop_log"), v.touched], [false, []]);
  // No fragment: a plain visit of the drop page does nothing.
  v = await visit({ url: `${SITE}${PAGE}`, answer: worker(due(LIVE)) });
  assert.deepEqual([ops(v), v.touched], [["moves_landed", "drop_landed", "cancel_landed"], []]);
});

test("the page Yahoo lands on logs the drop and goes on to its IL move or add page", async () => {
  const landing = { day: DAY, entry: ENTRY, player: HELD, trigger: "routine_late", page: PAGE, controls: { stage: "1" }, league: LEAGUE, at: Date.now() };
  const landedUrl = `${SITE}/nba/${LEAGUE}/${TEAM}?date=${DAY}&st_pids=${HELD}&_global_alerts=${encodeURIComponent(DROPPED_ALERTS)}`;
  let v = await visit({ url: landedUrl, answer: worker(due(LIVE), { landing }) });
  assert.deepEqual(ops(v), ["moves_landed", "drop_landed", "drop_log", "moves_due"]);
  let [{ run }] = logOf(v);
  assert.deepEqual([run.mode, run.trigger, run.outcome, run.message, run.landed.errnos], ["live", "routine_late", "dropped", `dropped ${NAME}`, [933]]);
  assert.deepEqual(v.assigned, [`${SITE}/nba/${LEAGUE}/${TEAM}?date=${DAY}#pickandroll-il-late`]);
  // No IL move behind it: the add page.
  v = await visit({ url: landedUrl, answer: worker(due(LIVE), { landing, next: after(false) }) });
  assert.deepEqual(v.assigned, [`${SITE}/nba/${LEAGUE}/addplayer?apid=${ADD}#pickandroll-moves-late`]);
  // The notice alone says it too.
  v = await visit({ url: `${SITE}/nba/${LEAGUE}/${TEAM}`, answer: worker(due(LIVE), { landing }), notices: [`You have successfully dropped ${NAME}`] });
  assert.equal(logOf(v)[0].run.outcome, "dropped");
  // Neither: unconfirmed, logged, and nothing follows.
  v = await visit({ url: `${SITE}/nba/${LEAGUE}/${TEAM}`, answer: worker(due(LIVE), { landing }), ids: [HELD] });
  [{ run }] = logOf(v);
  assert.deepEqual([run.outcome, run.landed.shown, v.assigned], ["unconfirmed", true, []]);
  assert.deepEqual(ops(v).slice(0, 3), ["moves_landed", "drop_landed", "drop_log"]);
});

// ---------------------------------------------------------------- the worker
function loadWorker() {
  const store = new Map();
  const listeners = [];
  const fetches = [];
  const chrome = {
    runtime: { onMessage: { addListener: (fn) => listeners.push(fn) }, onConnect: { addListener() {} }, onInstalled: { addListener() {} }, onStartup: { addListener() {} }, getManifest: () => ({ version: "0.10.0" }) },
    sidePanel: { setPanelBehavior: async () => {} },
    storage: {
      local: {
        get: async (k) => (k === null ? Object.fromEntries(store) : Object.fromEntries((Array.isArray(k) ? k : [k]).filter((x) => store.has(x)).map((x) => [x, store.get(x)]))),
        set: async (o) => Object.entries(o).forEach(([k, v]) => store.set(k, v)),
        remove: async (k) => (Array.isArray(k) ? k : [k]).forEach((x) => store.delete(x)),
      },
      session: { get: async () => ({}), set: async () => {}, remove: async () => {} },
    },
  };
  let status = 200;
  const fetch = async (url, init) => {
    fetches.push({ url, body: init.body ? JSON.parse(init.body) : null });
    return { ok: status < 400, status, text: async () => JSON.stringify(status < 400 ? { at: "x" } : { detail: "refused" }) };
  };
  const ctx = vm.createContext({ chrome, fetch, AbortController, setTimeout, clearTimeout, console, URL });
  ctx.self = ctx;
  ctx.importScripts = (...files) => {
    for (const f of files) vm.runInContext(fs.readFileSync(path.join(DIR, f), "utf8"), ctx);
  };
  vm.runInContext(fs.readFileSync(path.join(DIR, "worker.js"), "utf8"), ctx);
  const send = (msg, tab = 1) =>
    new Promise((resolve) => {
      const reply = (r) => resolve(JSON.parse(JSON.stringify(r)));
      for (const fn of listeners) if (fn(msg, { tab: { id: tab } }, reply) === true) return;
      resolve(undefined);
    });
  return { send, store, fetches, refuse: () => (status = 409) };
}

test("the worker keeps one drop on record: never submitted twice, logged once, read on landing", async () => {
  const w = loadWorker();
  const record = { day: DAY, entry: ENTRY, player: HELD, trigger: "routine", page: PAGE };
  assert.deepEqual((await w.send({ op: "drop_dropping", league: LEAGUE, record })).data, { kept: true });
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record })).error, "this drop awaits its log");
  // Its landing: this tab's, this league's, not another's.
  assert.equal((await w.send({ op: "drop_landed", league: LEAGUE })).data.entry, ENTRY);
  assert.equal((await w.send({ op: "drop_landed", league: LEAGUE }, 8)).data, null);
  assert.equal((await w.send({ op: "drop_landed", league: "100009" })).data, null);
  const run = D.dropRun({ item: item(), day: DAY, trigger: "routine", mode: "live", outcome: "dropped" });
  assert.equal((await w.send({ op: "drop_log", league: LEAGUE, run })).ok, true);
  assert.equal(w.fetches.at(-1).url, `http://localhost:8000/seasons/${LEAGUE}/autopilot/drop`);
  const kept = (await w.send({ op: "drop_record", league: LEAGUE, entry: ENTRY })).data;
  assert.deepEqual([kept.logged, kept.outcome, kept.mode, kept.trigger], [true, "dropped", "live", "routine"]);
  assert.equal((await w.send({ op: "drop_landed", league: LEAGUE })).data, null);
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record })).error, "this drop is dropped today");
  // A live skip earlier that day does not stop a later submit; a refusal of a submitted drop ends it.
  const w2 = loadWorker();
  await w2.send({ op: "drop_log", league: LEAGUE, run: { ...run, outcome: "skipped" } });
  assert.deepEqual((await w2.send({ op: "drop_dropping", league: LEAGUE, record })).data, { kept: true });
  w2.refuse();
  assert.equal((await w2.send({ op: "drop_log", league: LEAGUE, run })).ok, false);
  const ended = (await w2.send({ op: "drop_record", league: LEAGUE, entry: ENTRY })).data;
  assert.deepEqual([ended.logged, ended.refused], [true, "refused"]);
});

test("a comeback's drop on record in one league never holds the same player's comeback in another (#346)", async () => {
  // 2026-11-09: 31153 dropped for comeback:6038 at 11:31Z; 258332's drop page then found no drop
  // due, logged nothing, and its chain logged nothing_to_do.
  const w = loadWorker();
  const record = { day: DAY, entry: "comeback:5", player: HELD, trigger: "routine", page: PAGE };
  assert.deepEqual((await w.send({ op: "drop_dropping", league: "100009", record })).data, { kept: true });
  const run = D.dropRun({ item: { ...item(), entry: "comeback:5" }, day: DAY, trigger: "routine", mode: "live", outcome: "dropped" });
  assert.equal((await w.send({ op: "drop_log", league: "100009", run })).ok, true);
  assert.equal((await w.send({ op: "drop_record", league: "100009", entry: "comeback:5" })).data.outcome, "dropped");
  // This league: nothing on record, so the drop is due and goes on record.
  assert.equal((await w.send({ op: "drop_record", league: LEAGUE, entry: "comeback:5" })).data, null);
  assert.equal(D.ranToday(null, DAY, "live", "routine"), false);
  assert.deepEqual((await w.send({ op: "drop_dropping", league: LEAGUE, record })).data, { kept: true });
  assert.deepEqual([...w.store.keys()].filter((k) => k.startsWith("held_drop:")).sort(), [`held_drop:${LEAGUE}:comeback:5`, "held_drop:100009:comeback:5"]);
});

test("a drop on record under the old key (before 0.11.9) still holds its own league, and moves to the new key when logged (#346)", async () => {
  const w = loadWorker();
  const old = { day: DAY, entry: ENTRY, player: HELD, trigger: "routine", page: PAGE, mode: "live", league: LEAGUE, logged: true, outcome: "dropped", at: Date.now() };
  w.store.set(`held_drop:${ENTRY}`, old);
  assert.equal((await w.send({ op: "drop_record", league: LEAGUE, entry: ENTRY })).data.outcome, "dropped");
  assert.equal((await w.send({ op: "drop_record", league: "100009", entry: ENTRY })).data, null);
  const record = { day: DAY, entry: ENTRY, player: HELD, trigger: "routine", page: PAGE };
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record })).error, "this drop is dropped today");
  // Another league ignores it: its own drop is due and goes on record under its own key.
  assert.deepEqual((await w.send({ op: "drop_dropping", league: "100009", record })).data, { kept: true });
  assert.equal(w.store.get(`held_drop:${ENTRY}`).league, LEAGUE);
  assert.equal(w.store.has(`held_drop:100009:${ENTRY}`), true);
  // One submitted before the upgrade and not logged: the landing logs it under the league's key.
  w.store.set(`held_drop:${ENTRY}`, { ...old, logged: false, outcome: undefined, tab: 1 });
  assert.equal((await w.send({ op: "drop_landed", league: LEAGUE })).data.entry, ENTRY);
  const run = D.dropRun({ item: item(), day: DAY, trigger: "routine", mode: "live", outcome: "dropped" });
  assert.equal((await w.send({ op: "drop_log", league: LEAGUE, run })).ok, true);
  assert.equal(w.store.has(`held_drop:${ENTRY}`), false);
  assert.equal(w.store.get(`held_drop:${LEAGUE}:${ENTRY}`).logged, true);
  assert.equal((await w.send({ op: "drop_landed", league: LEAGUE })).data, null);
});

// ---------------------------------------------------------------- a comeback's chain (#318)
const TEAM_PAGE = `/nba/${LEAGUE}/${TEAM}`;
const DATED = `${SITE}${TEAM_PAGE}?date=${DAY}`;
/** Today's steps with a comeback at its drop: the chain's drop page takes its item from them. */
const COMEBACK_ROW = { player: 5, drop: HELD, entry: "comeback:5", stage: "drop" };
const chainSteps = (rows = [COMEBACK_ROW], over = {}) => ({ mode: "live", live: { ok: true, reason: null }, drop_page: `${SITE}${PAGE}`, back: `${SITE}${TEAM_PAGE}`, comebacks: rows, ...over });
const chainUrl = `${SITE}${PAGE}#pickandroll-drop-comeback`;
const landing = (over = {}) => ({ day: DAY, entry: "comeback:5", player: HELD, trigger: "routine", page: PAGE, back: `${SITE}${TEAM_PAGE}`, mode: "live", ...over });

test("a comeback's drop comes from today's steps, read fresh, with its way back on record before the submit", async () => {
  const v = await visit({ url: chainUrl, answer: worker(due(LIVE, []), { steps: chainSteps() }) });
  const put = v.sent.find((m) => m.op === "drop_dropping");
  assert.deepEqual([put.record.entry, put.record.player, put.record.trigger, put.record.back], ["comeback:5", HELD, "routine", `${SITE}${TEAM_PAGE}`]);
  // The steps were read before the first click, and only then.
  const read = v.sent.find((m) => m.op === "lineup_steps");
  assert.equal(read.date, undefined);
  assert.equal(read.clicks, 0);
  assert.ok(v.touched.length > 0);
  // The submit waits for Yahoo's answer: the tab goes nowhere itself.
  assert.deepEqual(v.assigned, []);
});

test("a drop page the chain opened goes on to the pass's lineup run when it makes no drop", async () => {
  // Nothing due on it.
  let v = await visit({ url: chainUrl, answer: worker(due({}, [])) });
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
  // A page it cannot use: logged, skipped.
  v = await visit({ url: `${SITE}${PAGE}#pickandroll-drop-comeback-late`, answer: worker(due({}, []), { steps: chainSteps() }), dom: dropDom({ held: HELD + 1 }) });
  assert.equal(logOf(v)[0].run.outcome, "skipped");
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-late-chain`]);
  assert.deepEqual(v.touched, []);
});

test("a gate shut on the steps clicks nothing: protected, an unread keep rule, a game begun are not offered", async () => {
  for (const rows of [[], [{ ...COMEBACK_ROW, stage: "move" }]]) {
    const v = await visit({ url: chainUrl, answer: worker(due(LIVE, []), { steps: chainSteps(rows) }) });
    assert.deepEqual(v.touched, []);
    assert.ok(!v.sent.some((m) => m.op === "drop_dropping"));
    assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
  }
});

test("the moves switch's own gate holds the chain's drop: a dry run clicks nothing, a lineup not live offers none", async () => {
  let v = await visit({ url: chainUrl, answer: worker(due({ mode: "dry_run" }, []), { steps: chainSteps() }) });
  assert.equal(logOf(v)[0].run.outcome, "would_drop");
  assert.deepEqual(v.touched, []);
  v = await visit({ url: chainUrl, answer: worker(due({ mode: "live", live: { ok: false, reason: "guard" } }, []), { steps: chainSteps() }) });
  assert.equal(logOf(v)[0].run.mode, "dry_run");
  assert.deepEqual(v.touched, []);
  v = await visit({ url: chainUrl, answer: worker(due(LIVE, []), { steps: chainSteps(undefined, { mode: "dry_run" }) }) });
  assert.deepEqual(v.touched, []);
  v = await visit({ url: chainUrl, answer: worker(due({ mode: "off" }, []), { steps: chainSteps() }) });
  assert.deepEqual(v.touched, []);
});

test("under STOP a chain's drop page stops there", async () => {
  const v = await visit({ url: chainUrl, answer: worker(due({ stop: true, reason: "STOP is on" }, []), { steps: chainSteps() }) });
  assert.equal(logOf(v)[0].run.outcome, "stopped");
  assert.deepEqual(v.touched, []);
  assert.deepEqual(v.assigned, []);
});

test("only the chain's page takes a comeback's drop: a moves pass finds none on the steps' list", async () => {
  const v = await visit({ answer: worker(due(LIVE, []), { steps: chainSteps() }) });
  assert.ok(!v.sent.some((m) => m.op === "drop_dropping" || m.op === "lineup_steps"));
  assert.deepEqual(v.touched, []);
});

test("a landed comeback drop goes back to today's dated page for his move, whose fresh read confirms it", async () => {
  const dropped = await visit({
    url: `${SITE}${TEAM_PAGE}?_global_alerts=${D.DROP_ERRNO}`,
    answer: worker(due(), { landing: landing() }),
    notices: ["You have successfully dropped him"],
  });
  assert.equal(logOf(dropped)[0].run.outcome, "dropped");
  assert.deepEqual(dropped.assigned, [`${DATED}#pickandroll-lineup`]);
  const late = await visit({
    url: `${SITE}${TEAM_PAGE}?_global_alerts=${D.DROP_ERRNO}`,
    answer: worker(due(), { landing: landing({ trigger: "routine_late" }) }),
    notices: ["You have successfully dropped him"],
  });
  assert.deepEqual(late.assigned, [`${DATED}#pickandroll-lineup-late`]);
});

test("a drop of the player himself leaves no move: on to the press", async () => {
  const v = await visit({
    url: `${SITE}${TEAM_PAGE}?_global_alerts=${D.DROP_ERRNO}`,
    answer: worker(due(), { landing: landing({ entry: `comeback:${HELD}` }) }),
    notices: ["You have successfully dropped him"],
  });
  assert.deepEqual(v.assigned, [`${SITE}${TEAM_PAGE}#pickandroll-start-active-comeback`]);
});

test("a drop Yahoo refuses logs failed with its words, no move, and the pass's lineup run comes from a fresh load", async () => {
  const words = "Error #845: you must move a player first";
  const v = await visit({ url: `${SITE}${PAGE}`, answer: worker(due(), { landing: landing({ trigger: "routine_late" }) }), notices: [words], ids: [HELD] });
  const { run } = logOf(v)[0];
  assert.deepEqual([run.outcome, run.message, run.entry], ["failed", words, "comeback:5"]);
  assert.match(run.reason, /Error #845/);
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-late-chain`]);
});

test("a confirm Yahoo refuses at the row's button logs failed and goes on to the lineup run: no submit", async () => {
  const v = await visit({ url: chainUrl, answer: worker(due(LIVE, []), { steps: chainSteps() }), dom: dropDom({ confirm: "alert" }) });
  assert.equal(logOf(v)[0].run.outcome, "failed");
  assert.match(logOf(v)[0].run.reason, /You cannot drop this player/);
  assert.ok(!v.sent.some((m) => m.op === "drop_dropping"));
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
});

test("a landing with no word of a drop is unread: no move on it, and the pass's lineup run goes on", async () => {
  const v = await visit({ url: `${SITE}${PAGE}`, answer: worker(due(), { landing: landing() }), notices: ["Something"], ids: [HELD] });
  assert.equal(logOf(v)[0].run.outcome, "unconfirmed");
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
});

test("a landed drop the API would not log still ends in the pass's lineup run, never the move", async () => {
  const base = worker(due(), { landing: landing() });
  const answer = (msg, sent) => (msg.op === "drop_log" ? { ok: false, error: "409" } : base(msg, sent));
  const v = await visit({ url: `${SITE}${TEAM_PAGE}?_global_alerts=${D.DROP_ERRNO}`, answer, notices: ["You have successfully dropped him"] });
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
});

test("only Yahoo's error number reads as a refusal: anything else stays unconfirmed", () => {
  for (const notice of ["Error #160", "error 845", "Error #845: over the limit"]) assert.equal(D.readDropLanded({ alerts: null, notices: [notice] }).outcome, "failed");
  assert.equal(D.readDropLanded({ alerts: `x|${JSON.stringify([{ errno: 160, params: ["Error #160"] }])}`, notices: [] }).outcome, "failed");
  assert.equal(D.readDropLanded({ alerts: null, notices: ["Saved"] }).outcome, "unconfirmed");
  // The drop's own words win.
  assert.equal(D.readDropLanded({ alerts: null, notices: ["Error #1 elsewhere", "You have successfully dropped him"] }).outcome, "dropped");
});

test("a comeback's drop that landed holds all day; one refused or unread holds its pass only", () => {
  const rec = (outcome, over = {}) => ({ entry: "comeback:5", day: DAY, mode: "live", logged: true, outcome, trigger: "routine", ...over });
  assert.equal(D.ranToday(rec("dropped"), DAY, "live", "routine_late"), true);
  for (const outcome of ["failed", "unconfirmed"]) {
    assert.equal(D.ranToday(rec(outcome), DAY, "live", "routine"), true);
    assert.equal(D.ranToday(rec(outcome), DAY, "live", "routine_late"), false);
  }
  // Submitted with no answer yet: nothing goes again.
  assert.equal(D.ranToday(rec(undefined, { logged: false }), DAY, "live", "routine_late"), true);
  // A churn's stays as it was: sticky all day.
  assert.equal(D.ranToday(rec("failed", { entry: ENTRY }), DAY, "live", "routine_late"), true);
});

test("no second drop of a comeback in the browser: a landed one is refused by its record on any pass", async () => {
  const landedDrop = { entry: "comeback:5", day: DAY, mode: "live", logged: true, outcome: "dropped", trigger: "routine" };
  for (const url of [chainUrl, `${SITE}${PAGE}#pickandroll-drop-comeback-late`]) {
    const v = await visit({ url, answer: worker(due(LIVE, []), { steps: chainSteps(), record: landedDrop }) });
    assert.deepEqual(v.touched, []);
    assert.ok(!v.sent.some((m) => m.op === "drop_dropping"));
  }
});

test("a later pass retries a refused comeback drop; the same pass does not", async () => {
  const refused = { entry: "comeback:5", day: DAY, mode: "live", logged: true, outcome: "failed", trigger: "routine" };
  let v = await visit({ url: chainUrl, answer: worker(due(LIVE, []), { steps: chainSteps(), record: refused }) });
  assert.deepEqual(v.touched, []);
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-chain`]);
  v = await visit({ url: `${SITE}${PAGE}#pickandroll-drop-comeback-late`, answer: worker(due(LIVE, []), { steps: chainSteps(), record: refused }) });
  assert.ok(v.sent.some((m) => m.op === "drop_dropping"));
});

test("the worker's guard: a comeback's refused drop goes again on a later pass, never one that landed, and never the same pass", async () => {
  const w = loadWorker();
  const entry = "comeback:5";
  const record = (trigger) => ({ day: DAY, entry, player: HELD, trigger, page: PAGE, back: "b" });
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record: record("routine") })).ok, true);
  const run = (outcome, trigger) => ({ day: DAY, mode: "live", trigger, outcome, entry, player: HELD });
  assert.equal((await w.send({ op: "drop_log", league: LEAGUE, run: run("failed", "routine") })).ok, true);
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record: record("routine") })).error, "this drop is failed today");
  assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record: record("routine_late") })).ok, true);
  assert.equal((await w.send({ op: "drop_log", league: LEAGUE, run: run("dropped", "routine_late") })).ok, true);
  for (const t of ["routine", "routine_late"]) assert.equal((await w.send({ op: "drop_dropping", league: LEAGUE, record: record(t) })).error, "this drop is dropped today");
});

// ---------------------------------------------------------------- an approved request (#565)
const RID = "0a1b2c3d";
const approvedUrl = `${SITE}${PAGE}#pickandroll-drop-approved@${RID}`;

test("an approved drop takes its item, day and mode from the request's steps, never the moves executor (#565)", async () => {
  const v = await visit({ url: approvedUrl, answer: worker(due({ mode: "off" }, []), { steps: chainSteps(undefined, { date: DAY }) }) });
  const { record } = v.sent.find((m) => m.op === "drop_dropping");
  assert.deepEqual([record.entry, record.player, record.trigger, record.slate, record.day], ["comeback:5", HELD, "routine_approved", RID, DAY]);
  assert.ok(!v.sent.some((m) => m.op === "moves_due"));
  assert.deepEqual([...new Set(v.sent.filter((m) => m.op === "lineup_steps").map((m) => m.approval))], [RID]);
  assert.deepEqual(v.assigned, []);
});

test("a request that does not hold drops nobody and goes nowhere (#565)", async () => {
  for (const over of [{ mode: "off", reason: "not approved" }, { mode: "off", stop: true, reason: "STOP is on" }]) {
    const v = await visit({ url: approvedUrl, answer: worker(due(LIVE, []), { steps: chainSteps(undefined, { date: DAY, ...over }) }) });
    assert.deepEqual([v.touched, v.assigned], [[], []]);
    assert.ok(!v.sent.some((m) => m.op === "drop_dropping" || m.op === "drop_log"));
  }
  // Without an id the steps are asked with none: the API refuses them.
  const v = await visit({ url: `${SITE}${PAGE}#pickandroll-drop-approved`, answer: worker(due(LIVE, []), { steps: chainSteps(undefined, { mode: "off" }) }) });
  assert.equal(v.sent.find((m) => m.op === "lineup_steps").approval, "");
  assert.deepEqual(v.touched, []);
});

test("an approved drop that landed goes back to the dated page with the request's id (#565)", async () => {
  const v = await visit({
    url: `${SITE}${TEAM_PAGE}?_global_alerts=${D.DROP_ERRNO}`,
    answer: worker(due(), { landing: landing({ trigger: "routine_approved", slate: RID }) }),
    notices: ["You have successfully dropped Player A"],
  });
  assert.deepEqual(v.assigned, [`${DATED}#pickandroll-lineup-approved@${RID}`]);
  assert.equal(v.sent.find((m) => m.op === "lineup_steps").approval, RID);
});

test("an approved drop that was skipped is tried again; one that landed, was refused or unread is not (#565)", () => {
  const record = { day: DAY, mode: "live", trigger: "routine_approved", entry: "comeback:5", logged: true, outcome: "skipped" };
  assert.equal(D.ranToday(record, DAY, "live", "routine_approved"), false);
  for (const outcome of ["dropped", "failed", "unconfirmed"]) assert.equal(D.ranToday({ ...record, outcome }, DAY, "live", "routine_approved"), true);
  assert.equal(D.ranToday({ ...record, logged: false }, DAY, "live", "routine_approved"), true);
});

test("nothing in the queue follows an approved drop (#565)", () => {
  const d = { il_first: [{ entry: ENTRY, page: `/nba/${LEAGUE}/${TEAM}` }], entries: [] };
  assert.ok(D.dropNext(d, ENTRY, "routine"));
  assert.equal(D.dropNext(d, ENTRY, "routine_approved"), null);
});
