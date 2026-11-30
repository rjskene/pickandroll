// SEASON SIM (#172, PR runs view): the lab's Runs tab driven with a stub DOM, for
// tests/sim/test_lab_runs.py. Usage: node lab_runs_harness.js RUNS_JS MODEL_JSON VIEWS_JSON [mode]
// VIEWS_JSON maps a screen's folder to its live view (/api/screen/<folder>); any other name is
// not found. Prints one JSON object. Without a mode: the tab's HTML for every run as it opens
// (pages), and for every test of every screen opened by its address (tests, by run/key); and any
// exception. With "jumps": what the keys and the hash did (each step's result and the tab's state
// after it), what a poll, a step of the playback and a jump did to the test in view, and what a
// model with no road draws. With "outcomes" and picks (run/key ...): each screen on every
// outcome through the hash, what the outcome switch did to the hash, and the page with each pick
// in view. With "show": where a pick puts the page, by a stub's rectangles. With "live" (the
// old Screen tab's cases): the poll's period, the story at its start, at its end, played back
// and at now, and what a poll that fails or finds no screen does.
"use strict";
const fs = require("fs");
const [runsJs, modelF, viewsF, mode, ...picks] = process.argv.slice(2);
const model = JSON.parse(fs.readFileSync(modelF, "utf8"));
const views = JSON.parse(fs.readFileSync(viewsF, "utf8"));
const out = { pages: {}, tests: {}, problems: [] };
const els = {};
const get = (id) => (els[id] = els[id] || el(id));
// An element: its HTML, a count of the times it was drawn whole, the listeners it was given,
// and a search that finds a part by its id when its HTML holds that part (the root's).
function el(id) {
  const e = { id, value: "", textContent: "", className: "", style: {}, html: "", sets: 0, on: {} };
  Object.defineProperty(e, "innerHTML", { get() { return this.html; }, set(v) { this.html = v; this.sets += 1; } });
  e.addEventListener = (type, f) => { (e.on[type] = e.on[type] || []).push(f); };
  e.querySelector = (sel) => {
    const m = /^\[id="([^"]+)"\]$/.exec(sel);
    return m && e.html.includes(`id="${m[1]}"`) ? get(m[1]) : null;
  };
  e.querySelectorAll = () => [];
  e.contains = () => false;
  return e;
}
global.document = { getElementById: get, visibilityState: "visible", addEventListener() {} };
global.window = { scrollY: 0, scrollTo() {}, addEventListener() {} };
global.location = { hash: "", search: "" };
global.history = { replaceState(_a, _b, h) { location.hash = h; } };
const polls = [], periods = [];
global.setInterval = (f, ms) => { polls.push(f); periods.push(ms); return polls.length; };
global.clearInterval = (n) => { if (n) polls[n - 1] = null; };
global.fetch = (url) => {
  const v = views[decodeURIComponent(String(url).replace("/api/screen/", ""))];
  return Promise.resolve(v ? { ok: true, json: () => Promise.resolve(v) } : { ok: false, status: 404 });
};
const tick = () => new Promise((r) => setTimeout(r, 0));
// Every test a screen's board shows, in reading order (as runs.js reads it).
const testsOf = (b) => {
  const P = b.played;
  if (b.kind === "tune") return [];
  if (b.kind === "situation") return P.lines.flatMap((l) => [l.static].concat(P.columns.map((c) => l.cells[c.axis + "." + c.situation]))).filter(Boolean);
  return (P.groups || []).flatMap((g) => g.marks).concat(P.engine ? [P.engine] : []);
};
const open = async (RV, root, hash) => { location.hash = hash; await RV.mount(root, model); await tick(); };

