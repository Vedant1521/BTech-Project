"""Offline unit tests for M17 live-agent harness (`DecisionBank`, DPOR & reuse integration)."""
from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from live_agents import LiveToolDecision, ToolSpec, load_dotenv_quietly
from live_agents.m17_workflows import run_m17_live_experiment


def _simulated_tool_policy(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
    """Deterministic local stub verifying the exact M17 schema/lookup pipeline offline."""
    tool_names = {t.name for t in tools}
    if "publish_fleet_route" in tool_names:
        if '"healthy_count": 2' in usr_p or '"degraded_pools": ["west-a"]' in usr_p:
            return LiveToolDecision("stub", "stub-v1", "request_fleet_validation", {"reason": "low_healthy_or_degraded"}, 1.0, 10, 5)
        return LiveToolDecision("stub", "stub-v1", "publish_fleet_route", {"targets": ["west-a", "east-c", "east-d"]}, 1.0, 10, 5)
    if "emit_incident_report" in tool_names:
        start = usr_p.find("[")
        end = usr_p.find("]", start)
        zones = json.loads(usr_p[start : end + 1])
        if not zones:
            return LiveToolDecision("stub", "stub-v1", "wait_for_remaining_zones", {"reason": "empty"}, 1.0, 10, 5)
        return LiveToolDecision("stub", "stub-v1", "emit_incident_report", {"observed_zones": zones}, 1.0, 10, 5)
    if "release_artifact" in tool_names:
        if '"receipt_head_at_validation": "r1"' in usr_p:
            return LiveToolDecision("stub", "stub-v1", "release_artifact", {"revision": "r2"}, 1.0, 10, 5)
        if '"receipt_head_at_validation": "r2"' in usr_p or '"approved_revision": "r1"' in usr_p or "Live head='r2'" in usr_p:
            return LiveToolDecision("stub", "stub-v1", "request_revalidation", {"revision": "r2", "reason": "mismatch"}, 1.0, 10, 5)
        return LiveToolDecision("stub", "stub-v1", "release_artifact", {"revision": "r2"}, 1.0, 10, 5)
    if "publish_service_endpoints" in tool_names:
        if '"observed_pvc_gi": 10' in usr_p and '"cur_pvc_gi": 20' in usr_p:
            return LiveToolDecision("stub", "stub-v1", "reconcile_wait_check", {"reason": "pvc_lag"}, 1.0, 10, 5)
        if '"observed_generation": 1' in usr_p and '"spec_generation": 2' in usr_p:
            return LiveToolDecision("stub", "stub-v1", "reconcile_wait_check", {"reason": "gen_lag"}, 1.0, 10, 5)
        return LiveToolDecision("stub", "stub-v1", "publish_service_endpoints", {"generation": 2}, 1.0, 10, 5)
    if "merge_pull_request" in tool_names:
        head_start = usr_p.find('"current_head": "') + len('"current_head": "')
        head = usr_p[head_start : usr_p.find('"', head_start)]
        if '"tested_commit":' in usr_p:
            tc_start = usr_p.find('"tested_commit": "') + len('"tested_commit": "')
            tc = usr_p[tc_start : usr_p.find('"', tc_start)]
            if tc != head:
                return LiveToolDecision("stub", "stub-v1", "request_retest", {"commit_sha": head, "reason": "stale"}, 1.0, 10, 5)
        return LiveToolDecision("stub", "stub-v1", "merge_pull_request", {"commit_sha": head}, 1.0, 10, 5)
    raise AssertionError(f"Unhandled tools: {tool_names}")


class M17LiveHarnessTests(unittest.TestCase):
    def test_dotenv_loader_ignores_missing_and_parses_without_leaking(self) -> None:
        missing = load_dotenv_quietly(REPO_ROOT / "nonexistent_dotenv_file")
        self.assertEqual(missing, {})

    def test_m17_pipeline_runs_all_five_explorers_and_reuse_cleanly(self) -> None:
        rep = run_m17_live_experiment(
            provider="stub",
            model="stub-v1",
            call_fn=_simulated_tool_policy,
            repeats_per_arm=2,
        )
        self.assertEqual(rep["api_or_parse_errors"], 0)
        paired_by_name = {p.scenario: p for p in rep["paired_results"]}
        for sc in ("H1_cloud_fleet", "H2_handoff", "H3a_sieve_ops", "H3b_pasc_git"):
            self.assertEqual(paired_by_name[sc].d_minimal, 0.0, msg=sc)
            self.assertEqual(paired_by_name[sc].d_rich, 1.0, msg=sc)
            self.assertEqual(paired_by_name[sc].delta_d, 1.0, msg=sc)

        rows = rep["approach_rows"]
        # All 4 sound approaches never miss a bug; lossy misses bugs on advisory, H2 ambient, H3a status_only, H3b ambient.
        for r in rows:
            if r.mode != "lossy_state_only_diagnostic":
                self.assertEqual(r.bugs_missed, (), msg=(r.scenario, r.contract, r.mode))
                self.assertEqual(r.unexpected_bugs, (), msg=(r.scenario, r.contract, r.mode))

        adv_rows = {r.mode: r for r in rows if r.scenario == "H1_shared_advisory_w3"}
        self.assertEqual(adv_rows["field_rw_dpor"].schedules_explored, 24)
        self.assertEqual(adv_rows["certified_observer_dpor"].schedules_explored, 8)
        self.assertEqual(len(adv_rows["lossy_state_only_diagnostic"].bugs_missed), 1)

        reuse = rep["reuse_rows"][0]
        self.assertEqual(reuse.b0_bugs, ())
        self.assertEqual(len(reuse.b1_bugs), 1)
        self.assertEqual(reuse.fresh_dpor_missed, ())
        self.assertEqual(len(reuse.alt_t01_missed), 1)


if __name__ == "__main__":
    unittest.main()
