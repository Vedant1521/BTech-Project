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

from dpor_explorer.explorer import ExplorerMode, _WakeupNode, _globs_overlap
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
class StatelessExplorationSummary:
    backend_name: str
    mode: str  # ExplorerMode value or "stateless_exhaustive" / "opaque_exhaustive"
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
    sample_footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = field(
        default_factory=dict
    )
    bounded_fallback: bool = False
    fallback_reason: str | None = None
    algorithm: str = "optimal_dpor"


def _trace_dependent(e1: StatelessTraceEvent, e2: StatelessTraceEvent) -> bool:
    if e1.actor == e2.actor:
        return True
    fp1, fp2 = e1.footprint, e2.footprint
    if not (fp1.instrumented and fp2.instrumented):
        return True
    if fp1.deliveries and fp2.deliveries:
        if {r for r, _ in fp1.deliveries} & {r for r, _ in fp2.deliveries}:
            return True
    r1 = fp1.reads | fp1.guard_reads | fp1.monitor_reads
    r2 = fp2.reads | fp2.guard_reads | fp2.monitor_reads
    return bool(
        (fp1.writes & (r2 | fp2.writes))
        or (fp2.writes & (r1 | fp1.writes))
        or _globs_overlap(fp1.globs, fp2.writes)
        or _globs_overlap(fp2.globs, fp1.writes)
    )


def _pure_ww_keys(e1: StatelessTraceEvent, e2: StatelessTraceEvent) -> frozenset[str]:
    if e1.actor == e2.actor:
        return frozenset()
    fp1, fp2 = e1.footprint, e2.footprint
    if not (fp1.instrumented and fp2.instrumented):
        return frozenset()
    if fp1.deliveries and fp2.deliveries and ({r for r, _ in fp1.deliveries} & {r for r, _ in fp2.deliveries}):
        return frozenset()
    r1 = fp1.reads | fp1.guard_reads | fp1.monitor_reads
    r2 = fp2.reads | fp2.guard_reads | fp2.monitor_reads
    if (fp1.writes & r2) or (fp2.writes & r1):
        return frozenset()
    if _globs_overlap(fp1.globs, fp2.writes) or _globs_overlap(fp2.globs, fp1.writes):
        return frozenset()
    return fp1.writes & fp2.writes


def _resolve_stateless_mode(use_dpor: bool, mode: ExplorerMode | str | None) -> ExplorerMode:
    if not use_dpor:
        return ExplorerMode.EXHAUSTIVE
    if mode is None or mode == "sleep" or mode == "optimal_dpor":
        return ExplorerMode.FIELD_RW_DPOR
    if mode == "source":
        return ExplorerMode.SOURCE_DPOR
    if isinstance(mode, ExplorerMode):
        return mode
    return ExplorerMode(str(mode))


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
]:
    """Restore a clean snapshot on disk and replay `prefix` through the MCP gateway."""
    gw = MCPGateway(backend, program, monitors=monitors)
    events: list[StatelessTraceEvent] = []
    viols: list[ViolationSignature] = []
    footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = {}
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
        for v in outcome.violations:
            if v not in viols:
                viols.append(v)

    return gw, events, viols, footprints, calls


