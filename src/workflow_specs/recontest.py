"""RECONTEST (Terragni, Cheung and Zhang, ICSE 2015) adapted to staged agent workflows.

Phase I is their Algorithm 1. It compares one trace of the old version with one trace of the
new version and keeps the accesses that are new or whose concurrency context changed.
Phase II is their Algorithm 2 and its four-access variant. It searches the *new* trace for
atomicity violations that contain an impacted access, then runs each candidate to see
whether it can happen.

How the paper's terms map to agents (every open choice favours RECONTEST):

* thread = agent, and unit of work = everything one agent does in a run;
* atomic set = all shared state, so any two locations may belong together;
* access = a shared read or write made by a tool commit, plus the safety monitor's reads;
* statement = (agent, tool, location, access type), so a new read in a tool is a new statement;
* two units conflict in a cycle: this contains the paper's pattern table;
* every violation seen during a steered run counts, even if the run left the planned order.

`order_pairs=True` adds one pattern that is NOT in the paper: reverse the order of two
conflicting accesses. It gives a stronger baseline and must be labelled as our extension.
"""
from __future__ import annotations

import heapq
import json
from collections import defaultdict
from dataclasses import dataclass
from fnmatch import fnmatchcase
from itertools import combinations
from typing import Any, Callable, Iterable

Choice = tuple[str, str]
Statement = tuple[str, str, str, str]  # agent, tool, location, "R" or "W"
Pick = Callable[[Any, list[Choice]], Choice]
PRIVATE = ("lane.", "committed.", "lock:")


@dataclass(frozen=True)
class Access:
    step: int
    choice: Choice
    statement: Statement
    context: tuple[Any, ...]  # locks held, messages exchanged so far, locks released so far

    @property
    def actor(self) -> str:
        return self.choice[0]

    @property
    def location(self) -> str:
        return self.statement[2]

    @property
    def writes(self) -> bool:
        return self.statement[3] == "W"


@dataclass(frozen=True)
class Trace:
    choices: tuple[Choice, ...]
    accesses: tuple[Access, ...]
    signatures: frozenset[Any]


@dataclass(frozen=True)
class Candidate:
    """Commit order to force: each pair (a, b) means step a runs before step b."""

    pattern: str
    before: tuple[tuple[int, int], ...]
    accesses: tuple[Access, ...]  # in the order the pattern needs them


@dataclass(frozen=True)
class RecontestResult:
    signatures: frozenset[Any]
    impacted: int
    accesses: int
    candidates: int
    feasible: int
    runs: int  # runs of the new version, including the observed one
    tool_runs: int


def by_priority(order: Iterable[str]) -> Pick:
    rank = {actor: i for i, actor in enumerate(order)}
    return lambda _state, enabled: min(enabled, key=lambda c: (rank[c[0]], c[1]))


def record_trace(workflow: Any, pick: Pick, plan: tuple[Choice, ...] = ()) -> Trace:
    """Run once. Follow `plan` until a planned step is not enabled, then let `pick` choose."""
    state, planned = workflow.initial_state(), iter(plan)
    choices: list[Choice] = []
    accesses: list[Access] = []
    signatures: set[Any] = set()
    messages: dict[str, list[tuple[str, str]]] = defaultdict(list)
    released: dict[str, list[str]] = defaultdict(list)
    held: dict[Choice, frozenset[str]] = {}

    while (enabled := sorted(workflow.enabled_actions(state))) and len(choices) < workflow.max_depth:
        choice = next(planned, None)
        if choice not in enabled:
            planned, choice = iter(()), pick(state, enabled)
        actor, action = choice
        stage, _, job = action.partition("/")
        tool = _tool_name(state, actor, job) if stage == "EffectCommit" else ""
        state, _observation, violations, footprint = workflow.step_with_footprint(state, actor, action)
        signatures.update(violations)
        if stage == "ToolDispatch":
            held[(actor, job)] = frozenset(x for x in footprint.guard_reads if x.startswith("lock:"))
        if stage == "EffectCommit":
            locks = held.get((actor, job), frozenset())
            context = (locks, tuple(messages[actor]), tuple(released[actor]))
            reads = footprint.field_reads | footprint.guard_reads | footprint.monitor_reads | footprint.globs
            for kind, locations in (("R", reads), ("W", footprint.field_writes)):
                accesses += [
                    Access(len(choices), choice, (actor, tool, location, kind), context)
                    for location in sorted(locations)
                    if not location.startswith(PRIVATE)
                ]
            released[actor] += sorted(locks)
        for recipient in {r for r, _message in footprint.deliveries or ()} - {actor}:
            messages[actor].append(("send", recipient))
            messages[recipient].append(("receive", actor))
        choices.append(choice)
    return Trace(tuple(choices), tuple(accesses), frozenset(signatures))


