import { useCallback, useEffect, useRef, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, ownerOf, teamLabel, type PickRow, type RoomEventEntry, type RoomStatus, type SolveEvent, type SurvivalEvent } from "./api";
import { CARDS, DraftProvider, Hotkeys, useDraft } from "./draft";
import { DRAFT_SHEET, type SeasonViewId } from "./keys";
import Announcer, { type Announcement } from "./components/Announcer";
import Board from "./components/Board";
import Drawer from "./components/Drawer";
import KeySheet from "./components/KeySheet";
import Rail from "./components/Rail";
import Landing from "./components/Landing";
import ProgressScreen from "./components/ProgressScreen";
import HistoryScreen from "./components/HistoryScreen";
import QueueScreen from "./components/QueueScreen";
import SeasonScreen from "./components/SeasonScreen";
import ApproveScreen from "./components/ApproveScreen";
import ExplainScreen from "./explain/ExplainScreen";
import Wordmark from "./components/Wordmark";
import { RoomFeed, SyncButton } from "./components/YahooSync";
import { CARD_ICONS, Close } from "./components/icons";
import { adpIsStandIn, adpLabel, blendLabel, rankLabel, survivalDetail, turnFlag } from "./format";

function useTicker(resetKey: number): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    setSeconds(0);
    const id = setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => clearInterval(id);
  }, [resetKey]);
  return seconds;
}

interface YahooStatus {
  attached: boolean;
  running?: boolean;
  league?: string;
  last_error?: string | null;
}

function Toast() {
  const d = useDraft();
  if (!d.toast) return null;
  return (
    <div className="toast" role="status">
      <span>{d.toast.message}</span>
      {d.toast.undo && (
        <button className="small" onClick={d.undo}>
          Undo <kbd>z</kbd>
        </button>
      )}
      <button className="icon" aria-label="Dismiss" onClick={d.dismissToast}>
        <Close />
      </button>
    </div>
  );
}

/** What the background solver is doing, for the footer. */
function SolverNote() {
  const d = useDraft();
  const s = d.session;
  const surv = d.survival ?? null;
  if (s.survival.status === "building") {
    const done = surv?.done ?? s.survival.done ?? 0;
    const total = surv?.total ?? s.survival.sims ?? 0;
    const why = s.survival.note ? ` (${s.survival.note})` : "";
    return <span className="accent">Simulating the league {done}/{total} drafts{why}</span>;
  }
  if (s.survival.status === "failed") return <span className="bad">League simulation failed: {s.survival.error}</span>;
  if (d.done) return <span>Solver: done · {s.complete ? "the draft is complete" : "no picks left"}</span>;
  if (!s.solver.enabled) return <span>Solver: on demand (r)</span>;
  if (d.solver?.running) return <span className="accent">Solver: re-planning for pick {s.next_overall}…</span>;
  if (d.result && !d.stale) return <span className="good">Solver: ready for pick {s.next_overall}</span>;
  return <span>Solver: waiting</span>;
}

interface ScreenProps {
  yahoo: YahooStatus | undefined;
  room: RoomStatus | undefined;
  onSwitch: () => void;
  announce: Announcement[];
  onShown: (id: number) => void;
}

