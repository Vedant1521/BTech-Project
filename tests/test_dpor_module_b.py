"""Module B tests: Optimal-DPOR, Albert ODPOR_cs+ob, shared-state M15 cache & Nidhugg C."""
from __future__ import annotations

import sys
import tempfile
import unittest
from dataclasses import fields, replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from check_writer_scaling import SetWriters, bit_writers
from dpor_explorer.derived import InferredFootprintWorkflow
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import MatchedH1IndependentBatchWorkflow, MatchedH1SharedAdvisorySetWorkflow
from dpor_explorer.models import (
    DelayedEnableBacktrackWorkflow,
    EventFootprint,
    MatchedDispatchWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
)
from dpor_explorer.nidhugg_export import TranslationBoundaryError, export_to_nidhugg_c
from dpor_explorer.schema_cache import (
    PairCache,
    certify_operation_templates_cached,
    certify_workflow_all_pairs_cached,
    workflow_schema_key,
    workflow_template_bundle_key,
)
from exhaustive_ref.engine import ViolationSignature, enumerate_workflow
from tests.test_randomized_dpor_soundness import RandomMultiAgentWorkflow


class DporModuleBTests(unittest.TestCase):
    def test_albert_odpor_cs_ob_matches_exhaustive_and_uses_runtime_probes(self) -> None:
        cases = [
            MatchedRoutingWorkflow("unchecked"),
            MatchedRoutingWorkflow("atomic_guard"),
            MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True),
            MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True),
            MatchedDispatchWorkflow(faulty_a=True),
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
            DelayedEnableBacktrackWorkflow(),
            MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True),
        ]
        for wf in cases:
            exh = enumerate_workflow(wf) if hasattr(wf, "step") else explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
            alb = explore_workflow(wf, ExplorerMode.ALBERT_ODPOR_CS_OB)
            self.assertEqual(alb.signatures, exh.signatures, msg=wf.name)
            self.assertEqual(alb.algorithm, "albert_odpor_cs_ob")

        # Shared advisory with reader: Albert ODPOR_cs+ob matches reduction via runtime probes.
        adv = MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True)
        alb_adv = explore_workflow(adv, ExplorerMode.ALBERT_ODPOR_CS_OB)
        self.assertEqual(alb_adv.schedules_explored, 8)
        self.assertGreater(alb_adv.probe_tool_calls, 0)

        for seed in range(25):
            rwf = RandomMultiAgentWorkflow(seed)
            truth = enumerate_workflow(rwf).signatures
            alb_r = explore_workflow(InferredFootprintWorkflow(rwf), ExplorerMode.ALBERT_ODPOR_CS_OB)
            self.assertEqual(alb_r.signatures, truth, msg=f"seed={seed}")

    def test_optimal_dpor_avoids_exponential_sleep_subset_explosion(self) -> None:
        res = explore_workflow(SetWriters(12), ExplorerMode.CERTIFIED_OBSERVER_DPOR)
        self.assertEqual(res.schedules_explored, 1)
        self.assertEqual(res.unique_states_visited, 13)
        self.assertEqual(res.backtracks, 0)
        self.assertLessEqual(res.swap_probes, 66)

        batch = explore_workflow(MatchedH1IndependentBatchWorkflow(num_shards=4, steps_per_shard=2, faulty_shard0=True), ExplorerMode.FIELD_RW_DPOR)
        self.assertEqual(batch.schedules_explored, 1)
        self.assertEqual(len(batch.signatures), 1)

    def test_shared_state_m15_cache_invalidation_and_zero_probe_warm_reuse(self) -> None:
        wf = MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True)
        key = workflow_schema_key(wf)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "shared_certs.db"
            cache = PairCache(db)
            cold = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR, schema_cache=cache)
            self.assertEqual((cold.schema_checks, cold.schema_cache_hits), (1, 0))
            self.assertEqual(cold.probe_tool_calls, 0)
            self.assertEqual(cold.schedules_explored, 8)

            warm_cache = PairCache(db)
            warm = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR, schema_cache=warm_cache)
            self.assertEqual((warm.schema_checks, warm.schema_cache_hits), (0, 1))
            self.assertEqual(warm.probe_tool_calls, 0)
            self.assertEqual(warm.signatures, cold.signatures)

            # Mutating every single field of SchemaKey produces a cache miss on lookup_pairs.
            for field in fields(key):
                data = bytearray(getattr(key, field.name))
                data[0] ^= 1
                changed = replace(key, **{field.name: bytes(data)})
                self.assertIsNone(warm_cache.lookup_pairs(changed.digest()), field.name)

            # Different workflow config (noreader) also misses cleanly.
            other = MatchedH1SharedAdvisorySetWorkflow(num_writers=3, include_reader=False, bug_on_partial_read=False)
            pairs2, _c2, _ms2, checks2, hits2 = certify_workflow_all_pairs_cached(other, warm_cache)
            self.assertEqual((checks2, hits2), (1, 0))
            self.assertEqual(len(pairs2), 6)  # 3 ordered writer pairs (6 directed tuples)

    def test_nidhugg_c_export_fragment_and_boundary(self) -> None:
        for wf in (
            MatchedRoutingWorkflow("unchecked"),
            MatchedRoutingWorkflow("atomic_guard"),
            MatchedDispatchWorkflow(faulty_a=True),
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
            bit_writers(3),
        ):
            tr = export_to_nidhugg_c(wf)
            self.assertIn("pthread_create", tr.c_source)
            self.assertIn("pthread_mutex_lock", tr.c_source)
            self.assertGreaterEqual(tr.thread_count, 2)

        with self.assertRaises(TranslationBoundaryError):
            export_to_nidhugg_c(MatchedH1SharedAdvisorySetWorkflow())

    def test_aronis_observers_and_albert_context_sensitive_worked_examples(self) -> None:
        # 1. Aronis et al. (TACAS 2018) Ex 1: Unobserved concurrent overwrites collapse to 1 schedule.
        class ConcurrentOverwrites:
            name = "aronis_unobserved_writes"
            max_depth = 2
            fully_instrumented = True
            complete_rw_contract = True

            def initial_state(self):
                return (0, False, False)

            def enabled_actions(self, st):
                out = []
                if not st[1]:
                    out.append(("p", "write_x_1"))
                if not st[2]:
                    out.append(("q", "write_x_2"))
                return out

            def step_with_footprint(self, st, actor, action):
                x, d1, d2 = st
                if actor == "p":
                    fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                    return (1, True, d2), "ok", (), fp
                fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                return (2, d1, True), "ok", (), fp

            def has_unfinished_work(self, st):
                return not (st[1] and st[2])

        ov = ConcurrentOverwrites()
        self.assertEqual(explore_workflow(ov, ExplorerMode.FIELD_RW_DPOR).schedules_explored, 2)
        self.assertEqual(explore_workflow(ov, ExplorerMode.ODPOR_OBSERVERS).schedules_explored, 1)
        self.assertEqual(explore_workflow(ov, ExplorerMode.ALBERT_ODPOR_CS_OB).schedules_explored, 1)

        # 2. Aronis et al. (TACAS 2018) Ex 2: Join observer reading `x` wakes up write-write race and catches bug.
        class JoinObserverRace:
            name = "aronis_join_observer_bug"
            max_depth = 3
            fully_instrumented = True
            complete_rw_contract = True

            def initial_state(self):
                return (0, False, False, False)

            def enabled_actions(self, st):
                _x, d1, d2, do = st
                out = []
                if not d1:
                    out.append(("p", "write_1"))
                if not d2:
                    out.append(("q", "write_2"))
                if d1 and d2 and not do:
                    out.append(("r", "observe_x"))
                return out

            def step_with_footprint(self, st, actor, action):
                x, d1, d2, _do = st
                if actor == "p":
                    fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                    return (1, True, d2, False), "ok", (), fp
                if actor == "q":
                    fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                    return (2, d1, True, False), "ok", (), fp
                guard = frozenset({"p_done", "q_done"})
                fp = EventFootprint(
                    frozenset({"x"}), frozenset({"obs"}), frozenset({"x"}), frozenset(), frozenset(), action, guard_reads=guard
                )
                viols = (ViolationSignature(self.name, "x_neq_1", "r", "observed_1"),) if x == 1 else ()
                return (x, d1, d2, True), x, viols, fp

            def has_unfinished_work(self, st):
                return not (st[1] and st[2] and st[3])

        jo = JoinObserverRace()
        exh_jo = explore_workflow(jo, ExplorerMode.EXHAUSTIVE)
        self.assertEqual((exh_jo.schedules_explored, len(exh_jo.signatures)), (2, 1))
        for m in (
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ):
            r = explore_workflow(jo, m)
            self.assertEqual(r.signatures, exh_jo.signatures, msg=m.value)
            self.assertEqual(r.schedules_explored, 2, msg=m.value)

        # 3. Albert et al. (ISSTA 2019 / JSS 2023): same-value conditional write pruned by CS even with observer!
        class ContextSensitiveSameValueWrite:
            name = "albert_cs_same_value"
            max_depth = 3
            fully_instrumented = True
            complete_rw_contract = True

            def initial_state(self):
                return (0, 0, False, False, False)

            def enabled_actions(self, st):
                _x, _y, d1, d2, do = st
                out = []
                if not d1:
                    out.append(("p", "set_x_1"))
                if not d2:
                    out.append(("q", "cond_set_x_1"))
                if d1 and d2 and not do:
                    out.append(("r", "read_x"))
                return out

            def step_with_footprint(self, st, actor, action):
                x, y, d1, d2, _do = st
                if actor == "p":
                    fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                    return (1, y, True, d2, False), "ok", (), fp
                if actor == "q":
                    nx = 1 if y == 0 else x
                    fp = EventFootprint(frozenset({"y", "x"}), frozenset({"x"}), frozenset({"y"}), frozenset({"x"}), frozenset({"x"}), action)
                    return (nx, y, d1, True, False), "ok", (), fp
                fp = EventFootprint(frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset(), frozenset(), action)
                return (x, y, d1, d2, True), x, (), fp

            def has_unfinished_work(self, st):
                return not (st[2] and st[3] and st[4])

        cs = ContextSensitiveSameValueWrite()
        self.assertEqual(explore_workflow(cs, ExplorerMode.FIELD_RW_DPOR).schedules_explored, 2)
        self.assertEqual(explore_workflow(cs, ExplorerMode.ODPOR_OBSERVERS).schedules_explored, 2)
        self.assertEqual(explore_workflow(cs, ExplorerMode.ALBERT_ODPOR_CS_OB).schedules_explored, 1)

    def test_albert_three_step_context_shift_counterexample_is_sound(self) -> None:
        class ContextShiftRace:
            name = "albert_three_step_context_shift"
            max_depth = 3
            fully_instrumented = True
            complete_rw_contract = True

            def initial_state(self):
                return (0, False, False, False, False)  # (x, flag, a_done, b_done, c_done)

            def enabled_actions(self, st):
                _x, _fl, da, db, dc = st
                out = []
                if not da:
                    out.append(("A", "set_x_5"))
                if not db:
                    out.append(("B", "set_flag"))
                if not dc:
                    out.append(("C", "check_x_if_flag"))
                return out

            def step_with_footprint(self, st, actor, action):
                x, fl, da, db, dc = st
                if actor == "A":
                    fp = EventFootprint(frozenset({"x"}), frozenset({"x"}), frozenset(), frozenset({"x"}), frozenset({"x"}), action)
                    return (5, fl, True, db, dc), "ok", (), fp
                if actor == "B":
                    fp = EventFootprint(frozenset({"flag"}), frozenset({"flag"}), frozenset(), frozenset({"flag"}), frozenset({"flag"}), action)
                    return (x, True, da, True, dc), "ok", (), fp
                reads = frozenset({"flag", "x"}) if fl else frozenset({"flag"})
                viols = (
                    (ViolationSignature(self.name, "x_nonzero_when_flag", "C", "saw_zero"),)
                    if (fl and x == 0)
                    else ()
                )
                fp = EventFootprint(frozenset({"flag", "x"}), frozenset({"obs"}), reads, frozenset({"obs"}), frozenset({"obs"}), action)
                return (x, fl, da, db, True), (fl, x if fl else None), viols, fp

            def has_unfinished_work(self, st):
                return not (st[2] and st[3] and st[4])

        wf = ContextShiftRace()
        exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        self.assertEqual(len(exh.signatures), 1)
        for m in (
            ExplorerMode.PERSISTENT_DPOR,
            ExplorerMode.SOURCE_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.ODPOR_OBSERVERS,
            ExplorerMode.ALBERT_ODPOR_CS_OB,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ):
            res = explore_workflow(wf, m)
            self.assertEqual(res.signatures, exh.signatures, msg=m.value)

    def test_operation_template_micro_domains_eliminate_exponential_bfs_at_n12(self) -> None:
        wf12 = MatchedH1SharedAdvisorySetWorkflow(num_writers=12, include_reader=True, bug_on_partial_read=True, max_depth=13)
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / "tpl_certs.db"
            cache = PairCache(db)
            pairs, certs, ms, checks, hits, micro_states = certify_operation_templates_cached(wf12, cache)
            self.assertEqual((checks, hits), (1, 0))
            self.assertLessEqual(micro_states, 64)  # O(1) micro-domains, never 2^13 = 8,192 BFS!
            self.assertEqual(len(pairs), 132)  # 12 * 11 directed pairs of commuting writers
            self.assertTrue(certs[0].certified)

            # Warm cache hit across N=12 run uses 0 micro-states and 0 runtime probes!
            res = explore_workflow(wf12, ExplorerMode.CERTIFIED_OBSERVER_DPOR, schema_cache=cache)
            self.assertEqual((res.schema_checks, res.schema_cache_hits, res.probe_tool_calls), (0, 1, 0))
            # 12 commuting writers observed by R -> exact minimum 2^12 = 4,096 (vs 13! exhaustive)!
            self.assertEqual(res.schedules_explored, 4096)
            self.assertEqual(len(res.signatures), 1)

            # Without reader: 12 commuting writers collapse all 12! permutations down to 1 schedule!
            wf12_nr = MatchedH1SharedAdvisorySetWorkflow(num_writers=12, include_reader=False, bug_on_partial_read=False, max_depth=12)
            res_nr = explore_workflow(wf12_nr, ExplorerMode.CERTIFIED_OBSERVER_DPOR, schema_cache=cache)
            self.assertEqual((res_nr.schema_checks, res_nr.schema_cache_hits, res_nr.probe_tool_calls), (1, 0, 0))
            self.assertEqual(res_nr.schedules_explored, 1)

            # Every single component of the 7-part template SchemaKey invalidates cleanly.
            tkey = workflow_template_bundle_key(wf12, wf12.declared_operation_signatures())
            for f in fields(tkey):
                data = bytearray(getattr(tkey, f.name))
                data[0] ^= 1
                self.assertIsNone(cache.lookup_pairs(replace(tkey, **{f.name: bytes(data)}).digest()), f.name)


if __name__ == "__main__":
    unittest.main()
