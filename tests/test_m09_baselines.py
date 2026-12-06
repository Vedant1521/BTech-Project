"""Tests for M09 Source-DPOR and matched baseline explorers."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.models import (
    DelayedEnableBacktrackWorkflow,
    MatchedDispatchWorkflow,
    MatchedFestWorkflow,
    MatchedReceiptWorkflow,
    MatchedRoutingWorkflow,
    MatchedTicketWritersReaderWorkflow,
)
from exhaustive_ref import enumerate_workflow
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
                    m06_ref.signatures,
                    msg=f"Signature mismatch on {matched_wf.name} under {mode.value}",
                )

    def test_minimal_vs_rich_dc_reduction_comparison(self) -> None:
        min_wf = MatchedReceiptWorkflow(rich_receipt=False, include_route_extension=False)
        rich_wf = MatchedReceiptWorkflow(rich_receipt=True, include_route_extension=False)

        # Minimal D/C commutes under field & certified DPOR (1 schedule vs 2 in coarse/exhaustive).
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.EXHAUSTIVE).schedules_explored, 2)
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.COARSE_RW_DPOR).schedules_explored, 2)
        self.assertEqual(explore_workflow(min_wf, ExplorerMode.FIELD_RW_DPOR).schedules_explored, 1)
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