def explore_real_system(
    backend: BackendAdapter,
    program: RealAgentProgram,
    *,
    use_dpor: bool = True,
    mode: ExplorerMode | str | None = None,
    depth_limit: int | None = None,
    strict: bool = False,
    record_recipes: bool = False,
    monitors: Sequence[Any] = (),
) -> StatelessExplorationSummary:
    """Explore all equivalence classes (or all schedules) via stateless prefix replay."""
    resolved_mode = _resolve_stateless_mode(use_dpor, mode)
    bound = backend.max_depth if depth_limit is None else depth_limit
    t0 = time.perf_counter()

    schedules_explored = 0
    prefix_replays = 0
    tool_calls_executed = 0
    backtracks = 0
    witnesses: dict[ViolationSignature, tuple[tuple[str, int, str], ...]] = {}
    sample_footprints: dict[tuple[str, int, str], TraceDerivedFootprint] = {}
    terminal_counts: dict[TerminalReason, int] = {
        TerminalReason.COMPLETED: 0,
        TerminalReason.DEADLOCK: 0,
        TerminalReason.BOUND_REACHED: 0,
    }

    # A read/write trace observed once does not certify another actor's future
    # policy, guard, or tool arguments. Only a declared actor-local product
    # can use cross-actor pruning on the complete horizon unless explicit certification opts in.
    product_fn = getattr(backend, "isolated_program_length", None)
    product_length = product_fn(program) if product_fn is not None else None
    fallback_reason: str | None = None
    if resolved_mode != ExplorerMode.EXHAUSTIVE:
        if product_length is None:
            fallback_reason = "missing_isolated_program_length_contract"
        elif bound < product_length:
            fallback_reason = f"bound_below_program_length:{bound}<{product_length}"
    fallback = fallback_reason is not None
    if fallback and strict:
        raise RuntimeError(f"Strict DPOR fallback blocked on {backend.name}: {fallback_reason}")

    exhaustive_recipes = []
    if resolved_mode == ExplorerMode.EXHAUSTIVE or fallback:
        def dfs_exhaustive(
            gw: MCPGateway,
            prefix: list[tuple[str, int, str]],
            acc_viols: list[ViolationSignature],
            *,
            owns_gw: bool,
        ) -> None:
            nonlocal schedules_explored, prefix_replays, tool_calls_executed
            pending = gw.list_pending_calls()
            if not pending:
                reason = (
                    TerminalReason.DEADLOCK
                    if gw.has_unfinished_work()
                    else TerminalReason.COMPLETED
                )
                terminal_counts[reason] += 1
                schedules_explored += 1
                if record_recipes:
                    exhaustive_recipes.append(tuple(actor for actor, _, _ in prefix))
                final_viols = list(acc_viols)
                for tv in gw.check_terminal_invariants():
                    if tv not in final_viols:
                        final_viols.append(tv)
                for sig in final_viols:
                    if sig not in witnesses:
                        witnesses[sig] = tuple(prefix)
                if owns_gw:
                    gw.close()
                return

            if len(prefix) >= bound:
                terminal_counts[TerminalReason.BOUND_REACHED] += 1
                schedules_explored += 1
                if record_recipes:
                    exhaustive_recipes.append(tuple(actor for actor, _, _ in prefix))
                final_viols = list(acc_viols)
                for tv in gw.check_terminal_invariants():
                    if tv not in final_viols:
                        final_viols.append(tv)
                for sig in final_viols:
                    if sig not in witnesses:
                        witnesses[sig] = tuple(prefix)
                if owns_gw:
                    gw.close()
                return

            next_keys = [c.call_key for c in pending]
            first_branch = True
            try:
                for key in next_keys:
                    if first_branch and owns_gw:
                        branch_gw = gw
                        first_branch = False
                    else:
                        branch_gw, _ev, _rv, _fps, rcalls = _run_prefix_from_snapshot(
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
                    try:
                        dfs_exhaustive(branch_gw, prefix, next_viols, owns_gw=True)
                    finally:
                        prefix.pop()
            finally:
                if first_branch and owns_gw:
                    gw.close()

        root_gw = MCPGateway(backend, program, monitors=monitors)
        prefix_replays += 1
        dfs_exhaustive(root_gw, [], [], owns_gw=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return StatelessExplorationSummary(
            backend_name=backend.name,
            mode="opaque_exhaustive" if fallback else "stateless_exhaustive",
            actor_recipes=tuple(exhaustive_recipes),
            schedules_explored=schedules_explored,
            prefix_replays=prefix_replays,
            tool_calls_executed=tool_calls_executed,
            backtracks=0,
            signatures=frozenset(witnesses.keys()),
            witnesses=witnesses,
            terminal_counts=terminal_counts,
            elapsed_ms=elapsed_ms,
            sample_footprints=sample_footprints,
            bounded_fallback=fallback,
            fallback_reason=fallback_reason,
            algorithm="exhaustive",
        )

    recipes: list[tuple[str, ...]] = []
    trace: list[StatelessTraceEvent] = []
    happens_before: list[int] = []
    deferred_ww: list[tuple[int, int, frozenset[str]]] = []

    def _adjacent_snapshot_commutes(
        prefix: list[tuple[str, int, str]],
        k_a: tuple[str, int, str],
        k_b: tuple[str, int, str],
    ) -> bool:
        nonlocal prefix_replays, tool_calls_executed
        state_fn = getattr(backend, "canonical_state_key", None)
        if state_fn is None:
            return False
        gw1, _ev1, _v1, _fp1, c1 = _run_prefix_from_snapshot(backend, program, prefix, monitors=monitors)
        prefix_replays += 1
        tool_calls_executed += c1
        try:
            pm1 = {c.call_key: c for c in gw1.list_pending_calls()}
            if k_a not in pm1 or k_b not in pm1:
                return False
            _, o_a1 = gw1.dispatch_call(pm1[k_a].call_id)
            tool_calls_executed += 1
            pm1_next = {c.call_key: c for c in gw1.list_pending_calls()}
            if k_b not in pm1_next:
                return False
            _, o_ab = gw1.dispatch_call(pm1_next[k_b].call_id)
            tool_calls_executed += 1
            st_ab = state_fn(gw1.handle)
            pend_ab = tuple(c.call_key for c in gw1.list_pending_calls())
            obs_ab = tuple(sorted(((o_a1.response_payload, o_ab.response_payload),), key=str))
            viols_ab = (o_a1.violations, o_ab.violations)
        finally:
            gw1.close()

        gw2, _ev2, _v2, _fp2, c2 = _run_prefix_from_snapshot(backend, program, prefix, monitors=monitors)
        prefix_replays += 1
        tool_calls_executed += c2
        try:
            pm2 = {c.call_key: c for c in gw2.list_pending_calls()}
            if k_b not in pm2:
                return False
            _, o_b1 = gw2.dispatch_call(pm2[k_b].call_id)
            tool_calls_executed += 1
            pm2_next = {c.call_key: c for c in gw2.list_pending_calls()}
            if k_a not in pm2_next:
                return False
            _, o_ba = gw2.dispatch_call(pm2_next[k_a].call_id)
            tool_calls_executed += 1
            st_ba = state_fn(gw2.handle)
            pend_ba = tuple(c.call_key for c in gw2.list_pending_calls())
            viols_ba = (o_ba.violations, o_b1.violations)
        finally:
            gw2.close()
        return (
            st_ab == st_ba
            and pend_ab == pend_ba
            and o_a1.response_payload == o_ba.response_payload
            and o_ab.response_payload == o_b1.response_payload
            and viols_ab == viols_ba
        )

    def _events_commute(
        e1: StatelessTraceEvent,
        e2: StatelessTraceEvent,
        *,
        prefix: list[tuple[str, int, str]] | None = None,
        defer_ww: bool = False,
    ) -> bool:
        if not _trace_dependent(e1, e2):
            return True
        if defer_ww and _pure_ww_keys(e1, e2):
            return True
        if resolved_mode == ExplorerMode.ALBERT_ODPOR_CS_OB and prefix is not None:
            return _adjacent_snapshot_commutes(prefix, e1.call_key, e2.call_key)
        return False

    if resolved_mode in (ExplorerMode.PERSISTENT_DPOR, ExplorerMode.SOURCE_DPOR):
        backtrack_sets: list[list[tuple[str, int, str]]] = []
        done_sets: list[set[tuple[str, int, str]]] = []
        enabled_at_depth: list[list[tuple[str, int, str]]] = []
        sleep_at_depth: list[list[StatelessTraceEvent]] = []

        def _reopen_bt() -> None:
            nonlocal backtracks
            for d, pending_d in enumerate(backtrack_sets):
                sleep_keys = {ev.call_key for ev in sleep_at_depth[d]}
                used = set(pending_d) | done_sets[d] | sleep_keys
                for cand in enabled_at_depth[d]:
                    if cand not in used:
                        pending_d.append(cand)
                        backtracks += 1

        def race_detect_bt(last_idx: int) -> None:
            nonlocal backtracks
            hb = happens_before
            e_last = trace[last_idx]
            k_hb = 0
            for i in range(last_idx - 1, -1, -1):
                if k_hb & (1 << i):
                    continue
                if trace[i].actor == e_last.actor:
                    k_hb |= (1 << i) | hb[i]
                    continue
                if _events_commute(trace[i], e_last):
                    continue
                k_hb |= (1 << i) | hb[i]
                notdep = [m for m in range(i + 1, last_idx) if not (hb[m] & (1 << i))]
                notdep.append(last_idx)
                v_set = sum(1 << m for m in notdep)
                initials = [
                    trace[m].call_key
                    for m in notdep
                    if not ((k_hb if m == last_idx else hb[m]) & v_set)
                    and trace[m].call_key in enabled_at_depth[i]
                ]
                sleep_keys = {ev.call_key for ev in sleep_at_depth[i]}
                existing = set(backtrack_sets[i]) | done_sets[i] | sleep_keys
                if not initials:
                    for cand in enabled_at_depth[i]:
                        if cand not in existing:
                            backtrack_sets[i].append(cand)
                            backtracks += 1
                elif resolved_mode == ExplorerMode.SOURCE_DPOR:
                    if not any(c in existing for c in initials):
                        backtrack_sets[i].append(initials[0])
                        backtracks += 1
                else:  # PERSISTENT_DPOR
                    chosen = e_last.call_key if e_last.call_key in initials else initials[0]
                    if chosen not in existing:
                        backtrack_sets[i].append(chosen)
                        backtracks += 1
            hb.append(k_hb)

        def dfs_bt(
            gw: MCPGateway,
            prefix: list[tuple[str, int, str]],
            sleep: list[StatelessTraceEvent],
            acc_viols: list[ViolationSignature],
            *,
            owns_gw: bool,
        ) -> None:
            nonlocal schedules_explored, prefix_replays, tool_calls_executed, backtracks
            pending = gw.list_pending_calls()
            if not pending or len(prefix) >= bound:
                if len(prefix) >= bound and pending:
                    reason = TerminalReason.BOUND_REACHED
                    _reopen_bt()
                elif gw.has_unfinished_work():
                    reason = TerminalReason.DEADLOCK
                    _reopen_bt()
                else:
                    reason = TerminalReason.COMPLETED
                terminal_counts[reason] += 1
                schedules_explored += 1
                if record_recipes:
                    recipes.append(tuple(actor for actor, _, _ in prefix))
                final_viols = list(acc_viols)
                for tv in gw.check_terminal_invariants():
                    if tv not in final_viols:
                        final_viols.append(tv)
                for sig in final_viols:
                    if sig not in witnesses:
                        witnesses[sig] = tuple(prefix)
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

            backtrack_sets.append([candidates[0]])
            done_sets.append(set())
            enabled_at_depth.append(enabled_keys)
            sleep_at_depth.append(list(sleep))
            local_sleep = list(sleep)
            first_branch = True

            try:
                while True:
                    next_key = next(
                        (c for c in backtrack_sets[depth] if c not in done_sets[depth] and c not in sleep_keys),
                        None,
                    )
                    if next_key is None:
                        break
                    done_sets[depth].add(next_key)
                    if first_branch and owns_gw:
                        branch_gw = gw
                        first_branch = False
                    else:
                        branch_gw, _ev, _rv, _fps, rcalls = _run_prefix_from_snapshot(
                            backend, program, prefix, monitors=monitors
                        )
                        prefix_replays += 1
                        tool_calls_executed += rcalls

                    pending_map = {c.call_key: c for c in branch_gw.list_pending_calls()}
                    call, outcome = branch_gw.dispatch_call(pending_map[next_key].call_id)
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
                    race_detect_bt(len(trace) - 1)

                    next_viols = list(acc_viols)
                    for v in outcome.violations:
                        if v not in next_viols:
                            next_viols.append(v)

                    pending_after = {c.call_key for c in branch_gw.list_pending_calls()}
                    for other in enabled_keys:
                        if other != next_key and other not in pending_after and other not in sleep_keys:
                            if other not in done_sets[depth] and other not in backtrack_sets[depth]:
                                backtrack_sets[depth].append(other)
                                backtracks += 1

                    next_sleep = [
                        sev
                        for sev in local_sleep
                        if sev.call_key in pending_after and _events_commute(ev, sev)
                    ]
                    if bound < backend.max_depth:
                        next_sleep = []
                    prefix.append(next_key)
                    try:
                        dfs_bt(branch_gw, prefix, next_sleep, next_viols, owns_gw=True)
                    finally:
                        prefix.pop()
                        trace.pop()
                        happens_before.pop()

                    local_sleep.append(ev)
                    sleep_at_depth[depth] = list(local_sleep)
                    sleep_keys = {e.call_key for e in local_sleep}
            finally:
                backtrack_sets.pop()
                done_sets.pop()
                enabled_at_depth.pop()
                sleep_at_depth.pop()
                if first_branch and owns_gw:
                    gw.close()

        root_gw = MCPGateway(backend, program, monitors=monitors)
        prefix_replays += 1
        dfs_bt(root_gw, [], [], [], owns_gw=True)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        return StatelessExplorationSummary(
            backend_name=backend.name,
            actor_recipes=tuple(recipes),
            mode=resolved_mode.value,
            schedules_explored=schedules_explored,
            prefix_replays=prefix_replays,
            tool_calls_executed=tool_calls_executed,
            backtracks=backtracks,
            signatures=frozenset(witnesses.keys()),
            witnesses=witnesses,
            terminal_counts=terminal_counts,
            elapsed_ms=elapsed_ms,
            sample_footprints=sample_footprints,
            bounded_fallback=False,
            fallback_reason=None,
            algorithm=resolved_mode.value,
        )

    # Stateless Wakeup-Tree Optimal-DPOR (shared design with explorer.py)
    wakeup_stack: list[_WakeupNode] = []
    done_sets_wu: list[set[Any]] = []
    enabled_wu: list[list[Any]] = []
    sleep_wu: list[list[StatelessTraceEvent]] = []
    prefix_at_depth: list[list[tuple[str, int, str]]] = []
    truncated_bound = bound < backend.max_depth

    def _reopen_wu() -> None:
        nonlocal backtracks
        for d, wu in enumerate(wakeup_stack):
            done_d = done_sets_wu[d]
            sleep_k = {ev.call_key for ev in sleep_wu[d]}
            for cand in enabled_wu[d]:
                if cand not in done_d and cand not in sleep_k and cand not in wu.children:
                    wu.children[cand] = _WakeupNode()
                    backtracks += 1

    def _wu_insert(
        depth_idx: int,
        seq: list[tuple[str, int, str]],
        *,
        force_awake_last: tuple[str, int, str] | None = None,
    ) -> None:
        nonlocal backtracks
        if not seq:
            return
        cur_depth = depth_idx
        cur_node = wakeup_stack[depth_idx]
        rem = list(seq)
        while rem:
            cur_sleep = {ev.call_key for ev in sleep_wu[cur_depth]} if cur_depth < len(sleep_wu) else set()
            if rem[0] in cur_sleep and rem[0] != force_awake_last and rem[0] not in cur_node.force_awake:
                return
            if rem[0] in cur_node.children:
                nxt_node = cur_node.children[rem[0]]
                if force_awake_last is not None and len(rem) > 1:
                    nxt_node.force_awake.add(force_awake_last)
                cur_node = nxt_node
                rem = rem[1:]
                cur_depth += 1
                continue
            is_new = bool(cur_node.children or cur_sleep or (cur_depth < len(done_sets_wu) and done_sets_wu[cur_depth]))
            tail = cur_node
            for idx_t, act in enumerate(rem):
                nxt_n = _WakeupNode()
                if force_awake_last is not None and idx_t < len(rem) - 1:
                    nxt_n.force_awake.add(force_awake_last)
                tail.children[act] = nxt_n
                tail = nxt_n
            if is_new:
                backtracks += 1
            return

    def _race_detect_wu(last_idx: int) -> None:
        e_last = trace[last_idx]
        fp_last = e_last.footprint
        use_defer = (
            resolved_mode in (ExplorerMode.ODPOR_OBSERVERS, ExplorerMode.ALBERT_ODPOR_CS_OB)
            and not truncated_bound
        )
        if use_defer:
            obs_keys = fp_last.reads | fp_last.guard_reads | fp_last.monitor_reads
            for di, dj, ww_keys in list(deferred_ww):
                if dj >= last_idx:
                    continue
                if (obs_keys & ww_keys) or _globs_overlap(fp_last.globs, ww_keys):
                    ev_i = trace[di]
                    mid_seq = [
                        trace[m].call_key
                        for m in range(di + 1, dj + 1)
                        if not (happens_before[m] & (1 << di))
                    ]
                    v_obs = mid_seq + [ev_i.call_key]
                    if v_obs and v_obs[0] in enabled_wu[di]:
                        _wu_insert(di, v_obs, force_awake_last=ev_i.call_key)

        k_hb = 0
        for i in range(last_idx - 1, -1, -1):
            if k_hb & (1 << i):
                continue
            ev_i = trace[i]
            if ev_i.actor == e_last.actor:
                k_hb |= (1 << i) | happens_before[i]
                continue
            commutes = _events_commute(
                ev_i,
                e_last,
                prefix=prefix_at_depth[i] if len(prefix_at_depth[i]) + 1 == len(trace) else None,
                defer_ww=use_defer,
            )
            if commutes and use_defer:
                ww_keys = _pure_ww_keys(ev_i, e_last)
                if ww_keys:
                    if e_last.call_key in enabled_wu[i]:
                        deferred_ww.append((i, last_idx, ww_keys))
                    else:
                        commutes = False
            if not commutes:
                k_hb |= (1 << i) | happens_before[i]
                notdep = [
                    trace[m].call_key
                    for m in range(i + 1, last_idx)
                    if not (happens_before[m] & (1 << i))
                ]
                v = notdep + [e_last.call_key]
                if v[0] in enabled_wu[i]:
                    _wu_insert(i, v)
                else:
                    sleep_k = {ev.call_key for ev in sleep_wu[i]}
                    for cand in enabled_wu[i]:
                        if cand not in done_sets_wu[i] and cand not in sleep_k:
                            _wu_insert(i, [cand])
        happens_before.append(k_hb)

    def dfs_optimal_stateless(
        gw: MCPGateway,
        prefix: list[tuple[str, int, str]],
        sleep: list[StatelessTraceEvent],
        acc_viols: list[ViolationSignature],
        wu_node: _WakeupNode,
        *,
        owns_gw: bool,
    ) -> None:
        nonlocal schedules_explored, prefix_replays, tool_calls_executed, backtracks
        pending = gw.list_pending_calls()
        if not pending or len(prefix) >= bound:
            if pending and len(prefix) >= bound:
                reason = TerminalReason.BOUND_REACHED
                _reopen_wu()
            elif gw.has_unfinished_work():
                reason = TerminalReason.DEADLOCK
            else:
                reason = TerminalReason.COMPLETED
            terminal_counts[reason] += 1
            schedules_explored += 1
            if record_recipes:
                recipes.append(tuple(actor for actor, _, _ in prefix))
            final_viols = list(acc_viols)
            for tv in gw.check_terminal_invariants():
                if tv not in final_viols:
                    final_viols.append(tv)
            for sig in final_viols:
                if sig not in witnesses:
                    witnesses[sig] = tuple(prefix)
            if owns_gw:
                gw.close()
            return

        depth = len(prefix)
        local_sleep = [sev for sev in sleep if sev.call_key not in wu_node.force_awake]
        sleep_keys = {ev.call_key for ev in local_sleep}
        enabled_keys = [c.call_key for c in pending]
        enabled_set = set(enabled_keys)
        if not wu_node.children:
            first_cand = next((k for k in enabled_keys if k not in sleep_keys), None)
            if first_cand is None:
                if owns_gw:
                    gw.close()
                return
            wu_node.children[first_cand] = _WakeupNode()

        done_d: set[Any] = set()
        wakeup_stack.append(wu_node)
        done_sets_wu.append(done_d)
        sleep_wu.append(list(local_sleep))
        enabled_wu.append(enabled_keys)
        prefix_at_depth.append(list(prefix))
        first_branch = True

        try:
            while True:
                sleep_keys = {ev.call_key for ev in local_sleep}
                next_key = next(
                    (
                        c
                        for c in wu_node.children
                        if c not in done_d and c not in sleep_keys and c in enabled_set
                    ),
                    None,
                )
                if next_key is None:
                    for stale in [
                        c for c in list(wu_node.children) if c in done_d or c in sleep_keys or c not in enabled_set
                    ]:
                        del wu_node.children[stale]
                    if not wu_node.children:
                        break
                    continue

                child_wu = wu_node.children[next_key]
                wu_node.active_child = next_key
                done_d.add(next_key)
                if first_branch and owns_gw:
                    branch_gw = gw
                    first_branch = False
                else:
                    branch_gw, _ev, _rv, _fps, rcalls = _run_prefix_from_snapshot(
                        backend, program, prefix, monitors=monitors
                    )
                    prefix_replays += 1
                    tool_calls_executed += rcalls

                pending_map = {c.call_key: c for c in branch_gw.list_pending_calls()}
                call, outcome = branch_gw.dispatch_call(pending_map[next_key].call_id)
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

                pending_after = {c.call_key for c in branch_gw.list_pending_calls()}
                for other in enabled_keys:
                    if other != next_key and other not in pending_after and other not in sleep_keys:
                        if other not in done_d and other not in wu_node.children:
                            wu_node.children[other] = _WakeupNode()
                            backtracks += 1

                trace.append(ev)
                _race_detect_wu(depth)

                next_viols = list(acc_viols)
                for v in outcome.violations:
                    if v not in next_viols:
                        next_viols.append(v)

                use_defer_sleep = (
                    resolved_mode in (ExplorerMode.ODPOR_OBSERVERS, ExplorerMode.ALBERT_ODPOR_CS_OB)
                    and not truncated_bound
                )
                next_sleep = [
                    sev
                    for sev in local_sleep
                    if sev.call_key in pending_after
                    and sev.call_key not in child_wu.force_awake
                    and _events_commute(ev, sev, defer_ww=use_defer_sleep)
                ]
                if truncated_bound:
                    next_sleep = []

                prefix.append(next_key)
                try:
                    dfs_optimal_stateless(branch_gw, prefix, next_sleep, next_viols, child_wu, owns_gw=True)
                finally:
                    prefix.pop()
                    trace.pop()
                    happens_before.pop()
                    if deferred_ww:
                        deferred_ww[:] = [item for item in deferred_ww if item[1] < len(trace)]

                wu_node.active_child = None
                del wu_node.children[next_key]
                local_sleep.append(ev)
                sleep_wu[depth] = list(local_sleep)
        finally:
            prefix_at_depth.pop()
            enabled_wu.pop()
            sleep_wu.pop()
            done_sets_wu.pop()
            wakeup_stack.pop()
            if first_branch and owns_gw:
                gw.close()

    root_gw = MCPGateway(backend, program, monitors=monitors)
    prefix_replays += 1
    dfs_optimal_stateless(root_gw, [], [], [], _WakeupNode(), owns_gw=True)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    return StatelessExplorationSummary(
        backend_name=backend.name,
        actor_recipes=tuple(recipes),
        mode=resolved_mode.value,
        schedules_explored=schedules_explored,
        prefix_replays=prefix_replays,
        tool_calls_executed=tool_calls_executed,
        backtracks=backtracks,
        signatures=frozenset(witnesses.keys()),
        witnesses=witnesses,
        terminal_counts=terminal_counts,
        elapsed_ms=elapsed_ms,
        sample_footprints=sample_footprints,
        bounded_fallback=False,
        fallback_reason=None,
        algorithm="optimal_dpor" if resolved_mode == ExplorerMode.FIELD_RW_DPOR else resolved_mode.value,
    )


def verify_real_prefix_determinism(
    backend: BackendAdapter,
    program: RealAgentProgram,
    schedule: list[tuple[str, int, str]],
    *,
    monitors: Sequence[Any] = (),
) -> bool:
    """Replay the same schedule twice from fresh base snapshots and check identical traces."""
    gw1, ev1, v1, _fp1, _c1 = _run_prefix_from_snapshot(
        backend, program, schedule, monitors=monitors
    )
    gw1.close()
    gw2, ev2, v2, _fp2, _c2 = _run_prefix_from_snapshot(
        backend, program, schedule, monitors=monitors
    )
    gw2.close()
    return ev1 == ev2 and v1 == v2
