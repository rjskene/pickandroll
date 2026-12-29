"""The status check before each tip-off (#560, docs/AUTOPILOT.md section 3): shortly before every
distinct tip-off of the day, one read of Yahoo's player pool says who of my players was ruled out,
or cleared, since the last read. A public league with the lineup switch live has its team page
opened only when the news changes its lineup, and the lineup executor does the rest under its own
guards. The private league gets a push: who is out, who to start instead and, when no bench
player helps, a same-day pickup. No add and no drop is ever made here.

The knobs live in ``data/autopilot/executor.json`` under ``tipcheck`` and are read at request
time: ``mode`` (``off`` until the user says so; ``watch`` reads the pool and logs what it would
do, with no page opened and nothing pushed; ``on``), ``lead_min`` (how long before a tip-off its
check starts) and ``until_min`` (how long before it the check gives up).

Each distinct tip-off has a window, from ``lead_min`` to ``until_min`` before it; tip-offs whose
windows are open together share one check. The day file ``data/routine/tipcheck/<date>.json``
keeps the attempts, the changes of status by when the pool first showed them, what the user was
told, and each tip-off's end: done once an attempt completed, or missed, said once, when its
window passed without one. A read that failed, a busy browser, a league whose page logged no run
or a push that failed leaves the tip-off due for the next check.

Pure but for the day file: the reads, the lineups and the pushes are the callers'."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..season import lineup as lu
from ..season import weekly as wk
from .season_knobs import autopilot_dir
from .season_pretip import CENTRAL, tip_times
from .season_queue import SETTINGS

KNOB = "tipcheck"
OFF, WATCH, ON = "off", "watch", "on"
MODES = (OFF, WATCH, ON)
#: The knobs' defaults: off until the user turns the check on.
DEFAULTS: dict[str, Any] = {"mode": OFF, "lead_min": 25, "until_min": 5}
DAY_DIR = ("routine", "tipcheck")
#: The names of the pool's fields seen so far, never a value.
FIELDS_FILE = "fields.json"
#: The fields of a pool row the app reads (``public.players_from_v3``).
KNOWN_FIELDS = frozenset(
    {"id", "name", "fname", "lname", "team_abbr", "display_pos", "inj", "inj_full", "inj_note"}
)
#: The statuses that keep a player out of tonight's game (``weekly.is_out``'s, less a game-time
#: decision).
OUT = frozenset(wk.OUT_ALL) | frozenset(wk.OUT_THIS_WEEK)
#: A day file this recent means the check was on before today, so a tip-off with no check at all
#: is a miss and not the first day's morning.
ON_BEFORE_DAYS = 7
RULE = (
    "a tip-off is done once a check in its window completed: the pool read, every page it opened"
    " with its run logged, every push sent; until then the next check tries again"
)
_lock = threading.Lock()


def settings(data_dir: Path) -> dict[str, Any]:
    """The check's knobs, each the file's when it reads as the right kind, else the default."""
    try:
        body = json.loads((autopilot_dir(data_dir) / SETTINGS).read_text())
    except (OSError, ValueError):
        body = {}
    raw = body.get(KNOB) if isinstance(body, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    out = dict(DEFAULTS)
    if raw.get("mode") in MODES:
        out["mode"] = raw["mode"]
    for key, most in (("lead_min", 180), ("until_min", 60)):
        v = raw.get(key)
        if isinstance(v, int) and not isinstance(v, bool) and 0 < v <= most:
            out[key] = v
    if out["until_min"] >= out["lead_min"]:
        out |= {k: DEFAULTS[k] for k in ("lead_min", "until_min")}
    return out


def windows(
    tips: Mapping[str, str], knobs: Mapping[str, Any], day: date
) -> list[dict[str, datetime]]:
    """Each distinct tip-off of ``day`` with its check's window, earliest first. A copy lists a
    game not settled yet at midnight Eastern, 23:00 Central the evening before: no tip-off."""
    lead, until = timedelta(minutes=knobs["lead_min"]), timedelta(minutes=knobs["until_min"])
    return [
        {"tip": t, "from": t - lead, "until": t - until}
        for t in tip_times(tips)
        if t.astimezone(CENTRAL).date() == day
    ]


# --------------------------------------------------------------------------- the day file
def day_path(data_dir: Path, day: date) -> Path:
    return data_dir.joinpath(*DAY_DIR) / f"{day.isoformat()}.json"


def read_day(data_dir: Path, day: date) -> dict[str, Any]:
    """The day file; an empty one when there is none or it does not read."""
    empty: dict[str, Any] = {
        "date": day.isoformat(),
        "rule": RULE,
        "tips": {},
        "attempts": [],
        "changes": [],
        "told": {},
        "pickup_owed": False,
        "retry": [],
    }
    try:
        body = json.loads(day_path(data_dir, day).read_text())
    except (OSError, ValueError):
        return empty
    return {**empty, **body} if isinstance(body, dict) else empty


def _write(path: Path, body: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(body, indent=1) + "\n")
    os.replace(tmp, path)


def _on_before(data_dir: Path, day: date) -> bool:
    return any(
        day_path(data_dir, day - timedelta(days=n)).exists() for n in range(1, ON_BEFORE_DAYS + 1)
    )


class Told(BaseModel):
    """News the user was sent: a player of the private league out, or able to play again."""

    model_config = ConfigDict(extra="forbid")
    player: int
    out: bool


class TipcheckRun(BaseModel):
    """One check, as the routine logs it. ``outcome`` ``again``: a player was activated from the
    IL and may start now, so the league is looked at once more inside the window, and its end
    without another look is no miss; ``told``: only what the user was just sent, before the rest
    of the check."""

    model_config = ConfigDict(extra="forbid")
    tips: list[datetime] = Field(min_length=1, max_length=20)
    started_at: datetime
    outcome: Literal["done", "again", "told", "skipped", "failed", "missed"]
    mode: Literal["watch", "on"] = ON
    reason: str | None = Field(default=None, max_length=600)
    read_at: datetime | None = None
    #: The leagues whose team page was opened, and those to look at again.
    opened: list[str] = Field(default_factory=list, max_length=40)
    retry: list[str] = Field(default_factory=list, max_length=40)
    told: list[Told] = Field(default_factory=list, max_length=40)
    #: The pickup's message is still to send (None: leave it as it is).
    pickup_owed: bool | None = None


def _key(at: datetime) -> str:
    return at.astimezone(CENTRAL).isoformat()


def record(data_dir: Path, day: date, run: TipcheckRun) -> dict[str, Any]:
    """``run`` on the day file: its tip-offs done, missed or still due, what the user was told and
    the leagues to look at again."""
    row = {**run.model_dump(mode="json"), "tips": [_key(t) for t in run.tips]}
    counted = row["tips"] if run.outcome != "told" else []
    with _lock:
        body = read_day(data_dir, day)
        body["rule"] = RULE
        body["attempts"].append(row)
        for key in counted:
            fresh = {"done": False, "missed": False, "settled": False, "attempts": 0}
            tip = body["tips"].setdefault(key, fresh)
            if run.outcome == "missed":
                tip["missed"] = True
                continue
            tip["attempts"] += 1
            tip["done"] = tip["done"] or run.outcome == "done"
            tip["settled"] = tip["settled"] or run.outcome in ("done", "again")
        if run.outcome in ("done", "again", "failed"):
            body["retry"] = list(run.retry)
        for t in run.told:
            body["told"][str(t.player)] = {"out": t.out, "at": row["started_at"]}
        if run.pickup_owed is not None:
            body["pickup_owed"] = run.pickup_owed
        _write(day_path(data_dir, day), body)
    return body


def _hhmm(at: datetime) -> str:
    return f"{at.astimezone(CENTRAL):%H:%M}"


def due(
    data_dir: Path,
    now: datetime,
    day: date,
    tips: Mapping[str, str] | None,
    stopped: bool,
    games: bool = False,
) -> dict[str, Any]:
    """Whether a check is due now and the tip-offs it is for: ``{date, mode, due, tips, until,
    reason, missed, windows, knobs}``. ``until`` is the earliest of their windows' ends.
    ``missed``: the tip-offs whose window passed without a check done and not yet said. Nothing
    here reads Yahoo or opens a page."""
    knobs = settings(data_dir)
    out: dict[str, Any] = {
        "date": day.isoformat(),
        "mode": knobs["mode"],
        "due": False,
        "tips": [],
        "until": None,
        "reason": None,
        "missed": [],
        "windows": [],
        "knobs": knobs,
        "rule": RULE,
    }
    if knobs["mode"] == OFF:
        return {**out, "reason": "the tip-off check is off (executor.json tipcheck.mode)"}
    if stopped:
        return {**out, "reason": "STOP is on (data/autopilot/STOP)"}
    if tips is None:
        return {**out, "reason": "no schedule copy for today"}
    found = windows(tips, knobs, day)
    if not found:
        why = "no tip-off is known for today's games" if games else "no game today"
        return {**out, "reason": why}
    body = read_day(data_dir, day)
    begun = [datetime.fromisoformat(a["started_at"]) for a in body["attempts"]]
    before = _on_before(data_dir, day)
    open_, reasons = [], []
    for w in found:
        key = _key(w["tip"])
        kept = body["tips"].get(key) or {}
        out["windows"].append(
            {
                "tip": key,
                "from": _key(w["from"]),
                "until": _key(w["until"]),
                "done": bool(kept.get("done")),
                "missed": bool(kept.get("missed")),
                "attempts": int(kept.get("attempts") or 0),
            }
        )
        if kept.get("done"):
            continue
        if now >= w["until"]:
            was_on = before or bool(kept) or any(at < w["from"] for at in begun)
            if was_on and not kept.get("missed") and not kept.get("settled"):
                out["missed"].append({"tip": key, "attempts": int(kept.get("attempts") or 0)})
        elif now >= w["from"]:
            open_.append(w)
        else:
            reasons.append(f"the check for the {_hhmm(w['tip'])} tip starts at {_hhmm(w['from'])}")
            break
    if not open_:
        return {**out, "reason": reasons[0] if reasons else "every tip-off of today is behind"}
    return {
        **out,
        "due": True,
        "tips": [_key(w["tip"]) for w in open_],
        "until": _key(min(w["until"] for w in open_)),
    }


# --------------------------------------------------------------------------- the statuses
def is_out(status: str | None) -> bool:
    return status in OUT


@dataclass(frozen=True)
class Mine:
    """One of my players in a league as last read: the slot today and the status."""

    player: int
    name: str
    nba_team: str | None
    slot: str
    status: str | None

    @property
    def held(self) -> bool:
        return self.slot.upper() in lu.HELD_SLOTS

    @property
    def starting(self) -> bool:
        return self.slot.upper() not in wk.NOT_STARTING


def news(
    mine: Iterable[Mine],
    pool: Mapping[int, str | None],
    waiting: Collection[str],
) -> list[dict[str, Any]]:
    """My players the pool shows out, or able to play, against the last read, whose team
    (``waiting``) has a game today that has not begun: ``{player, name, nba_team, slot, from, to,
    out}``. A status that moved without changing whether they play is no news."""
    out = []
    for m in mine:
        if m.player not in pool or m.nba_team not in waiting:
            continue
        now = pool[m.player]
        if is_out(now) == is_out(m.status):
            continue
        out.append(
            {
                "player": m.player,
                "name": m.name,
                "nba_team": m.nba_team,
                "slot": m.slot,
                "from": m.status,
                "to": now,
                "out": is_out(now),
            }
        )
    return out


def log_changes(
    data_dir: Path, day: date, league: str, found: Sequence[Mapping[str, Any]], at: datetime
) -> None:
    """Each change of ``found`` on the day file with ``at``, when the pool first showed it: a
    change already there for the player is not written again."""
    if not found:
        return
    with _lock:
        body = read_day(data_dir, day)
        last = {(c["league"], c["player"]): c["out"] for c in body["changes"]}
        new = [
            {"league": league, "at": at.isoformat()}
            | {k: n[k] for k in ("player", "slot", "from", "to", "out")}
            for n in found
            if last.get((league, n["player"])) != n["out"]
        ]
        if new:
            body["changes"] += new
            _write(day_path(data_dir, day), body)


def new_fields(data_dir: Path, rows: Iterable[Mapping[str, Any]]) -> list[str]:
    """The names of the pool's fields the app does not read and never logged before, each said
    once: the name only, never a value. One that says a player is not starting would be recorded
    this way, and acted on by nothing."""
    path = data_dir.joinpath(*DAY_DIR) / FIELDS_FILE
    seen: set[str] = set()
    try:
        seen = set(json.loads(path.read_text()))
    except (OSError, ValueError, TypeError):
        pass
    names = {str(k) for row in rows for k in row} - KNOWN_FIELDS - seen
    if names:
        _write(path, sorted(seen | names))
    return sorted(names)


def told_since(
    mine: Iterable[Mine], told: Mapping[str, Mapping[str, Any]], read_at: datetime | None
) -> list[Mine]:
    """``mine`` with what the user was told since the last read (``read_at``) in place of the
    status read: the same news is never sent twice, and news that reverses it is."""
    out = []
    for m in mine:
        t = told.get(str(m.player))
        at = datetime.fromisoformat(t["at"]) if t else None
        if (
            t is None
            or at is None
            or (read_at is not None and at <= read_at)
            or bool(t["out"]) == is_out(m.status)
        ):
            out.append(m)
        else:
            out.append(Mine(m.player, m.name, m.nba_team, m.slot, "O" if t["out"] else None))
    return out


# --------------------------------------------------------------------------- the lineup's words
def free_slots(
    day: Mapping[str, Any], slots: Sequence[str], locked: Collection[int], gone: Collection[int]
) -> list[str]:
    """Today's starting slots nobody plays from: empty, or holding a player who has no game, or is
    out (``gone``), and whose team's has not begun (``locked``: it has). ``day`` is the Lineup
    view's."""
    left = list(slots)
    playing = set(day["playing"]) - set(gone)
    for x in (day.get("yahoo") or {}).get("slots") or []:
        if x["slot"] in left and (x["player"] in playing or x["player"] in locked):
            left.remove(x["slot"])
    return left


