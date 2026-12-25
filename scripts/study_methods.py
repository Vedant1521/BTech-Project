"""RQ4: which testing method finds an overlap error with the fewest model requests? (docs/order-study-program.md)

A method makes one attempt after the other, each with a fresh reply set, until it finds a result that taking
turns does not give. So on average it needs the requests of one attempt divided by the chance that an attempt
finds one. Everything here is worked out from stored replies, without a model.

Three costs count. `requests` starts from nothing. `new_requests` leaves out what both agents asked when they
ran alone, because a tester has those runs anyway. `tool_calls` counts what the tools had to do: a method that
tries whole orders runs every call again from the start, and a search that can restore the records runs each
step once.
"""
from __future__ import annotations

import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Sequence
from functools import lru_cache
from pathlib import Path
from statistics import fmean
from typing import Any, NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT / "scripts")]

from dpor_explorer.lasting import explore_calls
from dpor_explorer.models import EventFootprint
from measure_original_tasks import ONE_AT_A_TIME, EveryOrder
from study_orders import Request, State, Steps, StudyOrders, Timing, Unaware, timed_steps
from workflow_specs.original_tools import OriginalTools

ORDERS_PER_SET, TRIALS = 20, 20  # for the methods that draw orders at random
GUIDING_RUNS = 200  # timed runs that say which orders are likely

NATURAL, LATER_STARTS, RANDOM, ONE_SWITCH, EVERY, DPOR, FROM_ALONE, PREDICT_FIRST = (
    "natural runs", "natural runs with random start times", "random orders on stored replies", "one switch at a random step, on stored replies",
    "every order, one reply set after the other", "every order with DPOR", "predicted from the runs alone", "predict first, then ask for the likely orders",
)


class ReplySet(NamedTuple):
    """A pair of agents with the replies of one set."""

    orders: StudyOrders
    alone: Unaware
    usual: Collection[str]  # the results that taking turns gives in the other sets
    known: frozenset[Request]  # what both agents asked when they ran alone


def reply_set(orders: StudyOrders, alone: Unaware, usual: Collection[str]) -> ReplySet:
    known = (request for agent, run in enumerate(alone.runs) for made in range(len(run.texts) + 1) for request in orders.asked_after(agent, run.texts[:made]))
    return ReplySet(orders, alone, usual, frozenset(known))


class Attempt(NamedTuple):
    requests: int
    new_requests: int
    tool_calls: int
    found: bool


class Cost:
    """What an attempt has asked and run so far."""

    def __init__(self, one: ReplySet, asked: Iterable[Request] = ()) -> None:
        self.one, self.asked, self.tool_calls = one, set(asked), 0
        self._ran: set[tuple[State, int]] = set()

    def run_once(self, steps: Iterable[tuple[State, int]]) -> None:
        """For a search that restores the records, so that no step has to run twice."""
        new = set(steps) - self._ran
        self._ran |= new
        self.tool_calls += len(new)

    def attempt(self, found: bool) -> Attempt:
        return Attempt(len(self.asked), len(self.asked - self.one.known), self.tool_calls, found)

    def is_unusual(self, choose: Callable[[int], int]) -> bool:
        """Runs one order from the start. `choose` says who makes the nth call, if both can."""
        orders, number = self.one.orders, 0
        state = orders.start
        self.asked |= orders.asked_at(state)
        while moves := orders.moves[state]:
            state = moves[choose(number) if len(moves) == 2 else next(iter(moves))].after
            number += 1
            self.asked |= orders.asked_at(state)
        self.tool_calls += number
        return orders.ends[state] not in self.one.usual


# --- One attempt of each method


def one_run(one: ReplySet, steps: Steps) -> Attempt:
    """The agents run together for real, so nothing that is known already helps."""
    state = one.orders.end(steps)
    requests = one.orders.replies_used(state)
    return Attempt(requests, requests, len(steps), one.orders.ends[state] not in one.usual)


def random_orders(one: ReplySet, rng: random.Random) -> Attempt:
    cost = Cost(one)
    return cost.attempt(any(cost.is_unusual(lambda _number: rng.randrange(2)) for _ in range(ORDERS_PER_SET)))


def one_switch(one: ReplySet, rng: random.Random) -> Attempt:
    """PCT with one change of priority (Burckhardt and others, ASPLOS 2010): one agent works, is interrupted once, and goes on after the other one."""
    cost, length = Cost(one), sum(len(run.calls) for run in one.alone.runs) or 1
    for _ in range(ORDERS_PER_SET):
        first, switch = rng.randrange(2), rng.randrange(1, length + 1)
        if cost.is_unusual(lambda number, f=first, s=switch: f if number < s else 1 - f):  # type: ignore[misc]
            return cost.attempt(True)
    return cost.attempt(False)


