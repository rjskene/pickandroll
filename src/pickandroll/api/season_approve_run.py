"""An approval of the private league from the roster to the click and back (#565): what is asked,
what the approval page shows, the steps an approved request serves the extension, the runs its log
takes, and what became of it. The store and its refusals are ``season_approvals``.

The click is the comeback chain the public leagues use (#318): the drop, then the player to the
bench. Two things differ. There is no Start Active Players press, which would write over the
lineups the user set for the rest of the week; instead the player alone is started today, in an
empty spot or for a starter who is out or has no game. And nothing here is served without an
approved request's id: every route the public leagues use still answers that the private league is
never touched."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime
from typing import Any

from fastapi import HTTPException

from ..season import lineup as lu
from ..season import moves as mv
from ..sources import schedule as nba_schedule
from ..sources.yahoo import public
from . import season_approvals as ap
from . import season_autopilot as auto
from . import season_moves, season_obvious
from .season_pretip import CENTRAL

TRIGGER = "routine_approved"
FRAGMENT = "pickandroll-lineup-approved"
#: The outcomes of a drop that is made, or may be.
MADE = ("dropped", "unconfirmed")
_ID = re.compile(r"^[0-9a-f]{8}$")


@dataclass(frozen=True)
class Table:
    """The private league now: its Lineup view, the day's tip-offs and who can be dropped."""

    league: str
    today: date
    now: datetime
    lineup: Mapping[str, Any]
    items: Sequence[Mapping[str, Any]]
    tips: Mapping[str, str] | None
    teams: set[str] | None
    untimed: set[str]
    active: frozenset[int]
    protected: frozenset[int] | None
    #: The names today's requests were made with: a player dropped since is on no roster.
    named: Mapping[str, Mapping[str, Any]]

    @property
    def players(self) -> Mapping[str, Mapping[str, Any]]:
        return {**self.named, **self.lineup["players"]}

    @property
    def day(self) -> Mapping[str, Any] | None:
        return next((d for d in self.lineup["days"] if d["date"] == self.today.isoformat()), None)

    @property
    def yahoo(self) -> dict[int, str]:
        """Each player's slot on Yahoo's lineup of today as read, empty when it is not read."""
        day = self.day
        read = (day or {}).get("yahoo") or {}
        return {x["player"]: x["slot"] for x in read.get("slots") or ()}

    def alert(self, player: int) -> Mapping[str, Any] | None:
        return next(
            (a for a in self.lineup["alerts"] if a["kind"] == "cleared" and a["player"] == player),
            None,
        )

    def tip(self, player: int) -> datetime | None:
        return auto.tip_at(self.tips, (self.players.get(str(player)) or {}).get("nba_team"))

    def droppable(self, player: int) -> bool:
        """Whether ``player`` can be dropped now: active, not protected, and no game of theirs
        begun or at a time nobody knows."""
        team = (self.players.get(str(player)) or {}).get("nba_team")
        tip = self.tip(player)
        return (
            self.protected is not None
            and player in self.active
            and player not in self.protected
            and team not in self.untimed
            and (tip is None or tip > self.now)
        )

    def seen(self, player: int) -> ap.Now:
        """What the last read shows of ``player``, for the request's own check."""
        alert, slot = self.alert(player), self.yahoo.get(player)
        if slot is not None and slot.upper() not in lu.HELD_SLOTS:
            alert = None  # moved by hand since the roster was read
        elif alert is not None:
            slot = alert["slot"]
        status = (
            alert["status"]
            if alert is not None
            else (self.players.get(str(player)) or {}).get("status")
        )
        active = {k for k in self.active if self.droppable(k)}
        return ap.Now(slot=slot, status=status, active=active)


