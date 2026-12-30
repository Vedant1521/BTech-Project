"""Everything the order study reads off one pair of agents: main measures, side measures and the confirmation.

No model is called here. Every number is worked out again from the stored replies.
"""
from __future__ import annotations

import hashlib
import json
import random
import sys
from collections import Counter
from collections.abc import Collection, Iterable
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.files import in_parts
from live_agents.k1 import NotRecorded, ReplyLog
from live_agents.task_agent import OneReplyPerSet
from measure_original_tasks import ONE_AT_A_TIME, EveryOrder, _call
from order_study.databases import Database, database
from order_study.measures import excess, excess_error, never_in_turn, order_effect, seen_in_turn
from study_methods import LATER_STARTS, NATURAL, ReplySet, average_of, compare_searches, on_stored_replies, one_run, reply_set
from study_orders import (
    LATER, MEASURED, TIMINGS, Run, State, Steps, StudyOrders, Timing, Unaware, new_numbers, run_alone, search, share_a_written_record, timed_steps,
)
from workflow_specs.original_tools import Call, Changed
from workflow_specs.write_checks import CALENDAR, RECORD, WHOLE_CALENDAR, Effect, Knowledge, effect, learn, refused_by

CHECKS = {"record": (RECORD,), "calendar": (CALENDAR,), "both": (RECORD, CALENDAR)}
ALL_LOOKS = "all looks"  # would the agent have been told the same if it had started only now? (T9 in docs/order-theory.md)


class Stored(NamedTuple):
    log: Path
    model: str
    options: str
    attempts: int  # so that a longer log is read again


def all_replies(path: Path) -> ReplyLog:
    """The replies of this folder and of the parts that teammates made. New ones go into this folder."""
    log = ReplyLog(path)
    for other in in_parts(path):
        part = ReplyLog(other)
        if twice := log.replies.keys() & part.replies.keys():
            raise ValueError(f"{len(twice)} replies in {other} are stored already")
        if log.model and part.model not in ("", log.model):
            raise ValueError(f"The replies in {other} are from {part.model}, not {log.model}")
        log.replies |= part.replies
        log.attempts, log.usd, log.model = log.attempts + part.attempts, log.usd + part.usd, log.model or part.model
    return log


@lru_cache(maxsize=1)
def replay(stored: Stored) -> OneReplyPerSet:
    return OneReplyPerSet(all_replies(stored.log), stored.model, json.loads(stored.options))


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


class WriteChecks:
    """Which write checks would refuse a call, in any order of these agents."""

    def __init__(self, source: Database, orders: EveryOrder, names: tuple[str, ...] = tuple(CHECKS)) -> None:
        self.source, self.orders, self.names = source, orders, names
        self._effects: dict[tuple[State, int], Effect] = {}

    def step(self, state: State, agent: int) -> tuple[str, Call, str, str, str]:
        """The records before, the call, what the tool said, the same in comparable form, and the records after."""
        changed, *agents = json.loads(state)
        call = self.orders.next_call(agent, agents[agent][1])
        assert call
        text, told, after, _refused = _call(self.source.tools, changed, json.dumps(call))
        return changed, call, text, told, after

    def effect(self, state: State, agent: int) -> Effect:
        if (found := self._effects.get((state, agent))) is None:
            before, call, text, _told, after = self.step(state, agent)
            found = self._effects[state, agent] = effect_of(self.source, json.loads(before), json.loads(after), call, text)
        return found

    def start(self, name: str) -> tuple[Any, ...]:
        """What the tools know about each agent at first."""
        return (None if name == ALL_LOOKS else Knowledge(),) * self.orders.number_of_agents

    def ask(self, name: str, state: State, agent: int, known: tuple[Any, ...]) -> tuple[bool, tuple[Any, ...]]:
        """Would this check refuse the agent's next call? And what do the tools know after the call, if they carry it out?"""
        if name == ALL_LOOKS:
            return self.orders.is_too_late(state, agent), known  # type: ignore[attr-defined]
        call = self.effect(state, agent)
        return bool(refused_by(CHECKS[name], call, known[agent])), learn(known, agent, call)

    def stopped(self, steps: Steps) -> tuple[str, ...]:
        """A check counts from its first refusal on. After that the agent would have read something new."""
        stopped = []
        for name in self.names:
            known = self.start(name)
            for state, agent in steps:
                refused, known = self.ask(name, state, agent, known)
                if refused:
                    stopped.append(name)
                    break
        return tuple(sorted(stopped))

    def let_pass(self, name: str, ends: Collection[State]) -> bool:
        """Does some order reach one of these ends although this check refuses nothing?"""
        todo = [(self.orders.start, self.start(name))]
        seen = set(todo)
        while todo:
            state, known = todo.pop()
            if state in ends:
                return True
            for agent, move in self.orders.moves[state].items():
                refused, learnt = self.ask(name, state, agent, known)
                if not refused and (following := (move.after, learnt)) not in seen:
                    seen.add(following)
                    todo.append(following)
        return False


