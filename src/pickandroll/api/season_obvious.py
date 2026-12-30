"""The private league's obvious list (#565, docs/AUTOPILOT.md section 3): what the user would fix at
a glance, and the warning pushed when one of them costs a game today. Warnings only: nothing here
clicks, and every line is the user's to act on.

:func:`items` reads the Lineup view's payload and gives, worst first:

- ``cleared``: a player still in a held slot whose status no longer fits it, with their next game
  and the drop the model would make;
- ``idle``: a starter who is out, or whose team has no game today, while a bench player with a
  game can take the spot; ``empty``: an empty starting spot one can take. No healthy starter with a
  game is ever benched for it;
- ``il``: an active player whose status fits an open held slot.

An item with ``today`` costs a game today: a lineup spot always, a cleared player only when they
are healthy (a game-time decision may not play) and their game today has not begun. It gets a push
of its own, high priority: once when it is first seen, and once more inside the last hour before
the tip-off if it is still open (:func:`due`). The day file ``data/routine/warn/<date>.json`` keeps
what was sent, so no item is pushed a third time that day; a push that failed is tried again on the
next check.

The knob is ``private.warn`` in ``data/autopilot/executor.json``, read at request time: on unless
the file says ``off``. Names, teams, slots and times only, never a Basketball Monster number."""

from __future__ import annotations

import json
import os
import threading
from collections.abc import Callable, Collection, Mapping, Sequence
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from ..season import lineup as lu
from ..season import weekly as wk
from .season_autopilot import tip_at
from .season_knobs import autopilot_dir
from .season_pretip import CENTRAL
from .season_queue import SETTINGS
from .season_tipcheck import is_out

KNOB = "private"
CLEARED, IDLE, EMPTY, IL = "cleared", "idle", "empty", "il"
#: Worst first, once the items that cost a game today are ahead of the others.
ORDER = (CLEARED, IDLE, EMPTY, IL)
#: The statuses of a player sure enough to play that a day on the IL is a game lost.
HEALTHY = frozenset({None, "P"})
#: The second push goes out inside this long before the tip-off, and not sooner than this after
#: the first.
LAST_LEAD = timedelta(minutes=60)
APART = timedelta(minutes=30)
#: How many days ahead a cleared player's next game is looked for.
NEXT_DAYS = 7
DAY_DIR = ("routine", "warn")
SEEN, TIP = "seen", "tip"
_lock = threading.Lock()

NextGame = Callable[[str | None], tuple[date, datetime | None] | None]


def warn_on(data_dir: Path) -> bool:
    """Whether the warnings are on: unless ``private.warn`` says ``off``."""
    try:
        body = json.loads((autopilot_dir(data_dir) / SETTINGS).read_text())
    except (OSError, ValueError):
        return True
    raw = body.get(KNOB) if isinstance(body, dict) else None
    return not (isinstance(raw, dict) and raw.get("warn") == "off")


# --------------------------------------------------------------------------- the list
def items(
    lineup: Mapping[str, Any],
    today: date,
    now: datetime,
    tips: Mapping[str, str] | None,
    teams: Collection[str] | None,
    next_game: NextGame,
    on_page: Mapping[int, bool] | None = None,
    sat: Collection[int] = (),
    value: Mapping[int, float] | None = None,
) -> list[dict[str, Any]]:
    """The obvious items of ``lineup`` (the Lineup view's payload), worst first.

    ``tips`` and ``teams`` are today's tip-offs and the teams playing (None: no schedule copy);
    ``next_game`` a team's next game that has not begun. ``on_page`` is whether each of my players
    sits in a held slot on a page newer than the roster (``season_lineup.page_held``): a move made
    by hand since is not asked for again. ``sat`` are the players the day's record sat on purpose
    and ``value`` the order of the bench when no lineup is recommended any more tonight."""
    rule = lineup.get("rule") or {}
    counts_today = rule.get("from") != "tomorrow" and rule.get("changes") != "weekly"
    on_page = on_page or {}
    players = lineup["players"]
    out = []
    for a in lineup["alerts"]:
        if a["kind"] != CLEARED or on_page.get(a["player"]) is False:
            continue
        k = a["player"]
        coming = next_game((players.get(str(k)) or {}).get("nba_team"))
        out.append(
            {
                "key": f"{CLEARED}:{k}",
                "kind": CLEARED,
                "player": k,
                "slot": a["slot"],
                "status": a["status"],
                "drop": a["drop"],
                "today": counts_today
                and a["status"] in HEALTHY
                and a["drop"] != k
                and coming is not None
                and coming[0] == today,
                "next": None if coming is None else coming[0].isoformat(),
                "tip": coming[1].isoformat() if coming is not None and coming[1] else None,
            }
        )
    if counts_today:
        out += _spots(lineup, today, now, tips, teams, sat, value or {})
    held = lineup.get("held") or {}
    free = {slot for slot, n in (held.get("open") or {}).items() if n > 0}
    for e in held.get("eligible") or []:
        slot = next((s for s in e["slots"] if s in free), None)
        if slot is None or on_page.get(e["player"]):
            continue
        status = (players.get(str(e["player"])) or {}).get("status")
        out.append(
            {
                "key": f"{IL}:{e['player']}",
                "kind": IL,
                "player": e["player"],
                "slot": slot,
                "status": status,
                "today": False,
                "tip": None,
            }
        )
    out.sort(key=lambda x: (not x["today"], ORDER.index(x["kind"]), x["tip"] or "9", x["key"]))
    return out