def table(service: Any, league: str) -> Table:
    found, lineup = service._obvious(league)
    now = service.clock()
    today = service.nba_day()
    folder = service.schedule_dir()
    shown = {
        x["player"]: x["slot"]
        for d in lineup["days"]
        if d["date"] == today.isoformat() and d["yahoo"]
        for x in d["yahoo"]["slots"]
    }
    active = {k for k, _ in service._built(league, None).as_read.roster}
    if shown:
        # The page of today is as new as the roster or newer: gone from it, or in a held slot,
        # is not there to drop.
        active &= {k for k, slot in shown.items() if slot.upper() not in lu.HELD_SLOTS}
    protected = service._comeback_protected(league, today)
    teams = nba_schedule.load_teams(today, folder)
    return Table(
        league=league,
        today=today,
        now=now,
        lineup=lineup,
        items=found,
        tips=nba_schedule.load_tips(today, folder),
        teams=None if teams is None else set(teams),
        untimed=set(nba_schedule.without_tip(today, folder)),
        active=frozenset(active),
        protected=None if protected is None else frozenset(protected),
        named=_names(ap.read_day(service.data_dir, today), league),
    )


def _names(requests: Sequence[Mapping[str, Any]], league: str) -> dict[str, Mapping[str, Any]]:
    return {k: v for r in requests if r["league"] == league for k, v in r["names"].items()}


def drops_made(service: Any, league: str) -> dict[int, str]:
    """The players whose comeback has a drop made today, or one whose answer was never read, by the
    log of the approved runs, each with the name of the player dropped. The log and not the
    request says so: the request may have failed or ended since."""
    today = service.nba_day()
    names = _names(ap.read_day(service.data_dir, today), league)
    return {
        int(str(x["entry"]).split(":")[1]): season_obvious._who(names, x["player"])
        for d, x in auto.runs(service.data_dir, league, auto.DROP)
        if d == today
        and x.get("trigger") == TRIGGER
        and x.get("outcome") in MADE
        and auto.is_comeback(x.get("entry"))
        and x.get("player") is not None
    }


# --------------------------------------------------------------------------- asking
def drops_for(service: Any, t: Table, player: int, first: int) -> list[int]:
    """The drops a request offers: the model's own (``first``), then the next two it would choose
    with the ones before them kept, on the three weeks (``moves.choose_activation``). One the
    season guard refuses ends the list, the first included; one that cannot be dropped now is left
    out."""
    built = service._built(t.league, None)
    p = built.as_read
    worth = season_moves.activation_worth(p, built.scorer)
    gain = worth(player, first) if worth is not None else None
    if gain is not None and gain < 0:
        return []  # the engine's fallback when the guard refuses every drop: the user is warned
    out = [first]
    while len(out) < ap.OPTIONS:
        kept = replace(p, kept=p.kept | {*out, player}, activation={})
        d = mv.choose_activation(kept, season_moves.three_value, worth).get(player)
        if d is None or d in out or d == player:
            break
        gain = worth(player, d) if worth is not None else None
        if gain is not None and gain < 0:
            break
        out.append(d)
    return [d for d in out if t.droppable(d)]


def check(service: Any) -> dict[str, Any]:
    """The routine's look: requests whose time is up closed, one asked for each comeback that
    costs a game today, the pushes to make and the approved requests to run. Off, it only says so."""
    league = service.private_league()
    out: dict[str, Any] = {"on": ap.approve_on(service.data_dir), "league": league}
    out |= {"push": [], "run": []}
    if league is None or not out["on"]:
        ap.idle(service.data_dir)
        return out
    today, now = service.nba_day(), service.clock()
    ap.expire(service.data_dir, today, now)
    t = table(service, league)
    stop = auto.stopped(service.data_dir)
    made = drops_made(service, league)
    # Under STOP an Approve is refused, so nothing is asked: the warning says it instead.
    for x in () if stop else t.items:
        # A comeback with no drop needs no approval: it is a lineup fix, not a transaction.
        if x["kind"] != season_obvious.CLEARED or not x["today"] or x["drop"] is None:
            continue
        if x["tip"] is None or t.yahoo.get(x["player"]) is None:
            continue
        drops = drops_for(service, t, x["player"], x["drop"])
        ap.ask(
            service.data_dir,
            today,
            now,
            league=league,
            player=x["player"],
            slot=x["slot"],
            status=x["status"],
            drops=drops,
            ends=datetime.fromisoformat(x["tip"]),
            made=x["player"] in made,
            names={
                k: {n: (t.players.get(str(k)) or {}).get(n) for n in ("name", "nba_team")}
                for k in (x["player"], *drops)
            },
        )
    requests = ap.read_day(service.data_dir, today)
    by_id = {r["id"]: r for r in requests}
    for rid, stage in ap.to_push(requests, now):
        if stop and stage in (ap.ASKED, ap.REMINDER):
            continue
        title, text = words(by_id[rid], stage, t)
        out["push"].append({"id": rid, "stage": stage, "title": title, "markdown": text})
    if not stop:
        team = service._base(league)[0].my_team_id
        out["run"] = [
            {"id": r["id"], "page": f"{public.team_url(league, team, today)}#{FRAGMENT}@{r['id']}"}
            for r in requests
            if r["state"] == ap.APPROVED and team is not None
        ]
    return out


