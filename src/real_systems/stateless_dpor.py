"""Stateless sleep-set exploration via snapshot reset and prefix re-execution.

Unlike finite-state BFS (`reachable_signatures`), real systems (Git working trees,
SQLite database files, HTTP API servers) cannot be cheaply hashed into a visited
`set()`. Stateless DPOR tracks only trace events (`reads`, `writes`) derived from
real tool execution traces and re-executes chosen prefixes from fresh copies of
the base snapshot whenever backtracking opens an alternative branch.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Sequence

from dpor_explorer.explorer import reopen_prefixes
from exhaustive_ref.engine import TerminalReason, ViolationSignature

from .gateway import (
    BackendAdapter,
    MCPGateway,
    PendingToolCall,
    RealAgentProgram,
    TraceDerivedFootprint,
)


@dataclass(frozen=True)
class StatelessTraceEvent:
    actor: str
    call_key: tuple[str, int, str]
    tool_name: str
    footprint: TraceDerivedFootprint


@dataclass(frozen=True)
class StatelessActionStep:
    """One executed MCP call + response + trace footprint along a schedule."""

    actor: str
    step_index: int
    tool_name: str
    arguments: dict[str, Any]
    response_payload: dict[str, Any]
    reads: frozenset[str]
    writes: frozenset[str]
    violations: tuple[ViolationSignature, ...]


@dataclass(frozen=True)
class StatelessExplorationSummary:
    backend_name: str
    mode: str  # "stateless_exhaustive" | "stateless_sleep_sets" | "experimental_source"
    schedules_explored: int
    prefix_replays: int
    tool_calls_executed: int
    backtracks: int
    signatures: frozenset[ViolationSignature]
    witnesses: dict[ViolationSignature, tuple[tuple[str, int, str], ...]]
    terminal_counts: dict[TerminalReason, int]
    elapsed_ms: float
    actor_recipes: tuple[tuple[str, ...], ...] = ()
    audit_status: str = "unaudited"
    timed_out: bool = False
    sample_footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = field(
        default_factory=dict
    )
    traces: tuple[tuple[StatelessActionStep, ...], ...] = ()


def _trace_dependent(e1: StatelessTraceEvent, e2: StatelessTraceEvent) -> bool:
    if e1.actor == e2.actor:
        return True
    fp1, fp2 = e1.footprint, e2.footprint
    return bool(
        (fp1.writes & (fp2.reads | fp2.writes))
        or (fp2.writes & (fp1.reads | fp1.writes))
    )


def _compute_hb(trace: list[StatelessTraceEvent]) -> list[set[int]]:
    n = len(trace)
    hb: list[set[int]] = [set() for _ in range(n)]
    for j in range(n):
        for i in range(j):
            if _trace_dependent(trace[i], trace[j]):
                hb[j].add(i)
                hb[j].update(hb[i])
    return hb


def _run_prefix_from_snapshot(
    backend: BackendAdapter,
    program: RealAgentProgram,
    prefix: list[tuple[str, int, str]],
    *,
    monitors: Sequence[Any] = (),
) -> tuple[
    MCPGateway,
    list[StatelessTraceEvent],
    list[ViolationSignature],
    dict[tuple[str, int, str], TraceDerivedFootprint],
    int,
    list[StatelessActionStep],
]:
    """Restore a clean snapshot on disk and replay `prefix` through the MCP gateway."""
    gw = MCPGateway(backend, program, monitors=monitors)
    events: list[StatelessTraceEvent] = []
    viols: list[ViolationSignature] = []
    footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = {}
    action_steps: list[StatelessActionStep] = []
    calls = 0

    for target_key in prefix:
        pending = {c.call_key: c for c in gw.list_pending_calls()}
        if target_key not in pending:
            gw.close()
            raise RuntimeError(
                f"Prefix replay divergence: {target_key!r} not enabled; enabled={list(pending.keys())}"
            )
        call, outcome = gw.dispatch_call(pending[target_key].call_id)
        calls += 1
        footprints[call.call_key] = outcome.footprint
        events.append(
            StatelessTraceEvent(
                actor=call.actor,
                call_key=call.call_key,
                tool_name=call.tool_name,
                footprint=outcome.footprint,
            )
        )
        action_steps.append(
            StatelessActionStep(
                actor=call.actor,
                step_index=call.step_index,
                tool_name=call.tool_name,
                arguments=dict(call.arguments),
                response_payload=dict(outcome.response_payload),
                reads=outcome.footprint.reads,
                writes=outcome.footprint.writes,
                violations=outcome.violations,
            )
        )
        for v in outcome.violations:
            if v not in viols:
                viols.append(v)

    return gw, events, viols, footprints, calls, action_steps


class _StatelessBudgetStop(Exception):
    """Raised internally when max_schedules or timeout_s is reached."""


def _make_action_step(call: PendingToolCall, outcome: Any) -> StatelessActionStep:
    return StatelessActionStep(
        actor=call.actor,
        step_index=call.step_index,
        tool_name=call.tool_name,
        arguments=dict(call.arguments),
        response_payload=dict(outcome.response_payload),
        reads=outcome.footprint.reads,
        writes=outcome.footprint.writes,
        violations=outcome.violations,
    )


def explore_real_system(
    backend: BackendAdapter,
    program: RealAgentProgram,
    *,
    use_dpor: bool = True,
    depth_limit: int | None = None,
    experimental_source: bool = False,
    record_recipes: bool = False,
    record_traces: bool = False,
    monitors: Sequence[Any] = (),
    timeout_s: float | None = None,
    max_schedules: int | None = None,
) -> StatelessExplorationSummary:
    """Explore all equivalence classes (or all schedules) via stateless prefix replay."""
    bound = backend.max_depth if depth_limit is None else depth_limit
    t0 = time.perf_counter()

    schedules_explored = 0
    prefix_replays = 0
    tool_calls_executed = 0
    backtracks = 0
    timed_out = False
    witnesses: dict[ViolationSignature, tuple[tuple[str, int, str], ...]] = {}
    sample_footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = {}
    recorded_traces: list[tuple[StatelessActionStep, ...]] = []
    terminal_counts: dict[TerminalReason, int] = {
        TerminalReason.COMPLETED: 0,
        TerminalReason.DEADLOCK: 0,
        TerminalReason.BOUND_REACHED: 0,
    }

    def _check_budget() -> None:
        if timeout_s is not None and (time.perf_counter() - t0) >= timeout_s:
            raise _StatelessBudgetStop
        if max_schedules is not None and schedules_explored >= max_schedules:
            raise _StatelessBudgetStop

    def _finalize_terminal(
        gw: MCPGateway,
        prefix: list[tuple[str, int, str]],
        acc_viols: list[ViolationSignature],
        reason: TerminalReason,
        step_trace: list[StatelessActionStep],
    ) -> None:
        nonlocal schedules_explored
        term_viols = gw.check_terminal_invariants()
        all_viols = list(acc_viols)
        for tv in term_viols:
            if tv not in all_viols:
                all_viols.append(tv)
        terminal_counts[reason] += 1
        schedules_explored += 1
        if record_traces:
            recorded_traces.append(tuple(step_trace))
        for sig in all_viols:
            if sig not in witnesses:
                witnesses[sig] = tuple(prefix)

    if not use_dpor:
        def dfs_exhaustive(
            gw: MCPGateway,
            prefix: list[tuple[str, int, str]],
            acc_viols: list[ViolationSignature],
            step_trace: list[StatelessActionStep],
            *,
            owns_gw: bool,
        ) -> None:
            nonlocal prefix_replays, tool_calls_executed
            _check_budget()
            pending = gw.list_pending_calls()
            if not pending:
                reason = (
                    TerminalReason.DEADLOCK
                    if gw.has_unfinished_work()
                    else TerminalReason.COMPLETED
                )
                try:
                    _finalize_terminal(gw, prefix, acc_viols, reason, step_trace)
                finally:
                    if owns_gw:
                        gw.close()
                return

            if len(prefix) >= bound:
                try:
                    _finalize_terminal(
                        gw, prefix, acc_viols, TerminalReason.BOUND_REACHED, step_trace
                    )
                finally:
                    if owns_gw:
                        gw.close()
                return

            next_keys = [c.call_key for c in pending]
            first_branch = True
            try:
                for key in next_keys:
                    _check_budget()
                    if first_branch and owns_gw:
                        branch_gw = gw
                        first_branch = False
                    else:
                        branch_gw, _ev, _rv, _fps, rcalls, _rsteps = _run_prefix_from_snapshot(
                            backend, program, prefix, monitors=monitors
                        )
                        prefix_replays += 1
                        tool_calls_executed += rcalls

                    pending_map = {c.call_key: c for c in branch_gw.list_pending_calls()}
                    call, outcome = branch_gw.dispatch_call(pending_map[key].call_id)
                    tool_calls_executed += 1
                    sample_footprints[call.call_key] = outcome.footprint

                    next_viols = list(acc_viols)
                    for v in outcome.violations:
                        if v not in next_viols:
                            next_viols.append(v)

                    prefix.append(key)
                    step_trace.append(_make_action_step(call, outcome))
                    try:
                        dfs_exhaustive(branch_gw, prefix, next_viols, step_trace, owns_gw=True)
                    finally:
                        step_trace.pop()
                        prefix.pop()
            finally:
                if first_branch and owns_gw:
                    gw.close()

        root_gw = MCPGateway(backend, program, monitors=monitors)
        prefix_replays += 1
        try:
            dfs_exhaustive(root_gw, [], [], [], owns_gw=True)
        except _StatelessBudgetStop:
            timed_out = True
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return StatelessExplorationSummary(
            backend_name=backend.name,
            mode="stateless_exhaustive",
            schedules_explored=schedules_explored,
            prefix_replays=prefix_replays,
            tool_calls_executed=tool_calls_executed,
            backtracks=0,
            signatures=frozenset(witnesses.keys()),
            witnesses=witnesses,
            terminal_counts=terminal_counts,
            elapsed_ms=elapsed_ms,
            timed_out=timed_out,
            sample_footprints=sample_footprints,
            traces=tuple(recorded_traces),
        )

    # Stateless sleep sets (default) or experimental Source-DPOR with prefix re-execution.
    awake_at_depth: list[list[tuple[str, int, str]]] = []
    recipes: list[tuple[str, ...]] = []
    trace: list[StatelessTraceEvent] = []
    backtrack_sets: list[list[tuple[str, int, str]]] = []
    done_sets: list[set[tuple[str, int, str]]] = []
    enabled_at_depth: list[set[tuple[str, int, str]]] = []
    sleep_at_depth: list[list[StatelessTraceEvent]] = []

    def race_detect(last_idx: int) -> None:
        nonlocal backtracks
        hb = _compute_hb(trace)
        e_last = trace[last_idx]
        for i in range(last_idx):
            e_i = trace[i]
            if e_i.actor == e_last.actor:
                continue
            if not _trace_dependent(e_i, e_last):
                continue
            if any(i in hb[m] and m in hb[last_idx] for m in range(i + 1, last_idx)):
                continue

            v_indices = [m for m in range(i + 1, last_idx) if i not in hb[m]]
            v_indices.append(last_idx)
            v_set = set(v_indices)
            initials: list[tuple[str, int, str]] = []
            for m in v_indices:
                if not (hb[m] & v_set):
                    ck = trace[m].call_key
                    if ck in enabled_at_depth[i] and ck not in initials:
                        initials.append(ck)
            if not initials:
                continue

            sleep_keys = {ev.call_key for ev in sleep_at_depth[i]}
            existing = set(backtrack_sets[i]) | done_sets[i]
            if any(p in existing or p in sleep_keys for p in initials):
                continue
            backtrack_sets[i].append(initials[0])
            backtracks += 1

    def dfs_dpor(
        gw: MCPGateway,
        prefix: list[tuple[str, int, str]],
        sleep: list[StatelessTraceEvent],
        acc_viols: list[ViolationSignature],
        step_trace: list[StatelessActionStep],
        *,
        owns_gw: bool,
    ) -> None:
        nonlocal prefix_replays, tool_calls_executed, backtracks
        _check_budget()
        pending = gw.list_pending_calls()
        if not pending:
            reason = (
                TerminalReason.DEADLOCK
                if gw.has_unfinished_work()
                else TerminalReason.COMPLETED
            )
            if experimental_source and reason == TerminalReason.DEADLOCK:
                backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
            if record_recipes:
                recipes.append(tuple(actor for actor, _, _ in prefix))
            try:
                _finalize_terminal(gw, prefix, acc_viols, reason, step_trace)
            finally:
                if owns_gw:
                    gw.close()
            return

        if len(prefix) >= bound:
            if experimental_source:
                backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
            if record_recipes:
                recipes.append(tuple(actor for actor, _, _ in prefix))
            try:
                _finalize_terminal(
                    gw, prefix, acc_viols, TerminalReason.BOUND_REACHED, step_trace
                )
            finally:
                if owns_gw:
                    gw.close()
            return

        depth = len(prefix)
        sleep_keys = {ev.call_key for ev in sleep}
        enabled_keys = [c.call_key for c in pending]
        candidates = [k for k in enabled_keys if k not in sleep_keys]
        if not candidates:
            if owns_gw:
                gw.close()
            return

        if experimental_source:
            awake_at_depth.append(candidates)
        initial = candidates[:1] if experimental_source else candidates.copy()
        if experimental_source and len({k[0] for k in enabled_keys}) < len(enabled_keys):
            initial = candidates.copy()
        backtrack_sets.append(initial)
        if not experimental_source:
            backtracks += len(candidates) - 1
        done_sets.append(set())
        enabled_at_depth.append(set(enabled_keys))
        sleep_at_depth.append(list(sleep))
        local_sleep = list(sleep)
        first_branch = True

        try:
            while True:
                _check_budget()
                next_key: tuple[str, int, str] | None = None
                for cand in backtrack_sets[depth]:
                    if cand not in done_sets[depth]:
                        next_key = cand
                        break
                if next_key is None:
                    break

                done_sets[depth].add(next_key)
                if first_branch and owns_gw:
                    # First branch continues directly on the already-live workspace!
                    branch_gw = gw
                    branch_owns = True
                    first_branch = False
                else:
                    # Backtracked branch re-executes `prefix` from a fresh disk snapshot.
                    branch_gw, _ev, _rv, _fps, rcalls, _rsteps = _run_prefix_from_snapshot(
                        backend, program, prefix, monitors=monitors
                    )
                    prefix_replays += 1
                    tool_calls_executed += rcalls
                    branch_owns = True

                pending_map = {c.call_key: c for c in branch_gw.list_pending_calls()}
                call, outcome = branch_gw.dispatch_call(pending_map[next_key].call_id)
                if experimental_source:
                    next_enabled = {c.call_key for c in branch_gw.list_pending_calls()}
                    if any(k[0] != next_key[0] and k not in next_enabled for k in enabled_keys):
                        backtracks += reopen_prefixes(backtrack_sets, awake_at_depth)
                tool_calls_executed += 1
                sample_footprints[call.call_key] = outcome.footprint

                ev = StatelessTraceEvent(
                    actor=call.actor,
                    call_key=call.call_key,
                    tool_name=call.tool_name,
                    footprint=outcome.footprint,
                )
                for sig in outcome.violations:
                    witnesses.setdefault(sig, (*prefix, next_key))
                trace.append(ev)
                if experimental_source:
                    race_detect(len(trace) - 1)

                next_viols = list(acc_viols)
                for v in outcome.violations:
                    if v not in next_viols:
                        next_viols.append(v)

                next_sleep = [sev for sev in local_sleep if not _trace_dependent(ev, sev)]
                prefix.append(next_key)
                step_trace.append(_make_action_step(call, outcome))
                try:
                    dfs_dpor(branch_gw, prefix, next_sleep, next_viols, step_trace, owns_gw=branch_owns)
                finally:
                    step_trace.pop()
                    prefix.pop()
                    trace.pop()

                local_sleep.append(ev)
                sleep_at_depth[depth] = list(local_sleep)
        finally:
            if experimental_source:
                awake_at_depth.pop()
            backtrack_sets.pop()
            done_sets.pop()
            enabled_at_depth.pop()
            sleep_at_depth.pop()
            if first_branch and owns_gw:
                gw.close()

    root_gw = MCPGateway(backend, program, monitors=monitors)
    prefix_replays += 1
    try:
        dfs_dpor(root_gw, [], [], [], [], owns_gw=True)
    except _StatelessBudgetStop:
        timed_out = True
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return StatelessExplorationSummary(
        backend_name=backend.name,
        actor_recipes=tuple(recipes),
        mode="experimental_source" if experimental_source else "stateless_sleep_sets",
        schedules_explored=schedules_explored,
        prefix_replays=prefix_replays,
        tool_calls_executed=tool_calls_executed,
        backtracks=backtracks,
        signatures=frozenset(witnesses.keys()),
        witnesses=witnesses,
        terminal_counts=terminal_counts,
        elapsed_ms=elapsed_ms,
        timed_out=timed_out,
        sample_footprints=sample_footprints,
        traces=tuple(recorded_traces),
    )


def replay_actor_recipes(
    backend: BackendAdapter,
    program: RealAgentProgram,
    recipes: Sequence[tuple[str, ...]],
    *,
    monitors: Sequence[Any] = (),
    depth_limit: int | None = None,
) -> tuple[frozenset[ViolationSignature], int]:
    """Strictly replay saved actor schedules on a (possibly updated) backend."""
    bound = backend.max_depth if depth_limit is None else depth_limit
    recovered: set[ViolationSignature] = set()
    inapplicable = 0
    for recipe in recipes:
        gw = MCPGateway(backend, program, monitors=monitors)
        try:
            steps = 0
            for actor in recipe:
                if steps >= bound:
                    inapplicable += 1
                    break
                pending = next((c for c in gw.list_pending_calls() if c.actor == actor), None)
                if pending is None:
                    inapplicable += 1
                    break
                _, outcome = gw.dispatch_call(pending.call_id)
                steps += 1
                recovered.update(outcome.violations)
            else:
                if gw.list_pending_calls():
                    inapplicable += 1
                else:
                    recovered.update(gw.check_terminal_invariants())
        finally:
            gw.close()
    return frozenset(recovered), inapplicable


def verify_real_prefix_determinism(
    backend: BackendAdapter,
    program: RealAgentProgram,
    schedule: list[tuple[str, int, str]],
    *,
    monitors: Sequence[Any] = (),
) -> bool:
    """Replay the same schedule twice from fresh base snapshots and check identical traces."""
    gw1, ev1, v1, _fp1, _c1, _s1 = _run_prefix_from_snapshot(
        backend, program, schedule, monitors=monitors
    )
    gw1.close()
    gw2, ev2, v2, _fp2, _c2, _s2 = _run_prefix_from_snapshot(
        backend, program, schedule, monitors=monitors
    )
    gw2.close()
    return ev1 == ev2 and v1 == v2
