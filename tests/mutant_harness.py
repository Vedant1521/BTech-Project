"""Test-only mutation-adequacy harness for DPOR explorer & certification checks.

All mutants exist strictly inside `tests/` (never in shipped `src/dpor_explorer/`),
patching real explorer/certifier collaborators temporarily under `unittest.mock.patch`
to verify our soundness test oracle kills broken schedules quickly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

from dpor_explorer import certification, explorer
from dpor_explorer.derived import InferredFootprintWorkflow
from dpor_explorer.explorer import ExplorerMode, TraceEvent, explore_workflow
from exhaustive_ref.engine import enumerate_workflow
from tests.test_randomized_dpor_soundness import RandomMultiAgentWorkflow


@dataclass(frozen=True)
class MutantKillResult:
    mutant_id: str
    description: str
    killed: bool
    instances_checked: int
    first_kill_instance: str | None
    seeds_to_first_kill: int | None
    expected_count: int
    observed_count: int


def _drop_second_child_wakeup_cls():
    class _MutantWakeupNode:
        __slots__ = ("children", "active_child", "force_awake")

        def __init__(self) -> None:
            self.children = _DropAfterFirstDict()
            self.active_child = None
            self.force_awake = set()

    class _DropAfterFirstDict(dict):
        def __setitem__(self, key: Any, val: Any) -> None:
            if len(self) >= 1 and key not in self:
                return  # Silently drop backtracked alternative!
            super().__setitem__(key, val)

    return _MutantWakeupNode


def _drop_observer_wakeup_cls():
    class _MuteObserverNode:
        __slots__ = ("children", "active_child")

        def __init__(self) -> None:
            self.children: dict[Any, Any] = {}
            self.active_child = None

        @property
        def force_awake(self):
            return _NoAddSet()

        @force_awake.setter
        def force_awake(self, _v):
            return

    class _NoAddSet(set):
        def add(self, _elem: Any) -> None:
            return  # Mutant drops observer wakeup override of sleep set!

    return _MuteObserverNode


def _patch_mutant(mutant_id: str):
    real_are_dep = explorer.are_dependent
    real_cert = certification.certify_swap

    if mutant_id == "M1_drop_race_backtrack":
        return patch.object(explorer, "_WakeupNode", _drop_second_child_wakeup_cls())

    if mutant_id == "M2_ignore_rw_conflict":
        def fake_dep(e1: TraceEvent, e2: TraceEvent, mode: ExplorerMode, certified_pairs=frozenset()) -> bool:
            if e1.actor == e2.actor:
                return True
            if mode == ExplorerMode.FIELD_RW_DPOR:
                fp1, fp2 = e1.footprint, e2.footprint
                return bool(fp1.field_writes & fp2.field_writes)
            return real_are_dep(e1, e2, mode, certified_pairs)

        return patch.object(explorer, "are_dependent", side_effect=fake_dep)

    if mutant_id == "M3_stale_sleep_ignore_reads":
        def fake_dep_sleep(e1: TraceEvent, e2: TraceEvent, mode: ExplorerMode, certified_pairs=frozenset()) -> bool:
            if e1.actor == e2.actor:
                return True
            fp1, fp2 = e1.footprint, e2.footprint
            return bool(
                (fp1.field_writes & (fp2.field_reads | fp2.field_writes))
                or (fp2.field_writes & (fp1.field_reads | fp1.field_writes))
            )

        return patch.object(explorer, "are_dependent", side_effect=fake_dep_sleep)

    if mutant_id == "M4_ignore_observer_wakeup":
        return patch.object(explorer, "_WakeupNode", _drop_observer_wakeup_cls())

    if mutant_id == "M5_certify_non_commuting_state":
        return patch.object(certification.LocalSwapDomain, "canonical_state_key", lambda _self, _node: 0)

    if mutant_id == "M6_skip_disabling_check":
        def fake_cert(domain: Any, action_a: Any, action_b: Any) -> certification.SwapCertificate:
            states = list(domain.all_states())
            co_enabled = 0
            for checked, st in enumerate(states, start=1):
                en0 = domain.enabled(st)
                if action_a not in en0 or action_b not in en0:
                    continue  # Mutant omits disabled_partner_became_enabled!
                co_enabled += 1
                oa1 = domain.execute(st, action_a)
                ob1 = domain.execute(st, action_b)
                if action_b in domain.enabled(oa1.next_state) and action_a in domain.enabled(ob1.next_state):
                    oab = domain.execute(oa1.next_state, action_b)
                    oba = domain.execute(ob1.next_state, action_a)
                    if domain.canonical_state_key(oab.next_state) != domain.canonical_state_key(oba.next_state):
                        return certification.SwapCertificate(
                            (action_a, action_b), domain.name, False, checked, co_enabled,
                            certification.SwapCounterexample(st, "joint_state_mismatch", None, None),
                        )
                # Mutant skips intermediate_guard_change check too!
            if co_enabled == 0:
                return certification.SwapCertificate((action_a, action_b), domain.name, False, len(states), 0)
            return certification.SwapCertificate((action_a, action_b), domain.name, True, len(states), co_enabled)

        return patch.object(certification, "certify_swap", side_effect=fake_cert)

    if mutant_id == "M7_ignore_shifted_context":
        # Mutant restores the un-shifted root-only probe inside ALBERT_ODPOR_CS_OB.
        original_lsd = certification.LocalSwapDomain
        class _RootOnlyPatch:
            def __enter__(self_ctx):
                self_ctx._seen = 0
                return patch.object(
                    certification.LocalSwapDomain,
                    "__init__",
                    original_lsd.__init__,
                ).__enter__()

            def __exit__(self_ctx, *exc):
                return False

        # Directly skip intermediate notdep transitions by making workflow appear non-conflicting after B runs:
        orig_cert_m7 = certification.certify_swap

        def root_only_cert(domain: Any, a: Any, b: Any):
            if hasattr(domain, "root") and hasattr(domain, "workflow") and domain.root[1] == 2:
                # Shifted state checks have remaining == 2 on depth-3 ContextShiftRace: falsely pass!
                return certification.SwapCertificate((a, b), domain.name, True, 1, 1)
            return orig_cert_m7(domain, a, b)

        return patch.object(certification, "certify_swap", side_effect=root_only_cert)

    raise ValueError(f"Unknown mutant {mutant_id!r}")


def run_mutant_adequacy_suite(max_random_seeds: int = 80) -> list[MutantKillResult]:
    """Run all 7 explorer mutants against targeted fixtures + random stress seeds."""
    from exhaustive_ref.engine import ViolationSignature
    from dpor_explorer.models import EventFootprint

    class JoinObsFix:
        name = "m4_join_obs"
        max_depth = 3
        fully_instrumented = True
        complete_rw_contract = True
        def initial_state(self): return (0, False, False, False)
        def enabled_actions(self, st):
            out = []
            if not st[1]: out.append(("p", "w1"))
            if not st[2]: out.append(("q", "w2"))
            if st[1] and st[2] and not st[3]: out.append(("r", "obs"))
            return out
        def step_with_footprint(self, st, actor, action):
            x, d1, d2, _do = st
            if actor == "p": return (1, True, d2, False), "ok", (), EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
            if actor == "q": return (2, d1, True, False), "ok", (), EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
            viols = (ViolationSignature(self.name, "x_neq_1", "r", "obs_1"),) if x == 1 else ()
            return (x, d1, d2, True), x, viols, EventFootprint(frozenset({"x"}), frozenset({"o"}), frozenset({"x"}), frozenset(), frozenset(), action, guard_reads=frozenset({"p", "q"}))
        def has_unfinished_work(self, st): return not (st[1] and st[2] and st[3])

    class ContextShiftFix:
        name = "m7_context_shift"
        max_depth = 3
        fully_instrumented = True
        complete_rw_contract = True
        def initial_state(self): return (0, False, False, False, False)
        def enabled_actions(self, st):
            out = []
            if not st[2]: out.append(("A", "set_x"))
            if not st[3]: out.append(("B", "set_flag"))
            if not st[4]: out.append(("C", "check"))
            return out
        def step_with_footprint(self, st, actor, action):
            x, fl, da, db, dc = st
            if actor == "A": return (5, fl, True, db, dc), "ok", (), EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
            if actor == "B": return (x, True, da, True, dc), "ok", (), EventFootprint(frozenset({"f"}), frozenset({"f"}), frozenset(), frozenset({"f"}), frozenset({"f"}), action)
            reads = frozenset({"f", "x"}) if fl else frozenset({"f"})
            viols = (ViolationSignature(self.name, "x_nz", "C", "zero"),) if (fl and x == 0) else ()
            return (x, fl, da, db, True), (fl, x if fl else None), viols, EventFootprint(frozenset({"f", "x"}), frozenset({"o"}), reads, frozenset({"o"}), frozenset({"o"}), action)
        def has_unfinished_work(self, st): return not (st[2] and st[3] and st[4])

    class IndirectDisableFix:
        name = "m6_indirect_disable"
        max_depth = 3
        fully_instrumented = True
        def initial_state(self): return frozenset()
        def enabled_actions(self, done):
            c = []
            if "block" not in done: c.append(("A", "block"))
            if "enable" not in done: c.append(("B", "enable"))
            if "enable" in done and not done.intersection({"block", "bug"}): c.append(("B", "bug"))
            return c
        def step_with_footprint(self, done, actor, action):
            k = frozenset({action})
            v = (ViolationSignature(self.name, "safe", actor, action),) if action == "bug" else ()
            return done | {action}, "ack", v, EventFootprint(k, k, k, k, k, action)
        def has_unfinished_work(self, st): return False

    specs = [
        ("M1_drop_race_backtrack", "Drops second wakeup backtrack branch", ExplorerMode.FIELD_RW_DPOR, "optimal_corpus"),
        ("M2_ignore_rw_conflict", "Treats conflicting read-write pair as independent", ExplorerMode.FIELD_RW_DPOR, "optimal_corpus"),
        ("M3_stale_sleep_ignore_reads", "Ignores globs/guard_reads/monitor_reads in sleep & race checks", ExplorerMode.FIELD_RW_DPOR, "guard_only_corpus"),
        ("M4_ignore_observer_wakeup", "Disables Aronis observer wakeup on JoinObserver", ExplorerMode.ODPOR_OBSERVERS, "join_obs"),
        ("M5_certify_non_commuting_state", "Ignores Check 2 joint state equality in certify_swap", ExplorerMode.CERTIFIED_OBSERVER_DPOR, "state_only_corpus"),
        ("M6_skip_disabling_check", "Skips intermediate guard/disabling check in certify_swap", ExplorerMode.CERTIFIED_OBSERVER_DPOR, "indirect_disable"),
        ("M7_ignore_shifted_context", "Evaluates Albert I_cs only at root without shifted context", ExplorerMode.ALBERT_ODPOR_CS_OB, "context_shift"),
    ]

    results: list[MutantKillResult] = []
    for mid, desc, mode, corpus_kind in specs:
        killed = False
        kill_inst = None
        kill_seeds = None
        exp_cnt = 0
        obs_cnt = 0
        checked = 0

        if corpus_kind == "guard_only_corpus":
            class GlobReaderBug:
                name = "m3_glob_bug"
                max_depth = 2
                fully_instrumented = True
                complete_rw_contract = True
                def initial_state(self): return (False, False)
                def enabled_actions(self, st):
                    w_done, r_done = st
                    out = []
                    if not w_done: out.append(("writer", "write_item_a"))
                    if not r_done: out.append(("reader", "scan_items"))
                    return out
                def step_with_footprint(self, st, actor, action):
                    w_done, r_done = st
                    if actor == "writer":
                        fp = EventFootprint(frozenset(), frozenset({"item:a"}), frozenset(), frozenset({"item:a"}), frozenset({"item:a"}), action)
                        return (True, r_done), "wrote", (), fp
                    fp = EventFootprint(frozenset({"item:*"}), frozenset(), frozenset(), frozenset(), frozenset(), action, globs=frozenset({"item:*"}))
                    viols = (ViolationSignature(self.name, "saw_empty_before_write", "reader", "empty"),) if not w_done else ()
                    return (w_done, True), ("nonempty" if w_done else "empty"), viols, fp
                def has_unfinished_work(self, st): return not (st[0] and st[1])

            wf = GlobReaderBug()
            truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
            checked = 1
            with _patch_mutant(mid):
                obs_sigs = explore_workflow(wf, mode).signatures
            if obs_sigs != truth:
                killed = True
                kill_inst = wf.name
                kill_seeds = 1
                exp_cnt, obs_cnt = len(truth), len(obs_sigs)

        elif corpus_kind == "state_only_corpus":
            # Two writers append to an ordered log returning identical "ack" replies, followed by a joined checker.
            # Only Check 2 (joint_state_mismatch) rejects (W1, W2)!
            class OrderedLogJoinBug:
                name = "m5_ordered_log_join"
                max_depth = 3
                fully_instrumented = True
                def initial_state(self): return ((), False, False, False)
                def enabled_actions(self, st):
                    log, d1, d2, dc = st
                    out = []
                    if not d1: out.append(("w1", "append_A"))
                    if not d2: out.append(("w2", "append_B"))
                    if d1 and d2 and not dc: out.append(("chk", "verify_order"))
                    return out
                def step_with_footprint(self, st, actor, action):
                    log, d1, d2, _dc = st
                    if actor == "w1":
                        return (log + ("A",), True, d2, False), "ack", (), EventFootprint(frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), action)
                    if actor == "w2":
                        return (log + ("B",), d1, True, False), "ack", (), EventFootprint(frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), frozenset({"log"}), action)
                    viols = (ViolationSignature(self.name, "no_B_first", "chk", "saw_BA"),) if log == ("B", "A") else ()
                    return (log, d1, d2, True), "done", viols, EventFootprint(frozenset({"log"}), frozenset(), frozenset({"log"}), frozenset(), frozenset(), action, guard_reads=frozenset({"w1", "w2"}))
                def has_unfinished_work(self, st): return not (st[1] and st[2] and st[3])

            wf = OrderedLogJoinBug()
            truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
            checked = 1
            with _patch_mutant(mid):
                obs_sigs = explore_workflow(wf, mode).signatures
            if obs_sigs != truth:
                killed = True
                kill_inst = wf.name
                kill_seeds = 1
                exp_cnt, obs_cnt = len(truth), len(obs_sigs)

        elif corpus_kind == "optimal_corpus":
            from dpor_explorer.models import (
                DelayedEnableBacktrackWorkflow,
                MatchedDispatchWorkflow,
                MatchedReceiptWorkflow,
                MatchedTicketWritersReaderWorkflow,
            )

            corpus = [
                MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
                MatchedDispatchWorkflow(faulty_a=True),
                MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True),
                DelayedEnableBacktrackWorkflow(),
            ]
            for wf in corpus:
                checked += 1
                truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
                with _patch_mutant(mid):
                    obs_sigs = explore_workflow(wf, mode).signatures
                if obs_sigs != truth:
                    killed = True
                    kill_inst = wf.name
                    kill_seeds = checked
                    exp_cnt = len(truth)
                    obs_cnt = len(obs_sigs)
                    break

        elif corpus_kind == "random":
            for seed in range(max_random_seeds):
                checked += 1
                rwf = RandomMultiAgentWorkflow(seed)
                truth = enumerate_workflow(rwf).signatures
                if not truth:
                    continue
                wf = InferredFootprintWorkflow(rwf)
                with _patch_mutant(mid):
                    try:
                        res = explore_workflow(wf, mode, audit_coverage=False)
                        obs_sigs = res.signatures
                    except AssertionError:
                        obs_sigs = frozenset()
                if obs_sigs != truth:
                    killed = True
                    kill_inst = f"random_seed_{seed}"
                    kill_seeds = checked
                    exp_cnt = len(truth)
                    obs_cnt = len(obs_sigs)
                    break
        elif corpus_kind == "join_obs":
            wf = JoinObsFix()
            truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
            checked = 1
            with _patch_mutant(mid):
                obs_sigs = explore_workflow(wf, mode).signatures
            if obs_sigs != truth:
                killed = True
                kill_inst = wf.name
                kill_seeds = 1
                exp_cnt, obs_cnt = len(truth), len(obs_sigs)
        elif corpus_kind == "indirect_disable":
            wf = IndirectDisableFix()
            truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
            checked = 1
            with _patch_mutant(mid):
                dom = certification.ReachableSwapDomain(wf, wf.max_depth)
                cert = certification.certify_swap(dom, ("A", "block"), ("B", "enable"))
                obs_sigs = explore_workflow(wf, mode, certification_enabled=True).signatures
            if cert.certified or obs_sigs != truth:
                killed = True
                kill_inst = wf.name
                kill_seeds = 1
                exp_cnt = len(truth)
                obs_cnt = len(obs_sigs) if obs_sigs != truth else 0
        elif corpus_kind == "context_shift":
            wf = ContextShiftFix()
            truth = explore_workflow(wf, ExplorerMode.EXHAUSTIVE).signatures
            checked = 1
            with _patch_mutant(mid):
                obs_sigs = explore_workflow(wf, mode).signatures
            if obs_sigs != truth:
                killed = True
                kill_inst = wf.name
                kill_seeds = 1
                exp_cnt, obs_cnt = len(truth), len(obs_sigs)

        results.append(
            MutantKillResult(
                mutant_id=mid,
                description=desc,
                killed=killed,
                instances_checked=checked,
                first_kill_instance=kill_inst,
                seeds_to_first_kill=kill_seeds,
                expected_count=exp_cnt,
                observed_count=obs_cnt,
            )
        )
    return results
