"""How the order study runs one agent, compares two of them, and follows their orders (docs/order-study-program.md)."""
from __future__ import annotations

import json
import math
import random
import sys
from collections.abc import Callable, Sequence
from functools import cached_property
from itertools import accumulate
from pathlib import Path
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from live_agents.task_agent import OneReplyPerSet, TaskAgent
from measure_original_tasks import ONE_AT_A_TIME, EveryOrder, _call
from order_study.databases import CHANGES_RECORDS, CHANGES_REPLY, Database
from run_live_pilot import LiveOrders, Unfinished
from size_order_study import SPREAD, THINK_MEDIAN_S, TOOL_S
from workflow_specs.original_tools import AdapterFault, Call, Changed, Numbers, OriginalTools

MEASURED, EQUAL, SLOWER, LATER, STEPS = (
    "measured", "equal reply times", "one agent three times slower", "random start times", "random choice at every step",
)
TIMINGS = (MEASURED, EQUAL, SLOWER, LATER, STEPS)
REAL, REAL_LATER = "every reply takes its own time", "every reply takes its own time, random start times"
LATEST_START_S = 20.0  # about as long as one agent needs alone
State = str
Steps = list[tuple[State, int]]  # each state and the agent that acts in it
Request = tuple[int, str, int]  # agent, the tool replies it has had, and which reply of the model after them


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
    thinks: list[bool]  # for each call: did it come with a new reply of the model?
    waits: list[float] | None = None  # for each call: how many seconds the replies before it took. Published runs do not say
    needed_a_yes: bool = False  # did it make a call only after the scripted customer had said yes?


def run_alone(database: Database, worker: TaskAgent) -> Run:
    calls: list[Call] = []
    texts: list[str] = []
    told: list[str] = []
    reads: set[str] = set()
    writes: set[str] = set()
    thinks: list[bool] = []
    waits: list[float | None] = []
    changed: Changed = {}
    refused = 0
    while (step := worker.step(texts)).call:
        with ONE_AT_A_TIME:
            reply = database.tools.call(changed, *step.call)
            told.append(database.tools.told(reply))
        calls.append(step.call)
        texts.append(reply.text)
        thinks.append(step.thinks)
        waits.append(step.seconds)
        changed, refused = reply.changed, refused + reply.refused
        reads |= reply.reads
        writes |= reply.writes
    return Run(calls, texts, told, frozenset(reads), frozenset(writes), changed, refused, step.replies, step.note, worker.last_words[tuple(texts)], thinks, None if None in waits else waits, tuple(texts) in worker.went_on)  # type: ignore[arg-type]


# --- Do two tasks meet? Worked out from the two runs alone, without a model


def share_a_written_record(one: Run, other: Run) -> bool:
    return bool(one.writes & (other.reads | other.writes) or other.writes & one.reads)


def new_numbers(tools: OriginalTools, name: str, before: str, now: str, known: Numbers) -> Numbers:
    """What an agent knows after a reply that says the same as `before`, except for the numbers of new records: which number became which.

    An agent goes by the number that it was told last. So a number that is the same again no longer stands for another one.
    """
    if before == now and not known:
        return known
    old, new = tools.numbers(name, before), tools.numbers(name, now)
    if [kind for kind, _number in old] != [kind for kind, _number in new] or (old == new) != (before == now):
        raise AdapterFault(f"these should differ only in the numbers of new records: {before[:200]!r} and {now[:200]!r}")
    after = {kind: dict(some) for kind, some in known.items()}
    for (kind, was), (_kind, is_) in zip(old, new):
        if was != is_:
            after.setdefault(kind, {})[was] = is_
        elif kind in after:
            after[kind].pop(was, None)
    return {kind: dict(sorted(some.items())) for kind, some in sorted(after.items()) if some}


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
            call = run.calls[made]
            text, told, after, _refused = _call(database.tools, changed, json.dumps(database.tools.renumbered(call, known)))
            if told != run.told[made]:
                return CHANGES_REPLY
            moved = (made + 1, json.dumps(new_numbers(database.tools, call[0], run.texts[made], text, known)))
            state = (after, *((moved, agents[1]) if agent == 0 else (agents[0], moved)))
            if state not in seen:
                seen.add(state)
                todo.append(state)
        if ended:
            results.add(database.result(json.loads(changed)))
    return CHANGES_RECORDS if len(results) > 1 else ""


class OnDemand(dict[str, Any]):
    """Works out an entry when it is first needed."""

    def __init__(self, work_out: Callable[[str], Any]) -> None:
        super().__init__()
        self._work_out = work_out

    def __missing__(self, key: str) -> Any:
        self[key] = self._work_out(key)
        return self[key]


