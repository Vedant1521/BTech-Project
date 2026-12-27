"""Is the forecast right for agents that really run at the same time? (L2, rules 7 and 8 of docs/order-study-rules-draft.md)

Two more stages of scripts/run_order_study.py, after `forecast`:

    choose      picks the pairs with the highest forecast. No model is asked
    together    their tasks alone in fresh reply sets, then both agents of a pair at the same time, again and again

In `together` each agent has its own thread. Both start at once, every request is new, and a tool acts when its
call arrives. The program writes down who acted when. With these times and the stored replies, each run is
followed once more afterwards, and has to come out the same.

Only errors without news count, because only those are foretold. In a run without news, both agents did what they
do alone, so the run itself shows whether each did its task right. If one did not, the run counts as no error. The
forecast treats its runs alone in the same way, and it takes the reply times of the runs that it is compared with.
"""
from __future__ import annotations

import json
import math
import random
import sys
import threading
import time
from collections import Counter, defaultdict
from collections.abc import Callable
from functools import lru_cache, partial
from pathlib import Path
from statistics import fmean, stdev
from typing import TYPE_CHECKING, Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import ONE_AT_A_TIME
from order_study.databases import Database, database
from order_study.measures import chance_by_luck, t_quantile
from study_after_news import HAVE_A_JUDGE, foretell, judge_of
from study_orders import Run, StudyOrders, Timing, Unaware, new_numbers, run_alone, timed_steps
from study_pairs import Stored, alone_job, replay
from workflow_specs.original_tools import AdapterFault, Changed

if TYPE_CHECKING:
    from run_order_study import Context

FRESH = 1000  # the numbers of the fresh reply sets begin here
TOGETHER = 10_000  # and those of the overlapping runs here
CLOSE = 0.10  # a forecast that is this close counts as right
FEWEST = 0.05  # if it foretells fewer errors than this, being close proves nothing
Act = tuple[int, float, bool]  # which agent, when after the start, and whether a new reply of the model came before


# --- Which pairs


def choose(rows: list[dict[str, Any]], kind: Callable[[tuple[str, str]], tuple[str, ...]], number: int, same_kind: int, least: float, rng: random.Random) -> list[dict[str, Any]]:
    """The pairs with the highest forecast. No task twice, and not too many of one kind. Chance decides between equals."""
    chosen: list[dict[str, Any]] = []
    used: set[str] = set()
    kinds: Counter[tuple[str, ...]] = Counter()
    for row in sorted(rng.sample(rows, len(rows)), key=lambda row: -row["error"]):
        pair = (row["tasks"][0], row["tasks"][1])
        if len(chosen) == number or row["error"] < least:
            break
        if not used & set(pair) and kinds[kind(pair)] < same_kind:
            chosen.append({"database": row["database"], "tasks": list(pair), "kind": list(kind(pair)), "first_forecast": row["error"]})
            used |= set(pair)
            kinds[kind(pair)] += 1
    return chosen


def stage_choose(at: Context) -> dict[str, Any]:
    study, forecast, pairs, gates = at.study, at.read("forecast"), [], {}
    for name in (name for name in at.names if database(name).benchmark in HAVE_A_JUDGE):
        rows = [row for row in forecast["pairs"] if row["database"] == name]
        chosen = choose(rows, database(name).kind, study.live_pairs, study.same_kind, study.least_forecast, random.Random(f"{study.seed}/choose/{name}"))
        pairs += [{**row, "runs": math.ceil(study.live_runs / len(chosen)), "fresh_sets": math.ceil(study.fresh_runs_alone / (2 * len(chosen)))} for row in chosen]
        gates[name] = "passed" if len(chosen) >= study.fewest_live_pairs else f"not passed: only {len(chosen)} pairs, and {study.fewest_live_pairs} are needed"
    return {"gate": gates, "pairs": pairs}


# --- Two agents at the same time


class Stopped(Exception):
    """The other agent could not go on."""


