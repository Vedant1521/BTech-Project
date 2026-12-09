"""Tests for M10 paired response pilot and dataset-release schedule reuse."""
from __future__ import annotations

import json
import random
import sys
from collections import Counter, deque
from unittest.mock import patch
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from checkpoint_replay import PilotRuntime, RunStatus
from checkpoint_replay.snapshot import canonical_request_bytes
from exhaustive_ref.engine import enumerate_workflow
from dpor_explorer.models import MatchedReceiptWorkflow
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.pilot_m10 import (
    DatasetReleaseWorkflow,
    _measure_cell,
    _PairedRuntime,
    replay_actor_recipe_on_dataset_release,
    run_m10_cloud_paired_pilot,
    run_m10_schedule_reuse_pilot,
)


class M10PairedPilotTests(unittest.TestCase):
    def test_cloud_four_cell_probe_and_controls(self) -> None:
        cloud = run_m10_cloud_paired_pilot()
        traces = cloud["probe_traces"]
        self.assertEqual(len(traces), 4)

        # All four cells end in exact same eligibility set {S1, S2, S4} with 0 bugs.
        for row in traces:
            self.assertEqual(row.eligible_after, ("S1", "S2", "S4"))
            self.assertEqual(row.violations, ())

        # Minimal arm: same next action in both orders.
        self.assertEqual(traces[0].next_action, "read_capacity")
        self.assertEqual(traces[1].next_action, "read_capacity")

        # Rich arm: count=2 requests review in D->C, count=3 finishes in C->D.
        self.assertEqual(traces[2].receipt["eligible_count"], 2)
        self.assertEqual(traces[2].next_action, "request_review")
        self.assertEqual(traces[3].receipt["eligible_count"], 3)
        self.assertEqual(traces[3].next_action, "finish")

        controls = {c.name: c for c in cloud["controls"]}
        self.assertEqual(controls["unchanged_byte_identical_reply"].disagreement_d, 0)
        self.assertEqual(controls["length_matched_irrelevant_metadata"].disagreement_d, 0)
        self.assertEqual(controls["field_sensitive_policy_rich"].disagreement_d, 1)
        fixed = controls["fixed_calls_dc_plan_on_cd"]
        self.assertEqual(fixed.status, "infeasible_continuation")
        self.assertIsNone(fixed.disagreement_d)
        self.assertEqual(fixed.order_ab_action, "request_review")
        self.assertEqual(fixed.order_ba_action, "inapplicable at request_review")

    def test_dataset_release_schedule_reuse_gap_and_controls(self) -> None:
        reuse = run_m10_schedule_reuse_pilot()
        self.assertEqual(reuse["B0_count"], 0)
        self.assertEqual(reuse["B1_count"], 1)

        # Fresh sound DPOR on new version explores both orders and catches the bug.
        self.assertEqual(reuse["fresh_dpor_schedules"], 2)
        self.assertEqual(reuse["fresh_dpor_sigs"], reuse["B1"])

        # Keeping E->V representative misses B1; keeping V->E recovers B1.
        self.assertTrue(reuse["reuse_keep_E_first"]["applicable"])
        self.assertEqual(reuse["reuse_keep_E_first"]["recovered"], 0)
        self.assertEqual(reuse["reuse_keep_E_first"]["missed"], 1)

        self.assertTrue(reuse["reuse_keep_V_first"]["applicable"])
        self.assertEqual(reuse["reuse_keep_V_first"]["recovered"], 1)
        self.assertEqual(reuse["reuse_keep_V_first"]["missed"], 0)

        # Controls: no_edit and atomic_guard are safe; ungated edit fails in old too.
        self.assertEqual(reuse["controls"]["no_edit_sigs"], 0)
        self.assertEqual(reuse["controls"]["atomic_guard_sigs"], 0)
        self.assertEqual(reuse["controls"]["ungated_old_sigs"], 1)

    def test_padding_traverses_actual_runtime_request_and_policy(self):
        runs = [run_m10_cloud_paired_pilot(metadata_value=n) for n in (0, 7)]
        for i in range(2):
            zero, seven = (r["metadata_traces"][i] for r in runs)
            rich = runs[0]["probe_traces"][2 + i]
            self.assertNotEqual(zero.request_bytes, seven.request_bytes)
            self.assertEqual(len(zero.request_bytes), len(rich.request_bytes))
            self.assertEqual(len(canonical_request_bytes(zero.receipt)), len(canonical_request_bytes(rich.receipt)))
            for value, cell in ((0, zero), (7, seven)):
                raw = json.loads(cell.request_bytes)
                self.assertEqual(raw["memory"]["last_receipt"]["metadata_value"], value)
                self.assertEqual(raw["delivered"][-1], cell.receipt)
                self.assertEqual(cell.executed_actions[-1], "read_capacity")
        for run in runs:
            a, b = run["metadata_traces"]
            self.assertEqual(a.request_bytes, b.request_bytes)
            self.assertEqual(a.next_action, b.next_action)
        # A counterfactual policy really sees the field; the measured action must change.
        with patch("dpor_explorer.pilot_m10.maintenance_action",
                   side_effect=lambda receipt, count, sent: "request_review" if receipt.get("metadata_value") == 7 else "finish"):
            cell = _measure_cell("padding", (("maintenance", "D_withdraw_S3"), ("capacity", "C_ready_S4")),
                                 {"metadata_value": 7})
        self.assertEqual(cell.executed_actions[-1], "request_review")

    def test_padding_uses_actual_serialized_width_and_enumeration_is_pure(self):
        run = run_m10_cloud_paired_pilot(metadata_value=107)
        for rich, pad in zip(run["probe_traces"][2:], run["metadata_traces"]):
            self.assertEqual(len(pad.request_bytes), len(rich.request_bytes))
            self.assertIn(107, pad.receipt.values())
        rt = _PairedRuntime(rich_receipt=True)
        rt.run_schedule([("capacity", "C_ready_S4"), ("maintenance", "D_withdraw_S3")])
        with patch.object(rt, "choice_from_request", side_effect=AssertionError("policy called")):
            self.assertEqual(len(rt.enabled_actions()), 3)
            rt.snapshot()

    def test_metadata_hook_survives_a_pre_drain_restore(self):
        meta = {"opaque": {"value": 7}}
        rt = PilotRuntime(receipt_metadata=meta)
        snap = rt.snapshot()
        meta["opaque"]["value"] = 4
        restarted = PilotRuntime.restore(snap)
        for runtime in (rt, restarted):
            receipt = json.loads(runtime.step("maintenance", "D_withdraw_S3"))
            self.assertEqual(receipt["opaque"]["value"], 7)
        self.assertEqual(rt.snapshot(), restarted.snapshot())
        with self.assertRaises(ValueError):
            PilotRuntime(receipt_metadata={"eligible_count": 1})

    def test_paired_runtime_restores_producer_settings_without_changing_visible_schema(self):
        order = [("capacity", "C_ready_S4"), ("maintenance", "D_withdraw_S3")]
        for rich in (False, True):
            rt = _PairedRuntime(rich_receipt=rich, receipt_metadata={"metadata_value": 7})
            saved = rt.snapshot()
            restored = _PairedRuntime.restore(saved)
            for runtime in (rt, restored):
                fork = runtime.run_schedule(order)
                self.assertEqual(fork.status, RunStatus.PREFIX)
                receipt = fork.final_snapshot.agents.private_memory["maintenance"]["last_receipt"]
                self.assertEqual(fork.final_snapshot.agents.delivered_history["maintenance"], (receipt,))
                self.assertEqual(runtime.snapshot().inputs.schema_version, saved.inputs.schema_version)
                self.assertEqual("eligible_count" in runtime.snapshot().agents.private_memory["maintenance"]["last_receipt"], rich)
            self.assertEqual(rt.snapshot(), restored.snapshot())

    def test_early_late_and_guard_measure_per_schedule_completion(self):
        report = run_m10_cloud_paired_pilot()
        r = report["extension_records"]
        self.assertEqual([sum(bool(s.violations) for s in r[key]) for key in
                          ("minimal_early", "minimal_late", "rich_early", "rich_late")], [2, 2, 1, 2])
        self.assertEqual({v for s in r["rich_early"] for v in s.violations},
                         {v for s in r["minimal_early"] for v in s.violations})
        recovered = [s for s in r["rich_late"] if "G_deliver_review" in s.action_labels]
        self.assertEqual(len(recovered), 1)
        run = recovered[0]
        for before, after in zip(("P_publish_route", "G_deliver_review", "R_refresh_eligible"),
                                 ("G_deliver_review", "R_refresh_eligible", "P_retry_publish")):
            self.assertLess(run.action_labels.index(before), run.action_labels.index(after))
        self.assertTrue(run.violations)
        self.assertTrue(run.final_state_summary["fresh_completion"])
        for key, runs in r.items():
            if key.endswith("_guard"):
                self.assertTrue(all(s.final_state_summary["fresh_completion"] and not s.violations for s in runs))
        for gateway, expected in (("reject_all", False), ("atomic_guard", True)):
            wf = MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True, clean=True, gateway=gateway)
            run, = enumerate_workflow(wf).schedules
            self.assertEqual(run.final_state_summary["fresh_completion"], expected)
            self.assertEqual([v.invariant for v in run.violations], [] if expected else ["fresh_completion_required"])

    def test_open_cloud_policy_fallback_bounds_and_shared_retry(self):
        wf = MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True,
                                    gateway="atomic_guard", paired=False, admission=True)
        state = wf.initial_state()
        for actor, action in (("traffic", "R_read_eligible"), ("maintenance", "D_withdraw_S3"),
                              ("maintenance", "read_capacity"), ("maintenance", "request_review"),
                              ("traffic", "P_publish_route"), ("gateway", "G_deliver_review"),
                              ("traffic", "R_refresh_eligible"), ("capacity", "C_ready_S4"),
                              ("traffic", "P_retry_publish")):
            state, _, _ = wf.step(state, actor, action)
        self.assertEqual((state.original, state.retry), ("mismatch", "mismatch"))
        self.assertNotIn(("traffic", "R_refresh_eligible"), wf.enabled_actions(state))
        actors = ("maintenance", "capacity", "traffic", "gateway")
        queue = deque([(wf.initial_state(), (0, 0, 0, 0))])
        seen = set()
        while queue:
            state, counts = queue.popleft()
            if (state, counts) in seen:
                continue
            seen.add((state, counts))
            self.assertTrue(all(n <= limit for n, limit in zip(counts, (4, 2, 5, 2))))
            self.assertLessEqual(sum(counts), wf.max_depth)
            choices = wf.enabled_actions(state)
            if not choices:
                self.assertFalse(wf.has_unfinished_work(state))
            for actor, action in choices:
                nxt, _, _ = wf.step(state, actor, action)
                new_counts = list(counts)
                new_counts[actors.index(actor)] += 1
                queue.append((nxt, tuple(new_counts)))

    def test_reuse_strict_prefix_uniform_population_and_null_case(self):
        seeds = tuple(range(64))
        result = run_m10_schedule_reuse_pilot(seeds=seeds)
        self.assertEqual(result["random_population"], 2)
        self.assertEqual(result["population_misses"], 1)
        self.assertEqual(result["reused_inapplicable"], 0)
        self.assertEqual(result["controls"]["guarded_no_edit_valid_publications"], 1)
        self.assertEqual(tuple(d["seed"] for d in result["random_draws"]), seeds)
        self.assertTrue(all(d["applicable"] and d["replay_ns"] >= 0 for d in result["random_draws"]))
        draws = [random.Random(seed).choice(("editor", "release")) for seed in seeds]
        self.assertEqual(result["random_misses"], Counter(draws)["editor"])
        self.assertEqual(result["random_size1_miss_rate"], Counter(draws)["editor"] / len(seeds))
        self.assertEqual(result["B1_minus_B0"], result["reuse_keep_E_first"]["B1_minus_T01"])
        self.assertFalse(replay_actor_recipe_on_dataset_release(("editor", "editor"), rich_receipt=True)[1])
        self.assertFalse(replay_actor_recipe_on_dataset_release(("release",), rich_receipt=True)[1])
        null = run_m10_schedule_reuse_pilot(seeds=(9, 10), initial_revision="snapshot", edited_revision="snapshot")
        self.assertEqual((null["B1_count"], null["random_misses"]), (0, 0))
        self.assertEqual(null["controls"]["no_edit_valid_publications"], 1)
        self.assertIsNone(null["reuse_keep_E_first"]["coverage"])

    def test_dataset_release_dpor_splits_only_when_head_field_added(self) -> None:
        old_wf = DatasetReleaseWorkflow(rich_receipt=False)
        new_wf = DatasetReleaseWorkflow(rich_receipt=True)

        old_dpor = explore_workflow(old_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
        new_dpor = explore_workflow(new_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

        # Old V doesn't read head -> V and E commute (1 schedule)!
        # New V reads head -> V and E conflict (2 schedules)!
        self.assertEqual(old_dpor.schedules_explored, 1)
        self.assertEqual(new_dpor.schedules_explored, 2)
        self.assertEqual(len(old_dpor.signatures), 0)
        self.assertEqual(len(new_dpor.signatures), 1)


if __name__ == "__main__":
    unittest.main()