# --------------------------------------------------------------------------- the words
def _name(t: Table, k: int, team: bool = False) -> str:
    return season_obvious._who(t.players, k, team)


def start_words(item: Mapping[str, Any] | None, t: Table, player: int) -> str:
    """What happens to the lineup today, as the page and the push name it."""
    if item is None:
        return "stays on your bench: no spot is empty or idle today"
    slot = next(s["to_slot"] for s in item["steps"] if s["player"] == player)
    sat = f" for {', '.join(_name(t, k) for k in item['sit'])}" if item["sit"] else ""
    return f"starts today in {slot}{sat}"


def _start(t: Table, player: int, drop: int | None) -> dict[str, Any] | None:
    return season_obvious.start_of(t.lineup, t.today, t.now, t.tips, t.teams, player, drop)


def words(r: Mapping[str, Any], stage: str, t: Table) -> tuple[str, str]:
    """A push's title and text. The codes are never in it: the approval page has them."""
    who, k = _name(t, r["player"]), r["player"]
    ends = f"{datetime.fromisoformat(r['ends_at']).astimezone(CENTRAL):%H:%M}"
    if stage in (ap.ASKED, ap.REMINDER):
        first = r["options"][0]["drop"]
        lines = [
            f"- Drop {_name(t, first, True)}, bring {_name(t, k, True)} back from {r['slot']}.",
            f"- {who} {start_words(_start(t, k, first), t, k)}.",
        ]
        if len(r["options"]) > 1:
            others = " or ".join(_name(t, o["drop"], True) for o in r["options"][1:])
            lines.append(f"- The page also offers to drop {others} instead.")
        lines += [
            "",
            f"To answer, open the app: Approvals. Until {ends}; no answer: nothing happens.",
        ]
        lead = "Last call" if stage == ap.REMINDER else "Approve?"
        title = f"{lead} {who} off {r['slot']}, {_name(t, first)} dropped (by {ends})"
        return title, "\n".join(lines) + "\n"
    drop = _name(t, r["drop"], True)
    if stage == ap.PARTIAL:
        return (
            f"{_name(t, r['drop'])} is dropped, {who} is still on {r['slot']}",
            (
                f"- {drop} was dropped, but {who} is not back yet: {r['partial']}\n"
                f"- The app tries again until {ends}. You can also move {who} yourself in Yahoo.\n"
                "- Nobody else is dropped.\n"
            ),
        )
    if r["state"] == ap.DONE:
        return f"Done: {who} is back", f"- {drop} was dropped, {r['reason']}.\n"
    why = r["reason"] or "no run finished before the game began"
    if r["partial"]:
        return (
            f"{who} is still on {r['slot']}: move {who} yourself",
            f"- {drop} was dropped, but {who} did not come back: {why}\n- The app has stopped trying.\n",
        )
    return (
        f"Not done: {who} is still on {r['slot']}",
        f"- The app could not confirm a drop: {why}\n- Check your roster in Yahoo before you do it yourself.\n",
    )


