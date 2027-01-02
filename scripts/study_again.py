"""Does a run end the same if its agents go on from stored replies? (A7 in docs/order-theory.md, rule 28 of docs/order-study-rules-draft.md)

L1 is worked out from runs alone that go on after the first news. Nobody interrupts a real run like that. So this
calculation assumes that a model answers after news as it would have done in the real run, and as fast (A7). L2 tests the
forecast before any news, and not this.

Each session of L2 draws some of its overlapping runs in which somebody was told something new, and lets them go on once
more, directly after the overlapping runs and on the same machine. Until its first news, each agent does once more what
it did then, and when it did it. From there on every reply is new.

    again       compares both ends of these runs. It asks no model (a stage of scripts/run_order_study.py, after `together`)

Under A7, the first and the second end of a run come from the same lottery. So both ways go wrong equally often on average.
The same holds for the seconds that the first reply after news takes. Our server has to read the whole history again
for it, which it did not have to do in the real run. So we expect a difference there, and the stage `continue` says what
other times would change.
"""
from __future__ import annotations

import json
import random
import sys
from collections.abc import Callable, Iterable
from functools import partial
from pathlib import Path
from statistics import median
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet, TaskAgent
from order_study.databases import Database, database
from study_after_news import OwnReplies, books_twice, judge_of, timing_of
from study_excess import signed_interval
from study_orders import Steps, StudyOrders, timed_steps
from study_pairs import Stored, replay
from study_recorded_runs import Sums
from study_together import Recorded, RunLog, TogetherJob, how_it_ends, look_at_all, name_of, runs_of, until_news
from workflow_specs.original_tools import AdapterFault

if TYPE_CHECKING:
    from run_order_study import Context

OWN_AGAIN, OF_A_SESSION = 1_000_000, 1_000  # where the reply sets of these runs begin, and how many numbers each session has


class Again(StudyOrders):
    """Up to its first news, an agent needs as long for a call as it did then. After that, as long as its new reply takes."""

    def __init__(self, source: Database, agents: tuple[TaskAgent, TaskAgent], then: list[list[str]], waits: list[list[float]]) -> None:
        super().__init__(source, agents, 0, every_order=False)
        self._then, self._waits = then, waits

    def seconds(self, state: str, agent: int) -> float:
        told = json.loads(state)[1 + agent][1]
        n = len(told)
        return self._waits[agent][n] if n < len(self._waits[agent]) and told == self._then[agent][:n] else super().seconds(state, agent)


class AgainJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    run: dict[str, Any]  # a line of together.jsonl
    own: int  # the reply set for everything after the first news


def first_part(source: Database, model: OneReplyPerSet, job: AgainJob) -> tuple[StudyOrders, Steps, list[list[str]], list[int | None]]:
    """The run as it was: its steps, what each agent was told, and which of these tool replies was its first news."""
    orders = StudyOrders(source, tuple(source.agent(model, task, job.run["reply_set"]) for task in job.tasks), 0, every_order=False)  # type: ignore[arg-type]
    steps = timed_steps(orders, Recorded([(agent, moment, thinks) for agent, moment, thinks in job.run["acts"]], [0.0], ""))
    told = [told for _made, told in json.loads(orders.end(steps))[1:]]
    found = [until_news(source, orders, agent, steps) for agent in (0, 1)]
    return orders, steps, told, [len(run.calls) if news else None for run, news in found]


def once_more(source: Database, model: OneReplyPerSet, job: AgainJob) -> dict[str, Any]:
    """How the run ended then and how it ends now."""
    orders, steps, told, news = first_part(source, model, job)
    judge, twice = judge_of(source, job.tasks), books_twice(source, job.tasks)
    agents, waits, last = [], [], [0.0, 0.0]
    moments: list[list[float]] = [[], []]
    for agent, moment, _thinks in job.run["acts"]:
        moments[agent].append(moment - last[agent])
        last[agent] = moment
    for agent, task in enumerate(job.tasks):
        replies, known = OwnReplies(model, job.own), len(told[agent]) if (first := news[agent]) is None else first
        agents.append(source.agent(replies, task, job.run["reply_set"]))  # type: ignore[arg-type]
        for n in range(known + 1):  # all that it was asked before the news. They are stored
            agents[-1].step(told[agent][:n])
        replies.is_alone = False
        waits.append(moments[agent][: known + 1])
    again = Again(source, tuple(agents), told, waits)  # type: ignore[arg-type]
    before = again.requests()
    its_steps = timed_steps(again, timing_of("", source, job.tasks, None))
    until = min(place for place, _agent in news_in(steps, news))
    if its_steps[: until + 1] != steps[: until + 1]:
        raise AdapterFault(f"{job.run['run']} does not come out the same up to the first news")
    end, its_end = orders.end(steps), again.end(its_steps)
    _place, who = min(news_in(steps, news))
    heard = told[who][: news[who] + 1]  # type: ignore[operator]
    then, now = (how_it_ends(some.ends[state], some.changed(state), judge, twice) for some, state in ((orders, end), (again, its_end)))
    return {
        "wrong_then": not then["ends_right"], "wrong_again": not now["ends_right"], "double_booking_then": then["double_booking"], "double_booking_again": now["double_booking"],
        "seconds_then": orders.agents[who].step(heard).seconds, "seconds_again": again.agents[who].step(heard).seconds, "requests": again.requests() - before,
    }