def bench_fit(
    day: Mapping[str, Any],
    slots: Sequence[str],
    players: Mapping[str, Mapping[str, Any]],
    locked: Collection[int],
    gone: Collection[int],
    value: Mapping[int, float],
) -> tuple[int, str] | None:
    """The best bench player by general value with a game to come who fits a free slot as it is,
    and that slot: the late evening's answer, when the week already counts from tomorrow and the
    day has no recommended lineup."""
    free = free_slots(day, slots, locked, gone)
    playing = set(day["playing"]) - set(gone)
    bench = [
        x["player"]
        for x in (day.get("yahoo") or {}).get("slots") or []
        if x["slot"].upper() == lu.BENCH and x["player"] in playing and x["player"] not in locked
    ]
    for k in sorted(bench, key=lambda k: -value.get(k, 0.0)):
        positions = (players.get(str(k)) or {}).get("positions") or ()
        slot = next((s for s in free if wk.accepts(s, positions)), None)
        if slot is not None:
            return k, slot
    return None


def _tip(tips: Mapping[str, str] | None, team: str | None) -> str:
    raw = (tips or {}).get(team or "")
    try:
        return f", tip {_hhmm(datetime.fromisoformat(raw))}" if raw else ""
    except ValueError:
        return ""


def _title(
    found: Sequence[Mapping[str, Any]],
    steps: Sequence[Mapping[str, Any]],
    returns: Sequence[Mapping[str, Any]],
    who: Callable[[int], str],
) -> str:
    """The push's title, read on a lock screen: the news, then what to do about it."""
    parts = []
    for out, word in ((True, "out"), (False, "cleared")):
        if some := [n["name"] for n in found if n["out"] is out]:
            more = f" and {len(some) - 2} more" if len(some) > 2 else ""
            parts.append(f"{', '.join(some[:2])}{more} {word}")
    # Who comes into the lineup: off the bench, less a starter a step only moved through it.
    came, went = [], set()
    for s in steps:
        k, other = s["player"], s.get("with")
        if s["to_slot"] == lu.BENCH:
            came, went = [x for x in came if x != k], went | {k}
        elif s["from_slot"] == lu.BENCH:
            came += [k] if k not in went else []
            went -= {k}
            if other is not None and other in came:
                came.remove(other)
            elif other is not None:
                went.add(other)
    news = {n["player"] for n in found}
    if came:
        todo = "start " + ", ".join("them" if [k] == came and k in news else who(k) for k in came)
    elif returns:
        todo = "off the IL"
    elif any(n["out"] for n in found):
        todo = "nobody on the bench fits"
    else:
        todo = "keep them in"
    return f"{', '.join(parts)}: {todo}"


