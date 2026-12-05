"""The simulated league (#172, PR 1): weeks scored on simulated totals, standings by category
win-loss-tie, the playoff bracket and the title.

A week is scored as the record scores a real one (``season.scorecard``): percentages from the
makes and attempts to Yahoo's three decimals, the lower turnovers winning, a tie half. The
standings order teams by win percentage and then by the tiebreak, parameterised because the
settings page does not print the regular season's: total category wins, then head to head (a
points league's: points for, then head to head, PR D4c: its category wins are its wins). A
categories league counts one win per matchup by default; one that counts every category (the
format PR, ``LeagueSpec.h2h``) orders its teams by the category percentage instead, then head to
head (:data:`TIEBREAK_EACH`). The playoffs are the same bracket play in either format. The
bracket seeds the top ``playoff_teams`` with ``byes`` byes, reseeds each round (best against
worst) or plays the fixed bracket when the league does not reseed, and a playoff tie sends the
higher seed through. The bracket's rules come from the settings page (PR 2a):
:meth:`LeagueSpec.from_settings` refuses to build a spec before the page has been read for them,
so no run trusts a bracket it has assumed. A round's matchups on its first morning are
:func:`round_pairs` (PR bracket): the season's own calls on the weeks finished before it, which a
seat reads its bracket opponent from. Pure: pairings, weeks and totals come in from the league
state and the world.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from .engine import EACH_CATEGORY, FPTS, ONE_WIN, PCT, SeasonSettings, total, won

#: The tiebreak order the standings apply after win percentage.
TIEBREAK = ("category_wins", "head_to_head")
#: A points league's (#172, PR D4c): its category wins are its wins again, so a tie on win
#: percentage would fall to head to head and then to the team's number; points for decides
#: first, the quantity a points league's standings page prints.
TIEBREAK_POINTS = ("points_for", "head_to_head")
#: A league that counts every category's (#172, the format PR): ordered by the category
#: percentage, a tie falls to head to head (the weeks' results between the tied teams), then to
#: the team's number. A working default: a league may break a tie otherwise.
TIEBREAK_EACH = ("head_to_head",)
#: The playoff tie-breakers the settings page prints, by the rule the bracket plays.
TIEBREAKS: Mapping[str, str] = {"higher seed wins": "higher_seed"}
Totals = Mapping[str, float]


class BracketUnread(ValueError):
    """The settings page has not been read for the bracket's rules, or prints a rule the
    simulator does not play: no spec is built, so no run writes playoff odds on an assumed
    bracket."""


@dataclass(frozen=True)
class LeagueSpec:
    """A league as the simulator plays it: ``pairings`` week number to the matchups (team id
    pairs), ``playoff_weeks`` the weeks the rounds are played in order, ``cats`` the categories
    (a points league names none and carries ``points``, the weights a line's stats score at)."""

    teams: tuple[int, ...]
    pairings: Mapping[int, tuple[tuple[int, int], ...]]
    playoff_weeks: tuple[int, ...]
    cats: tuple[str, ...]
    scoring: str = "categories"
    points: Mapping[str, float] | None = None
    playoff_teams: int = 6
    byes: int = 2
    tiebreak: tuple[str, ...] = TIEBREAK
    #: Whether each round pairs the best remaining seed against the worst (Yahoo's "Playoff
    #: Reseeding: Yes"); else the fixed bracket is played out.
    reseed: bool = True
    #: The playoff tie-breaker the bracket plays, a value of :data:`TIEBREAKS`.
    playoff_tiebreak: str = "higher_seed"
    #: A categories league's head-to-head format (the format PR, ``season.state``'s words):
    #: ``one_win``, the standings count a week's result; ``each_category``, each category's.
    #: A points league's week is one result, and it holds the default.
    h2h: str = ONE_WIN

    @property
    def regular_weeks(self) -> tuple[int, ...]:
        return tuple(sorted(self.pairings))

    @property
    def rounds(self) -> int:
        return math.ceil(math.log2(self.playoff_teams)) if self.playoff_teams > 1 else 0

    @classmethod
    def from_settings(
        cls,
        settings: SeasonSettings,
        teams: Sequence[int],
        pairings: Mapping[int, Sequence[tuple[int, int]]],
        tiebreak: tuple[str, ...] = TIEBREAK,
    ) -> LeagueSpec:
        """The spec of a league as read: scoring, categories or points, the playoff teams and
        weeks, byes as the bracket needs them (``2 ** rounds - playoff_teams``), and the
        bracket's rules from the settings page. Refuses (:class:`BracketUnread`) a league whose
        settings page has not been read for the playoff tie-breaker and reseeding, one with
        divisions (not played), a tie-breaker not in :data:`TIEBREAKS`, or playoff weeks that
        do not make a bracket of the playoff teams. The head-to-head format is not read: the
        spec holds the default, one win per matchup, whatever ``settings.h2h`` says, and the
        ``tiebreak`` the caller passes; a replay's league names its own format (``replay
        --h2h``, the format PR)."""
        unread = [
            k for k in ("playoff_tiebreak", "playoff_reseeding") if getattr(settings, k) is None
        ]
        if settings.divisions is None:
            unread.append("divisions")
        if unread:
            raise BracketUnread(f"the settings page has not been read for {', '.join(unread)}")
        if settings.divisions:
            raise BracketUnread("a league with divisions is not played")
        rule = TIEBREAKS.get((settings.playoff_tiebreak or "").strip().lower())
        if rule is None:
            raise BracketUnread(f"playoff tie-breaker {settings.playoff_tiebreak!r} is not played")
        if not settings.playoff_teams or settings.playoff_teams < 2:
            raise BracketUnread("the playoff teams are not known")
        weeks = tuple(settings.playoff_weeks)
        rounds = math.ceil(math.log2(settings.playoff_teams))
        if len(weeks) != rounds:
            raise BracketUnread(
                f"{settings.playoff_teams} playoff teams need {rounds} weeks, "
                f"the settings page names {len(weeks)}"
            )
        return cls(
            teams=tuple(teams),
            pairings={int(w): tuple((int(a), int(b)) for a, b in ps) for w, ps in pairings.items()},
            playoff_weeks=weeks,
            cats=tuple(settings.cats),
            scoring=settings.scoring,
            points=dict(settings.points) if settings.points else None,
            playoff_teams=int(settings.playoff_teams),
            byes=2**rounds - int(settings.playoff_teams),
            tiebreak=tiebreak,
            reseed=bool(settings.playoff_reseeding),
            playoff_tiebreak=rule,
        )


def fpts(totals: Totals, points: Mapping[str, float]) -> float:
    return sum(float(totals.get(stat, 0.0)) * w for stat, w in points.items())


@dataclass(frozen=True)
class WeekResult:
    """One team's week: categories won, lost and tied (a points league: 1-0-0 or 0-1-0 or
    0-0-1 on the points), and each category's outcome, a tie half; in a points league the
    team's fantasy points that week (``points_for``, PR D4c; 0 in a categories league)."""

    won: float
    lost: float
    tied: float
    cats: Mapping[str, float] = field(default_factory=dict)
    points_for: float = 0.0

    @property
    def outcome(self) -> str:
        if self.won > self.lost:
            return "W"
        if self.won < self.lost:
            return "L"
        return "T"

    @property
    def category_wins(self) -> float:
        return self.won + 0.5 * self.tied


def week_result(mine: Totals, theirs: Totals, spec: LeagueSpec) -> WeekResult:
    """My week against theirs, scored as the record scores a real one."""
    if spec.scoring == "points":
        a, b = fpts(mine, spec.points or {}), fpts(theirs, spec.points or {})
        w = 1.0 if a > b else 0.0 if a < b else 0.5
        return WeekResult(float(w == 1.0), float(w == 0.0), float(w == 0.5), {FPTS: w}, a)
    cats: dict[str, float] = {}
    for cat in spec.cats:
        a = total(mine, cat) if cat in PCT else float(mine.get(cat, 0.0))
        b = total(theirs, cat) if cat in PCT else float(theirs.get(cat, 0.0))
        w = won(cat, a, b)
        cats[cat] = 0.5 if w is None else w
    return WeekResult(
        sum(1.0 for w in cats.values() if w == 1.0),
        sum(1.0 for w in cats.values() if w == 0.0),
        sum(1.0 for w in cats.values() if w == 0.5),
        cats,
    )


def week_results(
    pairs: Sequence[tuple[int, int]], totals: Mapping[int, Totals], spec: LeagueSpec
) -> dict[int, WeekResult]:
    """Every team's result in one week from the week's pairs and totals; a team without a
    pair (a bye) has none."""
    out: dict[int, WeekResult] = {}
    for a, b in pairs:
        ta, tb = totals.get(a, {}), totals.get(b, {})
        out[a] = week_result(ta, tb, spec)
        out[b] = week_result(tb, ta, spec)
    return out


@dataclass(frozen=True)
class Standing:
    team: int
    wins: int
    losses: int
    ties: int
    category_wins: float
    rank: int = 0
    #: A points league's points for over the regular weeks (PR D4c; 0 in a categories league).
    points_for: float = 0.0

    @property
    def pct(self) -> float:
        n = self.wins + self.losses + self.ties
        return (self.wins + 0.5 * self.ties) / n if n else 0.0


def _h2h(
    a: int,
    b: int,
    results: Mapping[int, Mapping[int, WeekResult]],
    pairs: Mapping[int, Sequence[tuple[int, int]]],
) -> float:
    """``a``'s wins (a tie half) over ``b`` in their meetings."""
    score = 0.0
    for week, ps in pairs.items():
        if (a, b) in ps or (b, a) in ps:
            r = results[week].get(a)
            if r is not None:
                score += {"W": 1.0, "T": 0.5, "L": 0.0}[r.outcome]
    return score


def each_category(spec: LeagueSpec) -> bool:
    """Whether ``spec``'s standings count every category: a categories league of that format."""
    return spec.scoring != "points" and spec.h2h == EACH_CATEGORY


def standings(results: Mapping[int, Mapping[int, WeekResult]], spec: LeagueSpec) -> list[Standing]:
    """The teams ranked after the regular weeks in ``results`` (week to team to result): by win
    percentage over the weeks' results, or in a league that counts every category by the category
    percentage (category wins, a tie half, over the categories played); then the tiebreak in
    ``spec.tiebreak`` order, then the team id. Each row keeps the weeks' results and the category
    wins in either format: only the order reads it."""
    rows: dict[int, Standing] = {}
    played: dict[int, float] = {}
    for team in spec.teams:
        w = l = t = 0
        cw = pf = n = 0.0
        for week in results:
            r = results[week].get(team)
            if r is None:
                continue
            w += r.outcome == "W"
            l += r.outcome == "L"
            t += r.outcome == "T"
            cw += r.category_wins
            pf += r.points_for
            n += r.won + r.lost + r.tied
        rows[team] = Standing(team, w, l, t, cw, points_for=pf)
        played[team] = n

    def first(s: Standing) -> float:
        if each_category(spec):
            return s.category_wins / played[s.team] if played[s.team] else 0.0
        return s.pct

    ordered = sorted(rows.values(), key=lambda s: (-first(s), s.team))
    # Break ties level by level: a group tied on everything before a level is ordered by it.
    keys: dict[int, list[float]] = {s.team: [-first(s)] for s in ordered}
    for level in spec.tiebreak:
        groups: dict[tuple[float, ...], list[Standing]] = {}
        for s in ordered:
            groups.setdefault(tuple(keys[s.team]), []).append(s)
        for group in groups.values():
            if len(group) < 2:
                for s in group:
                    keys[s.team].append(0.0)
                continue
            for s in group:
                if level == "category_wins":
                    keys[s.team].append(-s.category_wins)
                elif level == "points_for":
                    keys[s.team].append(-s.points_for)
                elif level == "head_to_head":
                    others = [o.team for o in group if o.team != s.team]
                    keys[s.team].append(
                        -sum(_h2h(s.team, o, results, spec.pairings) for o in others)
                    )
                else:
                    raise ValueError(f"unknown tiebreak {level!r}")
        ordered.sort(key=lambda s: (*keys[s.team], s.team))
    return [
        Standing(s.team, s.wins, s.losses, s.ties, s.category_wins, i + 1, s.points_for)
        for i, s in enumerate(ordered)
    ]


# --------------------------------------------------------------------------- playoffs
def bracket(seeds: Sequence[int], playoff_teams: int, byes: int) -> list[tuple[int, int]]:
    """The first round's pairs by seed number (1 the best): the ``byes`` top seeds sit out and
    the rest pair best against worst. ``byes`` must make the field a power of two."""
    rounds = math.ceil(math.log2(playoff_teams))
    if 2**rounds - playoff_teams != byes:
        raise ValueError(
            f"{playoff_teams} teams with {byes} byes is not a bracket of {rounds} rounds"
        )
    playing = list(range(byes + 1, playoff_teams + 1))
    return [(playing[i], playing[-1 - i]) for i in range(len(playing) // 2)]


def bracket_order(rounds: int) -> list[int]:
    """The seeds in fixed-bracket order for ``rounds`` rounds: neighbours meet in the first
    round (1 against the last, 2 against the second last, each in its own half), and the
    winners of neighbouring pairs meet next. ``[1, 8, 4, 5, 2, 7, 3, 6]`` for three rounds."""
    order = [1]
    for k in range(1, rounds + 1):
        size = 2**k
        order = [x for seed in order for x in (seed, size + 1 - seed)]
    return order


@dataclass(frozen=True)
class Playoffs:
    """``rounds`` lists each round's matchups as (higher seed, lower seed, winner's seed);
    ``seeds`` maps seed number to team; ``champion`` is the title's team."""

    seeds: Mapping[int, int]
    rounds: tuple[tuple[tuple[int, int, int], ...], ...]
    champion: int | None


def playoffs(
    seeds: Mapping[int, int],
    totals: Mapping[int, Mapping[int, Totals]],
    spec: LeagueSpec,
) -> Playoffs:
    """The bracket played out on ``totals`` (week to team to totals) over ``spec.playoff_weeks``,
    reseeded each round when the league reseeds, else along the fixed bracket, a tie going to
    the higher seed (the one playoff tie-breaker played)."""
    rounds_needed = spec.rounds
    weeks = spec.playoff_weeks[:rounds_needed]
    if len(weeks) < rounds_needed:
        raise ValueError(
            f"{rounds_needed} playoff rounds need {rounds_needed} weeks, {len(weeks)} given"
        )
    if spec.playoff_tiebreak not in TIEBREAKS.values():
        raise ValueError(f"playoff tie-breaker {spec.playoff_tiebreak!r} is not played")
    if 2**rounds_needed - spec.playoff_teams != spec.byes:
        raise ValueError(
            f"{spec.playoff_teams} teams with {spec.byes} byes is not a bracket of "
            f"{rounds_needed} rounds"
        )
    # The fixed bracket's slots: a seed past the field is a bye, its neighbour advances.
    slots: list[int | None] = [
        s if s <= spec.playoff_teams else None for s in bracket_order(rounds_needed)
    ]
    played: list[tuple[tuple[int, int, int], ...]] = []
    for i, week in enumerate(weeks):
        if spec.reseed and i > 0:
            alive = sorted(s for s in slots if s is not None)
            slots = [x for j in range(len(alive) // 2) for x in (alive[j], alive[-1 - j])]
        this: list[tuple[int, int, int]] = []
        survivors: list[int | None] = []
        for j in range(0, len(slots), 2):
            a, b = slots[j], slots[j + 1]
            if a is None or b is None:
                survivors.append(a if b is None else b)
                continue
            hi, lo = min(a, b), max(a, b)
            r = week_result(
                totals.get(week, {}).get(seeds[hi], {}),
                totals.get(week, {}).get(seeds[lo], {}),
                spec,
            )
            winner = hi if r.outcome in ("W", "T") else lo
            this.append((hi, lo, winner))
            survivors.append(winner)
        # Listed by the higher seed, as the reseeded bracket always pairs them.
        this.sort()
        played.append(tuple(this))
        slots = survivors
    champion = seeds[slots[0]] if len(slots) == 1 and slots[0] is not None else None
    return Playoffs(dict(seeds), tuple(played), champion)


# --------------------------------------------------------------------------- a season
@dataclass(frozen=True)
class Outcome:
    """One team's season: final regular-season rank, the playoffs made, the title, category
    wins and matchup wins (a tie half) over the regular weeks, and the record."""

    team: int
    rank: int
    made_playoffs: bool
    title: bool
    category_wins: float
    matchup_wins: float
    record: tuple[int, int, int]


@dataclass(frozen=True)
class SeasonResult:
    standings: tuple[Standing, ...]
    playoffs: Playoffs
    outcomes: Mapping[int, Outcome]
    results: Mapping[int, Mapping[int, WeekResult]]


def season(spec: LeagueSpec, totals: Mapping[int, Mapping[int, Totals]]) -> SeasonResult:
    """The season from every week's totals (week to team to totals): the regular weeks scored
    on the pairings, the standings, the bracket and each team's outcome."""
    results = {
        week: week_results(spec.pairings[week], totals.get(week, {}), spec)
        for week in spec.regular_weeks
    }
    table = standings(results, spec)
    seeds = {s.rank: s.team for s in table if s.rank <= spec.playoff_teams}
    post = (
        playoffs(seeds, totals, spec)
        if spec.playoff_teams and spec.playoff_weeks
        else Playoffs({}, (), None)
    )
    outcomes = {
        s.team: Outcome(
            s.team,
            s.rank,
            s.rank <= spec.playoff_teams,
            post.champion == s.team,
            s.category_wins,
            s.wins + 0.5 * s.ties,
            (s.wins, s.losses, s.ties),
        )
        for s in table
    }
    return SeasonResult(tuple(table), post, outcomes, results)


# --------------------------------------------------------------------------- a round's pairs
def round_weeks(spec: LeagueSpec) -> tuple[int, ...]:
    """The weeks the bracket's rounds are played in, in order: the first ``spec.rounds`` of
    ``spec.playoff_weeks``, as :func:`playoffs` reads them. None in a league with no bracket (no
    playoff week, or fewer than two playoff teams); a playoff week past the last round is no
    round's."""
    return tuple(spec.playoff_weeks[: spec.rounds])


def round_pairs(
    spec: LeagueSpec, totals: Mapping[int, Mapping[int, Totals]], week: int
) -> tuple[tuple[int, int], ...]:
    """The matchups of the bracket's round played in ``week``, as team ids, the higher seed
    first, in the order :func:`playoffs` lists them (#172, PR bracket): what a seat reads its
    bracket opponent from on the day. Empty when ``week`` is no round's (:func:`round_weeks`),
    so in every regular week and in a league with no bracket.

    It states no rule of its own: the standings, the seeds, the byes, the reseeding and the tie
    to the higher seed are :func:`season`'s, the call the season's end makes, and this selects
    one round of its bracket and names each seed's team. :func:`playoffs` fixes a round's pairs
    before it reads that round's totals, so on the round's first morning, with ``totals``
    holding the weeks finished before it, the pairs are the ones the season's end will play;
    the totals of the round's own week and of later weeks are not read for them. No winner, no
    later round and no champion is returned: on that morning those are not yet real (a week
    without totals reads as level, the higher seed through). A spec the bracket cannot play
    raises here whatever :func:`playoffs` raises on it (a ValueError; a KeyError where the
    bracket seats more teams than the league has), so on a round's first morning where it
    raised at the season's end."""
    weeks = round_weeks(spec)
    if week not in weeks:
        return ()
    post = season(spec, totals).playoffs
    return tuple((post.seeds[hi], post.seeds[lo]) for hi, lo, _ in post.rounds[weeks.index(week)])


def summary(result: SeasonResult, me: int) -> dict[str, Any]:
    """My outcome as a plain dict, for a run's record."""
    o = result.outcomes[me]
    return {
        "rank": o.rank,
        "made_playoffs": o.made_playoffs,
        "title": o.title,
        "category_wins": o.category_wins,
        "matchup_wins": o.matchup_wins,
        "record": list(o.record),
    }


# --------------------------------------------------------------------------- finish measures
#: The finish measures a pair's record adds beside its five outcomes (#172, PR measures): read
#: from the season's own weekly totals and standings, so no season is played otherwise.
FINISH = ("all_play", "playoff_margin")


def _result_of(r: WeekResult, each: bool) -> float:
    """A week's result in the format's units: categories won (a tie half) in a league that counts
    every category, else the matchup (1, a tie 0.5, 0)."""
    if each:
        return r.category_wins
    return {"W": 1.0, "T": 0.5, "L": 0.0}[r.outcome]


def all_play(spec: LeagueSpec, totals: Mapping[int, Mapping[int, Totals]], me: int) -> float | None:
    """My all-play result (PR measures): each regular week, my week scored against every other
    team's (:func:`week_result`, as a matchup is) in the format's units, the mean over those
    teams; then the mean over the regular weeks. In a one-win or a points league it is the share
    of all those matchups I win (a tie half), in a league that counts every category the
    categories I win in one (a tie half). It reads every team's week, not the schedule's pairs,
    so it does not ride on whom the schedule drew. None with no other team or no regular week."""
    others = [t for t in spec.teams if t != me]
    weeks = spec.regular_weeks
    if not others or not weeks:
        return None
    each = each_category(spec)
    means = []
    for week in weeks:
        got = totals.get(week, {})
        mine = got.get(me, {})
        means.append(
            sum(_result_of(week_result(mine, got.get(t, {}), spec), each) for t in others)
            / len(others)
        )
    return sum(means) / len(means)


def standing_measure(s: Standing, spec: LeagueSpec) -> float:
    """What the standings count for ``s`` (PR measures): its category wins (a tie half) in a
    league that counts every category, else its matchup wins (a tie half)."""
    return s.category_wins if each_category(spec) else s.wins + 0.5 * s.ties


def playoff_margin(result: SeasonResult, spec: LeagueSpec, me: int) -> float | None:
    """My margin to the playoff line after the regular weeks (PR measures), in the standings'
    units (:func:`standing_measure`): when I am in, my measure less the first team out's; when I
    am out, less the last team in's. So it is above 0 for a seat clear of the line, below 0 for
    one short of it, and 0 for a seat level with the line (the tiebreak decided). None in a
    league with no line: no playoff team, or every team in."""
    line = spec.playoff_teams
    table = {s.rank: s for s in result.standings}
    if not 0 < line < len(table):
        return None
    mine = next(s for s in result.standings if s.team == me)
    other = table[line + 1] if mine.rank <= line else table[line]
    return standing_measure(mine, spec) - standing_measure(other, spec)


def finish(
    spec: LeagueSpec, totals: Mapping[int, Mapping[int, Totals]], result: SeasonResult, me: int
) -> dict[str, float | None]:
    """My finish measures (:data:`FINISH`) of a season played on ``totals``."""
    return {
        "all_play": all_play(spec, totals, me),
        "playoff_margin": playoff_margin(result, spec, me),
    }
