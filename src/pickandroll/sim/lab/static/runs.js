// Season Sim Lab: the Runs tab (PR runs view, laid out by the lead's third brief). The road of the
// programme's runs on top; under it one run's board: its head, one strip of the run's own facts
// (Built, the settings held, the knobs, Read, today's settings), the Played chart beside the test
// in view, and a footer. Nothing waits behind a click: a click only changes the test in view, the
// outcome, the run or the playback. Every figure is the model's (road.py, and the screen view for
// a screen in play); this file only lays them out and moves between them.
(function () {
  "use strict";
  const POLL = 15;
  // pick: the test in view (a mark's key; always one on a board with tests). parts: each part's
  // last drawing (swap). outcome: the outcome the chart reads on (S5), null for the board's own.
  const S = { M: null, el: null, run: null, views: {}, poll: 0, pick: null, t: null, playing: false, speed: 1, raf: 0, last: 0, tk: "", parts: {}, drawnRun: null, outcome: null };
  // The transport (the old Screen tab's): the story plays in STORY seconds at 1x, a pause between
  // pieces RUSH times faster.
  const SPEEDS = [1, 3, 10], STORY = 40, RUSH = 6;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" }[c]));
  const isNum = (v) => typeof v === "number" && isFinite(v);
  const O = (o) => S.M.outcomes[o] || { share: false, better: 1, label: o };
  const fx = (v, d) => (isNum(v) ? v.toFixed(d) : "n/a");
  const pm = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + " pts" : fx(v, 2));
  const val = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + "%" : fx(v, 2));
  const change = (d, o) => (!isNum(d.mean) ? "n/a" : O(o).share ? `${signed(d.mean, o).replace(" pts", "")} ± ${pm(d.se, o)}` : `${signed(d.mean, o)} ± ${pm(d.se, o)}`);
  const signed = (v, o) => (!isNum(v) ? "n/a" : (v > 0 ? "+" : v < 0 ? "−" : "") + pm(Math.abs(v), o));
  const R = () => S.M.road;
  const board = () => (S.M && S.M.road && S.M.road.boards ? S.M.road.boards[S.run] : undefined);
  const SHAPE = { up: "▲", down: "▼", level: "●" };
  const num = (x) => (isNum(x) ? x.toLocaleString("en-US") : "n/a");
  const sitWords = (m) => (m && m.situation ? R().situation_words[m.situation] || m.situation : null);
  // The outcome the chart reads on: the one chosen (S5), else the board's own measure. A tune's
  // ladders hold its measure only.
  function outcome() {
    const b = board();
    if (!b || b.kind === "tune") return b ? b.played.measure : null;
    return S.outcome && (R().outcomes || []).includes(S.outcome) ? S.outcome : b.played.measure;
  }
  // A test as the chart reads it on the outcome o: on the screen's measure as it is (a bracket
  // test on the title odds, apart); on another, its change on that outcome, judged as there; a
  // bracket test on one the standings decide cannot move. A test with no number keeps its state.
  function onOutcome(m, o) {
    const P = board().played;
    if (!m || o === P.measure || m.state !== "played" || !m.by) return m;
    const blank = { mean: null, se: null, look: null, outcome: o };
    if (m.bracket && o !== (P.bracket ? P.bracket.outcome : "title")) return Object.assign({}, m, blank, { state: R().cannot });
    const d = m.by[o];
    if (!d || !isNum(d.mean)) return Object.assign({}, m, blank, { state: R().not_recorded });
    return Object.assign({}, m, { mean: d.mean, se: d.se, look: d.look, outcome: o, words: (R().looks || {})[d.look] || "" });
  }
  const when = (t) => (t ? new Date(t).toLocaleString("en-US", { timeZone: "America/Chicago", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) + " CT" : "n/a");
  // A part of the tab that a poll or a pick may draw again alone (swap): its drawing is kept to compare.
  const part = (id, html, attrs) => { S.parts[id] = html; return `<div id="${id}"${attrs ? " " + attrs : ""}>${html}</div>`; };

  // ------------------------------------------------------------------ the story at a moment
  // The screen in play's live view, and the board as it stood at the playhead (S.t; null is
  // now, following live): a test written later is drawn waiting, the one then in play as such.
  const view = () => (board() ? S.views[board().folder] || null : null);
  const nowOf = (v) => (v.story.now != null ? v.story.now : v.story.length);
  const tNow = (v) => (S.t == null ? nowOf(v) : S.t);
  function spanAt(v, key, t) {
    const L = v.story.length;
    return (v.story.spans || []).find((x) => x.key === key && x.from <= t && (x.to == null ? t <= L : t < x.to)) || null;
  }
  function rowAt(v, key, t) {
    const r = v.rows.find((x) => x.key === key);
    if (!r) return null;
    if (r.mark === "not played") return "not played";
    if (isNum(r.landed) && r.landed <= t) return "played";
    return spanAt(v, key, t) ? "in play" : "waiting";
  }
  // What a state means, by the state as drawn (the playhead's or live's), else the mark's own.
  const meansOf = (m) => (R().state_means || {})[m.state] || m.means;
  function atT(m) {
    const v = view();
    if (!v || S.t == null || !m || !m.key) return m;
    const st = rowAt(v, m.key, S.t);
    if (!st || st === "played" || st === "not played") return m;
    return Object.assign({}, m, { mean: null, se: null, look: null, state: st });
  }
  function ipKey(live) {
    if (!live) return null;
    if (S.t == null) return live.in_play ? live.in_play.key : null;
    const r = live.rows.find((x) => rowAt(live, x.key, S.t) === "in play");
    return r ? r.key : null;
  }
  // The share of its estimate the pair in play had come at the playhead (now: the view's own).
  function shareAt(live, key) {
    if (S.t == null) { const p = live.in_play || {}, sf = p.so_far; return sf && isNum(sf.share) ? sf.share : isNum(p.share) ? p.share : null; }
    const sp = spanAt(live, key, S.t);
    return sp && isNum(sp.estimate) && sp.estimate > 0 ? Math.min(1, (S.t - sp.from) / sp.estimate) : null;
  }
  const pieceAt = (v, t) => v.story.pieces.find((p) => p.from <= t && (p.to == null ? true : t <= p.to)) || null;
  const pauseAt = (v, t) => v.story.pauses.find((p) => p.from <= t && (p.to == null || t < p.to)) || null;
  function clockWords(v, t) {
    const p = pieceAt(v, t), at = v.story.start ? when(new Date(Date.parse(v.story.start) + t * 1000).toISOString()) : "";
    const what = !v.story.pieces.length ? "not started" : p ? (p.to == null ? `piece ${p.index + 1} is open` : `piece ${p.index + 1}`) : pauseAt(v, t) ? "paused between pieces" : "between pieces";
    return `${what} · ${at}${S.t == null ? " · now" : ""}`;
  }

  // ------------------------------------------------------------------ the tests and the one in view
  // Every test a screen's board shows, in reading order: a fresh screen's chart top to bottom
  // (live's update last); a situation screen's grid a line at a time, its "all situations" cell
  // (the fresh screen's own test, no number here) before the line's situations.
  function order(b) {
    const P = b.played;
    if (b.kind === "tune") return [];
    if (b.kind === "situation") return P.lines.flatMap((ln) => [ln.static].concat(P.columns.map((c) => ln.cells[c.axis + "." + c.situation]))).filter(Boolean);
    return (P.groups || []).flatMap((g) => g.marks).concat(P.engine ? [P.engine] : []);
  }
  // The mark a key names on the board, wherever the chart keeps it.
  const picked = (key) => (key == null || !board() ? null : order(board()).find((m) => m.key === key) || null);
  // On load and on a jump: the first played test in reading order, else the first test.
  function firstTest(b) {
    const all = order(b), own = all.filter((m) => m.test);
    const m = own.find((x) => x.state === "played") || own[0] || all[0];
    return m ? m.key : null;
  }
  function ensurePick() {
    const b = board();
    if (!b || b.kind === "tune") { S.pick = null; return; }
    if (!picked(S.pick)) S.pick = firstTest(b);
  }
  // The numbered tests before and after the one in view, in reading order (an "all situations"
  // cell is passed over: it is the fresh screen's test).
  function neighbours(b) {
    const all = order(b), i = all.findIndex((m) => m.key === S.pick);
    return {
      prev: i < 0 ? null : all.slice(0, i).reverse().find((m) => m.test) || null,
      next: i < 0 ? null : all.slice(i + 1).find((m) => m.test) || null,
    };
  }

  // ------------------------------------------------------------------ the hash
  // #runs/<run>[/<outcome>[/<test>]]: a link opens on that run, outcome and test in view (a tune
  // has neither); a run not on the road opens on the first (the run in play, else the newest
  // played); no run named keeps the one in view, else the first. An old address that names one
  // of the board's old panels (#runs/<run>/<panel>[/<outcome>]) lands on its run.
  function readHash() {
    const parts = (location.hash || "").slice(1).split("/");
    const run = parts[1] ? decodeURIComponent(parts[1]) : null;
    const rest = (R().panels || []).includes(parts[2]) ? parts.slice(3) : parts.slice(2);
    const was = S.run;
    S.run = run ? (R().boards[run] ? run : R().first) : S.run && R().boards[S.run] ? S.run : R().first;
    if (was !== S.run) { play(false); S.t = null; S.pick = null; }
    if (run) {
      const b = board(), o = rest[0];
      S.outcome = o && (R().outcomes || []).includes(o) && (!b || o !== b.played.measure) ? o : null;
      S.pick = rest[1] ? decodeURIComponent(rest[1]) : null;
    }
    ensurePick();
  }
  function writeHash() {
    const b = board();
    let h = "#runs/" + encodeURIComponent(S.run || "");
    if (b && b.kind !== "tune") h += "/" + outcome() + (S.pick ? "/" + encodeURIComponent(S.pick) : "");
    if (location.hash !== h) { try { history.replaceState(null, "", h); } catch (e) { /* a page with no history keeps its hash */ } }
  }

  // ------------------------------------------------------------------ the road
  function markShape(state) {
    const c = { played: "rv-c-played", "in play": "rv-c-play", paused: "rv-c-paused", word: "rv-c-word", next: "rv-c-later", later: "rv-c-later", none: "rv-c-none" }[state] || "rv-c-later";
    const body = state === "played" ? `<circle cx="11" cy="11" r="7"/>`
      : state === "in play" ? `<circle class="rv-pulse" cx="11" cy="11" r="9"/><circle cx="11" cy="11" r="5"/>`
      : state === "paused" ? `<circle class="rv-ring" cx="11" cy="11" r="7"/><path d="M11 4 A7 7 0 0 1 11 18 Z"/>`
      : state === "word" ? `<path class="rv-ring" d="M11 3 L19 11 L11 19 L3 11 Z"/>`
      : state === "none" ? `<path class="rv-ring" d="M5 11 H17"/>`
      : `<circle class="rv-ring rv-dash" cx="11" cy="11" r="7"/>`;
    return `<svg class="rv-shape ${c}" viewBox="0 0 22 22" aria-hidden="true">${body}</svg>`;
  }
  function headline(x) {
    const h = x.headline;
    if (!h) return `<small>${esc(x.state_words)}</small>`;
    const prog = isNum(h.done) && isNum(h.listed) && h.listed > 0 && x.state !== "played"
      ? `<span class="rv-prog" title="${esc(h.done)} of ${esc(h.listed)}"><i style="width:${(100 * h.done / h.listed).toFixed(1)}%"></i></span><small>${esc(h.done)}/${esc(h.listed)}</small>` : "";
    if (x.kind === "tune") return `${h.chip ? `<span class="rv-chip">${esc(h.chip)}</span>` : ""}${prog}`;
    if (prog) return `<b class="rv-n">${esc(h.tests)}</b><small>tests</small>${prog}`;
    return `<b class="rv-n">${esc(h.tests)}</b><small>tests ·</small><b class="rv-n rv-up">${esc(h.n)}</b><small>${esc(h.words)}</small>`;
  }
  function mark(x) {
    const inner = `${markShape(x.state)}<span class="rv-hl">${headline(x)}</span>`;
    if (!x.run) return `<span class="rv-mark rv-empty" title="${esc(x.state_words)}">${inner}</span>`;
    const on = x.run === S.run ? " on" : "";
    const h = x.headline, brk = h && h.bracket ? `, ${h.bracket} bracket tests read on title odds` : "";
    const all = h && isNum(h.seasons) ? `, ${num(h.seasons)} simulated seasons in all` : "";
    const count = h && h.head ? `${h.head.listed} ${h.head.listed_words}, ${h.head.counted} ${h.head.counted_words}` : `${h && h.tests} separate tests`;
    const what = x.kind !== "tune" && h && isNum(h.n) ? ` · ${count}, ${h.n} clearly better${brk}${all}` : "";
    return `<button class="rv-mark${x.folded ? " folded" : ""}${on}" data-rv="run" data-v="${esc(x.run)}" title="${esc(x.run)} · ${esc(x.state_words)}${esc(what)}">${inner}</button>`;
  }
  const LEGEND = { played: "played", "in play": "in play", paused: "paused", word: "waits for your word", later: "later" };
  // The road's head carries where the programme stands (its first line; the rest is in the
  // footer) and the legend; nothing folds.
  function road() {
    const r = R(), cols = r.stations.length;
    const line = r.line;
    const lineTip = line ? `${line.title} · ${line.date} · ${line.takes_in.join(", ")}` : "";
    const head = r.stations.map((s) => s.key === "engine"
      ? `<div class="rv-st rv-st-line" title="${esc(lineTip)}"><b>${esc(s.label)}</b></div>`
      : `<div class="rv-st"><b>${esc(s.label)}</b></div>`).join("");
    const lanes = r.lanes.map((l) => `<div class="rv-lane t${l.tone % 4}"><b>${esc(l.name)}</b></div>` + r.stations.map((s) => {
      if (s.key === "engine") return `<div class="rv-cell rv-cross" title="${esc(lineTip)}"><i></i></div>`;
      const here = r.marks.filter((x) => x.station === s.key && x.ruleset === l.ruleset);
      return `<div class="rv-cell">${here.map(mark).join("")}</div>`;
    }).join("")).join("");
    const st = r.stands;
    const stands = st && st.lines && st.lines.length ? `<p class="rv-where rv-long"><span class="k">Where it stands · ${esc(st.date)}</span> ${esc(st.lines[0])}</p>` : "";
    const legend = `<div class="rv-legend">${Object.keys(LEGEND).map((k) => `<span>${markShape(k)}${esc(LEGEND[k])}</span>`).join("")}<span class="rv-dim-key">dimmed: an engine live has left</span></div>`;
    return `<section class="panel rv-road"><div class="rv-roadhead"><h2>The road</h2>${stands}${legend}</div>
      <div class="rv-scroll"><div class="rv-grid" style="grid-template-columns: 104px repeat(${cols}, minmax(96px, 1fr))"><div></div>${head}${lanes}</div></div></section>`;
  }

  // ------------------------------------------------------------------ the strip
  const stepOf = (m) => (m.values ? `${m.values.a} → ${m.values.b}` : m.nudge || "");
  // A list of more knobs than this is laid out in columns, in a wider group.
  const MANY = 6;
  const groupHead = (n, name, small) => `<div class="rv-gh">${n ? `<span class="rv-num-k">${esc(n)}</span>` : ""}${esc(name)}${small ? ` <small>${esc(small)}</small>` : ""}</div>`;
  // S1: the run's census, a drawn multiplication a line (each factor its number and label, the
  // product large), what one season is, and so far while it plays.
  function censusHtml(b) {
    const C = b.census;
    if (!C) return "";
    const fac = (f, cls) => `<span class="rv-fac${cls ? " " + cls : ""}"><b>${esc(num(f.n))}</b> <small>${esc(f.label)}</small></span>`;
    const head = (h) => (h ? `<span class="k">${esc(h)}</span> ` : "");
    // A multiplication's factors stay on one row, each its number over its label; its head above.
    const line = (ln) => (ln.pending ? `<div class="rv-cline">${head(ln.head)}<small>${esc(ln.pending)}</small></div>`
      : `${ln.head ? `<span class="k rv-xh">${esc(ln.head)}</span>` : ""}<div class="rv-cline rv-x">${ln.factors.map((f) => fac(f)).join(' <i class="rv-op">×</i> ') + ' <i class="rv-op">=</i> ' + fac(ln.product, "rv-prod")}</div>`);
    const season = C.season && C.season.length ? `<div class="rv-cline">${head(C.season_head)}${C.season.map((f) => fac(f)).join(" ")}</div>` : "";
    const sf = C.live && C.so_far ? `<div class="rv-cline">${head(C.so_far_head)}${fac({ n: C.so_far.written.n, label: `of ${num(C.so_far.of)} ${C.so_far.written.label}` })} ${fac(C.so_far.seasons)}</div>` : "";
    const np = C.not_played ? `<div class="rv-cline">${fac({ n: C.not_played, label: C.not_played_words })}</div>` : "";
    return `<div class="rv-census">${C.lines.map(line).join("")}${season}${sf}${np}</div>`;
  }
  const heldHtml = (B) => `<div class="rv-held">${B.held.map((h) => `<span class="rv-hchip${h.small ? " small" : ""}" title="${esc(h.code)}">${esc(h.text)}</span>`).join('<i class="rv-sep1"> · </i>')}</div>`;
  // The screen's knobs, each at today's value; the one the test in view moves is lit, its step said.
  function knobsHtml(B, m) {
    if (!B.knobs || !B.knobs.length) return `<p class="empty">No knob on this screen's list.</p>`;
    const lit = m ? (m.engine ? "engine" : m.knob) : null;
    return `<div class="rv-kns${B.knobs.length > MANY ? " many" : ""}">${B.knobs.map((k) => {
      const on = k.knob === lit;
      return `<div class="rv-kn${on ? " lit" : ""}" title="${esc(k.plain || "")}"><i></i><span><span class="n">${esc(k.label)}</span>${k.today != null ? ` <em>today <b>${esc(k.today)}</b></em>` : ""}${on ? `<small class="st">${esc(m.engine ? "on → off" : stepOf(m))} in the test in view</small>` : ""}</span></div>`;
    }).join("")}</div>`;
  }
  // A tune's own Built: what it searched, how a knob takes a value, what its test is played on.
  function flowHtml(B) {
    const step = (k, big, small) => `<div class="rv-flow-step"><span class="k">${esc(k)}</span><b>${big}</b><small>${small}</small></div>`;
    return `<div class="rv-flow">${step("search", esc(B.search || "n/a"), B.levers.map(esc).join(" · ") || "no knob")}<span class="rv-arrow">→</span>${step("take", "one value a knob", esc(B.takes))}<span class="rv-arrow">→</span>${step("test", esc(B.test || "n/a"), B.rivals.map(esc).join(" · "))}</div>`;
  }
  const tile = (t) => (isNum(t.n)
    ? `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b><small>${esc(t.label)}</small></div>`
    : `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look ? esc(signed(t.mean, t.outcome)) : esc(val(t.mean, t.outcome))}</b><small>± ${esc(pm(t.se, t.outcome))} · ${esc(t.label)}</small></div>`);
  // S4, Read: the counts on the measure (the bracket tests apart), the largest gain and loss, the
  // rule behind "clearly"; a tune's, its test's two numbers and its verdict.
  function readHtml(b) {
    const T = b.read;
    if (b.kind === "tune") return `${T.tiles.length ? `<div class="rv-tiles rv-tally">${T.tiles.map(tile).join("")}</div>` : ""}<p><span class="rv-chip big">${esc(T.chip)}</span></p>`;
    const ex = (x) => (x.none ? `<div class="rv-tile"><small>${esc(x.label)}: ${esc(x.none)}</small></div>`
      : `<div class="rv-tile rv-ext"><b><span class="rv-${esc(x.look || "level")}">${SHAPE[x.look] || SHAPE.level}</span> ${esc(signed(x.mean, x.outcome))}</b><small>± ${esc(pm(x.se, x.outcome))} · ${esc(x.label)}: test ${esc(x.test)}, ${esc(x.name)} ${esc(x.step)}${x.situation ? ", " + esc(x.situation) : ""}</small></div>`);
    const extremes = T.extremes ? `<div class="rv-tiles rv-exts">${ex(T.extremes.gain)}${ex(T.extremes.loss)}</div>` : "";
    const rule = T.clearly ? `<p class="rv-rule1"><b>${esc(T.clearly.big)}</b> ${esc(T.clearly.label)}</p>` : "";
    return `<div class="rv-read2"><div class="rv-tiles rv-tally">${T.tiles.map(tile).join("")}</div>${extremes}</div>${rule}`;
  }
  function todayHtml(T) {
    if (T.today) return `<table class="rv-today">${T.today.map((t) => `<tr><td>${esc(t.label)}${t.lower ? `<small>${esc(t.lower)}</small>` : ""}</td><td><b>${esc(val(t.mean, t.outcome))}</b></td><td>± ${esc(pm(t.se, t.outcome))}</td></tr>`).join("")}</table>`;
    return T.no_today ? `<p class="sub">${esc(T.no_today)}</p>` : "";
  }
  // L3: one strip of the run's own facts, five groups in a row on a wide page.
  function stripHtml(b) {
    const B = b.built, T = b.read, g = (cls, body) => `<div class="rv-g ${cls}">${body}</div>`;
    const built = g("rv-g1", groupHead(1, "Built", "the size of the run") + censusHtml(b));
    const held = g("rv-g2", groupHead(null, "The same on both sides of every test") + heldHtml(B));
    const third = b.kind === "tune"
      ? g("rv-g3", groupHead(null, "The search, then its test") + flowHtml(B))
      : g(`rv-g3${B.knobs && B.knobs.length > MANY ? " many" : ""}`, groupHead(null, `The ${B.knobs ? B.knobs.length : 0} knobs on the list`, "each test moves one, the rest stay at today's") + knobsHtml(B, picked(S.pick)));
    const read = g("rv-g4", groupHead(3, "Read", T.tally_on || "") + readHtml(b));
    const today = T.today || T.no_today ? g("rv-g5", groupHead(null, T.today_head || "") + todayHtml(T)) : "";
    return built + held + third + read + today;
  }

  // ------------------------------------------------------------------ played
  // One axis a chart: a difference's reach either side, right better for the seat.
  const xOf = (v, dom, x0, x1) => x0 + ((x1 - x0) * (1 + Math.max(-1, Math.min(1, v / dom)))) / 2;
  function whisker(m, o, dom, x0, x1, y, opts) {
    if (!isNum(m.mean)) {
      const words = m.state === "in play" ? "in play" : m.state || "";
      const c = (x0 + x1) / 2;
      if (opts && opts.bare) return `<circle class="rv-hole" cx="${c}" cy="${y}" r="4"/>`;
      return `<circle class="rv-hole" cx="${c}" cy="${y}" r="4"/>` + (opts && opts.below
        ? `<text class="rv-svgs" x="${c}" y="${y + ((opts && opts.gap) || 16)}" text-anchor="middle">${esc(words)}</text>`
        : `<text class="rv-svgs" x="${c + 9}" y="${y + 3}">${esc(words)}</text>`);
    }
    const b = O(o).better, c = m.mean * b, se = m.se || 0;
    const xa = xOf(c - se, dom, x0, x1), xb = xOf(c + se, dom, x0, x1), xc = xOf(c, dom, x0, x1);
    const cls = "rv-" + (m.look || "level");
    const mk = m.look === "up" ? `<path class="${cls}" d="M${xc} ${y - 5} L${xc + 5} ${y + 4} L${xc - 5} ${y + 4} Z"/>`
      : m.look === "down" ? `<path class="${cls}" d="M${xc} ${y + 5} L${xc + 5} ${y - 4} L${xc - 5} ${y - 4} Z"/>`
      : `<circle class="${cls}" cx="${xc}" cy="${y}" r="4"/>`;
    const ring = opts && opts.ring ? `<circle class="rv-taken" cx="${xc}" cy="${y}" r="8"/>` : "";
    const num = !(opts && opts.number) || opts.bare ? "" : opts.below
      ? `<text class="rv-num" x="${(x0 + x1) / 2}" y="${y + ((opts && opts.gap) || 16)}" text-anchor="middle">${esc(signed(m.mean, o))}</text>`
      : `<text class="rv-num" x="${Math.max(xa, xb) + 5}" y="${y + 4}">${esc(signed(m.mean, o))}</text>`;
    return `<line class="rv-whisk" x1="${xa}" y1="${y}" x2="${xb}" y2="${y}"/>${ring}${mk}${num}`;
  }
  // A test's hover: that it moved alone, what the knob does, its number or what its state means,
  // and the code's own words last. A bracket test's number is on the title odds (its own
  // outcome), and its hover says why.
  function tipOf(m, o) {
    const P = board().played, means = meansOf(m), oc = m.outcome || o, brk = m.bracket ? P.bracket : null;
    const head = m.alone || `The fresh screen's test of ${m.label || ""}, ${stepOf(m)}, in every situation at once.`;
    const named = oc !== P.measure ? " in " + O(oc).label.toLowerCase() : "";
    const got = isNum(m.mean) ? `Change${named}: ${signed(m.mean, oc)} ± ${pm(m.se, oc)}${m.words ? " · " + m.words : ""}` : `${m.state || ""}${means ? ": " + means : ""}`;
    return [head, `${m.label || ""}: ${m.plain || ""}`, got, brk ? brk.line : "", m.code ? `(${m.code})` : ""].filter(Boolean).join("\n");
  }
  // A screen's chart, in full: a line a row, the knob's name on its first, the values beside, one
  // axis, and every row's difference with its SE in one column at the right.
  const NUMX = 606, CHARTW = 720, TALL = 28;
  const figure = (m, o) => (isNum(m.mean) ? `${signed(m.mean, o)} ± ${pm(m.se, o)}` : m.state || "");
  function screenChart(P, live) {
    const rows = P.groups.reduce((n, g) => n + g.marks.length, 0) + (P.engine ? 1 : 0);
    const o = outcome(), dom = (P.domains || {})[o] || P.domain || 1, x0 = 262, x1 = 590, H = rows > TALL ? 13 : 15;
    let y = 8;
    const parts = [];
    const ip = ipKey(live);
    const line = (m0, first, label) => {
      const m = onOutcome(atT(m0), o), state = m.key === ip ? "in play" : m.state;
      const mm = state === "in play" ? Object.assign({}, m, { state, mean: null }) : m;
      const g = `<g class="rv-row${m.key === S.pick ? " on" : ""}" data-rv="row" data-v="${esc(m.key)}"><title>${esc(tipOf(mm, o))}</title><rect class="rv-hit" x="0" y="${y - 7}" width="${CHARTW}" height="${H}"/><text class="rv-tnum" x="16" y="${y + 3}" text-anchor="end">${esc(m.test)}</text>${first ? `<text class="rv-svgl" x="24" y="${y + 3}">${esc(label)}</text>` : ""}<text class="rv-svgs" x="172" y="${y + 3}">${esc(m.engine ? "on against off" : stepOf(m))}</text>${whisker(mm, o, dom, x0, x1, y, { bare: true })}${state === "in play" && live ? progressBar(live, x0, x1, y) : ""}<text class="rv-fig${isNum(m.mean) ? "" : " rv-figw"}" x="${NUMX}" y="${y + 4}">${esc(state === "in play" ? "in play" : figure(m, o))}</text></g>`;
      y += H;
      return g;
    };
    for (const g of P.groups) {
      g.marks.forEach((m, i) => parts.push(line(m, i === 0, g.label)));
      parts.push(`<line class="rv-sep" x1="4" y1="${y - 6}" x2="${CHARTW}" y2="${y - 6}"/>`);
      y += 3;
    }
    if (P.engine) {
      y += 6;
      parts.push(`<text class="rv-svgk" x="24" y="${y}">Live's own update, taken whole: the number is on against off</text>`);
      y += 14;
      parts.push(line(P.engine, true, P.engine.label));
    }
    const z = xOf(0, dom, x0, x1), box = `viewBox="0 0 ${CHARTW} 16" style="max-width:${CHARTW}px"`;
    const head = `<svg class="rv-chart" ${box} aria-hidden="true"><text class="rv-svgk" x="4" y="12">test</text><text class="rv-svgk" x="${NUMX}" y="12">change ± SE</text><text class="rv-svgs" x="${z}" y="12" text-anchor="middle">0</text></svg>`;
    const foot = `<svg class="rv-chart" ${box} aria-hidden="true"><line class="rv-zero" x1="${z}" y1="0" x2="${z}" y2="4"/><text class="rv-svgs" x="${x0}" y="13">◀ worse</text><text class="rv-svgs" x="${x1}" y="13" text-anchor="end">better ▶</text></svg>`;
    const body = `<svg class="rv-chart" viewBox="0 0 ${CHARTW} ${y}" style="max-width:${CHARTW}px" role="img" aria-label="each test's change on ${esc(O(o).label)}"><line class="rv-zero" x1="${z}" y1="0" x2="${z}" y2="${y}"/>${parts.join("")}</svg>`;
    return `<div class="rv-chartwrap">${head}${body}${foot}</div>`;
  }
  // The pair in play's share of its estimate: at a row's right, or across a grid cell (full).
  // The fill's width is set in place (fills), so a poll that moves only the share redraws nothing.
  function progressBar(live, x0, x1, y, full) {
    const share = shareAt(live, ipKey(live));
    if (!isNum(share)) return "";
    const w = full ? x1 - x0 : (x1 - x0) * 0.4;
    return `<rect class="rv-pbar" x="${x1 - w}" y="${y - 3}" width="${w}" height="6" rx="3"/><rect class="rv-pfill" data-w="${w}" x="${x1 - w}" y="${y - 3}" width="0" height="6" rx="3"/>`;
  }
  function fills(v) {
    if (!S.el || !v || typeof S.el.querySelectorAll !== "function") return;
    const sh = shareAt(v, ipKey(v));
    for (const e of S.el.querySelectorAll(".rv-pfill")) e.setAttribute("width", (Number(e.getAttribute("data-w")) * Math.min(1, isNum(sh) ? sh : 0)).toFixed(1));
  }
  // The track: the pieces, the pauses between them, each test written, now, and the playhead
  // (drawT moves it).
  function trackHtml(live) {
    const st = live.story, L = Math.max(st.length || 0, 1), x = (o) => (100 * Math.min(L, Math.max(0, o))) / L;
    const pcs = st.pieces.map((p) => `<i class="pc${p.to == null ? " open" : ""}" style="left:${x(p.from)}%;width:${Math.max(0.4, x(p.to == null ? L : p.to) - x(p.from))}%" title="piece ${p.index + 1}"></i>`).join("");
    const gaps = st.pauses.map((p) => `<i class="ps" style="left:${x(p.from)}%;width:${Math.max(0.4, x(p.to == null ? L : p.to) - x(p.from))}%"></i>`).join("");
    const lands = st.landings.map((l) => `<i class="ld" style="left:${x(l.t)}%"></i>`).join("");
    const now = st.now != null ? `<i class="hd" style="left:${x(st.now)}%"></i>` : "";
    return `${gaps}${pcs}${lands}${now}<i class="rv-phd" id="rv-head" style="left:${x(tNow(live))}%"></i>`;
  }
  function piecesStrip(live) {
    if (!live || !live.story) return "";
    const L = Math.max(live.story.length || 0, 1), t = tNow(live);
    const bar = `<div class="rv-tbar"><button class="btn" id="rv-play" data-rv="play">${S.playing ? "Pause" : "Play"}</button><button class="btn ghost${S.t == null ? " on" : ""}" id="rv-now" data-rv="now" title="follow the screen as it is played">Now</button><span class="seg">${SPEEDS.map((k) => `<button data-rv="speed" data-v="${k}" class="${k === S.speed ? "on" : ""}">${k}×</button>`).join("")}</span><span class="k" id="rv-written">${esc(writtenWords(live, t))}</span><span class="rv-clock" id="rv-clock" title="the moment on the track">${esc(clockWords(live, t))}</span></div>`;
    return `<div class="rv-strip" title="The screen's story: each block a piece of play, each tick a test written. Play it back, drag along it, or follow it now.">${bar}<div class="rv-trackw">${part("rv-track", trackHtml(live), 'class="sc-track"')}<input type="range" class="rv-scrub" id="rv-scrub" data-rv="scrub" min="0" max="${L}" step="any" value="${t}" aria-label="the moment of the screen's story: drag to play it back"></div></div>`;
  }
  function writtenWords(v, t) {
    const all = v.rows.filter((r) => r.mark !== "not played").length;
    const done = v.rows.filter((r) => isNum(r.landed) && r.landed <= t).length;
    // Now, the test in play's seasons from the run's progress file: as many as it says, never
    // a guess (with no file, nothing).
    const sf = S.t == null && v.in_play ? v.in_play.so_far : null, ip = sf ? picked(v.in_play.key) : null;
    const now = sf && isNum(sf.done) && isNum(sf.total) ? ` · ${ip && ip.test ? `test ${ip.test}` : "the test in play"}: ${sf.done} of ${sf.total} seasons played` : "";
    return `${done} of ${all} tests written${S.t == null ? "" : " by then"}${now}`;
  }
  // The bracket's column (c.bracket) reads on the title odds, on its own axis (P.bracket): the
  // standings are final before the bracket, so the shared axis is the other cells'.
  function gridChart(P, live) {
    const W = 80, x0 = 6, x1 = W - 6, B = P.bracket, oc = outcome(), apart = oc === P.measure;
    const ip = ipKey(live);
    const cell = (m0, c, none) => {
      const brk = !!(c && c.bracket && B), cls = brk ? " rv-brk" : "";
      if (!m0) return `<td class="rv-gc none${cls}"${none ? ` title="${esc(none)}"` : ""}></td>`;
      const o = brk && apart ? B.outcome : oc, dom = (brk && apart ? B.domain : (P.domains || {})[oc] || P.domain) || 1;
      const m = onOutcome(atT(m0), oc), play = m.key === ip, mm = play ? Object.assign({}, m, { state: "in play", mean: null }) : m;
      return `<td class="rv-gc${cls}${m.key === S.pick ? " on" : ""}${play ? " play" : ""}" data-rv="row" data-v="${esc(m.key)}" title="${esc(tipOf(mm, oc))}"><svg viewBox="0 0 ${W} ${play ? 33 : 27}">${m.test ? `<text class="rv-tnum" x="1" y="7">${esc(m.test)}</text>` : ""}<line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="14"/>${whisker(mm, o, dom, x0, x1, 8, { number: isNum(m.mean), below: true, gap: 14 })}${play ? progressBar(live, x0, x1, 29, true) : ""}</svg></td>`;
    };
    // The bracket's column says what it reads on: the title odds on the measure, nothing more on
    // the title odds (every cell reads on them), and that it cannot move another outcome.
    const tag = !B ? "" : apart ? B.label.toLowerCase() : oc === B.outcome ? "" : R().cannot;
    const th = (c) => (c.bracket && B ? `<th class="rv-brk" title="${esc(B.line)}">${esc(c.label)}${tag ? `<small>${esc(tag)}</small>` : ""}</th>` : `<th>${esc(c.label)}</th>`);
    const head = `<tr><th></th><th class="rv-ref">all situations</th>${P.columns.map(th).join("")}</tr>`;
    const rows = P.lines.map((ln) => `<tr><th title="${esc(ln.label)}: ${esc(ln.plain || "")}"><b>${esc(ln.label)}</b><small>${esc(stepOf(Object.values(ln.cells)[0] || ln))}</small></th>${cell(ln.static, null, ln.no_static)}${P.columns.map((c) => cell(ln.cells[c.axis + "." + c.situation], c)).join("")}</tr>`).join("");
    const brk = B ? `<p class="sub rv-brkline">${esc(B.line)}</p>` : "";
    return `<div class="rv-gridwrap"><table class="rv-gridt">${head}${rows}</table></div><p class="sub">Each number is one test.${P.static_from ? ` First column: the same step in every situation at once (the fresh screen, ${esc(P.static_from)}).` : ""}</p>${brk}`;
  }
  // A tune's ladders: each rung one value of one knob, the value kept ringed.
  function ladders(P) {
    const o = P.measure, dom = P.domain || 1, x0 = 236, x1 = 570, H = 18;
    const lad = P.ladders.map((ld) => {
      let y = 12;
      const rows = ld.rungs.map((r) => { const g = `<text class="rv-svgs" x="150" y="${y + 3}">${esc(r.value != null ? r.value : r.nudge)}${r.taken ? " · kept" : ""}</text>${whisker(r, o, dom, x0, x1, y, { ring: r.taken, bare: true })}<text class="rv-fig" x="${NUMX}" y="${y + 4}">${esc(figure(r, o))}</text>`; y += H; return g; }).join("");
      return `<div class="rv-ladder"><span class="k">${esc(ld.label)}${ld.from != null ? ` · from ${esc(ld.from)}` : ""}</span> <b class="${ld.searched ? "" : "rv-dimw"}">${esc(ld.words)}</b>
        ${ld.rungs.length ? `<svg class="rv-chart" viewBox="0 0 ${CHARTW} ${y}"><line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="${y - 6}"/>${rows}</svg>` : ""}</div>`;
    }).join("");
    return `<p class="rv-how">The search: each rung tests one value of one knob, the ${esc(P.change)} in ${esc(P.measure_label.toLowerCase())}; the value it kept is ringed.</p>${lad}`;
  }
  // A tune's test of the set it kept, on a season no search played: the playoff odds and the
  // final rank, the verdict with the finish, the league's measure aside.
  function tuneTest(P) {
    const o = P.measure, T = P.test, run = T.run;
    const tl = (label, d, oc) => `<div class="rv-tile"><b class="rv-${d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"}">${SHAPE[d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"]} ${esc(signed(d.mean, oc))}</b><small>± ${esc(pm(d.se, oc))} · ${esc(label)}</small></div>`;
    if (!T.played || !run) return `<p class="empty">The test on ${esc(T.season || "its season")}: ${esc(T.status)}</p>`;
    return `<div class="rv-test"><span class="k">The test on ${esc(T.season)} · ${esc(T.against || run.rivals)}</span>
        <div class="rv-tiles">${tl(`playoff odds, ${P.change}`, run.made_playoffs, "made_playoffs")}${tl(`final rank, ${P.change}`, run.rank, "rank")}<div class="rv-tile rv-verdict"><span class="rv-chip big">${esc(T.verdict)}</span><small>finish: ${esc(run.finish)}</small></div></div>
        <p class="rv-aside">${esc(T.aside)} · ${esc(signed(run.measure.mean, o))} ± ${esc(pm(run.measure.se, o))}</p></div>`;
  }
  // A screen's count of separate tests, and that each moves one knob alone: where the eye lands.
  // The tests a screen lists, and when it does not play them all, the count the census names.
  const testsHead = (P) => {
    if (!isNum(P.tests)) return "";
    const H = P.tests_head;
    const n = H ? `<b>${esc(H.listed)}</b> ${esc(H.listed_words)}, <b>${esc(H.counted)}</b> ${esc(H.counted_words)}` : `<b>${esc(P.tests)}</b> separate tests`;
    return `<p class="rv-tests">${n} · ${esc(P.alone)}</p>`;
  };
  // S5: one control over the chart, an outcome at a time on one axis; the screen's own measure
  // marked, and final rank's direction said when it is chosen.
  function outcomeSwitch(P) {
    const o = outcome(), own = (k) => (k === P.measure ? " rv-own" : "");
    const btn = (k) => `<button data-rv="outcome" data-v="${esc(k)}" class="${k === o ? "on" : ""}${own(k)}"${k === P.measure ? ` title="${esc(R().reads_on)}"` : ""}>${esc(O(k).label)}</button>`;
    const lower = O(o).better < 0 ? `<small>${esc(R().lower)}</small>` : "";
    return `<div class="rv-switch" title="${esc(P.how)}"><span class="k">${esc(R().switch_head)}</span><span class="seg">${(R().outcomes || []).map(btn).join("")}</span>${lower}</div>`;
  }
  function playedBody(b) {
    const P = b.played, live = S.views[b.folder];
    if (b.kind === "tune") return ladders(P);
    const head = `<div class="rv-phead">${testsHead(P)}${outcomeSwitch(P)}</div>`;
    return head + (b.kind === "situation" ? gridChart(P, live) : screenChart(P, live));
  }

  // ------------------------------------------------------------------ the test in view
  // S2: a test's size as a picture: its simulated seasons as a block of dots, drawn twice (today's
  // settings, with the one change), each row of the one linked to the same row of the other: the
  // same seasons in both. The count large over each.
  function sizePic(B) {
    const n = isNum(B.seasons) ? B.seasons : 0, k = Math.min(n, 96);
    const per = k <= 16 ? 4 : k <= 32 ? 8 : 12, rows = Math.max(1, Math.ceil(k / per)), gap = 9, bw = (per - 1) * gap;
    const W = 300, xa = 14, xb = W - 14 - bw, y0 = 34, yl = y0 + (rows - 1) * gap + 18;
    const block = (x0, d) => Array.from({ length: k }, (_, i) => `<circle class="rv-dot" style="animation-delay:${(d + i * 8)}ms" cx="${x0 + (i % per) * gap}" cy="${y0 + Math.floor(i / per) * gap}" r="3"/>`).join("");
    const links = Array.from({ length: rows }, (_, r) => { const y = y0 + r * gap; return `<line class="rv-link" x1="${xa + bw + 7}" y1="${y}" x2="${xb - 7}" y2="${y}"/>`; }).join("");
    const big = (x, t) => `<text class="rv-svgn" x="${x + bw / 2}" y="20" text-anchor="middle">${esc(t)}</text>`;
    const lab = (x, t, end) => `<text class="rv-svgs" x="${end ? x + bw : x}" y="${yl}" text-anchor="${end ? "end" : "start"}">${esc(t)}</text>`;
    return `<svg class="rv-size" viewBox="0 0 ${W} ${yl + 6}" role="img" aria-label="${esc(num(n))} simulated seasons, played with today's settings and again with the one change">
      ${big(xa, num(n))}${big(xb, num(n))}${links}${block(xa, 0)}${block(xb, 120)}${lab(xa, B.arms.a)}${lab(xb, B.arms.b, true)}</svg>`;
  }
  function seasonBars(se, o) {
    const d = se.diffs, n = d.length, W = 380, H = 64, mid = H / 2, bw = W / Math.max(n, 1);
    const top = Math.max(...d.filter(isNum).map(Math.abs), 1e-9), better = O(o).better;
    const bars = d.map((v, i) => {
      if (!isNum(v)) return "";
      const h = (Math.abs(v) / top) * (mid - 4), up = v > 0, cls = v * better > 0 ? "rv-up" : v * better < 0 ? "rv-down" : "rv-level";
      return `<rect class="${cls}" x="${(i * bw + 0.5).toFixed(1)}" y="${(up ? mid - h : mid).toFixed(1)}" width="${Math.max(1, bw - 1).toFixed(1)}" height="${Math.max(1, h).toFixed(1)}"><title>season ${i + 1}: ${esc(signed(v, o))}</title></rect>`;
    }).join("");
    return `<svg class="rv-bars" viewBox="0 0 ${W} ${H}" role="img" aria-label="the change in each simulated season"><line class="rv-zero" x1="0" y1="${mid}" x2="${W}" y2="${mid}"/>${bars}</svg>`;
  }
  function situationStrip(B, m) {
    const lit = sitWords(m);
    const seg = (w) => `<span class="rv-seg${lit === w ? " lit" : ""}">${esc(w)}</span>`;
    return `<div class="rv-sit"><small>season</small><div class="rv-segs">${B.phases.map(seg).join("")}</div><small>standing</small><div class="rv-segs">${B.bands.map(seg).join("")}</div></div>`;
  }
  // S3: the test in view's numbers: every outcome its record holds (today's settings, with the
  // change, the change and its SE; the one it reads on marked).
  function numbersHtml(m, playing) {
    const live = view(), R0 = R();
    const head = `<span class="k">${m.test ? `Test ${esc(m.test)}'s numbers` : "Its numbers"}${isNum(m.paths) ? ` · ${esc(num(m.paths))} seasons both ways` : ""}</span>`;
    if (playing || m.state !== "played" || !m.stats) {
      const st = playing ? "in play" : m.state, means = playing ? (R0.state_means || {})["in play"] : meansOf(m);
      const sf = playing && S.t == null && live.in_play ? live.in_play.so_far : null;
      const prog = sf && isNum(sf.done) && isNum(sf.total) ? `<p class="rv-sofar"><b>${esc(sf.done)}</b> of ${esc(sf.total)} seasons played so far</p>` : "";
      return `${head}<p class="sub">${esc(st || "")}${means ? ": " + esc(means) : ""}</p>${prog}`;
    }
    const C = m.columns, ways = `${C.today} → ${C.test}`;
    const row = (r) => {
      const d = r.change, mk = d ? `<span class="rv-${esc(d.look || "level")}">${SHAPE[d.look] || SHAPE.level}</span> ` : "";
      const ch = d ? `<td>${mk}${esc(change(d, r.outcome))}</td>` : `<td class="rv-cannot" title="${esc((R0.state_means || {})[r.state] || "")}">${esc(r.state)}</td>`;
      return `<tr${r.reads ? ' class="rv-reads"' : ""}><td${r.reads ? ` title="${esc(m.reads_on)}"` : ""}>${esc(r.label)}${r.reads ? " ◆" : r.lower ? " ↓" : ""}</td><td>${esc(val(r.today, r.outcome))} → ${esc(val(r.test, r.outcome))}</td>${ch}</tr>`;
    };
    const lower = m.stats.find((r) => r.lower);
    const legend = `<p class="rv-slegend">◆ ${esc(m.reads_on)}${lower ? ` · ↓ ${esc(lower.label.toLowerCase())}: ${esc(lower.lower)}` : ""}</p>`;
    return `${head}<table class="rv-stab"><tr><th colspan="2">${esc(ways)}</th><th>${esc(C.change)}</th></tr>${m.stats.map(row).join("")}</table>${legend}`;
  }
  // The seasons' split on the outcome it reads on, and their strip: how many went each way.
  function splitHtml(m) {
    const se = m.seasons, sp = R().split;
    if (!se) return `<p class="sub">${esc(sp.none)}</p>`;
    const way = (k, shape, cls) => `<span><span class="${cls}">${shape}</span> <b>${esc(se[k])}</b> ${esc(sp.words[k])}</span>`;
    return `<div class="rv-split"><div class="rv-shead"><span class="k">${esc(m.split_head)}</span><div class="rv-snums">${way("better", SHAPE.up, "rv-up")}${way("same", SHAPE.level, "rv-level")}${way("worse", SHAPE.down, "rv-down")}</div></div><div class="rv-sbar" aria-hidden="true">${["better", "same", "worse"].map((k) => (se[k] ? `<i class="rv-s-${k}" style="flex-grow:${se[k]}"></i>` : "")).join("")}</div>${seasonBars(se, m.outcome)}</div>`;
  }
  // What the seat did, a season: today's side and the test's; the record's file under it.
  function didHtml(m) {
    const rows = (m.counts || []).map((c) => `<tr><td>${esc(c.what)}</td><td>${esc(fx(c.today, 1))}</td><td>${esc(fx(c.test, 1))}</td></tr>`).join("");
    const table = rows ? `<table class="rv-ptab"><tr><th></th><th>today</th><th>this test</th></tr>${rows}</table>` : `<p class="sub">no count kept</p>`;
    return `<span class="k">${esc(R().seat_head)}, a season</span>${table}${m.record ? `<p class="sub">Its record: <code>${esc(m.record)}</code></p>` : ""}`;
  }
  // L4's right panel: the test in view, never a pop-out. Its name and plain words; its step,
  // with the situation strip and the share of days; its numbers, its seasons' split, its size as a
  // picture, what the seat did; the tests before and after it. A test not yet played, or in play,
  // says its state in words, no number; a bracket test reads on the title odds.
  function testHtml(b) {
    if (b.kind === "tune") return tuneSide(b);
    const P = b.played, m0 = picked(S.pick);
    const head = (nav) => `<div class="rv-thead"><span class="k">The test in view · pick any test in Played</span>${nav}</div>`;
    if (!m0) return head("") + `<p class="empty">No test is listed yet.</p>`;
    const m = Object.assign({}, atT(m0)), live = view(), playing = !!live && ipKey(live) === m.key;
    if (playing) Object.assign(m, { state: "in play", mean: null });
    const nb = neighbours(b);
    const nav = `<div class="rv-tnav"><button class="btn ghost" data-rv="test" data-v="-1"${nb.prev ? "" : " disabled"} aria-label="the test before">◀ ${nb.prev ? `Test ${esc(nb.prev.test)}` : "first"}</button><button class="btn ghost" data-rv="test" data-v="1"${nb.next ? "" : " disabled"} aria-label="the test after">${nb.next ? `Test ${esc(nb.next.test)}` : "last"} ▶</button></div>`;
    const name = `<div class="rv-tn"><h3 title="${esc(m.alone || "")}">${m.test ? `Test ${esc(m.test)} of ${esc(P.tests)}: ` : "All situations at once: "}${esc(m.label)}</h3><p class="rv-tplain">${esc(m.plain || "")}</p></div>`;
    const sit = sitWords(m), today = m.engine ? "on" : m.values ? m.values.a : null, test = m.engine ? "off" : m.values ? m.values.b : m.nudge;
    const stepLine = `<p class="rv-this-step">${today != null ? `Today <b>${esc(today)}</b>. ` : ""}In this test <b>${esc(test)}</b>${sit ? `, in the <b>${esc(sit)}</b> only` : ""}. Nothing else changed.</p>`;
    const days = isNum(m.days) && sit ? `<p class="rv-days">The seat spent <b>${esc(Math.round(100 * m.days))}%</b> of its days in the ${esc(sit)}: the change was in force only then.</p>` : "";
    const means = playing ? (R().state_means || {})["in play"] : meansOf(m);
    const state = !isNum(m.mean) && m.state ? `<p class="rv-this-state">${esc(m.state)}${means ? ": " + esc(means) : ""}</p>` : "";
    const brk = m.bracket && P.bracket ? `<p class="sub">${esc(P.bracket.line)}</p>` : "";
    const step = `<div class="rv-tstep">${stepLine}${b.kind === "situation" ? situationStrip(b.built, m) : ""}${days}${state}${brk}</div>`;
    const done = !playing && m.state === "played" && m.stats;
    const box = (cls, body) => `<div class="rv-box ${cls}">${body}</div>`;
    const cols = done
      ? `<div class="rv-tcols">${box("t-nums", numbersHtml(m, playing))}${box("t-size", sizePic(b.built))}${box("t-split", splitHtml(m))}${box("t-did", didHtml(m))}</div>`
      : `<div class="rv-tcols rv-tcols-wait">${box("t-nums", numbersHtml(m, playing))}${box("t-size", sizePic(b.built))}</div>`;
    return head(nav) + name + step + cols;
  }
  // A tune's right panel: the search's rule in its plain steps (the record's exact words under
  // them, small) and the test of the set it kept.
  function tuneSide(b) {
    const B = b.built;
    const rule = `<div class="rv-box"><span class="k">The search's rule, step by step</span><ol class="rv-rule rv-long">${(B.rule_plain || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ol><div class="rv-exact"><span class="k">The record's exact words</span><p class="sub">${esc(B.rule)}</p></div></div>`;
    return `<div class="rv-thead"><span class="k">The kept set's test, then the search's rule</span></div>${tuneTest(b.played)}${rule}`;
  }

  // ------------------------------------------------------------------ the board
  // L5: what this does not show and the lead's reading; where the whole programme stands; how
  // to read this. All open.
  function footHtml(b) {
    const T = b.read, r = T.reading, st = R().stands;
    const reading = r ? `<p class="rv-long"><span class="badge ${esc(r.level)}">${esc(r.level)}</span> ${esc(r.date)} · ${esc(r.text)}</p>` : `<p class="empty">${esc(T.no_reading)}</p>`;
    const one = `<div><span class="k">What this does not show</span><ul>${T.not_shown.map((x) => `<li>${esc(x)}</li>`).join("")}</ul><span class="k">The lead's reading</span>${reading}</div>`;
    const two = `<div><span class="k">Where the programme stands${st && st.date ? ` · ${esc(st.date)}` : ""}</span>${st && st.lines && st.lines.length ? `${st.label ? `<p class="sub">${esc(st.label)}</p>` : ""}<ul class="rv-long">${st.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>` : `<p class="empty">No line from the lead yet.</p>`}</div>`;
    const three = `<div><span class="k">How to read this</span><ul class="rv-long"><li><b>A knob</b>: ${esc(R().knob_line)}</li>${R().about.map((a) => `<li><b>${esc(a.term)}</b>: ${esc(a.words)}</li>`).join("")}</ul></div>`;
    return `<section class="panel rv-foot">${one}${two}${three}</section>`;
  }
  function boardHtml() {
    const b = board();
    if (!b) return `<section class="panel"><p class="empty">${esc(R().none)}</p></section>`;
    const where = R().walk.indexOf(b.run), strip = b.kind === "tune" ? "" : piecesStrip(S.views[b.folder]);
    const head = `<div class="rv-bhead"><button class="btn ghost" data-rv="step" data-v="-1"${where <= 0 ? " disabled" : ""} aria-label="the run before">◀</button>
      <div class="rv-btitle"><div class="rv-bname"><h2>${esc(b.title)}</h2><span class="sub"><code>${esc(b.run)}</code> · ${esc(b.days || "no piece yet")} · <span class="rv-chip">${esc(b.state_words)}</span>${b.folded ? ` · <span class="rv-chip dim">an engine live has left</span>` : ""}${b.next ? ` · ${esc(b.next)}` : ""}</span></div></div>
      ${strip}
      <button class="btn ghost" data-rv="step" data-v="1"${where >= R().walk.length - 1 ? " disabled" : ""} aria-label="the run after">▶</button></div>`;
    const left = `<section class="panel rv-played"><h3>${b.kind === "tune" ? `<span class="rv-num-k">2</span> The search` : `<span class="rv-num-k">2</span> Played`}</h3>${part("rv-pbody", playedBody(b))}</section>`;
    const right = `<section class="panel rv-tpanel" id="rv-tp">${part("rv-test", testHtml(b))}</section>`;
    return `${head}${part("rv-strip5", stripHtml(b), 'class="panel rv-strip5"')}<div class="rv-main${b.kind === "tune" ? "" : " rv-stick"}">${left}${right}</div>${footHtml(b)}`;
  }
  // The road scrolls sideways on a narrow page: the chosen run's mark is brought into view on
  // load and on a jump (beside the lane names, which stay put), and kept where the reader left
  // it on any other draw.
  const roadBox = () => (S.el && typeof S.el.querySelector === "function" ? S.el.querySelector(".rv-scroll") : null);
  function placeRoad() {
    const box = roadBox();
    if (!box) return;
    if (S.centredFor === S.run) { box.scrollLeft = S.roadX || 0; }
    else {
      const mk = box.querySelector(".rv-mark.on"), lane = box.querySelector(".rv-lane");
      if (mk && box.scrollWidth > box.clientWidth) {
        const r = mk.getBoundingClientRect(), b = box.getBoundingClientRect(), lw = lane ? lane.getBoundingClientRect().width : 0;
        box.scrollLeft += r.left + r.width / 2 - (b.left + lw + (b.width - lw) / 2);
      }
      S.centredFor = S.run;
    }
    S.roadX = box.scrollLeft;
    box.addEventListener("scroll", () => { S.roadX = box.scrollLeft; }, { passive: true });
  }
  // What a redraw would lose, carried across it: the focus (found again by its tag, first class,
  // id or data-rv and data-v) and, with scrolls, each box that scrolls on its own. Returns what
  // puts them back once the new drawing is in.
  const BOXES = [".rv-chartwrap", ".rv-gridwrap"];
  const quoted = (x) => String(x).replace(/["\\]/g, "\\$&");
  function focusOf(a) {
    if (!a || typeof a.getAttribute !== "function") return null;
    const tag = String(a.tagName || "").toLowerCase(), cls = a.classList && a.classList[0] ? "." + a.classList[0] : "";
    if (a.id) return `${tag}[id="${quoted(a.id)}"]`;
    const rv = a.getAttribute("data-rv"), v = a.getAttribute("data-v");
    return rv ? `${tag}${cls}[data-rv="${quoted(rv)}"]` + (v == null ? ":not([data-v])" : `[data-v="${quoted(v)}"]`) : null;
  }
  function keep(root, scrolls) {
    if (!root || typeof root.querySelectorAll !== "function") return () => {};
    const a = document.activeElement, at = a && a !== root && root.contains(a) ? focusOf(a) : null;
    const was = !scrolls ? [] : BOXES.map((q) => [q, [...root.querySelectorAll(q)].map((e) => [e.scrollTop, e.scrollLeft])]);
    return () => {
      for (const [q, xs] of was) root.querySelectorAll(q).forEach((e, i) => { if (xs[i]) { e.scrollTop = xs[i][0]; e.scrollLeft = xs[i][1]; } });
      const f = at ? root.querySelector(at) : null;
      if (f && typeof f.focus === "function") f.focus({ preventScroll: true });
    };
  }
  // A screen's test in view sticks under the page's header (app.css): the header's height,
  // measured on each draw and when the window is resized, is where it sticks.
  function placeTop() {
    const top = typeof document.querySelector === "function" ? document.querySelector(".top") : null;
    if (top && S.el && S.el.style && typeof S.el.style.setProperty === "function") S.el.style.setProperty("--rv-top", (top.offsetHeight || 0) + "px");
  }
  // The whole tab drawn again: on a jump, an outcome, a model built again. The same run keeps
  // its focus and scrolls.
  function draw() {
    if (!S.el) return;
    const same = S.drawnRun === S.run, y = window.scrollY, back = keep(S.el, same);
    ensurePick();
    S.parts = {};
    S.el.innerHTML = road() + `<div id="rv-board">${boardHtml()}</div>`;
    S.drawnRun = S.run;
    S.tk = tkey(view());
    placeTop();
    placeRoad();
    back();
    fills(view());
    window.scrollTo(0, y);
  }
  // One part drawn again, and only when its drawing changed: an unchanged part keeps its nodes,
  // so a hover, the focus and a scroll in it stay. False when the part is not on the page.
  function swap(id, html) {
    if (S.parts[id] === html) return true;
    const e = S.el && typeof S.el.querySelector === "function" ? S.el.querySelector(`[id="${id}"]`) : null;
    if (!e) return false;
    const back = keep(e, true);
    e.innerHTML = html;
    S.parts[id] = html;
    back();
    return true;
  }
  // The parts the test in view feeds: the chart's mark, the panel itself and the lit knob.
  function drawTest() {
    const b = board();
    if (!b) return;
    const ok = swap("rv-pbody", playedBody(b)) && swap("rv-test", testHtml(b)) && swap("rv-strip5", stripHtml(b));
    if (!ok) draw();
    fills(view());
  }
  // A poll (the screen's view read again) changes only what the view feeds: the strip's track
  // and words, the played body and the test in view. The road, the strip of facts and every
  // unchanged part stay as the reader left them. A page with no transport yet (the view's first
  // answer), or a root that cannot be searched, is drawn whole.
  function refresh() {
    const b = board(), v = view();
    if (!S.el || !b) return;
    const ok = typeof S.el.querySelector === "function" && (!v || b.kind === "tune" || S.el.querySelector('[id="rv-track"]'));
    if (!ok) { draw(); return; }
    if (v && b.kind !== "tune") {
      swap("rv-track", trackHtml(v));
      const sc = S.el.querySelector('[id="rv-scrub"]');
      if (sc) sc.max = String(Math.max(v.story.length || 0, 1));
    }
    swap("rv-pbody", playedBody(b));
    swap("rv-test", testHtml(b));
    S.tk = tkey(v);
    drawT();
  }

  function drawT() {
    const b = board(), v = view();
    if (!S.el || !b || !v) return;
    const t = tNow(v), L = Math.max(v.story.length || 0, 1);
    const set = (id, f) => { const e = document.getElementById(id); if (e) f(e); };
    set("rv-head", (e) => { if (e.style) e.style.left = ((100 * Math.min(L, Math.max(0, t))) / L).toFixed(2) + "%"; });
    set("rv-scrub", (e) => { e.value = t; });
    set("rv-clock", (e) => { e.textContent = clockWords(v, t); });
    set("rv-written", (e) => { e.textContent = writtenWords(v, t); });
    set("rv-play", (e) => { e.textContent = S.playing ? "Pause" : "Play"; });
    set("rv-now", (e) => { e.className = "btn ghost" + (S.t == null ? " on" : ""); });
    const key = tkey(v);
    if (key !== S.tk) { S.tk = key; swap("rv-pbody", playedBody(b)); swap("rv-test", testHtml(b)); }
    fills(v);
  }
  // What the board shows of the story at the playhead: each row's state, the pair in play, and
  // whether its share is known (the share itself moves the fill in place).
  function tkey(v) {
    if (!v) return "";
    const t = tNow(v), ip = ipKey(v);
    return v.rows.map((r) => (rowAt(v, r.key, t) || "-")[0]).join("") + "|" + (ip || "") + "|" + (ip && isNum(shareAt(v, ip)) ? 1 : 0);
  }
  function tick(ts) {
    const v = view();
    if (!S.playing || !v) return;
    const L = v.story.length, dt = Math.max(0, Math.min(0.1, (ts - S.last) / 1000));
    S.last = ts;
    S.t += ((dt * S.speed * L) / STORY) * (pauseAt(v, S.t) ? RUSH : 1);
    if (S.t >= L) { S.playing = false; S.t = v.story.now != null ? null : L; }
    drawT();
    if (S.playing) S.raf = requestAnimationFrame(tick);
  }
  function play(on) {
    const v = view();
    if (typeof cancelAnimationFrame === "function") cancelAnimationFrame(S.raf);
    S.playing = !!(on && v && v.story.length > 0 && typeof requestAnimationFrame === "function");
    if (S.playing) {
      if (S.t == null || S.t >= v.story.length) S.t = 0;
      S.last = typeof performance !== "undefined" ? performance.now() : 0;
      S.raf = requestAnimationFrame(tick);
    }
    drawT();
  }
  function follow() { play(false); S.t = null; draw(); }

  // ------------------------------------------------------------------ live
  function fetchLive() {
    const b = board();
    clearInterval(S.poll); S.poll = 0;
    if (!b || b.kind === "tune" || !(b.state === "in play" || b.state === "paused")) return null;
    const get = () => fetch("/api/screen/" + encodeURIComponent(b.folder), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null)).then((v) => { if (v) { S.views[b.folder] = v; if (board() && board().folder === b.folder) refresh(); } }).catch(() => null);
    S.poll = setInterval(() => { if (document.visibilityState === "visible") get(); }, POLL * 1000);
    return get();
  }

  // ------------------------------------------------------------------ the tab
  function page(M) { S.M = M; return `<div id="runs-view" class="rv"></div>`; }
  // A model with no road, or a road with no run, says so (and draws the road when it has one).
  function empty(el, M) {
    clearInterval(S.poll); S.poll = 0;
    play(false); S.run = null; S.pick = null; S.t = null;
    el.innerHTML = (M.road ? road() : "") + `<section class="panel"><p class="empty">${esc(M.road ? M.road.none : "No road in this model.")}</p></section>`;
    return null;
  }
  function mount(el, M) {
    S.M = M; S.el = el;
    if (!S.sized) { S.sized = true; window.addEventListener("resize", placeTop, { passive: true }); }
    if (!M.road || !Object.keys(M.road.boards || {}).length) return empty(el, M);
    readHash(); writeHash(); draw();
    return fetchLive();
  }
  // The model built again (about once a minute, when a record changed): the tab is drawn again
  // in place, keeping the run, the outcome, the test in view, the focus and the scrolls.
  function renew(M) {
    S.M = M;
    if (!S.el) return null;
    if (!M.road || !Object.keys(M.road.boards || {}).length) return empty(S.el, M);
    readHash(); writeHash(); draw();
    return fetchLive();
  }
  function go(run) { if (!R().boards[run]) return; play(false); S.t = null; S.run = run; S.pick = null; ensurePick(); writeHash(); draw(); fetchLive(); }
  // On a narrow page the panels stack: a tap on a test brings its panel into view.
  function showTest() {
    const tp = S.el && typeof S.el.querySelector === "function" ? S.el.querySelector('[id="rv-tp"]') : null;
    const pp = tp && S.el.querySelector(".rv-played");
    if (!tp || !pp || typeof tp.getBoundingClientRect !== "function" || typeof tp.scrollIntoView !== "function") return;
    const a = tp.getBoundingClientRect(), b = pp.getBoundingClientRect();
    if (a.top >= b.bottom - 1) tp.scrollIntoView({ block: "start", behavior: "smooth" });
  }
  // Side by side, a key or the panel's button that moves the test in view to a row or cell out
  // of the window brings it in by the nearest edge (below the page's header); one in sight stays
  // put, and so does a click's. Stacked, the reader is on the panel: the page holds still.
  function showMark() {
    const q = (sel) => (S.el && typeof S.el.querySelector === "function" ? S.el.querySelector(sel) : null);
    const tp = q('[id="rv-tp"]'), pp = q(".rv-played"), pb = q('[id="rv-pbody"]');
    const mk = pb && typeof pb.querySelector === "function" ? pb.querySelector('.on[data-rv="row"]') : null;
    if (!tp || !pp || !mk || typeof mk.getBoundingClientRect !== "function" || typeof window.scrollBy !== "function") return;
    if (tp.getBoundingClientRect().top >= pp.getBoundingClientRect().bottom - 1) return;
    const hd = typeof document.querySelector === "function" ? document.querySelector(".top") : null;
    const top = hd && typeof hd.getBoundingClientRect === "function" ? Math.max(0, hd.getBoundingClientRect().bottom) : 0;
    const r = mk.getBoundingClientRect(), H = window.innerHeight || 0;
    if (r.top < top) window.scrollBy(0, r.top - top - 8);
    else if (H && r.bottom > H) window.scrollBy(0, r.bottom - H + 8);
  }
  function pickTest(key) {
    if (!picked(key)) return false;
    S.pick = key;
    writeHash();
    drawTest();
    return true;
  }
  function act(what, v) {
    if (what === "run") { go(v); return true; }
    if (what === "step") { const w = R().walk, i = w.indexOf(S.run) + Number(v); if (i >= 0 && i < w.length && i !== w.indexOf(S.run)) { go(w[i]); return true; } return false; }
    if (what === "outcome") { const b = board(); if (b && (R().outcomes || []).includes(v)) { S.outcome = v === b.played.measure ? null : v; writeHash(); draw(); return true; } return false; }
    if (what === "row") { const did = pickTest(v); if (did) showTest(); return did; }
    if (what === "test") { const b = board(); if (!b || b.kind === "tune") return false; const nb = neighbours(b), m = Number(v) < 0 ? nb.prev : nb.next; const did = m ? pickTest(m.key) : false; if (did) showMark(); return did; }
    if (what === "play") { play(!S.playing); return true; }
    if (what === "now") { follow(); return true; }
    if (what === "speed") { const k = Number(v); if (SPEEDS.includes(k)) { S.speed = k; draw(); return true; } return false; }
    if (what === "scrub") { const w = view(), x = Number(v); if (w && v != null && v !== "" && isFinite(x)) { play(false); S.t = Math.max(0, Math.min(w.story.length, x)); drawT(); return true; } return false; }
    return false;
  }
  // Left and right: the runs along the road. Up and down: the test in view, the one before and
  // the one after. True only when it did something; never with a modifier held (the browser's
  // own shortcuts, such as Alt+Left for back) nor in a field.
  function key(e) {
    if (!S.el || !S.M || !S.M.road || !S.run) return false;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return false;
    const t = e.target && e.target.tagName;
    if (t === "INPUT" || t === "SELECT" || t === "TEXTAREA") return false;
    if (e.key === "ArrowLeft") return act("step", -1);
    if (e.key === "ArrowRight") return act("step", 1);
    if (e.key === "ArrowUp") return act("test", -1);
    if (e.key === "ArrowDown") return act("test", 1);
    return false;
  }
  function stop() { play(false); clearInterval(S.poll); S.poll = 0; S.el = null; }
  window.RunsView = { page, mount, renew, act, key, stop, state: () => ({ run: S.run, outcome: outcome(), pick: S.pick, polling: !!S.poll, t: S.t, playing: S.playing, speed: S.speed }) };
})();
