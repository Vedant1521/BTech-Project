"""All overlap errors of all pairs, with the fewest requests (T10 in docs/order-theory.md, step 4.36).

Runs alone say, for every pair of tasks, how often an overlapping run ends in an error without anybody being told
something new, and how often somebody is told something new. What happens after such news, only the model knows.
So we draw some of the runs with news and let the agents go on from there. In all other runs, and up to the first
news, the recorded replies are enough.

These are two more stages of scripts/run_order_study.py. Both come after `alone`:

    forecast    what the runs alone say about all pairs. Before that, control pairs show whether our code works
    continue    draws runs with news, lets the agents go on, and adds up both parts

An error is a run that the pair judge calls wrong and that no turn explains, although both agents did their task
right alone. A benchmark without a judge for two tasks counts the runs that no turn explains. Damage, the main
number, is stricter: neither turn leaves these records.

Both agents start at the same moment, and every reply takes as long as it really took (rule 5). So a pair has one
timing for each combination of its runs alone. After news, each new reply brings its own time as well. Published runs
do not say how long their replies took, so for them general reply times are drawn.

Two checks belong to `continue`, because this calculation rests on what they test:

    another number    An agent that only hears another number of a new record counts as if it had heard nothing new (A6).
                      Some of these runs, which should all end right, go on as well. The model is asked anew there.
    other times       After news, our server first has to read the whole history again, so a reply may take longer than in
                      a run that was never interrupted. So each run with news is also worked out with replies after news
                      that take a few seconds less or more.
"""
from __future__ import annotations

import json
import math
import random
import re
import sys
from bisect import bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from functools import lru_cache, partial
from itertools import accumulate, combinations
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import ONE_AT_A_TIME
from order_study.databases import PUBLISHED, Database, Judge, database
from study_orders import LATER, MEASURED, REAL, REAL_LATER, Run, Steps, StudyOrders, Timing, Unaware, run_alone, share_a_written_record, timed_steps, who_acts
from study_pairs import Stored, WriteChecks, replay
from study_recorded_runs import Sums, group_of, on_a_log_scale, with_interval
from workflow_specs.original_tools import Changed

if TYPE_CHECKING:
    from run_order_study import Context, Study

LOG = "interval_95_on_a_log_scale"
BOTH_CHECKS = "both"  # the name of the two write checks together
GO_ON = ("news", "refused_in_error", "refused_needlessly")  # the kinds of runs whose end can depend on the write checks
NUMBERS = ("number_then_calls", "number_at_the_end")  # an agent only hears another number, and has something left to do or only its last words. Foretold as right
CAN_MATTER = "order_can_matter"
SHARES = {  # what a pair's row of the forecast says, and the kind of run
    "error": "in_error", "double_booking": "double_bookings", "other_error": "other_errors", "refused_other_error": "refused_other_errors", **{what: what for what in (*GO_ON, *NUMBERS, CAN_MATTER)},
}
MEASURES = {  # of the summary: the share that the runs alone tell, and what a drawn run has to be. Every total also stands without double bookings (rule 16)
    "damage": ("error", "damage"), "damage_without_double_bookings": ("error", "other_damage"),
    "all_errors": ("error", "error"), "all_errors_without_double_bookings": ("other_error", "other_error"), "double_bookings": ("double_booking", "double_booking"),
}
FLAGS: dict[str, Callable[[dict[str, Any]], bool]] = {  # of a drawn run
    "error": lambda row: row["error"], "damage": lambda row: row["damage"], "double_booking": lambda row: row["double_booking"],
    "other_error": lambda row: row["error"] and not row["double_booking"], "other_damage": lambda row: row["damage"] and not row["double_booking"],
}
BESIDE = {"errors_without_news": "error", "double_bookings_without_news": "double_booking", "news": "news"}  # what the forecast also says with other times
OWN = {kind: 100_000 * n for n, kind in enumerate(("in_error", *GO_ON), 1)}  # here the numbers begin of the reply sets that belong to one drawn run
OWN_OF_NUMBERS = {kind: 800_000 + 100_000 * n for n, kind in enumerate(NUMBERS)}  # study_together.py and study_excess.py have those in between
OTHER_TIMES = (-5.0, -3.0, -1.5, 1.5, 3.0, 5.0)  # seconds more for every reply after news. In the live trial our server needed 1.5 to 5 to read a history again
HAVE_A_JUDGE = ("WorkBench", "practice")  # of the records after two tasks. The others judge one task at a time


class Foretold(NamedTuple):
    """What two runs alone say about the same agents at the same time."""

    in_error: list[int]  # the timings without news that go wrong
    double_bookings: list[int]  # those of them with two meetings at one time
    news: list[int]  # the timings in which somebody is told something new
    refused_in_error: list[int]  # the timings without news that go wrong, but in which the two write checks refuse a call
    refused_needlessly: list[int]  # the same, but they would not have gone wrong
    number_then_calls: list[int]  # without news and not wrong, but an agent hears another number of a new record and then still makes a call
    number_at_the_end: list[int]  # the same, but nobody makes a call after it
    order_can_matter: list[int]  # this run or a turn has news, or they leave different records. In all others, no order can do any harm

    @property
    def other_errors(self) -> list[int]:
        """Without the double bookings."""
        return [number for number in self.in_error if number not in self.double_bookings]

    @property
    def refused_other_errors(self) -> list[int]:
        return [number for number in self.refused_in_error if number not in self.double_bookings]


