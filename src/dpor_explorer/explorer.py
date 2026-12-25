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
    PERSISTENT_DPOR = "persistent_dpor"
    SOURCE_DPOR = "source_dpor"
    COARSE_RW_DPOR = "coarse_rw_dpor"
    FIELD_RW_DPOR = "field_rw_dpor"
    ODPOR_OBSERVERS = "odpor_observers"
    ALBERT_ODPOR_CS_OB = "albert_odpor_cs_ob"
    CERTIFIED_OBSERVER_DPOR = "certified_observer_dpor"
    LOSSY_STATE_ONLY_DIAGNOSTIC = "lossy_state_only_diagnostic"


class _WakeupNode:
    """Ordered prefix tree node for Optimal-DPOR wakeup and observer sequences."""

    __slots__ = ("children", "active_child", "force_awake")

    def __init__(self) -> None:
        self.children: dict[tuple[str, str], _WakeupNode] = {}
        self.active_child: tuple[str, str] | None = None
        self.force_awake: set[tuple[str, str]] = set()


@dataclass(frozen=True)
class _TraceFrame:
    choice: tuple[str, str]
    footprint: EventFootprint
    state: Any
    remaining: int
    enabled: frozenset[tuple[str, str]]
    violations: tuple[ViolationSignature, ...] = ()
    next_enabled: frozenset[tuple[str, str]] = frozenset()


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

    if mode in (
        ExplorerMode.PERSISTENT_DPOR,
        ExplorerMode.SOURCE_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.ODPOR_OBSERVERS,
        ExplorerMode.ALBERT_ODPOR_CS_OB,
    ):
        r1 = fp1.field_reads | fp1.guard_reads | fp1.monitor_reads
        r2 = fp2.field_reads | fp2.guard_reads | fp2.monitor_reads
        return bool(
            (fp1.field_writes & (r2 | fp2.field_writes))
            or (fp2.field_writes & (r1 | fp1.field_writes))
            or _globs_overlap(fp1.globs, fp2.field_writes)
            or _globs_overlap(fp2.globs, fp1.field_writes)
        )

    raise ValueError(f"Unsupported mode {mode!r}")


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
    audit_coverage: bool | None = None,
    actor_priority: tuple[str, ...] = (),
    record_recipes: bool = False,
    schema_cache=None,
    lasting_conflicts=None,
) -> ExplorationSummary:
    """Explore every awake choice. Sleep a prior sibling only across a checked swap.

    Probes execute pure modeled transitions. Opaque operations stay ordered.
    A local certificate expires after this prefix. No reachable-state prepass
    or certification across workflow instances is required.
    `lasting_conflicts` is for the persistent, source, coarse and field modes (see lasting.py).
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
        elif effective in (
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.COARSE_RW_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
        ):
            # Monitor emission is a shared ordered write. Other effects are actor-private.
            isolated = {a for a, p in zip(workflow.actors, workflow.programs, strict=True)
                        if not any(i.violations for i in p)}
    elif (
        hasattr(workflow, "declared_operation_signatures")
        and hasattr(workflow, "build_micro_domain")
        and effective == ExplorerMode.CERTIFIED_OBSERVER_DPOR
        and auto_certify
        and certified_action_pairs is None
        and not bit_model
        and not inferred
        and not truncated
    ):
        from .schema_cache import certify_operation_templates_cached
        cached_pairs, cached_certs, cert_ms, s_checks, s_hits, _micro = certify_operation_templates_cached(
            workflow, schema_cache, depth_limit=bound
        )
        certification_seconds += cert_ms / 1000.0
        schema_checks += s_checks
        schema_hits += s_hits
        if cached_pairs or cached_certs:
            certified_action_pairs = cached_pairs
            certificates.update(tuple(sorted(p)) for p in cached_pairs)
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
            workflow, schema_cache, depth_limit=bound, max_states=1024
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

    def _deliveries_independent(fp_a: EventFootprint, fp_b: EventFootprint, act_a: str, act_b: str) -> bool:
        if fp_a.deliveries is not None and fp_b.deliveries is not None:
            rec_a = {rec for rec, _ in fp_a.deliveries}
            rec_b = {rec for rec, _ in fp_b.deliveries}
            if rec_a & rec_b:
                return False
        elif fp_a.recipient is not None and fp_a.recipient == fp_b.recipient:
            if fp_a.recipient not in (act_a, act_b):
                return False
        return True

    def _pure_ww_deferrable(
        a: tuple[str, str],
        b: tuple[str, str],
        fp_a: EventFootprint,
        fp_b: EventFootprint,
    ) -> frozenset[str]:
        """Return shared write-only keys deferrable until an observer reads them."""
        if a[0] == b[0] or truncated or not (fp_a.instrumented and fp_b.instrumented):
            return frozenset()
        if not _rw_complete(fp_a, fp_b):
            return frozenset()
        if not _deliveries_independent(fp_a, fp_b, a[0], b[0]):
            return frozenset()
        r_a = fp_a.field_reads | fp_a.guard_reads | fp_a.monitor_reads
        r_b = fp_b.field_reads | fp_b.guard_reads | fp_b.monitor_reads
        if (fp_a.field_writes & r_b) or (fp_b.field_writes & r_a):
            return frozenset()
        if _globs_overlap(fp_a.globs, fp_b.field_writes) or _globs_overlap(fp_b.globs, fp_a.field_writes):
            return frozenset()
        return fp_a.field_writes & fp_b.field_writes

    def _shifted_context_commutes(i_idx: int, last_idx: int, first: tuple[str, str], second: tuple[str, str]) -> bool:
        """Verify context-sensitive I_cs both at `s_i` and after non-dependent middle steps."""
        fr_i = trace_stack[i_idx]
        if not _local_probe_commutes(fr_i.state, fr_i.remaining, first, second):
            return False
        # Execute non-dependent intervening steps from `s_i` to the exact meeting state!
        mid_choices = [
            trace_stack[m].choice
            for m in range(i_idx + 1, last_idx)
            if not (hb_bits[m] & (1 << i_idx))
        ]
        if not mid_choices:
            return True
        cur_state = fr_i.state
        cur_rem = fr_i.remaining
        for mid_choice in mid_choices:
            if cur_rem <= 2 or mid_choice not in workflow.enabled_actions(cur_state):
                return False
            # Ensure `first` still commutes past `mid_choice` at `cur_state`!
            if not _local_probe_commutes(cur_state, cur_rem, first, mid_choice):
                return False
            probe_counts["steps"] += 1
            cur_state, _o, _v, _fp = workflow.step_with_footprint(cur_state, *mid_choice)
            cur_rem -= 1
        if first not in workflow.enabled_actions(cur_state) or second not in workflow.enabled_actions(cur_state):
            return False
        return _local_probe_commutes(cur_state, cur_rem, first, second)

    def _separate_calls(first, second):
        """Does the workflow promise that these steps of one agent belong to two calls open at once?"""
        declared = getattr(workflow, "separate_calls", None)
        return declared is not None and declared(first[1], second[1])

    def _runs_without(trace, hb, i, later):
        """Can `later`, the newest step, also run if step `i` and everything that depends on it are left out?"""
        nonlocal tool_calls
        state = trace[i].state
        for m in range(i + 1, len(trace) - 1):
            if not hb[m] & (1 << i):
                if trace[m].choice not in workflow.enabled_actions(state):
                    return True  # not the independence we assumed, so treat it as a race
                state = workflow.step_with_footprint(state, *trace[m].choice)[0]
                tool_calls += 1
        return later in workflow.enabled_actions(state)

    def _ordered_by_agent(trace, hb, i, later):
        """Must `later` follow step `i` because the same agent takes both?

        Not always: one reply can open several calls. Their steps race like any others if the calls are
        declared separate, or if `later` can also run without step `i`.
        """
        earlier = trace[i]
        if earlier.choice[0] != later[0] or _separate_calls(earlier.choice, later):
            return False
        if later == earlier.choice:
            return True
        if later in earlier.enabled or later in earlier.next_enabled:
            return later not in earlier.enabled
        return not _runs_without(trace, hb, i, later)

    def _closed_the_guard(trace, hb, i, later, fp_later):
        """Did step `i` close a guard that a step in between opened again, so that `later` could also run before `i`?"""
        return bool(trace[i].footprint.field_writes & fp_later.guard_reads) and _runs_without(trace, hb, i, later)

    def _commutes_at(
        state_at,
        rem_at,
        first,
        second,
        fp_first,
        fp_second,
        enabled_set,
        *,
        defer_ww: bool = False,
        i_idx: int | None = None,
        last_idx: int | None = None,
    ):
        if rem_at < 2 or not fp_first.instrumented or not fp_second.instrumented:
            return False
        if first[0] == second[0]:
            return (
                _separate_calls(first, second)
                and not are_dependent(TraceEvent("first call", first[1], fp_first), TraceEvent("second call", second[1], fp_second), ExplorerMode.FIELD_RW_DPOR)
                and _rw_complete(fp_first, fp_second)
            )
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
            rw_dep = are_dependent(
                TraceEvent(*first, fp_first),
                TraceEvent(*second, fp_second),
                ExplorerMode.FIELD_RW_DPOR,
            )
            if first not in enabled_set or second not in enabled_set:
                return (
                    not rw_dep
                    and _rw_complete(fp_first, fp_second)
                )
            if i_idx is not None and last_idx is not None and rw_dep:
                return _shifted_context_commutes(i_idx, last_idx, first, second)
            return _local_probe_commutes(state_at, rem_at, first, second)
        if effective == ExplorerMode.ALBERT_ODPOR_CS_OB:
            rw_dep = are_dependent(
                TraceEvent(*first, fp_first),
                TraceEvent(*second, fp_second),
                ExplorerMode.FIELD_RW_DPOR,
            )
            if not rw_dep and _rw_complete(fp_first, fp_second):
                return True
            if defer_ww and _pure_ww_deferrable(first, second, fp_first, fp_second):
                return True
            if first not in enabled_set or second not in enabled_set:
                return False
            if i_idx is not None and last_idx is not None and rw_dep:
                return _shifted_context_commutes(i_idx, last_idx, first, second)
            return _local_probe_commutes(state_at, rem_at, first, second)
        if effective == ExplorerMode.ODPOR_OBSERVERS:
            if not are_dependent(
                TraceEvent(*first, fp_first),
                TraceEvent(*second, fp_second),
                ExplorerMode.FIELD_RW_DPOR,
            ) and _rw_complete(fp_first, fp_second):
                return True
            if defer_ww and _pure_ww_deferrable(first, second, fp_first, fp_second):
                return True
            return False
        # PERSISTENT_DPOR / SOURCE_DPOR / COARSE_RW_DPOR / FIELD_RW_DPOR
        conflict = are_dependent(TraceEvent(*first, fp_first), TraceEvent(*second, fp_second), effective)
        if lasting_conflicts is not None:
            conflict = lasting_conflicts(first, second, conflict)
        return not conflict and _rw_complete(fp_first, fp_second)

    use_backtrack = (
        effective in (ExplorerMode.PERSISTENT_DPOR, ExplorerMode.SOURCE_DPOR)
        and not bit_singletons
        and not (product and not workflow.has_violations)
        and not (inferred and workflow.complete_horizon)
        and not fallback
    )

    if use_backtrack:
        bt_trace: list[_TraceFrame] = []
        bt_hb: list[int] = []
        bt_stack: list[list[tuple[str, str]]] = []
        bt_done: list[set[tuple[str, str]]] = []
        bt_sleep: list[set[tuple[str, str]]] = []
        bt_enabled: list[list[tuple[str, str]]] = []

        def _reopen_bt_all() -> None:
            nonlocal backtracks
            for d, pending_d in enumerate(bt_stack):
                used = set(pending_d) | bt_done[d] | bt_sleep[d]
                for cand in bt_enabled[d]:
                    if cand not in used:
                        pending_d.append(cand)
                        backtracks += 1

        def _reverse_bt(i: int, last_idx: int, k_hb: int) -> None:
            """Ask for the order in which the newest step runs before step `i`."""
            nonlocal backtracks
            fr_i, e_last = bt_trace[i], bt_trace[last_idx].choice
            notdep = [m for m in range(i + 1, last_idx) if not (bt_hb[m] & (1 << i))]
            notdep.append(last_idx)
            v_mask = sum(1 << m for m in notdep)
            initials = [
                bt_trace[m].choice
                for m in notdep
                if not ((k_hb if m == last_idx else bt_hb[m]) & v_mask)
                and bt_trace[m].choice in fr_i.enabled
            ]
            existing = set(bt_stack[i]) | bt_done[i] | bt_sleep[i]
            if not initials:
                for cand in bt_enabled[i]:
                    if cand not in existing:
                        bt_stack[i].append(cand)
                        backtracks += 1
            elif effective == ExplorerMode.SOURCE_DPOR:
                if not any(c in existing for c in initials):
                    bt_stack[i].append(initials[0])
                    backtracks += 1
            else:  # PERSISTENT_DPOR (Flanagan-Godefroid POPL 2005)
                chosen_bt = e_last if e_last in initials else initials[0]
                if chosen_bt not in existing:
                    bt_stack[i].append(chosen_bt)
                    backtracks += 1

        def _race_detect_bt(last_idx: int) -> None:
            e_last = bt_trace[last_idx].choice
            fp_last = bt_trace[last_idx].footprint
            k_hb = 0
            for i in range(last_idx - 1, -1, -1):
                fr_i = bt_trace[i]
                if k_hb & (1 << i):
                    if _closed_the_guard(bt_trace, bt_hb, i, e_last, fp_last):
                        _reverse_bt(i, last_idx, k_hb)
                    continue
                if _ordered_by_agent(bt_trace, bt_hb, i, e_last):
                    k_hb |= (1 << i) | bt_hb[i]
                    continue
                if not _commutes_at(
                    fr_i.state,
                    fr_i.remaining,
                    fr_i.choice,
                    e_last,
                    fr_i.footprint,
                    fp_last,
                    fr_i.enabled,
                    i_idx=i,
                    last_idx=last_idx,
                ):
                    k_hb |= (1 << i) | bt_hb[i]
                    _reverse_bt(i, last_idx, k_hb)
            bt_hb.append(k_hb)

        def dfs_bt(state, remaining, sleeping, signatures) -> None:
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
                    _reopen_bt_all()
                elif workflow.has_unfinished_work(state):
                    reason = TerminalReason.DEADLOCK
                    _reopen_bt_all()
                else:
                    reason = TerminalReason.COMPLETED
                counts[reason] += 1
                if record_recipes:
                    recipes.append(tuple(schedule))
                return

            enabled_set = frozenset(enabled)
            edges: dict[tuple[str, str], Any] = {}

            def edge(choice):
                nonlocal tool_calls
                if choice not in edges:
                    tool_calls += 1
                    edges[choice] = workflow.step_with_footprint(state, *choice)
                return edges[choice]

            local_sleep = set(sleeping)
            awake = [a for a in enabled if a not in local_sleep]
            if not awake:
                return

            depth_d = len(bt_trace)
            pending_d: list[tuple[str, str]] = [awake[0]]
            done_d: set[tuple[str, str]] = set()
            bt_stack.append(pending_d)
            bt_done.append(done_d)
            bt_sleep.append(local_sleep)
            bt_enabled.append(enabled)

            try:
                while True:
                    choice = next(
                        (c for c in pending_d if c not in done_d and c not in local_sleep and c in enabled_set),
                        None,
                    )
                    if choice is None:
                        break
                    done_d.add(choice)
                    nxt, _, violations, fp = edge(choice)
                    nxt_enabled = frozenset(workflow.enabled_actions(nxt))
                    for other in enabled:
                        if other != choice and other not in nxt_enabled and other not in local_sleep:
                            if other not in done_d and other not in pending_d:
                                pending_d.append(other)
                                backtracks += 1

                    bt_trace.append(_TraceFrame(choice, fp, state, remaining, enabled_set, violations, nxt_enabled))
                    _race_detect_bt(depth_d)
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

                    dfs_bt(nxt, remaining - 1, child_sleep, signatures.union(violations))

                    history.pop()
                    if record_recipes:
                        schedule.pop()
                    bt_trace.pop()
                    bt_hb.pop()
                    local_sleep.add(choice)
            finally:
                bt_enabled.pop()
                bt_sleep.pop()
                bt_done.pop()
                bt_stack.pop()

        if measure_memory:
            tracemalloc.start()
        try:
            dfs_bt(workflow.initial_state(), bound, set(), frozenset())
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
            effective.value,
            tuple(recipes),
            schema_checks,
            schema_hits,
            probe_counts["steps"],
        )

    use_optimal = (
        effective in (
            ExplorerMode.COARSE_RW_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        )
        and not bit_singletons
        and not (product and not workflow.has_violations)
        and not (inferred and workflow.complete_horizon)
        and not fallback
    )

    if use_optimal:
        trace_stack: list[_TraceFrame] = []
        hb_bits: list[int] = []
        deferred_ww: list[tuple[int, int, frozenset[str]]] = []
        wakeup_stack: list[_WakeupNode] = []
        done_stack: list[set[tuple[str, str]]] = []
        sleep_stack: list[dict[tuple[str, str], frozenset[tuple[str, str]]]] = []
        enabled_stack: list[list[tuple[str, str]]] = []

        defers_writes = effective in (ExplorerMode.ODPOR_OBSERVERS, ExplorerMode.ALBERT_ODPOR_CS_OB)

        def _reopen_truncated() -> None:
            nonlocal backtracks
            for d, wu in enumerate(wakeup_stack):
                done_d = done_stack[d]
                sleep_d = sleep_stack[d]
                for choice in enabled_stack[d]:
                    if choice not in done_d and choice not in sleep_d and choice not in wu.children:
                        wu.children[choice] = _WakeupNode()
                        backtracks += 1

        def _wu_insert(
            depth_idx: int,
            seq: list[tuple[str, str]],
            *,
            awake: frozenset[tuple[str, str]] = frozenset(),
        ) -> None:
            nonlocal backtracks
            if not seq:
                return
            cur_depth = depth_idx
            cur_node = wakeup_stack[depth_idx]
            rem = list(seq)
            while rem:
                cur_sleep = sleep_stack[cur_depth] if cur_depth < len(sleep_stack) else {}
                if rem[0] in cur_sleep and rem[0] not in awake and rem[0] not in cur_node.force_awake:
                    return
                if rem[0] in cur_node.children:
                    nxt_node = cur_node.children[rem[0]]
                    if len(rem) > 1:
                        nxt_node.force_awake |= awake
                    is_active = cur_depth < len(wakeup_stack) and cur_node.active_child == rem[0]
                    if not is_active and not nxt_node.children and len(rem) > 1:
                        tail_node = nxt_node
                        for idx_t, act in enumerate(rem[1:]):
                            tail_node = tail_node.children.setdefault(act, _WakeupNode())
                            if idx_t + 1 < len(rem) - 1:
                                tail_node.force_awake |= awake
                        return
                    cur_node = nxt_node
                    rem = rem[1:]
                    cur_depth += 1
                    continue
                merged = False
                for existing_act, existing_node in list(cur_node.children.items()):
                    if existing_act in rem:
                        idx = rem.index(existing_act)
                        if idx == 0:
                            merged = True
                            break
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
                            if len(rem) > 1:
                                cur_node.force_awake |= awake
                            rem = rem[1:]
                            cur_depth += 1
                            merged = True
                            break
                if merged:
                    continue
                is_new_branch = bool(cur_node.children or cur_sleep or (cur_depth < len(done_stack) and done_stack[cur_depth]))
                tail = cur_node
                for idx_t, act in enumerate(rem):
                    nxt_n = _WakeupNode()
                    if idx_t < len(rem) - 1:
                        nxt_n.force_awake |= awake
                    tail.children[act] = nxt_n
                    tail = nxt_n
                if is_new_branch:
                    backtracks += 1
                return

        def _reverse_deferred(di: int, dj: int) -> None:
            first = trace_stack[di]
            between = [trace_stack[m].choice for m in range(di + 1, dj + 1) if not (hb_bits[m] & (1 << di))]
            if between and between[0] in first.enabled:
                _wu_insert(di, [*between, first.choice], awake=frozenset({first.choice}))

        def _observed_writes(indices: list[int]) -> frozenset[tuple[str, str]]:
            """Writes in this sequence that overwrite another one before a later step reads the value."""
            found = set()
            for k, z in enumerate(indices):
                fp = trace_stack[z].footprint
                reads = fp.field_reads | fp.guard_reads | fp.monitor_reads
                for j, y in enumerate(indices[:k]):
                    for x in indices[:j]:
                        keys = trace_stack[x].footprint.field_writes & trace_stack[y].footprint.field_writes
                        if keys & reads or _globs_overlap(fp.globs, keys):
                            found.add(trace_stack[y].choice)
            return frozenset(found)

        def _reverse(i: int, last_idx: int) -> None:
            """Ask for the order in which the newest step runs before step `i`."""
            kept = [m for m in range(i + 1, last_idx) if not (hb_bits[m] & (1 << i))] + [last_idx]
            v = [trace_stack[m].choice for m in kept]
            if v[0] in trace_stack[i].enabled:
                _wu_insert(i, v, awake=_observed_writes(kept) if defers_writes else frozenset())
            else:
                for cand in enabled_stack[i]:
                    if cand not in done_stack[i] and cand not in sleep_stack[i]:
                        _wu_insert(i, [cand])

        def _race_detect(last_idx: int) -> None:
            e_last = trace_stack[last_idx].choice
            fp_last = trace_stack[last_idx].footprint
            viol_last = trace_stack[last_idx].violations
            use_defer = defers_writes
            if use_defer:
                obs_keys = fp_last.field_reads | fp_last.guard_reads | fp_last.monitor_reads
                for di, dj, ww_keys in list(deferred_ww):
                    if dj >= last_idx:
                        continue
                    if (obs_keys & ww_keys) or _globs_overlap(fp_last.globs, ww_keys):
                        fr_di = trace_stack[di]
                        fr_dj = trace_stack[dj]
                        if (
                            effective == ExplorerMode.ALBERT_ODPOR_CS_OB
                            and fr_dj.choice in fr_di.enabled
                            and _shifted_context_commutes(di, dj, fr_di.choice, fr_dj.choice)
                        ):
                            continue
                        _reverse_deferred(di, dj)

            k_hb = 0
            for i in range(last_idx - 1, -1, -1):
                fr_i = trace_stack[i]
                if k_hb & (1 << i):
                    if _closed_the_guard(trace_stack, hb_bits, i, e_last, fp_last):
                        _reverse(i, last_idx)
                    continue
                if _ordered_by_agent(trace_stack, hb_bits, i, e_last):
                    k_hb |= (1 << i) | hb_bits[i]
                    continue
                commutes = _commutes_at(
                    fr_i.state,
                    fr_i.remaining,
                    fr_i.choice,
                    e_last,
                    fr_i.footprint,
                    fp_last,
                    fr_i.enabled,
                    defer_ww=use_defer and not fr_i.violations and not viol_last,
                    i_idx=i,
                    last_idx=last_idx,
                )
                if commutes:
                    if use_defer and not fr_i.violations and not viol_last:
                        ww_keys = _pure_ww_deferrable(fr_i.choice, e_last, fr_i.footprint, fp_last)
                        if ww_keys:
                            if e_last in fr_i.enabled and e_last in fr_i.next_enabled:
                                deferred_ww.append((i, last_idx, ww_keys))
                            else:
                                commutes = False
                if not commutes:
                    k_hb |= (1 << i) | hb_bits[i]
                    _reverse(i, last_idx)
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
                    # A blocked step is not in the trace, so its races are not detected. Its guard
                    # also reads the values whose write order was deferred for lack of a reader.
                    reason = TerminalReason.DEADLOCK
                    _reopen_truncated()
                    for di, dj, _keys in deferred_ww:
                        _reverse_deferred(di, dj)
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

            # Each sleeping step keeps the steps that could run right before and right after it. Only their
            # write order was deferred by `_race_detect`. Any other write race was reversed at once.
            local_sleep = {c: near for c, near in sleeping.items() if c not in wu_node.force_awake}
            if not wu_node.children:
                first_cand = next((a for a in enabled if a not in local_sleep), None)
                if first_cand is None:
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
                        for stale in [
                            c for c in list(wu_node.children) if c in done_d or c in local_sleep or c not in enabled_set
                        ]:
                            del wu_node.children[stale]
                        if not wu_node.children:
                            # The steps planned here were blocked. Still run one, or this branch is lost.
                            awake = next((a for a in enabled if a not in local_sleep), None)
                            if done_d or awake is None:
                                break
                            wu_node.children[awake] = _WakeupNode()
                        continue

                    child_wu = wu_node.children[choice]
                    wu_node.active_child = choice
                    done_d.add(choice)
                    nxt, _, violations, fp = edge(choice)

                    nxt_enabled = frozenset(workflow.enabled_actions(nxt))
                    for other in enabled:
                        if other != choice and other not in nxt_enabled and other not in local_sleep:
                            if other not in done_d and other not in wu_node.children:
                                wu_node.children[other] = _WakeupNode()
                                backtracks += 1

                    trace_stack.append(
                        _TraceFrame(choice, fp, state, remaining, enabled_set, violations, nxt_enabled)
                    )
                    _race_detect(depth_d)

                    use_defer_sleep = effective in (
                        ExplorerMode.ODPOR_OBSERVERS,
                        ExplorerMode.ALBERT_ODPOR_CS_OB,
                    ) and not violations
                    child_sleep = {
                        other: near
                        for other, near in local_sleep.items()
                        if other in enabled_set
                        and other not in child_wu.force_awake
                        and _commutes_at(
                            state,
                            remaining,
                            choice,
                            other,
                            fp,
                            edge(other)[3],
                            enabled_set,
                            defer_ww=use_defer_sleep and choice in near and not edge(other)[2],
                        )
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
                    if use_defer_sleep or deferred_ww:
                        deferred_ww[:] = [item for item in deferred_ww if item[1] < len(trace_stack)]
                    wu_node.active_child = None
                    del wu_node.children[choice]
                    local_sleep[choice] = enabled_set & nxt_enabled
            finally:
                enabled_stack.pop()
                sleep_stack.pop()
                done_stack.pop()
                wakeup_stack.pop()

        if measure_memory:
            tracemalloc.start()
        try:
            dfs_optimal(workflow.initial_state(), bound, {}, frozenset(), _WakeupNode())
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
        algo_name = effective.value if effective in (
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ) else "optimal_dpor"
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