// Every run as it opens, and every test of every screen through its address.
async function pages(RV, root) {
  out.state = {};
  for (const [run, b] of Object.entries(model.road.boards)) {
    try { await open(RV, root, `#runs/${encodeURIComponent(run)}`); } catch (e) { out.problems.push(`${run}: ${e.stack}`); continue; }
    out.pages[run] = root.html;
    out.state[run] = RV.state();
    for (const m of testsOf(b)) {
      const where = `${run}/${m.key}`;
      try { await open(RV, root, `#runs/${encodeURIComponent(run)}/${b.played.measure}/${encodeURIComponent(m.key)}`); } catch (e) { out.problems.push(`${where}: ${e.stack}`); continue; }
      if (RV.state().pick !== m.key) out.problems.push(`${where}: the address did not put it in view`);
      out.tests[where] = root.html;
    }
  }
}

// The keys and the hash: each step's name, what key() or act() answered, and the state after.
async function jumps(RV, root) {
  const steps = [];
  const W = model.road.walk;
  const note = (name, did) => steps.push(Object.assign({ name, did: did === undefined ? null : did, hash: location.hash, test: get("rv-test").html || null }, RV.state()));
  const press = (name, key, more) => note(name, RV.key(Object.assign({ key, target: { tagName: "BODY" } }, more || {})));
  const at = async (name, hash) => { await open(RV, root, hash); get("rv-test").html = ""; note(name); };
  await at("no run named", "#runs");
  await at("a hash", `#runs/${encodeURIComponent(W[0])}`);
  press("left at the start", "ArrowLeft");
  for (let i = 1; i < W.length; i++) press(`right ${i}`, "ArrowRight");
  press("right at the end", "ArrowRight");
  press("left", "ArrowLeft");
  for (const m of ["altKey", "ctrlKey", "metaKey", "shiftKey"]) press(`left with ${m}`, "ArrowLeft", { [m]: true });
  press("left from a field", "ArrowLeft", { target: { tagName: "INPUT" } });
  for (const k of ["1", "2", "3", "Escape"]) press(`key ${k}`, k);
  const screenRun = W.find((r) => model.road.boards[r].kind !== "tune");
  await at("a screen", `#runs/${encodeURIComponent(screenRun)}`);
  press("up at the first test", "ArrowUp");
  press("down", "ArrowDown");
  press("down again", "ArrowDown");
  press("up", "ArrowUp");
  const tests = testsOf(model.road.boards[screenRun]).filter((m) => m.test);
  const last = tests[tests.length - 1];
  note("the last test clicked", RV.act("row", last.key));
  press("down at the last test", "ArrowDown");
  note("the button before", RV.act("test", -1));
  note("a key no test has", RV.act("row", "no-such-test"));
  const tuneRun = W.find((r) => model.road.boards[r].kind === "tune");
  await at("a tune", `#runs/${encodeURIComponent(tuneRun)}`);
  press("down on a tune", "ArrowDown");
  const sit = W.find((r) => model.road.boards[r].kind === "situation");
  const sitTests = testsOf(model.road.boards[sit]);
  const third = sitTests.filter((m) => m.test)[2];
  await at("an address with a test", `#runs/${encodeURIComponent(sit)}/title/${encodeURIComponent(third.key)}`);
  await at("an old panel address", `#runs/${encodeURIComponent(screenRun)}/read`);
  await at("an old panel address with an outcome", `#runs/${encodeURIComponent(screenRun)}/played/rank`);
  await at("an unknown test", `#runs/${encodeURIComponent(screenRun)}/rank/no-such-test`);
  await at("an unknown run", "#runs/no-such-run");
  await at("a hash to the last run", `#runs/${encodeURIComponent(W[W.length - 1])}`);
  await at("no run named again", "#runs");
  return steps;
}