def _spots(
    lineup: Mapping[str, Any],
    today: date,
    now: datetime,
    tips: Mapping[str, str] | None,
    teams: Collection[str] | None,
    sat: Collection[int],
    value: Mapping[int, float],
    only: int | None = None,
) -> list[dict[str, Any]]:
    """Today's starting spots nobody plays from that the bench can fill, one item for each group
    of changes that hangs together. Every starter with a game keeps a spot, and a player whose
    game began keeps theirs. A starter the week's count of games leaves without one, whose team
    plays, is not called idle: they are healthy and may play. ``only``: that bench player alone."""
    day = next((d for d in lineup["days"] if d["date"] == today.isoformat()), None)
    if day is None or day["yahoo"] is None:
        return []
    players = lineup["players"]

    def team(k: int) -> str | None:
        return (players.get(str(k)) or {}).get("nba_team")

    def tip(k: int | None) -> datetime | None:
        return None if k is None else tip_at(tips, team(k))

    def out(k: int) -> bool:
        return is_out((players.get(str(k)) or {}).get("status"))

    def begun(k: int) -> bool:
        t = tip(k)
        return t is not None and t <= now

    slots = list(lineup["slots"])
    spots = []
    for x in day["yahoo"]["slots"]:
        k, slot = x["player"], x["slot"]
        if begun(k):
            if slot in slots:
                slots.remove(slot)
            continue
        spots.append((slot, k, (players.get(str(k)) or {}).get("positions") or ()))
    idle = {
        k
        for slot, k, _ in spots
        if slot.upper() not in wk.NOT_STARTING
        and (out(k) or (teams is not None and team(k) not in teams))
    }
    playing, sits = set(day["playing"]), set((day.get("sits") or {}).get("players") or ()) | {*sat}
    first = list(day.get("start") or [])
    bench = [
        k
        for slot, k, _ in spots
        if slot.upper() == lu.BENCH
        and k in playing
        and not out(k)
        and k not in sits
        and only in (None, k)
    ]
    bench.sort(key=lambda k: (first.index(k) if k in first else len(first), -value.get(k, 0.0), k))
    start: list[int] = []
    for k in bench:
        if lu.target_lineup(spots, [*start, k], idle, slots) is not None:
            start.append(k)
    if not start:
        return []
    # An idle starter whose spot nobody needs stays where they are: benching them gains nothing.
    leave = set(idle)
    for k in sorted(idle):
        if lu.target_lineup(spots, start, leave - {k}, slots) is not None:
            leave.discard(k)
    target = lu.target_lineup(spots, start, leave, slots)
    groups = lu.lineup_steps(spots, target, slots) if target is not None else None
    found = []
    for steps in groups or []:
        moved = {k for s in steps for k in (s.player, s.swapped) if k is not None}
        came = [k for k in start if k in moved]
        if not came:
            continue
        went = sorted(k for k in leave if k in moved)
        times = [t for k in moved if (t := tip(k)) is not None]
        kind = IDLE if went else EMPTY
        # The item is the spot, whoever would fill it: another choice later is the same item.
        what = ",".join(map(str, went)) if went else steps[0].to_slot
        found.append(
            {
                "key": f"{kind}:{what}",
                "kind": kind,
                "start": came,
                "sit": went,
                "out": [k for k in went if out(k)],
                "steps": [
                    {
                        "player": s.player,
                        "from_slot": s.from_slot,
                        "to_slot": s.to_slot,
                        "with": s.swapped,
                    }
                    for s in steps
                ],
                "today": True,
                "tip": min(times).isoformat() if times else None,
            }
        )
    return found


