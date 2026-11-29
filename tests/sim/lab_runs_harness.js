// SEASON SIM (#172, PR runs view): the lab's Runs tab driven with a stub DOM, for
// tests/sim/test_lab_runs.py. Usage: node lab_runs_harness.js RUNS_JS MODEL_JSON VIEWS_JSON [jumps]
// VIEWS_JSON maps a screen's folder to its live view (/api/screen/<folder>); any other name is
// not found. Prints one JSON object. Without "jumps": the tab's HTML for every run and panel
// with no pop-out open; the HTML with each pop-out open (the "i", a tune's rule, the first
// test of each screen and a bracket test played); and any exception. With "jumps": what the
// keys and the hash did (each step's result and the tab's state after it), what a poll and a
// redraw did to the folds the reader opened, and what a model with no road draws. With
// "outcomes" and picks (run/key ...): each screen's Played panel on every outcome through the
// hash, what the outcome switch did to the hash, and Built with each pick chosen (its
// statistics card). With "live" (the old Screen tab's cases): the poll's period, the story at its
// start, at its end, played back and at now, and what a poll that fails or finds no screen does.
"use strict";
const fs = require("fs");
const [runsJs, modelF, viewsF, mode, ...picks] = process.argv.slice(2);
const model = JSON.parse(fs.readFileSync(modelF, "utf8"));
const views = JSON.parse(fs.readFileSync(viewsF, "utf8"));
const out = { pages: {}, pops: {}, problems: [] };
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
const firstTest = (P) => {
  const marks = (P.groups || []).flatMap((g) => g.marks).concat((P.lines || []).flatMap((l) => Object.values(l.cells)));
  const m = marks.find((x) => x && x.test === 1);
  return m ? m.key : null;
};

async function pages(RV, root) {
  for (const [run, b] of Object.entries(model.road.boards)) {
    for (const p of model.road.panels) {
      location.hash = `#runs/${encodeURIComponent(run)}/${p}`;
      try { await RV.mount(root, model); await tick(); } catch (e) { out.problems.push(`${run}/${p}: ${e.stack}`); continue; }
      out.pages[`${run}/${p}`] = root.html;
    }
    location.hash = `#runs/${encodeURIComponent(run)}/played`;
    await RV.mount(root, model); await tick();
    RV.act("about"); out.pops[`${run}/about`] = root.html; RV.act("close");
    if (b.kind === "tune") { RV.act("rule"); out.pops[`${run}/rule`] = root.html; RV.act("close"); }
    const k = b.kind === "tune" ? null : firstTest(b.played);
    if (k) { RV.act("row", k); out.pops[`${run}/test`] = root.html; RV.act("close"); }
    // A bracket test's pop-out, where the board has one played.
    const bk = (b.played.lines || []).flatMap((l) => Object.values(l.cells)).find((c) => c.bracket && c.state === "played");
    if (bk) { RV.act("row", bk.key); out.pops[`${run}/bracket`] = root.html; RV.act("close"); }
  }
}

// The keys and the hash: each step's name, what key() or act() answered, and the state after.
async function jumps(RV, root) {
  const steps = [];
  const W = model.road.walk;
  const note = (name, did) => steps.push(Object.assign({ name, did: did === undefined ? null : did, hash: location.hash }, RV.state()));
  const press = (name, key, more) => note(name, RV.key(Object.assign({ key, target: { tagName: "BODY" } }, more || {})));
  const open = async (name, hash) => { location.hash = hash; await RV.mount(root, model); await tick(); note(name); };
  await open("no run named", "#runs");
  await open("a hash", `#runs/${encodeURIComponent(W[0])}/built`);
  press("left at the start", "ArrowLeft");
  for (let i = 1; i < W.length; i++) press(`right ${i}`, "ArrowRight");
  press("right at the end", "ArrowRight");
  press("left", "ArrowLeft");
  for (const m of ["altKey", "ctrlKey", "metaKey", "shiftKey"]) press(`left with ${m}`, "ArrowLeft", { [m]: true });
  press("left from a field", "ArrowLeft", { target: { tagName: "INPUT" } });
  press("down", "ArrowDown");
  press("down again", "ArrowDown");
  press("down at the last", "ArrowDown");
  press("up", "ArrowUp");
  press("1", "1");
  press("3", "3");
  press("2", "2");
  press("escape, nothing open", "Escape");
  RV.act("about");
  press("escape, the i open", "Escape");
  const screenRun = W.find((r) => model.road.boards[r].kind !== "tune");
  await open("a screen", `#runs/${encodeURIComponent(screenRun)}/played`);
  RV.act("row", firstTest(model.road.boards[screenRun].played));
  note("a test picked");
  press("escape, a test open", "Escape");
  await open("a hash to a run and panel", `#runs/${encodeURIComponent(W[1])}/read`);
  await open("an unknown run", "#runs/no-such-run/played");
  await open("a hash to the last run", `#runs/${encodeURIComponent(W[W.length - 1])}/built`);
  await open("no run named again", "#runs");
  return steps;
}