// The test in view across a poll, a step of the playback, a model built again and a jump.
async function held(RV, root) {
  const live = Object.keys(model.road.boards).find((r) => views[model.road.boards[r].folder]);
  const b = model.road.boards[live], v = views[b.folder];
  await open(RV, root, `#runs/${encodeURIComponent(live)}`);
  const first = RV.state().pick;
  // Another played test (the last in reading order): at the playback's start it is waiting.
  const other = testsOf(b).filter((m) => m.test && m.key !== first && m.state === "played").pop();
  const drawn = root.sets;
  RV.act("row", other.key);
  const got = { live, first, picked: other.key, after_pick: { pick: RV.state().pick, root_drawn: root.sets - drawn, test: get("rv-test").html, body: get("rv-pbody").html, strip: get("rv-strip5").html, hash: location.hash } };
  // The poll brings ten more minutes and a test written halfway: the track shows a new tick.
  v.story.length += 600;
  if (v.story.now != null) v.story.now += 600;
  v.story.landings.push({ t: v.story.length / 2 });
  const before = { track: get("rv-track").html, sets: root.sets };
  const n = polls.filter(Boolean).length;
  for (const f of polls) if (f) f();
  await tick(); await tick();
  got.poll = { polls: n, root_drawn: root.sets - before.sets, track_drawn: get("rv-track").html !== before.track, pick: RV.state().pick, test: get("rv-test").html };
  RV.act("scrub", 0);
  got.scrub = { pick: RV.state().pick, t: RV.state().t, test: get("rv-test").html };
  RV.act("now");
  RV.renew(model);
  got.renew = { run: RV.state().run, pick: RV.state().pick, hash: location.hash };
  const away = model.road.walk.find((r) => r !== live && model.road.boards[r].kind !== "tune");
  RV.act("run", away);
  got.jump = { run: RV.state().run, pick: RV.state().pick, hash: location.hash };
  RV.act("run", live);
  got.back = { run: RV.state().run, pick: RV.state().pick };
  return got;
}

// S5: every outcome through the hash; the switch and the hash it writes; each pick in view.
async function outcomes(RV, root) {
  const got = { pages: {}, hashes: {}, steps: [], cards: {} };
  for (const [run, b] of Object.entries(model.road.boards)) {
    if (b.kind === "tune") continue;
    for (const o of model.road.outcomes) {
      await open(RV, root, `#runs/${encodeURIComponent(run)}/${o}`);
      got.pages[`${run}/${o}`] = root.html;
      got.hashes[`${run}/${o}`] = { hash: location.hash, outcome: RV.state().outcome };
    }
  }
  const screens = model.road.walk.filter((r) => model.road.boards[r].kind !== "tune");
  const note = (name, did) => got.steps.push({ name, did: did === undefined ? null : did, hash: location.hash, run: RV.state().run, outcome: RV.state().outcome, pick: RV.state().pick });
  await open(RV, root, `#runs/${encodeURIComponent(screens[0])}`);
  note("opened");
  note("title chosen", RV.act("outcome", "title"));
  note("rank chosen", RV.act("outcome", "rank"));
  note("a jump to another screen", RV.act("run", screens[1]));
  note("the measure chosen", RV.act("outcome", model.road.boards[screens[1]].played.measure));
  note("an unknown outcome", RV.act("outcome", "no-such-outcome"));
  await open(RV, root, `#runs/${encodeURIComponent(screens[0])}/no-such-outcome`);
  note("an unknown outcome in the hash");
  // A test other than the default in view (the last numbered), then an outcome chosen.
  const own = testsOf(model.road.boards[screens[0]]).filter((m) => m.test);
  note("the last test put in view", RV.act("row", own[own.length - 1].key));
  note("rank chosen with it in view", RV.act("outcome", "rank"));
  for (const pick of picks) {
    const i = pick.indexOf("/"), run = pick.slice(0, i), k = pick.slice(i + 1);
    await open(RV, root, `#runs/${encodeURIComponent(run)}/${model.road.boards[run].played.measure}/${encodeURIComponent(k)}`);
    got.cards[pick] = root.html;
  }
  return got;
}