def start_of(
    lineup: Mapping[str, Any],
    today: date,
    now: datetime,
    tips: Mapping[str, str] | None,
    teams: Collection[str] | None,
    player: int,
    drop: int | None = None,
) -> dict[str, Any] | None:
    """The change that starts ``player`` from the bench today, None when no spot takes them: an
    empty one, or one whose starter is out or has no game; no healthy starter with a game is ever
    benched (#565). With ``drop``, as it would be once that player is gone and ``player`` is back
    on the bench: what an approval names before anything is clicked."""
    if drop is not None:
        days = []
        for d in lineup["days"]:
            if d["date"] == today.isoformat() and d["yahoo"] is not None:
                slots = [x for x in d["yahoo"]["slots"] if x["player"] not in (drop, player)]
                slots.append({"slot": lu.BENCH, "player": player})
                d = {
                    **d,
                    "yahoo": {**d["yahoo"], "slots": slots},
                    "playing": sorted({*d["playing"], player}),
                }
            days.append(d)
        lineup = {**lineup, "days": days}
    return next(iter(_spots(lineup, today, now, tips, teams, (), {}, only=player)), None)


# --------------------------------------------------------------------------- the words
def _hhmm(raw: str) -> str:
    return f"{datetime.fromisoformat(raw).astimezone(CENTRAL):%H:%M}"


def _who(players: Mapping[str, Mapping[str, Any]], k: int, team: bool = True) -> str:
    p = players.get(str(k)) or {}
    name = str(p.get("name") or f"player {k}")
    return f"{name} ({p['nba_team']})" if team and p.get("nba_team") else name


def line(item: Mapping[str, Any], players: Mapping[str, Mapping[str, Any]], today: date) -> str:
    """One item as the pushes list it."""
    if item["kind"] == IL:
        who = _who(players, item["player"])
        return (
            f"- {who} is {item['status']} and fits your open {item['slot']} slot:"
            " moving them there frees a roster spot"
        )
    if item["kind"] == CLEARED:
        who, status = _who(players, item["player"]), item["status"]
        text = (
            f"- {who} is healthy and still on {item['slot']}: activate them"
            if status in HEALTHY
            else f"- {who} is {status}, which no longer fits {item['slot']}: activate them"
        )
        if item.get("made"):
            text += (
                f", but look at your roster first: a drop for them may already be made"
                f" ({item['made']})"
            )
        elif item["drop"] is None:
            text += ", a roster spot is open"
        elif item["drop"] == item["player"]:
            text += " or drop them (the model would drop them)"
        else:
            text += f" and drop {_who(players, item['drop'])} (the model's choice)"
        text += _next(item, today)
        return f"{text} No add goes through until then."
    parts = []
    for s in item["steps"]:
        for_ = f" for {_who(players, s['with'])}" if s["with"] is not None else ""
        if s["to_slot"] == lu.BENCH:
            parts.append(f"bench {_who(players, s['player'])}")
        else:
            verb = "start" if s["from_slot"] == lu.BENCH else "move"
            parts.append(f"{verb} {_who(players, s['player'])} in {s['to_slot']}{for_}")
    why = [
        f"{_who(players, k, False)} is out"
        if k in item["out"]
        else f"{_who(players, k, False)} has no game today"
        for k in item["sit"]
    ]
    head = ", ".join(why) if why else "A starting spot is empty"
    tip = f" Before {_hhmm(item['tip'])}." if item["tip"] else ""
    return f"- {head}: {', then '.join(parts)}.{tip}"


def _next(item: Mapping[str, Any], today: date) -> str:
    if item["next"] is None:
        return ". No game in the next week."
    day = date.fromisoformat(item["next"])
    when = "today" if day == today else f"{day:%a %b} {day.day}"
    at = f" at {_hhmm(item['tip'])}" if item["tip"] else ""
    return f". Next game {when}{at}."


