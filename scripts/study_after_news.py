"""All overlap errors of all pairs, with the fewest requests (T10 in docs/order-theory.md, step 4.36).

Runs alone say, for every pair of tasks, how often an overlapping run ends in an error without anybody being told
something new, and how often somebody is told something new. What happens after such news, only the model knows.
So we draw some of the runs with news and let the agents go on from there. In all other runs, and up to the first
news, the recorded replies are enough.

These are two more stages of scripts/run_order_study.py. Both come after `alone`:

    forecast    what the runs alone say about all pairs
    continue    draws runs with news, lets the agents go on, and adds up both parts

An error is a run that the benchmark's own judge calls wrong and that no turn explains, although both agents did
their task right alone. A benchmark without such a judge counts the runs that no turn explains.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterable
from functools import lru_cache, partial
from itertools import combinations
from pathlib import Path
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import ONE_AT_A_TIME
from order_study.databases import Database, Judge, database
from study_orders import Run, Steps, StudyOrders, Timing, Unaware, run_alone, share_a_written_record, timed_steps
from study_pairs import Stored, WriteChecks, replay
from study_recorded_runs import Sums, group_of, with_interval

if TYPE_CHECKING:
    from run_order_study import Context

HAVE_A_JUDGE = ("WorkBench", "practice")  # of the records after two tasks. The others judge one task at a time


class Foretold(NamedTuple):
    """What two runs alone say about the same agents at the same time."""

    errors: int  # among the timings without news
    news: list[int]  # the timings in which somebody is told something new


class Draw(NamedTuple):
    """An overlapping run in which somebody is told something new."""

    database: str
    tasks: tuple[str, str]
    sets: tuple[int, int]  # which of its runs alone each agent begins with
    timing: int


def timing_of(seed: str, source: Database, tasks: Iterable[str], number: int) -> Timing:
    """The same for every model."""
    return Timing(f"{seed}/{source.name}/{'/'.join(tasks)}", number)


def judge_of(source: Database, tasks: tuple[str, str]) -> Judge | None:
    if not source.judge or source.benchmark not in HAVE_A_JUDGE:
        return None
    with ONE_AT_A_TIME:  # it runs the benchmark's answer programs, and several agents go on at once
        return source.judge(*tasks)


def foretell(source: Database, one: Run, other: Run, timings: list[Timing], judge: Callable[[], Judge | None]) -> Foretold:
    if not share_a_written_record(one, other):
        return Foretold(0, [])
    alone, errors, news = Unaware(source, one, other, every_order=False), 0, []
    for number, timing in enumerate(timings):
        end = alone.end(timed_steps(alone, timing))
        if not alone.is_settled(end):
            news.append(number)
        elif not alone.explained(alone.ends[end]):
            known = judge()
            errors += not (known and known(alone.ends[end], [], [], {}))
    return Foretold(errors, news)


# --- What the runs alone say


_RUNS: dict[tuple[str, str], list[Run | None]] = {}  # in a worker process, only the runs in which the agent did its task


def take(runs: dict[tuple[str, str], list[Run | None]]) -> None:
    _RUNS.clear()
    _RUNS.update(runs)


class ForecastJob(NamedTuple):
    database: str
    task: str
    others: tuple[str, ...]
    seed: str
    timings: int


def forecast_pairs(job: ForecastJob) -> list[dict[str, Any]]:
    source, found = database(job.database), []
    for other in job.others:
        pair = (job.task, other)
        ways = [(a, b, one, two) for a, one in enumerate(_RUNS[job.database, job.task]) if one for b, two in enumerate(_RUNS[job.database, other]) if two]
        if not ways:
            continue
        timings = [timing_of(job.seed, source, pair, number) for number in range(job.timings)]
        judge = lru_cache(partial(judge_of, source, pair))  # only made if somebody needs it
        said = [(a, b, foretell(source, one, two, timings, judge)) for a, b, one, two in ways]
        every = len(ways) * job.timings
        found.append({
            "database": job.database, "tasks": list(pair), "ways": len(ways),
            "error": sum(one.errors for _a, _b, one in said) / every, "news": sum(len(one.news) for _a, _b, one in said) / every,
            "with_news": [[a, b, len(one.news)] for a, b, one in said if one.news],
        })
    return found


def right_alone(at: Context) -> dict[tuple[str, str], list[Run | None]]:
    """The runs alone in which the agent did its task. The others are no use, because an error has to come from the overlap."""
    return {
        (name, task): [run if run and database(name).done(task, run.said, run.calls, run.changed) else None for run in runs]
        for (name, task), runs in at.agents_alone().items()
    }


def stage_forecast(at: Context) -> dict[str, Any]:
    runs, jobs = right_alone(at), []
    for name in at.names:
        source = database(name)
        tasks = [task for task in source.tasks if any(runs[name, task])]
        for n, task in enumerate(tasks):
            others = tuple(other for other in tasks[n + 1 :] if frozenset((task, other)) not in source.same_job)
            jobs += [ForecastJob(name, task, others[start : start + 25], at.study.seed, at.study.forecast_timings) for start in range(0, len(others), 25)]
    with at.pool(initializer=take, initargs=(runs,)) as pool:
        rows = [row for some in pool.map(forecast_pairs, jobs) for row in some]
    found = {"tasks": {name: [task for task in database(name).tasks if any(runs[name, task])] for name in at.names}, "pairs": [row for row in rows if row["error"] or row["news"]]}
    return {"summary": {name: both_parts(name, found, []) for name in at.names}, **found}


# --- Runs with news go on


def draw_runs(rows: list[dict[str, Any]], number: int, rng: random.Random, news: Callable[[str, tuple[str, str], tuple[int, int]], list[int]]) -> list[Draw]:
    """Runs with news. Each one is drawn as often, on average, as it counts in the average over all pairs.

    The places are equally far apart with a random start (systematic sampling), so every part of the list gets its share.
    """
    units = [(row, a, b, count / row["ways"]) for row in rows for a, b, count in row["with_news"]]
    total = sum(weight for *_unit, weight in units)
    if not total:
        return []
    start, drawn, passed, unit = rng.random(), [], 0.0, 0
    for n in range(number):
        place = (n + start) * total / number
        while unit < len(units) - 1 and passed + units[unit][3] <= place:
            passed += units[unit][3]
            unit += 1
        row, a, b, weight = units[unit]
        with_news = news(row["database"], tuple(row["tasks"]), (a, b))
        inside = min(len(with_news) - 1, int((place - passed) / weight * len(with_news)))
        drawn.append(Draw(row["database"], tuple(row["tasks"]), (a, b), with_news[inside]))
    return drawn


def agents_of(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], sets: tuple[int, int]) -> StudyOrders:
    """Both agents, after each has done its task alone. Nobody is asked anything more yet."""
    agents = tuple(source.agent(model, task, number) for task, number in zip(tasks, sets))
    for agent in agents:
        run_alone(source, agent)
    return StudyOrders(source, agents, 0, every_order=False)  # type: ignore[arg-type]


def is_error(source: Database, orders: StudyOrders, steps: Steps, judge: Judge | None) -> bool:
    """The turns are needed only if the judge calls the end wrong, or if there is no judge."""
    if judge and judge(orders.ends[orders.end(steps)], [], [], {}):
        return False
    return heard(source, orders, steps) not in (heard(source, orders, orders.steps_in_turn(first)) for first in (0, 1))


def go_on(source: Database, model: OneReplyPerSet, draw: Draw, timing: Timing) -> dict[str, Any]:
    """The whole run. Up to the first news every reply is stored, so the model is asked only for what follows."""
    orders = agents_of(source, model, draw.tasks, draw.sets)
    alone, steps = orders.requests(), timed_steps(orders, timing)
    end = orders.end(steps)
    asked, error = orders.requests() - alone, is_error(source, orders, steps, judge_of(source, draw.tasks))
    notes = (agent.step(told).note for agent, (_made, told) in zip(orders.agents, json.loads(end)[1:]))
    return {
        "error": error, "requests": asked, "requests_for_the_turns": orders.requests() - alone - asked,
        "requests_of_the_whole_run": orders.replies_used(end), "notes": sorted(filter(None, notes)),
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

    def timing(self) -> Timing:
        return timing_of(self.seed, database(self.draw.database), self.draw.tasks, self.draw.timing)


def continued(job: DrawJob) -> dict[str, Any]:
    """Worked out again from the stored replies."""
    try:
        return go_on(database(job.draw.database), replay(job.stored), job.draw, job.timing())
    except NotRecorded:
        return {"unfinished": "a reply is missing"}


def stage_continue(at: Context) -> dict[str, Any]:
    forecast, study, runs = at.read("forecast"), at.study, right_alone(at)

    def news(name: str, tasks: tuple[str, str], sets: tuple[int, int]) -> list[int]:
        one, other = (runs[name, task][number] for task, number in zip(tasks, sets))
        assert one and other
        source = database(name)
        return foretell(source, one, other, [timing_of(study.seed, source, tasks, number) for number in range(study.forecast_timings)], lambda: None).news

    drawn = [
        draw for name in at.names for draw in draw_runs(
            [row for row in forecast["pairs"] if row["database"] == name], study.continued_runs, random.Random(f"{study.seed}/continue/{name}"), news,
        )
    ]
    jobs = [DrawJob(at.stored(), draw, study.seed) for draw in drawn]
    at.ask(lambda job: go_on(database(job.draw.database), at.model, job.draw, job.timing()), jobs, at.names)
    stored = at.stored()
    with at.pool() as pool:
        ends = list(pool.map(continued, [job._replace(stored=stored) for job in jobs], chunksize=4))
    at.missing("runs with news", sum("unfinished" in end for end in ends))
    rows = [{**draw._asdict(), **end} for draw, end in zip(drawn, ends)]
    return {
        "summary": {name: both_parts(name, forecast, [row for row in rows if row["database"] == name and "error" in row]) for name in at.names},
        "runs": rows,
    }


def groups_of(source: Database, tasks: Iterable[str]) -> tuple[str, str]:
    one, other = (group_of(source, task) for task in tasks)
    return one, other


def free_part(name: str, forecast: dict[str, Any]) -> Sums:
    """What the runs alone say, summed up over all pairs."""
    source, tasks = database(name), forecast["tasks"][name]
    sums = Sums(group_of(source, task) for task in tasks)
    for pair in combinations(tasks, 2):
        if frozenset(pair) not in source.same_job:
            sums.add(groups_of(source, pair), "pairs", 1)
    for row in forecast["pairs"]:
        if row["database"] == name:
            for what in ("error", "news"):
                sums.add(groups_of(source, row["tasks"]), what, row[what])
    return sums


def with_live_part(source: Database, sums: Sums, rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The errors without news, the errors after news, and both together, each as a share of all runs of all pairs.

    The intervals leave out one task at a time, or one template of WorkBench, and with it all its pairs and runs.
    """
    for what in ("went on", "error after news"):
        for counter in (sums.all, *sums.of.values()):
            counter[what] = 0
    for row in rows:
        sums.add(groups_of(source, row["tasks"]), "went on", 1)
        sums.add(groups_of(source, row["tasks"]), "error after news", row["error"])

    def share(what: str, per: str = "pairs") -> Callable[[str], float | None]:
        return lambda left_out: sums.ratio(what, per, left_out)

    def after_news(left_out: str) -> float | None:
        news, wrong = share("news")(left_out), share("error after news", "went on")(left_out)
        return 0.0 if news == 0 else None if news is None or wrong is None else news * wrong

    def all_errors(left_out: str) -> float | None:
        before, after = share("error")(left_out), after_news(left_out)
        return None if before is None or after is None else before + after

    found = {"errors_without_news": with_interval(share("error"), sums.groups), "news": with_interval(share("news"), sums.groups)}
    return found | {"errors_after_news": with_interval(after_news, sums.groups), "all_errors": with_interval(all_errors, sums.groups)} if rows else found