class Draw(NamedTuple):
    """An overlapping run in which the model has to be asked how it goes on."""

    database: str
    tasks: tuple[str, str]
    sets: tuple[int, int]  # which of its runs alone each agent begins with
    timing: int | None  # the number of a general timing. Without one, every reply takes its own time
    own: int | None = None  # the reply set for everything after its runs alone. Without it, the agents keep theirs


def timing_of(seed: str, source: Database, tasks: Iterable[str], number: int | None, kind: str = MEASURED) -> Timing:
    """Without a number, every reply takes its own time, and both agents start at once. The others are the same for every model."""
    return Timing(f"{seed}/{source.name}/{'/'.join(tasks)}", number or 0, REAL if number is None else kind)


def brings_times(name: str) -> bool:
    """Do we know how long the replies of the runs alone took? Published runs do not say."""
    return not name.startswith(PUBLISHED)


def judge_of(source: Database, tasks: tuple[str, str]) -> Judge | None:
    if not source.judge or source.benchmark not in HAVE_A_JUDGE:
        return None
    with ONE_AT_A_TIME:  # it runs the benchmark's answer programs, and several agents go on at once
        return source.judge(*tasks)


def books_twice(source: Database, tasks: tuple[str, str]) -> Callable[[Changed], bool]:
    """Do these records hold more meetings at one time than the benchmark's own answers leave in turn?"""
    clashes = getattr(source.tools, "double_bookings", None)
    if not clashes or not source.answers_in_turn:
        return lambda _changed: False
    with ONE_AT_A_TIME:
        usual = max(map(clashes, source.answers_in_turn(*tasks)))
    return lambda changed: clashes(changed) > usual


def foretell(
    source: Database, one: Run, other: Run, timings: Sequence[Timing], judge: Callable[[], Judge | None], *,
    write_checks: bool = False, twice: Callable[[], Callable[[Changed], bool]] | None = None, short_cut: bool = True, known: dict[tuple[int, ...], list[str]] | None = None,
) -> Foretold:
    """`twice` tells double bookings apart. Without the short cut, two runs that share no written record are followed, too.

    What happens depends only on the order of the calls, so each order is followed once. `known` keeps what was found
    for other runs with the same calls.
    """
    said, known = Foretold(*([] for _ in Foretold._fields)), {} if known is None else known
    if short_cut and not share_a_written_record(one, other):
        return said
    followed: tuple[Unaware, WriteChecks] | None = None  # only made if an order is new

    def kinds_of(way: tuple[int, ...]) -> list[str]:
        """The lists in `Foretold` for a run in which the agents act in this order."""
        assert followed
        alone, checks = followed
        state, steps, heard, calls_after = alone.start, [], [False, False], False  # has this agent heard another number of a new record?
        for agent in way:
            calls_after |= heard[agent]
            steps.append((state, agent))
            state = alone.moves[state][agent].after
            if not alone.is_settled(state):
                return ["news", CAN_MATTER]
            heard[agent] |= not alone.is_exact(state) and bool(json.loads(state)[1 + agent][1][1])
        turns = [alone.run_in_turn(order) for order in ((0, 1), (1, 0))]
        kinds, error = [CAN_MATTER] if not all(map(alone.is_settled, turns)) or len({alone.ends[end] for end in (state, *turns)}) > 1 else [], False
        if not alone.explained(alone.ends[state]):
            right = judge()
            error = not (right and right(alone.ends[state], [], [], {}))
        if error:
            kinds.append("in_error")
            if twice and twice()(alone.changed(state)):
                kinds.append("double_bookings")
        if write_checks and checks.stopped(steps):
            kinds.append("refused_in_error" if error else "refused_needlessly")
        if any(heard) and not error:
            kinds.append(NUMBERS[not calls_after])
        return kinds

    for number, timing in enumerate(timings):
        if (way := who_acts((one, other), timing)) not in known:
            if not followed:
                alone = Unaware(source, one, other, every_order=False)
                followed = alone, WriteChecks(source, alone, (BOTH_CHECKS,))
            known[way] = kinds_of(way)
        for kind in known[way]:
            getattr(said, kind).append(number)
    return said


# --- What the runs alone say


_RUNS: dict[tuple[str, str], list[Run | None]] = {}  # in a worker process, only the runs in which the agent did its task
_ALIKE: dict[tuple[str, str], list[int]] = {}


def alike(runs: Sequence[Run | None]) -> list[int]:
    """For each run, the place of the first one with the same calls. An agent often does the same again, and then one of these runs speaks for all."""
    first: dict[str, int] = {}
    return [first.setdefault(json.dumps([run.calls, run.thinks]), place) if run else place for place, run in enumerate(runs)]


def take(runs: dict[tuple[str, str], list[Run | None]]) -> None:
    for known in (_RUNS, _ALIKE):
        known.clear()
    _RUNS.update(runs)
    _ALIKE.update({task: alike(some) for task, some in runs.items()})


class ForecastJob(NamedTuple):
    database: str
    task: str
    others: tuple[str, ...]
    seed: str
    timings: int  # so many general ones
    same_place: bool = False  # does a run only go together with the run at the same place of the other task's list?
    own_times: bool = False  # does every reply take as long as it really took?
    beside: bool = False  # also with general times and with random starts (rule 5)


