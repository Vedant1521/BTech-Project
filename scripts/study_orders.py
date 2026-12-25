"""How the order study runs one agent, compares two of them, and follows their orders (docs/order-study-program.md)."""
from __future__ import annotations

import json
import math
import random
import re
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import ONE_AT_A_TIME, _call
from order_study.databases import CHANGES_RECORDS, CHANGES_REPLY, Database
from run_live_pilot import LiveOrders, Unfinished
from size_order_study import SPREAD, THINK_MEDIAN_S, TOOL_S
from workflow_specs.original_tools import AdapterFault, Call, Changed

MEASURED, EQUAL, SLOWER, LATER, STEPS = (
    "measured", "equal reply times", "one agent three times slower", "random start times", "random choice at every step",
)
TIMINGS = (MEASURED, EQUAL, SLOWER, LATER, STEPS)
LATEST_START_S = 20.0  # about as long as one agent needs alone
State = str
Steps = list[tuple[State, int]]  # each state and the agent that acts in it


# --- One agent alone


class Run(NamedTuple):
    """What an agent did alone."""

    calls: list[Call]
    texts: list[str]  # what the tools said
    told: list[str]  # the same in a form that compares between orders
    reads: frozenset[str]
    writes: frozenset[str]
    changed: Changed
    refused: int
    replies: int  # of the model
    note: str  # "unreadable" or "stopped", if the agent did not end by itself
    said: str  # its last words


def run_alone(database: Database, worker: TaskAgent) -> Run:
    calls: list[Call] = []
    texts: list[str] = []
    told: list[str] = []
    reads: set[str] = set()
    writes: set[str] = set()
    changed: Changed = {}
    refused = 0
    while (step := worker.step(texts)).call:
        with ONE_AT_A_TIME:
            reply = database.tools.call(changed, *step.call)
            told.append(database.tools.told(reply))
        calls.append(step.call)
        texts.append(reply.text)
        changed, refused = reply.changed, refused + reply.refused
        reads |= reply.reads
        writes |= reply.writes
    return Run(calls, texts, told, frozenset(reads), frozenset(writes), changed, refused, step.replies, step.note, worker.last_words[tuple(texts)])


# --- Do two tasks meet? Worked out from the two runs alone, without a model


def share_a_written_record(one: Run, other: Run) -> bool:
    return bool(one.writes & (other.reads | other.writes) or other.writes & one.reads)


def new_numbers(before: str, now: str) -> dict[str, str]:
    """Two replies that say the same, except for the numbers of new records: which number became which."""
    if before == now:
        return {}
    words, words_now = re.findall(r"\w+", before), re.findall(r"\w+", now)
    if len(words) != len(words_now):
        raise AdapterFault(f"these should differ only in the numbers of new records: {before[:200]!r} and {now[:200]!r}")
    return {old: new for old, new in zip(words, words_now) if old != new}


def renumbered(call: Call, numbers: dict[str, str]) -> Call:
    if not numbers:
        return call

    def change(value: Any) -> Any:
        if isinstance(value, str):
            return re.sub(r"\w+", lambda word: numbers.get(word[0], word[0]), value)
        if isinstance(value, list):
            return [change(item) for item in value]
        return {key: change(item) for key, item in value.items()} if isinstance(value, dict) else value

    return call[0], change(call[1])


def meeting(database: Database, one: Run, other: Run) -> str:
    """What some order of these two runs changes first: a reply, only the final records, or nothing.

    As long as an agent is told the same as when it ran alone, it does the same. So nothing has to be
    asked of the model before the first reply that differs, and then the pair meets.
    """
    if not share_a_written_record(one, other):
        return ""
    runs, results = (one, other), set()
    todo: list[tuple[str, tuple[int, str], tuple[int, str]]] = [("{}", (0, "{}"), (0, "{}"))]
    seen = set(todo)
    while todo:
        changed, *agents = todo.pop()
        ended = True
        for agent, (made, numbers) in enumerate(agents):
            run = runs[agent]
            if made == len(run.calls):
                continue
            ended, known = False, json.loads(numbers)
            text, told, after, _refused = _call(database.tools, changed, json.dumps(renumbered(run.calls[made], known)))
            if told != run.told[made]:
                return CHANGES_REPLY
            moved = (made + 1, json.dumps({**known, **new_numbers(run.texts[made], text)}, sort_keys=True))
            state = (after, *((moved, agents[1]) if agent == 0 else (agents[0], moved)))
            if state not in seen:
                seen.add(state)
                todo.append(state)
        if ended:
            results.add(database.result(json.loads(changed)))
    return CHANGES_RECORDS if len(results) > 1 else ""


# --- Two live agents in every order


class OnDemand(dict[str, Any]):
    """Works out an entry when it is first needed."""

    def __init__(self, work_out: Callable[[str], Any]) -> None:
        super().__init__()
        self._work_out = work_out

    def __missing__(self, key: str) -> Any:
        self[key] = self._work_out(key)
        return self[key]


