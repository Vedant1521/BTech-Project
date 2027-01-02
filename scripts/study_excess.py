"""L1b: how much more often do two agents leave wrong records when they overlap than when they take turns? (T11 in docs/order-theory.md)

    excess = P(wrong records when overlapping) - 1/2 P(wrong when the first agent goes first) - 1/2 P(wrong when the second one does)

"Wrong" is only what the pair judge says about the final records. It counts wrong records even if a turn leaves the same
ones, so it is not the error of L1a, and this program does not use that one. The excess can be negative. It is a net
number: overlap can spoil some runs and save others, so it does not say how many single runs an overlap has spoilt.

Which runs count? There are three answers, and all are reported:

    every_run    Every combination of runs alone, also if an agent failed by itself. This is the main number. It needs the fewest
                 assumptions: nothing about replies that the three orders share.
    done_often   A pair of tasks counts as often as the model does both of them alone. How often it does a task is taken from the
                 OTHER runs of that task. So a run never decides itself whether it counts.
    both_right   Only combinations in which both agents did their task, as in L1a. This one needs care. An agent's run alone is
                 also its part of a turn, up to the first news. So "did its task alone" already says something about the turns,
                 but nothing about replies after news. An agent that slips equally often everywhere then shows an excess, or a
                 gain, only because one way of working brings more news (Lemma 2). Read it with `share_of_runs_with_news`.

One stage of scripts/run_order_study.py, after `continue`:

    excess       The runs alone settle every order in which nobody is told anything new, and these ends are all counted.
                 Of the combinations with news in some order, some are drawn. There the agents go on in every order that
                 has news, with one table of replies for all, and stand for the ends that are still missing.
"""
from __future__ import annotations

import math
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from functools import cached_property, lru_cache, partial
from itertools import combinations, product
from pathlib import Path
from statistics import NormalDist, fmean
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet
from order_study.databases import Database, Judge, database
from order_study.measures import t_quantile
from study_after_news import CAN_MATTER, HAVE_A_JUDGE, OWN, Draw, DrawJob, agents_of, alike, books_twice, brings_times, draw_runs, groups_of, judge_of, timing_of
from study_orders import Run, Timing, Unaware, share_a_written_record, run_alone, timed_steps, who_acts
from study_pairs import replay
from study_recorded_runs import Sums, group_of
from workflow_specs.original_tools import Changed

if TYPE_CHECKING:
    from run_order_study import Context

TURNS_OF_AGENTS = ((0, 1), (1, 0))
WEIGHTS = (1.0, -0.5, -0.5)  # of the three orders: overlapping, first agent first, second agent first
MEASURES = ("excess", "excess_without_double_bookings")
AFTER_NEWS = tuple(f"{measure}_after_news" for measure in MEASURES)  # only the ends that the runs alone do not settle
OVERLAP, TURN, FAILED = "news when overlapping", "news only in a turn", "an agent failed alone"  # the three kinds of combinations that must go on
KINDS = (OVERLAP, TURN, FAILED)
OWN_FROM = {TURN: max(OWN.values()) + 200_000, FAILED: max(OWN.values()) + 300_000}  # their reply sets. study_together.py has the 100,000 before
RIGHT, OFTEN, EVERY = "both_right", "done_often", "every_run"
POPULATIONS = (EVERY, OFTEN, RIGHT)
BASE = {OVERLAP: RIGHT, TURN: RIGHT, FAILED: EVERY}  # combinations of each kind are drawn as often as they count here

End = tuple[bool, bool]  # are the records wrong, and are they wrong without being a double booking?
Ends = tuple["End | None", "End | None", "End | None"]  # of the three orders. None: somebody is told something new, so only the model knows


SAME: Ends = ((False, False),) * 3  # all three orders leave the same records, so their difference is 0. Ask with `is`, because three right ends with different records look alike


def difference(ends: Sequence[End | None]) -> tuple[float, float]:
    """For both measures: the overlapping run minus the average of its two turns. An end that is not there does not count."""
    return tuple(sum(weight * end[n] for weight, end in zip(WEIGHTS, ends) if end) for n in range(len(MEASURES)))  # type: ignore[return-value]


