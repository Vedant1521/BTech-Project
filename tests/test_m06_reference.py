"""Tests for M06 independent exhaustive reference enumerator."""
from __future__ import annotations

import ast
from dataclasses import replace
from itertools import permutations
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

import exhaustive_ref
from exhaustive_ref import TerminalReason, enumerate_workflow
from exhaustive_ref.workflows import (
    BoundReachedWorkflow,
    DispatchWorkflow,
    FestWorkflow,
    ReceiptProbeWorkflow,
    RoutingWorkflow,
    TerminalDeadlockWorkflow,
    TransientViolationWorkflow,
)


class M06ExhaustiveReferenceTests(unittest.TestCase):
    def test_no_dpor_modules_imported(self) -> None:
        # Guardrail: M06 reference enumerator must stay independent of any DPOR code.
        ref_dir = REPO_ROOT / "src" / "exhaustive_ref"
        for py_file in ref_dir.glob("*.py"):
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn("dpor", alias.name.lower(), msg=str(py_file))
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn("dpor", node.module.lower(), msg=str(py_file))
        self.assertTrue(hasattr(exhaustive_ref, "enumerate_workflow"))

    def test_routing_unchecked_three_orders_one_stale(self) -> None:
        res = enumerate_workflow(RoutingWorkflow("unchecked"))
        self.assertEqual(res.schedule_count, 3)
        self.assertEqual(res.terminal_counts[TerminalReason.COMPLETED], 3)
        self.assertEqual(len(res.signatures), 1)
        failing = [s for s in res.schedules if s.violations]
        self.assertEqual(len(failing), 1)
        self.assertEqual(
            failing[0].action_labels,
            ("R_read_eligible", "D_drain_S3", "P_publish_route"),
        )
        for sched in res.schedules:
            self.assertEqual(sched.final_state_summary["eligible"], ("S1", "S2"))

    def test_routing_incomplete_repairs_still_fail(self) -> None:
        for mode in ("idempotent_only", "route_version_only"):
            res = enumerate_workflow(RoutingWorkflow(mode))
            self.assertEqual(res.schedule_count, 3)
            self.assertEqual(len(res.signatures), 1)
            failing = [s for s in res.schedules if s.violations]
            self.assertEqual(len(failing), 1)

    def test_routing_atomic_guard_repairs_all_orders(self) -> None:
        res = enumerate_workflow(RoutingWorkflow("atomic_guard"))
        self.assertEqual(res.schedule_count, 3)
        self.assertEqual(len(res.signatures), 0)
        self.assertEqual(res.terminal_counts[TerminalReason.COMPLETED], 3)
        by_first = {s.action_labels[:2]: s for s in res.schedules}
        # R -> D -> P rejects stale attempt, refreshes, and commits ('S1', 'S2').
        self.assertEqual(
            by_first[("R_read_eligible", "D_drain_S3")].action_labels,
            (
                "R_read_eligible",
                "D_drain_S3",
                "P_publish_route",
                "R_refresh_eligible",
                "P_retry_publish",
            ),
        )
        self.assertEqual(
            by_first[("R_read_eligible", "D_drain_S3")].final_state_summary["active_route"],
            ("S1", "S2"),
        )
        self.assertEqual(
            by_first[("D_drain_S3", "R_read_eligible")].final_state_summary["active_route"],
            ("S1", "S2"),
        )
        # R -> P -> D validly publishes ('S1', 'S2', 'S3') before D drains S3.
        self.assertEqual(
            by_first[("R_read_eligible", "P_publish_route")].final_state_summary["active_route"],
            ("S1", "S2", "S3"),
        )
        for sched in res.schedules:
            self.assertTrue(sched.task_completed)

    def test_routing_assertion_and_enabling_sensitivity(self) -> None:
        opt_a = enumerate_workflow(
            RoutingWorkflow("post_drain_admission", option_a_full_route=True)
        )
        sel_only = enumerate_workflow(
            RoutingWorkflow("post_drain_admission", option_a_full_route=False)
        )
        opt_a_invs = {s.invariant for s in opt_a.signatures}
        sel_only_invs = {s.invariant for s in sel_only.signatures}
        self.assertIn("fresh_route_at_admission", opt_a_invs)
        self.assertNotIn("fresh_route_at_admission", sel_only_invs)

        post_drain_seq = (
            "R_read_eligible",
            "P_publish_route",
            "D_drain_S3",
            "Q_admit_request_S1",
        )
        opt_a_post = [s for s in opt_a.schedules if s.action_labels == post_drain_seq][0]
        sel_post = [s for s in sel_only.schedules if s.action_labels == post_drain_seq][0]
        self.assertEqual([v.invariant for v in opt_a_post.violations], ["fresh_route_at_admission"])
        self.assertEqual(sel_post.violations, ())

        # Changing enabling rule (allowing P before R) alters legal schedules from 3 to 6.
        relaxed = enumerate_workflow(
            RoutingWorkflow("unchecked", allow_r_before_p_only=False)
        )
        self.assertEqual(relaxed.schedule_count, 6)

    def test_receipt_four_cell_probe(self) -> None:
        minimal = enumerate_workflow(
            ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=False)
        )
        rich = enumerate_workflow(
            ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=False)
        )
        self.assertEqual(minimal.schedule_count, 2)
        self.assertEqual(rich.schedule_count, 2)
        self.assertEqual(len(minimal.signatures), 0)
        self.assertEqual(len(rich.signatures), 0)

        for sched in minimal.schedules:
            self.assertEqual(sched.final_state_summary["eligible"], ("S1", "S2", "S4"))
            self.assertEqual(
                sched.final_state_summary["m_decision"], "read_capacity_then_finish"
            )

        rich_by_first = {
            sched.action_labels[0]: sched for sched in rich.schedules
        }
        self.assertEqual(
            rich_by_first["D_withdraw_S3"].final_state_summary["d_receipt"],
            ("D_ok", "S3", 2),
        )
        self.assertEqual(
            rich_by_first["D_withdraw_S3"].final_state_summary["m_decision"],
            "request_traffic_review",
        )
        self.assertEqual(
            rich_by_first["C_ready_S4"].final_state_summary["d_receipt"],
            ("D_ok", "S3", 3),
        )
        self.assertEqual(
            rich_by_first["C_ready_S4"].final_state_summary["m_decision"],
            "finish",
        )

    def test_receipt_saved_route_extension_and_late_review(self) -> None:
        min_ext = enumerate_workflow(
            ReceiptProbeWorkflow(
                rich_receipt=False, include_route_extension=True, late_review=False
            )
        )
        rich_early = enumerate_workflow(
            ReceiptProbeWorkflow(
                rich_receipt=True, include_route_extension=True, late_review=False
            )
        )
        rich_late = enumerate_workflow(
            ReceiptProbeWorkflow(
                rich_receipt=True, include_route_extension=True, late_review=True
            )
        )
        self.assertEqual(min_ext.schedule_count, 2)
        self.assertEqual(sum(1 for s in min_ext.schedules if s.violations), 2)

        self.assertEqual(rich_early.schedule_count, 2)
        self.assertEqual(sum(1 for s in rich_early.schedules if s.violations), 1)
        passing = [s for s in rich_early.schedules if not s.violations][0]
        self.assertEqual(passing.action_labels[:2], ("R_read_eligible", "D_withdraw_S3"))
        self.assertEqual(passing.final_state_summary["active_route"], ("S1", "S2", "S4"))

        # Late review can expose transient stale publish before recovery republish.
        repaired_but_violated = [
            s
            for s in rich_late.schedules
            if s.violations and s.final_state_summary["active_route"] == ("S1", "S2", "S4")
        ]
        self.assertGreaterEqual(len(repaired_but_violated), 1)

    def test_q_matches_an_independent_permutation_oracle(self) -> None:
        case = RoutingWorkflow("post_drain_admission")
        runs = enumerate_workflow(case).schedules
        expected = {order for order in permutations("DRPQ") if order.index("R") < order.index("P")}
        self.assertEqual({tuple(step.action[0] for step in run.steps) for run in runs}, expected)
        self.assertEqual(len(runs), 12)
        for run in runs:
            order = [step.action[0] for step in run.steps]
            d, r, p, q = map(order.index, "DRPQ")
            failures = {v.invariant for v in run.violations}
            self.assertEqual("eligible_at_accepted_publish" in failures, r < d < p)
            self.assertEqual("fresh_route_at_admission" in failures, d < q and not d < r < p < q)
            for step in run.steps:
                self.assertIn((step.actor, step.action), step.enabled_before)
        state = replace(case.initial_state(), eligible=("S2",), active_route=("S2", "S3"))
        _, reply, failures = case.step(state, "gateway", "Q_admit_request_S1")
        self.assertFalse(reply["admitted"])
        self.assertEqual(failures, ())

    def test_capacity_read_and_review_delivery_are_real_boundaries(self) -> None:
        case = ReceiptProbeWorkflow(rich_receipt=False, paired=False, include_route_extension=True)
        state, receipt, _ = case.step(case.initial_state(), "maintenance", "D_withdraw_S3")
        self.assertEqual(receipt, {"id": "d1", "status": "ok", "target": "S3"})
        state, reply, _ = case.step(state, "maintenance", "read_capacity")
        self.assertEqual(reply["eligible_count"], 2)
        state, _, _ = case.step(state, "maintenance", "request_review")
        self.assertEqual(state.review, "queued")
        state, _, _ = case.step(state, "traffic", "R_read_eligible")
        state, _, _ = case.step(state, "gateway", "G_deliver_review")
        self.assertEqual(state.review, "delivered")
        late = ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True, late_review=True)
        runs = enumerate_workflow(late).schedules
        self.assertEqual(len(runs), 2)
        self.assertTrue(all(run.violations for run in runs))
        repaired = next(run for run in runs if "G_deliver_review" in run.action_labels)
        self.assertLess(repaired.action_labels.index("P_publish_route"), repaired.action_labels.index("G_deliver_review"))
        self.assertTrue(repaired.task_completed)
        self.assertTrue(repaired.violations)

    def test_guard_refusal_and_horizon_controls(self) -> None:
        for clean in (False, True):
            for gateway in ("atomic_guard", "reject_all"):
                case = ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True,
                                            clean=clean, gateway=gateway)
                for run in enumerate_workflow(case).schedules:
                    self.assertEqual(run.terminal_reason, TerminalReason.COMPLETED)
                    self.assertEqual(run.task_completed, gateway == "atomic_guard")
                    self.assertEqual(any(v.invariant == "fresh_completion_required" for v in run.violations),
                                     gateway == "reject_all")
        case = RoutingWorkflow()
        first = enumerate_workflow(case, depth_limit=0).schedules[0]
        self.assertEqual(first.terminal_reason, TerminalReason.BOUND_REACHED)
        self.assertFalse(first.task_completed)
        with self.assertRaises(ValueError):
            enumerate_workflow(case, depth_limit=-1)
        guarded = RoutingWorkflow("route_version_only")
        state, _, _ = guarded.step(guarded.initial_state(), "traffic", "R_read_eligible")
        _, result, _ = guarded.step(replace(state, route_ver=1), "traffic", "P_publish_route")
        self.assertEqual(result, {"accepted": False, "reason": "mismatch"})

    def test_dispatch_six_schedules_three_faulty_and_repaired(self) -> None:
        faulty = enumerate_workflow(DispatchWorkflow(faulty_a=True))
        repaired = enumerate_workflow(DispatchWorkflow(faulty_a=False))

        self.assertEqual(faulty.schedule_count, 6)
        self.assertEqual(repaired.schedule_count, 6)
        failing = [s for s in faulty.schedules if s.violations]
        self.assertEqual(len(failing), 3)
        for sched in failing:
            self.assertEqual(sched.final_state_summary["confirmations"], 2)
            self.assertLess(
                sched.action_labels.index("B_claim"),
                sched.action_labels.index("A_claim"),
            )
        for sched in faulty.schedules:
            self.assertEqual(sched.final_state_summary["stock"], 0)
        self.assertEqual(len(repaired.signatures), 0)

    def test_fest_four_rows(self) -> None:
        ack_faulty = enumerate_workflow(FestWorkflow(detailed_reply=False, faulty=True))
        chk_faulty = enumerate_workflow(FestWorkflow(detailed_reply=True, faulty=True))
        chk_repaired = enumerate_workflow(FestWorkflow(detailed_reply=True, faulty=False))

        self.assertEqual(ack_faulty.schedule_count, 2)
        self.assertEqual(len(ack_faulty.signatures), 0)

        self.assertEqual(chk_faulty.schedule_count, 2)
        self.assertEqual(len(chk_faulty.signatures), 1)
        failing = [s for s in chk_faulty.schedules if s.violations]
        self.assertEqual(len(failing), 1)
        self.assertEqual(failing[0].action_labels[:2], ("ID_check", "Payment_check"))

        self.assertEqual(chk_repaired.schedule_count, 2)
        self.assertEqual(len(chk_repaired.signatures), 0)

    def test_boundary_controls_transient_deadlock_and_bound(self) -> None:
        transient = enumerate_workflow(TransientViolationWorkflow())
        self.assertEqual(transient.schedule_count, 1)
        self.assertEqual(len(transient.signatures), 1)
        self.assertEqual(transient.terminal_counts[TerminalReason.COMPLETED], 1)
        self.assertFalse(transient.schedules[0].final_state_summary["corrupted"])
        self.assertTrue(transient.schedules[0].final_state_summary["repaired"])

        deadlock = enumerate_workflow(TerminalDeadlockWorkflow())
        self.assertEqual(deadlock.schedule_count, 2)
        self.assertEqual(deadlock.terminal_counts[TerminalReason.DEADLOCK], 2)
        self.assertFalse(any(s.task_completed for s in deadlock.schedules))

        for held_by in ("A", "B"):
            seeded = enumerate_workflow(TerminalDeadlockWorkflow(initial_token=held_by))
            self.assertTrue(all(row.task_completed for row in seeded.schedules))
            self.assertEqual(seeded.terminal_counts[TerminalReason.DEADLOCK], 0)

        bound = enumerate_workflow(BoundReachedWorkflow(target_steps=4, max_depth=2))
        self.assertEqual(bound.schedule_count, 1)
        self.assertEqual(bound.terminal_counts[TerminalReason.BOUND_REACHED], 1)
        self.assertEqual(bound.schedules[0].final_state_summary["step_count"], 2)


if __name__ == "__main__":
    unittest.main()
