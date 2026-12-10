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
    MatchedDispatchWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
)
from dpor_explorer.nidhugg_export import TranslationBoundaryError, export_to_nidhugg_c
from dpor_explorer.schema_cache import PairCache, certify_workflow_all_pairs_cached, workflow_schema_key
from exhaustive_ref.engine import enumerate_workflow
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


if __name__ == "__main__":
    unittest.main()
