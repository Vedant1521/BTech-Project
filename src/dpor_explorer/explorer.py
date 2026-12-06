"""Bounded source-set backtracking and sleep sets for the declared finite workflows."""
from __future__ import annotations

import time
from dataclasses import dataclass
from enum import Enum
from typing import Any

from exhaustive_ref.engine import TerminalReason, ViolationSignature

from . import certification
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
    certification_ms: float = 0.0
    certified_pair_count: int = 0
    bounded_fallback: bool = False


def are_dependent(
    e1: TraceEvent, e2: TraceEvent, mode: ExplorerMode, certified_pairs=frozenset()
) -> bool:
    """Decide whether two concrete trace events are dependent under `mode`."""
    if e1.actor == e2.actor:
        return True

    fp1, fp2 = e1.footprint, e2.footprint

    if mode == ExplorerMode.EXHAUSTIVE or not (fp1.instrumented and fp2.instrumented):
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
        pair = tuple(sorted(((e1.actor, e1.action), (e2.actor, e2.action))))
        return pair not in certified_pairs

    if mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
        # Intentionally ignores reads/observations/monitor-only effects.
        return bool(fp1.lossy_final_writes & fp2.lossy_final_writes)

    raise ValueError(f"Unsupported mode {mode!r}")


def _compute_happens_before(
    trace: list[TraceEvent], mode: ExplorerMode, certified_pairs
) -> list[set[int]]:
    """Return hb[j] = set of indices i < j such that i happens-before j."""
    n = len(trace)
    hb: list[set[int]] = [set() for _ in range(n)]
    for j in range(n):
        for i in range(j):
            if trace[i].actor == trace[j].actor or are_dependent(trace[i], trace[j], mode, certified_pairs):
                hb[j].add(i)
                hb[j].update(hb[i])
    return hb