def _tool_name(state: bytes, actor: str, job: str) -> str:
    return next(j["call"]["name"] for j in json.loads(state)["actors"][actor]["jobs"] if j["id"] == job)


def impact_set(old: Trace, new: Trace, changed: Callable[[Statement], bool]) -> frozenset[Access]:
    """Algorithm 1. `changed` is the change-set: does this statement belong to edited code?"""
    contexts: dict[Statement, set[tuple[Any, ...]]] = defaultdict(set)
    for access in old.accesses:
        contexts[access.statement].add(access.context)
    return frozenset(
        access
        for access in new.accesses
        if changed(access.statement) or access.context not in contexts.get(access.statement, ())
    )


def _conflict(a: Access, b: Access) -> bool:
    return (a.writes or b.writes) and (
        a.location == b.location or fnmatchcase(a.location, b.location) or fnmatchcase(b.location, a.location)
    )


def candidates(trace: Trace, impacted: frozenset[Access], *, order_pairs: bool = False) -> list[Candidate]:
    """Algorithm 2: patterns that contain an impacted access, one per distinct commit order."""
    by_actor: dict[str, list[Access]] = defaultdict(list)
    for access in trace.accesses:
        by_actor[access.actor].append(access)
    found: dict[tuple[tuple[int, int], ...], Candidate] = {}

    def add(pattern: str, before: tuple[tuple[int, int], ...], accesses: tuple[Access, ...]) -> None:
        if not impacted.isdisjoint(accesses):
            found.setdefault(before, Candidate(pattern, before, accesses))

    for unit, own in by_actor.items():
        for other, theirs in by_actor.items():
            if unit == other:
                continue
            for first, last in combinations(own, 2):
                if first.step == last.step:
                    continue  # one commit is atomic, so nothing can run inside it
                into = [x for x in theirs if _conflict(first, x)]
                back = [x for x in theirs if _conflict(x, last)]
                for a in into:
                    for b in back:
                        lo, hi = min(a.step, b.step), max(a.step, b.step)
                        inner = (a,) if a is b else tuple(sorted((a, b), key=lambda x: x.step))
                        add("atomicity", ((first.step, lo), (hi, last.step)), (first, *inner, last))
            if order_pairs:
                for a in own:
                    for b in theirs:
                        if a.step < b.step and _conflict(a, b):
                            add("order_pair_extension", ((b.step, a.step),), (b, a))
    return list(found.values())


def steer(trace: Trace, candidate: Candidate) -> tuple[Choice, ...]:
    """Reorder the observed trace as little as possible so that it meets the candidate's order."""
    after: dict[int, set[int]] = defaultdict(set)
    waiting = [0] * len(trace.choices)
    previous: dict[str, int] = {}
    edges = set(candidate.before)
    for i, (actor, _action) in enumerate(trace.choices):
        if actor in previous:
            edges.add((previous[actor], i))
        previous[actor] = i
    for a, b in edges:
        after[a].add(b)
        waiting[b] += 1
    ready = [i for i, count in enumerate(waiting) if not count]
    order: list[int] = []
    while ready:
        i = heapq.heappop(ready)
        order.append(i)
        for j in after[i]:
            waiting[j] -= 1
            if not waiting[j]:
                heapq.heappush(ready, j)
    if len(order) != len(trace.choices):
        raise AssertionError("A candidate order must be consistent with each agent's own order")
    return tuple(trace.choices[i] for i in order)


def _happened(candidate: Candidate, run: Trace) -> bool:
    """Did the run make the pattern's accesses, in the pattern's order?"""
    steps = {(x.choice, x.statement): x.step for x in reversed(run.accesses)}
    where = [steps.get((x.choice, x.statement)) for x in candidate.accesses]
    return None not in where and all(a <= b for a, b in zip(where, where[1:]))


def run_recontest(
    old: Any, new: Any, pick: Callable[[], Pick], changed: Callable[[Statement], bool], *, order_pairs: bool = False
) -> RecontestResult:
    """Observe one run of each version under the same scheduler, then test every candidate once.

    `pick()` returns a fresh scheduler, so both versions start from the same random state.
    """
    before, after = record_trace(old, pick()), record_trace(new, pick())
    impacted = impact_set(before, after, changed)
    selected = candidates(after, impacted, order_pairs=order_pairs)
    runs, feasible, done = [after], 0, {after.choices: after}
    for candidate in selected:
        plan = steer(after, candidate)
        run = done.get(plan)
        if run is None:
            run = record_trace(new, pick(), plan)
            done[plan] = done[run.choices] = run
            runs.append(run)
        feasible += _happened(candidate, run)
    return RecontestResult(
        signatures=frozenset().union(*(run.signatures for run in runs)),
        impacted=len(impacted),
        accesses=len(after.accesses),
        candidates=len(selected),
        feasible=feasible,
        runs=len(runs),
        tool_runs=sum(a.startswith("EffectCommit/") for run in runs for _, a in run.choices),
    )