def forecast_pairs(job: ForecastJob) -> list[dict[str, Any]]:
    """The pairs about which the runs alone say anything at all: an error, news, or a call that a check refuses."""
    source, found, real = database(job.database), [], job.own_times
    for other in job.others:
        pair = (job.task, other)
        ones, others = _RUNS[job.database, job.task], _RUNS[job.database, other]
        ways = [(a, b) for a, one in enumerate(ones) if one for b, two in enumerate(others) if two and (a == b or not job.same_place)]
        if not any(share_a_written_record(ones[a], others[b]) for a, b in ways):  # type: ignore[arg-type]
            continue
        judge, twice = lru_cache(partial(judge_of, source, pair)), lru_cache(partial(books_twice, source, pair))  # only made if somebody needs them
        first, second = _ALIKE[job.database, job.task], _ALIKE[job.database, other]
        known: dict[tuple[int, int], dict[tuple[int, ...], list[str]]] = {}  # runs with the same calls do the same, if they act in the same order

        def said(timings: list[Timing], own_times: bool) -> list[tuple[int, int, Foretold]]:
            """For every combination of two runs alone. Without times of their own, runs with the same calls are the same."""
            of: dict[tuple[int, int], Foretold] = {}
            for a, b in ways:
                same = first[a], second[b]
                if (key := (a, b) if own_times else same) not in of:
                    of[key] = foretell(source, ones[a], others[b], timings, judge, write_checks=source.benchmark in HAVE_A_JUDGE, twice=twice, known=known.setdefault(same, {}))  # type: ignore[arg-type]
            return [(a, b, of[(a, b) if own_times else (first[a], second[b])]) for a, b in ways]

        def share(some: list[tuple[int, int, Foretold]], what: str, timings: int) -> float:
            return sum(len(getattr(one, SHARES[what])) for _a, _b, one in some) / (len(ways) * timings)

        general = [timing_of(job.seed, source, pair, number) for number in range(job.timings)] if job.beside or not real else []
        times = [timing_of(job.seed, source, pair, None)] if real else general
        main, row = said(times, real), {"database": job.database, "tasks": list(pair), "ways": len(ways)}
        row |= {what: share(main, what, len(times)) for what in SHARES}
        row |= {f"with_{what}": [[a, b, len(some)] for a, b, one in main if (some := getattr(one, what))] for what in SHARES.values() if what != CAN_MATTER or job.same_place}  # nobody draws from that one, but with a run of each model it says which model it is about
        if job.beside:
            late = [timing_of(job.seed, source, pair, number, REAL_LATER if real else LATER) for number in range(job.timings)]
            ways_to_time = {**({"general_times": (general, False)} if real else {}), "random_starts": (late, real)}
            row["beside"] = {name: {what: share(said(some, own), what, job.timings) for what in BESIDE.values()} for name, (some, own) in ways_to_time.items()}
        if any(row[what] for what in SHARES) or any(value for some in row.get("beside", {}).values() for value in some.values()):
            found.append(row)
    return found


def right_alone(at: Context) -> dict[tuple[str, str], list[Run | None]]:
    """The runs alone in which the agent did its task. The others are no use, because an error has to come from the overlap."""
    return {
        (name, task): [run if run and database(name).done(task, run.said, run.calls, run.changed) else None for run in runs]
        for (name, task), runs in at.agents_alone().items()
    }


def controls(at: Context, runs: dict[tuple[str, str], list[Run | None]], name: str) -> dict[str, int]:
    """Pairs in which both agents change something, but nothing that the other one touches. They are followed all the same.

    If somebody is told something new here, or a run goes wrong, our log of the records is not complete. Then nothing else can be trusted.
    """
    source, number = database(name), at.study.control_pairs
    writers = {task: [run for run in runs[name, task] if run] for task in source.tasks if any(run and run.writes for run in runs[name, task])}
    apart = [
        pair for pair in combinations(writers, 2)
        if frozenset(pair) not in source.same_job and not any(share_a_written_record(one, other) for one in writers[pair[0]] for other in writers[pair[1]])
    ]
    some = random.Random(f"{at.study.seed}/controls/{name}").sample(apart, min(number, len(apart)))
    found: Counter[str] = Counter({"pairs": len(some), "runs_with_news": 0, "errors": 0, "refused": 0, "with_another_number": 0, CAN_MATTER: 0})
    for pair in some:
        timings = [timing_of(at.study.seed, source, pair, n) for n in range(at.study.forecast_timings)]
        said = foretell(source, writers[pair[0]][0], writers[pair[1]][0], timings, partial(judge_of, source, pair), write_checks=source.benchmark in HAVE_A_JUDGE, short_cut=False)
        found.update({"runs_with_news": len(said.news), "errors": len(said.in_error), "refused": len(said.refused_in_error) + len(said.refused_needlessly)})
        found.update({"with_another_number": len(said.number_then_calls) + len(said.number_at_the_end), CAN_MATTER: len(said.order_can_matter)})
    if any(value for what, value in found.items() if what != "pairs"):
        raise SystemExit(f"{name}: in pairs that share no written record, {dict(found)}. So our code has a fault, and the study stops here (rule 3)")
    return dict(found)


