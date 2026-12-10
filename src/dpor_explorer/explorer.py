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
    ALBERT_ODPOR_CS_OB = "albert_odpor_cs_ob"
    CERTIFIED_OBSERVER_DPOR = "certified_observer_dpor"
    LOSSY_STATE_ONLY_DIAGNOSTIC = "lossy_state_only_diagnostic"


class _WakeupNode:
    """Ordered prefix tree node for Optimal-DPOR wakeup sequences."""

    __slots__ = ("children", "active_child")

    def __init__(self) -> None:
        self.children: dict[tuple[str, str], _WakeupNode] = {}
        self.active_child: tuple[str, str] | None = None


@dataclass(frozen=True)
class _TraceFrame:
    choice: tuple[str, str]
    footprint: EventFootprint
    state: Any
    remaining: int
    enabled: frozenset[tuple[str, str]]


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


def _globs_overlap(globs: frozenset[str], writes: frozenset[str]) -> bool:
    if not globs or not writes:
        return False
    for pattern in globs:
        if pattern.endswith("*"):
            prefix = pattern[:-1]
            if any(w.startswith(prefix) for w in writes):
                return True
        elif pattern in writes:
            return True
    return False


def are_dependent(
    e1: TraceEvent, e2: TraceEvent, mode: ExplorerMode, certified_pairs=frozenset()
) -> bool:
    """Decide whether two concrete trace events are dependent under `mode`."""
    if e1.actor == e2.actor:
        return True

    fp1, fp2 = e1.footprint, e2.footprint

    if mode == ExplorerMode.EXHAUSTIVE or not (fp1.instrumented and fp2.instrumented):
        return True

    if mode == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
        # Intentionally ignores reads/observations/monitor-only effects.
        return bool(fp1.lossy_final_writes & fp2.lossy_final_writes)

    if mode == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
        pair = tuple(sorted(((e1.actor, e1.action), (e2.actor, e2.action))))
        return pair not in certified_pairs and ((e1.actor, e1.action), (e2.actor, e2.action)) not in certified_pairs and ((e2.actor, e2.action), (e1.actor, e1.action)) not in certified_pairs

    if fp1.deliveries is not None and fp2.deliveries is not None:
        rec1 = {rec for rec, _ in fp1.deliveries}
        rec2 = {rec for rec, _ in fp2.deliveries}
        if rec1 & rec2:
            return True
    elif fp1.recipient is not None and fp1.recipient == fp2.recipient:
        if fp1.recipient not in (e1.actor, e2.actor):
            return True

    if mode == ExplorerMode.COARSE_RW_DPOR:
        r1 = fp1.coarse_reads | fp1.guard_reads | fp1.monitor_reads
        r2 = fp2.coarse_reads | fp2.guard_reads | fp2.monitor_reads
        return bool(
            (fp1.coarse_writes & (r2 | fp2.coarse_writes))
            or (fp2.coarse_writes & (r1 | fp1.coarse_writes))
            or _globs_overlap(fp1.globs, fp2.coarse_writes)
            or _globs_overlap(fp2.globs, fp1.coarse_writes)
        )

    if mode in (ExplorerMode.FIELD_RW_DPOR, ExplorerMode.ALBERT_ODPOR_CS_OB):
        r1 = fp1.field_reads | fp1.guard_reads | fp1.monitor_reads
        r2 = fp2.field_reads | fp2.guard_reads | fp2.monitor_reads
        return bool(
            (fp1.field_writes & (r2 | fp2.field_writes))
            or (fp2.field_writes & (r1 | fp1.field_writes))
            or _globs_overlap(fp1.globs, fp2.field_writes)
            or _globs_overlap(fp2.globs, fp1.field_writes)
        )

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
        elif effective in (ExplorerMode.COARSE_RW_DPOR, ExplorerMode.FIELD_RW_DPOR, ExplorerMode.ALBERT_ODPOR_CS_OB):
            # Monitor emission is a shared ordered write. Other effects are actor-private.
            isolated = {a for a, p in zip(workflow.actors, workflow.programs, strict=True)
                        if not any(i.violations for i in p)}
    elif (
        schema_cache is not None
        and effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR
        and auto_certify
        and certified_action_pairs is None
        and not bit_model
        and not inferred
        and not truncated
    ):
        from .schema_cache import certify_workflow_all_pairs_cached
        cached_pairs, cached_certs, cert_ms, s_checks, s_hits = certify_workflow_all_pairs_cached(
            workflow, schema_cache, depth_limit=bound
        )
        certification_seconds += cert_ms / 1000.0
        schema_checks += s_checks
        schema_hits += s_hits
        if cached_pairs or cached_certs:
            certified_action_pairs = cached_pairs
            certificates.update(tuple(sorted(p)) for p in cached_pairs)

    if product and not workflow.has_violations:
        fallback = False

    bit_singletons = (workflow.persistent_choices() if bit_model and bound >= len(workflow.operations)
                      and effective != ExplorerMode.EXHAUSTIVE else ())
    has_complete_rw_cls = type(workflow).__dict__.get("complete_rw_contract") is True

    class BudgetExpired(Exception):
        pass

    def _rw_complete(fp_a: EventFootprint, fp_b: EventFootprint) -> bool:
        return (
            inferred
            or product
            or bit_model
            or (fp_a.complete_rw and fp_b.complete_rw)
            or has_complete_rw_cls
        )

    def _local_probe_commutes(state_at, rem_at, first, second):
        nonlocal certification_seconds, probes, cache_hits
        key = (state_at, rem_at, tuple(sorted((first, second))))
        if cache_local_probes and key in decisions:
            cache_hits += 1
            return decisions[key]
        probes += 1
        tick = time.perf_counter()
        domain = certification.LocalSwapDomain(workflow, state_at, rem_at)
        cert = certification.certify_swap(domain, first, second)
        probe_counts["steps"] += domain.executions
        certification_seconds += time.perf_counter() - tick
        if cache_local_probes:
            decisions[key] = cert.certified
        if cert.certified and effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
            certificates.add(tuple(sorted((first, second))))
        return cert.certified

    def _commutes_at(state_at, rem_at, first, second, fp_first, fp_second, enabled_set):
        if first[0] == second[0] or rem_at < 2:
            return False
        if not fp_first.instrumented or not fp_second.instrumented:
            return False
        if effective == ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC:
            return not are_dependent(TraceEvent(*first, fp_first), TraceEvent(*second, fp_second), effective)
        if effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR:
            if certified_action_pairs is not None:
                norm_pair = tuple(sorted((first, second)))
                ok = (
                    (first, second) in certified_action_pairs
                    or (second, first) in certified_action_pairs
                    or norm_pair in certified_action_pairs
                )
                if ok:
                    certificates.add(norm_pair)
                return ok
            if not auto_certify:
                return False
            if first not in enabled_set or second not in enabled_set:
                return (
                    not are_dependent(
                        TraceEvent(*first, fp_first),
                        TraceEvent(*second, fp_second),
                        ExplorerMode.FIELD_RW_DPOR,
                    )
                    and _rw_complete(fp_first, fp_second)
                )
            return _local_probe_commutes(state_at, rem_at, first, second)
        if effective == ExplorerMode.ALBERT_ODPOR_CS_OB:
            # Fast static field R/W path when complete; otherwise test context-sensitive I_cs
            # directly at the current state (including write-write observer diamonds).
            rw_dep = are_dependent(
                TraceEvent(*first, fp_first),
                TraceEvent(*second, fp_second),
                ExplorerMode.FIELD_RW_DPOR,
            )
            if not rw_dep and _rw_complete(fp_first, fp_second):
                return True
            if first not in enabled_set or second not in enabled_set:
                return False
            return _local_probe_commutes(state_at, rem_at, first, second)
        # COARSE_RW_DPOR / FIELD_RW_DPOR
        if are_dependent(TraceEvent(*first, fp_first), TraceEvent(*second, fp_second), effective):
            return False
        return _rw_complete(fp_first, fp_second)

    use_optimal = (
        effective not in (ExplorerMode.EXHAUSTIVE, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC)
        and not bit_singletons
        and not (product and not workflow.has_violations)
        and not (inferred and workflow.complete_horizon)
        and not fallback
    )

    if use_optimal:
        trace_stack: list[_TraceFrame] = []
        hb_bits: list[int] = []
        wakeup_stack: list[_WakeupNode] = []
        done_stack: list[set[tuple[str, str]]] = []
        sleep_stack: list[set[tuple[str, str]]] = []
        enabled_stack: list[list[tuple[str, str]]] = []

        def _reopen_truncated() -> None:
            nonlocal backtracks
            for d, wu in enumerate(wakeup_stack):
                done_d = done_stack[d]
                sleep_d = sleep_stack[d]
                for choice in enabled_stack[d]:
                    if choice not in done_d and choice not in sleep_d and choice not in wu.children:
                        wu.children[choice] = _WakeupNode()
                        backtracks += 1

        def _wu_insert(depth_idx: int, seq: list[tuple[str, str]]) -> None:
            nonlocal backtracks
            if not seq:
                return
            cur_depth = depth_idx
            cur_node = wakeup_stack[depth_idx]
            rem = list(seq)
            while rem:
                cur_sleep = sleep_stack[cur_depth] if cur_depth < len(sleep_stack) else set()
                if rem[0] in cur_sleep:
                    return
                if rem[0] in cur_node.children:
                    nxt_node = cur_node.children[rem[0]]
                    is_active = cur_depth < len(wakeup_stack) and cur_node.active_child == rem[0]
                    if not is_active and not nxt_node.children and len(rem) > 1:
                        tail_node = nxt_node
                        for act in rem[1:]:
                            tail_node = tail_node.children.setdefault(act, _WakeupNode())
                        return
                    cur_node = nxt_node
                    rem = rem[1:]
                    cur_depth += 1
                    continue
                # Check if an existing wakeup child commutes to the front of `rem`.
                if cur_depth < len(trace_stack):
                    frame_d = trace_stack[cur_depth]
                    fp_map = None
                merged = False
                for existing_act, existing_node in list(cur_node.children.items()):
                    if existing_act in rem:
                        idx = rem.index(existing_act)
                        if idx == 0:
                            merged = True
                            break
                        if cur_depth < len(trace_stack):
                            f_d = trace_stack[cur_depth]
                            # Only swap across earlier `rem[:idx]` when global/RW complete pairs hold
                            if certified_action_pairs is not None:
                                can_swap = all(
                                    (existing_act, rem[t]) in certified_action_pairs
                                    or (rem[t], existing_act) in certified_action_pairs
                                    for t in range(idx)
                                )
                            else:
                                can_swap = False
                            if can_swap:
                                rem = [rem[idx]] + rem[:idx] + rem[idx + 1 :]
                                cur_node = existing_node
                                rem = rem[1:]
                                cur_depth += 1
                                merged = True
                                break
                if merged:
                    continue
                is_new_branch = bool(cur_node.children or cur_sleep or (cur_depth < len(done_stack) and done_stack[cur_depth]))
                tail = cur_node
                for act in rem:
                    nxt_n = _WakeupNode()
                    tail.children[act] = nxt_n
                    tail = nxt_n
                if is_new_branch:
                    backtracks += 1
                return

        def _race_detect(last_idx: int) -> None:
            e_last = trace_stack[last_idx].choice
            fp_last = trace_stack[last_idx].footprint
            k_hb = 0
            for i in range(last_idx - 1, -1, -1):
                if k_hb & (1 << i):
                    continue
                fr_i = trace_stack[i]
                if not _commutes_at(
                    fr_i.state,
                    fr_i.remaining,
                    fr_i.choice,
                    e_last,
                    fr_i.footprint,
                    fp_last,
                    fr_i.enabled,
                ):
                    k_hb |= (1 << i) | hb_bits[i]
                    notdep = [
                        trace_stack[m].choice
                        for m in range(i + 1, last_idx)
                        if not (hb_bits[m] & (1 << i))
                    ]
                    v = notdep + [e_last]
                    if v[0] in fr_i.enabled:
                        _wu_insert(i, v)
                    else:
                        # Fallback if an intermediate enabled v[0] with missing dependency annotation
                        for cand in enabled_stack[i]:
                            if cand not in done_stack[i] and cand not in sleep_stack[i]:
                                _wu_insert(i, [cand])
            hb_bits.append(k_hb)

        def dfs_optimal(state, remaining, sleeping, signatures, wu_node):
            nonlocal tool_calls, backtracks
            visited.add((state, remaining, signatures))
            if deadline is not None and time.perf_counter() >= deadline:
                raise BudgetExpired
            enabled = workflow.enabled_actions(state)
            if actor_priority:
                enabled = sorted(enabled, key=lambda a: (priority.get(a[0], len(priority)), a))
            if not enabled or remaining == 0:
                if enabled:
                    reason = TerminalReason.BOUND_REACHED
                    _reopen_truncated()
                elif workflow.has_unfinished_work(state):
                    reason = TerminalReason.DEADLOCK
                else:
                    reason = TerminalReason.COMPLETED
                counts[reason] += 1
                if record_recipes:
                    recipes.append(tuple(schedule))
                return

            enabled_set = frozenset(enabled)
            edges = {}

            def edge(choice):
                nonlocal tool_calls
                if choice not in edges:
                    tool_calls += 1
                    edges[choice] = workflow.step_with_footprint(state, *choice)
                return edges[choice]

            local_sleep = set(sleeping)
            if not wu_node.children:
                first_cand = next((a for a in enabled if a not in local_sleep), None)
                if first_cand is None:
                    # Sleep-set blocked: all enabled actions already covered at this prefix.
                    return
                wu_node.children[first_cand] = _WakeupNode()

            depth_d = len(trace_stack)
            wakeup_stack.append(wu_node)
            done_d: set[tuple[str, str]] = set()
            done_stack.append(done_d)
            sleep_stack.append(local_sleep)
            enabled_stack.append(enabled)

            try:
                while True:
                    choice = next(
                        (
                            c
                            for c in wu_node.children
                            if c not in done_d and c not in local_sleep and c in enabled_set
                        ),
                        None,
                    )
                    if choice is None:
                        # Clean up any skipped sleep/disabled stale children
                        for stale in [
                            c for c in list(wu_node.children) if c in done_d or c in local_sleep or c not in enabled_set
                        ]:
                            del wu_node.children[stale]
                        if not wu_node.children:
                            break
                        continue

                    child_wu = wu_node.children[choice]
                    wu_node.active_child = choice
                    done_d.add(choice)
                    nxt, _, violations, fp = edge(choice)

                    # Disabled-sibling detection: if `choice` disables an awake sibling,
                    # enqueue that sibling directly in `wu_node` so both winners are explored.
                    nxt_enabled = set(workflow.enabled_actions(nxt))
                    for other in enabled:
                        if other != choice and other not in nxt_enabled and other not in local_sleep:
                            if other not in done_d and other not in wu_node.children:
                                wu_node.children[other] = _WakeupNode()
                                backtracks += 1

                    trace_stack.append(_TraceFrame(choice, fp, state, remaining, enabled_set))
                    _race_detect(depth_d)

                    child_sleep = {
                        other
                        for other in local_sleep
                        if other in enabled_set
                        and _commutes_at(state, remaining, choice, other, fp, edge(other)[3], enabled_set)
                    }
                    history.append(choice[1])
                    if record_recipes:
                        schedule.append(choice)
                    for violation in violations:
                        witnesses.setdefault(violation, tuple(history))
                        first_seen.setdefault(violation, (time.perf_counter() - start) * 1000)

                    dfs_optimal(nxt, remaining - 1, child_sleep, signatures.union(violations), child_wu)

                    history.pop()
                    if record_recipes:
                        schedule.pop()
                    trace_stack.pop()
                    hb_bits.pop()
                    wu_node.active_child = None
                    del wu_node.children[choice]
                    local_sleep.add(choice)
            finally:
                enabled_stack.pop()
                sleep_stack.pop()
                done_stack.pop()
                wakeup_stack.pop()

        if measure_memory:
            tracemalloc.start()
        try:
            dfs_optimal(workflow.initial_state(), bound, set(), frozenset(), _WakeupNode())
        except BudgetExpired:
            timed_out = True
        finally:
            if measure_memory:
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
        elapsed = (time.perf_counter() - start) * 1000
        audit_ms = 0.0
        status = "unaudited"
        if audit_coverage and not timed_out:
            expected, _, _, audit_ms = reachable_signatures(workflow.wf if inferred else workflow, depth_limit=bound)
            if expected != frozenset(witnesses):
                raise AssertionError(f"{workflow.name} coverage mismatch: {expected ^ frozenset(witnesses)}")
            status = "matched"
        algo_name = "albert_odpor_cs_ob" if effective == ExplorerMode.ALBERT_ODPOR_CS_OB else "optimal_dpor"
        return ExplorationSummary(
            workflow.name,
            mode,
            sum(counts.values()),
            len(visited),
            backtracks,
            frozenset(witnesses),
            witnesses,
            counts,
            elapsed,
            certification_seconds * 1000,
            len(certificates),
            fallback,
            probes,
            cache_hits,
            tool_calls + probe_counts["steps"],
            peak,
            first_seen,
            timed_out,
            len(visited) if timed_out else 0,
            audit_ms,
            status,
            algo_name,
            tuple(recipes),
            schema_checks,
            schema_hits,
            probe_counts["steps"],
        )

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
            fp, other = edge(first)[3], edge(second)[3]
            return _commutes_at(state, remaining, first, second, fp, other, frozenset(enabled))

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
