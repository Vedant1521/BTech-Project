"""Unit tests for M13 & M14 Held-Out Confirmatory Experiments (`H1`, `H2`, `H3a`, `H3b`)."""
from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode
from dpor_explorer.heldout_models import (
    H1AdvisoryDomain,
    H1ContendedDomain,
    H1FleetSwapDomain,
    H3bGitSwapDomain,
    calibrate_sieve_heldout_ops,
    certify_heldout_swap_rules,
)
from dpor_explorer.heldout_runner import (
    normalize_meaningful_action,
    run_m13_scaling_suite,
    run_m14_confirmatory,
)
from dpor_explorer.certification import certify_swap


class M13M14ConfirmatoryTests(unittest.TestCase):
    def test_heldout_workflows_keep_zero_dpor_imports(self) -> None:
        wf_path = REPO_ROOT / "src" / "exhaustive_ref" / "heldout_workflows.py"
        tree = ast.parse(wf_path.read_text(encoding="utf-8"), filename=str(wf_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertNotIn("dpor", alias.name.lower())
            elif isinstance(node, ast.ImportFrom) and node.module:
                self.assertNotIn("dpor", node.module.lower())

    def test_m08_heldout_certifications_and_rejections(self) -> None:
        self.assertTrue(
            certify_swap(
                H1AdvisoryDomain(variant="writers"),
                "W0_post_advisory",
                "W1_post_advisory",
            ).certified
        )
        reader_cert = certify_swap(
            H1AdvisoryDomain(variant="reader"),
            "W0_post_advisory",
            "R_summarize_advisories",
        )
        self.assertFalse(reader_cert.certified)
        self.assertIsNotNone(reader_cert.counterexample)
        self.assertEqual(reader_cert.counterexample.reason, "recipient_observation_mismatch")

        contended_cert = certify_swap(
            H1ContendedDomain(), "W0_append_global", "W1_append_global"
        )
        self.assertFalse(contended_cert.certified)
        self.assertEqual(contended_cert.counterexample.reason, "joint_state_mismatch")

        self.assertTrue(
            certify_swap(
                H1FleetSwapDomain(rich_receipt=False),
                "E1_drain_west_b",
                "E2_stage_east_d",
            ).certified
        )
        self.assertFalse(
            certify_swap(
                H1FleetSwapDomain(rich_receipt=True),
                "E1_drain_west_b",
                "E2_stage_east_d",
            ).certified
        )
        self.assertFalse(
            certify_swap(
                H3bGitSwapDomain(),
                "E0_lock_commit_module",
                "E1_lock_commit_config",
            ).certified
        )

        bundle = certify_heldout_swap_rules()
        self.assertEqual(bundle.certified_count, 2)
        self.assertEqual(bundle.rejected_count, 4)

    def test_h3a_sieve_heldout_native_oracle_calibration(self) -> None:
        sieve_root = REPO_ROOT / "sieve"
        if not sieve_root.exists():
            self.skipTest("Optional local sieve clone not present")
        cals = calibrate_sieve_heldout_ops(sieve_root)
        self.assertEqual(set(cals.keys()), {"scaleup-scaledown", "resize-pvc"})
        self.assertEqual(cals["scaleup-scaledown"].tracked_keys, 31)
        self.assertEqual(cals["resize-pvc"].tracked_keys, 58)
        for op_name, cal in cals.items():
            self.assertEqual(cal.clean_alarms, (), msg=f"{op_name} clean alarms")
            self.assertGreaterEqual(len(cal.perturbed_alarms), 2, msg=op_name)
            for alarm in cal.perturbed_alarms:
                self.assertNotIn("endpoints/", alarm)

    def test_m13_soundness_reduction_controls_and_timeout(self) -> None:
        sieve_root = REPO_ROOT / "sieve"
        report = run_m13_scaling_suite(sieve_root if sieve_root.exists() else None)
        self.assertEqual(report.sound_missing_total, 0)
        self.assertEqual(report.sound_unexpected_total, 0)

        by_key = {(r.case_name, r.mode): r for r in report.case_results}

        # Shared advisory set: certified_observer_dpor strictly beats field_rw_dpor (`1 < 6` and `8 < 24`).
        for case_name, exp_field, exp_cert in (
            ("h1:shared_advisory_w3_noreader", 6, 1),
            ("h1:shared_advisory_w3_reader", 24, 8),
        ):
            self.assertEqual(
                by_key[(case_name, ExplorerMode.FIELD_RW_DPOR.value)].schedules_explored,
                exp_field,
            )
            self.assertEqual(
                by_key[(case_name, ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)].schedules_explored,
                exp_cert,
            )

        # Combinatorial batch scaling preserves shard0 defect (`2520 -> 1`, 99.96% reduction).
        k4_exh = by_key[("h1:independent_batch_k4_s2_faulty0", ExplorerMode.EXHAUSTIVE.value)]
        k4_cert = by_key[
            ("h1:independent_batch_k4_s2_faulty0", ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)
        ]
        self.assertEqual(k4_exh.schedules_explored, 2520)
        self.assertEqual(k4_cert.schedules_explored, 1)
        self.assertGreater(k4_cert.schedule_reduction, 0.99)
        self.assertTrue(k4_cert.meets_practical_threshold)

        # Preserve zero-reduction / overhead controls (`sequential_control` and `all_contended`).
        seq_cert = by_key[("h1:sequential_control_k3", ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)]
        cont_cert = by_key[("h1:all_contended_w3", ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)]
        self.assertEqual(seq_cert.schedules_explored, 1)
        self.assertEqual(seq_cert.schedule_reduction, 0.0)
        self.assertFalse(seq_cert.meets_practical_threshold)
        self.assertEqual(cont_cert.schedules_explored, 24)
        self.assertEqual(cont_cert.schedule_reduction, 0.0)
        self.assertFalse(cont_cert.meets_practical_threshold)

        # Lossy diagnostic must miss bugs across held-out families (never certified!).
        for expected_lossy_miss in (
            "h1:shared_advisory_w3_reader",
            "h2:handoff_p2:ambient_latest:retry",
            "h3a_adapted:scaleup_scaledown:status_only",
            "h3a_adapted:resize_pvc:status_only",
            "h3b_adapted:ansible:w2:ambient_l3",
        ):
            self.assertIn(expected_lossy_miss, report.lossy_missed_cases)

        # Timeout frontier control records cutoff cleanly without claiming full coverage.
        self.assertTrue(report.timeout_control.timed_out)
        self.assertGreaterEqual(report.timeout_control.explored_states_at_cutoff, 1)

    def test_m14_normalization_paired_forks_and_reuse(self) -> None:
        self.assertEqual(
            normalize_meaningful_action("publish:('east-d', 'west-a', 'east-d')"),
            ("publish", ("east-d", "west-a")),
        )
        self.assertEqual(
            normalize_meaningful_action("request_review:cluster_spec"),
            ("request_validation", "cluster_spec"),
        )
        self.assertEqual(normalize_meaningful_action("dedup_no_op"), ("no_op", ""))
        self.assertEqual(normalize_meaningful_action("timeout"), ("failure", "timeout"))

        m14 = run_m14_confirmatory()
        self.assertEqual(len(m14.fork_audits), 4)
        for audit in m14.fork_audits:
            self.assertGreater(audit.paired_co_enabled_forks, 0)

        by_label = {pf.pair_label: pf for pf in m14.paired_forks}
        # All 4 families show D(rich) - D(minimal) == +1 on order-sensitive probes.
        for label in (
            "h1:fleet_probe_E1_vs_E2",
            "h2:handoff_P2_vs_V",
            "h3a:resize_pvc_V_expand_vs_H_poll",
            "h3b:ansible_E1_commit_vs_T_pytest",
        ):
            self.assertEqual(by_label[label].d_minimal, 0, msg=label)
            self.assertEqual(by_label[label].d_rich, 1, msg=label)
            self.assertEqual(by_label[label].delta_d, 1, msg=label)

        # Required failover control: minimal omits west-a -> violation; rich validates cleanly.
        req = by_label["h1:fleet_required_failover_control"]
        self.assertEqual(req.minimal_viols_ab, 1)
        self.assertEqual(req.rich_viols_ab, 0)
        self.assertEqual(req.rich_action_ab, ("request_validation", "west_fleet"))

        # B1 - T01 schedule reuse across all 4 held-out families.
        reuse_by_fam = {r.family: r for r in m14.reuse_rows}
        self.assertEqual(set(reuse_by_fam.keys()), {"H1", "H2", "H3a", "H3b"})
        for fam in ("H1", "H3a", "H3b"):
            row = reuse_by_fam[fam]
            self.assertEqual(row.b0_count, 0, msg=fam)
            self.assertEqual(row.b1_count, 1, msg=fam)
            self.assertEqual(row.old_dpor_schedules, 1, msg=fam)
            self.assertEqual(row.rep_default_missed, 1, msg=fam)
            self.assertEqual(row.rep_alt_missed, 0, msg=fam)
            self.assertEqual(row.fresh_dpor_missed, 0, msg=fam)

        h2_reuse = reuse_by_fam["H2"]
        self.assertEqual(h2_reuse.b1_count, 1)
        self.assertEqual(h2_reuse.rep_default_missed, 0)
        self.assertEqual(h2_reuse.rep_alt_missed, 1)
        self.assertEqual(h2_reuse.fresh_dpor_missed, 0)

        # Zero-defect rule & inapplicable recipe control (`protocol.md` Section 6.1 & 5.1).
        self.assertEqual(m14.zero_defect_control.b0_count, 0)
        self.assertEqual(m14.zero_defect_control.b1_count, 0)
        self.assertEqual(m14.zero_defect_control.rep_default_recall_ratio, "N/A")
        self.assertEqual(m14.inapplicable_control_status, "inapplicable_recipe")


if __name__ == "__main__":
    unittest.main()
