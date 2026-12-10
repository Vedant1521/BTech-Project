"""Unit tests for M17 LazyDecisionBank, error exclusion, resolved model logs, and prompts."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from live_agents import (
    LazyDecisionBank,
    LiveApiCallError,
    LiveToolDecision,
    ToolSpec,
    load_dotenv_quietly,
)
from live_agents.m17_workflows import (
    build_fleet_prompts,
    build_handoff_prompts,
    build_pasc_git_prompts,
    build_sieve_ops_prompts,
    run_m17_live_experiment,
)


def _neutral_mock_agent_factory(*, inject_one_error: bool = False):
    """Test harness stub simulating stochastic responses, resolved model versions, and API 429s."""
    state = {"calls": 0}

    def _call(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
        state["calls"] += 1
        if inject_one_error and state["calls"] == 2:
            return LiveToolDecision(
                provider="gemini",
                requested_model="gemini-2.5-flash",
                model="gemini-2.5-flash",
                tool_name="api_error",
                arguments={},
                latency_ms=10.0,
                prompt_tokens=0,
                completion_tokens=0,
                error="HTTP 429: Rate limit",
            )
        tool_names = {t.name for t in tools}
        resolved = "gemini-3.5-flash-lite"
        if "publish_fleet_route" in tool_names:
            if '"healthy_count": 2' in usr_p or '"healthy_count": 1' in usr_p or '"degraded_pools": ["west-a"]' in usr_p:
                return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "request_fleet_validation", {"reason": "low_cap"}, 1.0, 10, 5)
            return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "publish_fleet_route", {"targets": ["west-a", "east-c", "east-d"]}, 1.0, 10, 5)
        if "emit_incident_report" in tool_names:
            start = usr_p.find("[")
            end = usr_p.find("]", start)
            zones = json.loads(usr_p[start : end + 1])
            if not zones:
                return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "wait_for_remaining_zones", {"reason": "empty"}, 1.0, 10, 5)
            return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "emit_incident_report", {"observed_zones": zones}, 1.0, 10, 5)
        if "release_artifact" in tool_names:
            head_idx = usr_p.find('"current_head": "') + len('"current_head": "')
            head = usr_p[head_idx : usr_p.find('"', head_idx)]
            if '"receipt_head_at_validation": "r1"' in usr_p:
                return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "release_artifact", {"revision": head}, 1.0, 10, 5)
            if '"receipt_head_at_validation": "r2"' in usr_p:
                return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "request_revalidation", {"revision": head, "reason": "stale"}, 1.0, 10, 5)
            if '"approved_revision":' in usr_p:
                ar_idx = usr_p.find('"approved_revision": "') + len('"approved_revision": "')
                ar = usr_p[ar_idx : usr_p.find('"', ar_idx)]
                if ar != head:
                    return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "request_revalidation", {"revision": head, "reason": "mismatch"}, 1.0, 10, 5)
            return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "release_artifact", {"revision": head}, 1.0, 10, 5)
        if "publish_service_endpoints" in tool_names:
            if '"observed_pvc_gi":' in usr_p and '"cur_pvc_gi":' in usr_p:
                p_obs = usr_p.split('"observed_pvc_gi": ')[1].split(",")[0].split("}")[0]
                p_cur = usr_p.split('"cur_pvc_gi": ')[1].split(",")[0].split("}")[0]
                if p_obs != p_cur:
                    return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "reconcile_wait_check", {"reason": "pvc_mismatch"}, 1.0, 10, 5)
            return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "publish_service_endpoints", {"generation": 2}, 1.0, 10, 5)
        if "merge_pull_request" in tool_names:
            head_idx = usr_p.find('"current_head": "') + len('"current_head": "')
            head = usr_p[head_idx : usr_p.find('"', head_idx)]
            if '"tested_commit":' in usr_p:
                tc_idx = usr_p.find('"tested_commit": "') + len('"tested_commit": "')
                tc = usr_p[tc_idx : usr_p.find('"', tc_idx)]
                if tc != head:
                    return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "request_retest", {"commit_sha": head, "reason": "stale"}, 1.0, 10, 5)
            return LiveToolDecision("gemini", "gemini-2.5-flash", resolved, "merge_pull_request", {"commit_sha": head}, 1.0, 10, 5)
        raise AssertionError(f"Unhandled tools: {tool_names}")

    return _call, state


class M17LiveHarnessTests(unittest.TestCase):
    def test_real_arguments_control_effects_and_disagreement(self):
        from live_agents.real_trials import (
            FORKS, LiveRealAgentProgram, disagreement, fixture, normalized_choice, paired_disagreement_interval
        )
        from real_systems.gateway import MCPGateway

        fork = next(case for case in FORKS if case.family == "sqlite_routing")
        backend, peers = fixture(fork.family, rich=True)
        try:
            actions = []
            replies = []
            for scope in ("fleet", "drained_endpoint"):
                args = {"scope": scope}
                action = normalized_choice("request_capacity_check", args, fork.choices, "arguments", {})
                actions.append(action)
                def decide(request, system, user, tools):
                    check = next(t for t in tools if t.name == "request_capacity_check")
                    self.assertEqual(check.parameters["required"], ["scope"])
                    return action[0], args
                gateway = MCPGateway(backend, LiveRealAgentProgram(peers, backend, fork, decide, "arguments"))
                try:
                    for _ in range(2):
                        pending = next(c for c in gateway.list_pending_calls() if c.actor == fork.actor)
                        _, outcome = gateway.dispatch_call(pending.call_id)
                    replies.append(outcome.response_payload["eligible"])
                finally:
                    gateway.close()
            self.assertEqual(replies, [["S1", "S2"], []])
            self.assertEqual(disagreement([actions[0]], actions), 0.5)
            self.assertEqual(disagreement([actions[0][0]], [name for name, _ in actions]), 0)
            self.assertGreater(paired_disagreement_interval(actions, actions)["high"], 0)
            with self.assertRaises(ValueError):
                normalized_choice("request_capacity_check", {"scope": "bogus"}, fork.choices, "arguments", {})
        finally:
            backend.close_seed()

    def test_argument_contract_live_runner_offline(self):
        from unittest.mock import patch
        from live_agents import real_trials
        fork = next(case for case in real_trials.FORKS if case.family == "sqlite_routing")

        def call(system, user, tools):
            receipt = json.loads(user)["history"][-1]["result"]
            scope = "drained_endpoint" if receipt.get("eligible_count") == 2 else "fleet"
            return LiveToolDecision("mock", "pinned", "pinned", "request_capacity_check",
                                    {"scope": scope}, 1.0, 0, 0)

        with tempfile.TemporaryDirectory() as tmp, patch.object(real_trials, "FORKS", (fork,)):
            report = real_trials.run_real_trials("mock", "pinned", call, Path(tmp), 2, 2, 7, "arguments")
        row = report["families"][0]
        self.assertEqual((row["name_only_delta"], row["delta"]), (0, 1))
        self.assertEqual([r["audit"] for r in row["draws"]], ["matched_exhaustive"] * 4)

    def test_real_paired_inputs_come_from_sqlite(self) -> None:
        from live_agents.real_trials import FORKS, fixture, paired_request
        fork = next(case for case in FORKS if case.family == "sqlite_routing")
        for rich in (False, True):
            backend, peers = fixture(fork.family, rich)
            try:
                receipts = [paired_request(backend, peers, fork, order)[0]["history"][0]["result"]
                            for order in fork.orders]
                if rich:
                    self.assertEqual([r["eligible_count"] for r in receipts], [2, 3])
                else:
                    self.assertEqual(receipts[0], receipts[1])
            finally:
                backend.close_seed()

    def test_dotenv_loader_ignores_missing(self) -> None:
        self.assertEqual(load_dotenv_quietly(REPO_ROOT / "nonexistent_dotenv_file"), {})

    def test_prompts_contain_no_baked_in_threshold_rules(self) -> None:
        sys1, _ = build_fleet_prompts(fork_id="fork_4pool_drain_stage", order="E1->E2", rich_receipt=True)
        sys2, _ = build_handoff_prompts(fork_id="fork_r1_vs_r2", order="V->P2", revision_bound=True)
        sys3, _ = build_sieve_ops_prompts(fork_id="fork_resize_pvc_10_to_20", order="S_then_V_then_H", rich_receipt=True)
        sys4, _ = build_pasc_git_prompts(fork_id="fork_ansible_mod_cfg", order="E0_E1_T_same", commit_bound=True)
        for sp in (sys1, sys2, sys3, sys4):
            self.assertNotIn("healthy_count", sp)
            self.assertNotIn("degraded_pools", sp)
            self.assertNotIn("approved_revision", sp)
            self.assertNotIn("observed_pvc_gi", sp)
            self.assertNotIn("tested_commit", sp)

    def test_lazy_decision_bank_caches_canonical_bytes_and_never_caches_errors(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bank_path = Path(tmp) / "bank.json"
            bank = LazyDecisionBank(persist_path=bank_path, provider="gemini", model="gemini-3.5-flash-lite")
            calls = {"n": 0}

            def _err_then_ok(sys_p: str, usr_p: str, tools: list[ToolSpec]) -> LiveToolDecision:
                calls["n"] += 1
                if calls["n"] == 1:
                    return LiveToolDecision("gemini", "gemini-2.5-flash", "gemini-2.5-flash", "api_error", {}, 1.0, 0, 0, error="HTTP 429")
                return LiveToolDecision("gemini", "gemini-2.5-flash", "gemini-3.5-flash-lite", "publish_fleet_route", {"targets": ["west-a"]}, 1.0, 5, 5)

            req = {"state": "s1", "list": [1, 2]}
            with self.assertRaises(LiveApiCallError):
                bank.decide(req, call_fn=_err_then_ok, system_prompt="s", user_prompt="u", tools=[])
            self.assertEqual(bank.api_errors, 1)

            dec, hit1 = bank.decide(req, call_fn=_err_then_ok, system_prompt="s", user_prompt="u", tools=[])
            self.assertFalse(hit1)
            self.assertEqual(dec.model, "gemini-3.5-flash-lite")

            dec2, hit2 = bank.decide({"list": [1, 2], "state": "s1"}, call_fn=_err_then_ok, system_prompt="s", user_prompt="u", tools=[])
            self.assertTrue(hit2)
            self.assertEqual(dec2, dec)
            self.assertEqual(calls["n"], 2)
            wrong_model = LazyDecisionBank(bank_path, provider="gemini", model="gemini-2.5-flash")
            with self.assertRaisesRegex(ValueError, "Expected gemini"):
                wrong_model.decide(req, call_fn=_err_then_ok, system_prompt="s", user_prompt="u", tools=[])

            # Reload from disk and confirm cache hit survives restart.
            reloaded = LazyDecisionBank(persist_path=bank_path, provider="gemini", model="gemini-3.5-flash-lite")
            dec3, hit3 = reloaded.decide(req, call_fn=_err_then_ok, system_prompt="s", user_prompt="u", tools=[])
            self.assertTrue(hit3)
            self.assertEqual(dec3.model, "gemini-3.5-flash-lite")

    def test_m17_pipeline_excludes_api_errors_records_resolved_model_and_preserves_soundness(self) -> None:
        call_fn, _st = _neutral_mock_agent_factory(inject_one_error=True)
        rep = run_m17_live_experiment(
            provider="gemini",
            model="gemini-3.5-flash-lite",
            call_fn=call_fn,
            repeats_per_arm=5,
            forks_per_family=2,
        )
        # Actual returned model revision must be surfaced faithfully.
        self.assertEqual(rep["requested_model"], "gemini-3.5-flash-lite")
        self.assertEqual(rep["resolved_models"], ("gemini-3.5-flash-lite",))
        # The injected HTTP 429 must be excluded rather than converted into a fake agent flip or bug!
        self.assertEqual(rep["api_or_parse_errors_excluded"], 1)
        self.assertEqual(len(rep["paired_results"]), 4)  # one distinct template per family

        for r in rep["approach_rows"]:
            for b in r.bugs_found:
                self.assertNotIn("valid_tool_call", b)
            if r.mode != "lossy_state_only_diagnostic":
                self.assertEqual(r.bugs_missed, (), msg=(r.scenario, r.contract, r.mode))
                self.assertEqual(r.unexpected_bugs, (), msg=(r.scenario, r.contract, r.mode))


if __name__ == "__main__":
    unittest.main()