def stage_forecast(at: Context) -> dict[str, Any]:
    runs, jobs = right_alone(at), []
    controlled = {name: controls(at, runs, name) for name in at.names}
    for name in at.names:
        source = database(name)
        tasks = [task for task in source.tasks if any(runs[name, task])]
        for n, task in enumerate(tasks):
            others = tuple(other for other in tasks[n + 1 :] if frozenset((task, other)) not in source.same_job)
            jobs += [ForecastJob(name, task, others[start : start + 25], at.study.seed, at.study.forecast_timings, own_times=brings_times(name), beside=True) for start in range(0, len(others), 25)]
    with at.pool(initializer=take, initargs=(runs,)) as pool:
        rows = [row for some in pool.map(forecast_pairs, jobs) for row in some]
    found = {
        "tasks": {name: [task for task in database(name).tasks if any(runs[name, task])] for name in at.names},
        "right_alone": {name: {task: [sum(run is not None for run in runs[name, task]), len(runs[name, task])] for task in database(name).tasks} for name in at.names}, "pairs": rows,
    }
    return {"controls": controlled, "summary": {name: both_parts(name, found, []) for name in at.names}, **found}


# --- Runs with news go on


def draw_runs(
    rows: list[dict[str, Any]], number: int, rng: random.Random, timings: Callable[[str, tuple[str, str], tuple[int, int]], Sequence[int | None]], which: str = "news",
) -> list[Draw]:
    """Runs with news, or of another kind in `Foretold`. Each one is drawn as often, on average, as it counts in the average over all pairs.

    Every draw is independent of the others, so a run can come up twice, each time with replies of its own. Until
    31 December the places in the list were equally far apart, with one random start. Then the chance of a result
    depends on the order of the list, and the exact limits of `highest_chance` do not hold for every order.
    """
    units = [(row, a, b, count / row["ways"]) for row in rows for a, b, count in row[f"with_{which}"]]
    ends = list(accumulate(weight for *_unit, weight in units))
    if not ends or not ends[-1]:
        return []
    drawn, known = [], {}
    for _ in range(number):
        place = rng.random() * ends[-1]
        unit = min(bisect_right(ends, place), len(units) - 1)
        row, a, b, weight = units[unit]
        if unit not in known:
            known[unit] = timings(row["database"], tuple(row["tasks"]), (a, b))
        some = known[unit]
        inside = min(len(some) - 1, int((place - ends[unit] + weight) / weight * len(some)))
        drawn.append(Draw(row["database"], tuple(row["tasks"]), (a, b), some[max(0, inside)]))
    return drawn


class OwnReplies:
    """Stands between an agent and the model. What the agent was told alone is answered as it was then. All other replies belong to one drawn run.

    Without this, two drawn runs that begin with the same runs alone could get the same reply, and would still count as two.
    """

    def __init__(self, model: OneReplyPerSet, own: int) -> None:
        self._model, self._own, self.is_alone = model, own, True
        self._then: dict[str, dict[str, Any]] = {}

    def reply(self, messages: list[dict[str, Any]], tools: list[dict[str, Any]], label: dict[str, Any], reply_set: int) -> dict[str, Any]:
        request = json.dumps(messages)
        if self.is_alone:
            self._then[request] = self._model.reply(messages, tools, label, reply_set)
        return self._then.get(request) or self._model.reply(messages, tools, label, self._own)


def agents_of(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], sets: tuple[int, int], own: int | None = None) -> StudyOrders:
    """Both agents, after each has done its task alone. Nobody is asked anything more yet."""
    agents = []
    for task, number in zip(tasks, sets):
        replies = model if own is None else OwnReplies(model, own)
        agents.append(source.agent(replies, task, number))  # type: ignore[arg-type]
        run_alone(source, agents[-1])
        if isinstance(replies, OwnReplies):
            replies.is_alone = False
    return StudyOrders(source, tuple(agents), 0, every_order=False)  # type: ignore[arg-type]


def is_error(source: Database, orders: StudyOrders, steps: Steps, judge: Judge | None) -> bool:
    """The turns are needed only if the judge calls the end wrong, or if there is no judge."""
    if judge and judge(orders.ends[orders.end(steps)], [], [], {}):
        return False
    return heard(source, orders, steps) not in (heard(source, orders, orders.steps_in_turn(first)) for first in (0, 1))


class OtherTimes(StudyOrders):
    """The same agents, but every reply that one of them did not give alone takes so many seconds more, or less."""

    def __init__(self, source: Database, agents: tuple[TaskAgent, TaskAgent], more: float) -> None:
        super().__init__(source, agents, 0, every_order=False)
        self._more, self._alone = more, [run_alone(source, agent).texts for agent in agents]

    def seconds(self, state: str, agent: int) -> float:
        told, seconds = json.loads(state)[1 + agent][1], super().seconds(state, agent)
        is_new = self.agents[agent].step(told).thinks and told != self._alone[agent][: len(told)]  # a second call in one reply needs no time
        return max(0.0, seconds + self._more) if is_new else seconds