class Judged:
    """What a pair's records are worth. The benchmark's answer programs only run if somebody asks."""

    def __init__(self, source: Database, tasks: tuple[str, str]) -> None:
        self._judge, self._twice = lru_cache(partial(judge_of, source, tasks)), lru_cache(partial(books_twice, source, tasks))

    def __call__(self, result: str, changed: Callable[[], Changed]) -> End:
        judge: Judge | None = self._judge()
        assert judge
        wrong = not judge(result, [], [], {})
        return wrong, wrong and not self._twice()(changed())


class Settled:
    """What two runs alone say about any order of their calls. Other runs with the same calls can use it, too."""

    def __init__(self, source: Database, one: Run, other: Run, judged: Judged) -> None:
        self._make, self._judged = partial(Unaware, source, one, other, every_order=False), judged
        self._states: dict[tuple[int, ...], str | None] = {}
        self._ends: dict[str, End] = {}
        self._in_turn = [tuple(agent for agent in order for _call in (one, other)[agent].calls) for order in TURNS_OF_AGENTS]

    @cached_property
    def _unaware(self) -> Unaware:
        return self._make()

    def state(self, way: tuple[int, ...]) -> str | None:
        """Where the agents end if they act in this order. None if somebody is told something new."""
        if way not in self._states:
            state = self._unaware.start
            for agent in way:
                state = self._unaware.moves[state][agent].after
                if not self._unaware.is_settled(state):
                    break
            self._states[way] = state if self._unaware.is_settled(state) else None
        return self._states[way]

    def end(self, state: str | None) -> End | None:
        if state is None:
            return None
        if (result := self._unaware.ends[state]) not in self._ends:
            self._ends[result] = self._judged(result, lambda: self._unaware.changed(state))
        return self._ends[result]

    def ends(self, one: Run, other: Run, timing: Timing) -> Ends:
        """Of the three orders. The runs only say how long the replies took, if `timing` asks for it."""
        states = [self.state(way) for way in (who_acts((one, other), timing), *self._in_turn)]
        if None not in states and len({self._unaware.ends[state] for state in states}) == 1:  # type: ignore[index]
            return SAME  # whatever it is worth. This saves nearly all judging
        return tuple(map(self.end, states))  # type: ignore[return-value]


def kind_of(ends: Ends, both_right: bool) -> str | None:
    """Which kind of combination this is, or None if the runs alone settle it."""
    if None not in ends:
        return None
    return FAILED if not both_right else OVERLAP if ends[0] is None else TURN


# --- What the runs alone say


Alone = list["tuple[Run, bool] | None"]  # the runs alone of one task, and whether the agent did it. None if a reply is missing
_RUNS: dict[tuple[str, str], Alone] = {}  # in a worker process
_ALIKE: dict[tuple[str, str], list[int]] = {}


def take(runs: dict[tuple[str, str], Alone]) -> None:
    for old in (_RUNS, _ALIKE):
        old.clear()
    _RUNS.update(runs)
    _ALIKE.update({task: alike([run and run[0] for run in some]) for task, some in runs.items()})


class PairsJob(NamedTuple):
    database: str
    task: str
    others: tuple[str, ...]
    seed: str
    timings: tuple[int | None, ...]


class Combination(NamedTuple):
    """What the runs alone say about one run of each agent, as shares of all timings."""

    first: int  # which run alone of the first task
    second: int
    must_go_on: tuple[float, float, float]  # as each of the three kinds
    known: tuple[float, float]  # both measures, as far as the runs alone tell. If an agent failed alone, only timings without any news count
    news: tuple[float, float, float]  # how often each of the three orders has news
    can_matter: float  # how often any of them has news, or two of them leave different records


