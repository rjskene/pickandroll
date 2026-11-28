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
      ? `<span class="rv-prog"><i style="width:${(100 * h.done / h.listed).toFixed(1)}%"></i></span><small>${esc(h.done)} of ${esc(h.listed)}${x.kind === "tune" ? " levers" : " pairs"}</small>` : "";
    if (x.kind === "tune") return `${h.chip ? `<span class="rv-chip">${esc(h.chip)}</span>` : ""}${prog}`;
    return `<b class="rv-n">${esc(h.n)}</b><small>${esc(h.words)}</small>${prog}`;
  }
  function mark(x) {
    const inner = `${markShape(x.state)}<span class="rv-hl">${headline(x)}</span>`;
    if (!x.run) return `<span class="rv-mark rv-empty" title="${esc(x.state_words)}">${inner}</span>`;
    const on = x.run === S.run ? " on" : "";
    return `<button class="rv-mark${x.folded ? " folded" : ""}${on}" data-rv="run" data-v="${esc(x.run)}" title="${esc(x.run)} · ${esc(x.state_words)}">${inner}<span class="rv-name">${esc(x.run)}</span></button>`;
  }
  function road() {
    const r = R(), cols = r.stations.length;
    const line = r.line;
    const head = r.stations.map((s) => s.key === "engine"
      ? `<div class="rv-st rv-st-line"><b>${esc(s.label)}</b>${line ? `<small>${esc(line.title)} · ${esc(line.date)}</small>` : ""}</div>`
      : `<div class="rv-st"><b>${esc(s.label)}</b></div>`).join("");
    const lanes = r.lanes.map((l) => `<div class="rv-lane t${l.tone % 4}"><b>${esc(l.name)}</b></div>` + r.stations.map((s) => {
      if (s.key === "engine") return `<div class="rv-cell rv-cross"${line ? ` title="${esc(line.title)}: ${esc(line.takes_in.join(", "))}"` : ""}><i></i></div>`;
      const here = r.marks.filter((x) => x.station === s.key && x.ruleset === l.ruleset);
      return `<div class="rv-cell">${here.map(mark).join("")}</div>`;
    }).join("")).join("");
    const st = r.stands;
    const stands = !st ? "" : `<details class="rv-stands"><summary><span class="k">Where it stands · ${esc(st.date)}</span> ${esc(st.lines[0])}</summary><p class="sub">${esc(st.label)}</p><ul>${st.lines.map((x) => `<li>${esc(x)}</li>`).join("")}</ul></details>`;
    const legend = `<div class="rv-legend">${["played", "in play", "paused", "word", "later"].map((k) => `<span>${markShape(k)}${esc({ played: "played", "in play": "in play", paused: "paused", word: "waits for your word", later: "later" }[k])}</span>`).join("")}<span class="rv-dim-key">dimmed: an engine live has left</span></div>`;
    return `${stands}<section class="panel rv-road"><div class="rv-roadhead"><h2>The road</h2><button class="rv-i" data-rv="about" aria-label="how to read this">i</button></div>
      <div class="rv-scroll"><div class="rv-grid" style="grid-template-columns: 116px repeat(${cols}, minmax(104px, 1fr))"><div></div>${head}${lanes}</div></div>${legend}</section>`;
  }

  // ------------------------------------------------------------------ built
  function dots(n) {
    const k = Math.min(isNum(n) ? n : 0, 60), per = 10, out = [];
    for (let i = 0; i < k; i++) out.push(`<circle class="rv-dot" style="animation-delay:${(i * 12)}ms" cx="${14 + (i % per) * 9}" cy="${40 + Math.floor(i / per) * 9}" r="3"/>`);
    return out.join("");
  }
  function builtPanel(b) {
    const B = b.built;
    const held = `<div class="rv-held"><span class="k">Held the same in both arms</span><div>${B.held.map((h) => `<span class="rv-hchip"><small>${esc(h.k)}</small> ${esc(h.v)}</span>`).join("")}</div></div>`;
    if (B.kind === "tune") {
      const step = (k, big, small) => `<div class="rv-flow-step"><span class="k">${esc(k)}</span><b>${big}</b><small>${small}</small></div>`;
      return `<div class="rv-flow">${step("search", esc(B.search || "n/a"), B.levers.map(esc).join(" · ") || "no lever")}<span class="rv-arrow">→</span>${step("take", "one value a lever", `<span class="rv-q" data-rv="rule">${esc(B.takes)}</span>`)}<span class="rv-arrow">→</span>${step("test", esc(B.test || "n/a"), B.rivals.map(esc).join(" · "))}</div>${held}`;
    }
    const W = 360;
    const svg = `<svg class="rv-deal" viewBox="0 0 ${W} 150" role="img" aria-label="the seasons dealt to two arms">
      <text x="14" y="22" class="rv-svgk">${esc(B.paths)} paths</text>${dots(B.paths)}
      <path class="rv-wire" d="M106 60 C150 60, 156 40, 196 40"/><path class="rv-wire" d="M106 70 C150 70, 156 100, 196 100"/>
      <rect class="rv-arm" x="196" y="22" width="156" height="36" rx="6"/><text x="210" y="38" class="rv-svgb">A</text><text x="224" y="38" class="rv-svgs">${esc(B.arms.a)}</text>
      <rect class="rv-arm rv-arm-b" x="196" y="82" width="156" height="36" rx="6"/><text x="210" y="98" class="rv-svgb">B</text><text x="224" y="98" class="rv-svgs">${esc(B.arms.b)}</text></svg>`;
    const sit = B.kind === "situation" ? situationStrip(B) : "";
    return `${svg}<div class="rv-moves"><span class="k">The one thing that moves</span><b>${esc(B.moves)}</b>${sit}</div>${held}`;
  }
  function situationStrip(B) {
    const lit = S.pick && board().played.lines ? litOf(S.pick) : null;
    const seg = (w) => `<span class="rv-seg${lit === w ? " lit" : ""}">${esc(w)}</span>`;
    return `<div class="rv-sit"><small>season</small><div class="rv-segs">${B.phases.map(seg).join("")}</div><small>standing</small><div class="rv-segs">${B.bands.map(seg).join("")}</div></div>`;
  }
  function litOf(key) {
    for (const ln of board().played.lines) for (const c of Object.values(ln.cells)) if (c.key === key) return R().situation_words[c.situation] || c.situation;
    return null;
  }

  // ------------------------------------------------------------------ played
  // One axis a chart: a difference's reach either side, right better for the seat.
  const xOf = (v, dom, x0, x1) => x0 + ((x1 - x0) * (1 + Math.max(-1, Math.min(1, v / dom)))) / 2;
  function whisker(m, o, dom, x0, x1, y, opts) {
    if (!isNum(m.mean)) {
      const words = m.state === "in play" ? "in play" : m.state || "";
      const c = (x0 + x1) / 2;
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
    const num = !(opts && opts.number) ? "" : opts.below
      ? `<text class="rv-num" x="${(x0 + x1) / 2}" y="${y + 16}" text-anchor="middle">${esc(signed(m.mean, o))}</text>`
      : `<text class="rv-num" x="${Math.max(xa, xb) + 5}" y="${y + 4}">${esc(signed(m.mean, o))}</text>`;
    return `<line class="rv-whisk" x1="${xa}" y1="${y}" x2="${xb}" y2="${y}"/>${ring}${mk}${num}`;
  }
  const tipOf = (m, o) => `${m.label || ""}${m.nudge ? " · " + m.nudge : ""}: ${isNum(m.mean) ? signed(m.mean, o) + " ± " + pm(m.se, o) + " · " + (m.words || "") : m.state || ""}`;
  // A screen's chart: a line a row, the knob's name on its first, the values beside, one axis.
  function screenChart(P, live) {
    const o = P.measure, dom = P.domain || 1, x0 = 250, x1 = 640, H = 15;
    let y = 12;
    const parts = [];
    const ip = live && live.in_play ? live.in_play.key : null;
    const line = (m, first, label) => {
      const state = m.key === ip ? "in play" : m.state;
      const mm = state === "in play" ? Object.assign({}, m, { state }) : m;
      const g = `<g class="rv-row${m.key === S.pick ? " on" : ""}" data-rv="row" data-v="${esc(m.key)}"><title>${esc(tipOf(mm, o))}</title><rect class="rv-hit" x="0" y="${y - 7}" width="${x1}" height="${H}"/>${first ? `<text class="rv-svgl" x="4" y="${y + 3}">${esc(label)}</text>` : ""}<text class="rv-svgs" x="160" y="${y + 3}">${esc(m.engine ? "on against off" : m.values ? m.values.a + " → " + m.values.b : m.nudge || m.key)}</text>${whisker(mm, o, dom, x0, x1, y, { number: m.numbered })}${state === "in play" && live ? progressBar(live, x0, x1, y) : ""}</g>`;
      y += H;
      return g;
    };
    for (const g of P.groups) {
      g.marks.forEach((m, i) => parts.push(line(m, i === 0, g.label)));
      parts.push(`<line class="rv-sep" x1="4" y1="${y - 6}" x2="${x1}" y2="${y - 6}"/>`);
      y += 3;
    }
    if (P.engine) {
      y += 6;
      parts.push(`<text class="rv-svgk" x="4" y="${y}">The engine's own update, on against off</text>`);
      y += 14;
      parts.push(line(Object.assign({}, P.engine, { numbered: true }), true, "Live's update"));
    }
    const z = xOf(0, dom, x0, x1);
    const axis = `<line class="rv-zero" x1="${z}" y1="2" x2="${z}" y2="${y}"/><text class="rv-svgs" x="${x0}" y="${y + 12}">◀ worse</text><text class="rv-svgs" x="${x1}" y="${y + 12}" text-anchor="end">better ▶</text><text class="rv-svgs" x="${z}" y="${y + 12}" text-anchor="middle">0</text>`;
    return `<svg class="rv-chart" viewBox="0 0 ${x1 + 50} ${y + 18}" role="img" aria-label="each pair's difference on ${esc(P.measure_label)}">${axis}${parts.join("")}</svg>`;
  }
  function progressBar(live, x0, x1, y) {
    const p = live.in_play || {}, sf = p.so_far, share = sf && isNum(sf.share) ? sf.share : isNum(p.share) ? p.share : null;
    if (!isNum(share)) return "";
    const w = (x1 - x0) * 0.4;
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
  function gridChart(P) {
    const o = P.measure, dom = P.domain || 1, W = 80, x0 = 6, x1 = W - 6;
    const cell = (m) => !m ? `<td class="rv-gc none"></td>` : `<td class="rv-gc${m.key === S.pick ? " on" : ""}" data-rv="row" data-v="${esc(m.key)}" title="${esc(tipOf(m, o))}"><svg viewBox="0 0 ${W} 34"><line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="20"/>${whisker(m, o, dom, x0, x1, 11, { number: isNum(m.mean), below: true })}</svg></td>`;
    const head = `<tr><th></th><th class="rv-ref">fresh screen</th>${P.columns.map((c) => `<th>${esc(c.label)}</th>`).join("")}</tr>`;
    const rows = P.lines.map((ln) => `<tr><th><b>${esc(ln.label)}</b><small>${esc(ln.tag)}</small></th>${cell(ln.static)}${P.columns.map((c) => cell(ln.cells[c.axis + "." + c.situation])).join("")}</tr>`).join("");
    return `<div class="rv-gridwrap"><table class="rv-gridt">${head}${rows}</table></div><p class="sub">Each cell: B less A on ${esc(P.measure_label.toLowerCase())}, one SE either side${P.static_from ? `; the fresh screen's own step beside it (${esc(P.static_from)})` : ""}.</p>`;
  }
  function tuneChart(P) {
    const o = P.measure, dom = P.domain || 1, x0 = 250, x1 = 640, H = 18;
    const lad = P.ladders.map((ld) => {
      let y = 12;
      const rows = ld.rungs.map((r) => { const g = `<text class="rv-svgs" x="160" y="${y + 3}">${esc(r.value != null ? r.value : r.nudge)}${r.taken ? " · taken" : ""}</text>${whisker(r, o, dom, x0, x1, y, { ring: r.taken, number: true })}`; y += H; return g; }).join("");
      return `<div class="rv-ladder"><span class="k">${esc(ld.label)}${ld.from != null ? ` · from ${esc(ld.from)}` : ""}</span> <b class="${ld.searched ? "" : "rv-dimw"}">${esc(ld.words)}</b>
        ${ld.rungs.length ? `<svg class="rv-chart" viewBox="0 0 ${x1 + 50} ${y}"><line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="${y - 6}"/>${rows}</svg>` : ""}</div>`;
    }).join("");
    const T = P.test, run = T.run;
    const tile = (label, d, oc) => `<div class="rv-tile"><b class="rv-${d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"}">${SHAPE[d.side === "better" ? "up" : d.side === "worse" ? "down" : "level"]} ${esc(signed(d.mean, oc))}</b><small>± ${esc(pm(d.se, oc))} · ${esc(label)}</small></div>`;
    const test = !T.played || !run ? `<p class="empty">The test on ${esc(T.season || "its season")}: ${esc(T.status)}</p>`
      : `<div class="rv-test"><span class="k">The test on ${esc(T.season)} · against ${esc(run.rivals)}</span>
        <div class="rv-tiles">${tile("playoff odds, B less A", run.made_playoffs, "made_playoffs")}${tile("final rank, B less A", run.rank, "rank")}<div class="rv-tile rv-verdict"><span class="rv-chip big">${esc(T.verdict)}</span><small>finish: ${esc(run.finish)}</small></div></div>
        <p class="rv-aside">${esc(T.aside)} · ${esc(signed(run.measure.mean, o))} ± ${esc(pm(run.measure.se, o))}</p></div>`;
    return `<span class="k">The search, a lever a ladder · B less A on ${esc(P.measure_label.toLowerCase())}, the taken value ringed</span>${lad}${test}`;
  }
  function playedPanel(b) {
    const P = b.played, live = S.views[b.folder];
    if (b.kind === "tune") return tuneChart(P);
    if (b.kind === "situation") return gridChart(P) + piecesStrip(live);
    return `<span class="k">B less A on ${esc(P.measure_label.toLowerCase())} · a mark a pair, its whisker one SE</span>${screenChart(P, live)}${piecesStrip(live)}`;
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