def news_in(steps: Steps, news: list[int | None]) -> list[tuple[int, int]]:
    """For each agent with news: the place in the run of the act that brings it, and the agent."""
    found, made = [], [0, 0]
    for place, (_state, agent) in enumerate(steps):
        if made[agent] == news[agent]:
            found.append((place, agent))
        made[agent] += 1
    return found


def followed(job: AgainJob) -> dict[str, Any]:
    """Worked out again from the stored replies."""
    try:
        return once_more(database(job.database), replay(job.stored), job)
    except NotRecorded:
        return {"unfinished": "a reply is missing"}


def draw(at: Context, log: RunLog, rows: list[dict[str, Any]], sessions: Iterable[int]) -> list[AgainJob]:
    """The same number in every session, from its finished overlapping runs with news. Chance alone picks them, and the result of a run plays no part."""
    places = [(session, row) for session in sessions for row in rows]
    jobs = [TogetherJob(at.stored(), row["database"], tuple(row["tasks"]), [run for number in runs_of(row, session) if (run := log.done.get(name_of(row, number)))], (), at.study.seed) for session, row in places]  # type: ignore[arg-type]
    with at.pool() as pool:
        seen = list(pool.map(look_at_all, jobs))
    with_news: dict[tuple[int, str], list[tuple[TogetherJob, dict[str, Any]]]] = {}
    for (session, row), job, some in zip(places, jobs, seen):
        with_news.setdefault((session, row["database"]), []).extend((job, run) for run, one in zip(job.runs, some or ()) if one["news"])
    found = []
    for (session, name), some in with_news.items():
        number = at.study.runs_again * (session + 1) // at.study.sessions - at.study.runs_again * session // at.study.sessions
        drawn = random.Random(f"{at.study.seed}/again/{name}/{session}").sample(some, min(number, len(some)))
        found += [AgainJob(at.stored(), name, job.tasks, run, OWN_AGAIN + OF_A_SESSION * session + n) for n, (job, run) in enumerate(drawn)]
    return found


def go_on_again(at: Context, log: RunLog, rows: list[dict[str, Any]], session: int) -> None:
    """The requests of one session. Its overlapping runs are finished."""
    jobs = draw(at, log, rows, [session])
    at.ask(lambda job: once_more(database(job.database), at.model, job), jobs, {job.database for job in jobs})


def stage_again(at: Context) -> dict[str, Any]:
    at.read("together")  # all runs are here
    chosen = at.read("choose")
    rows = [row for which in ("pairs", "pairs_beside") for row in chosen[which] if chosen["gate"][row["database"]] == "passed"]
    drawn = draw(at, RunLog(at.out / "together.jsonl"), rows, range(at.study.sessions)) if rows else []
    with at.pool() as pool:
        ends = list(pool.map(followed, drawn, chunksize=4))
    at.missing("runs that go on once more", sum("unfinished" in end for end in ends))
    found = [{"database": job.database, "tasks": list(job.tasks), "run": job.run["run"], "own": job.own, **end} for job, end in zip(drawn, ends)]
    return {"summary": {name: compare([row for row in found if row["database"] == name and "unfinished" not in row]) for name in dict.fromkeys(job.database for job in drawn)}, "runs": found}


def compare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """The second end minus the first one, over the drawn runs. The intervals leave out one pair of tasks at a time, because runs of a pair are alike."""
    pair_of: Callable[[dict[str, Any]], str] = lambda row: "/".join(row["tasks"])
    sums = Sums(dict.fromkeys(map(pair_of, rows)))
    for row in rows:
        group, other = (pair_of(row), pair_of(row)), row["seconds_again"] is not None and row["seconds_then"] is not None
        sums.add(group, "runs", 1)
        sums.add(group, "more wrong", row["wrong_again"] - row["wrong_then"])
        sums.add(group, "timed", other)
        sums.add(group, "more seconds", row["seconds_again"] - row["seconds_then"] if other else 0.0)
    found: dict[str, Any] = {
        "runs": len(rows), "pairs": len(sums.groups), **{what: sum(row[what] for row in rows) for what in ("wrong_then", "wrong_again", "double_booking_then", "double_booking_again", "requests")},
        "wrong_only_then": sum(row["wrong_then"] and not row["wrong_again"] for row in rows), "wrong_only_again": sum(row["wrong_again"] and not row["wrong_then"] for row in rows),
    }
    if rows:
        found["more_wrong_again"] = signed_interval(partial(sums.ratio, "more wrong", "runs"), sums.groups)
        found["more_seconds_again"] = signed_interval(partial(sums.ratio, "more seconds", "timed"), sums.groups)
        for what in ("seconds_then", "seconds_again"):
            found[f"median_{what}"] = median(some) if (some := [row[what] for row in rows if row[what] is not None]) else None
    return found