def look_at_pairs(job: PairsJob) -> list[dict[str, Any]]:
    """The combinations in which the order can matter. If two runs alone share no written record, all three orders end the same, and nobody is told anything new."""
    source, found = database(job.database), []
    for other in job.others:
        tasks, ones, others = (job.task, other), _RUNS[job.database, job.task], _RUNS[job.database, other]
        judged, settled = Judged(source, tasks), {}  # type: ignore[var-annotated]
        timings = [timing_of(job.seed, source, tasks, number) for number in job.timings]
        first, second, some = _ALIKE[job.database, job.task], _ALIKE[job.database, other], []
        for (a, one_of), (b, other_of) in product(enumerate(ones), enumerate(others)):
            if not one_of or not other_of or not share_a_written_record(one_of[0], other_of[0]):
                continue
            (one, one_right), (two, two_right) = one_of, other_of
            if (same := (first[a], second[b])) not in settled:
                settled[same] = Settled(source, one, two, judged)
            kinds, known, news, can_matter = [0.0] * 3, [0.0] * 2, [0.0] * 3, 0.0
            for timing in timings:
                ends = settled[same].ends(one, two, timing)
                if kind := kind_of(ends, one_right and two_right):
                    kinds[KINDS.index(kind)] += 1 / len(timings)
                if kind != FAILED:
                    known = [value + more / len(timings) for value, more in zip(known, difference(ends))]
                news = [value + (end is None) / len(timings) for value, end in zip(news, ends)]
                can_matter += (ends is not SAME) / len(timings)
            if can_matter:
                some.append(Combination(a, b, tuple(kinds), tuple(known), tuple(news), can_matter))  # type: ignore[arg-type]
        if some:
            found.append({"database": job.database, "tasks": list(tasks), "combinations": some})
    return found


# --- Going on


def follow(source: Database, model: OneReplyPerSet, draw: Draw, timing: Timing, judged: Judged | None = None) -> dict[str, Any]:
    """One combination in all three orders. The model is only asked where somebody is told something new.

    All three orders use the same table: the same history gets the same reply. After their first difference they go on independently.
    """
    judged = judged or Judged(source, draw.tasks)
    one, other = (run_alone(source, source.agent(model, task, number)) for task, number in zip(draw.tasks, draw.sets))
    known = Settled(source, one, other, judged).ends(one, other, timing)
    orders = agents_of(source, model, draw.tasks, draw.sets, draw.own)
    ends, requests, before = [], [], orders.requests()
    for number, end in enumerate(known):
        if end is None:
            state = orders.end(timed_steps(orders, timing)) if number == 0 else orders.run_in_turn(TURNS_OF_AGENTS[number - 1])
            end = judged(orders.ends[state], lambda state=state: orders.changed(state))  # type: ignore[misc]
        ends.append(end)
        requests.append(orders.requests() - before)
        before = orders.requests()
    return {
        "news": [end is None for end in known], "wrong": [wrong for wrong, _other in ends], "wrong_without_double_bookings": [other for _wrong, other in ends],
        **dict(zip(MEASURES, difference(ends))), **dict(zip(AFTER_NEWS, difference([None if one else end for one, end in zip(known, ends)]))),
        "requests_when_overlapping": requests[0], "requests_in_turn": requests[1] + requests[2],
    }


def followed(job: DrawJob) -> dict[str, Any]:
    """Worked out again from the stored replies."""
    try:
        return follow(database(job.draw.database), replay(job.stored), job.draw, job.timing())
    except NotRecorded:
        return {"unfinished": "a reply is missing"}


# --- Adding up


def signed_interval(estimate: Callable[[str], float | None], groups: Sequence[str]) -> dict[str, Any]:
    """The estimate and its 95% interval, from leaving out one template at a time.

    The result may be negative or zero, so there is no logarithm, and nothing is cut off at 0. A template is left out of all three
    orders at once. So what they have in common, above all the same runs alone, does not make the interval wider.
    """
    value, without = estimate(""), [estimate(group) for group in groups]
    if value is None or len(groups) < 3 or any(one is None for one in without):
        return {"value": value, "interval_95": None}
    number, middle = len(groups), fmean(without)  # type: ignore[type-var]
    wide = t_quantile(0.975, number - 1) * math.sqrt((number - 1) / number * sum((one - middle) ** 2 for one in without))  # type: ignore[operator]
    return {"value": value, "interval_95": [value - wide, value + wide]}


Flags = Sequence["bool | None"]  # did the agent do the task, in each of its runs alone? None if a reply is missing


def weights_of(population: str, flags: Flags) -> tuple[float, list[float]]:
    """How much a task counts, and how much each of its runs alone counts for it. For a pair, both are multiplied."""
    runs, right = sum(flag is not None for flag in flags), sum(flag is True for flag in flags)
    if population == EVERY:
        return float(runs > 0), [(flag is not None) / max(runs, 1) for flag in flags]
    if population == RIGHT:
        return float(right > 0), [(flag is True) / max(right, 1) for flag in flags]
    if runs < 2:
        return 0.0, [0.0] * len(flags)  # there is no other run that could say how often the model does this task
    return right / runs, [0.0 if flag is None else (right - flag) / (runs - 1) / runs for flag in flags]


