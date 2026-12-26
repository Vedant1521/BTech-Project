"""Unit tests for M13 & M14 checker soundness, certification, normalization, and controls.

Drops circular assertions on scripted-policy `delta_d` outcomes; verifies
oracle equivalence, inferred-footprint soundness, role-level signature
normalization, reachable-state swap certification, and protocol edge controls.
"""
from __future__ import annotations

import ast
import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.certification import certify_workflow_swap
from dpor_explorer.derived import InferredFootprintWorkflow, reachable_signatures
from dpor_explorer.explorer import ExplorerMode, explore_workflow
from dpor_explorer.heldout_models import (
    calibrate_sieve_heldout_ops,
    certify_heldout_swap_rules,
)
from dpor_explorer.heldout_runner import (
    normalize_meaningful_action,
    run_m13_scaling_suite,
    run_m14_confirmatory,
)
from exhaustive_ref.engine import enumerate_workflow
from exhaustive_ref.heldout_workflows import (
    H1AllContendedWorkflow,
    H1FleetReceiptWorkflow,
    H1SharedAdvisorySetWorkflow,
    H3bPascGitWorkflow,
)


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

    def test_m08_heldout_certifications_on_real_reachable_states(self) -> None:
        self.assertTrue(
            certify_workflow_swap(
                H1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True),
                ("adv_0", "W0_post_advisory"),
                ("adv_1", "W1_post_advisory"),
            ).certified
        )
        reader_cert = certify_workflow_swap(
            H1SharedAdvisorySetWorkflow(num_writers=3, include_reader=True, bug_on_partial_read=True),
            ("adv_0", "W0_post_advisory"),
            ("planner", "R_summarize_advisories"),
        )
        self.assertFalse(reader_cert.certified)
        self.assertIsNotNone(reader_cert.counterexample)

        contended_cert = certify_workflow_swap(
            H1AllContendedWorkflow(num_writers=3),
            ("writer_0", "W0_append_global"),
            ("writer_1", "W1_append_global"),
        )
        self.assertFalse(contended_cert.certified)

        self.assertTrue(
            certify_workflow_swap(
                H1FleetReceiptWorkflow(rich_receipt=False, probe_only=True),
                ("pool_drain", "E1_drain_west_b"),
                ("pool_scale", "E2_stage_east_d"),
            ).certified
        )
        self.assertFalse(
            certify_workflow_swap(
                H1FleetReceiptWorkflow(rich_receipt=True, probe_only=True),
                ("pool_drain", "E1_drain_west_b"),
                ("pool_scale", "E2_stage_east_d"),
            ).certified
        )
        self.assertFalse(
            certify_workflow_swap(
                H3bPascGitWorkflow(repo_tag="ansible", num_writers=2, commit_bound_digest=False),
                ("agent_0", "E0_lock_commit_module"),
                ("agent_1", "E1_lock_commit_config"),
            ).certified
        )

        bundle = certify_heldout_swap_rules()
        self.assertEqual(bundle.certified_count, 2)
        self.assertEqual(bundle.rejected_count, 4)

    def test_h3a_sieve_heldout_native_oracle_calibration(self) -> None:
        sieve_root = REPO_ROOT / "sieve"
        if not sieve_root.exists():
            self.skipTest("needs parts of Sieve: run scripts/get_benchmarks.sh --outside-cases")
        cals = calibrate_sieve_heldout_ops(sieve_root)
        self.assertEqual(set(cals.keys()), {"scaleup-scaledown", "resize-pvc"})
        self.assertEqual(cals["scaleup-scaledown"].tracked_keys, 31)
        self.assertEqual(cals["resize-pvc"].tracked_keys, 58)
        for op_name, cal in cals.items():
            self.assertEqual(cal.clean_alarms, (), msg=f"{op_name} clean alarms")
            self.assertGreaterEqual(len(cal.perturbed_alarms), 2, msg=op_name)
            for alarm in cal.perturbed_alarms:
                self.assertNotIn("endpoints/", alarm)

    def test_role_normalized_signatures_collapse_path_specific_shas(self) -> None:
        for repo, writers in (("ansible", 2), ("qutebrowser", 3)):
            wf = H3bPascGitWorkflow(repo_tag=repo, num_writers=writers, commit_bound_digest=False)
            exh = enumerate_workflow(wf)
            oracle, _nst, _nstep, _ms = reachable_signatures(wf)
            self.assertEqual(oracle, exh.signatures)
            self.assertEqual(len(exh.signatures), 1)
            sig = next(iter(exh.signatures))
            self.assertEqual(sig.detail, "approved != tested")
            self.assertNotIn("c0", sig.detail)

            inf = explore_workflow(InferredFootprintWorkflow(wf), ExplorerMode.FIELD_RW_DPOR)
            self.assertEqual(inf.signatures, exh.signatures)

    def test_m13_soundness_across_all_sound_explorers_and_bfs_oracle(self) -> None:
        sieve_root = REPO_ROOT / "sieve"
        report = run_m13_scaling_suite(sieve_root if sieve_root.exists() else None)
        self.assertEqual(report.sound_missing_total, 0)
        self.assertEqual(report.sound_unexpected_total, 0)

        for o_row in report.oracle_results:
            self.assertEqual(o_row.missing_signatures, 0, msg=o_row.case_name)
            self.assertEqual(o_row.unexpected_signatures, 0, msg=o_row.case_name)

        by_key = {(r.case_name, r.mode): r for r in report.case_results}

        # The totals that we give next to the table in the BTech report (step 2.12).
        record = json.loads((REPO_ROOT / "runs/report-table-check/totals.json").read_text(encoding="utf-8"))
        (stored,) = (totals for name, totals in record.items() if name.startswith("fec099f"))
        found: dict[str, list[int]] = {}
        for row in report.case_results:
            total = found.setdefault(row.mode, [0, 0, 0, 0])
            for place, value in enumerate((1, row.schedules_explored, row.tool_calls, row.missing_signatures > 0)):
                total[place] += value
        self.assertEqual(found, {mode: list(values.values()) for mode, values in stored.items()})

        # Shared advisory: certified_observer_dpor & inferred_certified_dpor strictly prune writer swaps.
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
            self.assertEqual(
                by_key[(case_name, "inferred_certified_dpor")].schedules_explored,
                exp_cert,
            )

        # Preserve zero-reduction controls and timeout cutoff behavior.
        seq_cert = by_key[("h1:sequential_control_k3", ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)]
        cont_cert = by_key[("h1:all_contended_w3", ExplorerMode.CERTIFIED_OBSERVER_DPOR.value)]
        self.assertEqual(seq_cert.schedules_explored, 1)
        self.assertEqual(seq_cert.schedule_reduction, 0.0)
        self.assertEqual(cont_cert.schedules_explored, 24)
        self.assertEqual(cont_cert.schedule_reduction, 0.0)

        if report.timeout_control.timed_out:
            self.assertGreaterEqual(report.timeout_control.elapsed_ms, 30_000)
        else:
            self.assertGreater(report.timeout_control.schedules_completed_before_cutoff, 0)

    def test_m14_normalization_and_protocol_controls(self) -> None:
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
        self.assertEqual(len(m14.fork_audits), 5)
        self.assertEqual(len(m14.paired_forks), sum(a.paired_co_enabled_forks for a in m14.fork_audits))
        for audit in m14.fork_audits:
            self.assertGreater(audit.paired_co_enabled_forks, 0)

        # Protocol Section 6.1 & 5.1 structural controls
        self.assertEqual(m14.zero_defect_control.b0_count, 0)
        self.assertEqual(m14.zero_defect_control.b1_count, 0)
        self.assertEqual(m14.zero_defect_control.rep_default_recall_ratio, "N/A")
        self.assertEqual(m14.inapplicable_control_status, "inapplicable_recipe")


if __name__ == "__main__":
    unittest.main()