class Reader:
    """Reads runs of one pair with the replies of one set. Runs with the same steps are read once."""

    def __init__(self, source: Database, tasks: tuple[str, str], orders: StudyOrders) -> None:
        self.source, self.orders, self.checks = source, orders, WriteChecks(source, orders)
        self.judge = source.judge(*tasks) if source.judge else None
        self._facts: dict[tuple[int, ...], Facts] = {}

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
            right, self.checks.stopped(steps), json.dumps([calls for calls, _texts in both], sort_keys=True), orders.replies_used(state),
        )

    def _shown(self, steps: Steps, agent: int) -> bool:
        """Its calls run again on records that hold only its own changes. If a reply is different, it was shown something."""
        own, numbers, first, last_change = "{}", {}, None, -1
        for number, (state, _agent) in enumerate(step for step in steps if step[1] == agent):
            before, call, text, told, after = self.checks.step(state, agent)
            if after != before:
                last_change = number
            if first is None:
                own_text, own_told, own, _refused = _call(self.source.tools, own, json.dumps(self.source.tools.renumbered(call, numbers)))
                if own_told != told:
                    first = number
                else:
                    numbers = new_numbers(self.source.tools, call[0], text, own_text, numbers)
        return first is not None and first < last_change


def effect_of(source: Database, before: Changed, after: Changed, call: Call, text: str) -> Effect:
    """What a call means for the write checks. WorkBench's rules are its own. The others follow the records a tool touched."""
    if source.benchmark == "WorkBench":
        return effect(before, after, call, text)
    with ONE_AT_A_TIME:
        reply = source.tools.call(before, *call)
    return effect_by_record(reply.reads, reply.writes)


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


class Touched(NamedTuple):
    """The records of an agent alone that were there before it began. Records that it made itself are left out, because the other agent never made the same."""

    changed: frozenset[tuple[str, str]]
    looked_up_or_changed: frozenset[tuple[str, str]]


def touched(source: Database, runs: Iterable[Run | None]) -> Touched:
    """Of all its runs together. The logs of WorkBench's tools only name whole tables, so the calls are made once more."""
    changed: set[tuple[str, str]] = set()
    every: set[tuple[str, str]] = set()
    for run in filter(None, runs):
        now: Changed = {}
        made: set[tuple[str, str]] = {WHOLE_CALENDAR}
        for call in run.calls:
            with ONE_AT_A_TIME:
                reply = source.tools.call(now, *call)
            meaning = effect_of(source, now, reply.changed, call, reply.text)
            now, made = reply.changed, made | (meaning.changed - meaning.must_be_current[RECORD])
            changed |= (meaning.changed & meaning.must_be_current[RECORD]) - made
            every |= meaning.seen - made
    return Touched(frozenset(changed), frozenset(every | changed))


