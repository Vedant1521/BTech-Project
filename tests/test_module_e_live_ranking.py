"""Module E tests: http_openai provider, cached multi-actor staged live trials & M18 ranking pipeline."""
from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from dpor_explorer.models import MatchedDispatchWorkflow, MatchedFestWorkflow, MatchedRoutingWorkflow, MatchedTicketWritersReaderWorkflow
from dpor_explorer.ranking import FEATURES, evaluate, extract_prefork_features
from live_agents import ToolSpec, call_openai_compat_tool
from live_agents.real_trials import run_staged_live_trials
from live_agents.statistics import exact_sign_flip_p, net_order_effect


class ModuleELiveRankingTests(unittest.TestCase):
    def test_openai_compat_tool_and_rate_limit_error(self) -> None:
        calls = {"n": 0}

        def handler(req: httpx.Request) -> httpx.Response:
            calls["n"] += 1
            if calls["n"] == 1:
                return httpx.Response(429, text="rate limited")
            return httpx.Response(
                200,
                json={
                    "model": "qwen2.5-coder:7b",
                    "usage": {"prompt_tokens": 25, "completion_tokens": 9},
                    "choices": [
                        {
                            "message": {
                                "tool_calls": [
                                    {
                                        "function": {
                                            "name": "ping",
                                            "arguments": json.dumps({"target": "s1"}),
                                        }
                                    }
                                ]
                            }
                        }
                    ],
                },
            )

        transport = httpx.MockTransport(handler)
        tools = [ToolSpec("ping", "Ping endpoint", {"type": "object", "properties": {"target": {"type": "string"}}})]
        err = call_openai_compat_tool(
            base_url="http://local/v1",
            model="qwen2.5-coder:7b",
            system_prompt="sys",
            user_prompt="usr",
            tools=tools,
            transport=transport,
        )
        self.assertIsNotNone(err.error)
        ok = call_openai_compat_tool(
            base_url="http://local/v1",
            model="qwen2.5-coder:7b",
            system_prompt="sys",
            user_prompt="usr",
            tools=tools,
            transport=transport,
        )
        self.assertIsNone(ok.error)
        self.assertEqual((ok.tool_name, ok.arguments, ok.model), ("ping", {"target": "s1"}, "qwen2.5-coder:7b"))

    def test_multi_actor_staged_live_trials_with_cache_and_replay(self) -> None:
        http_calls = {"n": 0}

        def handler(req: httpx.Request) -> httpx.Response:
            http_calls["n"] += 1
            body = json.loads(req.content)
            payload = json.loads(body["messages"][1]["content"])
            actor = payload["actor"]
            turn = payload["turn"]
            msgs = payload["messages"]
            if actor == "storage":
                tc = (
                    {"name": "patch_resource", "arguments": json.dumps({"key": "pvc/rmq-data", "spec": {"gi": 20}})}
                    if turn == 0
                    else {"name": "stop", "arguments": "{}"}
                )
            else:
                if turn == 0:
                    tc = {"name": "poll_health", "arguments": json.dumps({"key": "sts/rmq"})}
                elif turn == 1:
                    tc = {"name": "reconcile_cutover", "arguments": json.dumps({"action": "publish_cutover"})}
                else:
                    tc = {"name": "stop", "arguments": "{}"}
            return httpx.Response(
                200,
                json={"model": "mock-staged", "choices": [{"message": {"tool_calls": [{"function": tc}]}}]},
            )

        with tempfile.TemporaryDirectory() as tmp, httpx.Client(
            base_url="http://test/v1/", transport=httpx.MockTransport(handler)
        ) as client:
            summary = run_staged_live_trials(client, model="mock-staged", runs_dir=Path(tmp), rich_receipt=False)
            self.assertTrue(summary["replay_exact_match"])
            self.assertEqual(len(summary["signatures"]), 1)
            self.assertLess(summary["dpor_schedules"], summary["exhaustive_schedules"])
            # Request cache prevented re-querying identical AgentDecide contexts during exhaustive/DPOR overlap!
            self.assertLess(http_calls["n"], summary["exhaustive_schedules"] * 4)

    def test_statistics_net_order_and_sign_flip(self) -> None:
        eff = net_order_effect(["req", "req", "fin", "req"], ["fin", "fin", "fin", "fin"])
        self.assertIsNotNone(eff)
        self.assertAlmostEqual(eff["between"], 0.75)
        self.assertAlmostEqual(eff["within"], 0.25)
        self.assertAlmostEqual(eff["net"], 0.5)
        perm = exact_sign_flip_p([1.0, 1.0, 1.0, 1.0])
        self.assertAlmostEqual(perm["p_two_sided"], 0.125)

    @unittest.skipUnless(importlib.util.find_spec("sklearn"), "Requires ranking extra")
    def test_prefork_feature_extraction_and_end_to_end_ranking(self) -> None:
        # Four distinct families with both positive & negative pre-fork examples
        wfs = [
            ("routing", "repo_r", MatchedRoutingWorkflow("unchecked"), 1),
            ("routing", "repo_r", MatchedRoutingWorkflow("atomic_guard"), 0),
            ("dispatch", "repo_d", MatchedDispatchWorkflow(faulty_a=True), 1),
            ("dispatch", "repo_d", MatchedDispatchWorkflow(faulty_a=False), 0),
            ("fest", "repo_f", MatchedFestWorkflow(detailed_reply=True, faulty=True), 1),
            ("fest", "repo_f", MatchedFestWorkflow(detailed_reply=False, faulty=False), 0),
            ("tickets", "repo_t", MatchedTicketWritersReaderWorkflow(bug_on_partial_read=True), 1),
            ("tickets", "repo_t", MatchedTicketWritersReaderWorkflow(bug_on_partial_read=False), 0),
        ]
        rows = []
        for idx, (fam, repo, wf, label) in enumerate(wfs):
            feat = extract_prefork_features(wf, wf.initial_state(), wf.max_depth)
            self.assertEqual(set(feat["features"]), set(FEATURES))
            self.assertTrue(feat["before_fork"])
            rows.append(
                {
                    "family": fam,
                    "repository": repo,
                    "before_fork": feat["before_fork"],
                    "features": feat["features"],
                    "label": label,
                    "execution_ms": float(1 + idx),
                }
            )
        results = evaluate(rows, seed=17)
        self.assertTrue(any(r["method"] == "ranker" and r["found"] for r in results))


if __name__ == "__main__":
    unittest.main()