def every_order(one: ReplySet, rng: random.Random, cost: Cost | None = None) -> Attempt:
    """Depth first. Orders that reach the same state are followed once."""
    orders, cost = one.orders, cost or Cost(one)
    seen, todo = set(), [orders.start]
    while todo:
        if (state := todo.pop()) in seen:
            continue
        seen.add(state)
        cost.asked |= orders.asked_at(state)
        moves = orders.moves[state]
        cost.run_once((state, agent) for agent in moves)
        if not moves and orders.ends[state] not in one.usual:
            return cost.attempt(True)
        todo += rng.sample([move.after for move in moves.values()], len(moves))
    return cost.attempt(False)


def with_dpor(one: ReplySet, first: int) -> Attempt:
    """The same, but orders that only swap independent calls are followed once. `first` says who goes first where nothing else decides."""
    cost = Cost(one)

    def arrive(state: State) -> None:
        cost.asked.update(one.orders.asked_at(state))
        if not one.orders.moves[state] and one.orders.ends[state] not in one.usual:
            raise FoundOne

    pair = AsWorkflow(one.orders, longest(one.orders), arrive)
    found = False
    try:
        explore_calls(pair, actor_priority=(f"agent {first}", f"agent {1 - first}"))
    except FoundOne:
        found = True
    cost.tool_calls = pair.tool_calls
    return cost.attempt(found)


def from_runs_alone(one: ReplySet, timings: Sequence[Timing]) -> Attempt:
    """Work out what overlap does as long as nobody is told anything new. Then run only the orders that end unusually.

    Such a run needs no further reply. Only if a new record has another number than alone, it asks for a few.
    """
    return predict(one, timings)[1]


def predict(one: ReplySet, timings: Sequence[Timing]) -> tuple[Cost, Attempt]:
    cost = Cost(one, one.known)
    cost.tool_calls = sum(len(run.calls) for run in one.alone.runs) + sum(map(len, one.alone.moves.values()))
    found = any(cost.is_unusual(lambda number, a=agents: a[number] if number < len(a) else a[-1]) for agents in suspects(one, timings))  # type: ignore[misc]
    return cost, cost.attempt(found)


def suspects(one: ReplySet, timings: Sequence[Timing]) -> list[tuple[int, ...]]:
    """One order for each unusual result that the runs alone foretell, the most likely one first."""
    often: Counter[str] = Counter()
    path: dict[str, tuple[int, ...]] = {}
    for timing in timings:
        steps = timed_steps(one.alone, timing)
        result = one.alone.settled.get(one.alone.end(steps))
        if result is not None and result not in one.usual:
            often[result] += 1
            path.setdefault(result, tuple(agent for _state, agent in steps))
    for state, agents in one.alone.shortest_paths().items():
        if (result := one.alone.settled[state]) not in one.usual:
            path.setdefault(result, agents)
    return [path[result] for result in sorted(path, key=lambda result: (-often[result], path[result]))]


class Waiting:
    """A timed run that goes on as far as the replies are known."""

    def __init__(self, orders: StudyOrders, timing: Timing) -> None:
        self.orders, self.steps, self.passed = orders, timed_steps(orders, timing), 0
        self.end = orders.end(self.steps)

    def go_on(self, cost: Cost) -> frozenset[Request]:
        """Gives the requests that it is waiting for, or none at the end."""
        while self.passed <= len(self.steps):
            state = self.steps[self.passed][0] if self.passed < len(self.steps) else self.end
            if missing := self.orders.asked_at(state) - cost.asked:
                return missing
            cost.run_once(self.steps[self.passed : self.passed + 1])
            self.passed += 1
        return frozenset()


def predict_first(one: ReplySet, timings: Sequence[Timing], rng: random.Random) -> Attempt:
    """If the runs alone foretell nothing, always ask for the reply that the most timed runs are waiting for.

    When every timed run has ended, the orders that are left follow. So nothing is left out.
    """
    cost, attempt = predict(one, timings)
    if attempt.found:
        return attempt
    runs = [Waiting(one.orders, timing) for timing in timings]
    while runs:
        waiting = [(run, run.go_on(cost)) for run in runs]
        if any(not missing and one.orders.ends[run.end] not in one.usual for run, missing in waiting):
            return cost.attempt(True)
        runs = [run for run, missing in waiting if missing]
        if wanted := Counter(min(missing) for _run, missing in waiting if missing):
            cost.asked.add(max(sorted(wanted), key=wanted.__getitem__))
    return every_order(one, rng, cost)


# --- DPOR


class FoundOne(Exception):
    """The search may stop."""


@lru_cache(maxsize=20_000)
def touched(source: OriginalTools, changed: str, call: str) -> tuple[frozenset[str], frozenset[str]]:
    """The records that a call reads and writes."""
    with ONE_AT_A_TIME:
        reply = source.call(json.loads(changed), *json.loads(call))
    return reply.reads, reply.writes


