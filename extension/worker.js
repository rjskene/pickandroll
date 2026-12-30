// pickandroll, service worker: the only part of the extension that talks to the pickandroll API
// (host permission for localhost, so the draft page never calls localhost itself). The content
// script and the side panel send it {op, ...}; it answers {ok, data} or {ok: false, status,
// error}. Status 0 means the API could not be reached; 499, that the caller cancelled it.
//
// MV3 stops an idle worker. Nothing is lost when it does: the room's history lives in the draft
// tab (page.js keeps every frame, the content script every pick) and is resent from the API's
// synced_through. What the side panel shows per tab is kept in chrome.storage.session.
//
// The league reader (league.js, #98) posts the league pages the user opens to the season's
// snapshot route here; what each post did is kept per league for the panel. On my team page it
// also fetches the lineup executor's steps and logs its runs here (#170), and the moves
// executor's due entries and its passes (#171), the last of each kept per league for the panel.
// A live claim is put on record here before its page is touched (``moves_submit:<entry>`` in
// chrome.storage.local, so a restart keeps it) and dropped only once the API has its pass: while
// it is there no pass submits that entry again.
"use strict";
importScripts("lib/protocol.js", "lib/league.js", "lib/lineup.js", "lib/moves.js", "lib/startactive.js", "lib/ilmove.js", "lib/drop.js", "lib/cancel.js");

const DEFAULTS = {
  api: "http://localhost:8000",
  web: "http://localhost:5173",
  players_file: "",
  probe_round: "3", // the queue probe's round, or "off"
  search_fallback: "off", // "on": Yahoo's search box for a row scrolling did not find
  lineup_executor: "on", // "off": this browser's brake on the lineup executor, beside STOP
  moves_executor: "on", // "off": this browser's brake on the moves executor, beside STOP
};

async function settings() {
  const stored = await chrome.storage.local.get(Object.keys(DEFAULTS));
  const s = { ...DEFAULTS };
  for (const k of Object.keys(DEFAULTS)) if (typeof stored[k] === "string" && stored[k]) s[k] = stored[k];
  s.api = s.api.replace(/\/+$/, "");
  s.web = s.web.replace(/\/+$/, "");
  return s;
}

/** The extension's version (manifest.json): the attach logs it, so a scorecard states which
 * build ran. */
function version() {
  try {
    return chrome.runtime.getManifest().version;
  } catch (_) {
    return null;
  }
}

class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

const CANCELLED = 499; // the caller cancelled the request (not an API failure)
const SEAT_UNKNOWN = "seat not known yet, waiting for the draft order";

