"""Audited sleep-set exploration with an opt-in experimental Source-DPOR scheduler."""
from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from exhaustive_ref.engine import TerminalReason, ViolationSignature

from .certification import certify_workflow_all_pairs
from .derived import InferredFootprintWorkflow, reachable_signatures
from .models import EventFootprint, MatchedWorkflow


class ExplorerMode(str, Enum):
    EXHAUSTIVE = "exhaustive"
    COARSE_RW_DPOR = "coarse_rw_dpor"
    FIELD_RW_DPOR = "field_rw_dpor"
    CERTIFIED_OBSERVER_DPOR = "certified_observer_dpor"
    LOSSY_STATE_ONLY_DIAGNOSTIC = "lossy_state_only_diagnostic"


@dataclass(frozen=True)
class TraceEvent:
    actor: str
    action: str
    footprint: EventFootprint


@dataclass(frozen=True)
class ExplorationSummary:
    case_name: str
    mode: ExplorerMode
    schedules_explored: int
    unique_states_visited: int
    backtracks: int
    signatures: frozenset[ViolationSignature]
    witnesses: dict[ViolationSignature, tuple[str, ...]]
    terminal_counts: dict[TerminalReason, int]
    elapsed_ms: float
    tool_calls: int = 0
    peak_memory_bytes: int = 0
    first_witness_ms: dict[ViolationSignature, float] = field(default_factory=dict)
    timed_out: bool = False
    explored_states_at_cutoff: int = 0
    audit_ms: float = 0.0
    audit_status: str = "unaudited"
    algorithm: str = "exhaustive"
    actor_recipes: tuple[tuple[str, ...], ...] = ()


class _ExplorationTimeout(Exception):
    """Internal signal raised when an exploration exceeds its wall-clock cap."""


def are_dependent(
    e1: TraceEvent,
    e2: TraceEvent,
    mode: ExplorerMode,
    *,
    certified_action_pairs: frozenset[tuple[tuple[str, str], tuple[str, str]]] | None = None,
) -> bool:
    """Decide whether two concrete trace events are dependent under `mode`."""
    if e1.actor == e2.actor:
        return True

    fp1, fp2 = e1.footprint, e2.footprint

    if mode == ExplorerMode.EXHAUSTIVE:
        return True

    if mode == ExplorerMode.COARSE_RW_DPOR:
        return bool(
            (fp1.coarse_writes & (fp2.coarse_reads | fp2.coarse_writes))
            or (fp2.coarse_writes & (fp1.coarse_reads | fp1.coarse_writes))
        )

    if mode == ExplorerMode.FIELD_RW_DPOR:
        return bool(
            (fp1.field_writes & (fp2.field_reads | fp2.field_writes))
            or (fp2.field_writes & (fp1.field_reads | fp1.field_writes))
        )

    if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
        if certified_action_pairs is not None:
            pair = ((e1.actor, e1.action), (e2.actor, e2.action))
            if pair in certified_action_pairs:
                return False
        return bool(
            (fp1.field_writes & (fp2.field_reads | fp2.field_writes))
            or (fp2.field_writes & (fp1.field_reads | fp1.field_writes))
        )

    if mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
        # Intentionally ignores reads/observations/monitor-only effects.
        return bool(fp1.lossy_final_writes & fp2.lossy_final_writes)

    raise ValueError(f"Unsupported mode {mode!r}")


def reopen_prefixes(backtrack_sets, awake_at_depth):
    """Schedule untried awake alternatives when a missing event has no race in the trace."""
    added = 0
    for pending, awake in zip(backtrack_sets, awake_at_depth, strict=True):
        alternatives = [choice for choice in awake if choice not in pending]
        pending.extend(alternatives)
        added += len(alternatives)
    return added