function DraftScreen({ yahoo, room, onSwitch, announce, onShown }: ScreenProps) {
  const d = useDraft();
  const s = d.session;
  const sinceLastPick = useTicker(s.picks_made);
  const owner = ownerOf(s, s.next_overall);
  const onClockTeam = teamLabel(s, owner.position);
  const mm = Math.floor(sinceLastPick / 60);
  const ss = String(sinceLastPick % 60).padStart(2, "0");
  // The count to my next turn, with the room's pick clock left on my turn (#74).
  const clockLeft = room?.attached && room.clock_s != null ? room.clock_s - sinceLastPick : null;
  const turn = turnFlag(s, !!room?.attached, clockLeft);
  return (
    <main className="shell">
      <header className="topbar">
        <Wordmark onHome={onSwitch} />
        <span className="muted">
          {s.projection} · {s.num_teams} teams · you pick {s.my_position}
          {s.traded_picks.length > 0 && (
            <span title={`picks owned by another team than the snake's: ${s.traded_picks.join(", ")}`}> · {s.traded_picks.length} traded picks</span>
          )}
        </span>
        <span className="grow" />
        <SyncButton />
        {s.complete ? (
          <span className="pill">DRAFT COMPLETE</span>
        ) : (
          <>
            <span className="k">
              Pick {s.next_overall} · Round {owner.round}
            </span>
            <span className={`pill ${s.on_the_clock ? "hot" : ""}`}>{s.on_the_clock ? "YOU ARE ON THE CLOCK" : `${onClockTeam} on the clock`}</span>
            {d.mock && (
              <button className="pill hot clickable" onClick={() => d.setMock(false)} title="Stop the mock draft (m)">
                MOCK DRAFT RUNNING · STOP
              </button>
            )}
            <span className="clock" title="time since the last pick">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" aria-hidden="true">
                <circle cx="12" cy="13" r="8" />
                <path d="M12 9v4l3 2M9 2h6" />
              </svg>
              {mm}:{ss}
            </span>
            {turn && (
              <span className={`turn-flag ${turn.tone}`} role="status" title="picks before my next turn, by the room's draft order">
                {turn.text}
              </span>
            )}
          </>
        )}
        <button className="link" onClick={onSwitch}>
          switch draft
        </button>
      </header>
      <div className="main">
        <div className="board-col">
          <Board />
        </div>
        <Drawer />
        <Rail
          cards={CARDS}
          icons={CARD_ICONS}
          on={(id) => !d.drawer.collapsed && (d.drawer.top === id || d.drawer.bottom === id)}
          onOpen={d.openCard}
          onSheet={() => d.setSheetOpen(true)}
          open={d.drawerOpen}
          onToggle={d.toggleDrawer}
        />
      </div>
      <footer className="footer">
        <span>
          Feed:{" "}
          {room?.attached ? (
            <RoomFeed room={room} />
          ) : yahoo?.attached ? (
            <span className={yahoo.last_error ? "bad" : "good"}>Yahoo {yahoo.league} {yahoo.running ? "polling" : "attached"}</span>
          ) : (
            "manual entry, no Yahoo room attached"
          )}
        </span>
        <span>Objective: {s.objective === "win" ? "categories won" : "sum of z"}</span>
        <span title={`Survival odds: ${survivalDetail(s)}`}>
          Survival: {s.availability_source === "survival" ? `simulated (${s.survival.sims} drafts)` : s.availability_source === "league" ? `league's drafts${s.survival.blend ? ` (${blendLabel(s.survival.blend.drafts)})` : ""}` : "ADP formula"}
        </span>
        <span
          className={adpIsStandIn(s.adp_source) ? "bad" : ""}
          title={
            adpIsStandIn(s.adp_source)
              ? "No ADP file loaded: the board's ADP is a value rank, which places specialists far later than real drafts do. Save one as data/adp.csv (player,adp)."
              : s.adp_fallback > 0
                ? `average draft position source; ${s.adp_fallback} players it lacks take ${rankLabel(s.adp_fallback_source)} mapped onto its scale (≈ on the board)`
                : "average draft position source"
          }
        >
          ADP: {adpLabel(s.adp_source)}
          {s.adp_fallback > 0 ? ` + ${s.adp_fallback} by rank` : ""}
        </span>
        <span>Positions: {s.unknown_positions === 0 ? "all known" : `${s.unknown_positions} unknown`}</span>
        <SolverNote />
        <span className="grow" />
        <span>
          <kbd>?</kbd> keys · <kbd>1</kbd>–<kbd>8</kbd> cards · <kbd>d</kbd> draft the pick
        </span>
        <span>Session {s.id}</span>
      </footer>
      <Toast />
      <Announcer queue={announce} onShown={onShown} />
      <KeySheet sheet={DRAFT_SHEET} open={d.sheetOpen} onClose={() => d.setSheetOpen(false)} />
      <Hotkeys />
    </main>
  );
}

// The path the page is served under: "/" from the dev server, "/app/" when the routine host's
// API serves the build (vite build --base=/app/, ops/vm/install.sh). The views the app keeps in
// the path live below it.
const BASE_PATH: string = import.meta.env.BASE_URL ?? "/";
const view = (name: string) => BASE_PATH + name;