class Unaware(EveryOrder):
    """Agents that repeat what they did alone, in every order, as long as none of them is told anything new.

    Without news an agent does the same again. So these orders need no further reply of the model, although
    the agents never ran together. Where an agent is told something new, it stops here, because only the
    model knows what it does next. The number of a new record is not news (see `new_numbers`).
    """

    def __init__(self, database: Database, *runs: Run, every_order: bool = True) -> None:
        """Without `every_order`, only the turns are followed. DPOR can follow the rest."""
        self.database, self.runs, self.every_order = database, runs, every_order
        super().__init__(database.tools, *([0, {}] for _run in runs))
        self._turns: dict[tuple[int, int, int], State | None] = {(0, 0, 0): self.start, (1, 0, 0): self.start}
        self._too_late: dict[tuple[State, int], bool] = {}
        self.settled = {state: result for state, result in self.ends.items() if self.is_settled(state)}
        turns = (self.run_in_turn(agents) for agents in self.turns_of_agents())
        self.in_turn = {self.ends[state] for state in turns if self.is_settled(state)}  # of the turns that are known without the model

    def follow(self) -> None:
        if self.every_order:
            super().follow()
        else:
            self.moves, self.ends = OnDemand(self._moves), OnDemand(lambda state: self.result(self.changed(state)))

    @staticmethod
    def is_settled(state: State) -> bool:
        """Was nobody told anything new on the way?"""
        return all(known is not None for _made, known in json.loads(state)[1:])

    @staticmethod
    def is_exact(state: State) -> bool:
        """Was everybody told the same to the letter? Otherwise a new record had another number than alone."""
        return all(known is not None and not known[1] for _made, known in json.loads(state)[1:])

    def next_call(self, agent: int, known: Any) -> Call | None:
        run = self.runs[agent]
        return self.source.renumbered(run.calls[known[0]], known[1]) if known and known[0] < len(run.calls) else None

    def act(self, agent: int, changed: str, call: Call) -> tuple[str, str, str, bool | str]:
        text, told, after, refused = super().act(agent, changed, call)
        return json.dumps([text, told]), told, after, refused

    def after(self, agent: int, known: Any, text: str) -> Any:
        (made, numbers), (said, told), run = known, json.loads(text), self.runs[agent]
        return None if told != run.told[made] else [made + 1, new_numbers(self.source, run.calls[made][0], run.texts[made], said, numbers)]

    def thinks(self, agent: int, known: Any) -> bool:
        return self.runs[agent].thinks[known[0]]

    def seconds(self, state: State, agent: int) -> float:
        """How long the agent took alone before its next call."""
        waits, (made, _numbers) = self.runs[agent].waits, json.loads(state)[1 + agent]
        assert waits is not None
        return waits[made]

    def result(self, changed: Changed) -> str:
        return self.database.result(changed)

    def explained(self, result: str) -> bool:
        """Does some turn give this result while everybody is told the same? In a turn that is not settled, a later agent hears something new."""
        return result in self.in_turn

    def is_too_late(self, state: State, agent: int) -> bool:
        """The check of all looks, for two agents: is the next call a change that the tools should refuse?

        Suppose this agent had started only after all that the other one has done so far. The call is refused
        unless the agent would have been told the same, and the records would be as they are now.
        """
        if (state, agent) not in self._too_late:
            changed, *agents = json.loads(state)
            made = [count for count, _known in agents]
            self._too_late[state, agent] = not self.source.only_looks(self.runs[agent].calls[made[agent]][0]) and (
                (turn := self._later(agent, made[1 - agent], made[agent])) is None or self.source.result(self.changed(turn)) != self.source.result(json.loads(changed))
            )
        return self._too_late[state, agent]

    def _later(self, agent: int, others: int, made: int) -> State | None:
        """After so many calls of the other agent and then so many of this one, or None if somebody was told something new."""
        if (agent, others, made) not in self._turns:
            if made:
                who, before = agent, self._later(agent, others, made - 1)
            else:
                who, before = 1 - agent, self._later(agent, others - 1, 0)
            after = self.moves[before][who].after if before else None
            self._turns[agent, others, made] = after if after and self.is_settled(after) else None
        return self._turns[agent, others, made]

    def shortest_paths(self) -> dict[State, tuple[int, ...]]:
        """For each settled end, the first order that leads there, as the agents that act one after the other."""
        found: dict[State, tuple[int, ...]] = {}
        seen, layer = {self.start}, [(self.start, ())]
        while layer:
            following: list[tuple[State, tuple[int, ...]]] = []
            for state, agents in layer:
                if state in self.settled:
                    found[state] = agents
                for agent, move in self.moves[state].items():
                    if move.after not in seen:
                        seen.add(move.after)
                        following.append((move.after, (*agents, agent)))
            layer = following
        return found


# --- Two live agents in every order


