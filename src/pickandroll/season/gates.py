"""The gates' shadow ledger (#517 PR 3; the user's rulings of 2026-12-07, tracker #518): what each
gate of the moves queue blocked, valued as if it had been made, against what it let through.

Five gates (:data:`GATES`):

- ``floor``: the noise floor (``autopilot.BELOW_FLOOR``);
- ``cap``: the day's cap (``OVER_CAP``);
- ``reserve``: the add reserve and the re-cut rule (``RESERVE_HELD``, ``RECUT_HELD``);
- ``guard``: the season guard (``SEASON_COSTLY``);
- ``lost``: a placed claim a rival got (``resolved`` ``lost``).

A blocked move counts once, on the first day its gate blocked it (:func:`blocked`); one whose add
later landed for me was delayed, not blocked, and is counted apart. It is valued as if it had
landed (:func:`landing`: a waiver claim at its clear day's processing, a free agent at the day's
run) on the decision that recommended it, over its judging horizon, from the box scores
(``api.season_gates``). What a gate let through are the placed moves that landed and that the
gate checked (:func:`passed`).

Pooled (:func:`pooled`), each gate compares the mean realized value per decision (a week plan's
steps one decision) of what it blocked with what it let through, per scoring, with percentile
intervals from a bootstrap over league-weeks (:func:`interval`). Reporting only: no knob, floor,
guard or step reads it.

Its limits (:data:`LIMITS`): a shadow move holds both its players over the whole span and ignores
whether the spot was later filled another way (a blocked fill whose spot I filled later within its
span is ``filled_later``, counted so a reader can discount it); and the leagues share players, so
the intervals run somewhat narrow.

Pure: no I/O."""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Iterable, Mapping, Sequence
from datetime import date, datetime, time, tzinfo
from typing import Any

import numpy as np

from . import autopilot as qa
from . import fills as fl

FLOOR, CAP, RESERVE, GUARD, LOST = "floor", "cap", "reserve", "guard", "lost"
GATES = (FLOOR, CAP, RESERVE, GUARD, LOST)
#: A placed claim's settling (``autopilot.resolve``).
WON, LOST_TO = "won", "lost"
#: A row's side: a move a gate blocked, or one it let through.
BLOCKED, THROUGH = "blocked", "through"
_REASONS = {
    qa.BELOW_FLOOR: FLOOR,
    qa.OVER_CAP: CAP,
    qa.RESERVE_HELD: RESERVE,
    qa.RECUT_HELD: RESERVE,
    qa.SEASON_COSTLY: GUARD,
}
#: When a shadow move lands, US Eastern: a waiver claim at the clear day's processing (Yahoo
#: processes from about 04:00), a free agent at the day's run (07:00 Central).
WAIVER_AT = time(4, 15)
FREE_AGENT_AT = time(8, 0)
#: The bootstrap: draws, seed (the same answer every read), the interval's level, and the
#: fewest blocked decisions and league-weeks an interval is drawn from.
DRAWS = 2000
SEED = 517
LEVEL = 0.95
MIN_DECISIONS = 5
MIN_CLUSTERS = 3
#: What the ledger cannot see, said beside every showing of it (the master, 2026-12-07).
LIMITS = (
    (
        "A shadow move holds both its players over the whole span and ignores whether the spot "
        "was later filled another way; blocked fills whose spot was later filled are counted."
    ),
    "The leagues share players, so these intervals run somewhat narrow.",
)


def gate_of(e: Mapping[str, Any]) -> str | None:
    """The gate that blocked queue entry ``e``: a placed claim a rival got is ``lost``; an entry
    the queue held for a gate's reason is that gate; None for any other entry."""
    if e.get("outcome") in qa.PLACED and e.get("resolved") == LOST_TO:
        return LOST
    if e.get("queued"):
        return None
    return _REASONS.get(str(e.get("reason")))


def _day(raw: Any) -> date | None:
    try:
        return date.fromisoformat(str(raw)[:10]) if raw else None
    except ValueError:
        return None


def blocked(
    queued: Iterable[Mapping[str, Any]], landed: Mapping[int, Sequence[date]]
) -> tuple[list[tuple[str, Mapping[str, Any]]], Counter[str]]:
    """Each move a gate blocked, once: its gate and its first such entry (by day, then id); and
    by gate how many were delayed, not blocked: their add landed for me (``landed``, my adds'
    days by player) on or after the day it was blocked."""
    out: list[tuple[str, Mapping[str, Any]]] = []
    delayed: Counter[str] = Counter()
    seen: set[tuple[Any, ...]] = set()
    for e in sorted(queued, key=lambda x: (str(x.get("date")), str(x.get("id")))):
        gate = gate_of(e)
        day = _day(e.get("date"))
        if gate is None or day is None or e.get("add") is None:
            continue
        key = (gate, int(e["add"]), e.get("drop"))
        if key in seen:
            continue
        seen.add(key)
        if any(d >= day for d in landed.get(int(e["add"]), ())):
            delayed[gate] += 1
            continue
        out.append((gate, e))
    return out, delayed