// The live view (the old Screen tab's cases, PR runs view): the poll's period; the story at its
// start, at its end, played back to its end and at now (the words on the transport and the
// board's rows); a poll that brings a test written; then one that fails and one that finds no
// screen, each keeping the last read.
async function liveView(RV, root) {
  const run = Object.keys(model.road.boards).find((r) => views[model.road.boards[r].folder]);
  const folder = model.road.boards[run].folder, v = views[folder];
  const inHtml = (id) => ((new RegExp(`id="${id}"[^>]*>([^<]*)<`)).exec(root.html) || [])[1];
  // A drawing of the transport alone sets its parts; a drawing whole sets the root.
  const parts = () => ({ written: get("rv-written").textContent, clock: get("rv-clock").textContent, play: get("rv-play").textContent, now: get("rv-now").className });
  const whole = () => ({ written: inHtml("rv-written"), clock: inHtml("rv-clock"), html: root.html });
  // A poll draws again only the parts the view feeds: the track, the played body, the test in view.
  const polled = () => Object.assign(parts(), { track: get("rv-track").html, body: get("rv-pbody").html, test: get("rv-test").html });
  periods.length = 0;
  await open(RV, root, `#runs/${encodeURIComponent(run)}`);
  const got = { run, every: periods.slice(), mounted: whole(), state: RV.state() };
  RV.act("scrub", 0); got.start = Object.assign(parts(), { t: RV.state().t });
  RV.act("scrub", v.story.length); got.end = Object.assign(parts(), { t: RV.state().t });
  // Played back from the start: frames a tenth of a second apart until it stops.
  const frames = [];
  global.requestAnimationFrame = (f) => { frames.push(f); return frames.length; };
  global.cancelAnimationFrame = () => {};
  RV.act("play");
  got.playing = Object.assign(parts(), { t: RV.state().t, playing: RV.state().playing });
  let ts = 0, n = 0;
  while (RV.state().playing && n < 5000) { const f = frames[frames.length - 1]; ts += 100; n += 1; f(ts); }
  got.played = Object.assign(parts(), { frames: n, t: RV.state().t, playing: RV.state().playing });
  RV.act("scrub", 0); RV.act("now"); got.now = Object.assign(whole(), { t: RV.state().t });
  // A poll brings a test written; then a failed poll and one that finds no screen keep it.
  // The test in play put in view; the poll brings its seasons so far on by one.
  got.picked_in_play = RV.act("row", v.in_play.key);
  got.before_poll = get("rv-test").html;
  const next = JSON.parse(JSON.stringify(v));
  if (next.in_play && next.in_play.so_far) next.in_play.so_far = Object.assign({}, next.in_play.so_far, { done: next.in_play.so_far.done + 1 });
  const left = next.rows.find((r) => r.mark !== "played" && r.mark !== "not played" && r.landed == null);
  if (left) { left.landed = next.story.length; next.story.landings.push({ key: left.key, t: next.story.length }); }
  views[folder] = next;
  for (const f of polls) if (f) f();
  await tick(); await tick();
  got.polled = polled();
  global.fetch = () => Promise.reject(new Error("the box is down"));
  for (const f of polls) if (f) f();
  await tick(); await tick();
  got.failed = polled();
  delete views[folder];
  global.fetch = () => Promise.resolve({ ok: false, status: 404 });
  for (const f of polls) if (f) f();
  await tick(); await tick();
  got.missing = polled();
  return got;
}