def assumed(
    comebacks: Sequence[Mapping[str, Any]],
    players: Mapping[str, Mapping[str, Any]],
    today: date,
) -> list[str]:
    """What the moves listed below the items already count as made: each player back from a held
    slot this week, and the drop that goes with them."""
    out = []
    for c in comebacks:
        day = date.fromisoformat(str(c["from"]))
        when = "" if day <= today else f" on {day:%a}"
        who, back = _who(players, c["player"]), f"back from {c['slot']}{when}"
        out.append(
            f"- The moves below count {who} dropped once {back}"
            if c["drop"] == c["player"]
            else f"- The moves below count {who} {back} and {_who(players, c['drop'])} dropped"
        )
    return out


def title(found: Sequence[Mapping[str, Any]], players: Mapping[str, Mapping[str, Any]]) -> str:
    """The warning's title, read on a lock screen: the first item, and how many more."""
    x = found[0]
    if x["kind"] == CLEARED:
        when = f" at {_hhmm(x['tip'])}" if x["tip"] else ""
        text = f"{_who(players, x['player'], False)} is still on {x['slot']}: game today{when}"
    else:
        names = ", ".join(_who(players, k, False) for k in x["start"])
        if x["sit"]:
            gone = _who(players, x["sit"][0], False)
            why = f"{gone} is out" if x["sit"][0] in x["out"] else f"{gone} has no game today"
        else:
            why = "Empty starting spot"
        text = f"{why}: start {names}"
    return text + (f" (and {len(found) - 1} more)" if len(found) > 1 else "")


def warning(
    found: Sequence[Mapping[str, Any]],
    players: Mapping[str, Mapping[str, Any]],
    today: date,
    read_at: str | None,
) -> tuple[str, str]:
    """The push of the items that cost a game today: title and text."""
    lines = [line(x, players, today) for x in found]
    read = f"Roster as read {_hhmm(read_at)}. " if read_at else ""
    lines += ["", f"{read}Nothing was clicked: these are yours to make."]
    return title(found, players), "\n".join(lines) + "\n"


# --------------------------------------------------------------------------- the day file
class WarnSent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    key: str = Field(max_length=200)
    stage: Literal["seen", "tip"]


class WarnRun(BaseModel):
    """One warning push, as the routine logs it: only one that went out counts as sent."""

    model_config = ConfigDict(extra="forbid")
    at: datetime
    outcome: Literal["pushed", "failed"]
    reason: str | None = Field(default=None, max_length=600)
    items: list[WarnSent] = Field(min_length=1, max_length=40)


def day_path(data_dir: Path, day: date) -> Path:
    return data_dir.joinpath(*DAY_DIR) / f"{day.isoformat()}.json"


def read_day(data_dir: Path, day: date) -> dict[str, Any]:
    """The day file: ``sent``, when each item was pushed at each stage, and every ``attempts``."""
    try:
        body = json.loads(day_path(data_dir, day).read_text())
    except (OSError, ValueError):
        body = None
    if not isinstance(body, dict) or not isinstance(body.get("sent"), dict):
        return {"date": day.isoformat(), "sent": {}, "attempts": []}
    return body


def record(data_dir: Path, day: date, run: WarnRun) -> dict[str, Any]:
    """``run`` on the day file, written whole to a temporary file and moved into place."""
    path = day_path(data_dir, day)
    with _lock:
        body = read_day(data_dir, day)
        body["attempts"].append(run.model_dump(mode="json"))
        if run.outcome == "pushed":
            for x in run.items:
                body["sent"].setdefault(x.key, {})[x.stage] = run.at.isoformat()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(body, indent=1) + "\n")
        os.replace(tmp, path)
    return body


def due(
    found: Sequence[Mapping[str, Any]], sent: Mapping[str, Mapping[str, str]], now: datetime
) -> list[tuple[Mapping[str, Any], str]]:
    """The items to push now, each with its stage. ``seen``: never pushed today. ``tip``: inside
    the last hour before the tip-off, once, and half an hour or more after the first push. One
    first seen inside that hour gets the one push."""
    out = []
    for x in found:
        if not x["today"]:
            continue
        had = sent.get(x["key"]) or {}
        tip = datetime.fromisoformat(x["tip"]) if x["tip"] else None
        if TIP in had:
            continue
        if tip is not None and now >= tip - LAST_LEAD:
            if SEEN not in had or now - datetime.fromisoformat(had[SEEN]) >= APART:
                out.append((x, TIP))
        elif SEEN not in had:
            out.append((x, SEEN))
    return out