def message(
    found: Sequence[Mapping[str, Any]],
    steps: Sequence[Mapping[str, Any]],
    returns: Sequence[Mapping[str, Any]],
    names: Mapping[int, str],
    tips: Mapping[str, str] | None,
    read_at: datetime | None,
    at: datetime,
    kept: Collection[int] = (),
) -> tuple[str, str]:
    """The private league's push, title and text: who is out or cleared, and the lineup changes
    that follow; ``kept``, starters told out before and playing after all, keep their slots.
    Names, teams, slots and times only: no number from Basketball Monster."""

    def who(k: int) -> str:
        return names.get(k, f"player {k}")

    outs = [n for n in found if n["out"]]
    title = _title(found, steps, returns, who)
    lines = [
        f"- {n['name']} ({n['nba_team']}) is {'out' if n['out'] else 'cleared to play'}"
        f" ({n['to'] or 'no status'}, was {n['from'] or 'no status'}){_tip(tips, n['nba_team'])}"
        for n in found
    ]
    todo = [f"- Move {who(r['player'])} from {r['slot']} to the bench" for r in returns]
    for s in steps:
        if s["to_slot"] == lu.BENCH:
            todo.append(f"- Bench {who(s['player'])}")
            continue
        for_ = f", for {who(s['with'])}" if s.get("with") else ""
        verb = "Start" if s["from_slot"] == lu.BENCH else "Move"
        todo.append(f"- {verb} {who(s['player'])} in {s['to_slot']}{for_}")
    slots = {n["player"]: n["slot"] for n in found if not n["out"]}
    todo += [f"- Keep {who(k)} in {slots[k]}, or put them back" for k in sorted(kept) if k in slots]
    if todo:
        lines += ["", "In this order:", *todo]
    elif outs:
        lines += ["", "Nobody on the bench can take the spot."]
    read = f"lineup as read {_hhmm(read_at)}, " if read_at is not None else ""
    lines += ["", f"{read}statuses {_hhmm(at)}. Nothing was clicked."]
    return title, "\n".join(lines) + "\n"


