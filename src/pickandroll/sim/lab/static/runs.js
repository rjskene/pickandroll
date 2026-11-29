// Season Sim Lab: the Runs tab (PR runs view). The road of the programme's runs on top, one run's
// board under it in three panels (Built, Played, Read). Every figure is the model's (road.py and
// the screen view for a screen in play); this file only lays them out and moves between them.
(function () {
  "use strict";
  const POLL = 15;
  // open: the folds the reader opened, by name; parts: each part's last drawing (swap).
  // outcome: the outcome the chart reads on (S5), null for the board's own measure.
  const S = { M: null, el: null, run: null, panel: "played", views: {}, poll: 0, about: false, pick: null, pop: null, t: null, playing: false, speed: 1, raf: 0, last: 0, tk: "", open: {}, parts: {}, drawnRun: null, outcome: null };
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
  // #runs/<run>/<panel>[/<outcome>]: a link opens on that run, panel and outcome (none: the
  // board's own measure); a run not on the road opens on the first (the run in play, else the
  // newest played); no run named keeps the one in view, else the first.
  function readHash() {
    const parts = (location.hash || "").slice(1).split("/");
    const run = parts[1] ? decodeURIComponent(parts[1]) : null;
    const panel = parts[2];
    if (run) S.outcome = parts[3] && (R().outcomes || []).includes(parts[3]) ? parts[3] : null;
    const was = S.run;
    S.run = run ? (R().boards[run] ? run : R().first) : S.run && R().boards[S.run] ? S.run : R().first;
    if (was !== S.run) { play(false); S.t = null; S.pick = null; S.pop = null; }
    if (R().panels.includes(panel)) S.panel = panel;
  }
  function writeHash() {
    const o = board() && board().kind !== "tune" && S.outcome && S.outcome !== board().played.measure ? "/" + S.outcome : "";
    const h = "#runs/" + encodeURIComponent(S.run || "") + "/" + S.panel + o;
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
    const knob = fold("knob", "rv-knobq", "What is a knob?", `<p class="rv-knobline">${esc(r.knob_line)}</p>`);
    return `${stands}<section class="panel rv-road"><div class="rv-roadhead"><h2>The road</h2>${knob}${legend}<button class="rv-i" data-rv="about" aria-label="how to read this">i</button></div>
      <div class="rv-scroll"><div class="rv-grid" style="grid-template-columns: 104px repeat(${cols}, minmax(96px, 1fr))"><div></div>${head}${lanes}</div></div></section>`;
  }

  // ------------------------------------------------------------------ built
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
  // Out of focus (compact) the knob's plain line goes to the name's hover: the numbers come first.
  function thisTest(b, m0, compact) {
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
      <p class="rv-this-big"${compact && m.plain ? ` title="${esc(m.plain)}"` : ""}><b>${esc(m.label)}</b>${m.plain && !compact ? `: ${esc(m.plain)}` : ""}.</p>
      <p class="rv-this-step">${today != null ? `Today <b>${esc(today)}</b>. ` : ""}In this test <b>${esc(test)}</b>${sit ? `, in the <b>${esc(sit)}</b> only` : ""}. Nothing else changed.</p>${state}${brk}</div>`;
  }
  // The screen's knobs as switches, all at today's setting but the one this test moves; out of
  // focus they fold (the test's numbers and its picture come first).
  function switches(B, m, folded) {
    if (!B.knobs || !B.knobs.length) return "";
    const lit = m ? (m.engine ? "engine" : m.knob) : null;
    const sw = (k) => {
      const on = k.knob === lit;
      return `<span class="rv-sw${on ? " lit" : ""}" title="${esc(k.label)}: ${esc(k.plain || "")}${k.today != null ? ` · today ${esc(k.today)}` : ""}"><i></i>${esc(k.label)}${on ? ` <b>${esc(m.engine ? "on → off" : stepOf(m))}</b>` : ""}</span>`;
    };
    const head = "The knobs on this screen's list · each test moves one, the rest stay at today's";
    const body = `<div class="rv-sws">${B.knobs.map(sw).join("")}</div>`;
    if (folded) return fold("knobs", "rv-switches rv-kfold", `<span class="k">The ${esc(B.knobs.length)} knobs on this screen's list</span>`, `<p class="sub">${esc(head)}</p>${body}`);
    return `<div class="rv-switches"><span class="k">${esc(head)}</span>${body}</div>`;
  }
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
  // S3: the test in view's numbers, no click needed: every outcome its record holds (today's
  // settings, with the change, the change and its SE; the one it reads on marked), the seasons'
  // split and their strip, and what the seat did.
  function statCard(b, m0) {
    if (!m0) return "";
    const m = atT(m0), live = view(), playing = live && ipKey(live) === m.key, R0 = R();
    const sit = m.situation ? R0.situation_words[m.situation] || m.situation : null;
    const head = `<span class="k">${m.test ? `Test ${esc(m.test)}'s numbers` : "Its numbers"}${isNum(m.paths) ? ` · ${esc(num(m.paths))} seasons both ways` : ""}</span>`;
    if (playing || m.state !== "played" || !m.stats) {
      const st = playing ? "in play" : m.state, means = playing ? (R0.state_means || {})["in play"] : meansOf(m);
      const sf = playing && S.t == null && live.in_play ? live.in_play.so_far : null;
      const prog = sf && isNum(sf.done) && isNum(sf.total) ? `<p class="rv-sofar"><b>${esc(sf.done)}</b> of ${esc(sf.total)} seasons played so far</p>` : "";
      return `<div class="rv-stats">${head}<p class="sub">${esc(st || "")}${means ? ": " + esc(means) : ""}</p>${prog}</div>`;
    }
    const C = m.columns, ways = `${C.today} → ${C.test}`;
    const row = (r) => {
      const d = r.change, mark = d ? `<span class="rv-${esc(d.look || "level")}">${SHAPE[d.look] || SHAPE.level}</span> ` : "";
      const ch = d ? `<td>${mark}${esc(change(d, r.outcome))}</td>` : `<td class="rv-cannot" title="${esc((R0.state_means || {})[r.state] || "")}">${esc(r.state)}</td>`;
      return `<tr${r.reads ? ' class="rv-reads"' : ""}><td${r.reads ? ` title="${esc(m.reads_on)}"` : ""}>${esc(r.label)}${r.reads ? " ◆" : r.lower ? " ↓" : ""}</td><td>${esc(val(r.today, r.outcome))} → ${esc(val(r.test, r.outcome))}</td>${ch}</tr>`;
    };
    const lower = m.stats.find((r) => r.lower);
    const legend = `<p class="rv-slegend">◆ ${esc(m.reads_on)}${lower ? ` · ↓ ${esc(lower.label.toLowerCase())}: ${esc(lower.lower)}` : ""}</p>`;
    const table = `<table class="rv-stab"><tr><th colspan="2">${esc(ways)}</th><th>${esc(C.change)}</th></tr>${m.stats.map(row).join("")}</table>${legend}`;
    const se = m.seasons, sp = R0.split;
    const way = (k, shape, cls) => `<span><span class="${cls}">${shape}</span> <b>${esc(se[k])}</b> ${esc(sp.words[k])}</span>`;
    const split = se ? `<div class="rv-split"><div class="rv-shead"><span class="k">${esc(m.split_head)}</span><div class="rv-snums">${way("better", SHAPE.up, "rv-up")}${way("same", SHAPE.level, "rv-level")}${way("worse", SHAPE.down, "rv-down")}</div></div><div class="rv-sbar" aria-hidden="true">${["better", "same", "worse"].map((k) => (se[k] ? `<i class="rv-s-${k}" style="flex-grow:${se[k]}"></i>` : "")).join("")}</div>${seasonBars(se, m.outcome)}</div>` : `<p class="sub">${esc(sp.none)}</p>`;
    // What the seat did, today's side → the test's; a situation test's share of the seat's days.
    const days = isNum(m.days) && sit ? `<span class="rv-count">in force on <b>${esc(Math.round(100 * m.days))}%</b> of the seat's days (the ${esc(sit)})</span>` : "";
    const counts = (m.did || []).map((c) => `<span class="rv-count">${esc(c.what)} <b>${esc(fx(c.today, 1))} → ${esc(fx(c.test, 1))}</b></span>`).join("");
    const did = counts || days ? `<div class="rv-did"><span class="k">${esc(R0.seat_head)}</span><div class="rv-counts">${counts}${days}</div></div>` : "";
    return `<div class="rv-stats">${head}${table}${split}${did}</div>`;
  }
  function builtPanel(b) {
    const B = b.built;
    const held = `<div class="rv-held"><span class="k">The same on both sides of every test</span><div>${B.held.map((h) => `<span class="rv-hchip${h.small ? " small" : ""}" title="${esc(h.code)}">${esc(h.text)}</span>`).join("")}</div></div>`;
    if (B.kind === "tune") {
      const step = (k, big, small) => `<div class="rv-flow-step"><span class="k">${esc(k)}</span><b>${big}</b><small>${small}</small></div>`;
      return `<div class="rv-flow">${step("search", esc(B.search || "n/a"), B.levers.map(esc).join(" · ") || "no knob")}<span class="rv-arrow">→</span>${step("take", "one value a knob", `<span class="rv-q" data-rv="rule">${esc(B.takes)}</span>`)}<span class="rv-arrow">→</span>${step("test", esc(B.test || "n/a"), B.rivals.map(esc).join(" · "))}</div>${S.panel === "built" ? held : ""}`;
    }
    const m = picked(chosenKey(b));
    const sit = B.kind === "situation" ? situationStrip(B, m) : "";
    // Out of focus: the test and its numbers; the knobs fold, and the situations (the test
    // names its own), the picture and what stays the same wait for focus.
    if (S.panel !== "built") return `${thisTest(b, m, true)}${statCard(b, m)}${switches(B, m, true)}`;
    // A situation screen's strip takes the room of what stays the same, which folds under its head.
    const same = sit ? fold("held", "rv-kfold", "The same on both sides of every test", held) : held;
    return `${thisTest(b, m)}<div class="rv-bcols"><div>${statCard(b, m)}</div><div>${sit}${sizePic(B)}${same}${switches(B, m, true)}</div></div>`;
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
    const P = board().played, means = meansOf(m), oc = m.outcome || o, brk = m.bracket ? P.bracket : null;
    const head = m.alone || `The fresh screen's test of ${m.label || ""}, ${stepOf(m)}, in every situation at once.`;
    const named = oc !== P.measure ? " in " + O(oc).label.toLowerCase() : "";
    const got = isNum(m.mean) ? `Change${named}: ${signed(m.mean, oc)} ± ${pm(m.se, oc)}${m.words ? " · " + m.words : ""}` : `${m.state || ""}${means ? ": " + means : ""}`;
    return [head, `${m.label || ""}: ${m.plain || ""}`, got, brk ? brk.line : "", m.code ? `(${m.code})` : ""].filter(Boolean).join("\n");
  }
  // A screen's chart: a line a row, the knob's name on its first, the values beside, one axis,
  // and every row's difference with its SE in one column at the right.
  const NUMX = 606, CHARTW = 720, TALL = 28;
  const figure = (m, o) => (isNum(m.mean) ? `${signed(m.mean, o)} ± ${pm(m.se, o)}` : m.state || "");
  function screenChart(P, live, only) {
    const rows = (only || P.groups).reduce((n, g) => n + g.marks.length, 0) + (P.engine && !only ? 1 : 0);
    const o = outcome(), dom = (P.domains || {})[o] || P.domain || 1, x0 = 262, x1 = 590, H = rows > TALL ? 13 : 15;
    const pick = chosenKey(board());
    let y = 8;
    const parts = [];
    const ip = ipKey(live);
    const line = (m0, first, label) => {
      const m = onOutcome(atT(m0), o), state = m.key === ip ? "in play" : m.state;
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
    const body = `<svg class="rv-chart" viewBox="0 0 ${CHARTW} ${y}" style="max-width:${CHARTW}px" role="img" aria-label="each test's change on ${esc(O(o).label)}"><line class="rv-zero" x1="${z}" y1="0" x2="${z}" y2="${y}"/>${parts.join("")}</svg>`;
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
    const ip = ipKey(live), pick = chosenKey(board());
    const cell = (m0, c, none) => {
      const brk = !!(c && c.bracket && B), cls = brk ? " rv-brk" : "";
      if (!m0) return `<td class="rv-gc none${cls}"${none ? ` title="${esc(none)}"` : ""}></td>`;
      const o = brk && apart ? B.outcome : oc, dom = (brk && apart ? B.domain : (P.domains || {})[oc] || P.domain) || 1;
      const m = onOutcome(atT(m0), oc), play = m.key === ip, mm = play ? Object.assign({}, m, { state: "in play", mean: null }) : m;
      return `<td class="rv-gc${cls}${m.key === pick ? " on" : ""}${play ? " play" : ""}" data-rv="row" data-v="${esc(m.key)}" title="${esc(tipOf(mm, oc))}"><svg viewBox="0 0 ${W} ${play ? 33 : 27}">${m.test ? `<text class="rv-tnum" x="1" y="7">${esc(m.test)}</text>` : ""}<line class="rv-zero" x1="${xOf(0, dom, x0, x1)}" y1="2" x2="${xOf(0, dom, x0, x1)}" y2="14"/>${whisker(mm, o, dom, x0, x1, 8, { number: isNum(m.mean), below: true, gap: 14 })}${play ? progressBar(live, x0, x1, 29, true) : ""}</svg></td>`;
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
    const P = b.played;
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
    const oc = outcome(), seen = all.map((m) => onOutcome(m, oc));
    const top = seen.filter((m) => isNum(m.mean) && !(m.bracket && oc === P.measure)).sort((a, c) => Math.abs(c.mean) - Math.abs(a.mean)).slice(0, SUMMARY);
    const rows = top.map((m) => `<li class="rv-sumrow" title="${esc(tipOf(m, oc))}"><span class="rv-${esc(m.look || "level")}">${SHAPE[m.look] || "●"}</span><span><b>${esc(m.label)}</b> ${esc(stepOf(m))}${m.situation ? " · " + esc(R().situation_words[m.situation] || m.situation) : ""}</span><span class="rv-sumfig">${esc(figure(m, oc))}</span></li>`).join("");
    const list = top.length ? `<span class="k">The ${top.length} largest changes against today's settings, in ${esc(O(oc).label.toLowerCase())}</span><ul class="rv-sum">${rows}</ul>` : `<p class="empty">No test is written yet.</p>`;
    const on = b.read.tally_on ? `<span class="k">${esc(b.read.tally_on)}</span>` : "";
    return `${testsHead(P)}${on}<div class="rv-counts rv-sumc">${counts}</div>${list}${more}`;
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
    if (S.panel !== "played") return playedSummary(b);
    if (b.kind === "tune") return tuneChart(P);
    if (b.kind === "situation") return testsHead(P) + outcomeSwitch(P) + gridChart(P, live);
    return testsHead(P) + outcomeSwitch(P) + screenChart(P, live);
  }

  // ------------------------------------------------------------------ read
  // The Read panel. A screen's (S4): the tally on its own measure, said, beside the rule behind
  // "clearly"; the largest gain and loss; today's settings on every outcome; the tests written
  // and the seasons played. A tune's: its test's two numbers.
  function readPanel(b) {
    const T = b.read;
    const tiles = T.tiles.map((t) => isNum(t.n)
      ? `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b><small>${esc(t.label)}</small></div>`
      : `<div class="rv-tile"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look ? esc(signed(t.mean, t.outcome)) : esc(val(t.mean, t.outcome))}</b><small>± ${esc(pm(t.se, t.outcome))} · ${esc(t.label)}</small></div>`).join("");
    const r = T.reading;
    const reading = r ? `<div class="rv-reading"><span class="k"><span class="badge ${esc(r.level)}">${esc(r.level)}</span> the lead's reading · ${esc(r.date)}</span><p class="rv-clamp">${esc(r.text)}</p>${fold("reading", "", "more", `<p>${esc(r.text)}</p>`)}</div>` : `<p class="empty">${esc(T.no_reading)}</p>`;
    const tail = `<p><span class="rv-chip big">${esc(T.chip)}</span></p>${reading}${fold("not", "rv-not", "What this does not show", `<ul>${T.not_shown.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`)}`;
    if (b.kind === "tune") return `<div class="rv-tiles">${tiles}</div>${tail}`;
    const sf = b.census && b.census.so_far, on = T.tally_on ? `<span class="k">${esc(T.tally_on)}</span>` : "";
    const done = sf ? `<div class="rv-counts"><span class="rv-count"><b>${esc(num(sf.written.n))}</b> of ${esc(num(sf.of))} ${esc(sf.written.label)}</span><span class="rv-count"><b>${esc(num(sf.seasons.n))}</b> ${esc(sf.seasons.label)}</span></div>` : "";
    if (S.panel !== "read") {
      // Out of focus: the same numbers as counts, a line each (the tiles wait for focus).
      const counts = T.tiles.filter((t) => isNum(t.n)).map((t) => `<span class="rv-count"><b${t.look ? ` class="rv-${esc(t.look)}"` : ""}>${t.look && SHAPE[t.look] ? SHAPE[t.look] + " " : ""}${esc(t.n)}</b> ${esc(t.label)}</span>`).join("");
      const rule = T.clearly ? `<span class="rv-count rv-rulec" title="${esc(T.clearly.label)}"><b>${esc(T.clearly.big)}</b> the line for clearly</span>` : "";
      const ex1 = (x) => (x.none ? `<span>${esc(x.label)}: ${esc(x.none)}</span>` : `<span><span class="rv-${esc(x.look || "level")}">${SHAPE[x.look] || SHAPE.level}</span> <b>${esc(change(x, x.outcome))}</b> ${esc(x.label)}: test ${esc(x.test)}, ${esc(x.name)}</span>`);
      const exs = T.extremes ? `<div class="rv-exts">${ex1(T.extremes.gain)}${ex1(T.extremes.loss)}</div>` : "";
      const today1 = T.today ? `<span class="k">${esc(T.today_head)}</span><div class="rv-counts rv-todayc">${T.today.map((t) => `<span class="rv-count"><b>${esc(val(t.mean, t.outcome))}</b> ${esc(t.label)}</span>`).join("")}</div>` : T.no_today ? `<p class="sub">${esc(T.no_today)}</p>` : "";
      return `${on}<div class="rv-counts rv-sumc">${counts}${rule}</div>${exs}${today1}${done}${tail}`;
    }
    const rule = T.clearly ? `<div class="rv-tile rv-rule"><b>${esc(T.clearly.big)}</b><small>${esc(T.clearly.label)}</small></div>` : "";
    const tally = `${on}<div class="rv-tiles">${tiles}${rule}</div>`;
    const ex = (x) => (x.none ? `<div class="rv-tile"><small>${esc(x.label)}: ${esc(x.none)}</small></div>`
      : `<div class="rv-tile rv-ext"><b><span class="rv-${esc(x.look || "level")}">${SHAPE[x.look] || SHAPE.level}</span> ${esc(signed(x.mean, x.outcome))}</b><small>± ${esc(pm(x.se, x.outcome))} · ${esc(x.label)}: test ${esc(x.test)}, ${esc(x.name)} ${esc(x.step)}${x.situation ? ", " + esc(x.situation) : ""}</small></div>`);
    const extremes = T.extremes ? `<div class="rv-tiles">${ex(T.extremes.gain)}${ex(T.extremes.loss)}</div>` : "";
    const today = T.today ? `<span class="k">${esc(T.today_head)}</span><div class="rv-tiles">${T.today.map((t) => `<div class="rv-tile sm"><b>${esc(val(t.mean, t.outcome))}</b><small>± ${esc(pm(t.se, t.outcome))} · ${esc(t.label)}${t.lower ? ", " + esc(t.lower) : ""}</small></div>`).join("")}</div>`
      : T.no_today ? `<p class="sub">${esc(T.no_today)}</p>` : "";
    return `<div class="rv-rcols"><div>${tally}${extremes}</div><div>${today}${done}${tail}</div></div>`;
  }

  // ------------------------------------------------------------------ the board
  const PANEL_NAMES = { built: "Built", played: "Played", read: "Read" };
  // S1: the run's census, a drawn multiplication a line (each factor its number and label, the
  // product large), what one season is, and so far while it plays.
  function censusHtml(b) {
    const C = b.census;
    if (!C) return "";
    const fac = (f, cls) => `<span class="rv-fac${cls ? " " + cls : ""}"><b>${esc(num(f.n))}</b> <small>${esc(f.label)}</small></span>`;
    const head = (h) => (h ? `<span class="k">${esc(h)}</span> ` : "");
    const line = (ln) => `<div class="rv-cline">${head(ln.head)}${ln.pending ? `<small>${esc(ln.pending)}</small>` : ln.factors.map((f) => fac(f)).join(' <i class="rv-op">×</i> ') + ' <i class="rv-op">=</i> ' + fac(ln.product, "rv-prod")}</div>`;
    const season = C.season && C.season.length ? `<div class="rv-cline">${head(C.season_head)}${C.season.map((f) => fac(f)).join(" ")}</div>` : "";
    const sf = C.live && C.so_far ? `<div class="rv-cline">${head(C.so_far_head)}${fac({ n: C.so_far.written.n, label: `of ${num(C.so_far.of)} ${C.so_far.written.label}` })} ${fac(C.so_far.seasons)}</div>` : "";
    const np = C.not_played ? `<div class="rv-cline">${fac({ n: C.not_played, label: C.not_played_words })}</div>` : "";
    return `<div class="rv-census">${C.lines.map(line).join("")}${season}${sf}${np}</div>`;
  }
  function boardHtml() {
    const b = board();
    if (!b) return `<section class="panel"><p class="empty">${esc(R().none)}</p></section>`;
    const panels = R().panels.map((p, i) => {
      const body = p === "built" ? part("rv-bbody", builtPanel(b)) : p === "played" ? part("rv-pbody", playedBody(b)) : readPanel(b);
      return `<section class="panel rv-p${p === S.panel ? " on" : ""}"><h3><button class="rv-ph" data-rv="panel" data-v="${esc(p)}"><span class="rv-num-k">${i + 1}</span> ${esc(PANEL_NAMES[p])}</button></h3>${body}</section>`;
    }).join("");
    const where = R().walk.indexOf(b.run), strip = b.kind === "tune" ? "" : piecesStrip(S.views[b.folder]);
    return `<div class="rv-bhead"><button class="btn ghost" data-rv="step" data-v="-1"${where <= 0 ? " disabled" : ""} aria-label="the run before">◀</button>
      <div class="rv-btitle"><div class="rv-bname"><h2>${esc(b.title)}</h2><span class="sub"><code>${esc(b.run)}</code> · ${esc(b.days || "no piece yet")} · <span class="rv-chip">${esc(b.state_words)}</span>${b.folded ? ` · <span class="rv-chip dim">an engine live has left</span>` : ""}${b.next ? ` · ${esc(b.next)}` : ""}</span></div>${strip ? "" : censusHtml(b)}</div>
      ${strip}
      <button class="btn ghost" data-rv="step" data-v="1"${where >= R().walk.length - 1 ? " disabled" : ""} aria-label="the run after">▶</button></div>
      ${strip ? censusHtml(b) : ""}<div class="rv-panels">${panels}</div>`;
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
      const days = isNum(m.days) && sit ? `<p>The seat spent <b>${esc(Math.round(100 * m.days))}%</b> of its days in the ${esc(sit)}: the change was in force only then.</p>` : "";
      const counts = m.counts && m.counts.length ? `<table class="rv-ptab"><tr><th></th><th>today</th><th>this test</th></tr>${m.counts.map((c) => `<tr><td>${esc(c.what)}</td><td>${esc(fx(c.today, 1))}</td><td>${esc(fx(c.test, 1))}</td></tr>`).join("")}</table>` : "";
      body = tiles + days + counts;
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
    else if (what === "outcome") { const b = board(); if (b && (R().outcomes || []).includes(v)) { S.outcome = v === b.played.measure ? null : v; writeHash(); draw(); } }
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
  window.RunsView = { page, mount, renew, act, key, stop, state: () => ({ run: S.run, panel: S.panel, outcome: outcome(), pick: S.pick, pop: S.pop, about: S.about, polling: !!S.poll, t: S.t, playing: S.playing, speed: S.speed }) };
})();
