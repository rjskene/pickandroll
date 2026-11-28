// Season Sim Lab: the Runs tab (PR runs view). The road of the programme's runs on top, one run's
// board under it in three panels (Built, Played, Read). Every figure is the model's (road.py and
// the screen view for a screen in play); this file only lays them out and moves between them.
(function () {
  "use strict";
  const POLL = 15;
  const S = { M: null, el: null, run: null, panel: "played", views: {}, poll: 0, about: false, pick: null, pop: null };
  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#x27;" }[c]));
  const isNum = (v) => typeof v === "number" && isFinite(v);
  const O = (o) => S.M.outcomes[o] || { share: false, better: 1, label: o };
  const fx = (v, d) => (isNum(v) ? v.toFixed(d) : "n/a");
  const pm = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + " pts" : fx(v, 2));
  const val = (v, o) => (!isNum(v) ? "n/a" : O(o).share ? fx(100 * v, 1) + "%" : fx(v, 2));
  const signed = (v, o) => (!isNum(v) ? "n/a" : (v > 0 ? "+" : v < 0 ? "−" : "") + pm(Math.abs(v), o));
  const R = () => S.M.road;
  const board = () => R().boards[S.run];
  const SHAPE = { up: "▲", down: "▼", level: "●" };

  // ------------------------------------------------------------------ the hash
  // #runs/<run>/<panel>: a link opens on that run and panel; with none, the run in play, else
  // the newest played.
  function readHash() {
    const parts = (location.hash || "").slice(1).split("/");
    const run = parts[1] ? decodeURIComponent(parts[1]) : null;
    const panel = parts[2];
    S.run = run && R().boards[run] ? run : S.run && R().boards[S.run] ? S.run : R().first;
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
    const what = x.kind !== "tune" && x.headline && isNum(x.headline.n) ? ` · ${x.headline.tests} separate tests, ${x.headline.n} clearly better` : "";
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
    const stands = !st ? "" : `<details class="rv-stands"><summary><span class="k">Where it stands · ${esc(st.date)}</span> ${esc(st.lines[0])}</summary><p class="sub">${esc(st.label)}</p><ul>${st.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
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
    if (live && live.in_play && live.in_play.key && picked(live.in_play.key)) return live.in_play.key;
    return b.built.chosen || null;
  }
  // This test, in plain words: the knob, what it does, today's value and the test's.
  function thisTest(b, m) {
    if (!m) return "";
    const P = b.played, sit = m.situation ? R().situation_words[m.situation] || m.situation : null;
    const today = m.engine ? "on" : m.values ? m.values.a : null;
    const test = m.engine ? "off" : m.values ? m.values.b : m.nudge;
    const live = S.views[b.folder], playing = live && live.in_play && live.in_play.key === m.key;
    const st = playing ? "in play" : m.state, means = playing ? (R().state_means || {})["in play"] : m.means;
    const state = !isNum(m.mean) && means ? `<small class="rv-this-state">${esc(st)}: ${esc(means)}</small>` : "";
    return `<div class="rv-this"><span class="k">This test${m.test ? ` · ${esc(m.test)} of ${esc(P.tests)}` : ""}</span>
      <p class="rv-this-big"><b>${esc(m.label)}</b>${m.plain ? `: ${esc(m.plain)}` : ""}.</p>
      <p class="rv-this-step">${today != null ? `Today <b>${esc(today)}</b>. ` : ""}In this test <b>${esc(test)}</b>${sit ? `, in the <b>${esc(sit)}</b> only` : ""}. Nothing else changed.</p>${state}</div>`;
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
      return `<div class="rv-flow">${step("search", esc(B.search || "n/a"), B.levers.map(esc).join(" · ") || "no knob")}<span class="rv-arrow">→</span>${step("take", "one value a knob", `<span class="rv-q" data-rv="rule">${esc(B.takes)}</span>`)}<span class="rv-arrow">→</span>${step("test", esc(B.test || "n/a"), B.rivals.map(esc).join(" · "))}</div>${held}`;
    }
    const m = picked(chosenKey(b));
    const W = 360;
    const svg = `<svg class="rv-deal" viewBox="0 0 ${W} 100" role="img" aria-label="the same seasons played both ways">
      <text x="14" y="16" class="rv-svgk">${esc(B.paths)} simulated seasons</text>${dots(B.paths)}
      <path class="rv-wire" d="M106 45 C150 45, 156 27, 196 27"/><path class="rv-wire" d="M106 55 C150 55, 156 79, 196 79"/>
      <rect class="rv-arm" x="196" y="10" width="156" height="34" rx="6"/><text x="206" y="31" class="rv-svgb">A</text><text x="222" y="31" class="rv-svgs">${esc(B.arms.a)}</text>
      <rect class="rv-arm rv-arm-b" x="196" y="62" width="156" height="34" rx="6"/><text x="206" y="83" class="rv-svgb">B</text><text x="222" y="83" class="rv-svgs">${esc(B.arms.b)}</text></svg>`;
    const sit = B.kind === "situation" ? situationStrip(B, m) : "";
    return `${thisTest(b, m)}${switches(B, m)}${sit}${svg}${held}`;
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
        ? `<text class="rv-svgs" x="${c}" y="${y + 16}" text-anchor="middle">${esc(words)}</text>`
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
      ? `<text class="rv-num" x="${(x0 + x1) / 2}" y="${y + 16}" text-anchor="middle">${esc(signed(m.mean, o))}</text>`
      : `<text class="rv-num" x="${Math.max(xa, xb) + 5}" y="${y + 4}">${esc(signed(m.mean, o))}</text>`;
    return `<line class="rv-whisk" x1="${xa}" y1="${y}" x2="${xb}" y2="${y}"/>${ring}${mk}${num}`;
  }
  // A test's hover: that it moved alone, what the knob does, its number or what its state means,
  // and the code's own words last.
  function tipOf(m, o) {
    const means = m.means || (R().state_means || {})[m.state];
    const head = m.alone || `The fresh screen's test of ${m.label || ""}, ${stepOf(m)}, in every situation at once.`;
    const got = isNum(m.mean) ? `Change: ${signed(m.mean, o)} ± ${pm(m.se, o)}${m.words ? " · " + m.words : ""}` : `${m.state || ""}${means ? ": " + means : ""}`;
    return [head, `${m.label || ""}: ${m.plain || ""}`, got, m.code ? `(${m.code})` : ""].filter(Boolean).join("\n");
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
    const ip = live && live.in_play ? live.in_play.key : null;
    const line = (m, first, label) => {
      const state = m.key === ip ? "in play" : m.state;
      const mm = state === "in play" ? Object.assign({}, m, { state }) : m;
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
  function progressBar(live, x0, x1, y, full) {
    const p = live.in_play || {}, sf = p.so_far, share = sf && isNum(sf.share) ? sf.share : isNum(p.share) ? p.share : null;
    if (!isNum(share)) return "";
    const w = full ? x1 - x0 : (x1 - x0) * 0.4;
    return `<rect class="rv-pbar" x="${x1 - w}" y="${y - 3}" width="${w}" height="6" rx="3"/><rect class="rv-pfill" x="${x1 - w}" y="${y - 3}" width="${w * Math.min(1, share)}" height="6" rx="3"/>`;
  }
  function piecesStrip(live) {
    if (!live || !live.story) return "";
    const st = live.story, L = Math.max(st.length || 0, 1), x = (o) => (100 * Math.min(L, Math.max(0, o))) / L;
    const pcs = st.pieces.map((p) => `<i class="pc${p.to == null ? " open" : ""}" style="left:${x(p.from)}%;width:${Math.max(0.4, x(p.to == null ? L : p.to) - x(p.from))}%" title="piece ${p.index + 1}"></i>`).join("");
    const gaps = st.pauses.map((p) => `<i class="ps" style="left:${x(p.from)}%;width:${Math.max(0.4, x(p.to == null ? L : p.to) - x(p.from))}%"></i>`).join("");
    const lands = st.landings.map((l) => `<i class="ld" style="left:${x(l.t)}%"></i>`).join("");
    const now = st.now != null ? `<i class="hd" style="left:${x(st.now)}%"></i>` : "";
    return `<div class="rv-strip"><span class="k">The pieces · ${esc(live.counts.played)} played of ${esc(live.counts.played + live.counts.left)}</span><div class="sc-track">${gaps}${pcs}${lands}${now}</div></div>`;
  }
  function gridChart(P, live) {
    const o = P.measure, dom = P.domain || 1, W = 80, x0 = 6, x1 = W - 6;
    const ip = live && live.in_play ? live.in_play.key : null, pick = chosenKey(board());
    const cell = (m) => {
      if (!m) return `<td class="rv-gc none"></td>`;
      const play = m.key === ip, mm = play ? Object.assign({}, m, { state: "in play" }) : m;
      return `<td class="rv-gc${m.key === pick ? " on" : ""}${play ? " play" : ""}" data-rv="row" data-v="${esc(m.key)}" title="${esc(tipOf(mm, o))}"><svg viewBox="0 0 ${W} ${play ? 40 : 34}">${m.test ? `<text class="rv-tnum" x="1" y="7">${esc(m.test)}</text>` : ""}<line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="20"/>${whisker(mm, o, dom, x0, x1, 11, { number: isNum(m.mean), below: true })}${play ? progressBar(live, x0, x1, 35, true) : ""}</svg></td>`;
    };
    const head = `<tr><th></th><th class="rv-ref">all situations</th>${P.columns.map((c) => `<th>${esc(c.label)}</th>`).join("")}</tr>`;
    const rows = P.lines.map((ln) => `<tr><th title="${esc(ln.label)}: ${esc(ln.plain || "")}"><b>${esc(ln.label)}</b><small>${esc(stepOf(Object.values(ln.cells)[0] || ln))}</small></th>${cell(ln.static)}${P.columns.map((c) => cell(ln.cells[c.axis + "." + c.situation])).join("")}</tr>`).join("");
    return `<div class="rv-gridwrap"><table class="rv-gridt">${head}${rows}</table></div><p class="sub">Each numbered cell is one test.${P.static_from ? ` Beside each line, the same step tested in every situation at once, in the fresh screen (${esc(P.static_from)}).` : ""}</p>`;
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
    const counts = b.read.tiles.filter((t) => isNum(t.n)).map((t) => `<span class="rv-count"><b class="rv-${esc(t.look)}">${SHAPE[t.look] || ""} ${esc(t.n)}</b> ${esc(t.label)}</span>`).join("");
    const more = `<button class="rv-more" data-rv="panel" data-v="played">all of it (2)</button>`;
    if (b.kind === "tune") {
      const T = P.test, run = T.run;
      return `<ul class="rv-sum">${P.ladders.map((ld) => `<li><b>${esc(ld.label)}</b> ${esc(ld.words)}</li>`).join("")}</ul>
        ${run ? `<div class="rv-counts"><span class="rv-count">playoff odds <b>${esc(signed(run.made_playoffs.mean, "made_playoffs"))}</b> ± ${esc(pm(run.made_playoffs.se, "made_playoffs"))}</span><span class="rv-count">final rank <b>${esc(signed(run.rank.mean, "rank"))}</b> ± ${esc(pm(run.rank.se, "rank"))}</span></div><p><span class="rv-chip big">${esc(T.verdict)}</span></p>` : `<p class="empty">${esc(T.status)}</p>`}${more}`;
    }
    const top = all.filter((m) => isNum(m.mean)).sort((a, c) => Math.abs(c.mean) - Math.abs(a.mean)).slice(0, SUMMARY);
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
  function playedPanel(b) {
    const P = b.played, live = S.views[b.folder];
    if (S.panel !== "played") return playedSummary(b) + (b.kind === "tune" ? "" : piecesStrip(live));
    if (b.kind === "tune") return tuneChart(P);
    const how = `<p class="rv-how">The ${esc(P.change)}, in ${esc(P.measure_label.toLowerCase())}: ${esc(P.how)}.</p>`;
    if (b.kind === "situation") return testsHead(P) + how + gridChart(P, live) + testLine(b) + piecesStrip(live);
    return testsHead(P) + how + screenChart(P, live) + testLine(b) + piecesStrip(live);
  }

  // ------------------------------------------------------------------ read
  function readPanel(b) {
    const T = b.read;
    const tiles = T.tiles.map((t) => isNum(t.n)
      ? `<div class="rv-tile"><b class="rv-${esc(t.look)}">${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b><small>${esc(t.label)}</small></div>`
      : `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look ? esc(signed(t.mean, t.outcome)) : esc(val(t.mean, t.outcome))}</b><small>± ${esc(pm(t.se, t.outcome))} · ${esc(t.label)}</small></div>`).join("");
    const r = T.reading;
    const reading = r ? `<div class="rv-reading"><span class="k"><span class="badge ${esc(r.level)}">${esc(r.level)}</span> the lead's reading · ${esc(r.date)}</span><p class="rv-clamp">${esc(r.text)}</p><details><summary>more</summary><p>${esc(r.text)}</p></details></div>` : `<p class="empty">${esc(T.no_reading)}</p>`;
    return `<div class="rv-tiles">${tiles}</div><p><span class="rv-chip big">${esc(T.chip)}</span></p>${reading}<details class="rv-not"><summary>What this does not show</summary><ul>${T.not_shown.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
  }

  // ------------------------------------------------------------------ the board
  const PANEL_NAMES = { built: "Built", played: "Played", read: "Read" };
  function boardHtml() {
    const b = board();
    if (!b) return `<section class="panel"><p class="empty">${esc(R().none)}</p></section>`;
    const panels = R().panels.map((p, i) => {
      const body = p === "built" ? builtPanel(b) : p === "played" ? playedPanel(b) : readPanel(b);
      return `<section class="panel rv-p${p === S.panel ? " on" : ""}"><h3><button class="rv-ph" data-rv="panel" data-v="${p}"><span class="rv-num-k">${i + 1}</span> ${PANEL_NAMES[p]}</button></h3>${body}</section>`;
    }).join("");
    const where = R().walk.indexOf(b.run);
    return `<div class="rv-bhead"><button class="btn ghost" data-rv="step" data-v="-1"${where <= 0 ? " disabled" : ""} aria-label="the run before">◀</button>
      <div><h2>${esc(b.title)}</h2><span class="sub"><code>${esc(b.run)}</code> · ${esc(b.days || "no piece yet")} · <span class="rv-chip">${esc(b.state_words)}</span>${b.folded ? ` · <span class="rv-chip dim">an engine live has left</span>` : ""}${b.next ? ` · ${esc(b.next)}` : ""}</span></div>
      <button class="btn ghost" data-rv="step" data-v="1"${where >= R().walk.length - 1 ? " disabled" : ""} aria-label="the run after">▶</button></div>
      <div class="rv-panels">${panels}</div>`;
  }
  function aboutHtml() {
    if (!S.about) return "";
    return `<div class="rv-pop" role="dialog" aria-label="how to read this"><button class="rv-x" data-rv="about" aria-label="close">×</button><h3>How to read this</h3><ul>${R().about.map((a) => `<li><b>${esc(a.term)}</b>: ${esc(a.words)}</li>`).join("")}</ul></div>`;
  }
  function ruleHtml() {
    if (S.pop !== "rule" || !board() || !board().built.rule) return "";
    return `<div class="rv-pop" role="dialog" aria-label="the search's rule"><button class="rv-x" data-rv="close" aria-label="close">×</button><h3>The search's rule</h3><p>${esc(board().built.rule)}</p></div>`;
  }
  function draw() {
    if (!S.el) return;
    const keep = window.scrollY;
    S.el.innerHTML = road() + `<div id="rv-board">${boardHtml()}</div>` + aboutHtml() + ruleHtml();
    window.scrollTo(0, keep);
  }

  // ------------------------------------------------------------------ live
  function fetchLive() {
    const b = board();
    clearInterval(S.poll); S.poll = 0;
    if (!b || b.kind === "tune" || !(b.state === "in play" || b.state === "paused")) return null;
    const get = () => fetch("/api/screen/" + encodeURIComponent(b.folder), { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : null)).then((v) => { if (v) { S.views[b.folder] = v; if (board() && board().folder === b.folder) draw(); } }).catch(() => null);
    S.poll = setInterval(() => { if (document.visibilityState === "visible") get(); }, POLL * 1000);
    return get();
  }

  // ------------------------------------------------------------------ the tab
  function page(M) { S.M = M; return `<div id="runs-view" class="rv"></div>`; }
  function mount(el, M) {
    S.M = M; S.el = el;
    if (!M.road || !Object.keys(M.road.boards).length) { el.innerHTML = road() + `<section class="panel"><p class="empty">${esc(M.road ? M.road.none : "No road in this model.")}</p></section>`; return null; }
    readHash(); writeHash(); draw();
    return fetchLive();
  }
  function go(run) { if (!R().boards[run]) return; S.run = run; S.pick = null; S.pop = null; writeHash(); draw(); fetchLive(); }
  function act(what, v) {
    if (what === "run") go(v);
    else if (what === "step") { const w = R().walk, i = w.indexOf(S.run) + Number(v); if (i >= 0 && i < w.length) go(w[i]); }
    else if (what === "panel") { if (S.panel !== v) { S.panel = v; writeHash(); draw(); } }
    else if (what === "row") { S.pick = S.pick === v ? null : v; draw(); }
    else if (what === "about") { S.about = !S.about; draw(); }
    else if (what === "rule") { S.pop = "rule"; draw(); }
    else if (what === "close") { S.pop = null; S.about = false; draw(); }
  }
  // Left and right: the runs along the road. Up and down, or 1, 2, 3: the panels. Escape: a pop-out.
  function key(e) {
    if (!S.el || !S.M || !S.M.road) return false;
    const t = e.target && e.target.tagName;
    if (t === "INPUT" || t === "SELECT" || t === "TEXTAREA") return false;
    const P = R().panels, i = P.indexOf(S.panel);
    if (e.key === "ArrowLeft") act("step", -1);
    else if (e.key === "ArrowRight") act("step", 1);
    else if (e.key === "ArrowUp" && i > 0) act("panel", P[i - 1]);
    else if (e.key === "ArrowDown" && i < P.length - 1) act("panel", P[i + 1]);
    else if (["1", "2", "3"].includes(e.key)) act("panel", P[Number(e.key) - 1]);
    else if (e.key === "Escape") act("close");
    else return false;
    return true;
  }
  function stop() { clearInterval(S.poll); S.poll = 0; S.el = null; }
  window.RunsView = { page, mount, act, key, stop, state: () => ({ run: S.run, panel: S.panel, pick: S.pick, about: S.about, polling: !!S.poll }) };
})();