class Totals:
    """All sums for one population. A combination counts as much as the product of the weights of its two runs alone."""

    def __init__(self, name: str, population: str, alone: dict[str, Flags], pairs: Sequence[dict[str, Any]], drawn: Sequence[dict[str, Any]]) -> None:
        self.source, self.population, self.alone, self.pairs = database(name), population, alone, pairs
        self.weights = {task: weights_of(population, flags) for task, flags in alone.items()}
        base = {what: {task: weights_of(what, flags)[1] for task, flags in alone.items()} for what in {*BASE.values()}}
        self.sums = Sums(map(partial(group_of, self.source), (task for task, (much, _runs) in self.weights.items() if much)))
        self.partners = dict.fromkeys(alone, 0.0)  # how much all pairs with this task count, for a task that counts once
        for one, other in combinations(alone, 2):
            if frozenset((one, other)) not in self.source.same_job and (much := self.weights[one][0] * self.weights[other][0]):
                self.sums.add(groups_of(self.source, (one, other)), "pairs", much)
                self.partners[one] += self.weights[other][0]
                self.partners[other] += self.weights[one][0]
        for row in pairs:
            for what, value in zip((*KINDS, *MEASURES, CAN_MATTER), self.of_pair(row, self.weights)):
                if value:
                    self.sums.add(groups_of(self.source, row["tasks"]), what, value)
        self.values: dict[str, list[tuple[float, tuple[float, ...]]]] = {kind: [] for kind in KINDS}
        for row in drawn:
            (one, other), (a, b), kind = row["tasks"], row["sets"], row["kind"]
            if much := self.weights[one][1][a] * self.weights[other][1][b]:
                much /= base[BASE[kind]][one][a] * base[BASE[kind]][other][b]
                values = tuple(row[measure] for measure in (MEASURES if kind == FAILED else AFTER_NEWS))
                self.values[kind].append((much, values))
                self.sums.add(groups_of(self.source, row["tasks"]), f"drawn, {kind}", much)
                for measure, value in zip(MEASURES, values):
                    self.sums.add(groups_of(self.source, row["tasks"]), f"{measure}, {kind}", much * value)

    def of_pair(self, row: dict[str, Any], weights: dict[str, tuple[float, list[float]]]) -> list[float]:
        """The share of each kind, what is known of each measure, and how often the order can matter."""
        (_much, ones), (_more, others), found = weights[row["tasks"][0]], weights[row["tasks"][1]], [0.0] * (len(KINDS) + len(MEASURES) + 1)
        for a, b, kinds, known, _news, can_matter in row["combinations"]:
            if much := ones[a] * others[b]:
                found = [value + much * more for value, more in zip(found, (*kinds, *known, can_matter))]
        return found

    def estimate(self, measure: str, left_out: str = "") -> float | None:
        total = self.sums.ratio(measure, "pairs", left_out)
        for kind in KINDS:
            weight, mean = self.sums.ratio(kind, "pairs", left_out), self.sums.ratio(f"{measure}, {kind}", f"drawn, {kind}", left_out)
            if total is None or weight is None or (weight > 1e-12 and mean is None):
                return None
            total += weight * (mean or 0.0)
        return total

    def among(self, measure: str, left_out: str = "") -> float | None:
        """The same only among runs in which the order can matter. In all others the excess is 0."""
        value, share = self.estimate(measure, left_out), self.sums.ratio(CAN_MATTER, "pairs", left_out)
        return value / share if value is not None and share else None

    def for_these_tasks(self, measure: str) -> list[float] | None:
        """A 95% interval for exactly these tasks: only the model's replies are left to chance.

        The runs alone: leave out one run at a time, task by task. The drawn runs: their spread, with two invented draws, one
        for and one against. So 1,000 draws that all end alike do not say that nothing else can happen.
        """
        value, place, every = self.estimate(measure), MEASURES.index(measure), self.sums.all["pairs"]
        if value is None or any(sum(flag is not None for flag in flags) == 1 for flags in self.alone.values()):
            return None
        means, variance = [], 0.0
        for kind in KINDS:
            draws = [(much, values[place]) for much, values in self.values[kind]]
            means.append(sum(much * one for much, one in draws) / sum(much for much, _one in draws) if draws else 0.0)
            if draws:
                usual = fmean(much for much, _one in draws)
                draws += [(usual, 1.0), (usual, -1.0)]
                total = sum(much for much, _one in draws)
                middle = sum(much * one for much, one in draws) / total
                variance += (self.sums.all[kind] / every) ** 2 * sum((much * (one - middle)) ** 2 for much, one in draws) / total**2
        rows: dict[str, list[dict[str, Any]]] = {task: [] for task in self.alone}
        for row in self.pairs:
            for task in row["tasks"]:
                rows[task].append(row)

        def of_task(task: str, own: tuple[float, list[float]]) -> tuple[float, float]:
            """All that this task adds above and below the line, if it counts like `own`."""
            weights = {**self.weights, task: own} if rows[task] else {}
            above = 0.0
            for row in rows[task]:
                *kinds, one, two, _can_matter = self.of_pair(row, weights)
                above += (one, two)[place] + sum(share * mean for share, mean in zip(kinds, means))
            return above, own[0] * self.partners[task]

        for task, flags in self.alone.items():
            runs = [n for n, flag in enumerate(flags) if flag is not None]
            if len(runs) < 2 or not (rows[task] or self.population != EVERY):
                continue
            above, below = of_task(task, self.weights[task])
            without = []
            for left_out in runs:
                more, less = of_task(task, weights_of(self.population, [None if n == left_out else flag for n, flag in enumerate(flags)]))
                if rest := every - below + less:
                    without.append((value * every - above + more) / rest)
            if len(without) > 1:
                middle = fmean(without)
                variance += (len(without) - 1) / len(without) * sum((one - middle) ** 2 for one in without)
        wide = NormalDist().inv_cdf(0.975) * math.sqrt(variance)
        return [value - wide, value + wide]

    def with_news(self) -> list[float]:
        """How often each of the three orders has news."""
        found = [0.0] * 3
        for row in self.pairs:
            (one, other) = row["tasks"]
            for a, b, _kinds, _known, news, _can_matter in row["combinations"]:
                if much := self.weights[one][1][a] * self.weights[other][1][b]:
                    found = [value + much * more for value, more in zip(found, news)]
        return [value / self.sums.all["pairs"] for value in found]

    def report(self) -> dict[str, Any]:
        if not self.sums.all["pairs"]:
            return {"pairs": 0, **{measure: {"value": None, "interval_95": None} for measure in MEASURES}}
        found: dict[str, Any] = {"pairs": round(self.sums.all["pairs"], 3)}
        for measure in MEASURES:
            some, these = signed_interval(partial(self.estimate, measure), self.sums.groups), self.for_these_tasks(measure)
            if some["interval_95"] and these:  # other tasks cannot be better known than these ones
                some["interval_95"] = [min(some["interval_95"][0], these[0]), max(some["interval_95"][1], these[1])]
            found[measure] = {**some, "interval_95_for_these_tasks": these, "where_the_order_can_matter": signed_interval(partial(self.among, measure), self.sums.groups)}
        return found | {
            CAN_MATTER: self.sums.ratio(CAN_MATTER, "pairs"),
            "share_of_runs_with_news": self.with_news(), "share_of_runs_that_must_go_on": {kind: self.sums.ratio(kind, "pairs") or 0.0 for kind in KINDS}, "known_from_the_runs_alone": self.sums.ratio(MEASURES[0], "pairs"),
        }


