"""Everything the order study reads off one pair of agents: main measures, side measures and the confirmation.

No model is called here. Every number is worked out again from the stored replies.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.k1 import NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import _call
from order_study.databases import Database, database
from order_study.measures import excess, excess_error, never_in_turn, order_effect, seen_in_turn
from study_orders import (
    LATER, MEASURED, TIMINGS, Run, State, Steps, StudyOrders, Timing, new_numbers, renumbered, run_alone, search, share_a_written_record, timed_steps,
)
from workflow_specs.original_tools import Call
from workflow_specs.write_checks import CALENDAR, RECORD, WHOLE_CALENDAR, Effect, Knowledge, effect, learn, refused_by

CHECKS = {"record": (RECORD,), "calendar": (CALENDAR,), "both": (RECORD, CALENDAR)}
ORDERS_PER_SET, TRIALS = 20, 20  # for the testing methods that try several orders on the replies of one set


class Stored(NamedTuple):
    log: Path
    model: str
    options: str
    attempts: int  # so that a longer log is read again


@lru_cache(maxsize=1)
def replay(stored: Stored) -> OneReplyPerSet:
    return OneReplyPerSet(ReplyLog(stored.log), stored.model, json.loads(stored.options))


class PairJob(NamedTuple):
    stored: Stored
    database: str
    tasks: tuple[str, str]
    sets: tuple[int, ...]
    most_requests: int
    timed_runs: int
    timed_runs_above_limit: int
    seed: str

    def timing_seed(self) -> str:
        return f"{self.seed}/{self.database}/{'/'.join(self.tasks)}"


def alone_job(job: tuple[Stored, str, str, int]) -> Run | None:
    stored, name, task, reply_set = job
    try:
        return run_alone(database(name), database(name).agent(replay(stored), task, reply_set))
    except NotRecorded:
        return None


# --- What happened in one run


class Facts(NamedTuple):
    result: str
    refused: bool  # a tool refused a call
    shown: bool  # before its last change, an agent was told something that the other one did
    right: bool | None  # by the benchmark's own judge, if it has one
    stopped: tuple[str, ...]  # the write checks that would have refused a call
    calls: str  # what both agents did
    replies: int


class Reader:
    """Reads runs of one pair with the replies of one set. Runs with the same steps are read once."""

    def __init__(self, source: Database, tasks: tuple[str, str], orders: StudyOrders) -> None:
        self.source, self.orders = source, orders
        self.judge = source.judge(*tasks) if source.judge else None
        self._facts: dict[tuple[int, ...], Facts] = {}
        self._effects: dict[tuple[State, int], Effect] = {}

    def facts(self, steps: Steps) -> Facts:
        path = tuple(agent for _state, agent in steps)
        if path not in self._facts:
            self._facts[path] = self._read(steps)
        return self._facts[path]

    def _read(self, steps: Steps) -> Facts:
        orders, state = self.orders, self.orders.end(steps)
        both, right = orders.calls_and_replies(state), None
        if self.judge:
            said = [worker.last_words[tuple(texts)] for worker, (_calls, texts) in zip(orders.agents, both)]
            right = self.judge(orders.ends[state], said, [calls for calls, _texts in both], orders.changed(state))
        return Facts(
            orders.ends[state], any(orders.moves[s][agent].refused for s, agent in steps), any(self._shown(steps, agent) for agent in (0, 1)),
            right, self._stopped(steps), json.dumps([calls for calls, _texts in both], sort_keys=True), orders.replies_used(state),
        )

    def _step(self, state: State, agent: int) -> tuple[str, Call, str, str, str]:
        """The records before, the call, what the tool said, the same in comparable form, and the records after."""
        changed, *agents = json.loads(state)
        call = self.orders.agents[agent].step(agents[agent][1]).call
        assert call
        text, told, after, _refused = _call(self.source.tools, changed, json.dumps(call))
        return changed, call, text, told, after

    def _shown(self, steps: Steps, agent: int) -> bool:
        """Its calls run again on records that hold only its own changes. If a reply is different, it was shown something."""
        own, numbers, first, last_change = "{}", {}, None, -1
        for number, (state, _agent) in enumerate(step for step in steps if step[1] == agent):
            before, call, text, told, after = self._step(state, agent)
            if after != before:
                last_change = number
            if first is None:
                own_text, own_told, own, _refused = _call(self.source.tools, own, json.dumps(renumbered(call, numbers)))
                if own_told != told:
                    first = number
                else:
                    numbers |= new_numbers(text, own_text)
        return first is not None and first < last_change

    def _effect(self, state: State, agent: int) -> Effect:
        """What a call means for the write checks. WorkBench's rules are its own. The others follow the records a tool touched."""
        if (found := self._effects.get((state, agent))) is None:
            before, call, text, _told, after = self._step(state, agent)
            if self.source.benchmark == "WorkBench":
                found = effect(json.loads(before), json.loads(after), call, text)
            else:
                reply = self.source.tools.call(json.loads(before), *call)
                found = effect_by_record(reply.reads, reply.writes)
            self._effects[state, agent] = found
        return found

    def _stopped(self, steps: Steps) -> tuple[str, ...]:
        """A check counts from its first refusal on. After that the agent would have read something new."""
        known: tuple[Knowledge, ...] = (Knowledge(), Knowledge())
        stopped = set()
        for state, agent in steps:
            call = self._effect(state, agent)
            stopped |= {name for name, checks in CHECKS.items() if refused_by(checks, call, known[agent])}
            known = learn(known, agent, call)
        return tuple(sorted(stopped))


