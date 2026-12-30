import assert from "node:assert/strict";
import { test } from "node:test";
import type { ApprovalRequest, ApprovalState } from "./api.ts";
import { detailOf, headOf, pollMs } from "./approve.ts";

const request = (state: ApprovalState, over: Partial<ApprovalRequest> = {}): ApprovalRequest => ({
  id: "0a1b2c3d", state, player: "Player A", slot: "IL", ends_at: "2026-12-30T23:00:00Z", answered_at: null, drop: null, partial: null, reason: null, skip: null, options: [], ...over,
});

test("each state has its words, and only a finished run says done", () => {
  const states: ApprovalState[] = ["open", "approved", "skipped", "expired", "changed", "done", "failed"];
  assert.deepEqual(states.filter((s) => headOf(request(s)).tone === "good"), ["done"]);
  for (const s of states) assert.ok(headOf(request(s)).text);
});

test("a drop that landed alone is said first, until the player is back", () => {
  const half = { drop: "Player B", partial: "Yahoo said no" };
  assert.equal(headOf(request("approved", half)).text, "Player B is dropped, Player A is not back yet");
  assert.match(detailOf(request("approved", half)) ?? "", /Yahoo said no.*nobody else is dropped/);
  assert.equal(headOf(request("failed", half)).tone, "bad");
  for (const state of ["failed", "expired", "changed"] as const) {
    const r = request(state, { ...half, answered_at: "x", reason: state === "expired" ? null : "Yahoo said no" });
    assert.match(detailOf(r) ?? "", /stopped trying: move Player A yourself in Yahoo/, state);
  }
  assert.equal(headOf(request("done", { ...half, reason: "Player A is back" })).text, "Done");
});

test("an end nobody answered and one no run finished read differently", () => {
  assert.match(detailOf(request("expired")) ?? "", /nothing was done/);
  assert.match(detailOf(request("expired", { answered_at: "x", drop: "Player B" })) ?? "", /Check your roster/);
  assert.equal(detailOf(request("changed", { reason: "the player is no longer on IL" })), "the player is no longer on IL");
});

test("the page asks often only while a run is waited for", () => {
  assert.equal(pollMs([request("open"), request("approved")]), 4_000);
  assert.equal(pollMs([request("open")]), 20_000);
  assert.equal(pollMs(undefined), 20_000);
});
