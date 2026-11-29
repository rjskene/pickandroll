// Season Sim Lab: the Runs tab (PR runs view). The road of the programme's runs on top, one run's
// board under it in three panels (Built, Played, Read). Every figure is the model's (road.py and
// the screen view for a screen in play); this file only lays them out and moves between them.
(function () {
  "use strict";
  const POLL = 15;
  // open: the folds the reader opened, by name; parts: each part's last drawing (swap).
  const S = { M: null, el: null, run: null, panel: "played", views: {}, poll: 0, about: false, pick: null, pop: null, t: null, playing: false, speed: 1, raf: 0, last: 0, tk: "", open: {}, parts: {}, drawnRun: null };
  // The transport (as the Screen tab's): the story plays in STORY seconds at 1x, a pause between
  // pieces RUSH times faster.
  const SPEEDS = [1, 3, 10], STORY = 40, RUSH = 6;
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" }[c]));
  const isNum = (v) => typeof v === "number" && isFinite(v);
  const O = (o) => S.M.outcomes[o] || { share: false, better: 1, label: o };
  const fx = (v, d) => (isNum(v) ? v.toFixed(d) : "n/a");
  const pm = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + " pts" : fx(v, 2));
  const val = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + "%" : fx(v, 2));
  const signed = (v, o) => (!isNum(v) ? "n/a" : (v > 0 ? "+" : v < 0 ? "−" : "") + pm(Math.abs(v), o));
  const R = () => S.M.road;
  const board = () => (S.M && S.M.road && S.M.road.boards ? S.M.road.boards[S.run] : undefined);
  const SHAPE = { up: "▲", down: "▼", level: "●" };
  const when = (t) => (t ? new Date(t).toLocaleString("en-US", { timeZone: "America/Chicago", month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) + " CT" : "n/a");
  // A fold, drawn open when the reader left it open (S.open, by its name), so a redraw keeps it.
  const fold = (k, cls, summary, body) => `<details${cls ? ` class="${cls}"` : ""} data-fold="${k}"${S.open[k] ? " open" : ""}><summary>${summary}</summary>${body}</details>`;
  // A part of the tab that a poll may draw again alone (swap): its drawing is kept to compare.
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

  // ------------------------------------------------------------------ the hash
  // #runs/<run>/<panel>: a link opens on that run and panel; a run not on the road opens on the
  // first (the run in play, else the newest played); no run named keeps the one in view, else
  // the first.
  function readHash() {
    const parts = (location.hash || "").slice(1).split("/");
    const run = parts[1] ? decodeURIComponent(parts[1]) : null;
    const panel = parts[2];
    const was = S.run;
    S.run = run ? (R().boards[run] ? run : R().first) : S.run && R().boards[S.run] ? S.run : R().first;
    if (was !== S.run) { play(false); S.t = null; S.pick = null; S.pop = null; }
    if (R().panels.includes(panel)) S.panel = panel;
  }
  function writeHash() {
    const h = "#runs/" + encodeURIComponent(S.run || "") + "/" + S.panel;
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
    const what = x.kind !== "tune" && h && isNum(h.n) ? ` · ${h.tests} separate tests, ${h.n} clearly better${brk}` : "";
    return `<button class="rv-mark${x.folded ? " folded" : ""}${on}" data-rv="run" data-v="${esc(x.run)}" title="${esc(x.run)} · ${esc(x.state_words)}${esc(what)}">${inner}</button>`;
  }
  const LEGEND = { played: "played", "in play": "in play", paused: "paused", word: "waits for your word", later: "later" };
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
    const stands = !st ? "" : fold("stands", "rv-stands", `<span class="k">Where it stands · ${esc(st.date)}</span> ${esc(st.lines[0])}`, `<p class="sub">${esc(st.label)}</p><ul>${st.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`);
    const legend = `<div class="rv-legend">${Object.keys(LEGEND).map((k) => `<span>${markShape(k)}${esc(LEGEND[k])}</span>`).join("")}<span class="rv-dim-key">dimmed: an engine live has left</span></div>`;
    return `<p class="rv-knobline">${esc(r.knob_line)}</p>${stands}<section class="panel rv-road"><div class="rv-roadhead"><h2>The road</h2>${legend}<button class="rv-i" data-rv="about" aria-label="how to read this">i</button></div>
      <div class="rv-scroll"><div class="rv-grid" style="grid-template-columns: 104px repeat(${cols}, minmax(96px, 1fr))"><div></div>${head}${lanes}</div></div></section>`;
  }

  // ------------------------------------------------------------------ built
  function dots(n) {
    const k = Math.min(isNum(n) ? n : 0, 60), per = 10, out = [];
    for (let i = 0; i < k; i++) out.push(`<circle class="rv-dot" style="animation-delay:${(i * 12)}ms" cx="${14 + (i % per) * 9}" cy="${30 + Math.floor(i / per) * 9}" r="3"/>`);
    return out.join("");
  }
  const stepOf = (m) => (m.values ? `${m.values.a} → ${m.values.b}` : m.nudge || "");
  // The row a board shows as chosen: the one picked, else the pair in play, else the model's
  // (the knob row with the largest change, else the first listed).
  function chosenKey(b) {
    if (S.pick && picked(S.pick)) return S.pick;
    const live = S.views[b.folder];
    const ip = ipKey(live);
    if (ip && picked(ip)) return ip;
    return b.built.chosen || null;
  }
  // This test, in plain words: the knob, what it does, today's value and the test's.
  function thisTest(b, m0) {
    if (!m0) return "";
    const m = atT(m0);
    const P = b.played, sit = m.situation ? R().situation_words[m.situation] || m.situation : null;
    const today = m.engine ? "on" : m.values ? m.values.a : null;
    const test = m.engine ? "off" : m.values ? m.values.b : m.nudge;
    const live = S.views[b.folder], playing = live && ipKey(live) === m.key;
    const st = playing ? "in play" : m.state, means = playing ? (R().state_means || {})["in play"] : m.means;
    const state = !isNum(m.mean) && means ? `<small class="rv-this-state">${esc(st)}: ${esc(means)}</small>` : "";
    const brk = m.bracket && P.bracket ? `<p class="sub">${esc(P.bracket.line)}</p>` : "";
    return `<div class="rv-this"><span class="k">This test${m.test ? ` · ${esc(m.test)} of ${esc(P.tests)}` : ""}</span>
      <p class="rv-this-big"><b>${esc(m.label)}</b>${m.plain ? `: ${esc(m.plain)}` : ""}.</p>
      <p class="rv-this-step">${today != null ? `Today <b>${esc(today)}</b>. ` : ""}In this test <b>${esc(test)}</b>${sit ? `, in the <b>${esc(sit)}</b> only` : ""}. Nothing else changed.</p>${state}${brk}</div>`;
  }
  // The screen's knobs as switches, all at today's setting but the one this test moves.
  function switches(B, m) {
    if (!B.knobs || !B.knobs.length) return "";
    const lit = m ? (m.engine ? "engine" : m.knob) : null;
    const sw = (k) => {
      const on = k.knob === lit;
      return `<span class="rv-sw${on ? " lit" : ""}" title="${esc(k.label)}: ${esc(k.plain || "")}${k.today != null ? ` · today ${esc(k.today)}` : ""}"><i></i>${esc(k.label)}${on ? ` <b>${esc(m.engine ? "on → off" : stepOf(m))}</b>` : ""}</span>`;
    };
    return `<div class="rv-switches"><span class="k">The knobs on this screen's list · each test moves one, the rest stay at today's</span><div class="rv-sws">${B.knobs.map(sw).join("")}</div></div>`;
  }
  function builtPanel(b) {
    const B = b.built;
    const held = `<div class="rv-held"><span class="k">The same on both sides of every test</span><div>${B.held.map((h) => `<span class="rv-hchip${h.small ? " small" : ""}" title="${esc(h.code)}">${esc(h.text)}</span>`).join("")}</div></div>`;
    if (B.kind === "tune") {
      const step = (k, big, small) => `<div class="rv-flow-step"><span class="k">${esc(k)}</span><b>${big}</b><small>${small}</small></div>`;
      return `<div class="rv-flow">${step("search", esc(B.search || "n/a"), B.levers.map(esc).join(" · ") || "no knob")}<span class="rv-arrow">→</span>${step("take", "one value a knob", `<span class="rv-q" data-rv="rule">${esc(B.takes)}</span>`)}<span class="rv-arrow">→</span>${step("test", esc(B.test || "n/a"), B.rivals.map(esc).join(" · "))}</div>${S.panel === "built" ? held : ""}`;
    }
    const m = picked(chosenKey(b));
    const W = 360;
    const svg = `<svg class="rv-deal" viewBox="0 0 ${W} 100" role="img" aria-label="the same seasons played both ways">
      <text x="14" y="16" class="rv-svgk">${esc(B.paths)} simulated seasons</text>${dots(B.paths)}
      <path class="rv-wire" d="M106 45 C150 45, 156 27, 196 27"/><path class="rv-wire" d="M106 55 C150 55, 156 79, 196 79"/>
      <rect class="rv-arm" x="196" y="10" width="156" height="34" rx="6"/><text x="206" y="31" class="rv-svgb">A</text><text x="222" y="31" class="rv-svgs">${esc(B.arms.a)}</text>
      <rect class="rv-arm rv-arm-b" x="196" y="62" width="156" height="34" rx="6"/><text x="206" y="83" class="rv-svgb">B</text><text x="222" y="83" class="rv-svgs">${esc(B.arms.b)}</text></svg>`;
    const sit = B.kind === "situation" ? situationStrip(B, m) : "";
    // Out of focus: the test and its switches; the seasons and what stays the same wait for focus.
    if (S.panel !== "built") return `${thisTest(b, m)}${switches(B, m)}${sit}`;
    return `${thisTest(b, m)}<div class="rv-bgrid"><div>${switches(B, m)}${sit}</div>${svg}</div>${held}`;
  }
  function situationStrip(B, m) {
    const lit = m && m.situation ? R().situation_words[m.situation] || m.situation : null;
    const seg = (w) => `<span class="rv-seg${lit === w ? " lit" : ""}">${esc(w)}</span>`;
    return `<div class="rv-sit"><small>season</small><div class="rv-segs">${B.phases.map(seg).join("")}</div><small>standing</small><div class="rv-segs">${B.bands.map(seg).join("")}</div></div>`;
  }
  // The mark a row's key names on the board, wherever the chart keeps it.
  function picked(key) {
    const P = board().played;
    for (const g of P.groups || []) for (const m of g.marks) if (m.key === key) return m;
    if (P.engine && P.engine.key === key) return P.engine;
    for (const ln of P.lines || []) {
      if (ln.static && ln.static.key === key) return ln.static;
      for (const c of Object.values(ln.cells)) if (c.key === key) return c;
    }
    return null;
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
    const means = meansOf(m), oc = m.outcome || o, brk = m.bracket ? board().played.bracket : null;
    const head = m.alone || `The fresh screen's test of ${m.label || ""}, ${stepOf(m)}, in every situation at once.`;
    const got = isNum(m.mean) ? `Change${brk ? " in " + brk.label.toLowerCase() : ""}: ${signed(m.mean, oc)} ± ${pm(m.se, oc)}${m.words ? " · " + m.words : ""}` : `${m.state || ""}${means ? ": " + means : ""}`;
    return [head, `${m.label || ""}: ${m.plain || ""}`, got, brk ? brk.line : "", m.code ? `(${m.code})` : ""].filter(Boolean).join("\n");
  }
  // A screen's chart: a line a row, the knob's name on its first, the values beside, one axis,
  // and every row's difference with its SE in one column at the right.
  const NUMX = 606, CHARTW = 720, TALL = 28;
  const figure = (m, o) => (isNum(m.mean) ? `${signed(m.mean, o)} ± ${pm(m.se, o)}` : m.state || "");
  function screenChart(P, live, only) {
    const rows = (only || P.groups).reduce((n, g) => n + g.marks.length, 0) + (P.engine && !only ? 1 : 0);
    const o = P.measure, dom = P.domain || 1, x0 = 262, x1 = 590, H = rows > TALL ? 13 : 15;
    const pick = chosenKey(board());
    let y = 8;
    const parts = [];
    const ip = ipKey(live);
    const line = (m0, first, label) => {
      const m = atT(m0), state = m.key === ip ? "in play" : m.state;
      const mm = state === "in play" ? Object.assign({}, m, { state, mean: null }) : m;
      const g = `<g class="rv-row${m.key === pick ? " on" : ""}" data-rv="row" data-v="${esc(m.key)}"><title>${esc(tipOf(mm, o))}</title><rect class="rv-hit" x="0" y="${y - 7}" width="${CHARTW}" height="${H}"/><text class="rv-tnum" x="16" y="${y + 3}" text-anchor="end">${esc(m.test)}</text>${first ? `<text class="rv-svgl" x="24" y="${y + 3}">${esc(label)}</text>` : ""}<text class="rv-svgs" x="172" y="${y + 3}">${esc(m.engine ? "on against off" : stepOf(m))}</text>${whisker(mm, o, dom, x0, x1, y, { bare: true })}${state === "in play" && live ? progressBar(live, x0, x1, y) : ""}<text class="rv-fig${isNum(m.mean) ? "" : " rv-figw"}" x="${NUMX}" y="${y + 4}">${esc(state === "in play" ? "in play" : figure(m, o))}</text></g>`;
      y += H;
      return g;
    };
    for (const g of only || P.groups) {
      g.marks.forEach((m, i) => parts.push(line(m, i === 0, g.label)));
      parts.push(`<line class="rv-sep" x1="4" y1="${y - 6}" x2="${CHARTW}" y2="${y - 6}"/>`);
      y += 3;
    }
    if (P.engine && !only) {
      y += 6;
      parts.push(`<text class="rv-svgk" x="24" y="${y}">Live's own update, taken whole: the number is on against off</text>`);
      y += 14;
      parts.push(line(P.engine, true, P.engine.label));
    }
    // The header and the axis's ends stay in view; a long screen's rows scroll between them.
    const z = xOf(0, dom, x0, x1), box = `viewBox="0 0 ${CHARTW} 16" style="max-width:${CHARTW}px"`;
    const head = `<svg class="rv-chart" ${box} aria-hidden="true"><text class="rv-svgk" x="4" y="12">test</text><text class="rv-svgk" x="${NUMX}" y="12">change ± SE</text><text class="rv-svgs" x="${z}" y="12" text-anchor="middle">0</text></svg>`;
    const foot = `<svg class="rv-chart" ${box} aria-hidden="true"><line class="rv-zero" x1="${z}" y1="0" x2="${z}" y2="4"/><text class="rv-svgs" x="${x0}" y="13">◀ worse</text><text class="rv-svgs" x="${x1}" y="13" text-anchor="end">better ▶</text></svg>`;
    const body = `<svg class="rv-chart" viewBox="0 0 ${CHARTW} ${y}" style="max-width:${CHARTW}px" role="img" aria-label="each pair's difference on ${esc(P.measure_label)}"><line class="rv-zero" x1="${z}" y1="0" x2="${z}" y2="${y}"/>${parts.join("")}</svg>`;
    return `<div class="rv-chartwrap">${head}<div class="rv-chartbox">${body}</div>${foot}</div>`;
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
    return `${done} of ${all} tests written${S.t == null ? "" : " by then"}`;
  }
  // The bracket's column (c.bracket) reads on the title odds, on its own axis (P.bracket): the
  // standings are final before the bracket, so the shared axis is the other cells'.
  function gridChart(P, live) {
    const W = 80, x0 = 6, x1 = W - 6, B = P.bracket;
    const ip = ipKey(live), pick = chosenKey(board());
    const cell = (m0, c, none) => {
      const brk = !!(c && c.bracket && B), cls = brk ? " rv-brk" : "";
      if (!m0) return `<td class="rv-gc none${cls}"${none ? ` title="${esc(none)}"` : ""}></td>`;
      const o = brk ? B.outcome : P.measure, dom = (brk ? B.domain : P.domain) || 1;
      const m = atT(m0), play = m.key === ip, mm = play ? Object.assign({}, m, { state: "in play", mean: null }) : m;
      return `<td class="rv-gc${cls}${m.key === pick ? " on" : ""}${play ? " play" : ""}" data-rv="row" data-v="${esc(m.key)}" title="${esc(tipOf(mm, P.measure))}"><svg viewBox="0 0 ${W} ${play ? 33 : 27}">${m.test ? `<text class="rv-tnum" x="1" y="7">${esc(m.test)}</text>` : ""}<line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="14"/>${whisker(mm, o, dom, x0, x1, 8, { number: isNum(m.mean), below: true, gap: 14 })}${play ? progressBar(live, x0, x1, 29, true) : ""}</svg></td>`;
    };
    const th = (c) => (c.bracket && B ? `<th class="rv-brk" title="${esc(B.line)}">${esc(c.label)}<small>${esc(B.label.toLowerCase())}</small></th>` : `<th>${esc(c.label)}</th>`);
    const head = `<tr><th></th><th class="rv-ref">all situations</th>${P.columns.map(th).join("")}</tr>`;
    const rows = P.lines.map((ln) => `<tr><th title="${esc(ln.label)}: ${esc(ln.plain || "")}"><b>${esc(ln.label)}</b><small>${esc(stepOf(Object.values(ln.cells)[0] || ln))}</small></th>${cell(ln.static, null, ln.no_static)}${P.columns.map((c) => cell(ln.cells[c.axis + "." + c.situation], c)).join("")}</tr>`).join("");
    const brk = B ? `<p class="sub rv-brkline">${esc(B.line)}</p>` : "";
    return `<div class="rv-gridwrap"><table class="rv-gridt">${head}${rows}</table></div><p class="sub">Each number is one test.${P.static_from ? ` First column: the same step in every situation at once (the fresh screen, ${esc(P.static_from)}).` : ""}</p>${brk}`;
  }
  function tuneChart(P) {
    const o = P.measure, dom = P.domain || 1, x0 = 236, x1 = 570, H = 18;
    const lad = P.ladders.map((ld) => {
      let y = 12;
      const rows = ld.rungs.map((r) => { const g = `<text class="rv-svgs" x="150" y="${y + 3}">${esc(r.value != null ? r.value : r.nudge)}${r.taken ? " · kept" : ""}</text>${whisker(r, o, dom, x0, x1, y, { ring: r.taken, bare: true })}<text class="rv-fig" x="${NUMX}" y="${y + 4}">${esc(figure(r, o))}</text>`; y += H; return g; }).join("");
      return `<div class="rv-ladder"><span class="k">${esc(ld.label)}${ld.from != null ? ` · from ${esc(ld.from)}` : ""}</span> <b class="${ld.searched ? "" : "rv-dimw"}">${esc(ld.words)}</b>
        ${ld.rungs.length ? `<svg class="rv-chart" viewBox="0 0 ${CHARTW} ${y}"><line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="${y - 6}"/>${rows}</svg>` : ""}</div>`;
    }).join("");
    const T = P.test, run = T.run;
    const tile = (label, d, oc) => `<div class="rv-tile"><b class="rv-${d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"}">${SHAPE[d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"]} ${esc(signed(d.mean, oc))}</b><small>± ${esc(pm(d.se, oc))} · ${esc(label)}</small></div>`;
    const test = !T.played || !run ? `<p class="empty">The test on ${esc(T.season || "its season")}: ${esc(T.status)}</p>`
      : `<div class="rv-test"><span class="k">The test on ${esc(T.season)} · ${esc(T.against || run.rivals)}</span>
        <div class="rv-tiles">${tile(`playoff odds, ${P.change}`, run.made_playoffs, "made_playoffs")}${tile(`final rank, ${P.change}`, run.rank, "rank")}<div class="rv-tile rv-verdict"><span class="rv-chip big">${esc(T.verdict)}</span><small>finish: ${esc(run.finish)}</small></div></div>
        <p class="rv-aside">${esc(T.aside)} · ${esc(signed(run.measure.mean, o))} ± ${esc(pm(run.measure.se, o))}</p></div>`;
    return `<p class="rv-how">The search: each rung tests one value of one knob, the ${esc(P.change)} in ${esc(P.measure_label.toLowerCase())}; the value it kept is ringed.</p>${lad}${test}`;
  }
  // The Played panel when another panel is in focus: the counts and the few largest marks, at a
  // size that reads; the whole chart when it is in focus (2).
  const SUMMARY = 5;
  function playedSummary(b) {
    const P = b.played, o = P.measure;
    const all = b.kind === "tune" ? [] : b.kind === "situation"
      ? P.lines.flatMap((ln) => Object.values(ln.cells).map((c) => Object.assign({}, c, { label: ln.label })))
      : P.groups.flatMap((g) => g.marks);
    const counts = b.read.tiles.filter((t) => isNum(t.n)).map((t) => `<span class="rv-count"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b> ${esc(t.label)}</span>`).join("");
    const more = `<button class="rv-more" data-rv="panel" data-v="played">all of it (2)</button>`;
    if (b.kind === "tune") {
      const T = P.test, run = T.run;
      return `<ul class="rv-sum">${P.ladders.map((ld) => `<li><b>${esc(ld.label)}</b> ${esc(ld.words)}</li>`).join("")}</ul>
        ${run ? `<div class="rv-counts"><span class="rv-count">playoff odds <b>${esc(signed(run.made_playoffs.mean, "made_playoffs"))}</b> ± ${esc(pm(run.made_playoffs.se, "made_playoffs"))}</span><span class="rv-count">final rank <b>${esc(signed(run.rank.mean, "rank"))}</b> ± ${esc(pm(run.rank.se, "rank"))}</span></div><p><span class="rv-chip big">${esc(T.verdict)}</span></p>` : `<p class="empty">${esc(T.status)}</p>`}${more}`;
    }
    const top = all.filter((m) => isNum(m.mean) && !m.bracket).sort((a, c) => Math.abs(c.mean) - Math.abs(a.mean)).slice(0, SUMMARY);
    const rows = top.map((m) => `<li class="rv-sumrow" title="${esc(tipOf(m, o))}"><span class="rv-${esc(m.look || "level")}">${SHAPE[m.look] || "●"}</span><span><b>${esc(m.label)}</b> ${esc(stepOf(m))}${m.situation ? " · " + esc(R().situation_words[m.situation] || m.situation) : ""}</span><span class="rv-sumfig">${esc(figure(m, o))}</span></li>`).join("");
    const list = top.length ? `<span class="k">The ${top.length} largest changes against today's settings, in ${esc(P.measure_label.toLowerCase())}</span><ul class="rv-sum">${rows}</ul>` : `<p class="empty">No test is written yet.</p>`;
    return `${testsHead(P)}<div class="rv-counts">${counts}</div>${list}${more}`;
  }
  // A screen's count of separate tests, and that each moves one knob alone: where the eye lands.
  const testsHead = (P) => (isNum(P.tests) ? `<p class="rv-tests"><b>${esc(P.tests)}</b> separate tests · ${esc(P.alone)}</p>` : "");
  function testLine(b) {
    const m = picked(chosenKey(b));
    return m && m.alone ? `<p class="rv-testline">${esc(m.alone)}</p>` : "";
  }
  function playedBody(b) {
    const P = b.played, live = S.views[b.folder];
    if (S.panel !== "played") return playedSummary(b);
    if (b.kind === "tune") return tuneChart(P);
    const how = `<p class="rv-how">The ${esc(P.change)}, in ${esc(P.measure_label.toLowerCase())}: ${esc(P.how)}.</p>`;
    if (b.kind === "situation") return testsHead(P) + how + gridChart(P, live) + testLine(b);
    return testsHead(P) + how + screenChart(P, live) + testLine(b);
  }

  // ------------------------------------------------------------------ read
  function readPanel(b) {
    const T = b.read;
    const tiles = T.tiles.map((t) => isNum(t.n)
      ? `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b><small>${esc(t.label)}</small></div>`
      : `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look ? esc(signed(t.mean, t.outcome)) : esc(val(t.mean, t.outcome))}</b><small>± ${esc(pm(t.se, t.outcome))} · ${esc(t.label)}</small></div>`).join("");
    const r = T.reading;
    const reading = r ? `<div class="rv-reading"><span class="k"><span class="badge ${esc(r.level)}">${esc(r.level)}</span> the lead's reading · ${esc(r.date)}</span><p class="rv-clamp">${esc(r.text)}</p>${fold("reading", "", "more", `<p>${esc(r.text)}</p>`)}</div>` : `<p class="empty">${esc(T.no_reading)}</p>`;
    return `<div class="rv-tiles">${tiles}</div><p><span class="rv-chip big">${esc(T.chip)}</span></p>${reading}${fold("not", "rv-not", "What this does not show", `<ul>${T.not_shown.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`)}`;
  }

  // ------------------------------------------------------------------ the board
  const PANEL_NAMES = { built: "Built", played: "Played", read: "Read" };
  function boardHtml() {
    const b = board();
    if (!b) return `<section class="panel"><p class="empty">${esc(R().none)}</p></section>`;
    const panels = R().panels.map((p, i) => {
      const body = p === "built" ? part("rv-bbody", builtPanel(b)) : p === "played" ? part("rv-pbody", playedBody(b)) : readPanel(b);
      return `<section class="panel rv-p${p === S.panel ? " on" : ""}"><h3><button class="rv-ph" data-rv="panel" data-v="${p}"><span class="rv-num-k">${i + 1}</span> ${PANEL_NAMES[p]}</button></h3>${body}</section>`;
    }).join("");
    const where = R().walk.indexOf(b.run);
    return `<div class="rv-bhead"><button class="btn ghost" data-rv="step" data-v="-1"${where <= 0 ? " disabled" : ""} aria-label="the run before">◀</button>
      <div class="rv-btitle"><h2>${esc(b.title)}</h2><span class="sub"><code>${esc(b.run)}</code> · ${esc(b.days || "no piece yet")} · <span class="rv-chip">${esc(b.state_words)}</span>${b.folded ? ` · <span class="rv-chip dim">an engine live has left</span>` : ""}${b.next ? ` · ${esc(b.next)}` : ""}</span></div>
      ${b.kind === "tune" ? "" : piecesStrip(S.views[b.folder])}
      <button class="btn ghost" data-rv="step" data-v="1"${where >= R().walk.length - 1 ? " disabled" : ""} aria-label="the run after">▶</button></div>
      <div class="rv-panels">${panels}</div>`;
  }
  function aboutHtml() {
    if (!S.about) return "";
    return `<div class="rv-pop" role="dialog" aria-label="how to read this"><button class="rv-x" data-rv="about" aria-label="close">×</button><h3>How to read this</h3><ul>${R().about.map((a) => `<li><b>${esc(a.term)}</b>: ${esc(a.words)}</li>`).join("")}</ul></div>`;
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
  function testPop() {
    const b = board();
    if (S.pop !== "test" || !b || b.kind === "tune") return "";
    const m0 = picked(S.pick);
    if (!m0) return "";
    const m = Object.assign({}, atT(m0));
    if (m.key === ipKey(view())) Object.assign(m, { state: "in play", mean: null });
    const P = b.played, brk = m.bracket ? P.bracket : null, o = brk ? brk.outcome : P.measure, sit = m.situation ? R().situation_words[m.situation] || m.situation : null;
    const means = meansOf(m), label = brk ? brk.label : P.measure_label;
    const head = `<h3>${m.test ? `Test ${esc(m.test)} of ${esc(P.tests)}: ` : ""}${esc(m.label)}</h3><p class="rv-pop-plain">${esc(m.plain || "")}</p><p>${esc(m.alone || "The fresh screen's test of this step, in every situation at once.")}</p>${brk ? `<p class="rv-pop-plain">${esc(brk.line)}</p>` : ""}`;
    let body;
    if (!isNum(m.mean)) body = `<p class="empty">${esc(m.state || "")}${means ? ": " + esc(means) : ""}</p>`;
    else {
      const tile = (v, se, oc, label, look) => `<div class="rv-tile"><b class="rv-${esc(look || "level")}">${SHAPE[look] || "●"} ${esc(signed(v, oc))}</b><small>± ${esc(pm(se, oc))} · ${esc(label)}</small></div>`;
      const looks = R().looks || {};
      const tiles = `<div class="rv-tiles">${tile(m.mean, m.se, o, `${label.toLowerCase()}, ${looks[m.look] || ""}`, m.look)}${m.odds ? tile(m.odds.mean, m.odds.se, "made_playoffs", `playoff odds, ${looks[m.odds.look] || ""}`, m.odds.look) : ""}</div>`;
      const se = m.seasons;
      const seasons = se ? `<span class="k">Season by season · each bar one simulated season's change</span>${seasonBars(se, o)}<p class="sub">${esc(se.better)} of ${esc(se.diffs.length)} seasons better with the change, ${esc(se.worse)} worse, ${esc(se.same)} the same.</p>` : `<p class="sub">This record keeps no season-by-season changes.</p>`;
      const days = isNum(m.days) && sit ? `<p>The seat spent <b>${esc(Math.round(100 * m.days))}%</b> of its days in the ${esc(sit)}: the change was in force only then.</p>` : "";
      const counts = m.counts && m.counts.length ? `<table class="rv-ptab"><tr><th></th><th>today</th><th>this test</th></tr>${m.counts.map((c) => `<tr><td>${esc(c.what)}</td><td>${esc(fx(c.today, 1))}</td><td>${esc(fx(c.test, 1))}</td></tr>`).join("")}</table>` : "";
      body = tiles + days + seasons + counts;
    }
    const rec = m.record ? `<p class="sub">Its record: <code>${esc(m.record)}</code></p>` : "";
    return `<div class="rv-pop rv-tpop" role="dialog" aria-label="one test"><button class="rv-x" data-rv="close" aria-label="close">×</button>${head}${body}${rec}</div>`;
  }
  function ruleHtml() {
    if (S.pop !== "rule" || !board() || !board().built.rule) return "";
    return `<div class="rv-pop" role="dialog" aria-label="the search's rule"><button class="rv-x" data-rv="close" aria-label="close">×</button><h3>The search's rule</h3><ol class="rv-rule">${(board().built.rule_plain || []).map((x) => `<li>${esc(x)}</li>`).join("")}</ol>${fold("exact", "rv-exact", "The record's exact words", `<p class="sub">${esc(board().built.rule)}</p>`)}</div>`;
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
  const popsHtml = () => aboutHtml() + ruleHtml() + testPop();
  // What a redraw would lose, carried across it: the folds the reader opened or shut (into
  // S.open, which the drawing reads), the focus (found again by its tag, first class, id or
  // data-rv and data-v, or its fold's summary) and, with scrolls, each box that scrolls on its
  // own. Returns what puts them back once the new drawing is in.
  const BOXES = [".rv-chartbox", ".rv-chartwrap", ".rv-gridwrap", ".rv-pop"];
  const quoted = (x) => String(x).replace(/["\\]/g, "\\$&");
  function focusOf(a) {
    if (!a || typeof a.getAttribute !== "function") return null;
    const tag = String(a.tagName || "").toLowerCase(), cls = a.classList && a.classList[0] ? "." + a.classList[0] : "";
    if (a.id) return `${tag}[id="${quoted(a.id)}"]`;
    const rv = a.getAttribute("data-rv"), v = a.getAttribute("data-v");
    if (rv) return `${tag}${cls}[data-rv="${quoted(rv)}"]` + (v == null ? ":not([data-v])" : `[data-v="${quoted(v)}"]`);
    const d = tag === "summary" ? a.parentElement : null;
    return d && d.getAttribute("data-fold") ? `details[data-fold="${quoted(d.getAttribute("data-fold"))}"] > summary` : null;
  }
  function keep(root, scrolls) {
    if (!root || typeof root.querySelectorAll !== "function") return () => {};
    for (const d of root.querySelectorAll("details[data-fold]")) S.open[d.getAttribute("data-fold")] = d.open;
    const a = document.activeElement, at = a && a !== root && root.contains(a) ? focusOf(a) : null;
    const was = !scrolls ? [] : BOXES.map((q) => [q, [...root.querySelectorAll(q)].map((e) => [e.scrollTop, e.scrollLeft])]);
    return () => {
      for (const [q, xs] of was) root.querySelectorAll(q).forEach((e, i) => { if (xs[i]) { e.scrollTop = xs[i][0]; e.scrollLeft = xs[i][1]; } });
      const f = at ? root.querySelector(at) : null;
      if (f && typeof f.focus === "function") f.focus({ preventScroll: true });
    };
  }
  // The whole tab drawn again: on a jump, a panel, a pick, a pop-out, a model built again. The
  // same run keeps its folds, focus and scrolls; a new run's folds start shut (the road's stays).
  function draw() {
    if (!S.el) return;
    const same = S.drawnRun === S.run, y = window.scrollY, back = keep(S.el, same);
    if (!same) S.open = { stands: !!S.open.stands };
    S.parts = {};
    S.el.innerHTML = road() + `<div id="rv-board">${boardHtml()}</div>` + part("rv-pops", popsHtml());
    S.drawnRun = S.run;
    S.tk = tkey(view());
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
  // A poll (the screen's view read again) changes only what the view feeds: the strip's track
  // and words, the test the board is on, the played body and an open test's pop-out. The road,
  // the Read panel and every unchanged part stay as the reader left them. A page with no strip
  // yet (the view's first answer), or a root that cannot be searched, is drawn whole.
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
    swap("rv-bbody", builtPanel(b));
    swap("rv-pbody", playedBody(b));
    swap("rv-pops", popsHtml());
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
    if (key !== S.tk) { S.tk = key; swap("rv-bbody", builtPanel(b)); swap("rv-pbody", playedBody(b)); swap("rv-pops", popsHtml()); }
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
    el.innerHTML = (M.road ? road() : "") + `<section class="panel"><p class="empty">${esc(M.road ? M.road.none : "No road in this model.")}</p></section>`;
    return null;
  }
  function mount(el, M) {
    S.M = M; S.el = el;
    // A fold the reader opens or shuts is kept by name, for the next drawing.
    if (typeof el.addEventListener === "function") el.addEventListener("toggle", (e) => { const d = e.target; if (d && typeof d.getAttribute === "function" && d.getAttribute("data-fold")) S.open[d.getAttribute("data-fold")] = d.open; }, true);
    if (!M.road || !Object.keys(M.road.boards || {}).length) return empty(el, M);
    readHash(); writeHash(); draw();
    return fetchLive();
  }
  // The model built again (about once a minute, when a record changed): the tab is drawn again
  // in place, keeping the run, the panel, the folds, the focus and the scrolls.
  function renew(M) {
    S.M = M;
    if (!S.el) return null;
    if (!M.road || !Object.keys(M.road.boards || {}).length) return empty(S.el, M);
    readHash(); writeHash(); draw();
    return fetchLive();
  }
  function go(run) { if (!R().boards[run]) return; play(false); S.t = null; S.run = run; S.pick = null; S.pop = null; writeHash(); draw(); fetchLive(); }
  function act(what, v) {
    if (what === "run") go(v);
    else if (what === "step") { const w = R().walk, i = w.indexOf(S.run) + Number(v); if (i >= 0 && i < w.length && i !== w.indexOf(S.run)) { go(w[i]); return true; } return false; }
    else if (what === "panel") { if (S.panel !== v) { S.panel = v; writeHash(); draw(); } }
    else if (what === "row") { if (S.pick === v && S.pop === "test") S.pop = null; else { S.pick = v; S.pop = "test"; } draw(); }
    else if (what === "play") play(!S.playing);
    else if (what === "now") follow();
    else if (what === "speed") { const k = Number(v); if (SPEEDS.includes(k)) { S.speed = k; draw(); } }
    else if (what === "scrub") { const w = view(), x = Number(v); if (w && v != null && v !== "" && isFinite(x)) { play(false); S.t = Math.max(0, Math.min(w.story.length, x)); drawT(); } }
    else if (what === "about") { S.about = !S.about; draw(); }
    else if (what === "rule") { S.pop = "rule"; draw(); }
    else if (what === "close") { if (!S.pop && !S.about) return false; S.pop = null; S.about = false; draw(); }
    return true;
  }
  // Left and right: the runs along the road. Up and down, or 1, 2, 3: the panels. Escape: a pop-out.
  // True only when it did something; never with a modifier held (the browser's own shortcuts,
  // such as Alt+Left for back) nor in a field.
  function key(e) {
    if (!S.el || !S.M || !S.M.road || !S.run) return false;
    if (e.altKey || e.ctrlKey || e.metaKey || e.shiftKey) return false;
    const t = e.target && e.target.tagName;
    if (t === "INPUT" || t === "SELECT" || t === "TEXTAREA") return false;
    const P = R().panels, i = P.indexOf(S.panel);
    if (e.key === "ArrowLeft") return act("step", -1);
    if (e.key === "ArrowRight") return act("step", 1);
    if (e.key === "ArrowUp" && i > 0) return act("panel", P[i - 1]);
    if (e.key === "ArrowDown" && i < P.length - 1) return act("panel", P[i + 1]);
    if (["1", "2", "3"].includes(e.key) && P[Number(e.key) - 1]) return act("panel", P[Number(e.key) - 1]);
    if (e.key === "Escape") return act("close");
    return false;
  }
  function stop() { play(false); clearInterval(S.poll); S.poll = 0; S.el = null; }
  window.RunsView = { page, mount, renew, act, key, stop, state: () => ({ run: S.run, panel: S.panel, pick: S.pick, pop: S.pop, about: S.about, polling: !!S.poll, t: S.t, playing: S.playing, speed: S.speed }) };
})();