def effect_by_record(reads: frozenset[str], writes: frozenset[str]) -> Effect:
    """The same two checks for tools that name the records they touch. A tool that lists the calendar shows it as a whole."""
    calendar = "db:calendar.events"

    def records(some: frozenset[str]) -> set[tuple[str, str]]:
        return {tuple(name.removeprefix("db:").partition("/")[::2]) for name in some if not name.endswith("#keys")}  # type: ignore[misc]

    touched, written = records(reads | writes), records(writes)
    new = {record for record in written if f"db:{record[0]}#keys" in writes}
    looked = {WHOLE_CALENDAR} if f"{calendar}#keys" in reads and not writes else set()
    in_calendar = any(record[0] == "calendar.events" for record in written)
    return Effect(
        seen=frozenset(touched | looked), changed=frozenset(written | ({WHOLE_CALENDAR} if in_calendar else set())),
        must_be_current={RECORD: frozenset(written - new), CALENDAR: frozenset({WHOLE_CALENDAR} if any(r[0] == "calendar.events" for r in new) else ())},
    )


# --- One pair in the main runs


def measure_pair(job: PairJob, model: OneReplyPerSet | None = None) -> dict[str, Any]:
    """`model` is for tests. Otherwise the stored replies are read."""
    source, model = database(job.database), model or replay(job.stored)
    all_orders: list[StudyOrders] = []
    for reply_set in job.sets:
        try:
            all_orders.append(search(source, model, job.tasks, reply_set, job.most_requests))
        except NotRecorded:
            return {"unfinished": f"a reply of set {reply_set} is missing"}
        if fault := order_must_not_matter(source, all_orders[-1]):
            return {"fault": f"{job.database}, {' and '.join(job.tasks)}, set {reply_set}: {fault}"}
    readers = [Reader(source, job.tasks, orders) for orders in all_orders]
    turns = [tuple(orders.ends[state] for state in orders.turns) for orders in all_orders]
    usual = seen_in_turn(turns)  # type: ignore[arg-type]
    timed = job.timed_runs if all(orders.every_order for orders in all_orders) else job.timed_runs_above_limit
    seed, found = job.timing_seed(), {"timed_runs": timed, "timings": {}}
    for kind in TIMINGS:
        timings = [Timing(seed, number, kind) for number in range(timed)]
        try:
            steps = [[timed_steps(orders, timing) for timing in timings] for orders in all_orders]
        except NotRecorded:  # after a search that was cut short, only the measured timing has all its replies
            found["timings"][kind] = {"unfinished": True}
            continue
        runs = [[orders.ends[orders.end(one)] for one in some] for orders, some in zip(all_orders, steps)]
        error = excess_error(runs, turns)  # type: ignore[arg-type]
        found["timings"][kind] = {
            **order_effect(runs), "unusual": error["overlap"], "unusual_in_turn": error["in_turn"], "excess_error": error["excess"],
            "excess_error_by_other_sets": error["excess_by_other_sets"],
        }
        if kind == MEASURED:
            facts = [[reader.facts(one) for one in some] for reader, some in zip(readers, steps)]
            found |= {
                **found["timings"][kind], "never_in_turn": never_in_turn(runs, turns),  # type: ignore[arg-type]
                **side_measures(facts, usual), **by_judge(readers, facts),
                "worst_timing": max(range(timed), key=lambda t: (sum(one[t] not in known for one, known in zip(runs, usual)), -t)),
                "worse_turn": int(error["in_turn"][1] > error["in_turn"][0]),
                "methods": {"natural runs": natural(all_orders, steps, usual)},
            }
            found["sets"] = [one_set(orders, one, both) for orders, one, both in zip(all_orders, runs, turns)]
        elif kind == LATER:
            found["methods"]["natural runs with random start times"] = natural(all_orders, steps, usual)
    rng = random.Random(f"{seed}/methods")
    if all(orders.every_order for orders in all_orders):
        found["methods"]["random orders on stored replies"] = average_of([random_orders(o, known, rng) for o, known in zip(all_orders, usual) for _ in range(TRIALS)])
        found["methods"]["every order, one reply set after the other"] = average_of([depth_first(o, known, rng) for o, known in zip(all_orders, usual) for _ in range(TRIALS)])
    return found