def share_a_record(one: Touched, other: Touched) -> bool:
    """One agent changes a record that the other one looks up or changes. Whoever knows only the runs alone can check this without our theory."""
    return bool(one.changed & other.looked_up_or_changed or other.changed & one.looked_up_or_changed)


# --- One pair in the main runs


def measure_pair(job: PairJob, model: OneReplyPerSet | None = None, source: Database | None = None) -> dict[str, Any]:
    """`model` is for tests, and `source` for runs that had other tasks. Otherwise the stored replies are read."""
    source, model = source or database(job.database), model or replay(job.stored)
    all_orders: list[StudyOrders] = []
    all_alone: list[Unaware] = []
    for number in job.sets:
        try:
            orders = search(source, model, job.tasks, number, job.most_requests)
        except NotRecorded:
            return {"unfinished": f"a reply of set {number} is missing"}
        one, other = (run_alone(source, agent) for agent in orders.agents)
        if fault := order_must_not_matter(orders, one, other):
            return {"fault": f"{job.database}, {' and '.join(job.tasks)}, set {number}: {fault}"}
        all_orders.append(orders)
        all_alone.append(Unaware(source, one, other))
    readers = [Reader(source, job.tasks, orders) for orders in all_orders]
    turns = [tuple(orders.ends[state] for state in orders.turns) for orders in all_orders]
    usual = seen_in_turn(turns)  # type: ignore[arg-type]
    sets = [reply_set(orders, alone, known) for orders, alone, known in zip(all_orders, all_alone, usual)]
    searches = [compare_searches(one) for one in sets if one.orders.every_order]
    for number, (_sizes, fault) in zip(job.sets, searches):
        if fault:
            return {"fault": f"{job.database}, {' and '.join(job.tasks)}, set {number}: {fault}"}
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
                **from_the_runs_alone(sets, timings, runs),
                "methods": {NATURAL: natural(sets, steps)},
            }
            found["sets"] = [one_set(orders, one, both) for orders, one, both in zip(all_orders, runs, turns)]
        elif kind == LATER:
            found["methods"][LATER_STARTS] = natural(sets, steps)
    if len(searches) == len(sets):
        measured = [Timing(seed, number) for number in range(timed)]
        found["methods"] |= on_stored_replies(sets, measured, f"{seed}/methods")
        found["searches"] = {what: fmean(sizes[what] for sizes, _fault in searches) for what in searches[0][0]}
    return found


def natural(sets: list[ReplySet], steps: list[list[Steps]]) -> dict[str, float]:
    return average_of(one_run(one, run) for one, some in zip(sets, steps, strict=True) for run in some)


def from_the_runs_alone(sets: list[ReplySet], timings: list[Timing], runs: list[list[str]]) -> dict[str, float]:
    """What the runs alone say about each timed run, without a further reply. Shares of all timed runs, averaged over the reply sets."""
    rows = []
    for (orders, alone, usual, _known), results in zip(sets, runs, strict=True):
        in_turn = {orders.ends[state] for state in orders.turns}
        for timing, result in zip(timings, results, strict=True):
            said, unusual = alone.settled.get(alone.end(timed_steps(alone, timing))), result not in usual
            settled, odd = said is not None, said is not None and not alone.explained(said)
            foretold = settled and said not in usual
            rows.append((settled, said == result, foretold, foretold and unusual, said == result and result not in in_turn, odd, odd and unusual))
    names = (
        "without_news", "without_news_and_as_foretold", "foretold_unusual", "unusual_and_foretold", "never_in_turn_and_foretold",
        "explained_by_no_turn", "unusual_and_explained_by_no_turn",
    )
    return {name: fmean(column) for name, column in zip(names, zip(*rows, strict=True), strict=True)}


def order_must_not_matter(orders: StudyOrders, one: Run, other: Run) -> str:
    """If neither agent alone touches what the other one writes, every order has to end the same. Otherwise our code is wrong."""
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
    assert len(orders.turns) == 2  # this asks for their replies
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
