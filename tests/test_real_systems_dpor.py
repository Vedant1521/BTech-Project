"""Tests for real-system MCP JSON-RPC / HTTP gateway and Stateless Source-DPOR."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from real_systems.gateway import MCPGateway, create_mcp_http_app  # noqa: E402
from real_systems.git_backend import GitSharedRepoBackend, GitSharedRepoProgram  # noqa: E402
from real_systems.k8s_http_backend import (  # noqa: E402
    K8sSieveHttpBackend,
    K8sSieveHttpProgram,
)
from real_systems.sqlite_backend import (  # noqa: E402
    SqliteRoutingBackend,
    SqliteRoutingProgram,
    SqliteShardBatchBackend,
    SqliteShardBatchProgram,
)
from real_systems.stateless_dpor import (  # noqa: E402
    explore_real_system,
    verify_real_prefix_determinism,
)


class RealSystemsStatelessDPORTests(unittest.TestCase):
    def test_mcp_jsonrpc_and_http_gateway_interposition(self) -> None:
        backend = SqliteRoutingBackend(rich_receipt=False, atomic_guard=False)
        program = SqliteRoutingProgram(include_capacity=False)
        gw = MCPGateway(backend, program)
        try:
            tools_resp = gw.submit_jsonrpc({"jsonrpc": "2.0", "id": "tlist", "method": "tools/list"})
            tool_names = {t["name"] for t in tools_resp["result"]["tools"]}
            self.assertIn("read_eligible", tool_names)
            self.assertIn("drain_s3", tool_names)

            app = create_mcp_http_app(gw)
            with TestClient(app) as client:
                pend = client.get("/gateway/pending").json()["pending"]
                keys = {(item["actor"], item["tool_name"]): item["call_id"] for item in pend}
                self.assertIn(("traffic", "read_eligible"), keys)
                self.assertIn(("maintenance", "drain_s3"), keys)

                rpc_custom = client.post(
                    "/mcp",
                    json={
                        "jsonrpc": "2.0",
                        "id": "custom_read",
                        "method": "tools/call",
                        "params": {
                            "name": "read_eligible",
                            "arguments": {},
                            "_meta": {"actor": "observer", "step_index": 0},
                        },
                    },
                ).json()
                self.assertEqual(rpc_custom["result"]["status"], "paused_at_scheduling_point")

                dispatched = client.post("/gateway/dispatch/custom_read").json()
                self.assertIn("sql:meta.val#row=elig_gen", dispatched["reads"])
                self.assertEqual(dispatched["response"]["targets"], ["S1", "S2", "S3"])
        finally:
            gw.close()
            backend.close_seed()

    def test_sqlite_authorizer_row_and_table_footprints_and_dpor(self) -> None:
        routing_cap = SqliteRoutingBackend(
            rich_receipt=False, atomic_guard=False, include_capacity=True
        )
        routing_prog = SqliteRoutingProgram(include_capacity=True)
        try:
            self.assertTrue(
                verify_real_prefix_determinism(
                    routing_cap,
                    routing_prog,
                    [
                        ("traffic", 0, "read_eligible"),
                        ("maintenance", 0, "drain_s3"),
                        ("traffic", 1, "publish_route"),
                    ],
                )
            )
            exh = explore_real_system(routing_cap, routing_prog, use_dpor=False)
            dpor = explore_real_system(routing_cap, routing_prog, use_dpor=True)
            self.assertEqual(exh.signatures, dpor.signatures)
            self.assertEqual(len(exh.signatures), 1)
            self.assertEqual(dpor.mode, "opaque_exhaustive")
            self.assertTrue(dpor.bounded_fallback)
            self.assertEqual(dpor.fallback_reason, "missing_isolated_program_length_contract")
            with self.assertRaisesRegex(RuntimeError, "Strict DPOR fallback blocked"):
                explore_real_system(routing_cap, routing_prog, use_dpor=True, strict=True)
            self.assertEqual(dpor.schedules_explored, exh.schedules_explored)
            drain_fp = dpor.sample_footprints[("maintenance", 0, "drain_s3")]
            self.assertIn("sql:endpoints.eligible#row=S3", drain_fp.writes)
            self.assertNotIn("sql:endpoints.#table", drain_fp.writes)
        finally:
            routing_cap.close_seed()

        shards2 = SqliteShardBatchBackend(num_shards=2, steps_per_shard=2, faulty_shard0=True)
        prog2 = SqliteShardBatchProgram(num_shards=2, steps_per_shard=2)
        shards3 = SqliteShardBatchBackend(num_shards=3, steps_per_shard=2, faulty_shard0=True)
        prog3 = SqliteShardBatchProgram(num_shards=3, steps_per_shard=2)
        try:
            exh2 = explore_real_system(shards2, prog2, use_dpor=False)
            dpor2 = explore_real_system(shards2, prog2, use_dpor=True)
            self.assertEqual(exh2.schedules_explored, 6)
            self.assertEqual(dpor2.schedules_explored, 1)
            self.assertEqual(exh2.signatures, dpor2.signatures)
            self.assertEqual(len(dpor2.signatures), 1)

            dpor3 = explore_real_system(shards3, prog3, use_dpor=True)
            self.assertEqual(dpor3.schedules_explored, 1)
            self.assertEqual(len(dpor3.signatures), 1)
            source3 = explore_real_system(shards3, prog3, mode="source_dpor")
            self.assertEqual(source3.mode, "source_dpor")
            self.assertFalse(source3.bounded_fallback)
            self.assertEqual(source3.signatures, dpor3.signatures)
            self.assertEqual(source3.schedules_explored, 1)
            self.assertEqual(source3.tool_calls_executed, 6)
            pers3 = explore_real_system(shards3, prog3, mode="persistent_dpor")
            self.assertEqual(pers3.signatures, dpor3.signatures)
            self.assertEqual(pers3.schedules_explored, 1)
            fp0 = dpor3.sample_footprints[("shard_0", 0, "advance_shard")]
            fp1 = dpor3.sample_footprints[("shard_1", 0, "advance_shard")]
            self.assertFalse(fp0.writes & (fp1.reads | fp1.writes))
            self.assertFalse(fp1.writes & (fp0.reads | fp0.writes))
        finally:
            shards2.close_seed()
            shards3.close_seed()

    def test_git_shared_repo_trace_footprints_and_dpor(self) -> None:
        disjoint = GitSharedRepoBackend(disjoint_branches=True, num_writers=3)
        disjoint_prog = GitSharedRepoProgram(disjoint_branches=True, num_writers=3)
        try:
            exh = explore_real_system(disjoint, disjoint_prog, use_dpor=False)
            dpor = explore_real_system(disjoint, disjoint_prog, use_dpor=True)
            self.assertEqual(exh.schedules_explored, 6)
            self.assertEqual(dpor.mode, "opaque_exhaustive")
            self.assertEqual(dpor.schedules_explored, exh.schedules_explored)
            self.assertEqual(exh.signatures, dpor.signatures)
            self.assertEqual(len(dpor.signatures), 0)
            self.assertIn("git:file:mod_a.py", dpor.sample_footprints[("agent_0", 0, "commit_patch")].writes)
            self.assertIn("git:ref:feat_0", dpor.sample_footprints[("agent_0", 0, "commit_patch")].writes)
        finally:
            disjoint.close_seed()

        ambient = GitSharedRepoBackend(commit_bound_digest=False, num_writers=1)
        bounded = GitSharedRepoBackend(commit_bound_digest=True, num_writers=1)
        prog1 = GitSharedRepoProgram(disjoint_branches=False, num_writers=1)
        try:
            self.assertTrue(
                verify_real_prefix_determinism(
                    ambient,
                    prog1,
                    [("tester", 0, "run_pytest"), ("agent_0", 0, "commit_patch"), ("reviewer", 0, "read_review")],
                )
            )
            exh_a = explore_real_system(ambient, prog1, use_dpor=False)
            dpor_a = explore_real_system(ambient, prog1, use_dpor=True)
            self.assertEqual(exh_a.signatures, dpor_a.signatures)
            self.assertEqual(len(dpor_a.signatures), 1)
            self.assertIn("git:file:mod_a.py", dpor_a.sample_footprints[("tester", 0, "run_pytest")].reads)

            exh_b = explore_real_system(bounded, prog1, use_dpor=False)
            dpor_b = explore_real_system(bounded, prog1, use_dpor=True)
            self.assertEqual(exh_b.signatures, dpor_b.signatures)
            self.assertEqual(len(dpor_b.signatures), 0)
        finally:
            ambient.close_seed()
            bounded.close_seed()

    def test_k8s_http_sieve_trace_and_dpor(self) -> None:
        for scenario, exp_min_sigs, exp_rich_sigs in (
            ("resize_pvc", 1, 0),
            ("recreate", 2, 1),
        ):
            b_min = K8sSieveHttpBackend(scenario=scenario, rich_receipt=False)
            b_rich = K8sSieveHttpBackend(scenario=scenario, rich_receipt=True)
            prog = K8sSieveHttpProgram(scenario=scenario)
            exh_min = explore_real_system(b_min, prog, use_dpor=False)
            dpor_min = explore_real_system(b_min, prog, use_dpor=True)
            self.assertEqual(exh_min.signatures, dpor_min.signatures)
            self.assertEqual(len(dpor_min.signatures), exp_min_sigs)
            self.assertLessEqual(dpor_min.schedules_explored, exh_min.schedules_explored)

            exh_rich = explore_real_system(b_rich, prog, use_dpor=False)
            dpor_rich = explore_real_system(b_rich, prog, use_dpor=True)
            self.assertEqual(exh_rich.signatures, dpor_rich.signatures)
            self.assertEqual(len(dpor_rich.signatures), exp_rich_sigs)
            self.assertLessEqual(dpor_rich.schedules_explored, exh_rich.schedules_explored)

            if scenario == "resize_pvc":
                fp_poll_min = dpor_min.sample_footprints[("health_monitor", 0, "poll_health")]
                fp_poll_rich = dpor_rich.sample_footprints[("health_monitor", 0, "poll_health")]
                self.assertNotIn("k8s:persistentvolumeclaims/default/rmq-data", fp_poll_min.reads)
                self.assertIn("k8s:persistentvolumeclaims/default/rmq-data", fp_poll_rich.reads)


if __name__ == "__main__":
    unittest.main()