# --------------------------------------------------------------------------- the page
def view(service: Any) -> dict[str, Any]:
    """The approval page: today's requests, newest first, each with its choices; the codes of an
    open one only. Reading it answers nothing."""
    league = service.private_league()
    on = ap.approve_on(service.data_dir)
    out: dict[str, Any] = {"on": on, "stop": auto.stopped(service.data_dir), "requests": []}
    if league is None or not on:
        return out
    today, now = service.nba_day(), service.clock()
    requests = [r for r in ap.read_day(service.data_dir, today) if r["league"] == league]
    if not requests:
        return out
    t = table(service, league)
    for r in reversed(requests):
        # Shown as over at its end, whether or not a routine has closed it yet.
        is_open = r["state"] == ap.OPEN and not ap.ended(r, now)
        over = r["state"] == ap.OPEN and not is_open
        out["requests"].append(
            {
                "id": r["id"],
                "state": ap.EXPIRED if over else r["state"],
                "player": _name(t, r["player"], True),
                "slot": r["slot"],
                "ends_at": r["ends_at"],
                "answered_at": r["answered_at"],
                "drop": None if r["drop"] is None else _name(t, r["drop"], True),
                "partial": r["partial"],
                "reason": r["reason"],
                "skip": r["skip"] if is_open else None,
                "options": [
                    {
                        "drop": _name(t, o["drop"], True),
                        "start": start_words(_start(t, r["player"], o["drop"]), t, r["player"]),
                        "code": o["code"],
                    }
                    for o in (r["options"] if is_open else ())
                ],
            }
        )
    return out


def answer(service: Any, rid: str, word: str, code: str) -> dict[str, Any]:
    """The user's answer, on the roster as last read. The run reads the page again before it
    clicks anything."""
    league = service.private_league()
    today = service.nba_day()
    if league is None:
        raise ap.Refusal("no private league")
    r = ap.find(service.data_dir, today, rid)
    seen = table(service, league).seen(r["player"])
    ap.answer(
        service.data_dir,
        today,
        service.clock(),
        rid,
        word,
        code,
        seen,
        auto.stopped(service.data_dir),
    )
    return view(service)


# --------------------------------------------------------------------------- the steps
def _landed(service: Any, r: Mapping[str, Any], today: date) -> dict[str, Any] | None:
    """The request's own drop on the log, its move still to make; None when it made none."""
    return next(
        (
            p
            for p in auto.comeback_pending(service.data_dir, r["league"], today)
            if p["player"] == r["player"] and p["drop"] == r["drop"] and _since(p["at"], r)
        ),
        None,
    )


def _since(at: Any, r: Mapping[str, Any]) -> bool:
    when = auto._at(at)
    # The log keeps whole seconds: the second the answer fell in counts.
    return when is not None and when >= datetime.fromisoformat(r["answered_at"]).replace(
        microsecond=0
    )


def _moved(service: Any, r: Mapping[str, Any], t: Table, landed: bool) -> bool:
    """Whether the player is off the held slot: the log's own move, or, its log lost, the page
    itself after the drop landed."""
    slot = t.yahoo.get(r["player"])
    if landed and slot is not None and slot.upper() not in lu.HELD_SLOTS:
        return True
    move = auto.comeback_moves(service.data_dir, r["league"]).get(r["player"])
    return move is not None and move["drop"] == r["drop"] and _since(move["at"], r)


def no_steps(service: Any, league: str, today: date) -> dict[str, Any]:
    """An answer of ``lineup/steps`` (#170) with nothing to do: today's page of the private league,
    every key the extension reads there."""
    team = service._base(league)[0].my_team_id
    return {
        "league": league,
        "team": team,
        "date": today.isoformat(),
        "page": public.team_url(league, team, today) if team is not None else None,
        "mode": "off",
        "stop": auto.stopped(service.data_dir),
        "open": False,
        "reason": None,
        "read": None,
        "steps": [],
        "skipped": [],
        "target": {},
        "games": None,
        "tips": False,
        "slots": [],
        "yahoo": {},
        "live": None,
        "returns": [],
        "comebacks": [],
        "drop_page": public.drop_url(league, team) if team is not None else None,
        "back": public.team_url(league, team) if team is not None else None,
    }


