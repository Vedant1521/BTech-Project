"""Tests for bounded M09 exploration and matched baselines."""
from __future__ import annotations

import sys
from dataclasses import replace
from unittest.mock import patch
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer import certification
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import (
    DelayedEnableBacktrackWorkflow,
    EventFootprint,
    MatchedDispatchWorkflow,
    MatchedFestWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
    normalize_reference_signatures,
)
from exhaustive_ref import enumerate_workflow
from exhaustive_ref.engine import ViolationSignature
from exhaustive_ref.workflows import (
    DispatchWorkflow,
    FestWorkflow,
    ReceiptProbeWorkflow,
    RoutingWorkflow,
)


class M09BaselineExplorerTests(unittest.TestCase):
    SOUND_MODES = (
        ExplorerMode.EXHAUSTIVE,
        ExplorerMode.COARSE_RW_DPOR,
        ExplorerMode.FIELD_RW_DPOR,
        ExplorerMode.CERTIFIED_OBSERVER_DPOR,
    )

    def test_independent_incident_comparison_detects_a_reply_only_change(self) -> None:
        from scripts.run_m09_baselines import compare_reachable_transitions, incident_reference

        class ChangedReply(MatchedReceiptWorkflow):
            def step(self, state, actor, action):
                nxt, reply, failures = super().step(state, actor, action)
                if action == "C_ready_S4":
                    reply = {**reply, "extra": "visible"}
                return nxt, reply, failures

        wf = ChangedReply(rich_receipt=False, include_route_extension=True)
        with self.assertRaisesRegex(AssertionError, "C_ready_S4"):
            compare_reachable_transitions(wf, incident_reference(wf))

    def test_relaxed_routing_contract_matches_reference(self):
        from scripts.run_m09_baselines import compare_reachable_transitions

        for mode in ("unchecked", "atomic_guard", "post_drain_admission"):
            matched = MatchedRoutingWorkflow(mode, allow_r_before_p_only=False)
            model = RoutingWorkflow(mode, allow_r_before_p_only=False)
            self.assertEqual(compare_reachable_transitions(matched, model), enumerate_workflow(model).schedule_count)

    def test_sound_explorers_match_m06_exhaustive_signatures(self) -> None:
        pairs = [
            (RoutingWorkflow("unchecked"), MatchedRoutingWorkflow("unchecked")),
            (RoutingWorkflow("atomic_guard"), MatchedRoutingWorkflow("atomic_guard")),
            (
                RoutingWorkflow("post_drain_admission", option_a_full_route=True),
                MatchedRoutingWorkflow("post_drain_admission", option_a_full_route=True),
            ),
            (
                ReceiptProbeWorkflow(rich_receipt=False, include_route_extension=True),
                MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=True),
            ),
            (
                ReceiptProbeWorkflow(rich_receipt=True, include_route_extension=True),
                MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True),
            ),
            (DispatchWorkflow(faulty_a=True), MatchedDispatchWorkflow(faulty_a=True)),
            (DispatchWorkflow(faulty_a=False), MatchedDispatchWorkflow(faulty_a=False)),
            (
                FestWorkflow(detailed_reply=True, faulty=True),
                MatchedFestWorkflow(detailed_reply=True, faulty=True),
            ),
        ]
        for ref_wf, matched_wf in pairs:
            m06_ref = enumerate_workflow(ref_wf)
            for mode in self.SOUND_MODES:
                res = explore_workflow(matched_wf, mode)
                self.assertEqual(
                    res.signatures,
                    normalize_reference_signatures(m06_ref.signatures),
                    msg=f"Signature mismatch on {matched_wf.name} under {mode.value}",
                )

    def test_minimal_vs_rich_dc_reduction_comparison(self) -> None:
        min_wf = MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=False)
        rich_wf = MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=False)

        # Both mutations increment the eligibility generation. Only a checked swap can skip that conflict.
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.EXHAUSTIVE).schedules_explored, 2)
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.COARSE_RW_DPOR).schedules_explored, 2)
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.FIELD_RW_DPOR).schedules_explored, 2)
        self.assertEqual(
            explore_workflow(min_wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR).schedules_explored, 1
        )

        # Rich D/C must explore BOTH schedules because D reads global count!
        for mode in self.SOUND_MODES:
            self.assertEqual(
                explore_workflow(rich_wf, mode).schedules_explored,
                2,
                msg=f"Rich D/C must explore both orders under {mode.value}",
            )

    def test_certified_dpor_reduces_ticket_writers_while_keeping_reader_bug(self) -> None:
        wf = MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True)
        exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        coarse = explore_workflow(wf, ExplorerMode.COARSE_RW_DPOR)
        cert = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)

        self.assertEqual(exh.schedules_explored, 6)
        self.assertEqual(coarse.schedules_explored, 6)
        # Certified DPOR skips W2->W1 duplicates (4 of 6 schedules) yet preserves the partial-read bug!
        self.assertEqual(cert.schedules_explored, 4)
        self.assertEqual(cert.signatures, exh.signatures)
        self.assertEqual(len(cert.signatures), 1)

    def test_backtracking_at_earlier_prefix_on_delayed_enable(self) -> None:
        wf = DelayedEnableBacktrackWorkflow()
        exh = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
        self.assertEqual(exh.schedules_explored, 3)
        self.assertEqual(len(exh.signatures), 1)

        for mode in (
            ExplorerMode.COARSE_RW_DPOR,
            ExplorerMode.FIELD_RW_DPOR,
            ExplorerMode.CERTIFIED_OBSERVER_DPOR,
        ):
            res = explore_workflow(wf, mode)
            self.assertEqual(res.signatures, exh.signatures, msg=mode.value)
            self.assertGreaterEqual(res.backtracks, 1)

    def test_disabling_another_enabled_choice_explores_both_winners(self):
        class FirstWriterWins:
            name = "first_writer_wins"
            max_depth = 1
            fully_instrumented = True

            def __init__(self, second_actor):
                self.second_actor = second_actor

            def initial_state(self):
                return None

            def enabled_actions(self, owner):
                return [("first", "claim"), (self.second_actor, "overwrite")] if owner is None else []

            def step_with_footprint(self, owner, actor, action):
                if (actor, action) not in self.enabled_actions(owner):
                    raise ValueError(action)
                lock = frozenset({"owner"})
                footprint = EventFootprint(lock, lock, lock, lock, lock, action)
                violations = () if action == "claim" else (
                    ViolationSignature(self.name, "authorized_claim", actor, action),
                )
                return action, {"owner": actor}, violations, footprint

            def has_unfinished_work(self, owner):
                return owner is None

        for actor in ("first", "second"):
            wf = FirstWriterWins(actor)
            ref = explore_workflow(wf, ExplorerMode.EXHAUSTIVE)
            self.assertEqual((ref.schedules_explored, len(ref.signatures)), (2, 1))
            for mode in self.SOUND_MODES[1:]:
                with self.subTest(actor=actor, mode=mode):
                    result = explore_workflow(wf, mode)
                    self.assertEqual(result.signatures, ref.signatures)
                    self.assertEqual(result.schedules_explored, 2)
                    self.assertGreater(result.backtracks, 0)
            domain = certification.ReachableSwapDomain(wf, wf.max_depth)
            cert = certification.certify_swap(domain, *wf.enabled_actions(wf.initial_state()))
            self.assertFalse(cert.certified)
            if actor == "first":
                self.assertEqual(cert.counterexample.reason, "same_actor_program_order")

    def test_disable_or_reject_certificate_removes_optimization(self):
        wf = MatchedReceiptWorkflow(rich_receipt=False)
        mode = ExplorerMode.CERTIFIED_OBSERVER_DPOR
        enabled = explore_workflow(wf, mode)
        disabled = explore_workflow(wf, mode, certification_enabled=False)
        self.assertEqual((enabled.schedules_explored, disabled.schedules_explored), (1, 2))
        self.assertEqual(disabled.certified_pair_count, 0)
        actual_certify = certification.certify_swap

        def reject(domain, a, b):
            cert = actual_certify(domain, a, b)
            return replace(cert, certified=False)

        with patch.object(certification, "certify_swap", side_effect=reject) as decisions:
            rejected = explore_workflow(wf, mode)
        self.assertTrue(decisions.called)
        self.assertEqual(rejected.schedules_explored, disabled.schedules_explored)
        self.assertEqual(rejected.signatures, enabled.signatures)

    def test_actual_return_changes_invalidate_certificate_despite_identical_labels(self):
        class VisibleSubtlety(MatchedTicketWritersReaderWorkflow):
            def step_with_footprint(self, s, actor, action):
                nxt, obs, violations, fp = super().step_with_footprint(s, actor, action)
                if action == "W1_add_A":
                    obs = {"ack": True, "previous": sorted(s.tags)}
                return nxt, obs, violations, fp

        wf = VisibleSubtlety(bug_on_partial_read=True)
        a, b = ("writer_1", "W1_add_A"), ("writer_2", "W2_add_B")
        cert = certification.certify_swap(certification.ReachableSwapDomain(wf, wf.max_depth), a, b)
        self.assertFalse(cert.certified)
        self.assertEqual(cert.counterexample.reason, "recipient_observation_mismatch")
        self.assertEqual(explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR).schedules_explored, 6)

    def test_uninstrumented_effect_and_global_cutoff_stay_conservative(self):
        class Unknown(MatchedReceiptWorkflow):
            def step_with_footprint(self, state, actor, action):
                nxt, obs, violations, fp = super().step_with_footprint(state, actor, action)
                return nxt, obs, violations, replace(fp, instrumented=False)
        wf = Unknown(rich_receipt=False)
        result = explore_workflow(wf, ExplorerMode.CERTIFIED_OBSERVER_DPOR)
        self.assertEqual((result.certified_pair_count, result.schedules_explored), (0, 2))
        for mode in self.SOUND_MODES:
            cut = explore_workflow(wf, mode, depth_limit=1)
            self.assertEqual(cut.schedules_explored, 2)
            if mode != ExplorerMode.EXHAUSTIVE:
                self.assertTrue(cut.bounded_fallback)

    def test_q_can_sample_the_initial_route_after_a_drain(self):
        wf = MatchedRoutingWorkflow("post_drain_admission")
        state, _, sigs = wf.step(wf.initial_state(), "maintenance", "D_drain_S3")
        self.assertFalse(sigs)
        _, reply, sigs = wf.step(state, "gateway", "Q_admit_request_S1")
        self.assertTrue(reply["admitted"])
        self.assertEqual([v.invariant for v in sigs], ["fresh_route_at_admission"])

    def test_lossy_state_only_diagnostic_misses_real_bugs(self) -> None:
        # 1. Dispatch faulty: first trace passes; ignoring claim reply skips B->A bug.
        disp = MatchedDispatchWorkflow(faulty_a=True)
        disp_exh = explore_workflow(disp, ExplorerMode.EXHAUSTIVE)
        disp_lossy = explore_workflow(disp, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC)
        self.assertEqual(len(disp_exh.signatures), 1)
        self.assertEqual(len(disp_lossy.signatures), 0)

        # 2. Rich receipt route extension: first trace D->C passes; ignoring count skips C->D stale publish!
        rich_ext = MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=True)
        rich_exh = explore_workflow(rich_ext, ExplorerMode.EXHAUSTIVE)
        rich_lossy = explore_workflow(rich_ext, ExplorerMode.LOSSY_STATE_ONLY_DIAGNOSTIC)
        self.assertEqual(len(rich_exh.signatures), 1)
        self.assertEqual(len(rich_lossy.signatures), 0)


if __name__ == "__main__":
    unittest.main()
