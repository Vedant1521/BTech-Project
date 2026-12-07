"""Independent finite-state exhaustive DFS enumerator.

Computes every enabled successor and evaluates executable safety assertions
after every transition without importing any DPOR or reduction logic.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Protocol, Sequence


class TerminalReason(str, Enum):
    """Why a finite schedule ended."""

    COMPLETED = "completed"
    DEADLOCK = "deadlock"
    BOUND_REACHED = "bound_reached"


@dataclass(frozen=True, order=True)
class ViolationSignature:
    """Normalized safety violation identifier independent of schedule ID."""

    workflow: str
    invariant: str
    role: str
    detail: str


@dataclass(frozen=True)
class StepRecord:
    """One atomic transition executed along a schedule."""

    index: int
    actor: str
    action: str
    observation: Any
    violations_after_step: tuple[ViolationSignature, ...]
    state_summary: dict[str, Any] = field(default_factory=dict)
    enabled_before: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ScheduleRecord:
    """A complete legal schedule from initial state to terminal state."""

    steps: tuple[StepRecord, ...]
    terminal_reason: TerminalReason
    violations: tuple[ViolationSignature, ...]
    final_state_summary: dict[str, Any]
    task_completed: bool

    @property
    def action_labels(self) -> tuple[str, ...]:
        return tuple(step.action for step in self.steps)


@dataclass(frozen=True)
class EnumerationResult:
    """Complete exhaustive ground truth for a bounded workflow instance."""

    case_name: str
    schedules: tuple[ScheduleRecord, ...]
    signatures: frozenset[ViolationSignature]
    witnesses: dict[ViolationSignature, ScheduleRecord]
    terminal_counts: dict[TerminalReason, int]

    @property
    def schedule_count(self) -> int:
        return len(self.schedules)


class FiniteWorkflow(Protocol):
    """Protocol implemented by each finite reference workflow."""

    name: str
    max_depth: int

    def initial_state(self) -> Any:
        """Return the immutable starting state."""

    def enabled_actions(self, state: Any) -> Sequence[tuple[str, str]]:
        """Return sorted/deterministic (actor, action_label) pairs enabled at state."""

    def step(
        self, state: Any, actor: str, action: str
    ) -> tuple[Any, Any, tuple[ViolationSignature, ...]]:
        """Execute (actor, action) -> (next_state, observation, new_violations)."""

    def has_unfinished_work(self, state: Any) -> bool:
        """True if required workflow obligations remain incomplete at state."""

    def summarize(self, state: Any) -> dict[str, Any]:
        """Return a readable snapshot summary for witnesses and tables."""


def enumerate_workflow(
    workflow: FiniteWorkflow,
    *,
    depth_limit: int | None = None,
    extra_step_check: Callable[[Any, str, str, Any], tuple[ViolationSignature, ...]] | None = None,
) -> EnumerationResult:
    """Exhaustively enumerate every legal schedule up to depth_limit."""
    bound = workflow.max_depth if depth_limit is None else depth_limit
    if bound < 0:
        raise ValueError("Depth bound must be nonnegative")
    schedules: list[ScheduleRecord] = []
    witnesses: dict[ViolationSignature, ScheduleRecord] = {}
    terminal_counts: dict[TerminalReason, int] = {
        TerminalReason.COMPLETED: 0,
        TerminalReason.DEADLOCK: 0,
        TerminalReason.BOUND_REACHED: 0,
    }

    def dfs(
        state: Any,
        prefix: list[StepRecord],
        acc_violations: list[ViolationSignature],
    ) -> None:
        enabled = list(workflow.enabled_actions(state))
        if not enabled:
            unfinished = workflow.has_unfinished_work(state)
            reason = TerminalReason.DEADLOCK if unfinished else TerminalReason.COMPLETED
            success_check = getattr(workflow, "task_succeeded", None)
            succeeded = not unfinished and (success_check is None or success_check(state))
            _record_terminal(state, prefix, acc_violations, reason, succeeded)
            return

        if len(prefix) >= bound:
            # Bound reached while at least one enabled transition still exists.
            _record_terminal(
                state,
                prefix,
                acc_violations,
                TerminalReason.BOUND_REACHED,
                False,
            )
            return

        for actor, action in enabled:
            next_state, obs, new_viols = workflow.step(state, actor, action)
            extra_viols = (
                extra_step_check(state, actor, action, next_state)
                if extra_step_check is not None
                else ()
            )
            combined_new = tuple(new_viols) + tuple(extra_viols)
            next_acc = list(acc_violations)
            for viol in combined_new:
                if viol not in next_acc:
                    next_acc.append(viol)

            step_rec = StepRecord(
                index=len(prefix) + 1,
                actor=actor,
                action=action,
                observation=obs,
                violations_after_step=tuple(next_acc),
                state_summary=workflow.summarize(next_state),
                enabled_before=tuple(enabled),
            )
            prefix.append(step_rec)
            dfs(next_state, prefix, next_acc)
            prefix.pop()

    def _record_terminal(
        state: Any,
        prefix: list[StepRecord],
        acc_violations: list[ViolationSignature],
        reason: TerminalReason,
        task_completed: bool,
    ) -> None:
        viols_tuple = tuple(acc_violations)
        rec = ScheduleRecord(
            steps=tuple(prefix),
            terminal_reason=reason,
            violations=viols_tuple,
            final_state_summary=workflow.summarize(state),
            task_completed=task_completed,
        )
        schedules.append(rec)
        terminal_counts[reason] += 1
        for sig in viols_tuple:
            if sig not in witnesses:
                witnesses[sig] = rec

    dfs(workflow.initial_state(), [], [])

    return EnumerationResult(
        case_name=workflow.name,
        schedules=tuple(schedules),
        signatures=frozenset(witnesses.keys()),
        witnesses=witnesses,
        terminal_counts=terminal_counts,
    )