def excess(name: str, alone: dict[str, Flags], pairs: Iterable[dict[str, Any]], drawn: Iterable[dict[str, Any]]) -> dict[str, Any]:
    """`alone` says for each run alone whether the agent did the task. `pairs` are the rows of `look_at_pairs`, and `drawn` the combinations that went on."""
    pairs, rows = list(pairs), [row for row in drawn if "unfinished" not in row]
    return {population: Totals(name, population, alone, pairs, rows).report() for population in POPULATIONS} | {"drawn": {
        kind: {
            "runs": len(these), "wrong_when_overlapping": sum(row["wrong"][0] for row in these), "wrong_in_turn": [sum(row["wrong"][n] for row in these) for n in (1, 2)],
            "worse": sum(row[MEASURES[0]] > 0 for row in these), "better": sum(row[MEASURES[0]] < 0 for row in these),
            **{what: sum(row[what] for row in these) for what in ("requests_when_overlapping", "requests_in_turn")},
        } for kind in KINDS if (these := [row for row in rows if row["kind"] == kind])
    }}


# --- The stage


def draws(name: str, pairs: list[dict[str, Any]], runs: dict[tuple[str, str], Alone], numbers: dict[str, int], seed: str, timings: Sequence[int | None]) -> list[tuple[str, Draw]]:
    """New combinations of the two kinds that `continue` has not drawn. Each one comes up as often, on average, as it counts."""
    source, found = database(name), []
    for kind, number in numbers.items():
        rows = []
        for row in pairs:
            some = [(a, b, kinds[KINDS.index(kind)]) for a, b, kinds, *_more in row["combinations"] if kinds[KINDS.index(kind)]]
            if row["database"] == name and some:
                counted = [sum(run is not None and (kind == FAILED or run[1]) for run in runs[name, task]) for task in row["tasks"]]
                rows.append({"database": name, "tasks": row["tasks"], "ways": math.prod(counted), "with_these": some})

        def of_this_kind(_name: str, tasks: tuple[str, str], sets: tuple[int, int], kind: str = kind) -> Sequence[int | None]:
            (one, first), (other, second) = (runs[name, task][n] for task, n in zip(tasks, sets))  # type: ignore[misc]
            settled = Settled(source, one, other, Judged(source, tasks))
            return [n for n in timings if kind_of(settled.ends(one, other, timing_of(seed, source, tasks, n)), first and second) == kind]

        drawn = draw_runs(rows, number, random.Random(f"{seed}/excess/{name}/{kind}"), of_this_kind, "these")
        found += [(kind, draw._replace(own=OWN_FROM[kind] + n)) for n, draw in enumerate(drawn)]
    return found


