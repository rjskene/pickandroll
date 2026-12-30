// The approval page's words (#565): what a request's state means to the user, and how often the
// page asks for it again. Pure: the screen is components/ApproveScreen.tsx.
import type { ApprovalRequest, ApprovalState } from "./api";

export type Tone = "good" | "bad" | "accent" | "muted";

const HEAD: Record<ApprovalState, { text: string; tone: Tone }> = {
  open: { text: "Your answer?", tone: "accent" },
  approved: { text: "Approved: waiting for the run", tone: "accent" },
  skipped: { text: "Skipped: nothing happens", tone: "muted" },
  expired: { text: "Ended", tone: "muted" },
  changed: { text: "Refused: your roster changed", tone: "bad" },
  done: { text: "Done", tone: "good" },
  failed: { text: "Not done", tone: "bad" },
};

/** The request's state in words; a drop that landed without the player back is said first. */
export function headOf(r: ApprovalRequest): { text: string; tone: Tone } {
  if (r.partial && r.state !== "done") return { text: `${r.drop} is dropped, ${r.player} is not back yet`, tone: "bad" };
  return HEAD[r.state];
}

/** What happened or happens next, one line; null for an open request, whose choices say it. */
export function detailOf(r: ApprovalRequest): string | null {
  if (r.partial && r.state !== "done" && r.state !== "approved") {
    // The drop is made and the runs are over: what is left is the user's.
    return `${r.reason ?? "No run finished before the game began"}. The app has stopped trying: move ${r.player} yourself in Yahoo.`;
  }
  switch (r.state) {
    case "open":
      return null;
    case "approved":
      return r.partial ? `${r.partial}. The app tries again until the game begins; nobody else is dropped.` : `Drops ${r.drop}, then brings ${r.player} back. It starts within a minute or two.`;
    case "skipped":
      return null;
    case "expired":
      return r.answered_at ? "No run finished before the game began. Check your roster in Yahoo." : "Nobody answered before the game began: nothing was done.";
    case "done":
      return r.drop ? `${r.drop} was dropped, ${r.reason}.` : r.reason;
    default:
      return r.reason;
  }
}

/** How soon the page asks again: soon while a run may change it, else slowly. */
export function pollMs(requests: readonly ApprovalRequest[] | undefined): number {
  return (requests ?? []).some((r) => r.state === "approved") ? 4_000 : 20_000;
}

/** The end of a request's time on the device's own clock, its zone named: the push says Central. */
export function endsAt(iso: string): string {
  return new Date(iso).toLocaleTimeString([], { hour: "numeric", minute: "2-digit", timeZoneName: "short" });
}
