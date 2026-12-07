"""Tests for M08 finite-domain swap certification and counterexamples."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.certification import (
    ActionOutcome,
    DispatchClaimDomain,
    FestWorkersDomain,
    RoutingDCReceiptDomain,
    RoutingPublishDrainDomain,
    TicketLabelDomain,
    UninstrumentedDomain,
    certify_swap,
    run_m08_certification_suite,
)


class M08SwapCertificationTests(unittest.TestCase):
    def test_dc_swap_certified_under_minimal_rejected_under_rich(self) -> None:
        minimal = certify_swap(
            RoutingDCReceiptDomain(rich_receipt=False), "D_withdraw_S3", "C_ready_S4"
        )
        rich = certify_swap(
            RoutingDCReceiptDomain(rich_receipt=True), "D_withdraw_S3", "C_ready_S4"
        )
        self.assertTrue(minimal.certified)
        self.assertGreater(minimal.co_enabled_states, 0)

        self.assertFalse(rich.certified)
        self.assertIsNotNone(rich.counterexample)
        self.assertEqual(rich.counterexample.reason, "recipient_observation_mismatch")

    def test_dp_after_read_rejected_by_safety_monitor(self) -> None:
        res = certify_swap(
            RoutingPublishDrainDomain(), "D_withdraw_S3", "P_publish_route"
        )
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "safety_monitor_mismatch")

    def test_dispatch_claims_rejected_by_observations(self) -> None:
        res = certify_swap(DispatchClaimDomain(), "A_claim", "B_claim")
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "recipient_observation_mismatch")

    def test_fest_ack_certified_and_checklist_rejected(self) -> None:
        ack = certify_swap(
            FestWorkersDomain(detailed_reply=False, faulty=True),
            "ID_check",
            "Payment_check",
        )
        chk = certify_swap(
            FestWorkersDomain(detailed_reply=True, faulty=True),
            "ID_check",
            "Payment_check",
        )
        self.assertTrue(ack.certified)
        self.assertFalse(chk.certified)
        self.assertIn(
            chk.counterexample.reason,
            ("joint_state_mismatch", "recipient_observation_mismatch"),
        )

    def test_ticket_label_edge_cases(self) -> None:
        set_union = certify_swap(
            TicketLabelDomain("set_union_constant_ack"), "W1_add_A", "W2_add_B"
        )
        with_reader = certify_swap(
            TicketLabelDomain("set_union_with_reader"), "W1_add_A", "R3_read_tags"
        )
        ordered_log = certify_swap(
            TicketLabelDomain("ordered_append_log"), "W1_append_A", "W2_append_B"
        )
        alias_read = certify_swap(
            TicketLabelDomain("alias_hidden_read"), "W1_write_alias", "R1_read_primary"
        )
        transient = certify_swap(
            TicketLabelDomain("transient_recovery"), "W1_temp_unsafe", "W2_clear_flag"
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

    def test_uninstrumented_actions_conservatively_rejected(self) -> None:
        res = certify_swap(UninstrumentedDomain(), "Ext_call_1", "Ext_call_2")
        self.assertFalse(res.certified)
        self.assertEqual(res.counterexample.reason, "conservative_uninstrumented_effect")

    def test_disabled_partner_cannot_be_enabled_even_if_another_state_commutes(self):
        class Gated(TicketLabelDomain):
            def enabled(self, state):
                tags, w1, w2, _ = state
                possible = super().enabled(state)
                return possible - {"W2_add_B"} if "locked" in tags and not w1 else possible

            def all_states(self):
                return [(frozenset(), False, False, 0), (frozenset({"locked"}), False, False, 0)]

        result = certify_swap(Gated("set_union_constant_ack"), "W1_add_A", "W2_add_B")
        self.assertFalse(result.certified)
        self.assertEqual(result.counterexample.reason, "disabled_partner_became_enabled")
        self.assertEqual(result.states_checked, 2)

    def test_first_monitor_event_is_preserved(self):
        class Monitored(TicketLabelDomain):
            def execute(self, state, action):
                out = super().execute(state, action)
                return ActionOutcome(out.next_state, out.observations, (action,))

        result = certify_swap(Monitored("set_union_constant_ack"), "W1_add_A", "W2_add_B")
        self.assertFalse(result.certified)
        self.assertEqual(result.counterexample.reason, "safety_monitor_mismatch")
        self.assertEqual(result.states_checked, 1)

    def test_full_m08_suite_runs(self) -> None:
        certs = run_m08_certification_suite()
        self.assertEqual(len(certs), 12)
        certified_names = [c.domain_name for c in certs if c.certified]
        self.assertEqual(
            certified_names,
            [
                "routing_dc:minimal_receipt",
                "fest:ack:faulty",
                "ticket_labels:set_union_constant_ack",
            ],
        )


if __name__ == "__main__":
    unittest.main()
