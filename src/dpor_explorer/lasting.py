"""DPOR for tool calls that touch different records in different states (docs/dpor-for-tool-calls.md).

The textbook proof of DPOR needs conflicts that last: if two steps conflict, they still do after an unrelated
third one. A single read or write always behaves like that. A tool call need not, because what it finds in
one record can decide which records it touches next. Then a textbook search can miss results.

Here two steps that were once seen to conflict count as conflicting from then on. If a search has already
treated them as unrelated before, it starts again. The proof says that the last search is complete.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from typing import Any

from exhaustive_ref.engine import TerminalReason

from .explorer import ExplorationSummary, ExplorerMode, explore_workflow
from .models import EventFootprint, MatchedWorkflow

Step = tuple[str, str]  # the agent, and all that decides its call
PROVED = (ExplorerMode.SOURCE_DPOR, ExplorerMode.PERSISTENT_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.COARSE_RW_DPOR)


class LastingConflicts:
    """The pairs of steps that were seen to conflict in some order."""

    def __init__(self) -> None:
        self.pairs: set[frozenset[Step]] = set()
        self.start_again()

    def start_again(self) -> None:
        self.unrelated: set[frozenset[Step]] = set()  # as this search has treated them so far
        self.contradiction = False

    def __call__(self, one: Step, other: Step, here: bool) -> bool:
        """Do these steps conflict? `here` says whether they do in the order at hand."""
        pair = frozenset((one, other))
        if here:
            self.pairs.add(pair)
            self.contradiction |= pair in self.unrelated
        elif pair not in self.pairs:
            self.unrelated.add(pair)
        return pair in self.pairs


class ProvedWorkflow:
    """Passes a workflow on and refuses what the proof does not cover."""

    def __init__(self, workflow: MatchedWorkflow) -> None:
        self.workflow, self.name, self.max_depth = workflow, workflow.name, workflow.max_depth
        self._able: dict[Any, frozenset[Step]] = {}
        self._still_able: defaultdict[Any, frozenset[Step]] = defaultdict(frozenset)

    def initial_state(self) -> Any:
        return self.workflow.initial_state()

    def enabled_actions(self, state: Any) -> list[Step]:
        able = self.workflow.enabled_actions(state)
        if len({actor for actor, _action in able}) < len(able):
            raise ValueError("the proof covers only agents that make one call at a time")
        if not self._still_able[state] <= set(able):
            raise ValueError("the proof covers only agents that cannot block each other")
        self._able[state] = frozenset(able)
        return able

    def has_unfinished_work(self, state: Any) -> bool:
        return self.workflow.has_unfinished_work(state)

    def step_with_footprint(self, state: Any, actor: str, action: str) -> tuple[Any, Any, Any, EventFootprint]:
        after, told, violations, footprint = self.workflow.step_with_footprint(state, actor, action)
        if footprint.guard_reads or not (footprint.instrumented and footprint.complete_rw):
            raise ValueError(f"{action} of {actor}: the proof covers only calls that log all records they touch and are always possible")
        self._still_able[after] |= self._able[state] - {(actor, action)}
        return after, told, violations, footprint


def explore_calls(
    workflow: MatchedWorkflow, mode: ExplorerMode = ExplorerMode.FIELD_RW_DPOR, *, timeout_s: float | None = None, actor_priority: tuple[str, ...] = (),
) -> tuple[ExplorationSummary, int]:
    """Search until no conflict contradicts the search. Returns the last search, with the tool calls of all of them, and their number."""
    if mode not in PROVED:
        raise ValueError(f"no proof covers {mode.value}")
    proved, conflicts, searches, tool_calls = ProvedWorkflow(workflow), LastingConflicts(), 0, 0
    while True:
        conflicts.start_again()
        summary = explore_workflow(proved, mode, audit_coverage=False, timeout_s=timeout_s, actor_priority=actor_priority, lasting_conflicts=conflicts)
        searches, tool_calls = searches + 1, tool_calls + summary.tool_calls
        if summary.timed_out:
            break
        if any(number for reason, number in summary.terminal_counts.items() if reason is not TerminalReason.COMPLETED):
            raise ValueError("the proof covers only orders that run to their end")
        if not conflicts.contradiction:
            break
    return replace(summary, tool_calls=tool_calls), searches