def go_on(source: Database, model: OneReplyPerSet, draw: Draw, timing: Timing, other_times: Sequence[float] = ()) -> dict[str, Any]:
    """The whole run. Up to the first news every reply is stored, so the model is asked only for what follows.

    With `other_times`, the same run once more for each of them, with the same table of replies. So it costs requests only
    where an agent then hears something that it has not heard before.
    """
    orders = agents_of(source, model, draw.tasks, draw.sets, draw.own)
    alone, steps = orders.requests(), timed_steps(orders, timing)
    end = orders.end(steps)
    asked, error = orders.requests() - alone, is_error(source, orders, steps, judge_of(source, draw.tasks))
    damage = error and orders.ends[end] not in {orders.ends[turn] for turn in orders.turns}
    cost, shifted = orders.requests(), {}
    for more in other_times:
        these = OtherTimes(source, orders.agents, more)  # type: ignore[arg-type]
        its_steps = timed_steps(these, timing)
        its_error = is_error(source, these, its_steps, judge_of(source, draw.tasks))
        its_damage = its_error and these.ends[these.end(its_steps)] not in {these.ends[turn] for turn in these.turns}
        shifted[f"{more:+g}"] = {"other_order": [agent for _state, agent in its_steps] != [agent for _state, agent in steps], "error": its_error, "damage": its_damage}
    notes = (agent.step(told).note for agent, (_made, told) in zip(orders.agents, json.loads(end)[1:]))
    return {
        "error": error, "double_booking": error and books_twice(source, draw.tasks)(orders.changed(end)), "damage": damage, "requests": asked, "requests_for_the_turns": cost - alone - asked,
        "requests_of_the_whole_run": orders.replies_used(end), "notes": sorted(filter(None, notes)),
        **({"with_other_times": shifted, "requests_for_other_times": orders.requests() - cost} if other_times else {}),
    }


def heard(source: Database, orders: StudyOrders, steps: Steps) -> tuple[list[str], list[str], str]:
    """What each agent was told, in a form that compares between orders, and the result."""
    told: tuple[list[str], list[str]] = ([], [])
    checks = WriteChecks(source, orders, ())
    for state, agent in steps:
        told[agent].append(checks.step(state, agent)[3])
    return *told, orders.ends[orders.end(steps)]


class DrawJob(NamedTuple):
    stored: Stored
    draw: Draw
    seed: str
    other_times: tuple[float, ...] = ()

    def timing(self) -> Timing:
        return timing_of(self.seed, database(self.draw.database), self.draw.tasks, self.draw.timing)


def continued(job: DrawJob) -> dict[str, Any]:
    """Worked out again from the stored replies."""
    try:
        return go_on(database(job.draw.database), replay(job.stored), job.draw, job.timing(), job.other_times)
    except NotRecorded:
        return {"unfinished": "a reply is missing"}


def draw_from(at: Context, runs: dict[tuple[str, str], list[Run | None]], forecast: dict[str, Any], name: str, which: str, number: int) -> list[Draw]:
    """Runs of one kind in `Foretold`. The same stage always draws the same ones."""
    source = database(name)

    def timings(_name: str, tasks: tuple[str, str], sets: tuple[int, int]) -> Sequence[int | None]:
        if brings_times(name):
            return [None]
        one, other = (runs[name, task][number] for task, number in zip(tasks, sets))
        assert one and other
        every = [timing_of(at.study.seed, source, tasks, n) for n in range(at.study.forecast_timings)]
        return getattr(foretell(source, one, other, every, lru_cache(partial(judge_of, source, tasks)), write_checks=which != "news"), which)  # type: ignore[no-any-return]

    seed = f"{at.study.seed}/continue/{name}" + ("" if which == "news" else f"/{which}")
    drawn = draw_runs([row for row in forecast["pairs"] if row["database"] == name], number, random.Random(seed), timings, which)
    return [draw._replace(own=(OWN | OWN_OF_NUMBERS)[which] + n) for n, draw in enumerate(drawn)]


def numbers_to_draw(study: Study, name: str) -> dict[str, int]:
    """How many runs of each kind, for one database.

    Only where two tasks can be judged together, the write checks are tested, too. That needs more runs with news,
    because harm after news is rare, but there are so many of these runs that it would count a lot. The published runs of
    a model are there for the rate alone (step 4.37), and the fewer runs are enough for that.
    """
    if database(name).benchmark not in HAVE_A_JUDGE:
        return {"news": study.continued_runs}
    return {
        "news": study.continued_runs if name.startswith(PUBLISHED) else study.continued_runs_with_checks, "in_error": study.errors_checked,
        "refused_in_error": study.refused_in_error, "refused_needlessly": study.refused_needlessly,
        "number_then_calls": study.another_number_then_calls, "number_at_the_end": study.another_number_at_the_end,
    }


ASKED_HERE = ("news", "in_error", *NUMBERS)  # the kinds of `numbers_to_draw` that this stage follows. The others belong to the write checks


def stage_continue(at: Context) -> dict[str, Any]:
    forecast, study, runs = at.read("forecast"), at.study, right_alone(at)
    drawn = [
        (kind, draw) for name in at.names for kind, number in numbers_to_draw(study, name).items() if kind in ASKED_HERE
        for draw in draw_from(at, runs, forecast, name, kind, number)
    ]
    jobs = [DrawJob(at.stored(), draw, study.seed, OTHER_TIMES if kind == "news" and brings_times(draw.database) else ()) for kind, draw in drawn]
    at.ask(lambda job: go_on(database(job.draw.database), at.model, job.draw, job.timing(), job.other_times), jobs, at.names)
    stored = at.stored()
    with at.pool() as pool:
        ends = list(pool.map(continued, [job._replace(stored=stored) for job in jobs], chunksize=4))
    at.missing("drawn runs", sum("unfinished" in end for end in ends))
    rows = [{"kind": kind, **draw._asdict(), **end} for (kind, draw), end in zip(drawn, ends)]
    return {
        "summary": {name: both_parts(name, forecast, [row for row in rows if row["database"] == name and "error" in row]) for name in at.names},
        "runs": rows,
    }


def groups_of(source: Database, tasks: Iterable[str]) -> tuple[str, str]:
    one, other = (group_of(source, task) for task in tasks)
    return one, other