def pickup_message(
    move: Mapping[str, Any] | None,
    names: Mapping[int, str],
    teams: Mapping[int, str | None],
    tips: Mapping[str, str] | None,
    reason: str | None,
) -> tuple[str, str]:
    """The pickup's push: the add with its drop, the week's started games before and after and
    whether the gain is games or per game; or why there is none."""
    if move is None:
        return "No same-day pickup tonight", f"No same-day pickup: {reason}.\n"

    def who(k: int) -> str:
        name = names.get(k, f"player {k}")
        return f"{name} ({teams[k]})" if teams.get(k) else name

    add, drop = move["add"], move["drop"]
    title = f"Same-day pickup: add {names.get(add, f'player {add}')}"
    title += "" if drop is None else f", drop {names.get(drop, f'player {drop}')}"
    held = move.get("held") or {}
    lines = []
    if held.get("player"):
        lines.append(f"- First move {who(held['player'])} to {held['slot']}")
    lines.append(
        f"- Add {who(add)}{_tip(tips, teams.get(add))}, "
        + ("into the open spot" if drop is None else f"drop {who(drop)}")
    )
    lines.append(f"- They fit your open {move['slot']} spot tonight")
    before, after = move["games"]
    lines.append(f"- Started games this week: {before} now, {after} with the move")
    lines.append(f"- The gain is {move['gain']}")
    lines.append("- It clears the checks every move of yours must clear. Nothing was clicked.")
    return title, "\n".join(lines) + "\n"


def gain_words(games: float, per_game: float) -> str:
    """Whether a move's gain is games or per game, in words: no figure."""
    if per_game <= 0:
        return "games played, not better play per game"
    if games <= 0:
        return "better play per game, not more games"
    if games >= 2 * per_game:
        return "mostly games played"
    if per_game >= 2 * games:
        return "mostly better play per game"
    return "both games played and better play per game"