// Where a pick puts the page (the lead's review of the layout, N1 and T4), as far as a stub
// reaches: the rectangles of the test panel, Played, the mark of the test in view and the page's
// header are set a case at a time; each case gives what the act answered, the calls to the
// panel's scrollIntoView and the window's scrollBy.
async function show(RV, root) {
  const run = model.road.walk.find((r) => model.road.boards[r].kind !== "tune");
  await open(RV, root, `#runs/${encodeURIComponent(run)}`);
  const own = testsOf(model.road.boards[run]).filter((m) => m.test);
  const box = (top, bottom) => ({ getBoundingClientRect: () => ({ top, bottom }) });
  const g = { tp: null, pp: null, mark: null }, calls = { into: 0, by: [] };
  const base = root.querySelector;
  root.querySelector = (sel) => (sel === '[id="rv-tp"]' ? g.tp : sel === ".rv-played" ? g.pp : base(sel));
  get("rv-pbody").querySelector = (sel) => (sel === '.on[data-rv="row"]' ? g.mark : null);
  global.document.querySelector = (sel) => (sel === ".top" ? box(0, 60) : null);
  global.window.innerHeight = 900;
  global.window.scrollBy = (_x, y) => calls.by.push(y);
  const got = {};
  const side = { tp: [100, 500], pp: [100, 1400] }, stack = { tp: [1500, 1900], pp: [100, 1400] };
  const at = (name, lay, mark, f) => {
    g.tp = Object.assign(box(...lay.tp), { scrollIntoView() { calls.into += 1; } });
    g.pp = box(...lay.pp);
    g.mark = mark ? box(...mark) : null;
    calls.into = 0; calls.by = [];
    const did = f();
    got[name] = { did, into: calls.into, by: calls.by.slice(), pick: RV.state().pick };
  };
  const first = () => RV.act("row", own[0].key);
  at("side: a click", side, [950, 970], () => RV.act("row", own[1].key));
  first();
  at("side: down, the mark below the window", side, [950, 970], () => RV.key({ key: "ArrowDown", target: { tagName: "BODY" } }));
  at("side: the button before, the mark under the header", side, [30, 50], () => RV.act("test", -1));
  at("side: down, the mark in sight", side, [400, 420], () => RV.key({ key: "ArrowDown", target: { tagName: "BODY" } }));
  at("side: down, the mark above the window", side, [-200, -180], () => RV.key({ key: "ArrowDown", target: { tagName: "BODY" } }));
  first();
  at("side: up at the first test", side, [950, 970], () => RV.key({ key: "ArrowUp", target: { tagName: "BODY" } }));
  at("stacked: a click", stack, [950, 970], () => RV.act("row", own[1].key));
  at("stacked: down, the mark below the window", stack, [950, 970], () => RV.key({ key: "ArrowDown", target: { tagName: "BODY" } }));
  at("stacked: the button after", stack, [-200, -180], () => RV.act("test", 1));
  return got;
}

// A model with no road, and a road with no run: the tab says so and keys do nothing.
async function noRoad(RV, root) {
  const said = {};
  for (const [name, M] of [["no road", {}], ["no run", { road: Object.assign({}, model.road, { boards: {} }) }]]) {
    location.hash = "#runs";
    try {
      await RV.mount(root, M);
      said[name] = { html: root.html, key: RV.key({ key: "ArrowLeft", target: { tagName: "BODY" } }), down: RV.key({ key: "ArrowDown", target: { tagName: "BODY" } }) };
    } catch (e) { said[name] = { error: String(e.stack) }; }
    RV.stop();
  }
  return said;
}

(async () => {
  eval(fs.readFileSync(runsJs, "utf8"));
  const RV = window.RunsView, root = get("runs-view");
  if (mode === "jumps") {
    out.jumps = await jumps(RV, root);
    out.held = await held(RV, root);
    out.no_road = await noRoad(RV, root);
  } else if (mode === "outcomes") out.outcomes = await outcomes(RV, root);
  else if (mode === "jump") {
    // jump FROM KEY TO: FROM opened with KEY in view, then a jump to TO, then the hash's way back.
    const [from, k, to] = picks;
    await open(RV, root, `#runs/${encodeURIComponent(from)}/${model.road.boards[from].played.measure}/${encodeURIComponent(k)}`);
    out.jump = { opened: RV.state().pick, did: RV.act("run", to) };
    out.jump.after = RV.state().pick;
    location.hash = `#runs/${encodeURIComponent(from)}`;
    RV.renew(model);
    out.jump.back = RV.state().pick;
  }
  else if (mode === "live") out.live = await liveView(RV, root);
  else if (mode === "show") out.show = await show(RV, root);
  else await pages(RV, root);
  RV.stop();
  console.log(JSON.stringify(out));
})().catch((e) => { out.problems.push("harness: " + e.stack); console.log(JSON.stringify(out)); });