Pair = tuple[str, str]


def once(_pair: Pair) -> float:
    return 1.0


def free_part(name: str, forecast: dict[str, Any], *, tasks: Sequence[str] = (), counts: Callable[[Pair], float] = once, share: Callable[[Pair], float] = once) -> Sums:
    """What the runs alone say, summed up over all pairs of these tasks. Without a list, they are the tasks that were done alone at least once.

    `counts` is how much a pair counts in the average, and `share` is the part of its runs for which its row speaks.
    """
    source, tasks = database(name), tasks or forecast["tasks"][name]
    sums = Sums(group_of(source, task) for task in tasks)
    for pair in combinations(tasks, 2):
        if frozenset(pair) not in source.same_job:
            sums.add(groups_of(source, pair), "pairs", counts(pair))
            if share is not once:
                sums.add(groups_of(source, pair), "both right", counts(pair) * share(pair))
    for row in forecast["pairs"]:
        if row["database"] == name:
            weight = counts(tuple(row["tasks"])) * share(tuple(row["tasks"]))
            for what in SHARES:
                if value := row.get(what):
                    sums.add(groups_of(source, row["tasks"]), what, value * weight)
    return sums


def measures_of(source: Database) -> list[str]:
    """Only WorkBench tells which meetings are at one time. And without a judge for two tasks, every run counts that no turn explains."""
    judged, meetings = source.benchmark in HAVE_A_JUDGE, hasattr(source.tools, "double_bookings")
    return [measure for measure in MEASURES if (judged or not measure.startswith("damage")) and (meetings or "double_bookings" not in measure)]


def with_live_part(source: Database, sums: Sums, rows: list[dict[str, Any]], measures: Sequence[str] = tuple(MEASURES), weight: Callable[[Pair], float] = once) -> dict[str, Any]:
    """The errors without news, the errors after news, and both together, each as a share of all runs of all pairs.

    `rows` are drawn runs, some with news and some that go wrong without. The second kind is there for one reason:
    a turn in which the later agent is told something new can leave the same wrong records, and only the model knows.
    Damage leaves such errors out.

    A drawn run stands for the same share of its kind as every other one. If the pairs in `sums` do not count the
    same, `weight` says how much a run of a pair counts.

    The intervals leave out one task at a time, or one template of WorkBench, and with it all its pairs and runs.
    The errors after news get none of their own, because few such errors say little about other tasks
    (scripts/check_after_news.py).
    """
    flags = sorted({MEASURES[measure][1] for measure in measures})
    for counter in (sums.all, *sums.of.values()):
        counter.update({f"{kind}, {what}": -counter[f"{kind}, {what}"] for kind in ASKED_HERE for what in ("runs", *flags)})  # of an earlier draw
    for row in rows:
        groups, much = groups_of(source, row["tasks"]), weight(tuple(row["tasks"]))
        for what, number in (("runs", 1), *((flag, FLAGS[flag](row)) for flag in flags)):
            sums.add(groups, f"{row['kind']}, {what}", number * much)
    news_runs = [row for row in rows if row["kind"] == "news"]

    def before(measure: str, left_out: str) -> float | None:
        free, flag = MEASURES[measure]
        share = sums.ratio(free, "pairs", left_out)
        if free == flag or not share:
            return share
        part = sums.ratio(f"in_error, {flag}", "in_error, runs", left_out)
        return None if part is None else share * part  # None if every drawn error has a task of this group. Then nobody knows how the others end, and there is no interval

    def after(measure: str, left_out: str) -> float | None:
        news, wrong = sums.ratio("news", "pairs", left_out), sums.ratio(f"news, {MEASURES[measure][1]}", "news, runs", left_out)
        return 0.0 if news == 0 else None if news is None or wrong is None else news * wrong

    def about(measure: str) -> dict[str, Any]:
        """The estimate, the most that the draw allows, and the interval to report."""
        wrong = sum(FLAGS[MEASURES[measure][1]](row) for row in news_runs)
        highest = highest_chance(wrong, len(news_runs)) if news_runs else 0.0

        def together(left_out: str) -> float | None:
            one, other = before(measure, left_out), after(measure, left_out)
            return None if one is None or other is None else one + other

        def at_most(left_out: str) -> float | None:
            one, news = before(measure, left_out), sums.ratio("news", "pairs", left_out)
            return None if one is None or news is None else one + news * highest

        def among(estimate: Callable[[str], float | None], left_out: str) -> float | None:
            one, other = estimate(left_out), sums.ratio(CAN_MATTER, "pairs", left_out)
            return one / other if one is not None and other else None

        def whole(change: Callable[[Callable[[str], float | None]], Callable[[str], float | None]]) -> dict[str, Any]:
            found, limit = (with_intervals(change(estimate), sums.groups) for estimate in (together, at_most))
            return {**found, "interval_95_to_report": to_report(found[LOG], limit[LOG], bool(wrong)), "at_most": limit}

        rate = whole(lambda estimate: partial(among, estimate)) if sums.all[CAN_MATTER] else None
        return {**whole(lambda estimate: estimate), "where_the_order_can_matter": rate and {what: rate[what] for what in ("value", "interval_95_to_report")}}

    free = {name: what for name, what in (*BESIDE.items(), (CAN_MATTER, CAN_MATTER)) if what != "double_booking" or "double_bookings" in measures}
    found = {name: with_intervals(lambda left_out, what=what: sums.ratio(what, "pairs", left_out), sums.groups) for name, what in free.items()}  # type: ignore[misc]
    if not rows:
        return found
    parts = {"errors_after_news": {"value": after("all_errors", "")}} if "all_errors" in measures else {}
    if "damage" in measures:
        parts |= {"damage_without_news": {"value": before("damage", "")}, "damage_after_news": {"value": after("damage", "")}}
    return found | parts | {measure: about(measure) for measure in measures}