def steps(service: Any, league: str, rid: str, day: date | None = None) -> dict[str, Any]:
    """The steps of approved request ``rid``, in the form ``lineup/steps`` serves (#170): its drop
    or its move under ``comebacks``, then the change that starts the player under ``steps``, and
    nothing else. Anything that does not hold now answers no step and says why."""
    today, now = service.nba_day(), service.clock()
    out = {**no_steps(service, league, today), "approval": rid}
    team, stop = out["team"], out["stop"]
    try:
        if league != service.private_league() or not _ID.match(rid):
            raise ap.Refusal("no such request today", 404)
        if team is None:
            raise ap.Refusal("no team of mine in this league")
        if day is not None and day != today:
            raise ap.Refusal("an approval is for today's page only")
        r = ap.approved(service.data_dir, today, now, rid, league, stop)
    except ap.Refusal as no:
        return {**out, "reason": no.reason}
    t = table(service, league)
    read = (t.day or {}).get("yahoo")
    out |= {"mode": "live", "live": {"ok": True, "reason": None}, "tips": t.tips is not None}
    if read is None:
        return {**out, "reason": "Yahoo's lineup for the day is not read"}
    out |= {
        "open": True,
        "read": {"at": read["read_at"], "page": read["page"]},
        "slots": list(t.lineup["slots"]),
        "yahoo": {str(k): slot for k, slot in t.yahoo.items()},
    }
    player, drop = r["player"], r["drop"]
    landed = _landed(service, r, today)
    if _moved(service, r, t, landed is not None):
        return _start_step(t, player, out)
    why = ap.problem(r, None if landed is not None else drop, t.seen(player))
    if why is not None:
        return {**out, "reason": why}
    alert = {"player": player, "slot": r["slot"], "status": r["status"], "drop": drop}
    stage, why = auto.comeback_stage(
        alert,
        landed,
        (t.tip(player), t.tip(drop)),
        now,
        {"protected": t.protected or frozenset()},
        t.tips is not None,
        out["yahoo"],
        auto._at(read["read_at"]),
    )
    if stage is None:
        return {**out, "reason": why}
    tip = t.tip(player)
    out["comebacks"] = [
        {
            **alert,
            "tip": tip.isoformat() if tip is not None else None,
            "entry": auto.comeback_entry(player),
            "stage": stage,
        }
    ]
    return out


def _start_step(t: Table, player: int, out: dict[str, Any]) -> dict[str, Any]:
    """``out`` with the change that starts ``player``, who is back on the bench."""
    item = _start(t, player, None)
    if item is None:
        return {**out, "reason": "no spot is empty or idle today: the player stays on the bench"}
    out["steps"] = [{**s, "tip": item["tip"], "group": 0} for s in item["steps"]]
    out["target"] = target_of(t, item["steps"])
    return out


def target_of(t: Table, moves: Sequence[Mapping[str, Any]]) -> dict[str, str]:
    """The slot each player ``moves`` touch is in after them, where it is not the one read."""
    slots = dict(t.yahoo)
    for s in moves:
        slots[s["player"]] = s["to_slot"]
        if s["with"] is not None:
            slots[s["with"]] = s["from_slot"]
    return {str(k): slot for k, slot in slots.items() if slot != t.yahoo.get(k)}


# --------------------------------------------------------------------------- the runs logged
def _append(service: Any, league: str, run: Any, key: str) -> dict[str, Any]:
    now = service.clock()
    record = {
        "at": now.isoformat(timespec="seconds"),
        **run.model_dump(mode="json", by_alias=True),
    }
    try:
        auto.append_run(service.data_dir, league, record, service.nba_day(), key)
    except auto.LogError as exc:
        raise HTTPException(409, str(exc)) from exc
    return record


def _answered(service: Any, league: str) -> list[dict[str, Any]]:
    if league != service.private_league():
        raise HTTPException(409, "an approval is the private league's only")
    return [
        r
        for r in ap.read_day(service.data_dir, service.nba_day())
        if r["league"] == league and r["drop"] is not None
    ]