def explore_workflow(
    workflow: MatchedWorkflow,
    mode: ExplorerMode,
    *,
    depth_limit: int | None = None,
    timeout_s: float | None = None,
    measure_memory: bool = False,
    certified_action_pairs: frozenset[tuple[tuple[str, str], tuple[str, str]]] | None = None,
    auto_certify: bool = True,
    experimental_source: bool = False,
    record_recipes: bool = False,
) -> ExplorationSummary:
    """Explore a bounded workflow and audit completed reductions against reachable signatures."""
    bound = workflow.max_depth if depth_limit is None else depth_limit

    if (
        mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR
        and certified_action_pairs is None
        and auto_certify
    ):
        certified_action_pairs, _certs, _cert_ms = certify_workflow_all_pairs(
            workflow, depth_limit=bound
        )

    complete_inferred = (
        isinstance(workflow, InferredFootprintWorkflow) and workflow.complete_horizon
        and bound >= workflow.max_depth and mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
    )
    schedules_explored = 0
    backtracks = 0
    tool_calls = 0
    timed_out = False
    visited_states: set[Any] = set()
    witnesses: dict[ViolationSignature, tuple[str, ...]] = {}
    first_witness_ms: dict[ViolationSignature, float] = {}
    terminal_counts: dict[TerminalReason, int] = {
        TerminalReason.COMPLETED: 0,
        TerminalReason.DEADLOCK: 0,
        TerminalReason.BOUND_REACHED: 0,
    }

    started_tracemalloc = False
    peak_memory_bytes = 0
    if measure_memory and not tracemalloc.is_tracing():
        tracemalloc.start()
        started_tracemalloc = True

    t0 = time.perf_counter()

    def _check_timeout() -> None:
        if timeout_s is not None and (time.perf_counter() - t0) >= timeout_s:
            raise _ExplorationTimeout

    if mode == ExplorerMode.EXHAUSTIVE:
        try:
            tool_calls = _run_exhaustive(
                workflow,
                bound,
                visited_states,
                witnesses,
                first_witness_ms,
                terminal_counts,
                t0,
                _check_timeout,
            )
        except _ExplorationTimeout:
            timed_out = True
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if started_tracemalloc:
            _, peak_memory_bytes = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        schedules_explored = sum(terminal_counts.values())
        return ExplorationSummary(
            case_name=workflow.name,
            mode=mode,
            schedules_explored=schedules_explored,
            unique_states_visited=len(visited_states),
            backtracks=0,
            signatures=frozenset(witnesses.keys()),
            witnesses=witnesses,
            terminal_counts=terminal_counts,
            elapsed_ms=elapsed_ms,
            tool_calls=tool_calls,
            peak_memory_bytes=peak_memory_bytes,
            first_witness_ms=first_witness_ms,
            timed_out=timed_out,
            explored_states_at_cutoff=len(visited_states) if timed_out else 0,
        )

    # Source-DPOR state structures along the DFS stack.
    trace: list[TraceEvent] = []
    actor_recipes: list[tuple[str, ...]] = []
    # Keep each active prefix's candidates while new races can still reach it.
    backtrack_sets: list[list[tuple[str, str]]] = []
    hb: list[set[int]] = []
    enabled_at_depth: list[set[tuple[str, str]]] = []
    sleep_at_depth: list[list[TraceEvent]] = []
    awake_at_depth = []

    def race_detect_and_schedule(last_idx: int) -> None:
        nonlocal backtracks
        e_last = trace[last_idx]
        predecessors = set()
        for i, event in enumerate(trace[:-1]):
            if are_dependent(event, e_last, mode, certified_action_pairs=certified_action_pairs):
                predecessors.add(i)
                predecessors.update(hb[i])
        hb.append(predecessors)
        for i in range(last_idx):
            e_i = trace[i]
            if e_i.actor == e_last.actor:
                continue
            if not are_dependent(
                e_i, e_last, mode, certified_action_pairs=certified_action_pairs
            ):
                continue
            # Check there is no intermediate m with i <_hb m <_hb last_idx.
            if any(i in hb[m] and m in hb[last_idx] for m in range(i + 1, last_idx)):
                continue

            # Build v = events in (i, last_idx] not happens-after e_i.
            v_indices = [m for m in range(i + 1, last_idx) if i not in hb[m]]
            v_indices.append(last_idx)

            # initials(v): events in v with no <_hb predecessor inside v,
            # that are also enabled at depth i.
            v_set = set(v_indices)
            initials: list[tuple[str, str]] = []
            for m in v_indices:
                if not (hb[m] & v_set):
                    pair = (trace[m].actor, trace[m].action)
                    if pair in enabled_at_depth[i] and pair not in initials:
                        initials.append(pair)

            if not initials:
                continue

            sleep_pairs = {(ev.actor, ev.action) for ev in sleep_at_depth[i]}
            existing = set(backtrack_sets[i])
            if any(p in existing or p in sleep_pairs for p in initials):
                continue

            # Prefer an initial not in sleep/done; add to backtrack_sets[i].
            backtrack_sets[i].append(initials[0])
            backtracks += 1

    def dfs(
        state: Any,
        sleep: list[TraceEvent],
        acc_viols: list[ViolationSignature],
        action_history: list[str],
    ) -> None:
        nonlocal schedules_explored, tool_calls, backtracks
        _check_timeout()
        visited_states.add(state)
        enabled = workflow.enabled_actions(state)

        if not enabled:
            reason = (
                TerminalReason.DEADLOCK
                if workflow.has_unfinished_work(state)
                else TerminalReason.COMPLETED
            )
            if experimental_source and reason == TerminalReason.DEADLOCK:
                # A guard can close before its actor even reaches the guarded
                # step. An event that never runs cannot generate a race.
                backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
            terminal_counts[reason] += 1
            schedules_explored += 1
            if record_recipes:
                actor_recipes.append(tuple(ev.actor for ev in trace))
            for sig in acc_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(action_history)
            return

        if len(trace) >= bound:
            if experimental_source:
                backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
            terminal_counts[TerminalReason.BOUND_REACHED] += 1
            schedules_explored += 1
            if record_recipes:
                actor_recipes.append(tuple(ev.actor for ev in trace))
            for sig in acc_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(action_history)
            return

        depth = len(trace)
        sleep_pairs = {(ev.actor, ev.action) for ev in sleep}
        candidates = [p for p in enabled if p not in sleep_pairs]
        if not candidates:
            # Sleep-set blocked: every remaining enabled step is already covered.
            return

        use_source = experimental_source or mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC
        if complete_inferred and not use_source:
            # Move a globally independent, deterministic next step to the front.
            # Every maximal path must execute it before this complete horizon.
            singleton = next((p for p in candidates if workflow.globally_independent(p)), None)
            if singleton is not None:
                candidates = [singleton]
        if experimental_source:
            awake_at_depth.append(candidates)
        initial = candidates[:1] if use_source else candidates
        if experimental_source and (len({actor for actor, _ in enabled}) < len(enabled)
                                    or isinstance(workflow, InferredFootprintWorkflow)
                                    and any(workflow.has_actor_alternative(p) for p in candidates)):
            # Actor-local nondeterminism has no cross-actor race to discover it.
            initial = candidates
        backtrack_sets.append(list(initial))
        if not use_source:
            backtracks += len(candidates) - 1
        enabled_at_depth.append(set(enabled))
        sleep_at_depth.append(list(sleep))

        local_sleep = list(sleep)
        try:
            # Race discovery can append new choices during recursion.
            for next_choice in backtrack_sets[depth]:
                _check_timeout()
                actor, action = next_choice
                next_state, _obs, new_viols, fp = workflow.step_with_footprint(
                    state, actor, action
                )
                if experimental_source:
                    next_enabled = set(workflow.enabled_actions(next_state))
                    if any(p != next_choice and p not in next_enabled for p in enabled):
                        backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
                tool_calls += 1
                now_ms = (time.perf_counter() - t0) * 1000.0
                for sig in new_viols:
                    if sig not in first_witness_ms:
                        first_witness_ms[sig] = now_ms

                for sig in new_viols:
                    witnesses.setdefault(sig, (*action_history, action))

                ev = TraceEvent(actor=actor, action=action, footprint=fp)
                trace.append(ev)
                if use_source:
                    race_detect_and_schedule(len(trace) - 1)

                next_viols = list(acc_viols)
                for v in new_viols:
                    if v not in next_viols:
                        next_viols.append(v)

                next_sleep = [
                    sev
                    for sev in local_sleep
                    if not are_dependent(
                        ev, sev, mode, certified_action_pairs=certified_action_pairs
                    )
                ]
                action_history.append(action)
                try:
                    dfs(next_state, next_sleep, next_viols, action_history)
                finally:
                    action_history.pop()
                    trace.pop()
                    if use_source:
                        hb.pop()

                local_sleep.append(ev)
                sleep_at_depth[depth] = list(local_sleep)
        finally:
            if experimental_source:
                awake_at_depth.pop()
            backtrack_sets.pop()
            enabled_at_depth.pop()
            sleep_at_depth.pop()

    try:
        dfs(workflow.initial_state(), [], [], [])
    except _ExplorationTimeout:
        timed_out = True
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if started_tracemalloc:
        _, peak_memory_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    audit_ms = 0.0
    status = "incomplete" if timed_out else "diagnostic"
    if not timed_out and mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
        oracle_workflow = workflow.wf if isinstance(workflow, InferredFootprintWorkflow) else workflow
        expected, _, _, audit_ms = reachable_signatures(oracle_workflow, depth_limit=bound)
        actual = frozenset(witnesses)
        if expected != actual:
            raise AssertionError(
                f"{workflow.name} {mode.value} coverage mismatch: "
                f"missing={expected - actual!r}, unexpected={actual - expected!r}"
            )
        status = "bfs_matched"

    return ExplorationSummary(
        audit_ms=audit_ms,
        audit_status=status,
        algorithm="experimental_source" if experimental_source or mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC else "sleep_sets",
        case_name=workflow.name,
        mode=mode,
        schedules_explored=schedules_explored,
        unique_states_visited=len(visited_states),
        backtracks=backtracks,
        signatures=frozenset(witnesses.keys()),
        witnesses=witnesses,
        terminal_counts=terminal_counts,
        elapsed_ms=elapsed_ms,
        tool_calls=tool_calls,
        peak_memory_bytes=peak_memory_bytes,
        first_witness_ms=first_witness_ms,
        timed_out=timed_out,
        explored_states_at_cutoff=len(visited_states) if timed_out else 0,
        actor_recipes=tuple(actor_recipes),
    )