def explore_workflow(
    workflow: MatchedWorkflow,
    mode: ExplorerMode,
    *,
    depth_limit: int | None = None,
    certification_enabled: bool = True,
) -> ExplorationSummary:
    """Explore `workflow` using Source-DPOR + sleep sets (or exhaustive DFS)."""
    t0 = time.perf_counter()
    bound = workflow.max_depth if depth_limit is None else depth_limit

    if bound < 0:
        raise ValueError("depth_limit must be nonnegative")
    certificates = frozenset()
    certification_ms = 0.0
    if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR and certification_enabled:
        cert_start = time.perf_counter()
        certificates = certification.certified_workflow_pairs(workflow, bound)
        certification_ms = (time.perf_counter() - cert_start) * 1000

    schedules_explored = 0
    backtracks = 0
    visited_states: set[Any] = set()
    witnesses: dict[ViolationSignature, tuple[str, ...]] = {}
    terminal_counts: dict[TerminalReason, int] = {
        TerminalReason.COMPLETED: 0,
        TerminalReason.DEADLOCK: 0,
        TerminalReason.BOUND_REACHED: 0,
    }

    if mode == ExplorerMode.EXHAUSTIVE:
        _run_exhaustive(
            workflow,
            bound,
            visited_states,
            witnesses,
            terminal_counts,
        )
        # Count schedules directly from terminal_counts
        schedules_explored = sum(terminal_counts.values())
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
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
        )

    # Source-DPOR state structures along the DFS stack.
    trace: list[TraceEvent] = []
    # Per-depth backtrack set, done set, and enabled snapshot.
    backtrack_sets: list[list[tuple[str, str]]] = []
    done_sets: list[set[tuple[str, str]]] = []
    enabled_at_depth: list[set[tuple[str, str]]] = []
    sleep_at_depth: list[list[TraceEvent]] = []

    def race_detect_and_schedule(last_idx: int) -> None:
        nonlocal backtracks
        hb = _compute_happens_before(trace, mode, certificates)
        e_last = trace[last_idx]
        for i in range(last_idx):
            e_i = trace[i]
            if e_i.actor == e_last.actor:
                continue
            if not are_dependent(e_i, e_last, mode, certificates):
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
                # No executable source could be identified. Explore all alternatives
                # at the racing prefix instead of treating the race as covered.
                for pair in sorted(enabled_at_depth[i] - done_sets[i]):
                    if pair not in backtrack_sets[i]:
                        backtrack_sets[i].append(pair)
                        backtracks += 1
                continue

            sleep_pairs = {(ev.actor, ev.action) for ev in sleep_at_depth[i]}
            existing = set(backtrack_sets[i]) | done_sets[i]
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
        nonlocal schedules_explored, backtracks
        visited_states.add((state, bound - len(trace), tuple(acc_viols)))
        enabled = workflow.enabled_actions(state)

        if not enabled:
            reason = (
                TerminalReason.DEADLOCK
                if workflow.has_unfinished_work(state)
                else TerminalReason.COMPLETED
            )
            terminal_counts[reason] += 1
            schedules_explored += 1
            for sig in acc_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(action_history)
            return

        if len(trace) >= bound:
            terminal_counts[TerminalReason.BOUND_REACHED] += 1
            schedules_explored += 1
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

        backtrack_sets.append([candidates[0]])
        done_sets.append(set())
        enabled_at_depth.append(set(enabled))
        sleep_at_depth.append(list(sleep))

        local_sleep = list(sleep)
        while True:
            # Pick next un-done item in backtrack_sets[depth].
            next_choice: tuple[str, str] | None = None
            for cand in backtrack_sets[depth]:
                if cand not in done_sets[depth]:
                    next_choice = cand
                    break
            if next_choice is None:
                break

            done_sets[depth].add(next_choice)
            actor, action = next_choice
            next_state, _obs, new_viols, fp = workflow.step_with_footprint(
                state, actor, action
            )
            ev = TraceEvent(actor=actor, action=action, footprint=fp)
            if mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
                # An alternative that this step disables may never appear later
                # in the trace (including two choices of the same actor).
                after = set(workflow.enabled_actions(next_state))
                for alt in candidates:
                    if (alt[0] == actor or alt not in after) and alt not in backtrack_sets[depth]:
                        backtrack_sets[depth].append(alt)
                        backtracks += 1
            trace.append(ev)
            race_detect_and_schedule(len(trace) - 1)

            next_viols = list(acc_viols)
            for v in new_viols:
                if v not in next_viols:
                    next_viols.append(v)

            next_sleep = [
                sev for sev in local_sleep if not are_dependent(ev, sev, mode, certificates)
            ]
            action_history.append(action)
            for sig in new_viols:
                witnesses.setdefault(sig, tuple(action_history))
            dfs(next_state, next_sleep, next_viols, action_history)
            action_history.pop()
            trace.pop()

            local_sleep.append(ev)
            sleep_at_depth[depth] = list(local_sleep)

        backtrack_sets.pop()
        done_sets.pop()
        enabled_at_depth.pop()
        sleep_at_depth.pop()

    sound_mode = mode != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC
    # A shortened horizon can make a single independent action observable even
    # when all retained complete executions fit. Visit every prefix in that case.
    bounded_fallback = sound_mode and bound < workflow.max_depth
    if not bounded_fallback:
        dfs(workflow.initial_state(), [], [], [])
        bounded_fallback = sound_mode and bool(terminal_counts[TerminalReason.BOUND_REACHED])
    if bounded_fallback:
        visited_states.clear()
        witnesses.clear()
        terminal_counts = dict.fromkeys(TerminalReason, 0)
        _run_exhaustive(workflow, bound, visited_states, witnesses, terminal_counts)
        schedules_explored = sum(terminal_counts.values())
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return ExplorationSummary(
        case_name=workflow.name,
        mode=mode,
        schedules_explored=schedules_explored,
        unique_states_visited=len(visited_states),
        backtracks=backtracks,
        signatures=frozenset(witnesses.keys()),
        witnesses=witnesses,
        terminal_counts=terminal_counts,
        elapsed_ms=elapsed_ms,
        certification_ms=certification_ms,
        certified_pair_count=len(certificates),
        bounded_fallback=bounded_fallback,
    )


def _run_exhaustive(
    workflow: MatchedWorkflow,
    bound: int,
    visited_states: set[Any],
    witnesses: dict[ViolationSignature, tuple[str, ...]],
    terminal_counts: dict[TerminalReason, int],
) -> None:
    def dfs(
        state: Any,
        depth: int,
        acc_viols: list[ViolationSignature],
        history: list[str],
    ) -> None:
        visited_states.add((state, bound - depth, tuple(acc_viols)))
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
            nxt, _obs, new_viols, _fp = workflow.step_with_footprint(state, actor, action)
            next_viols = list(acc_viols)
            for v in new_viols:
                if v not in next_viols:
                    next_viols.append(v)
            history.append(action)
            for sig in new_viols:
                witnesses.setdefault(sig, tuple(history))
            dfs(nxt, depth + 1, next_viols, history)
            history.pop()

    dfs(workflow.initial_state(), 0, [], [])