def order_must_not_matter(source: Database, orders: StudyOrders) -> str:
    """If neither agent alone touches what the other one writes, every order has to end the same. Otherwise our code is wrong."""
    one, other = (run_alone(source, agent) for agent in orders.agents)
    if share_a_written_record(one, other):
        return ""
    results = set(orders.ends.values()) if orders.every_order else {orders.ends[state] for state in orders.turns}
    if len(results) > 1:
        return "order changes the result, although no written record is shared"
    if orders.every_order and any(len(texts) > 1 for texts in orders.replies.values()):
        return "order changes a reply, although no written record is shared"
    return ""


def label(result: str) -> str:
    return hashlib.sha256(result.encode()).hexdigest()[:12]


def one_set(orders: StudyOrders, runs: list[str], turns: tuple[str, ...]) -> dict[str, Any]:
    return {
        "requests": orders.requests(), "every_order": orders.every_order, "in_turn": [label(result) for result in turns],
        "ends": dict(sorted((label(result), n) for result, n in Counter(runs).items())),
        "results_of_every_order": len(set(orders.ends.values())) if orders.every_order else None,
        "notes": dict(Counter(step.note for worker in orders.agents for step in worker.steps.values() if step.note)),
    }


def side_measures(facts: list[list[Facts]], usual: list[set[str]]) -> dict[str, float]:
    """Shares of all timed runs, averaged over the reply sets. `unusual_...` counts runs that are unusual and something else."""
    rows = [(run, run.result not in known) for one, known in zip(facts, usual) for run in one]

    def share(counts: Any) -> float:
        return fmean(bool(counts(run, odd)) for run, odd in rows)

    differ = same_calls = 0.0
    for one in facts:
        results, both, pairs = Counter(run.result for run in one), Counter((run.result, run.calls) for run in one), len(one) ** 2
        calls = Counter(run.calls for run in one)
        differ += 1 - sum(n * n for n in results.values()) / pairs
        same_calls += (sum(n * n for n in calls.values()) - sum(n * n for n in both.values())) / pairs
    return {
        "unusual_and_no_tool_refused": share(lambda run, odd: odd and not run.refused),
        "unusual_and_shown_in_time": share(lambda run, odd: odd and run.shown),
        **{f"unusual_and_stopped_by_{name}": share(lambda run, odd, name=name: odd and name in run.stopped) for name in CHECKS},
        **{f"refused_needlessly_by_{name}": share(lambda run, odd, name=name: not odd and name in run.stopped) for name in CHECKS},
        "two_runs_of_one_set_differ": differ / len(facts),
        "two_runs_of_one_set_differ_with_the_same_calls": same_calls / len(facts),
    }