def log_drop(service: Any, league: str, run: auto.DropRun) -> dict[str, Any]:
    """The drop run of an approval. One that landed is always taken when a request approved that
    drop, STOP or not and whatever its state by now: the record is what stops a second one."""
    mine = [
        r
        for r in _answered(service, league)
        if run.entry == auto.comeback_entry(r["player"]) and run.player == r["drop"]
    ]
    if not mine and run.outcome != "stopped":
        raise HTTPException(409, "no approved request names this drop")
    if run.mode != "live" or run.outcome == "would_drop":
        raise HTTPException(409, "an approval runs live or says why not")
    return _append(service, league, run, auto.DROP)


def log_lineup(service: Any, league: str, run: auto.LineupRun) -> dict[str, Any]:
    """The lineup page's run of an approval, by the request id in its ``slate``."""
    mine = next((r for r in _answered(service, league) if r["id"] == run.slate), None)
    if mine is None:
        raise HTTPException(409, "no approved request of today has this id")
    if run.mode != "live" or run.outcome == "would_set":
        raise HTTPException(409, "an approval runs live or says why not")
    return _append(service, league, run, auto.LINEUP)


# --------------------------------------------------------------------------- what became of it
def settle(service: Any, rid: str) -> dict[str, Any]:
    """What the run of ``rid`` did, from the logs it left: done once the player is off the held
    slot; still approved, for another run, when the drop landed without them or nothing was
    clicked; failed on Yahoo's refusal of the drop; changed when the roster no longer fits."""
    today, now = service.nba_day(), service.clock()
    r = ap.find(service.data_dir, today, rid)
    league = r["league"]
    if r["state"] != ap.APPROVED:
        return {"id": rid, "state": r["state"]}
    drops = [
        x
        for d, x in auto.runs(service.data_dir, league, auto.DROP)
        if d == today
        and x.get("trigger") == TRIGGER
        and x.get("entry") == auto.comeback_entry(r["player"])
        and x.get("player") == r["drop"]
        and _since(x.get("at"), r)
    ]
    lineups = [
        x
        for d, x in auto.lineup_runs(service.data_dir, league)
        if d == today and x.get("trigger") == TRIGGER and x.get("slate") == rid
    ]
    last = drops[-1] if drops else None
    t = table(service, league)
    # An unread answer to the drop counts once the page no longer shows the player dropped.
    gone = bool(t.yahoo) and r["drop"] not in t.yahoo
    landed = any(
        x["outcome"] == "dropped" or (x["outcome"] == "unconfirmed" and gone) for x in drops
    )
    said = _why(lineups[-1]) if lineups else None
    if auto.stopped(service.data_dir):
        said = "STOP is on"
    if _moved(service, r, t, landed):
        done = _set_start(lineups, r["player"])
        who = _name(t, r["player"])
        text = (
            f"{who} is back and starts today in {done}"
            if done
            else f"{who} is back on your bench"
            + (f" and not started: {said}" if _start(t, r["player"], None) else "")
        )
        out = ap.finish(service.data_dir, today, now, rid, ap.DONE, text)
    elif landed:
        out = ap.attempt(
            service.data_dir, today, now, rid, said or "the move back did not run", True
        )
    elif last is not None and last["outcome"] == "failed":
        out = ap.finish(service.data_dir, today, now, rid, ap.FAILED, _why(last))
    else:
        why = ap.problem(r, r["drop"], t.seen(r["player"]))
        if why is not None and last is None:
            out = ap.finish(service.data_dir, today, now, rid, ap.CHANGED, why)
        else:
            reason = (_why(last) if last else None) or said or "Yahoo's page did not answer"
            out = ap.attempt(service.data_dir, today, now, rid, reason, False)
    return {"id": rid, "state": out["state"]}


def _why(run: Mapping[str, Any]) -> str | None:
    said = [run.get("message"), run.get("reason")]
    said += [s.get("message") or s.get("reason") for s in run.get("steps") or ()]
    text = next((str(x) for x in said if x), None)
    return None if text is None else text[:300]


def _set_start(lineups: Sequence[Mapping[str, Any]], player: int) -> str | None:
    for run in reversed(lineups):
        for s in run.get("steps") or ():
            if s["player"] == player and s["kind"] == "swap" and s["outcome"] == "set":
                return str(s["to_slot"])
    return None