class StudyOrders(LiveOrders):
    """Two live agents with the replies of one set, in every order or, if that needs too many requests, only as far as asked."""

    def __init__(self, database: Database, agents: tuple[TaskAgent, TaskAgent], most_requests: int, *, every_order: bool = True) -> None:
        self.database, self.most_requests, self.every_order = database, most_requests, every_order
        super().__init__(database.tools, *agents)  # type: ignore[arg-type]
        self.turns = tuple(self.run_in_turn(agents) for agents in ((0, 1), (1, 0)))

    def follow(self) -> None:
        if self.every_order:
            try:
                super().follow()
                return
            except Unfinished:
                self.every_order = False
        self.most_requests = math.inf  # type: ignore[assignment]
        self.moves, self.ends = OnDemand(self._moves), OnDemand(lambda state: self.result(self.changed(state)))

    def result(self, changed: Changed) -> str:
        return self.database.result(changed)

    def end(self, steps: Steps) -> State:
        return self.moves[steps[-1][0]][steps[-1][1]].after if steps else self.start

    def steps_in_turn(self, first: int) -> Steps:
        state, steps = self.start, []
        for agent in (first, 1 - first):
            while agent in self.moves[state]:
                steps.append((state, agent))
                state = self.moves[state][agent].after
        return steps

    def calls_and_replies(self, state: State) -> list[tuple[list[Call], list[str]]]:
        """What each agent has done and heard when this state is reached."""
        found = []
        for worker, (_made, told) in zip(self.agents, json.loads(state)[1:]):
            found.append(([worker.step(told[:n]).call for n in range(len(told))], told))
        return found  # type: ignore[return-value]

    def replies_used(self, state: State) -> int:
        """How often the model answered in a run that ends here."""
        return sum(worker.step(told).replies for worker, (_made, told) in zip(self.agents, json.loads(state)[1:]))


def search(database: Database, model: OneReplyPerSet, pair: tuple[str, str], reply_set: int, most_requests: int, *, every_order: bool = True) -> StudyOrders:
    one, other = (database.agent(model, task, reply_set) for task in pair)
    return StudyOrders(database, (one, other), most_requests, every_order=every_order)


# --- Timed runs


class Timing:
    """How long the replies and tool calls of both agents take.

    An agent's nth reply takes the same time in every reply set, whatever happened before. That makes
    "the same timing with other replies" a fair comparison.
    """

    def __init__(self, seed: str, number: int, kind: str = MEASURED) -> None:
        self.kind = kind
        self._rng = {(agent, what): random.Random(f"{seed}/{kind}/{number}/{agent}/{what}") for agent in (0, 1) for what in ("reply", "tool", "start")}
        self._known: dict[tuple[int, str], list[float]] = {}
        self._slower = number % 2  # each agent is the slow one equally often

    def _nth(self, agent: int, what: str, n: int, draw: Callable[[random.Random], float]) -> float:
        known = self._known.setdefault((agent, what), [])
        while len(known) <= n:
            known.append(draw(self._rng[agent, what]))
        return known[n]

    def reply(self, agent: int, n: int) -> float:
        if self.kind == EQUAL:
            return THINK_MEDIAN_S
        seconds = self._nth(agent, "reply", n, lambda rng: rng.lognormvariate(math.log(THINK_MEDIAN_S), SPREAD))
        return 3 * seconds if self.kind == SLOWER and agent == self._slower else seconds

    def tool(self, agent: int, n: int) -> float:
        return self._nth(agent, "tool", n, lambda rng: rng.uniform(0, 2 * TOOL_S))

    def start(self, agent: int) -> float:
        return self._nth(agent, "start", 0, lambda rng: rng.uniform(0, LATEST_START_S)) if self.kind == LATER else 0.0

    def coin(self, n: int) -> int:
        """Who acts in the nth step, if both can and every step is a random choice."""
        return int(self._nth(0, "start", n, lambda rng: rng.random()) < 0.5)


def timed_steps(orders: StudyOrders, timing: Timing) -> Steps:
    """Both agents work at the same time. The one whose next call is ready first acts."""
    state, steps = orders.start, []
    calls, replies = [0, 0], [1, 1]
    due = [timing.start(agent) + timing.reply(agent, 0) + timing.tool(agent, 0) for agent in (0, 1)]
    while moves := orders.moves[state]:
        if timing.kind == STEPS:
            agent = timing.coin(len(steps)) if len(moves) == 2 else next(iter(moves))
        else:
            agent = min(moves, key=due.__getitem__)
        steps.append((state, agent))
        state = moves[agent].after
        calls[agent] += 1
        upcoming = orders.moves[state].get(agent)
        if upcoming and upcoming.thinks:
            due[agent] += timing.reply(agent, replies[agent])
            replies[agent] += 1
        due[agent] += timing.tool(agent, calls[agent])
    return steps
