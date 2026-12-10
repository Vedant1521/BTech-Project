"""Bounded sleep-set exploration with prefix-local semantic independence checks."""
from __future__ import annotations

import time
import tracemalloc
from dataclasses import dataclass, field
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
    tool_calls: int = 0
    peak_memory_bytes: int = 0
    first_witness_ms: dict = field(default_factory=dict)
    timed_out: bool = False
    explored_states_at_cutoff: int = 0
    audit_ms: float = 0.0
    audit_status: str = "unaudited"
    algorithm: str = "sleep_sets"
    recipes: tuple = ()
    schema_checks: int = 0
    schema_cache_hits: int = 0
    probe_tool_calls: int = 0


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
    certification_enabled: bool = True,
    cache_local_probes: bool = True,
    timeout_s: float | None = None,
    measure_memory: bool = False,
    certified_action_pairs=None,
    auto_certify: bool = True,
    experimental_source: bool = False,
    audit_coverage: bool | None = None,
    actor_priority: tuple[str, ...] = (),
    record_recipes: bool = False,
    schema_cache=None,
) -> ExplorationSummary:
    """Explore every awake choice. Sleep a prior sibling only across a checked swap.

    Probes execute pure modeled transitions. Opaque operations stay ordered.
    A local certificate expires after this prefix. No reachable-state prepass
    or certification across workflow instances is required.
    """
    from .derived import InferredFootprintWorkflow, reachable_signatures
    from .product import LocalProduct
    from .bitmodel import BitWorkflow
    start = time.perf_counter()
    deadline = None if timeout_s is None else start + timeout_s
    if timeout_s is not None and timeout_s < 0:
        raise ValueError("timeout_s must be nonnegative")
    if measure_memory and tracemalloc.is_tracing():
        raise ValueError("measure_memory requires a separate allocation run")
    inferred = type(workflow) is InferredFootprintWorkflow
    product = type(workflow) is LocalProduct
    bit_model = type(workflow) is BitWorkflow
    if audit_coverage is None:
        audit_coverage = inferred
    tool_calls = 0
    first_seen = {}
    timed_out = False
    peak = 0
    bound = workflow.max_depth if depth_limit is None else depth_limit
    if bound < 0:
        raise ValueError("depth_limit must be nonnegative")
    counts = dict.fromkeys(TerminalReason, 0)
    visited = set()
    witnesses = {}
    history = []
    schedule = []
    recipes = []
    priority = {actor: i for i, actor in enumerate(actor_priority)}
    backtracks = 0
    certification_seconds = 0.0
    certificates = set()
    decisions = {}  # scoped to this configured workflow invocation
    probes = cache_hits = 0
    truncated = bound < workflow.max_depth
    fallback = truncated and bound < 2 and mode not in (ExplorerMode.EXHAUSTIVE, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC)
    effective = mode
    if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR and not certification_enabled:
        effective = ExplorerMode.FIELD_RW_DPOR

    isolated = set()
    schema_checks = schema_hits = 0
    probe_counts = {"steps": 0}
    if product:
        if effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR and auto_certify and certified_action_pairs is None:
            from .schema_cache import certify_product
            tick = time.perf_counter()
            isolated, schema_checks, schema_hits = certify_product(workflow, schema_cache, probe_counts)
            certification_seconds += time.perf_counter() - tick
        elif effective in (ExplorerMode.COARSE_RW_DPOR, ExplorerMode.FIELD_RW_DPOR):
            # Monitor emission is a shared ordered write. Other effects are actor-private.
            isolated = {a for a, p in zip(workflow.actors, workflow.programs, strict=True)
                        if not any(i.violations for i in p)}
    if product and not workflow.has_violations:
        fallback = False

    bit_singletons = (workflow.persistent_choices() if bit_model and bound >= len(workflow.operations)
                      and effective != ExplorerMode.EXHAUSTIVE else ())
    class BudgetExpired(Exception):
        pass

    def dfs(state, remaining, sleeping, signatures):
        nonlocal backtracks, certification_seconds, tool_calls
        visited.add((state, remaining, signatures))
        if deadline is not None and time.perf_counter() >= deadline:
            raise BudgetExpired
        enabled = workflow.enabled_actions(state)
        if actor_priority:
            enabled = sorted(enabled, key=lambda a: (priority.get(a[0], len(priority)), a))
        if not enabled or remaining == 0:
            if enabled:
                reason = TerminalReason.BOUND_REACHED
            elif workflow.has_unfinished_work(state):
                reason = TerminalReason.DEADLOCK
            else:
                reason = TerminalReason.COMPLETED
            counts[reason] += 1
            if record_recipes:
                recipes.append(tuple(schedule))
            return

        # All entries here describe this specific state, even if the sleep
        # obligation was inherited from an ancestor.
        edges = {}
        def edge(choice):
            nonlocal tool_calls
            if choice not in edges:
                tool_calls += 1
                edges[choice] = workflow.step_with_footprint(state, *choice)
            return edges[choice]

        def commutes(first, second):
            nonlocal certification_seconds, probes, cache_hits
            if first[0] == second[0] or remaining < 2:
                return False
            fp, other = edge(first)[3], edge(second)[3]
            if not fp.instrumented or not other.instrumented:
                return False
            if effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR and certified_action_pairs is not None:
                if (first, second) not in certified_action_pairs and (second, first) not in certified_action_pairs:
                    return False
            if effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR and not auto_certify and certified_action_pairs is None:
                return False
            if effective != ExplorerMode.CERTIFIED_OBSERVER_DPOR:
                if are_dependent(TraceEvent(*first, fp), TraceEvent(*second, other), effective):
                    return False
                # A bare footprint does not promise to capture guards, inbox order
                # or monitor reads. Unknown contracts retain both siblings.
                return effective == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC or inferred or product or bit_model or (
                    type(workflow).__dict__.get("complete_rw_contract") is True
                )
            key = (state, remaining, tuple(sorted((first, second))))
            if cache_local_probes and key in decisions:
                cache_hits += 1
                return decisions[key]
            probes += 1
            tick = time.perf_counter()
            domain = certification.LocalSwapDomain(workflow, state, remaining)
            cert = certification.certify_swap(domain, first, second)
            probe_counts["steps"] += domain.executions
            certification_seconds += time.perf_counter() - tick
            if cache_local_probes:
                decisions[key] = cert.certified
            if cert.certified and effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
                certificates.add(tuple(sorted((first, second))))
            return cert.certified

        local_sleep = set(sleeping)
        awake = [choice for choice in enabled if choice not in local_sleep]
        if effective not in (ExplorerMode.EXHAUSTIVE, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC) and (not truncated or (product and not workflow.has_violations)):
            if bit_singletons:
                first_isolated = next((a for a in awake if a in bit_singletons), None)
                if first_isolated is not None:
                    awake = [first_isolated]
            if product or (inferred and workflow.complete_horizon):
                # A forced independent actor can move to the front of every
                # completion. Only the sealed product also admits a shorter
                # observation-free prefix with no enabled-choice conflicts.
                if product or effective in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.COARSE_RW_DPOR):
                    forced = next((a for a in awake if (a[0] in isolated if product else workflow.globally_independent(a))), None)
                    if forced is not None:
                        awake = [forced]
        if effective != ExplorerMode.EXHAUSTIVE:
            backtracks += max(0, len(awake) - 1)
        for choice in awake:
            nxt, _, violations, _ = edge(choice)
            child_sleep = {other for other in local_sleep if other in enabled and commutes(choice, other)}
            history.append(choice[1])
            if record_recipes:
                schedule.append(choice)
            for violation in violations:
                witnesses.setdefault(violation, tuple(history))
                first_seen.setdefault(violation, (time.perf_counter() - start) * 1000)
            dfs(nxt, remaining - 1, child_sleep, signatures.union(violations))
            history.pop()
            if record_recipes:
                schedule.pop()
            if not fallback and effective != ExplorerMode.EXHAUSTIVE:
                local_sleep.add(choice)

    if measure_memory:
        tracemalloc.start()
    try:
        dfs(workflow.initial_state(), bound, set(), frozenset())
    except BudgetExpired:
        timed_out = True
    finally:
        if measure_memory:
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
    elapsed = (time.perf_counter() - start) * 1000
    audit_ms = 0.0
    status = "unaudited"
    if audit_coverage and not timed_out and effective != ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
        expected, _, _, audit_ms = reachable_signatures(workflow.wf if inferred else workflow, depth_limit=bound)
        if expected != frozenset(witnesses):
            raise AssertionError(f"{workflow.name} coverage mismatch: {expected ^ frozenset(witnesses)}")
        status = "matched"
    return ExplorationSummary(workflow.name, mode, sum(counts.values()), len(visited), backtracks,
                              frozenset(witnesses), witnesses, counts, elapsed, certification_seconds * 1000,
                              len(certificates), fallback, probes, cache_hits, tool_calls + probe_counts["steps"], peak, first_seen,
                              timed_out, len(visited) if timed_out else 0, audit_ms, status,
                              "exhaustive" if mode == ExplorerMode.EXHAUSTIVE else
                              "persistent_bit_operations" if bit_singletons else "persistent_product" if product else "sleep_sets", tuple(recipes), schema_checks, schema_hits, probe_counts["steps"])