class StudyOrders(LiveOrders):
    """Two live agents with the replies of one set, in every order or, if that needs too many requests, only as far as asked.

    Without `every_order` nothing is asked of the model before somebody follows a run.
    """

    def __init__(self, database: Database, agents: tuple[TaskAgent, TaskAgent], most_requests: int, *, every_order: bool = True) -> None:
        self.database, self.most_requests, self.every_order = database, most_requests, every_order
        self._asked_at: dict[State, frozenset[Request]] = {}
        super().__init__(database.tools, *agents)  # type: ignore[arg-type]

    @cached_property
    def turns(self) -> tuple[State, ...]:
        """Where both turns end. If not every order was followed, this may ask the model."""
        return tuple(self.run_in_turn(agents) for agents in ((0, 1), (1, 0)))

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

    def seconds(self, state: State, agent: int) -> float:
        """How long the model took for the replies before this agent's next call. They are the replies that this very run uses."""
        seconds = self.agents[agent].step(json.loads(state)[1 + agent][1]).seconds
        assert seconds is not None
        return seconds

    def asked_at(self, state: State) -> frozenset[Request]:
        """The requests behind the next step of every agent in this state."""
        if state not in self._asked_at:
            told = [told for _made, told in json.loads(state)[1:]]
            self._asked_at[state] = frozenset(request for agent, texts in enumerate(told) for request in self.asked_after(agent, texts))
        return self._asked_at[state]

    def asked_after(self, agent: int, told: list[str]) -> list[Request]:
        """What the agent asks the model after the last of these tool replies."""
        worker = self.agents[agent]
        return [(agent, json.dumps(told), n) for n in range(worker.step(told[:-1]).replies if told else 0, worker.step(told).replies)]

    def replies_used(self, state: State) -> int:
        """How often the model answered in a run that ends here."""
        return sum(worker.step(told).replies for worker, (_made, told) in zip(self.agents, json.loads(state)[1:]))


def search(database: Database, model: OneReplyPerSet, pair: tuple[str, str], reply_set: int, most_requests: int, *, every_order: bool = True) -> StudyOrders:
    one, other = (database.agent(model, task, reply_set) for task in pair)
    return StudyOrders(database, (one, other), most_requests, every_order=every_order)


# --- Timed runs


class Timing:
    """How long the replies and tool calls of the agents take.

    An agent's nth reply takes the same time in every reply set, whatever happened before. That makes
    "the same timing with other replies" a fair comparison.

    With `REAL` and `REAL_LATER` there is nothing to draw but the starts: every reply takes as long as it really took.
    Then what an agent does and how long it takes belong together, as T7 and T10 in docs/order-theory.md need it.
    """

    def __init__(self, seed: str, number: int, kind: str = MEASURED) -> None:
        self.kind = kind
        self._of = f"{seed}/{kind}/{number}"
        self._rng: dict[tuple[int, str], random.Random] = {}
        self._known: dict[tuple[int, str], list[float]] = {}
        self._slower = number % 2  # each of two agents is the slow one equally often

    def _nth(self, agent: int, what: str, n: int, draw: Callable[[random.Random], float]) -> float:
        known = self._known.setdefault((agent, what), [])
        if not known:
            self._rng[agent, what] = random.Random(f"{self._of}/{agent}/{what}")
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
        return self._nth(agent, "start", 0, lambda rng: rng.uniform(0, LATEST_START_S)) if self.kind in (LATER, REAL_LATER) else 0.0

    def coin(self, n: int) -> int:
        """Who acts in the nth step, if both can and every step is a random choice."""
        return int(self._nth(0, "start", n, lambda rng: rng.random()) < 0.5)


def timed_steps(orders: EveryOrder, timing: Timing) -> Steps:
    """All agents work at the same time. The one whose next call is ready first acts."""
    state, steps, agents = orders.start, [], range(orders.number_of_agents)
    calls, replies = [0 for _ in agents], [0 for _ in agents]
    due = [timing.start(agent) for agent in agents]

    def prepare(agent: int) -> None:
        """From now on it works on its next call, if there is one."""
        if not (upcoming := orders.moves[state].get(agent)):
            return
        if timing.kind in (REAL, REAL_LATER):
            due[agent] += orders.seconds(state, agent)  # type: ignore[attr-defined]
            return
        if upcoming.thinks:
            due[agent] += timing.reply(agent, replies[agent])
            replies[agent] += 1
        due[agent] += timing.tool(agent, calls[agent])

    for agent in agents:
        prepare(agent)
    while moves := orders.moves[state]:
        if timing.kind == STEPS:
            agent = timing.coin(len(steps)) if len(moves) == 2 else next(iter(moves))
        else:
            agent = min(moves, key=due.__getitem__)
        steps.append((state, agent))
        state = moves[agent].after
        calls[agent] += 1
        prepare(agent)
    return steps


def acts_alone(run: Run, agent: int, timing: Timing) -> list[float]:
    """When this agent makes each of its calls, if it does what it did alone."""
    if timing.kind in (REAL, REAL_LATER):
        assert run.waits is not None
        return list(accumulate(run.waits, initial=timing.start(agent)))[1:]
    now, replies, found = timing.start(agent), 0, []
    for made, thinks in enumerate(run.thinks):
        if thinks:
            now += timing.reply(agent, replies)
            replies += 1
        now += timing.tool(agent, made)
        found.append(now)
    return found


def who_acts(runs: Sequence[Run], timing: Timing) -> tuple[int, ...]:
    """The same as `timed_steps`, as long as nobody is told anything new: which agent makes the first call, the second one and so on.

    So a timing matters only by this order, and each order has to be followed only once.
    """
    assert timing.kind != STEPS  # there, chance decides at every step
    return tuple(agent for _moment, agent in sorted((moment, agent) for agent, run in enumerate(runs) for moment in acts_alone(run, agent, timing)))
