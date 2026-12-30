import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type ApprovalRequest } from "../api";
import { detailOf, endsAt, headOf, pollMs } from "../approve";
import Wordmark from "./Wordmark";

/** The approval page (#565) at /approve, opened from a push on the phone: today's requests in the
 * private league, each drop with its own Approve, then what became of it. The one-time codes come
 * with the page's own read and go back in the answer's body; opening the page answers nothing. */
export default function ApproveScreen({ onHome }: { onHome: () => void }) {
  const q = useQuery({ queryKey: ["approvals"], queryFn: api.approvals, refetchInterval: (x) => pollMs(x.state.data?.requests) });
  const p = q.data;
  return (
    <main className="shell">
      <header className="topbar">
        <Wordmark onHome={onHome} />
        <span className="muted title">Approvals</span>
      </header>
      <div className="approve">
        {q.error && <p className="error">{q.error.message}</p>}
        {!p && !q.error && <p className="muted">Reading the requests…</p>}
        {p && !p.on && <p className="muted">Approvals are off.</p>}
        {p?.on && p.stop && <p className="bad">STOP is on: nothing can be approved.</p>}
        {p?.on && !p.requests.length && <p className="muted">Nothing to approve today.</p>}
        {p?.requests.map((r) => <Request key={r.id} r={r} stop={p.stop} />)}
      </div>
    </main>
  );
}

function Request({ r, stop }: { r: ApprovalRequest; stop: boolean }) {
  const client = useQueryClient();
  const send = useMutation({
    mutationFn: (body: { answer: "approve" | "skip"; code: string }) => api.approvalAnswer(r.id, body),
    onSettled: () => client.invalidateQueries({ queryKey: ["approvals"] }),
  });
  const head = headOf(r);
  const detail = detailOf(r);
  // One answer only: the buttons stay off from the first tap until the page is read again.
  const busy = send.isPending || send.isSuccess;
  return (
    <section className="panel approve-request" aria-label={`${r.player} off ${r.slot}`}>
      <h2>
        {r.player} off {r.slot}
      </h2>
      <p className={head.tone} role="status">
        {head.text}
      </p>
      {detail && <p>{detail}</p>}
      {r.state === "open" && (
        <>
          {r.options.map((o, i) => (
            <div key={o.code} className="approve-option">
              <p>
                Drop <b>{o.drop}</b>
                {i > 0 && <span className="muted"> instead</span>}
                <br />
                <span className="muted">
                  {r.player} {o.start}
                </span>
              </p>
              <button className={i === 0 ? "primary" : ""} disabled={busy || stop} onClick={() => send.mutate({ answer: "approve", code: o.code })}>
                Approve
              </button>
            </div>
          ))}
          <div className="approve-option">
            <p className="muted">Until {endsAt(r.ends_at)}. No answer: nothing happens.</p>
            <button disabled={busy || !r.skip} onClick={() => r.skip && send.mutate({ answer: "skip", code: r.skip })}>
              Skip
            </button>
          </div>
        </>
      )}
      {send.error && <p className="error">{send.error.message}</p>}
    </section>
  );
}