def stage_excess(at: Context) -> dict[str, Any]:
    names, study = [name for name in at.names if database(name).benchmark in HAVE_A_JUDGE], at.study
    went_on = [row for row in at.read("continue")["runs"] if row["kind"] == "news" and row["database"] in names]
    went_on = [row for name in names for row in [some for some in went_on if some["database"] == name][: study.news_runs_also_in_turn]]  # each draw is independent, so the first ones are as good as any
    runs: dict[tuple[str, str], Alone] = {
        key: [run and (run, database(key[0]).done(key[1], run.said, run.calls, run.changed)) for run in some] for key, some in at.agents_alone().items() if key[0] in names
    }
    timings = {name: (None,) if brings_times(name) else tuple(range(study.forecast_timings)) for name in names}
    jobs = []
    for name in names:
        source = database(name)
        tasks = [task for task in source.tasks if any(runs[name, task])]
        for n, task in enumerate(tasks):
            others = [other for other in tasks[n + 1 :] if frozenset((task, other)) not in source.same_job]
            jobs += [PairsJob(name, task, tuple(others[start : start + 25]), study.seed, timings[name]) for start in range(0, len(others), 25)]
    with at.pool(initializer=take, initargs=(runs,)) as pool:
        pairs = [row for some in pool.map(look_at_pairs, jobs) for row in some]
    drawn = [(OVERLAP, Draw(row["database"], tuple(row["tasks"]), tuple(row["sets"]), row["timing"], row["own"])) for row in went_on]  # type: ignore[arg-type]
    for name in names:
        drawn += draws(name, pairs, runs, {TURN: study.runs_with_news_only_in_a_turn, FAILED: study.runs_after_a_failure_alone}, study.seed, timings[name])
    work = [DrawJob(at.stored(), draw, study.seed) for _kind, draw in drawn]
    at.ask(lambda job: follow(database(job.draw.database), at.model, job.draw, job.timing()), work, names)
    stored = at.stored()
    with at.pool() as pool:
        ends = list(pool.map(followed, [job._replace(stored=stored) for job in work], chunksize=4))
    at.missing("drawn combinations", sum("unfinished" in end for end in ends))
    rows = [{"kind": kind, **draw._asdict(), **end} for (kind, draw), end in zip(drawn, ends)]
    alone = {name: {task: [run and run[1] for run in runs[name, task]] for task in database(name).tasks if any(runs[name, task])} for name in names}
    return {
        "summary": {name: excess(name, alone[name], [row for row in pairs if row["database"] == name], [row for row in rows if row["database"] == name]) for name in names},
        "pairs": pairs, "runs": rows,
    }