async function api(path, { method = "GET", body, timeout = 8000, signal = null } = {}) {
  const { api: base } = await settings();
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), timeout);
  const cancel = () => ctl.abort();
  if (signal) {
    if (signal.aborted) ctl.abort();
    else signal.addEventListener("abort", cancel, { once: true });
  }
  try {
    const r = await fetch(base + path, {
      method,
      signal: ctl.signal,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    const text = await r.text();
    let data = null;
    try {
      data = text ? JSON.parse(text) : null;
    } catch (_) {
      data = null;
    }
    if (!r.ok) {
      const detail = data && data.detail;
      throw new ApiError(r.status, typeof detail === "string" ? detail : text.slice(0, 300) || `HTTP ${r.status}`);
    }
    return data;
  } catch (e) {
    if (e instanceof ApiError) throw e;
    if (signal && signal.aborted) throw new ApiError(CANCELLED, "cancelled");
    throw new ApiError(0, e.name === "AbortError" ? `no answer from ${base} in ${timeout / 1000} s` : `${base}: ${e.message}`);
  } finally {
    clearTimeout(timer);
    if (signal) signal.removeEventListener("abort", cancel);
  }
}

// /plan holds by the caller's ``hold`` id. A turn that a newer one superseded cancels its hold,
// so a 20 s server wait nobody will read gives its connection back at once.
const holds = new Map();

const roomPath = (d) => `/rooms/${encodeURIComponent(d)}`;

/** Run ``fn``; a 404 from the room routes means no room is attached for this draft. */
async function attachedOr(fn) {
  try {
    return { attached: true, ...(await fn()) };
  } catch (e) {
    if (e.status === 404) return { attached: false };
    throw e;
  }
}

// ------------------------------------------------------------------ league pages (#98)
const postsKey = (league) => `league:${league}`;
const readKey = (league) => `season_read:${league}`;
const lineupKey = (league) => `lineup:${league}`;
/** The lineup executor's live run on record for a league (local), one after another (#170 PR 3):
 * its day, trigger and page, put on record before the page is touched. */
const lineupRanKey = (league) => `lineup_ran:${league}`;
const PASS_DATE = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York" });
/** The date a run happened on, as the API's ``nba_today`` reads it; null for no time. */
const passDate = (at) => (Number.isFinite(at) ? PASS_DATE.format(at) : null);
let setting = Promise.resolve();
const movesKey = (league) => `moves:${league}`;
const submitKey = (id) => `moves_submit:${id}`;
/** The submits put on record one after another, so two pages never pass the cap together. */
let submitting = Promise.resolve();
/** Start Active (#215): the last run for the panel (session) and the press on record (local). */
const startActiveKey = (league) => `start_active:${league}`;
const pressKey = (league) => `start_active_press:${league}`;
/** A later day's lineup set handing its set day's diff to the press on today's page (#289). */
const afterLineupKey = (league) => `after_lineup:${league}`;
/** The presses put on record one after another, so two tabs never press one league together. */
let pressing = Promise.resolve();
/** The IL move on record for a queue entry (local), one after another (#214). */
const ilKey = (entry) => `il_move:${entry}`;
let moving = Promise.resolve();
/** A churn's held drop on record for a queue entry (local), one after another (#221 part 3): the
 * last run logged for it, or the live drop about to be submitted. Keyed by league and entry
 * (#346): a comeback's entry (``comeback:<player>``) names no league, and the same player's
 * comeback in another league is not this one. */
const dropKey = (league, entry) => `held_drop:${league}:${entry}`;
/** The key before 0.11.9, the entry alone: read while its record is this league's, so a drop
 * on record before the upgrade is never made again. */
const legacyDropKey = (entry) => `held_drop:${entry}`;
let dropping = Promise.resolve();
/** A pending claim's cancel on record (local), keyed by league and entry (#345 PR 2): the last run
 * logged for it, or the live press about to go; one at a time. */
const cancelKey = (league, entry) => `claim_cancel:${league}:${entry}`;
let cancelling = Promise.resolve();
/** The box's count before a press, per league and entry, and how long it holds. */
const cancelBoxKey = (league, entry) => `claim_cancel_box:${league}:${entry}`;
const CANCEL_BOX_MS = 5 * 60 * 1000;
/** The record of ``entry``'s held drop in ``league``, and the key it is kept under. */
async function dropRecordOf(league, entry) {
  const key = dropKey(String(league), entry);
  const own = (await chrome.storage.local.get(key))[key];
  if (own) return { key, record: own };
  const old = legacyDropKey(entry);
  const prev = (await chrome.storage.local.get(old))[old];
  if (prev && String(prev.league) === String(league)) return { key: old, record: prev };
  return { key, record: null };
}

/** The live claims on record in ``league``: submitted, their pass not yet taken by the API. */
async function submits(league) {
  const all = await chrome.storage.local.get(null);
  return Object.entries(all)
    .filter(([k, v]) => k.startsWith("moves_submit:") && v && v.league === String(league))
    .map(([, v]) => v);
}

async function stored(key) {
  return (await chrome.storage.session.get(key))[key] || null;
}

/** Keep ``post`` as its page's line in the league's posts, newest per page. */
async function remember(league, post) {
  const posts = (await stored(postsKey(league))) || {};
  await chrome.storage.session.set({ [postsKey(league)]: { ...posts, [post.key]: post } });
}

const ops = {
  async settings() {
    return settings();
  },
  async status({ draft_id, slot = null, room_teams = null }) {
    const { api: base, probe_round, search_fallback } = await settings();
    const r = await attachedOr(async () => ({ room: await api(roomPath(draft_id)) }));
    if (!r.attached) {
      // The web app lists a room open here that no session follows (#10); the user attaches
      // it there. Best effort: the tab's status does not wait on it.
      const body = { draft_id, slot: slot || null, room_teams: room_teams || null };
      api("/rooms/seen", { method: "POST", body, timeout: 3000 }).catch(() => {});
    }
    return { ...r, api: base, probe_round, search_fallback };
  },
  async picks({ draft_id, picks }) {
    return attachedOr(() =>
      api(`${roomPath(draft_id)}/picks`, { method: "POST", body: { picks }, timeout: 20000 }),
    );
  },
  async events({ draft_id, events }) {
    return attachedOr(() => api(`${roomPath(draft_id)}/events`, { method: "POST", body: { events } }));
  },
  async plan({ draft_id, wait = 0, board = null, hold = null }) {
    const w = Math.max(0, Math.min(20, Number(wait) || 0));
    // ``board``: hold for the solve built on that many picks, not just the API's latest board.
    const b = Number.isInteger(board) && board >= 0 ? `&board=${board}` : "";
    const ctl = hold ? new AbortController() : null;
    if (ctl) holds.set(hold, ctl);
    try {
      return await api(`${roomPath(draft_id)}/plan?wait=${w}${b}`, {
        timeout: (w + 10) * 1000,
        signal: ctl && ctl.signal,
      });
    } finally {
      if (ctl && holds.get(hold) === ctl) holds.delete(hold);
    }
  },
  async cancel({ hold }) {
    const ctl = holds.get(hold);
    if (ctl) ctl.abort();
    return { cancelled: Boolean(ctl) };
  },
  async attach({ draft_id, slot, session_id, num_teams = 12, room_teams = null, pick_owners = null }) {
    // The tab's slot is my draft position, null until the room shows it (a league room's path
    // names the Yahoo team id instead): never attach without one.
    if (!(Number.isInteger(slot) && slot >= 1)) throw new ApiError(400, SEAT_UNKNOWN);
    const s = await settings();
    const body = { draft_id, slot, num_teams, mode: "mirror", session_id, ext_version: version() };
    if (room_teams) body.room_teams = room_teams; // the API refuses an attach that disagrees (#17)
    // The room's draft order (the position on each overall, from the R| frame): the session
    // drafts on it, so traded picks are their owners' and not the snake's.
    if (Array.isArray(pick_owners) && pick_owners.length) body.pick_owners = pick_owners;
    if (s.players_file) body.players_file = s.players_file;
    return api("/rooms", { method: "POST", body, timeout: 60000 });
  },
  async mode({ draft_id, mode }) {
    if (mode !== "mirror" && mode !== "autopilot") throw new ApiError(400, `unknown mode ${mode}`);
    return api(roomPath(draft_id), { method: "PATCH", body: { mode } });
  },
  async detach({ draft_id }) {
    return api(roomPath(draft_id), { method: "DELETE" });
  },
  async sessions() {
    return api("/sessions");
  },
  /** A league page as the user's Chrome rendered it, posted to the season's snapshot route.
   * Answers the post and ``follow``: the players page's Next 25 link, or the first page of the
   * read's next view, only while a multi-page read the user armed from the panel is running. */
  async season_page({ url, html, fetched_at, next = null, only = null }, sender) {
    const L = self.PickAndRoll;
    const page = L.leaguePage(url);
    if (!page) throw new ApiError(400, `not a league page: ${url}`);
    const key = L.postKey(page);
    const at = Date.now();
    let post;
    let season = null;
    try {
      const body = L.snapshotBody(url, html, fetched_at || at, only);
      const r = await api(`/seasons/${encodeURIComponent(page.league)}/snapshot`, { method: "POST", body, timeout: 30000 });
      post = { key, url, at, accepted: r.accepted || [], skipped: r.skipped || [] };
      season = r.season || null;
    } catch (e) {
      post = { key, url, at, error: e.message, status: e.status ?? 0 };
    }
    await remember(page.league, post);
    if (sender.tab) await chrome.storage.session.set({ [`league_tab:${sender.tab.id}`]: { ...page, url, at } });
    const read = await stored(readKey(page.league));
    const posted = !post.error && post.accepted.length > 0;
    const { follow, read: left } = L.afterPost(read, page, posted, next, url);
    if (read && left) await chrome.storage.session.set({ [readKey(page.league)]: left });
    else if (read) await chrome.storage.session.remove(readKey(page.league));
    return { post, follow, season };
  },
  /** Arm (``pages`` > 0) or stop a multi-page read of the league's players page, starting in
   * ``view`` (the page's ``stat1``). */
  async season_read({ league, pages = 0, view = null }) {
    const L = self.PickAndRoll;
    if (!(Number(pages) > 0)) {
      await chrome.storage.session.remove(readKey(league));
      return { read: null };
    }
    const read = L.startRead(league, Math.min(Number(pages), L.READ_PAGES), Date.now(), view);
    await chrome.storage.session.set({ [readKey(league)]: read });
    return { read };
  },
  /** The lineup executor's steps for my team's page of ``date`` (#170); with ``approval`` those of
   * the private league's approved request (#565), "" included: the API refuses that one; with
   * ``fix`` those of one safe lineup fix there, the same way. */
  async lineup_steps({ league, date, approval = null, fix = null }) {
    // No date: today's, as the API counts it (a comeback's chain asks it for today's page, #318).
    const q = [...(date ? [`date=${encodeURIComponent(date)}`] : []), ...(approval != null ? [`approval=${encodeURIComponent(approval)}`] : []), ...(fix != null ? [`fix=${encodeURIComponent(fix)}`] : [])].join("&");
    return api(`/seasons/${encodeURIComponent(league)}/lineup/steps${q ? `?${q}` : ""}`, { timeout: 30000 });
  },
  /** The live lineup run on record in this browser for ``league``, null when none. */
  async lineup_record({ league }) {
    const key = lineupRanKey(league);
    return (await chrome.storage.local.get(key))[key] || null;
  },
  /** A live lineup run about to set the team page in ``sender``'s tab (#170 PR 3): ``record`` is
   * its lineup day, trigger, page and read. One at a time, and refused while the league's last
   * live run awaits its log or when the same pass set that lineup day already: same date run,
   * same trigger, same lineup day (#317), so yesterday's look-ahead never stops today's daily.
   * ``ran`` keeps the date's earlier runs, as a daily sets two days and a late pass may follow.
   * A comeback's move names its pass in its trigger, so a later pass may try it again; the same
   * pass's lineup run right after one always comes, since the roster changed (#318). A moves
   * pass's comeback-only run (#403) sets only a player still cleared on IL, never the day's lineup,
   * so the late pass's comes after the morning's. Runs of one trigger that name different slates
   * (the pre-tip pass's two, a check's tip-off, #560) are different passes. An approved request's
   * move (#565) is tried again by the next run: the API serves it only while the player is still on IL. */
  lineup_setting({ league, record }, sender) {
    const run = setting.then(async () => {
      const key = lineupRanKey(league);
      const prev = (await chrome.storage.local.get(key))[key] || null;
      if (prev && !prev.logged) throw new Error("a live run in this league awaits its log");
      const at = Date.now();
      const on = passDate(at);
      const earlier = (prev ? [...(prev.ran || []), prev] : []).filter((r) => passDate(r.at) === on);
      const chained = prev && earlier.includes(prev) && prev.run_trigger === record.trigger && prev.day === record.day;
      const again = chained || self.PickAndRoll.comebackOnly(record.trigger) || /^comeback:\d+:routine_approved$/.test(record.trigger);
      if (!again && earlier.some((r) => r.day === record.day && r.trigger === record.trigger && (r.slate || null) === (record.slate || null))) throw new Error("this pass set the lineup already today");
      const ran = earlier.map(({ day, trigger, slate, at: when }) => ({ day, trigger, ...(slate ? { slate } : {}), at: when }));
      const kept = { ...record, league: String(league), prev: prev ? { ...prev, prev: null } : null, ran, logged: false, tab: sender && sender.tab ? sender.tab.id : null, at };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    setting = run.catch(() => {});
    return run;
  },
  /** A run of the lineup executor, for the league's log; the last one is kept for the panel.
   * ``clicked``: the run of the live run on record, kept on it until the API has it (a refusal
   * also ends it: it is never sent or run again). ``release``: the run on record clicked nothing,
   * so the record before it comes back. */
  async lineup_log({ league, run, clicked = false, release = false }) {
    const key = lineupRanKey(league);
    const record = run.mode === "live" ? (await chrome.storage.local.get(key))[key] || null : null;
    const open = record && !record.logged ? record : null;
    if (open && release) {
      if (open.prev) await chrome.storage.local.set({ [key]: open.prev });
      else await chrome.storage.local.remove(key);
    } else if (open && clicked) await chrome.storage.local.set({ [key]: { ...open, run } });
    let logged;
    try {
      logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/lineup`, { method: "POST", body: run, timeout: 15000 });
    } catch (e) {
      if (open && clicked && e.status >= 400 && e.status < 500) await chrome.storage.local.set({ [key]: { ...open, run, logged: true, refused: e.message } });
      throw e;
    }
    if (open && clicked) await chrome.storage.local.set({ [key]: { ...open, run, logged: true } });
    const moves = (run.steps || []).filter((x) => x.outcome === (run.mode === "live" ? "set" : "would_set")).length;
    const last = { at: Date.now(), day: run.day, trigger: run.trigger, outcome: run.outcome, reason: run.reason, moves };
    await chrome.storage.session.set({ [lineupKey(league)]: last });
    return logged;
  },
  /** The moves executor's entries due now in ``league`` (#171), with what the page checks need. */
  async moves_due({ league }) {
    return api(`/seasons/${encodeURIComponent(league)}/autopilot/moves/due`, { timeout: 30000 });
  },
  /** An execute pass of the moves executor, for the league's log; the last one is kept for the
   * panel. Once the API has a live pass, its entries' submit records are dropped. */
  async moves_log({ league, run }) {
    const logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/moves`, { method: "POST", body: run, timeout: 15000 });
    if (run.mode === "live") await chrome.storage.local.remove((run.entries || []).map((x) => submitKey(x.id)));
    const claims = (run.entries || []).filter((x) => ["would_claim", "claimed"].includes(x.outcome)).length;
    const last = { at: Date.now(), day: run.day, trigger: run.trigger, outcome: run.outcome, reason: run.reason, claims };
    await chrome.storage.session.set({ [movesKey(league)]: last });
    return logged;
  },
  /** A live claim about to be submitted from the add page in ``sender``'s tab (#171 PR 3):
   * ``record`` is its day, trigger, the log's line for it and the day's cap and claims as the API
   * counted them. One at a time, and refused when the entry is on record already (it is never
   * submitted twice), when a claim on the same add is in flight, or when the claims in flight
   * that day would pass the cap. */
  moves_submitting({ league, record }, sender) {
    const run = submitting.then(async () => {
      const key = submitKey(record.line.id);
      if ((await chrome.storage.local.get(key))[key]) throw new Error("this claim was submitted already");
      const inflight = (await submits(league)).filter((x) => x.day === record.day);
      if (inflight.some((x) => x.line.add === record.line.add)) throw new Error("a claim on this add is in flight");
      // Only the claims in flight under the cap count toward it: a fill under fills first is on record with none (#515).
      const capped = inflight.filter((x) => x.cap != null).length;
      if (record.cap != null && (record.done || 0) + capped >= record.cap) throw new Error("over the day's cap with claims in flight");
      const kept = { ...record, league: String(league), tab: sender && sender.tab ? sender.tab.id : null, at: Date.now() };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    submitting = run.catch(() => {});
    return run;
  },
  /** The claim ``sender``'s tab submitted in ``league`` and whose pass is not logged, while its
   * answer may still be on this page (``LANDING_MS``); null otherwise. */
  async moves_landed({ league }, sender) {
    const tab = sender && sender.tab ? sender.tab.id : null;
    const now = Date.now();
    const mine = (await submits(league)).filter((x) => x.tab === tab && now - x.at < self.PickAndRoll.LANDING_MS);
    return mine.sort((a, b) => b.at - a.at)[0] || null;
  },
  /** The first read of a submitted claim's landing, kept on its record while the tab goes to my
   * team page to settle it (#341): ``settle`` is ``{answer, seen}``. The record keeps its time,
   * so the landing window still runs from the submit. */
  async moves_settling({ id, settle }) {
    const key = submitKey(id);
    const record = (await chrome.storage.local.get(key))[key];
    if (!record) throw new Error("no submit of this claim on record");
    await chrome.storage.local.set({ [key]: { ...record, settle } });
    return { kept: true };
  },
  /** Every live claim on record in ``league``: the add page logs the stale ones first and never
   * submits one of them again. */
  async moves_submits({ league }) {
    return submits(league);
  },
  /** Whether the one read of a pending claim's page is due, and which claim (#345 step 0). */
  async claim_page_due() {
    return api("/autopilot/claim-page/due", { timeout: 30000 });
  },
  /** The read of a pending claim's page, for the API to file (#345 step 0): names and words only. */
  async claim_page_read({ league, read }) {
    return api(`/seasons/${encodeURIComponent(league)}/autopilot/claim-page`, { method: "POST", body: read, timeout: 15000 });
  },
  /** Every armed public league and whether it wants Start Active Players now (#215). */
  async start_active_due() {
    return api("/autopilot/start-active/due", { timeout: 30000 });
  },
  /** The Start Active press on record in this browser for ``league``, null when none. */
  /** The set day's diff a later day's lineup set hands to the press on today's page (#289),
   * kept for the session; taken once. */
  async after_lineup_put({ league, handoff }) {
    await chrome.storage.session.set({ [afterLineupKey(league)]: { ...handoff, at: Date.now() } });
    return { kept: true };
  },
  async after_lineup_take({ league }) {
    const key = afterLineupKey(league);
    const kept = (await chrome.storage.session.get(key))[key] || null;
    await chrome.storage.session.remove(key);
    return kept;
  },
  async start_active_record({ league }) {
    const key = pressKey(league);
    return (await chrome.storage.local.get(key))[key] || null;
  },
  /** A live Start Active press about to be made on the team page in ``sender``'s tab:
   * ``record`` is its day, trigger, the need rule's reasons and the roster it runs on. One at a
   * time, and refused while another press in the league awaits its log, or when the league was
   * pressed that day and neither the roster changed nor a live lineup run set a swap since
   * (``sameDayProblem``, #289). */
  start_active_pressing({ league, record }, sender) {
    const run = pressing.then(async () => {
      const key = pressKey(league);
      const prev = (await chrome.storage.local.get(key))[key] || null;
      if (prev && !prev.logged) throw new Error("a press in this league awaits its log");
      const lineup = (await chrome.storage.local.get(lineupRanKey(league)))[lineupRanKey(league)] || null;
      const why = self.PickAndRoll.sameDayProblem(prev, record, record.day, lineup);
      if (why) throw new Error(why);
      const kept = {
        ...record,
        league: String(league),
        prev: prev ? { ...prev, prev: null } : null,
        logged: false,
        tab: sender && sender.tab ? sender.tab.id : null,
        at: Date.now(),
      };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    pressing = run.catch(() => {});
    return run;
  },
  /** A Start Active run, for the league's log; the last one is kept for the panel. ``pressed``:
   * the run of the press on record, kept on it until the API has it (a refusal also ends it: it
   * is never sent or pressed again). ``release``: the press on record was never made, so the
   * record before it comes back. */
  async start_active_log({ league, run, pressed = false, release = false }) {
    const key = pressKey(league);
    const record = (await chrome.storage.local.get(key))[key] || null;
    const open = record && !record.logged ? record : null;
    if (open && release) {
      if (open.prev) await chrome.storage.local.set({ [key]: open.prev });
      else await chrome.storage.local.remove(key);
    } else if (open && pressed) await chrome.storage.local.set({ [key]: { ...open, run } });
    let logged;
    try {
      logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/start-active`, { method: "POST", body: run, timeout: 15000 });
    } catch (e) {
      if (open && pressed && e.status >= 400 && e.status < 500) await chrome.storage.local.set({ [key]: { ...open, run, logged: true, refused: e.message } });
      throw e;
    }
    if (open && pressed) await chrome.storage.local.set({ [key]: { ...open, run, logged: true } });
    const last = { at: Date.now(), day: run.day, trigger: run.trigger, mode: run.mode, outcome: run.outcome, reason: run.reason, message: run.message };
    await chrome.storage.session.set({ [startActiveKey(league)]: last });
    return logged;
  },
  /** The IL move on record in this browser for the queue's ``entry``, null when none. */
  async il_record({ entry }) {
    const key = ilKey(entry);
    return (await chrome.storage.local.get(key))[key] || null;
  },
  /** A live IL move about to be made on the team page in ``sender``'s tab (#214): ``record`` is its
   * day, entry, player, slot, the page's date, trigger and page. One at a time, and refused while
   * the entry's move awaits its log or when it was made that day already. */
  il_moving({ league, record }, sender) {
    const run = moving.then(async () => {
      const key = ilKey(record.entry);
      const prev = (await chrome.storage.local.get(key))[key] || null;
      if (prev && !prev.logged) throw new Error("this move awaits its log");
      if (prev && prev.day === record.day) throw new Error("this move was made already today");
      const kept = { ...record, league: String(league), prev, logged: false, tab: sender && sender.tab ? sender.tab.id : null, at: Date.now() };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    moving = run.catch(() => {});
    return run;
  },
  /** An IL run, for the league's log (``POST /seasons/{league}/autopilot/il``). ``clicked``: the
   * run of the move on record, kept on it until the API has it (a refusal also ends it: it is
   * never sent or made again). ``release``: the move on record was never made, so the record
   * before it comes back. */
  async il_log({ league, run, clicked = false, release = false }) {
    const key = ilKey(run.entry);
    const record = run.entry ? (await chrome.storage.local.get(key))[key] || null : null;
    const open = record && !record.logged ? record : null;
    if (open && release) {
      if (open.prev) await chrome.storage.local.set({ [key]: open.prev });
      else await chrome.storage.local.remove(key);
    } else if (open && clicked) await chrome.storage.local.set({ [key]: { ...open, run } });
    let logged;
    try {
      logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/il`, { method: "POST", body: run, timeout: 15000 });
    } catch (e) {
      if (open && clicked && e.status >= 400 && e.status < 500) await chrome.storage.local.set({ [key]: { ...open, run, logged: true, refused: e.message } });
      throw e;
    }
    if (open && clicked) await chrome.storage.local.set({ [key]: { ...open, run, logged: true } });
    return logged;
  },
  /** The held drop on record in this browser for the queue's ``entry`` in ``league``, null when
   * none. */
  async drop_record({ league, entry }) {
    return (await dropRecordOf(league, entry)).record || null;
  },
  /** A live held drop about to be submitted on the drop page in ``sender``'s tab (#221 part 3):
   * ``record`` is its day, entry, player, trigger, page and the confirm as read. One at a time,
   * and refused while the entry's drop awaits its log or when a live run of it that day was
   * dropped, failed or unconfirmed: it is never submitted twice. */
  drop_dropping({ league, record }, sender) {
    const run = dropping.then(async () => {
      const { record: prev } = await dropRecordOf(league, record.entry);
      const key = dropKey(String(league), record.entry);
      if (prev && !prev.logged) throw new Error("this drop awaits its log");
      if (prev && prev.day === record.day && prev.mode === "live" && self.PickAndRoll.dropHolds(prev, record.trigger)) throw new Error(`this drop is ${prev.outcome} today`);
      const kept = { ...record, mode: "live", league: String(league), logged: false, tab: sender && sender.tab ? sender.tab.id : null, at: Date.now() };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    dropping = run.catch(() => {});
    return run;
  },
  /** The drop ``sender``'s tab submitted in ``league`` and whose run is not logged, while its
   * answer may still be on this page (``DROP_LANDING_MS``); null otherwise. */
  async drop_landed({ league }, sender) {
    const tab = sender && sender.tab ? sender.tab.id : null;
    const now = Date.now();
    const all = await chrome.storage.local.get(null);
    const mine = Object.entries(all)
      .filter(([k, v]) => k.startsWith("held_drop:") && v && !v.logged && v.league === String(league) && v.tab === tab && now - v.at < self.PickAndRoll.DROP_LANDING_MS)
      .map(([, v]) => v);
    return mine.sort((a, b) => b.at - a.at)[0] || null;
  },
  /** A drop run, for the league's log (``POST /seasons/{league}/autopilot/drop``). The entry's
   * record becomes this run, logged, so a visit takes the next item; a refusal of a submitted
   * drop also ends it (it is never sent or submitted again). */
  async drop_log({ league, run }) {
    const { key: from, record } = run.entry ? await dropRecordOf(league, run.entry) : { key: null, record: null };
    const key = dropKey(String(league), run.entry);
    const open = record && !record.logged ? record : null;
    // A record kept under the old key moves to the league's once its run is logged.
    const put = async (value) => {
      await chrome.storage.local.set({ [key]: value });
      if (from && from !== key) await chrome.storage.local.remove(from);
    };
    const kept = (extra = {}) => ({ ...(open || {}), day: run.day, entry: run.entry, mode: run.mode, trigger: run.trigger, outcome: run.outcome, league: String(league), run, logged: true, at: Date.now(), ...extra });
    let logged;
    try {
      logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/drop`, { method: "POST", body: run, timeout: 15000 });
    } catch (e) {
      if (open && e.status >= 400 && e.status < 500) await put(kept({ refused: e.message }));
      throw e;
    }
    if (run.entry && run.outcome !== "stopped") await put(kept());
    return logged;
  },
  /** The league's pending claims to cancel now, with the mode, STOP and the live guard (#345 PR 2). */
  async cancel_due({ league }) {
    return api(`/seasons/${encodeURIComponent(league)}/autopilot/cancels`, { timeout: 30000 });
  },
  /** The Pending Transactions box's count of claims as my team page read it before the tab went on
   * to the claim's page (#345 PR 2): kept for the press, so that only a box which listed this claim
   * alone may vanish for a cancel. */
  async cancel_box({ league, entry, count }) {
    const value = Number.isInteger(count) ? count : null;
    await chrome.storage.local.set({ [cancelBoxKey(league, entry)]: { count: value, at: Date.now() } });
    return { kept: true };
  },
  /** That count, while fresh (``CANCEL_BOX_MS``); null otherwise. */
  async cancel_box_read({ league, entry }) {
    const key = cancelBoxKey(league, entry);
    const kept = (await chrome.storage.local.get(key))[key];
    return kept && Date.now() - kept.at < CANCEL_BOX_MS ? kept : null;
  },
  /** The cancel on record in this browser for the queue's ``entry`` in ``league``, null when none. */
  async cancel_record({ league, entry }) {
    const key = cancelKey(league, entry);
    return (await chrome.storage.local.get(key))[key] || null;
  },
  /** A live cancel about to be pressed on the claim's page in ``sender``'s tab (#345 PR 2):
   * ``record`` is its day, item, claim, trigger, page and controls. One at a time, and refused
   * while the entry's press awaits its log or when a live press of it holds: it is never pressed
   * twice. */
  cancel_pressing({ league, record }, sender) {
    const run = cancelling.then(async () => {
      const key = cancelKey(league, record.item.entry);
      const prev = (await chrome.storage.local.get(key))[key];
      if (prev && prev.mode === "live" && !prev.logged) throw new Error("this cancel awaits its log");
      if (prev && prev.mode === "live" && self.PickAndRoll.CANCEL_STICKS.includes(prev.outcome)) throw new Error(`this cancel is ${prev.outcome}: it is never pressed again`);
      const kept = { ...record, mode: "live", league: String(league), logged: false, tab: sender && sender.tab ? sender.tab.id : null, at: Date.now() };
      await chrome.storage.local.set({ [key]: kept });
      return { kept: true };
    });
    cancelling = run.catch(() => {});
    return run;
  },
  /** The cancel ``sender``'s tab pressed in ``league`` and whose run is not logged, while its
   * answer may still be on this page (``CANCEL_LANDING_MS``); null otherwise. */
  async cancel_landed({ league }, sender) {
    const tab = sender && sender.tab ? sender.tab.id : null;
    const now = Date.now();
    const all = await chrome.storage.local.get(null);
    const mine = Object.entries(all)
      .filter(([k, v]) => k.startsWith("claim_cancel:") && v && !v.logged && v.mode === "live" && v.league === String(league) && v.tab === tab && now - v.at < self.PickAndRoll.CANCEL_LANDING_MS)
      .map(([, v]) => v);
    return mine.sort((a, b) => b.at - a.at)[0] || null;
  },
  /** The landing's read kept on the press's record while the tab goes to my team page to read
   * the box (the settle). */
  async cancel_settling({ league, entry, settle }) {
    const key = cancelKey(league, entry);
    const prev = (await chrome.storage.local.get(key))[key];
    if (!prev || prev.logged) throw new Error("no press awaits its answer");
    await chrome.storage.local.set({ [key]: { ...prev, settle } });
    return { kept: true };
  },
  /** A cancel run, for the league's log (``POST /seasons/{league}/autopilot/cancel``). The
   * entry's record becomes this run, logged, so a visit takes the next claim; a refusal of a
   * pressed cancel also ends it (it is never pressed again). */
  async cancel_log({ league, run }) {
    const key = run.entry ? cancelKey(league, run.entry) : null;
    const prev = key ? (await chrome.storage.local.get(key))[key] : null;
    const open = prev && !prev.logged ? prev : null;
    const kept = (extra = {}) => ({ ...(open || {}), day: run.day, entry: run.entry, mode: run.mode, trigger: run.trigger, outcome: run.outcome, league: String(league), run, logged: true, at: Date.now(), ...extra });
    let logged;
    try {
      logged = await api(`/seasons/${encodeURIComponent(league)}/autopilot/cancel`, { method: "POST", body: run, timeout: 15000 });
    } catch (e) {
      if (key && open && e.status >= 400 && e.status < 500) await chrome.storage.local.set({ [key]: kept({ refused: e.message }) });
      throw e;
    }
    if (key && run.outcome !== "stopped") await chrome.storage.local.set({ [key]: kept() });
    return logged;
  },
  /** The league's season summary (GET /seasons), null when pickandroll has no folder for it. */
  async season({ league }) {
    const all = await api("/seasons");
    return { season: (all || []).find((s) => s.league === String(league)) || null };
  },
  async report({ tab }, sender) {
    if (!sender.tab) return {};
    const { api: base } = await settings();
    await chrome.storage.session.set({
      [`tab:${sender.tab.id}`]: { ...tab, api_base: base, tab_id: sender.tab.id, at: Date.now() },
      last_tab: sender.tab.id,
    });
    return {};
  },
};

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  const fn = msg && ops[msg.op];
  if (!fn) return false;
  fn(msg, sender).then(
    (data) => reply({ ok: true, data }),
    (e) => reply({ ok: false, status: e.status ?? 0, error: String(e.message || e) }),
  );
  return true;
});

// A draft tab holds a port while it is open. When the port closes because the tab closed,
// reloaded or left the room, the seat is no longer under the extension's eye: say so.
chrome.runtime.onConnect.addListener((port) => {
  // A league page holds one too: when it closes or the tab leaves it, the panel stops showing it.
  if (port.name === "league") {
    port.onDisconnect.addListener(() => {
      void chrome.runtime.lastError;
      if (port.sender && port.sender.tab) chrome.storage.session.remove(`league_tab:${port.sender.tab.id}`);
    });
    return;
  }
  if (port.name !== "room") return;
  let seat = null;
  port.onMessage.addListener((m) => {
    if (m && m.draft_id) seat = { draft_id: String(m.draft_id), slot: Number(m.slot) || null };
  });
  port.onDisconnect.addListener(() => {
    void chrome.runtime.lastError;
    if (port.sender && port.sender.tab) chrome.storage.session.remove(`tab:${port.sender.tab.id}`);
    if (!seat) return;
    const event = { type: "control", state: "absent", slot: seat.slot, reason: "tab closed", t: Date.now() };
    api(`${roomPath(seat.draft_id)}/events`, { method: "POST", body: { events: [event] } }).catch(() => {});
  });
});

chrome.runtime.onInstalled.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
});
chrome.runtime.onStartup.addListener(() => {
  chrome.sidePanel.setPanelBehavior({ openPanelOnActionClick: true }).catch(() => {});
});
