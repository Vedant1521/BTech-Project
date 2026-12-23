"""Exact stateful search and an exact-match decision cache.

This is the baseline a reduction has to beat. It visits each (depth, state) pair once, so
its cost follows the number of states and not the number of schedules. It needs no
footprints and no independence rule, and it imports no reduction code.

It assumes that a state can be restored before each step, as `StagedWorkflow` allows.
"""
from __future__ import annotations

import json
import time
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Callable, Iterator

from .engine import TerminalReason, ViolationSignature

Choice = tuple[str, str]


@dataclass(frozen=True)
class StatefulResult:
    """Exact bounded result. Counts are lower bounds when `timed_out` is true."""

    case_name: str
    signatures: frozenset[ViolationSignature]
    witnesses: dict[ViolationSignature, tuple[Choice, ...]]
    schedules: int
    states: int
    transitions: int
    terminal_counts: dict[TerminalReason, int]
    elapsed_ms: float
    timed_out: bool = False


def search_states(
    workflow: Any, *, depth_limit: int | None = None, timeout_s: float | None = None
) -> StatefulResult:
    """Search breadth first by depth, merging equal states and counting the schedules they stand for."""
    bound = workflow.max_depth if depth_limit is None else depth_limit
    if bound < 0:
        raise ValueError("Depth bound must be nonnegative")
    step = getattr(workflow, "step_with_footprint", None) or workflow.step
    started = time.perf_counter()
    deadline = None if timeout_s is None else started + timeout_s

    initial = workflow.initial_state()
    layer: dict[Any, int] = {initial: 1}  # state -> number of schedule prefixes that reach it
    parents: list[dict[Any, tuple[Any, Choice]]] = [{}]
    found: dict[ViolationSignature, tuple[int, Any, Choice]] = {}
    terminal = dict.fromkeys(TerminalReason, 0)
    states, transitions, timed_out = 1, 0, False

    for depth in range(bound + 1):
        following: dict[Any, int] = {}
        came_from: dict[Any, tuple[Any, Choice]] = {}
        for state, prefixes in layer.items():
            enabled = workflow.enabled_actions(state)
            if not enabled:
                unfinished = workflow.has_unfinished_work(state)
                terminal[TerminalReason.DEADLOCK if unfinished else TerminalReason.COMPLETED] += prefixes
                continue
            if depth == bound:
                terminal[TerminalReason.BOUND_REACHED] += prefixes
                continue
            if deadline is not None and time.perf_counter() > deadline:
                timed_out = True
                break
            for choice in enabled:
                successor, _observation, violations = step(state, *choice)[:3]
                transitions += 1
                for signature in violations:
                    found.setdefault(signature, (depth, state, choice))
                if successor not in following:
                    came_from[successor] = (state, choice)
                following[successor] = following.get(successor, 0) + prefixes
        if timed_out or not following:
            break
        states += len(following)
        parents.append(came_from)
        layer = following

    def witness(depth: int, state: Any, last: Choice) -> tuple[Choice, ...]:
        choices = [last]
        while depth:
            state, choice = parents[depth][state]
            choices.append(choice)
            depth -= 1
        return tuple(reversed(choices))

    return StatefulResult(
        case_name=workflow.name,
        signatures=frozenset(found),
        witnesses={signature: witness(*where) for signature, where in found.items()},
        schedules=sum(terminal.values()),
        states=states,
        transitions=transitions,
        terminal_counts=terminal,
        elapsed_ms=(time.perf_counter() - started) * 1000.0,
        timed_out=timed_out,
    )


class DecisionCache:
    """One stored decision per distinct request, keyed by every byte the model would see."""

    def __init__(self) -> None:
        self.decisions: dict[str, str] = {}
        self.lookups = 0

    @property
    def model_calls(self) -> int:
        """Calls that reach the model: one per distinct request."""
        return len(self.decisions)

    @property
    def requests(self) -> frozenset[str]:
        return frozenset(self.decisions)

    def distinct_decisions(self) -> Counter[tuple[str, int, str]]:
        """Requests behind each distinct (actor, turn, decision)."""
        groups: Counter[tuple[str, int, str]] = Counter()
        for key, decision in self.decisions.items():
            request = json.loads(key)
            groups[(request["actor"], request["turn"], decision)] += 1
        return groups

    def wrap(self, policy: Callable[[dict[str, Any]], Any]) -> Callable[[dict[str, Any]], Any]:
        def decide(request: dict[str, Any]) -> Any:
            key = json.dumps(request, sort_keys=True, separators=(",", ":"), allow_nan=False)
            self.lookups += 1
            if key not in self.decisions:
                self.decisions[key] = json.dumps(policy(request), sort_keys=True, allow_nan=False)
            return json.loads(self.decisions[key])

        return decide


@contextmanager
def cached_decisions(workflow: Any) -> Iterator[DecisionCache]:
    """Route every agent decision of a staged workflow through one cache, then restore its policies."""
    cache, original = DecisionCache(), workflow.policies
    workflow.policies = {actor: cache.wrap(policy) for actor, policy in original.items()}
    try:
        yield cache
    finally:
        workflow.policies = original