@lru_cache(None)
def highest_chance(wrong: int, runs: int, doubt: float = 0.05) -> float:
    """If so many of these independent runs go wrong, their chance is below this with 95% certainty, or 1 - `doubt` (Clopper and Pearson)."""
    ways = [math.lgamma(runs + 1) - math.lgamma(n + 1) - math.lgamma(runs - n + 1) for n in range(wrong + 1)]  # in logarithms, because they get too large
    low, high = wrong / runs, 1.0
    while high - low > 1e-9:
        middle = (low + high) / 2
        so_few = sum(math.exp(some + n * math.log(middle) + (runs - n) * math.log1p(-middle)) for n, some in enumerate(ways))
        low, high = (middle, high) if so_few > doubt else (low, middle)
    return high


def lowest_chance(wrong: int, runs: int, doubt: float = 0.05) -> float:
    return 1 - highest_chance(runs - wrong, runs, doubt)


def to_report(log: Sequence[float] | None, limit: Sequence[float] | None, some_after_news: bool) -> list[float] | None:
    """The interval on a log scale (rule 11).

    There is none if one template is part of all errors, or if there is no error. In a check with known rates it would then often miss the truth.
    It says too little if no run went wrong after news. Then it goes at least up to the end of `limit`, in which these runs go wrong as often as the draw allows.
    """
    if log is None:
        return None
    return [log[0], log[1] if some_after_news or limit is None else max(log[1], limit[1])]


def with_intervals(estimate: Callable[[str], float | None], groups: list[str]) -> dict[str, Any]:
    return {**with_interval(estimate, groups), LOG: on_a_log_scale(estimate, groups)}


def over_kinds(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, float]:
    """The averages over all kinds of pairs instead of all pairs (rule 15). A kind is two templates of WorkBench, and elsewhere a single pair."""
    source, tasks = database(name), forecast["tasks"][name]
    size = Counter(source.kind(pair) for pair in combinations(tasks, 2) if frozenset(pair) not in source.same_job)

    def counts(pair: Pair) -> float:
        return 1 / size[source.kind(pair)]

    found = with_live_part(source, free_part(name, forecast, counts=counts), rows, measures_of(source), counts)
    return {"kinds": len(size), **{what: about["value"] for what, about in found.items()}}


