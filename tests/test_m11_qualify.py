"""Tests for M11 offline qualification of PASC and Sieve."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.explorer import ExplorerMode, explore_workflow
from external_cases import qualify_pasc_offline, qualify_sieve_offline
from external_cases.provenance import PASC, SIEVE


class M11ExternalQualificationTests(unittest.TestCase):
    PASC_ROOT = REPO_ROOT / "PASC"
    SIEVE_ROOT = REPO_ROOT / "sieve"

    def test_the_download_script_fetches_the_versions_that_we_check(self) -> None:
        script = (REPO_ROOT / "scripts" / "get_benchmarks.sh").read_text(encoding="utf-8")
        self.assertIn(f"pasc=(hasenoz/PASC {PASC})", script)
        self.assertIn(f"sieve=(sieve-project/sieve {SIEVE})", script)

    @unittest.skipUnless(PASC_ROOT.exists(), "needs parts of PASC: run scripts/get_benchmarks.sh --outside-cases")
    def test_pasc_native_trace_parsing_and_interleaving(self) -> None:
        self.assertTrue(self.PASC_ROOT.exists(), "Local PASC clone missing")
        res = qualify_pasc_offline(self.PASC_ROOT)
        ts = res["trace_summary"]

        self.assertEqual(ts.workspace_mode, "shared")
        self.assertEqual(ts.base_commit[:8], "facafbe7")
        self.assertEqual(ts.head_commits["agent_0"], ts.head_commits["agent_1"])
        self.assertEqual(len(ts.commits), 6)
        # Verify real alternating commits across agent_0 and agent_1 in the upstream log.
        actors = [c.agent_id for c in ts.commits]
        self.assertIn("agent_0", actors)
        self.assertIn("agent_1", actors)
        self.assertEqual(actors, ["agent_0", "agent_0", "agent_1", "agent_0", "agent_1", "agent_0"])

        # Both agents observed <peer_activity> blocks and published L3 digests.
        self.assertGreater(ts.agent_peer_injections["agent_0"], 0)
        self.assertGreater(ts.agent_peer_injections["agent_1"], 0)
        self.assertGreater(ts.agent_digest_publishes["agent_0"], 0)
        self.assertGreater(ts.agent_digest_publishes["agent_1"], 0)
        self.assertGreater(ts.silent_commit_count or 0, len(ts.commits))

    @unittest.skipUnless(PASC_ROOT.exists(), "needs parts of PASC: run scripts/get_benchmarks.sh --outside-cases")
    def test_pasc_native_and_adapted_dpor_preservation(self) -> None:
        res = qualify_pasc_offline(self.PASC_ROOT)
        # Native prefix has multiple legal schedules and matches exhaustive vs DPOR.
        self.assertGreaterEqual(res["native_exh"].schedules_explored, 4)
        self.assertEqual(res["native_exh"].signatures, res["native_dpor"].signatures)

        # Adapted workflow: ambient L3 allows stale approval; commit-bound L3 repairs it!
        self.assertEqual(len(res["ambient_exh"].signatures), 1)
        self.assertEqual(res["ambient_exh"].signatures, res["ambient_dpor"].signatures)
        self.assertEqual(len(res["bound_exh"].signatures), 0)
        self.assertEqual(res["bound_exh"].signatures, res["bound_dpor"].signatures)

    @unittest.skipUnless(SIEVE_ROOT.exists(), "needs parts of Sieve: run scripts/get_benchmarks.sh --outside-cases")
    def test_sieve_recreate_oracle_calibration_matches_six_alarms(self) -> None:
        self.assertTrue(self.SIEVE_ROOT.exists(), "Local sieve clone missing")
        res = qualify_sieve_offline(self.SIEVE_ROOT)
        art = res["artifacts"]
        cal = res["calibration"]

        self.assertEqual(art.operator_name, "rabbitmq-operator")
        self.assertEqual(art.operator_commit[:7], "4f13b9a")
        self.assertEqual(
            art.oracle_events["statefulset/default/rabbitmq-cluster-server"],
            {"ADDED": 2, "DELETED": 1},
        )
        self.assertEqual(len(cal.clean_inconsistencies), 0)
        self.assertEqual(len(cal.perturbed_inconsistencies), 6)
        self.assertTrue(cal.perturbed_counts_match_demo)

    @unittest.skipUnless(SIEVE_ROOT.exists(), "needs parts of Sieve: run scripts/get_benchmarks.sh --outside-cases")
    def test_sieve_adapted_multi_agent_dpor_and_lossy_diagnostic(self) -> None:
        res = qualify_sieve_offline(self.SIEVE_ROOT)
        ts_exh = res["ts_exh"]
        ts_dpor = res["ts_dpor"]
        uid_exh = res["uid_exh"]
        uid_dpor = res["uid_dpor"]

        self.assertEqual(ts_exh.signatures, ts_dpor.signatures)
        self.assertEqual(uid_exh.signatures, uid_dpor.signatures)
        # Timestamp-only triggers both spurious STS delete and stale route publish (2 signatures).
        self.assertEqual(len(ts_exh.signatures), 2)
        # Owner UID check prevents spurious delete of replacement StatefulSet when recreate ran first!
        self.assertLess(len(uid_exh.signatures), len(ts_exh.signatures))

        # Verify coarse/field RW DPOR also preserve all signatures on Sieve adapted.
        from external_cases.sieve_qualify import SieveAdaptedCloudWorkflow

        ts_wf = SieveAdaptedCloudWorkflow(with_owner_uid=False)
        for mode in (ExplorerMode.COARSE_RW_DPOR, ExplorerMode.FIELD_RW_DPOR):
            self.assertEqual(explore_workflow(ts_wf, mode).signatures, ts_exh.signatures)


if __name__ == "__main__":
    unittest.main()