def _run_exhaustive(
    workflow: MatchedWorkflow,
    bound: int,
    visited_states: set[Any],
    witnesses: dict[ViolationSignature, tuple[str, ...]],
    first_witness_ms: dict[ViolationSignature, float],
    terminal_counts: dict[TerminalReason, int],
    t0: float,
    check_timeout: Any,
) -> int:
    tool_calls = 0

    def dfs(
        state: Any,
        depth: int,
        acc_viols: list[ViolationSignature],
        history: list[str],
    ) -> None:
        nonlocal tool_calls
        check_timeout()
        visited_states.add(state)
        enabled = workflow.enabled_actions(state)
        if not enabled:
            reason = (
                TerminalReason.DEADLOCK
                if workflow.has_unfinished_work(state)
                else TerminalReason.COMPLETED
            )
            terminal_counts[reason] += 1
            for sig in acc_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(history)
            return
        if depth >= bound:
            terminal_counts[TerminalReason.BOUND_REACHED] += 1
            for sig in acc_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(history)
            return
        for actor, action in enabled:
            check_timeout()
            nxt, _obs, new_viols, _fp = workflow.step_with_footprint(state, actor, action)
            tool_calls += 1
            now_ms = (time.perf_counter() - t0) * 1000.0
            for v in new_viols:
                if v not in first_witness_ms:
                    first_witness_ms[v] = now_ms
            next_viols = list(acc_viols)
            for v in new_viols:
                if v not in next_viols:
                    next_viols.append(v)
            history.append(action)
            try:
                dfs(nxt, depth + 1, next_viols, history)
            finally:
                history.pop()

    dfs(workflow.initial_state(), 0, [], [])
    return tool_calls
