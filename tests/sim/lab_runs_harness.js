// SEASON SIM (#172, PR runs view): the lab's Runs tab driven with a stub DOM, for
// tests/sim/test_lab_runs.py. Usage: node lab_runs_harness.js RUNS_JS MODEL_JSON VIEWS_JSON
// VIEWS_JSON maps a screen's folder to its live view (/api/screen/<folder>); any other name is
// not found. Prints one JSON object: the tab's HTML for every run and panel with no pop-out
// open; the HTML with each pop-out open (the "i", a tune's rule, and the first test of each
// screen); and any exception.
"use strict";
const fs = require("fs");
const [runsJs, modelF, viewsF] = process.argv.slice(2);
const model = JSON.parse(fs.readFileSync(modelF, "utf8"));
const views = JSON.parse(fs.readFileSync(viewsF, "utf8"));
const out = { pages: {}, pops: {}, problems: [] };
const el = (id) => {
  const e = { id, value: "", textContent: "", className: "", style: {}, html: "" };
  Object.defineProperty(e, "innerHTML", { get() { return this.html; }, set(v) { this.html = v; } });
  return e;
};
const els = {};
const get = (id) => (els[id] = els[id] || el(id));
global.document = { getElementById: get, visibilityState: "visible", addEventListener() {} };
global.window = { scrollY: 0, scrollTo() {}, addEventListener() {} };
global.location = { hash: "", search: "" };
global.history = { replaceState(_a, _b, h) { location.hash = h; } };
global.setInterval = () => 1;
global.clearInterval = () => {};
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
(async () => {
  eval(fs.readFileSync(runsJs, "utf8"));
  const RV = window.RunsView, root = get("runs-view");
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
  }
  RV.stop();
  console.log(JSON.stringify(out));
})().catch((e) => { out.problems.push("harness: " + e.stack); console.log(JSON.stringify(out)); });