def by_judge(readers: list[Reader], facts: list[list[Facts]]) -> dict[str, Any]:
    """The same excess, but wrong by the benchmark's own judge instead of unusual."""
    if not readers[0].judge:
        return {}
    turns = [[reader.facts(reader.orders.steps_in_turn(first)).right for reader in readers] for first in (0, 1)]
    wrong = excess([fmean(not run.right for run in one) for one in facts], *([float(not right) for right in some] for some in turns))
    return {"wrong": wrong["overlap"], "wrong_in_turn": wrong["in_turn"], "excess_wrong": wrong["excess"], "excess_wrong_by_other_sets": wrong["excess_by_other_sets"]}


# --- RQ4: how many requests until the first unusual result?
#
# A method makes one attempt after the other, each with fresh replies. So it needs, on average, the
# requests of one attempt divided by the chance that an attempt finds something.


Attempt = tuple[int, bool]  # requests, and whether something unusual was found


def average_of(attempts: list[Attempt]) -> dict[str, float]:
    return {"requests_per_attempt": fmean(cost for cost, _found in attempts), "chance_per_attempt": fmean(found for _cost, found in attempts)}


def natural(all_orders: list[StudyOrders], steps: list[list[Steps]], usual: list[set[str]]) -> dict[str, float]:
    return average_of([
        (orders.replies_used(state), orders.ends[state] not in known)
        for orders, some, known in zip(all_orders, steps, usual) for state in (orders.end(one) for one in some)
    ])


def asked_at(orders: StudyOrders, state: State) -> set[tuple[int, str, int]]:
    """The requests behind the next step of both agents in this state."""
    found = set()
    for number, (worker, (_made, told)) in enumerate(zip(orders.agents, json.loads(state)[1:])):
        before = worker.step(told[:-1]).replies if told else 0
        found |= {(number, json.dumps(told), n) for n in range(before, worker.step(told).replies)}
    return found


def random_orders(orders: StudyOrders, known: set[str], rng: random.Random) -> Attempt:
    asked: set[Any] = set()
    for _ in range(ORDERS_PER_SET):
        state = orders.start
        asked |= asked_at(orders, state)
        while moves := orders.moves[state]:
            state = moves[rng.choice(sorted(moves))].after
            asked |= asked_at(orders, state)
        if orders.ends[state] not in known:
            return len(asked), True
    return len(asked), False


def depth_first(orders: StudyOrders, known: set[str], rng: random.Random) -> Attempt:
    asked, seen, todo = set(), set(), [orders.start]
    while todo:
        if (state := todo.pop()) in seen:
            continue
        seen.add(state)
        asked |= asked_at(orders, state)
        if not (moves := orders.moves[state]) and orders.ends[state] not in known:
            return len(asked), True
        todo += rng.sample([move.after for move in moves.values()], len(moves))
    return len(asked), False


# --- Confirmation with fresh reply sets


class ConfirmJob(NamedTuple):
    pair: PairJob  # its sets are the fresh ones
    main_sets: tuple[int, ...]
    worst_timing: int
    worse_turn: int


def confirm_orders(job: ConfirmJob, model: OneReplyPerSet, reply_set: int) -> tuple[StudyOrders, State]:
    """Only the worst order and both turns, so only their replies are needed."""
    pair = job.pair
    orders = search(database(pair.database), model, pair.tasks, reply_set, pair.most_requests, every_order=False)
    return orders, orders.end(timed_steps(orders, Timing(pair.timing_seed(), job.worst_timing)))


def confirm_pair(job: ConfirmJob, model: OneReplyPerSet | None = None) -> dict[str, Any]:
    """Unusual here means: taking turns gave it in none of the main reply sets. So the fresh sets do not depend on each other."""
    model, usual = model or replay(job.pair.stored), set()
    try:
        for reply_set in job.main_sets:
            orders = search(database(job.pair.database), model, job.pair.tasks, reply_set, job.pair.most_requests, every_order=False)
            usual |= {orders.ends[state] for state in orders.turns}
        bad, bad_in_turn = [], []
        for reply_set in job.pair.sets:
            orders, state = confirm_orders(job, model, reply_set)
            bad.append(orders.ends[state] not in usual)
            bad_in_turn.append(orders.ends[orders.turns[job.worse_turn]] not in usual)
    except NotRecorded:
        return {"unfinished": "a reply is missing"}
    return {"worst_order_unusual": bad, "turn_unusual": bad_in_turn}