def run_together(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], reply_set: int) -> list[Act]:
    """Both agents start at once. A tool acts as soon as its call arrives, but never two at a time."""
    agents = [source.agent(model, task, reply_set) for task in tasks]
    records: list[Changed] = [{}]
    acts: list[Act] = []
    failed: list[BaseException] = []
    ready, at_the_tools, begin = threading.Barrier(2), threading.Lock(), [0.0, 0.0]

    def work(number: int) -> None:
        told: list[str] = []
        try:
            ready.wait()
            begin[number] = time.monotonic()
            while (step := agents[number].step(told)).call:
                with at_the_tools:
                    if failed:
                        raise Stopped
                    with ONE_AT_A_TIME:
                        reply = source.tools.call(records[-1], *step.call)
                    records.append(reply.changed)
                    acts.append((number, time.monotonic(), step.thinks))
                told.append(reply.text)
        except BaseException as problem:
            failed.append(problem)

    threads = [threading.Thread(target=work, args=(number,)) for number in (0, 1)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    if failed:
        raise failed[0]
    return [(agent, moment - min(begin), thinks) for agent, moment, thinks in acts]


class RunLog:
    """One line when a run starts and one when it ends. A run that was cut off starts anew, with new requests."""

    def __init__(self, path: Path) -> None:
        self.path, self._lock = path, threading.Lock()
        self.starts: Counter[str] = Counter()
        self.done: dict[str, dict[str, Any]] = {}
        if path.exists():
            text = path.read_text(encoding="utf-8")
            if text and not text.endswith("\n"):
                raise ValueError(f"{path} ends in a partial line. Check it, then remove that line by hand.")
            for line in text.splitlines():
                self._take(json.loads(line))

    def _take(self, entry: dict[str, Any]) -> None:
        if "acts" in entry:
            self.done[entry["run"]] = entry
        else:
            self.starts[entry["run"]] += 1

    def add(self, entry: dict[str, Any]) -> None:
        with self._lock:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as out:
                out.write(json.dumps(entry, sort_keys=True) + "\n")
            self._take(entry)

    def follow(self, source: Database, model: OneReplyPerSet, tasks: tuple[str, str], number: int) -> None:
        name = f"{source.name}/{'/'.join(tasks)}/{number}"
        if name in self.done:
            return
        attempt = self.starts[name]
        if attempt >= 100:
            raise RuntimeError(f"{name} was cut off 100 times")
        self.add({"run": name})
        reply_set = TOGETHER + 100 * number + attempt  # so no stored reply of a run that was cut off is used
        self.add({"run": name, "reply_set": reply_set, "acts": run_together(source, model, tasks, reply_set)})


# --- The same run once more, from what was stored


class Recorded(Timing):
    """The times of a real run. After its last act, an agent takes as long as in some other act of the same pair."""

    def __init__(self, acts: list[Act], others: list[float], seed: str) -> None:
        super().__init__(seed, 0)
        self._others = others
        self._waits: list[list[tuple[float, bool]]] = [[], []]
        last = [0.0, 0.0]
        for agent, moment, thinks in acts:
            self._waits[agent].append((moment - last[agent], thinks))
            last[agent] = moment

    def reply(self, agent: int, n: int) -> float:
        waits = [seconds for seconds, thinks in self._waits[agent] if thinks]
        return waits[n] if n < len(waits) else self._nth(agent, "reply", n, lambda rng: rng.choice(self._others))

    def tool(self, agent: int, n: int) -> float:
        waits = self._waits[agent]
        return waits[n][0] if n < len(waits) and not waits[n][1] else 0.0


def thinking_times(runs: list[list[Act]]) -> list[float]:
    """How long the agents of one pair took for a reply, over all its runs."""
    found = []
    for acts in runs:
        last = [0.0, 0.0]
        for agent, moment, thinks in acts:
            found += [moment - last[agent]] if thinks else []
            last[agent] = moment
    return found or [0.0]


def as_alone(source: Database, orders: StudyOrders, agent: int, acts: list[tuple[str, int]]) -> Run | None:
    """What this agent did in the overlapping run, if it was told nothing new. Then it did the same as alone.

    Its calls are made again on records that hold only its own changes.
    """
    changed: Changed = {}
    run = Run([], [], [], frozenset(), frozenset(), {}, 0, 0, "", "", [])
    numbers: dict[str, dict[str, str]] = {}
    told: list[str] = []
    for state, who in acts:
        if who != agent:
            continue
        call, move = orders.next_call(agent, json.loads(state)[1 + agent][1]), orders.moves[state][agent]
        assert call
        now = source.tools.call(orders.changed(state), *call)
        mine = source.tools.renumbered(call, numbers)
        reply = source.tools.call(changed, *mine)
        if source.tools.told(reply) != source.tools.told(now):
            return None
        numbers = new_numbers(source.tools, call[0], now.text, reply.text, numbers)
        changed = reply.changed
        told.append(now.text)
        run = run._replace(
            calls=[*run.calls, mine], texts=[*run.texts, reply.text], told=[*run.told, source.tools.told(reply)], reads=run.reads | reply.reads, writes=run.writes | reply.writes,
            changed=changed, refused=run.refused + reply.refused, thinks=[*run.thinks, move.thinks],
        )
    step = orders.agents[agent].step(told)
    return run._replace(replies=step.replies, note=step.note, said=orders.agents[agent].last_words[tuple(told)])


def look_at(source: Database, model: OneReplyPerSet, tasks: tuple[str, str], run: dict[str, Any], judge: Any) -> dict[str, Any]:
    """One finished run: was somebody told something new, did both do their task right, and is the end an overlap error?"""
    acts: list[Act] = [(agent, moment, thinks) for agent, moment, thinks in run["acts"]]
    orders = StudyOrders(source, tuple(source.agent(model, task, run["reply_set"]) for task in tasks), 0, every_order=False)  # type: ignore[arg-type]
    timing = Recorded(acts, [0.0], "")
    steps = timed_steps(orders, timing)
    if [agent for _state, agent in steps] != [agent for agent, *_more in acts] or [orders.moves[state][agent].thinks for state, agent in steps] != [thinks for *_more, thinks in acts]:
        raise AdapterFault(f"{run['run']} does not come out the same when it is followed again")
    alone = [as_alone(source, orders, agent, steps) for agent in (0, 1)]
    found = {"news": None in alone, "right": None, "error": False, "requests": orders.replies_used(orders.end(steps))}
    if alone[0] and alone[1]:
        found["right"] = all(source.done(task, one.said, one.calls, one.changed) for task, one in zip(tasks, alone) if one)
        said, again = foretell(source, alone[0], alone[1], [timing], lambda: judge), Unaware(source, alone[0], alone[1], every_order=False)
        if said.news or again.ends[again.end(timed_steps(again, timing))] != orders.ends[orders.end(steps)]:
            raise AdapterFault(f"{run['run']}: nobody is told anything new, but the runs alone do not end the same")
        found["error"] = bool(found["right"] and said.in_error)
    return found


class TogetherJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    runs: list[dict[str, Any]]
    sets: tuple[int, ...]  # the fresh ones, for the runs alone
    seed: str


def compare_pair(job: TogetherJob) -> dict[str, Any]:
    """The overlapping runs of one pair, and what its fresh runs alone say about them with the same reply times."""
    source, model = database(job.database), replay(job.stored)
    judge = lru_cache(partial(judge_of, source, job.tasks))
    alone = [[alone_job((job.stored, job.database, task, reply_set)) for reply_set in job.sets] for task in job.tasks]
    if any(run is None for runs in alone for run in runs):
        return {"unfinished": "a run alone misses a reply"}
    try:
        seen = [look_at(source, model, job.tasks, run, judge()) for run in job.runs]
    except NotRecorded:
        return {"unfinished": "an overlapping run misses a reply"}
    others = thinking_times([run["acts"] for run in job.runs])
    timings: list[Timing] = [Recorded([(a, m, t) for a, m, t in run["acts"]], others, f"{job.seed}/{run['run']}") for run in job.runs]
    right = [[bool(run and source.done(task, run.said, run.calls, run.changed)) for run in runs] for task, runs in zip(job.tasks, alone)]
    error = news = 0
    for one, one_right in zip(alone[0], right[0]):
        for other, other_right in zip(alone[1], right[1]):
            assert one and other
            said = foretell(source, one, other, timings, judge)
            news += len(said.news)
            error += len(said.in_error) if one_right and other_right else 0
    ways = len(job.sets) ** 2 * len(timings)
    return {
        "runs": len(seen), "errors": sum(one["error"] for one in seen), "runs_with_news": sum(one["news"] for one in seen), "requests": sum(one["requests"] for one in seen),
        "runs_without_news_in_which_an_agent_failed": sum(one["right"] is False for one in seen),
        "right_alone_in_the_fresh_sets": [f"{sum(some)} of {len(some)}" for some in right], "forecast": error / ways, "forecast_of_news": news / ways,
    }


def stage_together(at: Context) -> dict[str, Any]:
    study, chosen = at.study, at.read("choose")
    pairs = [row for row in chosen["pairs"] if chosen["gate"][row["database"]] == "passed"]
    names, log = {row["database"] for row in pairs}, RunLog(at.out / "together.jsonl")
    fresh = [tuple(range(FRESH, FRESH + row["fresh_sets"])) for row in pairs]

    def at_home(n: int) -> Database:
        return database(pairs[n]["database"])

    alone = sorted((reply_set, n, task) for n, row in enumerate(pairs) for reply_set in fresh[n] for task in row["tasks"])
    at.ask(lambda job: run_alone(at_home(job[1]), at_home(job[1]).agent(at.model, job[2], job[0])), alone, names)
    # The pairs take turns, so a change of the service over time reaches all of them.
    runs = sorted((number, n) for n, row in enumerate(pairs) for number in range(row["runs"]))
    at.ask(lambda job: log.follow(database(pairs[job[1]]["database"]), at.model, tuple(pairs[job[1]]["tasks"]), job[0]), runs, names, parallel=max(1, at.parallel // 2))
    done: dict[int, list[dict[str, Any]]] = defaultdict(list)
    missing = 0
    for number, n in runs:
        run = log.done.get(f"{pairs[n]['database']}/{'/'.join(pairs[n]['tasks'])}/{number}")
        missing += run is None
        done[n] += [run] if run else []
    at.missing("overlapping runs", missing)
    jobs = [TogetherJob(at.stored(), row["database"], tuple(row["tasks"]), done[n], fresh[n], study.seed) for n, row in enumerate(pairs)]
    with at.pool() as pool:
        found = list(pool.map(compare_pair, jobs))
    at.missing("pairs", sum("unfinished" in one for one in found))
    rows = [{**row, **one} for row, one in zip(pairs, found)]
    return {
        "gate": chosen["gate"], "summary": {name: compare([row for row in rows if row["database"] == name and "errors" in row]) for name in sorted(names)},
        "runs_that_were_cut_off": sum(log.starts.values()) - len(log.done), "pairs": rows,
    }


# --- Is the forecast right?


class Gap(NamedTuple):
    """The share of errors in overlapping runs minus the forecast, over pairs that have no task in common."""

    value: float
    error: float
    pairs: int
    foretold: float  # the average forecast

    def interval(self, level: float) -> tuple[float, float]:
        wide = t_quantile((1 + level) / 2, self.pairs - 1) * self.error if self.error else 0.0
        return self.value - wide, self.value + wide

    def is_close(self, level: float) -> bool:
        low, high = self.interval(level)
        return self.foretold >= FEWEST and -CLOSE < low and high < CLOSE

    def verdict(self, level: float) -> str:
        """Rule 12."""
        low, high = self.interval(level)
        return "right" if self.is_close(level) else "wrong" if abs(self.value) > CLOSE and not low <= 0 <= high else "cannot tell"


def gap(seen: list[float], foretold: list[float]) -> Gap:
    differences = [one - other for one, other in zip(seen, foretold, strict=True)]
    return Gap(fmean(differences), stdev(differences) / math.sqrt(len(differences)), len(differences), fmean(foretold))


def compare(rows: list[dict[str, Any]]) -> dict[str, Any]:
    if len(rows) < 2:
        return {"pairs": len(rows)}

    def about(seen: str, foretold: str) -> dict[str, Any]:
        found = gap([row[seen] / row["runs"] for row in rows], [row[foretold] for row in rows])
        return {
            "in_overlapping_runs": fmean(row[seen] / row["runs"] for row in rows), "foretold": found.foretold,
            "difference": found.value, "interval_95": list(found.interval(0.95)), "verdict": found.verdict(0.95), "chance_by_luck": chance_by_luck(found.is_close),
        }

    return {"pairs": len(rows), "runs": sum(row["runs"] for row in rows), "errors": about("errors", "forecast"), "news": about("runs_with_news", "forecast_of_news"), "requests": sum(row["requests"] for row in rows)}
