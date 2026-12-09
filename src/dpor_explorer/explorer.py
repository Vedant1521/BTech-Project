"""Bounded sleep-set exploration with prefix-local semantic independence checks."""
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
    swap_probes: int = 0
    swap_cache_hits: int = 0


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


def explore_workflow(
    workflow: MatchedWorkflow,
    mode: ExplorerMode,
    *,
    depth_limit: int | None = None,
    certification_enabled: bool = True,
    cache_local_probes: bool = True,
) -> ExplorationSummary:
    """Explore every awake choice. Sleep a prior sibling only across a checked swap.

    Probes execute pure modeled transitions. Opaque operations stay ordered.
    A local certificate expires after this prefix. No reachable-state prepass
    or certification across workflow instances is required.
    """
    start = time.perf_counter()
    bound = workflow.max_depth if depth_limit is None else depth_limit
    if bound < 0:
        raise ValueError("depth_limit must be nonnegative")
    counts = dict.fromkeys(TerminalReason, 0)
    visited = set()
    witnesses = {}
    history = []
    backtracks = 0
    certification_seconds = 0.0
    certificates = set()
    decisions = {}  # scoped to this configured workflow invocation
    probes = cache_hits = 0
    fallback = mode not in (ExplorerMode.EXHAUSTIVE, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC) and bound < workflow.max_depth
    effective = mode
    if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR and not certification_enabled:
        effective = ExplorerMode.FIELD_RW_DPOR

    def dfs(state, remaining, sleeping, signatures):
        nonlocal backtracks, certification_seconds
        visited.add((state, remaining, signatures))
        enabled = workflow.enabled_actions(state)
        if not enabled or remaining == 0:
            if enabled:
                reason = TerminalReason.BOUND_REACHED
            elif workflow.has_unfinished_work(state):
                reason = TerminalReason.DEADLOCK
            else:
                reason = TerminalReason.COMPLETED
            counts[reason] += 1
            return

        # All entries here describe this specific state, even if the sleep
        # obligation was inherited from an ancestor.
        edges = {}
        def edge(choice):
            if choice not in edges:
                edges[choice] = workflow.step_with_footprint(state, *choice)
            return edges[choice]

        def commutes(first, second):
            nonlocal certification_seconds, probes, cache_hits
            if first[0] == second[0] or remaining < 2:
                return False
            fp, other = edge(first)[3], edge(second)[3]
            if not fp.instrumented or not other.instrumented:
                return False
            if effective != ExplorerMode.CERTIFIED_OBSERVER_DPOR:
                if are_dependent(TraceEvent(*first, fp), TraceEvent(*second, other), effective):
                    return False
                if effective == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
                    return True
            key = (state, remaining, tuple(sorted((first, second))))
            if cache_local_probes and key in decisions:
                cache_hits += 1
                return decisions[key]
            probes += 1
            tick = time.perf_counter()
            domain = certification.LocalSwapDomain(workflow, state, remaining)
            cert = certification.certify_swap(domain, first, second)
            certification_seconds += time.perf_counter() - tick
            if cache_local_probes:
                decisions[key] = cert.certified
            if cert.certified and effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
                certificates.add(tuple(sorted((first, second))))
            return cert.certified

        local_sleep = set(sleeping)
        awake = [choice for choice in enabled if choice not in local_sleep]
        if effective != ExplorerMode.EXHAUSTIVE:
            backtracks += max(0, len(awake) - 1)
        for choice in awake:
            nxt, _, violations, _ = edge(choice)
            child_sleep = {other for other in local_sleep if other in enabled and commutes(choice, other)}
            history.append(choice[1])
            for violation in violations:
                witnesses.setdefault(violation, tuple(history))
            dfs(nxt, remaining - 1, child_sleep, signatures.union(violations))
            history.pop()
            if not fallback and effective != ExplorerMode.EXHAUSTIVE:
                local_sleep.add(choice)

    dfs(workflow.initial_state(), bound, set(), frozenset())
    return ExplorationSummary(workflow.name, mode, sum(counts.values()), len(visited), backtracks,
                              frozenset(witnesses), witnesses, counts, (time.perf_counter() - start) * 1000,
                              certification_seconds * 1000, len(certificates), fallback, probes, cache_hits)
