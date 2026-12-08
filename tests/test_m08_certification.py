"""Tests for M08 reachable-state swap certification and counterexamples."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.certification import (
    AliasHiddenReadWorkflow,
    OrderedAppendLogWorkflow,
    TransientRecoveryWorkflow,
    UninstrumentedDomain,
    WorkflowReachableDomain,
    certify_swap,
    certify_workflow_swap,
    run_m08_certification_suite,
)
from dpor_explorer.models import MatchedTicketWritersReaderWorkflow
from exhaustive_ref.workflows import (
    DispatchWorkflow,
    FestWorkflow,
    ReceiptProbeWorkflow,
    RoutingWorkflow,
)


class M08SwapCertificationTests(unittest.TestCase):
    def test_dc_swap_certified_under_minimal_rejected_under_rich(self) -> None:
        minimal = certify_workflow_swap(
            ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=False),
            ("maintenance", "D_withdraw_S3"),
            ("capacity", "C_ready_S4"),
        )
        rich = certify_workflow_swap(
            ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=False),
            ("maintenance", "D_withdraw_S3"),
            ("capacity", "C_ready_S4"),
        )
        self.assertTrue(minimal.certified)
        self.assertGreater(minimal.co_enabled_states, 0)

        self.assertFalse(rich.certified)
        self.assertIsNotNone(rich.counterexample)
        self.assertEqual(rich.counterexample.reason, "recipient_observation_mismatch")

    def test_dp_after_read_rejected_by_safety_monitor(self) -> None:
        res = certify_workflow_swap(
            RoutingWorkflow("unchecked"),
            ("maintenance", "D_drain_S3"),
            ("traffic", "P_publish_route"),
        )
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "safety_monitor_mismatch")

    def test_dispatch_claims_rejected_by_observations(self) -> None:
        res = certify_workflow_swap(
            DispatchWorkflow(faulty_a=True),
            ("agent_A", "A_claim"),
            ("agent_B", "B_claim"),
        )
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "recipient_observation_mismatch")

    def test_fest_ack_certified_and_checklist_rejected(self) -> None:
        ack = certify_workflow_swap(
            FestWorkflow(detailed_reply=False, faulty=True),
            ("ID", "ID_check"),
            ("Payment", "Payment_check"),
        )
        chk = certify_workflow_swap(
            FestWorkflow(detailed_reply=True, faulty=True),
            ("ID", "ID_check"),
            ("Payment", "Payment_check"),
        )
        self.assertTrue(ack.certified)
        self.assertFalse(chk.certified)
        self.assertIn(
            chk.counterexample.reason,
            ("joint_state_mismatch", "recipient_observation_mismatch"),
        )

    def test_ticket_label_edge_cases_on_reachable_states(self) -> None:
        set_union = certify_workflow_swap(
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=False),
            ("writer_1", "W1_add_A"),
            ("writer_2", "W2_add_B"),
        )
        with_reader = certify_workflow_swap(
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
            ("writer_1", "W1_add_A"),
            ("reader_3", "R3_read_tags"),
        )
        ordered_log = certify_workflow_swap(
            OrderedAppendLogWorkflow(),
            ("worker1", "W1_append_A"),
            ("worker2", "W2_append_B"),
        )
        alias_read = certify_workflow_swap(
            AliasHiddenReadWorkflow(),
            ("worker1", "W1_write_alias"),
            ("reader", "R1_read_primary"),
        )
        transient = certify_workflow_swap(
            TransientRecoveryWorkflow(),
            ("worker1", "W1_temp_unsafe"),
            ("worker2", "W2_clear_flag"),
        )
        self.assertTrue(set_union.certified)
        self.assertFalse(with_reader.certified)
        self.assertEqual(with_reader.counterexample.reason, "recipient_observation_mismatch")
        self.assertFalse(ordered_log.certified)
        self.assertEqual(ordered_log.counterexample.reason, "joint_state_mismatch")
        self.assertFalse(alias_read.certified)
        self.assertEqual(alias_read.counterexample.reason, "recipient_observation_mismatch")
        self.assertFalse(transient.certified)
        self.assertEqual(transient.counterexample.reason, "safety_monitor_mismatch")

    def test_incomplete_state_coverage_rejects_conservatively(self) -> None:
        dom = WorkflowReachableDomain(
            MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True),
            max_states=2,
        )
        self.assertFalse(dom.is_instrumented)
        res = certify_swap(dom, ("writer_1", "W1_add_A"), ("writer_2", "W2_add_B"))
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "incomplete_state_space_coverage")

    def test_uninstrumented_actions_conservatively_rejected(self) -> None:
        res = certify_swap(UninstrumentedDomain(), "Ext_call_1", "Ext_call_2")
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "conservative_uninstrumented_effect")

    def test_full_m08_suite_runs(self) -> None:
        certs = run_m08_certification_suite()
        self.assertEqual(len(certs), 12)
        certified_names = [c.domain_name for c in certs if c.certified]
        self.assertEqual(
            certified_names,
            [
                "receipt_probe:minimal",
                "fest:ack:faulty",
                "ticket_writers_with_reader",
            ],
        )


if __name__ == "__main__":
    unittest.main()