def over_all_combinations(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Rule 22: the same rates among all combinations of runs alone, also those in which an agent fails by itself. Such a combination is never an error."""
    source, right = database(name), forecast["right_alone"][name]

    def share(pair: Pair) -> float:
        return math.prod(right[task][0] / right[task][1] for task in pair)

    sums = free_part(name, forecast, tasks=tuple(right), share=share)
    found = with_live_part(source, sums, rows, measures_of(source), share)
    kept = {what: {part: about[part] for part in ("value", "interval_95_to_report") if part in about} for what, about in found.items() if what != "news"}
    return {"pairs": int(sums.all["pairs"]), "share_in_which_both_do_their_task": sums.ratio("both right", "pairs"), **kept}


FREE, NAMED, MOVES, OTHER = "asks for a free time", "names the time", "moves a meeting", "books no meeting"


def asks_for(says: str) -> str:
    """What one task says about the time of a new meeting."""
    if re.search(r"\bfree\b|\btime i can do\b", says, re.I) and re.search(r"\b(book|schedule|meeting)\b", says, re.I):
        return FREE
    if re.search(r"\b(move|delay|push|postpone|shift)\b", says, re.I) and re.search(r"\bmeeting\b", says, re.I):
        return MOVES
    if re.search(r"\b(create|schedule|book|set up|add)\b.*\b(event|meeting|entry)\b", says, re.I) and not re.search(r"\bdid i\b|already (scheduled?|met)", says, re.I):
        return NAMED
    return OTHER


def double_bookings_by_request(source: Database, pairs: list[dict[str, Any]], every: float, news_runs: list[dict[str, Any]], news: float) -> dict[str, float]:
    """Rule 27: which requests end with two meetings at one time? As shares of all runs. Whoever asks for a free time wanted something else than a task that names the time."""
    found: Counter[str] = Counter()
    for tasks, value in [*((row["tasks"], row.get("double_booking", 0) / every) for row in pairs), *((row["tasks"], news / len(news_runs)) for row in news_runs if row["double_booking"])]:
        if value:
            found[" / ".join(sorted(asks_for(" ".join(source.says[task])) for task in tasks))] += value
    return dict(found.most_common())


def both_parts(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The summary of one database. `rows` are the drawn runs."""
    sums, pairs, measures = free_part(name, forecast), [row for row in forecast["pairs"] if row["database"] == name], measures_of(database(name))
    shares = with_live_part(database(name), sums, rows, measures)
    before, news = shares["errors_without_news"]["value"] or 0.0, shares["news"]["value"] or 0.0
    beside = {times for row in pairs for times in row.get("beside", ())}
    found = {
        "pairs": int(sums.all["pairs"]), "pairs_at_risk": sum(row["error"] > 0 for row in pairs), "pairs_with_news": sum(row["news"] > 0 for row in pairs),
        **shares, "at_most": before + news, "over_kinds_of_pairs": over_kinds(name, forecast, rows), "over_all_combinations": over_all_combinations(name, forecast, rows),
        "with_other_times": {times: {what: sum(row["beside"][times][share] for row in pairs) / sums.all["pairs"] for what, share in BESIDE.items() if what in shares} for times in sorted(beside)},
    }
    if "double_bookings" in measures:
        found["double_bookings_by_request"] = double_bookings_by_request(database(name), pairs, sums.all["pairs"], [row for row in rows if row["kind"] == "news"], news)
    numbers = [row for row in rows if row["kind"] in NUMBERS]
    checked, rows = [row for row in rows if row["kind"] == "in_error"], [row for row in rows if row["kind"] == "news"]
    found |= {"errors_without_news_checked": len(checked), "damage_among_the_checked": sum(row["damage"] for row in checked), "requests_to_check_them": sum(row["requests_for_the_turns"] for row in checked)}
    if not rows:
        return found
    wrong, every = sum(row["error"] for row in rows), shares["all_errors"]["value"] or 0.0
    chance = wrong / len(rows)
    return found | {
        "runs_that_went_on": len(rows), "errors_among_them": wrong, "damage_among_them": sum(row["damage"] for row in rows),
        "whole_runs_that_would_say_as_much": every * (1 - every) * len(rows) / (news**2 * chance * (1 - chance)) if 0 < chance < 1 else None,
        **{what: sum(row[what] for row in rows) for what in ("requests", "requests_for_the_turns", "requests_of_the_whole_run")},
        "notes": dict(Counter(note for row in rows for note in row["notes"])),
        "another_number": if_numbers_matter({kind: sums.all[kind] / sums.all["pairs"] for kind in NUMBERS}, numbers, {what: shares[what] for what in ("damage", "all_errors") if what in shares}),
        **({"with_other_times_after_news": with_other_times(rows, {what: shares[what]["value"] or 0.0 for what in shares if what in ("damage", "all_errors")}, news)} if "with_other_times" in rows[0] else {}),
    }


def doubt_about(share: float, number: int, runs: int, tail: float) -> tuple[float, float]:
    """How far the exact limits (Clopper and Pearson) lie below and above what was seen, as a part of all runs."""
    if not runs:
        return 0.0, share
    return share * (number / runs - lowest_chance(number, runs, tail)), share * (highest_chance(number, runs, tail) - number / runs)


def share_of_all_runs(parts: list[tuple[float, int, int]], known: float = 0.0) -> dict[str, Any]:
    """Each part is a kind of run: its share of all runs, how many were drawn, and how many of these count. `known` needs no draw.

    Each exact limit has its own distance from the estimate, and the distances are put together as Zou and Donner propose.
    """
    value, doubts = known + sum(share * number / runs for share, runs, number in parts if runs), [doubt_about(share, number, runs, 0.025) for share, runs, number in parts]
    return {"value": value, "interval_95": [value - math.hypot(*(below for below, _above in doubts)), value + math.hypot(*(above for _below, above in doubts))]}


def if_numbers_matter(shares: dict[str, float], rows: list[dict[str, Any]], main: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The same rates without assumption A6: an agent that only hears another number of a new record may do something else.

    `rows` are runs that A6 calls right. If even one of them goes wrong, A6 does not hold, and these numbers take the place of
    the main ones. If none does, they only show how much the draw leaves open. They are independent of the other drawn runs.
    """
    by_kind = {
        kind: {"share_of_all_runs": share, "runs": len(some), "errors": sum(row["error"] for row in some), "damage": sum(row["damage"] for row in some), "requests": sum(row["requests"] + row["requests_for_the_turns"] for row in some)}
        for kind, share in shares.items() for some in ([row for row in rows if row["kind"] == kind],)
    }
    found: dict[str, Any] = {"by_kind": by_kind, "these_numbers_count": any(one["errors"] for one in by_kind.values())}
    for measure, what in (("damage", "damage"), ("all_errors", "errors")):
        if measure in main:
            adds = share_of_all_runs([(one["share_of_all_runs"], one["runs"], one[what]) for one in by_kind.values()])
            value, interval, (low, high) = main[measure]["value"] or 0.0, main[measure]["interval_95_to_report"], adds["interval_95"]
            found[measure] = {
                "adds": adds, "value": value + adds["value"],
                "interval_95": interval and [value + adds["value"] - math.hypot(value - interval[0], adds["value"] - low), value + adds["value"] + math.hypot(interval[1] - value, high - adds["value"])],
            }
    return found


def with_other_times(rows: list[dict[str, Any]], main: dict[str, float], news: float) -> dict[str, Any]:
    """The same runs, if every reply after news takes some seconds less or more. Only the part after news changes."""
    found: dict[str, Any] = {"requests": sum(row["requests_for_other_times"] for row in rows)}
    for more in rows[0]["with_other_times"]:
        some = [row["with_other_times"][more] for row in rows]
        found[more] = {"runs_in_another_order": sum(one["other_order"] for one in some)}
        for measure, what in (("damage", "damage"), ("all_errors", "error")):
            if measure in main:
                change = sum(one[what] - row[what] for one, row in zip(some, rows))
                found[more] |= {f"{measure}_among_them": sum(one[what] for one in some), measure: main[measure] + news * change / len(rows)}
    return found
