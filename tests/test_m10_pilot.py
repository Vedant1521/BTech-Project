"""Tests for M10 paired response pilot and dataset-release schedule reuse."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.pilot_m10 import (
    DatasetReleaseWorkflow,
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
        self.assertEqual(traces[0].next_action, "finish")
        self.assertEqual(traces[1].next_action, "finish")

        # Rich arm: count=2 requests review in D->C, count=3 finishes in C->D.
        self.assertEqual(traces[2].receipt["eligible_count"], 2)
        self.assertEqual(traces[2].next_action, "request_review")
        self.assertEqual(traces[3].receipt["eligible_count"], 3)
        self.assertEqual(traces[3].next_action, "finish")

        controls = {c.name: c for c in cloud["controls"]}
        self.assertEqual(controls["unchanged_byte_identical_reply"].disagreement_d, 0)
        self.assertEqual(controls["length_matched_irrelevant_metadata"].disagreement_d, 0)
        self.assertEqual(controls["field_sensitive_policy_rich"].disagreement_d, 1)
        self.assertEqual(
            controls["fixed_calls_dc_plan_on_cd"].status, "infeasible_continuation"
        )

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