def landing(e: Mapping[str, Any], zone: tzinfo) -> datetime | None:
    """When a blocked move would have landed: a waiver claim on its clear day (``from``) at
    :data:`WAIVER_AT`, a free agent on its day at :data:`FREE_AGENT_AT`, in ``zone``."""
    if e.get("availability") == qa.FREE_AGENT:
        day = _day(e.get("date"))
        return None if day is None else datetime.combine(day, FREE_AGENT_AT, zone)
    day = _day(e.get("from")) or _day(e.get("date"))
    return None if day is None else datetime.combine(day, WAIVER_AT, zone)


def passed(
    e: Mapping[str, Any], cap_days: Iterable[str] = (), reserve_days: Iterable[str] = ()
) -> list[str]:
    """The gates a placed entry that landed went through, as each checked it:

    - the floor: an entry it judged (not a week plan's step, not a fill under fills first) and
      cleared;
    - the guard: an entry it checked and cleared (``season_costly`` false);
    - the cap: an entry of a day the cap blocked another (``cap_days``, ISO days);
    - the reserve: a swap of a matchup week the reserve held another (``reserve_days``, the ISO
      days of those weeks);
    - the lost bid: a claim it won (``resolved`` ``won``)."""
    out = []
    plan = e.get("plan")
    fill_first = bool(e.get("fills_first")) and fl.is_fill(e.get("drop"))
    floor = e.get("floor") or {}
    if plan is None and not fill_first and floor and floor.get("below") is None:
        out.append(FLOOR)
    if e.get("season_costly") is False:
        out.append(GUARD)
    if str(e.get("date"))[:10] in set(cap_days):
        out.append(CAP)
    if not fl.is_fill(e.get("drop")) and str(e.get("date"))[:10] in set(reserve_days):
        out.append(RESERVE)
    if e.get("outcome") == qa.CLAIMED and e.get("resolved") == WON:
        out.append(LOST)
    return out


def unit_of(e: Mapping[str, Any]) -> str:
    """A decision: a week plan's id for its steps, else the entry's own id."""
    plan = (e.get("plan") or {}).get("id")
    return f"plan:{plan}" if plan is not None else f"entry:{e.get('id')}"