export default function App() {
  const queryClient = useQueryClient();
  const [sessionId, setSessionId] = useState<string | null>(() => new URLSearchParams(location.search).get("session"));
  // The league whose season view is open (#92); a draft session takes the page over it.
  const [leagueId, setLeagueId] = useState<string | null>(() => new URLSearchParams(location.search).get("league"));
  // The view the league page opens on when asked for (the landing table's Lineup, #191).
  const [leagueView, setLeagueView] = useState<SeasonViewId | null>(null);
  // The Progress screen (#129) at /progress; a league opened from it comes back to it.
  const [progress, setProgress] = useState(() => location.pathname === view("progress"));
  // The Queue screen (#194) at /queue, wired like Progress; opening one closes the other.
  const [queue, setQueue] = useState(() => location.pathname === view("queue"));
  // The History screen (#334) at /history, wired like the Queue.
  const [record, setRecord] = useState(() => location.pathname === view("history"));
  // The Explain screen (#283) at /explain, its place (track and step) in the hash.
  const [explain, setExplain] = useState(() => location.pathname === view("explain"));
  // The approval page (#565) at /approve, opened from a push's link on the phone.
  const [approve, setApprove] = useState(() => location.pathname === view("approve"));
  const [solveEvents, setSolveEvents] = useState<SolveEvent[]>([]);
  const [survival, setSurvival] = useState<SurvivalEvent | null>(null);
  // The extension's latest events from the room, oldest first, since this page opened.
  const [roomEvents, setRoomEvents] = useState<RoomEventEntry[]>([]);
  // Picks waiting to be announced, oldest first; the Announcer shows them one at a time.
  const [announce, setAnnounce] = useState<Announcement[]>([]);
  const announceSeq = useRef(0);
  const onShown = useCallback((id: number) => setAnnounce((q) => q.filter((a) => a.id !== id)), []);
  const session = useQuery({
    queryKey: ["session", sessionId],
    queryFn: () => api.session(sessionId!),
    enabled: !!sessionId,
  });
  const yahoo = useQuery({
    queryKey: ["yahoo", sessionId],
    queryFn: () => api.yahooStatus(sessionId!),
    enabled: !!sessionId,
    refetchInterval: 15000,
  });
  // YAHOO SYNC: picks, mode and attach changes arrive on the session stream; the slow refresh
  // only keeps the extension's heartbeat age current.
  const room = useQuery({
    queryKey: ["room", sessionId],
    queryFn: () => api.room(sessionId!),
    enabled: !!sessionId,
    refetchInterval: (q) => (q.state.data?.attached ? 10000 : false),
  });

  // A live room opens straight into its draft the first time the page loads without a session
  // (#74); "switch draft" comes back to the landing page and stays there.
  const autoOpened = useRef(!!sessionId || !!leagueId || progress || queue || record || explain || approve);
  const rooms = useQuery({ queryKey: ["rooms"], queryFn: api.rooms, enabled: !sessionId, refetchInterval: 5000 });
  useEffect(() => {
    if (autoOpened.current || sessionId || !rooms.data) return;
    autoOpened.current = true;
    const live = rooms.data.filter((r) => !r.complete);
    if (live.length === 1) setSessionId(live[0].session_id);
  }, [rooms.data, sessionId]);

  useEffect(() => {
    const url = new URL(location.href);
    if (sessionId) url.searchParams.set("session", sessionId);
    else url.searchParams.delete("session");
    if (leagueId && !sessionId) url.searchParams.set("league", leagueId);
    else url.searchParams.delete("league");
    url.pathname =
      sessionId || leagueId ? BASE_PATH : progress ? view("progress") : queue ? view("queue") : record ? view("history") : explain ? view("explain") : approve ? view("approve") : BASE_PATH;
    if (!explain) url.hash = "";
    history.replaceState(null, "", url);
  }, [sessionId, leagueId, progress, queue, record, explain, approve]);

  // Live feed: any pick (manual, simulated or from Yahoo) invalidates the board, picks and
  // session; a finished background solve invalidates the recommendation and the score. A Yahoo
  // room's attach and mode changes refresh the room, and its client events feed the sync card.
  useEffect(() => {
    if (!sessionId) return;
    setSolveEvents([]);
    setSurvival(null);
    setAnnounce([]);
    setRoomEvents([]);
    const source = new EventSource(api.eventsUrl(sessionId));
    const refresh = () => {
      queryClient.invalidateQueries({ queryKey: ["session", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["board", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["picks", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["teams", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["recommendation", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["room", sessionId] });
      // After my last pick no solve follows (its event refreshed the score): the final score
      // and categories come from the picks themselves.
      queryClient.invalidateQueries({ queryKey: ["score", sessionId] });
    };
    const refreshRoom = () => queryClient.invalidateQueries({ queryKey: ["room", sessionId] });
    source.addEventListener("solve", (e) => {
      const event = JSON.parse((e as MessageEvent).data) as SolveEvent;
      setSolveEvents((prev) => (event.stage === "start" || event.stage === "roster" ? [event] : [...prev, event]));
    });
    source.addEventListener("recommendation", () => {
      queryClient.invalidateQueries({ queryKey: ["recommendation", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["room", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["score", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["teams", sessionId] });
      queryClient.invalidateQueries({ queryKey: ["board", sessionId] });
    });
    source.addEventListener("survival", (e) => {
      const event = JSON.parse((e as MessageEvent).data) as SurvivalEvent;
      setSurvival(event);
      if (event.status !== "building") refresh();
    });
    // The simulation run beside a league table for its curve alone (#77) has landed.
    source.addEventListener("curve", refresh);
    source.addEventListener("hello", refresh);
    source.addEventListener("pick", (e) => {
      refresh();
      const { pick } = JSON.parse((e as MessageEvent).data) as { pick: PickRow };
      setAnnounce((q) => [...q, { id: ++announceSeq.current, pick }]);
    });
    source.addEventListener("undo", refresh);
    source.addEventListener("keepers", refresh);
    source.addEventListener("adjustments", refresh);
    source.addEventListener("solve_params", () => queryClient.invalidateQueries({ queryKey: ["session", sessionId] }));
    source.addEventListener("room_attached", refresh);
    source.addEventListener("room_mode", refreshRoom);
    source.addEventListener("room_detached", refreshRoom);
    source.addEventListener("room_event", (e) => {
      const { entry } = JSON.parse((e as MessageEvent).data) as { entry: RoomEventEntry };
      setRoomEvents((prev) => [...prev.slice(-49), entry]);
      if (entry.type === "control" || entry.type === "pick_landed") refreshRoom();
    });
    return () => source.close();
  }, [sessionId, queryClient]);

  const openProgress = () => {
    setLeagueId(null);
    setLeagueView(null);
    setQueue(false);
    setRecord(false);
    setExplain(false);
    setProgress(true);
  };
  const openQueue = () => {
    setProgress(false);
    setRecord(false);
    setExplain(false);
    setQueue(true);
  };
  const openHistory = () => {
    setProgress(false);
    setQueue(false);
    setExplain(false);
    setRecord(true);
  };
  const openExplain = () => {
    setLeagueId(null);
    setLeagueView(null);
    setProgress(false);
    setQueue(false);
    setRecord(false);
    setExplain(true);
  };
  const openLeague = (league: string, view?: SeasonViewId) => {
    setLeagueView(view ?? null);
    setLeagueId(league);
  };
  const leaveLeague = () => {
    setLeagueId(null);
    setLeagueView(null);
  };
  // The wordmark (#253): the landing page from any screen, without a reload.
  const goHome = () => {
    setSessionId(null);
    setLeagueId(null);
    setLeagueView(null);
    setProgress(false);
    setQueue(false);
    setRecord(false);
    setExplain(false);
    setApprove(false);
  };
  if (!sessionId && approve) return <ApproveScreen onHome={goHome} />;
  if (!sessionId && leagueId)
    return (
      <SeasonScreen key={leagueId} league={leagueId} view={leagueView ?? undefined} onBack={leaveLeague} onHome={goHome} onLeague={openLeague} onProgress={openProgress} onExplain={openExplain} />
    );
  if (!sessionId && progress) return <ProgressScreen onBack={() => setProgress(false)} onOpenLeague={setLeagueId} onExplain={openExplain} />;
  if (!sessionId && queue) return <QueueScreen onBack={() => setQueue(false)} onOpenLeague={(league) => openLeague(league)} onProgress={openProgress} onExplain={openExplain} />;
  if (!sessionId && record) return <HistoryScreen onBack={() => setRecord(false)} onOpenLeague={(league) => openLeague(league)} onProgress={openProgress} onExplain={openExplain} />;
  if (!sessionId && explain) return <ExplainScreen onBack={() => setExplain(false)} onProgress={openProgress} />;
  if (!sessionId || !session.data)
    return <Landing onOpenLeague={openLeague} onOpenSession={setSessionId} onProgress={openProgress} onQueue={openQueue} onHistory={openHistory} onExplain={openExplain} onApprove={() => setApprove(true)} error={session.error} />;
  return (
    <DraftProvider
      session={session.data}
      solveEvents={solveEvents}
      survival={survival}
      live={!!yahoo.data?.attached || !!room.data?.attached}
      room={room.data}
      roomEvents={roomEvents}
    >
      <DraftScreen yahoo={yahoo.data} room={room.data} onSwitch={() => setSessionId(null)} announce={announce} onShown={onShown} />
    </DraftProvider>
  );
}