class AsWorkflow:
    """Agents in every order as a workflow for our DPOR explorer. A step is one tool call.

    Its name holds all that the agent knows, because the proof in docs/dpor-for-tool-calls.md asks for that.
    """

    complete_rw_contract = True  # the tools log every record that a call touches

    def __init__(self, orders: EveryOrder, longest_order: int, arrive: Callable[[State], None] = lambda _state: None) -> None:
        self.name, self.orders, self.max_depth, self.arrive = "agents", orders, longest_order, arrive
        self.tool_calls, self.ends = 0, set()  # type: ignore[var-annotated]

    def initial_state(self) -> State:
        return self.orders.start

    def enabled_actions(self, state: State) -> list[tuple[str, str]]:
        self.arrive(state)
        if not (moves := self.orders.moves[state]):
            self.ends.add(state)
        agents = json.loads(state)[1:]
        return [(f"agent {agent}", json.dumps(agents[agent])) for agent in sorted(moves)]

    def step_with_footprint(self, state: State, actor: str, _action: str) -> tuple[State, str, tuple[()], EventFootprint]:
        self.tool_calls += 1
        agent = int(actor.removeprefix("agent "))
        after = self.orders.moves[state][agent].after
        changed, *agents = json.loads(state)
        reads, writes = touched(self.orders.source, changed, json.dumps(self.orders.next_call(agent, agents[agent][1])))
        tables = [frozenset(name.partition("/")[0].partition("#")[0] for name in some) for some in (reads, writes)]
        told = json.dumps(json.loads(after)[1 + agent])
        return after, told, (), EventFootprint(tables[0], tables[1], reads, writes, writes, "", complete_rw=True)

    def has_unfinished_work(self, _state: State) -> bool:
        return False

    def summarize(self, state: State) -> dict[str, Any]:
        return {"result": self.orders.ends[state]}


def longest(orders: EveryOrder) -> int:
    return max(sum(made for made, _known in json.loads(state)[1:]) for state in orders.ends)


def compare_searches(one: ReplySet) -> tuple[dict[str, int], str]:
    """How large each complete search is, and what is wrong if two methods contradict each other.

    DPOR must reach every result. It must also ask for exactly the same replies, because it only leaves out
    orders in which every agent is told the same. And an order in which nobody is told anything new must end
    as the runs alone foretell (docs/order-theory.md).
    """
    orders, asked = one.orders, set()  # type: ignore[var-annotated]
    pair = AsWorkflow(orders, longest(orders), lambda state: asked.update(orders.asked_at(state)))
    summary, _searches = explore_calls(pair)
    requests = set().union(*map(orders.asked_at, orders.moves))
    fault = (
        "DPOR misses a result" if {orders.ends[state] for state in pair.ends} != set(orders.ends.values())
        else "DPOR asks for other replies" if asked != requests
        else "an order without news does not end as foretold" if not ends_as_foretold(one) else ""
    )
    return {
        "orders": number_of_orders(orders), "states": len(orders.moves), "steps": sum(map(len, orders.moves.values())),
        "orders_with_dpor": summary.schedules_explored, "steps_with_dpor": pair.tool_calls,
        "requests": len(requests), "requests_with_dpor": len(asked), "requests_alone": len(one.known),
    }, fault


def ends_as_foretold(one: ReplySet) -> bool:
    """Only where everybody is told the same to the letter. With another number for a new record, the request is another one, and so may be the reply."""
    for state, agents in one.alone.shortest_paths().items():
        if one.alone.is_exact(state):
            now = one.orders.start
            for agent in agents:
                now = one.orders.moves[now][agent].after
            if one.orders.moves[now] or one.orders.ends[now] != one.alone.settled[state]:
                return False
    return True


def number_of_orders(orders: EveryOrder) -> int:
    """How many ways lead from the start to an end."""
    count: dict[State, int] = {}
    todo = [orders.start]
    while todo:
        after = [move.after for move in orders.moves[todo[-1]].values()]
        if waiting := [state for state in after if state not in count]:
            todo += waiting
        else:
            count[todo.pop()] = sum(count[state] for state in after) or 1
    return count[orders.start]


# --- All of them


def average_of(attempts: Iterable[Attempt]) -> dict[str, float]:
    requests, new_requests, tool_calls, found = zip(*attempts, strict=True)
    return {
        "requests_per_attempt": fmean(requests), "new_requests_per_attempt": fmean(new_requests),
        "tool_calls_per_attempt": fmean(tool_calls), "chance_per_attempt": fmean(found),
    }


def on_stored_replies(sets: Sequence[ReplySet], timings: Sequence[Timing], seed: str) -> dict[str, dict[str, float]]:
    """The methods that need every order of every reply set."""
    rng, timings = random.Random(seed), timings[:GUIDING_RUNS]
    return {
        RANDOM: average_of(random_orders(one, rng) for one in sets for _ in range(TRIALS)),
        ONE_SWITCH: average_of(one_switch(one, rng) for one in sets for _ in range(TRIALS)),
        EVERY: average_of(every_order(one, rng) for one in sets for _ in range(TRIALS)),
        DPOR: average_of(with_dpor(one, first) for one in sets for first in (0, 1)),
        FROM_ALONE: average_of(from_runs_alone(one, timings) for one in sets),
        PREDICT_FIRST: average_of(predict_first(one, timings, rng) for one in sets),
    }