# --------------------------------------------------------------------------- pooling
def units(rows: Iterable[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Rows as decisions: the rows of one gate, side and unit summed into one, valued when every
    row of it is (a plan whose steps are not all complete is not yet judged)."""
    out: dict[tuple[Any, ...], dict[str, Any]] = {}
    for r in rows:
        key = (r["gate"], r["side"], r["league"], r["unit"])
        u = out.setdefault(
            key,
            {
                "gate": r["gate"],
                "side": r["side"],
                "league": r["league"],
                "unit": r["unit"],
                "week": r["week"],
                "scoring": r["scoring"],
                "value": 0.0,
                "valued": True,
                "filled_later": False,
            },
        )
        if r.get("filled_later"):
            u["filled_later"] = True
        if r.get("value") is None:
            u["valued"] = False
        else:
            u["value"] += float(r["value"])
    return list(out.values())


def interval(
    blocked_side: Sequence[tuple[Hashable, float]],
    through_side: Sequence[tuple[Hashable, float]],
    draws: int = DRAWS,
    seed: int = SEED,
    level: float = LEVEL,
) -> dict[str, Any]:
    """The mean value per decision of what a gate blocked and of what it let through, and the
    difference (blocked less through), each ``(cluster, value)``; with percentile intervals at
    ``level`` from ``draws`` resamples of the clusters (league-weeks) with replacement. With
    fewer than :data:`MIN_DECISIONS` blocked decisions or :data:`MIN_CLUSTERS` clusters, or
    either side empty, no interval (``too_few``)."""

    def mean(xs: Sequence[tuple[Hashable, float]]) -> float | None:
        return round(sum(v for _, v in xs) / len(xs), 4) if xs else None

    clusters = sorted({c for c, _ in [*blocked_side, *through_side]}, key=repr)
    b, t = mean(blocked_side), mean(through_side)
    out: dict[str, Any] = {
        "blocked": {"decisions": len(blocked_side), "mean": b, "low": None, "high": None},
        "through": {"decisions": len(through_side), "mean": t, "low": None, "high": None},
        "difference": {
            "mean": None if b is None or t is None else round(b - t, 4),
            "low": None,
            "high": None,
            "excludes_zero": None,
        },
        "clusters": len(clusters),
        "level": level,
        "too_few": True,
    }
    if len(blocked_side) < MIN_DECISIONS or len(clusters) < MIN_CLUSTERS or not through_side:
        return out
    index = {c: i for i, c in enumerate(clusters)}
    k = len(clusters)
    sums = np.zeros((2, k))
    counts = np.zeros((2, k))
    for side, xs in enumerate((blocked_side, through_side)):
        for c, v in xs:
            sums[side, index[c]] += v
            counts[side, index[c]] += 1
    rng = np.random.default_rng(seed)
    pick = rng.integers(0, k, size=(draws, k))
    s = sums[:, pick].sum(axis=2)
    n = counts[:, pick].sum(axis=2)
    with np.errstate(invalid="ignore", divide="ignore"):
        means = s / n
    ok = (n > 0).all(axis=0)
    lo, hi = (1 - level) / 2 * 100, (1 + level) / 2 * 100

    def bounds(xs: np.ndarray) -> tuple[float, float]:
        low, high = np.percentile(xs, [lo, hi])
        return round(float(low), 4), round(float(high), 4)

    out["blocked"]["low"], out["blocked"]["high"] = bounds(means[0, n[0] > 0])
    out["through"]["low"], out["through"]["high"] = bounds(means[1, n[1] > 0])
    d = out["difference"]
    d["low"], d["high"] = bounds(means[0, ok] - means[1, ok])
    d["excludes_zero"] = d["low"] > 0 or d["high"] < 0
    out["too_few"] = False
    return out


def pooled(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """The gates over ``rows`` (every league's, :func:`units` makes decisions of them), by
    scoring and gate: how many decisions each side has (``counted``, with ``filled_later``, the
    blocked fills whose spot was later filled), and the
    comparison (:func:`interval`) over the valued ones, each clustered on its league-week."""
    out: dict[str, dict[str, Any]] = {}
    decided = units(rows)
    for scoring in sorted({u["scoring"] for u in decided}):
        mine = [u for u in decided if u["scoring"] == scoring]
        out[scoring] = {}
        for gate in GATES:
            sides = {
                side: [u for u in mine if u["gate"] == gate and u["side"] == side]
                for side in (BLOCKED, THROUGH)
            }
            valued = {
                side: [((u["league"], u["week"]), u["value"]) for u in us if u["valued"]]
                for side, us in sides.items()
            }
            out[scoring][gate] = {
                "counted": {
                    **{side: len(us) for side, us in sides.items()},
                    "filled_later": sum(1 for u in sides[BLOCKED] if u["filled_later"]),
                },
                **interval(valued[BLOCKED], valued[THROUGH]),
            }
    return out


def league_summary(rows: Iterable[Mapping[str, Any]]) -> dict[str, dict[str, Any]]:
    """One league's gates, no interval: by gate and side, how many decisions, how many valued,
    their values summed, and how many were blocked fills whose spot was later filled."""
    decided = units(rows)
    out: dict[str, dict[str, Any]] = {}
    for gate in GATES:
        out[gate] = {}
        for side in (BLOCKED, THROUGH):
            us = [u for u in decided if u["gate"] == gate and u["side"] == side]
            valued = [u for u in us if u["valued"]]
            out[gate][side] = {
                "decisions": len(us),
                "valued": len(valued),
                "value": round(sum(u["value"] for u in valued), 4),
                "filled_later": sum(1 for u in us if u["filled_later"]),
            }
    return out


# --------------------------------------------------------------------------- the Monday's text
GATE_WORDS = {
    FLOOR: "The noise floor",
    CAP: "The day's cap",
    RESERVE: "The add reserve",
    GUARD: "The season guard",
    LOST: "Lost claims",
}
#: The words for a gate's two sides: a lost claim is set against a claim won.
SIDE_WORDS = {LOST: ("lost", "won")}


def _num(x: float | None) -> str:
    return "n/a" if x is None else f"{x:+.2f}".replace("-", "−")


def _sides(gate: str) -> tuple[str, str]:
    return SIDE_WORDS.get(gate, ("blocked", "let through"))


def lines(pooled_gates: Mapping[str, Mapping[str, Any]], public: bool = False) -> list[str]:
    """The pooled gates (:func:`pooled`) as the Monday's bullets, one a gate and scoring. The
    note (``public`` false) gives each side's mean value a decision with its interval and the
    difference's; the #127 comment (``public``) counts only, and says whether the difference's
    interval excludes zero."""
    out = []
    for scoring, gates in pooled_gates.items():
        for gate in GATES:
            g = gates.get(gate)
            if not g:
                continue
            a, b = _sides(gate)
            judged = f"{g['blocked']['decisions']} {a} and {g['through']['decisions']} {b} judged"
            head = f"- {GATE_WORDS[gate]} ({scoring}): {judged}"
            later = (g.get("counted") or {}).get("filled_later")
            if later:
                head += f" ({later} {a} fills whose spot was later filled)"
            if g["too_few"]:
                out.append(f"{head}; too few to judge.")
                continue
            pct = f"{round(g['level'] * 100)}%"
            d = g["difference"]
            verdict = "excludes zero" if d["excludes_zero"] else "includes zero"
            if public:
                out.append(f"{head}; the difference's {pct} interval {verdict}.")
                continue
            bl, th = g["blocked"], g["through"]
            out.append(
                f"{head}; {a} {_num(bl['mean'])} a decision ({_num(bl['low'])} to "
                f"{_num(bl['high'])}), {b} {_num(th['mean'])} ({_num(th['low'])} to "
                f"{_num(th['high'])}); {a} less {b} {_num(d['mean'])} ({_num(d['low'])} to "
                f"{_num(d['high'])}, {pct}, over {g['clusters']} league-weeks): {verdict}."
            )
    return out or ["- Nothing judged yet."]