// The folds the reader opened, across a poll, a redraw, a model built again and a jump.
async function folds(RV, root) {
  const live = Object.keys(model.road.boards).find((r) => views[model.road.boards[r].folder]);
  // The reader opens or shuts a fold: the page's fold changes (not a drawing), then its event.
  const toggle = (name, open) => {
    root.html = root.html.replace(new RegExp(`data-fold="${name}"( open)?`), `data-fold="${name}"${open ? " open" : ""}`);
    for (const f of root.on.toggle || []) f({ target: { open, getAttribute: (a) => (a === "data-fold" ? name : null) } });
  };
  const isOpen = (name) => root.html.includes(`data-fold="${name}" open`);
  const has = (name) => root.html.includes(`data-fold="${name}"`);
  location.hash = `#runs/${encodeURIComponent(live)}/read`;
  await RV.mount(root, model); await tick();
  toggle("reading", true); toggle("not", true); toggle("stands", true);
  const drawn = root.sets;
  const v = views[model.road.boards[live].folder];
  const before = { track: get("rv-track").html, sets: root.sets };
  // The poll brings ten more minutes and a test written halfway: the track shows a new tick.
  v.story.length += 600;
  if (v.story.now != null) v.story.now += 600;
  v.story.landings.push({ t: v.story.length / 2 });
  const n = polls.filter(Boolean).length;
  for (const f of polls) if (f) f();
  await tick(); await tick();
  const poll = { polls: n, root_drawn: root.sets - drawn, track_drawn: get("rv-track").html !== before.track, reading: isOpen("reading"), not: isOpen("not"), stands: isOpen("stands") };
  RV.act("panel", "played");
  const redraw = { root_drawn: root.sets > before.sets, reading: isOpen("reading"), not: isOpen("not"), stands: isOpen("stands") };
  RV.renew(model);
  const renew = { reading: isOpen("reading"), not: isOpen("not"), stands: isOpen("stands"), run: RV.state().run, panel: RV.state().panel };
  toggle("not", false);
  RV.act("panel", "read");
  const shut = { not: isOpen("not"), drawn: has("not") };
  const other = model.road.walk.find((r) => r !== live);
  RV.act("run", other);
  const jump = { run: RV.state().run, reading: isOpen("reading"), not: isOpen("not"), stands: isOpen("stands") };
  return { live, poll, redraw, renew, shut, jump };
}

// S5: every outcome through the hash; the switch and the hash it writes; Built with a pick.
async function outcomes(RV, root) {
  const got = { pages: {}, hashes: {}, steps: [], cards: {} };
  const open = async (hash) => { location.hash = hash; await RV.mount(root, model); await tick(); };
  for (const [run, b] of Object.entries(model.road.boards)) {
    if (b.kind === "tune") continue;
    for (const o of model.road.outcomes) {
      await open(`#runs/${encodeURIComponent(run)}/played/${o}`);
      got.pages[`${run}/${o}`] = root.html;
      got.hashes[`${run}/${o}`] = { hash: location.hash, outcome: RV.state().outcome };
    }
  }
  const screens = model.road.walk.filter((r) => model.road.boards[r].kind !== "tune");
  const note = (name, did) => got.steps.push({ name, did: did === undefined ? null : did, hash: location.hash, run: RV.state().run, outcome: RV.state().outcome });
  await open(`#runs/${encodeURIComponent(screens[0])}/played`);
  note("opened");
  note("title chosen", RV.act("outcome", "title"));
  note("rank chosen", RV.act("outcome", "rank"));
  note("a jump to another screen", RV.act("run", screens[1]));
  note("a panel", RV.act("panel", "read"));
  note("the measure chosen", RV.act("outcome", model.road.boards[screens[1]].played.measure));
  note("an unknown outcome", RV.act("outcome", "no-such-outcome"));
  await open(`#runs/${encodeURIComponent(screens[0])}/played/no-such-outcome`);
  note("an unknown outcome in the hash");
  for (const pick of picks) {
    const i = pick.indexOf("/"), run = pick.slice(0, i), k = pick.slice(i + 1);
    await open(`#runs/${encodeURIComponent(run)}/built`);
    RV.act("row", k); RV.act("close");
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
  // A poll draws again only the parts the view feeds: the track, the played body, the words.
  const polled = () => Object.assign(parts(), { track: get("rv-track").html, body: get("rv-pbody").html });
  periods.length = 0;
  location.hash = `#runs/${encodeURIComponent(run)}/played`;
  await RV.mount(root, model); await tick();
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
  const next = JSON.parse(JSON.stringify(v));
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

// A model with no road, and a road with no run: the tab says so and keys do nothing.
async function noRoad(RV, root) {
  const said = {};
  for (const [name, M] of [["no road", {}], ["no run", { road: Object.assign({}, model.road, { boards: {} }) }]]) {
    location.hash = "#runs";
    try {
      await RV.mount(root, M);
      said[name] = { html: root.html, key: RV.key({ key: "ArrowLeft", target: { tagName: "BODY" } }), escape: RV.key({ key: "Escape", target: { tagName: "BODY" } }) };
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
    out.folds = await folds(RV, root);
    out.no_road = await noRoad(RV, root);
  } else if (mode === "outcomes") out.outcomes = await outcomes(RV, root);
  else if (mode === "live") out.live = await liveView(RV, root);
  else await pages(RV, root);
  RV.stop();
  console.log(JSON.stringify(out));
})().catch((e) => { out.problems.push("harness: " + e.stack); console.log(JSON.stringify(out)); });