def both_parts(name: str, forecast: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The summary of one database. `rows` are the runs that went on."""
    sums, pairs = free_part(name, forecast), [row for row in forecast["pairs"] if row["database"] == name]
    shares = with_live_part(database(name), sums, rows)
    before, news = shares["errors_without_news"]["value"] or 0.0, shares["news"]["value"] or 0.0
    found = {
        "pairs": int(sums.all["pairs"]), "pairs_at_risk": sum(row["error"] > 0 for row in pairs), "pairs_with_news": sum(row["news"] > 0 for row in pairs),
        **shares, "at_most": before + news,
    }
    if not rows:
        return found
    wrong, every = sum(row["error"] for row in rows), shares["all_errors"]["value"] or 0.0
    chance = wrong / len(rows)
    return found | {
        "runs_that_went_on": len(rows), "errors_among_them": wrong,
        # If none of n independent runs goes wrong, the chance is below this with 95% certainty.
        "all_errors_at_most_if_none_was_found": None if wrong else before + news * (1 - 0.05 ** (1 / len(rows))),
        "whole_runs_that_would_say_as_much": every * (1 - every) * len(rows) / (news**2 * chance * (1 - chance)) if 0 < chance < 1 else None,
        **{what: sum(row[what] for row in rows) for what in ("requests", "requests_for_the_turns", "requests_of_the_whole_run")},
        "notes": dict(Counter(note for row in rows for note in row["notes"])),
    }
